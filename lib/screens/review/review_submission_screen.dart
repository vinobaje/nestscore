import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../app/theme.dart';
import '../../providers/review_provider.dart';
import '../../widgets/star_rating.dart';

class ReviewSubmissionScreen extends ConsumerStatefulWidget {
  final String buildingId;
  final String buildingAddress;

  const ReviewSubmissionScreen({
    super.key,
    required this.buildingId,
    required this.buildingAddress,
  });

  @override
  ConsumerState<ReviewSubmissionScreen> createState() =>
      _ReviewSubmissionScreenState();
}

class _ReviewSubmissionScreenState
    extends ConsumerState<ReviewSubmissionScreen> {
  int _overall = 0;
  int _maintenance = 3;
  int _noise = 3;
  int _cleanliness = 3;
  int _management = 3;
  final _commentController = TextEditingController();
  bool _submitting = false;

  @override
  void dispose() {
    _commentController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Write a Review')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            // Building address
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: NestColors.navy.withAlpha(10),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Row(
                children: [
                  const Icon(Icons.location_city,
                      size: 18, color: NestColors.navy),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      widget.buildingAddress,
                      style: const TextStyle(
                        color: NestColors.navy,
                        fontWeight: FontWeight.w500,
                        fontSize: 14,
                      ),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 24),

            // Overall Rating (required)
            Text(
              'Overall Rating *',
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            const SizedBox(height: 8),
            Center(
              child: StarRating(
                rating: _overall,
                size: 40,
                onChanged: (val) => setState(() => _overall = val),
              ),
            ),
            if (_overall == 0)
              const Padding(
                padding: EdgeInsets.only(top: 4),
                child: Center(
                  child: Text(
                    'Tap to rate',
                    style: TextStyle(
                        color: NestColors.textSecondary, fontSize: 12),
                  ),
                ),
              ),

            const SizedBox(height: 24),
            const Divider(),
            const SizedBox(height: 16),

            // Category Ratings
            Text(
              'Rate by Category',
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            const SizedBox(height: 4),
            const Text(
              'Optional — defaults to 3 if not changed',
              style: TextStyle(color: NestColors.textSecondary, fontSize: 12),
            ),
            const SizedBox(height: 12),

            _categoryRating('Maintenance', _maintenance,
                (val) => setState(() => _maintenance = val)),
            _categoryRating(
                'Noise', _noise, (val) => setState(() => _noise = val)),
            _categoryRating('Cleanliness', _cleanliness,
                (val) => setState(() => _cleanliness = val)),
            _categoryRating('Management', _management,
                (val) => setState(() => _management = val)),

            const SizedBox(height: 24),
            const Divider(),
            const SizedBox(height: 16),

            // Comment
            Text(
              'Your Experience',
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _commentController,
              maxLines: 5,
              maxLength: 500,
              decoration: const InputDecoration(
                hintText: 'Share your experience living here (optional)',
                hintStyle: TextStyle(color: NestColors.textSecondary),
              ),
            ),

            const SizedBox(height: 24),

            // Submit button
            SizedBox(
              width: double.infinity,
              height: 48,
              child: ElevatedButton(
                onPressed: _overall > 0 && !_submitting ? _submit : null,
                child: _submitting
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Text(
                        'Submit Review',
                        style: TextStyle(
                            fontSize: 16, fontWeight: FontWeight.w600),
                      ),
              ),
            ),

            const SizedBox(height: 16),

            // Anonymous notice
            const Center(
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.shield_outlined,
                      size: 14, color: NestColors.textSecondary),
                  SizedBox(width: 4),
                  Text(
                    'Your review is anonymous. We never share your identity.',
                    style:
                        TextStyle(color: NestColors.textSecondary, fontSize: 11),
                  ),
                ],
              ),
            ),

            const SizedBox(height: 32),
          ],
        ),
      ),
    );
  }

  Widget _categoryRating(
      String label, int rating, ValueChanged<int> onChanged) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          SizedBox(
            width: 100,
            child: Text(
              label,
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
          StarRating(
            rating: rating,
            size: 28,
            onChanged: onChanged,
          ),
        ],
      ),
    );
  }

  Future<void> _submit() async {
    setState(() => _submitting = true);

    final success = await ref.read(reviewSubmissionProvider.notifier).submit(
          buildingId: widget.buildingId,
          overall: _overall,
          maintenance: _maintenance,
          noise: _noise,
          cleanliness: _cleanliness,
          management: _management,
          comment: _commentController.text,
        );

    if (!mounted) return;

    setState(() => _submitting = false);

    if (success) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Review submitted! Thank you.'),
          backgroundColor: NestColors.scoreGreen,
        ),
      );
      Navigator.of(context).pop();
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Failed to submit review. Please try again.'),
          backgroundColor: NestColors.scoreRed,
        ),
      );
    }
  }
}
