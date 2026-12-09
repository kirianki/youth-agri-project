import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/app_state.dart';

/// Persistent banner: offline state, pending outbox count, and demo mode.
/// Youths must always know whether their report has actually left the
/// phone (design §13).
class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final items = <Widget>[];

    if (appState.isDemoMode) {
      items.add(_bannerRow(
        Icons.science_outlined,
        strings.t('demoBanner'),
        Colors.purple.shade100,
      ));
    }
    if (!appState.isOnline) {
      items.add(_bannerRow(Icons.wifi_off, strings.t('offline'), Colors.amber.shade100));
    }
    if (appState.pendingToSend > 0) {
      items.add(_bannerRow(
        Icons.upload_outlined,
        strings.t(
          'pendingToSend',
          {'count': appState.pendingToSend.toString()},
        ),
        Colors.blue.shade100,
      ));
    }
    if (items.isEmpty) return const SizedBox.shrink();
    return Column(children: items);
  }

  Widget _bannerRow(IconData icon, String text, Color color) {
    return Container(
      width: double.infinity,
      color: color,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Row(
        children: [
          Icon(icon, size: 18),
          const SizedBox(width: 8),
          Expanded(child: Text(text, style: const TextStyle(fontSize: 14))),
        ],
      ),
    );
  }
}
