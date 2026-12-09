import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';

/// Settings: language, data freshness, sign out.
///
/// Shared-phone rule (design §11.2): signing out clears this youth's
/// data from the phone so the next person cannot see it.
class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final credential = appState.credential;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        if (credential != null)
          Card(
            child: ListTile(
              leading: Icon(
                credential.isGroup
                    ? Icons.group_outlined
                    : Icons.person_outline,
              ),
              title: Text(credential.displayName),
              subtitle: Text(credential.username),
            ),
          ),
        const SizedBox(height: 16),
        Text(
          strings.t('language'),
          style: Theme.of(context).textTheme.titleMedium,
        ),
        RadioListTile<AppLocale>(
          title: Text(strings.t('english')),
          value: AppLocale.en,
          groupValue: appState.locale,
          onChanged: (value) {
            if (value != null) appState.setLocale(value);
          },
        ),
        RadioListTile<AppLocale>(
          title: Text(strings.t('kiswahili')),
          value: AppLocale.sw,
          groupValue: appState.locale,
          onChanged: (value) {
            if (value != null) appState.setLocale(value);
          },
        ),
        const SizedBox(height: 16),
        ListTile(
          leading: const Icon(Icons.cloud_download_outlined),
          title: Text(
            appState.isOnline
                ? strings.t('online')
                : strings.t('offline'),
          ),
          subtitle: Text(
            appState.pendingToSend > 0
                ? strings.t(
                    'pendingToSend',
                    {'count': appState.pendingToSend.toString()},
                  )
                : 'All reports sent.',
          ),
          trailing: IconButton(
            icon: const Icon(Icons.sync),
            onPressed: () => appState.syncNow(),
          ),
        ),
        const SizedBox(height: 24),
        OutlinedButton.icon(
          onPressed: () async {
            final confirm = await showDialog<bool>(
              context: context,
              builder: (context) => AlertDialog(
                title: Text(strings.t('signOut')),
                content: Text(strings.t('signOutSharedPhone')),
                actions: [
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(false),
                    child: Text(strings.t('cancel')),
                  ),
                  TextButton(
                    onPressed: () => Navigator.of(context).pop(true),
                    child: Text(strings.t('signOut')),
                  ),
                ],
              ),
            );
            if (confirm == true) {
              await appState.signOut();
            }
          },
          icon: const Icon(Icons.logout_outlined),
          label: Text(strings.t('signOut')),
        ),
        const SizedBox(height: 24),
        const Text(
          'Youth Agri reporting app v0.1.0 • Three Twelve Technologies',
          textAlign: TextAlign.center,
          style: TextStyle(color: Colors.grey),
        ),
      ],
    );
  }
}
