"""T-2067 round-2 probes for `archeus/cli/main.py` and `archeus/cli/gui.py`, the verbs and notices
that the earlier probes (test_gaps27_cli_main_a, test_gaps27_cli_b, test_gaps27_cli_api_gui_a,
test_gaps_cli_main, test_gaps10/12/14_cli_main_a, test_fix_cli_main, test_gaps_cli_gui,
test_fix_cli_gui, test_cli_wait_top, test_cli_approve) do not reach: a flag taken as a mission id,
an empty route ref sent as a filter, a float that overflows in an automation file, server text that
skips the sanitiser, a secret in a shown automation, and wrong-type replies in status, handoff,
pause, the tray's notices, attention, the shell's credential and pause-all.

Each xfail is a source defect; the reason names its file:line. Seams: main._running, main._core_or_say,
main._get and discovery.discover are replaced by recording fakes; client.Core.post is replaced where the
shell's own credential is redeemed. No socket, process, discovery file, token or home directory is touched.
"""

import ast
import json
import sys
from pathlib import Path

import pytest

from archeus.cli import gui
from archeus.cli import main as cli
from archeus.cli._api import endpoints
from archeus.cli.tui import client
from archeus.core.redact import redact
from archeus.infra import discovery

INFO = {'port': 9001, 'pid': 7}
ESC = '\x1b'
SECRET = 'sk-ant-api03-abcdefgh12345678'
CLI_DIR = Path(cli.__file__).parent


def core(monkeypatch, answer=None):
    calls = []

    def get(info, method, path, body=None, **kw):
        calls.append((method, path, body))
        return answer(method, path) if callable(answer) else answer

    monkeypatch.setattr(discovery, 'discover', lambda: ('running', INFO))
    monkeypatch.setattr(cli, '_running', lambda: INFO)
    monkeypatch.setattr(cli, '_core_or_say', lambda: INFO)
    monkeypatch.setattr(cli, '_get', get)
    return calls


class Own:
    """The shell's own credential, with scripted get and post answers."""

    def __init__(self, get=None, post=None):
        self._g, self._p = get, post

    def get(self, path):
        return self._g(path)

    def post(self, path, body):
        return self._p(path, body)


# --- deferred-import rule and passing pins ---------------------------------------------------

@pytest.mark.parametrize('name', ['main.py', 'gui.py'])
def test_the_cli_modules_import_only_the_standard_library_at_load(name):
    """A verb must cost nothing to start: at module load main.py and gui.py import only the
    standard library and the local endpoint table. Heavy modules (Qt, the Core, the TUI, the
    database) come in inside the verb that needs them."""
    tree = ast.parse((CLI_DIR / name).read_text(encoding='utf-8'))
    loaded = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            loaded += [a.name.split('.')[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            loaded.append(node.module.split('.')[0])
        elif isinstance(node, ast.ImportFrom):
            assert node.module == '_api', 'relative import at load: %s' % node.module
    assert set(loaded) <= set(sys.stdlib_module_names), loaded


def test_a_wait_timeout_of_1e308_is_finite_and_the_first_answer_ends_the_wait(monkeypatch):
    calls = core(monkeypatch, {'id': 'msn_1', 'state': 'COMPLETED', 'title': 't'})
    slept = []
    assert cli.wait('msn_1', None, '1e308', sleep=slept.append) == 0
    assert slept == [] and len(calls) == 1


def test_an_automation_file_in_utf16_is_refused_as_unreadable_before_core_is_asked(
        monkeypatch, tmp_path, capsys):
    path = tmp_path / 'auto.json'
    path.write_bytes('{"name": "x", "trigger": {}, "template": {}}'.encode('utf-16'))
    calls = core(monkeypatch, {'id': 'auto_1', 'state': 'DISABLED'})
    assert cli.main(['automation', 'create', str(path)]) == 2
    assert calls == []
    assert 'cannot read' in capsys.readouterr().err


def test_automation_show_prints_json_so_an_escape_in_a_name_is_never_raw(
        monkeypatch, capsys):
    core(monkeypatch, {'id': 'auto_1', 'name': 'n%s[2J' % ESC})
    assert cli.main(['automation', 'show', 'auto_1']) == 0
    out = capsys.readouterr().out
    assert ESC not in out and 'auto_1' in out


# --- argv: a flag taken as an id, an empty ref, an empty target --------------------------------

@pytest.mark.parametrize('argv', [['pause', '--now'], ['pause', '--all']])
@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:189-190 `pause <id>` takes a flag-like "
                   "argument as a mission id and sends a pause for it; a flag is usage, nothing sent")
def test_pause_never_takes_a_flag_as_a_mission_id(argv, monkeypatch, capsys):
    calls = core(monkeypatch, {'id': 'msn_1', 'state': 'PAUSED'})
    assert cli.main(argv) == 2
    assert calls == []


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:408-412 an empty `route why` ref goes to "
                   "the list as source='' and the last decision of any subject is explained")
