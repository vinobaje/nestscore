import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../app/theme.dart';
import '../../providers/auth_provider.dart';
import '../../providers/profile_provider.dart';
import '../../widgets/score_badge.dart';
import '../../widgets/star_rating.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final firebaseService = ref.watch(firebaseServiceProvider);
    final user = firebaseService.currentUser;

    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: user == null
          ? _buildSignedOut(context, ref)
          : _buildSignedIn(context, ref),
    );
  }

  Widget _buildSignedOut(BuildContext context, WidgetRef ref) {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.person_outline, size: 64, color: NestColors.textSecondary),
          const SizedBox(height: 16),
          Text(
            'Not signed in',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          const Text(
            'Sign in to save buildings and track your reviews.',
            style: TextStyle(color: NestColors.textSecondary),
          ),
          const SizedBox(height: 24),
          ElevatedButton(
            onPressed: () async {
              await ref.read(firebaseServiceProvider).signInAnonymously();
              ref.invalidate(userProfileProvider);
              ref.invalidate(userReviewsProvider);
            },
            child: const Text('Continue Anonymously'),
          ),
        ],
      ),
    );
  }

  Widget _buildSignedIn(BuildContext context, WidgetRef ref) {
    final profileAsync = ref.watch(userProfileProvider);
    final reviewsAsync = ref.watch(userReviewsProvider);
    final savedAsync = ref.watch(savedBuildingsProvider);

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // User card
          Card(
            margin: EdgeInsets.zero,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  CircleAvatar(
                    radius: 24,
                    backgroundColor: NestColors.navy.withAlpha(20),
                    child: const Icon(Icons.person, size: 28, color: NestColors.navy),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Anonymous User',
                          style: Theme.of(context).textTheme.titleSmall?.copyWith(
                                fontWeight: FontWeight.bold,
                              ),
                        ),
                        const Text(
                          'Your identity is always protected',
                          style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    onPressed: () async {
                      await ref.read(firebaseServiceProvider).signOut();
                      ref.invalidate(userProfileProvider);
                      ref.invalidate(userReviewsProvider);
                      ref.invalidate(savedBuildingsProvider);
                    },
                    icon: const Icon(Icons.logout, color: NestColors.textSecondary),
                    tooltip: 'Sign out',
                  ),
                ],
              ),
            ),
          ),

          const SizedBox(height: 24),

          // My Reviews
          Text(
            'My Reviews',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
          ),
          const SizedBox(height: 8),
          reviewsAsync.when(
            data: (reviews) {
              if (reviews.isEmpty) {
                return Card(
                  margin: EdgeInsets.zero,
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Center(
                      child: Column(
                        children: [
                          const Icon(Icons.rate_review_outlined,
                              size: 36, color: NestColors.textSecondary),
                          const SizedBox(height: 8),
                          const Text('No reviews yet'),
                          const SizedBox(height: 4),
                          Text(
                            'Visit a building to write your first review.',
                            style: TextStyle(
                                color: NestColors.textSecondary, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }
              return Column(
                children: reviews.map((review) => Card(
                  margin: const EdgeInsets.only(bottom: 6),
                  child: ListTile(
                    leading: StarRating.small(rating: review.overall),
                    title: Text(
                      review.buildingId.replaceAll('_', ' '),
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: review.comment != null
                        ? Text(
                            review.comment!,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 12),
                          )
                        : null,
                    trailing: const Icon(Icons.chevron_right, size: 18),
                    onTap: () => context.push('/building/${review.buildingId}'),
                  ),
                )).toList(),
              );
            },
            loading: () => const Center(child: Padding(
              padding: EdgeInsets.all(24),
              child: CircularProgressIndicator(),
            )),
            error: (e, _) => Text('Error: $e'),
          ),

          const SizedBox(height: 24),

          // Saved Buildings
          Text(
            'Saved Buildings',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
          ),
          const SizedBox(height: 8),
          savedAsync.when(
            data: (buildings) {
              if (buildings.isEmpty) {
                return Card(
                  margin: EdgeInsets.zero,
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Center(
                      child: Column(
                        children: [
                          const Icon(Icons.bookmark_border,
                              size: 36, color: NestColors.textSecondary),
                          const SizedBox(height: 8),
                          const Text('No saved buildings'),
                          const SizedBox(height: 4),
                          Text(
                            'Tap the bookmark icon on a building to save it.',
                            style: TextStyle(
                                color: NestColors.textSecondary, fontSize: 12),
                          ),
                        ],
                      ),
                    ),
                  ),
                );
              }
              return Column(
                children: buildings.map((b) => Card(
                  margin: const EdgeInsets.only(bottom: 6),
                  child: ListTile(
                    leading: ScoreBadge.small(score: b.nestScore),
                    title: Text(
                      b.displayName,
                      style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w500),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Text(
                      b.displayAddress,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 12),
                    ),
                    trailing: const Icon(Icons.chevron_right, size: 18),
                    onTap: () => context.push('/building/${b.id}'),
                  ),
                )).toList(),
              );
            },
            loading: () => const Center(child: Padding(
              padding: EdgeInsets.all(24),
              child: CircularProgressIndicator(),
            )),
            error: (e, _) => Text('Error: $e'),
          ),

          const SizedBox(height: 24),

          // Notification Preferences
          Text(
            'Notifications',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
          ),
          const SizedBox(height: 8),
          profileAsync.when(
            data: (profile) {
              final prefs = profile?.notificationPrefs ?? {};
              return Card(
                margin: EdgeInsets.zero,
                child: Column(
                  children: [
                    SwitchListTile(
                      title: const Text('Neighbour posted', style: TextStyle(fontSize: 14)),
                      subtitle: const Text(
                        'Get notified when someone reviews your saved buildings',
                        style: TextStyle(fontSize: 12),
                      ),
                      value: prefs['neighbourPosted'] ?? true,
                      activeTrackColor: NestColors.teal,
                      onChanged: (val) => _updatePref(ref, 'neighbourPosted', val, prefs),
                    ),
                    const Divider(height: 1),
                    SwitchListTile(
                      title: const Text('Monthly report card', style: TextStyle(fontSize: 14)),
                      subtitle: const Text(
                        'Monthly summary of saved building scores',
                        style: TextStyle(fontSize: 12),
                      ),
                      value: prefs['monthlyReport'] ?? true,
                      activeTrackColor: NestColors.teal,
                      onChanged: (val) => _updatePref(ref, 'monthlyReport', val, prefs),
                    ),
                  ],
                ),
              );
            },
            loading: () => const SizedBox.shrink(),
            error: (_, _) => const SizedBox.shrink(),
          ),

          const SizedBox(height: 32),
        ],
      ),
    );
  }

  void _updatePref(WidgetRef ref, String key, bool value, Map<String, bool> currentPrefs) {
    final firebaseService = ref.read(firebaseServiceProvider);
    final user = firebaseService.currentUser;
    if (user == null) return;

    final newPrefs = Map<String, bool>.from(currentPrefs);
    newPrefs[key] = value;

    ref.read(userServiceProvider).updateNotificationPrefs(user.uid, newPrefs);
    ref.invalidate(userProfileProvider);
  }
}
