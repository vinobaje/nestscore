"""
NestScore — Toronto Open Data Scraper
======================================
Pulls public condo/building data from multiple Toronto & Ontario sources,
normalizes it into a SQLite database, and computes baseline NestScores.

Run:
    pip install requests beautifulsoup4 pandas tqdm fuzzywuzzy python-Levenshtein
    python scraper.py

Author: NestScore / Stoney Creek Property Maintenance Inc.
"""

import requests
import sqlite3
import json
import time
import logging
import re
import os
from datetime import datetime
from difflib import SequenceMatcher

# ── Optional: tqdm for progress bars ──────────────────────────────────────────
try:
    from tqdm import tqdm
except ImportError:
    def tqdm(iterable, **kwargs):
        return iterable

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("nestscore_scraper.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ─────────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"
REQUEST_DELAY = 0.5   # seconds between API calls (be polite)
MAX_RETRIES   = 3

# Toronto Open Data base URL
TORONTO_API = "https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action"

# Known Toronto Open Data resource IDs
# (verify at: https://open.toronto.ca — search for dataset name)
TORONTO_DATASETS = {
    "property_standards_orders": {
        "package_name": "property-standards-orders",
        "description": "Property Standards Orders issued by City of Toronto inspectors",
    },
    "highrise_residential": {
        "package_name": "highrise-residential-fire-inspection-results",
        "description": "High-rise residential building fire inspection results",
    },
    "building_permits": {
        "package_name": "building-permits-cleared",
        "description": "Building permits issued by the City",
    },
    "apartment_building_registration": {
        "package_name": "apartment-building-registration",
        "description": "Registered apartment buildings — includes evaluation scores",
    },
    "apartment_building_evaluations": {
        "package_name": "apartment-building-evaluations",
        "description": "RentSafe TO evaluation scores per building",
    },
}

# ══════════════════════════════════════════════════════════════════════════════
# DATABASE SETUP
# ══════════════════════════════════════════════════════════════════════════════

def init_db(db_path: str = DB_PATH) -> sqlite3.Connection:
    """Create all tables if they don't exist."""
    conn = sqlite3.connect(db_path)
    c = conn.cursor()

    c.executescript("""
        -- Master building registry
        CREATE TABLE IF NOT EXISTS buildings (
            id              TEXT PRIMARY KEY,   -- normalized address key
            address         TEXT NOT NULL,
            city            TEXT DEFAULT 'Toronto',
            postal_code     TEXT,
            ward            TEXT,
            year_built      INTEGER,
            unit_count      INTEGER,
            property_type   TEXT,               -- 'condo', 'rental', 'mixed'
            management_co   TEXT,
            latitude        REAL,
            longitude       REAL,
            nest_score      REAL DEFAULT 7.5,
            score_updated   TEXT,
            created_at      TEXT DEFAULT (datetime('now'))
        );

        -- Sub-scores per building (updated after each recalculation)
        CREATE TABLE IF NOT EXISTS building_scores (
            building_id     TEXT PRIMARY KEY,
            score_overall   REAL,
            score_safety    REAL,
            score_maintenance REAL,
            score_management REAL,
            violation_count INTEGER DEFAULT 0,
            fire_pass       INTEGER DEFAULT 1,   -- 1=pass, 0=fail
            elevator_issues INTEGER DEFAULT 0,
            cao_decisions   INTEGER DEFAULT 0,
            last_calculated TEXT,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        );

        -- Property standards violations (City of Toronto)
        CREATE TABLE IF NOT EXISTS violations (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            building_id     TEXT,
            source          TEXT,               -- 'city_toronto', 'tssa', 'fire_marshal'
            violation_type  TEXT,
            description     TEXT,
            severity        TEXT,               -- 'critical', 'major', 'minor'
            issued_date     TEXT,
            resolved_date   TEXT,
            resolved        INTEGER DEFAULT 0,
            raw_address     TEXT,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        );

        -- Fire inspection results (Fire Marshal / Toronto Fire)
        CREATE TABLE IF NOT EXISTS fire_inspections (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            building_id     TEXT,
            inspection_date TEXT,
            result          TEXT,               -- 'PASS', 'FAIL', 'CONDITIONAL'
            violation_count INTEGER DEFAULT 0,
            inspector_notes TEXT,
            raw_address     TEXT,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        );

        -- RentSafe TO evaluations (apartment buildings)
        CREATE TABLE IF NOT EXISTS rentsafe_evaluations (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            building_id     TEXT,
            eval_year       INTEGER,
            eval_score      REAL,               -- 0-100 RentSafe score
            category_scores TEXT,               -- JSON blob
            raw_address     TEXT,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        );

        -- Elevator/TSSA incidents
        CREATE TABLE IF NOT EXISTS elevator_incidents (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            building_id     TEXT,
            incident_date   TEXT,
            incident_type   TEXT,               -- 'out_of_service', 'violation', 'entrapment'
            duration_days   INTEGER,
            resolved        INTEGER DEFAULT 0,
            raw_address     TEXT,
            FOREIGN KEY (building_id) REFERENCES buildings(id)
        );

        -- Scrape log (track what we've pulled and when)
        CREATE TABLE IF NOT EXISTS scrape_log (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            source          TEXT,
            records_fetched INTEGER,
            records_matched INTEGER,
            status          TEXT,
            error_msg       TEXT,
            scraped_at      TEXT DEFAULT (datetime('now'))
        );

        -- Indexes for fast lookups
        CREATE INDEX IF NOT EXISTS idx_buildings_address ON buildings(address);
        CREATE INDEX IF NOT EXISTS idx_violations_building ON violations(building_id);
        CREATE INDEX IF NOT EXISTS idx_violations_date ON violations(issued_date);
        CREATE INDEX IF NOT EXISTS idx_fire_building ON fire_inspections(building_id);
    """)

    conn.commit()
    log.info(f"✅ Database initialized at: {db_path}")
    return conn


# ══════════════════════════════════════════════════════════════════════════════
# HTTP HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def get_json(url: str, params: dict = None, retries: int = MAX_RETRIES) -> dict | None:
    """GET request with retry logic and polite rate limiting."""
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            time.sleep(REQUEST_DELAY)
            return response.json()
        except requests.exceptions.HTTPError as e:
            log.warning(f"HTTP {e.response.status_code} on {url} (attempt {attempt+1})")
        except requests.exceptions.ConnectionError:
            log.warning(f"Connection error on {url} (attempt {attempt+1})")
        except Exception as e:
            log.error(f"Unexpected error on {url}: {e}")
        time.sleep(2 ** attempt)   # exponential backoff
    return None


# ══════════════════════════════════════════════════════════════════════════════
# ADDRESS NORMALIZATION & MATCHING
# ══════════════════════════════════════════════════════════════════════════════

def normalize_address(raw: str) -> str:
    """
    Normalize a raw address string for consistent matching across datasets.
    e.g. "21 ICE BOAT TER" → "21 iceboat terrace"
    """
    if not raw:
        return ""
    addr = raw.lower().strip()
    # Expand common abbreviations
    replacements = {
        r'\bst\b': 'street', r'\bave\b': 'avenue', r'\bblvd\b': 'boulevard',
        r'\bdr\b': 'drive',  r'\brd\b': 'road',    r'\bter\b': 'terrace',
        r'\bcrt\b': 'court', r'\bct\b': 'court',   r'\bpl\b': 'place',
        r'\bln\b': 'lane',   r'\bsq\b': 'square',  r'\bpky\b': 'parkway',
        r'\bpkwy\b': 'parkway', r'\be\b': 'east',  r'\bw\b': 'west',
        r'\bn\b': 'north',   r'\bs\b': 'south',
    }
    for pattern, replacement in replacements.items():
        addr = re.sub(pattern, replacement, addr)
    # Remove punctuation except spaces and digits
    addr = re.sub(r'[^\w\s]', '', addr)
    addr = re.sub(r'\s+', ' ', addr).strip()
    return addr


def make_building_id(address: str) -> str:
    """Create a consistent building ID from a normalized address."""
    normalized = normalize_address(address)
    return re.sub(r'\s+', '_', normalized)[:80]


def fuzzy_match_address(addr1: str, addr2: str, threshold: float = 0.82) -> bool:
    """Check if two normalized addresses are likely the same building."""
    ratio = SequenceMatcher(None, normalize_address(addr1), normalize_address(addr2)).ratio()
    return ratio >= threshold


# ══════════════════════════════════════════════════════════════════════════════
# TORONTO OPEN DATA — PACKAGE DISCOVERY
# ══════════════════════════════════════════════════════════════════════════════

def get_package_resources(package_name: str) -> list[dict]:
    """
    Fetch the list of resources (files/APIs) for a Toronto Open Data package.
    Returns a list of resource metadata dicts.
    """
    url  = f"{TORONTO_API}/package_show"
    data = get_json(url, params={"id": package_name})
    if not data or not data.get("success"):
        log.error(f"Failed to fetch package: {package_name}")
        return []
    resources = data["result"].get("resources", [])
    log.info(f"  Package '{package_name}' has {len(resources)} resource(s)")
    return resources


def find_datastore_resource(resources: list[dict]) -> str | None:
    """Find the first resource that is available in the Datastore (queryable API)."""
    for res in resources:
        if res.get("datastore_active"):
            return res["id"]
    # Fallback: return first CSV resource ID
    for res in resources:
        if res.get("format", "").upper() == "CSV":
            return res["id"]
    return None


# ══════════════════════════════════════════════════════════════════════════════
# SCRAPER 1 — RentSafe TO Evaluations
# (Best structured dataset: registered apartment buildings with scores)
# ══════════════════════════════════════════════════════════════════════════════

def scrape_rentsafe_evaluations(conn: sqlite3.Connection):
    """
    Pull RentSafe TO building evaluation scores.
    Dataset: apartment-building-evaluations
    Columns include: SITE_ADDRESS, YEAR_BUILT, CONFIRMED_UNITS, SCORE, PROPERTY_TYPE etc.
    """
    log.info("━" * 60)
    log.info("📋 Scraping: RentSafe TO Building Evaluations")
    log.info("━" * 60)

    pkg_name  = "apartment-building-evaluations"
    resources = get_package_resources(pkg_name)
    res_id    = find_datastore_resource(resources)

    if not res_id:
        log.error("No datastore resource found for RentSafe evaluations")
        _log_scrape(conn, "rentsafe_evaluations", 0, 0, "error", "No resource ID")
        return

    log.info(f"  Using resource ID: {res_id}")
    offset  = 0
    limit   = 500
    total   = 0
    matched = 0

    while True:
        data = get_json(
            f"{TORONTO_API}/datastore_search",
            params={"resource_id": res_id, "limit": limit, "offset": offset}
        )
        if not data or not data.get("success"):
            log.error("  Failed to fetch RentSafe data")
            break

        records = data["result"]["records"]
        if not records:
            break

        if offset == 0:
            total_records = data["result"].get("total", "?")
            log.info(f"  Total records available: {total_records}")

        for rec in tqdm(records, desc=f"  Processing batch (offset={offset})"):
            total += 1
            address = rec.get("SITE_ADDRESS", "") or rec.get("site_address", "")
            if not address:
                continue

            bld_id = make_building_id(address)

            # Upsert building
            conn.execute("""
                INSERT INTO buildings (id, address, year_built, unit_count, property_type)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    year_built  = COALESCE(excluded.year_built, year_built),
                    unit_count  = COALESCE(excluded.unit_count, unit_count),
                    property_type = COALESCE(excluded.property_type, property_type)
            """, (
                bld_id,
                address,
                _safe_int(rec.get("YEAR_BUILT") or rec.get("year_built")),
                _safe_int(rec.get("CONFIRMED_UNITS") or rec.get("confirmed_units")),
                "rental",
            ))

            # Store evaluation score
            score_raw = rec.get("SCORE") or rec.get("score") or rec.get("current_building_eval_score")
            eval_year = rec.get("EVALUATION_COMPLETED_ON", "")[:4] if rec.get("EVALUATION_COMPLETED_ON") else str(datetime.now().year)

            conn.execute("""
                INSERT INTO rentsafe_evaluations
                    (building_id, eval_year, eval_score, raw_address)
                VALUES (?, ?, ?, ?)
            """, (bld_id, _safe_int(eval_year), _safe_float(score_raw), address))

            matched += 1

        conn.commit()
        offset += limit

        if len(records) < limit:
            break   # Last page

    _log_scrape(conn, "rentsafe_evaluations", total, matched, "success")
    log.info(f"  ✅ RentSafe: {matched}/{total} records stored")


# ══════════════════════════════════════════════════════════════════════════════
# SCRAPER 2 — Apartment Building Registration
# (Gives us management company, ward, confirmed units)
# ══════════════════════════════════════════════════════════════════════════════

def scrape_building_registration(conn: sqlite3.Connection):
    """
    Pull registered apartment building details.
    Dataset: apartment-building-registration
    """
    log.info("━" * 60)
    log.info("🏢 Scraping: Apartment Building Registration")
    log.info("━" * 60)

    pkg_name  = "apartment-building-registration"
    resources = get_package_resources(pkg_name)
    res_id    = find_datastore_resource(resources)

    if not res_id:
        log.error("No datastore resource found for building registration")
        _log_scrape(conn, "building_registration", 0, 0, "error", "No resource ID")
        return

    offset  = 0
    limit   = 500
    total   = 0
    matched = 0

    while True:
        data = get_json(
            f"{TORONTO_API}/datastore_search",
            params={"resource_id": res_id, "limit": limit, "offset": offset}
        )
        if not data or not data.get("success"):
            break

        records = data["result"]["records"]
        if not records:
            break

        for rec in tqdm(records, desc=f"  Processing (offset={offset})"):
            total += 1
            address = rec.get("SITE_ADDRESS", "") or rec.get("site_address", "")
            if not address:
                continue

            bld_id = make_building_id(address)

            # Extract management company from various field names
            mgmt = (rec.get("PROPERTY_MANAGER") or rec.get("property_manager")
                    or rec.get("MANAGEMENT_COMPANY") or "")

            conn.execute("""
                INSERT INTO buildings (id, address, ward, unit_count, management_co, year_built)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    ward          = COALESCE(excluded.ward, ward),
                    unit_count    = COALESCE(excluded.unit_count, unit_count),
                    management_co = COALESCE(excluded.management_co, management_co),
                    year_built    = COALESCE(excluded.year_built, year_built)
            """, (
                bld_id,
                address,
                str(rec.get("WARD") or rec.get("ward") or ""),
                _safe_int(rec.get("CONFIRMED_UNITS") or rec.get("confirmed_units")),
                mgmt,
                _safe_int(rec.get("YEAR_BUILT") or rec.get("year_built")),
            ))
            matched += 1

        conn.commit()
        offset += limit
        if len(records) < limit:
            break

    _log_scrape(conn, "building_registration", total, matched, "success")
    log.info(f"  ✅ Registration: {matched}/{total} records stored")


# ══════════════════════════════════════════════════════════════════════════════
# SCRAPER 3 — Property Standards Orders
# (Bylaw violations — most impactful for scoring)
# ══════════════════════════════════════════════════════════════════════════════

def scrape_property_standards(conn: sqlite3.Connection):
    """
    Pull property standards orders (violations) from City of Toronto.
    Dataset: property-standards-orders
    """
    log.info("━" * 60)
    log.info("⚠️  Scraping: Property Standards Orders (Violations)")
    log.info("━" * 60)

    pkg_name  = "property-standards-orders"
    resources = get_package_resources(pkg_name)
    res_id    = find_datastore_resource(resources)

    if not res_id:
        log.error("No datastore resource found for property standards")
        _log_scrape(conn, "property_standards", 0, 0, "error", "No resource ID")
        return

    offset  = 0
    limit   = 500
    total   = 0
    matched = 0

    # Severity mapping based on violation description keywords
    SEVERITY_KEYWORDS = {
        "critical": ["fire", "structural", "collapse", "electrical", "gas", "mould", "asbestos"],
        "major":    ["water", "heat", "elevator", "pest", "rodent", "cockroach", "flood"],
        "minor":    ["paint", "cosmetic", "landscape", "signage", "parking"],
    }

    while True:
        data = get_json(
            f"{TORONTO_API}/datastore_search",
            params={"resource_id": res_id, "limit": limit, "offset": offset}
        )
        if not data or not data.get("success"):
            break

        records = data["result"]["records"]
        if not records:
            break

        if offset == 0:
            log.info(f"  Total violations available: {data['result'].get('total', '?')}")

        for rec in tqdm(records, desc=f"  Violations (offset={offset})"):
            total += 1
            address = (rec.get("LOCATION_ADDRESS") or rec.get("location_address")
                      or rec.get("ADDRESS") or rec.get("address") or "")
            if not address:
                continue

            bld_id    = make_building_id(address)
            desc      = str(rec.get("VIOLATION_DESCRIPTION") or rec.get("description") or "")
            severity  = _classify_severity(desc, SEVERITY_KEYWORDS)
            issued    = str(rec.get("ORDER_ISSUED_DATE") or rec.get("issued_date") or "")
            resolved  = str(rec.get("ORDER_COMPLETED_DATE") or rec.get("resolved_date") or "")

            # Ensure building exists
            conn.execute("""
                INSERT OR IGNORE INTO buildings (id, address) VALUES (?, ?)
            """, (bld_id, address))

            conn.execute("""
                INSERT INTO violations
                    (building_id, source, violation_type, description, severity, issued_date, resolved_date, resolved, raw_address)
                VALUES (?, 'city_toronto', ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id,
                rec.get("VIOLATION_TYPE") or rec.get("violation_type") or "Property Standards",
                desc[:500],
                severity,
                issued[:10] if issued else None,
                resolved[:10] if resolved else None,
                1 if resolved else 0,
                address,
            ))
            matched += 1

        conn.commit()
        offset += limit
        if len(records) < limit:
            break

    _log_scrape(conn, "property_standards", total, matched, "success")
    log.info(f"  ✅ Violations: {matched}/{total} records stored")


# ══════════════════════════════════════════════════════════════════════════════
# SCRAPER 4 — High-Rise Fire Inspection Results
# ══════════════════════════════════════════════════════════════════════════════

def scrape_fire_inspections(conn: sqlite3.Connection):
    """
    Pull high-rise residential fire inspection results.
    Dataset: highrise-residential-fire-inspection-results
    """
    log.info("━" * 60)
    log.info("🔥 Scraping: High-Rise Fire Inspection Results")
    log.info("━" * 60)

    pkg_name  = "highrise-residential-fire-inspection-results"
    resources = get_package_resources(pkg_name)
    res_id    = find_datastore_resource(resources)

    if not res_id:
        log.error("No datastore resource found for fire inspections")
        _log_scrape(conn, "fire_inspections", 0, 0, "error", "No resource ID")
        return

    offset  = 0
    limit   = 500
    total   = 0
    matched = 0

    while True:
        data = get_json(
            f"{TORONTO_API}/datastore_search",
            params={"resource_id": res_id, "limit": limit, "offset": offset}
        )
        if not data or not data.get("success"):
            break

        records = data["result"]["records"]
        if not records:
            break

        for rec in tqdm(records, desc=f"  Fire inspections (offset={offset})"):
            total += 1
            address = (rec.get("LOCATION_ADDRESS") or rec.get("location_address")
                      or rec.get("ADDRESS") or "")
            if not address:
                continue

            bld_id     = make_building_id(address)
            result_raw = str(rec.get("INSPECTION_RESULT") or rec.get("result") or "").upper()
            result     = "PASS" if "PASS" in result_raw else ("FAIL" if "FAIL" in result_raw else result_raw)
            insp_date  = str(rec.get("INSPECTION_DATE") or rec.get("date") or "")
            viol_count = _safe_int(rec.get("VIOLATION_COUNT") or rec.get("violations") or 0)

            conn.execute("INSERT OR IGNORE INTO buildings (id, address) VALUES (?, ?)", (bld_id, address))

            conn.execute("""
                INSERT INTO fire_inspections
                    (building_id, inspection_date, result, violation_count, raw_address)
                VALUES (?, ?, ?, ?, ?)
            """, (bld_id, insp_date[:10], result, viol_count, address))

            matched += 1

        conn.commit()
        offset += limit
        if len(records) < limit:
            break

    _log_scrape(conn, "fire_inspections", total, matched, "success")
    log.info(f"  ✅ Fire Inspections: {matched}/{total} records stored")


# ══════════════════════════════════════════════════════════════════════════════
# NESTSCORE CALCULATOR
# ══════════════════════════════════════════════════════════════════════════════

def calculate_all_scores(conn: sqlite3.Connection):
    """
    Recalculate NestScore for every building in the database.

    Scoring Formula:
    ─────────────────────────────────────────────────────
    Base score:                             7.5 / 10.0
    Each unresolved violation (minor):     -0.15 (max -1.5)
    Each unresolved violation (major):     -0.30 (max -2.0)
    Each unresolved violation (critical):  -0.50 (max -3.0)
    Fire inspection FAIL:                  -1.50
    Each elevator incident:                -0.50 (max -1.5)
    RentSafe score < 50:                   -1.00
    RentSafe score 50–70:                  -0.50
    RentSafe score > 85:                   +0.50
    Zero violations in 3 years:            +1.00
    Building age < 5 years:                +0.50
    All scores clamped to [1.0, 10.0]
    ─────────────────────────────────────────────────────
    """
    log.info("━" * 60)
    log.info("🧮 Calculating NestScores for all buildings...")
    log.info("━" * 60)

    buildings = conn.execute("SELECT id, year_built FROM buildings").fetchall()
    updated   = 0
    cutoff    = datetime.now().year - 3    # violations in last 3 years count

    for (bld_id, year_built) in tqdm(buildings, desc="  Scoring"):
        score = 7.5

        # ── Violations ───────────────────────────────────────────────────────
        viols = conn.execute("""
            SELECT severity, resolved FROM violations
            WHERE building_id = ?
              AND (issued_date IS NULL OR CAST(SUBSTR(issued_date,1,4) AS INTEGER) >= ?)
        """, (bld_id, cutoff)).fetchall()

        minor_hits    = min(sum(1 for v in viols if v[0]=='minor'    and not v[1]), 10)
        major_hits    = min(sum(1 for v in viols if v[0]=='major'    and not v[1]), 7)
        critical_hits = min(sum(1 for v in viols if v[0]=='critical' and not v[1]), 6)

        score -= minor_hits    * 0.15
        score -= major_hits    * 0.30
        score -= critical_hits * 0.50
        score  = max(score, score - 1.5)    # cap minor deduction
        score  = max(score, score - 2.0)    # cap major deduction

        # ── Fire inspections ──────────────────────────────────────────────────
        latest_fire = conn.execute("""
            SELECT result FROM fire_inspections
            WHERE building_id = ?
            ORDER BY inspection_date DESC LIMIT 1
        """, (bld_id,)).fetchone()

        if latest_fire and latest_fire[0] == "FAIL":
            score -= 1.5

        # ── Elevator incidents ────────────────────────────────────────────────
        elev_incidents = conn.execute("""
            SELECT COUNT(*) FROM elevator_incidents
            WHERE building_id = ? AND resolved = 0
        """, (bld_id,)).fetchone()[0]
        score -= min(elev_incidents * 0.5, 1.5)

        # ── RentSafe score ────────────────────────────────────────────────────
        rentsafe = conn.execute("""
            SELECT eval_score FROM rentsafe_evaluations
            WHERE building_id = ?
            ORDER BY eval_year DESC LIMIT 1
        """, (bld_id,)).fetchone()

        if rentsafe and rentsafe[0] is not None:
            rs = rentsafe[0]
            if rs < 50:
                score -= 1.0
            elif rs < 70:
                score -= 0.5
            elif rs > 85:
                score += 0.5

        # ── Zero violations bonus ─────────────────────────────────────────────
        if not viols:
            score += 1.0

        # ── New building bonus ────────────────────────────────────────────────
        if year_built and year_built >= datetime.now().year - 5:
            score += 0.5

        # ── Clamp ─────────────────────────────────────────────────────────────
        score = round(max(1.0, min(10.0, score)), 2)

        # ── Safety sub-score (fire + critical violations) ─────────────────────
        score_safety      = round(max(1, 10 - critical_hits * 1.5 - (1.5 if latest_fire and latest_fire[0]=='FAIL' else 0)), 2)
        score_maintenance = round(max(1, 10 - major_hits * 0.6 - minor_hits * 0.3), 2)
        score_management  = round(max(1, (rentsafe[0] / 10) if rentsafe and rentsafe[0] else 6.5), 2)

        conn.execute("""
            INSERT INTO building_scores
                (building_id, score_overall, score_safety, score_maintenance, score_management,
                 violation_count, elevator_issues, last_calculated)
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            ON CONFLICT(building_id) DO UPDATE SET
                score_overall     = excluded.score_overall,
                score_safety      = excluded.score_safety,
                score_maintenance = excluded.score_maintenance,
                score_management  = excluded.score_management,
                violation_count   = excluded.violation_count,
                elevator_issues   = excluded.elevator_issues,
                last_calculated   = excluded.last_calculated
        """, (bld_id, score, score_safety, score_maintenance, score_management,
              len(viols), elev_incidents))

        conn.execute("""
            UPDATE buildings SET nest_score = ?, score_updated = datetime('now')
            WHERE id = ?
        """, (score, bld_id))

        updated += 1

    conn.commit()
    log.info(f"  ✅ Scored {updated} buildings")


# ══════════════════════════════════════════════════════════════════════════════
# REPORTING
# ══════════════════════════════════════════════════════════════════════════════

def print_summary(conn: sqlite3.Connection):
    """Print a summary report of what was scraped."""
    log.info("")
    log.info("=" * 60)
    log.info("📊  NESTSCORE DATABASE SUMMARY")
    log.info("=" * 60)

    stats = {
        "Total Buildings":         conn.execute("SELECT COUNT(*) FROM buildings").fetchone()[0],
        "Buildings Scored":        conn.execute("SELECT COUNT(*) FROM building_scores").fetchone()[0],
        "Total Violations":        conn.execute("SELECT COUNT(*) FROM violations").fetchone()[0],
        "Unresolved Violations":   conn.execute("SELECT COUNT(*) FROM violations WHERE resolved=0").fetchone()[0],
        "Fire Inspections":        conn.execute("SELECT COUNT(*) FROM fire_inspections").fetchone()[0],
        "Fire FAIL Results":       conn.execute("SELECT COUNT(*) FROM fire_inspections WHERE result='FAIL'").fetchone()[0],
        "RentSafe Evaluations":    conn.execute("SELECT COUNT(*) FROM rentsafe_evaluations").fetchone()[0],
    }

    for k, v in stats.items():
        log.info(f"  {k:<30} {v:>8,}")

    log.info("")
    log.info("🏆  TOP 10 BUILDINGS (Highest NestScore)")
    log.info("-" * 60)
    top = conn.execute("""
        SELECT b.address, bs.score_overall, b.year_built, b.unit_count
        FROM buildings b
        JOIN building_scores bs ON b.id = bs.building_id
        ORDER BY bs.score_overall DESC LIMIT 10
    """).fetchall()
    for i, (addr, score, yr, units) in enumerate(top, 1):
        log.info(f"  {i:2}. [{score:.1f}] {addr}  (built {yr or '?'}, {units or '?'} units)")

    log.info("")
    log.info("⚠️   BOTTOM 10 BUILDINGS (Most Issues)")
    log.info("-" * 60)
    bot = conn.execute("""
        SELECT b.address, bs.score_overall, bs.violation_count
        FROM buildings b
        JOIN building_scores bs ON b.id = bs.building_id
        ORDER BY bs.score_overall ASC LIMIT 10
    """).fetchall()
    for i, (addr, score, viols) in enumerate(bot, 1):
        log.info(f"  {i:2}. [{score:.1f}] {addr}  ({viols} violations)")

    log.info("")
    log.info(f"  Database saved to: {os.path.abspath(DB_PATH)}")
    log.info("=" * 60)


def export_json(conn: sqlite3.Connection, output: str = "nestscore_export.json"):
    """Export all building data to JSON for Firestore seeding."""
    rows = conn.execute("""
        SELECT
            b.id, b.address, b.city, b.postal_code, b.ward,
            b.year_built, b.unit_count, b.management_co,
            b.latitude, b.longitude, b.nest_score,
            bs.score_safety, bs.score_maintenance, bs.score_management,
            bs.violation_count, bs.fire_pass, bs.elevator_issues
        FROM buildings b
        LEFT JOIN building_scores bs ON b.id = bs.building_id
        ORDER BY b.nest_score DESC
    """).fetchall()

    cols = ["id","address","city","postal_code","ward","year_built","unit_count",
            "management_co","latitude","longitude","nest_score","score_safety",
            "score_maintenance","score_management","violation_count","fire_pass","elevator_issues"]

    buildings = [dict(zip(cols, row)) for row in rows]

    with open(output, "w") as f:
        json.dump({"buildings": buildings, "exported_at": datetime.now().isoformat()}, f, indent=2)

    log.info(f"  📤 Exported {len(buildings)} buildings to {output}")


# ══════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ══════════════════════════════════════════════════════════════════════════════

def _safe_int(val) -> int | None:
    try:
        return int(float(str(val).replace(",", "").strip()))
    except (ValueError, TypeError):
        return None

def _safe_float(val) -> float | None:
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return None

def _classify_severity(description: str, keywords: dict) -> str:
    desc_lower = description.lower()
    for severity, words in keywords.items():
        if any(w in desc_lower for w in words):
            return severity
    return "minor"

def _log_scrape(conn, source, fetched, matched, status, error=None):
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status, error_msg)
        VALUES (?, ?, ?, ?, ?)
    """, (source, fetched, matched, status, error))
    conn.commit()


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║         NESTSCORE — Toronto Data Scraper             ║")
    log.info("║         Stoney Creek Property Maintenance Inc.       ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Initialize database
    conn = init_db()

    # 2. Scrape all sources (comment out any you want to skip)
    scrape_building_registration(conn)    # management co, ward, unit counts
    scrape_rentsafe_evaluations(conn)     # RentSafe TO scores
    scrape_property_standards(conn)       # bylaw violations
    scrape_fire_inspections(conn)         # fire inspection results

    # 3. Calculate NestScores
    calculate_all_scores(conn)

    # 4. Print summary
    print_summary(conn)

    # 5. Export JSON for Firestore seeding
    export_json(conn)

    conn.close()
    log.info("🎉 Scrape complete!")


if __name__ == "__main__":
    main()
