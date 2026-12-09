/// A youth report submission (backend: `forms.Submission`,
/// design §11/§13).
///
/// Submissions are append-only on the server. The client generates the
/// UUID, so re-sending the same UUID never duplicates a report
/// (idempotency, design §13). Device time is stored for evidence only —
/// the device clock is never trusted for business dates.
enum SubmissionStatus {
  draft,
  queued,
  received,
  receivedMediaPending,
  accepted,
  queried,
  superseded,
}

SubmissionStatus submissionStatusFromString(String value) {
  return switch (value) {
    'draft' => SubmissionStatus.draft,
    'queued' => SubmissionStatus.queued,
    'received' => SubmissionStatus.received,
    'received_media_pending' => SubmissionStatus.receivedMediaPending,
    'accepted' => SubmissionStatus.accepted,
    'queried' => SubmissionStatus.queried,
    'superseded' => SubmissionStatus.superseded,
    _ => SubmissionStatus.draft,
  };
}

String submissionStatusToApi(SubmissionStatus status) {
  return switch (status) {
    SubmissionStatus.draft => 'draft',
    SubmissionStatus.queued => 'queued',
    SubmissionStatus.received => 'received',
    SubmissionStatus.receivedMediaPending => 'received_media_pending',
    SubmissionStatus.accepted => 'accepted',
    SubmissionStatus.queried => 'queried',
    SubmissionStatus.superseded => 'superseded',
  };
}

class SubmissionAnswer {
  const SubmissionAnswer({
    required this.questionKey,
    this.repeatIndex = 0,
    this.valueText,
    this.valueNumber,
    this.valueDate,
    this.valueJson,
  });

  factory SubmissionAnswer.fromJson(Map<String, dynamic> json) =>
      SubmissionAnswer(
        questionKey: json['question_key'] as String? ?? '',
        repeatIndex: json['repeat_index'] as int? ?? 0,
        valueText: json['value_text'] as String?,
        valueNumber: (json['value_number'] as num?)?.toDouble(),
        valueDate: json['value_date'] == null
            ? null
            : DateTime.tryParse(json['value_date'] as String),
        valueJson: json['value_json'],
      );

  final String questionKey;
  final int repeatIndex;
  final String? valueText;
  final double? valueNumber;
  final DateTime? valueDate;
  final dynamic valueJson;

  Map<String, dynamic> toJson() => {
    'question_key': questionKey,
    'repeat_index': repeatIndex,
    if (valueText != null) 'value_text': valueText,
    if (valueNumber != null) 'value_number': valueNumber,
    if (valueDate != null)
      'value_date': valueDate!.toIso8601String().substring(0, 10),
    if (valueJson != null) 'value_json': valueJson,
  };
}

enum MediaUploadStatus { pending, uploading, complete, failed }

class SubmissionMedia {
  const SubmissionMedia({
    required this.id,
    required this.questionKey,
    required this.localPath,
    this.remoteKey,
    this.contentType = 'image/jpeg',
    this.sizeBytes = 0,
    this.sha256 = '',
    this.uploadStatus = MediaUploadStatus.pending,
    this.capturedAt,
  });

  final String id;
  final String questionKey;

  /// Path on this device. The original is kept until the server confirms
  /// receipt (design §11.2), then it may be pruned.
  final String localPath;

  /// Object-storage key, set by the server after upload.
  final String? remoteKey;
  final String contentType;
  final int sizeBytes;
  final String sha256;
  final MediaUploadStatus uploadStatus;
  final DateTime? capturedAt;

  SubmissionMedia copyWith({MediaUploadStatus? uploadStatus, String? remoteKey}) =>
      SubmissionMedia(
        id: id,
        questionKey: questionKey,
        localPath: localPath,
        remoteKey: remoteKey ?? this.remoteKey,
        contentType: contentType,
        sizeBytes: sizeBytes,
        sha256: sha256,
        uploadStatus: uploadStatus ?? this.uploadStatus,
        capturedAt: capturedAt,
      );

  Map<String, dynamic> toJson() => {
    'id': id,
    'question_key': questionKey,
    'local_path': localPath,
    if (remoteKey != null) 'file': remoteKey,
    'content_type': contentType,
    'size_bytes': sizeBytes,
    'sha256': sha256,
    'upload_status': uploadStatus.name,
  };
}

class Submission {
  const Submission({
    required this.id,
    required this.formVersionId,
    required this.observedOn,
    required this.regionId,
    required this.status,
    this.obligationId,
    this.groupId,
    this.youthId,
    this.plotAllocationId,
    this.seasonCropId,
    this.channel = 'app',
    this.answers = const [],
    this.media = const [],
    this.gpsLat,
    this.gpsLng,
    this.gpsAccuracyM,
    this.deviceCreatedAt,
    this.receivedAt,
    this.queryMessage = '',
    this.clientPayloadHash = '',
    this.supersedesId,
  });

