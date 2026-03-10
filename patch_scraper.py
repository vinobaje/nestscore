import requests, sqlite3, zipfile, io, csv, time, os
from scraper import init_db, make_building_id, _safe_int, _safe_float, _classify_severity, calculate_all_scores, export_json, print_summary

BASE = 'https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action'
DB_PATH = 'nestscore.db'

SEVERITY_KEYWORDS = {
    'critical': ['fire','structural','collapse','electrical','gas','mould','asbestos'],
    'major':    ['water','heat','elevator','pest','rodent','cockroach','flood'],
    'minor':    ['paint','cosmetic','landscape','signage','parking'],
}

def fetch_all(resource_id):
    offset, limit, results = 0, 500, []
    while True:
        r = requests.get(f'{BASE}/datastore_search',
            params={'resource_id': resource_id, 'limit': limit, 'offset': offset}).json()
        batch = r['result']['records']
        results.extend(batch)
        print(f'  Fetched {len(results)} records...', end='\r')
        if len(batch) < limit:
            break
        offset += limit
        time.sleep(0.3)
    print()
    return results

def scrape_rentsafe(conn):
    print('\n📊 Scraping RentSafe evaluations...')
    # Use 2023-current resource with space-separated column names
    records = fetch_all('244f7a02-da5c-425b-b55f-fbdd133dd732')
    count = 0
    for rec in records:
        address = rec.get('SITE ADDRESS', '')
        if not address:
            continue
        bld_id = make_building_id(address)
        score  = _safe_float(rec.get('CURRENT BUILDING EVAL SCORE'))
        yr     = _safe_int(rec.get('YEAR BUILT'))
        units  = _safe_int(rec.get('CONFIRMED UNITS'))
        lat    = _safe_float(rec.get('LATITUDE'))
        lon    = _safe_float(rec.get('LONGITUDE'))
        ward   = str(rec.get('WARD',''))

        conn.execute('''
            INSERT INTO buildings (id, address, year_built, unit_count, ward, latitude, longitude)
            VALUES (?,?,?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET
                year_built = COALESCE(excluded.year_built, year_built),
                unit_count = COALESCE(excluded.unit_count, unit_count),
                ward       = COALESCE(excluded.ward, ward),
                latitude   = COALESCE(excluded.latitude, latitude),
                longitude  = COALESCE(excluded.longitude, longitude)
        ''', (bld_id, address.strip(), yr, units, ward, lat, lon))

        conn.execute('''
            INSERT INTO rentsafe_evaluations (building_id, eval_year, eval_score, raw_address)
            VALUES (?,?,?,?)
        ''', (bld_id, _safe_int(rec.get('YEAR EVALUATED', '2024')), score, address))
        count += 1

    conn.commit()
    print(f'  ✅ RentSafe: {count} records stored')

def scrape_fire(conn):
    print('\n🔥 Scraping fire inspections...')
    records = fetch_all('679afc94-f5fa-449f-ac41-2a4aa317740d')
    count = 0
    for rec in records:
        address = rec.get('PropertyAddress','')
        if not address:
            continue
        bld_id    = make_building_id(address)
        open_date = str(rec.get('INSPECTIONS_OPENDATE',''))[:10]
        close_date= str(rec.get('INSPECTIONS_CLOSEDDATE',''))[:10]
        violation = str(rec.get('VIOLATION_DESCRIPTION',''))
        # Closed with no violation = PASS, open = ongoing violation
        result = 'PASS' if close_date and not violation.strip() else 'FAIL' if violation.strip() else 'PASS'

        conn.execute('INSERT OR IGNORE INTO buildings (id, address) VALUES (?,?)', (bld_id, address))
        conn.execute('''
            INSERT INTO fire_inspections (building_id, inspection_date, result, violation_count, raw_address)
            VALUES (?,?,?,?,?)
        ''', (bld_id, open_date, result, 1 if violation.strip() else 0, address))
        count += 1

    conn.commit()
    print(f'  ✅ Fire inspections: {count} records stored')

def scrape_violations_zip(conn):
    print('\n⚠️  Scraping property standards violations (ZIP)...')
    url = 'https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/municipal-licensing-and-standards-investigation-activity/resource/5633cb87-19fc-4735-82af-80ad8b48657e/download'
    print('  Downloading ZIP...')
    r = requests.get(url, timeout=60)
    if r.status_code != 200:
        print(f'  ❌ Failed to download: {r.status_code}')
        return

    count = 0
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        csv_files = [f for f in z.namelist() if f.endswith('.csv')]
        print(f'  Found CSV files: {csv_files}')
        for csv_file in csv_files:
            with z.open(csv_file) as f:
                reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
                print(f'  Columns: {reader.fieldnames}')
                for row in reader:
                    # Try common address column names
                    address = (row.get('Address') or row.get('ADDRESS') or
                               row.get('LOCATION_ADDRESS') or row.get('Property Address') or '')
                    if not address:
                        continue
                    bld_id  = make_building_id(address)
                    desc    = (row.get('Description') or row.get('DESCRIPTION') or
                               row.get('Violation Description') or '')
                    severity = _classify_severity(desc, SEVERITY_KEYWORDS)
                    issued   = (row.get('Open Date') or row.get('OPEN_DATE') or
                                row.get('Date Opened') or '')[:10]
                    resolved = (row.get('Close Date') or row.get('CLOSE_DATE') or
                                row.get('Date Closed') or '')

                    conn.execute('INSERT OR IGNORE INTO buildings (id, address) VALUES (?,?)', (bld_id, address))
                    conn.execute('''
                        INSERT INTO violations
                            (building_id, source, violation_type, description, severity, issued_date, resolved_date, resolved, raw_address)
                        VALUES (?, 'city_toronto', 'Property Standards', ?, ?, ?, ?, ?, ?)
                    ''', (bld_id, desc[:500], severity, issued, resolved[:10] if resolved else None,
                          1 if resolved else 0, address))
                    count += 1

    conn.commit()
    print(f'  ✅ Violations: {count} records stored')

# ── MAIN ──────────────────────────────────────────────────────────────────────
print('🔧 NestScore — Patched Scraper')
print('='*50)

conn = sqlite3.connect(DB_PATH)

# Clear old incomplete data
conn.execute('DELETE FROM rentsafe_evaluations')
conn.execute('DELETE FROM fire_inspections')
conn.execute('DELETE FROM violations')
conn.execute('DELETE FROM building_scores')
conn.commit()
print('🗑  Cleared old incomplete data')

scrape_rentsafe(conn)
scrape_fire(conn)
scrape_violations_zip(conn)

print('\n🧮 Recalculating all NestScores...')
calculate_all_scores(conn)
print_summary(conn)
export_json(conn)

conn.close()
print('\n✅ Done!')
