import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class NestColors {
  NestColors._();

  static const navy = Color(0xFF1A3A5C);
  static const teal = Color(0xFF008B8B);
  static const orange = Color(0xFFE87E1B);

  static const scoreGreen = Color(0xFF00AA44);
  static const scoreYellow = Color(0xFFF5A623);
  static const scoreRed = Color(0xFFD0021B);

  static const background = Color(0xFFF5F7FA);
  static const surface = Colors.white;
  static const textPrimary = Color(0xFF1A1A2E);
  static const textSecondary = Color(0xFF6B7280);

  static Color scoreColor(double score) {
    if (score >= 8.0) return scoreGreen;
    if (score >= 6.0) return scoreYellow;
    return scoreRed;
  }
}

class NestTheme {
  NestTheme._();

  static ThemeData light() {
    final textTheme = GoogleFonts.interTextTheme();

    return ThemeData(
      useMaterial3: true,
      colorScheme: ColorScheme.fromSeed(
        seedColor: NestColors.navy,
        primary: NestColors.navy,
        secondary: NestColors.teal,
        tertiary: NestColors.orange,
        surface: NestColors.surface,
        brightness: Brightness.light,
      ),
      scaffoldBackgroundColor: NestColors.background,
      textTheme: textTheme,
      appBarTheme: AppBarTheme(
        backgroundColor: NestColors.navy,
        foregroundColor: Colors.white,
        elevation: 0,
        centerTitle: true,
        titleTextStyle: GoogleFonts.inter(
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: Colors.white,
        ),
      ),
      cardTheme: CardThemeData(
        elevation: 1,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(12),
        ),
        margin: const EdgeInsets.symmetric(horizontal: 16, vertical: 6),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: NestColors.navy,
          foregroundColor: Colors.white,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(8),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 12),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: Colors.white,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: BorderSide.none,
        ),
        contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
      ),
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        selectedItemColor: NestColors.navy,
        unselectedItemColor: NestColors.textSecondary,
        type: BottomNavigationBarType.fixed,
        backgroundColor: Colors.white,
        elevation: 8,
      ),
    );
  }
}
