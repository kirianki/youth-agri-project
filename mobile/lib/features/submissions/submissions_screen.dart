import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../data/models/submission.dart';
import '../../widgets/status_chip.dart';
import 'submission_detail_screen.dart';

/// My reports: every submission with its status — draft, waiting to send,
/// sent, accepted, or queried (with the staff question).
class SubmissionsScreen extends StatelessWidget {
  const SubmissionsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final submissions = appState.submissions;
    if (submissions.isEmpty) {
      return const Center(child: Text('No reports yet.'));
    }
    return RefreshIndicator(
      onRefresh: () => appState.refreshAll(),
      child: ListView.builder(
        padding: const EdgeInsets.all(8),
        itemCount: submissions.length,
        itemBuilder: (context, index) {
          final submission = submissions[index];
          final form = appState.formById(submission.formVersionId);
          return Card(
            child: ListTile(
              leading: StatusChip.forSubmission(submission.status),
              title: Text(form?.title.en ?? 'Report'),
              subtitle: Text(
                'Observed ${submission.observedOn.year}-'
                '${submission.observedOn.month.toString().padLeft(2, '0')}-'
                '${submission.observedOn.day.toString().padLeft(2, '0')}'
                '${submission.needsMedia ? ' • photos sending…' : ''}',
              ),
              trailing: const Icon(Icons.chevron_right),
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) =>
                        SubmissionDetailScreen(submission: submission),
                  ),
                );
              },
            ),
          );
        },
      ),
    );
  }
}
