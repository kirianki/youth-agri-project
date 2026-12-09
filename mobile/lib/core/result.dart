/// Minimal Result type so API/sync code returns typed success or failure
/// instead of throwing across the UI layer.
sealed class Result<T> {
  const Result();
}

final class Ok<T> extends Result<T> {
  const Ok(this.value);
  final T value;
}

final class Err<T> extends Result<T> {
  const Err(this.error);
  final AppError error;
}

/// Errors the app can explain to a youth in plain language.
enum AppErrorKind {
  /// No network — work is queued, nothing is lost.
  offline,

  /// The server could not be reached (timeout, 5xx).
  serverUnavailable,

  /// Wrong username/PIN, revoked credential, or locked account.
  unauthorized,

  /// The request was rejected by the server (validation, stale form…).
  rejected,

  /// Something unexpected; the message is safe to show.
  unknown,
}

class AppError {
  const AppError(this.kind, [this.message = '']);
  final AppErrorKind kind;
  final String message;

  @override
  String toString() => 'AppError($kind): $message';
}
