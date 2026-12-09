import '../../data/models/config_bundle.dart';
import '../../data/models/credential.dart';
import '../../data/models/form_schema.dart';
import '../../data/models/obligation.dart';
import '../../data/models/submission.dart';

/// Bundled demo data, used only when `DEMO_MODE=true` (or the in-app
/// "Try a demo" path on the sign-in screen).
///
/// Clearly labelled everywhere it appears ("DEMO DATA — not live") so demo
/// content can never be mistaken for real reports. The crop-status form
/// mirrors the example schema in design §36; obligations show the
/// configurable frequencies (weekly here, fortnightly for the second
/// group) — never hard-coded weekly.
class DemoData {
  DemoData._();

  static const YouthCredential demoGroupCredential = YouthCredential(
    id: 'demo-credential-1',
    username: 'kikundi-nakuru-014',
    ownerType: CredentialOwnerType.group,
    displayName: 'Nakuru Group 14',
    groupId: 'demo-group-14',
    regionId: 'demo-region-nakuru',
    regionName: 'Nakuru',
    groupName: 'Nakuru Group 14',
  );

  static const YouthCredential demoIndividualCredential = YouthCredential(
    id: 'demo-credential-2',
    username: 'wanjiru-087',
    ownerType: CredentialOwnerType.individual,
    displayName: 'Mary Wanjiru',
    youthId: 'demo-youth-087',
    regionId: 'demo-region-nakuru',
    regionName: 'Nakuru',
  );

  /// Demo sign-ins: username → PIN. Any other username/PIN is rejected,
  /// exactly like the server would reject it.
  static const Map<String, String> demoPins = {
    'kikundi-nakuru-014': '1234',
    'wanjiru-087': '4321',
  };

  static YouthCredential? credentialFor(String username) {
    return switch (username) {
      'kikundi-nakuru-014' => demoGroupCredential,
      'wanjiru-087' => demoIndividualCredential,
      _ => null,
    };
  }

  static FormVersion cropStatusForm() {
    return FormVersion.fromJson({
      'id': 'demo-form-version-1',
      'definition': 'demo-form-crop-status',
      'definition_slug': 'crop-status',
      'title': {'en': 'Crop status', 'sw': 'Hali ya zao'},
      'version_no': 3,
      'purpose': 'crop_report',
      'schema': {
        'title': {'en': 'Crop status', 'sw': 'Hali ya zao'},
        'sections': [
          {
            'key': 'main',
            'title': {'en': 'Main', 'sw': 'Mkuu'},
            'questions': [
              {
                'key': 'crop_stage',
                'type': 'single_choice',
                'required': true,
                'label': {
                  'en': 'Growth stage',
                  'sw': 'Hatua ya ukuaji',
                },
                'choices': [
                  {
                    'value': 'germination',
                    'label': {'en': 'Germination', 'sw': 'Kupanda'},
                  },
                  {
                    'value': 'vegetative',
                    'label': {'en': 'Vegetative', 'sw': 'Majani'},
                  },
                  {
                    'value': 'flowering',
                    'label': {'en': 'Flowering', 'sw': 'Maua'},
                  },
                  {
                    'value': 'fruiting',
                    'label': {'en': 'Fruiting', 'sw': 'Matunda'},
                  },
                  {
                    'value': 'ready',
                    'label': {'en': 'Ready to harvest', 'sw': 'Tayari kuvuna'},
                  },
                ],
              },
              {
                'key': 'crop_height_cm',
                'type': 'number',
                'required': false,
                'label': {
                  'en': 'Crop height (cm)',
                  'sw': 'Urefu wa zao (cm)',
                },
                'min': 0,
                'max': 400,
              },
              {
                'key': 'pest_seen',
                'type': 'boolean',
                'required': true,
                'label': {'en': 'Pests seen?', 'sw': 'Wadudu wameonekana?'},
              },
              {
                'key': 'pest_detail',
                'type': 'text',
                'required': true,
                'relevant_when': {
                  'question': 'pest_seen',
                  'operator': 'equals',
                  'value': true,
                },
                'label': {'en': 'Describe the pests', 'sw': 'Eleza wadudu'},
              },
              {
                'key': 'water_needed',
                'type': 'boolean',
                'required': false,
                'label': {
                  'en': 'Does the crop need water?',
                  'sw': 'Zao linahitaji maji?',
                },
              },
              {
                'key': 'photo_main',
                'type': 'photo',
                'required': true,
                'label': {'en': 'Photo of the crop', 'sw': 'Picha ya zao'},
              },
              {
                'key': 'gps_point',
                'type': 'gps',
                'required': false,
                'max_accuracy_m': 50,
                'label': {'en': 'Location', 'sw': 'Mahali'},
              },
              {
                'key': 'notes',
                'type': 'text',
                'required': false,
                'label': {'en': 'Anything else?', 'sw': 'Kitu kingine?'},
              },
            ],
          },
        ],
      },
    });
  }

