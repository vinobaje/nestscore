import 'package:cloud_firestore/cloud_firestore.dart';

class Building {
  final String id;
  final String address;
  final String city;
  final String? ward;
  final String? postalCode;
  final int? yearBuilt;
  final int? unitCount;
  final String? managementCo;
  final String? buildingName;
  final String? photoUrl;
  final double nestScore;
  final double scoreSafety;
  final double scoreMaintenance;
  final double scoreManagement;
  final double? latitude;
  final double? longitude;
  final int reviewCount;
  final int violationCount;
  final bool firePass;
  final int elevatorIssues;
  final DateTime? lastUpdated;

  Building({
    required this.id,
    required this.address,
    this.city = 'Toronto',
    this.ward,
    this.postalCode,
    this.yearBuilt,
    this.unitCount,
    this.managementCo,
    this.buildingName,
    this.photoUrl,
    required this.nestScore,
    this.scoreSafety = 7.5,
    this.scoreMaintenance = 7.5,
    this.scoreManagement = 7.5,
    this.latitude,
    this.longitude,
    this.reviewCount = 0,
    this.violationCount = 0,
    this.firePass = true,
    this.elevatorIssues = 0,
    this.lastUpdated,
  });

  factory Building.fromFirestore(DocumentSnapshot doc) {
    final data = doc.data() as Map<String, dynamic>;
    final subScores = data['subScores'] as Map<String, dynamic>? ?? {};

    return Building(
      id: doc.id,
      address: data['address'] ?? '',
      city: data['city'] ?? 'Toronto',
      ward: data['ward'],
      postalCode: data['postalCode'],
      yearBuilt: data['yearBuilt'],
      unitCount: data['unitCount'],
      managementCo: data['managementCo'],
      buildingName: data['buildingName'],
      photoUrl: data['photoUrl'],
      nestScore: (data['nestScore'] ?? 7.5).toDouble(),
      scoreSafety: (subScores['safety'] ?? 7.5).toDouble(),
      scoreMaintenance: (subScores['maintenance'] ?? 7.5).toDouble(),
      scoreManagement: (subScores['management'] ?? 7.5).toDouble(),
      latitude: data['latitude']?.toDouble(),
      longitude: data['longitude']?.toDouble(),
      reviewCount: data['reviewCount'] ?? 0,
      violationCount: data['violationCount'] ?? 0,
      firePass: data['firePass'] ?? true,
      elevatorIssues: data['elevatorIssues'] ?? 0,
      lastUpdated: (data['lastUpdated'] as Timestamp?)?.toDate(),
    );
  }

  bool get hasCoordinates => latitude != null && longitude != null;
  bool get hasPhoto => photoUrl != null && photoUrl!.isNotEmpty;
  bool get hasName => buildingName != null && buildingName!.isNotEmpty;

  /// Returns building name if available, otherwise title-cased address.
  String get displayName => hasName ? buildingName! : displayAddress;

  String get displayAddress {
    final trimmed = address.trim();
    // Title case: "155 SHERBOURNE ST" → "155 Sherbourne St"
    return trimmed.split(' ').map((word) {
      if (word.isEmpty) return word;
      return word[0].toUpperCase() + word.substring(1).toLowerCase();
    }).join(' ');
  }
}
