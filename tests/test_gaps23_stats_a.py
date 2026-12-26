"""stats.py gap probes (T-1722): the day key of a session with its fallback chain
and local midnight, the hour and live buckets at their window edges, the message
gate on both, the session roll-up's id dedupe and name fallback, the disk-cache
prune, and today's token count at local midnight. Clocks, harness discovery,
transcript files, settings and the cache path are faked; the only files written
are under tmp_path.
"""

import json
import os
import time
from datetime import datetime
from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, sessions, stats, store

_REAL_SAVE = stats.save_disk_cache
NOW = int(time.time())


@pytest.fixture(autouse=True)
def _no_disk_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(stats, 'cache_file', str(tmp_path / 'stats-cache.json'))
    monkeypatch.setattr(stats, '_disk_cache', {})
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(stats, 'save_disk_cache', lambda: None)


def test_day_key_falls_back_then_buckets_at_local_midnight():
    midnight = datetime(2026, 7, 15).timestamp()
    assert stats._day_of({'last_ts': midnight}, 0) == '2026-07-15'
    assert stats._day_of({'last_ts': midnight - 1}, 0) == '2026-07-14'
    assert stats._day_of({'last_ts': 0, 'first_ts': midnight + 60}, 0) == '2026-07-15'
    assert stats._day_of({}, midnight - 1) == '2026-07-14'


def _breakdown(monkeypatch, tmp_path, rows):
    """rows: [(sid, age_seconds, message_count)] under one account."""
    monkeypatch.setattr(stats, 'time', SimpleNamespace(time=lambda: float(NOW)))
    monkeypatch.setattr(harnesses, 'instances', lambda: [])
    monkeypatch.setattr(store, 'project_folder',
                        lambda cfgdir, enc: str(tmp_path / 'folder'))
    monkeypatch.setattr(store, 'transcript_path',
                        lambda folder, sid: str(tmp_path / f'{sid}.jsonl'))
    monkeypatch.setattr(sessions, 'scan_sessions',
                        lambda folder: [(0, sid, '', n) for sid, _a, n in rows])
    by_sid = {sid: {'count': n, 'usage_by_model': {}} for sid, _a, n in rows}
    for sid, age, _n in rows:
        p = tmp_path / f'{sid}.jsonl'
        p.write_text('{}\n', encoding='utf-8')
        os.utime(p, (NOW - age, NOW - age))
    monkeypatch.setattr(stats, 'get_session_stats_cached',
                        lambda path: by_sid[os.path.basename(path)[:-len('.jsonl')]])
    return stats.assemble_breakdown(
        [(0, str(tmp_path / 'proj'), 'enc', str(tmp_path / 'acct'))], silent=True)


def test_hour_buckets_cover_the_last_day_exactly(monkeypatch, tmp_path):
    bd = _breakdown(monkeypatch, tmp_path, [
        ('h0', 3599, 5), ('h1', 3600, 5), ('h23', 86399, 5), ('gone', 86400, 5)])
    hours = bd['hours']
    assert len(hours) == 24
    assert hours[23] == 1 and hours[22] == 1 and hours[0] == 1
    assert sum(hours) == 3


def test_live_window_excludes_its_edge_and_thin_sessions(monkeypatch, tmp_path):
    bd = _breakdown(monkeypatch, tmp_path, [
        ('young', 599, 5), ('edge', 600, 5), ('thin', 10, 3)])
    live = bd['live']
    assert live['total'] == 1
    assert [r['sid'] for r in live['sessions']] == ['young']
    assert live['by_account'] == {'acct': 1}


def test_session_rows_dedupe_by_id_and_fall_back_through_names(monkeypatch, tmp_path):
    cfg_w, cfg_d = str(tmp_path / 'cfgW'), str(tmp_path / 'cfgD')
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('work', cfg_w), ('default', cfg_d)])
    monkeypatch.setattr(store, 'projects_root',
                        lambda cfgdir=None: os.path.join(cfgdir, 'projects'))
    monkeypatch.setattr(store, 'transcript_path',
                        lambda folder, sid: os.path.join(folder, sid + '.jsonl'))
    folder_w = os.path.join(cfg_w, 'projects', 'enc')
    folder_x = str(tmp_path / 'elsewhere' / 'enc')
    monkeypatch.setattr(sessions, 'project_session_folders',
                        lambda proj: [folder_w, folder_x])
    rows = {
        folder_w: [(300, 'dup', 'preview dup', 4), (100, 'named', 'pv', 2),
                   (75, 'titled', 'pv2', 1)],
        folder_x: [(200, 'dup', 'other', 9), (50, 'bare', '', 1)],
    }
    monkeypatch.setattr(stats, 'scan_sessions', lambda folder: rows[folder])
    names = {'named': 'Pretty name'}
    monkeypatch.setattr(stats, 'load_name', lambda folder, sid: names.get(sid, ''))
    titles = {'titled': 'From stats'}
    monkeypatch.setattr(stats, 'get_session_stats_cached', lambda path: {
        'title': titles.get(os.path.basename(path)[:-len('.jsonl')], ''),
        'count': 1, 'usage_by_model': {}})
    monkeypatch.setattr(stats, '_cost_table', lambda: {})
    out = stats.assemble_session_usage('proj')
    assert [(r['sid'], r['account'], r['name']) for r in out] == [
        ('dup', 'work', 'preview dup'),
        ('named', 'work', 'Pretty name'),
        ('titled', 'work', 'From stats'),
        ('bare', '', 'bare')]


def test_saved_cache_drops_entries_whose_transcript_is_gone(monkeypatch, tmp_path):
    alive = tmp_path / 'alive.jsonl'
    alive.write_text('{}', encoding='utf-8')
    gone = str(tmp_path / 'gone.jsonl')
    target = tmp_path / 'stats-cache.json'
    monkeypatch.setattr(stats, 'cache_file', str(target))
    monkeypatch.setattr(stats, '_disk_cache', {
        str(alive): {'key': [1, 1], 'stats': {}},
        gone: {'key': [1, 1], 'stats': {}}})
    monkeypatch.setattr(stats, '_cache_dirty', True)
    _REAL_SAVE()
    assert set(json.loads(target.read_text(encoding='utf-8'))) == {str(alive)}
    assert stats._cache_dirty is False


def test_today_tokens_counts_from_local_midnight_only(monkeypatch):
    now = datetime.now()
    midnight = datetime(now.year, now.month, now.day).timestamp()

    def rec(ts, n):
        return {'stats': {'last_ts': ts,
                          'usage_by_model': {'claude-x': {'in': n, 'out': 0}}}}

    cache = {'early': rec(midnight, 10),
             'late': rec(midnight + 3600, 20),
             'yesterday': rec(midnight - 1, 99),
             'no_ts': {'stats': {'usage_by_model': {'claude-x': {'in': 50}}}}}
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: cache)
    assert stats.today_tokens() == 30
