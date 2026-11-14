"""T-1561: the uncovered branches of `archeus/cli/tui/screens.py` lines 1646-1724
inclusive (`row_insp`, `plan_detail`, `verification_detail`, `route_detail`,
`run_detail`) at tip caa4071b, re-located at a872d1f7. No source file is edited.

Ten candidates, the row guard and the verification evidence rows first, then the
route candidates and the run chain:

1. 1649-1650 row_insp: a None load returns before any title or row. Closest:
   test_gaps_cli_tui_screens.py (knowledge_insp only). Proposed:
   test_row_insp_missing_row_returns.
2. 1651-1654 row_insp: title falls back to kind with underscores as spaces; the machine
   badge only when state is a str and the kind is in ROW_MACHINE. Proposed:
   test_row_insp_title_and_machine_badge.
3. 1655-1658 row_insp: tab 'relations' returns relations(); other tabs dispatch by kind,
   and a kind outside the dict goes to fields. Proposed:
   test_row_insp_dispatch_and_fallback.
4. 1666-1668 plan_detail: a kv row per fact and one row per task. Proposed:
   test_plan_detail_rows.
5. 1674-1676 verification_detail: the execution link only when execution_id is set.
   Proposed: test_verification_detail_execution_link.
6. 1677-1682 verification_detail: evidence by check name; '(evidence kept)' only when
   available, otherwise '(no evidence file)'; detail appended only when set. Proposed:
   test_verification_detail_evidence_marks.
7. 1689-1698 route_detail: candidate json dump falls back from resource to candidate to
   the whole row; eliminated_at_step, then eliminated_at, then 'kept'; reason None gives
   '—'. Proposed: test_route_detail_candidate_fallbacks.
8. 1693 route_detail: explanation None gives an empty paragraph, not an error. Proposed:
   test_route_detail_empty_explanation.
9. 1705-1716 run_detail: event None gives 'The event is no longer kept.'; cause_chain None
   counts 0; run reason None gives '—'. Proposed:
   test_run_detail_event_and_chain_fallbacks.
10. 1718-1722 run_detail: mission None gives 'No mission.'; a mission without a title shows
    its id and targets open_('mission', id). Proposed: test_run_detail_mission_fallbacks.

Fakes: a tagged app.st (paint and badge tag their text, t is plain), a recording doc,
ROW_PATH, ROW_TITLE and ROW_MACHINE as small dicts, relations, resources, fresh and
fields replaced by recorders or constants. The detail functions under test are real.
No terminal, no subprocess, no network, no config dir.
"""

import pytest

from archeus.cli.tui import screens as SC


class St:
    def paint(self, text, role=None):
        return '<%s>%s</%s>' % (role, text, role)

    def t(self, s, role=None, bold=False):
        return s

    def badge(self, machine, state):
        return '[%s:%s]' % (machine, state)


class App:
    st = St()


class Doc:
    def __init__(self, answers=None):
        self.answers = answers or {}
        self.rows, self.targets = [], []
        self.title = ''

    def load(self, path, what):
        return self.answers.get(path)

    def add(self, text='', target=None, acts=None):
        self.rows.append(text)
        self.targets.append(target)

    def h(self, title):
        self.rows.append('## ' + title)

    def hint(self, text, indent=2):
        self.rows.append('hint: ' + text)

    def empty(self, text):
        self.rows.append('empty: ' + text)

    def para(self, text, indent=2, role=None):
        self.rows.append('para: ' + text)

    def kv(self, rows, indent=2):
        self.rows.extend('kv: %s = %s' % (k, v) for k, v in rows)


@pytest.fixture
def seams(monkeypatch):
    monkeypatch.setattr(SC, 'ROW_PATH', {
        'plan': lambda i: 'plan:' + i, 'verification': lambda i: 'verif:' + i,
        'route_decision': lambda i: 'route:' + i, 'automation_run': lambda i: 'run:' + i,
        'widget_thing': lambda i: 'widget:' + i})
    monkeypatch.setattr(SC, 'ROW_TITLE', {'plan': 'Plan version'})
    monkeypatch.setattr(SC, 'ROW_MACHINE', {'plan': 'plan', 'automation_run': 'automation_run'})
    monkeypatch.setattr(SC, 'fresh', lambda app, path: '')
    monkeypatch.setattr(SC, 'resources', lambda app, r: 'RES')
    monkeypatch.setattr(SC, 'relations', lambda app, doc, kind, id_: doc.rows.append('RELATIONS'))


def run_row(answers, kind, id_, tab):
    doc = Doc(answers)
    SC.row_insp(App(), doc, kind, id_, tab)
    return doc


def test_row_insp_missing_row_returns(seams):
    doc = run_row({}, 'plan', 'p1', 'x')
    assert doc.rows == [] and doc.title == ''


def test_row_insp_title_and_machine_badge(seams):
    doc = run_row({'plan:p1': {'state': 'DRAFT'}}, 'plan', 'p1', 'relations')
    assert doc.title == 'Plan version'
    assert doc.rows[0] == '  [plan:DRAFT]  p1'

    doc = run_row({'widget:w1': {'state': 'OPEN'}}, 'widget_thing', 'w1', 'relations')
    assert doc.title == 'widget thing'
    assert doc.rows[0] == '  w1'

    doc = run_row({'plan:p1': {'state': None}}, 'plan', 'p1', 'relations')
    assert doc.rows[0] == '  p1'

    doc = run_row({'run:r1': {'state': 'DONE'}}, 'automation_run', 'r1', 'relations')
    assert doc.rows[0] == '  [automation_run:DONE]  r1'


