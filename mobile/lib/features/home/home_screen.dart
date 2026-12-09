import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';
import '../../data/models/obligation.dart';
import '../../domain/schedule.dart';
import '../../widgets/offline_banner.dart';
import '../../widgets/status_chip.dart';
import '../forms/form_fill_screen.dart';
import '../forms/form_list_screen.dart';
import '../notifications/notifications_screen.dart';
import '../settings/settings_screen.dart';
import '../submissions/submissions_screen.dart';

/// Home: the next report due, the due list, and sync status.
///
/// The hero card answers the one question a youth opens the app for:
/// "what do I owe, and when?" Frequency comes from the assignment's
/// schedule rule — the app never assumes weekly.
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final pages = <Widget>[
      _HomeTab(onOpenForms: () => setState(() => _tab = 1)),
      const FormListScreen(),
      const SubmissionsScreen(),
      const NotificationsScreen(),
      const SettingsScreen(),
    ];
    return Scaffold(
      appBar: AppBar(
        title: Text(appState.credential?.displayName ?? strings.t('appTitle')),
        actions: [
          IconButton(
            icon: const Icon(Icons.sync),
            tooltip: strings.t('syncing'),
            onPressed: () => appState.syncNow(),
          ),
          if (appState.unreadNotifications > 0)
            IconButton(
              icon: Badge(
                label: Text('${appState.unreadNotifications}'),
                child: const Icon(Icons.notifications_outlined),
              ),
              onPressed: () => setState(() => _tab = 3),
            ),
        ],
      ),
      body: Column(
        children: [
          const OfflineBanner(),
          Expanded(child: pages[_tab]),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: [
          NavigationDestination(
            icon: const Icon(Icons.home_outlined),
            label: strings.t('home'),
          ),
          NavigationDestination(
            icon: const Icon(Icons.assignment_outlined),
            label: strings.t('myForms'),
          ),
          NavigationDestination(
            icon: const Icon(Icons.send_outlined),
            label: strings.t('myReports'),
          ),
          NavigationDestination(
            icon: const Icon(Icons.notifications_outlined),
            label: strings.t('notifications'),
          ),
          NavigationDestination(
            icon: const Icon(Icons.settings_outlined),
            label: strings.t('settings'),
          ),
        ],
      ),
    );
  }
}

class _HomeTab extends StatelessWidget {
  const _HomeTab({required this.onOpenForms});
  final VoidCallback onOpenForms;

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final kiswahili = appState.locale == AppLocale.sw;
    final obligations = Schedule.sortForHome(appState.obligations);
    final next = Schedule.nextDue(appState.obligations);

    return RefreshIndicator(
      onRefresh: () => appState.refreshAll(),
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (next != null) ...[
            Card(
              color: next.isOverdue
                  ? Colors.red.shade50
                  : Colors.green.shade50,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.t('nextReportDue'),
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      next.title(kiswahili),
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 4),
                    Text(_dueLabel(next, strings)),
                    if (next.seasonCropName != null)
                      Text(next.seasonCropName!),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        StatusChip.forObligation(next.status),
                        const SizedBox(width: 8),
                        if (next.scheduleRule != null)
                          Chip(
                            label: Text(
                              Schedule.frequencyLabel(
                                next.scheduleRule!.frequency,
                                kiswahili,
                              ),
                            ),
                            visualDensity: VisualDensity.compact,
                          ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    ElevatedButton.icon(
                      onPressed: () {
                        final form = appState.formById(next.formVersionId);
                        if (form == null) return;
                        Navigator.of(context).push(
                          MaterialPageRoute<void>(
                            builder: (_) => FormFillScreen(
                              form: form,
                              obligation: next,
                            ),
                          ),
                        );
                      },
                      icon: const Icon(Icons.edit_outlined),
                      label: Text(strings.t('startReport')),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
          ] else ...[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Text(strings.t('noReportsDue')),
              ),
            ),
            const SizedBox(height: 16),
          ],
          Text(
            strings.t('myForms'),
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          ...obligations.map(
            (o) => ListTile(
              leading: StatusChip.forObligation(o.status),
              title: Text(o.title(kiswahili)),
              subtitle: Text(_dueLabel(o, strings)),
              trailing: const Icon(Icons.chevron_right),
              onTap: () {
                final form = appState.formById(o.formVersionId);
                if (form == null) return;
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => FormFillScreen(form: form, obligation: o),
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: 16),
          OutlinedButton(
            onPressed: onOpenForms,
            child: Text(strings.t('myForms')),
          ),
        ],
      ),
    );
  }

  String _dueLabel(ReportingObligation obligation, AppStrings strings) {
    final days = obligation.daysUntilDue;
    if (days < 0) return strings.t('overdue');
    if (days == 0) return strings.t('dueToday');
    if (days == 1) return strings.t('dueTomorrow');
    return strings.t('dueInDays', {'days': days.toString()});
  }
}
