import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:cached_network_image/cached_network_image.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../app/theme.dart';
import '../../models/building.dart';
import '../../models/confession.dart';
import '../../models/review.dart';
import '../../models/violation.dart';
import '../../providers/building_provider.dart';
import '../../providers/auth_provider.dart';
import '../../providers/confession_provider.dart';
import '../../providers/profile_provider.dart';
import '../../providers/review_provider.dart';
import '../../widgets/confession_card.dart';
import '../../widgets/review_card.dart';
import '../../widgets/score_badge.dart';
import '../../widgets/violation_card.dart';

class BuildingProfileScreen extends ConsumerWidget {
  final String buildingId;

  const BuildingProfileScreen({super.key, required this.buildingId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final buildingAsync = ref.watch(buildingProvider(buildingId));

    return Scaffold(
      body: buildingAsync.when(
        data: (building) {
          if (building == null) {
            return const Center(child: Text('Building not found'));
          }
          return _BuildingProfile(building: building, buildingId: buildingId);
        },
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(child: Text('Error: $e')),
      ),
    );
  }
}

class _BuildingProfile extends ConsumerWidget {
  final Building building;
  final String buildingId;

  const _BuildingProfile({required this.building, required this.buildingId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final violationsAsync = ref.watch(violationsProvider(buildingId));
    final reviewsAsync = ref.watch(buildingReviewsProvider(buildingId));
    final confessionsAsync = ref.watch(buildingConfessionsProvider(buildingId));

    return CustomScrollView(
      slivers: [
        // Header
        SliverAppBar(
          expandedHeight: 200,
          pinned: true,
          backgroundColor: NestColors.navy,
          actions: [
            _SaveBuildingButton(buildingId: buildingId),
          ],
          flexibleSpace: FlexibleSpaceBar(
            title: Text(
              building.displayName,
              style: const TextStyle(fontSize: 14),
            ),
            background: GestureDetector(
              onTap: building.hasCoordinates
                  ? () => _openStreetView(context, building)
                  : null,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  // Street View photo or gradient fallback
                  if (building.hasPhoto)
                    CachedNetworkImage(
                      imageUrl: building.photoUrl!,
                      fit: BoxFit.cover,
                      placeholder: (context, url) => Container(color: NestColors.navy),
                      errorWidget: (context, url, error) => Container(
                        decoration: const BoxDecoration(
                          gradient: LinearGradient(
                            begin: Alignment.topCenter,
                            end: Alignment.bottomCenter,
                            colors: [NestColors.navy, Color(0xFF0D2137)],
                          ),
                        ),
                      ),
                    )
                  else
                    Container(
                      decoration: const BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                          colors: [NestColors.navy, Color(0xFF0D2137)],
                        ),
                      ),
                    ),
                  // Dark overlay for text readability
                  Container(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [
                          Colors.black.withAlpha(80),
                          Colors.black.withAlpha(160),
                        ],
                      ),
                    ),
                  ),
                  // Score badge centered
                  Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const SizedBox(height: 40),
                        ScoreBadge.large(score: building.nestScore),
                        const SizedBox(height: 8),
                        const Text(
                          'NestScore',
                          style: TextStyle(color: Colors.white70, fontSize: 14),
                        ),
                      ],
                    ),
                  ),
                  // "Tap to explore" hint when photo exists
                  if (building.hasPhoto && building.hasCoordinates)
                    Positioned(
                      bottom: 36,
                      right: 12,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: Colors.black.withAlpha(120),
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(Icons.threesixty, color: Colors.white70, size: 14),
                            SizedBox(width: 4),
                            Text(
                              'Tap to explore',
                              style: TextStyle(color: Colors.white70, fontSize: 11),
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ),
        ),

        // Building Info
        SliverToBoxAdapter(child: _buildInfoSection(context)),

        // Sub-scores
        SliverToBoxAdapter(child: _buildSubScores(context)),

        // Fire Status
        SliverToBoxAdapter(child: _buildFireStatus(context)),

