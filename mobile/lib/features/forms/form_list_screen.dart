import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';
import '../../domain/schedule.dart';
import '../../widgets/status_chip.dart';
import 'form_fill_screen.dart';

/// My forms: every assigned form with its obligations, most urgent first.
/// Tapping an obligation opens the form for that report.
class FormListScreen extends StatelessWidget {
  const FormListScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final kiswahili = appState.locale == AppLocale.sw;
    final obligations = Schedule.sortForHome(appState.obligations);

    if (obligations.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(strings.t('noReportsDue'), textAlign: TextAlign.center),
        ),
      );
    }

    return ListView.builder(
      padding: const EdgeInsets.all(8),
      itemCount: obligations.length,
      itemBuilder: (context, index) {
        final obligation = obligations[index];
        final form = appState.formById(obligation.formVersionId);
        return Card(
          child: ListTile(
            leading: StatusChip.forObligation(obligation.status),
            title: Text(obligation.title(kiswahili)),
            subtitle: Text(
              [
                if (obligation.seasonCropName != null) obligation.seasonCropName!,
                if (obligation.scheduleRule != null)
                  Schedule.frequencyLabel(
                    obligation.scheduleRule!.frequency,
                    kiswahili,
                  ),
              ].join(' • '),
            ),
            trailing: Text(
              'Due ${obligation.dueDate.year}-'
              '${obligation.dueDate.month.toString().padLeft(2, '0')}-'
              '${obligation.dueDate.day.toString().padLeft(2, '0')}',
            ),
            onTap: form == null
                ? null
                : () {
                    Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => FormFillScreen(
                          form: form,
                          obligation: obligation,
                        ),
                      ),
                    );
                  },
          ),
        );
      },
    );
  }
}
