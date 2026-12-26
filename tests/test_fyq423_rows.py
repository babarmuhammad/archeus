import os
import sqlite3
import subprocess
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.infra.db import migrate
from claude_sessions import loops, memory, proc


def test_a_case_drifted_migration_name_is_a_step(tmp_path):
    d = tmp_path / 'mig'
    d.mkdir()
    (d / '0001_init.sql').write_text('CREATE TABLE a (x);', encoding='utf-8')
    (d / '0002_add.sql').write_text('CREATE TABLE b (x);', encoding='utf-8')
    (d / '0003_Rename.sql').write_text('CREATE TABLE c (x);', encoding='utf-8')
    found = migrate.migrations(str(d))
    assert [(v, f) for v, f, _s in found] == [(1, '0001_init.sql'), (2, '0002_add.sql'),
                                              (3, '0003_Rename.sql')]
    assert migrate.migrate(sqlite3.connect(':memory:'), directory=str(d)) == 3


class _Tab:
    def __init__(self, monkeypatch):
        self.text = ''
        self.writes = []
        monkeypatch.setattr(loops.proc, 'WINDOWS', False)
        monkeypatch.setattr(loops.proc, 'run', self._run)

    def _run(self, argv, **kw):
        if argv == ['crontab', '-l']:
            return SimpleNamespace(returncode=0, stdout=self.text, stderr='')
        self.writes.append(kw['stdin'])
        self.text = kw['stdin']
        return SimpleNamespace(returncode=0, stdout='', stderr='')


def test_cron_refuses_an_interval_it_cannot_express(monkeypatch):
    tab = _Tab(monkeypatch)
    for interval in ('59m', '90m', '45m', '5h', '2000m', '2880m'):
        ok, msg = loops.schedule('abc123', interval, '')
        assert ok is False and 'cannot express' in msg, (interval, msg)
    assert tab.writes == []


def test_cron_writes_the_exact_divisor_specs(monkeypatch):
    tab = _Tab(monkeypatch)
    for interval in ('5m', '60m', '1440m'):
        assert loops.schedule('abc123', interval, '')[0] is True
    specs = [' '.join(w.splitlines()[-1].split()[:5]) for w in tab.writes]
    assert specs == ['*/5 * * * *', '0 */1 * * *', '0 3 */1 * *']


@pytest.mark.parametrize('windows', [True, False])
def test_bg_worker_gets_its_own_session_off_windows(monkeypatch, tmp_path, windows):
    seen = {}

    def fake_popen(args, **kw):
        seen.update(kw)
        return object()
    monkeypatch.setattr(proc, 'WINDOWS', windows)
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: None)
    monkeypatch.setattr(subprocess, 'Popen', fake_popen)
    memory._bg_spawned.clear()
    assert memory.spawn_background_worker(str(tmp_path), '') is not None
    assert seen['start_new_session'] is (not windows)
