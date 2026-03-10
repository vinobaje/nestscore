import 'package:flutter/material.dart';
import '../app/theme.dart';
import '../models/violation.dart';

class ViolationCard extends StatelessWidget {
  final Violation violation;

  const ViolationCard({super.key, required this.violation});

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _severityIcon(),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      _severityChip(),
                      const Spacer(),
                      if (violation.resolved)
                        const Icon(Icons.check_circle, color: NestColors.scoreGreen, size: 18)
                      else
                        const Icon(Icons.warning_amber, color: NestColors.scoreRed, size: 18),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    violation.description,
                    style: Theme.of(context).textTheme.bodyMedium,
                    maxLines: 3,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      if (violation.issuedDate != null)
                        Text(
                          violation.issuedDate!,
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                color: NestColors.textSecondary,
                              ),
                        ),
                      const Spacer(),
                      Text(
                        violation.resolved ? 'Resolved' : 'Open',
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: violation.resolved
                                  ? NestColors.scoreGreen
                                  : NestColors.scoreRed,
                              fontWeight: FontWeight.w600,
                            ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _severityIcon() {
    IconData icon;
    Color color;
    switch (violation.severity) {
      case 'critical':
        icon = Icons.dangerous;
        color = NestColors.scoreRed;
      case 'major':
        icon = Icons.warning;
        color = NestColors.orange;
      default:
        icon = Icons.info_outline;
        color = NestColors.scoreYellow;
    }
    return Container(
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: color.withAlpha(25),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Icon(icon, color: color, size: 20),
    );
  }

  Widget _severityChip() {
    Color color;
    switch (violation.severity) {
      case 'critical':
        color = NestColors.scoreRed;
      case 'major':
        color = NestColors.orange;
      default:
        color = NestColors.scoreYellow;
    }
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(
        color: color.withAlpha(25),
        borderRadius: BorderRadius.circular(4),
      ),
      child: Text(
        violation.severity.toUpperCase(),
        style: TextStyle(
          color: color,
          fontSize: 11,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
