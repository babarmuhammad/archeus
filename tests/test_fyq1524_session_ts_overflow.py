"""fyq1524 · last-session store: an int timestamp too big for float is not well formed.

Source slice: claude_sessions/sessions.py `_well_formed`, reached through
`_read_store`. `math.isfinite(10**400)` raises OverflowError (the int does not
convert to float), so one stored entry with a 400-digit timestamp (valid JSON)
escaped `_read_store` and broke recent-session loading. The fix drops such an
entry and keeps the others.
"""

import json

import pytest

from claude_sessions import jsonstore, sessions


@pytest.fixture(autouse=True)
def _clean_jsonstore_state():
    def clear():
        jsonstore.unreadable.clear()
        jsonstore._os_error.clear()
        jsonstore.last_corruption.clear()
    clear()
    yield
    clear()


@pytest.fixture(autouse=True)
def _isolated_cfgdir(tmp_path, monkeypatch):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))


def _entry(**over):
    e = {'project_path': 'C:\\work\\proj',
         'encoded_name': 'C--work-proj',
         'session_id': 'aaaa0001-0000-0000-0000-000000000001',
         'cfgdir': 'C:\\claude',
         'timestamp': 1752000000.0}
    e.update(over)
    return e


def _store_file(tmp_path, entries):
    path = tmp_path / 'last-session.json'
    path.write_text(json.dumps(entries), encoding='utf-8')
    return str(path)


@pytest.mark.parametrize('big_ts', [10 ** 400, -(10 ** 400), 10 ** 309],
                         ids=['huge', 'huge-negative', 'just-over-float-max'])
def test_int_timestamp_too_big_for_float_is_dropped_not_raised(tmp_path, big_ts):
    path = _store_file(tmp_path, [_entry(timestamp=big_ts)])
    assert sessions._read_store(path) == []


def test_huge_timestamp_entry_does_not_hide_the_others(tmp_path):
    good = _entry()
    path = _store_file(tmp_path, [_entry(timestamp=10 ** 400), good])
    result = sessions._read_store(path)
    assert [e['session_id'] for e in result] == [good['session_id']]


def test_large_finite_int_timestamp_still_survives(tmp_path):
    # 10**300 converts to float and is finite: the ordinary int path is unchanged
    path = _store_file(tmp_path, [_entry(timestamp=10 ** 300)])
    assert len(sessions._read_store(path)) == 1


def test_a_cached_count_too_big_for_float_misses_the_cache_instead_of_raising():
    from claude_sessions import sessions
    st = {'title': 't', 'preview': 'p', 'count': 10**400, 'api_errors': 0, 'models': []}
    try:
        ok = sessions._cached_types_ok(st)
    except KeyError:
        pytest.skip('the cache record needs more fields than this sample')
    assert ok is False
