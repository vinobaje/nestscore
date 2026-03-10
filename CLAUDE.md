# NestScore — Claude Code Project Context

## What This Project Is
NestScore is a Flutter mobile app (iOS + Android) that scores condo and apartment
buildings across multiple Canadian cities using public government data. Think "Yelp
for buildings" — but pre-populated with real violations, fire inspection results,
RentSafe evaluations, and elevator data before any user submits a review.

**Tagline:** Transparency for renters and buyers. Accountability for property managers.

**Cities covered:** Toronto, Brampton, Mississauga, Montreal

---

## Owner
Vino — Stoney Creek Property Maintenance Inc., Toronto ON
Background: Flutter developer, existing App Store presence (Condo Super app)

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Mobile App | Flutter 3.x (Dart) — iOS + Android |
| State Management | Riverpod |
| Backend | Firebase (Firestore, Auth, Storage, Cloud Functions) |
| Maps | Google Maps Flutter SDK |
| Data Pipeline | Python 3 scrapers → SQLite → JSON → Firebase Firestore |
| AI Features | Claude API (building summaries, review analysis) |
| Subscriptions | RevenueCat (NestScore Pro) |
| Analytics | Firebase Analytics |
| Building Enrichment | Nominatim (OSM) for names, Google Street View Static API for photos |

---

## Project Structure

```
nestscore/
├── lib/                              # Flutter app
│   ├── main.dart
│   ├── app/
│   │   ├── app.dart
│   │   ├── router.dart               # GoRouter: /, /building/:id, /search, /leaderboard, /review/:id, /confession/:id, /feed, /profile
│   │   └── theme.dart                # Navy #1A3A5C, Teal #008B8B, Orange #E87E1B
│   ├── models/
│   │   ├── building.dart             # Core model: nestScore, buildingName, photoUrl, etc.
│   │   ├── review.dart               # Anonymous review with 5 rating categories
│   │   ├── confession.dart           # Anonymous building confession/post
│   │   ├── violation.dart
│   │   └── user_profile.dart
│   ├── services/
│   │   ├── firebase_service.dart     # Auth wrapper (anonymous sign-in, getUserHash SHA-256)
│   │   ├── building_service.dart     # Firestore queries with city filtering
│   │   ├── review_service.dart       # Submit, get, like, report reviews
│   │   ├── confession_service.dart   # Submit, get, like, report confessions
│   │   └── user_service.dart         # User profile CRUD, save/unsave buildings
│   ├── providers/                    # Riverpod providers
│   │   ├── building_provider.dart    # buildingProvider, mapBuildingsProvider, violationsProvider
│   │   ├── search_provider.dart      # searchQuery, searchResults, scoreFilter
│   │   ├── auth_provider.dart        # firebaseServiceProvider, authStateProvider
│   │   ├── review_provider.dart      # reviewServiceProvider, buildingReviewsProvider, submission
│   │   ├── confession_provider.dart  # confessionServiceProvider, building/city confessions
│   │   └── profile_provider.dart     # userProfileProvider, userReviewsProvider, savedBuildings
│   ├── screens/
│   │   ├── home/home_screen.dart     # Google Maps with colour-coded markers + city filter chips
│   │   ├── building/building_profile_screen.dart  # Street View hero + score + violations + reviews + confessions + bookmark
│   │   ├── search/search_screen.dart              # Debounced search + filters
│   │   ├── leaderboard/leaderboard_screen.dart    # Best / Most Issues tabs
│   │   ├── review/review_submission_screen.dart    # Star rating form (overall + 4 categories) + comment
│   │   ├── confession/confession_submission_screen.dart  # Anonymous post form
│   │   ├── confession/confessions_feed_screen.dart       # City-wide anonymous feed
│   │   └── profile/profile_screen.dart             # My Reviews, Saved Buildings, Notification prefs
│   └── widgets/
│       ├── score_badge.dart          # Coloured score pill (green/yellow/red)
│       ├── violation_card.dart       # Severity icon + description + date + status
│       ├── building_map_marker.dart  # Custom BitmapDescriptor with score colour
│       ├── star_rating.dart          # 5-star rating widget (interactive + read-only)
│       ├── review_card.dart          # Review display with stars, categories, like/report
│       └── confession_card.dart      # Anonymous confession card with like/report
│
├── fix2.py                           # Toronto scraper (v3 — CURRENT, correct fire + ZIP join)
├── mississauga_scraper.py            # Mississauga MARC ArcGIS scraper
├── montreal_scraper.py               # Montreal salubrity inspections (CKAN)
├── brampton_scraper.py               # Brampton Registered Rental Licensed Properties (ArcGIS)
├── tssa_scraper.py                   # TSSA live elevator outage scraper
├── tssa_historical_scraper.py        # TSSA historical elevator inspections (Wayback Machine CSVs)
├── enrich_buildings.py               # Building names (Nominatim) + Street View photo URLs
├── nestscore_test.py                 # Unit tests — 15/15 passing
│
├── nestscore.db                      # SQLite database (22,017 buildings — DO NOT DELETE)
├── nestscore_export.json             # Toronto export (14,496 buildings)
├── mississauga_export.json           # Mississauga export (364 buildings)
├── montreal_export.json              # Montreal export (1,933 buildings)
├── brampton_export.json              # Brampton export (5,224 buildings)
│
├── seed_firestore.js                 # Reads all export JSONs + SQLite → seeds Firestore
├── package.json                      # Node deps: firebase-admin, better-sqlite3
├── serviceAccountKey.json            # Firebase service account (DO NOT COMMIT)
│
├── tssa_installed_elevators.csv      # 46,936 devices (Wayback Machine)
├── tssa_inspections.csv              # 238,566 inspection records (Wayback Machine)
│
├── firebase.json                     # Firebase CLI config
├── .firebaserc                       # Project alias
├── firestore.rules                   # Public read buildings, auth-only create reviews/confessions, likes/reports update only
└── firestore.indexes.json            # Composite indexes: reviews(buildingId+createdAt), confessions(buildingId+createdAt), reviews(userHash+createdAt)
```

