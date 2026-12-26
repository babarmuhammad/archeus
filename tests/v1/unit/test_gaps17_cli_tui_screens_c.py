"""T-1558: uncovered branches of archeus/cli/tui/screens.py mission_insp (1102-1129) and
outcome (1132-1177). No source file is edited.

Seams: a fake app and recording fake doc, endpoints replaced by sentinel tuples, _header,
reread_mission, P.status_line and P.offers as recorders, and every inspector tab replaced
by a recorder so only the dispatch is under test (the outcome tab runs real code in the
outcome tests).
"""

import json

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC
from archeus.cli.tui._tables import INSPECTOR_TABS


class _St:
    def paint(self, text, role=None):
        return text + ('@' + role if role else '')

    def t(self, text, role=None, bold=False):
        if not text:
            return ''
        return text + ('!' if bold else '') + ('@' + role if role else '')

    def badge(self, kind, state):
        return '[%s:%s]' % (kind, state)


class _Core:
    def __init__(self):
        self.posts = []

    def post(self, path, body):
        self.posts.append((path, body))
        return {}


class FakeApp:
    def __init__(self, answers=None):
        self.st, self.core = _St(), _Core()
        self.answers, self.ui, self.reads = dict(answers or {}), {}, []

    def read(self, path):
        self.reads.append(path)
        return {'data': self.answers.get(path), 'error': None}


class FakeDoc:
    def __init__(self, app):
        self.app, self.title, self.log, self.acts = app, '', [], {}

    def h(self, title):
        self.log.append(('h', title))

    def add(self, text='', target=None, acts=None):
        self.log.append(('add', text, target))

    def hint(self, text, indent=2):
        self.log.append(('hint', text))

    def empty(self, text):
        self.log.append(('empty', text))

    def para(self, text, indent=2, role=None):
        self.log.append(('para', text))

    def kv(self, rows, indent=2):
        self.log.append(('kv', rows, indent))

    def act(self, key, label, scope, run, **kw):
        self.acts[key] = dict(label=label, run=run, **kw)

    def fresh(self, path):
        self.log.append(('fresh', path))

    def load(self, path, what):
        self.log.append(('load', path, what))
        return self.app.read(path)['data']


def rows(doc):
    return [e[1] for e in doc.log if e[0] == 'add']


def _ep(name):
    return lambda *a, **k: (name, a, tuple(sorted(k.items())))


CONFIRM_STOP = ('Stop every execution of this mission now. Their processes are killed; the '
                'mission waits for you, blocked, and resuming it dispatches the work again.')
TABS = ('outcome', 'plan', 'now', 'evidence', 'why', 'timeline', 'trace')


def _mission(**over):
    m = {'id': 'm1', 'title': 'Build it', 'state': 'EXECUTING', 'version': 2,
         'project_id': None, 'objective': 'Ship the thing', 'success_criteria': [],
         'requirements': [], 'origin': 'user', 'autonomy_profile': 'careful',
         'max_replans': 1, 'integration_branch': 'main', 'resource_preferences': {},
         'pending_approval_id': None}
    m.update(over)
    return m


@pytest.fixture
def seams(monkeypatch):
    calls = {'tab': [], 'header': [], 'reread': [], 'status': [], 'offers': [],
             'allowed': {}}
    for name in ('get_mission', 'get_mission_plan', 'pause_mission', 'resume_mission',
                 'stop_mission', 'set_mission_resources'):
        monkeypatch.setattr(endpoints, name, _ep(name))

    def header(app, doc, title, machine, state, path, extra=''):
        calls['header'].append((title, machine, state, path, extra))
    monkeypatch.setattr(SC, '_header', header)

    def reread(mid):
        calls['reread'].append(mid)
        return ['REREAD']
    monkeypatch.setattr(SC, 'reread_mission', reread)

    def status(m):
        calls['status'].append(m)
        return 'LINE'
    monkeypatch.setattr(SC.P, 'status_line', status)

    def offers(kind, state, *triggers):
        calls['offers'].append((kind, state, triggers))
        return any(state in calls['allowed'].get(t, ()) for t in triggers)
    monkeypatch.setattr(SC.P, 'offers', offers)

    for tab, fn in (('plan', 'plan_tab'), ('now', 'now_tab'),
                    ('evidence', 'evidence'), ('why', 'why'), ('timeline', 'timeline'),
                    ('trace', 'trace')):
        monkeypatch.setattr(SC, fn, (lambda label: lambda app, doc, m, mp:
                                     calls['tab'].append((label, m['id'], mp)))(tab))
    monkeypatch.setattr(SC, 'relations', lambda app, doc, kind, id_:
                        calls['tab'].append(('relations', kind, id_)))
    return calls


