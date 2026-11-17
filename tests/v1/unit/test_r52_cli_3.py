"""archeus/cli/gui.py and archeus/cli/tui/sync.py: the tray's notices, its credential
and attach path, its attention and pause reads, and the frame-to-read invalidation and
refusal wording. Core is faked (a `get`/`post` double or a monkeypatched client); no
socket, no file, no process."""

import pytest

from archeus.cli import gui
from archeus.cli._api import endpoints
from archeus.cli.tui import client, sync
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}


class Own:
    def __init__(self, answer, seq=1):
        self.answer, self.seq = answer, seq

    def get(self, path):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer, self.seq


def _approval(kind, payload=None):
    return {'type': 'approval.requested', 'payload': payload if payload is not None else {'kind': kind}}


def _breaker(state, subject_id='codex'):
    return {'type': 'harness.state_changed', 'subject': {'id': subject_id},
            'payload': {'breaker': state}}


# ── the tray's notice for one event ─────────────────────────────────────────

def test_an_approval_whose_kind_is_not_text_is_said_as_a_plain_request():
    assert gui.notice(_approval(['plan'])) == 'A request waits for your decision'


def test_an_approval_without_a_payload_is_said_as_a_plain_request():
    assert gui.notice({'type': 'approval.requested'}) == 'A request waits for your decision'


def test_a_breaker_that_is_half_open_is_not_said_at_all():
    assert gui.notice(_breaker('half-open')) is None


def test_a_breaker_open_names_its_harness_by_id_whatever_type_the_id_has():
    assert gui.notice(_breaker('open', 7)) == gui.CANNOT_START % 7


@pytest.mark.xfail(strict=True, reason='gui.py:55 and gui.py:63: notice indexes event[\'type\'] and '
                                       'subject[\'id\'] directly, so one malformed event from Core '
                                       'raises KeyError and the whole notices read is lost')
def test_an_event_with_no_type_is_said_as_nothing_not_a_crash():
    assert gui.notice({'payload': {'kind': 'plan'}}) is None


@pytest.mark.xfail(strict=True, reason='gui.py:63: an open breaker with no subject raises KeyError '
                                       'in notice, not nothing')
def test_a_breaker_open_with_no_subject_is_said_as_nothing_not_a_crash():
    assert gui.notice({'type': 'harness.state_changed', 'payload': {'breaker': 'open'}}) is None


# ── the shell's own credential ──────────────────────────────────────────────

def _redeem_with(monkeypatch, redeemed):
    def post(self, path, body):
        if path == endpoints.launch_code():
            return {'code': 'lc_1'}
        assert path == endpoints.launch_redeem()
        return redeemed
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'local-token')
    monkeypatch.setattr(client.Core, 'post', post)


def test_a_redemption_with_no_token_gives_the_shell_no_credential(monkeypatch):
    _redeem_with(monkeypatch, {'device': 'dev_1'})
    assert gui._credential(INFO) is None


def test_no_local_token_gives_no_credential_and_sends_nothing(monkeypatch):
    monkeypatch.setattr(discovery, 'read_local_token', lambda: None)
    monkeypatch.setattr(client.Core, 'post', lambda *a, **k: pytest.fail('sent a request'))
    assert gui._credential(INFO) is None


@pytest.mark.xfail(strict=True, reason='gui.py:147-148: a redeemed token that is not text is '
                                       'kept as the credential; the next request fails with '
                                       'TypeError in client._open, past the CoreError handler')
def test_a_redeemed_token_that_is_not_text_gives_no_credential(monkeypatch):
    _redeem_with(monkeypatch, {'token': 42})
    assert gui._credential(INFO) is None


# ── attach: from discovery to a shell ───────────────────────────────────────

def test_attach_with_a_running_core_that_gives_no_credential_names_the_port(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', dict(INFO)))
    monkeypatch.setattr(gui, '_credential', lambda info: None)
    shell, why = gui.attach(start=lambda: pytest.fail('started a second Core'), wait_s=0)
    assert shell is None and 'port 9001' in why and 'credential' in why


def test_attach_when_start_fails_says_why_and_waits_for_nothing(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('not_running', None))
    calls = []
    shell, why = gui.attach(start=lambda: calls.append(1) or 'no python', wait_s=30)
    assert shell is None and calls == [1]
    assert why == 'could not start Archeus Core: no python'


def test_attach_when_nothing_is_running_after_start_says_it_did_not_start(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('not_running', None))
    shell, why = gui.attach(start=lambda: '', wait_s=0)
    assert shell is None and why.startswith('Archeus Core did not start (see ')


# ── the attention count and the tray's reads of Core ────────────────────────

def test_attention_on_a_reply_that_is_a_list_is_no_count():
    assert gui.Shell(INFO, Own([1, 2])).attention() is None


def test_attention_on_an_unreachable_core_is_no_count():
    refused = client.CoreError(0, 'network', {'why': 'ConnectionRefusedError'})
    assert gui.Shell(INFO, Own(refused)).attention() is None


# ── the stream's frames: which reads a frame makes stale ────────────────────

@pytest.mark.xfail(strict=True, reason='sync.py:186-187: a frame whose subject kind is not text '
                                       'is looked up in RULES as a dict key and raises TypeError '
                                       'instead of making nothing stale')
def test_a_frame_whose_subject_kind_is_not_text_makes_nothing_stale():
    stale = sync.stale_by({'data': {'subject': {'kind': ['mission'], 'id': 'msn_1'}}})
    assert stale('/v1/missions/msn_1') is False


def test_a_frame_with_a_subject_id_of_regex_characters_matches_only_that_id():
    stale = sync.stale_by({'data': {'subject': {'kind': 'plan', 'id': 'pln.1*'}}})
    assert stale('/v1/plans/pln.1*') is True
    assert stale('/v1/plans/plnX1') is False


def test_a_frame_without_a_subject_makes_nothing_stale():
    assert sync.stale_by({'data': {}})('/v1/missions/msn_1') is False


# ── the refusal wording the tray prints ─────────────────────────────────────

def test_a_network_refusal_that_was_answered_says_the_change_may_have_applied():
    said = sync.explain({'status': 0, 'code': 'network', 'detail': {'answered': True}})
    assert 'cut off' in said and 'archeus status' in said


def test_a_refusal_with_a_detail_that_is_not_an_object_still_says_its_code():
    assert sync.explain({'status': 409, 'code': 'conflict', 'detail': ['x']}) == '409 conflict'
