import 'package:flutter/material.dart';

import '../data/models/obligation.dart';
import '../data/models/submission.dart';

/// Small coloured status chip, shared by home, forms and submissions.
class StatusChip extends StatelessWidget {
  const StatusChip({required this.label, required this.color, super.key});

  factory StatusChip.forObligation(ObligationStatus status) {
    return switch (status) {
      ObligationStatus.upcoming => const StatusChip(
        label: 'Upcoming',
        color: Colors.grey,
      ),
      ObligationStatus.due => const StatusChip(
        label: 'Due',
        color: Colors.orange,
      ),
      ObligationStatus.overdue => const StatusChip(
        label: 'Overdue',
        color: Colors.red,
      ),
      ObligationStatus.submitted => const StatusChip(
        label: 'Sent',
        color: Colors.blue,
      ),
      ObligationStatus.accepted => const StatusChip(
        label: 'Accepted',
        color: Colors.green,
      ),
      ObligationStatus.queried => const StatusChip(
        label: 'Needs a fix',
        color: Colors.deepOrange,
      ),
    };
  }

  factory StatusChip.forSubmission(SubmissionStatus status) {
    return switch (status) {
      SubmissionStatus.draft => const StatusChip(
        label: 'Draft',
        color: Colors.grey,
      ),
      SubmissionStatus.queued => const StatusChip(
        label: 'Waiting to send',
        color: Colors.orange,
      ),
      SubmissionStatus.received => const StatusChip(
        label: 'Received',
        color: Colors.blue,
      ),
      SubmissionStatus.receivedMediaPending => const StatusChip(
        label: 'Photos sending…',
        color: Colors.blue,
      ),
      SubmissionStatus.accepted => const StatusChip(
        label: 'Accepted',
        color: Colors.green,
      ),
      SubmissionStatus.queried => const StatusChip(
        label: 'Needs a fix',
        color: Colors.deepOrange,
      ),
      SubmissionStatus.superseded => const StatusChip(
        label: 'Replaced',
        color: Colors.grey,
      ),
    };
  }

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Chip(
      label: Text(label, style: const TextStyle(fontSize: 13)),
      backgroundColor: color.withValues(alpha: 0.15),
      side: BorderSide(color: color.withValues(alpha: 0.4)),
      padding: const EdgeInsets.symmetric(horizontal: 4),
      visualDensity: VisualDensity.compact,
    );
  }
}
