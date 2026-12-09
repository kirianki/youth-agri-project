/// A reporting obligation (backend: `forms.ReportingObligation`,
/// design §12).
///
/// The scheduler generates these ahead of time: who owes what form, for
/// which plot/season, due when, with a grace period. Frequency is
/// configuration — never assumed weekly (see [ScheduleRule]).
enum ObligationStatus { upcoming, due, overdue, submitted, accepted, queried }

ObligationStatus obligationStatusFromString(String value) {
  return switch (value) {
    'upcoming' => ObligationStatus.upcoming,
    'due' => ObligationStatus.due,
    'overdue' => ObligationStatus.overdue,
    'submitted' => ObligationStatus.submitted,
    'accepted' => ObligationStatus.accepted,
    'queried' => ObligationStatus.queried,
    _ => ObligationStatus.upcoming,
  };
}

/// Reporting frequency, from `FormAssignment.schedule_rule`
/// (design §36). Set per region / crop / form / group / individual.
enum ReportFrequency { daily, weekly, fortnightly, monthly, growthStage, custom }

ReportFrequency frequencyFromString(String value) {
  return switch (value) {
    'daily' => ReportFrequency.daily,
    'weekly' => ReportFrequency.weekly,
    'fortnightly' => ReportFrequency.fortnightly,
    'monthly' => ReportFrequency.monthly,
    'growth_stage' => ReportFrequency.growthStage,
    'custom' => ReportFrequency.custom,
    _ => ReportFrequency.weekly,
  };
}

class ScheduleRule {
  const ScheduleRule({
    required this.frequency,
    this.interval = 1,
    this.anchorDate,
    this.weekday,
    this.graceDays = 3,
    this.reminderOffsetsDays = const [2, 0],
    this.escalateAfterDays = 5,
    this.customDates = const [],
  });

  factory ScheduleRule.fromJson(Map<String, dynamic> json) => ScheduleRule(
    frequency: frequencyFromString(json['frequency'] as String? ?? 'weekly'),
    interval: json['interval'] as int? ?? 1,
    anchorDate: json['anchor_date'] == null
        ? null
        : DateTime.tryParse(json['anchor_date'] as String),
    weekday: json['weekday'] as int?,
    graceDays: json['grace_days'] as int? ?? 3,
    reminderOffsetsDays: ((json['reminder_offsets_days'] as List?) ?? [2, 0])
        .map((e) => (e as num).toInt())
        .toList(),
    escalateAfterDays: json['escalate_after_days'] as int? ?? 5,
    customDates: ((json['custom_dates'] as List?) ?? [])
        .map((e) => DateTime.tryParse(e as String))
        .whereType<DateTime>()
        .toList(),
  );

  final ReportFrequency frequency;

  /// Every N periods (e.g. every 2 weeks when frequency is weekly).
  final int interval;
  final DateTime? anchorDate;

  /// 1 = Monday … 7 = Sunday, for weekly schedules.
  final int? weekday;
  final int graceDays;
  final List<int> reminderOffsetsDays;
  final int escalateAfterDays;
  final List<DateTime> customDates;

  Map<String, dynamic> toJson() => {
    'frequency': frequency.name,
    'interval': interval,
    if (anchorDate != null)
      'anchor_date': anchorDate!.toIso8601String().substring(0, 10),
    if (weekday != null) 'weekday': weekday,
    'grace_days': graceDays,
    'reminder_offsets_days': reminderOffsetsDays,
    'escalate_after_days': escalateAfterDays,
  };
}

class ReportingObligation {
  const ReportingObligation({
    required this.id,
    required this.formVersionId,
    required this.formTitleEn,
    required this.dueDate,
    required this.graceUntil,
    required this.status,
    this.formTitleSw,
    this.assignmentId,
    this.groupId,
    this.youthId,
    this.seasonCropName,
    this.regionName,
    this.submissionId,
    this.reminderCount = 0,
    this.scheduleRule,
  });

  factory ReportingObligation.fromJson(Map<String, dynamic> json) =>
      ReportingObligation(
        id: json['id'] as String? ?? '',
        formVersionId: json['form_version'] as String? ?? '',
        formTitleEn: json['form_title_en'] as String? ?? '',
        formTitleSw: json['form_title_sw'] as String?,
        dueDate: DateTime.parse(json['due_date'] as String),
        graceUntil: DateTime.parse(json['grace_until'] as String),
        status: obligationStatusFromString(json['status'] as String? ?? ''),
        assignmentId: json['assignment'] as String?,
        groupId: json['group'] as String?,
        youthId: json['youth'] as String?,
        seasonCropName: json['season_crop_name'] as String?,
        regionName: json['region_name'] as String?,
        submissionId: json['submission'] as String?,
        reminderCount: json['reminder_count'] as int? ?? 0,
        scheduleRule: json['schedule_rule'] == null
            ? null
            : ScheduleRule.fromJson(json['schedule_rule'] as Map<String, dynamic>),
      );

  final String id;
  final String formVersionId;
  final String formTitleEn;
  final String? formTitleSw;
  final DateTime dueDate;
  final DateTime graceUntil;
  final ObligationStatus status;
  final String? assignmentId;
  final String? groupId;
  final String? youthId;
  final String? seasonCropName;
  final String? regionName;
  final String? submissionId;
  final int reminderCount;
  final ScheduleRule? scheduleRule;

  String title(bool kiswahili) =>
      (kiswahili && (formTitleSw?.isNotEmpty ?? false)) ? formTitleSw! : formTitleEn;

  /// Days from today (local date) until the due date. Negative = overdue.
  int get daysUntilDue {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final due = DateTime(dueDate.year, dueDate.month, dueDate.day);
    return due.difference(today).inDays;
  }

  bool get isOverdue => status == ObligationStatus.overdue || daysUntilDue < 0;
  bool get isDueSoon => daysUntilDue >= 0 && daysUntilDue <= 2;
  bool get isDone =>
      status == ObligationStatus.submitted ||
      status == ObligationStatus.accepted;

  Map<String, dynamic> toJson() => {
    'id': id,
    'form_version': formVersionId,
    'form_title_en': formTitleEn,
    if (formTitleSw != null) 'form_title_sw': formTitleSw,
    'due_date': dueDate.toIso8601String().substring(0, 10),
    'grace_until': graceUntil.toIso8601String().substring(0, 10),
    'status': status.name,
    if (groupId != null) 'group': groupId,
    if (youthId != null) 'youth': youthId,
    if (submissionId != null) 'submission': submissionId,
    'reminder_count': reminderCount,
  };
}
