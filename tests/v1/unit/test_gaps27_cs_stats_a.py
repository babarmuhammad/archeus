"""Gap probes for claude_sessions/stats.py (T-1828).

Probes the branches no existing stats test pins. Transcript parsing and the
two-level stats cache live in sessions.py and are reached through
stats.get_session_stats_cached, so those probes lean on sessions.py too:
truncated, BOM-prefixed, CRLF, non-dict and empty transcripts (transcripts.py:48-56,
sessions.py:161-164, 183); wrong-typed fields (sessions.py:200, 203-209, 218-249);
timestamps with offsets, fractions, bad values and out-of-order records
(sessions.py:202-209, transcripts.py:65-73); cache invalidation by size, by mtime and
at epoch-zero mtime, and disk-entry schema and key-set checks (sessions.py:119-144,
165-175, 97-113); the disk prune in save_disk_cache (stats.py:39-48); the missing
transcript skip in iter_all_sessions (stats.py:235-239). Stats-side probes cover
fmt_tok (stats.py:189-194), user cost tables (stats.py:66-73, 162-176), sums and
large counts (stats.py:179-186), _day_of (stats.py:523-529), and the live, hour and
project rows of assemble_breakdown (stats.py:367-418, 463-484).

Seams: every transcript is a real file under tmp_path. The stats cache path, the
in-memory caches, harnesses._homes, stats.load_settings and stats._harness_rates are
redirected, so nothing reads the real home, ~/.claude or a settings file. The clock
is replaced in stats only, for assemble_breakdown. No subprocess, no socket.
"""

import calendar
import copy
import json
import os
import sys
import time
import types
from pathlib import Path

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..')))

from claude_sessions import harnesses, sessions, stats, store

MODEL = 'claude-sonnet-5'
TS = '2026-07-15T10:00:00Z'


@pytest.fixture
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(stats, 'cache_file', str(tmp_path / 'stats-cache.json'))
    monkeypatch.setattr(stats, '_disk_cache', None)
    monkeypatch.setattr(stats, '_cache_dirty', False)
    monkeypatch.setattr(sessions, '_info_cache', {})
    monkeypatch.setattr(harnesses, '_homes', lambda: [])
    monkeypatch.setattr(stats, 'load_settings', lambda: {})
    monkeypatch.setattr(stats, '_harness_rates', lambda: {})
    return tmp_path


def _asst(ts=TS, model=MODEL, usage=None):
    if usage is None:
        usage = {'input_tokens': 10, 'output_tokens': 5}
    msg = {'role': 'assistant', 'model': model, 'usage': usage}
    return {'type': 'assistant', 'timestamp': ts, 'message': msg}


def _write_lines(path, items, eol='\n', bom=False):
    body = eol.join(i if isinstance(i, str) else json.dumps(i) for i in items) + eol
    Path(path).write_bytes((b'\xef\xbb\xbf' if bom else b'') + body.encode('utf-8'))
    return str(path)


def _parse(path):
    return stats.get_session_stats_cached(str(path))


def _in_out(s, model=MODEL):
    u = s['usage_by_model'][model]
    return u['in'], u['out']


def test_truncated_last_line_is_skipped_and_earlier_usage_counts(isolated):
    """transcripts.py:51-54 drops the cut JSON line; sessions.py:222-249 keeps the
    complete record before it."""
    p = isolated / 's.jsonl'
    cut = '{"type":"assistant","message":{"role":"assistant","model":"claude-sonnet-5","usage":{"input_tokens":9'
    _write_lines(p, [_asst(), cut])
    s = _parse(p)
    assert s['count'] == 1
    assert _in_out(s) == (10, 5)


def test_bom_on_first_line_still_yields_its_title(isolated):
    """transcripts.py:48 strips a leading BOM before json.loads, so the first line's
    ai-title is read (sessions.py:199-200)."""
    p = _write_lines(isolated / 's.jsonl',
                     [{'type': 'ai-title', 'title': 'Refactor parser'}, _asst()], bom=True)
    s = _parse(p)
    assert s['title'] == 'Refactor parser'
    assert s['count'] == 1


