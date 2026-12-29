# Triage r56 T-9098-9200 OPEN-FREE rows built in fyq438: one red test per row.
import os
import sqlite3

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.infra import discovery, paths
from archeus.infra.artifacts import store
from archeus.infra.db import migrate


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = str(tmp_path / 'home')
    monkeypatch.setenv('ARCHEUS_HOME', h)
    return h


def test_a_removal_of_a_core_derived_name_drops_it(home, tmp_path):
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='go',
                              workdir=str(tmp_path), env={'HOME': None})
    out = base._isolated_env(spec, base.ExecPaths(spec.execution_id))
    assert 'HOME' not in out


def test_a_failed_migration_step_rolls_back_and_releases_the_transaction(tmp_path, monkeypatch):
    sql_dir = tmp_path / 'sql'
    sql_dir.mkdir()
    (sql_dir / '0001_init.sql').write_text('CREATE TABLE t (x);')
    monkeypatch.setitem(migrate.PY_STEPS, 1, lambda conn: 1 / 0)
    conn = sqlite3.connect(str(tmp_path / 'db.sqlite'), isolation_level=None)
    try:
        with pytest.raises(ZeroDivisionError):
            migrate.migrate(conn, directory=str(sql_dir))
        assert not conn.in_transaction
        assert conn.execute("SELECT count(*) FROM sqlite_master WHERE name = 't'"
                            ).fetchone() == (0,)
    finally:
        conn.close()


def test_the_local_token_is_flushed_to_disk_before_it_is_renamed(home, monkeypatch):
    synced = []
    real_fsync = os.fsync
    monkeypatch.setattr(os, 'fsync', lambda fd: (synced.append(fd), real_fsync(fd)))
    discovery.write_local_token('tok-value')
    assert synced
    assert discovery.read_local_token() == 'tok-value'


def test_a_failed_blob_write_leaves_no_tmp_file(tmp_path, monkeypatch):
    def refuse(src, dst):
        raise OSError('locked')
    monkeypatch.setattr(store.os, 'replace', refuse)
    monkeypatch.setattr(store.time, 'sleep', lambda s: None)
    with pytest.raises(OSError):
        store.put(b'payload', home=str(tmp_path))
    leftovers = [f for _root, _dirs, files in os.walk(str(tmp_path))
                 for f in files if f.endswith('.tmp')]
    assert leftovers == []


def test_an_unresolvable_archeus_home_refuses_instead_of_skipping_the_legacy_check(tmp_path,
                                                                                    monkeypatch):
    real = os.path.realpath
    target = str(tmp_path / 'home')

    def denied(p, *a, **kw):
        if os.path.abspath(str(p)) == os.path.abspath(target):
            raise OSError('access denied')
        return real(p, *a, **kw)
    monkeypatch.setattr(os.path, 'realpath', denied)
    with pytest.raises(ValueError):
        paths.archeus_home(environ={'ARCHEUS_HOME': target}, platform='linux')


def test_a_worktree_leaf_that_is_not_a_plain_directory_is_refused(home):
    project, mission = ids.new_id('project'), ids.new_id('mission')
    ulid = mission.split('_', 1)[-1]
    leaf = 'wt-leaf'
    os.makedirs(os.path.join(home, 'worktrees', ulid))
    with open(os.path.join(home, 'worktrees', ulid, leaf), 'w') as f:
        f.write('not a directory')
    with pytest.raises(paths.NotPlainDir):
        paths._worktree(project, mission, leaf)
