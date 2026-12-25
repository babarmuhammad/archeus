"""fyq1453 (Codex r85): the TUI Clients screen's pairing form.

r85-1: the form asked "Also grant admin?" and a yes sent the admin scope, which
pair/start then refused (routes.py pair_start: scopes outside auth.PAIR_SCOPES -> 400).
Since fyq1815 (owner Q505) admin is given by the unticked box only (test_fyq1815_tui_admin.py),
never by a form field.

r85-2: when the pair/start reply has url null, the screen showed no code, so the
user had nothing usable to type on the new client.

Fakes only: no terminal, no API server, no home folder.
"""

import copy
import datetime
import time

from archeus.api import auth
from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)


class FakeCore:
    def __init__(self, answers):
        self.answers = dict(answers)
        self.posts = []

    def get(self, path):
        if path in self.answers:
            return copy.deepcopy(self.answers[path]), 5
        return None, None

    def post(self, path, body):
        self.posts.append((path, copy.deepcopy(body)))
        return {}


def make_app(answers):
    core = FakeCore(answers)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    return app, core


def sync_view():
    return {'client': {'id': 'dev-me', 'name': 'Terminal', 'origin': 'local',
                       'principal_id': 'p1',
                       'scopes': ['observe', 'control', 'approve', 'admin'],
                       'capabilities': {'step_up': 'none'}},
            'core': {'instance': 'core-1'}, 'floor_seq': 0, 'head_seq': 5}


def render(app):
    doc = SC.Doc(app, 100)
    SC.devices(app, doc)
    return doc


def said(doc):
    return '\n'.join(ln['text'] for ln in doc.lines)


def pair_act(doc):
    got = [a for a in list(doc.acts) if a['key'] == 'P']
    assert len(got) == 1
    return got[0]


def base_answers():
    return {endpoints.list_devices(): {'devices': []}, endpoints.sync(): sync_view()}


def test_pairing_form_has_no_admin_prompt():
    app, _ = make_app(base_answers())
    assert [f[0] for f in pair_act(render(app))['fields']] == ['name', 'label']


def test_pairing_never_requests_the_admin_scope():
    app, core = make_app(base_answers())
    pair_act(render(app))['run']('key-1', {'name': 'phone', 'label': '', 'admin': 'y'})
    body = core.posts[-1][1]
    assert body.get('scopes') in (None, list(auth.PAIR_SCOPES))
    assert 'admin' not in (body.get('scopes') or [])


def test_pairing_code_is_shown_when_the_reply_has_no_url():
    app, _ = make_app(base_answers())
    app.ui['pairing'] = {'code': 'ABCD-1234', 'expires_in': 120, 'deadline': time.monotonic() + 89.5,
                         'scopes': ['observe', 'control', 'approve'], 'url': None}
    doc = render(app)
    assert 'ABCD-1234' in said(doc)
    assert 'Valid for 90 s, once.' in said(doc)
    assert 'No remote host is configured' in said(doc)


def test_pairing_code_is_shown_with_its_url_too():
    app, _ = make_app(base_answers())
    app.ui['pairing'] = {'code': 'ABCD-1234', 'expires_in': 120, 'deadline': time.monotonic() + 89.5,
                         'scopes': ['observe', 'control', 'approve'],
                         'url': 'https://core.example/#pair=ABCD-1234'}
    doc = render(app)
    assert 'ABCD-1234' in said(doc)
    assert 'https://core.example/#pair=ABCD-1234' in said(doc)