def test_crlf_transcript_parses_identically_to_lf(isolated):
    """transcripts.py:48 strips the trailing carriage return, so a CRLF file yields the
    same stats dict as its LF twin (sessions.py:161-188)."""
    items = [{'type': 'user', 'message': {'role': 'user', 'content': 'hello there friend'}},
             _asst()]
    lf = _parse(_write_lines(isolated / 'lf.jsonl', items))
    crlf = _parse(_write_lines(isolated / 'crlf.jsonl', items, eol='\r\n'))
    assert crlf == lf


def test_non_dict_json_lines_are_skipped(isolated):
    """transcripts.py:55-56 drops JSON that is not an object (list, string, number,
    null), so none of them reach the fold at sessions.py:191-199."""
    p = _write_lines(isolated / 's.jsonl', ['[1, 2]', '"text"', '42', 'null', '', _asst()])
    s = _parse(p)
    assert s['count'] == 1
    assert _in_out(s) == (10, 5)


def test_empty_transcript_gives_zero_stats_and_no_timestamps(isolated):
    """sessions.py:161-188 on a zero-byte file: no records, no usage, no timestamps."""
    p = isolated / 'empty.jsonl'
    p.write_bytes(b'')
    s = _parse(p)
    assert s['count'] == 0
    assert s['usage_by_model'] == {}
    assert s['models'] == []
    assert s['first_ts'] is None and s['last_ts'] is None


def test_missing_transcript_returns_the_empty_shape(isolated):
    """sessions.py:162-164 answers a missing file with the empty stats shape instead of
    raising, so callers that only read counts see zeros."""
    s = _parse(isolated / 'nope.jsonl')
    assert s['count'] == 0
    assert s['usage_by_model'] == {}
    assert s['first_ts'] is None


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: sessions.py:246-249 a string token count (input_tokens "12") '
                          'raises TypeError in `0 + "12"`, so one bad field aborts the whole '
                          'transcript parse instead of being ignored')
def test_string_token_count_does_not_abort_the_parse(isolated):
    p = _write_lines(isolated / 's.jsonl',
                     [_asst(usage={'input_tokens': '12', 'output_tokens': 5})])
    s = _parse(p)
    assert s['count'] == 1
    assert _in_out(s) == (0, 5)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: sessions.py:246 a negative input_tokens is summed as is, so '
                          'it reduces the total (judgment: no real token count is negative)')
def test_negative_token_count_does_not_reduce_the_total(isolated):
    p = _write_lines(isolated / 's.jsonl',
                     [_asst(usage={'input_tokens': 100, 'output_tokens': 0}),
                      _asst(usage={'input_tokens': -40, 'output_tokens': 0})])
    s = _parse(p)
    assert _in_out(s) == (100, 0)


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: sessions.py:240-246 a non-dict usage (a truthy string) passes '
                          '`msg.get("usage") or {}` and then fails on .get, aborting the parse')
def test_non_dict_usage_does_not_abort_the_parse(isolated):
    p = _write_lines(isolated / 's.jsonl', [_asst(usage='12 tokens')])
    s = _parse(p)
    assert s['count'] == 1
    assert s['usage_by_model'] == {}


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: sessions.py:200 a non-string ai-title (title 5) is truthy and '
                          'then .strip() raises AttributeError, aborting the parse')
def test_non_string_title_is_ignored_not_fatal(isolated):
    p = _write_lines(isolated / 's.jsonl', [{'type': 'ai-title', 'title': 5}, _asst()])
    s = _parse(p)
    assert s['title'] == ''
    assert s['count'] == 1


