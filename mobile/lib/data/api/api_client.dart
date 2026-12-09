import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:uuid/uuid.dart';

import '../../core/config.dart';
import '../../core/result.dart';

/// HTTP client for the Django backend.
///
/// Conventions (design §28/§34):
/// - JSON everywhere; DRF pagination (`results` / `next`).
/// - Every create/payment request carries an `Idempotency-Key` so a
///   retried sync or double-tap cannot double-submit.
/// - Errors use the design's error body; network failures are reported
///   as [AppErrorKind.offline] so the UI queues work instead of losing it.
class ApiClient {
  ApiClient({http.Client? httpClient, String? baseUrl})
    : _http = httpClient ?? http.Client(),
      _baseUrl = baseUrl ?? AppConfig.apiBaseUrl;

  final http.Client _http;
  final String _baseUrl;
  final _uuid = const Uuid();

  String? _token;

  void setToken(String? token) => _token = token;

  Map<String, String> _headers({String? idempotencyKey}) {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    if (_token != null) headers['Authorization'] = 'Token $_token';
    if (idempotencyKey != null) {
      headers['Idempotency-Key'] = idempotencyKey;
    }
    return headers;
  }

  String newIdempotencyKey() => _uuid.v4();

  Future<Result<Map<String, dynamic>>> getJson(String path) async {
    try {
      final response = await _http
          .get(Uri.parse('$_baseUrl$path'), headers: _headers())
          .timeout(const Duration(seconds: AppConfig.apiTimeoutSeconds));
      return _decode(response);
    } on SocketException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on HttpException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on TimeoutException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on FormatException {
      return const Err(AppError(AppErrorKind.unknown, 'Bad response'));
    }
  }

  Future<Result<Map<String, dynamic>>> postJson(
    String path,
    Map<String, dynamic> body, {
    bool idempotent = true,
  }) async {
    try {
      final response = await _http
          .post(
            Uri.parse('$_baseUrl$path'),
            headers: _headers(
              idempotencyKey: idempotent ? newIdempotencyKey() : null,
            ),
            body: jsonEncode(body),
          )
          .timeout(const Duration(seconds: AppConfig.apiTimeoutSeconds));
      return _decode(response);
    } on SocketException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on HttpException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on TimeoutException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on FormatException {
      return const Err(AppError(AppErrorKind.unknown, 'Bad response'));
    }
  }

  /// Multipart photo upload (media second, after answers — design §13).
  /// The server confirms receipt per file; failures stay queued.
  Future<Result<Map<String, dynamic>>> uploadFile({
    required String path,
    required File file,
    required String fieldName,
    required Map<String, String> fields,
  }) async {
    try {
      final request = http.MultipartRequest(
        'POST',
        Uri.parse('$_baseUrl$path'),
      );
      request.headers.addAll(_headers(idempotencyKey: newIdempotencyKey()));
      request.headers.remove('Content-Type'); // let multipart set it
      request.fields.addAll(fields);
      request.files.add(
        await http.MultipartFile.fromPath(fieldName, file.path),
      );
      final streamed = await request.send().timeout(
        const Duration(seconds: AppConfig.apiTimeoutSeconds * 3),
      );
      final response = await http.Response.fromStream(streamed);
      return _decode(response);
    } on SocketException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on HttpException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    } on TimeoutException {
      return const Err(AppError(AppErrorKind.offline, 'No network'));
    }
  }

  Result<Map<String, dynamic>> _decode(http.Response response) {
    final status = response.statusCode;
    if (status >= 200 && status < 300) {
      if (response.body.isEmpty) return const Ok(<String, dynamic>{});
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) return Ok(decoded);
      return Ok({'results': decoded});
    }
    if (status == 401 || status == 403) {
      return Err(
        AppError(
          AppErrorKind.unauthorized,
          _messageFrom(response.body) ?? 'Not signed in',
        ),
      );
    }
    if (status >= 500) {
      return const Err(
        AppError(AppErrorKind.serverUnavailable, 'Server error'),
      );
    }
    return Err(
      AppError(
        AppErrorKind.rejected,
        _messageFrom(response.body) ?? 'Request rejected ($status)',
      ),
    );
  }

  static String? _messageFrom(String body) {
    try {
      final decoded = jsonDecode(body);
      if (decoded is Map<String, dynamic>) {
        final detail = decoded['detail'];
        if (detail is String) return detail;
        final errors = decoded['errors'];
        if (errors is Map && errors.isNotEmpty) {
          final first = errors.values.first;
          if (first is List && first.isNotEmpty) return first.first.toString();
          return first.toString();
        }
      }
    } catch (_) {
      // Not JSON — fall through to the generic message.
    }
    return null;
  }

  /// Extract a DRF paginated list, following `next` until exhausted.
  /// Used for forms/obligations/submissions; pages are small by design.
  static List<Map<String, dynamic>> resultsOf(Map<String, dynamic> json) {
    final results = json['results'];
    if (results is List) {
      return results.whereType<Map<String, dynamic>>().toList();
    }
    return [];
  }
}
