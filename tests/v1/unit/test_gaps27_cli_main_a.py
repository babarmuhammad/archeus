"""T-1799: branches of `archeus/cli/main.py` that no existing test drives through `main.main` or
its helpers (line numbers at the pv20-fxp8 tip).

 1. main.py:238-247   core --open with a running Core opens the app's address and never starts a second Core.
 2. main.py:241-243   core --open when no launch code comes back returns 2 and opens nothing.
 3. main.py:300-308   devices lists one row per device, with the host label in brackets only when it is set.
 4. main.py:779-790   executions opt-in/opt-out: the digest is sent only when given, and a no-op says 'no change'.
 5. main.py:858-868   handoff sends --account as account_id, passes model and effort, and names both sessions.
 6. main.py:887-891   status: an unreadable started_at prints 'up ?', a future one prints 'up 0s'; neither fails.
 7. main.py:179-183   memory export needs both --project and --out; without them it is usage and export is not called.
 8. main.py:164-166   doctor returns the check's own exit code; extra arguments are usage and run nothing.
 9. main.py:156-158   tui hands every remaining argument to the TUI entry point.
10. main.py:821-827   sessions shows the handoff origin of a row and says 'no sessions' when there are none.

Closest existing tests: tests/v1/unit/test_gaps_cli_main.py, test_gaps10_cli_main_a.py, test_gaps12_cli_main_a.py,
test_cli_wait_top.py (status escapes only), tests/v1/integration/test_p21_metrics_doctor.py (doctor, real database).
None of them drives these branches.

Seams: main._running and main._get are replaced by scripted fakes; discovery.discover, discovery.token_protection,
webbrowser.open, main.launch_url, runtime.run, the doctor, TUI and memory export entry points are monkeypatched.
No socket, process, discovery file, token or home directory is touched.
"""

import pytest

from archeus.cli import main as cli
from archeus.core import runtime
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}


def scripted(answer):
    calls = []

    def get(info, method, path, body=None, **kw):
        calls.append((method, path, body))
        return answer(method, path) if callable(answer) else answer

    return get, calls


def running(monkeypatch, answer):
    get, calls = scripted(answer)
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_get', get)
    return calls


def test_core_open_with_a_running_core_opens_the_app_and_never_starts_core(monkeypatch, capsys):
    import webbrowser
    opened = []
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(cli, 'launch_url', lambda info, slot=None: 'http://127.0.0.1:9001/#launch=c')
    monkeypatch.setattr(webbrowser, 'open', lambda url: opened.append(url) or True)
    monkeypatch.setattr(runtime, 'run', lambda **k: pytest.fail('a second Core was started'))
    assert cli.main(['core', '--open']) == 0
    assert opened == ['http://127.0.0.1:9001/#launch=c']
    assert capsys.readouterr().out == 'opened Archeus on http://127.0.0.1:9001\n'


def test_core_open_with_no_launch_code_returns_two_and_opens_nothing(monkeypatch, capsys):
    import webbrowser
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(cli, 'launch_url', lambda info, slot=None: None)
    monkeypatch.setattr(webbrowser, 'open', lambda url: pytest.fail('a browser was opened'))
    monkeypatch.setattr(runtime, 'run', lambda **k: pytest.fail('a second Core was started'))
    assert cli.main(['core', '--open']) == 2
    assert capsys.readouterr().out == ''


def test_devices_lists_one_row_per_device_and_the_host_label_only_when_set(monkeypatch, capsys):
    row = {'id': 'dev_1', 'state': 'paired', 'origin': 'web', 'platform': 'win',
           'presence': {'state': 'online'}, 'name': 'Phone', 'host_label': 'lab'}
    bare = dict(row, id='dev_2', name='Tablet', host_label=None)
    running(monkeypatch, {'devices': [row, bare]})
    assert cli.main(['devices']) == 0
    first, second = capsys.readouterr().out.splitlines()
    assert first == '%s  %-7s %-6s %-9s %-10s %s%s' % (
        'dev_1', 'paired', 'web', 'win', 'online', 'Phone', '  (lab)')
    assert second.endswith(' Tablet') and '(' not in second


