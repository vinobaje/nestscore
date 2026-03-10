import 'package:cloud_firestore/cloud_firestore.dart';
import '../models/confession.dart';

class ConfessionService {
  final FirebaseFirestore _db = FirebaseFirestore.instance;

  CollectionReference<Map<String, dynamic>> get _confessions =>
      _db.collection('confessions');

  /// Submit a new confession.
  Future<void> submitConfession(Confession confession) async {
    await _confessions.add(confession.toFirestore());
  }

  /// Get confessions for a specific building, newest first.
  Future<List<Confession>> getConfessionsForBuilding(
    String buildingId, {
    int limit = 30,
  }) async {
    final snapshot = await _confessions
        .where('buildingId', isEqualTo: buildingId)
        .orderBy('createdAt', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Confession.fromFirestore(doc)).toList();
  }

  /// Get recent confessions across all buildings (city-wide feed).
  Future<List<Confession>> getRecentConfessions({int limit = 50}) async {
    final snapshot = await _confessions
        .orderBy('createdAt', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Confession.fromFirestore(doc)).toList();
  }

  /// Like a confession.
  Future<void> likeConfession(String confessionId) async {
    await _confessions.doc(confessionId).update({
      'likes': FieldValue.increment(1),
    });
  }

  /// Report a confession.
  Future<void> reportConfession(String confessionId) async {
    await _confessions.doc(confessionId).update({
      'reports': FieldValue.increment(1),
    });
  }
}
