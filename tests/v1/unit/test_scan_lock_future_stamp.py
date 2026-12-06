"""T-3180 · T-9094 F3 — a scan-lock stamp AHEAD of this clock is freshness, not staleness.

`_read_scan_lock` (claude_sessions/memory.py:234-262) decides whether the detached
memory worker is still going, and the answer carries a side effect: a lock it calls
stale is DELETED (`os.remove(p)`), and the very next `acquire_scan_lock`
(:268-290, `O_CREAT|O_EXCL` — "the claim is the same syscall as the test") then
succeeds. A wrong read is therefore not cosmetic: the GUI's on-open refresh and the
detached worker both scan and both read-modify-write the same graph/memory.json,
which is the single condition the whole lock section exists to prevent, and the
progress badge blanks to `None` mid-scan.

The finding (auth: .collab/QWEN-REVIEW-T-9094-qwen.md **F3**, memory.py:239) was that
the age was taken as `abs(time.time() - data.get('updated', 0)) < SCAN_LOCK_STALE_SEC`.
The subtraction is signed by nature — a stamp ahead of this clock means "written by a
clock that was ahead of mine", which is the definition of fresh — and `abs()` threw the
sign away, so `updated = now + 3600` became `age = 3600 >= 900`. The arm it landed in,
`stale = (alive is False) or not fresh`, reclaimed a holder whose pid is demonstrably
ALIVE the moment `fresh` went False. A laptop that slept for an hour, resumed and got
an NTP correction (or was simply moved to another zone) is the ordinary way to get
there, and this module already treats time as hostile: its neighbours use
`time.monotonic()` "because a wall-clock step would stretch or cut this limit".

STATE OF THIS TREE at the run: the reader already keeps the sign — `limit =
SCAN_LOCK_HUNG_SEC if alive else SCAN_LOCK_STALE_SEC` (:249) and `fresh = time.time()
- data.get('updated', 0) < limit` (:251), no `abs()` anywhere in the file — so the
minimal fix the card sketches is already in the source and NO source edit was made
here. Probes 1-2 are the regression pins for it: reintroducing `abs()` on the age
turns both red (the reader removes a live worker's lock and a second worker claims the
same graph). One calibration note, found by mutation: this tree bounds a LIVE holder by
`SCAN_LOCK_HUNG_SEC` (6 h) rather than by `SCAN_LOCK_STALE_SEC`, so the card's stamp —
3 × 900 s ahead — is not by itself enough to make the sign loss bite any more, and the
pins put the future stamp past the bound that applies to the holder (probe 1a past the
real hung bound, probe 1b the card's stamp with the hung bound pinned to 60 s). Verified
both ways: `abs()` back on the age fails probes 1 and 2, the shipped code passes them.
tests/test_fyq388_rows.py::test_9094_3_future_stamp_of_a_live_owner_is_not_stale pins
the same reader from one side already; nothing here repeats it — that test never checks
the removal, the acquire consequence, the dead-pid arm or the garbage-stamp arm.

Probes (1-2 are the finding, 3-7 are the contract around it):
 1. a live holder whose stamp is in the FUTURE reads as its dict and the lock file
    SURVIVES (the reader must not delete it) — at a stamp past the live holder's hung
    bound, and again at the card's 3 × SCAN_LOCK_STALE_SEC with that bound pinned down.
 2. the consequence that matters: with that same live-and-ahead lock on disk,
    `acquire_scan_lock` is refused (False) and the first worker's bytes are untouched.
 3. the reclaim arm that must keep working: a long-dead holder is None + removed
    (restates tests/test_bgscan.py:108-118 `test_stale_scan_lock_is_ignored_and_removed`).
 4. the wedge guard the fix must not loosen: a stamp that is genuinely OLD (a past
    stamp past the applicable bound) is still stale for a wedged holder, while a stamp
    10 s back keeps the badge; and a FUTURE stamp never rescues a dead pid. Restates
    tests/test_gaps15_memory_a.py:111-119 `test_aged_holder_reclaimed` — see the note
    under "Adaptation" below for the two bounds this pins.
 5. the ordinary live case: alive pid + `updated = time.time()` → the dict, file
    intact, `scan_lock_status` reports the progress string
    (restates tests/v1/unit/test_gaps27_cs_workspace_memory_b.py:113-116).
 6. the `except (TypeError, OverflowError)` arm: `updated` of `'soon'`, `None` and
    `10 ** 400` with an ALIVE pid → None + removed, i.e. a stamp that cannot be put on
    a clock is garbage and stays stale. The parametrised no-raise pin at
    tests/v1/unit/test_gaps27_cs_workspace_memory_b.py:119-124 stays green.
 7. the two arms above the block under change: no file → None; a zero-byte file whose
    mtime is seconds old → `{}` (`_claim_in_progress`, the O_EXCL-claim arm) and the
    file is left in place.

WHAT THIS COSTS, said out loud: a *merely* far-future stamp (probe 1) is trusted while
its pid lives, so the only bound on such a lock is the pid check — remove the `abs()`
naively the other way and a lock whose holder is alive can sit forever. That is
deliberate: a suspend/resume or an NTP correction can move the clock back by hours, and
any "too far ahead counts as stale" rule would reinstate this finding. A false "stale"
costs concurrent writers to one graph; a false "fresh" costs one stuck badge, and the
pid is the backstop for a pid the OS has since reused.

ADAPTATION to this tree (why probe 4 is not letter-for-letter the card): the card's
probe 4 says "monkeypatch SCAN_LOCK_STALE_SEC to 60, an *alive* pid with
`updated = time.time() - 61` → None + removed". That is the pre-H28 rule; the test it
names as its source, tests/test_gaps15_memory_a.py:111-119, has since been changed
("a LIVE holder is kept until the much longer hung bound (fyq473 / H28)") and reclaims
with a DEAD pid under `SCAN_LOCK_STALE_SEC`, while a live holder is bounded by
`SCAN_LOCK_HUNG_SEC`. Pinning the card's literal wording here would assert a behaviour
this module deliberately removed and would fail against a correct implementation. The
same boundary — "only a stamp AHEAD of this clock becomes freshness" — is pinned
strictly more strongly by the three arms probe 4 does run: an alive holder past
`SCAN_LOCK_HUNG_SEC` is reclaimed, a dead holder past `SCAN_LOCK_STALE_SEC` is
reclaimed, and a dead holder with a future stamp is reclaimed anyway. A widening that
made a *past* stamp fresh fails one of them.

Seams: `memory._pid_alive` only (monkeypatched to a fixed answer, so no process table
is probed) and the module's lock bookkeeping globals, restored by monkeypatch. Every
file lives under `tmp_path`; no process, thread, socket, sleep, real clock step,
network or real account home. Helper pattern copied (not imported) from
tests/test_gaps15_memory_a.py. Float/int arithmetic and `json` only: stable 3.10-3.14.
"""

