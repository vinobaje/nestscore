import 'package:flutter/material.dart';
import '../app/theme.dart';
import '../models/review.dart';
import 'star_rating.dart';

/// Displays a single review with stars, comment, time ago, and like/report actions.
class ReviewCard extends StatelessWidget {
  final Review review;
  final VoidCallback? onLike;
  final VoidCallback? onReport;

  const ReviewCard({
    super.key,
    required this.review,
    this.onLike,
    this.onReport,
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
            // Top row: stars + time ago
            Row(
              children: [
                StarRating.small(rating: review.overall),
                const SizedBox(width: 8),
                if (review.verified)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                    decoration: BoxDecoration(
                      color: NestColors.teal.withAlpha(20),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.verified, size: 12, color: NestColors.teal),
                        SizedBox(width: 3),
                        Text(
                          'Verified',
                          style: TextStyle(
                            color: NestColors.teal,
                            fontSize: 10,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                const Spacer(),
                Text(
                  _timeAgo(review.createdAt),
                  style: const TextStyle(
                    color: NestColors.textSecondary,
                    fontSize: 12,
                  ),
                ),
              ],
            ),

            // Category mini-scores
            const SizedBox(height: 8),
            _buildCategoryRow(context),

            // Comment
            if (review.comment != null && review.comment!.isNotEmpty) ...[
              const SizedBox(height: 10),
              Text(
                review.comment!,
                style: Theme.of(context).textTheme.bodyMedium,
                maxLines: 4,
                overflow: TextOverflow.ellipsis,
              ),
            ],

            // Like + Report actions
            const SizedBox(height: 8),
            Row(
              children: [
                _actionButton(
                  icon: Icons.thumb_up_outlined,
                  label: review.likes > 0 ? '${review.likes}' : 'Helpful',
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

  Widget _buildCategoryRow(BuildContext context) {
    return Wrap(
      spacing: 12,
      runSpacing: 4,
      children: [
        _categoryChip('Maintenance', review.maintenance),
        _categoryChip('Noise', review.noise),
        _categoryChip('Cleanliness', review.cleanliness),
        _categoryChip('Management', review.management),
      ],
    );
  }

  Widget _categoryChip(String label, int score) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(
          label,
          style: const TextStyle(
            fontSize: 11,
            color: NestColors.textSecondary,
          ),
        ),
        const SizedBox(width: 3),
        Text(
          '$score',
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.bold,
            color: _categoryColor(score),
          ),
        ),
      ],
    );
  }

  Color _categoryColor(int score) {
    if (score >= 4) return NestColors.scoreGreen;
    if (score >= 3) return NestColors.scoreYellow;
    return NestColors.scoreRed;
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
            Text(
              label,
              style: TextStyle(fontSize: 12, color: color),
            ),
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
