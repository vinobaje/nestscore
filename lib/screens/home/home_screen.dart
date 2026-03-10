import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import '../../app/theme.dart';
import '../../models/building.dart';
import '../../providers/building_provider.dart';
import '../../widgets/building_map_marker.dart';

/// City center coordinates for map positioning.
const _cityCenters = {
  'Toronto': CameraPosition(target: LatLng(43.6532, -79.3832), zoom: 12.0),
  'Mississauga': CameraPosition(target: LatLng(43.5890, -79.6441), zoom: 12.0),
  'Brampton': CameraPosition(target: LatLng(43.7315, -79.7624), zoom: 12.0),
  'Montreal': CameraPosition(target: LatLng(45.5017, -73.5673), zoom: 12.0),
};

const _defaultCenter = CameraPosition(
  target: LatLng(43.6532, -79.3832),
  zoom: 10.0,
);

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  GoogleMapController? _mapController;
  Set<Marker> _markers = {};
  int _currentNavIndex = 0;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: _buildBody(),
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _currentNavIndex,
        onTap: _onNavTap,
        items: const [
          BottomNavigationBarItem(icon: Icon(Icons.map), label: 'Map'),
          BottomNavigationBarItem(icon: Icon(Icons.search), label: 'Search'),
          BottomNavigationBarItem(icon: Icon(Icons.leaderboard), label: 'Rankings'),
          BottomNavigationBarItem(icon: Icon(Icons.person_outline), label: 'Profile'),
        ],
      ),
    );
  }

  Widget _buildBody() {
    final buildingsAsync = ref.watch(mapBuildingsProvider);
    final selectedCity = ref.watch(selectedCityProvider);

    return Stack(
      children: [
        buildingsAsync.when(
          data: (buildings) {
            _buildMarkers(buildings);
            final center = selectedCity != null
                ? (_cityCenters[selectedCity] ?? _defaultCenter)
                : _defaultCenter;
            return GoogleMap(
              initialCameraPosition: center,
              markers: _markers,
              onMapCreated: (controller) => _mapController = controller,
              myLocationEnabled: true,
              myLocationButtonEnabled: false,
              zoomControlsEnabled: false,
              mapToolbarEnabled: false,
            );
          },
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => Center(
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.error_outline, size: 48, color: NestColors.scoreRed),
                const SizedBox(height: 16),
                Text('Error loading buildings', style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: 8),
                Text(e.toString(), style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ),

        // Floating search bar + city picker
        Positioned(
          top: MediaQuery.of(context).padding.top + 12,
          left: 16,
          right: 16,
          child: Column(
            children: [
              // Search bar
              GestureDetector(
                onTap: () => context.push('/search'),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    boxShadow: [
                      BoxShadow(
                        color: Colors.black.withAlpha(25),
                        blurRadius: 10,
                        offset: const Offset(0, 2),
                      ),
                    ],
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.search, color: NestColors.textSecondary),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          'Search buildings by address...',
                          style: TextStyle(color: NestColors.textSecondary, fontSize: 15),
                        ),
                      ),
                    ],
                  ),
                ),
              ),

              const SizedBox(height: 8),

              // City filter chips
              _buildCityChips(),
            ],
          ),
        ),

        // My location FAB
        Positioned(
          bottom: 16,
          right: 16,
          child: FloatingActionButton.small(
            onPressed: _goToMyLocation,
            backgroundColor: Colors.white,
            child: const Icon(Icons.my_location, color: NestColors.navy),
          ),
        ),
      ],
    );
  }

  Widget _buildCityChips() {
    final citiesAsync = ref.watch(availableCitiesProvider);
    final selectedCity = ref.watch(selectedCityProvider);

    return citiesAsync.when(
      data: (cities) {
        if (cities.length <= 1) return const SizedBox.shrink();
        return SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              _CityChip(
                label: 'All Cities',
                selected: selectedCity == null,
                onTap: () {
                  ref.read(selectedCityProvider.notifier).state = null;
                  _mapController?.animateCamera(
                    CameraUpdate.newCameraPosition(_defaultCenter),
                  );
                },
              ),
              const SizedBox(width: 6),
              ...cities.map((city) => Padding(
                padding: const EdgeInsets.only(right: 6),
                child: _CityChip(
                  label: city,
                  selected: selectedCity == city,
                  onTap: () {
                    ref.read(selectedCityProvider.notifier).state = city;
                    final center = _cityCenters[city];
                    if (center != null) {
                      _mapController?.animateCamera(
                        CameraUpdate.newCameraPosition(center),
                      );
                    }
                  },
                ),
              )),
            ],
          ),
        );
      },
      loading: () => const SizedBox.shrink(),
      error: (error, stack) => const SizedBox.shrink(),
    );
  }

  void _buildMarkers(List<Building> buildings) {
    _createMarkers(buildings);
  }

  Future<void> _createMarkers(List<Building> buildings) async {
    final markers = <Marker>{};
    for (final b in buildings) {
      if (!b.hasCoordinates) continue;
      final icon = await BuildingMapMarker.create(b.nestScore);
      markers.add(
        Marker(
          markerId: MarkerId(b.id),
          position: LatLng(b.latitude!, b.longitude!),
          icon: icon,
          infoWindow: InfoWindow(
            title: b.displayName,
            snippet: '${b.nestScore.toStringAsFixed(1)} \u2022 ${b.displayAddress}',
          ),
          onTap: () => context.push('/building/${b.id}'),
        ),
      );
    }
    if (mounted) {
      setState(() => _markers = markers);
    }
  }

  void _goToMyLocation() {
    final selectedCity = ref.read(selectedCityProvider);
    final center = selectedCity != null
        ? (_cityCenters[selectedCity] ?? _defaultCenter)
        : _defaultCenter;
    _mapController?.animateCamera(
      CameraUpdate.newCameraPosition(center),
    );
  }

  void _onNavTap(int index) {
    switch (index) {
      case 0:
        setState(() => _currentNavIndex = 0);
      case 1:
        context.push('/search');
      case 2:
        context.push('/leaderboard');
      case 3:
        // TODO: Profile screen
        break;
    }
  }
}

class _CityChip extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;

  const _CityChip({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
        decoration: BoxDecoration(
          color: selected ? NestColors.navy : Colors.white,
          borderRadius: BorderRadius.circular(20),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withAlpha(15),
              blurRadius: 6,
              offset: const Offset(0, 1),
            ),
          ],
        ),
        child: Text(
          label,
          style: TextStyle(
            color: selected ? Colors.white : NestColors.navy,
            fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
            fontSize: 13,
          ),
        ),
      ),
    );
  }
}
