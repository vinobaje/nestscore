import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import '../app/theme.dart';
import '../models/confession.dart';

/// Displays a single anonymous confession post.
class ConfessionCard extends StatelessWidget {
  final Confession confession;
  final VoidCallback? onLike;
  final VoidCallback? onReport;
  final bool showBuildingLink;

  const ConfessionCard({
    super.key,
    required this.confession,
    this.onLike,
    this.onReport,
    this.showBuildingLink = false,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Top row: anonymous avatar + time ago
            Row(
              children: [
                CircleAvatar(
                  radius: 14,
                  backgroundColor: NestColors.navy.withAlpha(20),
                  child: const Icon(Icons.person_outline,
                      size: 16, color: NestColors.navy),
                ),
                const SizedBox(width: 8),
                const Text(
                  'Anonymous Resident',
                  style: TextStyle(
                    fontWeight: FontWeight.w600,
                    fontSize: 13,
                    color: NestColors.textPrimary,
                  ),
                ),
                const Spacer(),
                Text(
                  _timeAgo(confession.createdAt),
                  style: const TextStyle(
                    color: NestColors.textSecondary,
                    fontSize: 12,
                  ),
                ),
              ],
            ),

            // Building link (for city-wide feed)
            if (showBuildingLink) ...[
              const SizedBox(height: 6),
              GestureDetector(
                onTap: () => context.push('/building/${confession.buildingId}'),
                child: Row(
                  children: [
                    const Icon(Icons.location_on_outlined,
                        size: 14, color: NestColors.teal),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        confession.buildingId.replaceAll('_', ' '),
                        style: const TextStyle(
                          color: NestColors.teal,
                          fontSize: 12,
                          fontWeight: FontWeight.w500,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              ),
            ],

            // Confession text
            const SizedBox(height: 10),
            Text(
              confession.text,
              style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                    height: 1.4,
                  ),
              maxLines: 8,
              overflow: TextOverflow.ellipsis,
            ),

            // Like + Report actions
            const SizedBox(height: 10),
            Row(
              children: [
                _actionButton(
                  icon: Icons.thumb_up_outlined,
                  label: confession.likes > 0 ? '${confession.likes}' : 'Agree',
                  onTap: onLike,
                ),
                const SizedBox(width: 16),
                _actionButton(
                  icon: Icons.flag_outlined,
                  label: 'Report',
                  onTap: onReport,
                  muted: true,
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Widget _actionButton({
    required IconData icon,
    required String label,
    VoidCallback? onTap,
    bool muted = false,
  }) {
    final color = muted
        ? NestColors.textSecondary.withAlpha(150)
        : NestColors.textSecondary;
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(8),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 4),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 16, color: color),
            const SizedBox(width: 4),
            Text(label, style: TextStyle(fontSize: 12, color: color)),
          ],
        ),
      ),
    );
  }

  String _timeAgo(DateTime date) {
    final now = DateTime.now();
    final diff = now.difference(date);

    if (diff.inMinutes < 1) return 'just now';
    if (diff.inMinutes < 60) return '${diff.inMinutes}m ago';
    if (diff.inHours < 24) return '${diff.inHours}h ago';
    if (diff.inDays < 7) return '${diff.inDays}d ago';
    if (diff.inDays < 30) return '${(diff.inDays / 7).floor()}w ago';
    if (diff.inDays < 365) {
      final months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                       'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
      return '${months[date.month - 1]} ${date.day}';
    }
    return '${date.month}/${date.day}/${date.year}';
  }
}
