"""Core judges the folders inside a project before git looks at them: a `.git` there that names
a place outside the project is not handed to git, and the person reads which folder it is."""

import os
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from archeus.core.application import errors
from archeus.core.homes import Homes
from archeus.core.world import merge, worktrees
from archeus.infra import folders
from archeus.node import gitfiles, local
from archeus.node.local import LocalNode

pytestmark = pytest.mark.skipif(sys.platform != 'win32' or not shutil.which('git'),
                                reason='git runs in a project on Windows only')


@pytest.fixture(autouse=True)
def _homes(tmp_path, monkeypatch):
    for name in ('ARCHEUS_HOME', 'CLAUDE_CONFIG_DIR'):
        monkeypatch.setenv(name, str(tmp_path / name.lower()))
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', os.devnull)
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')


def git(cwd, *args):
    return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                           '-c', 'protocol.file.allow=always', *args],
                          cwd=str(cwd), check=True, capture_output=True, text=True).stdout.strip()


def put(path, text='x\n'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='\n') as f:
        f.write(text)


def repo(path):
    os.makedirs(path, exist_ok=True)
    git(path, 'init', '-q', '-b', 'main')
    put(os.path.join(path, 'a'))
    put(os.path.join(path, 'd', 't'))
    git(path, 'add', 'a', 'd/t')
    git(path, 'commit', '-qm', 'one')
    return str(path)


def point(folder, gitdir):
    put(os.path.join(folder, '.git'), 'gitdir: %s\n' % str(gitdir).replace('\\', '/'))


@pytest.fixture
def project(tmp_path):
    return repo(str(tmp_path / 'project'))


@pytest.fixture
def outside(tmp_path):
    return os.path.join(repo(str(tmp_path / 'outside')), '.git')


def refused(name, call, *args, **kw):
    with pytest.raises(OSError) as e:
        call(*args, **kw)
    assert '"%s"' % name in str(e.value), e.value


@pytest.mark.parametrize('name', ['sub', 'd/deep/sub'])
def test_a_new_folder_that_names_a_place_outside_is_refused(project, outside, name):
    point(os.path.join(project, name), outside)
    refused(name, LocalNode.git_dirty, project)
    refused(name, LocalNode.git_untracked, project)
    refused(name, LocalNode.git_snapshot, project, 'm')


def test_a_recorded_file_that_became_such_a_folder_is_refused(project, outside):
    head = git(project, 'rev-parse', 'HEAD')
    os.remove(os.path.join(project, 'a'))
    point(os.path.join(project, 'a'), outside)
    refused('a', LocalNode.git_changes, project, head)
    said = LocalNode.diff_stat(project)
    assert len(said) == 1 and '"a"' in said[0]
    assert LocalNode.end_state(project) is None


def test_an_ignored_folder_is_looked_at_as_far_as_git_looks(project, outside):
    put(os.path.join(project, '.gitignore'), 'lib/\n')
    point(os.path.join(project, 'lib', 'pkg'), outside)     # git never goes into lib/
    assert LocalNode.git_dirty(project) is True
    point(os.path.join(project, 'lib'), outside)            # nor does it open lib/'s own
    assert LocalNode.git_dirty(project) is True


def test_a_folder_that_a_rule_takes_back_is_still_looked_into(project, outside):
    put(os.path.join(project, '.gitignore'), 'lib/*\n!lib/keep\n')
    point(os.path.join(project, 'lib', 'keep'), outside)
    refused('lib/keep', LocalNode.git_dirty, project)


def test_a_git_folder_that_borrows_its_parts_from_outside_is_refused(project, outside):
    sub = os.path.join(project, 'sub', '.git')
    put(os.path.join(sub, 'HEAD'), 'ref: refs/heads/main\n')
    put(os.path.join(sub, 'commondir'), outside.replace('\\', '/') + '\n')
    refused('sub', LocalNode.git_dirty, project)


def test_a_junction_is_walked_as_git_walks_it(project, outside, tmp_path):
    import _winapi
    point(str(tmp_path / 'far' / 'sub'), outside)
    _winapi.CreateJunction(str(tmp_path / 'far'), os.path.join(project, 'j'))
    refused('j/sub', LocalNode.git_dirty, project)