---

## Data Pipeline — Multi-City Scrapers

### Toronto (14,496 buildings)
```bash
python3 fix2.py      # ← v3, fully working — RentSafe + Fire + Property Standards
```
Data sources: RentSafe evaluations, fire inspections, property standards violations (ZIP with 3 CSVs).

### Mississauga (364 buildings)
```bash
python3 mississauga_scraper.py
```
Data source: MARC ArcGIS API (`maps.mississauga.ca/arcgis/rest/services/MARC`).

### Montreal (1,933 buildings)
```bash
python3 montreal_scraper.py
```
Data sources: Preventive salubrity inspections (component scores 1-4), convicted violators, salubrity inspections. Via CKAN API on `donnees.montreal.ca`.

### Brampton (5,224 buildings)
```bash
python3 brampton_scraper.py
```
Data source: Registered Rental Licensed Properties ArcGIS MapServer (`maps1.brampton.ca`). Limited scoring — only registration data (active/expired status).

### TSSA Elevator Data (Ontario-wide)
```bash
python3 tssa_scraper.py              # Live outage data from ea.tssa.org
python3 tssa_historical_scraper.py   # Historical inspections from Wayback Machine CSVs
```
Matches elevator data to existing buildings by address. Updates scores for buildings with shutdowns/inspection failures.

### Building Enrichment
```bash
python3 enrich_buildings.py                                   # All cities
python3 enrich_buildings.py --city Mississauga,Montreal,Brampton --names-only  # New cities only
python3 enrich_buildings.py --limit 100                       # Test run
```
- **Names:** Nominatim (OpenStreetMap) reverse geocode — ~810 real building names (strict filter: rejects street names and nearby businesses, keeps only names with building keywords like "apartments", "tower", "The ...")
- **Photos:** Google Street View Static API — address-based URLs (camera points toward building), 800×600, `source=outdoor`
- **Rate limit:** 1 req/sec (Nominatim policy)
- **Resume-friendly:** skips buildings that already have data

### Seeding Firestore
```bash
npm run seed          # Full seed (reads all export JSONs + SQLite enrichment data)
npm run seed:dry      # Dry run — count ops, no writes
```
The seed script (`seed_firestore.js`) reads building data from export JSONs and enrichment data (building_name, photo_url, updated coords) from SQLite via `getBuildingExtras` query.

---

## Toronto Open Data — Correct Resource IDs
Verified working resource IDs (confirmed March 8, 2026):

