import 'package:go_router/go_router.dart';
import '../screens/home/home_screen.dart';
import '../screens/building/building_profile_screen.dart';
import '../screens/search/search_screen.dart';
import '../screens/leaderboard/leaderboard_screen.dart';

final appRouter = GoRouter(
  initialLocation: '/',
  routes: [
    GoRoute(
      path: '/',
      builder: (context, state) => const HomeScreen(),
    ),
    GoRoute(
      path: '/building/:id',
      builder: (context, state) => BuildingProfileScreen(
        buildingId: state.pathParameters['id']!,
      ),
    ),
    GoRoute(
      path: '/search',
      builder: (context, state) => const SearchScreen(),
    ),
    GoRoute(
      path: '/leaderboard',
      builder: (context, state) => const LeaderboardScreen(),
    ),
  ],
);
