"""T-1488: uncovered branches of `archeus/node/local.py` 1643-1753 (`import_workspace`,
`seed_workspace`) at tip c05dbf89; no source edited. Denial first: 1710, 1739, 1744, 1748; then
the positive control 1751; then 1682-1686 and 1679. Fakes only, no Git or network.
"""

import hashlib
import os

import pytest

from archeus.core.domain import ids
from archeus.infra import paths
from archeus.node import local
from archeus.node.local import LocalNode, StoreError

SEED = 'a' * 40
REV = 'b' * 40
TREE = 'c' * 40
ID_A = hashlib.sha1(b'blob 4\0one\n').hexdigest()
ID_B = hashlib.sha1(b'blob 4\0two\n').hexdigest()
INDEX = [('100644', ID_A, 'a.txt'), ('100644', ID_B, 'sub/b.txt')]


def _blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def _rec(mode, oid, size, path):
    return b'%s blob %s %d\t%s\0' % (mode.encode(), oid.encode(), size, path.encode())


def _put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError('Git was reached by a call that must never reach it')
    monkeypatch.setattr(local, '_git_exe', boom)
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    os.makedirs(paths.repos_dir())
    monkeypatch.setattr(LocalNode, 'store_open',
                        staticmethod(lambda pid, *, workdirs: str(tmp_path / 'store')))


def _import(monkeypatch, seed_rows, work_files, commit=None):
    """The import over a seed of *seed_rows* (rel, bytes) and a workspace of *work_files*."""
    eid = ids.new_id('execution')
    work = paths.ExecPaths(eid).work
    for rel, data in work_files:
        _put(os.path.join(work, *rel.split('/')), data)
    ref = local._import_ref(eid)
    seed_recs = b''.join(_rec('100644', _blob(d), len(d), p) for p, d in seed_rows)
    back = b''.join(_rec('100644', _blob(d), len(d), p) for p, d in work_files)

    def git(mode, args, *, workdirs, git_dir=None, timeout=120, stdin=None, sink=None):
        if args[0] == 'rev-parse' and not args[-1].endswith('^{commit}'):
            assert args[-1] == ref
            raise StoreError('git rev-parse failed: nothing there')
        if args[0] == 'ls-tree':
            sink.feed(seed_recs if args[-1] == SEED else back)
            sink.end()
            return ''
        if args[0] == 'fast-import':
            list(stdin)
            return ''
        if args[0] == 'rev-parse':
            return REV + '\n'
        return commit or 'tree %s\nparent %s\n\nmsg\n' % (TREE, SEED)
    monkeypatch.setattr(LocalNode, 'store_git', staticmethod(git))
    return eid, work


def test_changed_lists_added_deleted_and_modified_entries_sorted_by_text(monkeypatch):
    eid, _ = _import(monkeypatch, [('a.txt', b'one\n'), ('gone.txt', b'gone\n')],
                     [('a.txt', b'two\n'), ('new.txt', b'new\n')])
    got = LocalNode.import_workspace('p', eid, SEED, workdirs=())
    assert got['files_changed'] == ['A new.txt', 'D gone.txt', 'M a.txt']
    assert (got['deleted'], got['revision'], got['tree']) == (1, REV, TREE)


def test_files_changed_is_cut_to_the_first_500_entries_and_says_how_many(monkeypatch):
    eid, _ = _import(monkeypatch, [], [('f%03d' % i, b'x') for i in range(501)])
    got = LocalNode.import_workspace('p', eid, SEED, workdirs=())
    assert got['files_changed'] == ['A f%03d' % i for i in range(500)]
    assert got['files_changed_total'] == 501


@pytest.mark.parametrize('commit', [
    'tree %s\ntree %s\nparent %s\n\nmsg\n' % (TREE, 'd' * 40, SEED),
    'tree %s\nparent %s\n\nmsg\n' % (TREE, 'd' * 40),
], ids=['two-trees', 'one-wrong-parent'])
def test_a_read_back_commit_that_is_not_what_core_sent_is_refused(monkeypatch, commit):
    eid, _ = _import(monkeypatch, [], [('x', b'1')], commit=commit)
    with pytest.raises(StoreError, match='is not what Core sent'):
        LocalNode.import_workspace('p', eid, SEED, workdirs=())


