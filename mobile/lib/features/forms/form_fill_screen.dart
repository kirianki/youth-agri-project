import 'dart:async';

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:uuid/uuid.dart';

import '../../core/app_state.dart';
import '../../core/localization.dart';
import '../../data/models/form_schema.dart';
import '../../data/models/obligation.dart';
import '../../data/models/submission.dart';
import '../../domain/form_engine.dart';
import '../../domain/photo_service.dart';
import 'question_widgets.dart';

/// Fill in a form for one obligation (or a standalone report).
///
/// - Drafts save automatically on this phone and survive the app closing.
/// - Sending queues the report: answers first, photos second (design §13).
/// - If the report was queried by staff, the fix is a *new* submission
///   that supersedes the old one — the old record is never edited.
class FormFillScreen extends StatefulWidget {
  const FormFillScreen({
    required this.form,
    this.obligation,
    this.existingSubmission,
    super.key,
  });

  final FormVersion form;
  final ReportingObligation? obligation;

  /// Set when fixing a queried report: answers are prefilled and the new
  /// submission supersedes this one.
  final Submission? existingSubmission;

  @override
  State<FormFillScreen> createState() => _FormFillScreenState();
}

class _FormFillScreenState extends State<FormFillScreen> {
  final Map<String, dynamic> _answers = {};
  final Map<String, String> _errors = {};
  final _photoService = DevicePhotoService();
  DateTime _observedOn = DateTime.now();
  bool _busy = false;

  /// One stable id for this report: every autosave updates the same draft
  /// row instead of creating a new submission on each keystroke. A fresh
  /// id is used even when fixing a queried report — the new submission
  /// supersedes the old one (see [Submission.supersedesId]).
  late final String _submissionId = const Uuid().v4();

  bool get _kiswahili =>
      context.read<AppState>().locale == AppLocale.sw;

  @override
  void initState() {
    super.initState();
    final existing = widget.existingSubmission;
    if (existing != null) {
      for (final answer in existing.answers) {
        _answers[answer.questionKey] =
            answer.valueText ?? answer.valueNumber ?? answer.valueJson;
        if (answer.valueDate != null) {
          _answers[answer.questionKey] = answer.valueDate;
        }
      }
      _observedOn = existing.observedOn;
    }
  }

  List<FormQuestion> get _questions => widget.form.allQuestions;

  Submission _buildSubmission(SubmissionStatus status) {
    final appState = context.read<AppState>();
    final credential = appState.credential!;
    final gpsAnswer = _answers['gps_point'] as Map<String, dynamic>?;
    final media = <SubmissionMedia>[];
    for (final question in _questions) {
      if (question.type != QuestionType.photo) continue;
      final paths = (_answers[question.key] as List?)?.cast<String>() ?? [];
      for (final path in paths) {
        media.add(
          SubmissionMedia(
            id: const Uuid().v4(),
            questionKey: question.key,
            localPath: path,
            capturedAt: DateTime.now(),
          ),
        );
      }
    }
    return Submission(
      id: _submissionId,
      formVersionId: widget.form.id,
      observedOn: _observedOn,
      regionId: credential.regionId ?? '',
      status: status,
      obligationId: widget.obligation?.id,
      groupId: credential.isGroup ? credential.groupId : null,
      youthId: credential.isGroup ? null : credential.youthId,
      answers: FormEngine.answersToApi(_questions, _answers)
          .map((row) => SubmissionAnswer.fromJson(row))
          .toList(),
      media: media,
      gpsLat: (gpsAnswer?['lat'] as num?)?.toDouble(),
      gpsLng: (gpsAnswer?['lng'] as num?)?.toDouble(),
      gpsAccuracyM: (gpsAnswer?['accuracy_m'] as num?)?.toDouble(),
      deviceCreatedAt: DateTime.now(),
      supersedesId: widget.existingSubmission?.id,
    );
  }

  Future<void> _saveDraft() async {
    final appState = context.read<AppState>();
    await appState.saveDraft(_buildSubmission(SubmissionStatus.draft));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(appState.strings.t('draftSaved'))),
    );
  }

  Future<void> _send() async {
    final errors = FormEngine.validate(_questions, _answers);
    setState(() {
      _errors
        ..clear()
        ..addAll(errors);
    });
    if (errors.isNotEmpty) return;
    setState(() => _busy = true);
    final appState = context.read<AppState>();
    final submission = _buildSubmission(SubmissionStatus.queued);
    await appState.queueSubmission(submission);
    if (!mounted) return;
    setState(() => _busy = false);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          appState.isOnline
              ? appState.strings.t('reportSent')
              : appState.strings.t('queuedToSend'),
        ),
      ),
    );
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final appState = context.watch<AppState>();
    final strings = appState.strings;
    final visible = FormEngine.visibleQuestions(_questions, _answers);
    final title = widget.form.title.inLocale(_kiswahili);
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (widget.existingSubmission?.isQueried ?? false)
            Card(
              color: Colors.orange.shade50,
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      strings.t('queryFromStaff'),
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 4),
                    Text(widget.existingSubmission!.queryMessage),
                  ],
                ),
              ),
            ),
          Row(
            children: [
              const Icon(Icons.calendar_today_outlined, size: 18),
              const SizedBox(width: 8),
              Text('${strings.t('observedOn')}: '
                  '${_observedOn.year}-${_observedOn.month.toString().padLeft(2, '0')}-'
                  '${_observedOn.day.toString().padLeft(2, '0')}'),
              const Spacer(),
              TextButton(
                onPressed: () async {
                  final picked = await showDatePicker(
                    context: context,
                    initialDate: _observedOn,
                    firstDate: DateTime.now().subtract(
                      const Duration(days: 30),
                    ),
                    lastDate: DateTime.now(),
                  );
                  if (picked != null) setState(() => _observedOn = picked);
                },
                child: const Text('Change'),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ...widget.form.sections.expand((section) sync* {
            yield Padding(
              padding: const EdgeInsets.only(bottom: 8, top: 8),
              child: Text(
                section.title.inLocale(_kiswahili),
                style: Theme.of(context).textTheme.titleLarge,
              ),
            );
            for (final question in section.questions) {
              if (!visible.contains(question)) continue;
              yield QuestionWidget(
                question: question,
                value: _answers[question.key],
                error: _errors[question.key],
                kiswahili: _kiswahili,
                onChanged: (value) {
                  setState(() => _answers[question.key] = value);
                  // Drafts save automatically as the youth types.
                  unawaited(_saveDraftSilently());
                },
                onTakePhoto: question.type == QuestionType.photo
                    ? () async {
                        final file = await _photoService.takePhoto();
                        if (file == null) return null;
                        return _photoService.compress(file);
                      }
                    : null,
              );
            }
          }),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: _busy ? null : _saveDraft,
                  child: Text(strings.t('saveDraft')),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: ElevatedButton(
                  onPressed: _busy ? null : _send,
                  child: _busy
                      ? const SizedBox(
                          height: 24,
                          width: 24,
                          child: CircularProgressIndicator(),
                        )
                      : Text(strings.t('sendReport')),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Future<void> _saveDraftSilently() async {
    try {
      final appState = context.read<AppState>();
      await appState.saveDraft(_buildSubmission(SubmissionStatus.draft));
    } catch (_) {
      // Autosave is best-effort; explicit Save Draft reports errors.
    }
  }
}
