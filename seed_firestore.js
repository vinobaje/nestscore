/**
 * NestScore — Firestore Seeding Script
 * =====================================
 * Seeds Firebase Firestore with building data from nestscore_export.json
 * and violation/fire/rentsafe subcollections from nestscore.db (SQLite).
 *
 * Prerequisites:
 *   1. Create Firebase project at console.firebase.google.com
 *   2. Download Service Account Key → save as serviceAccountKey.json
 *   3. npm install
 *
 * Usage:
 *   npm run seed          # Full seed
 *   npm run seed:dry      # Dry run (count ops, no writes)
 */

const admin = require('firebase-admin');
const Database = require('better-sqlite3');
const fs = require('fs');
const path = require('path');

// ── Config ──────────────────────────────────────────────────────────────────
const DRY_RUN = process.env.DRY_RUN === '1';
const BATCH_LIMIT = 499; // Firestore max is 500 per batch
const DB_PATH = path.join(__dirname, 'nestscore.db');
const EXPORT_PATH = path.join(__dirname, 'nestscore_export.json');
const SERVICE_ACCOUNT_PATH = path.join(__dirname, 'serviceAccountKey.json');

// ── Validate files exist ────────────────────────────────────────────────────
if (!fs.existsSync(EXPORT_PATH)) {
  console.error('ERROR: nestscore_export.json not found. Run fix2.py first.');
  process.exit(1);
}
if (!fs.existsSync(DB_PATH)) {
  console.error('ERROR: nestscore.db not found. Run fix2.py first.');
  process.exit(1);
}
if (!DRY_RUN && !fs.existsSync(SERVICE_ACCOUNT_PATH)) {
  console.error('ERROR: serviceAccountKey.json not found.');
  console.error('Download it from Firebase Console → Project Settings → Service Accounts');
  process.exit(1);
}

// ── Init Firebase Admin ─────────────────────────────────────────────────────
let db;
if (!DRY_RUN) {
  const serviceAccount = require(SERVICE_ACCOUNT_PATH);
  admin.initializeApp({
    credential: admin.credential.cert(serviceAccount),
  });
  db = admin.firestore();
}

// ── Open SQLite ─────────────────────────────────────────────────────────────
const sqlite = new Database(DB_PATH, { readonly: true });

// Prepared statements for subcollection data
const getViolations = sqlite.prepare(`
  SELECT source, violation_type, description, severity,
         issued_date, resolved_date, resolved, raw_address
  FROM violations WHERE building_id = ?
`);

const getFireInspections = sqlite.prepare(`
  SELECT inspection_date, result, violation_count, inspector_notes
  FROM fire_inspections WHERE building_id = ?
`);

const getRentsafe = sqlite.prepare(`
  SELECT eval_year, eval_score, category_scores
  FROM rentsafe_evaluations WHERE building_id = ?
`);

const getBuildingExtras = sqlite.prepare(`
  SELECT building_name, photo_url, latitude, longitude
  FROM buildings WHERE id = ?
`);

// ── Read export JSON(s) ──────────────────────────────────────────────────────
console.log('Reading nestscore_export.json...');
const exportData = JSON.parse(fs.readFileSync(EXPORT_PATH, 'utf8'));
const buildings = [...exportData.buildings];
console.log(`  Toronto: ${buildings.length} buildings`);

// Also load Mississauga if available
const MISS_EXPORT_PATH = path.join(__dirname, 'mississauga_export.json');
if (fs.existsSync(MISS_EXPORT_PATH)) {
  const missData = JSON.parse(fs.readFileSync(MISS_EXPORT_PATH, 'utf8'));
  buildings.push(...missData.buildings);
  console.log(`  Mississauga: ${missData.buildings.length} buildings`);
}

// Also load Montreal if available
const MTL_EXPORT_PATH = path.join(__dirname, 'montreal_export.json');
if (fs.existsSync(MTL_EXPORT_PATH)) {
  const mtlData = JSON.parse(fs.readFileSync(MTL_EXPORT_PATH, 'utf8'));
  buildings.push(...mtlData.buildings);
  console.log(`  Montreal: ${mtlData.buildings.length} buildings`);
}

// Also load Brampton if available
const BRM_EXPORT_PATH = path.join(__dirname, 'brampton_export.json');
if (fs.existsSync(BRM_EXPORT_PATH)) {
  const brmData = JSON.parse(fs.readFileSync(BRM_EXPORT_PATH, 'utf8'));
  buildings.push(...brmData.buildings);
  console.log(`  Brampton: ${brmData.buildings.length} buildings`);
}

console.log(`  Total: ${buildings.length} buildings\n`);

// ── Batch helper ────────────────────────────────────────────────────────────
let currentBatch = DRY_RUN ? null : db.batch();
let batchOps = 0;
let totalOps = 0;

async function flushBatch() {
  if (DRY_RUN || batchOps === 0) return;
  await currentBatch.commit();
  totalOps += batchOps;
  batchOps = 0;
  currentBatch = db.batch();
}

async function addToBatch(ref, data) {
  if (batchOps >= BATCH_LIMIT) {
    await flushBatch();
  }
  if (!DRY_RUN) {
    currentBatch.set(ref, data);
  }
  batchOps++;
}