  factory Submission.fromJson(Map<String, dynamic> json) => Submission(
    id: json['id'] as String? ?? '',
    formVersionId: json['form_version'] as String? ?? '',
    observedOn: DateTime.parse(json['observed_on'] as String),
    regionId: json['region'] as String? ?? '',
    status: submissionStatusFromString(json['status'] as String? ?? 'draft'),
    obligationId: json['obligation'] as String?,
    groupId: json['group'] as String?,
    youthId: json['youth'] as String?,
    plotAllocationId: json['plot_allocation'] as String?,
    seasonCropId: json['season_crop'] as String?,
    channel: json['channel'] as String? ?? 'app',
    gpsLat: (json['gps_lat'] as num?)?.toDouble(),
    gpsLng: (json['gps_lng'] as num?)?.toDouble(),
    gpsAccuracyM: (json['gps_accuracy_m'] as num?)?.toDouble(),
    deviceCreatedAt: json['device_created_at'] == null
        ? null
        : DateTime.tryParse(json['device_created_at'] as String),
    receivedAt: json['received_at'] == null
        ? null
        : DateTime.tryParse(json['received_at'] as String),
    queryMessage: json['query_message'] as String? ?? '',
    clientPayloadHash: json['client_payload_hash'] as String? ?? '',
  );

  /// Client-generated UUID — the idempotency key (design §13).
  final String id;
  final String formVersionId;
  final DateTime observedOn;
  final String regionId;
  final SubmissionStatus status;
  final String? obligationId;
  final String? groupId;
  final String? youthId;
  final String? plotAllocationId;
  final String? seasonCropId;
  final String channel;
  final List<SubmissionAnswer> answers;
  final List<SubmissionMedia> media;
  final double? gpsLat;
  final double? gpsLng;
  final double? gpsAccuracyM;
  final DateTime? deviceCreatedAt;
  final DateTime? receivedAt;

  /// Plain-language question from staff when [status] is queried.
  final String queryMessage;
  final String clientPayloadHash;

  /// When a queried report is fixed, the new submission supersedes this
  /// one (append-only — the old record is never edited, design §13).
  final String? supersedesId;

  /// States the youth sees (design §11.2): draft, waiting to send,
  /// sent, accepted, queried.
  bool get isDraft => status == SubmissionStatus.draft;
  bool get isQueued => status == SubmissionStatus.queued;
  bool get isSent =>
      status == SubmissionStatus.received ||
      status == SubmissionStatus.receivedMediaPending;
  bool get isAccepted => status == SubmissionStatus.accepted;
  bool get isQueried => status == SubmissionStatus.queried;
  bool get needsMedia =>
      status == SubmissionStatus.receivedMediaPending ||
      media.any((m) => m.uploadStatus != MediaUploadStatus.complete);

  Submission copyWith({
    SubmissionStatus? status,
    List<SubmissionAnswer>? answers,
    List<SubmissionMedia>? media,
    String? queryMessage,
    DateTime? receivedAt,
    String? supersedesId,
  }) => Submission(
    id: id,
    formVersionId: formVersionId,
    observedOn: observedOn,
    regionId: regionId,
    status: status ?? this.status,
    obligationId: obligationId,
    groupId: groupId,
    youthId: youthId,
    plotAllocationId: plotAllocationId,
    seasonCropId: seasonCropId,
    channel: channel,
    answers: answers ?? this.answers,
    media: media ?? this.media,
    gpsLat: gpsLat,
    gpsLng: gpsLng,
    gpsAccuracyM: gpsAccuracyM,
    deviceCreatedAt: deviceCreatedAt,
    receivedAt: receivedAt ?? this.receivedAt,
    queryMessage: queryMessage ?? this.queryMessage,
    clientPayloadHash: clientPayloadHash,
    supersedesId: supersedesId ?? this.supersedesId,
  );

  /// Payload sent to `POST /api/v1/youth/submissions/` (answers first,
  /// media second — design §13).
  Map<String, dynamic> toApiJson() => {
    'id': id,
    'form_version': formVersionId,
    if (obligationId != null) 'obligation': obligationId,
    if (groupId != null) 'group': groupId,
    if (youthId != null) 'youth': youthId,
    if (plotAllocationId != null) 'plot_allocation': plotAllocationId,
    if (seasonCropId != null) 'season_crop': seasonCropId,
    'region': regionId,
    'channel': channel,
    'status': submissionStatusToApi(status),
    'observed_on': observedOn.toIso8601String().substring(0, 10),
    if (deviceCreatedAt != null)
      'device_created_at': deviceCreatedAt!.toIso8601String(),
    if (gpsLat != null) 'gps_lat': gpsLat.toString(),
    if (gpsLng != null) 'gps_lng': gpsLng.toString(),
    if (gpsAccuracyM != null) 'gps_accuracy_m': gpsAccuracyM.toString(),
    'client_payload_hash': clientPayloadHash,
    if (supersedesId != null) 'supersedes': supersedesId,
    'answers': answers.map((a) => a.toJson()).toList(),
  };
}
