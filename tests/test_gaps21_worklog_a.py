"""Gap probes for claude_sessions/worklog.py (T-1682).

Probes: save_worklog keeps the newest CAP rows; the TTL pass keeps undated and
malformed episodes and writes nothing when nothing expired; _ago buckets; the digest
truncates file lists, names error counts, shows undated empty episodes and respects
its budget. Seams: worklog_path redirected to a file under tmp_path.
"""

import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import worklog


@pytest.fixture
def wl(monkeypatch, tmp_path):
    path = tmp_path / 'worklog.json'
    monkeypatch.setattr(worklog, 'worklog_path', lambda p: str(path))
    return path


def _write(path, entries):
    path.write_text(json.dumps(entries), encoding='utf-8')


def _stamp(t):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.localtime(t))


def test_save_keeps_only_the_newest_cap_rows(wl, tmp_path):
    entries = [{'session_id': str(i)} for i in range(worklog.CAP + 10)]

    worklog.save_worklog(str(tmp_path), entries)

    kept = json.loads(wl.read_text(encoding='utf-8'))
    assert [e['session_id'] for e in kept] == [str(i) for i in range(10, worklog.CAP + 10)]


def test_ttl_drops_only_dated_expired_episodes(wl, tmp_path):
    _write(wl, [
        {'session_id': 'old', 'ended_at': _stamp(time.time() - 100 * 86400)},
        {'session_id': 'undated'},
        {'session_id': 'garbage', 'ended_at': 'yesterday'},
        {'session_id': 'none', 'ended_at': None},
    ])

    assert worklog.apply_ttl(str(tmp_path)) == 1
    left = json.loads(wl.read_text(encoding='utf-8'))
    assert [e['session_id'] for e in left] == ['undated', 'garbage', 'none']


def test_ttl_pass_with_nothing_expired_does_not_rewrite(wl, tmp_path, monkeypatch):
    _write(wl, [{'session_id': 'a', 'ended_at': _stamp(time.time() - 3600)}])
    before = wl.read_text(encoding='utf-8')

    def refuse(*a):
        raise AssertionError('rewrote a log with nothing expired')

    monkeypatch.setattr(worklog, 'save_worklog', refuse)

    assert worklog.apply_ttl(str(tmp_path)) == 0
    assert wl.read_text(encoding='utf-8') == before


def test_ago_buckets_by_the_largest_whole_unit_and_refuses_garbage():
    now = time.time()

    assert worklog._ago(_stamp(now - 7200 - 5)) == '2h ago'
    assert worklog._ago(_stamp(now - 3 * 86400 - 5)) == '3d ago'
    assert worklog._ago(_stamp(now - 90)) == '1m ago'
    assert worklog._ago(_stamp(now)) == 'just now'
    assert worklog._ago('yesterday') == ''


def test_digest_truncates_the_file_list_and_names_a_single_error(wl, tmp_path):
    files = ['m/f%d.py' % i for i in range(6)]
    _write(wl, [{'session_id': 's', 'ended_at': _stamp(time.time() - 5),
                 'summary': 'did X', 'files': files, 'tool_errors': 1}])

    text = worklog.render_digest(str(tmp_path))

    assert 'm/f0.py, m/f1.py, m/f2.py, m/f3.py, m/f4.py…' in text
    assert 'm/f5.py' not in text
    assert '[1 tool error]' in text


def test_digest_shows_an_undated_empty_episode_bare_and_marks_an_error_end(wl, tmp_path):
    _write(wl, [
        {'session_id': 'bare'},
        {'session_id': 'bad', 'ended_at': _stamp(time.time() - 5), 'summary': 'x',
         'outcome': 'error', 'tool_errors': 2},
    ])

    text = worklog.render_digest(str(tmp_path))

    assert '- (no summary)' in text.splitlines()
    assert '[ended on an error, 2 failed]' in text


def test_digest_with_a_budget_too_small_for_one_line_is_empty(wl, tmp_path):
    _write(wl, [{'session_id': 's', 'ended_at': _stamp(time.time() - 5), 'summary': 'x'}])

    assert worklog.render_digest(str(tmp_path), budget=10) == ''