def _insp(app, tab='now', mid='m1'):
    doc = FakeDoc(app)
    SC.mission_insp(app, doc, 'mission', mid, tab)
    return doc


def test_mission_insp_stop_gate(seams):
    for state, offered in (('EXECUTING', True), ('PAUSED', True), ('BLOCKED', False),
                           ('COMPLETED', False), ('APPROVAL_REQUIRED', False)):
        app = FakeApp({endpoints.get_mission('m1'): _mission(state=state),
                       endpoints.get_mission_plan('m1'): None})
        doc = _insp(app)
        assert ('S' in doc.acts) is offered, state
        if offered:
            stop = doc.acts['S']
            assert stop['confirm'] == (CONFIRM_STOP if state == 'EXECUTING' else CONFIRM_STOP.replace(
                'mission waits for you, blocked', 'mission stays paused'))
            assert stop['reread'] == ['REREAD'] and stop['ident'] == 'stop:m1'
            stop['run']('k-stop', {})
            assert app.core.posts[-1] == (endpoints.stop_mission('m1'),
                                          {'idempotency_key': 'k-stop'})


@pytest.mark.parametrize('state,allowed,want', [
    ('EXECUTING', {'pause': {'EXECUTING'}}, {'P', 'S'}),
    ('PAUSED', {'resume': {'PAUSED'}}, {'R', 'S'}),
    ('BLOCKED', {'unblock': {'BLOCKED'}}, {'R'}),
    ('COMPLETED', {}, set()),
], ids=('executing', 'paused', 'blocked', 'completed'))
def test_mission_insp_pause_resume_gates(seams, state, allowed, want):
    seams['allowed'].update(allowed)
    app = FakeApp({endpoints.get_mission('m1'): _mission(state=state),
                   endpoints.get_mission_plan('m1'): None})
    doc = _insp(app)
    assert set(doc.acts) == want
    assert ('mission', state, ('pause',)) in seams['offers']
    assert ('mission', state, ('resume', 'unblock')) in seams['offers']
    if 'P' in want:
        doc.acts['P']['run']('k1', {})
        assert app.core.posts[-1] == (endpoints.pause_mission('m1'),
                                      {'expected_version': 2, 'idempotency_key': 'k1'})
    if 'R' in want:
        doc.acts['R']['run']('k2', {})
        assert app.core.posts[-1] == (endpoints.resume_mission('m1'),
                                      {'expected_version': 2, 'idempotency_key': 'k2'})


def test_mission_insp_missing_mission_still_reads_plan(seams):
    plan = {'plan': None, 'versions': []}
    app = FakeApp({endpoints.get_mission_plan('m1'): plan})
    doc = _insp(app)
    assert app.reads == [endpoints.get_mission('m1'), endpoints.get_mission_plan('m1')]
    assert seams['header'] == [] and seams['tab'] == [] and doc.acts == {}


@pytest.mark.parametrize('pending,plan,want_pending,want_tasks', [
    ('ap1', {'plan': {'tasks': [{'key': 't1'}]}}, {'kind': 'plan'}, [{'key': 't1'}]),
    (None, None, None, None),
], ids=('pending-plan', 'nothing-pending'))
def test_mission_insp_status_line_inputs(seams, pending, plan, want_pending, want_tasks):
    app = FakeApp({endpoints.get_mission('m1'): _mission(pending_approval_id=pending),
                   endpoints.get_mission_plan('m1'): plan})
    _insp(app)
    status = seams['status'][0]
    assert status['pending_approval'] == want_pending
    assert status['tasks'] == want_tasks
    assert seams['header'][0][4] == 'LINE@text-2'


def test_mission_insp_project_link_optional(seams):
    linked = FakeApp({endpoints.get_mission('m1'): _mission(project_id='p1'),
                      endpoints.get_mission_plan('m1'): None})
    doc = _insp(linked)
    assert ('add', '  project@text', ('go', {'view': 'world', 'project': 'p1'})) in doc.log

    bare = FakeApp({endpoints.get_mission('m1'): _mission(),
                    endpoints.get_mission_plan('m1'): None})
    assert not any('project@text' in r for r in rows(_insp(bare)))


