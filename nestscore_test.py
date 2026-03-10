"""
NestScore — Scraper Logic Test (No Internet Required)
=====================================================
Tests all database operations, scoring logic, and address normalization
using mock data that mirrors the real Toronto Open Data API responses.

Run:  python test_scraper.py
"""

import sqlite3
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from scraper import (
    init_db, normalize_address, make_building_id,
    fuzzy_match_address, calculate_all_scores,
    _classify_severity, _safe_int, _safe_float,
    export_json, print_summary, DB_PATH
)

# ── Use an in-memory test database ─────────────────────────────────────────────
TEST_DB = "nestscore_test.db"

# ── Mock data mimicking real Toronto Open Data API responses ───────────────────
MOCK_BUILDINGS = [
    {
        "SITE_ADDRESS": "21 Iceboat Terrace",
        "YEAR_BUILT": "2009",
        "CONFIRMED_UNITS": "412",
        "PROPERTY_MANAGER": "Crossbridge Condominium Services",
        "WARD": "10",
    },
    {
        "SITE_ADDRESS": "15 Mercer Street",
        "YEAR_BUILT": "2015",
        "CONFIRMED_UNITS": "280",
        "PROPERTY_MANAGER": "FirstService Residential",
        "WARD": "10",
    },
    {
        "SITE_ADDRESS": "8 The Esplanade",
        "YEAR_BUILT": "1992",
        "CONFIRMED_UNITS": "620",
        "PROPERTY_MANAGER": "Del Property Management",
        "WARD": "13",
    },
    {
        "SITE_ADDRESS": "33 Bay Street",
        "YEAR_BUILT": "2004",
        "CONFIRMED_UNITS": "890",
        "PROPERTY_MANAGER": "Menkes Property Management",
        "WARD": "10",
    },
    {
        "SITE_ADDRESS": "100 Harbour Street",
        "YEAR_BUILT": "2022",
        "CONFIRMED_UNITS": "350",
        "PROPERTY_MANAGER": "Kipling Group Inc",
        "WARD": "10",
    },
]

MOCK_RENTSAFE = [
    {"SITE_ADDRESS": "21 Iceboat Terrace",      "SCORE": "82", "EVALUATION_COMPLETED_ON": "2024-03-15"},
    {"SITE_ADDRESS": "15 Mercer Street",         "SCORE": "91", "EVALUATION_COMPLETED_ON": "2024-06-01"},
    {"SITE_ADDRESS": "8 The Esplanade",          "SCORE": "44", "EVALUATION_COMPLETED_ON": "2023-11-20"},
    {"SITE_ADDRESS": "33 Bay Street",            "SCORE": "67", "EVALUATION_COMPLETED_ON": "2024-01-10"},
    {"SITE_ADDRESS": "100 Harbour Street",       "SCORE": "95", "EVALUATION_COMPLETED_ON": "2024-09-01"},
]

MOCK_VIOLATIONS = [
    {
        "LOCATION_ADDRESS": "21 Iceboat Terrace",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Water damage in common corridor ceiling",
        "ORDER_ISSUED_DATE": "2024-01-15",
        "ORDER_COMPLETED_DATE": "",
    },
    {
        "LOCATION_ADDRESS": "21 Iceboat Terrace",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Paint peeling in lobby area",
        "ORDER_ISSUED_DATE": "2023-08-10",
        "ORDER_COMPLETED_DATE": "2023-11-20",
    },
    {
        "LOCATION_ADDRESS": "8 The Esplanade",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Mould found in basement mechanical room",
        "ORDER_ISSUED_DATE": "2024-02-01",
        "ORDER_COMPLETED_DATE": "",
    },
    {
        "LOCATION_ADDRESS": "8 The Esplanade",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Structural deficiency in parking garage",
        "ORDER_ISSUED_DATE": "2023-05-12",
        "ORDER_COMPLETED_DATE": "",
    },
    {
        "LOCATION_ADDRESS": "8 The Esplanade",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Rodent infestation reported in garbage room",
        "ORDER_ISSUED_DATE": "2024-03-22",
        "ORDER_COMPLETED_DATE": "",
    },
    {
        "LOCATION_ADDRESS": "33 Bay Street",
        "VIOLATION_TYPE": "Property Standards",
        "VIOLATION_DESCRIPTION": "Electrical panel access blocked",
        "ORDER_ISSUED_DATE": "2024-04-05",
        "ORDER_COMPLETED_DATE": "",
    },
]

MOCK_FIRE_INSPECTIONS = [
    {"LOCATION_ADDRESS": "21 Iceboat Terrace",  "INSPECTION_RESULT": "PASS",       "INSPECTION_DATE": "2024-02-10", "VIOLATION_COUNT": 0},
    {"LOCATION_ADDRESS": "15 Mercer Street",    "INSPECTION_RESULT": "PASS",       "INSPECTION_DATE": "2024-05-20", "VIOLATION_COUNT": 0},
    {"LOCATION_ADDRESS": "8 The Esplanade",     "INSPECTION_RESULT": "FAIL",       "INSPECTION_DATE": "2024-01-08", "VIOLATION_COUNT": 4},
    {"LOCATION_ADDRESS": "33 Bay Street",       "INSPECTION_RESULT": "CONDITIONAL","INSPECTION_DATE": "2024-03-15", "VIOLATION_COUNT": 2},
    {"LOCATION_ADDRESS": "100 Harbour Street",  "INSPECTION_RESULT": "PASS",       "INSPECTION_DATE": "2024-08-01", "VIOLATION_COUNT": 0},
]


