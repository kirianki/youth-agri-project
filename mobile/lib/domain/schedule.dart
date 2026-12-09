import '../data/models/obligation.dart';

/// Reporting-schedule helpers (design §12, §36).
///
/// Frequency is configuration — daily, weekly, fortnightly, monthly,
/// per growth stage, or custom dates — set per region / crop / form /
/// group / individual. Nothing in this file assumes weekly.
class Schedule {
  /// Human-readable frequency label, e.g. "Every week" / "Kila wiki".
  static String frequencyLabel(ReportFrequency frequency, bool kiswahili) {
    return switch ((frequency, kiswahili)) {
      (ReportFrequency.daily, false) => 'Every day',
      (ReportFrequency.daily, true) => 'Kila siku',
      (ReportFrequency.weekly, false) => 'Every week',
      (ReportFrequency.weekly, true) => 'Kila wiki',
      (ReportFrequency.fortnightly, false) => 'Every 2 weeks',
      (ReportFrequency.fortnightly, true) => 'Kila wiki 2',
      (ReportFrequency.monthly, false) => 'Every month',
      (ReportFrequency.monthly, true) => 'Kila mwezi',
      (ReportFrequency.growthStage, false) => 'At each growth stage',
      (ReportFrequency.growthStage, true) => 'Kila hatua ya ukuaji',
      (ReportFrequency.custom, false) => 'On set dates',
      (ReportFrequency.custom, true) => 'Tarehe maalum',
    };
  }

  /// Next due date from a schedule rule, starting after [from].
  /// The server generates obligations; this is used on-device to show the
  /// next expected report when the server has not sent one yet.
  static DateTime? nextDueDate(ScheduleRule rule, DateTime from) {
    final start = rule.anchorDate ?? from;
    switch (rule.frequency) {
      case ReportFrequency.daily:
        return _addDays(start, rule.interval, from);
      case ReportFrequency.weekly:
      case ReportFrequency.fortnightly:
        final stepDays = (rule.frequency == ReportFrequency.fortnightly
                ? 14
                : 7) *
            rule.interval;
        var candidate = start;
        if (rule.weekday != null) {
          candidate = _nextWeekday(candidate, rule.weekday!);
        }
        while (candidate.isBefore(from)) {
          candidate = candidate.add(Duration(days: stepDays));
        }
        return candidate;
      case ReportFrequency.monthly:
        var candidate = DateTime(start.year, start.month, start.day);
        while (candidate.isBefore(from)) {
          candidate = DateTime(
            candidate.year,
            candidate.month + rule.interval,
            candidate.day,
          );
        }
        return candidate;
      case ReportFrequency.growthStage:
        // Growth-stage due dates come from the server (stage dates are
        // agronomic data, not calendar arithmetic).
        return null;
      case ReportFrequency.custom:
        final upcoming = rule.customDates
            .where((d) => d.isAfter(from))
            .toList()
          ..sort();
        return upcoming.isEmpty ? null : upcoming.first;
    }
  }

  static DateTime _addDays(DateTime start, int interval, DateTime from) {
    var candidate = DateTime(start.year, start.month, start.day);
    while (candidate.isBefore(from)) {
      candidate = candidate.add(Duration(days: interval));
    }
    return candidate;
  }

  static DateTime _nextWeekday(DateTime date, int weekday) {
    // Dart: Monday = 1 … Sunday = 7 — same convention as the backend.
    var candidate = DateTime(date.year, date.month, date.day);
    while (candidate.weekday != weekday) {
      candidate = candidate.add(const Duration(days: 1));
    }
    return candidate;
  }

  /// Sort obligations the way the home screen shows them: overdue first,
  /// then due soonest. Done items go last.
  static List<ReportingObligation> sortForHome(
    List<ReportingObligation> obligations,
  ) {
    final sorted = List<ReportingObligation>.from(obligations);
    sorted.sort((a, b) {
      int rank(ReportingObligation o) {
        if (o.isOverdue) return 0;
        if (o.isDone) return 3;
        if (o.isDueSoon) return 1;
        return 2;
      }

      final rankDiff = rank(a).compareTo(rank(b));
      if (rankDiff != 0) return rankDiff;
      return a.dueDate.compareTo(b.dueDate);
    });
    return sorted;
  }

  /// The single next report due (for the home-screen hero card).
  static ReportingObligation? nextDue(List<ReportingObligation> obligations) {
    final pending = obligations.where((o) => !o.isDone).toList();
    if (pending.isEmpty) return null;
    return sortForHome(pending).first;
  }
}
