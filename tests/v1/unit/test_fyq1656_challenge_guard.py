"""fyq1656 (Q378, Qwen 9561-F8): REASONING -> BLOCKED by `challenge_raised` is guarded
like `plan_denied`, so a mission cannot become BLOCKED without a recorded challenge.

Pins the table row (states.py `_GUARDED`), the writer refusal with no proof (the
free-or-edges pick in writer.py transition), and the guard itself (guards.py)."""

import pytest

from archeus.core.application import commands
from archeus.core.domain import entities, ids, states
from archeus.core.domain.values import Ref
from archeus.infra.db import connection, migrate, writer
from archeus.infra.db.writer import InvalidTransition


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def _move(tx, *, actor, mission_id, to, proof=None):
    row, _ = tx.transition(entities.Mission, mission_id, to, actor=actor, reason='probe',
                           proof=proof)
    return row.version


def _reasoning(tmp_path, actor):
    path = str(tmp_path / 'fyq1656.db')

    def open_conn():
        conn = connection.connect(path)
        migrate.migrate(conn)
        return conn
    w = writer.Writer(open_conn)
    mid = w.execute(commands.create_mission,
                    {'actor': actor, 'title': 't', 'objective': 'o'})['id']
    for to in ('UNDERSTANDING', 'CONTEXT_GATHERING', 'REASONING'):
        w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': to})
    return w, mid


def test_the_challenge_edge_is_guarded_in_the_table():
    guards = {g for f, t, trig, g in states.edges('mission')
              if (f, t, trig) == ('REASONING', 'BLOCKED', 'challenge_raised')}
    assert guards == {'challenge_raised'}


def test_a_challenge_is_refused_without_a_proof(tmp_path, actor):
    w, mid = _reasoning(tmp_path, actor)
    try:
        with pytest.raises(InvalidTransition, match='guarded by challenge_raised'):
            w.execute(_move, {'actor': actor, 'mission_id': mid, 'to': 'BLOCKED'})
    finally:
        w.close()


def test_the_guard_passes_only_with_a_recorded_challenge():
    from archeus.core.domain.guards import MissionFacts, challenge_raised
    blank = MissionFacts()
    assert not challenge_raised(None, blank).passed
    got = challenge_raised(None, MissionFacts(challenge='msg_recorded'))
    assert got.passed and 'msg_recorded' in got.reason
