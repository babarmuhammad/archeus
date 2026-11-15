"""T-1954 · probes for the TUI-side modules with no gaps27 probe: ctxaudit.py, tour.py,
statusline_cli.py and testfilter_filter.py, plus the statusline and filter stdin paths they reach.

Source slice (worktree pv20-fyb8): claude_sessions/ctxaudit.py (:48-68 protect_section,
:237 SessionStart label, :283-307 audit_screen), statusline.py (:635-649 main),
statusline_cli.py (entry), testfilter_filter.py (:21-47 main and __main__), tour.py (text tables).

Seams: sys.stdin is a TextIOWrapper over bytes (utf-8 or cp1252, the Windows pipe case); sys.stdout
is a StringIO, or a cp1252 wrapper where the codepage is the point. hooks._load,
workspace._global_md_paths, mcp._mcp_ready and config.all_config_dirs are replaced; HOME,
USERPROFILE, CLAUDE_CONFIG_DIR and ARCHEUS_HOME point under tmp_path. Every entry point runs in
process; nothing spawns a process or opens a socket.

Strict xfails name the source line they fail on. Each one was checked with --runxfail to fail on
that line and not in a fixture.
"""

import importlib
import io
import json
import sys

import pytest

from claude_sessions import config as _cfg
from claude_sessions import (ctxaudit, hooks, mcp, render, statusline, testfilter_filter, tour, ui,
                             workspace)


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / '.claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(mcp, '_mcp_ready', False, raising=False)
    monkeypatch.setattr(_cfg, 'all_config_dirs', lambda: [])


def _project(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir(exist_ok=True)
    return proj


def _audit(tmp_path, settings=None):
    return ctxaudit.audit_items(str(_project(tmp_path)), str(tmp_path / 'folder'),
                                settings={} if settings is None else settings)


# ── ctxaudit ──────────────────────────────────────────────────

def test_keep_regions_tolerates_none_and_empty_text():
    assert ctxaudit.keep_regions(None) == 0
    assert ctxaudit.keep_regions('') == 0


def test_split_blocks_of_nothing_is_all_empty():
    out = ctxaudit.split_blocks('')
    assert set(out) == {'autogen', 'sessions', 'memory', 'agents', 'loop', 'manual'}
    assert all(v == '' for v in out.values())


def test_a_missing_claude_md_is_one_zero_row_with_a_warning(tmp_path):
    row = _audit(tmp_path)[0]
    assert row['label'] == 'CLAUDE.md' and row['tokens'] == 0
    assert any('missing' in w for w in row['warnings'])


def test_a_claude_md_path_that_is_a_directory_reads_as_missing(tmp_path):
    (_project(tmp_path) / 'CLAUDE.md').mkdir()
    row = _audit(tmp_path)[0]
    assert row['label'] == 'CLAUDE.md' and row['tokens'] == 0


def test_a_non_utf8_claude_md_is_audited_without_raising(tmp_path):
    (_project(tmp_path) / 'CLAUDE.md').write_bytes('# Notes\n\ncafé rule\n'.encode('cp1252'))
    labels = [i['label'] for i in _audit(tmp_path)]
    assert 'CLAUDE.md · manual content' in labels


def test_a_bom_prefixed_claude_md_still_yields_its_machine_blocks(tmp_path):
    text = ('﻿# Notes\n\n' + _cfg._AUTOGEN_START + '\nrepos\n' + _cfg._AUTOGEN_END
            + '\n\nmy rule\n')
    (_project(tmp_path) / 'CLAUDE.md').write_text(text, encoding='utf-8')
    labels = [i['label'] for i in _audit(tmp_path)]
    assert any('autogen' in lbl for lbl in labels)


def test_a_huge_claude_md_is_audited_in_one_pass(tmp_path):
    (_project(tmp_path) / 'CLAUDE.md').write_text('# Notes\n' + 'a line of prose\n' * 20000,
                                                  encoding='utf-8')
    row = _audit(tmp_path)[0]
    assert row['tokens'] > 50000
    assert any('lines' in w for w in row['warnings'])


def test_a_huge_session_cap_never_warns(tmp_path):
    text = ('# Notes\n' + _cfg._SESSIONS_START + '\n'
            + ''.join('- topic %d\n' % i for i in range(3)) + _cfg._SESSIONS_END + '\n')
    (_project(tmp_path) / 'CLAUDE.md').write_text(text, encoding='utf-8')
    row = [i for i in _audit(tmp_path, {'claude_md_sessions_cap': 10 ** 30})
           if 'session topics' in i['label']][0]
    assert row['warnings'] == []


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/ctxaudit.py:48 protect_section reads CLAUDE.md with errors='ignore' and "
    "ctxaudit.py:68 writes the result back as UTF-8, so a cp1252 byte is silently dropped from "
    "the user's file; sibling claude_md.py refuses to rewrite text it cannot decode"))