def test_an_empty_route_ref_is_refused_before_core_is_asked(monkeypatch, capsys):
    calls = core(monkeypatch, {'route_decisions': [{'id': 'rd_9', 'result': 'selected',
                                                    'explanation': 'x'}]})
    assert cli.main(['route', 'why', '']) == 2
    assert calls == []


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:217-219 `handoff <s> --to ''` sends an "
                   "empty harness_id to Core; an empty harness is usage, nothing sent")
def test_a_handoff_with_an_empty_harness_is_refused_before_core_is_asked(monkeypatch, capsys):
    calls = core(monkeypatch, {'id': 'ses_2', 'harness_id': 'pi'})
    assert cli.main(['handoff', 'ses_1', '--to', '']) == 2
    assert calls == []


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:732 json.load takes no parse_float, so "
                   "a number that overflows (1e400) becomes inf and is sent to Core; the NaN/Infinity "
                   "constants are refused, so this one must be too")
def test_an_automation_file_with_an_overflowing_number_is_refused_before_core_is_asked(
        monkeypatch, tmp_path):
    path = tmp_path / 'auto.json'
    path.write_text('{"name": "x", "trigger": {"after": 1e400}, "template": {}}', encoding='utf-8')
    calls = core(monkeypatch, {'id': 'auto_1', 'state': 'DISABLED'})
    assert cli.main(['automation', 'create', str(path)]) == 2
    assert calls == []


# --- server text reaching the terminal without the sanitiser -----------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:762 automation list prints the automation's "
                   "name raw; a name with an escape reaches the terminal")
def test_automation_list_shows_a_name_inert(monkeypatch, capsys):
    core(monkeypatch, {'automations': [{'id': 'auto_1', 'state': 'ENABLED',
                                        'trigger': {'type': 'event'},
                                        'name': 'nightly%s[2J%s]0;x' % (ESC, '\x07')}],
                       'quarantined': []})
    assert cli.main(['automation', 'list']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:615-617 verify prints a review's model-written "
                   "summary and verdict raw; an escape in them reaches the terminal")
def test_verify_shows_a_review_summary_inert(monkeypatch, capsys):
    reviews = [{'id': 'rev_1', 'state': 'DONE', 'reviewer': 'model', 'independent': True,
                'summary': 'looks fine%s[2J' % ESC}]
    core(monkeypatch, lambda method, path: (
        {'verifications': []} if 'verifications' in path else {'reviews': reviews}))
    assert cli.main(['verify', 'msn_1']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:863-865 resume prints the harness id and "
                   "model raw from Core's reply")
def test_resume_shows_the_harness_and_model_inert(monkeypatch, capsys):
    core(monkeypatch, {'harness_id': 'pi%s[2J' % ESC, 'model': 'm%s' % ESC, 'brief': {}})
    assert cli.main(['resume', 'ses_1']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:868 resume prints Core's launch error raw "
                   "to stderr")
