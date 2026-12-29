"""T-1641: claude_sessions/stats.py:253-324 per-project roll-up and provider helpers at ff69adf0.

Selected candidates, not measured coverage. Closest existing assertions:
tests/test_pi.py:295 and tests/test_codex.py:466 call assemble_project_usage on
one real transcript each, with one encoded project and no sort or sentinel
check. None of the tests named in the card calls _merge_ubm, _provider_tokens
or _provider_saved.
"""

import pytest

from claude_sessions import stats

TABLE = {'claude-alpha': {'in': 10.0, 'out': 20.0}, 'claude-beta': {'in': 1.0, 'out': 2.0}}


def _usage(**kw):
    u = {'in': 0, 'out': 0, 'cache_read': 0, 'cache_create': 0}
    u.update(kw)
    return u


def _item(enc, ppath, sid, count, ubm):
    return (0, ppath, enc, sid, {'count': count, 'usage_by_model': ubm}, '')


@pytest.fixture
def cost_table(monkeypatch):
    monkeypatch.setattr(stats, '_cost_table', lambda: TABLE)
    monkeypatch.setattr(stats, 'save_disk_cache', lambda: None)


def _feed(monkeypatch, items):
    monkeypatch.setattr(stats, 'iter_all_sessions',
                        lambda entries, label, silent=True: iter(items))


def test_assemble_groups_by_enc_and_sorts_by_cost(monkeypatch, cost_table, tmp_path):
    alpha, beta = str(tmp_path / 'alpha'), str(tmp_path / 'beta')
    _feed(monkeypatch, [
        _item('enc-a', alpha, 's1', 3, {'claude-beta': _usage(**{'in': 1_000_000})}),
        _item('enc-a', alpha, 's2', 4, {'claude-beta': _usage(**{'in': 1_000_000})}),
        _item('enc-b', beta, 's3', 9, {'claude-alpha': _usage(**{'in': 1_000_000, 'out': 1_000_000})}),
    ])
    rows = stats.assemble_project_usage([])
    assert [r['enc'] for r in rows] == ['enc-b', 'enc-a']
    assert rows[0]['cost'] == 30.0 and rows[1]['cost'] == 2.0
    assert rows[0]['exact'] is True and rows[1]['exact'] is True
    a = rows[1]
    assert a['sessions'] == 2 and a['msgs'] == 7
    assert a['usage'] == _usage(**{'in': 2_000_000})
    assert a['usage_by_model'] == {'claude-beta': _usage(**{'in': 2_000_000})}
    assert a['name'] == 'alpha'


def test_merge_ubm_missing_keys_and_none_source(monkeypatch):
    dst = {'m': _usage(**{'in': 1})}
    stats._merge_ubm(dst, {'m': {'in': 2}, 'n': {'out': 5}})
    assert dst['m'] == _usage(**{'in': 3})
    assert dst['n'] == _usage(out=5)
    before = {k: dict(v) for k, v in dst.items()}
    stats._merge_ubm(dst, None)
    assert dst == before


def test_provider_tokens_excludes_anthropic(monkeypatch):
    ubm = {
        'claude-beta': {'in': 5, 'out': 5},
        'qwen3-coder': {'in': 10, 'out': 20, 'cache_read': 7, 'cache_create': 0},
    }
    assert stats._provider_tokens(ubm) == 37
    assert stats._provider_tokens(None) == 0


def test_provider_saved_uses_guess_rates_and_multipliers(monkeypatch):
    ubm = {
        'claude-beta': {'in': 1_000_000},
        'qwen3-coder': {'in': 1_000_000, 'out': 1_000_000,
                        'cache_read': 1_000_000, 'cache_create': 1_000_000},
    }
    r = stats._GUESS_RATES
    expected = (r['in'] + r['out'] + r['in'] * stats.CACHE_READ_MULT
                + r['in'] * stats.CACHE_WRITE_MULT)
    assert stats._provider_saved(ubm) == pytest.approx(expected)
    assert stats._provider_saved(None) == 0.0


def test_assemble_stops_on_partial_sentinel(monkeypatch, cost_table, tmp_path):
    ppath = str(tmp_path / 'alpha')
    s1 = _item('enc-a', ppath, 's1', 2, {'claude-beta': _usage(**{'in': 1})})
    s2 = _item('enc-a', ppath, 's2', 5, {'claude-beta': _usage(**{'in': 1})})
    _feed(monkeypatch, [s1, None, s2])
    rows = stats.assemble_project_usage([])
    assert len(rows) == 1
    assert rows[0]['sessions'] == 1 and rows[0]['msgs'] == 2