def test_non_string_or_synthetic_model_drops_usage_but_keeps_the_message(isolated):
    """sessions.py:237-243: a non-string model or the '<synthetic>' marker becomes '',
    so the message still counts (sessions.py:222-223) but no usage or model is kept."""
    p = _write_lines(isolated / 's.jsonl',
                     [_asst(model=5), _asst(model=['x']), _asst(model='<synthetic>')])
    s = _parse(p)
    assert s['count'] == 3
    assert s['usage_by_model'] == {}
    assert s['models'] == []


def test_null_token_fields_count_as_zero(isolated):
    """sessions.py:246-249 `or 0` turns null token fields into zero."""
    p = _write_lines(isolated / 's.jsonl',
                     [_asst(usage={'input_tokens': None, 'output_tokens': 7,
                                   'cache_read_input_tokens': None})])
    s = _parse(p)
    assert _in_out(s) == (0, 7)
    assert s['usage_by_model'][MODEL]['cache_read'] == 0


def test_bad_timestamps_leave_first_and_last_unset(isolated):
    """sessions.py:202-203 takes only str timestamps and transcripts.py:65-73 returns None
    for unparseable ones, so none of these set first_ts or last_ts."""
    bad = ['not-a-date', '2026-02-30T00:00:00Z', '', 1721000000]
    p = _write_lines(isolated / 's.jsonl', [_asst(ts=t) for t in bad])
    s = _parse(p)
    assert s['count'] == 4
    assert s['first_ts'] is None and s['last_ts'] is None


def test_timestamp_offsets_and_fractions_resolve_to_the_same_instant(isolated):
    """transcripts.py:70-71 maps Z and numeric offsets to one absolute epoch and keeps
    the milliseconds (sessions.py:206-209)."""
    base = calendar.timegm((2026, 7, 15, 10, 0, 0))
    p = _write_lines(isolated / 's.jsonl', [
        _asst(ts='2026-07-15T12:00:00+02:00'),
        _asst(ts='2026-07-15T05:00:00-05:00'),
        _asst(ts='2026-07-15T10:00:00.500Z'),
    ])
    s = _parse(p)
    assert s['first_ts'] == pytest.approx(base)
    assert s['last_ts'] == pytest.approx(base + 0.5)


def test_out_of_order_records_give_min_first_and_max_last_and_first_seen_models(isolated):
    """sessions.py:206-209 keeps the min and max whatever the file order, and
    sessions.py:241-242 keeps models in first-seen order without repeats."""
    p = _write_lines(isolated / 's.jsonl', [
        _asst(ts='2026-07-15T12:00:00Z', model=MODEL),
        _asst(ts='2026-07-15T09:00:00Z', model='claude-opus-5'),
        _asst(ts='2026-07-15T11:00:00Z', model=MODEL),
    ])
    s = _parse(p)
    assert s['first_ts'] == pytest.approx(calendar.timegm((2026, 7, 15, 9, 0, 0)))
    assert s['last_ts'] == pytest.approx(calendar.timegm((2026, 7, 15, 12, 0, 0)))
    assert s['models'] == [MODEL, 'claude-opus-5']


def test_same_mtime_but_grown_file_is_reparsed(isolated):
    """sessions.py:165-171: the cache key holds size as well as mtime_ns, so a file
    that grows with its mtime restored is parsed again."""
    p = _write_lines(isolated / 's.jsonl', [_asst(usage={'input_tokens': 1, 'output_tokens': 0})])
    st = os.stat(p)
    assert _in_out(_parse(p)) == (1, 0)
    with open(p, 'ab') as f:
        f.write(json.dumps(_asst(usage={'input_tokens': 7, 'output_tokens': 0})).encode() + b'\n')
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert _in_out(_parse(p)) == (8, 0)


