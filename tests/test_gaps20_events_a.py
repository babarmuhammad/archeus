"""T-1636: claude_sessions/events.py lines 199-271 (_fmt_time, _lines, logs_screen).

Selected probes, not measured coverage. Closest existing tests: none name
_fmt_time, _lines or logs_screen (tests/test_gaps6_claude_sessions_events_a.py
and _b.py cover record and read only).
"""

import pytest

from claude_sessions import config as _c
from claude_sessions import events as e
from claude_sessions import render


@pytest.fixture
def log_path(monkeypatch, tmp_path):
    p = tmp_path / 'archeus-events.jsonl'
    monkeypatch.setattr(e, 'path', lambda: str(p))
    monkeypatch.setattr(render, 'content_width', lambda: 80)
    return p


def _plain(lines):
    return [render.strip_ansi(ln) for ln in lines]


def test_fmt_time_non_numeric_ts_is_question_mark():
    assert e._fmt_time(None) == '?'
    assert e._fmt_time('soon') == '?'
    assert e._fmt_time(float('nan')) == '?'


@pytest.mark.xfail(strict=True, reason=(
    'PREMISE events.py:212-213: _fmt_time catches only TypeError and ValueError, '
    'so time.localtime raises OverflowError for inf, "inf" and 1e20 and it escapes '
    'logs_screen; the function is meant to fall back to "?" for an unusable ts'))
def test_fmt_time_huge_or_infinite_ts_is_question_mark():
    for ts in (float('inf'), 'inf', 1e20):
        assert e._fmt_time(ts) == '?', ts


def test_lines_missing_fields_fall_back():
    out = _plain(e._lines([{'msg': 'boom'}], 80))
    head = out[0]
    assert '?' in head
    assert 'ERROR' in head
    assert 'boom' in head


def test_lines_detail_blank_lines_dropped_and_cut():
    ev = {'ts': 1000.0, 'lvl': 'warn', 'src': 's', 'msg': 'm',
          'detail': 'first\n\n   \n' + 'x' * 300}
    out = _plain(e._lines([ev], 80))
    assert len(out) == 4
    assert out[1].strip() == 'first'
    assert len(out[2].strip()) == 70
    assert out[2].strip().endswith('…')
    assert out[3] == ''


def test_logs_screen_summary_skips_none_level(monkeypatch, log_path):
    log_path.write_text('', encoding='utf-8')
    evs = [{'ts': 1000.0, 'lvl': 'warn', 'src': 'a', 'msg': 'm'},
           {'ts': 1001.0, 'src': 'b', 'msg': 'n'}]
    monkeypatch.setattr(e, 'read', lambda limit=200: evs)
    calls = []

    def fake_pager(crumbs, lines, hint='', header_lines=None, extra_keys=()):
        calls.append((lines, header_lines))
        return 'esc'

    from claude_sessions import ui
    monkeypatch.setattr(ui, 'pager', fake_pager)
    e.logs_screen()
    lines, header = calls[0]
    assert len(lines) == 4
    head = _plain(header)[0]
    assert '2 events' in head
    assert 'warn: 1' in head
    assert 'None' not in head


def test_logs_screen_nothing_recorded_has_no_header(monkeypatch, log_path):
    monkeypatch.setattr(e, 'read', lambda limit=200: [])
    calls = []

    def fake_pager(crumbs, lines, hint='', header_lines=None, extra_keys=()):
        calls.append((lines, header_lines))
        return 'esc'

    from claude_sessions import ui
    monkeypatch.setattr(ui, 'pager', fake_pager)
    e.logs_screen()
    lines, header = calls[0]
    assert header == []
    assert any('Nothing recorded yet' in ln for ln in _plain(lines))


def test_logs_screen_e_opens_only_existing_file(monkeypatch, log_path):
    monkeypatch.setattr(e, 'read', lambda limit=200: [])
    keys = iter(['e', 'esc', 'e', 'esc'])
    pager_runs = []
    flashes = []
    opened = []

    def fake_pager(crumbs, lines, hint='', header_lines=None, extra_keys=()):
        pager_runs.append(extra_keys)
        return next(keys)

    from claude_sessions import ui
    monkeypatch.setattr(ui, 'pager', fake_pager)
    monkeypatch.setattr(ui, 'flash', lambda msg, **kw: flashes.append((msg, kw)))
    monkeypatch.setattr(_c, 'open_in_editor', lambda p: opened.append(p))

    e.logs_screen()
    assert opened == []
    assert flashes == [('Nothing recorded yet', {'ok': False, 'secs': 1.2})]
    assert len(pager_runs) == 2

    log_path.write_text('{}\n', encoding='utf-8')
    e.logs_screen()
    assert opened == [str(log_path)]
    assert len(flashes) == 1
