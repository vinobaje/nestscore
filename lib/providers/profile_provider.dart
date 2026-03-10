import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/building.dart';
import '../models/review.dart';
import '../models/user_profile.dart';
import '../services/user_service.dart';
import 'auth_provider.dart';
import 'building_provider.dart';
import 'review_provider.dart';

final userServiceProvider = Provider<UserService>((ref) {
  return UserService();
});

/// Current user's profile (null if not signed in or no profile exists).
final userProfileProvider = FutureProvider<UserProfile?>((ref) async {
  final firebaseService = ref.watch(firebaseServiceProvider);
  final user = firebaseService.currentUser;
  if (user == null) return null;

  final userService = ref.read(userServiceProvider);
  var profile = await userService.getProfile(user.uid);

  // Auto-create profile on first access
  if (profile == null) {
    await userService.createProfile(user.uid);
    profile = await userService.getProfile(user.uid);
  }

  return profile;
});

/// Current user's reviews.
final userReviewsProvider = FutureProvider<List<Review>>((ref) async {
  final firebaseService = ref.watch(firebaseServiceProvider);
  final user = firebaseService.currentUser;
  if (user == null) return [];

  final userHash = firebaseService.getUserHash();
  return ref.read(reviewServiceProvider).getReviewsByUser(userHash);
});

/// Saved buildings (resolved from IDs to Building objects).
final savedBuildingsProvider = FutureProvider<List<Building>>((ref) async {
  final profile = await ref.watch(userProfileProvider.future);
  if (profile == null || profile.savedBuildings.isEmpty) return [];

  final buildingService = ref.read(buildingServiceProvider);
  final buildings = <Building>[];
  for (final id in profile.savedBuildings) {
    final b = await buildingService.getBuilding(id);
    if (b != null) buildings.add(b);
  }
  return buildings;
});
