import 'package:cloud_firestore/cloud_firestore.dart';
import '../models/user_profile.dart';

class UserService {
  final FirebaseFirestore _db = FirebaseFirestore.instance;

  CollectionReference<Map<String, dynamic>> get _users =>
      _db.collection('users');

  /// Get user profile by ID.
  Future<UserProfile?> getProfile(String userId) async {
    final doc = await _users.doc(userId).get();
    if (!doc.exists) return null;
    return UserProfile.fromFirestore(doc);
  }

  /// Create a new empty user profile.
  Future<void> createProfile(String userId) async {
    await _users.doc(userId).set({
      'savedBuildings': [],
      'reviewIds': [],
      'isPro': false,
      'proExpiresAt': null,
      'notificationPrefs': {
        'neighbourPosted': true,
        'monthlyReport': true,
      },
    });
  }

  /// Save a building to user's favorites.
  Future<void> saveBuilding(String userId, String buildingId) async {
    await _users.doc(userId).update({
      'savedBuildings': FieldValue.arrayUnion([buildingId]),
    });
  }

  /// Remove a building from user's favorites.
  Future<void> unsaveBuilding(String userId, String buildingId) async {
    await _users.doc(userId).update({
      'savedBuildings': FieldValue.arrayRemove([buildingId]),
    });
  }

  /// Update notification preferences.
  Future<void> updateNotificationPrefs(
    String userId,
    Map<String, bool> prefs,
  ) async {
    await _users.doc(userId).update({
      'notificationPrefs': prefs,
    });
  }
}