def test_same_size_but_newer_mtime_is_reparsed(isolated):
    """sessions.py:165-171: an equal-length rewrite with a new mtime_ns is a cache miss,
    so the new digit is read."""
    p = _write_lines(isolated / 's.jsonl', [_asst(usage={'input_tokens': 1, 'output_tokens': 0})])
    st = os.stat(p)
    assert _in_out(_parse(p)) == (1, 0)
    _write_lines(p, [_asst(usage={'input_tokens': 2, 'output_tokens': 0})])
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
    assert _in_out(_parse(p)) == (2, 0)


def test_epoch_zero_mtime_is_a_valid_cache_key(isolated):
    """sessions.py:165 keys on mtime_ns, which is 0 at the epoch: a zero is not treated as
    'no key', and a size change at epoch zero still invalidates (sessions.py:170)."""
    p = _write_lines(isolated / 's.jsonl', [_asst(usage={'input_tokens': 1, 'output_tokens': 0})])
    os.utime(p, ns=(0, 0))
    assert _in_out(_parse(p)) == (1, 0)
    _write_lines(p, [_asst(usage={'input_tokens': 1, 'output_tokens': 0}),
                     _asst(usage={'input_tokens': 5, 'output_tokens': 0})])
    os.utime(p, ns=(0, 0))
    assert _in_out(_parse(p)) == (6, 0)


def test_disk_entry_with_older_schema_is_not_served(isolated):
    """sessions.py:119-144 and 113: a disk entry keyed with a different _STATS_SCHEMA
    is ignored and the transcript is parsed again. The control in the same test shows
    that a current-schema entry with the same key IS served."""
    p = _write_lines(isolated / 's.jsonl', [_asst(usage={'input_tokens': 3, 'output_tokens': 0})])
    st = os.stat(p)
    forged = copy.deepcopy(sessions._EMPTY_STATS)
    forged['usage_by_model'] = {'forged': {'in': 999, 'out': 0, 'cache_read': 0, 'cache_create': 0}}
    stats._load_disk_cache()[p] = {'key': [st.st_mtime_ns, st.st_size, sessions._STATS_SCHEMA],
                                   'stats': forged}
    assert 'forged' in _parse(p)['usage_by_model']

    sessions._info_cache.clear()
    stats._load_disk_cache()[p]['key'] = [st.st_mtime_ns, st.st_size, 1]
    s = _parse(p)
    assert 'forged' not in s['usage_by_model']
    assert _in_out(s) == (3, 0)


def test_disk_entry_with_a_different_key_set_is_not_served(isolated):
    """sessions.py:139-140: a disk entry whose stats dict lacks a current key (here
    'branch') is ignored, so the reader never hits a KeyError on it."""
    p = _write_lines(isolated / 's.jsonl', [_asst(usage={'input_tokens': 4, 'output_tokens': 0})])
    st = os.stat(p)
    short = copy.deepcopy(sessions._EMPTY_STATS)
    del short['branch']
    short['usage_by_model'] = {'forged': {'in': 999, 'out': 0, 'cache_read': 0, 'cache_create': 0}}
    stats._load_disk_cache()[p] = {'key': [st.st_mtime_ns, st.st_size, sessions._STATS_SCHEMA],
                                   'stats': short}
    s = _parse(p)
    assert 'forged' not in s['usage_by_model']
    assert _in_out(s) == (4, 0)


def test_save_disk_cache_prunes_entries_whose_transcript_is_gone(isolated):
    """stats.py:39-48 writes only the paths that still exist and clears the dirty flag."""
    keep = _write_lines(isolated / 'keep.jsonl', [_asst()])
    gone = str(isolated / 'gone.jsonl')
    cache = stats._load_disk_cache()
    cache[keep] = {'key': [0, 0, sessions._STATS_SCHEMA], 'stats': {}}
    cache[gone] = {'key': [0, 0, sessions._STATS_SCHEMA], 'stats': {}}
    stats._cache_dirty = True
    stats.save_disk_cache()
    with open(stats.cache_file, encoding='utf-8') as f:
        on_disk = json.load(f)
    assert list(on_disk) == [keep]
    assert stats._cache_dirty is False


