import 'package:flutter_test/flutter_test.dart';
import 'package:youth_agri_app/data/local/local_store.dart';
import 'package:youth_agri_app/data/models/submission.dart';

Submission _submission(String id, SubmissionStatus status) {
  return Submission(
    id: id,
    formVersionId: 'form-1',
    observedOn: DateTime(2027, 3, 4),
    regionId: 'region-1',
    status: status,
  );
}

void main() {
  group('outbox (MemoryLocalStore)', () {
    test('drafts and queued items are in the outbox, sent items are not', () async {
      final store = MemoryLocalStore();
      await store.init();
      await store.saveSubmission(_submission('a', SubmissionStatus.draft));
      await store.saveSubmission(_submission('b', SubmissionStatus.queued));
      await store.saveSubmission(_submission('c', SubmissionStatus.received));
      await store.saveSubmission(_submission('d', SubmissionStatus.accepted));

      final outbox = await store.readOutbox();
      expect(outbox.map((s) => s.id).toList(), ['a', 'b']);
    });

    test('outbox is ordered oldest first', () async {
      final store = MemoryLocalStore();
      await store.init();
      final newer = _submission('new', SubmissionStatus.queued);
      final older = Submission(
        id: 'old',
        formVersionId: 'form-1',
        observedOn: DateTime(2027, 3, 1),
        regionId: 'region-1',
        status: SubmissionStatus.queued,
      );
      await store.saveSubmission(newer);
      await store.saveSubmission(older);
      final outbox = await store.readOutbox();
      expect(outbox.first.id, 'old');
    });

    test('saving the same id overwrites instead of duplicating', () async {
      final store = MemoryLocalStore();
      await store.init();
      await store.saveSubmission(_submission('a', SubmissionStatus.draft));
      await store.saveSubmission(_submission('a', SubmissionStatus.queued));
      final all = await store.readSubmissions();
      expect(all.length, 1);
      expect(all.first.status, SubmissionStatus.queued);
      expect((await store.readOutbox()).length, 1);
    });

    test('clearAll wipes the outbox (shared-phone sign-out)', () async {
      final store = MemoryLocalStore();
      await store.init();
      await store.saveSubmission(_submission('a', SubmissionStatus.draft));
      await store.clearAll();
      expect(await store.readOutbox(), isEmpty);
      expect(await store.readSubmissions(), isEmpty);
    });
  });
}
