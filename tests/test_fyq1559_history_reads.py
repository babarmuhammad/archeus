"""fyq1559: the CLAUDE.md history reads answer an error, not a wrong diff or a 500, when a
version or the live file cannot be read safely; a malformed timestamp is 'no such version';
a corrupt memory graph leaves a warning in the log.

Card rows: (6) live file that is a dangling link, an unreadable parent or a FIFO;
(7) api_history 'now' race; (13) bad timestamp and deleted snapshot (read_version);
(15) corrupt graph hidden by _graph_shape. Qwen triage: runs/triage-qwen-T-2751.md,
runs/triage-qwen-T-2752.md (rows 4, 7, 8, 3, 9, 15).
"""
import builtins
import logging
import os
import stat

import pytest

from claude_sessions import diffview, gui_api


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(tmp_path))
    monkeypatch.setattr(gui_api, '_folder', lambda c, e: None)
    (tmp_path / 'CLAUDE.md').write_text('live line\n', encoding='utf-8')
    snap = tmp_path / diffview._SNAP_SUBDIR
    snap.mkdir(parents=True)
    (snap / 'claude_md.5.prev').write_text('snapshot line\n', encoding='utf-8')
    return tmp_path


def _diff(key='claude_md', ts='5'):
    return gui_api.api_history_diff({'path': 'x', 'enc': 'x', 'key': key, 'ts': ts}, {})


def _only_path(monkeypatch, target, *, stat_exc=None, lstat_exc=None, fifo=False):
    """Make os.stat / os.lstat misbehave for one path only; every other call is real."""
    real_stat, real_lstat = os.stat, os.lstat

    def fake_stat(p, *a, **k):
        if os.fspath(p) == target:
            if stat_exc is not None:
                raise stat_exc
            if fifo:
                return os.stat_result((stat.S_IFIFO | 0o644,) + (0,) * 9)
        return real_stat(p, *a, **k)

    def fake_lstat(p, *a, **k):
        if os.fspath(p) == target and lstat_exc is not None:
            raise lstat_exc
        return real_lstat(p, *a, **k)

    monkeypatch.setattr(os, 'stat', fake_stat)
    monkeypatch.setattr(os, 'lstat', fake_lstat)


# card (13): ts=abc used to diff the live file against '' and report no error
def test_malformed_timestamp_is_no_such_version(proj):
    res = _diff(ts='abc')
    assert res.get('error') == 'no such version'


# card (13): a deleted snapshot was reported as 'cannot be read'
def test_deleted_snapshot_is_no_such_version(proj):
    res = _diff(ts='7')
    assert res.get('error') == 'no such version'


# still green: a snapshot that exists but cannot be read keeps its own message
def test_unreadable_snapshot_is_cannot_be_read(proj, monkeypatch):
    real = diffview._read_exact
    monkeypatch.setattr(diffview, '_read_exact',
                        lambda p: None if p.endswith('.prev') else real(p))
    assert _diff().get('error') == 'the saved version cannot be read'


# card (6): a dangling link made os.path.exists False and the live side became ''
def test_dangling_live_file_is_an_error(proj, monkeypatch):
    _only_path(monkeypatch, str(proj / 'CLAUDE.md'),
               stat_exc=FileNotFoundError('dangling link'))
    assert _diff().get('error') == 'the file on disk cannot be read'


# card (6): an unreadable parent: os.path.exists hid the error and the live side became ''
def test_unreadable_parent_is_an_error(proj, monkeypatch):
    _only_path(monkeypatch, str(proj / 'CLAUDE.md'),
               lstat_exc=PermissionError('parent not readable'))
    assert _diff().get('error') == 'the file on disk cannot be read'


# card (6): a FIFO at the target: opening it blocks on POSIX, so it must be refused before any open
def test_fifo_live_file_is_refused_before_open(proj, monkeypatch):
    reads = []
    real = diffview._read_exact
    monkeypatch.setattr(diffview, '_read_exact', lambda p: reads.append(p) or real(p))
    _only_path(monkeypatch, str(proj / 'CLAUDE.md'), fifo=True)
    res = _diff()
    assert res.get('error') == 'the file on disk cannot be read'
    assert not any(p.endswith('CLAUDE.md') for p in reads)


# card (7): isfile then open raced with a delete and 500ed the History panel
def test_now_row_race_answers_none(proj, monkeypatch):
    graph = proj / 'graph.json'
    graph.write_text('{"entities": []}', encoding='utf-8')
    monkeypatch.setattr(diffview, 'versions', lambda *a: [])
    monkeypatch.setattr(diffview, 'target_path', lambda *a: str(graph))
    real_open = builtins.open

    def racy_open(f, *a, **k):
        if os.fspath(f) == str(graph):
            raise PermissionError('lost the race')
        return real_open(f, *a, **k)

    monkeypatch.setattr(builtins, 'open', racy_open)
    rows = gui_api.api_history({'path': 'x', 'enc': 'x'}, {})['keys']
    graph_row = [r for r in rows if r['key'] == 'memory_graph'][0]
    assert graph_row['now'] is None


# card (13): a malformed ts gave '' from read_version, which the diff showed as all-added
def test_read_version_malformed_ts_is_none(tmp_path):
    snap = tmp_path / diffview._SNAP_SUBDIR
    snap.mkdir(parents=True)
    (snap / 'claude_md.5.prev').write_text('x', encoding='utf-8')
    assert diffview.read_version(str(tmp_path), '', 'claude_md', 'abc') is None


# card (15): a corrupt graph fell back to None without a trace
def test_corrupt_graph_logs_a_warning(caplog):
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert gui_api._graph_shape('{not json') is None
    assert any(r.levelno == logging.WARNING for r in caplog.records)
