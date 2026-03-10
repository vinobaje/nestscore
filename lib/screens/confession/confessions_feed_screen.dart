import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../app/theme.dart';
import '../../providers/confession_provider.dart';
import '../../widgets/confession_card.dart';

class ConfessionsFeedScreen extends ConsumerWidget {
  const ConfessionsFeedScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final confessionsAsync = ref.watch(cityConfessionsProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Community Feed'),
      ),
      body: confessionsAsync.when(
        data: (confessions) {
          if (confessions.isEmpty) {
            return const Center(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.chat_bubble_outline,
                      size: 48, color: NestColors.textSecondary),
                  SizedBox(height: 12),
                  Text('No posts yet'),
                  SizedBox(height: 4),
                  Text(
                    'Be the first to share what\'s happening\nin your building.',
                    textAlign: TextAlign.center,
                    style: TextStyle(
                        color: NestColors.textSecondary, fontSize: 13),
                  ),
                ],
              ),
            );
          }

          return RefreshIndicator(
            onRefresh: () async {
              ref.invalidate(cityConfessionsProvider);
            },
            child: ListView.builder(
              padding: const EdgeInsets.symmetric(vertical: 8),
              itemCount: confessions.length,
              itemBuilder: (context, index) {
                final confession = confessions[index];
                return ConfessionCard(
                  confession: confession,
                  showBuildingLink: true,
                  onLike: () => ref
                      .read(confessionServiceProvider)
                      .likeConfession(confession.id),
                  onReport: () => _confirmReport(context, ref, confession.id),
                );
              },
            ),
          );
        },
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (e, _) => Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.error_outline,
                  size: 48, color: NestColors.scoreRed),
              const SizedBox(height: 12),
              Text('Error loading feed: $e'),
            ],
          ),
        ),
      ),
    );
  }

  void _confirmReport(BuildContext context, WidgetRef ref, String confessionId) {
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
            child: const Text('Report',
                style: TextStyle(color: NestColors.scoreRed)),
          ),
        ],
      ),
    );
  }
}