  static List<ReportingObligation> obligations() {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    return [
      ReportingObligation(
        id: 'demo-obligation-1',
        formVersionId: 'demo-form-version-1',
        formTitleEn: 'Crop status',
        formTitleSw: 'Hali ya zao',
        dueDate: today,
        graceUntil: today.add(const Duration(days: 3)),
        status: ObligationStatus.due,
        groupId: 'demo-group-14',
        regionName: 'Nakuru',
        seasonCropName: 'Maize — Long rains',
        scheduleRule: const ScheduleRule(
          frequency: ReportFrequency.weekly,
          weekday: 1,
          graceDays: 3,
        ),
      ),
      ReportingObligation(
        id: 'demo-obligation-2',
        formVersionId: 'demo-form-version-1',
        formTitleEn: 'Crop status',
        formTitleSw: 'Hali ya zao',
        dueDate: today.add(const Duration(days: 4)),
        graceUntil: today.add(const Duration(days: 7)),
        status: ObligationStatus.upcoming,
        groupId: 'demo-group-14',
        regionName: 'Nakuru',
        seasonCropName: 'Maize — Long rains',
        scheduleRule: const ScheduleRule(
          frequency: ReportFrequency.weekly,
          weekday: 1,
          graceDays: 3,
        ),
      ),
      ReportingObligation(
        id: 'demo-obligation-3',
        formVersionId: 'demo-form-version-1',
        formTitleEn: 'Crop status',
        formTitleSw: 'Hali ya zao',
        dueDate: today.subtract(const Duration(days: 2)),
        graceUntil: today.add(const Duration(days: 1)),
        status: ObligationStatus.overdue,
        groupId: 'demo-group-14',
        regionName: 'Nakuru',
        seasonCropName: 'Beans — Long rains',
        scheduleRule: const ScheduleRule(
          frequency: ReportFrequency.fortnightly,
          weekday: 5,
          graceDays: 3,
        ),
      ),
    ];
  }

  static List<Submission> submissions() {
    final now = DateTime.now();
    return [
      Submission(
        id: 'demo-submission-1',
        formVersionId: 'demo-form-version-1',
        observedOn: now.subtract(const Duration(days: 7)),
        regionId: 'demo-region-nakuru',
        status: SubmissionStatus.accepted,
        obligationId: 'demo-obligation-0',
        groupId: 'demo-group-14',
        channel: 'app',
        deviceCreatedAt: now.subtract(const Duration(days: 7)),
        receivedAt: now.subtract(const Duration(days: 7)),
      ),
      Submission(
        id: 'demo-submission-2',
        formVersionId: 'demo-form-version-1',
        observedOn: now.subtract(const Duration(days: 2)),
        regionId: 'demo-region-nakuru',
        status: SubmissionStatus.queried,
        obligationId: 'demo-obligation-3',
        groupId: 'demo-group-14',
        channel: 'app',
        deviceCreatedAt: now.subtract(const Duration(days: 2)),
        receivedAt: now.subtract(const Duration(days: 2)),
        queryMessage:
            'The photo is too dark to see the crop. Please take another photo in daylight.',
      ),
    ];
  }

  static List<AppNotification> notifications() {
    final now = DateTime.now();
    return [
      AppNotification(
        id: 'demo-notif-1',
        titleEn: 'Report due today',
        titleSw: 'Ripoti inafaa leo',
        bodyEn: 'Crop status for Maize — Long rains is due today.',
        bodySw: 'Hali ya zao kwa Mahindi — Mvua ndefu inafaa leo.',
        createdAt: now.subtract(const Duration(hours: 3)),
        obligationId: 'demo-obligation-1',
      ),
      AppNotification(
        id: 'demo-notif-2',
        titleEn: 'Staff asked a question',
        titleSw: 'Wafanyakazi waliuliza swali',
        bodyEn: 'Your last report needs a clearer photo. Please resend.',
        bodySw: 'Ripoti yako ya mwisho inahitaji picha wazi. Tafadhali tuma tena.',
        createdAt: now.subtract(const Duration(days: 1)),
        submissionId: 'demo-submission-2',
      ),
    ];
  }

  static ConfigBundle configBundle() {
    return ConfigBundle(
      version: 'demo-bundle-2026-12-09',
      downloadedAt: DateTime.now(),
      signature: 'demo-signature-not-verified',
      forms: [cropStatusForm().toJson()],
      settings: {'config.max_bundle_age_days': 7},
    );
  }
}