@pytest.mark.parametrize('how', ['too_long', 'not_a_head'])
def test_what_git_does_not_take_for_a_repository_is_walked_into(project, outside, how):
    sub = os.path.join(project, 'sub')
    if how == 'too_long':
        repo(os.path.join(project, 'store'))
        put(os.path.join(sub, '.git'), 'gitdir: ../store/.git' + '\n' * (1024 * 1024))
    else:
        git(project, 'init', '-q', sub)
        put(os.path.join(sub, '.git', 'HEAD'), 'ref:\x0brefs/heads/main\n')
    point(os.path.join(sub, 'deep'), outside)
    with pytest.raises(OSError) as e:
        LocalNode.git_dirty(project)
    assert '"sub' in str(e.value)


def test_a_repository_where_a_file_is_recorded_is_refused(project):
    os.remove(os.path.join(project, 'a'))
    repo(os.path.join(project, 'a'))
    refused('a', LocalNode.git_dirty, project, tracked_only=True)


def test_the_first_look_and_the_merge_agree_about_ignored_folders(project, outside, tmp_path):
    other = str(tmp_path / 'other')
    git(project, 'worktree', 'add', '-q', '-b', 'topic', other)
    put(os.path.join(other, 'lib'))
    git(other, 'add', 'lib')
    git(other, 'commit', '-qm', 'two')
    put(os.path.join(project, '.git', 'info', 'exclude'), 'lib/\n')
    point(os.path.join(project, 'lib', 'pkg'), outside)
    got = merge.preview('r', project, worktrees.tree_id('r', other), [], [], [project], Homes())
    assert got['status'] == 'refused' and '"lib/pkg"' in got['why'], got
    refused('lib/pkg', LocalNode.git_merge, project, 'topic', 'm')


def test_the_judge_of_network_places_is_asked_about_each_named_place(project, monkeypatch):
    """A stand-in for the judge: no network path is named anywhere."""
    store = os.path.join(project, 'store')
    git(project, 'init', '-q', '--separate-git-dir', store, os.path.join(project, 'sub'))
    assert LocalNode.git_untracked(project)
    real = folders._away
    monkeypatch.setattr(folders, '_away', lambda p: 'away' if 'store' in p else real(p))
    refused('sub', LocalNode.git_untracked, project)


def test_a_merge_is_refused_and_said_at_the_first_look(project, outside, tmp_path):
    other = str(tmp_path / 'other')
    git(project, 'worktree', 'add', '-q', '-b', 'topic', other)
    put(os.path.join(other, 'b'))
    git(other, 'add', 'b')
    git(other, 'commit', '-qm', 'two')
    point(os.path.join(project, 'sub'), outside)
    got = merge.preview('r', project, worktrees.tree_id('r', other), [], [], [project], Homes())
    assert got['status'] == 'refused' and '"sub"' in got['why'], got
    refused('sub', LocalNode.git_merge, project, 'topic', 'm')


def test_inner_repositories_that_stay_inside_work_as_before(project, tmp_path):
    source = repo(str(tmp_path / 'source'))
    git(project, 'submodule', 'add', '-q', source.replace('\\', '/'), 'mod')
    git(project, 'commit', '-qm', 'mod')
    put(os.path.join(project, '.gitignore'), 'trees/\nclone/\nj/\nstale/\napart/\nstore/\n')
    git(project, 'add', '.gitignore')
    git(project, 'commit', '-qm', 'ignore')
    assert LocalNode.git_dirty(project) is False
    repo(os.path.join(project, 'clone'))
    git(project, 'worktree', 'add', '-q', '--detach', os.path.join(project, 'trees', 'w'))
    git(project, 'init', '-q', '--separate-git-dir', os.path.join(project, 'store'),
        os.path.join(project, 'apart'))
    # a junction to a repository that has its own `.git`: nothing names a place elsewhere
    import _winapi
    _winapi.CreateJunction(source, os.path.join(project, 'j'))
    point(os.path.join(project, 'stale'), os.path.join(project, 'gone'))
    put(os.path.join(project, 'junk', '.git'), 'not a pointer\n')
    assert LocalNode.git_dirty(project) is False
    put(os.path.join(project, 'new'))
    repo(os.path.join(project, 'newclone'))
    assert sorted(LocalNode.git_untracked(project)) == ['new', 'newclone/']
    assert LocalNode.git_dirty(os.path.join(project, 'trees', 'w')) is False


def test_the_commondir_file_is_judged_before_it_is_looked_at(project):
    asked = []
    dot = os.path.join(project, '.git')
    gitfiles._common(dot, lambda p: asked.append(os.path.basename(p)) or p)
    assert 'commondir' in asked


