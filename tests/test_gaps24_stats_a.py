"""stats.py gap probes (T-1740): the usage_by_day window edge, today_tokens on
malformed disk-cache records, a cache entry whose usage shape is trusted into
aggregation, a malformed harness price row, the dashboard's token reconciliation
across accounts and harnesses, the live-session cap, a transcript removed
mid-scan, and the token-format boundary. Clocks, harness discovery, settings,
the cache path and transcript files are faked; files are written under tmp_path.

Probes (line numbers at this worktree's claude_sessions/stats.py):
- usage_by_day keeps a session exactly `days` back, one bucket too many
  (cutoff 531, keep test 538; docstring 528; assemble_breakdown win 335) [strict xfail]
- usage_by_day keeps the 13 days before today (passing counterpart of the above)
- today_tokens: a non-dict cache record or non-dict 'stats' raises before the try
  (576-578) [strict xfail]
- today_tokens: a null usage value in one record is skipped, the rest still count
  (try 579-590) [pass]
- a disk-cache hit with a null usage value passes the key check and _sum_usage
  raises (sessions.py _disk_cache_hit, stats.py _sum_usage 176-181) [strict xfail]
- _harness_rates: one malformed catalogue price raises out of estimate_cost and
  prices nothing else (float() at 116-117, outside the try at 110-113) [strict xfail]
- assemble_breakdown: tokens reconcile across days, accounts and harnesses, and a
  thin session counts its tokens but not recent or live (gates near 380-470) [pass]
- LIVE_MAX cap: total stays the true count, the list is newest first and capped
  (LIVE_MAX 322, slice 473) [pass]
- iter_all_sessions: a transcript removed between scan and stat is skipped, the
  rest kept (getmtime 232) [pass]
- fmt_tok: 999_949 stays in thousands, 999_950 becomes millions (184-188) [pass]
"""

import json
import os
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from claude_sessions import harnesses, sessions, stats, store

_REAL_HARNESS_RATES = stats._harness_rates
NOW = time.time()
USAGE = {'claude-x': {'in': 10, 'out': 5, 'cache_read': 0, 'cache_create': 0}}


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(stats, 'cache_file', str(tmp_path / 'stats-cache.json'))
    monkeypatch.setattr(stats, '_disk_cache', None)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(stats, '_cost_table', lambda: {})
    monkeypatch.setattr(stats, '_harness_rates', lambda: {})
    monkeypatch.setattr(stats, 'save_disk_cache', lambda: None)


def _stats(usage, count=5, last_ts=None):
    return dict(sessions._EMPTY_STATS, count=count, usage_by_model=usage, last_ts=last_ts)


def _row(mtime, sid, usage, count=5, last_ts=None, cfgdir='acct'):
    s = _stats(usage, count, last_ts if last_ts is not None else mtime)
    return (mtime, 'proj', 'enc', sid, s, cfgdir)


def _fake_scan(monkeypatch, items):
    monkeypatch.setattr(stats, 'iter_all_sessions', lambda entries, *a, **k: iter(items))


def _noon(days_back):
    d = datetime.now() - timedelta(days=days_back)
    return d.replace(hour=12, minute=0, second=0, microsecond=0).timestamp()


def _day(days_back):
    return (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')


def _today_ts(offset=60):
    n = datetime.now()
    return datetime(n.year, n.month, n.day).timestamp() + offset


def _write_cache(tmp_path, monkeypatch, payload):
    p = tmp_path / 'stats-cache.json'
    p.write_text(json.dumps(payload), encoding='utf-8')
    monkeypatch.setattr(stats, 'cache_file', str(p))
    monkeypatch.setattr(stats, '_disk_cache', None)


def test_usage_by_day_keeps_the_thirteen_days_before_today(monkeypatch):
    _fake_scan(monkeypatch, [
        _row(_noon(0), 'today', USAGE, last_ts=_noon(0)),
        _row(_noon(13), 'thirteen', USAGE, last_ts=_noon(13))])
    days = [d for d, *_ in stats.usage_by_day([], days=14)]
    assert days == [_day(0), _day(13)]


@pytest.mark.xfail(strict=True, reason=(
    "stats.py:531 cutoff is now - days and :538 keeps `day < cutoff` false, so the "
    "day exactly `days` back survives (15 buckets for days=14); docstring at :528 "
    "says the last `days` calendar days, and assemble_breakdown's win at :335 gives "
    "exactly `days`"))
def test_usage_by_day_window_is_exactly_days_calendar_days(monkeypatch):
    _fake_scan(monkeypatch, [_row(_noon(14), 'edge', USAGE, last_ts=_noon(14))])
    assert stats.usage_by_day([], days=14) == []


@pytest.mark.xfail(strict=True, reason=(
    "stats.py:576-578 read rec.get('stats') and stats.get('last_ts') before the try "
    "at :579, so one non-dict cache record raises out of today_tokens and blanks the "
    "main-screen badge for every valid record too"))
def test_today_tokens_survives_non_dict_cache_records(tmp_path, monkeypatch):
    good = {'stats': {'last_ts': _today_ts(), 'usage_by_model': {'claude-x': {'in': 7, 'out': 3}}}}
    _write_cache(tmp_path, monkeypatch,
                 {'junk-record': 5, 'junk-stats': {'stats': 'x'}, 'good': good})
    assert stats.today_tokens() == 10


def test_today_tokens_skips_one_record_with_a_null_usage(tmp_path, monkeypatch):
    bad = {'stats': {'last_ts': _today_ts(), 'usage_by_model': {'claude-x': None}}}
    good = {'stats': {'last_ts': _today_ts(), 'usage_by_model': {'claude-x': {'in': 7, 'out': 3}}}}
    _write_cache(tmp_path, monkeypatch, {'bad': bad, 'good': good})
    assert stats.today_tokens() == 10


@pytest.mark.xfail(strict=True, reason=(
    "sessions.py _disk_cache_hit accepts an entry on key and field names only, so a "
    "null usage value is served; stats.py:176-181 _sum_usage then calls .get on None "
    "and the dashboard or breakdown aggregation raises"))
def test_a_cache_entry_with_a_null_usage_value_does_not_break_aggregation(tmp_path, monkeypatch):
    transcript = tmp_path / 'sess.jsonl'
    transcript.write_text('{}\n', encoding='utf-8')
    st = os.stat(transcript)
    entry = dict(sessions._EMPTY_STATS, count=5, usage_by_model={'claude-x': None})
    monkeypatch.setattr(stats, '_disk_cache', {str(transcript): {
        'key': [st.st_mtime_ns, st.st_size, sessions._STATS_SCHEMA], 'stats': entry}})
    monkeypatch.setattr(sessions, '_info_cache', {})
    monkeypatch.setattr(sessions, '_harnesses', SimpleNamespace(
        of_path=lambda p: {'id': 'claude'},
        impl=lambda kind, hid: sessions._fold_claude))
    served = stats.get_session_stats_cached(str(transcript))
    assert stats._sum_usage(served) == {'in': 0, 'out': 0, 'cache_read': 0, 'cache_create': 0}


@pytest.mark.xfail(strict=True, reason=(
    "stats.py:116-117 float() on each catalogue price sits outside the try at :110-113 "
    "that only guards the catalogue call, so one price in a new schema shape (a dict "
    "rather than a number) raises out of estimate_cost and no model gets priced"))
def test_one_bad_catalogue_price_does_not_price_the_others(monkeypatch):
    monkeypatch.setattr(stats, '_harness_rates', _REAL_HARNESS_RATES)
    monkeypatch.setattr(stats, '_HARNESS_RATES', {})
    rows = [{'id': 'p/odd', 'cost': {'input': {'per_mtok': 1.0}, 'output': 1}},
            {'id': 'p/ok', 'cost': {'input': 1, 'output': 2}}]
    monkeypatch.setattr(harnesses, 'ids', lambda: ['pi'])
    monkeypatch.setattr(harnesses, 'descriptor', lambda hid: {'catalogue': True})
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid: 'fake-home')
    monkeypatch.setattr(harnesses, 'impl', lambda kind, hid: (lambda home: rows))
    assert stats.estimate_cost({'ok': {'in': 1_000_000}}) == (1.0, True)


