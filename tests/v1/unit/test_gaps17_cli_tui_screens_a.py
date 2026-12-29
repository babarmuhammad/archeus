"""T-1556: uncovered branches of archeus/cli/tui/screens.py project_page (521-556) and
knowledge_list (563-581). No source file is edited.

Seams: a fake app whose st marks each string (text@role, [kind:state], text!), a
recording fake doc, endpoints replaced by sentinel tuples, screens.fresh made constant.
clean_title and view.clean stay real.
"""

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC

PID = 'p1'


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
    def __init__(self, answers=None, ui=None):
        self.st, self.core = _St(), _Core()
        self.answers, self.ui, self.reads = dict(answers or {}), dict(ui or {}), []

    def read(self, path):
        self.reads.append(path)
        return {'data': self.answers.get(path), 'error': None}

    def can(self, scope):
        return True

    def now_ms(self):
        return 0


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


def targets(doc):
    return [e[2] for e in doc.log if e[0] == 'add']


def _ep(name):
    return lambda *a, **k: (name, a, tuple(sorted(k.items())))


@pytest.fixture
def ep(monkeypatch):
    for name in ('get_project', 'list_inspections', 'list_knowledge', 'declare_constraint'):
        monkeypatch.setattr(endpoints, name, _ep(name))
    monkeypatch.setattr(SC, 'fresh', lambda app, path: '')
    return endpoints


REPO = {'id': 'r1', 'kind': 'git', 'path': 'app', 'architecture_state': 'ok',
        'last_revision': 'abcdef1234567890', 'findings': []}


def _project(ep, **over):
    p = {'name': 'Demo', 'root_paths': ['/src'], 'repositories': [REPO]}
    p.update(over)
    return {ep.get_project(PID): p}


def test_project_page_missing_returns_quietly(ep):
    app = FakeApp()
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert doc.title == ''
    assert doc.log == [('load', ep.get_project(PID), 'the project')]


def test_project_page_repository_revision_text(ep):
    bare = dict(REPO, id='r2', path='lib', last_revision=None)
    app = FakeApp(_project(ep, repositories=[REPO, bare]))
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert doc.title == 'Demo'
    assert rows(doc)[1:3] == ['  Private project: off.', '  [architecture:ok]  at abcdef1234@text-2']
    assert rows(doc)[3:5] == ['  Worktrees@text', '  [architecture:ok]']


def test_project_page_without_repositories_key_shows_no_repository(ep):
    app = FakeApp({ep.get_project(PID): {'name': 'Demo', 'root_paths': []}})
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert [e[1] for e in doc.log if e[0] == 'h'] == ['Privacy', 'Defaults', 'What Archeus knows', 'What Claude Code loads here',
                                                     'CLAUDE.md']     # no repository heading
    assert doc.title == 'Demo'


def test_project_page_no_findings_line(ep):
    app = FakeApp(_project(ep))
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert ('empty', 'No declared constraint has been checked here.') in doc.log


def test_project_page_caps_violations_at_ten(ep):
    finding = {'constraint': 'no-cycles', 'status': 'failed', 'reason': 'cycle',
               'violations': [['f%d' % i, 'g'] for i in range(12)]}
    app = FakeApp(_project(ep, repositories=[dict(REPO, findings=[finding])]))
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    shown = [r for r in rows(doc) if r.startswith('      ')]
    assert shown == ['      f%d → g@text-2' % i for i in range(10)]


def test_project_page_finding_reason_fallback(ep):
    findings = [{'constraint': 'c1', 'status': 'ok', 'reason': None, 'violations': []},
                {'constraint': 'c2', 'status': 'stale', 'reason': 'too old', 'violations': []}]
    app = FakeApp(_project(ep, repositories=[dict(REPO, findings=findings)]))
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert '  c1@text  ok@text-2  —' in rows(doc)
    assert '  c2@text  stale@text-2  too old' in rows(doc)


