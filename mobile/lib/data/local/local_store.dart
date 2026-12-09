import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:hive_ce_flutter/hive_ce_flutter.dart';

import '../models/config_bundle.dart';
import '../models/credential.dart';
import '../models/form_schema.dart';
import '../models/obligation.dart';
import '../models/submission.dart';

/// Local store contract. The app talks to this interface only, so tests
/// can substitute [MemoryLocalStore] without Hive or a device.
///
/// Storage choice (design §13): **Hive CE encrypted boxes (AES-256)**.
/// Rationale: pure Dart (no native SQLCipher build risk on low-end
/// Android), small footprint, fast on 2G-era phones. The encryption key
/// lives in [FlutterSecureStorage] (Android Keystore), never in the boxes
/// or in code. If the organisation later requires SQLCipher, only this
/// file changes — the rest of the app is unaware of the store.
abstract class LocalStore {
  Future<void> init();

  // --- session (token lives in secure storage, not in Hive) ---
  Future<void> saveSession(YouthSession session);
  Future<YouthSession?> readSession();
  Future<void> clearSession();

  // --- reference data (downloaded when online) ---
  Future<void> saveForms(List<FormVersion> forms);
  Future<List<FormVersion>> readForms();
  Future<void> saveObligations(List<ReportingObligation> obligations);
  Future<List<ReportingObligation>> readObligations();
  Future<void> saveConfigBundle(ConfigBundle bundle);
  Future<ConfigBundle?> readConfigBundle();

  // --- submissions (drafts + outbox) ---
  Future<void> saveSubmission(Submission submission);
  Future<List<Submission>> readSubmissions();
  Future<Submission?> readSubmission(String id);
  Future<void> deleteSubmission(String id);

  /// Submissions waiting to be sent, oldest first.
  Future<List<Submission>> readOutbox();

  // --- notifications ---
  Future<void> saveNotifications(List<AppNotification> items);
  Future<List<AppNotification>> readNotifications();
  Future<void> markNotificationRead(String id);

  Future<void> clearAll();
}

/// Hive implementation. One encrypted box per collection; values are JSON
/// maps so the schema can evolve without Hive TypeAdapters.
class HiveLocalStore implements LocalStore {
  static const _secureKeyName = 'youth_agri_hive_key';
  static const _tokenKey = 'youth_agri_token';
  static const _sessionKey = 'youth_agri_session';

  final FlutterSecureStorage _secure = const FlutterSecureStorage();
  late Box<Map> _forms;
  late Box<Map> _obligations;
  late Box<Map> _submissions;
  late Box<Map> _notifications;
  late Box<Map> _meta;

  @override
  Future<void> init() async {
    await Hive.initFlutter();
    var key = await _secure.read(key: _secureKeyName);
    if (key == null) {
      final raw = Hive.generateSecureKey();
      key = base64UrlEncode(raw);
      await _secure.write(key: _secureKeyName, value: key);
    }
    final cipher = HiveAesCipher(base64Url.decode(key));
    _forms = await Hive.openBox<Map>(
      'forms',
      encryptionCipher: cipher,
    );
    _obligations = await Hive.openBox<Map>(
      'obligations',
      encryptionCipher: cipher,
    );
    _submissions = await Hive.openBox<Map>(
      'submissions',
      encryptionCipher: cipher,
    );
    _notifications = await Hive.openBox<Map>(
      'notifications',
      encryptionCipher: cipher,
    );
    _meta = await Hive.openBox<Map>('meta', encryptionCipher: cipher);
  }

  @override
  Future<void> saveSession(YouthSession session) async {
    await _secure.write(key: _tokenKey, value: session.token);
    await _meta.put(_sessionKey, {
      'credential': session.credential.toJson(),
      'signed_in_at': session.signedInAt.toIso8601String(),
      if (session.tokenExpiresAt != null)
        'token_expires_at': session.tokenExpiresAt!.toIso8601String(),
    });
  }

