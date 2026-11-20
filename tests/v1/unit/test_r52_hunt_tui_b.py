"""fyq196 hunt probes for the TUI text layout: text_input, the transcript viewer
and the review findings. Each xfail is strict and names its source line; the
control tests pass and pin the behaviour that must not move.

Seams follow test_gaps27_cs_ui_widgets_a.py: term.kbhit / term.key_event replaced
by a scripted list, time.sleep raises once the script is spent, render_frame is
captured. No console, no subprocess, no home directory: paths live in tmp_path.
"""

import json
import os
import shutil
import time

import pytest

from claude_sessions import render, term, ui


class _ScriptEnd(Exception):
    pass


class _Keys:
    def __init__(self):
        self.events = []
        self.frames = []
        self.size = os.terminal_size((80, 24))

    def feed(self, *evs):
        self.events.extend(evs)

    def key_event(self):
        if not self.events:
            raise _ScriptEnd('key script exhausted')
        return self.events.pop(0)

    def sleep(self, secs):
        if secs > 0 and not self.events:
            raise _ScriptEnd('widget loop idles with the key script spent')


@pytest.fixture
def keys(monkeypatch, tmp_path):
    k = _Keys()
    monkeypatch.setattr(term, 'kbhit', lambda: bool(k.events))
    monkeypatch.setattr(term, 'key_event', k.key_event)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, '_size_changed', lambda: False)
    monkeypatch.setattr(ui, '_pushback', [])
    monkeypatch.setattr(time, 'sleep', k.sleep)
    monkeypatch.setattr(shutil, 'get_terminal_size', lambda *a, **kw: k.size)
    monkeypatch.setattr(render, 'render_frame', k.frames.append)
    monkeypatch.setattr(render, 'invalidate', lambda: None)
    monkeypatch.chdir(tmp_path)
    return k


def _typed(text):
    return [('char', c) for c in text]


# ── text_input: the input row is not clipped to the frame ────

def test_text_input_long_value_fits_the_frame_width(keys):
    keys.feed(('enter',))
    ui.text_input('Trusted infrastructure:', default='x' * 200)
    frame = [render.strip_ansi(ln) for ln in keys.frames[-1]]
    widest = max(render.disp_width(ln) for ln in frame)
    assert widest <= render.content_width(), (
        f'widest frame row is {widest} columns in a {render.content_width()}-column frame')
    # the caret and the last typed character stay on screen (a head-only trunc would not)
    rows = [ln for ln in frame if '▌' in ln]
    assert rows and rows[0].rstrip().endswith('x▌'), rows


def test_text_input_short_value_is_drawn_whole(keys):
    keys.feed(*_typed('abc'), ('enter',))
    assert ui.text_input('Name?') == 'abc'
    assert any('abc▌' in render.strip_ansi(ln) for ln in keys.frames[-1])


# ── transcript: wide text is wrapped to the column budget ────

def _write_user_line(path, text):
    obj = {'type': 'user', 'message': {'role': 'user', 'content': [
        {'type': 'text', 'text': text}]}, 'timestamp': '2026-11-20T10:00:00Z'}
    path.write_text(json.dumps(obj, ensure_ascii=False) + '\n', encoding='utf-8')


def _captured_transcript(monkeypatch, tmp_path, text):
    from claude_sessions import stats, transcript
    jsonl = tmp_path / 'sid.jsonl'
    _write_user_line(jsonl, text)
    lines = []
    monkeypatch.setattr(transcript.store, 'transcript_path', lambda folder, sid: str(jsonl))
    monkeypatch.setattr(transcript, 'load_name', lambda folder, sid: '')
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda p: {})
    monkeypatch.setattr(ui, 'pager', lambda crumbs, body, **kw: lines.extend(body))
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    transcript.view_transcript(str(tmp_path), 'sid', 'proj', str(tmp_path))
    return lines


def test_transcript_wide_text_wraps_within_the_column_budget(monkeypatch, tmp_path):
    lines = _captured_transcript(monkeypatch, tmp_path, '日本語のテキスト' * 20)
    budget = max(40, render.content_width() - 6)
    widest = max(render.disp_width(ln) for ln in lines)
    assert widest <= budget, f'wrapped line is {widest} columns in a {budget}-column budget'


def test_transcript_ascii_text_still_wraps_on_word_boundaries(monkeypatch, tmp_path):
    text = ' '.join(['word'] * 60)
    lines = _captured_transcript(monkeypatch, tmp_path, text)
    body = [ln for ln in lines if ln.strip() and not ln.startswith('\x1b') and '▸' not in ln]
    assert all(ln == ln.rstrip() and not ln.endswith('wor') for ln in body)
    assert all(render.disp_width(ln) <= 74 for ln in body)


# ── review: a finding's summary and detail stay readable in the pager ──

def _finding_result(detail):
    return {'findings': [{'file': 'a.py', 'line': 3, 'severity': 'high',
                          'category': 'bug', 'confidence': 95,
                          'summary': 'short summary', 'detail': detail}],
            'empty': False, 'raw_count': 1, 'min': 80}


