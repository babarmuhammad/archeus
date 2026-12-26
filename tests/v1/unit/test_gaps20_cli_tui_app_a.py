"""T-1652: the confirm, prompt, picker and command-start branches of archeus/cli/tui/app.py
(handle_mode, prompt_key, picker_key, confirm_or_run) that the existing gap tests do not
reach. No terminal, no Core: the client records posts, execute and follow are faked."""

from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style


class FakeCore:
    def __init__(self):
        self.posts = []

    def get(self, path):
        if path == '/v1/sync':
            return {'client': {'scopes': ['observe', 'control']}}, 1
        return None, None

    def post(self, path, body):
        self.posts.append((path, body))
        return {}


def app_on(core):
    a = A.App(core, Style(False, 'dark', False), size=lambda: (100, 30), stream=False,
              clock=lambda: 0.0)
    a.signal('stream_open')
    return a


def act(core, *, confirm=None, fields=()):
    return {'key': 'M', 'label': 'Message', 'scope': 'control',
            'run': lambda k, v: core.post('/m', dict(k=k, **v)),
            'reread': [], 'confirm': confirm, 'disabled': None,
            'fields': list(fields), 'done': None, 'ident': 'Message', 'sent': None}


def test_confirm_mode_only_y_executes(monkeypatch):
    core = FakeCore()
    app = app_on(core)
    ran = []
    monkeypatch.setattr(app, 'execute', lambda a, values: ran.append(values))
    for event in [('enter',), ('char', 'x'), ('esc',), ('char', 'N')]:
        app.confirm_or_run(act(core, confirm='Stop?'), {'v': '1'})
        app.handle(event)
        assert app.mode is None
        assert app.status[0] == 'Cancelled — nothing was sent.'
    assert ran == []
    app.confirm_or_run(act(core, confirm='Stop?'), {'v': '2'})
    app.handle(('char', 'y'))
    assert ran == [{'v': '2'}] and app.mode is None


def test_prompt_esc_back_and_control_chars():
    core = FakeCore()
    app = app_on(core)
    app.press(act(core, fields=[('text', 'Text', False)]))
    assert app.mode['kind'] == 'prompt'
    app.handle(('back',))
    app.handle(('char', '\x01'))
    assert app.mode['buf'] == ''
    app.handle(('char', 'a'))
    app.handle(('back',))
    app.handle(('back',))
    assert app.mode['buf'] == ''
    app.handle(('char', 'b'))
    app.handle(('esc',))
    assert app.mode is None and core.posts == []
    assert app.status[0] == 'Cancelled — nothing was sent.'


def test_picker_move_clamps_on_empty_hits():
    app = app_on(FakeCore())
    app.mode = {'kind': 'picker', 'q': 'zzz', 'hits': [], 'i': 0}
    app.handle(('down',))
    app.handle(('up',))
    app.handle(('down',))
    assert app.mode['i'] == 0


def test_picker_query_edit_resets_index():
    app = app_on(FakeCore())
    app.mode = {'kind': 'picker', 'q': 'ab', 'hits': app.hits('ab'), 'i': 1}
    app.handle(('back',))
    assert app.mode['q'] == 'a' and app.mode['i'] == 0
    assert app.mode['hits'] == app.hits('a')
    app.mode['i'] = 2
    app.handle(('char', 'z'))
    assert app.mode['q'] == 'az' and app.mode['i'] == 0
    assert app.mode['hits'] == app.hits('az')


def test_picker_enter_follows_a_destination_and_tells_a_message(monkeypatch):
    app = app_on(FakeCore())
    followed, ran = [], []
    monkeypatch.setattr(app, 'follow', followed.append)
    monkeypatch.setattr(app, 'execute', lambda a, values: ran.append((a['ident'], a['label'], values)))

    app.mode = {'kind': 'picker', 'q': 'now', 'hits': [('Go to Now', ('go', {'view': 'now'}))],
                'i': 0}
    app.handle(('enter',))
    assert app.mode is None and followed == [('go', {'view': 'now'})]

    app.mode = {'kind': 'picker', 'q': 'hi', 'hits': [('Tell Archeus: hi', ('tell', 'hi'))],
                'i': 0}
    app.handle(('enter',))
    assert app.mode is None and followed == [('go', {'view': 'now'})]
    assert ran == [('tell:hi', 'Tell Archeus', {})]


def test_confirm_or_run_branches(monkeypatch):
    core = FakeCore()
    app = app_on(core)
    ran = []
    monkeypatch.setattr(app, 'execute', lambda a, values: ran.append((a, values)))

    plain = act(core)
    app.confirm_or_run(plain, {})
    assert ran == [(plain, {})] and app.mode is None

    sure = act(core, confirm='Stop?')
    app.confirm_or_run(sure, {'k': 'v'})
    assert len(ran) == 1
    assert app.mode == {'kind': 'confirm', 'act': sure, 'values': {'k': 'v'}}
