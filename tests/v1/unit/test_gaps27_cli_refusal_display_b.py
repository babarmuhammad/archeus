"""How the CLI shows a Core refusal or a network failure, through the real Core transport
(archeus/cli/tui/client.py) with a fake HTTP opener: no Core, no socket, no token file.

Pins (passing):
  test_a_pause_whose_answer_was_cut_does_not_say_nothing_was_sent - archeus/cli/tui/sync.py:159, archeus/cli/tui/client.py:_body (a cut 200 answer to a change, owner decision r51)
  test_a_secret_in_a_refusal_reason_is_not_printed_raw - archeus/cli/main.py:342 and :456 (redact on explain)
  test_an_error_body_cut_short_is_a_refusal_not_a_crash - archeus/cli/tui/client.py:126-135
  test_a_refusal_with_a_wrong_type_detail_or_code_is_normalised - archeus/cli/tui/client.py:126-135, archeus/cli/main.py:316-343
  test_approve_with_a_non_object_detail_exits_one_without_the_app_line - archeus/cli/main.py:721-727
  test_an_empty_or_non_json_error_body_is_a_refusal_with_its_status_and_code - archeus/cli/tui/client.py:126-135, archeus/cli/main.py:342
  test_control_characters_in_a_refusal_are_cleaned_before_the_terminal - archeus/cli/tui/sync.py:118-119, archeus/cli/main.py:342
  test_a_refusal_on_a_mutating_verb_exits_non_zero - archeus/cli/main.py:316-343, 220-221
  test_an_empty_success_body_is_refused_not_crashed - archeus/cli/tui/client.py:30-34, archeus/cli/main.py:337
"""

import http.client
import io
import json
import urllib.error

import pytest

from archeus.cli import main as cli
from archeus.cli.tui import client
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}
TOKEN = 'tok'
ESC, BEL, C1_CSI, RLO = '\x1b', '\x07', '\x9b', '‮'
# built from fragments so no secret-shaped literal sits in the source
KEY = 'sk-ant-' + 'api03' + '-' + 'abcdefgh' + '12345678'


class Resp:
    """A successful HTTP answer whose body is *body*."""

    def __init__(self, body=b''):
        self.body = body
        self.headers = {}

    def read(self, *_a, **_k):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class CutResp(Resp):
    """A 200 whose body stops short on the wire."""

    def read(self, *_a, **_k):
        raise http.client.IncompleteRead(b'{"state"')


class Truncated(urllib.error.HTTPError):
    """An error answer whose body stops short while it is read."""

    def read(self, *_a, **_k):
        raise http.client.IncompleteRead(b'{"error": "gu')


class Wire:
    """The fake opener: one scripted answer per request, sent nowhere."""

    def __init__(self, answer):
        self.answer = answer

    def open(self, req, timeout=None):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def http_error(code, body=b''):
    return urllib.error.HTTPError('http://127.0.0.1:9001/v1/x', code, 'x', {}, io.BytesIO(body))


def refusal_body(error, detail):
    return json.dumps({'error': error, 'detail': detail}).encode('utf-8')


