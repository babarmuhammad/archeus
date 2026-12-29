"""T-1653: the attention cycle and the Tab route stepping of archeus/cli/tui/app.py
(next_attention, next_part) that no existing test reaches. Reads are stubbed per call;
the route, ui and cursor are real. The project-route Tab case is left out on purpose:
no contract in the code or the help text says Tab must act on a project page."""

from archeus.cli.tui import app as A, client as C
from archeus.cli.tui._tables import CONTROL_SECTIONS, INSPECTOR_TABS
from archeus.cli.tui.view import Style


class FakeCore:
    def get(self, path):
        if path == '/v1/sync':
            return {'client': {'scopes': ['observe', 'control']}}, 1
        return None, None


def app_on():
    a = A.App(FakeCore(), Style(False, 'dark', False), size=lambda: (100, 30), stream=False,
              clock=lambda: 0.0)
    a.signal('stream_open')
    return a


def items(*ids):
    return {'data': {'items': [{'ref': {'id': i}} for i in ids]}, 'error': None}


def test_next_attention_refusal_is_said_not_gone(monkeypatch):
    app = app_on()
    went = []
    monkeypatch.setattr(app, 'go', went.append)
    monkeypatch.setattr(app, 'read', lambda path: {
        'data': None, 'error': C.CoreError(503, 'busy')})
    monkeypatch.setattr(A.S, 'explain', lambda refusal: 'explained ' + refusal['code'])
    before = dict(app.route)
    app.next_attention()
    assert went == [] and app.route == before
    assert app.status[0] == 'explained busy' and app.status[2] is True


def test_next_attention_empty_queue(monkeypatch):
    app = app_on()
    went = []
    monkeypatch.setattr(app, 'go', went.append)
    monkeypatch.setattr(app, 'read', lambda path: items())
    before = dict(app.route)
    app.next_attention()
    assert app.status[0] == 'Nothing waits on you.'
    assert went == [] and app.route == before and 'attention_seen' not in app.ui


def test_next_attention_cycles_and_drops_vanished_ids(monkeypatch):
    app = app_on()
    went = []
    monkeypatch.setattr(app, 'go', went.append)
    monkeypatch.setattr(app, 'read', lambda path: items('a', 'b', 'c'))
    says = []
    for _ in range(4):
        app.next_attention()
        says.append(app.status[0])
    assert says == ['Attention item 1 of 3.', 'Attention item 2 of 3.',
                    'Attention item 3 of 3.', 'Attention item 1 of 3.']
    assert went == [{'view': 'attention'}] * 4
    assert app.ui['attention_seen'] == {'a'} and app.ui['focus_ref'] == 'a'

    app.ui['attention_seen'] = {'gone', 'a'}
    monkeypatch.setattr(app, 'read', lambda path: items('a', 'b'))
    app.next_attention()
    assert app.ui['attention_seen'] == {'a', 'b'} and app.ui['focus_ref'] == 'b'
    assert app.status[0] == 'Attention item 2 of 2.'


def test_next_part_cycles_each_view():
    app = app_on()

    sections = [s['id'] for s in CONTROL_SECTIONS]
    app.route = {'view': 'control'}
    seen = []
    for _ in sections:
        app.next_part()
        seen.append(app.route['section'])
    assert seen == sections[1:] + sections[:1]

    app.route = {'view': 'world'}
    app.cursor = 5
    app.next_part()
    assert app.ui['world'] == 'knowledge' and app.cursor == 0
    assert app.route == {'view': 'world'}
    app.next_part()
    assert app.ui['world'] == 'projects'

    kind = 'mission'
    tabs = INSPECTOR_TABS[kind]
    app.route = {'view': 'object', 'kind': kind, 'id': 'm1', 'tab': None}
    app.cursor = 4
    walked = []
    for _ in tabs:
        app.next_part()
        walked.append(app.route['tab'])
    assert walked == tabs[1:] + tabs[:1] and app.cursor == 0

    app.route = {'view': 'object', 'kind': kind, 'id': 'm1', 'tab': 'bogus'}
    app.next_part()
    assert app.route['tab'] == tabs[1]

    app.route = {'view': 'now'}
    app.cursor = 3
    app.next_part()
    assert app.route == {'view': 'now'} and app.cursor == 3