def test_project_page_inspections_optional_failure(ep):
    ins = {'inspections': [{'state': 'ok', 'revision': 'abcdef1234567'},
                           {'state': 'bad', 'revision': None, 'failure': 'boom'}]}
    answers = _project(ep)
    answers[ep.list_inspections('r1', limit=5)] = ins
    app = FakeApp(answers)
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    assert ('h', 'git · app') in doc.log
    assert '  Recent inspections@text-2' in rows(doc)
    assert '    [repository_inspection:ok]  abcdef1234' in rows(doc)
    assert '    [repository_inspection:bad]   — boom' in rows(doc)

    plain = FakeApp(_project(ep))
    plain_doc = FakeDoc(plain)
    SC.project_page(plain, plain_doc, PID)
    assert not any('Recent inspections' in r for r in rows(plain_doc))


def test_project_page_declare_constraint_action(ep):
    app = FakeApp(_project(ep, repositories=[]))
    doc = FakeDoc(app)
    SC.project_page(app, doc, PID)
    act = doc.acts['K']
    assert act['label'] == 'Declare constraint'
    assert act['fields'][0][0] == 'statement' and act['fields'][0][2] is True
    assert act['ident'] == 'constraint:p1'
    assert act['reread'] == [ep.get_project(PID)]
    act['run']('key-1', {'statement': 'no cycles'})
    assert app.core.posts == [(ep.declare_constraint(PID),
                               {'statement': 'no cycles', 'idempotency_key': 'key-1'})]


OTHER_FILTERS = ['  Project: @text-2All projects@text-2   [p] next project@text-2',
                 '  Type: all   [t] next type@text-2']


def test_knowledge_list_state_label(ep):
    app = FakeApp({ep.list_knowledge(state=None): {'knowledge': []}})
    doc = FakeDoc(app)
    SC.knowledge_list(app, doc)
    assert rows(doc) == ['  State: all   [F] next filter@text-2'] + OTHER_FILTERS
    assert ('empty', 'Nothing known yet.') in doc.log
    assert app.reads == [ep.list_knowledge(state=None)]

    filtered = FakeApp({ep.list_knowledge(state='CANDIDATE'): {'knowledge': []}},
                       ui={'knowledge_state': 'CANDIDATE'})
    fdoc = FakeDoc(filtered)
    SC.knowledge_list(filtered, fdoc)
    assert rows(fdoc) == ['  State: candidate   [F] next filter@text-2'] + OTHER_FILTERS


def test_knowledge_list_load_failure_keeps_header(ep):
    app = FakeApp()
    doc = FakeDoc(app)
    SC.knowledge_list(app, doc)
    assert rows(doc) == ['  State: all   [F] next filter@text-2'] + OTHER_FILTERS
    assert not any(e[0] == 'empty' for e in doc.log)
    assert doc.log[-1] == ('load', ep.list_knowledge(state=None), 'the knowledge')


def test_knowledge_list_inactive_rows(ep):
    items = [
        {'id': 'k1', 'title': 'Use tabs', 'state': 'CONFIRMED', 'type': 'CONVENTION',
         'source_kind': 'chat'},
        {'id': 'k2', 'title': 'Old rule', 'state': 'SUPERSEDED', 'type': 'PREFERENCE',
         'source_kind': None},
        {'id': 'k3', 'title': 'Gone', 'state': 'RETRACTED', 'type': 'FACT', 'source_kind': 'repo'},
        {'id': 'k4', 'title': 'Stale', 'state': 'EXPIRED', 'type': 'FACT', 'source_kind': ''},
    ]
    app = FakeApp({ep.list_knowledge(state=None): {'knowledge': items}})
    doc = FakeDoc(app)
    SC.knowledge_list(app, doc)
    assert rows(doc)[3:] == [
        '  [knowledge_item:CONFIRMED]  Use tabs@text  convention@text-2  chat@text-2',
        '  [knowledge_item:SUPERSEDED]  Old rule@text-2  preference@text-2  ',
        '  [knowledge_item:RETRACTED]  Gone@text-2  fact@text-2  repo@text-2',
        '  [knowledge_item:EXPIRED]  Stale@text-2  fact@text-2  ',
    ]
    assert targets(doc)[3:] == [('open', 'knowledge_item', k['id'], None) for k in items]
    assert not any(e == ('empty', 'Nothing known yet.') for e in doc.log)