def test_breakdown_totals_reconcile_across_accounts_and_harnesses(monkeypatch):
    cfg_w, cfg_d = 'cfg-work', 'cfg-default'
    monkeypatch.setattr(harnesses, 'instances', lambda: [
        ('work', cfg_w, 'claude'), ('default', cfg_d, 'codex')])
    monkeypatch.setattr(stats, 'time', SimpleNamespace(time=lambda: NOW))
    big = {'claude-x': {'in': 100, 'out': 50, 'cache_read': 1000, 'cache_create': 20}}
    small = {'claude-x': {'in': 30, 'out': 0, 'cache_read': 0, 'cache_create': 0}}
    _fake_scan(monkeypatch, [
        _row(NOW - 10, 'main', big, count=9, last_ts=NOW - 10, cfgdir=cfg_w),
        _row(NOW - 20, 'thin', small, count=2, last_ts=NOW - 20, cfgdir=cfg_d)])
    bd = stats.assemble_breakdown([], days=2)
    assert bd['totals']['tokens'] == 1200
    assert bd['totals']['sessions'] == 2
    assert sum(r['tokens'] for r in bd['days']) == 1200
    assert bd['harnesses'] == {'claude': 1170, 'codex': 30}
    assert {a['account']: a['tokens'] for a in bd['accounts']} == {'work': 1170, 'default': 30}
    assert [r['sid'] for r in bd['recent']] == ['main']
    assert bd['live']['total'] == 1


def test_live_list_is_capped_newest_first_while_total_counts_all(monkeypatch):
    monkeypatch.setattr(stats, 'time', SimpleNamespace(time=lambda: NOW))
    monkeypatch.setattr(harnesses, 'instances', lambda: [])
    _fake_scan(monkeypatch, [
        _row(NOW - 5 - i, f's{i}', USAGE, count=9, last_ts=NOW - 5 - i)
        for i in range(stats.LIVE_MAX + 2)])
    live = stats.assemble_breakdown([], days=2)['live']
    assert live['total'] == stats.LIVE_MAX + 2
    assert [r['sid'] for r in live['sessions']] == [f's{i}' for i in range(stats.LIVE_MAX)]


def test_a_transcript_removed_mid_scan_is_skipped_and_the_rest_kept(tmp_path, monkeypatch):
    folder = tmp_path / 'folder'
    folder.mkdir()
    (folder / 'alive.jsonl').write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(store, 'project_folder', lambda cfgdir, enc: str(folder))
    monkeypatch.setattr(store, 'transcript_path',
                        lambda f, sid: os.path.join(f, sid + '.jsonl'))
    monkeypatch.setattr(sessions, 'scan_sessions',
                        lambda f: [(0, 'gone', '', 3), (0, 'alive', '', 3)])
    monkeypatch.setattr(stats, 'get_session_stats_cached',
                        lambda path: {'count': 3, 'usage_by_model': {}})
    got = list(stats.iter_all_sessions(
        [(0, str(tmp_path / 'p'), 'enc', 'cfg')], silent=True))
    assert [item[3] for item in got] == ['alive']


def test_fmt_tok_keeps_999_949_in_thousands_and_moves_999_950_to_millions():
    assert stats.fmt_tok(999_949) == '999.9k'
    assert stats.fmt_tok(999_950) == '1.0M'