import json
import os
import time

import pytest

from claude_sessions import memory


@pytest.fixture(autouse=True)
def _isolated_lock_state(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', set())
    monkeypatch.setattr(memory, '_scan_lock_owner', {})
    monkeypatch.setattr(memory, '_scan_lock_root', None)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)


def _proj(tmp_path, name='proj'):
    p = tmp_path / name
    p.mkdir()
    return str(p)


def _write_lock(proj, payload):
    """Put one lock file in place, exactly where the production code keeps it."""
    p = memory._scan_lock_path(proj)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    if isinstance(payload, bytes):
        with open(p, 'wb') as f:
            f.write(payload)
    else:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(payload if isinstance(payload, str) else json.dumps(payload))
    return p


def _ahead(**extra):
    """A live worker's lock whose stamp sits well AHEAD of this clock.

    How far ahead is not cosmetic: under the sign-losing reader the future stamp is
    measured as a past one, so it only bites once the absolute age passes the bound
    that applies to the holder — `SCAN_LOCK_STALE_SEC` (900 s) for a dead pid,
    `SCAN_LOCK_HUNG_SEC` (6 h) for a live one. The default here is the hung bound plus
    ten minutes: a suspend that lasted the night, or a resume whose clock was corrected
    back by hours, which is the incident the finding describes. Probe 1b pairs it with a
    pinned-down `SCAN_LOCK_HUNG_SEC` to get the same sign loss at the card's smaller
    magnitude (3 stale-windows).
    """
    d = {'pid': os.getpid(), 'started': 'x',
         'updated': time.time() + memory.SCAN_LOCK_HUNG_SEC + 600,
         'progress': 'memory 1/3'}
    d.update(extra)
    return d


# ── 1-2: the finding ─────────────────────────────────────────

