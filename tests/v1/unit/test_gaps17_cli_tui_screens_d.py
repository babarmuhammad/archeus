"""T-1559: uncovered branches of archeus/cli/tui/screens.py plan_tab (1180-1232) and now_tab
(1235-1256). No source file is edited.

Seams: a fake app and recording fake doc, endpoints replaced by sentinel tuples, conversation
and execution_row as recorders. clean_title stays real.
"""

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC


class _St:
    def paint(self, text, role=None):
        return text + ('@' + role if role else '')

    def t(self, text, role=None, bold=False):
        if not text:
            return ''
        return text + ('!' if bold else '') + ('@' + role if role else '')

    def badge(self, kind, state):
        return '[%s:%s]' % (kind, state)


class FakeApp:
    def __init__(self, answers=None):
        self.st = _St()
        self.answers, self.reads = dict(answers or {}), []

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


def _task(key, state='RUNNING', **over):
    t = {'id': 'id-' + key, 'key': key, 'title': 'Task ' + key, 'state': state,
         'kind': 'code', 'depends_on': [], 'integration_state': None}
    t.update(over)
    return t


def _plan(tasks, waves=None, **over):
    p = {'id': 'pl1', 'plan_version': 2, 'state': 'READY', 'estimated_cost': None,
         'in_force': True, 'edited_by': None, 'current': True, 'current_why': None,
         'summary': None, 'serialised': [], 'tasks': tasks,
         'waves': waves if waves is not None else [[t['key']] for t in tasks]}
    p.update(over)
    return {'plan': p, 'versions': []}


MISSION = {'id': 'm1', 'title': 'Build it'}


@pytest.fixture
def seams(monkeypatch):
    calls = {'conversation': [], 'execution': []}
    for name in ('get_mission_plan', 'list_task_executions'):
        monkeypatch.setattr(endpoints, name, _ep(name))

    def conversation(app, doc, cid='primary', title='Conversation'):
        calls['conversation'].append((cid, title))
    monkeypatch.setattr(SC, 'conversation', conversation)

    def execution_row(app, doc, e):
        calls['execution'].append(e['attempt'])
    monkeypatch.setattr(SC, 'execution_row', execution_row)
    return calls


def test_plan_tab_no_mission_plan_loads_only(seams):
    app = FakeApp()
    doc = FakeDoc(app)
    SC.plan_tab(app, doc, MISSION, None)
    assert app.reads == [endpoints.get_mission_plan('m1')]
    assert doc.log == [('load', endpoints.get_mission_plan('m1'), 'the plan')]


def test_plan_tab_no_plan_line(seams):
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, {'plan': None, 'versions': []})
    assert doc.log == [('empty', 'No plan yet: the mission is still being understood or planned.')]


@pytest.mark.parametrize('over,row', [
    ({'estimated_cost': 'high'}, '  [plan:READY]  cost band: high@text-2  in force@text-2'),
    ({'in_force': False, 'edited_by': 'alice'},
     '  [plan:READY]  not in force@text-2  edited by a person@text-2'),
], ids=('cost-band', 'not-in-force-edited'))
def test_plan_tab_fact_line(seams, over, row):
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan([], **over))
    assert ('h', 'Plan v2') in doc.log
    assert rows(doc)[0] == row


def test_plan_tab_stale_context_warning(seams):
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan([], current=False, current_why='the goal changed'))
    assert rows(doc)[0] == ('  [plan:READY]  in force@text-2  '
                            'planned from context that has changed: @state.attention'
                            'the goal changed@state.attention')


@pytest.mark.parametrize('summary,row', [
    ('Two steps.', '  Summary (planner, model-written): @text-2Two steps.'),
    (None, None),
], ids=('text', 'none'))
def test_plan_tab_summary_is_str_only(seams, summary, row):
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan([], summary=summary))
    shown = [r for r in rows(doc) if 'Summary' in r]
    assert shown == ([row] if row else [])


def test_plan_tab_parallel_wave_label(seams):
    tasks = [_task('t1'), _task('t2', 'ROUTING'), _task('t3', 'ROUTING')]
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan(tasks, waves=[['t1'], ['t2', 't3']]))
    steps = [r for r in rows(doc) if r.startswith('  Step')]
    assert steps == ['  Step 1@text-2', '  Step 2 · 2 in parallel@text-2']
    assert [r for r in rows(doc) if '  t1  ' in r] == ['    [task:RUNNING]  t1  Task t1  code@text-2']


