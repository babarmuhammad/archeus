"""T-1492 · Close the test gaps in claude_sessions/codex.py rate-limit windows,
rollout pick and login state (418-507: _rl_window, rate_limits, auth_state).

Source range: ``claude_sessions/codex.py`` lines 418-507 inclusive at tip
d90db18a. Highest-risk uncovered branches, login state and rollout reads first,
then the window label:

 1. codex.py:421-427  used_percent clamped to 0..100; non-numeric gives None
                      -> test_rl_window_clamps_percent
 2. codex.py:428-433  window label from minutes; the string and bad-value
                      fallbacks              -> test_rl_window_label_and_minutes_fallback
 3. codex.py:434      reset key order resets_at, reset_at, ''
                      -> test_rl_window_reset_keys
 4. codex.py:453-455  no home, or no sessions dir, returns []
                      -> test_rate_limits_no_sessions_dir
 5. codex.py:456-466  newest rollout by mtime across nested dirs; non-.jsonl ignored
                      -> test_rate_limits_picks_newest_rollout
 6. codex.py:473-480  the LAST record with a non-empty window list wins
                      -> test_rate_limits_last_nonempty_wins
 7. codex.py:477-478  secondary-only window kept, None primary filtered
                      -> test_rate_limits_secondary_only
 8. codex.py:495-497  no codex binary gives 'missing' and proc.run is never called
                      -> test_auth_state_no_codex_binary
 9. codex.py:498-507  run None / empty output give 'unknown'; 'not logged in' gives
                      'missing'; other text gives 'ok' -> test_auth_state_outcomes
10. codex.py:498-500  CODEX_HOME set on the copied env only when home is given
                      -> test_auth_state_sets_codex_home

Not kept as tests: codex.py:425 NaN (json accepts NaN and it clamps to 0.0; no
producer is known, so pinning 0.0 would enshrine a quirk, not a premise).

Every rollout is built under tmp_path. harnesses.exe and proc.run are faked; no
subprocess, no network, no real CODEX_HOME or home.
"""

import json
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import codex, harnesses, proc      # noqa: E402


def _rollout(home, name, lines, mtime=None):
    d = os.path.join(home, 'sessions', '2026', '11')
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, name)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        for obj in lines:
            f.write(obj if isinstance(obj, str) else json.dumps(obj))
            f.write('\n')
    if mtime is not None:
        os.utime(p, (mtime, mtime))
    return p


def _limit(primary=None, secondary=None):
    return {'payload': {'rate_limits': {'primary': primary, 'secondary': secondary}}}


def test_rl_window_clamps_percent():
    assert codex._rl_window({'used_percent': 150, 'window_minutes': 300}) == ('session', 100.0, '')
    assert codex._rl_window({'used_percent': -5, 'window_minutes': 300}) == ('session', 0.0, '')
    assert codex._rl_window({'used_percent': 'abc', 'window_minutes': 300}) is None
    assert codex._rl_window({'used_percent': None, 'window_minutes': 300}) is None
    assert codex._rl_window(None) is None


def test_rl_window_label_and_minutes_fallback():
    assert codex._rl_window({'used_percent': 10, 'window_minutes': 10080})[0] == 'weekly'
    assert codex._rl_window({'used_percent': 10, 'window_minutes': 300})[0] == 'session'
    assert codex._rl_window({'used_percent': 10, 'window_minutes': 2880})[0] == 'weekly'
    assert codex._rl_window({'used_percent': 10, 'window_minutes': 2879})[0] == 'session'
    assert codex._rl_window({'used_percent': 10, 'window_duration_mins': 10080})[0] == 'weekly'
    assert codex._rl_window({'used_percent': 10})[0] == 'limit'
    assert codex._rl_window({'used_percent': 10, 'window_minutes': '300'})[0] == 'session'
    assert codex._rl_window({'used_percent': 10, 'window_minutes': 'x'})[0] == 'limit'


def test_rl_window_reset_keys():
    assert codex._rl_window({'used_percent': 1, 'resets_at': 'A', 'reset_at': 'B'})[2] == 'A'
    assert codex._rl_window({'used_percent': 1, 'reset_at': 'B'})[2] == 'B'
    assert codex._rl_window({'used_percent': 1})[2] == ''


def test_rate_limits_no_sessions_dir(tmp_path):
    assert codex.rate_limits(None) == []
    assert codex.rate_limits('') == []
    assert codex.rate_limits(str(tmp_path)) == []


def test_rate_limits_picks_newest_rollout(tmp_path):
    home = str(tmp_path)
    _rollout(home, 'older.jsonl', [_limit({'used_percent': 90, 'window_minutes': 300})],
             mtime=1_700_000_000)
    _rollout(home, 'newer.jsonl', [_limit({'used_percent': 5, 'window_minutes': 300,
                                           'resets_at': 'X'})],
             mtime=1_800_000_000)
    _rollout(home, 'ignored.txt', [_limit({'used_percent': 99, 'window_minutes': 300})],
             mtime=1_900_000_000)
    assert codex.rate_limits(home) == [('session', 5.0, 'X')]


def test_rate_limits_last_nonempty_wins(tmp_path):
    home = str(tmp_path)
    _rollout(home, 'r.jsonl', [
        _limit({'used_percent': 10, 'window_minutes': 300}),
        _limit({'used_percent': 20, 'window_minutes': 300}),
        _limit(None, None),
        '["rate_limit"]',
    ])
    assert codex.rate_limits(home) == [('session', 20.0, '')]


def test_rate_limits_secondary_only(tmp_path):
    home = str(tmp_path)
    _rollout(home, 'r.jsonl', [
        _limit(None, {'used_percent': 7, 'window_minutes': 10080, 'resets_at': 'R'}),
    ])
    assert codex.rate_limits(home) == [('weekly', 7.0, 'R')]


def test_auth_state_no_codex_binary(monkeypatch):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: None)

    def run_must_not_be_called(*a, **kw):
        raise AssertionError('proc.run called without a codex binary')

    monkeypatch.setattr(proc, 'run', run_must_not_be_called)
    assert codex.auth_state(None) == 'missing'


def test_auth_state_outcomes(monkeypatch):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: '/fake/bin/codex')
    result = {}

    def fake_run(args, **kw):
        return result['r']

    monkeypatch.setattr(proc, 'run', fake_run)

    result['r'] = None
    assert codex.auth_state(None) == 'unknown'

    result['r'] = types.SimpleNamespace(stdout='', stderr='  \n')
    assert codex.auth_state(None) == 'unknown'

    result['r'] = types.SimpleNamespace(stdout='', stderr='Error: Not Logged In')
    assert codex.auth_state(None) == 'missing'

    result['r'] = types.SimpleNamespace(stdout='Logged in using ChatGPT\n', stderr='')
    assert codex.auth_state(None) == 'ok'


def test_auth_state_sets_codex_home(monkeypatch, tmp_path):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: '/fake/bin/codex')
    seen = {}

    def fake_run(args, *, env=None, **kw):
        seen['env'] = env
        return types.SimpleNamespace(stdout='Logged in', stderr='')

    monkeypatch.setattr(proc, 'run', fake_run)
    home = str(tmp_path / 'fake-codex-home')
    before = os.environ.get('CODEX_HOME')

    assert codex.auth_state(home) == 'ok'
    assert seen['env']['CODEX_HOME'] == home
    assert (os.environ.get('CODEX_HOME') == before) is True

    codex.auth_state(None)
    assert (seen['env'].get('CODEX_HOME') == os.environ.get('CODEX_HOME')) is True
    assert (os.environ.get('CODEX_HOME') == before) is True
