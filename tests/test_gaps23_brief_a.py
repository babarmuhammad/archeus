"""brief.py gap probes (T-1721): CRLF and short rows in the TODO scan, the scan
parser's length and cap edges, the session-stamp reader on a BOM and on a
malformed header, scan_prompt's caps, the dismissal cap, and work_suggestions
on entities with missing rank and on failing helpers. Git, workspace, health,
lessons and memory are faked; the only files written are under tmp_path, and
health.SESSION_LOG is relative so nothing resolves into a real profile.
"""

import os

import pytest

from claude_sessions import brief, health, lessons, memory, repos, workspace


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: None)
    monkeypatch.setattr(health, 'SESSION_LOG',
                        os.path.join('.archeus', 'session-log.md'))


def _boom(*a, **k):
    raise RuntimeError('helper failed')


def test_todo_rows_keep_their_note_across_crlf_and_skip_short_rows(monkeypatch):
    monkeypatch.setattr(repos, '_git', lambda args, cwd, timeout=15: (
        'src/a.py:5:# TODO real\r\n'
        'src/b.py:9\n'
        'src/c.py:2:  // FIXME crlf too\r'))
    assert brief._todo_items('proj') == [
        ('todo', 'src/a.py:5 — TODO real'),
        ('todo', 'src/c.py:2 — FIXME crlf too')]


def test_scan_lines_need_twelve_chars_and_cap_at_ten():
    out = brief.parse_scan('\n'.join(
        ['bug|' + 'a' * 11, 'bug|' + 'b' * 12, 'vuln|' + 'z' * 300]
        + [f'idea|item number {i:02d}' for i in range(12)]))
    texts = [i['text'] for i in out]
    assert 'a' * 11 not in texts
    assert out[0] == {'kind': 'bug', 'text': 'b' * 12}
    assert out[1] == {'kind': 'vuln', 'text': 'z' * 220}
    assert len(out) == 10


@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/brief.py:272-276: a UTF-8 BOM on the first model line stays '
    'in the kind, so a bug line is tagged idea'))
def test_bom_on_first_scan_line_keeps_its_kind():
    out = brief.parse_scan('﻿bug|a BOM-led scan line keeps its kind')
    assert out == [{'kind': 'bug', 'text': 'a BOM-led scan line keeps its kind'}]


@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/brief.py:330: the session log is read as plain UTF-8, so a '
    'BOM before the first header hides the last session stamp'))
def test_bom_session_log_still_yields_its_stamp(tmp_path):
    proj = tmp_path / 'p'
    log = proj / '.archeus' / 'session-log.md'
    log.parent.mkdir(parents=True)
    log.write_bytes('﻿## 2026-07-05 14:30 — only\nbody\n'.encode('utf-8'))
    assert brief._last_session_stamp(str(proj)) == '2026-07-05'


@pytest.mark.xfail(strict=True, reason=(
    'claude_sessions/brief.py:333: a bare "## " header raises IndexError inside '
    'the loop and the except returns "", instead of skipping to the older stamp'))
def test_malformed_newest_header_is_skipped(tmp_path):
    proj = tmp_path / 'p'
    log = proj / '.archeus' / 'session-log.md'
    log.parent.mkdir(parents=True)
    log.write_text('## 2026-07-01 09:00 — old\nbody\n## \n', encoding='utf-8')
    assert brief._last_session_stamp(str(proj)) == '2026-07-01'


def test_scan_prompt_takes_top_forty_and_clips_each_block(monkeypatch, tmp_path):
    monkeypatch.setattr(repos, '_git',
                        lambda args, cwd, timeout=15: 'src/a.py | 3 +')
    ents = [{'name': f'mod{i:02d}', 'type': 'module', 'module': 'pkg',
             'rank': i, 'summary': 'S' * 300} for i in range(45)]
    ents.append({'name': 'lesson-x', 'type': 'lesson', 'summary': 'L' * 3000})
    prompt = brief.scan_prompt(str(tmp_path), {'entities': ents})
    assert 'mod44' in prompt and 'mod05' in prompt
    assert 'mod04' not in prompt
    assert 'lesson-x' not in prompt
    assert ('S' * 150 + '\n') in prompt and 'S' * 151 not in prompt
    lessons_block = prompt.split('RECORDED LESSONS:\n')[1].split('\n\nRECENT CHANGES:')[0]
    assert lessons_block == '- ' + 'L' * 180
    assert 'src/a.py | 3 +' in prompt


def test_dismissals_keep_the_newest_200_and_do_not_repeat(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(memory, 'load_memory',
                        lambda p, f=None: store.setdefault('m', {}))
    monkeypatch.setattr(memory, 'save_memory',
                        lambda p, f, m: store.update(m=m))
    for i in range(201):
        brief.dismiss_scan_item(str(tmp_path), 'f', f'finding {i}')
    brief.dismiss_scan_item(str(tmp_path), 'f', 'finding 200')
    dismissed = store['m'][brief.SCAN_KEY]['dismissed']
    assert len(dismissed) == 200
    assert dismissed[0] == 'finding 1'
    assert dismissed[-1] == 'finding 200'


def test_ranking_skips_unranked_modules_and_survives_helper_errors(monkeypatch, tmp_path):
    mem = {'entities': [
        {'type': 'module', 'repo': 'app', 'module': 'alpha', 'rank': 3},
        {'type': 'module', 'repo': 'app', 'module': 'beta'},
        {'type': 'lesson', 'kind': 'error_fix', 'status': 'approved',
         'summary': 'use utf-8'}]}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: mem)
    monkeypatch.setattr(workspace, 'compute_status',
                        lambda p, f=None: (None, None, [], 0, None))
    monkeypatch.setattr(lessons, 'pending_sids', _boom)
    monkeypatch.setattr(health, 'check_project', _boom)
    assert brief.work_suggestions(str(tmp_path), None) == [
        ('fix', 'recurring issue: use utf-8'),
        ('core', 'central module: app/alpha (most-connected)')]
