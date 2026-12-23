"""T-1557: uncovered branches of archeus/cli/tui/screens.py resources_section (873-932).
No source file is edited.

Seams: a fake app and recording fake doc as in the other T-155x files, endpoints replaced by
sentinel tuples, screens.time fixed at 1000 s, P.usage_text / consumers_text /
consumption_text recorders, screens.resources and screens.fresh replaced by markers.
"""

from types import SimpleNamespace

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


class _Core:
    def post(self, path, body):
        return {}


class FakeApp:
    def __init__(self, answers=None):
        self.st, self.core = _St(), _Core()
        self.answers, self.ui = dict(answers or {}), {}

    def can(self, scope):
        return True

    def read(self, path):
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


def kvs(doc):
    return [dict(e[1]) for e in doc.log if e[0] == 'kv']


def _ep(name):
    return lambda *a, **k: (name, a, tuple(sorted(k.items())))


def _recorder(calls, name, out):
    def rec(*a):
        calls.setdefault(name, []).append(a)
        return out
    return rec


@pytest.fixture
def seams(monkeypatch):
    calls = {}
    for name in ('list_harnesses', 'list_accounts', 'list_opt_ins', 'list_route_decisions'):
        monkeypatch.setattr(endpoints, name, _ep(name))
    monkeypatch.setattr(SC, 'time', SimpleNamespace(time=lambda: 1000.0))
    monkeypatch.setattr(SC, 'fresh', lambda app, path: '')
    monkeypatch.setattr(SC, 'resources', lambda app, r: '<res %s>' % r['id'])
    for name, out in (('usage_text', 'USAGE'), ('consumers_text', 'RUN'),
                      ('consumption_text', 'TODAY')):
        monkeypatch.setattr(SC.P, name, _recorder(calls, name, out))
    return calls


def _harness(**over):
    h = {'id': 'codex', 'installed': True, 'execution': True, 'calls': True,
         'enforcement': 'strict', 'models': [], 'breaker': None}
    h.update(over)
    return h


def _account(**over):
    a = {'id': 'a1', 'label': 'Main', 'harness_id': 'codex', 'auth_kind': 'key',
         'health': 'ok', 'usage': None, 'consumers': [], 'ledger': {},
         'resource_policy': {'priority': 2, 'allocation_pct': 60, 'reserve_pct': 20,
                             'brain_reserve_pct': 10, 'fallback': 'codex-b'}}
    a.update(over)
    return a


def _render(app):
    doc = FakeDoc(app)
    SC.resources_section(app, doc)
    return doc


def test_resources_section_harness_load_failure(seams):
    app = FakeApp()
    doc = _render(app)
    assert [e for e in doc.log if e[0] == 'h'][0] == ('h', 'Harnesses')
    assert rows(doc) == []
    assert ('load', endpoints.list_harnesses(), 'the harnesses') in doc.log


@pytest.mark.parametrize('breaker,text', [
    ({'state': 'open', 'until': '10:00', 'error': 'quota'},
     '    cannot start @text-2next try at 10:00 · quota'),
    ({'state': 'half-open', 'until': None, 'error': None},
     '    cannot start @text-2one task may try now · no reason recorded'),
    (None, None),
], ids=('open', 'half-open-no-reason', 'no-breaker'))
def test_resources_section_breaker_text(seams, breaker, text):
    app = FakeApp({endpoints.list_harnesses(): {'harnesses': [_harness(breaker=breaker)]},
                   endpoints.list_accounts(): {'accounts': []}})
    doc = _render(app)
    if text is None:
        assert not any('cannot start' in r for r in rows(doc))
    else:
        assert text in rows(doc)


def test_resources_section_model_names(seams):
    named = _harness(models=[{'id': 'gpt'}, {'model': 'o1'}, {'id': ''}, {'model': None}])
    app = FakeApp({endpoints.list_harnesses(): {'harnesses': [named]}})
    assert '    models @text-2gpt, o1' in rows(_render(app))

    bare = FakeApp({endpoints.list_harnesses(): {'harnesses': [_harness(models=[])]}})
    assert '    models @text-2—' in rows(_render(bare))


def test_resources_section_harness_flags(seams):
    h = _harness(installed=False, execution=True, calls=False, enforcement=None)
    app = FakeApp({endpoints.list_harnesses(): {'harnesses': [h]}})
    assert ('  codex!  installed no · runs executions yes · own calls no · '
            'enforcement @text-2—') in rows(_render(app))


def test_resources_section_no_accounts(seams):
    app = FakeApp({endpoints.list_accounts(): {'accounts': []}})
    doc = _render(app)
    assert ('empty', 'No account registered.') in doc.log
    assert kvs(doc) == []


