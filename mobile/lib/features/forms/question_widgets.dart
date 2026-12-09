import 'dart:io';

import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';

import '../../data/models/form_schema.dart';

/// Renders one [FormQuestion] into a form field.
///
/// Supported types: text, number, decimal, boolean, single/multi choice,
/// date, photo, GPS, signature (typed full name), barcode (typed/scanned
/// code), calculated (read-only — the server computes it, the app only
/// displays the value when present).
///
/// All widgets use large touch targets and show the Kiswahili label when
/// the app language is Kiswahili.
class QuestionWidget extends StatelessWidget {
  const QuestionWidget({
    required this.question,
    required this.value,
    required this.onChanged,
    required this.error,
    required this.kiswahili,
    this.onTakePhoto,
    super.key,
  });

  final FormQuestion question;
  final dynamic value;
  final ValueChanged<dynamic> onChanged;
  final String? error;
  final bool kiswahili;
  final Future<File?> Function()? onTakePhoto;

  @override
  Widget build(BuildContext context) {
    final label = question.label.inLocale(kiswahili);
    final help = question.helpText?.inLocale(kiswahili);
    return Padding(
      padding: const EdgeInsets.only(bottom: 20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  question.required ? '$label *' : label,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
            ],
          ),
          if (help != null && help.isNotEmpty) ...[
            const SizedBox(height: 4),
            Text(help, style: Theme.of(context).textTheme.bodySmall),
          ],
          const SizedBox(height: 8),
          _field(context),
          if (error != null) ...[
            const SizedBox(height: 4),
            Text(
              error!,
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ],
        ],
      ),
    );
  }

  Widget _field(BuildContext context) {
    switch (question.type) {
      case QuestionType.text:
      case QuestionType.barcode:
      case QuestionType.signature:
        return TextFormField(
          initialValue: value as String?,
          decoration: InputDecoration(
            hintText: question.type == QuestionType.barcode
                ? 'Scan or type the code'
                : null,
          ),
          maxLines: question.type == QuestionType.text ? 3 : 1,
          onChanged: onChanged,
        );
      case QuestionType.number:
      case QuestionType.decimal:
        return TextFormField(
          initialValue: value?.toString(),
          keyboardType: TextInputType.numberWithOptions(
            decimal: question.type == QuestionType.decimal,
          ),
          decoration: const InputDecoration(),
          onChanged: (text) {
            final parsed = question.type == QuestionType.decimal
                ? double.tryParse(text)
                : int.tryParse(text);
            onChanged(parsed);
          },
        );
      case QuestionType.boolean:
        return SegmentedButton<bool>(
          segments: const [
            ButtonSegment(value: true, label: Text('Yes')),
            ButtonSegment(value: false, label: Text('No')),
          ],
          selected: value is bool ? {value} : {},
          onSelectionChanged: (selection) => onChanged(selection.first),
        );
      case QuestionType.singleChoice:
        return Column(
          children: question.choices.map((choice) {
            return RadioListTile<String>(
              title: Text(choice.label.inLocale(kiswahili)),
              value: choice.value,
              groupValue: value as String?,
              onChanged: (selected) => onChanged(selected),
            );
          }).toList(),
        );
      case QuestionType.multiChoice:
        final selected = (value as List?)?.cast<String>() ?? <String>[];
        return Column(
          children: question.choices.map((choice) {
            final isChecked = selected.contains(choice.value);
            return CheckboxListTile(
              title: Text(choice.label.inLocale(kiswahili)),
              value: isChecked,
              onChanged: (checked) {
                final next = List<String>.from(selected);
                if (checked == true) {
                  next.add(choice.value);
                } else {
                  next.remove(choice.value);
                }
                onChanged(next);
              },
            );
          }).toList(),
        );
      case QuestionType.date:
        final date = value is DateTime ? value : null;
        return OutlinedButton.icon(
          onPressed: () async {
            final picked = await showDatePicker(
              context: context,
              initialDate: date ?? DateTime.now(),
              firstDate: DateTime(2026, 1, 1),
              lastDate: DateTime.now().add(const Duration(days: 1)),
            );
            if (picked != null) onChanged(picked);
          },
          icon: const Icon(Icons.calendar_today_outlined),
          label: Text(
            date == null
                ? 'Choose a date'
                : '${date.year}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}',
          ),
        );
      case QuestionType.photo:
        final photos = (value as List?)?.cast<String>() ?? <String>[];
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (photos.isNotEmpty)
              SizedBox(
                height: 120,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: photos.length,
                  separatorBuilder: (_, _) => const SizedBox(width: 8),
                  itemBuilder: (_, index) => ClipRRect(
                    borderRadius: BorderRadius.circular(8),
                    child: Image.file(
                      File(photos[index]),
                      width: 120,
                      height: 120,
                      fit: BoxFit.cover,
                    ),
                  ),
                ),
              ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: onTakePhoto == null
                  ? null
                  : () async {
                      final file = await onTakePhoto!();
                      if (file == null) return;
                      onChanged([...photos, file.path]);
                    },
              icon: const Icon(Icons.camera_alt_outlined),
              label: const Text('Take a photo'),
            ),
          ],
        );
      case QuestionType.gps:
        final location = value as Map<String, dynamic>?;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (location != null)
              Text(
                'Lat ${location['lat']}, Lng ${location['lng']} '
                '(±${location['accuracy_m']} m)',
              ),
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: () async {
                final position = await _capturePosition(context);
                if (position == null) return;
                onChanged({
                  'lat': position.latitude,
                  'lng': position.longitude,
                  'accuracy_m': position.accuracy,
                });
              },
              icon: const Icon(Icons.location_on_outlined),
              label: const Text('Get my location'),
            ),
          ],
        );
      case QuestionType.calculated:
        return Text(
          value?.toString() ?? '—',
          style: Theme.of(context).textTheme.bodyLarge,
        );
    }
  }

  Future<Position?> _capturePosition(BuildContext context) async {
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Location permission is needed for this question.'),
          ),
        );
      }
      return null;
    }
    return Geolocator.getCurrentPosition();
  }
}
