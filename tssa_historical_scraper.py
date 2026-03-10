"""
NestScore — TSSA Historical Elevator Data Integration
=======================================================
Ingests TSSA historical open data CSVs to enrich NestScore buildings
with elevator information:

  1. tssa_installed_elevators.csv — 46,936 devices across 24,028 buildings
     → Elevator count, device status (Active/Shutdown), device type
  2. tssa_inspections.csv — 238,566 inspection records
     → Pass/Fail/Shutdown outcomes per building

Data snapshot: January 2011 — December 2016 (TSSA one-time export).
Combined with live 2022+ outage data from tssa_scraper.py.

Run:
    python3 tssa_historical_scraper.py

Author: NestScore / Stoney Creek Property Maintenance Inc.
"""

import csv
import json
import re
import sqlite3
import logging
from collections import defaultdict, Counter
from datetime import datetime

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("tssa_historical.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"

INSTALLED_CSV = "tssa_installed_elevators.csv"
INSPECTIONS_CSV = "tssa_inspections.csv"


# ── Address parsing ──────────────────────────────────────────────────────────

def parse_tssa_location(location):
    """
    Parse TSSA location format.

    Input:  "111 WELLESLEY ST W  TORONTO M7A 1A2 ON CA"
    Output: {
        "street": "111 WELLESLEY ST W",
        "city": "TORONTO",
        "postal_code": "M7A 1A2",
    }
    """
    if not location:
        return None

    loc = location.strip().upper()

    # Remove trailing country code
    loc = re.sub(r'\s+CA\s*$', '', loc)

    # Remove trailing province code
    loc = re.sub(r'\s+ON\s*$', '', loc)

    # Extract postal code
    postal_match = re.search(r'([A-Z]\d[A-Z])\s*(\d[A-Z]\d)', loc)
    postal_code = ""
    if postal_match:
        postal_code = f"{postal_match.group(1)} {postal_match.group(2)}"
        # Remove postal from string
        loc = loc[:postal_match.start()].strip() + " " + loc[postal_match.end():].strip()
        loc = loc.strip()

    # Now we have something like "111 WELLESLEY ST W  TORONTO"
    # City name is typically the last word(s) before province was stripped
    # Split on double-space (TSSA uses "  " to separate street from city)
    double_split = re.split(r'\s{2,}', loc)

    if len(double_split) >= 2:
        street = double_split[0].strip()
        city = double_split[-1].strip()
    else:
        # Single-space format — try to detect city by known names
        street, city = extract_city_from_address(loc)

    return {
        "street": street,
        "city": city,
        "postal_code": postal_code,
    }


# Known Ontario city names for matching
KNOWN_CITIES = {
    "TORONTO", "SCARBOROUGH", "ETOBICOKE", "NORTH YORK", "EAST YORK",
    "MISSISSAUGA", "BRAMPTON", "OAKVILLE", "BURLINGTON", "HAMILTON",
    "OTTAWA", "LONDON", "KITCHENER", "WATERLOO", "WINDSOR",
    "MARKHAM", "RICHMOND HILL", "VAUGHAN", "NEWMARKET", "AURORA",
    "OSHAWA", "WHITBY", "AJAX", "PICKERING", "BARRIE",
    "GUELPH", "CAMBRIDGE", "BRANTFORD", "ST CATHARINES", "NIAGARA FALLS",
    "WELLAND", "THUNDER BAY", "SUDBURY", "SAULT STE MARIE",
    "KINGSTON", "PETERBOROUGH", "BELLEVILLE", "SARNIA",
    "NEPEAN", "KANATA", "GLOUCESTER", "ORLEANS",
}


def extract_city_from_address(loc):
    """Extract city name from the end of a TSSA address string."""
    # Try each known city (longest first to match "NORTH YORK" before "YORK")
    for city in sorted(KNOWN_CITIES, key=len, reverse=True):
        if loc.endswith(f" {city}"):
            street = loc[:-(len(city) + 1)].strip()
            return street, city

    # Fallback: assume last word is city
    parts = loc.rsplit(None, 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return loc, ""


def normalize_for_matching(street):
    """Normalize a street address for matching against nestscore.db."""
    s = street.upper().strip()
    s = re.sub(r'\s+', ' ', s)
    # Remove unit/suite numbers
    s = re.sub(r'\s*(UNIT|SUITE|APT|#)\s*\d+\w*', '', s)
    # Standard abbreviations
    s = re.sub(r'\bSTREET\b', 'ST', s)
    s = re.sub(r'\bAVENUE\b', 'AVE', s)
    s = re.sub(r'\bBOULEVARD\b', 'BLVD', s)
    s = re.sub(r'\bDRIVE\b', 'DR', s)
    s = re.sub(r'\bROAD\b', 'RD', s)
    s = re.sub(r'\bCRESCENT\b', 'CRES', s)
    s = re.sub(r'\bCOURT\b', 'CT', s)
    s = re.sub(r'\bPLACE\b', 'PL', s)
    s = re.sub(r'\bNORTH\b', 'N', s)
    s = re.sub(r'\bSOUTH\b', 'S', s)
    s = re.sub(r'\bEAST\b', 'E', s)
    s = re.sub(r'\bWEST\b', 'W', s)
    return s.strip()


def extract_fuzzy_key(normalized_address):
    """Extract fuzzy matching key (civic number + core street name)."""
    parts = normalized_address.split()
    if len(parts) < 2 or not parts[0][0].isdigit():
        return None

    number = parts[0]
    suffixes = {'ST', 'AVE', 'BLVD', 'DR', 'RD', 'CRES', 'CT', 'PL', 'CRT',
                'CIR', 'WAY', 'TR', 'TERR', 'LANE', 'LN', 'PKWY', 'GDNS',
                'GRV', 'GATE', 'MEWS', 'HTS', 'HLLW', 'PATH', 'SQ', 'WALK'}
    directionals = {'N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'}

    street_words = [p for p in parts[1:] if p not in suffixes and p not in directionals]
    if not street_words:
        street_words = parts[1:2]

    return f"{number}_{'_'.join(street_words)}"


# ── Data loading ─────────────────────────────────────────────────────────────

def load_installed_elevators():
    """Load and group installed elevator data by building location."""
    log.info(f"Loading {INSTALLED_CSV}...")

    with open(INSTALLED_CSV, 'r', encoding='latin-1') as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    log.info(f"  Total device records: {len(rows):,}")

    # Group by location
    buildings = defaultdict(lambda: {
        "location_raw": "",
        "parsed": None,
        "devices": [],
        "owners": set(),
    })

    for r in rows:
        loc = (r.get("Location of Device") or "").strip()
        if not loc:
            continue

        loc_key = loc.upper()
        bld = buildings[loc_key]
        bld["location_raw"] = loc

        if bld["parsed"] is None:
            bld["parsed"] = parse_tssa_location(loc)

        bld["devices"].append({
            "device_number": r.get("Elevating devices number", ""),
            "device_type": r.get("Device Type", ""),
            "status": r.get("DeviceStatus", "").strip(),
        })

        owner = (r.get("Owner Name") or "").strip()
        if owner:
            bld["owners"].add(owner)

    log.info(f"  Unique building locations: {len(buildings):,}")
    return dict(buildings)


def load_inspections():
    """Load inspection records grouped by device number."""
    log.info(f"Loading {INSPECTIONS_CSV}...")

    with open(INSPECTIONS_CSV, 'r', encoding='latin-1') as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    log.info(f"  Total inspection records: {len(rows):,}")

    # Group by device number for matching to buildings
    by_device = defaultdict(list)
    for r in rows:
        dev_num = (r.get("Elevating Devices Number") or "").strip()
        if not dev_num:
            continue

        outcome = (r.get("Inspection Outcome") or "").strip()
        by_device[dev_num].append({
            "outcome": outcome,
            "type": (r.get("Inspection Type") or "").strip(),
            "date": r.get("Latest_INSPECTION_Date", ""),
            "location": (r.get("Inspection Location") or "").strip(),
        })

    log.info(f"  Unique devices with inspections: {len(by_device):,}")
    return dict(by_device)


# ── Building matching ────────────────────────────────────────────────────────

def build_matching_indices(conn):
    """Build address matching indices from existing NestScore buildings."""
    existing = conn.execute("""
        SELECT id, address, city, postal_code FROM buildings
    """).fetchall()

    exact_index = {}
    fuzzy_index = {}

    for bld_id, address, city, postal_code in existing:
        norm = normalize_for_matching(address)
        exact_index[norm] = bld_id

        fk = extract_fuzzy_key(norm)
        if fk and fk not in fuzzy_index:
            fuzzy_index[fk] = bld_id

    return exact_index, fuzzy_index


def match_building(parsed, exact_index, fuzzy_index):
    """Try to match a TSSA building to an existing NestScore building."""
    if not parsed or not parsed.get("street"):
        return None

    norm = normalize_for_matching(parsed["street"])

    # Exact match
    match = exact_index.get(norm)
    if match:
        return match

    # Fuzzy match
    fk = extract_fuzzy_key(norm)
    if fk:
        match = fuzzy_index.get(fk)
        if match:
            return match

    return None


# ── Scoring ──────────────────────────────────────────────────────────────────

def compute_elevator_metrics(building, inspections_by_device):
    """
    Compute elevator-related metrics for a building.

    Returns dict with:
      - total_elevators: count of all devices
      - active_elevators: count of active devices
      - tssa_shutdowns: count of TSSA-mandated shutdowns
      - customer_shutdowns: count of customer-initiated shutdowns
      - inspection_fails: count of failed inspections
      - inspection_shutdowns: count of inspection-triggered shutdowns
    """
    devices = building["devices"]

    total = len(devices)
    active = sum(1 for d in devices if d["status"] == "Active")
    tssa_shutdown = sum(1 for d in devices if d["status"] == "TSSA Shutdown")
    cust_shutdown = sum(1 for d in devices if d["status"] == "Customer Shutdown")
    inactive = sum(1 for d in devices if d["status"] == "Inactive")

    # Aggregate inspection outcomes for this building's devices
    insp_fails = 0
    insp_shutdowns = 0
    insp_total = 0

    for d in devices:
        dev_inspections = inspections_by_device.get(d["device_number"], [])
        for insp in dev_inspections:
            insp_total += 1
            outcome = insp["outcome"].lower()
            if "fail" in outcome:
                insp_fails += 1
            if "shutdown" in outcome or "shut down" in outcome:
                insp_shutdowns += 1

    return {
        "total_elevators": total,
        "active_elevators": active,
        "tssa_shutdowns": tssa_shutdown,
        "customer_shutdowns": cust_shutdown,
        "inactive": inactive,
        "inspection_fails": insp_fails,
        "inspection_shutdowns": insp_shutdowns,
        "inspection_total": insp_total,
    }


def calculate_elevator_deduction(metrics):
    """
    Calculate NestScore deduction based on elevator metrics.

    Deductions:
      TSSA shutdown: -0.75 each (max -1.5)
      Inspection fail: -0.10 each (max -0.5)
      Inspection shutdown: -0.25 each (max -0.75)
      All devices inactive/shutdown: -1.0

    Max total deduction: -2.0
    """
    deduction = 0.0

    deduction += min(metrics["tssa_shutdowns"] * 0.75, 1.5)
    deduction += min(metrics["inspection_fails"] * 0.10, 0.5)
    deduction += min(metrics["inspection_shutdowns"] * 0.25, 0.75)

    # All elevators non-functional
    if metrics["total_elevators"] > 0 and metrics["active_elevators"] == 0:
        deduction += 1.0

    return min(deduction, 2.0)


# ── Database operations ──────────────────────────────────────────────────────

def save_elevator_data(conn, tssa_buildings, inspections_by_device, exact_index, fuzzy_index):
    """Match TSSA buildings to NestScore DB and update elevator metrics."""
    matched = 0
    updated = 0
    now = datetime.now().isoformat()

    # Track elevator counts for all matched buildings
    elevator_data = []

    for loc_key, bld in tssa_buildings.items():
        parsed = bld["parsed"]
        bld_id = match_building(parsed, exact_index, fuzzy_index)

        if not bld_id:
            continue

        matched += 1
        metrics = compute_elevator_metrics(bld, inspections_by_device)
        deduction = calculate_elevator_deduction(metrics)

        elevator_data.append({
            "building_id": bld_id,
            "metrics": metrics,
            "deduction": deduction,
            "owner": list(bld["owners"])[:1],  # First owner
        })

        # Update building_scores with elevator info
        existing_score = conn.execute("""
            SELECT score_overall, elevator_issues FROM building_scores
            WHERE building_id = ?
        """, (bld_id,)).fetchone()

        if existing_score:
            # Only update if we have new information
            old_issues = existing_score[1] or 0
            new_issues = metrics["tssa_shutdowns"] + metrics["inspection_shutdowns"]

            # Keep the higher of existing (from live outage data) or historical
            final_issues = max(old_issues, new_issues)

            if final_issues != old_issues:
                # Recalculate score
                base_score = existing_score[0]
                # Remove old elevator deduction, apply new one
                old_deduction = min(old_issues * 0.50, 1.5)
                score_without_elevator = base_score + old_deduction
                new_score = round(max(1.0, score_without_elevator - deduction), 2)

                conn.execute("""
                    UPDATE building_scores
                    SET elevator_issues = ?, score_overall = ?, last_calculated = ?
                    WHERE building_id = ?
                """, (final_issues, new_score, now, bld_id))

                conn.execute("""
                    UPDATE buildings SET nest_score = ? WHERE id = ?
                """, (new_score, bld_id))

                updated += 1

    conn.commit()
    return matched, updated, elevator_data


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║  NESTSCORE — TSSA Historical Elevator Integration    ║")
    log.info("║  46,936 devices • 238,566 inspections                ║")
    log.info("║  Stoney Creek Property Maintenance Inc.              ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Load TSSA data
    tssa_buildings = load_installed_elevators()
    inspections_by_device = load_inspections()

    # 2. Connect to database
    conn = sqlite3.connect(DB_PATH)
    log.info(f"Connected to database: {DB_PATH}")

    # 3. Build matching indices
    log.info("Building address matching indices...")
    exact_index, fuzzy_index = build_matching_indices(conn)
    log.info(f"  Exact index: {len(exact_index):,} entries")
    log.info(f"  Fuzzy index: {len(fuzzy_index):,} entries")

    # 4. Match and update
    log.info("")
    log.info("Matching TSSA buildings to NestScore database...")
    matched, updated, elevator_data = save_elevator_data(
        conn, tssa_buildings, inspections_by_device, exact_index, fuzzy_index
    )

    # 5. Summary statistics
    log.info("")
    log.info("━" * 60)
    log.info("  TSSA HISTORICAL ELEVATOR DATA — SUMMARY")
    log.info("━" * 60)
    log.info(f"  TSSA building locations:      {len(tssa_buildings):,}")
    log.info(f"  Matched to NestScore DB:      {matched:,}")
    log.info(f"  Buildings score-updated:       {updated:,}")
    log.info(f"  Match rate:                   {matched/len(tssa_buildings)*100:.1f}%")

    # Elevator counts for matched buildings
    if elevator_data:
        total_elevators = sum(d["metrics"]["total_elevators"] for d in elevator_data)
        active_elevators = sum(d["metrics"]["active_elevators"] for d in elevator_data)
        total_shutdowns = sum(d["metrics"]["tssa_shutdowns"] for d in elevator_data)
        total_fails = sum(d["metrics"]["inspection_fails"] for d in elevator_data)

        log.info("")
        log.info(f"  Total elevators (matched):    {total_elevators:,}")
        log.info(f"  Active elevators:             {active_elevators:,}")
        log.info(f"  TSSA shutdowns:               {total_shutdowns:,}")
        log.info(f"  Inspection fails:             {total_fails:,}")

        # Distribution of elevator counts
        elev_counts = Counter()
        for d in elevator_data:
            n = d["metrics"]["total_elevators"]
            if n >= 10:
                elev_counts["10+"] += 1
            elif n >= 5:
                elev_counts["5-9"] += 1
            elif n >= 3:
                elev_counts["3-4"] += 1
            elif n >= 2:
                elev_counts["2"] += 1
            else:
                elev_counts["1"] += 1

        log.info("")
        log.info("  Elevator count distribution (matched buildings):")
        for bucket in ["1", "2", "3-4", "5-9", "10+"]:
            cnt = elev_counts.get(bucket, 0)
            bar = "#" * min(cnt // 5, 60)
            log.info(f"    {bucket:5s} elevators:  {cnt:4d}  {bar}")

        # Top buildings by elevator count
        top_by_elevators = sorted(elevator_data, key=lambda d: d["metrics"]["total_elevators"], reverse=True)[:10]
        log.info("")
        log.info("  Top buildings by elevator count:")
        for d in top_by_elevators:
            bld_addr = conn.execute(
                "SELECT address, city FROM buildings WHERE id = ?", (d["building_id"],)
            ).fetchone()
            if bld_addr:
                log.info(f"    {d['metrics']['total_elevators']:3d} elevators  {bld_addr[0][:45]}, {bld_addr[1]}")

        # Buildings with TSSA shutdowns
        shutdown_blds = [d for d in elevator_data if d["metrics"]["tssa_shutdowns"] > 0]
        if shutdown_blds:
            log.info("")
            log.info(f"  Buildings with TSSA-mandated shutdowns: {len(shutdown_blds)}")
            for d in sorted(shutdown_blds, key=lambda d: d["metrics"]["tssa_shutdowns"], reverse=True)[:5]:
                bld_addr = conn.execute(
                    "SELECT address, city FROM buildings WHERE id = ?", (d["building_id"],)
                ).fetchone()
                if bld_addr:
                    log.info(
                        f"    {d['metrics']['tssa_shutdowns']} shutdowns  "
                        f"{bld_addr[0][:45]}, {bld_addr[1]}"
                    )

    # City breakdown of matches
    log.info("")
    log.info("  Matches by city:")
    city_matches = Counter()
    for d in elevator_data:
        city = conn.execute("SELECT city FROM buildings WHERE id = ?", (d["building_id"],)).fetchone()
        if city:
            city_matches[city[0]] += 1
    for city, cnt in city_matches.most_common():
        log.info(f"    {city:15s}  {cnt:,}")

    log.info("")
    log.info("━" * 60)

    # Overall database stats
    total = conn.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]
    log.info(f"  Total buildings in database: {total:,}")
    log.info("━" * 60)

    # Log the scrape
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status)
        VALUES (?, ?, ?, ?)
    """, ("tssa_historical", len(tssa_buildings), matched, "success"))
    conn.commit()

    conn.close()
    log.info("Done!")


if __name__ == "__main__":
    main()
