import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../app/theme.dart';
import '../../models/building.dart';
import '../../providers/building_provider.dart';
import '../../widgets/score_badge.dart';

class LeaderboardScreen extends ConsumerWidget {
  const LeaderboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Leaderboard'),
          backgroundColor: NestColors.navy,
          bottom: const TabBar(
            indicatorColor: NestColors.orange,
            labelColor: Colors.white,
            unselectedLabelColor: Colors.white60,
            tabs: [
              Tab(text: 'Best'),
              Tab(text: 'Most Issues'),
              Tab(text: 'Improved'),
            ],
          ),
        ),
        body: TabBarView(
          children: [
            _RankedBuildingList(provider: topBuildingsProvider, medal: true),
            _RankedBuildingList(provider: bottomBuildingsProvider, medal: false),
            _buildComingSoon(),
          ],
        ),
      ),
    );
  }

  Widget _buildComingSoon() {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.trending_up, size: 64, color: NestColors.textSecondary.withAlpha(100)),
          const SizedBox(height: 16),
          const Text(
            'Most Improved',
            style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18),
          ),
          const SizedBox(height: 8),
          Text(
            'Available after the next data refresh',
            style: TextStyle(color: NestColors.textSecondary),
          ),
        ],
      ),
    );
  }
}

class _RankedBuildingList extends ConsumerWidget {
  final FutureProvider<List<Building>> provider;
  final bool medal;

  const _RankedBuildingList({required this.provider, required this.medal});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final buildingsAsync = ref.watch(provider);

    return buildingsAsync.when(
      data: (buildings) => ListView.builder(
        padding: const EdgeInsets.symmetric(vertical: 8),
        itemCount: buildings.length,
        itemBuilder: (context, index) => _RankedTile(
          building: buildings[index],
          rank: index + 1,
          showMedal: medal,
        ),
      ),
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => Center(child: Text('Error: $e')),
    );
  }
}

class _RankedTile extends StatelessWidget {
  final Building building;
  final int rank;
  final bool showMedal;

  const _RankedTile({
    required this.building,
    required this.rank,
    required this.showMedal,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        onTap: () => context.push('/building/${building.id}'),
        borderRadius: BorderRadius.circular(12),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
          child: Row(
            children: [
              // Rank
              SizedBox(
                width: 36,
                child: _buildRank(),
              ),
              const SizedBox(width: 12),

              // Score badge
              ScoreBadge(score: building.nestScore),
              const SizedBox(width: 12),

              // Building info
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      building.displayName,
                      style: const TextStyle(fontWeight: FontWeight.w500),
                      overflow: TextOverflow.ellipsis,
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${building.city}${building.violationCount > 0 ? ' \u00b7 ${building.violationCount} violations' : ''}${building.unitCount != null ? ' \u00b7 ${building.unitCount} units' : ''}',
                      style: TextStyle(
                        color: NestColors.textSecondary,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),

              const Icon(Icons.chevron_right, color: NestColors.textSecondary),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildRank() {
    if (showMedal && rank <= 3) {
      final colors = [
        const Color(0xFFFFD700), // Gold
        const Color(0xFFC0C0C0), // Silver
        const Color(0xFFCD7F32), // Bronze
      ];
      return Container(
        width: 28,
        height: 28,
        decoration: BoxDecoration(
          color: colors[rank - 1],
          shape: BoxShape.circle,
        ),
        child: Center(
          child: Text(
            '$rank',
            style: const TextStyle(
              color: Colors.white,
              fontWeight: FontWeight.bold,
              fontSize: 13,
            ),
          ),
        ),
      );
    }
    return Text(
      '#$rank',
      style: TextStyle(
        color: NestColors.textSecondary,
        fontWeight: FontWeight.bold,
        fontSize: 14,
      ),
    );
  }
}
