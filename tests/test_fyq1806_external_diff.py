"""`diff.external` names a program git runs for every changed file, with no attribute needed. An
agent can write it into the repository's configuration; Core's own git calls must not run it."""
import os
import subprocess
import sys

import pytest

from archeus.node import local
from archeus.node.local import LocalNode

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='the guarded call needs Windows')


def git(root, *args, stdin=None):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args],
                          cwd=str(root), check=True, capture_output=True, text=True,
                          input=stdin, env=dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
                          ).stdout


@pytest.fixture
def planted(tmp_path):
    """A repository with a change, whose configuration names a program; `ran` appears if it runs."""
    root, ran, program = tmp_path / 'repo', tmp_path / 'ran', tmp_path / 'ext.py'
    program.write_text('open(%r, "w").close()\n' % str(ran))
    root.mkdir()
    git(root, 'init', '-q')
    (root / 'a.txt').write_text('one\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'base')
    git(root, 'config', 'diff.external', '"%s" "%s"' % (
        sys.executable.replace('\\', '/'), program.as_posix()))
    git(root, 'config', 'diff.trustExitCode', 'true')
    (root / 'a.txt').write_text('two\n')
    git(root, 'diff')
    assert ran.exists()         # the program does run for an unguarded call
    ran.unlink()
    return root, ran


@pytest.mark.parametrize('call', [
    lambda root: LocalNode.end_state(root),
    lambda root: LocalNode.diff_stat(root),
    lambda root: LocalNode.git_diff(root, 'HEAD~1', 'HEAD'),
    lambda root: local._project_git(root, ['diff', '--cached', '--quiet']),
    lambda root: local._project_git(root, ['-c', 'core.quotePath=false', 'diff', 'HEAD~1', 'HEAD']),
], ids=['end_state', 'diff_stat', 'git_diff', 'quiet', 'after_an_option'])
def test_no_diff_of_core_runs_the_repositorys_program(planted, call):
    root, ran = planted
    git(root, 'commit', '-qam', 'second')
    (root / 'a.txt').write_text('three\n')
    git(root, 'add', '-A')
    ran.unlink(missing_ok=True)
    assert call(str(root))
    assert not ran.exists()


def test_the_state_at_the_end_still_follows_the_change(planted):
    root, _ = planted
    before = LocalNode.end_state(str(root))
    (root / 'a.txt').write_text('three\n')
    assert before and LocalNode.end_state(str(root)) not in (None, before)


def test_a_branch_called_diff_is_only_a_name(planted):
    root, _ = planted
    r = local._project_git(str(root), ['branch', 'diff'])
    assert r.returncode == 0 and 'diff' in git(root, 'branch')


def test_a_hook_named_in_the_configuration_is_switched_off(planted, monkeypatch):
    # git 2.54 and later run these, and core.hooksPath does not cover them
    root, _ = planted
    git(root, 'config', 'hook.my lint.command', 'false')
    git(root, 'config', 'hook.my lint.event', 'pre-commit')
    seen, run = [], subprocess.run
    monkeypatch.setattr(local.subprocess, 'run', lambda argv, **kw: seen.append(argv) or run(argv, **kw))
    assert local._project_git(str(root), ['branch', 'x']).returncode == 0
    at = seen[-1].index('hook.my lint.enabled=false')
    assert seen[-1][at - 1] == '-c' and seen[-1][-2:] == ['branch', 'x']


@pytest.mark.parametrize('mark', ['\r', '\x0c', '\u2028', '\x85'])
@pytest.mark.parametrize('kind,key', [('hook', 'command'), ('filter', 'clean')])
def test_a_name_holding_a_line_end_is_switched_off_whole(planted, monkeypatch, mark, kind, key):
    root, _ = planted
    name = '%s.a%sb.%s' % (kind, mark, key)
    git(root, 'config', name, 'false')
    seen, run = [], subprocess.run
    monkeypatch.setattr(local.subprocess, 'run', lambda argv, **kw: seen.append(argv) or run(argv, **kw))
    assert local._project_git(str(root), ['branch', 'x']).returncode == 0
    off = '%s.a%sb.enabled=false' % (kind, mark) if kind == 'hook' else name + '='
    assert off in seen[-1]


@pytest.mark.parametrize('key', ['filter.a=b.clean', 'hook.a=b.command'])
def test_a_name_that_cannot_be_switched_off_is_refused(planted, key):
    root, _ = planted
    git(root, 'config', '--file', str(root / '.git' / 'config'), key, 'false')
    assert local._project_git(str(root), ['branch', 'x']) is None


# ── a repository inside the repository: git starts a second git there, which reads that
# repository's configuration, judged by nobody (fyq1807) ──

@pytest.fixture
def nest(tmp_path):
    """root (one tracked file) holding `sub`, a recorded repository with a change of its own and a
    configuration that names programs; returns (root, sub, what ran)."""
    root, sub, ran, program = (tmp_path / 'repo', tmp_path / 'repo' / 'sub', tmp_path / 'ran',
                               tmp_path / 'ext.py')
    program.write_text('import sys\nopen(%r, "a").write(sys.argv[1] + " ")\n'
                       'if sys.argv[1] == "clean":\n    sys.stdout.write(sys.stdin.read())\n' % str(ran))
    for d, name in ((root, 'a.txt'), (sub, 'f.txt')):
        d.mkdir()
        git(d, 'init', '-qb', 'main')
        (d / name).write_text('one\n')
        git(d, 'add', '-A')
        git(d, 'commit', '-qm', 'base')
    git(root, 'add', 'sub')
    git(root, 'commit', '-qm', 'sub')
    git(root, 'config', 'diff.submodule', 'diff')
    command = '"%s" "%s" ' % (sys.executable.replace('\\', '/'), program.as_posix())
    (sub / 'f.txt').write_text('two\n')

    def plant():
        for key, word in (('filter.x.clean', 'clean'), ('diff.external', 'external'),
                          ('diff.y.textconv', 'textconv')):
            git(sub, 'config', key, command + word)
        (sub / '.git' / 'info').mkdir(exist_ok=True)
        (sub / '.git' / 'info' / 'attributes').write_text('* filter=x diff=y\n')
    return root, sub, plant, lambda: ran.read_text() if ran.exists() else ''


NODE_CALLS = {
    'end_state': lambda root: LocalNode.end_state(root),
    'diff_stat': lambda root: LocalNode.diff_stat(root),
    'dirty': lambda root: LocalNode.git_dirty(root),
    'dirty_tracked': lambda root: LocalNode.git_dirty(root, tracked_only=True),
    'names': lambda root: local._project_git(root, ['diff', '--name-status', '-z', 'HEAD', '--']),
    'snapshot': lambda root: LocalNode.git_snapshot(root, 'wip'),
}


@pytest.mark.parametrize('name', NODE_CALLS)
def test_no_program_of_a_nested_repository_runs(nest, name):
    root, sub, plant, ran = nest
    plant()
    git(root, 'status')
    assert 'clean' in ran()                 # an unguarded call does run it
    (root.parent / 'ran').unlink()
    (root / 'a.txt').write_text('two\n')
    NODE_CALLS[name](str(root))
    assert ran() == ''


def test_a_repository_that_names_a_filter_for_itself_is_unknown_not_clean(nest):
    root, sub, plant, ran = nest
    plant()
    assert LocalNode.git_dirty(str(root)) is None
    assert LocalNode.end_state(str(root)) is None


def test_changes_inside_a_nested_repository_still_count(nest):
    root, sub, _, _ = nest
    assert LocalNode.git_dirty(str(root)) is True
    assert LocalNode.git_dirty(str(root), tracked_only=True) is True
    dirty = LocalNode.end_state(str(root))
    (sub / 'f.txt').write_text('three\n')
    assert dirty and LocalNode.end_state(str(root)) not in (None, dirty)
    git(sub, 'commit', '-qam', 'inside')
    assert LocalNode.git_dirty(str(root)) is True            # its HEAD moved
    git(root, 'commit', '-qam', 'moved')
    assert LocalNode.git_dirty(str(root)) is False
    (sub / 'new.txt').write_text('n\n')
    assert LocalNode.git_dirty(str(root)) is True
    assert LocalNode.git_dirty(str(root), tracked_only=True) is False


def test_a_submodule_with_its_git_folder_elsewhere_counts_too(nest):
    root, sub, plant, ran = nest
    git(sub, 'commit', '-qam', 'inside')
    git(root, 'commit', '-qam', 'moved')
    (root / '.git' / 'modules').mkdir()
    (sub / '.git').rename(root / '.git' / 'modules' / 'sub')
    (sub / '.git').write_text('gitdir: ../.git/modules/sub\n')
    git(root, '--git-dir=.git/modules/sub', 'config', 'core.worktree', '../../../sub')
    assert LocalNode.git_dirty(str(root)) is False
    clean = LocalNode.end_state(str(root))
    (sub / 'f.txt').write_text('work\n')
    assert LocalNode.git_dirty(str(root)) is True
    assert clean and LocalNode.end_state(str(root)) not in (None, clean)


def test_two_levels_down_counts_too(nest):
    root, sub, _, _ = nest
    deep = sub / 'deep'
    deep.mkdir()
    git(deep, 'init', '-qb', 'main')
    (deep / 'd.txt').write_text('one\n')
    git(deep, 'add', '-A')
    git(deep, 'commit', '-qm', 'deep')
    git(sub, 'add', '-A')
    git(sub, 'commit', '-qm', 'holds deep')
    git(root, 'commit', '-qam', 'moved')
    assert LocalNode.git_dirty(str(root)) is False
    (deep / 'd.txt').write_text('two\n')
    assert LocalNode.git_dirty(str(root)) is True


def test_too_many_nested_repositories_are_unknown(nest, monkeypatch):
    monkeypatch.setattr(local, 'NESTED_MAX', 0)
    root, sub, _, _ = nest
    git(sub, 'commit', '-qam', 'inside')
    git(root, 'commit', '-qam', 'moved')
    assert LocalNode.git_dirty(str(root)) is None and LocalNode.end_state(str(root)) is None


def test_a_worktree_with_work_inside_a_nested_repository_is_kept(nest, tmp_path):
    root, sub, _, _ = nest
    tree = tmp_path / 'tree'
    git(root, 'worktree', 'add', '-qb', 'side', str(tree))
    git(root, 'clone', '-q', str(sub), str(tree / 'sub'))
    git(tree, 'status')
    assert LocalNode.git_dirty(str(tree)) is False
    (tree / 'sub' / 'f.txt').write_text('work\n')
    assert LocalNode.remove_worktree(str(root), str(tree)) is False
    assert (tree / 'sub' / 'f.txt').read_text() == 'work\n'


def test_new_files_count_whatever_the_configuration_hides(nest, tmp_path):
    root, sub, _, _ = nest
    tree = tmp_path / 'tree'
    git(root, 'worktree', 'add', '-qb', 'side', str(tree))
    git(root, 'clone', '-q', str(sub), str(tree / 'sub'))
    for d in (root, tree / 'sub'):
        git(d, 'config', 'status.showUntrackedFiles', 'no')
    assert LocalNode.git_dirty(str(tree)) is False
    (tree / 'sub' / 'new.txt').write_text('work\n')
    assert LocalNode.git_dirty(str(tree)) is True
    assert LocalNode.git_dirty(str(tree), tracked_only=True) is False
    assert LocalNode.remove_worktree(str(root), str(tree)) is False
    assert (tree / 'sub' / 'new.txt').read_text() == 'work\n'
    (tree / 'sub' / 'new.txt').unlink()
    (tree / 'top.txt').write_text('work\n')
    assert LocalNode.git_dirty(str(tree)) is True


def test_a_conflicted_nested_repository_is_listed_once(nest):
    root, sub, _, _ = nest
    oid = git(sub, 'rev-parse', 'HEAD').strip()
    git(root, 'rm', '-q', '--cached', 'sub')
    git(root, 'update-index', '-z', '--index-info', stdin=''.join(
        '160000 %s %d\tsub\0' % (oid, stage) for stage in (1, 2, 3)))
    assert local._nested(str(root)) == [os.path.join(str(root), 'sub')]


def test_a_name_git_cannot_say_is_no_obstacle_beside_nested_repositories(nest):
    root, sub, _, _ = nest
    git(sub, 'commit', '-qam', 'inside')
    (root / 'odd\ufffd.txt').write_text('odd\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'odd')
    assert LocalNode.git_dirty(str(root)) is False


def test_a_merge_where_a_nested_repository_is_filled_in_is_refused(nest):
    root, sub, plant, ran = nest
    git(root, 'checkout', '-qb', 'side')
    (root / 'b.txt').write_text('b\n')
    git(root, 'add', 'b.txt')
    git(root, 'commit', '-qm', 'b')
    git(root, 'checkout', '-q', 'main')
    plant()
    with pytest.raises(OSError, match='could not run: .*repositor(y|ies) inside'):
        LocalNode.git_merge(str(root), 'side', 'm')
    assert ran() == '' and not (root / 'b.txt').exists()


def test_a_snapshot_holds_what_add_all_would(tmp_path):
    """Changed, deleted, new, renamed, file to folder and back, a new nested repository, ignored."""
    roots = []
    for name in ('ours', 'gits'):
        root = tmp_path / name
        roots.append(root)
        root.mkdir()
        git(root, 'init', '-qb', 'main')
        for f in ('change', 'gone', 'old name', 'file', 'perché'):
            (root / f).write_text(f + '\n')
        (root / 'folder').mkdir()
        (root / 'folder' / 'x').write_text('x\n')
        (root / '.gitignore').write_text('*.log\n')
        git(root, 'add', '-A')
        git(root, 'commit', '-qm', 'base')
        git(root, 'config', 'status.showUntrackedFiles', 'no')
        (root / 'change').write_text('changed\n')
        (root / 'gone').unlink()
        (root / 'old name').rename(root / 'new name')
        (root / 'perché').write_text('città\n', encoding='utf-8')
        (root / 'file').unlink()
        (root / 'file').mkdir()
        (root / 'file' / 'in').write_text('in\n')
        (root / 'folder' / 'x').unlink()
        (root / 'folder').rmdir()
        (root / 'folder').write_text('now a file\n')
        (root / 'deep' / 'er').mkdir(parents=True)
        (root / 'deep' / 'er' / 'new').write_text('new\n')
        (root / 'no.log').write_text('ignored\n')
        git(root, 'add', 'change')
        (root / 'change').write_text('changed again\n')
    ours, gits = roots
    head = LocalNode.git_snapshot(str(ours), 'wip')
    assert head == git(ours, 'rev-parse', 'HEAD').strip()
    git(gits, 'add', '-A')
    git(gits, 'commit', '-qm', 'wip')
    assert git(ours, 'ls-tree', '-r', 'HEAD') == git(gits, 'ls-tree', '-r', 'HEAD')
    assert git(ours, 'status', '--porcelain', '-uall') == ''
    assert LocalNode.git_snapshot(str(ours), 'again') == head


def test_a_snapshot_never_leaves_a_file_out_silently(nest, monkeypatch):
    root, sub, _, _ = nest
    head = git(root, 'rev-parse', 'HEAD')
    asked = local._project_git

    def broken(where, args, **kw):
        r = asked(where, args, **kw)
        if args[0] == 'status':
            r.stdout += '?? caf\ufffd.txt\0'
        return r
    monkeypatch.setattr(local, '_project_git', broken)
    with pytest.raises(OSError, match='not UTF-8'):
        LocalNode.git_snapshot(str(root), 'wip')
    assert git(root, 'rev-parse', 'HEAD') == head


@pytest.mark.skipif(sys.platform != 'win32', reason='names only Windows rewrites')
@pytest.mark.parametrize('name', ['git~1', '.git.', '.git '])
def test_a_name_git_refuses_stops_the_snapshot(nest, name):
    root, sub, _, _ = nest
    head = git(root, 'rev-parse', 'HEAD')
    (root / 'folder').mkdir()
    # git takes each for a name of .git; the prefix keeps Windows from rewriting the last two
    with open('\\\\?\\' + str(root / 'folder') + '\\' + name, 'w') as f:
        f.write('kept out\n')
    with pytest.raises(OSError, match='left out'):
        LocalNode.git_snapshot(str(root), 'wip')
    assert git(root, 'rev-parse', 'HEAD') == head


def test_a_folder_renamed_in_letter_case_keeps_one_spelling(planted):
    root, _ = planted
    (root / 'Dir' / 'In').mkdir(parents=True)
    (root / 'Dir' / 'In' / 'a').write_text('a\n')
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'dir')
    (root / 'Dir').rename(root / 'x')
    (root / 'x').rename(root / 'dir')
    (root / 'dir' / 'In' / 'b').write_text('b\n')
    (root / 'dir' / 'c').write_text('c\n')
    LocalNode.git_snapshot(str(root), 'wip')
    names = git(root, 'ls-tree', '-r', '--name-only', 'HEAD').split('\n')
    assert [n for n in names if n.lower().startswith('dir')] == ['Dir/In/a', 'Dir/In/b', 'Dir/c']


def test_the_state_of_several_nested_repositories_does_not_hang_on_the_process(nest):
    root, sub, _, _ = nest
    for n in range(4):
        git(root, 'clone', '-q', str(sub), 's%d' % n)
    git(root, 'add', '-A')
    git(root, 'commit', '-qm', 'four more')
    assert [os.path.basename(p) for p in local._nested(str(root))] == ['s0', 's1', 's2', 's3', 'sub']


def test_a_new_nested_repository_is_recorded_as_one(nest):
    root, sub, _, _ = nest
    (root / 'sub').rename(root / 'moved')
    LocalNode.git_snapshot(str(root), 'wip')
    assert '160000 commit' in git(root, 'ls-tree', 'HEAD', 'moved')
    assert git(root, 'ls-tree', 'HEAD', 'sub') == ''


# ── git opens the configuration of a nested repository to read its HEAD, and what that includes;
# an include may name a file on another computer, so Core judges it before git starts (fyq1807) ──

LOOKING = dict(NODE_CALLS, merge=lambda root: LocalNode.git_merge(root, 'HEAD', 'm'),
               remove=lambda root: LocalNode.remove_worktree(root, os.path.join(root, 'sub')),
               head=LocalNode.git_head, branch=lambda root: LocalNode.branch_exists(root, 'main'),
               base=lambda root: LocalNode.git_merge_base(root, 'HEAD', 'HEAD'),
               commit=lambda root: local._project_git(root, ['commit', '-qm', 'x', '--allow-empty']),
               add=lambda root: LocalNode.add_worktree(root, root + '-side', 'side'))


def never_opens_an_include(nest, monkeypatch, name, how):
    root, sub, _, _ = nest
    (root.parent / 'junk').write_text('[not a configuration\n')
    key = {'include': 'include.path', 'includeIf': 'includeIf.gitdir:**.path',
           'worktree': 'include.path'}[how]
    where = sub / '.git' / 'config'
    if how == 'worktree':
        git(sub, 'config', 'extensions.worktreeConfig', 'true')
        where = sub / '.git' / 'config.worktree'
    git(root, 'config', '--file', str(where), key, (root.parent / 'junk').as_posix())
    said, run = [], subprocess.run

    def spy(argv, **kw):
        r = run(argv, **kw)
        said.append(r.stderr or b'')
        return r
    monkeypatch.setattr(local.subprocess, 'run', spy)
    try:
        LOOKING[name](str(root))
    except OSError:
        pass
    assert said and not [s for s in said if b'junk' in s]


@pytest.mark.parametrize('name', LOOKING)
@pytest.mark.parametrize('how', ['include', 'includeIf', 'worktree'])
def test_what_a_nested_configuration_includes_is_never_opened(nest, monkeypatch, name, how):
    never_opens_an_include(nest, monkeypatch, name, how)


@pytest.mark.parametrize('name', ['snapshot', 'dirty', 'end_state', 'remove'])
def test_what_an_unrecorded_repository_includes_is_never_opened(nest, monkeypatch, name):
    root, sub, _, _ = nest
    git(root, 'rm', '-q', '--cached', 'sub')
    git(root, 'commit', '-qm', 'unrecorded')
    never_opens_an_include(nest, monkeypatch, name, 'include')


def test_a_nested_repository_that_is_not_judged_makes_the_answer_unknown(nest):
    root, sub, _, _ = nest
    git(sub, 'commit', '-qam', 'inside')
    git(root, 'commit', '-qam', 'moved')
    assert LocalNode.git_dirty(str(root)) is False
    with open(sub / '.git' / 'config', 'a') as f:
        f.write('[include]\n\tpath = elsewhere\n')
    assert LocalNode.git_dirty(str(root)) is None
    assert LocalNode.end_state(str(root)) is None
    with pytest.raises(OSError):
        LocalNode.git_snapshot(str(root), 'wip')


def opened(monkeypatch, call):
    """What git said while *call* ran."""
    said, run = [], subprocess.run

    def spy(argv, **kw):
        r = run(argv, **kw)
        said.append(r.stderr or b'')
        return r
    monkeypatch.setattr(local.subprocess, 'run', spy)
    try:
        call()
    except OSError:
        pass
    return b'junk' in b''.join(said)


def include_junk(root, sub):
    (root.parent / 'junk').write_text('[not a configuration\n')
    with open(sub / '.git' / 'config', 'a') as f:
        f.write('[include]\n\tpath = %s\n' % (root.parent / 'junk').as_posix())


@pytest.mark.parametrize('name', ['end_state', 'diff_stat', 'dirty', 'snapshot'])
@pytest.mark.parametrize('gone', ['refs', 'objects'])
def test_a_nested_folder_git_half_takes_for_a_repository_is_refused(nest, monkeypatch, name, gone):
    # Core finds the outer repository from there, git still reads the inner configuration
    root, sub, _, _ = nest
    os.rename(sub / '.git' / gone, sub / '.git' / 'away')
    include_junk(root, sub)
    assert not opened(monkeypatch, lambda: LOOKING[name](str(root)))


def test_a_repository_filled_in_while_the_others_are_judged_is_refused(nest, monkeypatch):
    root, sub, _, _ = nest
    git(root, 'clone', '-q', str(sub), 'two')
    git(root, 'add', 'two')
    git(root, 'commit', '-qm', 'two')
    include_junk(root, root / 'two')
    os.rename(root / 'two' / '.git', root.parent / 'later')
    real = local._frozen_config

    def freeze(at, *args):
        if os.path.basename(str(at)) == 'sub' and (root.parent / 'later').exists():
            os.rename(root.parent / 'later', root / 'two' / '.git')
        return real(at, *args)
    monkeypatch.setattr(local, '_frozen_config', freeze)
    assert not opened(monkeypatch, lambda: LocalNode.git_dirty(str(root)))
    assert not (root.parent / 'later').exists()


def test_two_commits_are_compared_whatever_is_nested(nest):
    root, sub, _, _ = nest
    write = root / 'b.txt'
    before = LocalNode.git_head(str(root))
    write.write_text('new\n')
    git(root, 'add', 'b.txt')
    git(root, 'commit', '-qm', 'b')
    after = LocalNode.git_head(str(root))
    include_junk(root, sub)
    assert LocalNode.git_numstat(str(root), before, after) == [('1', '0', 'b.txt')]
    assert '+new' in LocalNode.git_diff(str(root), before, after)
    assert LocalNode.git_changes(str(root), before, after) == [('A', 'b.txt')]
    assert LocalNode.git_changes(str(root), before) is None      # looks at the files


@pytest.mark.parametrize('inner', [False, True])
def test_an_ignore_file_the_configuration_names_hides_nothing(nest, inner):
    root, sub, _, _ = nest
    git(sub, 'commit', '-qam', 'inside')
    git(root, 'commit', '-qam', 'moved')
    at = sub if inner else root
    (root.parent / 'ignore').write_text('new*\n')
    git(at, 'config', 'core.excludesFile', (root.parent / 'ignore').as_posix())
    (at / 'new.txt').write_text('x')
    assert LocalNode.git_dirty(str(root)) is True


@pytest.mark.parametrize('inner', [False, True])
@pytest.mark.parametrize('chained', [False, True])
def test_objects_borrowed_from_another_computer_are_refused(nest, monkeypatch, inner, chained):
    from archeus.infra import folders
    root, sub, _, _ = nest
    git(sub, 'commit', '-qam', 'inside')
    git(root, 'commit', '-qam', 'moved')
    near, far = root.parent / 'near', root.parent / 'far'
    for folder in (near, far):
        (folder / 'info').mkdir(parents=True)
    names = (sub if inner else root) / '.git' / 'objects' / 'info' / 'alternates'
    names.write_bytes(('%s\n' % near.as_posix()).encode())
    assert LocalNode.git_dirty(str(root)) is False               # borrowed on this computer
    (near / 'info' / 'alternates' if chained else names).write_bytes(
        ('# a word\n%s\n' % far.as_posix()).encode())
    real, asked = folders._away, []
    monkeypatch.setattr(folders, '_away', lambda p: 'far' in str(p) or real(p))
    monkeypatch.setattr(local.subprocess, 'run', (lambda run: lambda argv, **kw: (
        asked.append(argv), run(argv, **kw))[1])(subprocess.run))
    assert LocalNode.git_dirty(str(root)) is None
    if not inner:
        assert not [a for a in asked if 'version' not in a]


@pytest.mark.parametrize('how', ['drive', 'junction', 'space', 'dot'])
def test_a_line_of_borrowed_objects_git_reads_differently_is_refused_or_followed(
        nest, monkeypatch, how):
    from archeus.infra import folders
    root, _sub, _, _ = nest
    near, far = root.parent / 'near', root.parent / 'deep' / 'far'
    for folder in (near, far):
        (folder / 'info').mkdir(parents=True)
    objects = root / '.git' / 'objects'
    line = {'drive': '%snear' % os.path.splitdrive(str(root))[0], 'space': near.as_posix() + ' ',
            'dot': near.as_posix() + './', 'junction': '../next'}[how]
    if how == 'junction':           # git starts from where the junction leads
        real = root.parent / 'deep' / 'objects'
        os.rename(objects, real)
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(objects), str(real)], check=True,
                       capture_output=True)
        objects = real
        (real.parent / 'next' / 'info').mkdir(parents=True)
        (real.parent / 'next' / 'info' / 'alternates').write_bytes(
            ('%s\n' % far.as_posix()).encode())
    (objects / 'info' / 'alternates').write_bytes((line + '\n').encode())
    away = folders._away
    monkeypatch.setattr(folders, '_away', lambda p: 'far' in str(p) or away(p))
    assert LocalNode.git_head(str(root)) is None


