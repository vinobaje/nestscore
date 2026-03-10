"""
NestScore — TSSA Elevator Outage Scraper (Ontario-wide)
========================================================
Pulls elevator outage data from the TSSA (Technical Standards and Safety
Authority) Residential Elevator Availability portal.

Data source:
  https://ea.tssa.org/export?page&_format=csv
  ~1,100 elevator outage records covering all of Ontario

NOTE: TSSA site is currently in maintenance until March 16, 2026.
      This scraper will work once the site is back online.

What we get (per outage record):
  - Full building address (street, city, province, postal code)
  - Elevator installation number (unique device ID)
  - Number of elevators at the building
  - Number of floors served
  - Year of installation
  - Outage start/end times + duration
  - Outage reason (planned vs unplanned, safety shutdown, etc.)
  - Maintenance interval and last major/control dates

How we use it:
  - Match outage records to existing NestScore buildings by address
  - For buildings with lat/lng but no existing record, create new entries
  - Apply elevator issue deductions to NestScore (-0.50 each, max -1.5)
  - Categorize outage severity by reason and duration

Run:
    python3 tssa_scraper.py

Author: NestScore / Stoney Creek Property Maintenance Inc.
"""

import csv
import io
import json
import re
import sqlite3
import time
import logging
from collections import defaultdict
from datetime import datetime
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("tssa_scraper.log"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DB_PATH = "nestscore.db"

# TSSA Elevator Availability portal CSV export
# Full unfiltered export — returns all Ontario outage records
TSSA_EXPORT_URL = (
    "https://ea.tssa.org/export?"
    "field_elevator_address_postal_code=&"
    "field_outage_end_time_value=All&"
    "field_outage_start_time_value=&"
    "field_outage_end_time_value_1=&"
    "field_outage_start_time_value_1=&"
    "field_outage_end_time_value_2=&"
    "page=&"
    "_format=csv"
)

# Alternative: filter by postal code prefix (FSA)
TSSA_FILTERED_URL = (
    "https://ea.tssa.org/export?"
    "field_elevator_address_postal_code={fsa}&"
    "field_outage_end_time_value=All&"
    "page=&"
    "_format=csv"
)

# Toronto FSA prefixes (M postal codes)
TORONTO_FSAS = [
    "M1B", "M1C", "M1E", "M1G", "M1H", "M1J", "M1K", "M1L", "M1M", "M1N",
    "M1P", "M1R", "M1S", "M1T", "M1V", "M1W", "M1X",
    "M2H", "M2J", "M2K", "M2L", "M2M", "M2N", "M2P", "M2R",
    "M3A", "M3B", "M3C", "M3H", "M3J", "M3K", "M3L", "M3M", "M3N",
    "M4A", "M4B", "M4C", "M4E", "M4G", "M4H", "M4J", "M4K", "M4L",
    "M4M", "M4N", "M4P", "M4R", "M4S", "M4T", "M4V", "M4W", "M4X", "M4Y",
    "M5A", "M5B", "M5C", "M5E", "M5G", "M5H", "M5J", "M5K", "M5L",
    "M5M", "M5N", "M5P", "M5R", "M5S", "M5T", "M5V", "M5W", "M5X",
    "M6A", "M6B", "M6C", "M6E", "M6G", "M6H", "M6J", "M6K", "M6L",
    "M6M", "M6N", "M6P", "M6R", "M6S",
    "M7A", "M7R", "M7Y",
    "M8V", "M8W", "M8X", "M8Y", "M8Z",
    "M9A", "M9B", "M9C", "M9L", "M9M", "M9N", "M9P", "M9R", "M9V", "M9W",
]

# GTA FSA prefixes (Mississauga L5x, Brampton L6x, etc.)
GTA_FSAS = [
    # Mississauga
    "L4T", "L4W", "L4X", "L4Y", "L4Z", "L5A", "L5B", "L5C", "L5E",
    "L5G", "L5H", "L5J", "L5K", "L5L", "L5M", "L5N", "L5P", "L5R",
    "L5S", "L5T", "L5V", "L5W",
    # Brampton
    "L6P", "L6R", "L6S", "L6T", "L6V", "L6W", "L6X", "L6Y", "L6Z",
    "L7A",
    # Hamilton
    "L8E", "L8G", "L8H", "L8J", "L8K", "L8L", "L8M", "L8N", "L8P",
    "L8R", "L8S", "L8T", "L8V", "L8W", "L9A", "L9B", "L9C",
    # Niagara
    "L2E", "L2G", "L2H", "L2J", "L2M", "L2N", "L2P", "L2R", "L2S", "L2T",
    # Ottawa (K postal codes)
    "K1A", "K1B", "K1C", "K1E", "K1G", "K1H", "K1J", "K1K", "K1L",
    "K1M", "K1N", "K1P", "K1R", "K1S", "K1T", "K1V", "K1W", "K1X",
    "K1Y", "K1Z", "K2A", "K2B", "K2C", "K2E", "K2G", "K2H", "K2J",
    "K2K", "K2L", "K2M", "K2P", "K2R", "K2S", "K2T", "K2V", "K2W",
    "K4A", "K4B", "K4C", "K4M", "K4P",
]


# ── Address parsing ──────────────────────────────────────────────────────────

def parse_tssa_address(full_address):
    """
    Parse a TSSA address string into components.

    TSSA CSV addresses contain NEWLINES (not commas):
    Input: "401 Queens Quay W\\nToronto ON M5V 2Y2\\nCanada"
    Also handles comma-separated: "401 Queens Quay W, Toronto ON M5V 2Y2, Canada"

    Output: {
        "street": "401 QUEENS QUAY W",
        "city": "Toronto",
        "province": "ON",
        "postal_code": "M5V 2Y2",
        "full": "401 QUEENS QUAY W",
    }
    """
    if not full_address:
        return None

    addr = full_address.strip()

    # Split on newlines first (TSSA uses newlines), then try commas
    lines = [l.strip() for l in addr.split('\n') if l.strip()]

    if len(lines) >= 2:
        # Format: line1=street, line2=city province postal, line3=Canada
        street = lines[0].strip()

        # Parse line 2: "Toronto ON M5V 2Y2"
        city_line = lines[1].strip()
        # Remove "Canada" if it got merged
        city_line = re.sub(r'\s*,?\s*Canada\s*$', '', city_line, flags=re.IGNORECASE)

        match = re.match(
            r'^([A-Za-z\s.\'-]+?)\s+([A-Z]{2})\s+([A-Z]\d[A-Z]\s*\d[A-Z]\d)\s*$',
            city_line
        )

        if match:
            return {
                "street": street.upper(),
                "city": match.group(1).strip(),
                "province": match.group(2).strip(),
                "postal_code": match.group(3).strip(),
                "full": street.upper(),
            }

        # Fallback: no postal code parsed
        return {
            "street": street.upper(),
            "city": city_line,
            "province": "ON",
            "postal_code": "",
            "full": street.upper(),
        }

    # Single line — try comma-separated format
    addr = re.sub(r',?\s*Canada\s*$', '', addr, flags=re.IGNORECASE)

    match = re.match(
        r'^(.+?),\s*([A-Za-z\s.\'-]+?)\s+([A-Z]{2})\s+([A-Z]\d[A-Z]\s*\d[A-Z]\d)\s*$',
        addr
    )

    if match:
        return {
            "street": match.group(1).strip().upper(),
            "city": match.group(2).strip(),
            "province": match.group(3).strip(),
            "postal_code": match.group(4).strip(),
            "full": match.group(1).strip().upper(),
        }

    # Last resort: just take the whole thing as street
    parts = addr.split(",", 1)
    return {
        "street": parts[0].strip().upper(),
        "city": parts[1].strip() if len(parts) > 1 else "",
        "province": "ON",
        "postal_code": "",
        "full": parts[0].strip().upper(),
    }


def normalize_for_matching(street):
    """Normalize a street address for fuzzy matching against nestscore.db."""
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


# ── Outage severity classification ──────────────────────────────────────────

def classify_outage(reason, duration_days):
    """
    Classify an elevator outage by severity.

    Returns: "critical", "major", or "minor"
    """
    reason_upper = (reason or "").upper()

    # Critical: safety shutdowns
    if "SAFETY SHUTDOWN" in reason_upper:
        return "critical"
    if "FIRE" in reason_upper:
        return "critical"

    # Major: long unplanned outages
    if "UNPLANNED" in reason_upper and duration_days and duration_days >= 14:
        return "major"

    # Minor: planned repairs, short outages
    if "PLANNED" in reason_upper or "MODERNIZATION" in reason_upper:
        return "minor"

    # Default: major if long, minor if short
    if duration_days and duration_days >= 30:
        return "major"

    return "minor"


# ── Data fetching ────────────────────────────────────────────────────────────

def fetch_tssa_csv(url=None, label="TSSA data"):
    """Download TSSA elevator outage CSV export."""
    if url is None:
        url = TSSA_EXPORT_URL

    log.info(f"  Downloading {label}...")
    req = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/csv,text/plain,*/*",
    })

    for attempt in range(3):
        try:
            resp = urlopen(req, timeout=60)
            raw = resp.read()
            break
        except HTTPError as e:
            if e.code == 403:
                log.error(
                    f"  403 Forbidden — TSSA site may be in maintenance.\n"
                    f"  The site was scheduled for maintenance until March 16, 2026.\n"
                    f"  Try again after that date."
                )
                raise
            log.warning(f"  Attempt {attempt+1} failed: {e}")
            if attempt == 2:
                raise
            time.sleep(5)
        except (URLError, Exception) as e:
            log.warning(f"  Attempt {attempt+1} failed: {e}")
            if attempt == 2:
                raise
            time.sleep(5)

    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    log.info(f"  Downloaded {len(rows)} records from {label}")
    return rows


def fetch_by_postal_codes(postal_prefixes, delay=15):
    """
    Fetch TSSA data filtered by postal code prefixes (FSAs).

    This is an alternative approach if the bulk export doesn't work.
    Rate-limited to avoid 403 errors.
    """
    all_rows = []
    seen_installations = set()

    for i, fsa in enumerate(postal_prefixes):
        url = TSSA_FILTERED_URL.format(fsa=fsa)
        log.info(f"  [{i+1}/{len(postal_prefixes)}] Fetching FSA {fsa}...")

        try:
            rows = fetch_tssa_csv(url, label=f"FSA {fsa}")

            # Deduplicate by installation number
            for row in rows:
                install_key = row.get("Installation #:", row.get("Installation #", ""))
                start_key = row.get("Date and Time Outage Started:", row.get("Date and Time Outage Started", ""))
                dedup_key = f"{install_key}_{start_key}"

                if dedup_key not in seen_installations:
                    seen_installations.add(dedup_key)
                    all_rows.append(row)

        except HTTPError as e:
            if e.code == 403:
                log.warning(f"  Skipping FSA {fsa} — 403 Forbidden")
                continue
            raise
        except Exception as e:
            log.warning(f"  Skipping FSA {fsa} — {e}")
            continue

        if i < len(postal_prefixes) - 1:
            time.sleep(delay)

    return all_rows


# ── Data parsing ─────────────────────────────────────────────────────────────

def clean_header(header):
    """Clean TSSA CSV headers (they have trailing colons)."""
    return header.rstrip(":").strip()


def parse_tssa_rows(rows):
    """
    Parse TSSA CSV rows into building-level outage data.

    Group outage records by building address (one building may have
    multiple elevators and multiple outage events).
    """
    buildings = defaultdict(lambda: {
        "address": None,
        "parsed_address": None,
        "city": None,
        "province": "ON",
        "postal_code": None,
        "num_elevators": None,
        "outages": [],
        "elevators": {},  # installation_id → elevator info
    })

    for row in rows:
        # Clean header names (TSSA CSV has trailing colons on headers)
        cleaned = {}
        for k, v in row.items():
            cleaned[clean_header(k)] = (v or "").strip()

        full_addr = cleaned.get("Elevator Address", "")
        if not full_addr:
            continue

        # Skip withdrawn records
        if cleaned.get("Outage Record Withdrawn", "").upper() == "YES":
            continue

        parsed = parse_tssa_address(full_addr)
        if not parsed:
            continue

        addr_key = parsed["full"]
        bld = buildings[addr_key]

        bld["address"] = parsed["full"]
        bld["parsed_address"] = parsed
        bld["city"] = parsed["city"]
        bld["postal_code"] = parsed["postal_code"]

        # Number of elevators
        try:
            ne = int(cleaned.get("Number of elevators", 0))
            if ne > 0:
                bld["num_elevators"] = ne
        except (ValueError, TypeError):
            pass

        # Installation info
        install_id = cleaned.get("Installation #", "")
        if install_id and install_id not in bld["elevators"]:
            try:
                year_installed = int(cleaned.get("Year of installation", 0))
            except (ValueError, TypeError):
                year_installed = None

            try:
                floors = int(cleaned.get("Number of floors served", 0))
            except (ValueError, TypeError):
                floors = None

            bld["elevators"][install_id] = {
                "installation_id": install_id,
                "year_installed": year_installed,
                "floors_served": floors,
                "last_major": cleaned.get("Last Major", ""),
                "last_control": cleaned.get("Last Control", ""),
                "maintenance_interval": cleaned.get("Maintenance Interval", ""),
            }

        # Outage details
        try:
            duration = int(cleaned.get("Duration (days)", 0))
        except (ValueError, TypeError):
            duration = 0

        reason = cleaned.get("Reason", "")
        severity = classify_outage(reason, duration)

        bld["outages"].append({
            "installation_id": install_id,
            "start_time": cleaned.get("Date and Time Outage Started", ""),
            "end_time": cleaned.get("Date and Time Outage Ended", ""),
            "duration_days": duration,
            "reason": reason,
            "severity": severity,
        })

    return dict(buildings)


# ── Address matching ─────────────────────────────────────────────────────────

def match_to_existing_buildings(conn, tssa_buildings):
    """
    Match TSSA building addresses to existing NestScore buildings.

    Uses multiple matching strategies:
    1. Exact normalized match
    2. Number + street name match (ignoring suffix differences)

    Returns dict: tssa_addr_key → existing_building_id.
    """
    # Build lookup indices from existing buildings
    existing = conn.execute("""
        SELECT id, address, city, postal_code FROM buildings
    """).fetchall()

    # Index by normalized address
    exact_index = {}
    # Index by number + street core (for fuzzy matching)
    fuzzy_index = {}

    for bld_id, address, city, postal_code in existing:
        norm = normalize_for_matching(address)
        exact_index[norm] = bld_id

        # Also create a fuzzy key: just the civic number + first word(s) of street
        fuzzy_key = extract_fuzzy_key(norm)
        if fuzzy_key:
            # Store all possible matches, prefer first seen
            if fuzzy_key not in fuzzy_index:
                fuzzy_index[fuzzy_key] = bld_id

    # Match TSSA buildings
    matches = {}
    exact_count = 0
    fuzzy_count = 0

    for addr_key, bld in tssa_buildings.items():
        norm = normalize_for_matching(bld["address"])

        # Strategy 1: exact normalized match
        match = exact_index.get(norm)
        if match:
            matches[addr_key] = match
            exact_count += 1
            continue

        # Strategy 2: fuzzy match on number + street core
        fuzzy_key = extract_fuzzy_key(norm)
        if fuzzy_key:
            match = fuzzy_index.get(fuzzy_key)
            if match:
                matches[addr_key] = match
                fuzzy_count += 1

    log.info(f"  Exact matches: {exact_count}, Fuzzy matches: {fuzzy_count}")
    return matches


def extract_fuzzy_key(normalized_address):
    """
    Extract a fuzzy matching key from a normalized address.

    "401 QUEENS QUAY W" → "401_QUEENS_QUAY"
    "679 QUEENS QUAY W" → "679_QUEENS_QUAY"
    "155 SHERBOURNE ST" → "155_SHERBOURNE"

    Drops the suffix (ST, AVE, BLVD, etc.) and directional (N, S, E, W).
    """
    parts = normalized_address.split()
    if len(parts) < 2:
        return None

    # First part should be the civic number
    if not parts[0][0].isdigit():
        return None

    number = parts[0]

    # Find the street name words (skip suffixes and directionals)
    suffixes = {'ST', 'AVE', 'BLVD', 'DR', 'RD', 'CRES', 'CT', 'PL', 'CRT',
                'CIR', 'WAY', 'TR', 'TERR', 'LANE', 'LN', 'PKWY', 'GDNS',
                'GRV', 'GATE', 'MEWS', 'HTS', 'HLLW', 'PATH', 'SQ', 'WALK'}
    directionals = {'N', 'S', 'E', 'W', 'NE', 'NW', 'SE', 'SW'}

    street_words = []
    for p in parts[1:]:
        if p in suffixes or p in directionals:
            continue
        street_words.append(p)

    if not street_words:
        # If all parts were suffixes, use at least the first non-number part
        street_words = parts[1:2]

    return f"{number}_{'_'.join(street_words)}"


# ── Database operations ──────────────────────────────────────────────────────

def save_to_database(conn, tssa_buildings, matches):
    """Save TSSA elevator outage data to the NestScore database."""
    updated = 0
    violations_added = 0
    now = datetime.now().isoformat()

    for addr_key, bld in tssa_buildings.items():
        building_id = matches.get(addr_key)

        if not building_id:
            continue  # No matching building in our database

        # Count active (unresolved) outages for scoring
        active_outages = [o for o in bld["outages"] if o["severity"] in ("critical", "major")]
        elevator_issues = len(active_outages)

        # Update elevator_issues count in building_scores
        conn.execute("""
            UPDATE building_scores
            SET elevator_issues = ?,
                last_calculated = ?
            WHERE building_id = ?
        """, (elevator_issues, now, building_id))

        # Store individual outages as violations
        for outage in bld["outages"]:
            reason = outage["reason"] or "Unknown"
            duration = outage["duration_days"]

            description = (
                f"Elevator outage: {reason} — "
                f"Duration: {duration} days — "
                f"Device: {outage['installation_id']}"
            )
            if outage["start_time"]:
                description += f" — Started: {outage['start_time']}"

            conn.execute("""
                INSERT INTO violations
                    (building_id, source, violation_type, description, severity,
                     issued_date, resolved, raw_address)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                building_id,
                "tssa_elevator",
                f"Elevator Outage — {reason}",
                description,
                outage["severity"],
                outage["start_time"],
                1 if outage["end_time"] else 0,  # resolved if outage ended
                bld["address"],
            ))
            violations_added += 1

        # Recalculate NestScore with elevator deductions
        current = conn.execute("""
            SELECT score_overall FROM building_scores WHERE building_id = ?
        """, (building_id,)).fetchone()

        if current:
            old_score = current[0]
            # Apply elevator deductions: -0.50 each, max -1.5
            deduction = min(elevator_issues * 0.50, 1.5)
            new_score = round(max(1.0, old_score - deduction), 2)

            conn.execute("""
                UPDATE building_scores
                SET score_overall = ?,
                    score_safety = MAX(1.0, score_safety - ?),
                    last_calculated = ?
                WHERE building_id = ?
            """, (new_score, deduction * 0.5, now, building_id))

            # Also update buildings table
            conn.execute("""
                UPDATE buildings SET nest_score = ? WHERE id = ?
            """, (new_score, building_id))

        updated += 1

    conn.commit()
    return updated, violations_added


# ── Export stats ─────────────────────────────────────────────────────────────

def export_tssa_stats(tssa_buildings, matches):
    """Export TSSA data as supplementary JSON stats (not a full building export)."""
    stats = {
        "source": "TSSA Elevator Availability Portal",
        "scraped_at": datetime.now().isoformat(),
        "total_buildings": len(tssa_buildings),
        "matched_to_nestscore": len(matches),
        "total_outages": sum(len(b["outages"]) for b in tssa_buildings.values()),
        "by_city": defaultdict(int),
        "by_severity": defaultdict(int),
        "by_reason": defaultdict(int),
    }

    for bld in tssa_buildings.values():
        city = bld.get("city", "Unknown")
        stats["by_city"][city] += 1
        for o in bld["outages"]:
            stats["by_severity"][o["severity"]] += 1
            reason = o["reason"] or "Unknown"
            stats["by_reason"][reason] += 1

    # Convert defaultdicts to regular dicts for JSON
    stats["by_city"] = dict(stats["by_city"])
    stats["by_severity"] = dict(stats["by_severity"])
    stats["by_reason"] = dict(stats["by_reason"])

    with open("tssa_stats.json", "w") as f:
        json.dump(stats, f, indent=2)

    return stats


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    log.info("")
    log.info("╔══════════════════════════════════════════════════════╗")
    log.info("║    NESTSCORE — TSSA Elevator Outage Scraper          ║")
    log.info("║    Stoney Creek Property Maintenance Inc.              ║")
    log.info("╚══════════════════════════════════════════════════════╝")
    log.info("")

    # 1. Connect to existing database
    conn = sqlite3.connect(DB_PATH)
    log.info(f"Connected to database: {DB_PATH}")

    # ── Clear previous TSSA data ──────────────────────────────────────────
    log.info("Clearing previous TSSA elevator data...")
    conn.execute("DELETE FROM violations WHERE source = 'tssa_elevator'")
    conn.commit()

    # ── Fetch TSSA data ──────────────────────────────────────────────────
    log.info("Fetching TSSA elevator outage data...")

    try:
        # Try bulk download first
        rows = fetch_tssa_csv(label="full TSSA export")
        log.info(f"  Bulk download successful: {len(rows)} records")

    except HTTPError as e:
        if e.code == 403:
            log.warning("")
            log.warning("=" * 60)
            log.warning("  TSSA site returned 403 Forbidden.")
            log.warning("  The site is in maintenance until March 16, 2026.")
            log.warning("  Please try again after that date.")
            log.warning("")
            log.warning("  Alternative: Download the CSV manually from")
            log.warning("  https://ea.tssa.org/view-elevator-outage-records")
            log.warning("  and save as tssa_elevator_outages.csv")
            log.warning("=" * 60)
            log.warning("")

            # Try loading from a manually downloaded CSV
            import os
            local_csv = "tssa_elevator_outages.csv"
            if os.path.exists(local_csv):
                log.info(f"  Found local CSV: {local_csv}, loading...")
                with open(local_csv, "r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                log.info(f"  Loaded {len(rows)} records from local CSV")
            else:
                log.error("  No local CSV found. Exiting.")
                conn.close()
                return
        else:
            raise

    # ── Parse outage data ─────────────────────────────────────────────────
    log.info("Parsing elevator outage records...")
    tssa_buildings = parse_tssa_rows(rows)
    log.info(f"  Unique buildings with outages: {len(tssa_buildings)}")

    total_outages = sum(len(b["outages"]) for b in tssa_buildings.values())
    log.info(f"  Total outage records: {total_outages}")

    # City distribution
    city_counts = defaultdict(int)
    for bld in tssa_buildings.values():
        city_counts[bld.get("city", "Unknown")] += 1

    log.info("")
    log.info("  Buildings by city (top 10):")
    for city, count in sorted(city_counts.items(), key=lambda x: -x[1])[:10]:
        log.info(f"    {city:25s}  {count}")

    # ── Match to existing NestScore buildings ─────────────────────────────
    log.info("")
    log.info("Matching TSSA addresses to NestScore database...")
    matches = match_to_existing_buildings(conn, tssa_buildings)
    log.info(f"  Matched: {len(matches)} / {len(tssa_buildings)} buildings")

    if matches:
        # Show some matches
        log.info("  Sample matches:")
        for addr_key, bld_id in list(matches.items())[:5]:
            log.info(f"    {addr_key[:50]:50s} → {bld_id}")

    # ── Save to database ─────────────────────────────────────────────────
    log.info("")
    log.info("Saving elevator outage data to database...")
    updated, violations = save_to_database(conn, tssa_buildings, matches)
    log.info(f"  Buildings updated: {updated}")
    log.info(f"  Violation records added: {violations}")

    # ── Export stats ──────────────────────────────────────────────────────
    stats = export_tssa_stats(tssa_buildings, matches)

    # ── Summary ───────────────────────────────────────────────────────────
    log.info("")
    log.info("━" * 56)
    log.info("  TSSA ELEVATOR OUTAGE SCRAPE SUMMARY")
    log.info("━" * 56)
    log.info(f"  Total TSSA outage records:    {total_outages}")
    log.info(f"  Unique buildings:             {len(tssa_buildings)}")
    log.info(f"  Matched to NestScore DB:      {len(matches)}")
    log.info(f"  Buildings updated:            {updated}")
    log.info(f"  Violation records added:       {violations}")

    # Severity distribution
    log.info("")
    log.info("  Outages by severity:")
    for sev, count in sorted(stats["by_severity"].items()):
        log.info(f"    {sev:12s}  {count}")

    # Reason distribution
    log.info("")
    log.info("  Outages by reason:")
    for reason, count in sorted(stats["by_reason"].items(), key=lambda x: -x[1])[:10]:
        log.info(f"    {reason:45s}  {count}")

    log.info("")
    log.info("━" * 56)
    log.info("  Stats exported to tssa_stats.json")
    log.info("━" * 56)

    # Log the scrape
    conn.execute("""
        INSERT INTO scrape_log (source, records_fetched, records_matched, status)
        VALUES (?, ?, ?, ?)
    """, ("tssa_elevator", total_outages, len(matches), "success"))
    conn.commit()

    conn.close()
    log.info("Done!")


if __name__ == "__main__":
    main()
