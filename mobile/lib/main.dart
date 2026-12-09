import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'core/app_state.dart';
import 'data/local/local_store.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  final store = HiveLocalStore();
  final appState = AppState(store: store);
  await appState.init();

  // Connectivity drives the offline banner and auto-sync: when signal
  // returns, queued reports send themselves (design §13).
  final connectivity = Connectivity();
  final initial = await connectivity.checkConnectivity();
  appState.setOnline(
    initial.any((result) => result != ConnectivityResult.none),
  );
  connectivity.onConnectivityChanged.listen((results) {
    appState.setOnline(
      results.any((result) => result != ConnectivityResult.none),
    );
  });

  runApp(
    ChangeNotifierProvider<AppState>.value(
      value: appState,
      child: const YouthAgriApp(),
    ),
  );
}
