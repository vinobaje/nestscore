import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/building.dart';
import '../models/violation.dart';
import '../services/building_service.dart';

final buildingServiceProvider = Provider<BuildingService>((ref) {
  return BuildingService();
});

/// Currently selected city filter (null = all cities).
final selectedCityProvider = StateProvider<String?>((ref) => null);

/// Available cities in the database.
final availableCitiesProvider = FutureProvider<List<String>>((ref) {
  return ref.read(buildingServiceProvider).getAvailableCities();
});

/// Single building by ID.
final buildingProvider =
    FutureProvider.family<Building?, String>((ref, id) {
  return ref.read(buildingServiceProvider).getBuilding(id);
});

/// Buildings with map coordinates (filtered by selected city).
final mapBuildingsProvider = FutureProvider<List<Building>>((ref) {
  final city = ref.watch(selectedCityProvider);
  return ref.read(buildingServiceProvider).getBuildingsWithCoordinates(city: city);
});

/// Violations for a building.
final violationsProvider =
    FutureProvider.family<List<Violation>, String>((ref, buildingId) {
  return ref.read(buildingServiceProvider).getViolations(buildingId);
});

/// Top 20 buildings for leaderboard (filtered by selected city).
final topBuildingsProvider = FutureProvider<List<Building>>((ref) {
  final city = ref.watch(selectedCityProvider);
  return ref.read(buildingServiceProvider).getTopBuildings(city: city);
});

/// Bottom 20 buildings for leaderboard (filtered by selected city).
final bottomBuildingsProvider = FutureProvider<List<Building>>((ref) {
  final city = ref.watch(selectedCityProvider);
  return ref.read(buildingServiceProvider).getBottomBuildings(city: city);
});
