"""T-2071 · probes for the Claude Code hook entry points with little or no coverage:
testfilter_hook.py (PreToolUse rewrite), testfilter_filter.py (failures-only filter),
logbash_hook.py (plain Bash log and its rotation), statusline_cli.py (entry script) and
hookrules.read_stdin_json.

Not repeated here: the stdin matrix of concise_hook and minimalcode_hook
(test_gaps27_cs_hook_stdin_a.py), the testfilter runner regex and rewrite shape
(test_gaps18_testfilter_hook_a.py), logbash rotation and the denial branch
(test_gaps18_logbash_hook_a.py and test_gaps27_cs_small_hooks_a.py).

Seams: sys.stdin is a TextIOWrapper or BytesIO over the payload, stdout is captured by capsys,
store.workdir is pointed at tmp_path, HOME and ARCHEUS_HOME are under tmp_path. The redactor
is the real archeus.core.redact.redact (not patched). Everything runs in process; no claude
process and no subprocess.
"""

import io
import json
import runpy
import sys

import pytest

from claude_sessions import hookrules, logbash_hook, store, testfilter_filter, testfilter_hook
from claude_sessions import statusline

BOM = b'\xef\xbb\xbf'
CLI = 'D:/archeus-worktrees/archeus-fyi3/claude_sessions/statusline_cli.py'


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


def _json(obj):
    return json.dumps(obj, ensure_ascii=False).encode('utf-8')


def _utf8(monkeypatch, data):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='utf-8'))


def _bash(command):
    return _json({'hook_event_name': 'PreToolUse', 'tool_name': 'Bash',
                  'tool_input': {'command': command}})


def _filter(monkeypatch, capsys, data):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding='utf-8'))
    assert testfilter_filter.main() == 0
    return capsys.readouterr().out


# ── testfilter_hook: input that must not be rewritten ────────

def test_a_utf16_payload_is_passed_through_untouched(monkeypatch, capsys):
    raw = b'\xff\xfe' + json.dumps({'tool_input': {'command': 'pytest -q'}}).encode('utf-16-le')
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8',
                                                       errors='surrogateescape'))
    assert testfilter_hook.main() == 0
    assert capsys.readouterr().out == ''


def test_invalid_utf8_in_the_payload_is_passed_through(monkeypatch, capsys):
    _utf8(monkeypatch, b'{"tool_input": {"command": "pytest \xff\xfe"}}')
    assert testfilter_hook.main() == 0
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('command', [1, ['pytest'], True, {'pytest': 1}])
def test_a_non_string_command_is_passed_through(monkeypatch, capsys, command):
    _utf8(monkeypatch, _json({'tool_input': {'command': command}}))
    assert testfilter_hook.main() == 0
    assert capsys.readouterr().out == ''


def test_a_huge_runner_command_is_rewritten_once_into_one_json_line(monkeypatch, capsys):
    command = 'pytest -q ' + 'tests/' + 'a' * 1_000_000
    _utf8(monkeypatch, _bash(command))
    assert testfilter_hook.main() == 0
    out = capsys.readouterr().out
    assert out.count('\n') == 1
    rewritten = json.loads(out)['hookSpecificOutput']['updatedInput']['command']
    assert rewritten.count('# archeus-testfilter') == 1
    assert rewritten.startswith('set -o pipefail; pytest -q tests/')


# ── testfilter_filter: a failing run must keep its failures ──

def test_invalid_utf8_failure_line_is_kept(monkeypatch, capsys):
    lines = [b'FAILED tests/x.py::bad \xff boom'] + [b'tests/a.py::t PASSED'] * 15
    out = _filter(monkeypatch, capsys, b'\n'.join(lines) + b'\n')
    assert 'FAILED tests/x.py::bad' in out


@pytest.mark.xfail(strict=True, reason=(
    "testfilter_filter.py:38 `kept = kept[-MAX_LINES:]` keeps the LAST 400 failure lines, so the "
    "first failures of a long run are dropped, and :43 counts them as 'passing/noise' suppressed"))
def test_a_flood_of_failures_keeps_its_first_failure(monkeypatch, capsys):
    lines = ['FAILED tests/x.py::t%d - boom' % i for i in range(500)] + ['1 failed']
    out = _filter(monkeypatch, capsys, ('\n'.join(lines) + '\n').encode('utf-8'))
    assert 'FAILED tests/x.py::t0 - boom' in out


@pytest.mark.xfail(strict=True, reason=(
    "testfilter_filter.py:27 decodes utf-8-sig with errors='replace', so a UTF-16 stream keeps "
    "its NUL bytes between letters; the _FAIL pattern at :13-15 never matches 'FAILED' and the "
    "failure line is dropped as noise"))
def test_a_utf16_failure_stream_keeps_its_failure_line(monkeypatch, capsys):
    body = (['collected 25 items', 'FAILED tests/x.py::t_bad - boom']
            + ['tests/x.py::t%d PASSED' % i for i in range(22)] + ['1 failed, 22 passed'])
    raw = b'\xff\xfe' + ('\r\n'.join(body) + '\r\n').encode('utf-16-le')
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))
    assert testfilter_filter.main() == 0
    out = capsys.readouterr().out
    assert 'FAILED tests/x.py::t_bad' in out.replace('\x00', '')


@pytest.mark.xfail(strict=True, reason=(
    "testfilter_filter.py:18 `_PASS` matches the word 'ok' in a TAP 'not ok N' line, and it is "
    "tested before the failure patterns, so a failing TAP test (npm test running node --test) "
    "is dropped as a pass line"))