@pytest.fixture
def core(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(discovery, 'read_local_token', lambda: TOKEN)

    def answer_with(answer):
        monkeypatch.setattr(client, '_OPENER', Wire(answer))
        monkeypatch.setattr(client, '_DEADLINE_OPENER', Wire(answer))
    return answer_with


# --- confirmed defects -------------------------------------------------------------------------

def test_a_secret_in_a_refusal_reason_is_not_printed_raw(core, capsys):
    core(http_error(422, refusal_body('guard_failed', {'reason': 'key ' + KEY})))
    assert cli.main(['pause', 'msn_1']) == 2
    assert KEY not in capsys.readouterr().err


def test_a_pause_whose_answer_was_cut_does_not_say_nothing_was_sent(core, capsys):
    core(CutResp())
    assert cli.main(['pause', 'msn_1']) == 2
    err = capsys.readouterr().err
    assert 'Nothing was sent' not in err
    assert 'Core may have applied the change' in err and 'archeus status' in err


@pytest.mark.parametrize('body, cap', [(b'{"state": "pau', None), (b'{"state": "paused"}', 4)],
                         ids=['malformed_json', 'over_size_cap'])
def test_a_200_to_a_change_that_is_unreadable_may_have_applied(body, cap, core, monkeypatch, capsys):
    from archeus.cli.tui import client as C
    if cap is not None:
        monkeypatch.setattr(C, '_ANSWER_MAX', cap)
    core(Resp(body))
    assert cli.main(['pause', 'msn_1']) == 2
    err = capsys.readouterr().err
    assert 'Nothing was sent' not in err
    assert 'Core may have applied the change' in err


def test_a_change_whose_answer_arrives_past_the_deadline_may_have_applied(core, monkeypatch, capsys):
    from archeus.cli.tui import client as C
    ticks = iter([0.0])                       # post() starts the clock at 0; every later read is past 10 s
    monkeypatch.setattr(C.time, 'monotonic', lambda: next(ticks, 11.0))
    core(http_error(503, refusal_body('busy', {})))
    assert cli.main(['pause', 'msn_1']) == 2
    err = capsys.readouterr().err
    assert 'Nothing was sent' not in err
    assert 'Core may have applied the change' in err


def test_an_error_body_cut_short_is_a_refusal_not_a_crash(core):
    core(Truncated('http://127.0.0.1:9001/v1/x', 500, 'x', {}, None))
    try:
        rc = cli.main(['pause', 'msn_1'])
    except Exception as e:     # the crash, reported at the assert below
        rc = type(e).__name__
    assert rc == 2


# --- pins: behaviour that holds and is worth keeping -------------------------------------------

@pytest.mark.parametrize('body, code, detail', [
    ({'error': 'guard_failed', 'detail': ['a', 'b']}, 'guard_failed', {}),
    ({'error': 'guard_failed', 'detail': 'a text'}, 'guard_failed', {}),
    ({'error': 7, 'detail': {'reason': 'x'}}, 'http_422', {'reason': 'x'}),
])
def test_a_refusal_with_a_wrong_type_detail_or_code_is_normalised(body, code, detail, core):
    core(http_error(422, json.dumps(body).encode('utf-8')))
    refusal = {}
    assert cli._get(INFO, 'POST', '/v1/x', {}, refusal=refusal) is None
    assert refusal == {'status': 422, 'code': code, 'detail': detail}


def test_approve_with_a_non_object_detail_exits_one_without_the_app_line(core, capsys):
    core(http_error(422, refusal_body('guard_failed', ['step-up'])))
    assert cli.main(['approve', 'apr_1', 'allow', '--hash', 'h1']) == 1
    err = capsys.readouterr().err
    assert 'needs the Archeus app' not in err
    assert 'Refused' in err


@pytest.mark.parametrize('body', [b'', b'<html>502 Bad Gateway</html>', b'\xff\xfe{', b'null', b'[1, 2]'])
def test_an_empty_or_non_json_error_body_is_a_refusal_with_its_status_and_code(body, core, capsys):
    core(http_error(500, body))
    assert cli.main(['pause', 'msn_1']) == 2
    err = capsys.readouterr().err
    assert '500 http_500' in err and 'Core refused to pause msn_1' in err


def test_control_characters_in_a_refusal_are_cleaned_before_the_terminal(core, capsys):
    why = 'ok' + ESC + '[2J' + BEL + C1_CSI + RLO + ' done'
    core(http_error(403, refusal_body('not_permitted', {'why': why})))
    assert cli.main(['pause', 'msn_1']) == 2
    err = capsys.readouterr().err
    assert 'ok' in err and 'done' in err
    assert not any(c in err for c in (ESC, BEL, C1_CSI, RLO))


@pytest.mark.parametrize('argv, expected', [
    (['pause', 'msn_1'], 2),
    (['devices', 'revoke', 'dev_1'], 2),
    (['decide', 'ver_1', 'accept'], 2),
    (['terms', 'codex', 'permit'], 2),
    (['handoff', 'ses_1', '--to', 'pi'], 2),
    (['automation', 'enable', 'auto_1'], 2),
    (['approve', 'apr_1', 'allow', '--hash', 'h1'], 1),
])
def test_a_refusal_on_a_mutating_verb_exits_non_zero(argv, expected, core, capsys):
    core(http_error(409, refusal_body('refused', {'why': 'no'})))
    assert cli.main(argv) == expected
    assert 'Refused: no' in capsys.readouterr().err


def test_an_empty_success_body_is_refused_not_crashed(core, capsys):
    core(Resp(b''))
    assert cli.main(['pause', 'msn_1']) == 2
    assert 'Core refused to pause msn_1' in capsys.readouterr().err
