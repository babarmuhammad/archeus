"""T-1738: round-27 gap probes on `archeus/infra/db/writer.py`, the branches no test pins.

Probes, highest risk first (file:line are the source lines probed):
- P1 writer.py:404 `close(drain=False)` calls `set_exception` on every queued future;
  a future the caller cancelled while queued raises InvalidStateError there, close()
  raises, and the queued command after it still runs (strict xfail, a source defect).
- P2 writer.py:454 the thread's `finally` does the same `set_exception` for what is
  queued behind a SystemExit; a cancelled queued future raises there, so the futures
  behind it are never answered and `conn.close()` at writer.py:455 is skipped (strict
  xfail, a source defect, reasoned from the code and the reproduced P2 hang).
- P3 writer.py:149-156 `insert_token` writes `created_by = actor.id` without the
  `_principal` check that `insert`, `update` and `transition` run; an execution id is
  stored as the creating principal (strict xfail, a source defect against the rule
  test_writer.py pins for every other write).
- P4 writer.py:464 and 484-487 a replayed keyed command moves no `commit_count` and
  wakes no waiter; its replay flag is set.
- P5 writer.py:477-488 a command that raises after appending events moves no
  `commit_count` and leaves a parked `wait_commit` asleep until its own timeout.
- P6 writer.py:380-383 `wait_commit` with no commit returns the unchanged count at its
  deadline, and returns at once when `until()` is already true.
- P7 writer.py:271-273 a `proof` that is not a `TransitionProof` is refused, and nothing
  is written.
- P8 writer.py:274-281 a guarded-edge proof is taken only for its own row, version and
  guard; a wrong version, row or guard is refused with nothing written; the matching
  proof is taken and its guard name and reason reach the event payload.
- P9 writer.py:360-361 and 394-396 a writer closed with drain refuses `submit` and
  `execute`, and a second `close` returns at once.

Not probed: `committed` counts a replayed keyed command as committed (writer.py:441, a
counter no code reads; intent unclear, so not pinned here). `insert_token` and
`revoke_tokens` do not set `Tx.mutated`, so a command that only moves credentials
commits with no event (writer.py:149-162; tokens are not entities, so left alone).

The writer is real and so is SQLite; nothing is faked, no OS call, no network, no real
home dir (tests/v1/conftest.py sets ARCHEUS_HOME per test). Every thread is joined or
bounded by a timeout, and each xfail reproduces through the real writer.
"""

import json
import threading
import time

import pytest

from archeus.core.application import commands
from archeus.core.domain import entities, ids, states
from archeus.core.domain.values import Ref
from archeus.infra.db import connection, migrate, writer
from archeus.infra.db.writer import InvalidTransition, WriterClosed

WAIT = 10


def _writer(path, **kw):
    def open_conn():
        conn = connection.connect(path)
        migrate.migrate(conn)
        return conn
    return writer.Writer(open_conn, **kw)


def _rows(path, sql, params=()):
    c = connection.connect(path, readonly=True)
    try:
        return [tuple(r) for r in c.execute(sql, params)]
    finally:
        c.close()


def _until(predicate, timeout=WAIT):
    deadline = time.time() + timeout
    while time.time() < deadline and not predicate():
        time.sleep(0.01)
    return predicate()


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def _move(tx, *, actor, mission_id, to, proof=None):
    row, _ = tx.transition(entities.Mission, mission_id, to, actor=actor, reason='probe',
                           proof=proof)
    return row.version


def _to_planning(w, actor):
    mid = w.execute(commands.create_mission,
                    {'actor': actor, 'title': 't', 'objective': 'o'})['id']
    for to in ('UNDERSTANDING', 'CONTEXT_GATHERING', 'REASONING', 'PLANNING'):
        w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': to})
    return mid


# ── P1: close(drain=False) with a cancelled queued future ──


@pytest.mark.xfail(strict=True, reason=(
    "writer.py:404 close(drain=False) calls set_exception on a future the caller "
    "cancelled while it was queued: InvalidStateError escapes close(), and the command "
    "queued after it still runs although drain=False promised it would not"))