def test_review_long_detail_is_not_cut_off_in_the_pager(monkeypatch):
    from claude_sessions import review
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    tail = 'the fix is to close the handle before returning from the loop'
    detail = ('the handle opened on each pass is never closed, so every loop '
              'iteration leaks one descriptor. ' + tail + '.')
    rows = [render.fit('  ' + ln, render.content_width())
            for ln in review.render_lines(_finding_result(detail))]
    shown = ' '.join(' '.join(render.strip_ansi(r) for r in rows).split())
    assert tail in shown, 'the end of the detail is missing from the pager'


def test_review_short_finding_renders_on_one_line_each(monkeypatch):
    from claude_sessions import review
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    lines = review.render_lines(_finding_result('fix it'))
    assert any('fix it' in render.strip_ansi(ln) for ln in lines)
    assert all(render.disp_width(render.strip_ansi(ln)) <= 76 for ln in lines)


def test_wrap_of_mixed_prose_breaks_only_between_words():
    text = 'Reviewer notes — the café team ships 🚀 every week, so check the wrap now'
    lines = render.wrap(text, 24)
    assert all(render.disp_width(ln) <= 24 for ln in lines), lines
    assert ' '.join(lines).split() == text.split(), lines


def test_wrap_counts_a_zero_width_mark_beside_a_wide_glyph():
    text = ('中́ ab ') * 20
    lines = render.wrap(text, 10)
    assert all(render.disp_width(ln) <= 10 for ln in lines), lines


def test_wrap_keeps_indent_and_inner_spacing_of_wide_lines():
    assert render.wrap('    - ✅ done', 74) == ['    - ✅ done']
    assert render.wrap('x = 1    # 日本', 74) == ['x = 1    # 日本']


def test_wrap_breaks_at_an_exact_fit_space_and_drops_the_spaces_after_it():
    assert render.wrap('日本 ab  cd', 7) == ['日本 ab', 'cd']
    assert render.wrap('日本 ab cd', 7) == ['日本 ab', 'cd']


def test_wrap_never_breaks_inside_the_leading_indent():
    lines = render.wrap('    ' + '日本' * 60, 74)
    assert lines[0].startswith('    ') and lines[0].strip(), lines[0]
    assert all(render.disp_width(ln) <= 74 for ln in lines)


def test_diff_viewer_draws_file_text_without_concealed_sgr(monkeypatch):
    from claude_sessions import diffview
    shown = []
    monkeypatch.setattr(ui, 'pager', lambda crumbs, body, **kw: shown.append(list(body)))
    diffview.show('plain\n', 'plain\n\x1b[8msecret rule\x1b[0m\n', 'CLAUDE.md')
    assert shown and not any('\x1b[8m' in ln for ln in shown[0])


# ── pager: search 'n' from the last page never reaches the next match ──

def test_pager_search_next_reaches_the_second_match_on_the_last_page(keys):
    lines = [f'line {i:02d}' for i in range(60)]
    lines[45] = 'needle one'
    lines[50] = 'needle two'
    keys.feed(('char', '/'), *_typed('needle'), ('enter',), ('char', 'n'), ('esc',), ('esc',))
    ui.pager(('ARCHEUS', 'T', 'PAGER'), lines)
    shown = [render.strip_ansi(ln) for f in keys.frames for ln in f]
    assert any("'needle' 2/2" in ln for ln in shown), (
        'the status never reaches match 2 of 2: ' + repr(
            [ln for ln in shown if "'needle'" in ln][-1:]))


# ── path_input: TAB keeps the typed partial when siblings differ in case ──

def test_path_input_tab_keeps_the_typed_partial_when_siblings_differ_in_case(keys):
    os.makedirs(os.path.join('base', 'Projects'))
    os.makedirs(os.path.join('base', 'programs'))
    keys.feed(('tab',), ('esc',))
    ui.path_input('Open:', default='base' + os.sep + 'pro')
    rows = [render.strip_ansi(ln).lower() for ln in keys.frames[-1] if '▌' in ln]
    assert rows and rows[0].rstrip().endswith('base' + os.sep + 'pro▌'), rows


# ── menu: search matches the visible label, not its escape bytes ──

def test_menu_search_ignores_escape_bytes_of_a_coloured_label(keys):
    items = [('\x1b[90mAlpha\x1b[0m', 'a'), ('Item 0', 'b')]
    keys.feed(('char', '0'), ('esc',), ('esc',))
    ui.menu(items, 'T')
    after_typing = [render.strip_ansi(ln) for ln in keys.frames[1]]
    assert not any('Alpha' in ln for ln in after_typing), after_typing


# ── confirm: concealed or coloured SGR in proposed content reaches the approve frame ──

def test_confirm_frame_carries_no_sgr_from_the_proposed_file(keys):
    from claude_sessions import diffview
    old = 'plain line\n'
    new = 'plain line\n\x1b[8msecret rule\x1b[0m\n'
    keys.feed(('esc',))
    diffview.confirm(old, new, 'CLAUDE.md')
    raw = '\n'.join(keys.frames[0])
    assert '\x1b[8m' not in raw, 'concealed SGR from the file reaches the approve frame'
