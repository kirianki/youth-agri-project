import 'dart:async';

import 'package:flutter/foundation.dart';

import '../core/config.dart';
import '../core/localization.dart';
import '../data/api/api_client.dart';
import '../data/api/youth_api.dart';
import '../data/demo/demo_data.dart';
import '../data/local/local_store.dart';
import '../data/models/credential.dart';
import '../data/models/form_schema.dart';
import '../data/models/obligation.dart';
import '../data/models/submission.dart';
import '../data/sync/sync_service.dart';
import 'result.dart';

/// Top-level app state, provided with `provider` above the widget tree.
///
/// Owns: the signed-in credential, locale, demo mode, connectivity,
/// cached forms/obligations/submissions, and the sync service. Screens
/// read this and never call the API directly.
class AppState extends ChangeNotifier {
  AppState({
    required LocalStore store,
    ApiClient? apiClient,
    bool demoMode = AppConfig.demoMode,
  }) : _store = store,
       _demoMode = demoMode {
    _api = YouthApi(apiClient ?? ApiClient(), _store);
    _sync = SyncService(_api, _store);
  }

  final LocalStore _store;
  late final YouthApi _api;
  late final SyncService _sync;
  final bool _demoMode;

  YouthSession? _session;
  YouthSession? get session => _session;
  YouthCredential? get credential => _session?.credential;
  bool get isSignedIn => _session != null && !(_session?.isExpired ?? true);
  bool get isDemoMode => _demoMode;

  AppLocale _locale = AppLocale.en;
  AppLocale get locale => _locale;
  AppStrings get strings => AppStrings(_locale);

  bool _online = true;
  bool get isOnline => _online;

  List<FormVersion> _forms = [];
  List<FormVersion> get forms => List.unmodifiable(_forms);

  List<ReportingObligation> _obligations = [];
  List<ReportingObligation> get obligations => List.unmodifiable(_obligations);

  List<Submission> _submissions = [];
  List<Submission> get submissions => List.unmodifiable(_submissions);

  List<AppNotification> _notifications = [];
  List<AppNotification> get notifications => List.unmodifiable(_notifications);

  SyncState get syncState => _sync.state;

  int get pendingToSend =>
      _submissions
          .where(
            (s) =>
                s.status == SubmissionStatus.draft ||
                s.status == SubmissionStatus.queued,
          )
          .length;

  int get unreadNotifications =>
      _notifications.where((n) => !n.isRead).length;

  FormVersion? formById(String id) {
    for (final form in _forms) {
      if (form.id == id) return form;
    }
    return null;
  }

  Future<void> init() async {
    await _store.init();
    _session = await _store.readSession();
    _forms = await _store.readForms();
    _obligations = await _store.readObligations();
    _submissions = await _store.readSubmissions();
    _notifications = await _store.readNotifications();
    if (_demoMode && _forms.isEmpty) {
      await _loadDemoData();
    }
    notifyListeners();
  }

  Future<void> _loadDemoData() async {
    _forms = [DemoData.cropStatusForm()];
    _obligations = DemoData.obligations();
    _submissions = DemoData.submissions();
    _notifications = DemoData.notifications();
    await _store.saveForms(_forms);
    await _store.saveObligations(_obligations);
    for (final s in _submissions) {
      await _store.saveSubmission(s);
    }
    await _store.saveNotifications(_notifications);
    await _store.saveConfigBundle(DemoData.configBundle());
  }

  void setLocale(AppLocale locale) {
    _locale = locale;
    notifyListeners();
  }

  void setOnline(bool online) {
    if (_online == online) return;
    _online = online;
    notifyListeners();
    if (online) {
      unawaited(syncNow());
    }
  }

  /// Sign in with username + PIN. In demo mode any demo credential from
  /// [DemoData.demoPins] works; anything else is rejected like the server
  /// would reject it.
  Future<Result<void>> signIn({
    required CredentialOwnerType ownerType,
    required String username,
    required String pin,
  }) async {
    if (_demoMode) {
      final credential = DemoData.credentialFor(username);
      final expectedPin = DemoData.demoPins[username];
      if (credential == null ||
          expectedPin != pin ||
          credential.ownerType != ownerType) {
        return const Err(
          AppError(AppErrorKind.unauthorized, 'Wrong username or PIN.'),
        );
      }
      _session = YouthSession(
        credential: credential,
        token: 'demo-token',
        signedInAt: DateTime.now(),
      );
      await _store.saveSession(_session!);
      await _loadDemoData();
      notifyListeners();
      return const Ok(null);
    }

    final result = await _api.signIn(username: username, pin: pin);
    switch (result) {
      case Ok(value: final session):
        _session = session;
        await _store.saveSession(session);
        await refreshAll();
        notifyListeners();
        return const Ok(null);
      case Err(error: final error):
        return Err(error);
    }
  }

  Future<void> signOut() async {
    // Shared-phone rule (design §11.2): signing out must not leave the
    // previous youth's data behind for the next person on the phone.
    _session = null;
    _forms = [];
    _obligations = [];
    _submissions = [];
    _notifications = [];
    await _store.clearAll();
    notifyListeners();
  }

  Future<void> refreshAll() async {
    if (_demoMode) return;
    final forms = await _api.fetchForms();
    if (forms is Ok<List<FormVersion>>) {
      _forms = forms.value;
      await _store.saveForms(_forms);
    }
    final obligations = await _api.fetchObligations();
    if (obligations is Ok<List<ReportingObligation>>) {
      _obligations = obligations.value;
      await _store.saveObligations(_obligations);
    }
    await _sync.refreshStatuses();
    _submissions = await _store.readSubmissions();
    notifyListeners();
  }

  Future<SyncResult> syncNow() async {
    if (_demoMode) {
      // In demo mode, "sync" just marks queued items as received so the
      // flow can be practised end to end.
      for (final s in _submissions.where(
        (s) => s.status == SubmissionStatus.queued,
      )) {
        final updated = s.copyWith(status: SubmissionStatus.received);
        await _store.saveSubmission(updated);
      }
      _submissions = await _store.readSubmissions();
      notifyListeners();
      return const SyncResult(sent: 0, failed: 0, mediaSent: 0, mediaFailed: 0);
    }
    final result = await _sync.syncNow();
    _submissions = await _store.readSubmissions();
    notifyListeners();
    return result;
  }

  Future<void> saveDraft(Submission submission) async {
    await _store.saveSubmission(submission);
    _submissions = await _store.readSubmissions();
    notifyListeners();
  }

  /// Queue a finished report for sending (answers first, media second).
  Future<void> queueSubmission(Submission submission) async {
    final queued = submission.copyWith(status: SubmissionStatus.queued);
    await _store.saveSubmission(queued);
    _submissions = await _store.readSubmissions();
    notifyListeners();
    await syncNow();
  }

  Future<void> markNotificationRead(String id) async {
    await _store.markNotificationRead(id);
    _notifications = await _store.readNotifications();
    notifyListeners();
  }
}
