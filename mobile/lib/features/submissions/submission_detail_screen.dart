import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/app_state.dart';
import '../../data/models/submission.dart';
import '../../widgets/status_chip.dart';
import '../forms/form_fill_screen.dart';

/// Detail of one report: its answers, photos, status, and — when queried
/// — the staff question in plain language, with a "Fix and resend" action
/// that creates a new submission superseding this one.
class SubmissionDetailScreen extends StatelessWidget {
  const SubmissionDetailScreen({required this.submission, super.key});

  final Submission submission;

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final form = appState.formById(submission.formVersionId);
    final questions = form?.allQuestions ?? [];
    return Scaffold(
      appBar: AppBar(title: Text(form?.title.en ?? 'Report')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Row(
            children: [
              StatusChip.forSubmission(submission.status),
              const SizedBox(width: 8),
              Text(
                'Observed ${submission.observedOn.year}-'
                '${submission.observedOn.month.toString().padLeft(2, '0')}-'
                '${submission.observedOn.day.toString().padLeft(2, '0')}',
              ),
            ],
          ),
          if (submission.isQueried && submission.queryMessage.isNotEmpty) ...[
            const SizedBox(height: 16),
            Card(
              color: Colors.orange.shade50,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.t('queryFromStaff'),
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 4),
                    Text(submission.queryMessage),
                  ],
                ),
              ),
            ),
          ],
          const SizedBox(height: 16),
          ...submission.answers.map((answer) {
            final question = questions
                .where((q) => q.key == answer.questionKey)
                .firstOrNull;
            final label = question?.label.en ?? answer.questionKey;
            final value =
                answer.valueText ??
                answer.valueNumber?.toString() ??
                answer.valueDate?.toIso8601String().substring(0, 10) ??
                (answer.valueJson?.toString() ?? '—');
            return ListTile(
              title: Text(label),
              subtitle: Text(value),
              contentPadding: EdgeInsets.zero,
            );
          }),
          if (submission.media.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              'Photos (${submission.media.length})',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 8),
            ...submission.media.map(
              (media) => ListTile(
                leading: const Icon(Icons.photo_outlined),
                title: Text(media.questionKey),
                subtitle: Text(media.uploadStatus.name),
              ),
            ),
          ],
          if (submission.isQueried && form != null) ...[
            const SizedBox(height: 24),
            ElevatedButton(
              onPressed: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => FormFillScreen(
                      form: form,
                      existingSubmission: submission,
                    ),
                  ),
                );
              },
              child: const Text('Fix and resend'),
            ),
          ],
        ],
      ),
    );
  }
}
