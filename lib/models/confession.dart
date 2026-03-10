import 'package:cloud_firestore/cloud_firestore.dart';

class Confession {
  final String id;
  final String buildingId;
  final String userHash;
  final String text;
  final List<String> photoUrls;
  final DateTime createdAt;
  final int likes;
  final int reports;
  final bool flagged;

  Confession({
    required this.id,
    required this.buildingId,
    required this.userHash,
    required this.text,
    this.photoUrls = const [],
    required this.createdAt,
    this.likes = 0,
    this.reports = 0,
    this.flagged = false,
  });

  factory Confession.fromFirestore(DocumentSnapshot doc) {
    final data = doc.data() as Map<String, dynamic>;
    return Confession(
      id: doc.id,
      buildingId: data['buildingId'] ?? '',
      userHash: data['userHash'] ?? '',
      text: data['text'] ?? '',
      photoUrls: List<String>.from(data['photoUrls'] ?? []),
      createdAt: (data['createdAt'] as Timestamp?)?.toDate() ?? DateTime.now(),
      likes: data['likes'] ?? 0,
      reports: data['reports'] ?? 0,
      flagged: data['flagged'] ?? false,
    );
  }

  Map<String, dynamic> toFirestore() {
    return {
      'buildingId': buildingId,
      'userHash': userHash,
      'text': text,
      'photoUrls': photoUrls,
      'createdAt': FieldValue.serverTimestamp(),
      'likes': 0,
      'reports': 0,
      'flagged': false,
    };
  }
}
