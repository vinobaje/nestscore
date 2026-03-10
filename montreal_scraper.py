"""
NestScore — Montreal Building Inspections Scraper
===================================================
Pulls building inspection and violation data from Montreal's open data portal
(donnees.montreal.ca) via CKAN API.

Data sources:
  1. Inspections préventives de salubrité — 1,934 buildings
     Component scores (1-4 scale): foundation, structure, envelope,
     openings, projections, interior
     Has addresses + lat/lng

  2. Inspections de salubrité — 2,453 inspection cases
     Non-conformity counts + correction rates
     Has lat/lng but NO street addresses (borough-level only)

  3. Contrevenants condamnés — 321 convicted violators
     Fine amounts, violation descriptions, addresses
     No lat/lng (needs geocoding)

  4. Déclarations d'exterminations de punaises de lit — 52,193 records
     Bed bug extermination declarations (supplementary signal)
     Has lat/lng but NO addresses

We primarily use dataset #1 (preventive inspections) since it has the best
combination of addresses, coordinates, and building condition scores.
Dataset #3 (convicted violators) adds severe violation records.

Run:
    python3 montreal_scraper.py

Author: NestScore / Stoney Creek Property Maintenance Inc.
"""

import csv
import io
import json
import math
import re
import sqlite3
import time
import logging
from collections import defaultdict
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.error import URLError

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("montreal_scraper.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"

# CKAN Datastore API for Montreal open data
CKAN_BASE = "https://donnees.montreal.ca/api/3/action"

# Dataset resource IDs (from CKAN API)
PREVENTIVE_INSPECTIONS_RID = "760cda5d-5c58-4899-8bff-e8119edd6ab3"
SALUBRITY_INSPECTIONS_RID = "ed5bae4e-9136-4218-a82c-1e3d18bd056e"
CONVICTED_VIOLATORS_RID = "f270cb02-ca30-4b3b-96eb-f0dbdbc50ea7"
BEDBUG_DECLARATIONS_RID = "ba28703e-ce85-4293-8a37-88932bf4ae93"

# CSV download URLs
PREVENTIVE_CSV = (
    "https://donnees.montreal.ca/dataset/031a7f48-a9dd-43f9-8f46-19db58445457/"
    "resource/760cda5d-5c58-4899-8bff-e8119edd6ab3/"
    "download/inspections-preventives-salubrite-habitation.csv"
)
CONVICTED_CSV = (
    "https://donnees.montreal.ca/dataset/5c627001-5945-4769-bd8a-41a1cb6065df/"
    "resource/f270cb02-ca30-4b3b-96eb-f0dbdbc50ea7/"
    "download/contrevenants-condamnes.csv"
)
SALUBRITY_CSV = (
    "https://donnees.montreal.ca/dataset/e166ecc3-f139-4c77-9855-0e0d43865397/"
    "resource/ed5bae4e-9136-4218-a82c-1e3d18bd056e/"
    "download/inspections-salubrite.csv"
)

# Google Maps API key for Street View URLs
GOOGLE_MAPS_KEY = "AIzaSyBbIfKpcp_LXcE9u7L0_oSl3S3_c9y3HHY"


# ── Address normalization ────────────────────────────────────────────────────

def normalize_address(address):
    """Normalize a Montreal address string for consistent matching."""
    addr = address.upper().strip()
    addr = re.sub(r'\s+', ' ', addr)
    return addr


def make_building_id(address, city="montreal"):
    """Create a consistent building ID from address."""
    normalized = normalize_address(address).lower()
    slug = re.sub(r'[^a-z0-9]+', '_', normalized).strip('_')[:70]
    return f"mtl_{slug}"


def build_street_view_url(lat, lng):
    """Build a Google Street View Static API URL."""
    return (
        f"https://maps.googleapis.com/maps/api/streetview"
        f"?size=600x400&location={lat},{lng}&key={GOOGLE_MAPS_KEY}"
    )


# ── Data fetching ────────────────────────────────────────────────────────────

def fetch_csv(url, label="data"):
    """Download a CSV file and return rows as list of dicts."""
    log.info(f"  Downloading {label}...")
    req = Request(url, headers={"User-Agent": "NestScore/1.0"})

    for attempt in range(3):
        try:
            resp = urlopen(req, timeout=60)
            raw = resp.read()
            break
        except (URLError, Exception) as e:
            log.warning(f"  Attempt {attempt+1} failed: {e}")
            if attempt == 2:
                raise
            time.sleep(3)

    # Detect encoding — Montreal CSV files are often UTF-8 with BOM
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    log.info(f"  Downloaded {len(rows)} records from {label}")
    return rows


def fetch_ckan_datastore(resource_id, limit=50000, label="data"):
    """Fetch records from CKAN datastore API (alternative to CSV download)."""
    all_records = []
    offset = 0
    batch = 5000

    while True:
        url = (
            f"{CKAN_BASE}/datastore_search?"
            f"resource_id={resource_id}&limit={batch}&offset={offset}"
        )
        req = Request(url, headers={"User-Agent": "NestScore/1.0"})

        for attempt in range(3):
            try:
                resp = urlopen(req, timeout=30)
                data = json.loads(resp.read())
                break
            except (URLError, Exception) as e:
                log.warning(f"  Attempt {attempt+1} failed: {e}")
                if attempt == 2:
                    raise
                time.sleep(2)

        if not data.get("success"):
            log.error(f"  CKAN API error: {data.get('error', 'unknown')}")
            break

        records = data["result"]["records"]
        all_records.extend(records)

        if len(records) < batch or len(all_records) >= limit:
            break
        offset += batch
        log.info(f"  Fetched {len(all_records)} {label} records...")
        time.sleep(0.5)

    log.info(f"  Total {label} records: {len(all_records)}")
    return all_records


# ── Parse preventive inspections ─────────────────────────────────────────────

def parse_preventive_inspections(rows):
    """
    Parse Montreal's "Inspections préventives de salubrité" CSV.

    Each row is one inspection of a building with component scores (1-4):
      fondation, structure, enveloppe, ouvertures, saillies, interieur
    Plus: address, date, borough, unit count, average score, notice served.

    Multiple inspections per building are grouped by address.
    """
    buildings = defaultdict(lambda: {
        "address": None,
        "arrondissement": None,
        "unit_count": None,
        "uev_id": None,
        "latitude": None,
        "longitude": None,
        "inspections": [],  # list of inspection records
    })

    for row in rows:
        addr = (row.get("adresse") or "").strip()
        if not addr:
            continue

        addr_key = normalize_address(addr)
        bld = buildings[addr_key]

        bld["address"] = addr
        bld["arrondissement"] = row.get("arrondissement", "")
        bld["uev_id"] = row.get("no_ident_uev", "")

        # Unit count
        try:
            uc = int(row.get("nombre_unite_logement") or 0)
            if uc > 0:
                bld["unit_count"] = uc
        except (ValueError, TypeError):
            pass

        # Coordinates
        try:
            lat = float(row.get("latitude") or 0)
            lng = float(row.get("longitude") or 0)
            if lat != 0 and lng != 0:
                bld["latitude"] = lat
                bld["longitude"] = lng
        except (ValueError, TypeError):
            pass

        # Component scores (1-4 scale, 4 = best)
        scores = {}
        for comp in ["fondation", "structure", "enveloppe", "ouvertures", "saillies", "interieur"]:
            try:
                val = float(row.get(comp) or 0)
                if val > 0:
                    scores[comp] = val
            except (ValueError, TypeError):
                pass

        # Average of inspected components
        try:
            avg = float(row.get("moy_composants_inspectes") or 0)
        except (ValueError, TypeError):
            avg = 0

        bld["inspections"].append({
            "date": row.get("date_inspection", ""),
            "scores": scores,
            "average": avg,
            "notice_served": (row.get("constat_signifie") or "").upper() == "OUI",
            "integral": (row.get("indicateur_insp_integrale") or "").upper() == "OUI",
            "status": row.get("statut_dem", ""),
            "request_no": row.get("no_demande", ""),
        })

    return dict(buildings)


# ── Parse convicted violators ────────────────────────────────────────────────

def parse_convicted_violators(rows):
    """
    Parse Montreal's "Contrevenants condamnés" CSV.

    Each row is a convicted violator with fine amount and violation type.
    Returns dict keyed by normalized address.
    """
    violations_by_addr = defaultdict(list)

    for row in rows:
        civic = (row.get("lieu_infraction_no_civique") or "").strip()
        street = (row.get("lieu_infraction_rue") or "").strip()

        if not civic or not street:
            continue

        # Build full address — strip borough code in parentheses from street
        street_clean = re.sub(r'\s*\([A-Z]{2,}\)\s*$', '', street).strip()
        addr = f"{civic} {street_clean}"
        addr_key = normalize_address(addr)

        violations_by_addr[addr_key].append({
            "violator": row.get("nom_contrevenant", ""),
            "article": row.get("article", ""),
            "nature": row.get("nature_infraction", ""),
            "infraction_date": row.get("date_infraction", ""),
            "judgment_date": row.get("date_jugement", ""),
            "fine": row.get("amende_imposee", ""),
            "borough_code": row.get("code_arrondissement", ""),
        })

    return dict(violations_by_addr)


# ── Parse salubrity inspections (for supplementary non-conformity data) ──────

def parse_salubrity_inspections(rows):
    """
    Parse Montreal's "Inspections de salubrité" CSV.

    No addresses, only lat/lng + borough. Group by coordinates and
    return as supplementary data indexed by rounded lat/lng for proximity matching.
    """
    cases_by_location = []

    for row in rows:
        try:
            lat = float(row.get("latitude") or 0)
            lng = float(row.get("longitude") or 0)
        except (ValueError, TypeError):
            lat, lng = 0, 0

        if lat == 0 or lng == 0:
            continue

        try:
            nc_count = int(row.get("nb_non_conformite") or 0)
        except (ValueError, TypeError):
            nc_count = 0

        try:
            correction = float(row.get("taux_correction") or 0)
        except (ValueError, TypeError):
            correction = 0.0

        cases_by_location.append({
            "latitude": lat,
            "longitude": lng,
            "arrondissement": row.get("arrondissement", ""),
            "date": row.get("date_premiere_inspection", ""),
            "status": row.get("statut_demande", ""),
            "unit_count": row.get("nb_unite_logement"),
            "non_conforming_units": row.get("nb_logements_non_conformes"),
            "non_conformities": nc_count,
            "correction_rate": correction,
        })

    return cases_by_location


# ── NestScore calculation ────────────────────────────────────────────────────

def calculate_nestscore(building, convicted=None):
    """
    Calculate NestScore for a Montreal building.

    Scoring (adapted for Montreal inspection data):
    ──────────────────────────────────────────────────
    Base score:                             7.5 / 10.0

    Preventive inspection average (1-4 scale):
      Average >= 3.5 (Excellent):          +1.00
      Average >= 3.0 (Good):               +0.50
      Average >= 2.5 (Fair):                0.00 (neutral)
      Average >= 2.0 (Below average):      -0.50
      Average >= 1.5 (Poor):               -1.00
      Average < 1.5 (Very poor):           -1.50

    Component-specific deductions:
      Foundation score = 1 (worst):        -0.30
      Structure score = 1 (worst):         -0.30
      Envelope score = 1 (worst):          -0.20

    Notice served (constat signifié):      -0.50

    Convicted violator at this address:    -1.00 per conviction (max -2.0)

    No notices + all components >= 3:      +0.50 (clean bonus)

    All scores clamped to [1.0, 10.0]
    ──────────────────────────────────────────────────
    """
    score = 7.5

    # ── Use most recent inspection ────────────────────────────────────────
    inspections = sorted(
        building["inspections"],
        key=lambda i: i["date"] or "",
        reverse=True
    )

    latest = inspections[0] if inspections else None

    if latest and latest["average"] > 0:
        avg = latest["average"]

        # Overall score adjustment
        if avg >= 3.5:
            score += 1.00
        elif avg >= 3.0:
            score += 0.50
        elif avg >= 2.5:
            pass  # neutral
        elif avg >= 2.0:
            score -= 0.50
        elif avg >= 1.5:
            score -= 1.00
        else:
            score -= 1.50

        # Component-specific penalties
        comp_scores = latest["scores"]
        if comp_scores.get("fondation", 4) == 1:
            score -= 0.30
        if comp_scores.get("structure", 4) == 1:
            score -= 0.30
        if comp_scores.get("enveloppe", 4) == 1:
            score -= 0.20

    # ── Notice served penalty ─────────────────────────────────────────────
    any_notice = any(i["notice_served"] for i in inspections)
    if any_notice:
        score -= 0.50

    # ── Convicted violator penalty ────────────────────────────────────────
    conviction_count = len(convicted) if convicted else 0
    score -= min(conviction_count * 1.00, 2.0)

    # ── Clean record bonus ────────────────────────────────────────────────
    if not any_notice and latest and latest["average"] >= 3.0:
        all_good = all(v >= 3 for v in latest["scores"].values()) if latest["scores"] else False
        if all_good:
            score += 0.50

    # ── Clamp ─────────────────────────────────────────────────────────────
    score = round(max(1.0, min(10.0, score)), 2)

    # ── Sub-scores ────────────────────────────────────────────────────────
    if latest and latest["scores"]:
        s = latest["scores"]
        # Safety: foundation + structure (1-4 → 1-10 scale)
        safety_avg = (s.get("fondation", 2.5) + s.get("structure", 2.5)) / 2
        score_safety = round(max(1.0, min(10.0, safety_avg * 2.5)), 2)

        # Maintenance: envelope + openings + projections (1-4 → 1-10 scale)
        maint_vals = [s.get("enveloppe", 2.5), s.get("ouvertures", 2.5), s.get("saillies", 2.5)]
        maint_avg = sum(maint_vals) / len(maint_vals)
        score_maintenance = round(max(1.0, min(10.0, maint_avg * 2.5)), 2)

        # Management: interior + notices + convictions
        mgmt_base = s.get("interieur", 2.5) * 2.5
        if any_notice:
            mgmt_base -= 1.0
        mgmt_base -= conviction_count * 1.0
        score_management = round(max(1.0, min(10.0, mgmt_base)), 2)
    else:
        score_safety = 7.5
        score_maintenance = 7.5
        score_management = 7.5

    return {
        "score_overall": score,
        "score_safety": score_safety,
        "score_maintenance": score_maintenance,
        "score_management": score_management,
        "avg_component_score": latest["average"] if latest else None,
        "notice_served": any_notice,
        "conviction_count": conviction_count,
    }


# ── Proximity matching for salubrity inspections ─────────────────────────────

def match_salubrity_to_buildings(buildings, salubrity_cases, threshold_m=50):
    """
    Match salubrity inspection cases (no addresses) to buildings by
    proximity (within threshold_m meters).

    Returns dict: building_addr_key → list of matched salubrity cases.
    """
    if not salubrity_cases:
        return {}

    matched = defaultdict(list)
    match_count = 0

    for addr_key, bld in buildings.items():
        if bld["latitude"] is None:
            continue

        for case in salubrity_cases:
            dist = haversine_m(
                bld["latitude"], bld["longitude"],
                case["latitude"], case["longitude"]
            )
            if dist <= threshold_m:
                matched[addr_key].append(case)
                match_count += 1

    log.info(f"  Matched {match_count} salubrity cases to {len(matched)} buildings")
    return dict(matched)


def haversine_m(lat1, lng1, lat2, lng2):
    """Distance in meters between two lat/lng points."""
    R = 6371000  # Earth radius in meters
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ── Database operations ──────────────────────────────────────────────────────

def save_to_database(conn, buildings, convicted_by_addr, salubrity_matched):
    """Save parsed Montreal buildings to the NestScore database."""
    inserted = 0
    updated = 0
    now = datetime.now().isoformat()

    for addr_key, bld in buildings.items():
        bld_id = make_building_id(bld["address"])
        convictions = convicted_by_addr.get(addr_key, [])
        scores = calculate_nestscore(bld, convicted=convictions)

        # Street View URL
        photo_url = None
        if bld["latitude"] and bld["longitude"]:
            photo_url = build_street_view_url(bld["latitude"], bld["longitude"])

        # ── Insert/update buildings table ─────────────────────────────────
        existing = conn.execute("SELECT id FROM buildings WHERE id = ?", (bld_id,)).fetchone()

        violation_count = scores["conviction_count"]
        # Count non-conformities from matched salubrity cases
        sal_cases = salubrity_matched.get(addr_key, [])
        violation_count += sum(c.get("non_conformities", 0) for c in sal_cases)

        if existing:
            conn.execute("""
                UPDATE buildings SET
                    address = ?, city = ?, ward = ?,
                    unit_count = ?,
                    latitude = ?, longitude = ?,
                    nest_score = ?, score_updated = ?,
                    photo_url = ?
                WHERE id = ?
            """, (
                bld["address"], "Montreal", bld["arrondissement"],
                bld["unit_count"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
                bld_id,
            ))
            updated += 1
        else:
            conn.execute("""
                INSERT INTO buildings
                    (id, address, city, ward, unit_count,
                     latitude, longitude, nest_score, score_updated, photo_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id, bld["address"], "Montreal", bld["arrondissement"],
                bld["unit_count"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
            ))
            inserted += 1

        # ── Insert/update building_scores ─────────────────────────────────
        conn.execute("""
            INSERT OR REPLACE INTO building_scores
                (building_id, score_overall, score_safety, score_maintenance,
                 score_management, violation_count, fire_pass, elevator_issues,
                 last_calculated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bld_id, scores["score_overall"], scores["score_safety"],
            scores["score_maintenance"], scores["score_management"],
            violation_count,
            1,  # no fire data for Montreal
            0,  # no elevator data yet
            now,
        ))

        # ── Store inspections in rentsafe_evaluations table ───────────────
        # (Reusing this table since Montreal preventive inspections are similar)
        for insp in bld["inspections"]:
            year = None
            if insp["date"]:
                try:
                    year = int(insp["date"][:4])
                except (ValueError, IndexError):
                    pass

            conn.execute("""
                INSERT INTO rentsafe_evaluations
                    (building_id, eval_year, eval_score, category_scores, raw_address)
                VALUES (?, ?, ?, ?, ?)
            """, (
                bld_id,
                year,
                insp["average"],
                json.dumps({
                    "fondation": insp["scores"].get("fondation"),
                    "structure": insp["scores"].get("structure"),
                    "enveloppe": insp["scores"].get("enveloppe"),
                    "ouvertures": insp["scores"].get("ouvertures"),
                    "saillies": insp["scores"].get("saillies"),
                    "interieur": insp["scores"].get("interieur"),
                    "notice_served": insp["notice_served"],
                    "integral": insp["integral"],
                }),
                bld["address"],
            ))

        # ── Store convicted violations ────────────────────────────────────
        for conv in convictions:
            conn.execute("""
                INSERT INTO violations
                    (building_id, source, violation_type, description, severity,
                     issued_date, resolved_date, resolved, raw_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id,
                "montreal_condemned",
                conv.get("nature", "Bylaw Violation"),
                f"Condamné: {conv.get('nature', '')} — Amende: ${conv.get('fine', 'N/A')}",
                "critical",
                conv.get("infraction_date"),
                conv.get("judgment_date"),
                1,  # convicted = resolved through courts
                bld["address"],
            ))

        # ── Store matched salubrity non-conformities ──────────────────────
        for sal in sal_cases:
            if sal["non_conformities"] > 0:
                conn.execute("""
                    INSERT INTO violations
                        (building_id, source, violation_type, description, severity,
                         issued_date, resolved, raw_address)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    bld_id,
                    "montreal_salubrite",
                    "Non-conformité de salubrité",
                    f"{sal['non_conformities']} non-conformités, "
                    f"{sal['non_conforming_units'] or 0} logements non-conformes, "
                    f"taux de correction: {sal['correction_rate']:.0%}",
                    "major" if sal["non_conformities"] >= 10 else "minor",
                    sal["date"],
                    1 if sal["status"] == "Fermee" else 0,
                    bld["address"],
                ))

    conn.commit()
    return inserted, updated


# ── Export ────────────────────────────────────────────────────────────────────

def export_montreal_json(conn, output="montreal_export.json"):
    """Export Montreal buildings to JSON for Firestore seeding."""
    rows = conn.execute("""
        SELECT
            b.id, b.address, b.city, b.postal_code, b.ward,
            b.year_built, b.unit_count, b.management_co,
            b.latitude, b.longitude, b.nest_score,
            bs.score_safety, bs.score_maintenance, bs.score_management,
            bs.violation_count, bs.fire_pass, bs.elevator_issues,
            b.building_name, b.photo_url
        FROM buildings b
        LEFT JOIN building_scores bs ON b.id = bs.building_id
        WHERE b.city = 'Montreal'
        ORDER BY b.nest_score DESC
    """).fetchall()

    cols = [
        "id", "address", "city", "postal_code", "ward", "year_built", "unit_count",
        "management_co", "latitude", "longitude", "nest_score", "score_safety",
        "score_maintenance", "score_management", "violation_count", "fire_pass",
        "elevator_issues", "building_name", "photo_url"
    ]

    buildings = [dict(zip(cols, row)) for row in rows]

    with open(output, "w") as f:
        json.dump({
            "buildings": buildings,
            "city": "Montreal",
            "source": "Inspections préventives de salubrité (donnees.montreal.ca)",
            "exported_at": datetime.now().isoformat(),
        }, f, indent=2)

    log.info(f"  Exported {len(buildings)} Montreal buildings to {output}")
    return len(buildings)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║    NESTSCORE — Montreal Building Inspections Scraper  ║")
    log.info("║    Stoney Creek Property Maintenance Inc.              ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Connect to existing database
    conn = sqlite3.connect(DB_PATH)
    log.info(f"Connected to database: {DB_PATH}")

    # ── Clear previous Montreal data ──────────────────────────────────────
    log.info("Clearing previous Montreal data...")
    conn.execute("DELETE FROM violations WHERE source IN ('montreal_condemned', 'montreal_salubrite')")
    conn.execute("DELETE FROM rentsafe_evaluations WHERE building_id LIKE 'mtl_%'")
    conn.execute("DELETE FROM building_scores WHERE building_id LIKE 'mtl_%'")
    conn.execute("DELETE FROM buildings WHERE city = 'Montreal'")
    conn.commit()

    # ── Fetch data from Montreal open data portal ─────────────────────────

    # Dataset 1: Preventive inspections (primary — has addresses + scores)
    log.info("1. Fetching preventive inspections (primary dataset)...")
    try:
        prev_rows = fetch_csv(PREVENTIVE_CSV, "preventive inspections CSV")
    except Exception as e:
        log.warning(f"  CSV download failed ({e}), trying CKAN datastore API...")
        prev_records = fetch_ckan_datastore(PREVENTIVE_INSPECTIONS_RID, label="preventive inspections")
        prev_rows = prev_records

    buildings = parse_preventive_inspections(prev_rows)
    log.info(f"  Parsed {len(buildings)} unique buildings from preventive inspections")

    # Dataset 2: Convicted violators (supplementary — severe violations)
    log.info("2. Fetching convicted violators...")
    try:
        conv_rows = fetch_csv(CONVICTED_CSV, "convicted violators CSV")
    except Exception as e:
        log.warning(f"  CSV download failed ({e}), trying CKAN datastore API...")
        conv_records = fetch_ckan_datastore(CONVICTED_VIOLATORS_RID, label="convicted violators")
        conv_rows = conv_records

    convicted_by_addr = parse_convicted_violators(conv_rows)
    log.info(f"  Parsed {len(convicted_by_addr)} unique violator addresses")

    # Match convicted violators to buildings
    conv_matched = 0
    for addr_key in convicted_by_addr:
        if addr_key in buildings:
            conv_matched += 1
    log.info(f"  Matched {conv_matched} convicted addresses to inspected buildings")

    # Dataset 3: Salubrity inspections (supplementary — non-conformity counts)
    log.info("3. Fetching salubrity inspections...")
    try:
        sal_rows = fetch_csv(SALUBRITY_CSV, "salubrity inspections CSV")
    except Exception as e:
        log.warning(f"  CSV download failed ({e}), trying CKAN datastore API...")
        sal_records = fetch_ckan_datastore(SALUBRITY_INSPECTIONS_RID, label="salubrity inspections")
        sal_rows = sal_records

    salubrity_cases = parse_salubrity_inspections(sal_rows)
    log.info(f"  Parsed {len(salubrity_cases)} salubrity cases with coordinates")

    # Match salubrity cases to buildings by proximity
    salubrity_matched = match_salubrity_to_buildings(buildings, salubrity_cases)

    # 4. Calculate scores and save to database
    log.info("")
    log.info("Saving to database and calculating NestScores...")
    inserted, updated = save_to_database(conn, buildings, convicted_by_addr, salubrity_matched)
    log.info(f"  Inserted: {inserted} new buildings")
    log.info(f"  Updated: {updated} existing buildings")

    # 5. Export to JSON
    log.info("Exporting Montreal data...")
    count = export_montreal_json(conn)

    # 6. Print summary
    log.info("")
    log.info("━" * 56)
    log.info("  MONTREAL INSPECTION SCRAPE SUMMARY")
    log.info("━" * 56)

    stats = conn.execute("""
        SELECT
            COUNT(*) as total,
            AVG(nest_score) as avg_score,
            MIN(nest_score) as min_score,
            MAX(nest_score) as max_score,
            SUM(CASE WHEN latitude IS NOT NULL THEN 1 ELSE 0 END) as with_coords
        FROM buildings WHERE city = 'Montreal'
    """).fetchone()

    log.info(f"  Total Montreal buildings:     {stats[0]}")
    log.info(f"  With coordinates:             {stats[4]}")
    log.info(f"  Average NestScore:            {stats[1]:.2f}")
    log.info(f"  Score range:                  {stats[2]:.2f} — {stats[3]:.2f}")

    # Score distribution
    dist = conn.execute("""
        SELECT
            CASE
                WHEN nest_score >= 9 THEN '9-10 (Excellent)'
                WHEN nest_score >= 8 THEN '8-9  (Great)'
                WHEN nest_score >= 7 THEN '7-8  (Good)'
                WHEN nest_score >= 6 THEN '6-7  (Fair)'
                ELSE '< 6  (Poor)'
            END as tier,
            COUNT(*) as cnt
        FROM buildings WHERE city = 'Montreal'
        GROUP BY tier ORDER BY tier DESC
    """).fetchall()

    log.info("")
    log.info("  Score distribution:")
    for tier, cnt in dist:
        bar = "#" * min(cnt, 80)
        log.info(f"    {tier:20s}  {cnt:4d}  {bar}")

    # Borough distribution
    log.info("")
    log.info("  Top boroughs:")
    for row in conn.execute("""
        SELECT ward, COUNT(*), ROUND(AVG(nest_score), 2)
        FROM buildings WHERE city = 'Montreal'
        GROUP BY ward ORDER BY COUNT(*) DESC LIMIT 10
    """).fetchall():
        log.info(f"    {row[0]:35s}  {row[1]:4d} buildings  avg {row[2]}")

    # Top/bottom
    log.info("")
    log.info("  Top 5 buildings:")
    for row in conn.execute("""
        SELECT address, nest_score FROM buildings
        WHERE city = 'Montreal' ORDER BY nest_score DESC LIMIT 5
    """).fetchall():
        log.info(f"    {row[1]:5.2f}  {row[0]}")

    log.info("")
    log.info("  Bottom 5 buildings:")
    for row in conn.execute("""
        SELECT address, nest_score FROM buildings
        WHERE city = 'Montreal' ORDER BY nest_score ASC LIMIT 5
    """).fetchall():
        log.info(f"    {row[1]:5.2f}  {row[0]}")

    log.info("")
    log.info("━" * 56)
    total_count = conn.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]
    toronto_count = conn.execute("SELECT COUNT(*) FROM buildings WHERE city = 'Toronto'").fetchone()[0]
    miss_count = conn.execute("SELECT COUNT(*) FROM buildings WHERE city = 'Mississauga'").fetchone()[0]
    mtl_count = conn.execute("SELECT COUNT(*) FROM buildings WHERE city = 'Montreal'").fetchone()[0]
    log.info(f"  Combined database: {total_count} total buildings")
    log.info(f"    Toronto:      {toronto_count}")
    log.info(f"    Mississauga:  {miss_count}")
    log.info(f"    Montreal:     {mtl_count}")
    log.info("━" * 56)

    # Log the scrape
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status)
        VALUES (?, ?, ?, ?)
    """, ("montreal_inspections", len(prev_rows), len(buildings), "success"))
    conn.commit()

    conn.close()
    log.info("Done!")


if __name__ == "__main__":
    main()
