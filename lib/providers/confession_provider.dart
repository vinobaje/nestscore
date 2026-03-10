import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/confession.dart';
import '../services/confession_service.dart';
import 'auth_provider.dart';

final confessionServiceProvider = Provider<ConfessionService>((ref) {
  return ConfessionService();
});

/// Confessions for a specific building.
final buildingConfessionsProvider =
    FutureProvider.family<List<Confession>, String>((ref, buildingId) {
  return ref.read(confessionServiceProvider).getConfessionsForBuilding(buildingId);
});

/// City-wide confessions feed (newest first).
final cityConfessionsProvider = FutureProvider<List<Confession>>((ref) {
  return ref.read(confessionServiceProvider).getRecentConfessions();
});

/// Manages confession submission with auto sign-in.
class ConfessionSubmissionNotifier extends StateNotifier<AsyncValue<void>> {
  final Ref ref;

  ConfessionSubmissionNotifier(this.ref) : super(const AsyncValue.data(null));

  Future<bool> submit({
    required String buildingId,
    required String text,
  }) async {
    state = const AsyncValue.loading();
    try {
      final firebaseService = ref.read(firebaseServiceProvider);

      // Auto sign-in anonymously if not logged in
      if (firebaseService.currentUser == null) {
        await firebaseService.signInAnonymously();
      }

      final userHash = firebaseService.getUserHash();

      final confession = Confession(
        id: '',
        buildingId: buildingId,
        userHash: userHash,
        text: text.trim(),
        createdAt: DateTime.now(),
      );

      await ref.read(confessionServiceProvider).submitConfession(confession);

      // Invalidate caches so the UI refreshes
      ref.invalidate(buildingConfessionsProvider(buildingId));
      ref.invalidate(cityConfessionsProvider);

      state = const AsyncValue.data(null);
      return true;
    } catch (e, st) {
      state = AsyncValue.error(e, st);
      return false;
    }
  }
}

final confessionSubmissionProvider =
    StateNotifierProvider<ConfessionSubmissionNotifier, AsyncValue<void>>((ref) {
  return ConfessionSubmissionNotifier(ref);
});
