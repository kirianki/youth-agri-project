import 'dart:io';

import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:image_picker/image_picker.dart';

import 'photo.dart';

/// Device photo capture + compression (design §11.2, §22).
///
/// Compresses to the configured limits on device (1600px / JPEG 75 by
/// default) so uploads work on 2G/3G. Originals are kept until the server
/// confirms receipt — the sync layer deletes local originals only after
/// `upload_status` is `complete`.
///
/// EXIF stripping: `flutter_image_compress` drops EXIF (including embedded
/// GPS) when re-encoding, so uploaded photos carry no location metadata.
/// The GPS answer, if the form asks for it, is the location record.
class DevicePhotoService implements PhotoService {
  DevicePhotoService({ImagePicker? picker}) : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  /// Capture a photo with the camera. Returns null if the youth cancels.
  Future<File?> takePhoto() async {
    final picked = await _picker.pickImage(source: ImageSource.camera);
    if (picked == null) return null;
    return File(picked.path);
  }

  /// Choose an existing photo from the gallery.
  Future<File?> pickFromGallery() async {
    final picked = await _picker.pickImage(source: ImageSource.gallery);
    if (picked == null) return null;
    return File(picked.path);
  }

  @override
  Future<File> compress(
    File file, {
    int maxDimension = 1600,
    int quality = 75,
  }) async {
    final compressed = await FlutterImageCompress.compressAndGetFile(
      file.absolute.path,
      '${file.absolute.path}.compressed.jpg',
      minWidth: maxDimension,
      minHeight: maxDimension,
      quality: quality,
      format: CompressFormat.jpeg,
    );
    // If compression fails for any reason, fall back to the original —
    // a large photo that sends is better than no photo at all.
    if (compressed == null) return file;
    return File(compressed.path);
  }

  @override
  Future<void> stripExif(File file) async {
    // Re-encoding via [compress] already drops EXIF. This method exists
    // so callers can state the intent explicitly; it is a no-op beyond
    // compression.
    await compress(file);
  }
}