def test_row_insp_dispatch_and_fallback(seams):
    doc = run_row({'plan:p1': {'state': 'DRAFT'}}, 'plan', 'p1', 'relations')
    assert doc.rows == ['  [plan:DRAFT]  p1', 'RELATIONS']

    doc = run_row({'widget:w1': {'state': 'OPEN', 'n': 2, 'tags': ['a']}},
                  'widget_thing', 'w1', 'details')
    assert doc.rows[1:] == ['kv: state = OPEN', 'kv: n = 2', 'kv: tags = ["a"]']


def test_plan_detail_rows(seams):
    p = {'plan_version': 3, 'in_force': True, 'estimated_cost': 'band-2', 'digest': 'abc',
         'tasks': [{'state': 'READY', 'key': 'T-1', 'title': 'Do it'}]}
    doc = run_row({'plan:p1': dict(p, state='DRAFT')}, 'plan', 'p1', 'details')
    assert doc.rows[1:] == ['kv: Version = v3', 'kv: In force = True',
                            'kv: Cost band = band-2', 'kv: Digest = abc',
                            '  [task:READY]  T-1  Do it']


def test_plan_detail_fallback_dashes(seams):
    p = {'plan_version': 1, 'in_force': False, 'estimated_cost': None, 'digest': '',
         'tasks': []}
    doc = run_row({'plan:p1': dict(p, state='DRAFT')}, 'plan', 'p1', 'details')
    assert doc.rows[1:] == ['kv: Version = v1', 'kv: In force = False',
                            'kv: Cost band = —', 'kv: Digest = —']


def verification(**over):
    return dict({'verifier': 'V', 'revision': None, 'checks': [], 'execution_id': None},
                **over)


def test_verification_detail_execution_link(seams):
    doc = run_row({'verif:v1': verification(state='PASS')}, 'verification', 'v1', 'details')
    assert doc.rows[1:] == ['kv: Verifier = V', 'kv: Revision checked = —']

    doc = run_row({'verif:v1': verification(state='PASS', execution_id='x9')},
                  'verification', 'v1', 'details')
    assert doc.rows[3] == '  <text-2>Of execution </text-2>x9'
    assert ('open', 'execution', 'x9', None) in doc.targets


def test_verification_detail_evidence_marks(seams):
    v = verification(state='PASS', checks=[
        {'name': 'tests', 'result': 'PASS', 'detail': '12 ok'},
        {'name': 'lint', 'result': 'FAIL'},
        {'name': 'types', 'result': 'PASS', 'detail': None}],
        evidence=[{'check': 'tests', 'available': True},
                  {'check': 'lint', 'available': False}])
    doc = run_row({'verif:v1': v}, 'verification', 'v1', 'details')
    assert doc.rows[3:] == [
        '  tests: PASS — 12 ok  <text-2>(evidence kept)</text-2>',
        '  lint: FAIL  <text-2>(no evidence file)</text-2>',
        '  types: PASS  <text-2>(no evidence file)</text-2>',
    ]


def route(**over):
    return dict({'result': 'r', 'fallback_from': None, 'decided_by': 'P10',
                 'explanation': 'because', 'candidates': []}, **over)


def test_route_detail_candidate_fallbacks(seams):
    d = route(candidates=[
        {'resource': {'id': 'r1'}, 'eliminated_at_step': 2, 'eliminated_at': 'x',
         'reason': None},
        {'candidate': 'cand-b', 'eliminated_at': 'cap', 'reason': 'over budget'},
        {'name': 'z'}])
    doc = run_row({'route:d1': d}, 'route_decision', 'd1', 'details')
    i = doc.rows.index('## Candidates')
    assert doc.rows[i + 1:] == [
        '  {"id": "r1"}  2  —',
        '  "cand-b"  cap  over budget',
        '  {"name": "z"}  kept  —',
    ]


def test_route_detail_empty_explanation(seams):
    doc = run_row({'route:d1': route(explanation=None)}, 'route_decision', 'd1', 'details')
    assert 'para: ' in doc.rows
    assert doc.rows[doc.rows.index('para: ') + 1] == '## Candidates'


def run_detail_data(**over):
    base = {'event': {'type': 't', 'seq': 7, 'cause_chain': None},
            'run': {'state': 'DONE', 'depth': 1, 'reason': None},
            'why': None, 'mission': None}
    return dict(base, **over)


def test_run_detail_event_and_chain_fallbacks(seams):
    doc = run_row({'run:r1': run_detail_data()}, 'automation_run', 'r1', 'details')
    i = doc.rows.index('## Triggering event')
    assert doc.rows[i:] == [
        '## Triggering event', 'kv: Type = t', 'kv: Event = 7',
        'kv: Caused by = 0 earlier event(s)', '## The run', '  [automation_run:DONE]',
        'kv: Depth = 1', 'kv: Reason = —', 'kv: Why = null',
        '## What it caused', 'empty: No mission.']


def test_run_detail_event_gone(seams):
    doc = run_row({'run:r1': run_detail_data(event=None)}, 'automation_run', 'r1', 'details')
    assert doc.rows[1:3] == ['## Triggering event', 'empty: The event is no longer kept.']


@pytest.mark.parametrize('mission,text,target', [
    ({'id': 'm9'}, '  m9', ('open', 'mission', 'm9', None)),
    ({'id': 'm9', 'title': 'Ship'}, '  Ship', ('open', 'mission', 'm9', None)),
])
def test_run_detail_mission_fallbacks(seams, mission, text, target):
    doc = run_row({'run:r1': run_detail_data(mission=mission)}, 'automation_run', 'r1',
                  'details')
    assert doc.rows[-1] == text
    assert doc.targets[-1] == target