  @override
  Future<YouthSession?> readSession() async {
    final token = await _secure.read(key: _tokenKey);
    final raw = _meta.get(_sessionKey);
    if (token == null || raw == null) return null;
    final map = Map<String, dynamic>.from(raw);
    return YouthSession(
      credential: YouthCredential.fromJson(
        Map<String, dynamic>.from(map['credential'] as Map),
      ),
      token: token,
      signedInAt: DateTime.parse(map['signed_in_at'] as String),
      tokenExpiresAt: map['token_expires_at'] == null
          ? null
          : DateTime.tryParse(map['token_expires_at'] as String),
    );
  }

  @override
  Future<void> clearSession() async {
    await _secure.delete(key: _tokenKey);
    await _meta.delete(_sessionKey);
  }

  @override
  Future<void> saveForms(List<FormVersion> forms) async {
    await _forms.clear();
    for (final form in forms) {
      await _forms.put(form.id, form.toJson());
    }
  }

  @override
  Future<List<FormVersion>> readForms() async {
    return _forms.values
        .map((m) => FormVersion.fromJson(Map<String, dynamic>.from(m)))
        .toList();
  }

  @override
  Future<void> saveObligations(List<ReportingObligation> obligations) async {
    await _obligations.clear();
    for (final o in obligations) {
      await _obligations.put(o.id, o.toJson());
    }
  }

  @override
  Future<List<ReportingObligation>> readObligations() async {
    return _obligations.values
        .map((m) => ReportingObligation.fromJson(Map<String, dynamic>.from(m)))
        .toList();
  }

  @override
  Future<void> saveConfigBundle(ConfigBundle bundle) async {
    await _meta.put('config_bundle', bundle.toJson());
  }

  @override
  Future<ConfigBundle?> readConfigBundle() async {
    final raw = _meta.get('config_bundle');
    if (raw == null) return null;
    return ConfigBundle.fromJson(Map<String, dynamic>.from(raw));
  }

  @override
  Future<void> saveSubmission(Submission submission) async {
    await _submissions.put(submission.id, _submissionToMap(submission));
  }

  @override
  Future<List<Submission>> readSubmissions() async {
    final list = _submissions.values
        .map((m) => _submissionFromMap(Map<String, dynamic>.from(m)))
        .toList();
    list.sort((a, b) => b.observedOn.compareTo(a.observedOn));
    return list;
  }

  @override
  Future<Submission?> readSubmission(String id) async {
    final raw = _submissions.get(id);
    if (raw == null) return null;
    return _submissionFromMap(Map<String, dynamic>.from(raw));
  }

  @override
  Future<void> deleteSubmission(String id) async {
    await _submissions.delete(id);
  }

  @override
  Future<List<Submission>> readOutbox() async {
    final all = await readSubmissions();
    final queued = all
        .where(
          (s) =>
              s.status == SubmissionStatus.draft ||
              s.status == SubmissionStatus.queued,
        )
        .toList();
    queued.sort((a, b) => a.observedOn.compareTo(b.observedOn));
    return queued;
  }

  @override
  Future<void> saveNotifications(List<AppNotification> items) async {
    await _notifications.clear();
    for (final n in items) {
      await _notifications.put(n.id, n.toJson());
    }
  }

  @override
  Future<List<AppNotification>> readNotifications() async {
    return _notifications.values.map((m) {
      final map = Map<String, dynamic>.from(m);
      return AppNotification(
        id: map['id'] as String,
        titleEn: map['title_en'] as String,
        titleSw: map['title_sw'] as String?,
        bodyEn: map['body_en'] as String,
        bodySw: map['body_sw'] as String?,
        createdAt: DateTime.parse(map['created_at'] as String),
        obligationId: map['obligation'] as String?,
        submissionId: map['submission'] as String?,
        isRead: map['is_read'] as bool? ?? false,
      );
    }).toList();
  }

  @override
  Future<void> markNotificationRead(String id) async {
    final raw = _notifications.get(id);
    if (raw == null) return;
    final map = Map<String, dynamic>.from(raw);
    map['is_read'] = true;
    await _notifications.put(id, map);
  }

  @override
  Future<void> clearAll() async {
    await _forms.clear();
    await _obligations.clear();
    await _submissions.clear();
    await _notifications.clear();
    await _meta.clear();
    await clearSession();
  }