def test_protecting_a_cp1252_claude_md_keeps_its_non_utf8_bytes(tmp_path):
    p = _project(tmp_path) / 'CLAUDE.md'
    p.write_bytes('# Notes\n\ncafé rule\n'.encode('cp1252'))
    ctxaudit.protect_section(str(p), 'rule')
    assert b'caf\xe9' in p.read_bytes()


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/ctxaudit.py:237 builds the SessionStart label from the raw settings command "
    "and audit_screen (:294-295) draws it with no render.clean, so an escape sequence in the command "
    "reaches the terminal; accounts.py:108 and mcp.py:105 clean external names before drawing"))
def test_a_hook_command_with_an_escape_sequence_is_drawn_inert(tmp_path, monkeypatch):
    hostile = 'echo\x1b[2J hi'
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {
        'hooks': {'SessionStart': [{'hooks': [{'command': hostile}]}]}})
    frames = []
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(ui, 'wait_event', lambda *a, **k: ('esc',))
    _project(tmp_path)
    ctxaudit.audit_screen(str(tmp_path / 'proj'), str(tmp_path / 'folder'), 'proj')
    assert frames
    assert not any('\x1b[2J' in ln for frame in frames for ln in frame)


# ── statusline entry point (stdin is the seam) ────────────────

def _feed_statusline(monkeypatch, data, encoding='utf-8'):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding=encoding))
    out = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', out)
    assert statusline.main([]) == 0
    return out.getvalue()


def test_the_statusline_cli_entry_is_the_statusline_main(monkeypatch):
    monkeypatch.setattr(sys, 'path', list(sys.path))
    cli = importlib.import_module('claude_sessions.statusline_cli')
    assert cli.main is statusline.main


def test_an_empty_statusline_payload_draws_one_blank_line(monkeypatch):
    assert _feed_statusline(monkeypatch, b'') == '\n'


@pytest.mark.parametrize('raw', [b'[1, 2]', b'5', b'null', b'"text"'])
def test_a_json_scalar_or_array_on_stdin_draws_nothing(monkeypatch, raw):
    assert _feed_statusline(monkeypatch, raw) == '\n'


def test_a_huge_integer_reset_time_drops_only_the_clock(monkeypatch):
    raw = json.dumps({'rate_limits': {'five_hour': {'used_percentage': 40,
                                                    'resets_at': 10 ** 30}}}).encode()
    out = _feed_statusline(monkeypatch, raw)
    assert '5h 40%' in out and '→' not in out


def test_a_huge_context_percentage_clamps_to_full(monkeypatch):
    raw = json.dumps({'context_window': {'used_percentage': 1e308}}).encode()
    assert '100% ctx' in _feed_statusline(monkeypatch, raw)


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/statusline.py:642 reads stdin with sys.stdin.read() in the locale codepage "
    "and json.loads (:643) rejects the BOM; hookrules.py:40 read_stdin_json decodes the raw bytes "
    "as utf-8-sig, which takes the BOM off"))
def test_a_bom_prefixed_statusline_payload_still_draws_its_model(monkeypatch):
    raw = b'\xef\xbb\xbf' + json.dumps({'model': {'display_name': 'Opus'}}).encode()
    assert 'Opus' in _feed_statusline(monkeypatch, raw, encoding='cp1252')


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/statusline.py:642 reads stdin through the locale codepage (cp1252 on "
    "Windows), so UTF-8 bytes in a model name come out as mojibake; hookrules.py:40 reads the "
    "raw bytes as UTF-8"))
def test_a_non_ascii_statusline_payload_on_a_cp1252_stream_keeps_its_characters(monkeypatch):
    raw = json.dumps({'model': {'display_name': 'Café'}}, ensure_ascii=False).encode('utf-8')
    assert 'Café' in _feed_statusline(monkeypatch, raw, encoding='cp1252')


