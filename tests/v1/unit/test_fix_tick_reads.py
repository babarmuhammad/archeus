"""OWNER-DECISIONS item 79 (audit-core F-D): the execution pass reads only the live
executions, not every row it ever wrote. Counted with a spy on the row decoder, so
no timing is involved: one `_read` (the read `tick` makes first) decodes exactly the
non-terminal rows, whatever the terminal history is.
"""

import sqlite3

import pytest

from archeus.core.domain import entities, ids
from archeus.core.execution import manager as M
from archeus.infra.db import Database, rows

TERMINAL = 300
LIVE = ('RUNNING', 'PAUSING')


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / 'archeus.db')
    database = Database.open(path)
    mid, pid, tid = ids.new_id('mission'), ids.new_id('plan'), ids.new_id('task')
    raw = sqlite3.connect(path)
    raw.execute('PRAGMA foreign_keys=ON')

    def ins(entity):
        name = rows.table(type(entity))
        promoted, body = rows.encode(entity, rows.columns(raw, name))
        v = dict(promoted, version=1, created_at='2026-11-01T00:00:00Z',
                 updated_at='2026-11-01T00:00:00Z', created_by='p', updated_by='p', body=body)
        raw.execute('INSERT INTO %s (%s) VALUES (%s)' % (
            name, ', '.join(v), ', '.join('?' * len(v))), tuple(v.values()))

    ins(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
                         state='EXECUTING'))
    ins(entities.Plan(id=pid, mission_id=mid, state='APPROVED'))
    ins(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t', title='T',
                      kind='code_change', state='RUNNING', max_attempts=2))
    states = ['ENDED_OK'] * TERMINAL + list(LIVE)
    for attempt, state in enumerate(states, start=1):
        ins(entities.Execution(id=ids.new_id('execution'), task_id=tid, mission_id=mid,
                               plan_id=pid, attempt=attempt, state=state))
    raw.commit()
    raw.close()
    yield database
    database.close()


def test_a_pass_decodes_only_the_live_executions(db, monkeypatch):
    decoded = []
    real = rows.decode

    def spy(cls, record):
        if cls is entities.Execution:
            decoded.append(record['state'])
        return real(cls, record)

    monkeypatch.setattr(rows, 'decode', spy)
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.db = db
    live, _missions = m._read()

    assert sorted(x.state for x in live) == sorted(LIVE)
    assert sorted(decoded) == sorted(LIVE)
