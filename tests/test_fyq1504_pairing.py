"""fyq1504 (Qwen T-2734 #2, #3, #4, #6, #9): the TUI Clients screen's pairing code.

#2/#3: the countdown is an absolute monotonic deadline, repainted by the pump while a
code is shown, and a wall-clock step does not move it.
#4: a pair/start answer missing expires_in or scopes is shown, not a crash.
#6: a second P while a code is live is refused; Esc clears the shown code.
#9: a code that comes with a url is printed once (the url carries it).

Fakes only: no terminal, no API server, no home folder.
"""

import copy
import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)
SCOPES = ['observe', 'control', 'approve']
CODE_120 = {'code': 'ABCD-1234', 'expires_in': 120, 'scopes': SCOPES, 'url': None}


class FakeCore:
    def __init__(self, answers, pair_reply):
        self.answers = dict(answers)
        self.pair_reply = pair_reply
        self.posts = []

    def get(self, path):
        if path in self.answers:
            return copy.deepcopy(self.answers[path]), 5
        return None, None

    def post(self, path, body):
        self.posts.append((path, copy.deepcopy(body)))
        return copy.deepcopy(self.pair_reply)


def sync_view():
    return {'client': {'id': 'dev-me', 'name': 'Terminal', 'origin': 'local',
                       'principal_id': 'p1',
                       'scopes': ['observe', 'control', 'approve', 'admin'],
                       'capabilities': {'step_up': 'none'}},
            'core': {'instance': 'core-1'}, 'floor_seq': 0, 'head_seq': 5}


def make_app(pair_reply=CODE_120):
    clock = {'wall': NOW_MS / 1000.0, 'mono': 1000.0}
    answers = {endpoints.list_devices(): {'devices': []}, endpoints.sync(): sync_view()}
    core = FakeCore(answers, pair_reply)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: clock['wall'], stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': 'devices'})
    return app, core, clock


def fake_monotonic(monkeypatch, clock):
    monkeypatch.setattr(A.time, 'monotonic', lambda: clock['mono'])


def render(app):
    doc = SC.Doc(app, 100)
    SC.devices(app, doc)
    return doc


def said(doc):
    return '\n'.join(ln['text'] for ln in doc.lines)


def press_p(app):
    got = [a for a in render(app).acts if a['key'] == 'P']
    assert len(got) == 1
    app.execute(got[0], {'name': 'phone', 'label': ''})


def test_countdown_goes_down_while_the_screen_is_idle(monkeypatch):
    app, core, clock = make_app()
    fake_monotonic(monkeypatch, clock)
    press_p(app)
    assert 'Valid for 120 s' in said(render(app))
    app.pump()
    app.dirty = False
    assert app.pump() is False
    clock['mono'] += 1
    assert app.pump() is True
    assert 'Valid for 119 s' in said(render(app))


def test_the_countdown_is_not_repainted_off_the_clients_screen(monkeypatch):
    app, core, clock = make_app()
    fake_monotonic(monkeypatch, clock)
    press_p(app)
    app.pump()
    app.go({'view': 'now'})
    app.dirty = False
    clock['mono'] += 1
    assert app.pump() is False


def test_a_wall_clock_step_does_not_change_the_countdown(monkeypatch):
    app, core, clock = make_app()
    fake_monotonic(monkeypatch, clock)
    press_p(app)
    clock['wall'] -= 200
    assert 'Valid for 120 s' in said(render(app))
    clock['wall'] += 3600
    assert 'Valid for 120 s' in said(render(app))


def test_the_pump_drops_the_code_when_its_monotonic_deadline_passes(monkeypatch):
    app, core, clock = make_app()
    fake_monotonic(monkeypatch, clock)
    press_p(app)
    clock['mono'] += 120
    assert app.pump() is True
    assert 'pairing' not in app.ui


def test_a_pair_answer_missing_expires_in_still_shows_the_code(monkeypatch):
    app, core, clock = make_app(pair_reply={'code': 'ABCD-1234', 'scopes': SCOPES, 'url': None})
    press_p(app)
    assert 'ABCD-1234' in said(render(app))


def test_a_pair_answer_missing_scopes_still_shows_the_code(monkeypatch):
    app, core, clock = make_app(pair_reply={'code': 'ABCD-1234', 'expires_in': 120, 'url': None})
    fake_monotonic(monkeypatch, clock)      # (now + 120) - now can round to a hair over 120
    press_p(app)
    assert 'ABCD-1234' in said(render(app))
    assert 'Valid for 120 s' in said(render(app))


def test_a_second_p_does_not_replace_a_live_code(monkeypatch):
    app, core, clock = make_app()
    press_p(app)
    press_p(app)
    assert len(core.posts) == 1
    assert app.ui['pairing']['code'] == 'ABCD-1234'


def test_esc_clears_a_shown_code_and_a_new_p_is_allowed(monkeypatch):
    app, core, clock = make_app()
    press_p(app)
    app.handle(('esc',))
    assert 'pairing' not in app.ui
    assert 'Valid for' not in said(render(app))
    press_p(app)
    # fyq1509: Esc withdraws the shown code from Core before the new P is allowed
    assert [path for path, _ in core.posts] == [
        '/v1/devices/pair/start', '/v1/devices/pair/withdraw', '/v1/devices/pair/start']


def test_a_code_with_a_url_is_printed_once():
    app, core, clock = make_app(pair_reply={'code': 'ABCD-1234', 'expires_in': 120,
                                            'scopes': SCOPES,
                                            'url': 'https://core.example/#pair=ABCD-1234'})
    press_p(app)
    assert said(render(app)).count('ABCD-1234') == 1
