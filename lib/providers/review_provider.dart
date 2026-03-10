import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/review.dart';
import '../services/review_service.dart';
import 'auth_provider.dart';

final reviewServiceProvider = Provider<ReviewService>((ref) {
  return ReviewService();
});

/// Reviews for a specific building.
final buildingReviewsProvider =
    FutureProvider.family<List<Review>, String>((ref, buildingId) {
  return ref.read(reviewServiceProvider).getReviewsForBuilding(buildingId);
});

/// Manages review submission with auto sign-in.
class ReviewSubmissionNotifier extends StateNotifier<AsyncValue<void>> {
  final Ref ref;

  ReviewSubmissionNotifier(this.ref) : super(const AsyncValue.data(null));

  Future<bool> submit({
    required String buildingId,
    required int overall,
    int maintenance = 3,
    int noise = 3,
    int cleanliness = 3,
    int management = 3,
    String? comment,
  }) async {
    state = const AsyncValue.loading();
    try {
      final firebaseService = ref.read(firebaseServiceProvider);

      // Auto sign-in anonymously if not logged in
      if (firebaseService.currentUser == null) {
        await firebaseService.signInAnonymously();
      }

      final userHash = firebaseService.getUserHash();

      final review = Review(
        id: '', // Firestore auto-generates
        buildingId: buildingId,
        userHash: userHash,
        overall: overall,
        maintenance: maintenance,
        noise: noise,
        cleanliness: cleanliness,
        management: management,
        comment: comment?.trim().isEmpty == true ? null : comment?.trim(),
        createdAt: DateTime.now(), // Server timestamp used in toFirestore()
      );

      await ref.read(reviewServiceProvider).submitReview(review);

      // Invalidate caches so the UI refreshes
      ref.invalidate(buildingReviewsProvider(buildingId));

      state = const AsyncValue.data(null);
      return true;
    } catch (e, st) {
      state = AsyncValue.error(e, st);
      return false;
    }
  }
}

final reviewSubmissionProvider =
    StateNotifierProvider<ReviewSubmissionNotifier, AsyncValue<void>>((ref) {
  return ReviewSubmissionNotifier(ref);
});