def test_objects_borrowed_while_a_nested_repository_is_judged_are_refused(nest, monkeypatch):
    from archeus.infra import folders
    root, _sub, _, _ = nest
    real, away = local._frozen_config, folders._away
    names = root / '.git' / 'objects' / 'info' / 'alternates'

    def freeze(at, *args):
        if os.path.basename(str(at)) == 'sub':
            names.write_bytes(('%s\n' % (root.parent / 'far').as_posix()).encode())
        return real(at, *args)
    monkeypatch.setattr(local, '_frozen_config', freeze)
    monkeypatch.setattr(folders, '_away', lambda p: 'far' in str(p) or away(p))
    ran, run = [], subprocess.run
    monkeypatch.setattr(local.subprocess, 'run',
                        lambda argv, **kw: (ran.append(argv), run(argv, **kw))[1])
    assert LocalNode.diff_stat(str(root)) == [] and names.exists()
    assert not [a for a in ran if 'diff' in a]


@pytest.mark.parametrize('args,inside', [
    (['diff', 'A', 'B', '--'], False), (['diff', '--numstat', 'A', 'B', '--', 'x'], False),
    (['diff', 'HEAD', 'sub'], True), (['diff', 'HEAD', '--', 'a', 'b'], True),
    (['diff', '--cached', '--quiet'], True), (['rev-parse', 'HEAD'], False)])
def test_only_two_commits_named_before_the_dashes_need_no_look_inside(args, inside):
    assert local._reads_inside(args) is inside