        // Violations Header
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 24, 16, 8),
            child: Row(
              children: [
                Text(
                  'Violations',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                    color: NestColors.navy.withAlpha(25),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    '${building.violationCount}',
                    style: const TextStyle(
                      color: NestColors.navy,
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),

        // Violations List
        violationsAsync.when(
          data: (violations) => _buildViolationsList(violations),
          loading: () => const SliverToBoxAdapter(
            child: Center(child: Padding(
              padding: EdgeInsets.all(32),
              child: CircularProgressIndicator(),
            )),
          ),
          error: (e, _) => SliverToBoxAdapter(
            child: Center(child: Text('Error loading violations: $e')),
          ),
        ),

        // Reviews Header + Write Review button
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 24, 16, 8),
            child: Row(
              children: [
                Text(
                  'Resident Reviews',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const SizedBox(width: 8),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                    color: NestColors.orange.withAlpha(25),
                    borderRadius: BorderRadius.circular(10),
                  ),
                  child: Text(
                    '${building.reviewCount}',
                    style: const TextStyle(
                      color: NestColors.orange,
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                const Spacer(),
                TextButton.icon(
                  onPressed: () => context.push(
                    '/review/$buildingId',
                    extra: building.displayName,
                  ),
                  icon: const Icon(Icons.rate_review_outlined, size: 18),
                  label: const Text('Write a Review'),
                  style: TextButton.styleFrom(
                    foregroundColor: NestColors.orange,
                  ),
                ),
              ],
            ),
          ),
        ),

        // Reviews List
        reviewsAsync.when(
          data: (reviews) => _buildReviewsList(context, ref, reviews),
          loading: () => const SliverToBoxAdapter(
            child: Center(child: Padding(
              padding: EdgeInsets.all(32),
              child: CircularProgressIndicator(),
            )),
          ),
          error: (e, _) => SliverToBoxAdapter(
            child: Center(child: Text('Error loading reviews: $e')),
          ),
        ),

        // Confessions Header + Post button
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 24, 16, 8),
            child: Row(
              children: [
                Text(
                  'Confessions',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.bold,
                      ),
                ),
                const Spacer(),
                TextButton.icon(
                  onPressed: () => context.push(
                    '/confession/$buildingId',
                    extra: building.displayName,
                  ),
                  icon: const Icon(Icons.chat_bubble_outline, size: 18),
                  label: const Text('Post'),
                  style: TextButton.styleFrom(
                    foregroundColor: NestColors.teal,
                  ),
                ),
              ],
            ),
          ),
        ),

        // Confessions List
        confessionsAsync.when(
          data: (confessions) => _buildConfessionsList(context, ref, confessions),
          loading: () => const SliverToBoxAdapter(
            child: Center(child: Padding(
              padding: EdgeInsets.all(32),
              child: CircularProgressIndicator(),
            )),
          ),
          error: (e, _) => SliverToBoxAdapter(
            child: Center(child: Text('Error loading confessions: $e')),
          ),
        ),

        // Bottom spacing
        const SliverToBoxAdapter(child: SizedBox(height: 32)),
      ],
    );
  }

  void _openStreetView(BuildContext context, Building building) async {
    if (!building.hasCoordinates) return;
    final lat = building.latitude!;
    final lng = building.longitude!;
    // Google Maps Street View URL — opens in Google Maps app or browser
    final url = Uri.parse(
      'https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=$lat,$lng',
    );
    if (await canLaunchUrl(url)) {
      await launchUrl(url, mode: LaunchMode.externalApplication);
    }
  }

  Widget _buildInfoSection(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(16),
      child: Card(
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              _infoRow(context, Icons.location_city, 'Address', building.displayAddress),
              if (building.managementCo != null && building.managementCo!.isNotEmpty)
                _infoRow(context, Icons.business, 'Management', building.managementCo!),
              if (building.yearBuilt != null)
                _infoRow(context, Icons.calendar_today, 'Year Built', '${building.yearBuilt}'),
              if (building.unitCount != null)
                _infoRow(context, Icons.apartment, 'Units', '${building.unitCount}'),
              if (building.ward != null && building.ward!.isNotEmpty)
                _infoRow(context, Icons.how_to_vote, 'Ward', building.ward!),
            ],
          ),
        ),
      ),
    );
  }

  Widget _infoRow(BuildContext context, IconData icon, String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Icon(icon, size: 18, color: NestColors.textSecondary),
          const SizedBox(width: 12),
          Text(
            '$label: ',
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: NestColors.textSecondary,
                ),
          ),
          Expanded(
            child: Text(
              value,
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    fontWeight: FontWeight.w500,
                  ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildSubScores(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Card(
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'Score Breakdown',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      fontWeight: FontWeight.bold,
                    ),
              ),
              const SizedBox(height: 12),
              _scoreBar(context, 'Safety', building.scoreSafety),
              const SizedBox(height: 8),
              _scoreBar(context, 'Maintenance', building.scoreMaintenance),
              const SizedBox(height: 8),
              _scoreBar(context, 'Management', building.scoreManagement),
            ],
          ),
        ),
      ),
    );
  }

  Widget _scoreBar(BuildContext context, String label, double score) {
    final color = NestColors.scoreColor(score);
    return Row(
      children: [
        SizedBox(
          width: 100,
          child: Text(label, style: Theme.of(context).textTheme.bodySmall),
        ),
        Expanded(
          child: ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: score / 10,
              backgroundColor: color.withAlpha(30),
              valueColor: AlwaysStoppedAnimation(color),
              minHeight: 8,
            ),
          ),
        ),
        const SizedBox(width: 8),
        SizedBox(
          width: 32,
          child: Text(
            score.toStringAsFixed(1),
            style: TextStyle(
              color: color,
              fontWeight: FontWeight.bold,
              fontSize: 13,
            ),
          ),
        ),
      ],
    );
  }

  Widget _buildFireStatus(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
      child: Card(
        margin: EdgeInsets.zero,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              Icon(
                building.firePass ? Icons.local_fire_department : Icons.warning,
                color: building.firePass ? NestColors.scoreGreen : NestColors.scoreRed,
              ),
              const SizedBox(width: 12),
              Text(
                'Fire Inspection',
                style: Theme.of(context).textTheme.bodyMedium,
              ),
              const Spacer(),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                decoration: BoxDecoration(
                  color: building.firePass
                      ? NestColors.scoreGreen.withAlpha(25)
                      : NestColors.scoreRed.withAlpha(25),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Text(
                  building.firePass ? 'PASS' : 'FAIL',
                  style: TextStyle(
                    color: building.firePass ? NestColors.scoreGreen : NestColors.scoreRed,
                    fontWeight: FontWeight.bold,
                    fontSize: 13,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  SliverList _buildReviewsList(BuildContext context, WidgetRef ref, List<Review> reviews) {
    if (reviews.isEmpty) {
      return SliverList(
        delegate: SliverChildListDelegate([
          Padding(
            padding: const EdgeInsets.all(32),
            child: Center(
              child: Column(
                children: [
                  const Icon(Icons.rate_review_outlined, size: 48, color: NestColors.textSecondary),
                  const SizedBox(height: 8),
                  const Text('No reviews yet'),
                  const SizedBox(height: 12),
                  ElevatedButton(
                    onPressed: () => context.push(
                      '/review/$buildingId',
                      extra: building.displayName,
                    ),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: NestColors.orange,
                    ),
                    child: const Text('Be the first to review'),
                  ),
                ],
              ),
            ),
          ),
        ]),
      );
    }

    return SliverList(
      delegate: SliverChildBuilderDelegate(
        (context, index) => ReviewCard(
          review: reviews[index],
          onLike: () => ref.read(reviewServiceProvider).likeReview(reviews[index].id),
          onReport: () => _confirmReport(context, ref, reviews[index].id),
        ),
        childCount: reviews.length,
      ),
    );
  }

  void _confirmReport(BuildContext context, WidgetRef ref, String reviewId) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Report Review'),
        content: const Text('Report this review as inappropriate?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () {
              ref.read(reviewServiceProvider).reportReview(reviewId);
              Navigator.pop(ctx);
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Review reported. Thank you.')),
              );
            },
            child: const Text('Report', style: TextStyle(color: NestColors.scoreRed)),
          ),
        ],
      ),
    );
  }

  SliverList _buildConfessionsList(BuildContext context, WidgetRef ref, List<Confession> confessions) {
    if (confessions.isEmpty) {
      return SliverList(
        delegate: SliverChildListDelegate([
          Padding(
            padding: const EdgeInsets.all(32),
            child: Center(
              child: Column(
                children: [
                  const Icon(Icons.chat_bubble_outline, size: 48, color: NestColors.textSecondary),
                  const SizedBox(height: 8),
                  const Text('No confessions yet'),
                  const SizedBox(height: 12),
                  ElevatedButton(
                    onPressed: () => context.push(
                      '/confession/$buildingId',
                      extra: building.displayName,
                    ),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: NestColors.teal,
                    ),
                    child: const Text('Be the first to post'),
                  ),
                ],
              ),
            ),
          ),
        ]),
      );
    }

    return SliverList(
      delegate: SliverChildBuilderDelegate(
        (context, index) => ConfessionCard(
          confession: confessions[index],
          onLike: () => ref.read(confessionServiceProvider).likeConfession(confessions[index].id),
          onReport: () => _confirmReportConfession(context, ref, confessions[index].id),
        ),
        childCount: confessions.length,
      ),
    );
  }

  void _confirmReportConfession(BuildContext context, WidgetRef ref, String confessionId) {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Report Post'),
        content: const Text('Report this post as inappropriate?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          TextButton(
            onPressed: () {
              ref.read(confessionServiceProvider).reportConfession(confessionId);
              Navigator.pop(ctx);
              ScaffoldMessenger.of(context).showSnackBar(
                const SnackBar(content: Text('Post reported. Thank you.')),
              );
            },
            child: const Text('Report', style: TextStyle(color: NestColors.scoreRed)),
          ),
        ],
      ),
    );
  }

  SliverList _buildViolationsList(List<Violation> violations) {
    if (violations.isEmpty) {
      return SliverList(
        delegate: SliverChildListDelegate([
          const Padding(
            padding: EdgeInsets.all(32),
            child: Center(
              child: Column(
                children: [
                  Icon(Icons.check_circle_outline, size: 48, color: NestColors.scoreGreen),
                  SizedBox(height: 8),
                  Text('No violations on record'),
                ],
              ),
            ),
          ),
        ]),
      );
    }

    return SliverList(
      delegate: SliverChildBuilderDelegate(
        (context, index) => Padding(
          padding: const EdgeInsets.symmetric(horizontal: 8),
          child: ViolationCard(violation: violations[index]),
        ),
        childCount: violations.length,
      ),
    );
  }
}