| Dataset | Package Name | Resource ID | Notes |
|---------|-------------|-------------|-------|
| RentSafe Evaluations 2023+ | `apartment-building-evaluation` | `244f7a02-da5c-425b-b55f-fbdd133dd732` | Datastore active |
| RentSafe Pre-2023 | `apartment-building-evaluation` | `b987be09-0c62-4d7d-928c-4a1ecaeaf3f3` | Datastore active |
| Fire Inspections | `highrise-residential-fire-inspection-results` | `679afc94-f5fa-449f-ac41-2a4aa317740d` | Datastore active |
| Property Standards | `municipal-licensing-and-standards-investigation-activity` | `5633cb87-19fc-4735-82af-80ad8b48657e` | ZIP only — 3 CSVs |
| Building Registration | `apartment-building-registration` | *(use package_show)* | Datastore active |

### API Base URL
```
https://ckan0.cf.opendata.inter.prod-toronto.ca/api/3/action
```

---

## ⚠️ Critical Column Name Gotchas

**RentSafe 2023+ columns use SPACES not underscores:**
```python
rec.get('SITE ADDRESS')                  # ✅ correct
rec.get('SITE_ADDRESS')                  # ❌ returns None
rec.get('CURRENT BUILDING EVAL SCORE')   # ✅ correct
```

**Fire inspections — 1 row per violation, not per inspection:**
```python
# ❌ WRONG — treating each row as a separate inspection gives 122,744 FAILs
# ✅ CORRECT — group by PropertyAddress, check for ANY open violation = FAIL
```

**Property Standards ZIP contains 3 files JOINed on INVESTIGATION_ID:**
```
Addresses.csv + Deficiencies.csv + Investigations.csv
Address: f"{House} {Street} {Type} {Direction}".upper()
```

**TSSA addresses use newlines, not commas:**
```python
# TSSA CSV: "401 Queens Quay W\nToronto ON M5V 2Y2\nCanada"
lines = addr.split('\n')  # Split on newlines first, NOT commas
```

**TSSA historical CSVs need latin-1 encoding** (from Wayback Machine):
```python
with open('tssa_installed_elevators.csv', 'r', encoding='latin-1') as f:
```

---

## NestScore Formula

```
Base score: 7.5 / 10.0

Deductions (last 3 years only):
  Minor violation unresolved:    -0.15 each (max -1.5)
  Major violation unresolved:    -0.30 each (max -2.0)
  Critical violation unresolved: -0.50 each (max -3.0)
  Fire inspection FAIL:          -1.50
  Elevator incident unresolved:  -0.50 each (max -1.5)
  TSSA shutdown:                 -0.75 each (max -1.5)
  TSSA inspection fail:          -0.10 each (max -0.5)
  RentSafe score < 50:           -1.00
  RentSafe score 50–70:          -0.50

Bonuses:
  RentSafe score > 85:           +0.50
  Zero violations in 3 years:    +1.00
  Building age < 5 years:        +0.50
  Positive resident reviews:     up to +2.00

All scores clamped to [1.0, 10.0]
```

### Severity Classification (violations)
- **critical:** fire, structural, collapse, electrical, gas, mould, asbestos
- **major:** water, heat, elevator, pest, rodent, cockroach, flood
- **minor:** paint, cosmetic, landscape, signage, parking

---

## Firebase Firestore Schema

```
buildings/{buildingId}
  ├── address, city, ward, postalCode
  ├── yearBuilt, unitCount, managementCo
  ├── buildingName, photoUrl                  ← enrichment data
  ├── nestScore (0-10), subScores{safety, maintenance, management}
  ├── latitude, longitude
  ├── violationCount, firePass, elevatorIssues
  ├── reviewCount, lastUpdated
  └── violations/{violationId}
        ├── type, description, severity
        ├── issuedDate, resolvedDate, resolved
        └── source
  └── fire_inspections/{auto}
        ├── inspectionDate, result, violationCount, notes
  └── rentsafe_evaluations/{auto}
        ├── evalYear, evalScore, categoryScores

reviews/{reviewId}
  ├── buildingId, userHash (anonymized SHA-256)
  ├── overall, maintenance, noise, cleanliness, management (1-5)
  ├── comment, photoUrls[]
  ├── verified (postal code check), createdAt
  └── likes, reports

confessions/{confessionId}
  ├── buildingId, userHash (anonymized SHA-256)
  ├── text (max 500 chars)
  ├── photoUrls[], createdAt
  ├── likes, reports
  └── flagged (auto-flag if reports exceed threshold)

users/{userId}
  ├── savedBuildings[], reviewIds[]
  ├── isPro, proExpiresAt
  └── notificationPrefs{neighbourPosted, monthlyReport}
```

