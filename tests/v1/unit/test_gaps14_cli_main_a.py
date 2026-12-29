"""T-1489: the uncovered branches of `archeus/cli/main.py` lines 633-695 (`_APPROVE_DECISION`,
`approve_decide`) at tip c05dbf89. No source file is edited.

Ranked as the card asks (denial first, then boundaries, then error paths). Already covered by
tests/v1/unit/test_cli_approve.py and so not re-probed: Core not running (every form), the
step-up line, a policy_denied with no step-up line, a guard refusal with no step-up text, the
allow/deny mapping and the posted action hash, the note travelling, a fresh key per call, and
the refusal dict holding code and detail.

1. 683-684 the app line needs BOTH `guard_failed` and 'step-up' text: the same text under another
   code (policy_denied) prints nothing and exits 1. Catches: the code test removed.
2. 681-684 a guard_failed refusal with no detail at all: reason is empty, no app line, exit 1.
3. 681 a guard_failed whose reason is null: no app line, exit 1; the refusal is still explained.
4. 681-682 a refusal dict left empty by `_get` (no answer filled it): exit 1, no line, no crash.
5. 677 the idempotency key is os.urandom(16).hex(): 16 bytes requested, 32 hex characters.
6. 672 the note defaults to None and an empty `--note ''` is sent as None, not ''.
7. 690-691 a success with no `state` prints 'id: None' and still exits 0 (recorded as a probe:
   Core always sends a state today; the print is the only thing this pins).
8. 667 the `info` `_running` returned is the one `_get` is handed (no second lookup).

Not probed: the non-dict `detail` (9 in the card). Core's own answers always carry a dict:
`Refused` defaults its detail to {} and `translate` passes it through, so the question stays open,
not an xfail. The verdict guard at 186-192 is covered by test_cli_approve.py's 'permit' case.

Seams: `main._running` and `main._get` are recording fakes, `os.urandom` is fixed for probe 5,
`capsys` for output. No Core, HTTP, token, user config or network.
"""

import os
import sys

from archeus.cli import main as cli
from archeus.cli._api import endpoints
from archeus.cli.tui import sync

ID = 'apr_1'
HASH = 'h1'


def _core(monkeypatch, answer):
    """One `_get` answer: a dict is Core's answer; a refusal dict is Core's refusal, printed as
    the real `_get` does. Records every call."""
    calls = []
    info = object()

    def fake(got_info, method, path, body=None, refusal=None):
        calls.append((got_info, method, path, body))
        if answer is None or 'code' in (answer or {}):
            if answer:
                if refusal is not None:
                    refusal.update(answer)
                print(sync.explain(answer), file=sys.stderr)
            return None
        return answer
    monkeypatch.setattr(cli, '_running', lambda: info)
    monkeypatch.setattr(cli, '_get', fake)
    return calls, info


def test_the_app_line_needs_guard_failed_not_only_the_step_up_text(monkeypatch, capsys):
    _core(monkeypatch, {'status': 423, 'code': 'policy_denied',
                        'detail': {'reason': 'a step-up proof is required'}})
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 1
    err = capsys.readouterr().err
    assert 'needs the Archeus app' not in err and 'a step-up proof is required' in err


def test_a_guard_refusal_with_no_detail_has_no_reason_and_no_app_line(monkeypatch, capsys):
    _core(monkeypatch, {'status': 422, 'code': 'guard_failed'})
    assert cli.main(['approve', ID, 'deny', '--hash', HASH]) == 1
    err = capsys.readouterr().err
    assert 'needs the Archeus app' not in err and 'a guard refused' in err


def test_a_guard_refusal_whose_reason_is_null_has_no_app_line(monkeypatch, capsys):
    _core(monkeypatch, {'status': 422, 'code': 'guard_failed',
                        'detail': {'reason': None, 'guard': 'approve'}})
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 1
    err = capsys.readouterr().err
    assert 'needs the Archeus app' not in err and 'Refused: approve' in err


def test_a_refusal_nobody_filled_is_exit_1_with_no_line_and_no_crash(monkeypatch, capsys):
    calls, _info = _core(monkeypatch, None)
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 1
    assert len(calls) == 1 and 'needs the Archeus app' not in capsys.readouterr().err


def test_the_idempotency_key_is_16_random_bytes_as_32_hex_characters(monkeypatch):
    asked = []

    def urandom(n):
        asked.append(n)
        return bytes(range(16))
    monkeypatch.setattr(os, 'urandom', urandom)
    calls, _info = _core(monkeypatch, {'state': 'APPROVED'})
    assert cli.approve_decide(ID, 'allow', HASH) == 0
    assert asked == [16]
    assert calls[0][3]['idempotency_key'] == bytes(range(16)).hex()
    assert len(calls[0][3]['idempotency_key']) == 32


def test_an_absent_or_empty_note_is_sent_as_none_and_never_as_an_empty_string(monkeypatch):
    calls, _info = _core(monkeypatch, {'state': 'REJECTED'})
    assert cli.approve_decide(ID, 'deny', HASH) == 0
    assert cli.main(['approve', ID, 'deny', '--hash', HASH, '--note', '']) == 0
    assert [c[3]['note'] for c in calls] == [None, None]


def test_a_success_with_no_state_prints_none_and_still_exits_0(monkeypatch, capsys):
    _core(monkeypatch, {})
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 0
    assert capsys.readouterr().out == '%s: None\n' % ID


def test_a_superseded_approval_prints_the_approval_asked_again(monkeypatch, capsys):
    _core(monkeypatch, {'state': 'SUPERSEDED', 'replacement': 'approval_new'})
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 0
    assert capsys.readouterr().out == '%s: SUPERSEDED (asked again as approval_new)\n' % ID


def test_the_info_from_running_is_the_one_handed_to_the_decision_post(monkeypatch):
    calls, info = _core(monkeypatch, {'state': 'APPROVED'})
    assert cli.main(['approve', ID, 'allow', '--hash', HASH]) == 0
    assert calls[0][0] is info
    assert (calls[0][1], calls[0][2]) == ('POST', endpoints.decide_approval(ID))