def test_resources_section_usage_clock(seams):
    used = _account(usage={'tokens': 5}, consumers=['x'], ledger={'day': 1})
    app = FakeApp({endpoints.list_accounts(): {'accounts': [used]}})
    doc = _render(app)
    assert seams['usage_text'] == [({'tokens': 5}, 1000000.0)]
    assert seams['consumers_text'] == [(['x'],)]
    assert seams['consumption_text'] == [({'day': 1},)]
    assert kvs(doc)[0]['Latest usage'] == 'USAGE'

    idle = FakeApp({endpoints.list_accounts(): {'accounts': [_account()]}})
    idle_doc = _render(idle)
    assert kvs(idle_doc)[0]['Latest usage'] == 'not observed'
    assert len(seams['usage_text']) == 1


def test_resources_section_policy_line(seams):
    app = FakeApp({endpoints.list_accounts(): {'accounts': [_account()]}})
    kv = kvs(_render(app))[0]
    assert kv['Priority'] == '2'
    assert kv['Allocation ceiling'] == '60% (reserve 20%, own-call reserve 10%)'
    assert kv['Fallback to it'] == 'codex-b'


def _loadable(items):
    return FakeApp({
        endpoints.list_accounts(): {'accounts': [_account()]},
        endpoints.list_projects(): {'projects': []},
        endpoints.list_loadable(owner=_account()['id']): {
            'items': items, 'notes': [], 'unreadable': []}})


def test_resources_section_nothing_to_switch(seams):
    doc = FakeDoc(_loadable([]))
    doc.acts = []                                   # as the real Doc: a list
    SC.resources_section(doc.app, doc)
    assert ('empty', 'Nothing to switch here.') in doc.log


@pytest.mark.parametrize('on,state,key', [(True, 'on', 'F'), (False, 'off', 'S')])
def test_resources_section_item_state_and_switch(seams, on, state, key):
    x = {'kind': 'mcp', 'name': 'lint', 'from': '.mcp.json', 'on': on, 'opted_in': on,
         'fixed': None, 'note': None, 'brings': '', 'skills': [], 'confirm': None, 'digest': None}
    doc, offered = FakeDoc(_loadable([x])), []
    doc.acts = []
    doc.add = lambda text='', target=None, acts=None: (
        doc.log.append(('add', text, target)), offered.extend(acts or ()))
    SC.resources_section(doc.app, doc)
    assert ('  mcp!  lint · %s · .mcp.json@text-2' % state) in rows(doc)
    assert [a['key'] for a in offered] == [key]


def test_resources_section_route_tail(seams):
    decisions = [{'id': 'd%02d' % i, 'purpose': 'chat' if i != 24 else None,
                  'result': 'ok' if i != 23 else None} for i in range(25)]
    app = FakeApp({endpoints.list_route_decisions(): {'route_decisions': decisions}})
    doc = _render(app)
    routed = [e for e in doc.log if e[0] == 'add' and '<res ' in e[1]]
    assert [e[1].split('<res ')[1][:-1] for e in routed] == ['d%02d' % i for i in range(24, 4, -1)]
    assert routed[0][1] == '  task · ok  <res d24>'
    assert routed[1][1] == '  chat · —  <res d23>'
    assert [e[2] for e in routed][0] == ('open', 'route_decision', 'd24', None)


def test_resources_section_route_tail_empty(seams):
    app = FakeApp({endpoints.list_route_decisions(): {'route_decisions': []}})
    doc = _render(app)
    assert ('empty', 'Nothing was routed yet.') in doc.log


def test_resources_hint_separates_a_recorded_opt_in_from_admission(seams):
    # ADR-0053 section 7 A2 and harnesses/sources.py: an isolated execution admits no MCP
    # server and no unmaterialised account or plugin source, whatever the opt-in says
    app = FakeApp({endpoints.list_opt_ins(): {'opt_ins': []}})
    text = ' '.join(e[1] for e in _render(app).log if e[0] == 'hint')
    assert 'An opt-in is a recorded owner decision' in text
    assert 'what an execution loads is decided when it runs' in text
    assert ('An isolated execution never admits an MCP server, and loads an account or plugin '
            'source only once it is materialised, whatever the opt-in says.') in text


def test_resources_hint_orders_the_set_with_tail_and_refuses_sources_today(seams):
    # fyq1537 rows 7-9: "Set with" sits in the first hint; the isolated case names that an
    # opt-in admits no MCP server and that an account or plugin source is refused today
    text = ' '.join(e[1] for e in _render(FakeApp({endpoints.list_opt_ins(): {'opt_ins': []}})).log
                    if e[0] == 'hint')
    assert text.index('Set with "archeus executions opt-in|opt-out"') < text.index(
        'An isolated execution never admits an MCP server')
    assert 'opt-in or not' in text
    assert 'is refused for it' in text