def side(project, tmp_path, name='b'):
    """A worktree of *project* on a branch that adds the file *name*."""
    other = str(tmp_path / 'other')
    git(project, 'worktree', 'add', '-q', '-b', 'topic', other)
    put(os.path.join(other, name))
    git(other, 'add', '-f', name)
    git(other, 'commit', '-qm', 'two')
    return other


def looked(project, other):
    return merge.preview('r', project, worktrees.tree_id('r', other), [], [], [project], Homes())


def press(project, other, seen):
    return merge.merge('r', project, worktrees.tree_id('r', other), seen['head'], seen['into'],
                       seen['into_head'], [], [], [project], Homes())[0]


def at_the_merge(monkeypatch, do):
    """*do* runs as Core is about to ask git for the press."""
    real = local._project_git

    def run(root, args, *a, **k):
        if '--ff-only' in args:
            do()
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git', run)


@pytest.mark.parametrize('how', ['gitdir', 'commondir'])
def test_a_drive_letter_without_a_root_is_not_taken(project, how):
    drive = os.path.splitdrive(project)[0]
    sub = os.path.join(project, 'sub')
    if how == 'gitdir':
        point(sub, drive + '../store')
    else:
        put(os.path.join(sub, '.git', 'HEAD'), 'ref: refs/heads/main\n')
        put(os.path.join(sub, '.git', 'commondir'), drive + 'store\n')
    refused('sub', LocalNode.git_dirty, project)


def test_the_project_pointer_with_a_drive_and_no_root_is_not_taken(project):
    os.rename(os.path.join(project, '.git'), os.path.join(project, 'store'))
    point(project, os.path.splitdrive(project)[0] + 'store')
    with pytest.raises(OSError):
        gitfiles.git_dirs(project)


def too_long_for(monkeypatch, project):
    """A stand-in for a place where Core cannot look past the path limit, set just below
    *project*."""
    monkeypatch.setattr(gitfiles, '_CUT', len(project) + 2)
    monkeypatch.setattr(gitfiles, '_look', lambda path: path, raising=False)


def too_deep(name, call, project):
    with pytest.raises(OSError) as e:
        call(project)
    assert '"%s" is too deep to be checked' % name in str(e.value), e.value


def failing(monkeypatch, name, end, error):
    real = getattr(os, name)

    def call(path, *a, **k):
        if isinstance(path, str) and os.path.normpath(path).endswith(end):
            raise error(path)
        return real(path, *a, **k)
    monkeypatch.setattr(os, name, call)


def test_a_folder_that_cannot_be_listed_for_its_length_is_not_taken_as_empty(
        project, monkeypatch):
    put(os.path.join(project, 'sub', 'f'))
    too_long_for(monkeypatch, project)
    failing(monkeypatch, 'scandir', 'sub', FileNotFoundError)
    too_deep('sub', LocalNode.git_dirty, project)


def test_a_pointer_that_cannot_be_seen_for_its_length_is_not_taken_as_absent(
        project, outside, monkeypatch):
    point(os.path.join(project, 'sub'), outside)
    too_long_for(monkeypatch, project)
    failing(monkeypatch, 'lstat', os.path.join('sub', '.git'), FileNotFoundError)
    too_deep('sub', LocalNode.git_dirty, project)


def test_a_repository_past_the_length_python_reads_is_refused(project, monkeypatch):
    repo(os.path.join(project, 'sub'))
    too_long_for(monkeypatch, project)
    too_deep('sub', LocalNode.git_untracked, project)


def test_a_folder_closed_to_reading_is_passed_over(project, monkeypatch):
    put(os.path.join(project, 'sub', 'f'))
    failing(monkeypatch, 'scandir', 'sub', PermissionError)
    assert LocalNode.git_dirty(project) is True


@pytest.mark.parametrize('at', ['ign', 'ign/x'])
def test_another_repositorys_worktree_in_an_ignored_folder_does_not_stop_a_merge(
        project, tmp_path, at):
    put(os.path.join(project, '.git', 'info', 'exclude'), 'ign/\n')
    other = side(project, tmp_path)
    source = repo(str(tmp_path / 'source'))
    git(source, 'worktree', 'add', '-q', '--detach', os.path.join(project, *at.split('/')))
    assert LocalNode.git_dirty(project) is False
    seen = looked(project, other)
    assert seen['status'] == 'ok', seen
    assert press(project, other, seen)['outcome'] == 'merged'


