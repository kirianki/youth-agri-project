import 'package:flutter_test/flutter_test.dart';
import 'package:youth_agri_app/data/models/obligation.dart';
import 'package:youth_agri_app/domain/schedule.dart';

ReportingObligation obligation({
  required String id,
  required DateTime due,
  ObligationStatus status = ObligationStatus.upcoming,
}) {
  return ReportingObligation(
    id: id,
    formVersionId: 'form-1',
    formTitleEn: 'Crop status',
    dueDate: due,
    graceUntil: due.add(const Duration(days: 3)),
    status: status,
  );
}

void main() {
  group('frequency labels', () {
    test('every frequency has an English and Kiswahili label', () {
      for (final frequency in ReportFrequency.values) {
        expect(Schedule.frequencyLabel(frequency, false), isNotEmpty);
        expect(Schedule.frequencyLabel(frequency, true), isNotEmpty);
      }
    });
  });

  group('nextDueDate', () {
    test('weekly rule finds the next weekday after the reference date', () {
      // Monday 2027-03-01 is a Monday.
      final rule = const ScheduleRule(
        frequency: ReportFrequency.weekly,
        weekday: 1,
        anchorDate: null,
      );
      final next = Schedule.nextDueDate(rule, DateTime(2027, 3, 3));
      expect(next, DateTime(2027, 3, 8));
    });

    test('fortnightly rule steps 14 days', () {
      final rule = ScheduleRule(
        frequency: ReportFrequency.fortnightly,
        anchorDate: DateTime(2027, 3, 1),
      );
      expect(
        Schedule.nextDueDate(rule, DateTime(2027, 3, 5)),
        DateTime(2027, 3, 15),
      );
    });

    test('custom dates return the next listed date', () {
      final rule = ScheduleRule(
        frequency: ReportFrequency.custom,
        customDates: [DateTime(2027, 3, 10), DateTime(2027, 4, 2)],
      );
      expect(
        Schedule.nextDueDate(rule, DateTime(2027, 3, 11)),
        DateTime(2027, 4, 2),
      );
      expect(
        Schedule.nextDueDate(rule, DateTime(2027, 4, 3)),
        isNull,
      );
    });

    test('growth-stage frequency has no calendar due date', () {
      const rule = ScheduleRule(frequency: ReportFrequency.growthStage);
      expect(Schedule.nextDueDate(rule, DateTime(2027, 3, 1)), isNull);
    });
  });

  group('sortForHome / nextDue', () {
    test('overdue first, then due soonest, done last', () {
      final today = DateTime.now();
      final items = [
        obligation(id: 'done', due: today, status: ObligationStatus.accepted),
        obligation(
          id: 'soon',
          due: today.add(const Duration(days: 4)),
        ),
        obligation(
          id: 'late',
          due: today.subtract(const Duration(days: 2)),
          status: ObligationStatus.overdue,
        ),
        obligation(id: 'today', due: today, status: ObligationStatus.due),
      ];
      final sorted = Schedule.sortForHome(items);
      expect(sorted.map((o) => o.id).toList(), [
        'late',
        'today',
        'soon',
        'done',
      ]);
      expect(Schedule.nextDue(items)?.id, 'late');
    });

    test('nextDue is null when everything is done', () {
      final items = [
        obligation(
          id: 'done',
          due: DateTime.now(),
          status: ObligationStatus.accepted,
        ),
      ];
      expect(Schedule.nextDue(items), isNull);
    });
  });
}