def test_plan_tab_unknown_wave_key_skipped(seams):
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan([_task('t1')], waves=[['t1', 'ghost']]))
    assert ['  Step 1 · 2 in parallel@text-2'] == [r for r in rows(doc)
                                                  if r.startswith('  Step')]
    assert [r for r in rows(doc) if 't1' in r] == ['    [task:RUNNING]  t1  Task t1  code@text-2']
    assert not any('ghost' in r for r in rows(doc))


def test_plan_tab_after_only_for_deps_outside_the_plan_is_hidden(seams):
    tasks = [_task('t1'), _task('t2', depends_on=['ext-9'])]
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan(tasks))
    t2 = [r for r in rows(doc) if '  t2  ' in r][0]
    assert 'after' not in t2


@pytest.mark.xfail(strict=True, reason="screens.py:1212-1214: the 'after' text joins every "
                   "depends_on, so t0 (not a task of this plan) is shown; only the gate "
                   "on line 1214 checks plan membership")
def test_plan_tab_after_lists_only_plan_deps(seams):
    tasks = [_task('t1'), _task('t2', depends_on=['t0', 't1'])]
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION, _plan(tasks))
    t2 = [r for r in rows(doc) if '  t2  ' in r][0]
    assert t2.endswith('  after @text-2t1@text-2')


def test_plan_tab_merge_and_serialised_hint(seams):
    tasks = [_task('t1', integration_state='MERGED'), _task('t2')]
    doc = FakeDoc(FakeApp())
    SC.plan_tab(doc.app, doc, MISSION,
                _plan(tasks, serialised=[{'after': 't1', 'task': 't2'}]))
    t1 = [r for r in rows(doc) if '  t1  ' in r][0]
    assert t1.endswith('  merge: @text-2merged@text-2')
    assert ('hint', 'Added by Core so tasks that may touch the same files run one after the '
                    'other: t1 → t2') in doc.log


def test_now_tab_live_filter_and_empty(seams):
    tasks = [_task('t1', 'RUNNING'), _task('t2', 'COMPLETED'), _task('t3', 'BLOCKED'),
             _task('t4', 'VERIFYING')]
    app = FakeApp({endpoints.get_mission_plan('m1'): _plan(tasks)})
    doc = FakeDoc(app)
    SC.now_tab(app, doc, MISSION, app.read(endpoints.get_mission_plan('m1'))['data'])
    assert seams['conversation'] == [('m1', "This mission's conversation")]
    heads = [e[1] for e in doc.log if e[0] == 'h']
    assert heads == ['t1 · Task t1', 't3 · Task t3', 't4 · Task t4']
    assert not any('Nothing is running now' in e[1] for e in doc.log if e[0] == 'hint')

    idle = FakeDoc(FakeApp())
    SC.now_tab(idle.app, idle, MISSION, None)
    assert ('empty', 'Nothing is running: there is no plan in force yet.') in idle.log

    done = [_task('t2', 'COMPLETED')]
    fallback = FakeDoc(FakeApp())
    SC.now_tab(fallback.app, fallback, MISSION, _plan(done))
    assert ('hint', 'Nothing is running now. Every task of the plan in force:') in fallback.log
    assert [e[1] for e in fallback.log if e[0] == 'h'] == ['t2 · Task t2']


def test_now_tab_executions_newest_first_and_skips_unloaded(seams):
    tasks = [_task('t1'), _task('t2'), _task('t3')]
    runs = [{'attempt': 1}, {'attempt': 2}, {'attempt': 3}]
    app = FakeApp({endpoints.list_task_executions('id-t1'): {'executions': runs},
                   endpoints.list_task_executions('id-t2'): {'executions': []}})
    doc = FakeDoc(app)
    SC.now_tab(app, doc, MISSION, _plan(tasks))
    assert seams['execution'] == [3, 2, 1]
    assert ('empty', 'No attempt yet.') in doc.log
    assert doc.log.count(('empty', 'No attempt yet.')) == 1
    assert ('load', endpoints.list_task_executions('id-t3'), 'the executions') in doc.log
