import 'dart:io';

/// Photo capture/compression contract (design §11.2, §22).
///
/// Photos are compressed on device before upload and originals are kept
/// until the server confirms receipt. EXIF location data is stripped
/// before upload (privacy — the GPS answer, if asked, is the location
/// record, not the photo metadata).
abstract class PhotoService {
  /// Compress [file] to the configured limits. Returns the compressed file.
  Future<File> compress(File file, {int maxDimension = 1600, int quality = 75});

  /// Remove EXIF metadata (including embedded GPS) from [file] in place.
  Future<void> stripExif(File file);
}
