"""
The one list of question types, for filters ("tests containing ...") and checks.

Stored type keys stay exactly as the renderers and scorers expect them
(Reading "mcq_choose_2", Listening "mcq_multiple", ...). STORED maps each
module's stored key to one filter key, so the same kind of question has one
name across modules. Nothing in a saved test is renamed.

A new stored type must be added here before a test that uses it is imported:
scripts/audit_test_data.py reports any type it does not find.
"""

# filter key -> name shown to students
QUESTION_TYPES = {
    # Reading and Listening
    'tfng':                      'True / False / Not Given',
    'ynng':                      'Yes / No / Not Given',
    'mcq_single':                'Multiple choice (one answer)',
    'mcq_multiple':              'Multiple choice (more than one answer)',
    'matching_headings':         'Matching headings',
    'matching_information':      'Matching information',
    'matching_features':         'Matching features',
    'matching_sentence_endings': 'Matching sentence endings',
    'matching':                  'Matching',
    'sentence_completion':       'Sentence completion',
    'note_completion':           'Note completion',
    'form_completion':           'Form completion',
    'summary_completion':        'Summary completion',
    'table_completion':          'Table completion',
    'flow_chart_completion':     'Flow-chart completion',
    'diagram_labelling':         'Diagram labelling',
    'map_labelling':             'Map / plan labelling',
    'short_answer':              'Short answer',
    # Writing Task 1
    'line_graph':                'Line graph',
    'bar_chart':                 'Bar chart',
    'pie_chart':                 'Pie chart',
    'table':                     'Table',
    'map':                       'Map',
    'process':                   'Process diagram',
    'chart':                     'Chart',
    'mixed':                     'Mixed charts',
    # Writing Task 1, General Training (a letter)
    'formal':                    'Formal letter',
    'semi_formal':               'Semi-formal letter',
    'informal':                  'Informal letter',
    # Writing Task 2
    'opinion':                   'Opinion (agree or disagree)',
    'discussion':                'Discussion (both views)',
    'advantages_disadvantages':  'Advantages and disadvantages',
    'positive_negative':         'Positive or negative development',
    'problem_solution':          'Problem and solution',
    'two_part':                  'Two-part question',
}

CHART_TYPES = ('line_graph', 'bar_chart', 'pie_chart', 'table', 'map', 'process', 'chart', 'mixed')
LETTER_TYPES = ('formal', 'semi_formal', 'informal')

# module -> {stored type key: filter key}
STORED = {
    'reading': {
        'tfng': 'tfng',
        'ynng': 'ynng',
        'mcq_single': 'mcq_single',
        'mcq_choose_2': 'mcq_multiple',
        'mcq_choose_3': 'mcq_multiple',
        'matching_headings': 'matching_headings',
        'matching_information': 'matching_information',
        'matching_features': 'matching_features',
        'matching_sentence_endings': 'matching_sentence_endings',
        'sentence_completion': 'sentence_completion',
        'note_completion': 'note_completion',
        'summary_completion': 'summary_completion',
        'table_completion': 'table_completion',
        'flow_chart_completion': 'flow_chart_completion',
        'diagram_labeling': 'diagram_labelling',
        'short_answer': 'short_answer',
    },
    'listening': {
        'form_completion': 'form_completion',
        'note_completion': 'note_completion',
        'sentence_completion': 'sentence_completion',
        'mcq_single': 'mcq_single',
        'mcq_multiple': 'mcq_multiple',
        'matching_information': 'matching',   # Listening: match each item to a letter
        'drag_drop_matching': 'matching',
        'map_labelling': 'map_labelling',
    },
    # Task 1: Academic stores chart_type, General Training stores letter_type
    'writing_task1': {k: k for k in CHART_TYPES + LETTER_TYPES},
    'writing_task2': {k: k for k in ('opinion', 'discussion', 'advantages_disadvantages', 'positive_negative',
                                      'problem_solution', 'two_part')},
}


def stored_types(module, test_json):
    """The stored type keys a test uses, as (stored key, STORED module) pairs, in order."""
    out = []
    data = test_json or {}
    if module in ('reading', 'listening'):
        for part in data.get('parts') or []:
            for group in part.get('question_groups') or []:
                out.append((group.get('type'), module))
    elif module == 'writing':
        for task in data.get('tasks') or []:
            if task.get('task') == 1:
                out.append((task.get('chart_type') or task.get('letter_type'), 'writing_task1'))
            elif task.get('task') == 2:
                out.append((task.get('essay_type'), 'writing_task2'))
    return out


def unknown_types(module, test_json):
    """Stored type keys that have no entry in STORED (shown by the audit)."""
    return sorted({str(t) for t, m in stored_types(module, test_json) if t not in STORED[m]})


def question_types(module, test_json):
    """The filter keys of every question type in a test, sorted. Speaking has none."""
    return sorted({STORED[m][t] for t, m in stored_types(module, test_json) if t in STORED[m]})
