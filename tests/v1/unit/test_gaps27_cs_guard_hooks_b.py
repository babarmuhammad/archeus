"""T-2131 (P20): probes for the PreToolUse guard and the test-output hooks.

Targets: claude_sessions/guard_hook.py, hookrules.py, testfilter_hook.py,
testfilter_filter.py, recall_hook.py, minimalcode_hook.py, concise_hook.py, and the
block-* templates in hooks.py that the guard runs (matched through hooks.TEMPLATES).

Already pinned elsewhere, not repeated here:
  literal regex matcher, BOM, locale codepage, non-object stdin, rm-rf flag-order variant,
  short force-push flag (test_gaps27_cs_guard_deny_a.py, test_gaps27_cs_context_inject_models_b.py);
  runner regex, rewrite shape, compound pass-through (test_gaps18_testfilter_hook_a.py);
  filter basics, UTF-16, TAP, invalid UTF-8 (test_gaps27_cs_small_hooks_b.py, test_tui_hooks.py);
  stdin matrix of every hook (test_gaps27_cs_context_hooks_b.py, test_gaps27_cs_hook_stdin_a.py);
  invalid regex has no block claim (test_gaps6_claude_sessions_guard_hook.py).
  Reporting only, pinned by a sibling: a non-dict tool_input (for example a string holding the
  dangerous text) is allowed, test_gaps27_cs_context_inject_models_b.py:86 (bad stdin list).

Probes
 1. hooks.py:190          block-rm-rf misses long-form and mixed long/short recursive or force flags
                          (STRICT XFAIL)
 2. hooks.py:190          block-rm-rf misses PowerShell cmdlet names and upper-case flags, since the
                          pattern is case-sensitive (STRICT XFAIL)
 3. hooks.py:201          block-force-push misses combined short flags such as -fu (STRICT XFAIL)
 4. testfilter_filter.py:35-38  a traceback line inside the FAILURES section that mentions a
                          pass-word (ok, pass) is dropped before the section rule can keep it (STRICT XFAIL)
 5. testfilter_hook.py:54 a trailing shell comment in the command swallows the appended filter
                          pipe, so the output is not filtered and the hook still claims it did (STRICT XFAIL)
 6. hooks.py:190          block-rm-rf blocks a line continuation before the flags, tab separators,
                          extra spaces, sh -c wrappers, path-prefixed names and split flags (pass)
 7. hooks.py:190          block-rm-rf does not fire on words that merely contain rm, or on rm without a
                          recursive flag (pass)
 8. hooks.py:201          block-force-push does not fire on ordinary pushes or on -u / -f inside a branch name (pass)
 9. hooks.py:207-217     block-sudo and block-curl use word boundaries: visudo and scurl pass, sudo and
                          curl.exe are blocked (pass)
10. testfilter_filter.py:18     coloured PASSED lines before the tail are dropped; the \b miss after an
                          ANSI escape is harmless outside a FAILURES section (pass)
11. testfilter_filter.py:21-47  ANSI-coloured FAILED and AssertionError lines are kept (pass)
12. testfilter_filter.py:37-38  a plain body line inside the FAILURES section is kept (pass)
13. testfilter_filter.py:28     a CRLF stream yields the failure line with no carriage return (pass)
14. testfilter_filter.py:26-28  an empty stdin exits 0 and writes only a newline (pass)

Seams: guard_hook.sys and the stdin of the filters are replaced in process; stdout is captured
by capsys. HOME, USERPROFILE and CLAUDE_CONFIG_DIR point under tmp_path. Dangerous command
samples are assembled from fragments and passed only as text to the matcher; nothing is run,
no subprocess, no network.
"""

import io
import json
import re
import sys
from types import SimpleNamespace

import pytest

from claude_sessions import guard_hook, hooks, testfilter_filter, testfilter_hook

RM = 'r' + 'm'
REMOVE_ITEM = 'Remove' + '-Item'
ESC = '\x1b['
FAILURE_TAIL = ['tests/a.py::t%d PASSED' % i for i in range(12)] + ['1 failed, 12 passed']


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


@pytest.fixture
def guard(monkeypatch):
    streams = SimpleNamespace(argv=[], stdin=io.StringIO(''), stdout=io.StringIO(),
                              stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', streams)
    return streams


def _template(name):
    command = hooks.TEMPLATES[name]['entry']['hooks'][0]['command']
    return re.search(r' command "([^"]*)"', command).group(1)


def _block(streams, pattern, command):
    """Run the guard with the template pattern against one Bash command string."""
    streams.argv = ['guard_hook.py', 'command', pattern, 'blocked']
    raw = json.dumps({'tool_input': {'command': command}}).encode('utf-8')
    streams.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    return guard_hook.main()


def _filter(monkeypatch, capsys, raw):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))
    assert testfilter_filter.main() == 0
    return capsys.readouterr().out


def _lines(*lines):
    return ('\n'.join(lines) + '\n').encode('utf-8')


# ── strict xfails: guard templates ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:190 block-rm-rf: the flag lookaheads need \\s-\\w*r and \\s-\\w*f, so long flags '
    '(--recursive, --force) never match and a mixed long/short form slips through'))
@pytest.mark.parametrize('command', [
    RM + ' --recursive --force build/',
    RM + ' -r --force build/',
    RM + ' --recursive -f build/',
])
def test_block_rm_rf_blocks_long_form_recursive_and_force_flags(guard, command):
    assert _block(guard, _template('block-rm-rf'), command) == 2


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:190 block-rm-rf: the pattern is case-sensitive and only knows the POSIX name, '
    'so PowerShell Remove-Item with -Recurse -Force and upper-case flags are allowed'))