def test_a_copy_whose_ignored_worktree_names_the_old_place_still_merges(project, tmp_path):
    put(os.path.join(project, '.git', 'info', 'exclude'), '.wt/\n')
    git(project, 'worktree', 'add', '-q', '--detach', os.path.join(project, '.wt', 'w'))
    copy = str(tmp_path / 'copy')
    shutil.copytree(project, copy)
    other = side(copy, tmp_path)
    seen = looked(copy, other)
    assert seen['status'] == 'ok', seen
    assert press(copy, other, seen)['outcome'] == 'merged'


def test_the_press_says_which_folder_appeared(project, outside, tmp_path, monkeypatch):
    other = side(project, tmp_path)
    seen = looked(project, other)
    at_the_merge(monkeypatch, lambda: point(os.path.join(project, 'sub'), outside))
    with pytest.raises(errors.Conflict) as e:
        press(project, other, seen)
    assert '"sub"' in str(e.value)


def test_a_press_whose_look_ran_out_of_time_says_nothing_changed(
        project, tmp_path, monkeypatch):
    other = side(project, tmp_path)
    seen = looked(project, other)
    at_the_merge(monkeypatch, lambda: monkeypatch.setattr(
        gitfiles, 'time', SimpleNamespace(monotonic=lambda: float('inf'))))
    with pytest.raises(errors.Conflict) as e:
        press(project, other, seen)
    assert 'took too long' in str(e.value) and 'Nothing was changed' in str(e.value)


def test_a_first_look_with_no_answer_is_not_taken_as_fine(project, tmp_path, monkeypatch):
    other = side(project, tmp_path)
    real = merge._run
    monkeypatch.setattr(merge, '_run', lambda path, *a, **k:
                        None if '--others' in a else real(path, *a, **k))
    assert looked(project, other)['status'] == 'refused'


def test_a_worktree_git_may_not_look_at_is_kept(project, outside, tmp_path):
    other = side(project, tmp_path)
    point(os.path.join(other, 'sub'), outside)
    assert LocalNode.remove_worktree(project, other) is False
    assert os.path.isdir(other)


def test_a_question_refused_in_the_middle_of_a_merge_leaves_none_open(
        project, tmp_path, monkeypatch):
    side(project, tmp_path, 'a2')
    put(os.path.join(str(tmp_path / 'other'), 'a'), 'theirs\n')
    git(str(tmp_path / 'other'), 'commit', '-qam', 'theirs')
    put(os.path.join(project, 'a'), 'ours\n')
    git(project, 'commit', '-qam', 'ours')
    real = local._project_git_text

    def ask(root, args, *a, **k):
        if '--diff-filter=U' in args:
            raise OSError('refused')
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git_text', ask)
    with pytest.raises(OSError):
        LocalNode.git_merge(project, 'topic', 'm')
    assert not os.path.exists(os.path.join(project, '.git', 'MERGE_HEAD'))


def test_a_folder_in_the_way_of_the_press_is_still_refused(project, outside, tmp_path,
                                                           monkeypatch):
    put(os.path.join(project, '.git', 'info', 'exclude'), 'lib/\n')
    other = side(project, tmp_path, 'lib')
    seen = looked(project, other)
    assert seen['status'] == 'ok', seen
    at_the_merge(monkeypatch, lambda: point(os.path.join(project, 'lib', 'pkg'), outside))
    with pytest.raises(errors.Conflict) as e:
        press(project, other, seen)
    assert '"lib/pkg"' in str(e.value)


def test_a_merge_whose_abort_is_refused_too_is_said_to_be_left_open(
        project, outside, tmp_path, monkeypatch):
    other = side(project, tmp_path, 'a2')
    put(os.path.join(other, 'a'), 'theirs\n')
    git(other, 'commit', '-qam', 'theirs')
    put(os.path.join(project, 'a'), 'ours\n')
    git(project, 'commit', '-qam', 'ours')
    real = local._project_git_text

    def ask(root, args, *a, **k):
        if '--diff-filter=U' in args:
            point(os.path.join(project, 'sub'), outside)
        return real(root, args, *a, **k)
    monkeypatch.setattr(local, '_project_git_text', ask)
    with pytest.raises(OSError) as e:
        LocalNode.git_merge(project, 'topic', 'm')
    assert 'left open' in str(e.value) and '"sub"' in str(e.value), e.value
    assert os.path.exists(os.path.join(project, '.git', 'MERGE_HEAD'))


def deep(project):
    """A really deep folder of *project*, past 260 characters, and its name from the root."""
    folder = project
    while len(folder) < 265:
        folder = os.path.join(folder, 'v' * 40)
    name = os.path.relpath(folder, project).replace(os.sep, '/')
    try:
        os.makedirs(folder)
    except OSError:
        pytest.skip('this machine does not let Python make a folder past 260 characters')
    return folder, name


