import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:youth_agri_app/core/result.dart';
import 'package:youth_agri_app/data/api/api_client.dart';

void main() {
  group('ApiClient', () {
    test('200 with a paginated body returns the decoded map', () async {
      final client = ApiClient(
        httpClient: MockClient((request) async {
          return http.Response(
            jsonEncode({
              'count': 1,
              'results': [
                {'id': 'x'},
              ],
            }),
            200,
          );
        }),
        baseUrl: 'http://test.invalid',
      );
      final result = await client.getJson('/api/v1/youth/submissions/');
      expect(result, isA<Ok<Map<String, dynamic>>>());
      final json = (result as Ok<Map<String, dynamic>>).value;
      expect(ApiClient.resultsOf(json).length, 1);
    });

    test('401 maps to unauthorized', () async {
      final client = ApiClient(
        httpClient: MockClient((request) async {
          return http.Response(jsonEncode({'detail': 'Bad token'}), 401);
        }),
        baseUrl: 'http://test.invalid',
      );
      final result = await client.getJson('/api/v1/youth/submissions/');
      expect(result, isA<Err<Map<String, dynamic>>>());
      expect(
        (result as Err<Map<String, dynamic>>).error.kind,
        AppErrorKind.unauthorized,
      );
    });

    test('500 maps to serverUnavailable', () async {
      final client = ApiClient(
        httpClient: MockClient((request) async {
          return http.Response('boom', 500);
        }),
        baseUrl: 'http://test.invalid',
      );
      final result = await client.getJson('/api/v1/youth/submissions/');
      expect(
        (result as Err<Map<String, dynamic>>).error.kind,
        AppErrorKind.serverUnavailable,
      );
    });

    test('a dropped connection maps to offline (queue, do not lose)', () async {
      final client = ApiClient(
        httpClient: MockClient((request) async {
          throw const SocketException('no route');
        }),
        baseUrl: 'http://test.invalid',
      );
      final result = await client.getJson('/api/v1/youth/submissions/');
      expect(
        (result as Err<Map<String, dynamic>>).error.kind,
        AppErrorKind.offline,
      );
    });

    test('POST sends an Idempotency-Key header', () async {
      String? capturedKey;
      final client = ApiClient(
        httpClient: MockClient((request) async {
          capturedKey = request.headers['Idempotency-Key'];
          return http.Response(jsonEncode({'id': 'new-id'}), 201);
        }),
        baseUrl: 'http://test.invalid',
      );
      final result = await client.postJson(
        '/api/v1/youth/submissions/',
        {'id': 'new-id'},
      );
      expect(result, isA<Ok<Map<String, dynamic>>>());
      expect(capturedKey, isNotNull);
      expect(capturedKey, isNotEmpty);
    });

    test('newIdempotencyKey returns unique values', () {
      final client = ApiClient(baseUrl: 'http://test.invalid');
      expect(
        client.newIdempotencyKey() == client.newIdempotencyKey(),
        isFalse,
      );
    });
  });
}
