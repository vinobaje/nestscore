import 'package:cloud_firestore/cloud_firestore.dart';

class UserProfile {
  final String userId;
  final List<String> savedBuildings;
  final List<String> reviewIds;
  final bool isPro;
  final DateTime? proExpiresAt;
  final Map<String, bool> notificationPrefs;

  UserProfile({
    required this.userId,
    this.savedBuildings = const [],
    this.reviewIds = const [],
    this.isPro = false,
    this.proExpiresAt,
    this.notificationPrefs = const {},
  });

  factory UserProfile.fromFirestore(DocumentSnapshot doc) {
    final data = doc.data() as Map<String, dynamic>;
    return UserProfile(
      userId: doc.id,
      savedBuildings: List<String>.from(data['savedBuildings'] ?? []),
      reviewIds: List<String>.from(data['reviewIds'] ?? []),
      isPro: data['isPro'] ?? false,
      proExpiresAt: (data['proExpiresAt'] as Timestamp?)?.toDate(),
      notificationPrefs: Map<String, bool>.from(data['notificationPrefs'] ?? {}),
    );
  }

  Map<String, dynamic> toFirestore() {
    return {
      'savedBuildings': savedBuildings,
      'reviewIds': reviewIds,
      'isPro': isPro,
      'proExpiresAt': proExpiresAt != null ? Timestamp.fromDate(proExpiresAt!) : null,
      'notificationPrefs': notificationPrefs,
    };
  }
}