/// Bookmark button that saves/unsaves a building from the user's profile.
class _SaveBuildingButton extends ConsumerWidget {
  final String buildingId;

  const _SaveBuildingButton({required this.buildingId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final profileAsync = ref.watch(userProfileProvider);

    return profileAsync.when(
      data: (profile) {
        final isSaved = profile?.savedBuildings.contains(buildingId) ?? false;
        return IconButton(
          icon: Icon(
            isSaved ? Icons.bookmark : Icons.bookmark_border,
            color: Colors.white,
          ),
          tooltip: isSaved ? 'Remove from saved' : 'Save building',
          onPressed: () async {
            final firebaseService = ref.read(firebaseServiceProvider);

            // Auto sign-in if needed
            if (firebaseService.currentUser == null) {
              await firebaseService.signInAnonymously();
            }

            final userId = firebaseService.currentUser!.uid;
            final userService = ref.read(userServiceProvider);

            // Ensure profile exists
            final existingProfile = await userService.getProfile(userId);
            if (existingProfile == null) {
              await userService.createProfile(userId);
            }

            if (isSaved) {
              await userService.unsaveBuilding(userId, buildingId);
            } else {
              await userService.saveBuilding(userId, buildingId);
            }

            ref.invalidate(userProfileProvider);
            ref.invalidate(savedBuildingsProvider);

            if (context.mounted) {
              ScaffoldMessenger.of(context).showSnackBar(
                SnackBar(
                  content: Text(isSaved ? 'Removed from saved' : 'Building saved!'),
                  backgroundColor: isSaved ? NestColors.textSecondary : NestColors.scoreGreen,
                  duration: const Duration(seconds: 1),
                ),
              );
            }
          },
        );
      },
      loading: () => const IconButton(
        icon: Icon(Icons.bookmark_border, color: Colors.white),
        onPressed: null,
      ),
      error: (_, _) => IconButton(
        icon: const Icon(Icons.bookmark_border, color: Colors.white),
        onPressed: () async {
          final firebaseService = ref.read(firebaseServiceProvider);
          if (firebaseService.currentUser == null) {
            await firebaseService.signInAnonymously();
          }
          ref.invalidate(userProfileProvider);
        },
      ),
    );
  }
}
