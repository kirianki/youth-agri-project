import 'package:flutter_test/flutter_test.dart';
import 'package:youth_agri_app/data/models/credential.dart';
import 'package:youth_agri_app/data/models/form_schema.dart';
import 'package:youth_agri_app/data/models/obligation.dart';
import 'package:youth_agri_app/data/models/submission.dart';
import 'package:youth_agri_app/data/demo/demo_data.dart';

void main() {
  group('YouthCredential', () {
    test('group credential has exactly one owner', () {
      expect(DemoData.demoGroupCredential.isValidOwner, isTrue);
      expect(DemoData.demoGroupCredential.isGroup, isTrue);
      expect(DemoData.demoGroupCredential.ownerId, 'demo-group-14');
    });

    test('individual credential has exactly one owner', () {
      expect(DemoData.demoIndividualCredential.isValidOwner, isTrue);
      expect(DemoData.demoIndividualCredential.isGroup, isFalse);
      expect(DemoData.demoIndividualCredential.ownerId, 'demo-youth-087');
    });

    test('round-trips through JSON', () {
      final json = DemoData.demoGroupCredential.toJson();
      final restored = YouthCredential.fromJson(json);
      expect(restored.username, 'kikundi-nakuru-014');
      expect(restored.ownerType, CredentialOwnerType.group);
      expect(restored.isValidOwner, isTrue);
    });
  });

  group('FormVersion (§36 example schema)', () {
    test('parses the crop-status form with all question types', () {
      final form = DemoData.cropStatusForm();
      expect(form.allQuestions.length, 8);
      final byKey = {for (final q in form.allQuestions) q.key: q};
      expect(byKey['crop_stage']!.type, QuestionType.singleChoice);
      expect(byKey['crop_stage']!.choices.length, 5);
      expect(byKey['photo_main']!.type, QuestionType.photo);
      expect(byKey['photo_main']!.required, isTrue);
      expect(byKey['gps_point']!.maxAccuracyM, 50);
      expect(byKey['pest_detail']!.relevantWhen?.question, 'pest_seen');
    });

    test('Kiswahili label falls back to English when missing', () {
      const text = LocalizedText(en: 'Growth stage');
      expect(text.inLocale(true), 'Growth stage');
      expect(
        const LocalizedText(en: 'Growth stage', sw: 'Hatua ya ukuaji')
            .inLocale(true),
        'Hatua ya ukuaji',
      );
    });
  });

  group('Submission', () {
    test('client UUID is the idempotency key and payload includes it', () {
      final submission = Submission(
        id: '123e4567-e89b-12d3-a456-426614174000',
        formVersionId: 'form-1',
        observedOn: DateTime(2027, 3, 4),
        regionId: 'region-1',
        status: SubmissionStatus.draft,
      );
      final json = submission.toApiJson();
      expect(json['id'], '123e4567-e89b-12d3-a456-426614174000');
      expect(json['observed_on'], '2027-03-04');
      expect(json['status'], 'draft');
    });

    test('status helpers match the youth-facing states', () {
      final draft = Submission(
        id: 'x',
        formVersionId: 'f',
        observedOn: DateTime(2027, 3, 4),
        regionId: 'r',
        status: SubmissionStatus.draft,
      );
      expect(draft.isDraft, isTrue);
      expect(draft.copyWith(status: SubmissionStatus.queued).isQueued, isTrue);
      expect(
        draft.copyWith(status: SubmissionStatus.accepted).isAccepted,
        isTrue,
      );
      expect(
        draft.copyWith(status: SubmissionStatus.queried).isQueried,
        isTrue,
      );
      expect(
        draft.copyWith(status: SubmissionStatus.received).isSent,
        isTrue,
      );
    });

    test('supersedes links a fixed report to the queried one', () {
      final fixed = Submission(
        id: 'new-id',
        formVersionId: 'f',
        observedOn: DateTime(2027, 3, 4),
        regionId: 'r',
        status: SubmissionStatus.queued,
        supersedesId: 'old-id',
      );
      expect(fixed.toApiJson()['supersedes'], 'old-id');
    });
  });

  group('ReportingObligation', () {
    test('daysUntilDue is negative when overdue', () {
      final obligation = ReportingObligation(
        id: 'o1',
        formVersionId: 'f',
        formTitleEn: 'Crop status',
        dueDate: DateTime.now().subtract(const Duration(days: 2)),
        graceUntil: DateTime.now().add(const Duration(days: 1)),
        status: ObligationStatus.overdue,
      );
      expect(obligation.daysUntilDue, -2);
      expect(obligation.isOverdue, isTrue);
    });
  });
}
