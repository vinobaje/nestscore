import 'package:cloud_firestore/cloud_firestore.dart';

class Violation {
  final String id;
  final String type;
  final String description;
  final String severity; // 'critical', 'major', 'minor'
  final String? issuedDate;
  final String? resolvedDate;
  final bool resolved;
  final String source;

  Violation({
    required this.id,
    this.type = 'Property Standards',
    this.description = '',
    this.severity = 'minor',
    this.issuedDate,
    this.resolvedDate,
    this.resolved = false,
    this.source = 'city_toronto',
  });

  factory Violation.fromFirestore(DocumentSnapshot doc) {
    final data = doc.data() as Map<String, dynamic>;
    return Violation(
      id: doc.id,
      type: data['type'] ?? 'Property Standards',
      description: data['description'] ?? '',
      severity: data['severity'] ?? 'minor',
      issuedDate: data['issuedDate'],
      resolvedDate: data['resolvedDate'],
      resolved: data['resolved'] ?? false,
      source: data['source'] ?? 'city_toronto',
    );
  }

  bool get isCritical => severity == 'critical';
  bool get isMajor => severity == 'major';
  bool get isMinor => severity == 'minor';
}