  static Map<String, dynamic> _submissionToMap(Submission s) => {
    ...s.toApiJson(),
    'answers': s.answers.map((a) => a.toJson()).toList(),
    'media': s.media.map((m) => m.toJson()).toList(),
    'query_message': s.queryMessage,
    if (s.receivedAt != null)
      'received_at': s.receivedAt!.toIso8601String(),
  };

  static Submission _submissionFromMap(Map<String, dynamic> map) {
    final base = Submission.fromJson(map);
    return base.copyWith(
      answers: ((map['answers'] as List?) ?? [])
          .map(
            (a) => SubmissionAnswer.fromJson(a as Map<String, dynamic>),
          )
          .toList(),
      media: ((map['media'] as List?) ?? [])
          .map((m) {
            final mm = Map<String, dynamic>.from(m as Map);
            return SubmissionMedia(
              id: mm['id'] as String,
              questionKey: mm['question_key'] as String,
              localPath: mm['local_path'] as String,
              remoteKey: mm['file'] as String?,
              contentType: mm['content_type'] as String? ?? 'image/jpeg',
              sizeBytes: mm['size_bytes'] as int? ?? 0,
              sha256: mm['sha256'] as String? ?? '',
              uploadStatus: MediaUploadStatus.values.firstWhere(
                (e) => e.name == (mm['upload_status'] as String? ?? 'pending'),
                orElse: () => MediaUploadStatus.pending,
              ),
            );
          })
          .toList(),
    );
  }
}

/// In-memory store for tests and for demo mode without Hive.
class MemoryLocalStore implements LocalStore {
  YouthSession? _session;
  List<FormVersion> _forms = [];
  List<ReportingObligation> _obligations = [];
  ConfigBundle? _bundle;
  final Map<String, Submission> _submissions = {};
  List<AppNotification> _notifications = [];

  @override
  Future<void> init() async {}

  @override
  Future<void> saveSession(YouthSession session) async => _session = session;

  @override
  Future<YouthSession?> readSession() async => _session;

  @override
  Future<void> clearSession() async => _session = null;

  @override
  Future<void> saveForms(List<FormVersion> forms) async => _forms = forms;

  @override
  Future<List<FormVersion>> readForms() async => List.of(_forms);

  @override
  Future<void> saveObligations(List<ReportingObligation> obligations) async =>
      _obligations = obligations;

  @override
  Future<List<ReportingObligation>> readObligations() async =>
      List.of(_obligations);

  @override
  Future<void> saveConfigBundle(ConfigBundle bundle) async => _bundle = bundle;

  @override
  Future<ConfigBundle?> readConfigBundle() async => _bundle;

  @override
  Future<void> saveSubmission(Submission submission) async =>
      _submissions[submission.id] = submission;

  @override
  Future<List<Submission>> readSubmissions() async {
    final list = _submissions.values.toList();
    list.sort((a, b) => b.observedOn.compareTo(a.observedOn));
    return list;
  }

  @override
  Future<Submission?> readSubmission(String id) async => _submissions[id];

  @override
  Future<void> deleteSubmission(String id) async => _submissions.remove(id);

  @override
  Future<List<Submission>> readOutbox() async {
    final list = _submissions.values
        .where(
          (s) =>
              s.status == SubmissionStatus.draft ||
              s.status == SubmissionStatus.queued,
        )
        .toList();
    list.sort((a, b) => a.observedOn.compareTo(b.observedOn));
    return list;
  }

  @override
  Future<void> saveNotifications(List<AppNotification> items) async =>
      _notifications = items;

  @override
  Future<List<AppNotification>> readNotifications() async =>
      List.of(_notifications);

  @override
  Future<void> markNotificationRead(String id) async {
    _notifications = _notifications
        .map((n) => n.id == id ? n.copyWith(isRead: true) : n)
        .toList();
  }

  @override
  Future<void> clearAll() async {
    _session = null;
    _forms = [];
    _obligations = [];
    _bundle = null;
    _submissions.clear();
    _notifications = [];
  }
}
