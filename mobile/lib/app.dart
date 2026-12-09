import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:provider/provider.dart';

import 'core/app_state.dart';
import 'core/localization.dart';
import 'features/auth/sign_in_screen.dart';
import 'features/home/home_screen.dart';

/// App shell: theme, locale, and the signed-in / signed-out switch.
///
/// Design notes (from the technical design, §11.2): large touch targets,
/// low-end Android support, small install size, Kiswahili/English toggle.
class YouthAgriApp extends StatelessWidget {
  const YouthAgriApp({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    return MaterialApp(
      title: 'Youth Agri',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF1B5E20), // deep green — agriculture
          brightness: Brightness.light,
        ),
        useMaterial3: true,
        // Large touch targets for field use with gloves / low-end phones.
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            minimumSize: const Size.fromHeight(52),
            textStyle: const TextStyle(fontSize: 17),
          ),
        ),
        inputDecorationTheme: const InputDecorationTheme(
          border: OutlineInputBorder(),
          contentPadding: EdgeInsets.symmetric(horizontal: 16, vertical: 16),
        ),
      ),
      locale: appState.locale == AppLocale.sw
          ? const Locale('sw')
          : const Locale('en'),
      supportedLocales: const [Locale('en'), Locale('sw')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      home: const _Root(),
    );
  }
}

class _Root extends StatelessWidget {
  const _Root();

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    return appState.isSignedIn ? const HomeScreen() : const SignInScreen();
  }
}
