import 'package:cloud_firestore/cloud_firestore.dart';
import '../models/building.dart';
import '../models/violation.dart';

class BuildingService {
  final FirebaseFirestore _db = FirebaseFirestore.instance;

  CollectionReference<Map<String, dynamic>> get _buildings =>
      _db.collection('buildings');

  /// Get single building by ID.
  Future<Building?> getBuilding(String id) async {
    final doc = await _buildings.doc(id).get();
    if (!doc.exists) return null;
    return Building.fromFirestore(doc);
  }

  /// Get buildings with coordinates for map display.
  /// If [city] is provided, only returns buildings in that city.
  /// When no city is selected, queries each city separately for balanced coverage.
  Future<List<Building>> getBuildingsWithCoordinates({
    String? city,
    int limit = 2000,
  }) async {
    if (city != null) {
      // Single city — query by city, filter for coords client-side
      final snapshot = await _buildings
          .where('city', isEqualTo: city)
          .limit(limit)
          .get();
      return snapshot.docs
          .map((doc) => Building.fromFirestore(doc))
          .where((b) => b.hasCoordinates)
          .toList();
    }

    // All cities — query each city separately for balanced map coverage
    const cities = ['Toronto', 'Mississauga', 'Brampton', 'Montreal'];
    final perCity = limit ~/ cities.length; // ~500 per city
    final allBuildings = <Building>[];

    for (final c in cities) {
      final snapshot = await _buildings
          .where('city', isEqualTo: c)
          .limit(perCity)
          .get();
      allBuildings.addAll(
        snapshot.docs
            .map((doc) => Building.fromFirestore(doc))
            .where((b) => b.hasCoordinates),
      );
    }
    return allBuildings;
  }

  /// Search buildings by address prefix.
  Future<List<Building>> searchByAddress(String query, {int limit = 20}) async {
    final upper = query.toUpperCase().trim();
    if (upper.isEmpty) return [];

    final snapshot = await _buildings
        .where('address', isGreaterThanOrEqualTo: upper)
        .where('address', isLessThanOrEqualTo: '$upper\uf8ff')
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Building.fromFirestore(doc)).toList();
  }

  /// Get buildings filtered by score range.
  Future<List<Building>> getBuildingsByScore({
    double minScore = 0,
    double maxScore = 10,
    int limit = 50,
  }) async {
    final snapshot = await _buildings
        .where('nestScore', isGreaterThanOrEqualTo: minScore)
        .where('nestScore', isLessThanOrEqualTo: maxScore)
        .orderBy('nestScore', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Building.fromFirestore(doc)).toList();
  }

  /// Get top-scoring buildings for leaderboard.
  /// If [city] is provided, only returns buildings in that city.
  Future<List<Building>> getTopBuildings({String? city, int limit = 20}) async {
    Query<Map<String, dynamic>> query = _buildings;
    if (city != null) {
      query = query.where('city', isEqualTo: city);
    }
    final snapshot = await query
        .orderBy('nestScore', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Building.fromFirestore(doc)).toList();
  }

  /// Get lowest-scoring buildings for leaderboard.
  /// If [city] is provided, only returns buildings in that city.
  Future<List<Building>> getBottomBuildings({String? city, int limit = 20}) async {
    Query<Map<String, dynamic>> query = _buildings;
    if (city != null) {
      query = query.where('city', isEqualTo: city);
    }
    final snapshot = await query
        .orderBy('nestScore', descending: false)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Building.fromFirestore(doc)).toList();
  }

  /// Get list of all cities in the database.
  Future<List<String>> getAvailableCities() async {
    // Since Firestore doesn't have DISTINCT, we query a sample and extract cities
    final snapshot = await _buildings
        .orderBy('city')
        .limit(1000)
        .get();
    final cities = snapshot.docs
        .map((doc) => (doc.data()['city'] as String?) ?? 'Toronto')
        .toSet()
        .toList()
      ..sort();
    return cities;
  }

  /// Get violations subcollection for a building.
  Future<List<Violation>> getViolations(
    String buildingId, {
    int limit = 20,
    DocumentSnapshot? startAfter,
  }) async {
    var query = _buildings
        .doc(buildingId)
        .collection('violations')
        .orderBy('issuedDate', descending: true)
        .limit(limit);

    if (startAfter != null) {
      query = query.startAfterDocument(startAfter);
    }

    final snapshot = await query.get();
    return snapshot.docs.map((doc) => Violation.fromFirestore(doc)).toList();
  }

  /// Get violation count for a building.
  Future<int> getViolationCount(String buildingId) async {
    final snapshot = await _buildings
        .doc(buildingId)
        .collection('violations')
        .count()
        .get();
    return snapshot.count ?? 0;
  }
}
