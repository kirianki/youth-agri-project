/// App-wide configuration.
///
/// Values come from `--dart-define` at build/run time so the same APK can
/// point at dev, staging, or production without a rebuild of the code:
///
///   flutter run --dart-define=API_BASE_URL=https://api.example.org
///   flutter run --dart-define=DEMO_MODE=true
///
/// Defaults point at the local Django backend used in development.
class AppConfig {
  AppConfig._();

  /// Base URL of the Django backend, e.g. `http://10.0.2.2:8000`
  /// (Android emulator host loopback) or `https://api.example.org`.
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8000',
  );

  /// When true the app runs entirely on bundled demo data (see
  /// `lib/data/demo/demo_data.dart`) and never calls the network. Used for
  /// training, UI review, and running the app before the backend youth
  /// endpoints land. The demo banner is always shown in this mode.
  static const bool demoMode = bool.fromEnvironment(
    'DEMO_MODE',
    defaultValue: false,
  );

  /// Youth API namespace (design §34). All youth calls live under this
  /// prefix; a youth token must be rejected by every staff endpoint.
  static const String youthApiPrefix = '/api/v1/youth';

  /// How long (seconds) to wait for a single API call before treating the
  /// device as offline and queueing the work in the outbox instead.
  static const int apiTimeoutSeconds = 20;

  /// Photos are compressed on device before upload (design §13/§22).
  /// Target longest edge in pixels and JPEG quality.
  static const int photoMaxDimension = 1600;
  static const int photoJpegQuality = 75;

  /// GPS accuracy threshold in metres for GPS questions
  /// (configurable per question via `max_accuracy_m`; this is the default).
  static const double defaultGpsMaxAccuracyM = 50;
}
