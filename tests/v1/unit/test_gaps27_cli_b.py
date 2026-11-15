"""T-2018 round-2 probes for `archeus/cli/main.py`, `archeus/cli/_api.py` and `archeus/cli/gui.py`:
argv edge cases (flags as values, empty ids, non-finite numbers, a byte order mark), exact
percent-encoding of route ids, exit codes on failure, wrong-type server replies, and server text
reaching the terminal. The earlier probes (test_gaps27_cli_main_a, test_gaps27_cli_api_gui_a) are
not repeated here.

Seams: discovery.discover, discovery.read_local_token, main._running and main._get are replaced by
scripted fakes; client.Core is replaced where a refusal is needed. No socket, process, discovery
file, token or home directory is touched.
"""

import pytest

from archeus.cli import gui
from archeus.cli import main as cli
from archeus.cli._api import endpoints
from archeus.cli.tui import client
from archeus.infra import discovery
from archeus.node.local import LocalNode

INFO = {'port': 9001, 'pid': 7}
ESC = '\x1b'
BEL = '\x07'


def up(monkeypatch):
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))


def running(monkeypatch, answer):
    calls = []

    def get(info, method, path, body=None, **kw):
        calls.append((method, path, body))
        return answer(method, path) if callable(answer) else answer

    up(monkeypatch)
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_get', get)
    return calls


def health(started_at='2026-11-01T00:00:00Z', engine='ok'):
    return {'core': {'pid': 7, 'started_at': started_at, 'version': '1', 'schema': 's',
                     'ports': 'real'}, 'engine': {'state': engine}}


def device(**over):
    row = {'id': 'dev_1', 'state': 'paired', 'origin': 'web', 'platform': 'win',
           'presence': {'state': 'online'}, 'name': 'Phone', 'host_label': None}
    row.update(over)
    return row


# --- exact percent-encoding of ids (pinned, passing) -------------------------------------------

@pytest.mark.parametrize('raw, encoded', [
    ('a/b', 'a%2Fb'),
    ('a%2Fb', 'a%252Fb'),
    ('x\x00y', 'x%00y'),
    ('é', '%C3%A9'),
    ('a b', 'a%20b'),
])
def test_a_route_id_is_percent_encoded_as_one_segment(raw, encoded):
    assert endpoints.get_mission(raw) == '/v1/missions/' + encoded


# --- exit codes and clean refusals (pinned, passing) -------------------------------------------

def test_status_exit_codes_for_not_running_unreadable_and_failed_engine(monkeypatch, capsys):
    monkeypatch.setattr(discovery, 'discover', lambda: ('not_running', None))
    assert cli.main(['status']) == 1
    assert 'Core: not running' in capsys.readouterr().out

    monkeypatch.setattr(discovery, 'discover', lambda: ('unreadable', None))
    monkeypatch.setattr(discovery, 'core_json_path', lambda: 'core.json')
    assert cli.main(['status']) == 2

    running(monkeypatch, health(engine='failed'))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    assert cli.main(['status']) == 3


def refuse(*a, **k):
    raise client.CoreError(403, 'scope_required', {'scope': 'control'})


def test_a_refusal_never_echoes_the_local_token(monkeypatch, capsys):
    secret = 'TOKEN-SECRET-123'
    monkeypatch.setattr(discovery, 'read_local_token', lambda: secret)
    monkeypatch.setattr(client.Core, 'get', refuse)
    up(monkeypatch)
    assert cli._get(INFO, 'GET', endpoints.list_devices()) is None
    err = capsys.readouterr().err
    assert 'control' in err and secret not in err


def test_an_e_stop_refused_by_a_running_core_is_not_bypassed(monkeypatch, capsys):
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'T')
    up(monkeypatch)
    monkeypatch.setattr(client.Core, 'post', refuse)
    monkeypatch.setattr(LocalNode, 'estop_without_core',
                        lambda *a, **k: pytest.fail('the local kill ran past a refusal'))
    assert cli.main(['estop']) == 2


def test_a_wait_with_a_nan_timeout_is_usage_and_never_polls(monkeypatch):
    monkeypatch.setattr(cli, '_running', lambda: pytest.fail('polled Core'))
    assert cli.wait('msn_1', None, 'nan', sleep=lambda s: pytest.fail('slept')) == 2


@pytest.mark.parametrize('argv', [
    ['sessions', '--project', '--mission'],
    ['handoff', 'ses_1', '--to', 'pi', '--account', '--model'],
])
def test_a_flag_is_never_taken_as_the_value_of_another(argv, monkeypatch):
    monkeypatch.setattr(cli, '_running', lambda: pytest.fail('a request was sent'))
    assert cli.main(argv) == 2


