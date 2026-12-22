"""fyq1720: a mission's replan reads its newest failed round, records left out are counted,
and the daily backup sweeps a killed migration snapshot."""
import os
import sqlite3
import time
from types import SimpleNamespace

from archeus.core import recorded
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.core.planning import worker
from archeus.infra.db import backup

MISSION = Ref('mission', 'mis_1')


def _row(names, criterion=0, state='FAILED', subject=MISSION, execution_id=None):
    return SimpleNamespace(entity=SimpleNamespace(
        id=object(), state=state, subject=subject, execution_id=execution_id,
        criterion=criterion, criteria=(), note=None,
        checks=[{'name': n, 'result': 'fail'} for n in names]))


def test_a_mission_verified_twice_shows_the_newest_reading_of_each_criterion(monkeypatch):
    old = ['old %d' % i for i in range(recorded.FAILED_CHECKS + 1)]
    monkeypatch.setattr(recorded.rows, 'where', lambda *a, **k: [
        _row(old), _row(['fixed'], 1), _row(['new']), _row([], 1, 'PASSED'), _row(['third'], 2)])
    _attempt, checks, more, _criteria, _note = recorded.failures(None, 'pln_1', MISSION)
    assert ([c[0] for c in checks], more) == (['new', 'third'], 0)


def test_only_records_with_something_to_say_are_counted_as_left_out(monkeypatch):
    tasks = [SimpleNamespace(id='tsk_%d' % i, key='T%d' % i, state='FAILED') for i in range(3)]
    monkeypatch.setattr(worker.rows, 'where', lambda *a, **k: [
        _row([], subject=Ref('task', t.id)) for t in tasks])
    said = {'tsk_0': ['a'], 'tsk_1': [], 'tsk_2': ['b']}
    monkeypatch.setattr(worker.recorded, 'failures', lambda conn, plan, s: (
        None, [], 0, said[s.id], ''))
    monkeypatch.setattr(worker, 'RECORDS_CAP', 1)
    out = worker._records(None, 'pln_1', 'mis_1', tasks, None, Homes(()))
    assert out[-1] == 'and 2 more failed records, left out by Archeus'


def test_the_daily_backup_sweeps_a_killed_migration_snapshot(tmp_path):
    left = tmp_path / ('migration-archeus-v1-to-v2-20200101-000000.db.99.%s.tmp' % ('a' * 16))
    left.write_bytes(b'x')
    os.utime(left, (time.time() - 86400,) * 2)
    src = sqlite3.connect(':memory:')
    backup.daily(src, str(tmp_path))
    src.close()
    assert not left.exists()