class _SeedGit:
    """`store_git` for one seed: Core's `.git` steps, the store's answers, and the index."""

    def __init__(self, *, ref_at=SEED, head_tree=TREE, index=INDEX, race=None):
        self.ref_at, self.head_tree, self.index, self.race = ref_at, head_tree, index, race
        self.calls = []

    def __call__(self, mode, args, *, workdirs, git_dir=None, timeout=120, stdin=None, sink=None):
        op = args[0]
        self.calls.append(op)
        if op == 'init':
            dot = os.path.join(args[-1], '.git')
            for d in ('objects', 'objects/info', 'refs'):
                os.makedirs(os.path.join(dot, *d.split('/')))
            for name in ('HEAD', 'config'):
                _put(os.path.join(dot, name), b'')
            if self.race:
                _put(os.path.join(self.race, 'mine'), b'mine')
        elif op == 'ls-tree':
            sink.feed(_rec('100644', ID_A, 4, 'a.txt') + _rec('100644', ID_B, 4, 'sub/b.txt'))
            sink.end()
        elif op == 'fetch':
            _put(os.path.join(git_dir, 'shallow'), SEED.encode() + b'\n')
        elif op == 'update-ref':
            _put(os.path.join(git_dir, *args[1].split('/')), args[2].encode() + b'\n')
        elif op == 'symbolic-ref':
            _put(os.path.join(git_dir, 'HEAD'), b'ref: %s\n' % args[2].encode())
        elif op == 'read-tree':
            _put(os.path.join(git_dir, 'index'), b'INDEX')
        elif op == 'ls-files':
            sink.feed(b''.join(b'%s %s 0\t%s\0' % (m.encode(), o.encode(), p.encode())
                               for m, o, p in self.index))
            sink.end()
        elif op == 'rev-parse':
            if args[-1].endswith('^{commit}'):
                return self.ref_at + '\n'
            return self.head_tree if args[-1] == 'HEAD^{tree}' else TREE
        return ''


def _seed(monkeypatch, *, eid=None, files=None, **knobs):
    """seed_workspace over a fake Git: returns (eid, work, stage, fake)."""
    eid = eid or ids.new_id('execution')
    work, stage = paths.ExecPaths(eid).work, paths.seed_staging(eid)
    fake = _SeedGit(**knobs)
    content = list((files or {'a.txt': b'one\n', 'sub/b.txt': b'two\n'}).items())

    def write_tree(tree, top, deadline, batch):
        for rel, data in content:
            _put(os.path.join(top, *rel.split('/')), data)
    monkeypatch.setattr(LocalNode, 'store_git', staticmethod(fake))
    monkeypatch.setattr(local, '_write_tree', write_tree)
    return eid, work, stage, fake


def test_a_seed_ref_naming_another_commit_refuses_before_anything_is_made(monkeypatch):
    eid, _work, stage, fake = _seed(monkeypatch, ref_at='d' * 40)
    with pytest.raises(StoreError, match='does not name %s' % SEED):
        LocalNode.seed_workspace('p', eid, SEED, 'archeus/m.k', workdirs=())
    assert fake.calls == ['rev-parse'] and not os.path.exists(stage)


def test_a_working_tree_that_differs_from_its_tree_refuses_before_seed_meta(monkeypatch):
    eid, work, _stage, _fake = _seed(monkeypatch,
                                     files={'a.txt': b'two\n', 'sub/b.txt': b'two\n'})
    monkeypatch.setattr(local, '_seed_meta',
                        lambda *a: pytest.fail('_seed_meta reached before the walk refused'))
    with pytest.raises(StoreError, match='differs from its tree'):
        LocalNode.seed_workspace('p', eid, SEED, 'archeus/m.k', workdirs=())
    assert not os.path.exists(work)


@pytest.mark.parametrize('knob', [
    {'index': [('100644', ID_A, 'a.txt'), ('100644', 'e' * 40, 'sub/b.txt')]},
    {'head_tree': 'f' * 40},
], ids=['index-blob', 'head-tree-differs-from-store-tree'])
def test_a_bad_index_or_head_tree_refuses_and_is_not_renamed(monkeypatch, knob):
    eid, work, stage, _fake = _seed(monkeypatch, **knob)
    with pytest.raises(StoreError, match='is not its tree'):
        LocalNode.seed_workspace('p', eid, SEED, 'archeus/m.k', workdirs=())
    assert not os.path.exists(work) and os.path.isdir(stage)


def test_a_workspace_that_appears_during_the_build_refuses_before_the_rename(monkeypatch):
    eid = ids.new_id('execution')
    work = paths.ExecPaths(eid).work
    _seed(monkeypatch, eid=eid, race=work)
    stage = paths.seed_staging(eid)
    with pytest.raises(StoreError, match='a seed target that already exists'):
        LocalNode.seed_workspace('p', eid, SEED, 'archeus/m.k', workdirs=())
    assert open(os.path.join(work, 'mine'), 'rb').read() == b'mine' and os.path.isdir(stage)


def test_a_clean_seed_is_renamed_in_as_the_workspace_and_returned(monkeypatch):
    eid, work, stage, _fake = _seed(monkeypatch)
    assert LocalNode.seed_workspace('p', eid, SEED, 'archeus/m.k', workdirs=()) == work
    assert not os.path.exists(stage)
    assert open(os.path.join(work, 'sub', 'b.txt'), 'rb').read() == b'two\n'
    assert open(os.path.join(work, '.git', 'HEAD'), 'rb').read() == b'ref: refs/heads/archeus/m.k\n'
