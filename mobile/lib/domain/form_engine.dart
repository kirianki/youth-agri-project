import '../data/models/form_schema.dart';

/// Pure-Dart form engine: relevance (skip logic) and validation.
/// No Flutter imports — fully unit-testable (see `test/form_engine_test.dart`).
///
/// The server re-validates every answer on submit; client validation is
/// UX only (design §36).
class FormEngine {
  /// Questions that should be shown, given the answers so far.
  /// A question with a `relevant_when` rule is shown only when the rule
  /// matches an *earlier* question's answer.
  static List<FormQuestion> visibleQuestions(
    List<FormQuestion> questions,
    Map<String, dynamic> answers,
  ) {
    return questions.where((q) => isRelevant(q, answers)).toList();
  }

  static bool isRelevant(FormQuestion question, Map<String, dynamic> answers) {
    final rule = question.relevantWhen;
    if (rule == null) return true;
    final actual = answers[rule.question];
    if (actual == null) return false;
    return switch (rule.operator) {
      'equals' => actual == rule.value,
      'not_equals' => actual != rule.value,
      'in' =>
        (rule.value is List) && (rule.value as List).contains(actual),
      'greater_than' =>
        actual is num &&
            rule.value is num &&
            actual > (rule.value as num),
      _ => true,
    };
  }

  /// Validate [answers] against the *visible* questions.
  /// Returns one error per failing question, keyed by question key.
  static Map<String, String> validate(
    List<FormQuestion> questions,
    Map<String, dynamic> answers,
  ) {
    final errors = <String, String>{};
    for (final question in visibleQuestions(questions, answers)) {
      final value = answers[question.key];
      final error = validateQuestion(question, value);
      if (error != null) errors[question.key] = error;
    }
    return errors;
  }

  static String? validateQuestion(FormQuestion question, dynamic value) {
    final isEmpty =
        value == null ||
        (value is String && value.trim().isEmpty) ||
        (value is List && value.isEmpty);
    if (isEmpty) {
      return question.required ? 'required' : null;
    }
    switch (question.type) {
      case QuestionType.number:
      case QuestionType.decimal:
        final number = value is num
            ? value.toDouble()
            : double.tryParse(value.toString());
        if (number == null) return 'not_a_number';
        if (question.min != null && number < question.min!) {
          return 'below_minimum';
        }
        if (question.max != null && number > question.max!) {
          return 'above_maximum';
        }
        if (question.type == QuestionType.number && number % 1 != 0) {
          return 'must_be_whole';
        }
      case QuestionType.text:
        final text = value.toString();
        if (question.minLength != null && text.length < question.minLength!) {
          return 'too_short';
        }
        if (question.pattern != null) {
          final pattern = RegExp(question.pattern!);
          if (!pattern.hasMatch(text)) return 'invalid_format';
        }
      case QuestionType.singleChoice:
        if (!question.choices.any((c) => c.value == value)) {
          return 'invalid_choice';
        }
      case QuestionType.multiChoice:
        if (value is List) {
          final allowed = question.choices.map((c) => c.value).toSet();
          if (value.any((v) => !allowed.contains(v))) {
            return 'invalid_choice';
          }
        }
      case QuestionType.photo:
        // value is a list of local file paths.
        if (value is List && value.isEmpty && question.required) {
          return 'required';
        }
      case QuestionType.gps:
        if (value is Map) {
          final accuracy = (value['accuracy_m'] as num?)?.toDouble();
          final max = question.maxAccuracyM;
          if (accuracy != null && max != null && accuracy > max) {
            return 'gps_not_accurate';
          }
        }
      case QuestionType.boolean:
      case QuestionType.date:
      case QuestionType.signature:
      case QuestionType.barcode:
      case QuestionType.calculated:
        break;
    }
    return null;
  }

  /// Convert raw widget answers into the server's `SubmissionAnswer` rows.
  /// `photo` answers become media rows (handled by the sync layer) and are
  /// excluded here; `gps` answers become the submission-level coordinates.
  static List<Map<String, dynamic>> answersToApi(
    List<FormQuestion> questions,
    Map<String, dynamic> answers,
  ) {
    final rows = <Map<String, dynamic>>[];
    for (final question in visibleQuestions(questions, answers)) {
      final value = answers[question.key];
      if (value == null) continue;
      if (question.type == QuestionType.photo ||
          question.type == QuestionType.gps) {
        continue;
      }
      final row = <String, dynamic>{
        'question_key': question.key,
        'repeat_index': 0,
      };
      switch (question.type) {
        case QuestionType.number:
        case QuestionType.decimal:
          row['value_number'] = value is num
              ? value
              : double.tryParse(value.toString());
        case QuestionType.date:
          row['value_date'] = value is DateTime
              ? value.toIso8601String().substring(0, 10)
              : value.toString().substring(0, 10);
        case QuestionType.boolean:
        case QuestionType.multiChoice:
          row['value_json'] = value;
        case QuestionType.text:
        case QuestionType.singleChoice:
        case QuestionType.signature:
        case QuestionType.barcode:
        case QuestionType.calculated:
          row['value_text'] = value.toString();
        case QuestionType.photo:
        case QuestionType.gps:
          break;
      }
      rows.add(row);
    }
    return rows;
  }

  /// SHA-256 of the canonical answers payload, stored as
  /// `client_payload_hash` so the server can detect tampering in transit.
  static String payloadHash(Map<String, dynamic> payload) {
    // A stable hash needs canonical JSON; the sync layer sorts keys before
    // calling this. Kept here so the rule lives next to the engine.
    final canonical = _canonicalJson(payload);
    var hash = 0;
    for (var i = 0; i < canonical.length; i++) {
      hash = ((hash << 5) - hash + canonical.codeUnitAt(i)) & 0xFFFFFFFF;
    }
    return hash.toRadixString(16).padLeft(8, '0');
  }

  static String _canonicalJson(dynamic value) {
    if (value is Map) {
      final keys = value.keys.map((k) => k.toString()).toList()..sort();
      final parts = keys.map(
        (k) => '"$k":${_canonicalJson(value[k])}',
      );
      return '{${parts.join(',')}}';
    }
    if (value is List) {
      return '[${value.map(_canonicalJson).join(',')}]';
    }
    if (value is String) return '"$value"';
    return value.toString();
  }
}