def test_p1_close_without_drain_survives_a_cancelled_queued_command(tmp_path):
    w = _writer(str(tmp_path / 'p1.db'))
    gate, ran = threading.Event(), []
    try:
        w.submit(lambda tx, *, g: g.wait(5), {'g': gate})
        assert _until(lambda: w.pending() == 0)
        dropped = w.submit(lambda tx: ran.append('dropped'))
        kept = w.submit(lambda tx: ran.append('kept'))
        assert dropped.cancel()
        w.close(drain=False, timeout=0.5)
        gate.set()
        with pytest.raises(WriterClosed):
            kept.result(WAIT)
        assert ran == []
    finally:
        gate.set()
        w._q.put(writer._STOP)
        w._thread.join(WAIT)


# ── P2: SystemExit with a cancelled queued future ──


@pytest.mark.filterwarnings('ignore::pytest.PytestUnhandledThreadExceptionWarning')
@pytest.mark.xfail(strict=True, reason=(
    "writer.py:454 the thread's finally calls set_exception on each queued future; one "
    "cancelled while queued raises InvalidStateError there, so the futures behind it are "
    "never answered and writer.py:455 conn.close() is never reached"))
def test_p2_a_shutdown_answers_every_queued_future_even_a_cancelled_one(tmp_path):
    w = _writer(str(tmp_path / 'p2.db'))
    gate = threading.Event()

    def leave(tx, *, g):
        g.wait(5)
        raise SystemExit(1)
    try:
        first = w.submit(leave, {'g': gate})
        assert _until(lambda: w.pending() == 0)
        cancelled = w.submit(lambda tx: None)
        behind = w.submit(lambda tx: None)
        assert cancelled.cancel()
        gate.set()
        with pytest.raises(SystemExit):
            first.result(WAIT)
        with pytest.raises(WriterClosed):
            behind.result(3)
    finally:
        gate.set()
        w._thread.join(WAIT)


# ── P3: insert_token takes an execution id as the creating principal ──


def _mint(tx, *, principal_id, actor):
    tx.insert_token(token_hash='a' * 64, kind='device', principal_id=principal_id,
                    scopes=['read'], actor=actor)


def test_p3_control_insert_token_by_a_principal_is_stored(tmp_path):
    path = str(tmp_path / 'p3c.db')
    w = _writer(path)
    try:
        pid = w.execute(commands.register_principal, {'kind': 'system'})['id']
        w.execute(_mint, {'principal_id': pid, 'actor': Ref('user_device', pid)})
    finally:
        w.close()
    assert _rows(path, 'SELECT created_by FROM tokens') == [(pid,)]


@pytest.mark.xfail(strict=True, reason=(
    "writer.py:149-156 insert_token stores created_by = actor.id without _principal(), "
    "unlike insert/update/transition; an execution id becomes the creating principal, "
    "against the principal-only rule test_writer.py pins"))
def test_p3_insert_token_refuses_an_execution_as_its_actor(tmp_path):
    path = str(tmp_path / 'p3.db')
    w = _writer(path)
    try:
        pid = w.execute(commands.register_principal, {'kind': 'system'})['id']
        with pytest.raises(ValueError, match='principal id'):
            w.execute(_mint, {'principal_id': pid,
                              'actor': Ref('execution', ids.new_id('execution'))})
    finally:
        w.close()
    assert _rows(path, 'SELECT COUNT(*) FROM tokens') == [(0,)]


# ── P4: a replayed keyed command moves no commit count ──


def test_p4_a_replayed_keyed_command_moves_no_commit_count_and_wakes_nobody(tmp_path, actor):
    w = _writer(str(tmp_path / 'p4.db'))
    try:
        args = {'actor': actor, 'title': 't', 'objective': 'o'}
        first = w.execute(commands.create_mission, args, idempotency_key='k', timeout=WAIT)
        seen = w.commit_count
        again = w.submit(commands.create_mission, args, idempotency_key='k')
        assert again.result(WAIT) == first and again.replayed is True
        assert w.commit_count == seen
        t0 = time.monotonic()
        assert w.wait_commit(seen, 0.3) == seen
        assert time.monotonic() - t0 >= 0.25
    finally:
        w.close()


# ── P5: a command that raises after writing moves no commit count, wakes nobody ──