def test_a_vendored_repository_past_260_characters_does_not_stop_the_work(
        project, tmp_path, monkeypatch):
    asked, real = [], gitfiles._as_written
    monkeypatch.setattr(gitfiles, '_as_written', lambda p: asked.append(len(p)) or real(p))
    other = side(project, tmp_path)
    folder, _ = deep(project)
    os.rmdir(folder)        # git does not make one this deep: it is moved in, as vendored
    os.rename(repo(str(tmp_path / 'vendored')), folder)
    assert LocalNode.git_dirty(project) is True
    seen = looked(project, other)
    assert seen['status'] == 'ok', seen
    assert press(project, other, seen)['outcome'] == 'merged'
    # with the machine's switch off, only the long form sees that deep
    assert max(asked) > 260


def test_a_pointer_past_260_characters_that_leads_out_is_refused(project, outside):
    folder, name = deep(project)
    point(folder, outside)
    refused(name, LocalNode.git_dirty, project)


def test_a_junction_past_260_characters_is_judged_by_where_it_leads(
        project, tmp_path, monkeypatch):
    """A stand-in for the judge: no network path is named anywhere."""
    import _winapi
    folder, name = deep(project)
    store = str(tmp_path / 'store')
    os.makedirs(store)
    try:
        _winapi.CreateJunction(store, os.path.join(folder, 'j'))
    except OSError:
        pytest.skip('this machine does not let a junction be made past 260 characters')
    assert LocalNode.git_dirty(project) is False
    real = folders._away
    monkeypatch.setattr(folders, '_away', lambda p: 'away' if p.endswith('store') else real(p))
    refused(name + '/j', LocalNode.git_dirty, project)


def test_what_the_task_merge_does_not_write_does_not_stop_it(project, tmp_path):
    put(os.path.join(project, '.git', 'info', 'exclude'), 'node_modules/\nw/\n')
    side(project, tmp_path)
    source = repo(str(tmp_path / 'source'))
    git(source, 'worktree', 'add', '-q', '--detach', os.path.join(project, 'w'))
    point(os.path.join(project, 'node_modules', 'p'), os.path.join(source, '.git'))
    assert LocalNode.git_merge(project, 'topic', 'm')[0] == 'merged'


def test_a_merge_left_open_earlier_is_said_and_left_alone(project, tmp_path):
    other = side(project, tmp_path, 'b')
    put(os.path.join(other, 'a'), 'theirs\n')
    git(other, 'commit', '-qam', 'theirs')
    git(project, 'branch', 'later')
    put(os.path.join(project, 'a'), 'ours\n')
    git(project, 'commit', '-qam', 'ours')
    with pytest.raises(subprocess.CalledProcessError):
        git(project, 'merge', 'topic')
    with pytest.raises(OSError) as e:
        LocalNode.git_merge(project, 'later', 'm')
    assert 'earlier merge is still open' in str(e.value) and project in str(e.value), e.value
    assert os.path.exists(os.path.join(project, '.git', 'MERGE_HEAD'))


@pytest.mark.parametrize('key,value', [
    ('pull.twohead', 'ours'), ('branch.main.mergeOptions', '-s ours'),
    ('branch.main.mergeOptions', '-X ours')])
def test_a_projects_own_merge_settings_do_not_decide_what_arrives(project, tmp_path, key, value):
    other = side(project, tmp_path)
    put(os.path.join(other, 'a'), 'theirs\n')
    git(other, 'commit', '-qam', 'theirs')
    if value == '-X ours':
        put(os.path.join(project, 'a'), 'ours\n')
        git(project, 'commit', '-qam', 'ours')
    git(project, 'config', key, value)
    got = LocalNode.git_merge(project, 'topic', 'm')
    if value == '-X ours':
        assert got == ('conflict', ['a'])
    else:
        assert got[0] == 'merged'
        assert open(os.path.join(project, 'a')).read() == 'theirs\n'


def test_a_merge_git_never_began_is_not_said_to_be_left_open(project, tmp_path, monkeypatch):
    side(project, tmp_path)
    asked, real = [], local._project_git

    def project_git(root, args, **kw):
        asked.append(args)
        return real(root, args, **kw)

    monkeypatch.setattr(local, '_project_git', project_git)
    with pytest.raises(OSError, match='git merge failed'):
        LocalNode.git_merge(project, 'no-such-branch', 'm')
    assert ['merge', '--abort'] not in asked
