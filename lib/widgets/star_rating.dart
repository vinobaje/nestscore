import 'package:flutter/material.dart';
import '../app/theme.dart';

/// Reusable star rating widget — interactive (for forms) or read-only (for display).
class StarRating extends StatelessWidget {
  final int rating;
  final ValueChanged<int>? onChanged;
  final double size;
  final Color color;

  const StarRating({
    super.key,
    required this.rating,
    this.onChanged,
    this.size = 24,
    this.color = NestColors.orange,
  });

  /// Small read-only stars for review cards.
  const StarRating.small({
    super.key,
    required this.rating,
    this.color = NestColors.orange,
  })  : onChanged = null,
        size = 16;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: List.generate(5, (index) {
        final starIndex = index + 1;
        return GestureDetector(
          onTap: onChanged != null ? () => onChanged!(starIndex) : null,
          child: Padding(
            padding: EdgeInsets.only(right: index < 4 ? 2 : 0),
            child: Icon(
              starIndex <= rating ? Icons.star_rounded : Icons.star_border_rounded,
              size: size,
              color: starIndex <= rating ? color : NestColors.textSecondary.withAlpha(100),
            ),
          ),
        );
      }),
    );
  }
}
