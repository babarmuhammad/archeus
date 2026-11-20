"""Round 52 hunt of archeus/cli (pass 2): probes for TUI command and layout defects.

Scripted seams only, as in test_gaps_cli_tui_screens.py: no process, no socket, no
profile read. Each probe is a strict xfail until its one-guard fix lands; run with
--runxfail to see the stated failure.
"""

import copy
import datetime

import pytest
from claude_sessions import render

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)
CLIENT = {'client': {'id': 'dev_1', 'origin': 'local', 'scopes': ['observe', 'control', 'approve',
                                                                 'admin'],
                     'capabilities': {}}}


class ScriptedCore:
    """Reads answer from a dict. Writes are recorded; the first *fail_writes* of them
    fail as a network error, the way a Core that was never reached does."""

    def __init__(self, answers):
        self.answers = dict(answers)
        self.posts = []
        self.fail_writes = 0

    def get(self, path):
        if path in self.answers:
            return copy.deepcopy(self.answers[path]), 5
        return None, None

    def post(self, path, body):
        self.posts.append((path, copy.deepcopy(body)))
        if self.fail_writes:
            self.fail_writes -= 1
            raise C.CoreError(0, 'network', {'why': 'TimeoutError'})
        return {}


def make_app(answers):
    core = ScriptedCore({endpoints.sync(): CLIENT, **answers})
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    return app, core


def act_named(doc, key):
    return next(a for a in list(doc.acts) + [x for ln in doc.lines for x in ln['acts']]
                if a['key'] == key)


def keys_sent(core):
    return [body['idempotency_key'] for _path, body in core.posts]


@pytest.mark.xfail(strict=True, reason='Message in two threads shares ident "Message", so the '
                                       'mission thread reuses the failed primary key')
def test_a_message_to_another_thread_gets_its_own_idempotency_key():
    # the primary Message failed on the network; the same text sent to a mission's
    # thread is a different request and must not reuse the failed one's key
    app, core = make_app({})
    core.fail_writes = 1
    doc = SC.Doc(app, 60)
    SC.conversation(app, doc)
    app.execute(act_named(doc, 'M'), {'text': 'status?'})
    doc = SC.Doc(app, 60)
    SC.conversation(app, doc, 'msn_1', "This mission's conversation")
    app.execute(act_named(doc, 'M'), {'text': 'status?'})
    first, second = keys_sent(core)
    assert first != second


@pytest.mark.xfail(strict=True, reason='Retire has no confirm; Archive, its sibling on the same '
                                       'screen, asks for one')
def test_retiring_a_policy_rule_asks_for_confirmation_like_archiving_an_automation():
    policies = {'user_profile': 'standard', 'policy_version': 'p' * 16,
                'profiles': {'careful': {'deploy': {'decision': 'ask'}},
                             'standard': {'deploy': {'decision': 'ask'}},
                             'autonomous': {'deploy': {'decision': 'allow'}}},
                'rules': [{'id': 'r1', 'scope_level': 'user', 'action_class': 'deploy',
                           'decision': 'deny', 'locked': False, 'retired_at': None}]}
    app, _core = make_app({endpoints.get_policies(): policies})
    doc = SC.Doc(app, 100)
    SC.autonomy(app, doc)
    assert act_named(doc, 'T')['label'] == 'Retire'
    assert act_named(doc, 'T')['confirm']


@pytest.mark.xfail(strict=True, reason='pinned by test_a_narrow_terminal_is_still_given_the_'
                                       'minimum_width: a frame is drawn 60 columns wide on any '
                                       'terminal; owner question')
def test_a_frame_fits_a_50_column_terminal():
    app = A.App(ScriptedCore({}), Style(False, 'dark', False), size=lambda: (50, 30),
                stream=False)
    app.signal('stream_open')
    lines = app.frame()
    assert lines and all(render.disp_width(x) <= 50 for x in lines)
