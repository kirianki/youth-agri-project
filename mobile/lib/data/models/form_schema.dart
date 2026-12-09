/// Form builder schema (backend: `forms.FormDefinition` /
/// `forms.FormVersion.schema`, design §36).
///
/// The server is the source of truth: the app downloads published form
/// versions and renders them with this model. Question `key`s are stable
/// across versions — renaming a key is a new question. The server
/// re-validates every answer on submit; client validation is UX only.
enum QuestionType {
  text,
  number,
  decimal,
  boolean,
  singleChoice,
  multiChoice,
  date,
  photo,
  gps,
  signature,
  barcode,
  calculated,
}

QuestionType questionTypeFromString(String value) {
  return switch (value) {
    'text' => QuestionType.text,
    'number' => QuestionType.number,
    'decimal' => QuestionType.decimal,
    'boolean' => QuestionType.boolean,
    'single_choice' => QuestionType.singleChoice,
    'multi_choice' => QuestionType.multiChoice,
    'date' => QuestionType.date,
    'photo' => QuestionType.photo,
    'gps' => QuestionType.gps,
    'signature' => QuestionType.signature,
    'barcode' => QuestionType.barcode,
    'calculated' => QuestionType.calculated,
    _ => QuestionType.text,
  };
}

class LocalizedText {
  const LocalizedText({required this.en, this.sw});
  factory LocalizedText.fromJson(dynamic json) {
    if (json is String) return LocalizedText(en: json);
    final map = json as Map<String, dynamic>? ?? {};
    return LocalizedText(
      en: (map['en'] as String?) ?? '',
      sw: map['sw'] as String?,
    );
  }

  final String en;
  final String? sw;

  String inLocale(bool kiswahili) =>
      (kiswahili && (sw?.isNotEmpty ?? false)) ? sw! : en;

  Map<String, dynamic> toJson() => {'en': en, if (sw != null) 'sw': sw};
}

class ChoiceOption {
  const ChoiceOption({required this.value, required this.label});
  factory ChoiceOption.fromJson(Map<String, dynamic> json) => ChoiceOption(
    value: json['value'] as String? ?? '',
    label: LocalizedText.fromJson(json['label']),
  );

  final String value;
  final LocalizedText label;

  Map<String, dynamic> toJson() => {
    'value': value,
    'label': label.toJson(),
  };
}

/// `relevant_when`: show this question only when an earlier question
/// matches. Operators: equals | not_equals | in | greater_than.
/// One earlier question only — no arbitrary logic (design §36).
class RelevanceRule {
  const RelevanceRule({
    required this.question,
    required this.operator,
    required this.value,
  });
  factory RelevanceRule.fromJson(Map<String, dynamic> json) => RelevanceRule(
    question: json['question'] as String? ?? '',
    operator: json['operator'] as String? ?? 'equals',
    value: json['equals'] ?? json['value'],
  );

  final String question;
  final String operator;
  final dynamic value;

  Map<String, dynamic> toJson() => {
    'question': question,
    'operator': operator,
    'value': value,
  };
}

class FormQuestion {
  const FormQuestion({
    required this.key,
    required this.type,
    required this.label,
    this.required = false,
    this.choices = const [],
    this.helpText,
    this.min,
    this.max,
    this.pattern,
    this.minLength,
    this.relevantWhen,
    this.maxAccuracyM,
    this.repeatQuestions = const [],
    this.isRepeatGroup = false,
  });

