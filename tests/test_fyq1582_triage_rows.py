"""fyq1582: rows of the Qwen triage T-2767 (F2, F5) and T-2768 (F6 strict Account read, F7, F10).

- F2 (jsonstore): a move-aside that fails with an OS error marks the path as an OS error too,
  so the flag clears once the file is gone (save() then writes).
- F5 (jsonstore): a corrupt file that vanished before the move is logged as "gone", not as
  "(move failed)".
- F6 (executions.accounts_tick): one Account row with a stamp that is not a time skips that
  row; the other accounts still move.
- F7 (fake harness): a stream whose `started` carries no pid still yields its own events, so
  a limit in it owns the end.
- F10 (a0c_common.arm_csp): arm a refuses when the product CSP already has the token in
  script-src (no duplicate), and the check is on the script-src directive.
"""
import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import events as cs_events, jsonstore  # noqa: E402
from archeus.harnesses.fake import FakeHarness  # noqa: E402

RUN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'tools', 'v2_research', 'a0c_run')


@pytest.fixture
def fresh_state(monkeypatch):
    for name in ('unreadable', '_os_error'):
        monkeypatch.setattr(jsonstore, name, set())
    monkeypatch.setattr(jsonstore, '_reason', {})
    monkeypatch.setattr(jsonstore, 'last_corruption', {})


# F2 -------------------------------------------------------------------------------

def test_a_failed_move_aside_clears_once_the_file_is_gone(tmp_path, fresh_state, monkeypatch):
    p = tmp_path / 'state.json'
    p.write_text('{"half": ', encoding='utf-8')          # corrupt: load() tries to move it aside

    real_replace = os.replace

    def refuse_move(src, dst):
        raise PermissionError('move refused')
    monkeypatch.setattr(jsonstore.os, 'replace', refuse_move)
    jsonstore.load(str(p))
    assert jsonstore.save(str(p), {'a': 1}) is False      # kept in place: refused
    monkeypatch.setattr(jsonstore.os, 'replace', real_replace)
    os.remove(str(p))                                      # the file is gone since the failed move
    assert jsonstore.save(str(p), {'a': 2}) is True, 'flag stuck after the file went away'


# F5 -------------------------------------------------------------------------------

def test_a_vanished_file_is_not_logged_as_a_failed_move(tmp_path, fresh_state, monkeypatch):
    p = tmp_path / 'state.json'
    p.write_text('{"half": ', encoding='utf-8')
    recorded = []
    monkeypatch.setattr(cs_events, 'record', lambda *a, **k: recorded.append((a, k)) or True)

    def vanished(src, dst):
        raise FileNotFoundError(src)
    monkeypatch.setattr(jsonstore.os, 'replace', vanished)
    jsonstore.load(str(p))
    details = [k.get('detail', '') for a, k in recorded if a and 'moved a corrupt' in a[-1]]
    assert details, 'no move event recorded'
    assert '(move failed)' not in details[0], details[0]


# F6 -------------------------------------------------------------------------------

def test_accounts_tick_skips_an_account_with_a_bad_stamp_and_moves_the_rest(tmp_path, monkeypatch):
    from archeus.core.application import executions as X
    from archeus.core.domain import entities, events as ev, ids
    from archeus.core.domain.values import Ref
    from archeus.infra.db import Database, rows
    from v1.integration.test_execution import Rig

    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    db = Database.open()
    rig = Rig(db)
    try:
        bad, good = ids.new_id('account'), ids.new_id('account')
        past = '2000-01-01T00:00:00.000Z'
        accts = [entities.Account(id=a, harness_id='fake', label=a, auth_kind='api_key',
                                  health='LIMITED', limited_until=past) for a in (bad, good)]
        def add(tx, actor):
            for a in accts:
                tx.insert(a, actor=actor)
            tx.append(ev.new_event('mission.updated', Ref('mission', ids.new_id('mission')), actor,
                                   payload={}, workspace=ids.GLOBAL_WORKSPACE))
        rig.do(add)
        table = rows.table(entities.Account)
        # a stored stamp that is not a time: written under the raw connection, since it is a
        # corruption of the stored row, not a state change the writer should record
        import sqlite3
        raw = sqlite3.connect(db.path)
        raw.execute('UPDATE %s SET updated_at = ? WHERE id = ?' % table, ('not a time', bad))
        raw.commit()
        raw.close()
        rig.do(lambda tx, actor: X.accounts_tick(tx, actor=actor))   # must not raise
        health = {a.id: a.health for a in rig.all(entities.Account)}
        assert health[good] == 'AVAILABLE'
        assert health[bad] == 'LIMITED'
    finally:
        rig.cleanup()
        db.close()


# F7 -------------------------------------------------------------------------------

def _untagged_handle(tmp_path, *events, exit_code=1):
    """A stream whose `started` has no pid (the case _this_process must still fold)."""
    (tmp_path / 'stream.jsonl').write_text(
        ''.join(json.dumps(e) + '\n' for e in ({'type': 'started'},) + events))
    (tmp_path / 'ended').write_text(json.dumps({'exit_code': exit_code}))
    return SimpleNamespace(execution_id='e1', pid=1234, create_time=None, exec_dir=str(tmp_path))


def test_an_untagged_started_keeps_its_limit_failure(tmp_path):
    got = FakeHarness().collect_result(_untagged_handle(tmp_path, {'type': 'limit'}))
    assert got.failure == 'limit'


# F3 -------------------------------------------------------------------------------

def test_a_target_that_grows_after_its_stat_is_refused(tmp_path, monkeypatch):
    import importlib.util
    import pathlib
    from types import SimpleNamespace
    tool = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'v2_research' / 'cite_check.py'
    spec = importlib.util.spec_from_file_location('cite_check_fyq1582', tool)
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    root = tmp_path / 'repo'
    (root / 'pkg').mkdir(parents=True)
    (root / 'pkg' / 'a.py').write_bytes(b'x = 1\n' * 10)          # 60 bytes on disk
    monkeypatch.setattr(cc, 'MAX_TARGET_BYTES', 20)
    real_stat = pathlib.Path.stat

    def small_stat(self, *a, **k):                                   # the stat seen before the read
        st = real_stat(self, *a, **k)
        if self.name == 'a.py':
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid,
                                   st.st_gid, 5, int(st.st_atime), int(st.st_mtime), int(st.st_ctime)))
        return st
    monkeypatch.setattr(pathlib.Path, 'stat', small_stat)
    match = SimpleNamespace(group=lambda n: {'sha': None, 'path': 'pkg/a.py'}[n])
    lines, _via, reason = cc.target_lines(root, match, {})
    assert lines is None and reason and 'over the' in reason, (lines is None, reason)


# F10 ------------------------------------------------------------------------------

def _arm_csp(monkeypatch, csp, arm='a'):
    if RUN not in sys.path:
        sys.path.insert(0, RUN)
    import importlib
    mod = importlib.import_module('a0c_common')
    monkeypatch.setattr(mod, 'product_csp', lambda: csp)
    return mod.arm_csp(arm)


def test_arm_a_refuses_when_the_token_is_already_in_script_src(monkeypatch):
    csp = "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'"
    with pytest.raises(SystemExit):
        _arm_csp(monkeypatch, csp)


def test_arm_a_does_not_match_the_anchor_in_another_directive(monkeypatch):
    csp = "script-src-elem 'self'; style-src 'self' x; default-src 'self'"
    with pytest.raises(SystemExit):
        _arm_csp(monkeypatch, csp)
