"""
NestScore — Building Enrichment Script
=======================================
Enriches buildings with:
  1. Building names from OpenStreetMap (Nominatim) — FREE
  2. Street View photo URLs from Google — FREE to generate

Usage:
    python3 enrich_buildings.py                          # Enrich all unenriched buildings
    python3 enrich_buildings.py --city Brampton          # Enrich only Brampton
    python3 enrich_buildings.py --city Mississauga,Montreal,Brampton  # Multiple cities
    python3 enrich_buildings.py --limit 100              # Test with 100 buildings
    python3 enrich_buildings.py --names-only             # Only fetch names (skip photos)

Rate limit: 1 request/sec (Nominatim policy)
Resume-friendly: skips buildings that already have data.
"""

import sqlite3
import requests
import time
import sys
import json

DB = 'nestscore.db'
STREET_VIEW_KEY = 'AIzaSyBbIfKpcp_LXcE9u7L0_oSl3S3_c9y3HHY'
NOMINATIM_URL = 'https://nominatim.openstreetmap.org'
HEADERS = {'User-Agent': 'NestScore/1.0 (nestscore.app; Toronto building data)'}

conn = sqlite3.connect(DB)
conn.row_factory = sqlite3.Row


def build_street_view_url(address=None, city=None, lat=None, lng=None):
    """Construct a Google Street View Static API URL.

    Prefers address-based URLs (camera points toward the building).
    Falls back to coordinate-based if no address provided.
    """
    if address and city:
        # Address-based: Google points camera toward the building
        import urllib.parse
        addr_str = f'{address.strip()}, {city}, Canada'
        location = urllib.parse.quote(addr_str)
    elif lat and lng:
        location = f'{lat},{lng}'
    else:
        return None
    return (
        f'https://maps.googleapis.com/maps/api/streetview'
        f'?size=800x600&location={location}'
        f'&fov=90&pitch=5&source=outdoor&key={STREET_VIEW_KEY}'
    )


def nominatim_reverse(lat, lng):
    """Reverse geocode lat/lng to get building name from OSM."""
    try:
        r = requests.get(
            f'{NOMINATIM_URL}/reverse',
            params={
                'lat': lat, 'lon': lng,
                'format': 'json',
                'addressdetails': 1,
                'zoom': 18,
            },
            headers=HEADERS,
            timeout=10,
        )
        if r.status_code == 200:
            data = r.json()
            return data.get('name'), data
    except Exception as e:
        print(f'    Nominatim reverse error: {e}')
    return None, None


def nominatim_search(address, city='Toronto', province='Ontario'):
    """Forward geocode address to get name + coordinates from OSM."""
    # Map cities to their province
    province_map = {
        'Toronto': 'Ontario',
        'Mississauga': 'Ontario',
        'Brampton': 'Ontario',
        'Montreal': 'Quebec',
    }
    prov = province_map.get(city, province)
    try:
        r = requests.get(
            f'{NOMINATIM_URL}/search',
            params={
                'q': f'{address}, {city}, {prov}, Canada',
                'format': 'json',
                'addressdetails': 1,
                'limit': 1,
            },
            headers=HEADERS,
            timeout=10,
        )
        if r.status_code == 200:
            results = r.json()
            if results:
                data = results[0]
                return data.get('name'), data.get('lat'), data.get('lon'), data
    except Exception as e:
        print(f'    Nominatim search error: {e}')
    return None, None, None, None


def is_useful_name(name, address):
    """Check if the Nominatim name is actually a building name (not a street or business)."""
    if not name:
        return False
    import re
    name_lower = name.lower().strip()
    addr_lower = address.lower().strip()

    # Skip if the name is just a house number or the address itself
    if name_lower.isdigit():
        return False
    if name_lower == addr_lower:
        return False
    addr_parts = addr_lower.split()
    if addr_parts and name_lower == addr_parts[0]:
        return False

    # Skip if name is a street name (contains street suffixes)
    street_suffixes = [
        'drive', 'street', 'avenue', 'road', 'boulevard', 'crescent',
        'court', 'way', 'trail', 'circle', 'lane', 'terrace', 'gate',
        'path', 'square', 'parkway', 'gardens', 'grove', 'mews', 'walk',
        'blvd', 'ave', 'rd', 'st', 'crt', 'cres', 'ct', 'pl', 'dr',
        'ln', 'tr', 'gr',
    ]
    name_words = name_lower.split()
    if name_words and name_words[-1] in street_suffixes:
        return False
    # "Street East", "Avenue West" etc.
    if len(name_words) >= 2 and name_words[-2] in street_suffixes:
        return False

    # Must contain building-related keywords to be considered a real name
    building_keywords = [
        'apartment', 'condo', 'residence', 'tower', 'manor', 'estate',
        'lodge', 'suites', 'loft', 'co-op', 'cooperative', 'plaza',
        'terrace', 'heights', 'house', 'homes', 'living', 'properties',
        'hotel', 'inn', 'village', 'landing', 'point', 'centre', 'center',
    ]
    # "The ..." is often a building name (The Ashley, The Hudson)
    if name_lower.startswith('the '):
        return True
    for kw in building_keywords:
        if kw in name_lower:
            return True
    # Name like "101 Erskine" matching address "101 ERSKINE AVE"
    if addr_parts and addr_parts[0].isdigit() and name_lower.startswith(addr_parts[0] + ' '):
        return True

    # Default: reject (likely a nearby business)
    return False


