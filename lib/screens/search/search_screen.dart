import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import '../../app/theme.dart';
import '../../models/building.dart';
import '../../providers/search_provider.dart';
import '../../widgets/score_badge.dart';

class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({super.key});

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _searchController = TextEditingController();
  Timer? _debounce;

  @override
  void dispose() {
    _searchController.dispose();
    _debounce?.cancel();
    super.dispose();
  }

  void _onSearchChanged(String query) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 300), () {
      ref.read(searchQueryProvider.notifier).state = query;
    });
  }

  @override
  Widget build(BuildContext context) {
    final resultsAsync = ref.watch(searchResultsProvider);
    final query = ref.watch(searchQueryProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Search Buildings'),
        backgroundColor: NestColors.navy,
      ),
      body: Column(
        children: [
          // Search field
          Padding(
            padding: const EdgeInsets.all(16),
            child: TextField(
              controller: _searchController,
              onChanged: _onSearchChanged,
              autofocus: true,
              decoration: InputDecoration(
                hintText: 'Enter building address...',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: query.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          _searchController.clear();
                          ref.read(searchQueryProvider.notifier).state = '';
                        },
                      )
                    : null,
              ),
            ),
          ),

          // Results
          Expanded(
            child: query.length < 3
                ? _buildSearchHint()
                : resultsAsync.when(
                    data: (buildings) => _buildResults(buildings),
                    loading: () => const Center(child: CircularProgressIndicator()),
                    error: (e, _) => Center(child: Text('Error: $e')),
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildSearchHint() {
    return Center(
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.search, size: 64, color: NestColors.textSecondary.withAlpha(100)),
          const SizedBox(height: 16),
          Text(
            'Type at least 3 characters to search',
            style: TextStyle(color: NestColors.textSecondary),
          ),
        ],
      ),
    );
  }

  Widget _buildResults(List<Building> buildings) {
    if (buildings.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.location_off, size: 48, color: NestColors.textSecondary.withAlpha(100)),
            const SizedBox(height: 16),
            Text(
              'No buildings found',
              style: TextStyle(color: NestColors.textSecondary),
            ),
          ],
        ),
      );
    }

    return ListView.builder(
      itemCount: buildings.length,
      itemBuilder: (context, index) => _BuildingListTile(building: buildings[index]),
    );
  }
}

class _BuildingListTile extends StatelessWidget {
  final Building building;

  const _BuildingListTile({required this.building});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
        leading: ScoreBadge(score: building.nestScore),
        title: Text(
          building.displayName,
          style: const TextStyle(fontWeight: FontWeight.w500),
        ),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              building.hasName
                  ? '${building.displayAddress}, ${building.city}'
                  : building.city,
              style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
              overflow: TextOverflow.ellipsis,
            ),
            if (building.managementCo != null && building.managementCo!.isNotEmpty)
              Text(
                building.managementCo!,
                style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
                overflow: TextOverflow.ellipsis,
              ),
            const SizedBox(height: 4),
            Row(
              children: [
                Icon(Icons.warning_amber, size: 14, color: NestColors.textSecondary),
                const SizedBox(width: 4),
                Text(
                  '${building.violationCount} violations',
                  style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
                ),
                if (building.unitCount != null) ...[
                  const SizedBox(width: 12),
                  Icon(Icons.apartment, size: 14, color: NestColors.textSecondary),
                  const SizedBox(width: 4),
                  Text(
                    '${building.unitCount} units',
                    style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
                  ),
                ],
              ],
            ),
          ],
        ),
        trailing: const Icon(Icons.chevron_right),
        onTap: () => context.push('/building/${building.id}'),
      ),
    );
  }
}