---

## Google APIs Required

| API | Purpose | Status |
|-----|---------|--------|
| Maps SDK for iOS | Map display | Enabled |
| Maps SDK for Android | Map display | Enabled |
| Street View Static API | Building photos in profile header | **Must be enabled manually** |

API Key: `AIzaSyBbIfKpcp_LXcE9u7L0_oSl3S3_c9y3HHY`

Street View URLs use **address-based location** (not coordinates) so Google points the camera toward the correct building. Format:
```
https://maps.googleapis.com/maps/api/streetview?size=800x600&location={address},{city},Canada&fov=90&pitch=5&source=outdoor&key=...
```

---

## Brand & UI

- **Primary colour:** Navy `#1A3A5C`
- **Accent:** Teal `#008B8B`
- **Highlight:** Orange `#E87E1B`
- **Score colours:** Green `#00AA44` (8+), Yellow `#F5A623` (6–8), Red `#D0021B` (<6)
- **Font:** Inter (headings bold, body regular)
- Map markers are coloured dots with score overlaid (green/yellow/red)
- City filter chips on home screen (Toronto, Mississauga, Brampton, Montreal)

---

## Key Business Rules

1. **Reviews are always anonymous** — store SHA-256 hash of userId, never raw UID
2. **Government data takes priority** — public violation data cannot be removed by property managers
3. **Property managers CAN respond** to reviews (like Google Business) but cannot delete them
4. **Verified resident badge** — check if postal code matches building's postal code
5. **Score updates in real-time** — Cloud Function triggers on every new review or violation sync
6. **Pro features** ($4.99/month): full violation history, building comparison, PDF reports

---

## Current State (March 9, 2026)

### ✅ Data Pipeline — COMPLETE (Multi-City)
| Metric | Count |
|--------|-------|
| Total buildings scored | **22,017** |
| Toronto | **14,496** |
| Brampton | **5,224** |
| Montreal | **1,933** |
| Mississauga | **364** |
| Total violations stored | **32,202** |
| Unresolved violations | **19,202** |
| Fire inspections | **7,248** |
| Fire FAILs | **1,180** |
| RentSafe evaluations | **13,047** |
| Buildings with names | **810** (real condo/building names only) |
| Buildings with photos | **21,785** (address-based Street View URLs) |
| Buildings with coords | **21,785** |

### ✅ Firebase + Seeding — COMPLETE
- Firebase project created (Firestore, Auth, rules, indexes)
- `seed_firestore.js` loads all 4 city exports + SQLite enrichment
- ~74,514 Firestore operations per seed

### ✅ Flutter App — COMPLETE (Core + Engagement)
- **Core screens:** Home (map), Building Profile, Search, Leaderboard
- City filter chips, Google Maps markers, violation cards
- Building names displayed via `displayName` getter (fallback to title-cased address)
- Street View photos as hero image on building profile (CachedNetworkImage)
- Riverpod state management, GoRouter navigation

### ✅ Community & Engagement — COMPLETE
- **Reviews:** Star rating form (overall + 4 categories), review cards with like/report, auto anonymous sign-in
- **Confessions:** Anonymous building-specific posts, city-wide feed with pull-to-refresh
- **Profile:** My Reviews list, Saved Buildings, Notification preference toggles
- **Bookmark:** Save/unsave buildings from profile screen SliverAppBar action button
- Building profile now shows: Info → Scores → Fire Status → Violations → Reviews → Confessions
- Firestore rules deployed: reviews allow like/report updates, confessions collection live
- Composite indexes deployed: reviews(buildingId+createdAt), confessions(buildingId+createdAt), reviews(userHash+createdAt)