@pytest.mark.parametrize('command', [
    REMOVE_ITEM + ' -Recurse -Force build/',
    RM + ' -R -f build/',
    RM + ' -Rf build/',
])
def test_block_rm_rf_blocks_powershell_and_upper_case_forms(guard, command):
    assert _block(guard, _template('block-rm-rf'), command) == 2


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:201 block-force-push: push.*(--force|\\s-f\\b) needs a word boundary after f, '
    'so the combined short flag -fu (force plus set-upstream) is allowed'))
def test_block_force_push_blocks_combined_short_flags(guard):
    assert _block(guard, _template('block-force-push'), 'git push -fu origin main') == 2


# ── strict xfails: test-output filter and rewrite ────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    'testfilter_filter.py:35-38 the pass pattern is checked before the in-section rule, so a '
    'traceback body line that mentions ok or pass is dropped from the failure section'))
def test_failure_section_body_line_with_a_pass_word_is_kept(monkeypatch, capsys):
    body = ['=================================== FAILURES ===================================',
            '___________________________________ test_resp ___________________________________',
            '    def test_resp():',
            '>       assert resp.ok is True',
            'E       assert False is True',
            'E   AssertionError: boom']
    out = _filter(monkeypatch, capsys, _lines(*(body + FAILURE_TAIL)))
    assert 'assert resp.ok is True' in out


def test_coloured_pass_lines_before_the_tail_are_dropped(monkeypatch, capsys):
    # testfilter_filter.py:18 misses coloured PASSED (no \b after the escape), but outside a
    # FAILURES section the default branch still drops the line, so the result is the same
    coloured = ['tests/a.py::t%d ' % i + ESC + '32mPASSED' + ESC + '0m' for i in range(40)]
    out = _filter(monkeypatch, capsys, _lines(*(coloured + ['1 failed, 40 passed'])))
    assert 'tests/a.py::t0 ' not in out
    assert out.count('PASSED') == 9


@pytest.mark.xfail(strict=True, reason=(
    'testfilter_hook.py:54 the appended pipe follows the user command directly, so a trailing '
    'shell comment in the command turns the filter into a comment and nothing is filtered'))
def test_trailing_comment_does_not_swallow_the_filter_pipe(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(
        {'tool_input': {'command': 'pytest -q  # run unit tests'}})))
    assert testfilter_hook.main() == 0
    rewritten = json.loads(capsys.readouterr().out)['hookSpecificOutput']['updatedInput']['command']
    comment_start = rewritten.index('#')
    assert '2>&1 |' in rewritten[:comment_start]


# ── passing pins: guard templates ────────────────────────────────────────────

def test_block_rm_rf_blocks_a_line_continuation_before_the_flags(guard):
    # the \s in the flag lookahead matches the newline of the continuation
    command = RM + ' \\' + '\n' + '-rf build/'
    assert _block(guard, _template('block-rm-rf'), command) == 2


@pytest.mark.parametrize('command', [
    RM + '\t-rf build/',
    RM + '   -rf    build/',
    'sh -c "' + RM + ' -rf build/"',
    '/bin/' + RM + ' -rf build/',
    RM + ' -r build/ -f',
    RM + ' -f -r build/',
])
def test_block_rm_rf_blocks_tabs_wrappers_path_prefix_and_split_flags(guard, command):
    assert _block(guard, _template('block-rm-rf'), command) == 2


@pytest.mark.parametrize('command', [
    'format -r -f notes',
    'perm -rf x',
    RM + ' -i -f notes.txt',
    RM + ' README.md',
])
def test_block_rm_rf_does_not_fire_on_words_that_contain_rm_or_non_recursive_rm(guard, command):
    assert _block(guard, _template('block-rm-rf'), command) == 0


@pytest.mark.parametrize('command', [
    'git push origin main',
    'git push -u origin feature-f',
    'git push --set-upstream origin main',
])
def test_block_force_push_leaves_ordinary_pushes_alone(guard, command):
    assert _block(guard, _template('block-force-push'), command) == 0


@pytest.mark.parametrize('name, command, code', [
    ('block-sudo', 'sudo -l', 2),
    ('block-sudo', 'visudo', 0),
    ('block-curl', 'curl.exe -o out', 2),
    ('block-curl', 'scurl x', 0),
])
def test_sudo_and_curl_templates_use_word_boundaries(guard, name, command, code):
    assert _block(guard, _template(name), command) == code


# ── passing pins: test-output filter ─────────────────────────────────────────

def test_ansi_coloured_failure_lines_are_kept(monkeypatch, capsys):
    lines = [ESC + '31mFAILED tests/x.py::bad' + ESC + '0m',
             ESC + '31mE       AssertionError' + ESC + '0m'] + FAILURE_TAIL
    out = _filter(monkeypatch, capsys, _lines(*lines))
    assert 'FAILED tests/x.py::bad' in out
    assert 'AssertionError' in out


def test_plain_body_line_inside_the_failure_section_is_kept(monkeypatch, capsys):
    body = ['=================================== FAILURES ===================================',
            '    def test_resp():',
            '        raise ValueError(raw)']
    out = _filter(monkeypatch, capsys, _lines(*(body + FAILURE_TAIL)))
    assert 'def test_resp' in out
    assert 'raise ValueError(raw)' in out


def test_crlf_stream_yields_failure_lines_without_carriage_returns(monkeypatch, capsys):
    raw = ('collected 13 items\r\nFAILED tests/x.py::bad - boom\r\n'
           + '\r\n'.join(FAILURE_TAIL) + '\r\n').encode('utf-8')
    out = _filter(monkeypatch, capsys, raw)
    assert 'FAILED tests/x.py::bad - boom' in out
    assert '\r' not in out


def test_empty_stdin_exits_zero_and_writes_only_a_newline(monkeypatch, capsys):
    out = _filter(monkeypatch, capsys, b'')
    assert out == '\n'