def test_core_with_a_remote_host_flag_and_no_value_is_usage(monkeypatch, capsys):
    from archeus.core import runtime
    monkeypatch.setattr(runtime, 'run', lambda **k: pytest.fail('a Core was started'))
    assert cli.main(['core', '--remote-host']) == 2
    assert 'usage: archeus' in capsys.readouterr().err


def test_a_mission_title_with_escapes_is_shown_inert(monkeypatch, capsys):
    running(monkeypatch, {'id': 'msn_1', 'state': 'RUNNING', 'title': 'a%sb' % ESC})
    assert cli.main(['status', 'msn_1']) == 0
    out = capsys.readouterr().out
    assert ESC not in out and 'msn_1: RUNNING' in out


def test_top_shows_escapes_from_a_row_inert(monkeypatch, capsys):
    rows = [{'account': 'acc%s[2J' % ESC, 'calls': 1, 'tokens_in': 2, 'tokens_out': 3,
             'cache_read': None, 'cache_write': None, 'cost_usd': None, 'complete': False}]
    running(monkeypatch, {'rows': rows})
    assert cli.main(['top', '--once']) == 0
    assert ESC not in capsys.readouterr().out


# --- argv values and numerics (strict xfails) --------------------------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:176-178 a flag is taken as the harness "
                   "id: `terms --rotation permit` posts a decision for a harness named '--rotation'")
def test_terms_never_takes_a_flag_as_the_harness(monkeypatch):
    calls = running(monkeypatch, {'provider_terms': {'id': 'pi', 'headless': 'permitted',
                                                     'rotation': 'refused'}})
    assert cli.main(['terms', '--rotation', 'permit']) == 2
    assert calls == []


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:518-524 --timeout 1e400 is float inf: "
                   "it passes the seconds>0 check and the wait never times out")
def test_wait_refuses_an_infinite_timeout(monkeypatch):
    running(monkeypatch, {'id': 'msn_1', 'state': 'RUNNING', 'title': 't'})
    beats = []

    def sleep(s):
        beats.append(s)
        if len(beats) > 200:
            raise RuntimeError('wait never gave up')

    assert cli.wait('msn_1', None, '1e400', sleep=sleep) == 2


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:715 a UTF-8 byte order mark (what "
                   "Windows editors write) makes json.load fail: 'open' needs utf-8-sig")
def test_automation_create_reads_a_file_with_a_byte_order_mark(monkeypatch, tmp_path):
    path = tmp_path / 'auto.json'
    path.write_bytes(b'\xef\xbb\xbf{"name": "nightly", "trigger": {}, "template": {}}')
    calls = running(monkeypatch, {'id': 'auto_1', 'state': 'DISABLED'})
    assert cli.main(['automation', 'create', str(path)]) == 0
    assert calls[0][0] == 'POST' and calls[0][2]['name'] == 'nightly'


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:715-722 json.load accepts NaN and "
                   "Infinity, so the CLI posts a non-JSON body instead of refusing it locally")
def test_automation_create_refuses_a_non_finite_number(monkeypatch, tmp_path):
    path = tmp_path / 'auto.json'
    path.write_text('{"name": "x", "trigger": {"after": NaN}, "template": {}}', encoding='utf-8')
    calls = running(monkeypatch, {'id': 'auto_1', 'state': 'DISABLED'})
    assert cli.main(['automation', 'create', str(path)]) == 2
    assert calls == []


# --- empty ids reaching the CLI (strict xfails) ------------------------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:489,495 `status ''` sends the list "
                   "route (see _api.py:21-24) and _say_mission reads the list reply's 'id': KeyError")
def test_status_with_an_empty_mission_id_is_refused_not_crashed(monkeypatch):
    calls = running(monkeypatch, {'missions': []})
    assert cli.main(['status', '']) == 2
    assert all(path != '/v1/missions/' for _, path, _ in calls)


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:730-731 `automation show ''` sends the "
                   "list route and prints the whole list with exit 0")
def test_automation_show_with_an_empty_id_is_not_success(monkeypatch):
    running(monkeypatch, {'automations': [{'id': 'auto_1', 'state': 'ENABLED'}]})
    assert cli.main(['automation', 'show', '']) != 0


# --- wrong-type replies from Core (strict xfails) ----------------------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:888 a non-text started_at makes "
                   "time.strptime raise TypeError, which the except (KeyError, ValueError) misses")
