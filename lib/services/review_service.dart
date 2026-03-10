import 'package:cloud_firestore/cloud_firestore.dart';
import '../models/review.dart';

class ReviewService {
  final FirebaseFirestore _db = FirebaseFirestore.instance;

  CollectionReference<Map<String, dynamic>> get _reviews =>
      _db.collection('reviews');

  /// Submit a new review.
  Future<void> submitReview(Review review) async {
    await _reviews.add(review.toFirestore());

    // Increment building review count
    await _db.collection('buildings').doc(review.buildingId).update({
      'reviewCount': FieldValue.increment(1),
    });
  }

  /// Get reviews for a building, newest first.
  Future<List<Review>> getReviewsForBuilding(
    String buildingId, {
    int limit = 20,
  }) async {
    final snapshot = await _reviews
        .where('buildingId', isEqualTo: buildingId)
        .orderBy('createdAt', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Review.fromFirestore(doc)).toList();
  }

  /// Get reviews by a specific user (by userHash), newest first.
  Future<List<Review>> getReviewsByUser(
    String userHash, {
    int limit = 20,
  }) async {
    final snapshot = await _reviews
        .where('userHash', isEqualTo: userHash)
        .orderBy('createdAt', descending: true)
        .limit(limit)
        .get();
    return snapshot.docs.map((doc) => Review.fromFirestore(doc)).toList();
  }

  /// Like a review.
  Future<void> likeReview(String reviewId) async {
    await _reviews.doc(reviewId).update({
      'likes': FieldValue.increment(1),
    });
  }

  /// Report a review.
  Future<void> reportReview(String reviewId) async {
    await _reviews.doc(reviewId).update({
      'reports': FieldValue.increment(1),
    });
  }
}
