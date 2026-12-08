import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models/admin_user.dart';
import '../models/audit_event.dart';
import '../models/dashboard_stats.dart';
import '../models/hotspot_session.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

class LoginResult {
  final String token;
  final AdminUser user;

  LoginResult({required this.token, required this.user});
}

class LogsResult {
  final List<AuditEvent> events;
  final List<HotspotSession> sessions;

  LogsResult({required this.events, required this.sessions});
}

class ApiClient {
  final String baseUrl;
  final String? token;
  final http.Client _client;

  ApiClient({required this.baseUrl, this.token, http.Client? client})
      : _client = client ?? http.Client();

  Uri _uri(String path) => Uri.parse('${_normalizedBase(baseUrl)}/api$path');

  static String _normalizedBase(String base) {
    return base.endsWith('/') ? base.substring(0, base.length - 1) : base;
  }

  Map<String, String> _headers({bool json = false}) {
    final headers = <String, String>{};
    if (json) headers['Content-Type'] = 'application/json';
    if (token != null) headers['Authorization'] = 'Bearer $token';
    return headers;
  }

  Future<dynamic> _handle(http.Response resp) async {
    if (resp.statusCode >= 200 && resp.statusCode < 300) {
      if (resp.body.isEmpty) return null;
      return jsonDecode(resp.body);
    }
    String message = 'Request failed (${resp.statusCode})';
    try {
      final body = jsonDecode(resp.body);
      if (body is Map && body['error'] != null) {
        message = body['error'].toString();
      }
    } catch (_) {
      // response wasn't JSON — keep the generic message
    }
    throw ApiException(message, statusCode: resp.statusCode);
  }

  Future<T> _get<T>(String path, T Function(dynamic) parse) async {
    final resp =
        await _client.get(_uri(path), headers: _headers()).timeout(const Duration(seconds: 10));
    return parse(await _handle(resp));
  }

  Future<LoginResult> login(String username, String password) async {
    final resp = await _client
        .post(
          _uri('/login'),
          headers: _headers(json: true),
          body: jsonEncode({'username': username, 'password': password}),
        )
        .timeout(const Duration(seconds: 10));
    final data = await _handle(resp) as Map<String, dynamic>;
    return LoginResult(
      token: data['token'] as String,
      user: AdminUser.fromJson(data['user'] as Map<String, dynamic>),
    );
  }

  Future<DashboardStats> fetchStats() =>
      _get('/stats', (data) => DashboardStats.fromJson(data as Map<String, dynamic>));

  Future<List<HotspotSession>> fetchActiveSessions() => _get(
        '/sessions',
        (data) => (data as List)
            .map((e) => HotspotSession.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Future<void> revokeSession(int sessionId) async {
    final resp = await _client
        .post(_uri('/sessions/$sessionId/revoke'), headers: _headers())
        .timeout(const Duration(seconds: 10));
    await _handle(resp);
  }

  Future<List<AdminUser>> fetchUsers() => _get(
        '/users',
        (data) =>
            (data as List).map((e) => AdminUser.fromJson(e as Map<String, dynamic>)).toList(),
      );

  Future<AdminUser> createUser({
    required String username,
    required String password,
    bool isAdmin = false,
  }) async {
    final resp = await _client
        .post(
          _uri('/users'),
          headers: _headers(json: true),
          body: jsonEncode({
            'username': username,
            'password': password,
            'isAdmin': isAdmin,
          }),
        )
        .timeout(const Duration(seconds: 10));
    return AdminUser.fromJson(await _handle(resp) as Map<String, dynamic>);
  }

  Future<AdminUser> toggleUser(int userId) async {
    final resp = await _client
        .post(_uri('/users/$userId/toggle'), headers: _headers())
        .timeout(const Duration(seconds: 10));
    return AdminUser.fromJson(await _handle(resp) as Map<String, dynamic>);
  }

  Future<void> deleteUser(int userId) async {
    final resp = await _client
        .delete(_uri('/users/$userId'), headers: _headers())
        .timeout(const Duration(seconds: 10));
    await _handle(resp);
  }

  Future<LogsResult> fetchLogs() => _get('/logs', (data) {
        final map = data as Map<String, dynamic>;
        return LogsResult(
          events: (map['events'] as List)
              .map((e) => AuditEvent.fromJson(e as Map<String, dynamic>))
              .toList(),
          sessions: (map['sessions'] as List)
              .map((e) => HotspotSession.fromJson(e as Map<String, dynamic>))
              .toList(),
        );
      });
}
