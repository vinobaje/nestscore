import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/building.dart';
import 'building_provider.dart';

final searchQueryProvider = StateProvider<String>((ref) => '');

final searchResultsProvider = FutureProvider<List<Building>>((ref) {
  final query = ref.watch(searchQueryProvider);
  if (query.length < 3) return Future.value([]);
  return ref.read(buildingServiceProvider).searchByAddress(query);
});

final scoreFilterProvider = StateProvider<RangeValues>((ref) {
  return const RangeValues(0, 10);
});