def main():
    limit = None
    cities = None
    names_only = '--names-only' in sys.argv

    if '--limit' in sys.argv:
        idx = sys.argv.index('--limit')
        limit = int(sys.argv[idx + 1])

    if '--city' in sys.argv:
        idx = sys.argv.index('--city')
        cities = [c.strip() for c in sys.argv[idx + 1].split(',')]

    # Get buildings that need enrichment
    conditions = []
    params = []

    if names_only:
        conditions.append('building_name IS NULL')
    else:
        conditions.append('(building_name IS NULL OR photo_url IS NULL)')

    if cities:
        placeholders = ','.join('?' for _ in cities)
        conditions.append(f'city IN ({placeholders})')
        params.extend(cities)

    where = ' AND '.join(conditions)
    query = f'''
        SELECT id, address, city, latitude, longitude, building_name, photo_url
        FROM buildings
        WHERE {where}
        ORDER BY latitude IS NOT NULL DESC, id
    '''
    if limit:
        query += f' LIMIT {limit}'

    buildings = conn.execute(query, params).fetchall()
    total = len(buildings)

    city_label = ', '.join(cities) if cities else 'All cities'
    mode = 'Names only' if names_only else 'Names + Photos'
    print(f'NestScore — Building Enrichment')
    print(f'=' * 50)
    print(f'  Cities: {city_label}')
    print(f'  Mode: {mode}')
    print(f'  Buildings to process: {total}')
    print(f'  Rate: 1 request/sec (Nominatim)')
    print(f'  Estimated time: {total // 60} minutes')
    print()

    enriched_names = 0
    enriched_photos = 0
    new_coords = 0

    for i, bld in enumerate(buildings):
        bld_id = bld['id']
        address = bld['address']
        city = bld['city'] or 'Toronto'
        lat = bld['latitude']
        lng = bld['longitude']
        has_name = bld['building_name'] is not None
        has_photo = bld['photo_url'] is not None

        name = None
        photo_url = None
        new_lat = None
        new_lng = None

        if lat and lng:
            # Has coordinates — use reverse geocode + Street View
            if not has_name:
                name, _ = nominatim_reverse(lat, lng)
                time.sleep(1.0)  # Nominatim rate limit

            if not has_photo and not names_only:
                photo_url = build_street_view_url(address=address, city=city)

        else:
            # No coordinates — use forward geocode (also gets coords)
            if not has_name:
                name, found_lat, found_lng, _ = nominatim_search(address, city=city)
                time.sleep(1.0)  # Nominatim rate limit

                if found_lat and found_lng:
                    new_lat = float(found_lat)
                    new_lng = float(found_lng)
                    if not has_photo and not names_only:
                        photo_url = build_street_view_url(address=address, city=city)

        # Validate the name
        useful_name = is_useful_name(name, address)

        # Update database
        updates = []
        params = []

        if useful_name and not has_name:
            updates.append('building_name = ?')
            params.append(name)
            enriched_names += 1

        if photo_url and not has_photo:
            updates.append('photo_url = ?')
            params.append(photo_url)
            enriched_photos += 1

        if new_lat and new_lng:
            updates.append('latitude = ?')
            updates.append('longitude = ?')
            params.extend([new_lat, new_lng])
            new_coords += 1

        if updates:
            params.append(bld_id)
            conn.execute(
                f'UPDATE buildings SET {", ".join(updates)} WHERE id = ?',
                params,
            )

        # Commit + progress every 100 buildings
        if (i + 1) % 100 == 0 or i == total - 1:
            conn.commit()
            elapsed = i + 1
            print(
                f'  {elapsed}/{total} '
                f'| names: {enriched_names} '
                f'| photos: {enriched_photos} '
                f'| new coords: {new_coords}'
            )

    conn.commit()

    # Final summary
    print()
    print('=' * 50)
    print('  ENRICHMENT COMPLETE')
    print('=' * 50)
    print(f'  Processed:    {total}')
    print(f'  Names found:  {enriched_names}')
    print(f'  Photos added: {enriched_photos}')
    print(f'  New coords:   {new_coords}')
    print()

    # Stats
    total_names = conn.execute(
        'SELECT COUNT(*) FROM buildings WHERE building_name IS NOT NULL'
    ).fetchone()[0]
    total_photos = conn.execute(
        'SELECT COUNT(*) FROM buildings WHERE photo_url IS NOT NULL'
    ).fetchone()[0]
    total_coords = conn.execute(
        'SELECT COUNT(*) FROM buildings WHERE latitude IS NOT NULL'
    ).fetchone()[0]

    print(f'  Total buildings with names:  {total_names}')
    print(f'  Total buildings with photos: {total_photos}')
    print(f'  Total buildings with coords: {total_coords}')

    conn.close()


if __name__ == '__main__':
    main()