def test_future_stamp_of_a_live_holder_is_fresh_and_its_lock_survives(tmp_path, monkeypatch):
    """Probe 1 — the clock step: resumed laptop, corrected clock, live worker.

    A stamp ahead of this clock is the definition of fresh, so the reader hands back
    the dict and leaves the file alone. Two magnitudes, same rule:
     a. defaults untouched, the stamp past the live holder's hung bound: `abs()` reads
        it as `age = 22200 >= 21600` → None and the lock is deleted under a live pid;
     b. the card's own stamp, 3 × SCAN_LOCK_STALE_SEC ahead, with the hung bound pinned
        to 60 so the sign loss bites at that magnitude too (`abs()` → `2700 >= 60`).
        The pin on SCAN_LOCK_HUNG_SEC is only there to lower the wall `abs()` walks
        over; the verdict under test does not depend on its value.
    """
    proj = _proj(tmp_path)
    p = _write_lock(proj, _ahead())

    data = memory._read_scan_lock(proj)

    assert isinstance(data, dict), 'a live holder with a future stamp is not stale'
    assert data['progress'] == 'memory 1/3'
    assert os.path.exists(p), 'the reader must not delete the lock of a holder that is alive'
    assert memory.scan_lock_status(proj) == 'memory 1/3', 'the badge must not blank mid-scan'

    monkeypatch.setattr(memory, 'SCAN_LOCK_HUNG_SEC', 60)
    p = _write_lock(proj, _ahead(updated=time.time() + 3 * memory.SCAN_LOCK_STALE_SEC))

    data = memory._read_scan_lock(proj)

    assert isinstance(data, dict), 'a stamp 3 stale-windows ahead of this clock is fresh'
    assert os.path.exists(p)


def test_second_worker_is_refused_while_a_live_holder_stamps_ahead(tmp_path):
    """Probe 2 — the consequence that makes probe 1 more than informational.

    The reader's verdict is consumed by `acquire_scan_lock`, which re-reads and then
    claims with O_EXCL. If the reader removes the lock, the claim succeeds and two
    scans own one graph. A refused acquire must also leave the first worker's bytes
    untouched: the second worker has no right to rewrite that progress.

    The stamp is the one from probe 1a (past the live holder's hung bound), so the
    `abs()` regression really does open the gate here instead of being hidden by the
    6 h live-holder bound.
    """
    proj = _proj(tmp_path)
    p = _write_lock(proj, _ahead(progress='memory 2/3'))
    with open(p, 'rb') as f:
        before = f.read()
    try:
        assert memory.acquire_scan_lock(proj) is False, 'a second worker must be refused'
        with open(p, 'rb') as f:
            assert f.read() == before, "the holder's own bytes are not the second worker's to write"
    finally:
        memory.clear_scan_lock(proj)


# ── 3-7: the contract the fix must not loosen ────────────────

def test_a_dead_holder_is_still_reclaimed(tmp_path, monkeypatch):
    """Probe 3 — the reclaim arm that must keep working (tests/test_bgscan.py:108-118).

    Freshness is a property of the pair (pid, stamp): a stamp this clock trusts does
    not keep a lock whose holder is gone. `stale = (alive is False) or not fresh`, so
    the dead pid alone is enough, and the file goes.
    """
    proj = _proj(tmp_path)
    monkeypatch.setattr(memory, '_pid_alive', lambda pid: False)
    p = _write_lock(proj, {'pid': 999999, 'started': 'x', 'updated': time.time(),
                           'progress': 'memory 1/3'})

    assert memory._read_scan_lock(proj) is None
    assert not os.path.isfile(p), "a dead worker's lock is reclaimed, not merely ignored"
    assert memory.scan_lock_status(proj) is None


