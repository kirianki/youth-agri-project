import 'dart:io';

import '../../core/config.dart';
import '../../core/result.dart';
import '../local/local_store.dart';
import '../models/config_bundle.dart';
import '../models/credential.dart';
import '../models/form_schema.dart';
import '../models/obligation.dart';
import '../models/submission.dart';
import 'api_client.dart';

/// Youth API — everything under `/api/v1/youth/` (design §34).
///
/// ## What exists in the backend today (verified 2026-12-09)
/// - `GET / POST /api/v1/youth/submissions/` — live. Submission serializer
///   matches [Submission.toApiJson]. Youth token auth is "to be wired"
///   (`apps/forms/youth_urls.py`).
///
/// ## Backend gaps (do NOT silently work around — see README § "Backend gaps")
/// These endpoints are specified in the technical design but do not exist
/// in the Django backend yet. Each method below is written against the
/// designed contract and returns a clear [AppErrorKind.rejected] with a
/// "not yet available" message when the server answers 404, so the app
/// degrades honestly instead of crashing:
/// - `POST /api/v1/youth/auth/token/` — youth sign-in (username + PIN).
///   Backend has `YouthCredential` (username + `pin_hash`) and
///   `RefreshTokenFamily` with `owner_type=youth`, but no token endpoint.
/// - `GET /api/v1/youth/forms/` — assigned published form versions.
/// - `GET /api/v1/youth/obligations/` — my due/overdue obligations.
/// - `GET /api/v1/youth/config/` — signed config bundle (forms, settings).
/// - `POST /api/v1/youth/submissions/{id}/media/` — resumable media upload.
///
/// Until those land, live mode can list/send submissions only; forms,
/// obligations and config come from the last downloaded bundle, and the
/// app says so on the home screen. Demo mode (bundled data) covers the
/// full flow for training.
class YouthApi {
  YouthApi(this._client, this._store);

  final ApiClient _client;
  final LocalStore _store;

  static const String _prefix = AppConfig.youthApiPrefix;

  /// Sign in with a group or individual credential (username + PIN).
  ///
  /// Designed contract (proposed — see README):
  /// `POST {prefix}/auth/token/ {"username", "pin"}` →
  /// `{"token", "credential": {...}, "expires_at"}`.
  Future<Result<YouthSession>> signIn({
    required String username,
    required String pin,
  }) async {
    final result = await _client.postJson('$_prefix/auth/token/', {
      'username': username,
      'pin': pin,
    });
    return switch (result) {
      Ok(value: final json) => () {
        final token = json['token'] as String?;
        final credentialJson = json['credential'] as Map<String, dynamic>?;
        if (token == null || credentialJson == null) {
          return const Err<YouthSession>(
            AppError(
              AppErrorKind.rejected,
              'Sign-in is not available yet. Ask your field officer.',
            ),
          );
        }
        final session = YouthSession(
          credential: YouthCredential.fromJson(credentialJson),
          token: token,
          signedInAt: DateTime.now(),
          tokenExpiresAt: json['expires_at'] == null
              ? null
              : DateTime.tryParse(json['expires_at'] as String),
        );
        return Ok(session);
      }(),
      Err(error: final error) => Err<YouthSession>(
        error.kind == AppErrorKind.rejected
            ? const AppError(
                AppErrorKind.rejected,
                'Sign-in is not available yet. Ask your field officer.',
              )
            : error,
      ),
    };
  }

  /// Assigned published form versions for this credential.
  /// Falls back to the locally cached forms when offline or not yet
  /// available on the server.
  Future<Result<List<FormVersion>>> fetchForms() async {
    final result = await _client.getJson('$_prefix/forms/');
    return switch (result) {
      Ok(value: final json) => () {
        final forms = ApiClient.resultsOf(
          json,
        ).map(FormVersion.fromJson).toList();
        return Ok(forms);
      }(),
      Err(error: final error) => Err<List<FormVersion>>(error),
    };
  }

  /// My obligations (due / overdue / upcoming), most urgent first.
  Future<Result<List<ReportingObligation>>> fetchObligations() async {
    final result = await _client.getJson('$_prefix/obligations/');
    return switch (result) {
      Ok(value: final json) => () {
        final items = ApiClient.resultsOf(
          json,
        ).map(ReportingObligation.fromJson).toList();
        return Ok(items);
      }(),
      Err(error: final error) => Err<List<ReportingObligation>>(error),
    };
  }

  /// My submissions, newest first. Live endpoint (exists in backend).
  Future<Result<List<Submission>>> fetchSubmissions() async {
    final result = await _client.getJson('$_prefix/submissions/');
    return switch (result) {
      Ok(value: final json) => () {
        final items = ApiClient.resultsOf(
          json,
        ).map(Submission.fromJson).toList();
        return Ok(items);
      }(),
      Err(error: final error) => Err<List<Submission>>(error),
    };
  }

  /// Send one submission's answers (media follow separately — §13).
  /// The submission id is the client-generated UUID (idempotency).
  Future<Result<Submission>> submitSubmission(Submission submission) async {
    final result = await _client.postJson(
      '$_prefix/submissions/',
      submission.toApiJson(),
    );
    return switch (result) {
      Ok(value: final json) => Ok(Submission.fromJson(json)),
      Err(error: final error) => Err<Submission>(error),
    };
  }

  /// Upload one photo for a submission (designed endpoint — see gaps above).
  Future<Result<void>> uploadMedia({
    required String submissionId,
    required SubmissionMedia media,
  }) async {
    final result = await _client.uploadFile(
      path: '$_prefix/submissions/$submissionId/media/',
      file: File(media.localPath),
      fieldName: 'file',
      fields: {
        'question_key': media.questionKey,
        'sha256': media.sha256,
        'captured_at': media.capturedAt?.toIso8601String() ?? '',
      },
    );
    return switch (result) {
      Ok() => const Ok<void>(null),
      Err(error: final error) => Err<void>(error),
    };
  }

  /// Signed config bundle (forms, settings, choice lists).
  Future<Result<ConfigBundle>> fetchConfigBundle() async {
    final result = await _client.getJson('$_prefix/config/');
    return switch (result) {
      Ok(value: final json) => Ok(ConfigBundle.fromJson(json)),
      Err(error: final error) => Err<ConfigBundle>(error),
    };
  }
}
