"""T-3251: diffview.record rebuilds the snapshot index from an index it could not read.

Source slices under probe (claude_sessions/diffview.py, this snapshot):
  :179-181  _read_index  -> jsonstore.load(path, default=[], expect=list) with the
                            DEFAULT quarantine=True, so a file it cannot parse is MOVED
                            to index.json.corrupt-<epoch> and [] is handed back.
  :203-205  record       -> `idx = _read_index(d)`, `idx.append({...})`,
                            `_c.write_json_atomic(os.path.join(d, _INDEX), idx[-40:])`.
                            A direct write that skips jsonstore.save and its
                            `unreadable` guard.

So the one call site that reads the index and then OVERWRITES it is also the one call
site left on the destructive default: a truncated index (what a killed process leaves),
an undecodable one, a non-list document, or a locked one (routine on Windows: a second
process, an AV scan) is renamed into an unlisted `index.json.corrupt-*` — or simply
walked over — and replaced by a one-row index holding only the entry being added. The
`.prev` files stay on disk, but versions(), last_change() and the restore menu are driven
by that index, so the record of every earlier edit disappears while its content still
occupies the disk.

The four probes:
  1. test_a_corrupt_index_is_left_where_it_is_by_a_new_record
     (RED) truncated JSON / undecodable bytes -> record() is False, the bytes are
     byte-for-byte the payload, NO index.json.corrupt* name appears in the snapshots
     dir, BOTH <key>.<ts>.prev files still exist, events.record fired once naming the
     index path in `detail`.
  2. test_a_non_list_index_is_left_where_it_is_by_a_new_record
     (RED) valid JSON of the wrong shape -> the same assertions (the expect=list arm).
  3. test_a_locked_index_is_left_where_it_is_by_a_new_record
     (RED) a valid 3-row index whose open() raises PermissionError(13) -> record() is
     False, the bytes are unchanged, and os.path.abspath(index) IS in
     jsonstore.unreadable (jsonstore.py:45-46, its own OSError arm). That last
     assertion is the proof that the plain write_json_atomic at :205 walks straight
     through the guard jsonstore.save would have honoured.
  4. test_a_healthy_and_empty_indexes_still_record
     (green control, today's behaviour, required to stay) a fresh project records one
     row, three healthy records keep three rows with the newest ts last, and an index
     that parses to the EMPTY list [] still records True with one row appended — an
     empty history is a fact, not a fault. This is the probe that keeps the fix from
     becoming "if the index is empty, refuse".

Rig copied (never imported) from tests/test_gaps12_diffview_a.py (its `snap`-style
tmp_path dirs, its INDEX constant, its corrupt payload list at :97-103,
test_index_keeps_last_forty_rows) and tests/v1/unit/test_gaps27_cs_loops_a.py:68-86
(the jsonstore.unreadable reset).

Files under tmp_path only — no real ~/.claude, no account home, no credential store, no
subprocess, no threads, no sleeps, no chmod, no symlinks, no network.
jsonstore.unreadable / jsonstore.last_corruption are replaced per test, never mutated.
Signed: Qwen.
"""

import builtins
import json
import os

import pytest

from claude_sessions import diffview
from claude_sessions import events
from claude_sessions import jsonstore

SUB = diffview._SNAP_SUBDIR
INDEX = diffview._INDEX


@pytest.fixture(autouse=True)
def logged_events(monkeypatch):
    """events.record() appends to the real account log (events.path()). Capture the
    calls instead: nothing is written outside tmp_path, and the probes can assert on
    the ONE event a refusal is required to raise."""
    calls = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: (calls.append((src, msg, kw)), True)[1])
    return calls


@pytest.fixture(autouse=True)
def fault_records(monkeypatch):
    """jsonstore.unreadable / last_corruption are process-global. Replace them per
    test so a fault from one probe cannot leak into the next."""
    fresh = set()
    monkeypatch.setattr(jsonstore, 'unreadable', fresh)
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    return fresh


# ── rig ──────────────────────────────────────────────────────

def _sdir(proj):
    return os.path.join(str(proj), SUB)


def _ipath(d):
    return os.path.join(d, INDEX)


def _write_bytes(path, payload):
    with open(path, 'wb') as f:
        f.write(payload)


def _read_bytes(path):
    with open(path, 'rb') as f:
        return f.read()


def _rows(d):
    """The index as the operator would read it off the disk: parsed by THIS test,
    never by the code under test."""
    return json.loads(_read_bytes(_ipath(d)).decode('utf-8'))


def _prev_files(d, key):
    """<key>.<digits>.prev names present on disk, by plain listdir (not through
    diffview), so a probe cannot be satisfied by the code it is probing."""
    return sorted(n for n in os.listdir(d)
                  if n.startswith(key + '.') and n.endswith('.prev')
                  and n[len(key) + 1:-len('.prev')].isdigit())


def _assert_refused(logged_events, index_path):
    """A refusal must be reported, once, and must name the index it refused to touch."""
    assert len(logged_events) == 1
    src, msg, kw = logged_events[0]
    assert src == 'diffview'
    assert 'index' in msg.lower()
    assert kw.get('level') == 'warn'
    assert os.path.abspath(str(kw.get('detail'))) == os.path.abspath(index_path)