def test_a_tap_not_ok_line_is_kept(monkeypatch, capsys):
    body = (['TAP version 13', '1..30']
            + ['ok %d - case %d' % (i, i) for i in range(1, 7)]
            + ['not ok 7 - the parser breaks on a BOM']
            + ['ok %d - case %d' % (i, i) for i in range(8, 31)] + ['# fail 1'])
    out = _filter(monkeypatch, capsys, ('\n'.join(body) + '\n').encode('utf-8'))
    assert 'not ok 7 - the parser breaks on a BOM' in out


# ── logbash_hook: the plain branch ───────────────────────────

@pytest.fixture
def bash_log(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'workdir', lambda cwd: str(tmp_path))
    return tmp_path / 'bash-log.txt'


def test_a_nul_in_the_cwd_writes_nothing_and_exits_zero(tmp_path, monkeypatch, capsys):
    _utf8(monkeypatch, _json({'cwd': str(tmp_path / 'proj') + '\x00/escape',
                              'tool_input': {'command': 'pytest -q'}}))
    assert logbash_hook.main() == 0
    assert not (tmp_path / 'escape').exists()
    assert capsys.readouterr().out == ''


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/redact.py:97 the scoped sshpass rule takes a value that starts with a quote "
    "as a bare word: `(?P<v0>(?![\\-\\s])[^\\s\"'\\\\]+)` cannot start on the ', so a quoted "
    "password with a space is logged in clear by logbash_hook.py:80"))
def test_a_quoted_sshpass_password_is_redacted_before_it_is_logged(bash_log, monkeypatch):
    _utf8(monkeypatch, _bash("sshpass -p 'correct horse battery' ssh app@example.com"))
    assert logbash_hook.main() == 0
    text = bash_log.read_text(encoding='utf-8')
    assert 'correct horse' not in text
    assert '[redacted]' in text


@pytest.mark.xfail(strict=True, reason=(
    "logbash_hook.py:80 writes redact(cmd) raw: an escape character in the command reaches "
    "bash-log.txt, where a terminal that prints the log runs it"))
def test_an_escape_character_in_a_command_is_not_logged_raw(bash_log, monkeypatch):
    _utf8(monkeypatch, _bash('echo hi\x1b[2J'))
    assert logbash_hook.main() == 0
    assert '\x1b' not in bash_log.read_text(encoding='utf-8')


# ── logbash_hook: rotation ───────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "logbash_hook.py:106-107 truncates the log with open(path, 'wb') before the tail is written; "
    "when that write fails (disk full) the log is left empty, and the except at :108 hides it"))
def test_a_failed_rotation_write_keeps_the_existing_log(tmp_path, monkeypatch):
    path = tmp_path / 'bash-log.txt'
    original = b''.join(b'pytest -q case %06d\n' % i for i in range(5000))
    assert len(original) > logbash_hook._MAX_BYTES
    path.write_bytes(original)
    real_open = open

    class _FullDisk:
        def __init__(self, f):
            self._f = f

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._f.close()
            return False

        def write(self, data):
            raise OSError(28, 'No space left on device')

    def fake_open(file, mode='r', *args, **kwargs):
        if mode == 'wb':
            return _FullDisk(real_open(file, mode))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(logbash_hook, 'open', fake_open, raising=False)
    logbash_hook._rotate(str(path))
    assert path.read_bytes() == original


def test_a_single_huge_command_leaves_the_log_under_its_cap(bash_log, monkeypatch):
    _utf8(monkeypatch, _bash('echo ' + 'x' * 300_000))
    assert logbash_hook.main() == 0
    assert bash_log.stat().st_size <= logbash_hook._MAX_BYTES


# ── hookrules.read_stdin_json ────────────────────────────────

def test_read_stdin_json_drops_one_bom_and_parses_the_object():
    stream = io.TextIOWrapper(io.BytesIO(BOM + _json({'cwd': '/p'})), encoding='utf-8')
    assert hookrules.read_stdin_json(stream) == {'cwd': '/p'}


def test_read_stdin_json_raises_on_utf16_so_callers_can_pass_through():
    raw = b'\xff\xfe' + json.dumps({'a': 1}).encode('utf-16-le')
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    with pytest.raises(ValueError):
        hookrules.read_stdin_json(stream)


# ── statusline_cli: the entry script ─────────────────────────

def _run_cli(monkeypatch, argv):
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.setattr(sys, 'argv', ['statusline_cli.py'] + argv)
    try:
        runpy.run_path(CLI, run_name='__main__')
        return 0
    except SystemExit as e:
        return e.code
    except Exception as e:
        return 'raised %s' % type(e).__name__


def test_the_entry_passes_its_argv_to_the_statusline_main(monkeypatch):
    seen = []
    monkeypatch.setattr(statusline, 'main', lambda argv: seen.append(list(argv)) or 0)
    assert _run_cli(monkeypatch, ['--x', 'y']) in (0, None)
    assert seen == [['--x', 'y']]


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/statusline_cli.py:32 `sys.exit(main(...))` has no guard, unlike the other "
    "hook entries: an exception from statusline.main exits 1 with a traceback, which Claude Code "
    "shows as an empty statusline (premise: statusline.main can raise; it is documented not to)"))
def test_the_entry_exits_zero_when_the_statusline_itself_raises(monkeypatch):
    def boom(argv):
        raise RuntimeError('unexpected payload shape')
    monkeypatch.setattr(statusline, 'main', boom)
    assert _run_cli(monkeypatch, []) in (0, None)
