import requests, sqlite3, zipfile, io, csv, time, collections
from scraper import make_building_id, _safe_int, _safe_float, _classify_severity, calculate_all_scores, export_json, print_summary

BASE   = 'https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action'
DB     = 'nestscore.db'
conn   = sqlite3.connect(DB)

SEVERITY = {
    'critical': ['fire','structural','collapse','electrical','gas','mould','asbestos'],
    'major':    ['water','heat','elevator','pest','rodent','cockroach','flood'],
    'minor':    ['paint','cosmetic','landscape','signage','parking'],
}

# ── FIX 1: Fire inspections ────────────────────────────────────────────────
# Dataset has 1 row per VIOLATION not per inspection.
# Group by building address — if ANY open violation exists = FAIL, else PASS.
print('🔥 Fixing fire inspections...')
conn.execute('DELETE FROM fire_inspections')

def fetch_all(rid):
    rows, offset, limit = [], 0, 500
    while True:
        r = requests.get(f'{BASE}/datastore_search',
            params={'resource_id': rid, 'limit': limit, 'offset': offset}).json()
        batch = r['result']['records']
        rows.extend(batch)
        print(f'  {len(rows)} records...', end='\r')
        if len(batch) < limit: break
        offset += limit
        time.sleep(0.3)
    print()
    return rows

records = fetch_all('679afc94-f5fa-449f-ac41-2a4aa317740d')

# Group: address → {open_violations, closed_date}
buildings = collections.defaultdict(lambda: {'open': 0, 'closed': 0, 'first_date': ''})
for rec in records:
    addr = (rec.get('PropertyAddress') or '').strip()
    if not addr: continue
    desc      = str(rec.get('VIOLATION_DESCRIPTION') or '')
    closed    = str(rec.get('INSPECTIONS_CLOSEDDATE') or '').strip()
    open_date = str(rec.get('INSPECTIONS_OPENDATE') or '').strip()[:10]
    if not buildings[addr]['first_date']:
        buildings[addr]['first_date'] = open_date
    if desc.strip() and not closed:
        buildings[addr]['open'] += 1
    elif closed:
        buildings[addr]['closed'] += 1

count = 0
for addr, data in buildings.items():
    bld_id = make_building_id(addr)
    result = 'FAIL' if data['open'] > 0 else 'PASS'
    conn.execute('INSERT OR IGNORE INTO buildings (id, address) VALUES (?,?)', (bld_id, addr))
    conn.execute('''
        INSERT INTO fire_inspections (building_id, inspection_date, result, violation_count, raw_address)
        VALUES (?,?,?,?,?)
    ''', (bld_id, data['first_date'], result, data['open'], addr))
    count += 1

conn.commit()
fail_count = conn.execute("SELECT COUNT(*) FROM fire_inspections WHERE result='FAIL'").fetchone()[0]
pass_count = conn.execute("SELECT COUNT(*) FROM fire_inspections WHERE result='PASS'").fetchone()[0]
print(f'  ✅ Fire: {count} buildings | PASS: {pass_count} | FAIL: {fail_count}')

# ── FIX 2: Violations ZIP — JOIN 3 CSVs ────────────────────────────────────
print('\n⚠️  Fixing violations (joining Addresses + Deficiencies)...')
conn.execute('DELETE FROM violations')

url = ('https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/'
       'municipal-licensing-and-standards-investigation-activity/resource/'
       '5633cb87-19fc-4735-82af-80ad8b48657e/download')

print('  Downloading ZIP...')
r = requests.get(url, timeout=60)

addresses     = {}   # INVESTIGATION_ID -> address string
deficiencies  = collections.defaultdict(list)   # INVESTIGATION_ID -> [desc, ...]
investigations= {}   # INVESTIGATION_ID -> {date, status}

with zipfile.ZipFile(io.BytesIO(r.content)) as z:
    # 1. Parse Addresses.csv → build full address from House + Street + Type
    with z.open('Addresses.csv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
            inv_id  = row.get('INVESTIGATION_ID','').strip()
            house   = row.get('House','').strip()
            street  = row.get('Street','').strip()
            stype   = row.get('Type','').strip()
            direction = row.get('Direction','').strip()
            addr    = ' '.join(filter(None, [house, street, stype, direction])).upper()
            if inv_id and addr:
                addresses[inv_id] = addr

    # 2. Parse Deficiencies.csv → violation descriptions
    with z.open('Deficiencies.csv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
            inv_id = row.get('INVESTIGATION_ID','').strip()
            desc   = row.get('Desc','').strip()
            status = row.get('Status','').strip()
            if inv_id and desc:
                deficiencies[inv_id].append({'desc': desc, 'status': status})

    # 3. Parse Investigations.csv → dates
    with z.open('Investigations.csv') as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
            inv_id  = row.get('INVESTIGATION_ID','').strip()
            in_date = row.get('InDate','').strip()[:10]
            status  = row.get('Status','').strip()
            expiry  = row.get('ExpiryDate','').strip()[:10]
            if inv_id:
                investigations[inv_id] = {'date': in_date, 'status': status, 'expiry': expiry}

print(f'  Addresses: {len(addresses)} | Deficiencies: {len(deficiencies)} | Investigations: {len(investigations)}')

# 4. JOIN and insert violations
count = 0
for inv_id, descs in deficiencies.items():
    addr = addresses.get(inv_id)
    inv  = investigations.get(inv_id, {})
    if not addr: continue

    bld_id   = make_building_id(addr)
    in_date  = inv.get('date','')
    inv_status = inv.get('status','')
    expiry   = inv.get('expiry','')

    conn.execute('INSERT OR IGNORE INTO buildings (id, address) VALUES (?,?)', (bld_id, addr))

    for d in descs:
        desc     = d['desc']
        resolved = 1 if d['status'].upper() in ('CLOSED','RESOLVED','COMPLIED') else 0
        severity = _classify_severity(desc, SEVERITY)
        conn.execute('''
            INSERT INTO violations
                (building_id, source, violation_type, description, severity,
                 issued_date, resolved_date, resolved, raw_address)
            VALUES (?, 'city_toronto', 'Property Standards', ?, ?, ?, ?, ?, ?)
        ''', (bld_id, desc[:500], severity, in_date,
              expiry if resolved else None, resolved, addr))
        count += 1

conn.commit()
print(f'  ✅ Violations: {count} records stored')

# ── Recalculate ────────────────────────────────────────────────────────────
print('\n🧮 Recalculating NestScores...')
conn.execute('DELETE FROM building_scores')
conn.commit()
calculate_all_scores(conn)
print_summary(conn)
export_json(conn)
conn.close()
print('\n✅ All fixed!')