# ── 1 + 2: the index this process could not read must survive the read ────────

@pytest.mark.parametrize('payload', [
    b'{"ts": 1,',                    # truncated: what a killed write leaves behind
    b'\xff\xfe\x00 not utf-8',       # undecodable bytes
])
def test_a_corrupt_index_is_left_where_it_is_by_a_new_record(tmp_path, logged_events,
                                                             fault_records, payload):
    proj = str(tmp_path / 'proj')
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    d = _sdir(proj)
    index_path = _ipath(d)
    assert len(_prev_files(d, 'k')) == 1          # one version from the first record

    _write_bytes(index_path, payload)

    assert diffview.record(proj, None, 'k', 'v1', 'v2') is False

    # the bytes are exactly where the operator left them: not renamed, not replaced
    assert _read_bytes(index_path) == payload
    # nothing was moved aside
    assert [n for n in os.listdir(d) if n.startswith(INDEX + '.corrupt')] == []
    # and the content a restore needs is still there, BOTH versions: the one from the
    # first record and the one from the record that refused
    assert len(_prev_files(d, 'k')) == 2
    _assert_refused(logged_events, index_path)


def test_a_non_list_index_is_left_where_it_is_by_a_new_record(tmp_path, logged_events,
                                                              fault_records):
    payload = b'{"rows": []}'                     # valid JSON, the wrong top-level shape
    proj = str(tmp_path / 'proj')
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    d = _sdir(proj)
    index_path = _ipath(d)
    assert len(_prev_files(d, 'k')) == 1

    _write_bytes(index_path, payload)

    assert diffview.record(proj, None, 'k', 'v1', 'v2') is False

    assert _read_bytes(index_path) == payload
    assert [n for n in os.listdir(d) if n.startswith(INDEX + '.corrupt')] == []
    assert len(_prev_files(d, 'k')) == 2
    _assert_refused(logged_events, index_path)


def test_a_locked_index_is_left_where_it_is_by_a_new_record(tmp_path, monkeypatch,
                                                            logged_events, fault_records):
    proj = str(tmp_path / 'proj')
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    d = _sdir(proj)
    index_path = _ipath(d)
    target = os.path.abspath(index_path)
    rows = [{'ts': 1700000000 + i, 'key': 'k', 'added': i, 'removed': i} for i in range(3)]
    payload = (json.dumps(rows) + '\n').encode('utf-8')
    _write_bytes(index_path, payload)

    real_open = builtins.open

    def fake_open(path, *a, **kw):
        # ONLY this one path is locked; every other open in the process is real
        try:
            locked = os.path.abspath(str(path)) == target
        except Exception:
            locked = False
        if locked:
            raise PermissionError(13, 'locked by another process', str(path))
        return real_open(path, *a, **kw)

    monkeypatch.setattr(diffview, 'open', fake_open, raising=False)
    monkeypatch.setattr(jsonstore, 'open', fake_open, raising=False)

    # this process could not read the index: jsonstore's own OSError arm
    # (jsonstore.py:45-46) has recorded the path as unreadable
    assert jsonstore.load(index_path, default=[], expect=list) == []
    assert target in jsonstore.unreadable

    assert diffview.record(proj, None, 'k', 'v1', 'v2') is False

    assert _read_bytes(index_path) == payload
    # the guard jsonstore.save honours was ALREADY true for this path, which is the
    # proof that today's plain _c.write_json_atomic at :205 walks straight through it
    assert target in jsonstore.unreadable
    _assert_refused(logged_events, index_path)


# ── 4: the healthy paths keep working exactly as they do today ────────────────

def test_a_healthy_and_empty_indexes_still_record(tmp_path):
    proj = str(tmp_path / 'proj')
    d = _sdir(proj)

    # a fresh project: no index at all is a fresh history, not a fault
    assert diffview.record(proj, None, 'k', 'v0', 'v1') is True
    assert [r['key'] for r in _rows(d)] == ['k']

    # three healthy records accumulate, in order, newest ts last
    assert diffview.record(proj, None, 'k', 'v1', 'v2') is True
    assert diffview.record(proj, None, 'k', 'v2', 'v3') is True
    idx = diffview._read_index(d)
    assert [r['key'] for r in idx] == ['k', 'k', 'k']
    assert len(idx) == 3
    assert [r['ts'] for r in idx] == sorted(r['ts'] for r in idx)
    assert idx[-1]['ts'] == max(r['ts'] for r in idx)
    assert diffview.last_change(proj, None, 'k')['ts'] == idx[-1]['ts']

    # an index that parses to the EMPTY list is a fact and not a fault: it must be
    # written, not refused, or the fix has become "if the index is empty, refuse"
    _write_bytes(_ipath(d), b'[]')
    assert diffview.record(proj, None, 'k', 'v3', 'v4') is True
    assert len(_rows(d)) == 1
    assert _rows(d)[0]['key'] == 'k'
    assert diffview.last_change(proj, None, 'k') is not None