def test_iter_all_sessions_skips_a_listed_session_with_no_transcript(isolated, monkeypatch):
    """stats.py:235-239: a session listed by scan_sessions whose transcript is missing is
    skipped (getmtime raises OSError), and the others still come through silently."""
    folder = str(isolated)
    _write_lines(isolated / 'a.jsonl', [_asst()])
    monkeypatch.setattr(store, 'project_folder', lambda cfg, enc: folder)
    monkeypatch.setattr(store, 'transcript_path', lambda f, sid: os.path.join(f, sid + '.jsonl'))
    monkeypatch.setattr(sessions, 'scan_sessions',
                        lambda f: [(1.0, 'a', '', 1), (1.0, 'b', '', 1)])
    items = list(stats.iter_all_sessions([(0, folder, 'enc', 'cfg')], silent=True))
    assert [i[3] for i in items] == ['a']
    assert items[0][4]['count'] == 1


def test_very_large_counts_sum_exactly_as_ints(isolated):
    """stats.py:179-186 and sessions.py:246-249 keep integer arithmetic, so counts far
    past 2**53 neither round nor turn into floats."""
    big = 10 ** 15
    p = _write_lines(isolated / 's.jsonl', [
        _asst(usage={'input_tokens': big, 'output_tokens': big}),
        _asst(usage={'input_tokens': big, 'output_tokens': 1}),
    ])
    s = _parse(p)
    assert s['usage_by_model'][MODEL] == {'in': 2 * big, 'out': big + 1,
                                          'cache_read': 0, 'cache_create': 0}
    total = stats._sum_usage(s)
    assert total['in'] == 2 * big and isinstance(total['in'], int)
    cost, _exact = stats.estimate_cost(s['usage_by_model'])
    assert isinstance(cost, float) and cost > 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: stats.py:189-194 fmt_tok formats only non-negative counts, so a '
                          'negative total prints as "-1500000" rather than "-1.5M"')
def test_fmt_tok_formats_a_negative_count_like_a_positive_one(isolated):
    assert stats.fmt_tok(-1_500_000) == '-1.5M'


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: stats.py:71-72 _cost_table accepts string rates (in "3") '
                          'without float(), unlike _harness_rates at stats.py:117-118; '
                          'estimate_cost then multiplies a string and raises at stats.py:172-175')
def test_user_cost_table_with_string_rates_still_estimates(isolated, monkeypatch):
    monkeypatch.setattr(stats, 'load_settings',
                        lambda: {'cost_table': {'custom-model': {'in': '3', 'out': '15'}}})
    cost, _exact = stats.estimate_cost({'custom-model': {'in': 1000}})
    assert isinstance(cost, float)


def test_user_cost_table_ignores_non_dict_and_partial_rows(isolated, monkeypatch):
    """stats.py:68-72 takes the user table only when it is a dict and only rows that carry
    both 'in' and 'out'."""
    monkeypatch.setattr(stats, 'load_settings', lambda: {'cost_table': ['not', 'a', 'dict']})
    assert stats._cost_table() == dict(stats.COST_PER_MTOK)
    monkeypatch.setattr(stats, 'load_settings', lambda: {
        'cost_table': {'half': {'in': 1}, 'ok': {'in': 2, 'out': 3}}})
    table = stats._cost_table()
    assert 'half' not in table
    assert table['ok'] == {'in': 2, 'out': 3}


def _breakdown(monkeypatch, now, items, days=2):
    monkeypatch.setattr(stats, 'time', types.SimpleNamespace(time=lambda: now))
    monkeypatch.setattr(stats, 'iter_all_sessions', lambda entries, title='', silent=False: iter(items))
    monkeypatch.setattr(harnesses, 'instances', lambda: [])
    return stats.assemble_breakdown([(0, '/p/one', 'one', 'cfg')], days=days, silent=True)


