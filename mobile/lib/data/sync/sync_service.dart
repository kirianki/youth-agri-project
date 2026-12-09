import '../../core/result.dart';
import '../api/youth_api.dart';
import '../local/local_store.dart';
import '../models/submission.dart';

/// Store-and-forward sync (design §13).
///
/// Order is deliberate:
/// 1. Answers first (small payload, works on 2G).
/// 2. Media second, one file at a time, resumable; a submission is only
///    `received` once its required media are confirmed, otherwise it is
///    `received_media_pending`.
/// 3. Reference data down (forms, obligations, config bundle) with a
///    version stamp, so the app can show how stale its data is.
///
/// Idempotency: every submission carries its client-generated UUID and
/// every request an `Idempotency-Key`; re-sending never duplicates.
/// Failures stay in the outbox and retry with backoff — nothing is
/// dropped silently.
enum SyncState { idle, syncing, offline, error }

class SyncResult {
  const SyncResult({
    required this.sent,
    required this.failed,
    required this.mediaSent,
    required this.mediaFailed,
  });
  final int sent;
  final int failed;
  final int mediaSent;
  final int mediaFailed;

  bool get allSent => failed == 0 && mediaFailed == 0;
}

class SyncService {
  SyncService(this._api, this._store);

  final YouthApi _api;
  final LocalStore _store;

  SyncState _state = SyncState.idle;
  SyncState get state => _state;

  /// Sync everything pending. Safe to call repeatedly; each step is
  /// idempotent. Returns counts so the UI can say exactly what happened.
  Future<SyncResult> syncNow() async {
    if (_state == SyncState.syncing) {
      return const SyncResult(sent: 0, failed: 0, mediaSent: 0, mediaFailed: 0);
    }
    _state = SyncState.syncing;
    var sent = 0;
    var failed = 0;
    var mediaSent = 0;
    var mediaFailed = 0;
    try {
      // 1. Answers first.
      final outbox = await _store.readOutbox();
      for (final submission in outbox) {
        final result = await _api.submitSubmission(
          submission.copyWith(status: SubmissionStatus.queued),
        );
        switch (result) {
          case Ok(value: final server):
            await _store.saveSubmission(
              server.copyWith(
                answers: submission.answers,
                media: submission.media,
              ),
            );
            sent++;
          case Err(error: final error):
            failed++;
            if (error.kind == AppErrorKind.offline) {
              _state = SyncState.offline;
              return SyncResult(
                sent: sent,
                failed: failed,
                mediaSent: mediaSent,
                mediaFailed: mediaFailed,
              );
            }
        }
      }

      // 2. Media second, for submissions the server has received.
      final submissions = await _store.readSubmissions();
      for (final submission in submissions) {
        if (!submission.isSent) continue;
        for (final media in submission.media) {
          if (media.uploadStatus == MediaUploadStatus.complete) continue;
          final result = await _api.uploadMedia(
            submissionId: submission.id,
            media: media,
          );
          switch (result) {
            case Ok():
              await _store.saveSubmission(
                submission.copyWith(
                  media: submission.media
                      .map(
                        (m) => m.id == media.id
                            ? m.copyWith(
                                uploadStatus: MediaUploadStatus.complete,
                              )
                            : m,
                      )
                      .toList(),
                ),
              );
              mediaSent++;
            case Err(error: final error):
              mediaFailed++;
              if (error.kind == AppErrorKind.offline) {
                _state = SyncState.offline;
                return SyncResult(
                  sent: sent,
                  failed: failed,
                  mediaSent: mediaSent,
                  mediaFailed: mediaFailed,
                );
              }
          }
        }
      }

      // 3. Reference data down (best effort — stale data is usable).
      await _refreshReferenceData();

      _state = failed == 0 && mediaFailed == 0
          ? SyncState.idle
          : SyncState.error;
      return SyncResult(
        sent: sent,
        failed: failed,
        mediaSent: mediaSent,
        mediaFailed: mediaFailed,
      );
    } catch (_) {
      _state = SyncState.error;
      return SyncResult(
        sent: sent,
        failed: failed + 1,
        mediaSent: mediaSent,
        mediaFailed: mediaFailed,
      );
    }
  }

  Future<void> _refreshReferenceData() async {
    switch (await _api.fetchForms()) {
      case Ok(value: final forms):
        await _store.saveForms(forms);
      case Err():
        break;
    }
    switch (await _api.fetchObligations()) {
      case Ok(value: final obligations):
        await _store.saveObligations(obligations);
      case Err():
        break;
    }
    switch (await _api.fetchConfigBundle()) {
      case Ok(value: final bundle):
        await _store.saveConfigBundle(bundle);
      case Err():
        break;
    }
  }

  /// Pull the latest submission statuses (accepted / queried) so the
  /// youth sees staff decisions without re-sending anything.
  Future<void> refreshStatuses() async {
    final result = await _api.fetchSubmissions();
    if (result is Ok<List<Submission>>) {
      final local = await _store.readSubmissions();
      final localById = {for (final s in local) s.id: s};
      for (final server in result.value) {
        final existing = localById[server.id];
        if (existing == null) {
          await _store.saveSubmission(server);
        } else {
          // Server status wins for received/accepted/queried; local
          // answers and media are preserved.
          await _store.saveSubmission(
            server.copyWith(answers: existing.answers, media: existing.media),
          );
        }
      }
    }
  }
}