def test_p5_a_failed_command_after_its_events_wakes_no_waiter(tmp_path, actor):
    w = _writer(str(tmp_path / 'p5.db'))
    got, t0 = [], []
    try:
        seen = w.commit_count

        def waiter():
            t0.append(time.monotonic())
            got.append(w.wait_commit(seen, 1.5))
        t = threading.Thread(target=waiter)
        t.start()
        assert _until(lambda: t0)

        def fail(tx, *, actor):
            commands.create_mission(tx, actor=actor, title='t', objective='o')
            raise RuntimeError('after the event')
        with pytest.raises(RuntimeError, match='after the event'):
            w.execute(fail, {'actor': actor}, timeout=WAIT)
        t.join(WAIT)
        assert got == [seen] and w.commit_count == seen
        assert time.monotonic() - t0[0] >= 1.0
    finally:
        w.close()
    assert _rows(str(tmp_path / 'p5.db'), 'SELECT COUNT(*) FROM missions') == [(0,)]


# ── P6: wait_commit returns at its deadline, and at once when until() holds ──


def test_p6_wait_commit_returns_the_unchanged_count_at_its_deadline(tmp_path):
    w = _writer(str(tmp_path / 'p6.db'))
    try:
        seen = w.commit_count
        t0 = time.monotonic()
        assert w.wait_commit(seen, 0.2) == seen
        assert 0.15 <= time.monotonic() - t0 < 5
        t0 = time.monotonic()
        assert w.wait_commit(seen, 5, until=lambda: True) == seen
        assert time.monotonic() - t0 < 2
    finally:
        w.close()


# ── P7 and P8: transition proofs ──


def test_p7_a_proof_that_is_not_a_transition_proof_is_refused(tmp_path, actor):
    path = str(tmp_path / 'p7.db')
    w = _writer(path)
    try:
        mid = w.execute(commands.create_mission,
                        {'actor': actor, 'title': 't', 'objective': 'o'})['id']
        before = _rows(path, 'SELECT COUNT(*) FROM events')
        with pytest.raises(InvalidTransition, match='not a TransitionProof'):
            w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': 'UNDERSTANDING',
                              'proof': 'a string, not a proof'})
        assert _rows(path, 'SELECT COUNT(*) FROM events') == before
    finally:
        w.close()


def test_p8_a_guarded_edge_is_taken_only_for_its_own_row_version_and_guard(tmp_path, actor):
    path = str(tmp_path / 'p8.db')
    w = _writer(path)
    try:
        mid = _to_planning(w, actor)
        other = w.execute(commands.create_mission,
                          {'actor': actor, 'title': 't', 'objective': 'o'})['id']
        trigger, guard = next((t, g) for f, dest, t, g in states.edges('mission')
                              if f == 'PLANNING' and dest == 'APPROVED' and g)

        def proof(**over):
            fields = dict(entity_id=mid, version=5, frm='PLANNING', to='APPROVED',
                          trigger=trigger, guard=guard, guard_reason='judged')
            fields.update(over)
            return states.TransitionProof(**fields)

        before = _rows(path, 'SELECT COUNT(*) FROM events')
        for bad in (proof(version=4), proof(entity_id=other), proof(guard='no_such_guard'),
                    proof(trigger='no_such_trigger')):
            with pytest.raises(InvalidTransition, match='another edge, row or version'):
                w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': 'APPROVED',
                                  'proof': bad})
        assert _rows(path, 'SELECT COUNT(*) FROM events') == before
        assert _rows(path, 'SELECT version, state FROM missions WHERE id = ?',
                     (mid,)) == [(5, 'PLANNING')]

        assert w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': 'APPROVED',
                                 'proof': proof()}) == 6
        (payload,) = [json.loads(r[0]) for r in _rows(
            path, "SELECT payload FROM events WHERE type = 'mission.state_changed' "
                  "AND subject_id = ? AND payload LIKE '%guard%'", (mid,))]
        assert payload['guard'] == {'name': guard, 'reason': 'judged'}
    finally:
        w.close()


# ── P9: a writer closed with drain refuses work, and a second close is a no-op ──


def test_p9_a_closed_writer_refuses_work_and_a_second_close_returns_at_once(tmp_path):
    w = _writer(str(tmp_path / 'p9.db'))
    w.close()
    with pytest.raises(WriterClosed):
        w.submit(lambda tx: None)
    with pytest.raises(WriterClosed):
        w.execute(lambda tx: None, timeout=WAIT)
    t0 = time.monotonic()
    w.close()
    assert time.monotonic() - t0 < 2
    assert not w._thread.is_alive()