def test_a_genuinely_old_stamp_is_stale_while_a_recent_one_is_fresh(tmp_path, monkeypatch):
    """Probe 4 — the wedge guard: the boundary the sign-keeping fix must not cross.

    Three arms, read together as "only a stamp AHEAD of this clock becomes freshness":
     a. an ALIVE holder whose stamp is older than `SCAN_LOCK_HUNG_SEC` (this tree's
        bound for a live pid — see the module docstring's ADAPTATION note) is reclaimed:
        a wedged live worker still cannot hold the graph forever;
     b. a DEAD holder older than `SCAN_LOCK_STALE_SEC` is reclaimed — the restatement of
        tests/test_gaps15_memory_a.py:111-119 `test_aged_holder_reclaimed`;
     c. a DEAD holder with a FUTURE stamp is reclaimed too: a wrong clock is freshness
        for a holder that is alive, never a pardon for one that is gone.
    Then the live case in miniature: `updated = time.time() - 10` still reads and its
    progress still reaches the badge, so none of this was bought by treating ordinary
    locks as stale.
    """
    proj = _proj(tmp_path)
    monkeypatch.setattr(memory, 'SCAN_LOCK_STALE_SEC', 60)
    monkeypatch.setattr(memory, 'SCAN_LOCK_HUNG_SEC', 60)

    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)
    p = _write_lock(proj, {'pid': 1, 'updated': time.time() - 61, 'progress': 'wedged'})
    assert memory._read_scan_lock(proj) is None
    assert not os.path.exists(p), 'a live holder past its hung bound is still a wedge'

    monkeypatch.setattr(memory, '_pid_alive', lambda pid: False)
    p = _write_lock(proj, {'pid': 999999, 'updated': time.time() - 61, 'progress': 'old run'})
    assert memory._read_scan_lock(proj) is None
    assert not os.path.exists(p), 'a dead holder past the stale window is still stale'

    p = _write_lock(proj, {'pid': 999999, 'updated': time.time() + 3600, 'progress': 'old run'})
    assert memory._read_scan_lock(proj) is None
    assert not os.path.exists(p), 'a future stamp never rescues a dead holder'

    monkeypatch.setattr(memory, '_pid_alive', lambda pid: True)
    _write_lock(proj, {'pid': 1, 'updated': time.time() - 10, 'progress': 'still going'})
    assert memory.scan_lock_status(proj) == 'still going'


def test_an_ordinary_live_lock_reads_and_reports_its_progress(tmp_path):
    """Probe 5 — the everyday case (test_gaps27_cs_workspace_memory_b.py:113-116).

    Nothing about the sign change may disturb the lock the majority of scans actually
    have: an alive pid and a stamp written moments ago.
    """
    proj = _proj(tmp_path)
    p = _write_lock(proj, {'pid': 4242, 'started': 'x', 'updated': time.time(),
                           'progress': 'still going'})

    data = memory._read_scan_lock(proj)

    assert isinstance(data, dict) and data['pid'] == 4242
    assert os.path.exists(p)
    assert memory.scan_lock_status(proj) == 'still going'


def test_a_stamp_that_cannot_be_put_on_a_clock_is_stale_not_an_exception(tmp_path):
    """Probe 6 — the `except (TypeError, OverflowError)` arm is where garbage belongs.

    `'soon'` raises TypeError on the subtraction, `10 ** 400` an OverflowError, `None`
    a TypeError; all three mean "this stamp could not have come from a clock", so they
    are staleness, not freshness and not a crash reaching the TUI. This is the case a
    sign-keeping fix must NOT fold into "ahead of me, therefore fresh": a string or an
    unrepresentable int is not a clock step. Contrast probe 1, where the stamp IS a
    legal number — there the pid check is the only bound, and that is deliberate.
    """
    proj = _proj(tmp_path)
    for updated in ('soon', None, 10 ** 400):
        p = _write_lock(proj, {'pid': 1, 'started': 'x', 'updated': updated,
                               'progress': 'memory 1/3'})
        assert memory._read_scan_lock(proj) is None, repr(updated)
        assert not os.path.exists(p), repr(updated)


def test_no_lock_and_a_fresh_empty_claim(tmp_path):
    """Probe 7 — the two arms above the block under change.

    No file at all is simply "no worker" (None, nothing to remove), and an empty lock
    file a few seconds old is another worker's O_EXCL claim whose JSON is not written
    yet — `_claim_in_progress` reads it as `{}` and must leave it in place, because
    deleting a claim is how two workers end up on one graph again.
    """
    proj = _proj(tmp_path)
    assert memory._read_scan_lock(proj) is None
    assert memory.scan_lock_status(proj) is None

    p = _write_lock(proj, '')                        # the claim: name exists, bytes not yet
    assert not os.path.getsize(p)

    assert memory._read_scan_lock(proj) == {}
    assert os.path.exists(p), 'a claim in progress is not a stale lock'
    assert memory.scan_lock_status(proj) == ''
