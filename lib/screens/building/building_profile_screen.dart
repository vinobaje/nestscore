import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:cached_network_image/cached_network_image.dart';
import '../../app/theme.dart';
import '../../models/building.dart';
import '../../models/violation.dart';
import '../../providers/building_provider.dart';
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

    return CustomScrollView(
      slivers: [
        // Header
        SliverAppBar(
          expandedHeight: 200,
          pinned: true,
          backgroundColor: NestColors.navy,
          flexibleSpace: FlexibleSpaceBar(
            title: Text(
              building.displayName,
              style: const TextStyle(fontSize: 14),
            ),
            background: Stack(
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
              ],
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

        // Bottom spacing
        const SliverToBoxAdapter(child: SizedBox(height: 32)),
      ],
    );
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
