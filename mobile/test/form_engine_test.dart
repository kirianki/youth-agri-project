import 'package:flutter_test/flutter_test.dart';
import 'package:youth_agri_app/data/models/form_schema.dart';
import 'package:youth_agri_app/domain/form_engine.dart';

FormQuestion q(
  String key,
  String type, {
  bool required = false,
  Map<String, dynamic>? relevantWhen,
  List<Map<String, dynamic>> choices = const [],
  double? min,
  double? max,
}) {
  return FormQuestion.fromJson({
    'key': key,
    'type': type,
    'required': required,
    'label': {'en': key, 'sw': key},
    if (relevantWhen != null) 'relevant_when': relevantWhen,
    if (choices.isNotEmpty) 'choices': choices,
    if (min != null) 'min': min,
    if (max != null) 'max': max,
  });
}

void main() {
  group('relevance (skip logic)', () {
    test('question without a rule is always visible', () {
      final questions = [q('a', 'text')];
      expect(FormEngine.visibleQuestions(questions, {}).length, 1);
    });

    test('relevant_when equals hides the question until the trigger matches', () {
      final questions = [
        q('pest_seen', 'boolean', required: true),
        q('pest_detail', 'text',
            required: true,
            relevantWhen: {
              'question': 'pest_seen',
              'operator': 'equals',
              'value': true,
            }),
      ];
      expect(
        FormEngine.visibleQuestions(questions, {'pest_seen': false}).length,
        1,
      );
      expect(
        FormEngine.visibleQuestions(questions, {'pest_seen': true}).length,
        2,
      );
    });

    test('relevant_when in matches list membership', () {
      final questions = [
        q('stage', 'single_choice'),
        q('harvest_note', 'text',
            relevantWhen: {
              'question': 'stage',
              'operator': 'in',
              'value': ['fruiting', 'ready'],
            }),
      ];
      expect(
        FormEngine.visibleQuestions(questions, {'stage': 'germination'}).length,
        1,
      );
      expect(
        FormEngine.visibleQuestions(questions, {'stage': 'ready'}).length,
        2,
      );
    });

    test('hidden required questions are not validated', () {
      final questions = [
        q('pest_seen', 'boolean'),
        q('pest_detail', 'text',
            required: true,
            relevantWhen: {
              'question': 'pest_seen',
              'operator': 'equals',
              'value': true,
            }),
      ];
      final errors = FormEngine.validate(questions, {'pest_seen': false});
      expect(errors, isEmpty);
    });
  });

  group('validation', () {
    test('required text missing is an error', () {
      final errors = FormEngine.validate([q('name', 'text', required: true)], {});
      expect(errors['name'], 'required');
    });

    test('number below min and above max are errors', () {
      final questions = [q('height', 'number', min: 0, max: 400)];
      expect(
        FormEngine.validate(questions, {'height': -1})['height'],
        'below_minimum',
      );
      expect(
        FormEngine.validate(questions, {'height': 401})['height'],
        'above_maximum',
      );
      expect(FormEngine.validate(questions, {'height': 120}), isEmpty);
    });

    test('whole-number questions reject decimals', () {
      final questions = [q('count', 'number')];
      expect(
        FormEngine.validate(questions, {'count': 1.5})['count'],
        'must_be_whole',
      );
    });

    test('single choice rejects values outside the choice list', () {
      final questions = [
        q('stage', 'single_choice', choices: [
          {'value': 'a', 'label': {'en': 'A'}},
        ]),
      ];
      expect(
        FormEngine.validate(questions, {'stage': 'zzz'})['stage'],
        'invalid_choice',
      );
      expect(
        FormEngine.validate(questions, {'stage': 'a'}),
        isEmpty,
      );
    });
  });

  group('answersToApi', () {
    test('encodes answers by type and skips photo/gps', () {
      final questions = [
        q('stage', 'single_choice'),
        q('height', 'number'),
        q('seen_on', 'date'),
        q('photo_main', 'photo'),
        q('gps_point', 'gps'),
      ];
      final rows = FormEngine.answersToApi(questions, {
        'stage': 'flowering',
        'height': 120,
        'seen_on': DateTime(2027, 3, 4),
        'photo_main': ['/tmp/a.jpg'],
        'gps_point': {'lat': -0.3, 'lng': 36.1, 'accuracy_m': 12},
      });
      expect(rows.length, 3);
      expect(rows[0]['value_text'], 'flowering');
      expect(rows[1]['value_number'], 120);
      expect(rows[2]['value_date'], '2027-03-04');
    });
  });
}
