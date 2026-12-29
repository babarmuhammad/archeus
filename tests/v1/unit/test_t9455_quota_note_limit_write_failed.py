"""T-3337 (PROPOSED-455-4): `note_limit` in claude_sessions/quota.py drops the
bool returned by `_c.write_json_atomic(latch_file(), d)` and returns `True`
unconditionally, so a refused account whose latch file could not be written is
reported as recorded and every other process keeps spending it.

`write_json_atomic` (claude_sessions/config.py) delegates to `write_atomic`,
whose OSError handling returns False rather than raising ("Returns True on
success"); that returned bool is the only channel through which a full disk, a
read-only filesystem or a denied rename can reach the caller. Probe 1 is the
defect probe; probes 2-6 pin the behaviour the two-line fix must not disturb.

Rig copied (never imported) from tests/test_fyq544_quota.py: module state is
replaced per test with monkeypatch.setattr, never .clear()ed, so nothing leaks.
The explicit `ttl` keeps the probe out of `_window_reset_ts`/`worst_window` and
the usage poller entirely; `cfgdir` keeps `_key`/`resolve_config_dir` inside
tmp_path. No subprocess, no network, no thread, no sleep.
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from claude_sessions import jsonstore  # noqa: E402
from claude_sessions import quota  # noqa: E402


def _rig(tmp_path, monkeypatch):
    latch = str(tmp_path / 'archeus-limits.json')
    monkeypatch.setattr(quota, 'latch_file', lambda: latch)
    monkeypatch.setattr(quota, '_observed', {})
    monkeypatch.setattr(quota, '_window_observed', {})
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    return latch


def test_a_latch_write_that_reports_failure_is_reported_to_the_caller(tmp_path, monkeypatch):
    # DEFECT probe. `write_json_atomic` returning False is write_atomic's
    # documented contract for an OSError (disk full, read-only fs, denied
    # rename, foreign file on the name); note_limit must not call that success.
    latch = _rig(tmp_path, monkeypatch)
    written = []

    def failing(path, obj, **kw):
        written.append((path, obj))
        return False

    monkeypatch.setattr(quota._c, 'write_json_atomic', failing)
    cfg = str(tmp_path / 'cfg')

    assert quota.note_limit(cfgdir=cfg, window=True, ttl=30) is False
    # the probe cannot pass by the write never being attempted
    assert len(written) == 1
    assert written[0][0] == latch


def test_a_refused_account_that_was_not_written_is_not_latched_for_anyone_else(tmp_path, monkeypatch):
    # The harm, in the reader's words: after the failed write the durable
    # latch really is empty for every other process. Green today and must stay
    # green; a "fix" that made the caller raise would satisfy probe 1 and break
    # nothing here, which is why probe 1 asserts `is False` and not `raises`.
    latch = _rig(tmp_path, monkeypatch)

    def failing(path, obj, **kw):
        return False

    monkeypatch.setattr(quota._c, 'write_json_atomic', failing)
    cfg = str(tmp_path / 'cfg')

    # the return value is probe 1's assertion; this probe is the reader's
    # view, and is green before the fix and must stay green after it
    quota.note_limit(cfgdir=cfg, window=True, ttl=30)
    monkeypatch.setattr(quota, '_latch', (0.0, {}))  # force a cold read
    assert quota._latch_get(quota._key(cfg)) == (0.0, False)
    assert not os.path.exists(latch)


def test_a_successful_write_still_reports_success_and_writes_the_entry(tmp_path, monkeypatch):
    # GREEN control: pins the happy path's shape so a fix cannot rewrite the
    # payload while adding its guard.
    latch = _rig(tmp_path, monkeypatch)
    written = []

    def ok(path, obj, **kw):
        written.append(obj)
        return True

    monkeypatch.setattr(quota._c, 'write_json_atomic', ok)
    cfg = str(tmp_path / 'cfg')

    assert quota.note_limit(cfgdir=cfg, window=True, ttl=30) is True
    assert len(written) == 1
    payload = written[0][list(written[0])[0]]
    assert payload['window'] is True
    assert payload['until'] > time.time()


def test_a_corrupt_latch_file_is_still_refused_before_any_write(tmp_path, monkeypatch):
    # GREEN control on the `jsonstore.unreadable` arm: the latch file exists
    # but reads as a fault (jsonstore.load records the OSError there), so
    # note_limit short-circuits before writing. Proves the new False arm did
    # not become the only False path.
    latch = _rig(tmp_path, monkeypatch)
    os.mkdir(latch)  # open() on a directory is an OSError: the path is unreadable
    monkeypatch.setattr(jsonstore, 'unreadable', {os.path.abspath(latch)})
    written = []

    def ok(path, obj, **kw):
        written.append(obj)
        return True

    monkeypatch.setattr(quota._c, 'write_json_atomic', ok)
    cfg = str(tmp_path / 'cfg')

    assert quota.note_limit(cfgdir=cfg, window=True, ttl=30) is False
    assert written == []


def test_a_write_that_raises_is_still_reported_as_a_failure(tmp_path, monkeypatch):
    # GREEN control on the OTHER failure arm (`except Exception: return False`
    # at the foot of note_limit). Required so the change cannot "fix" the case
    # by wrapping the write in its own try/except Exception: return False,
    # which would make the two distinct arms indistinguishable: keep
    # write_json_atomic returning, not raising.
    latch = _rig(tmp_path, monkeypatch)

    def boom(path, obj, **kw):
        raise OSError('disk full')

    monkeypatch.setattr(quota._c, 'write_json_atomic', boom)
    cfg = str(tmp_path / 'cfg')

    assert quota.note_limit(cfgdir=cfg, window=True, ttl=30) is False


def test_the_expired_entries_still_get_dropped_on_the_way_past(tmp_path, monkeypatch):
    # GREEN control on the expired-entry sweep: the payload written must hold
    # the live foreign entry plus this account only. Catches a fix that
    # reorders the read-modify-write.
    latch = _rig(tmp_path, monkeypatch)
    with open(latch, 'w') as f:
        json.dump({'other': {'until': time.time() - 10, 'window': True},
                   'live': {'until': time.time() + 3600, 'window': False}}, f)
    monkeypatch.setattr(quota, '_latch', (0.0, {}))  # force a cold read
    written = []

    def ok(path, obj, **kw):
        written.append(obj)
        return True

    monkeypatch.setattr(quota._c, 'write_json_atomic', ok)
    cfg = str(tmp_path / 'cfg')

    assert quota.note_limit(cfgdir=cfg, window=True, ttl=30) is True
    assert len(written) == 1
    assert set(written[0]) == {'live', quota._key(cfg)}
