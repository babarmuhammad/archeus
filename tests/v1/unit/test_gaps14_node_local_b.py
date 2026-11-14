"""T-1491: the uncovered branches of `archeus/node/local.py` 1790-1841 (`_publish_once`,
`_write_tree`, `_export_tree`) at tip c05dbf89. No source file is edited.

Ranked, denial first: 1830-1831 revision refused before any store; 1836-1837 no store, none
opened; 1838-1840 rev-parse naming another commit refused, trailing newline accepted; 1841-1842
walk differs from the tree; 1831-1834 git timeout is min(120, time left); 1831 expired deadline
before the first git call; 1808-1812 blobs to cat-file one oid per line, gitlinks ask for nothing;
1803-1804 expired deadline before the first directory; 1795-1803 failed update-ref naming the same
commit is the same publication; 1805 a directory under a non-empty top is FileExistsError (probe).
Covered elsewhere: test_gaps_node_local_b.py (another commit), test_pins_node_local_1300_1898.py
(directory order, no blobs), test_node_local_staging_gaps.py (revision via run_confined_check).
"""

import os
from types import SimpleNamespace

import pytest

from archeus.node import local
from archeus.node.local import LocalNode, StoreError

REV = 'b' * 40
OTHER = 'd' * 40
A = 'a' * 40
B = 'e' * 40
C = 'c' * 40


@pytest.fixture(autouse=True)
def no_git(monkeypatch):
    def boom(*a, **k):
        raise AssertionError('Git was reached by a call that must never reach it')
    monkeypatch.setattr(local, '_git_exe', boom)


def _tree(dirs=(), entries=()):
    return SimpleNamespace(dirs=list(dirs), entries=list(entries))


def _git(monkeypatch, answers=None, fail=()):
    """A recording `store_git`: rev-parse answers *answers* (default: REV with a newline), the
    update-ref in *fail* raises, ls-tree answers an empty listing, and anything else is empty."""
    calls = []

    def git(mode, args, *, workdirs, git_dir=None, timeout=120, stdin=None, sink=None):
        calls.append((args[0], list(args), timeout))
        if args[0] in fail:
            raise StoreError('git %s refused' % args[0])
        if args[0] == 'rev-parse':
            return (REV + '\n') if answers is None else answers
        if args[0] == 'ls-tree':
            sink.end()
        return ''
    monkeypatch.setattr(LocalNode, 'store_git', staticmethod(git))
    monkeypatch.setattr(LocalNode, 'store_open', staticmethod(lambda pid, *, workdirs: 'store'))
    return calls


def _store(monkeypatch, tmp_path, present=True):
    target = str(tmp_path / 'store-of-project')
    if present:
        os.makedirs(target)
    monkeypatch.setattr(local, 'repo_store', lambda pid: target)
    return target


def _export(tmp_path, revision=REV, pid='p'):
    top = tmp_path / 'top'
    top.mkdir(exist_ok=True)
    return local._export_tree(pid, revision, str(top), (), local._Deadline('export'))


@pytest.mark.parametrize('revision', [None, '', 'A' * 40, 'a' * 39, 'g' * 40])
def test_a_revision_core_cannot_export_is_refused_before_any_store_is_looked_for(
        monkeypatch, tmp_path, revision):
    monkeypatch.setattr(local, 'repo_store',
                        lambda pid: pytest.fail('a store was looked for'))
    calls = _git(monkeypatch)
    with pytest.raises(StoreError, match='not a revision Core exports'):
        _export(tmp_path, revision)
    assert calls == []


def test_no_store_for_the_project_refuses_and_no_store_is_opened(monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path, present=False)
    calls = _git(monkeypatch)
    monkeypatch.setattr(LocalNode, 'store_open',
                        staticmethod(lambda pid, *, workdirs: pytest.fail('store opened')))
    with pytest.raises(StoreError, match='no store holds %s for p' % REV):
        _export(tmp_path)
    assert calls == []


def test_rev_parse_naming_another_commit_is_refused_and_a_trailing_newline_is_accepted(
        monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path)
    _git(monkeypatch, answers=OTHER + '\n')
    with pytest.raises(StoreError, match='%s is not a commit in the store' % REV):
        _export(tmp_path)
    _git(monkeypatch, answers=REV + '\n')
    assert _export(tmp_path) is None