### ⏳ Not Started Yet
- ⏳ Cloud Functions (score recalculation, weekly data refresh)
- ⏳ Push notifications ("Neighbour Just Posted", monthly building report card)
- ⏳ Google Reviews integration (research needed — must respect ToS / no scraping)
- ⏳ NestScore Pro (RevenueCat)
- ⏳ App Store / Play Store submission
- ⏳ Ottawa data (addresses privacy-suppressed — not actionable)

---

## Commands Reference

```bash
# Run all scrapers
python3 fix2.py                    # Toronto (14,496 buildings)
python3 mississauga_scraper.py     # Mississauga (364 buildings)
python3 montreal_scraper.py        # Montreal (1,933 buildings)
python3 brampton_scraper.py        # Brampton (5,224 buildings)
python3 tssa_scraper.py            # TSSA elevator outages (Ontario-wide)
python3 tssa_historical_scraper.py # TSSA historical inspections

# Enrich buildings with names + photos
python3 enrich_buildings.py --city Toronto --names-only
python3 enrich_buildings.py --city Mississauga,Montreal,Brampton --names-only

# Quick database health check
python3 -c "
import sqlite3; conn = sqlite3.connect('nestscore.db')
for t in ['buildings','violations','fire_inspections','rentsafe_evaluations','building_scores']:
    print(t, conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0])
print('By city:')
for r in conn.execute('SELECT city, COUNT(*) FROM buildings GROUP BY city').fetchall():
    print(f'  {r[0]}: {r[1]}')
"

# Seed Firebase
npm run seed          # Full seed
npm run seed:dry      # Dry run (count ops, no writes)

# Flutter
flutter pub get
flutter run
flutter build ios
flutter build apk
```

---

## Monetization

| Stream | Price | Target |
|--------|-------|--------|
| NestScore Pro (consumer) | $4.99/month | Renters, buyers |
| Property Manager Dashboard | $299/month | Management companies |
| Real Estate Agent Pro | $99/month | Agents and brokers |
| Data API License | $1,000–5,000/month | Lenders, insurers |

---

## Competitors

| App | Market | Gap |
|-----|--------|-----|
| RateTheCondo.com | Toronto | Web only, no gov data |
| CondoEssentials | Toronto/GTA | Abandoned ~2018 |
| Openigloo | NYC only | Not in Canada |

**NestScore is the only mobile app combining government violation data + resident reviews
for the Canadian condo/apartment market — now across 4 cities.**

---

## Next Up — Google Reviews Research

**Goal:** Explore whether we can enrich buildings with Google reviews data legally.

**Key constraints:**
- Google Maps Platform ToS **prohibits scraping** Google Maps/Places content
- Google Places API has a **"Google Reviews Data" policy** — displaying reviews requires attribution and linking back to Google
- Alternatives to research:
  1. **Google Places API (New)** — `places.searchText()` or `places.getPlace()` returns `reviews[]` with author, rating, text. Allowed if you display Google attribution. Costs ~$17 per 1,000 requests (SKU: Place Details)
  2. **Only aggregate data** — just pull the average rating + total review count (not full review text) to minimize copyright concerns
  3. **Link out** — show "See X reviews on Google" with a deep link to Google Maps, no content copying
- **Never scrape** Google Maps HTML or use unofficial APIs — this violates ToS and risks API key revocation
- Safest approach: use Places API for `rating` (1-5) and `userRatingsTotal` only, display with Google attribution

---

## Known Issues & Gotchas

- **Python 3.9 on Mac** — use `object` instead of `int | None` type hints
- **urllib3 SSL warning** on Mac — harmless, caused by LibreSSL vs OpenSSL mismatch
- **Street View Static API** — must be enabled separately in Google Cloud Console (not auto-enabled with Maps SDK)
- **Nominatim building names** — most results are street names or nearby businesses; strict filter keeps only names with building keywords ("apartments", "tower", "The ...") — ~810 out of 22,017
- **TSSA address format** — uses newlines (`\n`) not commas; parser must split on newlines first
- **TSSA CSV encoding** — historical CSVs from Wayback Machine use `latin-1`, not `utf-8`
- **Brampton data** — only has registration status (active/expired), no violation details; scores are limited
- **Montreal data** — component scores (fondation, structure, etc.) on 1-4 scale, mapped to 10-point NestScore
- **Ottawa** — property standards addresses are privacy-suppressed in open data; not actionable without per-address web scraping