def _item(sid, mtime, count=5, ppath='/p/one', enc='one', cfg='cfg'):
    st = {'count': count, 'title': sid, 'models': [MODEL],
          'usage_by_model': {MODEL: {'in': 10, 'out': 5, 'cache_read': 0, 'cache_create': 0}}}
    return (mtime, ppath, enc, sid, st, cfg)


def test_live_list_is_newest_first_and_capped_while_the_count_stays_true(monkeypatch):
    """stats.py:413-418 and 475-479: 'total' counts every live session, 'sessions' keeps
    the LIVE_MAX newest, newest first."""
    now = time.time()
    out = _breakdown(monkeypatch, now, [_item(f's{i}', now - i * 10) for i in range(10)])
    live = out['live']
    assert live['total'] == 10
    assert live['by_account'] == {'cfg': 10}
    assert len(live['sessions']) == stats.LIVE_MAX == 8
    assert [r['sid'] for r in live['sessions']] == [f's{i}' for i in range(8)]


def test_sessions_with_three_or_fewer_messages_are_not_live_or_recent(monkeypatch):
    """stats.py:400-418: the count > 3 gate keeps headless one-shots out of live, hours and
    the recent list."""
    now = time.time()
    out = _breakdown(monkeypatch, now, [_item('tiny', now, count=3), _item('big', now, count=4)])
    assert out['live']['total'] == 1
    assert [r['sid'] for r in out['live']['sessions']] == ['big']
    assert sum(out['hours']) == 1
    assert [r['sid'] for r in out['recent']] == ['big']


def test_live_and_hour_window_boundaries(monkeypatch):
    """stats.py:411 takes an age below 86400 for hours and stats.py:413 takes one below
    LIVE_WINDOW (600) for live, so 599 is live, 600 is not, 86399 lands in the last hour
    bucket and 86400 is out."""
    now = time.time()
    out = _breakdown(monkeypatch, now, [
        _item('live599', now - 599),
        _item('out600', now - 600),
        _item('h23', now - 86399),
        _item('gone', now - 86400),
    ])
    assert out['live']['total'] == 1
    assert sum(out['hours']) == 3
    assert out['hours'][-1] == 2
    assert out['hours'][0] == 1


def test_future_mtime_is_not_live_or_in_hours_but_still_lists_its_project(monkeypatch):
    """stats.py:410-418 drops a negative age from live and hours, while stats.py:391 and
    459 still list the project and sort it newest first."""
    now = time.time()
    out = _breakdown(monkeypatch, now, [
        _item('future', now + 3600, ppath='/p/future', enc='future'),
        _item('recent', now - 5, ppath='/p/recent', enc='recent'),
    ])
    assert [r['sid'] for r in out['live']['sessions']] == ['recent']
    assert out['live']['total'] == 1
    assert sum(out['hours']) == 1
    assert [p['enc'] for p in out['projects']] == ['future', 'recent']


def test_epoch_zero_mtime_session_is_listed_but_not_live_or_windowed(monkeypatch):
    """stats.py:410-418 gives an age far past every window, so the session is not live and
    not in the hour buckets; stats.py:391 and 459 still list its project."""
    now = time.time()
    out = _breakdown(monkeypatch, now, [_item('epoch', 0.0, ppath='/p/epoch', enc='epoch')])
    assert out['live']['total'] == 0
    assert sum(out['hours']) == 0
    assert out['totals']['tokens'] == 0
    assert out['projects'][0]['enc'] == 'epoch'
    assert out['projects'][0]['mtime'] == 0.0


def test_day_of_returns_empty_when_the_platform_cannot_render_the_timestamp():
    """stats.py:523-529 turns an unrenderable timestamp into '' rather than raising, and
    the caller then drops the session from the day rows."""
    assert stats._day_of({'last_ts': 1e20}, 0) == ''