def test_an_export_whose_walk_differs_from_its_tree_is_refused(monkeypatch, tmp_path):
    _store(monkeypatch, tmp_path)
    _git(monkeypatch)
    monkeypatch.setattr(local, '_seed_walk', lambda top, deadline: {'x': ('f', 1, A)})
    with pytest.raises(StoreError, match='the export of %s differs from its tree' % REV):
        _export(tmp_path)


def test_each_git_call_is_bounded_by_the_smaller_of_120_and_the_time_left(monkeypatch,
                                                                         tmp_path):
    now = [1000.0]
    monkeypatch.setattr(local, '_clock', lambda: now[0])
    _store(monkeypatch, tmp_path)
    calls = _git(monkeypatch)
    _export(tmp_path)
    assert {t for _name, _args, t in calls} == {120}
    calls.clear()
    deadline = local._Deadline('export')
    now[0] += local.SEED_DEADLINE - 7
    top = tmp_path / 'top'
    top.mkdir(exist_ok=True)
    local._export_tree('p', REV, str(top), (), deadline)
    assert {t for _name, _args, t in calls} == {7}


def test_an_expired_deadline_refuses_before_the_first_git_call(monkeypatch, tmp_path):
    now = [1000.0]
    monkeypatch.setattr(local, '_clock', lambda: now[0])
    _store(monkeypatch, tmp_path)
    calls = _git(monkeypatch)
    deadline = local._Deadline('export')
    now[0] += local.SEED_DEADLINE
    top = tmp_path / 'top'
    top.mkdir()
    with pytest.raises(StoreError, match='ran past its deadline'):
        local._export_tree('p', REV, str(top), (), deadline)
    assert calls == []


def test_blobs_go_to_cat_file_one_oid_per_line_in_tree_order_and_gitlinks_ask_for_nothing(
        tmp_path):
    top = str(tmp_path)
    tree = _tree(dirs=['x', 'sub'], entries=[('100644', A, 3, 'x/a.txt'),
                                             ('160000', C, None, 'sub'),
                                             ('100755', B, 4, 'run.sh')])
    asked = []
    local._write_tree(tree, top, local._Deadline('w'), lambda **kw: asked.append(kw))
    assert len(asked) == 1
    kw = asked[0]
    assert kw['stdin'] == (A + '\n' + B + '\n').encode('ascii')
    assert isinstance(kw['sink'], local._Blobs)
    assert kw['sink'].want == [(A, 3, os.path.join(top, 'x', 'a.txt')),
                               (B, 4, os.path.join(top, 'run.sh'))]
    assert os.path.isdir(os.path.join(top, 'sub'))


def test_an_expired_deadline_refuses_before_the_first_directory_is_made(monkeypatch, tmp_path):
    now = [1000.0]
    monkeypatch.setattr(local, '_clock', lambda: now[0])
    deadline = local._Deadline('w')
    now[0] += local.SEED_DEADLINE
    with pytest.raises(StoreError, match='ran past its deadline'):
        local._write_tree(_tree(dirs=['d']), str(tmp_path), deadline,
                          lambda **kw: pytest.fail('batch reached'))
    assert not (tmp_path / 'd').exists()


def test_a_failed_update_that_names_the_same_commit_is_the_same_publication(monkeypatch):
    calls = _git(monkeypatch, answers=REV + '\n', fail=('update-ref',))
    ref = 'refs/archeus/exec/exe_x/seed'
    assert local._publish_once(ref, REV, 'store', ()) == REV
    assert [name for name, _a, _t in calls] == ['update-ref', 'rev-parse']


def test_a_directory_already_present_under_a_non_empty_top_is_an_os_error(tmp_path):
    (tmp_path / 'x').mkdir()
    (tmp_path / 'stray.txt').write_bytes(b'not empty')
    with pytest.raises(OSError) as err:
        local._write_tree(_tree(dirs=['x']), str(tmp_path), local._Deadline('w'),
                          lambda **kw: pytest.fail('batch reached'))
    assert type(err.value) is FileExistsError