  factory FormQuestion.fromJson(Map<String, dynamic> json) {
    final type = questionTypeFromString(json['type'] as String? ?? 'text');
    return FormQuestion(
      key: json['key'] as String? ?? '',
      type: type,
      label: LocalizedText.fromJson(json['label']),
      required: json['required'] as bool? ?? false,
      choices: ((json['choices'] as List?) ?? [])
          .map((c) => ChoiceOption.fromJson(c as Map<String, dynamic>))
          .toList(),
      helpText: json['help_text'] == null
          ? null
          : LocalizedText.fromJson(json['help_text']),
      min: (json['min'] as num?)?.toDouble(),
      max: (json['max'] as num?)?.toDouble(),
      pattern: json['pattern'] as String?,
      minLength: json['min_length'] as int?,
      relevantWhen: json['relevant_when'] == null
          ? null
          : RelevanceRule.fromJson(json['relevant_when'] as Map<String, dynamic>),
      maxAccuracyM: (json['max_accuracy_m'] as num?)?.toDouble(),
      isRepeatGroup: json['type'] == 'repeat',
      repeatQuestions: ((json['questions'] as List?) ?? [])
          .map((q) => FormQuestion.fromJson(q as Map<String, dynamic>))
          .toList(),
    );
  }

  final String key;
  final QuestionType type;
  final LocalizedText label;
  final bool required;
  final List<ChoiceOption> choices;
  final LocalizedText? helpText;
  final double? min;
  final double? max;
  final String? pattern;
  final int? minLength;
  final RelevanceRule? relevantWhen;

  /// GPS accuracy threshold in metres for `gps` questions.
  final double? maxAccuracyM;

  /// Repeat group (design §36): `{"type": "repeat", "questions": [...]}`,
  /// answers stored with `repeat_index`.
  final List<FormQuestion> repeatQuestions;
  final bool isRepeatGroup;

  Map<String, dynamic> toJson() => {
    'key': key,
    'type': type.name,
    'label': label.toJson(),
    'required': required,
    if (choices.isNotEmpty)
      'choices': choices.map((c) => c.toJson()).toList(),
    if (relevantWhen != null) 'relevant_when': relevantWhen!.toJson(),
    if (maxAccuracyM != null) 'max_accuracy_m': maxAccuracyM,
  };
}

class FormSection {
  const FormSection({
    required this.key,
    required this.title,
    required this.questions,
  });
  factory FormSection.fromJson(Map<String, dynamic> json) => FormSection(
    key: json['key'] as String? ?? '',
    title: LocalizedText.fromJson(json['title']),
    questions: ((json['questions'] as List?) ?? [])
        .map((q) => FormQuestion.fromJson(q as Map<String, dynamic>))
        .toList(),
  );

  final String key;
  final LocalizedText title;
  final List<FormQuestion> questions;

  Map<String, dynamic> toJson() => {
    'key': key,
    'title': title.toJson(),
    'questions': questions.map((q) => q.toJson()).toList(),
  };
}

class FormVersion {
  const FormVersion({
    required this.id,
    required this.definitionId,
    required this.definitionSlug,
    required this.title,
    required this.versionNo,
    required this.sections,
    this.purpose,
  });

  factory FormVersion.fromJson(Map<String, dynamic> json) {
    final schema = json['schema'] as Map<String, dynamic>? ?? {};
    return FormVersion(
      id: json['id'] as String? ?? '',
      definitionId: json['definition'] as String? ?? '',
      definitionSlug: json['definition_slug'] as String? ?? '',
      title: LocalizedText.fromJson(schema['title'] ?? json['title']),
      versionNo: json['version_no'] as int? ?? 1,
      purpose: json['purpose'] as String?,
      sections: ((schema['sections'] as List?) ?? [])
          .map((s) => FormSection.fromJson(s as Map<String, dynamic>))
          .toList(),
    );
  }

  final String id;
  final String definitionId;
  final String definitionSlug;
  final LocalizedText title;
  final int versionNo;
  final List<FormSection> sections;
  final String? purpose;

  /// All questions across sections, in render order.
  List<FormQuestion> get allQuestions =>
      sections.expand((s) => s.questions).toList();

  Map<String, dynamic> toJson() => {
    'id': id,
    'definition': definitionId,
    'definition_slug': definitionSlug,
    'title': title.toJson(),
    'version_no': versionNo,
    'purpose': purpose,
    'schema': {
      'title': title.toJson(),
      'sections': sections.map((s) => s.toJson()).toList(),
    },
  };
}
