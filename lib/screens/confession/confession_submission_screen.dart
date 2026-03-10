import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../app/theme.dart';
import '../../providers/confession_provider.dart';

class ConfessionSubmissionScreen extends ConsumerStatefulWidget {
  final String buildingId;
  final String buildingAddress;

  const ConfessionSubmissionScreen({
    super.key,
    required this.buildingId,
    required this.buildingAddress,
  });

  @override
  ConsumerState<ConfessionSubmissionScreen> createState() =>
      _ConfessionSubmissionScreenState();
}

class _ConfessionSubmissionScreenState
    extends ConsumerState<ConfessionSubmissionScreen> {
  final _textController = TextEditingController();
  bool _submitting = false;

  @override
  void dispose() {
    _textController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Post Anonymously')),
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

            Text(
              "What's happening in your building?",
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                    fontWeight: FontWeight.bold,
                  ),
            ),
            const SizedBox(height: 8),

            TextField(
              controller: _textController,
              maxLines: 8,
              maxLength: 500,
              onChanged: (_) => setState(() {}),
              decoration: const InputDecoration(
                hintText:
                    'Share what\'s really going on — broken elevator, pest issues, management problems...',
                hintStyle: TextStyle(color: NestColors.textSecondary),
              ),
            ),

            const SizedBox(height: 24),

            // Submit button
            SizedBox(
              width: double.infinity,
              height: 48,
              child: ElevatedButton(
                onPressed: _textController.text.trim().isNotEmpty && !_submitting
                    ? _submit
                    : null,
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
                        'Post Anonymously',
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
                    'Your post is completely anonymous.',
                    style: TextStyle(
                        color: NestColors.textSecondary, fontSize: 11),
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

  Future<void> _submit() async {
    setState(() => _submitting = true);

    final success =
        await ref.read(confessionSubmissionProvider.notifier).submit(
              buildingId: widget.buildingId,
              text: _textController.text,
            );

    if (!mounted) return;

    setState(() => _submitting = false);

    if (success) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Posted anonymously!'),
          backgroundColor: NestColors.scoreGreen,
        ),
      );
      Navigator.of(context).pop();
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Failed to post. Please try again.'),
          backgroundColor: NestColors.scoreRed,
        ),
      );
    }
  }
}