def seed_mock_data(conn: sqlite3.Connection):
    """Populate the test database with realistic mock data."""
    print("  📦 Seeding mock building registrations...")
    for rec in MOCK_BUILDINGS:
        bld_id = make_building_id(rec["SITE_ADDRESS"])
        conn.execute("""
            INSERT OR REPLACE INTO buildings (id, address, year_built, unit_count, management_co, property_type)
            VALUES (?, ?, ?, ?, ?, 'rental')
        """, (bld_id, rec["SITE_ADDRESS"],
              _safe_int(rec["YEAR_BUILT"]),
              _safe_int(rec["CONFIRMED_UNITS"]),
              rec["PROPERTY_MANAGER"]))

    print("  📊 Seeding mock RentSafe scores...")
    for rec in MOCK_RENTSAFE:
        bld_id = make_building_id(rec["SITE_ADDRESS"])
        conn.execute("""
            INSERT INTO rentsafe_evaluations (building_id, eval_year, eval_score, raw_address)
            VALUES (?, ?, ?, ?)
        """, (bld_id, 2024, _safe_float(rec["SCORE"]), rec["SITE_ADDRESS"]))

    print("  ⚠️  Seeding mock violations...")
    SEVERITY_KEYWORDS = {
        "critical": ["fire", "structural", "collapse", "electrical", "gas", "mould", "asbestos"],
        "major":    ["water", "heat", "elevator", "pest", "rodent", "cockroach", "flood"],
        "minor":    ["paint", "cosmetic", "landscape", "signage", "parking"],
    }
    for rec in MOCK_VIOLATIONS:
        bld_id   = make_building_id(rec["LOCATION_ADDRESS"])
        severity = _classify_severity(rec["VIOLATION_DESCRIPTION"], SEVERITY_KEYWORDS)
        resolved = 1 if rec["ORDER_COMPLETED_DATE"] else 0
        conn.execute("""
            INSERT INTO violations
                (building_id, source, violation_type, description, severity, issued_date, resolved_date, resolved, raw_address)
            VALUES (?, 'city_toronto', ?, ?, ?, ?, ?, ?, ?)
        """, (bld_id, rec["VIOLATION_TYPE"], rec["VIOLATION_DESCRIPTION"],
              severity, rec["ORDER_ISSUED_DATE"],
              rec["ORDER_COMPLETED_DATE"] or None, resolved, rec["LOCATION_ADDRESS"]))

    print("  🔥 Seeding mock fire inspections...")
    for rec in MOCK_FIRE_INSPECTIONS:
        bld_id = make_building_id(rec["LOCATION_ADDRESS"])
        conn.execute("""
            INSERT INTO fire_inspections
                (building_id, inspection_date, result, violation_count, raw_address)
            VALUES (?, ?, ?, ?, ?)
        """, (bld_id, rec["INSPECTION_DATE"], rec["INSPECTION_RESULT"],
              _safe_int(rec["VIOLATION_COUNT"]), rec["LOCATION_ADDRESS"]))

    conn.commit()
    print("  ✅ Mock data seeded successfully")


