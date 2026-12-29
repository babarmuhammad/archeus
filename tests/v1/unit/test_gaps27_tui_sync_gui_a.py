"""T-1806: branches of archeus/cli/tui/sync.py and archeus/cli/gui.py that no
other test names: the connection banner table (sync.py:76-88), the words for
refusal codes with no detail (sync.py:140-151), the invalid_request field
form (sync.py:152-153), and gui.py's launcher steps: an empty or failed
launch code (gui.py:135-140), an empty redeem token (gui.py:141-142), the
pause-all key (gui.py:178) and the Core start command (gui.py:95-98).

Every seam is faked: Core.post is replaced on the class, the local token is
faked, the process spawner and the log path are faked. No socket is opened,
no process or browser is started, and the real home is never read."""

import re

import pytest

from archeus.cli import gui
from archeus.cli._api import endpoints
from archeus.cli.tui import client, sync
from archeus.infra import discovery
from claude_sessions import proc

PORT = 8123


@pytest.fixture
def posts(monkeypatch):
    seen, answers = [], {}

    def post(self, path, body):
        seen.append((path, body))
        out = answers[path]
        if isinstance(out, BaseException):
            raise out
        return out

    monkeypatch.setattr(client.Core, 'post', post)
    monkeypatch.setattr(discovery, 'read_local_token', lambda: 'local-token')
    return seen, answers


def test_the_banner_table_has_a_line_for_every_state_and_only_live_is_silent():
    """sync.py:76-88 (BANNER). Every connection state next_state can reach
    has a banner; 'live' is the one state with none (None, so the status line
    stays empty), and every other state says something non-empty."""
    states = {'connecting', 'live', 'reconnecting', 'resynced', 'offline',
              'unauthenticated', 'revoked'}
    assert set(sync.BANNER) == states
    assert sync.BANNER['live'] is None
    assert all(isinstance(v, str) and v for k, v in sync.BANNER.items() if k != 'live')


@pytest.mark.parametrize('code,wanted', [
    ('host_not_allowed', 'Only from the computer running Archeus.'),
    ('remote_host_required', 'Only through the configured remote connection to Archeus.'),
    ('queued_intent_refused', 'Archeus refused a command that was sent late. Nothing was changed.'),
    ('unauthenticated', 'This client is signed out.'),
    ('core_starting', 'Archeus is starting. Try again in a moment.'),
    ('busy', 'Archeus is busy. It will be retried once.'),
])
def test_refusal_codes_that_carry_no_detail_still_say_their_words(code, wanted):
    """sync.py:142-151 (explain). These refusals come with no detail, so the
    words are the only thing the user reads; each code must map to its own
    sentence, never the generic 'status code' fallback at sync.py:160."""
    assert sync.explain({'status': 403, 'code': code, 'detail': None}) == wanted


def test_invalid_request_names_the_field_then_the_reason():
    """sync.py:152-153 with a truthy field and reason: 'Invalid: <field> <why>'.
    The field prefix is added only when Core names one."""
    r = {'status': 400, 'code': 'invalid_request',
         'detail': {'field': 'title', 'why': 'too long'}}
    assert sync.explain(r) == 'Invalid: title too long'


def test_an_empty_launch_code_is_no_shell_and_no_redeem_is_sent(posts):
    """gui.py:135-138. A launch code answered empty or missing: `if code else {}`
    must skip the redeem, so no request carries an empty code and the shell
    holds no client."""
    seen, answers = posts
    for answer in ({}, {'code': ''}):
        seen.clear()
        answers[endpoints.launch_code()] = answer
        assert gui._credential({'port': PORT}) is None
        assert [p for p, _ in seen] == [endpoints.launch_code()]


def test_a_network_failure_on_the_launch_code_is_no_shell_and_no_redeem(posts):
    """gui.py:134-140. The launch-code request failing with status 0 (Core
    unreachable) ends the credential step with None; the redeem is never
    attempted, so no second request goes out to a Core that just failed."""
    seen, answers = posts
    answers[endpoints.launch_code()] = client.CoreError(0, 'network')
    assert gui._credential({'port': PORT}) is None
    assert [p for p, _ in seen] == [endpoints.launch_code()]


def test_a_redeem_that_returns_an_empty_token_is_no_client(posts):
    """gui.py:141-142. An empty token is treated as no token: the shell must
    not build a client that would send an empty bearer. The redeem body is
    the code, the desktop platform and the shell's name, and nothing more."""
    seen, answers = posts
    answers[endpoints.launch_code()] = {'code': 'CODE1'}
    answers[endpoints.launch_redeem()] = {'token': ''}
    assert gui._credential({'port': PORT}) is None
    assert seen[1] == (endpoints.launch_redeem(),
                       {'code': 'CODE1', 'platform': 'desktop', 'name': gui.SHELL_NAME})


def test_pause_all_sends_a_fresh_sixteen_byte_hex_key_each_time(posts):
    """gui.py:178. The pause-all key is os.urandom(16).hex(): 32 lowercase hex
    characters, new on every click. A repeated or short key would let Core
    treat a second click as a replay of the first."""
    seen, answers = posts
    answers[endpoints.pause_all()] = {'missions': []}
    shell = gui.Shell({'port': PORT}, client.Core(PORT, 'own-token'))
    assert shell.pause_all() == 'Nothing was running'
    assert shell.pause_all() == 'Nothing was running'
    first, second = (body['idempotency_key'] for _, body in seen)
    assert re.fullmatch(r'[0-9a-f]{32}', first)
    assert re.fullmatch(r'[0-9a-f]{32}', second)
    assert first != second


def test_start_core_runs_archeus_core_in_a_hidden_console_and_reports_the_refusal(monkeypatch):
    """gui.py:91-98. The child is `python -c 'import sys; from archeus.cli.main
    import main; sys.exit(main(["core"]))'`, started detached with a hidden
    console and the start log. When it cannot start, its own reason comes back
    unchanged. Spawner, interpreter and log are faked: nothing is spawned."""
    got = {}

    def spawn_detached(argv, **kw):
        got['argv'], got['kw'] = argv, kw
        return None, 'no such file'

    monkeypatch.setattr(proc, 'spawn_detached', spawn_detached)
    monkeypatch.setattr(proc, 'python_exe', lambda: 'PY')
    monkeypatch.setattr(gui, 'start_log', lambda: 'LOG')
    assert gui.start_core() == 'no such file'
    assert got['argv'][:2] == ['PY', '-c']
    assert 'from archeus.cli.main import main' in got['argv'][2]
    assert 'main(["core"])' in got['argv'][2]
    assert got['kw'] == {'hidden_console': True, 'log': 'LOG'}
