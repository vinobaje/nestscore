"""
NestScore — Mississauga MARC Building Evaluations Scraper
==========================================================
Pulls rental building evaluation data from Mississauga's MARC program
(Mississauga Apartment Rental Compliance) via ArcGIS Open Data API.

Data source:
  ArcGIS FeatureServer — Rental Standards Building Evaluations
  https://data.mississauga.ca/maps/mississauga::marc-building-evaluations

What we get:
  - 364 unique buildings (as of March 2026)
  - MARC evaluation scores (0-100%)
  - Enforcement actions (Property Standards Orders, Notices of Contravention)
  - Building coordinates (lat/lng)
  - Unit counts, postal codes, ward, registration status
  - Links to PDF evaluation reports

Run:
    python3 mississauga_scraper.py

Author: NestScore / Stoney Creek Property Maintenance Inc.
"""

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
        logging.FileHandler("mississauga_scraper.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"

MARC_API = (
    "https://services6.arcgis.com/hM5ymMLbxIyWTjn2/arcgis/rest/services/"
    "Rental_Standards_Building_Evaluations/FeatureServer/0"
)

# Google Maps API key for Street View URLs (same key as Toronto buildings)
GOOGLE_MAPS_KEY = "AIzaSyBbIfKpcp_LXcE9u7L0_oSl3S3_c9y3HHY"

# ── Coordinate conversion ────────────────────────────────────────────────────

def web_mercator_to_wgs84(x, y):
    """Convert Web Mercator (EPSG:3857) to WGS84 (EPSG:4326) lat/lng."""
    lng = (x / 20037508.34) * 180.0
    lat = (y / 20037508.34) * 180.0
    lat = 180.0 / math.pi * (2.0 * math.atan(math.exp(lat * math.pi / 180.0)) - math.pi / 2.0)
    return round(lat, 6), round(lng, 6)


# ── Address normalization ────────────────────────────────────────────────────

def normalize_address(address):
    """Normalize an address string for consistent matching."""
    addr = address.upper().strip()
    addr = re.sub(r'\s+', ' ', addr)
    return addr


def make_building_id(address, city="mississauga"):
    """Create a consistent building ID from address + city prefix."""
    normalized = normalize_address(address).lower()
    slug = re.sub(r'[^a-z0-9]+', '_', normalized).strip('_')[:70]
    return f"miss_{slug}"


def build_street_view_url(lat, lng):
    """Build a Google Street View Static API URL."""
    return (
        f"https://maps.googleapis.com/maps/api/streetview"
        f"?size=600x400&location={lat},{lng}&key={GOOGLE_MAPS_KEY}"
    )


# ── ArcGIS API fetching ─────────────────────────────────────────────────────

def fetch_all_features():
    """Fetch all features from the MARC ArcGIS FeatureServer."""
    all_features = []
    offset = 0
    batch_size = 1000

    while True:
        url = (
            f"{MARC_API}/query?where=1%3D1&outFields=*&returnGeometry=true"
            f"&resultOffset={offset}&resultRecordCount={batch_size}&f=json"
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

        features = data.get("features", [])
        if not features:
            break

        all_features.extend(features)
        log.info(f"  Fetched {len(all_features)} records...")

        if not data.get("exceededTransferLimit", False):
            break
        offset += len(features)

    return all_features


# ── Data parsing ─────────────────────────────────────────────────────────────

def parse_score(score_raw):
    """Parse MARC score from various formats ('78%', '60', None)."""
    if not score_raw:
        return None
    score_str = str(score_raw).replace('%', '').strip()
    try:
        return float(score_str)
    except (ValueError, TypeError):
        return None


def extract_report_url(html):
    """Extract URL from HTML anchor tag in REPORTLINK field."""
    if not html:
        return None
    match = re.search(r'href="([^"]+)"', str(html))
    return match.group(1) if match else None


def group_by_building(features):
    """
    Group ArcGIS features by unique building address.

    The MARC dataset has multiple rows per building:
    - One row for 'Score Rating'
    - Additional rows for enforcement actions (Orders, Notices, etc.)

    We group these into a single building record.
    """
    buildings = defaultdict(lambda: {
        "address": None,
        "postal_code": None,
        "city": None,
        "ward": None,
        "zone": None,
        "unit_count": None,
        "reg_no": None,
        "reg_status": None,
        "building_type": None,
        "latitude": None,
        "longitude": None,
        "evaluations": [],   # list of {date, score, type, report_url}
        "enforcement": [],   # list of {date, action}
    })

    for feat in features:
        a = feat["attributes"]
        g = feat.get("geometry", {})
        addr = normalize_address(a.get("ADDRESS", ""))
        if not addr:
            continue

        bld = buildings[addr]

        # Set building info (same for all rows of same address)
        bld["address"] = addr
        bld["postal_code"] = a.get("CAPOSTCODE")
        bld["city"] = a.get("CACITY", "MISSISSAUGA")
        bld["ward"] = a.get("WARD")
        bld["zone"] = a.get("ZONE")
        bld["unit_count"] = a.get("RENTALCNT")
        bld["reg_no"] = a.get("REGNO")
        bld["reg_status"] = a.get("REGSTATUS")
        bld["building_type"] = a.get("DESCRIPT")

        # Convert coordinates
        if g.get("x") and g.get("y") and bld["latitude"] is None:
            lat, lng = web_mercator_to_wgs84(g["x"], g["y"])
            bld["latitude"] = lat
            bld["longitude"] = lng

        # Parse inspection/enforcement data
        insp_date = a.get("INSPDTTM", "")
        insp_type = a.get("INSPTYPE", "")
        score = parse_score(a.get("SCORE"))
        enforcement = a.get("LOGDESCRIPT", "")
        report_url = extract_report_url(a.get("REPORTLINK"))

        if score is not None:
            bld["evaluations"].append({
                "date": insp_date,
                "score": score,
                "type": insp_type,
                "report_url": report_url,
            })
        elif enforcement and enforcement != "Score Rating":
            bld["enforcement"].append({
                "date": insp_date,
                "action": enforcement,
            })

    return dict(buildings)


# ── NestScore calculation ────────────────────────────────────────────────────

def calculate_nestscore(building):
    """
    Calculate NestScore for a Mississauga building based on MARC data.

    Scoring (adapted for MARC data):
    ──────────────────────────────────────────────────
    Base score:                             7.5 / 10.0

    MARC evaluation score mapping:
      MARC >= 90%:                         +1.00
      MARC 80-89%:                         +0.50
      MARC 70-79%:                          0.00  (neutral)
      MARC 60-69%:                         -0.50
      MARC 50-59%:                         -1.00
      MARC < 50%:                          -1.50

    Enforcement actions (last evaluation):
      Property Standards Order:            -0.50 each (max -1.5)
      Notice of Contravention:             -0.30 each (max -0.9)
      Provincial Offence Notice:           -1.00

    Zero enforcement actions bonus:         +0.50

    All scores clamped to [1.0, 10.0]
    ──────────────────────────────────────────────────
    """
    score = 7.5

    # ── MARC evaluation score ──────────────────────────────────────────────
    # Use the most recent evaluation
    evals = sorted(building["evaluations"], key=lambda e: e["date"] or "", reverse=True)
    marc_score = evals[0]["score"] if evals else None

    if marc_score is not None:
        if marc_score >= 90:
            score += 1.00
        elif marc_score >= 80:
            score += 0.50
        elif marc_score >= 70:
            pass  # neutral
        elif marc_score >= 60:
            score -= 0.50
        elif marc_score >= 50:
            score -= 1.00
        else:
            score -= 1.50

    # ── Enforcement actions ────────────────────────────────────────────────
    pso_count = sum(1 for e in building["enforcement"] if "Property Standards Order" in e["action"])
    noc_count = sum(1 for e in building["enforcement"] if "Notice of Contravention" in e["action"])
    pon_count = sum(1 for e in building["enforcement"] if "Provincial Offence" in e["action"])

    score -= min(pso_count * 0.50, 1.5)
    score -= min(noc_count * 0.30, 0.9)
    score -= pon_count * 1.00

    # ── Clean record bonus ─────────────────────────────────────────────────
    if not building["enforcement"]:
        score += 0.50

    # ── Clamp ──────────────────────────────────────────────────────────────
    score = round(max(1.0, min(10.0, score)), 2)

    # ── Sub-scores ─────────────────────────────────────────────────────────
    # Safety: based on enforcement severity
    score_safety = round(max(1.0, 10.0 - pso_count * 1.5 - pon_count * 2.0), 2)

    # Maintenance: based on MARC evaluation score
    if marc_score is not None:
        score_maintenance = round(max(1.0, min(10.0, marc_score / 10.0)), 2)
    else:
        score_maintenance = 7.5

    # Management: based on enforcement history
    score_management = round(max(1.0, 10.0 - pso_count * 0.8 - noc_count * 0.5), 2)

    return {
        "score_overall": score,
        "score_safety": score_safety,
        "score_maintenance": score_maintenance,
        "score_management": score_management,
        "marc_score": marc_score,
        "pso_count": pso_count,
        "noc_count": noc_count,
    }


# ── Database operations ──────────────────────────────────────────────────────

def save_to_database(conn, buildings):
    """Save parsed Mississauga buildings to the existing NestScore database."""
    inserted = 0
    updated = 0
    now = datetime.now().isoformat()

    for addr, bld in buildings.items():
        bld_id = make_building_id(addr)
        scores = calculate_nestscore(bld)

        # Street View URL
        photo_url = None
        if bld["latitude"] and bld["longitude"]:
            photo_url = build_street_view_url(bld["latitude"], bld["longitude"])

        # ── Insert/update buildings table ──────────────────────────────────
        existing = conn.execute("SELECT id FROM buildings WHERE id = ?", (bld_id,)).fetchone()

        if existing:
            conn.execute("""
                UPDATE buildings SET
                    address = ?, city = ?, postal_code = ?, ward = ?,
                    unit_count = ?, property_type = ?,
                    latitude = ?, longitude = ?,
                    nest_score = ?, score_updated = ?,
                    photo_url = ?
                WHERE id = ?
            """, (
                bld["address"], "Mississauga", bld["postal_code"], bld["ward"],
                bld["unit_count"], bld["building_type"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
                bld_id,
            ))
            updated += 1
        else:
            conn.execute("""
                INSERT INTO buildings
                    (id, address, city, postal_code, ward, unit_count, property_type,
                     latitude, longitude, nest_score, score_updated, photo_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id, bld["address"], "Mississauga", bld["postal_code"], bld["ward"],
                bld["unit_count"], bld["building_type"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
            ))
            inserted += 1

        # ── Insert/update building_scores ──────────────────────────────────
        conn.execute("""
            INSERT OR REPLACE INTO building_scores
                (building_id, score_overall, score_safety, score_maintenance,
                 score_management, violation_count, fire_pass, elevator_issues,
                 last_calculated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bld_id, scores["score_overall"], scores["score_safety"],
            scores["score_maintenance"], scores["score_management"],
            scores["pso_count"] + scores["noc_count"],  # enforcement actions as "violations"
            1,  # no fire data for Mississauga yet
            0,  # no elevator data yet
            now,
        ))

        # ── Store MARC evaluations as rentsafe_evaluations ─────────────────
        # (Reusing the table since MARC is Mississauga's equivalent of RentSafe)
        for ev in bld["evaluations"]:
            year = None
            if ev["date"]:
                try:
                    year = int(ev["date"][:4])
                except (ValueError, IndexError):
                    pass

            conn.execute("""
                INSERT INTO rentsafe_evaluations
                    (building_id, eval_year, eval_score, category_scores, raw_address)
                VALUES (?, ?, ?, ?, ?)
            """, (
                bld_id,
                year,
                ev["score"],
                json.dumps({"type": ev["type"], "report_url": ev.get("report_url")}),
                bld["address"],
            ))

        # ── Store enforcement actions as violations ────────────────────────
        for enf in bld["enforcement"]:
            severity = "major"
            if "Provincial Offence" in enf["action"]:
                severity = "critical"
            elif "Notice of Contravention" in enf["action"]:
                severity = "minor"

            conn.execute("""
                INSERT INTO violations
                    (building_id, source, violation_type, description, severity,
                     issued_date, resolved, raw_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id, "mississauga_marc",
                enf["action"],
                f"MARC Enforcement: {enf['action']}",
                severity,
                enf["date"],
                0,  # enforcement actions are active/unresolved
                bld["address"],
            ))

    conn.commit()
    return inserted, updated


# ── Export ────────────────────────────────────────────────────────────────────

def export_mississauga_json(conn, output="mississauga_export.json"):
    """Export Mississauga buildings to JSON for Firestore seeding."""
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
        WHERE b.city = 'Mississauga'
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
            "city": "Mississauga",
            "source": "MARC Building Evaluations (ArcGIS)",
            "exported_at": datetime.now().isoformat(),
        }, f, indent=2)

    log.info(f"  Exported {len(buildings)} Mississauga buildings to {output}")
    return len(buildings)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║    NESTSCORE — Mississauga MARC Data Scraper         ║")
    log.info("║    Stoney Creek Property Maintenance Inc.            ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Connect to existing database
    conn = sqlite3.connect(DB_PATH)
    log.info(f"Connected to database: {DB_PATH}")

    # 2. Fetch all MARC data from ArcGIS
    log.info("Fetching MARC Building Evaluations from ArcGIS...")
    features = fetch_all_features()
    log.info(f"  Total records fetched: {len(features)}")

    # 3. Group by unique building
    buildings = group_by_building(features)
    log.info(f"  Unique buildings: {len(buildings)}")

    # Count buildings with scores
    scored = sum(1 for b in buildings.values() if b["evaluations"])
    log.info(f"  Buildings with evaluation scores: {scored}")

    # 4. Calculate scores and save to database
    log.info("Saving to database and calculating NestScores...")
    inserted, updated = save_to_database(conn, buildings)
    log.info(f"  Inserted: {inserted} new buildings")
    log.info(f"  Updated: {updated} existing buildings")

    # 5. Export to JSON
    log.info("Exporting Mississauga data...")
    count = export_mississauga_json(conn)

    # 6. Print summary
    log.info("")
    log.info("━" * 56)
    log.info("  MISSISSAUGA MARC SCRAPE SUMMARY")
    log.info("━" * 56)

    stats = conn.execute("""
        SELECT
            COUNT(*) as total,
            AVG(nest_score) as avg_score,
            MIN(nest_score) as min_score,
            MAX(nest_score) as max_score,
            SUM(CASE WHEN latitude IS NOT NULL THEN 1 ELSE 0 END) as with_coords
        FROM buildings WHERE city = 'Mississauga'
    """).fetchone()

    log.info(f"  Total Mississauga buildings:  {stats[0]}")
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
        FROM buildings WHERE city = 'Mississauga'
        GROUP BY tier ORDER BY tier DESC
    """).fetchall()

    log.info("")
    log.info("  Score distribution:")
    for tier, cnt in dist:
        bar = "#" * cnt
        log.info(f"    {tier:20s}  {cnt:3d}  {bar}")

    # Top and bottom buildings
    log.info("")
    log.info("  Top 5 buildings:")
    for row in conn.execute("""
        SELECT address, nest_score FROM buildings
        WHERE city = 'Mississauga' ORDER BY nest_score DESC LIMIT 5
    """).fetchall():
        log.info(f"    {row[1]:5.2f}  {row[0]}")

    log.info("")
    log.info("  Bottom 5 buildings:")
    for row in conn.execute("""
        SELECT address, nest_score FROM buildings
        WHERE city = 'Mississauga' ORDER BY nest_score ASC LIMIT 5
    """).fetchall():
        log.info(f"    {row[1]:5.2f}  {row[0]}")

    # Enforcement stats
    enf_stats = conn.execute("""
        SELECT violation_type, COUNT(*) FROM violations
        WHERE source = 'mississauga_marc'
        GROUP BY violation_type ORDER BY COUNT(*) DESC
    """).fetchall()
    if enf_stats:
        log.info("")
        log.info("  Enforcement actions:")
        for vtype, cnt in enf_stats:
            log.info(f"    {vtype:35s}  {cnt}")

    log.info("")
    log.info("━" * 56)
    total_count = conn.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]
    toronto_count = conn.execute("SELECT COUNT(*) FROM buildings WHERE city = 'Toronto'").fetchone()[0]
    miss_count = conn.execute("SELECT COUNT(*) FROM buildings WHERE city = 'Mississauga'").fetchone()[0]
    log.info(f"  Combined database: {total_count} total buildings")
    log.info(f"    Toronto:      {toronto_count}")
    log.info(f"    Mississauga:  {miss_count}")
    log.info("━" * 56)

    # Log the scrape
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status)
        VALUES (?, ?, ?, ?)
    """, ("mississauga_marc", len(features), len(buildings), "success"))
    conn.commit()

    conn.close()
    log.info("Done!")


if __name__ == "__main__":
    main()
