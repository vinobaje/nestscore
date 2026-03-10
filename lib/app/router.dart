import 'package:go_router/go_router.dart';
import '../screens/home/home_screen.dart';
import '../screens/building/building_profile_screen.dart';
import '../screens/search/search_screen.dart';
import '../screens/leaderboard/leaderboard_screen.dart';
import '../screens/review/review_submission_screen.dart';
import '../screens/confession/confession_submission_screen.dart';
import '../screens/confession/confessions_feed_screen.dart';
import '../screens/profile/profile_screen.dart';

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
    GoRoute(
      path: '/review/:buildingId',
      builder: (context, state) => ReviewSubmissionScreen(
        buildingId: state.pathParameters['buildingId']!,
        buildingAddress: state.extra as String? ?? '',
      ),
    ),
    GoRoute(
      path: '/confession/:buildingId',
      builder: (context, state) => ConfessionSubmissionScreen(
        buildingId: state.pathParameters['buildingId']!,
        buildingAddress: state.extra as String? ?? '',
      ),
    ),
    GoRoute(
      path: '/feed',
      builder: (context, state) => const ConfessionsFeedScreen(),
    ),
    GoRoute(
      path: '/profile',
      builder: (context, state) => const ProfileScreen(),
    ),
  ],
);