# ── testfilter_filter (stdin and stdout are the seams) ────────

def _feed_filter(monkeypatch, data, encoding='utf-8'):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(data), encoding=encoding))
    out = io.StringIO()
    monkeypatch.setattr(sys, 'stdout', out)
    assert testfilter_filter.main() == 0
    return out.getvalue()


def test_an_empty_test_run_prints_a_single_newline(monkeypatch):
    assert _feed_filter(monkeypatch, b'') == '\n'


def test_a_bom_prefixed_test_run_keeps_its_failure_line(monkeypatch):
    body = 'FAILED tests/test_a.py::test_one - boom\n' + 'ok line\n' * 15
    out = _feed_filter(monkeypatch, b'\xef\xbb\xbf' + body.encode('utf-8'))
    assert 'FAILED tests/test_a.py::test_one - boom' in out


def test_a_utf8_test_run_keeps_its_non_ascii_characters(monkeypatch):
    body = 'FAILED tests/x.py::t_ü - expected → got é\n' + 'ok\n' * 15
    out = _feed_filter(monkeypatch, body.encode('utf-8'))
    assert 'expected → got é' in out


def test_a_huge_passing_run_is_summarised_not_copied(monkeypatch):
    lines = (['FAILED tests/x.py::t_bad - boom']
             + ['tests/x.py::t%d PASSED' % i for i in range(50000)]
             + ['1 failed, 50000 passed'])
    out = _feed_filter(monkeypatch, ('\n'.join(lines) + '\n').encode('utf-8'))
    assert 'FAILED tests/x.py::t_bad' in out
    assert 'suppressed' in out
    assert len(out.splitlines()) <= 15


def test_a_failure_section_body_is_capped_at_the_line_limit(monkeypatch):
    lines = (['=== FAILURES ===', 'FAILED tests/x.py::t - boom']
             + ['frame %d' % i for i in range(600)]
             + ['tail %d' % i for i in range(10)])
    out = _feed_filter(monkeypatch, ('\n'.join(lines) + '\n').encode('utf-8'))
    frames = [ln for ln in out.splitlines() if ln.startswith('frame ')]
    assert len(frames) == testfilter_filter.MAX_LINES


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/testfilter_filter.py:22 sys.stdin.read() decodes the piped test run in the "
    "locale codepage; a UTF-8 right double quote (E2 80 9D) carries 0x9D, which cp1252 leaves "
    "undefined, so main() raises and __main__ (:43-47) swallows it with no output; "
    "hookrules.py:40 decodes raw stdin bytes as UTF-8"))
def test_a_utf8_test_run_read_through_a_cp1252_pipe_keeps_its_failure(monkeypatch):
    body = 'FAILED tests/x.py::t - said “no”\n' + 'ok\n' * 15
    out = _feed_filter(monkeypatch, body.encode('utf-8'), encoding='cp1252')
    assert 'FAILED tests/x.py::t' in out


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/testfilter_filter.py:39 writes the kept lines to stdout in the locale "
    "codepage with no reconfigure, so a non-cp1252 character such as U+2192 raises "
    "UnicodeEncodeError and the filter prints nothing; testfilter_hook.py:20 reconfigures stdout "
    "to utf-8 for the same pipe"))
def test_a_failure_line_with_a_non_cp1252_character_still_prints(monkeypatch):
    body = 'FAILED tests/x.py::t - expected → got 1\n' + 'ok\n' * 15
    monkeypatch.setattr(sys, 'stdin', io.StringIO(body))
    buf = io.BytesIO()
    monkeypatch.setattr(sys, 'stdout', io.TextIOWrapper(buf, encoding='cp1252'))
    testfilter_filter.main()
    sys.stdout.flush()
    assert b'FAILED' in buf.getvalue()


# ── tour ──────────────────────────────────────────────────────

def test_no_tour_text_carries_a_control_or_escape_character():
    for step in tour.SHORT + tour.LONG:
        for field in ('id', 'title', 'body', 'page', 'tab', 'key', 'docs'):
            value = step[field]
            assert isinstance(value, str)
            assert not any(ord(ch) < 32 or ord(ch) == 127 for ch in value), (step['id'], field)
