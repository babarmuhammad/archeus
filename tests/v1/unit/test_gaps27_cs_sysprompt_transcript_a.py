"""T-1999 (Haiku probe, round 2): claude_sessions system_prompt.py, transcript.py,
term.py, gui_html.py and the claude_md.py block scanner, where the existing suites
pin nothing.

Strict xfails are source defects, each re-checked against the source path and the
fake seam before it was kept. Pinned behaviour is left alone: the non-UTF-8 base
bytes dropped by system_prompt.merged_system_prompt (test_gaps21_system_prompt_a),
and the Escape-then-letter key loss (test_gaps13_term_a) are reported, not xfailed.

Everything runs under tmp_path. The editor, the pager, the session stats and the
console code page are faked; no process, socket or real home is touched.
"""

import builtins
import ctypes
import json
import os
from types import SimpleNamespace

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import gui_html
from claude_sessions import stats as stats_mod
from claude_sessions import system_prompt as sp
from claude_sessions import term
from claude_sessions import transcript as tr
from claude_sessions import ui
from claude_sessions.config import _AUTOGEN_START as AS, _AUTOGEN_END as AE

BOM = '﻿'


def _read(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _count(text, marker):
    return sum(1 for ln in text.split('\n') if ln.strip() == marker)


def _jsonl(path, rows):
    with open(path, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write((r if isinstance(r, str) else json.dumps(r)) + '\n')
    return str(path)


def _user(text):
    return {'type': 'user', 'message': {'role': 'user', 'content': text},
            'timestamp': '2026-01-01T00:00:00Z'}


def _viewer(monkeypatch, jsonl, stats, keys):
    """Point the transcript viewer at one jsonl and a scripted pager."""
    monkeypatch.setattr(tr.store, 'transcript_path', lambda folder, sid: jsonl)
    monkeypatch.setattr(stats_mod, 'get_session_stats_cached', lambda p: stats)
    monkeypatch.setattr(tr, 'load_name', lambda folder, sid: 'Plan')
    monkeypatch.setattr(tr, 'open_in_editor', lambda p: True)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    seen = {'lines': None, 'headers': []}
    script = iter(keys)

    def fake_pager(crumbs, lines, hint='', header_lines=None, **k):
        seen['lines'] = lines
        if header_lines:
            seen['headers'].append(header_lines)
        return next(script)

    monkeypatch.setattr(ui, 'pager', fake_pager)
    return seen


# ── CLAUDE.md block scanner ───────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="claude_md.py:64 closing-fence branch of _markers "
                   "discards held markers, so a forgotten user fence opener paired with "
                   "the AUTOGEN block's own ``` loses its START and every refresh appends a copy. "
                   "Promoting the held START at the close fixes it but makes a lone START in a "
                   "closed example fence plus a stray END in prose span the user's prose "
                   "(block_span returns (8, 45) over USER PROSE): owner decision needed")
def test_unclosed_user_fence_above_a_block_does_not_duplicate_it(tmp_path):
    """claude_md.py:64 (the closing-fence branch of _markers) throws away the
    markers it held. A forgotten fence opener in the user's prose is closed by the
    first ``` of the AUTOGEN block that follows, so the block's START is lost and
    every refresh appends another copy. The docstring at claude_md.py:47-51 says a
    forgotten closing line above a real block must not do this."""
    path = str(tmp_path / 'CLAUDE.md')
    _write(path, '# p\n\n```bash\nmake test\n\nAFTER PROSE\n')
    section = f'{AS}\nbody\n```\nlog\n```\n{AE}\n'
    for _ in range(3):
        ok, _old, _new = cm.upsert_block(str(tmp_path), AS, AE, section)
        assert ok
    out = _read(path)
    assert _count(out, AS) == 1 and _count(out, AE) == 1
    assert cm.well_formed(out, AS, AE)
    assert 'AFTER PROSE' in out


def test_a_bom_file_keeps_its_bom_and_one_block_across_rewrites(tmp_path):
    path = str(tmp_path / 'CLAUDE.md')
    _write(path, BOM + f'# p\n\nUSER\n{AS}\nold\n{AE}\n\ntail\n')
    for body in ('new', 'newer'):
        ok, _old, _new = cm.upsert_block(str(tmp_path), AS, AE, f'{AS}\n{body}\n{AE}\n')
        assert ok
    with open(path, 'rb') as f:
        raw = f.read()
    assert raw.startswith(BOM.encode('utf-8'))
    out = raw.decode('utf-8')
    assert _count(out, AS) == 1 and _count(out, AE) == 1
    assert 'newer' in out and '\nold\n' not in out
    assert 'USER' in out and 'tail' in out


def test_a_marker_inside_a_closed_user_fence_is_prose_and_the_real_block_is_replaced(tmp_path):
    path = str(tmp_path / 'CLAUDE.md')
    example = f'HOW TO:\n```md\n{AS}\nexample body\n{AE}\n```\n'
    _write(path, '# p\n\n' + example + f'\n{AS}\nold\n{AE}\n\nTAIL\n')
    ok, _old, _new = cm.upsert_block(str(tmp_path), AS, AE, f'{AS}\nnew\n{AE}\n')
    assert ok
    out = _read(path)
    assert example in out
    assert 'old' not in out and 'new' in out and 'TAIL' in out


# ── system prompt file writes ─────────────────────────────────────────────────

class _TornWriter:
    """Accepts a few characters, then fails the way a full disk does."""

    def __init__(self, f):
        self._f = f

    def write(self, s):
        self._f.write(s[:4])
        self._f.flush()
        raise OSError(28, 'disk full')

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()
        return False

    def __getattr__(self, name):
        return getattr(self._f, name)


@pytest.mark.xfail(strict=True, reason="system_prompt.py:21-22 merged prompt written with a "
                   "plain open(,'w') instead of write_atomic; a failed write truncates the "
                   "file --append-system-prompt-file reads at launch. Not fixed: write_atomic returns "
                   "False instead of raising and writes via os.open, so it conflicts with "
                   "test_gaps7_claude_sessions_system_prompt.py:143 and "
                   "test_gaps3_claude_sessions_system_prompt.py:555 (both pin a raised OSError "
                   "through the fake builtins open); this probe's torn open() fake also cannot "
                   "see write_atomic's os.open. Owner decision needed")
def test_a_torn_merged_prompt_write_leaves_the_previous_file_intact(tmp_path, monkeypatch):
    """system_prompt.py:21-22 writes the merged prompt with a plain open(,'w'),
    not write_atomic. A failure partway through truncates the file that
    --append-system-prompt-file reads at launch."""
    base = tmp_path / 'system-prompt.txt'
    _write(str(base), 'BASE RULES\n')
    out = tmp_path / 'merged' / 'system-prompt.merged.txt'
    out.parent.mkdir()
    _write(str(out), 'OLD PROMPT')
    real_open = builtins.open

    def torn_open(path, mode='r', *a, **k):
        if os.path.abspath(str(path)) == os.path.abspath(str(out)) and 'w' in mode:
            return _TornWriter(real_open(path, mode, *a, **k))
        return real_open(path, mode, *a, **k)

    monkeypatch.setattr(builtins, 'open', torn_open)
    with pytest.raises(OSError):
        sp.merged_system_prompt(str(base), 'POINTER LINE', str(out))
    monkeypatch.setattr(builtins, 'open', real_open)
    assert _read(str(out)) == 'OLD PROMPT'


def test_merged_prompt_keeps_accented_utf8_text_byte_for_byte(tmp_path):
    base = tmp_path / 'system-prompt.txt'
    text = 'Rispondi sempre in italiano: perché è meglio, più chiaro.\n'
    base.write_bytes(text.encode('utf-8'))
    out = sp.merged_system_prompt(str(base), 'POINTER', str(tmp_path / 'm' / 'out.txt'))
    with open(out, encoding='utf-8') as f:
        assert f.read() == text.strip() + '\n\nPOINTER'


# ── transcript: parsing ───────────────────────────────────────────────────────

def test_malformed_and_wrong_type_rows_are_skipped_without_raising(tmp_path):
    rows = [
        '[1, 2]', '5', '"just a string"', 'null', '{not json',
        {'message': 'a plain string message', 'role': 'user'},
        {'message': {'role': 'assistant', 'content': 5}},
        {'role': ['unhashable'], 'content': 'x'},
        {'message': {'role': 'user', 'content': [{'type': 'text', 'text': 'ok'}]}},
        BOM + json.dumps({'message': {'role': 'user', 'content': 'bom ok'}}),
    ]
    p = _jsonl(tmp_path / 's.jsonl', rows)
    got = [m['text'] for m in tr.iter_transcript(p)]
    assert got == ['ok', 'bom ok']


def test_max_bytes_stops_the_read_before_a_huge_line(tmp_path):
    p = _jsonl(tmp_path / 's.jsonl', [_user('first'), _user('x' * 2_000_000)])
    assert [m['text'] for m in tr.iter_transcript(p, max_bytes=500)] == ['first']
    second = tr.iter_transcript(p)[1]['text']
    assert len(second) == 2_000_000


def test_page_says_more_only_when_a_message_follows(tmp_path):
    """transcript.py:84-85 sets more = len(out) >= limit. A file whose last
    message lands exactly on the limit reports a next page that is empty."""
    p = _jsonl(tmp_path / 's.jsonl', [_user('one'), _user('two')])
    first = tr.page(p, 0, 2)
    assert [m['text'] for m in first['messages']] == ['one', 'two']
    assert first['more'] is False
    assert tr.page(p, first['next_offset'], 2)['messages'] == []


def test_viewer_survives_a_wrong_type_timestamp_and_block_list(tmp_path, monkeypatch):
    rows = [
        {'message': {'role': 'user', 'content': [{'type': 'text', 'text': 'hello there'},
                                                  'not a block', 7]},
         'timestamp': {'epoch': 1}},
        {'message': {'role': 'assistant', 'content': 'reply'}, 'timestamp': 1234},
    ]
    p = _jsonl(tmp_path / 's.jsonl', rows)
    seen = _viewer(monkeypatch, p, {'count': 2}, keys=['q'])
    tr.view_transcript(str(tmp_path), 'sid', 'proj', str(tmp_path))
    text = '\n'.join(seen['lines'])
    assert 'hello there' in text and 'reply' in text


# ── transcript: escape bytes reaching output ──────────────────────────────────

def test_export_never_writes_escape_bytes_from_message_text(tmp_path, monkeypatch):
    """transcript.py:223 writes redact(m['text']) raw. The metadata and title are
    cleaned (test_gaps9_transcript_a pins that the export file has no escape
    bytes), but a message carrying an OSC 52 clipboard write goes into the .md
    untouched and fires when the file is printed."""
    p = _jsonl(tmp_path / 's.jsonl', [_user('run it\x1b]52;c;ZWNobw==\x07 now')])
    _viewer(monkeypatch, p, {}, keys=[])
    work = tmp_path / 'work'
    work.mkdir()
    ok, _msg = tr.export_transcript(str(tmp_path), 'sid', str(work))
    assert ok is True
    content = _read(str(work / os.listdir(work)[0]))
    assert '\x1b' not in content


def test_info_header_carries_no_escape_bytes_from_cwd_or_name(tmp_path, monkeypatch):
    """transcript.py:119 and :122 put the session name and the cwd from the
    transcript into the 'i' header lines unchanged. The viewer's message lines go
    through render.clean; this header does not. test_gaps9_transcript_a only pins
    the export header."""
    p = _jsonl(tmp_path / 's.jsonl', [_user('hi')])
    seen = _viewer(monkeypatch, p, {'cwd': '\x1b[2Jdir', 'count': 1}, keys=['i', 'q'])
    tr.view_transcript(str(tmp_path), 'sid', 'proj', str(tmp_path))
    assert seen['headers'], 'the info header was never shown'
    assert not any('\x1b[2J' in ln for h in seen['headers'] for ln in h)


# ── term: non-ASCII keys on Windows ───────────────────────────────────────────

def test_windows_non_ascii_byte_decodes_through_the_console_code_page(monkeypatch):
    monkeypatch.setattr(term, 'getch', lambda: b'\xe8')
    monkeypatch.setattr(ctypes, 'windll',
                        SimpleNamespace(kernel32=SimpleNamespace(GetConsoleCP=lambda: 1252)),
                        raising=False)
    assert term._decode_windows() == ('char', 'è')


# ── gui_html: the built page ──────────────────────────────────────────────────

def test_built_page_has_no_unfilled_placeholders_and_defines_the_escaper():
    assert '<!--CSS-->' not in gui_html.PAGE and '<!--JS-->' not in gui_html.PAGE
    assert 'function esc(' in gui_html.PAGE
    for entity in ('&amp;', '&lt;', '&gt;', '&quot;', '&#39;'):
        assert entity in gui_html.PAGE
