import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';

/// Notifications: due-date reminders, staff questions, accepted reports.
/// Tapping one marks it read. (SMS is the server-side fallback for
/// youths without smartphones — design §11.3.)
class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final kiswahili = appState.locale == AppLocale.sw;
    final notifications = appState.notifications;
    if (notifications.isEmpty) {
      return const Center(child: Text('No notifications.'));
    }
    return ListView.builder(
      padding: const EdgeInsets.all(8),
      itemCount: notifications.length,
      itemBuilder: (context, index) {
        final notification = notifications[index];
        return Card(
          color: notification.isRead ? null : Colors.blue.shade50,
          child: ListTile(
            leading: Icon(
              notification.obligationId != null
                  ? Icons.event_outlined
                  : Icons.message_outlined,
            ),
            title: Text(notification.title(kiswahili)),
            subtitle: Text(notification.body(kiswahili)),
            trailing: Text(
              '${notification.createdAt.day}/${notification.createdAt.month}',
            ),
            onTap: () =>
                appState.markNotificationRead(notification.id),
          ),
        );
      },
    );
  }
}
