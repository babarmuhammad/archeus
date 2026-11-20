"""R52 T-2243 Qwen findings: strict xfail probes, one per finding that holds in the code.

Each probe states the behaviour the finding says is right. A probe flips to a plain test
when its guard lands; the ones kept xfail are owner decisions (see the commit messages).
"""

import os
import sqlite3
from types import SimpleNamespace

import pytest

from archeus.api import sse
from archeus.core.application import executions as X
from archeus.core.domain import entities
from archeus.core.domain.actions import Action
from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R
from archeus.infra import paths
from archeus.infra.db import backup
from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_schema as ms
from archeus.node import mxc_watchdog as wd

JOB_ID = 'e1-p1'


class _Clock:
    def __call__(self):
        return 100.0


def _armed(recorded):
    import json
    status = {'at': 100.0, 'state': wd.ARMED, 'recorded': recorded, 'rejected': {}}
    return json.dumps(status).encode('utf-8')


@pytest.mark.xfail(strict=True, reason="a blank project= filter widens the stream to every project")
def test_a_blank_project_filter_keeps_only_project_less_events():
    keep = sse.narrowing(('',), ())
    assert not keep(SimpleNamespace(project='prj_1', type='mission.created'))
    assert keep(SimpleNamespace(project=None, type='mission.created'))


class _FakeTx:
    def __init__(self, prior):
        self.prior, self.inserted = prior, []

    def where(self, cls, **kw):
        return list(self.prior) if cls is entities.UsageLedger else []

    def insert(self, entity, actor=None):
        self.inserted.append(entity)


@pytest.mark.xfail(strict=True, reason="a none-basis row from the halt hides the execution's figures")
def test_figures_on_the_execution_are_recorded_beside_an_earlier_none_row():
    tx = _FakeTx(prior=[object()])
    e = SimpleNamespace(id='exe_1', route_decision_id='rd_1', process_seq=1,
                        account_id='acc_1', usage={'input_tokens': 10, 'output_tokens': 2})
    X._ledger(tx, 'actor', e, {})
    assert [x for x in tx.inserted if x.tokens_in == 10], 'no row carries the figures'


@pytest.mark.skipif(os.name != 'nt', reason='NTFS stream names are a Windows spelling')
@pytest.mark.xfail(strict=True, reason="a deny naming a stream does not cover the plain file")
def test_a_deny_naming_a_stream_also_covers_the_plain_file():
    deny = R.rule(id='t', scope_level='GLOBAL', action_class='write_repo', decision='DENY',
                  match={'path_glob': ['evil.txt::$DATA']})
    assert R.matches(deny, Action(action_class='write_repo', target='x', paths=('evil.txt',)))


@pytest.mark.xfail(strict=True, reason="a drive letter is cut as a stream name: C:/x/y gains the spelling C/x/y")
def test_a_drive_letter_is_not_read_as_a_stream_name():
    deny = R.rule(id='t', scope_level='GLOBAL', action_class='write_repo', decision='DENY',
                  match={'path_glob': ['C/**']})
    assert not R.matches(deny, Action(action_class='write_repo', target='x', paths=('C:/x/y',)))


@pytest.mark.xfail(strict=True, reason="git clean operands are not judged: paths is None")
def test_a_git_clean_judges_its_pathspec_like_rm_does(tmp_path):
    acts, _ = C.canonicalise('Bash', {'command': 'git clean -fdx ../sibling'},
                             {'workdir': str(tmp_path), 'branch': None})
    assert acts[0].paths is not None


@pytest.mark.xfail(strict=True, reason="a negative length bound passes the integer check")
def test_a_negative_length_bound_is_refused():
    with pytest.raises(ms.SchemaError):
        ms.validator({'type': 'string', 'maxLength': -1})


@pytest.mark.xfail(strict=True, reason="an undeletable legacy .tmp raises and stops the backup")
def test_an_undeletable_legacy_tmp_does_not_stop_the_backup(tmp_path, monkeypatch):
    src = sqlite3.connect(':memory:')
    src.execute('CREATE TABLE t (a)')
    src.commit()
    dest = str(tmp_path / 'snap.db')
    stale = dest + '.tmp'
    with open(stale, 'wb') as f:
        f.write(b'debris')
    real_remove = os.remove

    def remove(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(stale):
            raise PermissionError('held by another process')
        return real_remove(path, *a, **k)

    monkeypatch.setattr(backup.os, 'remove', remove)
    backup.backup(src, dest)
    assert os.path.exists(dest)


@pytest.mark.xfail(strict=True, reason="a restarted proxy has no registrations, so it refuses its own stand-down")
def test_a_restarted_proxy_can_stand_down_its_own_armed_watch(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    channel = hb.Channel(tmp_path / 'chan')
    with open(channel.status_path, 'wb') as stream:
        stream.write(_armed([JOB_ID]))
    proxy = hb.WatchdogProxy(channel, _Clock(), max_age_s=5.0)
    assert proxy.stand_down('launch ended') is True


@pytest.mark.xfail(strict=True, reason="a PermissionError on the legacy worktree now fails the call")
def test_an_unreadable_legacy_worktree_falls_back_to_the_ulid_layout(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    project, mission = 'prj_' + '0' * 26, 'msn_' + '0' * 26
    legacy = os.path.abspath(os.path.join(str(tmp_path), 'worktrees', project, mission, '_mission'))
    real_lstat = os.lstat

    def lstat(path, *a, **k):
        if os.path.abspath(path) == legacy:
            raise PermissionError('held by another process')
        return real_lstat(path, *a, **k)

    monkeypatch.setattr(paths.os, 'lstat', lstat)
    got = paths.mission_worktree_path(project, mission)
    assert project not in got
