"""fyq392 (triage r55 T-9085-9096, T-9086): a failed-stamp row that is due instead of
crashing the world pass, a '!' in a hook part refused, a locked old backup not
stopping retention, a misnamed migration refused, and ProgramW6432 read before
ProgramFiles for managed settings."""

import os
import sqlite3
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.world import worker
from archeus.harnesses import base, sources
from archeus.harnesses.claude_code import adapter as cc
from archeus.infra.db import backup

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)


def _failed(failed_at, attempts=1):
    row = SimpleNamespace(attempts=attempts, failure='error: boom', failed_at=failed_at)
    return SimpleNamespace(entity=row)


# 9085-F8: a bad failed_at stamp is due now, it does not raise out of the pass
def test_9085_f8_a_failure_with_an_unreadable_stamp_is_due():
    w = worker.World(None, actor='probe', clock=lambda: NOW.timestamp())
    assert w._due(_failed('garbage')) is True


def _spec(tmp_path, **kw):
    home = str(tmp_path / 'account-home')
    os.makedirs(home, exist_ok=True)
    kw.setdefault('account', base.AccountRef('claude_code:test', home))
    kw.setdefault('task_contract', {'action_classes': [], 'estimate': 3})
    kw.setdefault('prompt', 'p')
    return base.ExecutionSpec(execution_id=ids.new_id('execution'),
                              workdir=str(tmp_path), **kw)


# 9085-F9: '!' is refused with the other characters a double-quoted cmd part cannot carry
def test_9085_f9_a_hook_part_with_a_bang_is_refused(tmp_path):
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude')._settings(
            _spec(tmp_path, hook_settings=('C:\\a!b\\x.exe', 'hook.py')))


@pytest.fixture
def src(tmp_path):
    con = sqlite3.connect(str(tmp_path / 'src.db'))
    con.execute('CREATE TABLE t (x)')
    con.commit()
    yield con
    con.close()


# 9086-F5: one old backup that cannot be removed does not stop today's pruning
def test_9086_f5_a_locked_old_backup_does_not_stop_the_pruning(tmp_path, src, monkeypatch):
    folder = tmp_path / 'bk'
    folder.mkdir()
    for name in ['archeus-20260101.db', 'archeus-20260102.db', 'archeus-20260103.db']:
        (folder / name).write_bytes(b'x')
    real_remove = os.remove

    def locked_first(p):
        if p.endswith('20260101.db'):
            raise PermissionError(13, 'locked by a reader')
        real_remove(p)
    monkeypatch.setattr(backup.os, 'remove', locked_first)
    backup.daily(src, str(folder), today=datetime(2026, 1, 4, tzinfo=timezone.utc), keep=1)
    assert sorted(os.listdir(str(folder))) == ['archeus-20260101.db', 'archeus-20260104.db']


# 9086-F3: managed settings are read under the native Program Files, ProgramW6432 first
def test_9086_f3_managed_path_prefers_the_native_program_files(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setenv('ProgramFiles', str(tmp_path / 'x86'))
    monkeypatch.setenv('ProgramW6432', str(tmp_path / 'native'))
    assert sources.managed_path() == os.path.join(
        str(tmp_path / 'native'), 'ClaudeCode', 'managed-settings.json')
