"""
NestScore — Brampton Registered Rental Licensed Properties Scraper
====================================================================
Pulls rental property registration data from Brampton's RRL program
via ArcGIS MapServer.

Data source:
  https://maps1.brampton.ca/arcgis/rest/services/RRLP/
  Registered_Rental_Licensed_Properties/MapServer/0

What we get:
  - 5,254 registered rental properties (as of March 2026)
  - Full address, street name, civic number
  - Registration date and expiry date
  - Ward number
  - Point coordinates (Web Mercator → WGS84)
  - Application status (Issued, etc.)

NestScore approach for Brampton:
  Since we only have registration data (no inspections/violations/scores),
  all buildings start at base score 7.5, with bonuses for:
  - Active/current registration (+0.50)
  - Long registration history (+0.25)
  And deductions for:
  - Expired registration (-1.0)

  TSSA elevator outage data is overlaid separately for elevator buildings.

Run:
    python3 brampton_scraper.py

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
        logging.FileHandler("brampton_scraper.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"

BRAMPTON_API = (
    "https://maps1.brampton.ca/arcgis/rest/services/RRLP/"
    "Registered_Rental_Licensed_Properties/MapServer/0"
)

# Google Maps API key for Street View URLs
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


def make_building_id(address, city="brampton"):
    """Create a consistent building ID from address."""
    normalized = normalize_address(address).lower()
    slug = re.sub(r'[^a-z0-9]+', '_', normalized).strip('_')[:70]
    return f"brm_{slug}"


def build_street_view_url(lat, lng):
    """Build a Google Street View Static API URL."""
    return (
        f"https://maps.googleapis.com/maps/api/streetview"
        f"?size=600x400&location={lat},{lng}&key={GOOGLE_MAPS_KEY}"
    )


# ── ArcGIS API fetching ─────────────────────────────────────────────────────

def fetch_all_features():
    """Fetch all features from the Brampton RRL MapServer."""
    all_features = []
    offset = 0
    batch_size = 2000

    while True:
        url = (
            f"{BRAMPTON_API}/query?where=1%3D1&outFields=*&returnGeometry=true"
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

        if not data.get("exceededTransferLimit", False) and len(features) < batch_size:
            break
        offset += len(features)

    return all_features


# ── Data parsing ─────────────────────────────────────────────────────────────

def parse_epoch_ms(epoch_ms):
    """Convert epoch milliseconds to ISO date string."""
    if not epoch_ms:
        return None
    try:
        return datetime.fromtimestamp(epoch_ms / 1000).strftime("%Y-%m-%d")
    except (ValueError, TypeError, OSError):
        return None


def group_by_building(features):
    """
    Group ArcGIS features by unique building address.

    Brampton RRL data has one row per registered rental property.
    Multiple registrations at the same address are grouped.
    """
    buildings = defaultdict(lambda: {
        "address": None,
        "civic_number": None,
        "street_name": None,
        "ward": None,
        "latitude": None,
        "longitude": None,
        "registrations": [],
    })

    for feat in features:
        a = feat["attributes"]
        g = feat.get("geometry", {})

        addr = normalize_address(a.get("FULL_ADDRESS", ""))
        if not addr:
            continue

        bld = buildings[addr]
        bld["address"] = addr
        bld["civic_number"] = a.get("CIVIC_NUMBER")
        bld["street_name"] = a.get("FULL_STREET_NAME")
        bld["ward"] = str(a.get("WARD", "")) if a.get("WARD") else None

        # Convert coordinates
        if g.get("x") and g.get("y") and bld["latitude"] is None:
            lat, lng = web_mercator_to_wgs84(g["x"], g["y"])
            bld["latitude"] = lat
            bld["longitude"] = lng

        # Registration info
        reg_date = parse_epoch_ms(a.get("REG_DATE"))
        expiry_date = parse_epoch_ms(a.get("EXPIRY_DATE"))
        status = (a.get("APPLICATION_STATUS") or "").strip()

        bld["registrations"].append({
            "reg_date": reg_date,
            "reg_date_text": a.get("REG_DATE_TEXT", ""),
            "expiry_date": expiry_date,
            "expiry_date_text": a.get("EXPIRY_DATE_TEXT", ""),
            "status": status,
        })

    return dict(buildings)


# ── NestScore calculation ────────────────────────────────────────────────────

def calculate_nestscore(building):
    """
    Calculate NestScore for a Brampton building.

    Since Brampton only provides registration data (no inspections/scores),
    scoring is limited:

    Base score:                             7.5 / 10.0

    Registration status:
      Active/Issued registration:          +0.50
      Expired registration:                -1.00
      No registration found:               -0.50

    Registration longevity:
      Registered > 1 year ago:             +0.25

    All scores clamped to [1.0, 10.0]
    """
    score = 7.5

    # Get most recent registration
    regs = sorted(
        building["registrations"],
        key=lambda r: r["reg_date"] or "",
        reverse=True
    )

    latest = regs[0] if regs else None
    today = datetime.now().strftime("%Y-%m-%d")

    if latest:
        status = latest["status"].upper()
        expiry = latest["expiry_date"]

        # Active/issued bonus
        if status == "ISSUED" and expiry and expiry >= today:
            score += 0.50
        elif expiry and expiry < today:
            # Expired
            score -= 1.00
        elif status == "ISSUED":
            score += 0.25

        # Longevity bonus
        earliest_reg = min((r["reg_date"] for r in regs if r["reg_date"]), default=None)
        if earliest_reg and earliest_reg < today[:4] + "-01-01":
            score += 0.25
    else:
        score -= 0.50

    # Clamp
    score = round(max(1.0, min(10.0, score)), 2)

    # Sub-scores (limited data — mostly neutral)
    return {
        "score_overall": score,
        "score_safety": 7.5,       # No safety data available
        "score_maintenance": 7.5,  # No maintenance data
        "score_management": round(max(1.0, score - 0.25), 2),  # Registration compliance = management signal
    }


# ── Database operations ──────────────────────────────────────────────────────

def save_to_database(conn, buildings):
    """Save parsed Brampton buildings to the NestScore database."""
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

        # Insert/update buildings table
        existing = conn.execute("SELECT id FROM buildings WHERE id = ?", (bld_id,)).fetchone()

        if existing:
            conn.execute("""
                UPDATE buildings SET
                    address = ?, city = ?, ward = ?,
                    latitude = ?, longitude = ?,
                    nest_score = ?, score_updated = ?,
                    photo_url = ?
                WHERE id = ?
            """, (
                bld["address"], "Brampton", bld["ward"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
                bld_id,
            ))
            updated += 1
        else:
            conn.execute("""
                INSERT INTO buildings
                    (id, address, city, ward,
                     latitude, longitude, nest_score, score_updated, photo_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                bld_id, bld["address"], "Brampton", bld["ward"],
                bld["latitude"], bld["longitude"],
                scores["score_overall"], now,
                photo_url,
            ))
            inserted += 1

        # Insert/update building_scores
        conn.execute("""
            INSERT OR REPLACE INTO building_scores
                (building_id, score_overall, score_safety, score_maintenance,
                 score_management, violation_count, fire_pass, elevator_issues,
                 last_calculated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            bld_id, scores["score_overall"], scores["score_safety"],
            scores["score_maintenance"], scores["score_management"],
            0,  # no violation data
            1,  # no fire data
            0,  # elevator data added separately by TSSA scraper
            now,
        ))

        # Store registrations in rentsafe_evaluations table
        for reg in bld["registrations"]:
            year = None
            if reg["reg_date"]:
                try:
                    year = int(reg["reg_date"][:4])
                except (ValueError, IndexError):
                    pass

            conn.execute("""
                INSERT INTO rentsafe_evaluations
                    (building_id, eval_year, eval_score, category_scores, raw_address)
                VALUES (?, ?, ?, ?, ?)
            """, (
                bld_id,
                year,
                scores["score_overall"],
                json.dumps({
                    "type": "RRL Registration",
                    "status": reg["status"],
                    "reg_date": reg["reg_date"],
                    "expiry_date": reg["expiry_date"],
                }),
                bld["address"],
            ))

    conn.commit()
    return inserted, updated


# ── Export ────────────────────────────────────────────────────────────────────

def export_brampton_json(conn, output="brampton_export.json"):
    """Export Brampton buildings to JSON for Firestore seeding."""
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
        WHERE b.city = 'Brampton'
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
            "city": "Brampton",
            "source": "Registered Rental Licensed Properties (City of Brampton)",
            "exported_at": datetime.now().isoformat(),
        }, f, indent=2)

    log.info(f"  Exported {len(buildings)} Brampton buildings to {output}")
    return len(buildings)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║  NESTSCORE — Brampton RRL Properties Scraper         ║")
    log.info("║  Stoney Creek Property Maintenance Inc.              ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Connect to existing database
    conn = sqlite3.connect(DB_PATH)
    log.info(f"Connected to database: {DB_PATH}")

    # Clear previous Brampton data
    log.info("Clearing previous Brampton data...")
    conn.execute("DELETE FROM rentsafe_evaluations WHERE building_id LIKE 'brm_%'")
    conn.execute("DELETE FROM building_scores WHERE building_id LIKE 'brm_%'")
    conn.execute("DELETE FROM buildings WHERE city = 'Brampton'")
    conn.commit()

    # 2. Fetch all RRL data from ArcGIS
    log.info("Fetching Brampton RRL data from ArcGIS MapServer...")
    features = fetch_all_features()
    log.info(f"  Total records fetched: {len(features)}")

    # 3. Group by unique building
    buildings = group_by_building(features)
    log.info(f"  Unique buildings: {len(buildings)}")

    # 4. Calculate scores and save
    log.info("Saving to database and calculating NestScores...")
    inserted, updated = save_to_database(conn, buildings)
    log.info(f"  Inserted: {inserted} new buildings")
    log.info(f"  Updated: {updated} existing buildings")

    # 5. Export
    log.info("Exporting Brampton data...")
    count = export_brampton_json(conn)

    # 6. Summary
    log.info("")
    log.info("━" * 56)
    log.info("  BRAMPTON RRL SCRAPE SUMMARY")
    log.info("━" * 56)

    stats = conn.execute("""
        SELECT
            COUNT(*) as total,
            AVG(nest_score) as avg_score,
            MIN(nest_score) as min_score,
            MAX(nest_score) as max_score,
            SUM(CASE WHEN latitude IS NOT NULL THEN 1 ELSE 0 END) as with_coords
        FROM buildings WHERE city = 'Brampton'
    """).fetchone()

    log.info(f"  Total Brampton buildings:     {stats[0]}")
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
        FROM buildings WHERE city = 'Brampton'
        GROUP BY tier ORDER BY tier DESC
    """).fetchall()

    log.info("")
    log.info("  Score distribution:")
    for tier, cnt in dist:
        bar = "#" * min(cnt // 10, 60)
        log.info(f"    {tier:20s}  {cnt:5d}  {bar}")

    # Ward distribution
    log.info("")
    log.info("  Buildings by ward:")
    for row in conn.execute("""
        SELECT ward, COUNT(*) FROM buildings
        WHERE city = 'Brampton' GROUP BY ward ORDER BY COUNT(*) DESC
    """).fetchall():
        log.info(f"    Ward {row[0] or '?':3s}  {row[1]:5d}")

    log.info("")
    log.info("━" * 56)
    total = conn.execute('SELECT COUNT(*) FROM buildings').fetchone()[0]
    cities = conn.execute("""
        SELECT city, COUNT(*) FROM buildings GROUP BY city ORDER BY COUNT(*) DESC
    """).fetchall()
    log.info(f"  Combined database: {total:,} total buildings")
    for city, cnt in cities:
        log.info(f"    {city:15s}  {cnt:,}")
    log.info("━" * 56)

    # Log
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status)
        VALUES (?, ?, ?, ?)
    """, ("brampton_rrl", len(features), len(buildings), "success"))
    conn.commit()

    conn.close()
    log.info("Done!")


if __name__ == "__main__":
    main()
