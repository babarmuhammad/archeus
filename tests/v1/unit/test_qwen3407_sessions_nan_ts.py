"""T-3407 · last-session store: drop non-finite timestamps when reading.

Source slice: claude_sessions/sessions.py `_well_formed` (:690-694), reached
through `_read_store` (:697-705). A NaN or infinite timestamp passes the bare
isinstance check, so the entry stays in the store and the writer's merge
(:764-768) keeps re-writing the old entry — the store never moves on.

Trigger (red before the fix): a last-session file whose only entry carries
`"timestamp": NaN` plus otherwise-valid fields is returned by `_read_store`.
The `== []` assertions in `test_nonfinite_timestamp_is_dropped_on_read` are
the mutation pins: remove the `math.isfinite` check from `_well_formed` and
they fail. The string-timestamp case pins that the isfinite call sits AFTER
the isinstance check (a str never reaches math.isfinite, so no TypeError
escapes).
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
    # the store under test is passed by explicit path, but pin the config home
    # into tmp as well so nothing here can reach a real ~/.claude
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


@pytest.mark.parametrize('bad_ts', [float('nan'), float('inf'), float('-inf')],
                         ids=['nan', 'inf', '-inf'])
def test_nonfinite_timestamp_is_dropped_on_read(tmp_path, bad_ts):
    path = _store_file(tmp_path, [_entry(timestamp=bad_ts)])
    assert sessions._read_store(path) == []


def test_finite_timestamp_still_survives_the_read(tmp_path):
    good = _entry()
    path = _store_file(tmp_path, [good])
    result = sessions._read_store(path)
    assert len(result) == 1
    assert result[0]['session_id'] == good['session_id']


def test_missing_timestamp_is_still_accepted(tmp_path):
    # timestamp absent → default 0.0 is finite; the entry keeps its old pass
    entry = _entry()
    del entry['timestamp']
    path = _store_file(tmp_path, [entry])
    result = sessions._read_store(path)
    assert len(result) == 1


def test_string_timestamp_is_refused_without_typeerror(tmp_path):
    # isinstance must refuse a str before math.isfinite ever sees it
    path = _store_file(tmp_path, [_entry(timestamp='2026-06-12T10:00:00Z')])
    assert sessions._read_store(path) == []
