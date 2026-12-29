"""fyq1509 (Q168 option B): the TUI withdraws a shown pairing code when it is hidden.

Esc on the shown code and leaving the Clients screen both call pair/withdraw before the
code is hidden. A failed call still hides the code and shows nothing alarming: the code
dies in 120 s on its own.

Fakes only: no terminal, no API server, no home folder.
"""
import copy
import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from archeus.cli.tui.client import CoreError
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)
CODE = {'code': 'ABCD-1234', 'expires_in': 120, 'scopes': ['observe'], 'url': None}


class FakeCore:
    def __init__(self, withdraw_error=None):
        self.answers = {endpoints.list_devices(): {'devices': []},
                        endpoints.sync(): {'client': {'id': 'dev-me', 'name': 'Terminal',
                                                      'origin': 'local', 'principal_id': 'p1',
                                                      'scopes': ['observe', 'admin'],
                                                      'capabilities': {'step_up': 'none'}},
                                           'core': {'instance': 'core-1'}, 'floor_seq': 0,
                                           'head_seq': 5}}
        self.withdraw_error = withdraw_error
        self.posts = []

    def get(self, path):
        if path in self.answers:
            return copy.deepcopy(self.answers[path]), 5
        return None, None

    def post(self, path, body):
        self.posts.append((path, copy.deepcopy(body)))
        if path == endpoints.pair_withdraw():
            if self.withdraw_error:
                raise self.withdraw_error
            return {'withdrawn': True}
        return copy.deepcopy(CODE)


def make_app(core):
    clock = {'wall': NOW_MS / 1000.0}
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: clock['wall'], stream=False)
    app.signal('stream_open')
    app.go({'view': 'control', 'section': 'devices'})
    return app


def show_code(app):
    got = [a for a in _render(app).acts if a['key'] == 'P']
    assert len(got) == 1
    app.execute(got[0], {'name': 'phone', 'label': ''})
    assert 'pairing' in app.ui


def _render(app):
    doc = SC.Doc(app, 100)
    SC.devices(app, doc)
    return doc


def withdrawals(core):
    return [body for path, body in core.posts if path == endpoints.pair_withdraw()]


def test_esc_on_a_shown_code_withdraws_it_then_hides_it():
    core = FakeCore()
    app = make_app(core)
    show_code(app)
    app.handle(('esc',))
    assert withdrawals(core) == [{'code': 'ABCD-1234'}]
    assert 'pairing' not in app.ui


def test_leaving_the_clients_screen_withdraws_a_shown_code():
    core = FakeCore()
    app = make_app(core)
    show_code(app)
    app.go({'view': 'now'})
    assert withdrawals(core) == [{'code': 'ABCD-1234'}]
    assert 'pairing' not in app.ui


def test_a_failed_withdraw_on_esc_keeps_the_code_shown_and_says_so():
    # owner Q297 (b): Esc is the user asking to hide it, so a code that still works stays
    # on screen with a note; fyq1571 replaces the silent hide pinned here before
    core = FakeCore(withdraw_error=CoreError(0, 'network', {'why': 'refused'}))
    app = make_app(core)
    show_code(app)
    app.handle(('esc',))
    assert 'pairing' in app.ui
    assert withdrawals(core) == [{'code': 'ABCD-1234'}]
    assert app.status and 'could not withdraw' in app.status[0].lower() and app.status[2]


def test_a_failed_withdraw_when_leaving_the_screen_still_hides_it_silently():
    core = FakeCore(withdraw_error=CoreError(0, 'network', {'why': 'refused'}))
    app = make_app(core)
    show_code(app)
    said_before = app.status
    app.go({'view': 'now'})
    assert 'pairing' not in app.ui
    assert app.status == said_before