def run_tests(conn: sqlite3.Connection):
    """Run unit tests on core logic."""
    print("\n" + "="*55)
    print("  RUNNING UNIT TESTS")
    print("="*55)

    tests_passed = 0
    tests_failed = 0

    def assert_test(name, condition, details=""):
        nonlocal tests_passed, tests_failed
        if condition:
            print(f"  ✅  {name}")
            tests_passed += 1
        else:
            print(f"  ❌  FAIL: {name}  {details}")
            tests_failed += 1

    # ── Address normalization tests ────────────────────────────────────────────
    assert_test("Normalize: abbreviation expansion",
        normalize_address("21 ICE BOAT TER") == "21 ice boat terrace")
    assert_test("Normalize: lowercase conversion",
        normalize_address("33 BAY ST") == "33 bay street")
    assert_test("Normalize: east/west expansion",
        normalize_address("10 QUEEN ST E") == "10 queen street east")

    # ── Fuzzy matching tests ───────────────────────────────────────────────────
    assert_test("Fuzzy match: exact same address",
        fuzzy_match_address("21 Iceboat Terrace", "21 Iceboat Terrace"))
    assert_test("Fuzzy match: abbreviation vs full",
        fuzzy_match_address("21 ICEBOAT TER", "21 Iceboat Terrace"))
    assert_test("Fuzzy match: clearly different",
        not fuzzy_match_address("21 Iceboat Terrace", "100 Harbour Street"))

    # ── Severity classification tests ─────────────────────────────────────────
    KEYWORDS = {
        "critical": ["fire", "structural", "mould"],
        "major":    ["water", "rodent", "elevator"],
        "minor":    ["paint", "cosmetic"],
    }
    assert_test("Severity: mould = critical",
        _classify_severity("Mould found in basement", KEYWORDS) == "critical")
    assert_test("Severity: rodent = major",
        _classify_severity("Rodent infestation in garbage room", KEYWORDS) == "major")
    assert_test("Severity: paint = minor",
        _classify_severity("Paint peeling in lobby", KEYWORDS) == "minor")

    # ── Database content tests ─────────────────────────────────────────────────
    bld_count = conn.execute("SELECT COUNT(*) FROM buildings").fetchone()[0]
    assert_test(f"Database has 5 buildings (got {bld_count})", bld_count == 5)

    viol_count = conn.execute("SELECT COUNT(*) FROM violations").fetchone()[0]
    assert_test(f"Database has 6 violations (got {viol_count})", viol_count == 6)

    fire_count = conn.execute("SELECT COUNT(*) FROM fire_inspections").fetchone()[0]
    assert_test(f"Database has 5 fire inspections (got {fire_count})", fire_count == 5)

    # ── Scoring tests ──────────────────────────────────────────────────────────
    # New building (2022) with no violations should score highest
    harbour_score = conn.execute("""
        SELECT score_overall FROM building_scores
        WHERE building_id = (SELECT id FROM buildings WHERE address = '100 Harbour Street')
    """).fetchone()
    assert_test("New clean building scores above 8.0",
        harbour_score and harbour_score[0] >= 8.0,
        f"got {harbour_score[0] if harbour_score else 'None'}")

    # Building with fire FAIL + multiple critical violations should score lowest
    esplanade_score = conn.execute("""
        SELECT score_overall FROM building_scores
        WHERE building_id = (SELECT id FROM buildings WHERE address = '8 The Esplanade')
    """).fetchone()
    assert_test("Building with fire FAIL + mould scores below 4.5",
        esplanade_score and esplanade_score[0] <= 4.5,
        f"got {esplanade_score[0] if esplanade_score else 'None'}")

    # All scores should be within valid range
    out_of_range = conn.execute("""
        SELECT COUNT(*) FROM building_scores
        WHERE score_overall < 1.0 OR score_overall > 10.0
    """).fetchone()[0]
    assert_test("All scores within [1.0, 10.0] range", out_of_range == 0)

    print(f"\n  {'='*40}")
    print(f"  Results: {tests_passed} passed, {tests_failed} failed")
    print(f"  {'='*40}\n")
    return tests_failed == 0


def print_building_profiles(conn: sqlite3.Connection):
    """Print a mock building profile card like the app would show."""
    print("\n" + "="*55)
    print("  📱 SAMPLE BUILDING PROFILE CARDS")
    print("="*55)

    buildings = conn.execute("""
        SELECT
            b.address, b.year_built, b.unit_count, b.management_co,
            bs.score_overall, bs.score_safety, bs.score_maintenance, bs.score_management,
            bs.violation_count
        FROM buildings b
        JOIN building_scores bs ON b.id = bs.building_id
        ORDER BY bs.score_overall DESC
    """).fetchall()

    for row in buildings:
        addr, yr, units, mgmt, score, safety, maint, mgmt_score, viols = row
        bar = "█" * int(score) + "░" * (10 - int(score))
        tag = "🟢" if score >= 8 else ("🟡" if score >= 6 else "🔴")
        print(f"""
  {tag} {addr}
     Built: {yr or '?'}  |  Units: {units or '?'}  |  Mgmt: {mgmt or 'Unknown'}
     NestScore:   {score:.1f}/10  [{bar}]
     Safety:      {safety:.1f}/10
     Maintenance: {maint:.1f}/10
     Management:  {mgmt_score:.1f}/10
     Violations:  {viols} (last 3 years)""")

    print()


def main():
    print()
    print("╔══════════════════════════════════════════════════════╗")
    print("║       NESTSCORE — Scraper Test Suite                 ║")
    print("╚══════════════════════════════════════════════════════╝")

    # Clean up old test DB
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    conn = init_db(TEST_DB)

    # Override the module-level DB_PATH so helpers use our test DB
    import scraper
    scraper.DB_PATH = TEST_DB

    print("\n  📥 Seeding test database with mock data...")
    seed_mock_data(conn)

    print("\n  🧮 Calculating NestScores...")
    calculate_all_scores(conn)

    # Show building profiles
    print_building_profiles(conn)

    # Run unit tests
    all_passed = run_tests(conn)

    # Export
    export_json(conn, "nestscore_test_export.json")
    print(f"  📤 Test export saved to: nestscore_test_export.json")

    conn.close()

    if all_passed:
        print("\n  🎉 ALL TESTS PASSED — Scraper logic is working correctly!")
        print("  ✅ Ready to run scraper.py against the live Toronto API\n")
    else:
        print("\n  ⚠️  Some tests failed — check output above\n")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
