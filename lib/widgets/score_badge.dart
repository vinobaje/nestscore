import 'package:flutter/material.dart';
import '../app/theme.dart';

class ScoreBadge extends StatelessWidget {
  final double score;
  final double fontSize;
  final EdgeInsets padding;

  const ScoreBadge({
    super.key,
    required this.score,
    this.fontSize = 16,
    this.padding = const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
  });

  const ScoreBadge.small({
    super.key,
    required this.score,
  })  : fontSize = 12,
        padding = const EdgeInsets.symmetric(horizontal: 8, vertical: 3);

  const ScoreBadge.large({
    super.key,
    required this.score,
  })  : fontSize = 24,
        padding = const EdgeInsets.symmetric(horizontal: 16, vertical: 8);

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: padding,
      decoration: BoxDecoration(
        color: NestColors.scoreColor(score),
        borderRadius: BorderRadius.circular(12),
      ),
      child: Text(
        score.toStringAsFixed(1),
        style: TextStyle(
          color: Colors.white,
          fontWeight: FontWeight.bold,
          fontSize: fontSize,
        ),
      ),
    );
  }
}
