"""P28 /usage boundary (owner answer A-USAGE-1206): the account's OAuth token is read
by claude_sessions.usage and sent only in the Authorization header of the usage poll.
It never reaches a usage reading, a persisted row (events, route decisions, usage
snapshots), a log record or the accounts API view. Core reaches the poller only
through archeus/core/routing/usage.py."""

import ast
import json
import logging
import os
import pathlib
import time
import urllib.request

import pytest

from archeus.core.application import conversation, resources, work
from archeus.core.routing import usage as U
from archeus.harnesses.fake import FakeHarness
from claude_sessions import usage as poller
from v1.integration.test_routing import Rig as RoutingRig

SENTINEL = 'OAUTH-SENTINEL-7f3a9c2e51'
CORE = pathlib.Path(U.__file__).resolve().parents[1]          # archeus/core


class _Resp:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self.body


class Rig(RoutingRig):
    """test_routing's rig with the legacy poller feed in place of the scripted one."""

    def __init__(self, db):
        super().__init__(db, adapters=[FakeHarness('claude_code')])
        self.router = resources.ResourceRouter(self.registry, U.LegacyUsageFeed())
        self.work = work.Work(missions=self.missions, router=self.router)


@pytest.fixture
def poll(monkeypatch, tmp_path):
    """The poller with the token read and the HTTP call faked; one real poll run."""
    home = tmp_path / 'claude-home'
    home.mkdir()
    sent = []
    body = json.dumps({
        'five_hour': {'utilization': 42.0, 'resets_at': '2026-12-06T12:00:00+00:00'},
        'seven_day': {'utilization': 17.0, 'resets_at': '2026-12-10T00:00:00+00:00'}}).encode()

    def urlopen(req, timeout=None):
        sent.append(req)
        return _Resp(body)

    monkeypatch.setattr(poller, '_ensure_started', lambda: None)
    monkeypatch.setattr(poller, '_acct_state', {})
    monkeypatch.setattr(poller, '_data', None)
    monkeypatch.setattr(poller, '_ready', False)
    monkeypatch.setattr(poller, '_creds', lambda cfgdir=None: {
        'accessToken': SENTINEL, 'expiresAt': (time.time() + 3600) * 1000,
        'subscriptionType': 'max', 'rateLimitTier': 'default_claude_max_20x'})
    monkeypatch.setattr(urllib.request, 'urlopen', urlopen)
    home_s = str(home)
    poller._poll_account('A', home_s, os.path.normcase(os.path.abspath(home_s)))
    return home_s, sent


def test_token_is_sent_only_as_the_bearer_of_the_poll(poll):
    _, sent = poll
    assert len(sent) == 1
    assert sent[0].get_header('Authorization') == f'Bearer {SENTINEL}'


def test_feed_reading_carries_the_windows_and_no_token(poll):
    home, _ = poll
    rd = U.LegacyUsageFeed().read({'id': 'acc', 'harness_id': 'claude_code', 'home_ref': home})
    assert rd is not None and rd['windows'] == {'5h': 42.0, '7d': 17.0}
    assert SENTINEL not in repr(rd)


def test_token_absent_from_routing_rows_logs_and_api_view(r_boundary, poll, caplog):
    r = r_boundary
    caplog.set_level(logging.DEBUG)
    home, _ = poll
    acc = r.account('A', harness_id='claude_code', home_ref=home)
    out = r.dispatch(r.ready())
    assert out['account_id'] == acc
    (rd,) = r.rds()
    assert SENTINEL not in repr(rd) and SENTINEL not in json.dumps(rd.input_snapshot, default=str)
    with r.db.read() as conn:
        dump = '\n'.join(conn.iterdump())
        api = json.dumps(resources.accounts(conn), default=str)
    assert '42.0' in json.dumps(rd.input_snapshot, default=str)     # the reading was routed on
    assert SENTINEL not in dump
    assert SENTINEL not in api
    assert SENTINEL not in caplog.text


@pytest.fixture
def r_boundary(db):
    return Rig(db)


def test_usage_answer_and_stored_rows_never_carry_the_token(r_boundary, poll, caplog):
    r = r_boundary
    caplog.set_level(logging.DEBUG)
    home, _ = poll
    r.account('A', harness_id='claude_code', home_ref=home)
    r.dispatch(r.ready())
    answer = r.do(conversation.post_message, text='/usage')
    text = json.dumps(answer, default=str)
    assert answer['command'] == 'usage' and '42.0' in text
    assert 'claude-home' not in text                    # no account home in the answer
    with r.db.read() as conn:
        dump = '\n'.join(conn.iterdump())
        api = json.dumps(resources.accounts(conn), default=str)
    assert SENTINEL not in text and SENTINEL not in dump
    assert SENTINEL not in api and SENTINEL not in caplog.text


@pytest.mark.xfail(strict=True, reason='OWNER: LegacyUsageFeed passes a poller reset string '
                   'through unchecked (pinned by test_gaps_core_routing_usage: "in 40m"); '
                   'recommend narrowing resets_at to an instant so no free text reaches the Core')
def test_a_planted_path_in_a_poller_reset_never_reaches_the_usage_answer(r_boundary, monkeypatch):
    from claude_sessions import usage as cs_usage
    monkeypatch.setattr(cs_usage, 'windows_snapshot', lambda cfgdir=None, poll=False: (
        [('session', 42.0, 'C:/fixture/planted-home')], time.time(), 'ok'))
    r = r_boundary
    r.account('A', harness_id='claude_code', home_ref='~/acct')
    r.dispatch(r.ready())
    answer = r.do(conversation.post_message, text='/usage')
    assert 'planted-home' not in json.dumps(answer, default=str)


def test_core_reaches_the_usage_poller_only_through_the_feed():
    hits = []
    for path in CORE.rglob('*.py'):
        tree = ast.parse(path.read_text(encoding='utf-8'), str(path))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module] + [f'{node.module}.{a.name}' for a in node.names]
            elif isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            if 'claude_sessions.usage' in mods:
                hits.append(path.relative_to(CORE).as_posix())
    assert hits == ['routing/usage.py']
