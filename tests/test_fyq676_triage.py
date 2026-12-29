"""FYQ-676 (Qwen triage T-2480, T-2483): merge-failure wording, editor discovery paths."""
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq676-home-')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from claude_sessions import config  # noqa: E402
from claude_sessions import worktrees as w  # noqa: E402

BRANCH = 'feature/x'
MERGE = ['merge', '--no-ff', '--no-edit', '--', BRANCH]
REV = ['rev-parse', '--verify', '--quiet', BRANCH + '^{commit}']


def _repo(tmp_path):
    (tmp_path / '.git').mkdir()
    return str(tmp_path)


def _conflict(cwd):
    with open(os.path.join(cwd, '.git', 'MERGE_HEAD'), 'w', encoding='utf-8') as f:
        f.write('b' * 40 + '\n')


def _git_table(monkeypatch, answers, on_merge=None):
    calls = []

    def run(args, cwd, **kwargs):
        args = list(args)
        calls.append(args)
        if args == MERGE and on_merge:
            on_merge(cwd)
        for argv, value in answers:
            if args == argv:
                return value
        raise AssertionError(f'unexpected _git call: {args!r}')

    monkeypatch.setattr(w, '_git', run)
    return calls


def test_timed_out_merge_that_left_a_marker_names_the_mid_merge_state(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)

    def conflict_then_time_out(path):
        _conflict(path)
        monkeypatch.setattr(w.proc, 'timed_out', lambda: True)

    _git_table(monkeypatch, [(MERGE, None), (REV, 'c' * 40)], on_merge=conflict_then_time_out)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert 'mid-merge' in message and 'git merge --abort' in message


def test_marker_symlink_to_nothing_still_names_the_mid_merge_state(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)

    def dangling(path):
        try:
            os.symlink(os.path.join(path, 'nowhere'), os.path.join(path, '.git', 'MERGE_HEAD'))
        except OSError:
            pytest.skip('cannot create symlinks here')

    _git_table(monkeypatch, [(MERGE, None), (REV, 'c' * 40)], on_merge=dangling)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert 'mid-merge' in message


def test_merge_refused_by_a_merge_already_in_progress_says_so(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)
    _conflict(cwd)
    _git_table(monkeypatch, [(MERGE, None)])
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert 'already in progress' in message and 'nothing' in message


def test_editor_path_naming_a_folder_is_not_a_candidate(tmp_path):
    assert config._editor_which(str(tmp_path)) is None


def test_editor_path_with_a_directory_part_is_found_where_it_is(monkeypatch, tmp_path):
    exe = tmp_path / 'bin' / 'myedit'
    exe.parent.mkdir()
    exe.write_text('#!/bin/sh\n', encoding='utf-8')
    os.chmod(exe, 0o755)
    monkeypatch.chdir(tmp_path)
    assert config._editor_which(os.path.join('bin', 'myedit')) == os.path.abspath(
        os.path.join('bin', 'myedit'))


@pytest.mark.skipif(os.name != 'nt', reason='the Windows editor table')
def test_windows_editor_table_has_no_relative_candidate(monkeypatch):
    monkeypatch.delenv('LOCALAPPDATA', raising=False)
    assert all(not c or os.path.isabs(c) for c in config._editor_candidates())


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq610_f2 pins the abort instruction for a foreign MERGE_HEAD')
def test_foreign_merge_marker_is_not_told_to_be_aborted(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)

    def foreign(path):
        with open(os.path.join(path, '.git', 'MERGE_HEAD'), 'w', encoding='utf-8') as f:
            f.write('d' * 40 + '\n')

    _git_table(monkeypatch, [(MERGE, None), (REV, 'c' * 40)], on_merge=foreign)
    ok, message = w.merge_into_main(cwd, BRANCH)
    assert ok is False
    assert '--abort' not in message


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq403_rows pins the call order [MERGE, REV, ABORT] and REV after the merge')
def test_our_leftover_merge_is_rolled_back_when_the_tip_moved(monkeypatch, tmp_path):
    cwd = _repo(tmp_path)
    calls = _git_table(monkeypatch, [(MERGE, None), (REV, 'c' * 40), (['merge', '--abort'], '')],
                       on_merge=_conflict)
    w.merge_into_main(cwd, BRANCH)
    assert ['merge', '--abort'] in calls


@pytest.mark.xfail(strict=True, reason='OWNER: an interpreter-directory program is a discovery candidate by proc.which; test_gaps3 fakes its signature')
def test_editor_is_not_picked_from_the_interpreter_directory(monkeypatch, tmp_path):
    import sys
    venv = tmp_path / 'venv'
    venv.mkdir()
    for name in ('code', 'code.exe'):
        (venv / name).write_text('#!/bin/sh\n', encoding='utf-8')
        os.chmod(venv / name, 0o755)
    empty = tmp_path / 'empty'
    empty.mkdir()
    monkeypatch.setenv('PATH', str(empty))
    monkeypatch.setattr(sys, 'executable', str(venv / 'python'))
    assert config._editor_which('code') is None


@pytest.mark.xfail(strict=True, reason='OWNER: test_fyq604_f2 pins outcome None for a call a stop refused; the route is left open')
def test_stopped_own_call_ends_its_route_decision():
    from archeus.core import calls as OC, ports
    from archeus.core.application import calls as C, commands
    from archeus.core.domain import entities
    from archeus.core.domain.values import Ref
    from archeus.harnesses.fake import FakeCaller
    from archeus.infra.db import Database, rows
    from archeus.node.isolation import IsolationClosed

    class Refused(FakeCaller):
        def call(self, spec):
            raise IsolationClosed()

    db = Database.open()
    try:
        def reg(kind, scopes):
            return Ref(kind, db.writer.execute(commands.register_principal, {
                'kind': kind, 'scopes': scopes})['id'])
        system = reg('system', ('system',))
        user = reg('user_device', ('observe', 'control', 'approve', 'admin'))
        db.writer.execute(C.decide_provider_terms, {'actor': user, 'harness_id': 'pi',
                                                    'headless': 'permitted'})
        own = OC.OwnCalls(db, actor=system, callers=[Refused('pi')],
                          preference=ports.FixedOwnCallPreference(harness='pi'))
        with pytest.raises(IsolationClosed):
            own.run(purpose='knowledge_extraction', workspace_id='ws_global',
                    source={'kind': 'mission', 'id': 'msn_x'}, project_id=None, prompt='p',
                    schema=None, check=lambda p: [], workdir='.')
        with db.read() as c:
            (rd,) = [r.entity for r in rows.where(c, entities.RouteDecision)]
        assert rd.outcome is not None
    finally:
        db.close()