// ── Main seeding function ───────────────────────────────────────────────────
async function seed() {
  const startTime = Date.now();
  const failed = [];
  let dryRunOps = 0;

  console.log(DRY_RUN ? '=== DRY RUN MODE (no writes) ===' : '=== SEEDING FIRESTORE ===');
  console.log('');

  for (let i = 0; i < buildings.length; i++) {
    const bld = buildings[i];

    try {
      // ── Building document ───────────────────────────────────────────────
      const buildingRef = DRY_RUN ? null : db.collection('buildings').doc(bld.id);

      // Get enriched data (building_name, photo_url, updated coords) from SQLite
      const extras = getBuildingExtras.get(bld.id) || {};

      const buildingData = {
        address: (bld.address || '').trim(),
        city: bld.city || 'Toronto',
        ward: bld.ward || null,
        postalCode: bld.postal_code || null,
        yearBuilt: bld.year_built || null,
        unitCount: bld.unit_count || null,
        managementCo: bld.management_co || null,
        buildingName: extras.building_name || null,
        photoUrl: extras.photo_url || null,
        nestScore: bld.nest_score ?? 7.5,
        subScores: {
          safety: bld.score_safety ?? 7.5,
          maintenance: bld.score_maintenance ?? 7.5,
          management: bld.score_management ?? 7.5,
        },
        latitude: extras.latitude || bld.latitude || null,
        longitude: extras.longitude || bld.longitude || null,
        reviewCount: 0,
        violationCount: bld.violation_count || 0,
        firePass: bld.fire_pass === 1,
        elevatorIssues: bld.elevator_issues || 0,
        lastUpdated: DRY_RUN ? null : admin.firestore.FieldValue.serverTimestamp(),
      };

      if (DRY_RUN) {
        dryRunOps++;
      } else {
        await addToBatch(buildingRef, buildingData);
      }

      // ── Violations subcollection ────────────────────────────────────────
      const violations = getViolations.all(bld.id);
      for (const v of violations) {
        const resolvedDate = v.resolved_date && v.resolved_date !== 'N/A'
          ? v.resolved_date : null;

        const violData = {
          type: v.violation_type || 'Property Standards',
          description: v.description || '',
          severity: v.severity || 'minor',
          issuedDate: v.issued_date || null,
          resolvedDate: resolvedDate,
          resolved: v.resolved === 1,
          source: v.source || 'city_toronto',
        };

        if (DRY_RUN) {
          dryRunOps++;
        } else {
          const violRef = buildingRef.collection('violations').doc();
          await addToBatch(violRef, violData);
        }
      }

      // ── Fire inspections subcollection ──────────────────────────────────
      const fires = getFireInspections.all(bld.id);
      for (const f of fires) {
        const fireData = {
          inspectionDate: f.inspection_date || null,
          result: f.result || 'UNKNOWN',
          violationCount: f.violation_count || 0,
          notes: f.inspector_notes || null,
        };

        if (DRY_RUN) {
          dryRunOps++;
        } else {
          const fireRef = buildingRef.collection('fire_inspections').doc();
          await addToBatch(fireRef, fireData);
        }
      }

      // ── RentSafe evaluations subcollection ──────────────────────────────
      const evals = getRentsafe.all(bld.id);
      for (const r of evals) {
        let categoryScores = null;
        if (r.category_scores) {
          try { categoryScores = JSON.parse(r.category_scores); } catch (_) {}
        }

        const rsData = {
          evalYear: r.eval_year || null,
          evalScore: r.eval_score || null,
          categoryScores: categoryScores,
        };

        if (DRY_RUN) {
          dryRunOps++;
        } else {
          const rsRef = buildingRef.collection('rentsafe_evaluations').doc();
          await addToBatch(rsRef, rsData);
        }
      }

    } catch (err) {
      console.error(`  FAILED: ${bld.id} — ${err.message}`);
      failed.push(bld.id);
    }

    // ── Progress ────────────────────────────────────────────────────────────
    if ((i + 1) % 100 === 0 || i === buildings.length - 1) {
      const ops = DRY_RUN ? dryRunOps : totalOps + batchOps;
      const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
      console.log(`  ${i + 1}/${buildings.length} buildings | ${ops.toLocaleString()} ops | ${elapsed}s`);
    }
  }

  // ── Final flush ─────────────────────────────────────────────────────────
  if (!DRY_RUN && batchOps > 0) {
    await flushBatch();
  }

  // ── Summary ─────────────────────────────────────────────────────────────
  const finalOps = DRY_RUN ? dryRunOps : totalOps;
  const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);

  console.log('\n' + '='.repeat(50));
  console.log(DRY_RUN ? '  DRY RUN COMPLETE' : '  SEEDING COMPLETE');
  console.log('='.repeat(50));
  console.log(`  Buildings:  ${buildings.length.toLocaleString()}`);
  console.log(`  Total ops:  ${finalOps.toLocaleString()}`);
  console.log(`  Failures:   ${failed.length}`);
  console.log(`  Time:       ${elapsed}s`);

  if (failed.length > 0) {
    console.log(`\n  Failed building IDs:`);
    failed.forEach(id => console.log(`    - ${id}`));
  }

  if (DRY_RUN) {
    console.log('\n  (No data was written — run without DRY_RUN=1 to seed Firestore)');
  }

  console.log('');
}

// ── Run ─────────────────────────────────────────────────────────────────────
seed()
  .then(() => {
    sqlite.close();
    process.exit(0);
  })
  .catch((err) => {
    console.error('Fatal error:', err);
    sqlite.close();
    process.exit(1);
  });
