import json
import os
import sqlite3
import sys

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base, fake_agent, hook, sources
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter
from archeus.infra.db import Database
from archeus.infra.paths import ExecPaths

EID = 'exe_0' + 'A' * 25


class _Flaky:
    """A pooled connection whose `sql` statement fails once, before it runs."""

    def __init__(self, conn, sql):
        self._conn = conn
        self._sql = sql
        self._armed = True

    def execute(self, sql, *args):
        if sql == self._sql and self._armed:
            self._armed = False
            raise sqlite3.OperationalError('database is locked')
        return self._conn.execute(sql, *args)

    def close(self):
        self._conn.close()


def _pool_flaky(db, sql):
    with db.read() as c:
        c.execute('SELECT 1').fetchone()
    db._idle.put(_Flaky(db._idle.get(), sql))


def test_r52_t2220_a_busy_begin_leaves_the_pool_usable(tmp_path):
    db = Database.open(str(tmp_path / 'core.db'))
    try:
        _pool_flaky(db, 'BEGIN')
        with pytest.raises(sqlite3.OperationalError):
            with db.read() as c:
                c.execute('SELECT 1').fetchone()
        with db.read() as c:
            assert c.execute('SELECT 1').fetchone()[0] == 1
    finally:
        db.close()


@pytest.mark.xfail(strict=True, reason='T-2220 F2: a failed ROLLBACK leaves an open '
                   'transaction, and read() pools that connection, so every later read '
                   'fails at BEGIN')
def test_r52_t2220_a_failed_rollback_does_not_pool_the_connection(tmp_path):
    db = Database.open(str(tmp_path / 'core.db'))
    try:
        _pool_flaky(db, 'ROLLBACK')
        with pytest.raises(sqlite3.OperationalError):
            with db.read() as c:
                c.execute('SELECT 1').fetchone()
        with db.read() as c:
            assert c.execute('SELECT 1').fetchone() == (1,)
    finally:
        db.close()


@pytest.mark.xfail(strict=True, reason='T-2220 F1: the claude_code adapter writes '
                   'res/settings.json in argv() before base.spawn raises AlreadySpawned')
def test_r52_t2220_a_refused_claude_start_writes_no_config(tmp_path):
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='p',
                              workdir=str(tmp_path), task_contract={})
    paths = ExecPaths(spec.execution_id)
    os.makedirs(os.path.dirname(paths.spawning), exist_ok=True)
    with open(paths.spawning, 'w', encoding='utf-8') as f:
        f.write('{}')
    with pytest.raises(base.AlreadySpawned):
        ClaudeCodeAdapter(exe=sys.executable).start(spec)
    assert not os.path.exists(os.path.join(paths.res, 'settings.json'))


@pytest.mark.xfail(strict=True, reason='T-2220 F3: fake agent Write joins a relative '
                   'or absolute file_path onto the workdir with os.path.join, so it '
                   'writes outside the workdir')
def test_r52_t2220_a_fake_write_stays_inside_the_workdir(tmp_path, monkeypatch):
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    outside = tmp_path / 'outside.txt'
    fake_agent.write({'file_path': str(outside), 'content': 'x'})
    fake_agent.write({'file_path': '../escaped.txt', 'content': 'x'})
    assert not outside.exists()
    assert not (tmp_path / 'escaped.txt').exists()


@pytest.mark.xfail(strict=True, reason='T-2220 F5: a synced skill is recorded loaded '
                   '(opted_in) while flags disable slash commands, so the record and '
                   'the argv disagree')
def test_r52_t2220_a_synced_skill_recorded_loaded_is_not_disabled(tmp_path):
    home = tmp_path / 'home'
    work = tmp_path / 'work'
    skill = home / 'skills' / 'synced' / 'acct1' / 'hello'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text('x', encoding='utf-8')
    work.mkdir()
    inv = sources.take(str(home), str(work), [('account', 'source', 'user')],
                       managed=str(tmp_path / 'none.json'))
    loaded = [i for i in inv['items'] if i['type'] == 'skill' and i['status'] in sources.LOADED]
    assert loaded
    assert inv['flags']['disable_slash_commands'] is False


@pytest.mark.xfail(strict=True, reason='T-2220 F6: the MAX_ITEMS cut drops the tail, '
                   'which holds the opted-in MCP server the spawn is given')
def test_r52_t2220_a_truncation_keeps_the_loaded_mcp_server(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MAX_ITEMS', 2)
    managed = tmp_path / 'managed.json'
    managed.write_text(json.dumps({'permissions': {'deny': ['a', 'b', 'c']}}), encoding='utf-8')
    home = tmp_path / 'home'
    home.mkdir()
    (home / '.claude.json').write_text(
        json.dumps({'mcpServers': {'srv': {'command': 'x'}}}), encoding='utf-8')
    work = tmp_path / 'work'
    work.mkdir()
    inv = sources.take(str(home), str(work), [('account', 'mcp', 'srv')],
                       managed=str(managed))
    assert inv['truncated'] is True
    assert any(i['type'] == 'mcp_server' and i['name'] == 'srv' for i in inv['items'])


@pytest.mark.xfail(strict=True, reason='T-2220 F7: precompact.json is written in place, '
                   'so a write cut short leaves a torn record')
def test_r52_t2220_a_precompact_record_survives_a_torn_write(tmp_path, monkeypatch):
    env = {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': EID,
           'ARCHEUS_HOOK_TOKEN': 'tok'}
    hook.run({'hook_event_name': 'PreCompact', 'trigger': 'auto'}, env)
    record = os.path.join(tmp_path, 'run', 'exec', EID, hook.REQUEST_DIR, 'precompact.json')
    with open(record, encoding='utf-8') as f:
        old = f.read()

    def torn(obj, f):
        f.write('{"at": 1')
        raise OSError('killed mid-write')

    monkeypatch.setattr(hook.json, 'dump', torn)
    hook.run({'hook_event_name': 'PreCompact', 'trigger': 'manual'}, env)
    with open(record, encoding='utf-8') as f:
        now = f.read()
    assert now == old, 'precompact.json was overwritten in place and left torn'
