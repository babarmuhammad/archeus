"""fyq317 (T-9009): inspection reads a hostile project's git metadata.

9009.1: every git call archeus makes on a project carries the guards that stop a
repository's own .git/config from running code (fsmonitor, hooksPath) and that keep
git from taking index locks or prompting.
9009.2: a `.git` file's gitdir and the commondir inside it are resolved and kept
inside the repository before any file under them is read.
"""

import os

import pytest

from archeus.core.world import inspection
from claude_sessions import proc, repos

SHA = 'd' * 40


class _Done:
    returncode = 0
    stdout = ''
    stderr = ''


def _capture(monkeypatch):
    seen = {}

    def fake_run(args, *, cwd=None, env=None, timeout=30, stdin=None, check=False):
        seen['argv'] = list(args)
        seen['env'] = dict(env) if env is not None else dict(os.environ)
        seen['cwd'] = cwd
        return _Done()

    monkeypatch.setattr(proc, 'run', fake_run)
    return seen


def _pairs(argv):
    return [(argv[i], argv[i + 1]) for i in range(len(argv) - 1) if argv[i] == '-c']


def test_git_call_on_a_project_carries_the_hostile_config_guards(monkeypatch):
    seen = _capture(monkeypatch)
    proc.git(['status', '--porcelain'], 'project')
    argv = seen['argv']
    assert argv[0] == 'git'
    assert '--no-optional-locks' in argv[:argv.index('status')]
    confs = [v for _, v in _pairs(argv)]
    assert 'core.fsmonitor=false' in confs
    assert any(v.startswith('core.hooksPath=') for v in confs)
    assert argv[-2:] == ['status', '--porcelain']


def test_git_call_on_a_project_sets_the_environment_guards(monkeypatch):
    seen = _capture(monkeypatch)
    proc.git(['rev-parse', 'HEAD'], 'project')
    env = seen['env']
    assert env.get('GIT_TERMINAL_PROMPT') == '0'
    assert env.get('GIT_CONFIG_NOSYSTEM') == '1'
    assert env.get('GIT_CONFIG_GLOBAL') == os.devnull


def test_inspection_status_and_rev_parse_both_go_through_the_guards(monkeypatch, tmp_path):
    seen = _capture(monkeypatch)
    repo = tmp_path / 'r'
    repo.mkdir()
    repos._git(['status', '--porcelain'], str(repo), timeout=15)
    assert '--no-optional-locks' in seen['argv']
    assert 'core.fsmonitor=false' in [v for _, v in _pairs(seen['argv'])]


def _repo_with_gitdir_file(tmp_path, gitdir_text):
    repo = tmp_path / 'r'
    repo.mkdir()
    (repo / '.git').write_text('gitdir: ' + gitdir_text + '\n')
    return repo


def test_a_gitdir_file_pointing_outside_the_repository_is_not_read(tmp_path, monkeypatch):
    outside = tmp_path / 'elsewhere' / 'gitdir'
    outside.mkdir(parents=True)
    (outside / 'HEAD').write_text(SHA + '\n')
    repo = _repo_with_gitdir_file(tmp_path, str(outside))
    monkeypatch.setattr(inspection, '_git', lambda *a, **k: None)
    with pytest.raises(inspection.Unreadable):
        inspection.head_revision(str(repo))


def test_a_linked_worktree_gitdir_inside_the_main_repository_is_still_read(tmp_path, monkeypatch):
    main = tmp_path / 'main' / '.git'
    wt_gd = main / 'worktrees' / 'w'
    wt_gd.mkdir(parents=True)
    (wt_gd / 'HEAD').write_text(SHA + '\n')
    wt = _repo_with_gitdir_file(tmp_path, str(wt_gd))
    (wt_gd / 'gitdir').write_text(str(wt / '.git') + '\n')
    assert inspection.head_revision(str(wt)) == SHA


def test_a_commondir_escaping_the_repository_is_not_followed(tmp_path, monkeypatch):
    main = tmp_path / 'main' / '.git'
    wt_gd = main / 'worktrees' / 'w'
    wt_gd.mkdir(parents=True)
    outside = tmp_path / 'outside'
    (outside / 'refs' / 'heads').mkdir(parents=True)
    (outside / 'refs' / 'heads' / 'main').write_text(SHA + '\n')
    (wt_gd / 'HEAD').write_text('ref: refs/heads/main\n')
    (wt_gd / 'commondir').write_text(str(outside) + '\n')
    wt = _repo_with_gitdir_file(tmp_path, str(wt_gd))
    monkeypatch.setattr(inspection, '_git', lambda *a, **k: None)
    with pytest.raises(inspection.Unreadable):
        inspection.head_revision(str(wt))