def test_opt_in_sends_the_digest_only_when_given_and_a_no_op_says_no_change(monkeypatch, capsys):
    calls = running(monkeypatch, {'changed': False, 'opt_in': {'opted_in': True, 'version': 3}})
    assert cli.main(['executions', 'opt-in', 'acc_1', 'mcp', 'srv', '--digest', 'ab12']) == 0
    method, _, body = calls[0]
    assert method == 'POST'
    assert body['digest'] == 'ab12' and body['opted_in'] is True
    assert (body['owner_id'], body['kind'], body['name']) == ('acc_1', 'mcp', 'srv')
    assert len(body['idempotency_key']) == 32
    assert capsys.readouterr().out == 'acc_1 mcp srv: no change\n'

    assert cli.main(['executions', 'opt-out', 'acc_1', 'source', 'project']) == 0
    assert calls[1][2]['opted_in'] is False and 'digest' not in calls[1][2]


def test_handoff_sends_the_account_as_account_id_with_model_and_effort(monkeypatch, capsys):
    calls = running(monkeypatch, {'id': 'ses_2', 'harness_id': 'pi'})
    argv = ['handoff', 'ses_1', '--to', 'pi', '--account', 'acc_9', '--model', 'm1', '--effort', 'high']
    assert cli.main(argv) == 0
    method, _, body = calls[0]
    assert method == 'POST'
    assert body['harness_id'] == 'pi' and body['account_id'] == 'acc_9'
    assert body['model'] == 'm1' and body['effort'] == 'high'
    assert 'account' not in body and 'to' not in body
    assert capsys.readouterr().out == 'ses_1 -> ses_2 on pi\n'


@pytest.mark.parametrize('started_at, uptime', [
    ('not a time', 'up ?'),
    ('2999-01-01T00:00:00Z', 'up 0s'),
], ids=['unreadable', 'in-the-future'])
def test_status_shows_an_unknown_or_zero_uptime_and_does_not_fail(started_at, uptime,
                                                                  monkeypatch, capsys):
    health = {'core': {'pid': 7, 'started_at': started_at, 'version': '1', 'schema': 's',
                       'ports': 'real'}, 'engine': {'state': 'ok'}}
    running(monkeypatch, health)
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(discovery, 'token_protection', lambda: (True, None))
    assert cli.main(['status']) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == 'Core: running (pid 7, port 9001, %s, version 1)' % uptime


def test_memory_export_needs_both_project_and_out_and_otherwise_is_usage(monkeypatch, capsys):
    import archeus.core.memory_export as mx
    calls = []
    monkeypatch.setattr(mx, 'export', lambda project, out: calls.append((project, out)) or 0)
    assert cli.main(['memory', 'export', '--project', 'pj_1', '--out', 'out.md']) == 0
    assert calls == [('pj_1', 'out.md')]
    assert cli.main(['memory', 'export', '--project', 'pj_1']) == 2
    assert calls == [('pj_1', 'out.md')]
    assert 'usage: archeus' in capsys.readouterr().err


def test_doctor_returns_the_checks_own_exit_code_and_extra_arguments_are_usage(monkeypatch, capsys):
    import archeus.core.doctor as dr
    seen = []
    monkeypatch.setattr(dr, 'doctor', lambda: seen.append('ran') or 4)
    assert cli.main(['doctor']) == 4
    assert cli.main(['doctor', '--json']) == 2
    assert seen == ['ran']
    assert 'usage: archeus' in capsys.readouterr().err


def test_tui_gets_every_remaining_argument(monkeypatch):
    import archeus.cli.tui.app as app
    got = []
    monkeypatch.setattr(app, 'main', lambda argv: got.append(list(argv)) or 0)
    assert cli.main(['tui', '--open', 'mission/msn_1', '--once']) == 0
    assert got == [['--open', 'mission/msn_1', '--once']]


def test_sessions_names_the_handoff_origin_and_says_when_there_are_none(monkeypatch, capsys):
    rows = [{'id': 'ses_2', 'state': 'idle', 'harness_id': 'pi', 'model': None, 'cwd': 'proj',
             'handoff_from_session_id': 'ses_1'},
            {'id': 'ses_3', 'state': 'idle', 'harness_id': 'claude', 'model': 'm', 'cwd': 'proj',
             'handoff_from_session_id': None}]
    running(monkeypatch, {'sessions': rows})
    assert cli.main(['sessions', '--project', 'pj_1']) == 0
    first, second = capsys.readouterr().out.splitlines()
    assert first.endswith('proj  (from ses_1)')
    assert '(from' not in second and second.endswith('proj')

    running(monkeypatch, {'sessions': []})
    assert cli.main(['sessions']) == 0
    assert capsys.readouterr().out == 'no sessions\n'