def test_resume_shows_a_terminal_launch_error_inert(monkeypatch, capsys):
    core(monkeypatch, {'harness_id': 'pi', 'model': None, 'brief': {},
                       'launch': {'error': 'no terminal%s[2J' % ESC}})
    assert cli.main(['resume', 'ses_1']) == 2
    assert ESC not in capsys.readouterr().err


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:841-844 sessions prints the model name raw "
                   "(cwd is cleaned, the model is not)")
def test_sessions_shows_a_model_name_inert(monkeypatch, capsys):
    rows = [{'id': 'ses_1', 'state': 'idle', 'harness_id': 'pi', 'model': 'm%s[2J' % ESC,
             'cwd': 'proj', 'handoff_from_session_id': None}]
    core(monkeypatch, {'sessions': rows})
    assert cli.main(['sessions']) == 0
    assert ESC not in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:768 automation show prints Core's JSON with "
                   "no redaction, so a secret in an automation's template reaches the terminal")
def test_automation_show_redacts_a_secret_in_the_template(monkeypatch, capsys):
    assert redact(SECRET) != SECRET
    core(monkeypatch, {'id': 'auto_1', 'template': {'prompt': 'use %s now' % SECRET}})
    assert cli.main(['automation', 'show', 'auto_1']) == 0
    assert SECRET not in capsys.readouterr().out


# --- wrong-type replies from Core ---------------------------------------------------------------

@pytest.mark.parametrize('reply', [[], {'state': 'RUNNING'}])
@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:496-502 `status <id>` hands any reply to "
                   "_say_mission, which indexes it; a reply that is not a mission crashes instead of "
                   "a refusal (wait checks _is_mission, status does not)")
def test_status_of_a_mission_with_a_reply_that_is_not_a_mission_is_refused(reply, monkeypatch, capsys):
    core(monkeypatch, reply)
    assert cli.main(['status', 'msn_1']) == 2


@pytest.mark.xfail(strict=True, reason="archeus/cli/main.py:901-906 `status` indexes Core's health reply; "
                   "a reply that is not an object crashes instead of 'did not answer'")
def test_status_with_a_health_reply_that_is_not_an_object_exits_two(monkeypatch, capsys):
    core(monkeypatch, [])
    assert cli.main(['status']) == 2


# --- the tray and the shell (gui.py) ------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:54 an approval's payload that is a list (truthy) "
                   "fails on .get; the tray must word it as a generic request")
def test_an_approval_whose_payload_is_not_an_object_is_worded_not_raised():
    said = gui.notice({'type': 'approval.requested', 'payload': ['plan']})
    assert said == 'A request waits for your decision'


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:203 notices indexes Core's events reply; a reply "
                   "that is not an object raises TypeError instead of the unchanged cursor with nothing said")
def test_a_notices_reply_that_is_not_an_object_leaves_the_cursor_and_says_nothing():
    shell = gui.Shell(INFO, Own(get=lambda path: ([], None)))
    assert shell.notices(5) == (5, [])


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:191 attention reads .get on Core's reply; a "
                   "reply that is not an object raises AttributeError, where the contract says None")
def test_attention_on_a_reply_that_is_not_an_object_is_none():
    shell = gui.Shell(INFO, Own(get=lambda path: ([], None)))
    assert shell.attention() is None


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:182 pause_all reads .get on Core's reply; a reply "
                   "that is not an object raises AttributeError instead of being said in words")
def test_pause_all_on_a_reply_that_is_not_an_object_is_said_in_words():
    shell = gui.Shell(INFO, Own(post=lambda path, body: []))
    assert isinstance(shell.pause_all(), str)


@pytest.mark.xfail(strict=True, reason="archeus/cli/gui.py:142 _credential reads .get on the redeem reply; "
                   "a reply that is not an object raises AttributeError instead of no credential")
def test_a_redeem_reply_that_is_not_an_object_gives_no_credential(monkeypatch):
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'T')

    def post(self, path, body):
        return {'code': 'C'} if path == endpoints.launch_code() else []

    monkeypatch.setattr(client.Core, 'post', post)
    assert gui._credential(INFO) is None
