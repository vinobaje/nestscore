import 'package:cloud_firestore/cloud_firestore.dart';

class Review {
  final String id;
  final String buildingId;
  final String userHash;
  final int overall;
  final int maintenance;
  final int noise;
  final int cleanliness;
  final int management;
  final String? comment;
  final List<String> photoUrls;
  final bool verified;
  final DateTime createdAt;
  final int likes;
  final int reports;

  Review({
    required this.id,
    required this.buildingId,
    required this.userHash,
    required this.overall,
    this.maintenance = 3,
    this.noise = 3,
    this.cleanliness = 3,
    this.management = 3,
    this.comment,
    this.photoUrls = const [],
    this.verified = false,
    required this.createdAt,
    this.likes = 0,
    this.reports = 0,
  });

  factory Review.fromFirestore(DocumentSnapshot doc) {
    final data = doc.data() as Map<String, dynamic>;
    return Review(
      id: doc.id,
      buildingId: data['buildingId'] ?? '',
      userHash: data['userHash'] ?? '',
      overall: data['overall'] ?? 3,
      maintenance: data['maintenance'] ?? 3,
      noise: data['noise'] ?? 3,
      cleanliness: data['cleanliness'] ?? 3,
      management: data['management'] ?? 3,
      comment: data['comment'],
      photoUrls: List<String>.from(data['photoUrls'] ?? []),
      verified: data['verified'] ?? false,
      createdAt: (data['createdAt'] as Timestamp?)?.toDate() ?? DateTime.now(),
      likes: data['likes'] ?? 0,
      reports: data['reports'] ?? 0,
    );
  }

  Map<String, dynamic> toFirestore() {
    return {
      'buildingId': buildingId,
      'userHash': userHash,
      'overall': overall,
      'maintenance': maintenance,
      'noise': noise,
      'cleanliness': cleanliness,
      'management': management,
      'comment': comment,
      'photoUrls': photoUrls,
      'verified': verified,
      'createdAt': FieldValue.serverTimestamp(),
      'likes': 0,
      'reports': 0,
    };
  }
}
