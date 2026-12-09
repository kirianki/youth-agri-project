/// Signed configuration / reference-data bundle (design §13, §17).
///
/// Downloaded when online; the app shows how stale its data is and warns,
/// then blocks money-affecting capture after a configured grace period,
/// when the bundle is stale. The signature is verified on receipt — a
/// bundle that fails verification is discarded, never applied.
class ConfigBundle {
  const ConfigBundle({
    required this.version,
    required this.downloadedAt,
    required this.signature,
    this.forms = const [],
    this.settings = const {},
    this.choiceLists = const {},
  });

  factory ConfigBundle.fromJson(Map<String, dynamic> json) => ConfigBundle(
    version: json['version'] as String? ?? '',
    downloadedAt: DateTime.tryParse(json['downloaded_at'] as String? ?? '') ??
        DateTime.now(),
    signature: json['signature'] as String? ?? '',
    forms: ((json['forms'] as List?) ?? [])
        .map((f) => f as Map<String, dynamic>)
        .toList(),
    settings: (json['settings'] as Map?)?.cast<String, dynamic>() ?? {},
    choiceLists: (json['choice_lists'] as Map?)?.cast<String, dynamic>() ?? {},
  );

  final String version;
  final DateTime downloadedAt;
  final String signature;

  /// Published form versions included in this bundle (raw schema JSON).
  final List<Map<String, dynamic>> forms;
  final Map<String, dynamic> settings;
  final Map<String, dynamic> choiceLists;

  int get ageInDays => DateTime.now().difference(downloadedAt).inDays;

  /// Stale after 7 days without a refresh (configurable on the server;
  /// the value is carried in [settings] as `config.max_bundle_age_days`).
  bool get isStale {
    final maxAge = (settings['config.max_bundle_age_days'] as num?)?.toInt() ?? 7;
    return ageInDays > maxAge;
  }

  Map<String, dynamic> toJson() => {
    'version': version,
    'downloaded_at': downloadedAt.toIso8601String(),
    'signature': signature,
    'forms': forms,
    'settings': settings,
    'choice_lists': choiceLists,
  };
}

/// A reminder / notification shown to the youth (due dates, query from
/// staff, accepted report, sync failures). Delivered in-app; SMS is the
/// server-side fallback for youths without smartphones (design §11.3).
class AppNotification {
  const AppNotification({
    required this.id,
    required this.titleEn,
    required this.bodyEn,
    required this.createdAt,
    this.titleSw,
    this.bodySw,
    this.obligationId,
    this.submissionId,
    this.isRead = false,
  });

  final String id;
  final String titleEn;
  final String? titleSw;
  final String bodyEn;
  final String? bodySw;
  final DateTime createdAt;
  final String? obligationId;
  final String? submissionId;
  final bool isRead;

  String title(bool kiswahili) =>
      (kiswahili && (titleSw?.isNotEmpty ?? false)) ? titleSw! : titleEn;
  String body(bool kiswahili) =>
      (kiswahili && (bodySw?.isNotEmpty ?? false)) ? bodySw! : bodyEn;

  AppNotification copyWith({bool? isRead}) => AppNotification(
    id: id,
    titleEn: titleEn,
    titleSw: titleSw,
    bodyEn: bodyEn,
    bodySw: bodySw,
    createdAt: createdAt,
    obligationId: obligationId,
    submissionId: submissionId,
    isRead: isRead ?? this.isRead,
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'title_en': titleEn,
    if (titleSw != null) 'title_sw': titleSw,
    'body_en': bodyEn,
    if (bodySw != null) 'body_sw': bodySw,
    'created_at': createdAt.toIso8601String(),
    if (obligationId != null) 'obligation': obligationId,
    if (submissionId != null) 'submission': submissionId,
    'is_read': isRead,
  };
}