def test_mission_insp_tab_dispatch_matches_tables(seams, monkeypatch):
    monkeypatch.setattr(SC, 'outcome', lambda app, doc, m, mp:
                        seams['tab'].append(('outcome', m['id'], mp)))
    plan = {'plan': {'tasks': []}, 'versions': []}
    app = FakeApp({endpoints.get_mission('m1'): _mission(), endpoints.get_mission_plan('m1'): plan})
    for tab in INSPECTOR_TABS['mission']:
        seams['tab'].clear()
        _insp(app, tab=tab)
        if tab == 'relations':
            assert seams['tab'] == [('relations', 'mission', 'm1')]
        else:
            assert seams['tab'] == [(tab, 'm1', plan)]


def test_outcome_criteria_inferred_badge(seams):
    m = _mission(success_criteria=[
        {'text': 'Tests pass', 'check': 'pytest', 'origin': 'inferred'},
        {'text': 'Docs ship', 'check': 'manual', 'origin': 'user'}])
    doc = FakeDoc(FakeApp())
    SC.outcome(doc.app, doc, m, None)
    assert rows(doc)[0] == '  Tests pass  pytest@text-2  inferred@state.thinking'
    assert rows(doc)[1] == '  Docs ship  manual@text-2'

    empty = FakeDoc(FakeApp())
    SC.outcome(empty.app, empty, _mission(), None)
    assert ('empty', 'No success criteria recorded yet.') in empty.log


def test_outcome_requirements_section_optional(seams):
    bare = FakeDoc(FakeApp())
    SC.outcome(bare.app, bare, _mission(requirements=[]), None)
    assert ('h', 'Requirements') not in bare.log

    m = _mission(requirements=[{'text': 'Fast', 'origin': 'inferred'},
                               {'text': 'Safe', 'origin': 'user'}])
    doc = FakeDoc(FakeApp())
    SC.outcome(doc.app, doc, m, None)
    assert ('h', 'Requirements') in doc.log
    assert rows(doc)[-2:] == ['  Fast  inferred@state.thinking', '  Safe']


def test_outcome_scope_and_control_fallbacks(seams):
    m = _mission(resource_preferences={}, autonomy_profile=None, origin=None)
    m.pop('max_replans')
    doc = FakeDoc(FakeApp())
    SC.outcome(doc.app, doc, m, None)
    kv = [e[1] for e in doc.log if e[0] == 'kv'][0]
    shown = dict(kv)
    assert shown['Resource preferences'] == 'none'
    assert shown['Autonomy profile'] == 'the user default'
    assert shown['Origin'] == '—'
    assert shown['Replans allowed'] == '—'

    prefs = FakeDoc(FakeApp())
    SC.outcome(prefs.app, prefs, _mission(resource_preferences={'a': 1}), None)
    shown = dict([e[1] for e in prefs.log if e[0] == 'kv'][0])
    assert shown['Resource preferences'] == json.dumps({'a': 1})


def test_outcome_set_routing_preferences_action(seams):
    app = FakeApp()
    doc = FakeDoc(app)
    SC.outcome(app, doc, _mission(), None)
    act = doc.acts['F']
    assert [f[0] for f in act['fields']] == ['preferred_harnesses', 'forbidden_harnesses',
                                             'preferred_accounts', 'forbidden_accounts',
                                             'max_cost_band', 'max_parallel',
                                             'session_policy']
    assert act['ident'] == 'prefs:m1'
    assert act['reread'] == [endpoints.get_mission('m1')]

    act['run']('k2', {'preferred_harnesses': ' codex, ,claude ', 'forbidden_harnesses': None,
                      'preferred_accounts': '', 'forbidden_accounts': ' a1 ',
                      'max_cost_band': '   '})
    assert app.core.posts[-1] == (endpoints.set_mission_resources('m1'), {
        'idempotency_key': 'k2', 'preferred_harnesses': ['codex', 'claude'],
        'forbidden_harnesses': [], 'preferred_accounts': [], 'forbidden_accounts': ['a1'],
        'max_cost_band': None, 'max_parallel': None, 'session_policy': None})

    act['run']('k3', {'max_cost_band': 'high', 'max_parallel': ' 5 '})
    assert app.core.posts[-1][1]['max_cost_band'] == 'high'
    assert app.core.posts[-1][1]['max_parallel'] == 5