def test_status_reads_a_non_text_start_time_as_unknown(monkeypatch, capsys):
    running(monkeypatch, health(started_at=None))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    assert cli.main(['status']) == 0
    assert capsys.readouterr().out.splitlines()[0].endswith('up ?, version 1)')


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:842-844 a null change count reaches "
                   "'%d' and raises TypeError after the resume succeeded")
def test_resume_reads_a_null_change_count(monkeypatch, capsys):
    running(monkeypatch, {'harness_id': 'pi', 'model': None,
                          'brief': {'changes': {'count': None}}})
    assert cli.main(['resume', 'ses_1']) == 0


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:55 an approval whose payload kind is a "
                   "list is unhashable: APPROVAL_WORDS.get raises TypeError in the tray poll")
def test_an_approval_with_an_unhashable_kind_is_worded_not_raised():
    said = gui.notice({'type': 'approval.requested', 'payload': {'kind': ['plan']}})
    assert said == 'A request waits for your decision'


# --- server text reaching the terminal (strict xfails) -----------------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:307 a device name is printed raw, "
                   "without clean(): its escape sequences reach the terminal")
def test_devices_shows_a_device_name_inert(monkeypatch, capsys):
    running(monkeypatch, {'devices': [device(name='Phone%s[2J%s]0;x%s' % (ESC, ESC, BEL))]})
    assert cli.main(['devices']) == 0
    out = capsys.readouterr().out
    assert ESC not in out and BEL not in out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:823 a session's cwd is printed raw, "
                   "without clean(): its escape sequences reach the terminal")
def test_sessions_shows_a_working_directory_inert(monkeypatch, capsys):
    rows = [{'id': 'ses_1', 'state': 'idle', 'harness_id': 'pi', 'model': None,
             'cwd': 'proj%s[2J' % ESC, 'handoff_from_session_id': None}]
    running(monkeypatch, {'sessions': rows})
    assert cli.main(['sessions']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:661 an approval's what-target, which an "
                   "agent writes, is printed raw by approve_list: escape sequences reach the terminal")
def test_approve_list_shows_an_action_target_inert(monkeypatch, capsys):
    approvals = [{'id': 'apr_1', 'kind': 'action', 'mission_id': 'msn_1',
                  'presented': {'what': [{'class': 'shell', 'target': 'ls%s[2J' % ESC}]}}]
    running(monkeypatch, {'approvals': approvals})
    assert cli.main(['approve']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:605 a check's detail is printed raw by "
                   "verify, without clean(): escape sequences from a verifier reach the terminal")
def test_verify_shows_a_check_detail_inert(monkeypatch, capsys):
    verifs = [{'id': 'ver_1', 'state': 'PASSED', 'verifier': 'tests', 'criterion': 0,
               'subject': {'kind': 'task', 'id': 'tsk_1'}, 'revision': 'abc',
               'checks': [{'result': 'pass', 'name': 'unit', 'detail': 'ok%s[2J' % ESC}]}]
    running(monkeypatch, lambda method, path: (
        {'verifications': verifs} if 'verifications' in path else {'reviews': []}))
    assert cli.main(['verify', 'msn_1']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:774 an opt-in's name is printed raw by "
                   "`executions opt-ins`, without clean(): escape sequences reach the terminal")
def test_opt_ins_list_shows_a_name_inert(monkeypatch, capsys):
    opt = {'id': 'oi_1', 'owner': 'account', 'owner_id': 'acc_1', 'kind': 'mcp',
           'opted_in': True, 'name': 'srv%s[2J' % ESC, 'version': 1}
    running(monkeypatch, {'opt_ins': [opt]})
    assert cli.main(['executions', 'opt-ins']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:747 a quarantined event's error is "
                   "printed raw by `automation list`, without clean()")
def test_automation_list_shows_a_quarantine_error_inert(monkeypatch, capsys):
    running(monkeypatch, {'automations': [], 'quarantined': [{'seq': 3,
                                                              'error': 'bad%s[2J' % ESC}]})
    assert cli.main(['automation', 'list']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:414 a route decision's explanation is "
                   "printed raw by `route why`, without clean()")
def test_route_why_shows_an_explanation_inert(monkeypatch, capsys):
    running(monkeypatch, {'route_decisions': [{'id': 'rd_1', 'result': 'selected',
                                               'explanation': 'because%s[2J' % ESC}]})
    assert cli.main(['route', 'why', 'msn_1']) == 0
    assert ESC not in capsys.readouterr().out
