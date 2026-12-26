"""fyq322: `store_read` passes only read-only flags to Git (QWEN-REVIEW-T-9013 #2).

Only args[0] was checked against STORE_READS, so a caller's `--output=<path>` (diff writes
a file) or `--ext-diff` / `--textconv` reached Git after the pins. Flags are now an allow-list.
"""
import pytest

from archeus.core.domain import ids
from archeus.node.local import LocalNode, StoreError


@pytest.fixture
def git_calls(monkeypatch):
    seen = []
    monkeypatch.setattr(LocalNode, 'store_open', staticmethod(lambda pid, *, workdirs: 'st'))

    def git(mode, args, *, workdirs, git_dir=None, stdin=None, timeout=120, sink=None):
        seen.append((mode, list(args)))
        return 'ok'
    monkeypatch.setattr(LocalNode, 'store_git', staticmethod(git))
    return seen


@pytest.mark.parametrize('args', [
    pytest.param(['diff', '--output=victim.txt', 'HEAD'], id='diff-output'),
    pytest.param(['diff', '--output', 'victim.txt', 'HEAD'], id='diff-output-split'),
    pytest.param(['diff', '--ext-diff', 'HEAD'], id='diff-ext-diff'),
    pytest.param(['diff', '--textconv', 'HEAD'], id='diff-textconv'),
    pytest.param(['cat-file', '-p', '--git-dir=elsewhere', 'x'], id='git-dir'),
    pytest.param(['rev-parse', '--output=victim.txt', 'HEAD'], id='rev-parse-unknown-flag'),
])
def test_a_store_read_refuses_a_flag_outside_the_read_only_set(git_calls, args):
    with pytest.raises(StoreError, match='not a read-only flag'):
        LocalNode.store_read(ids.new_id('project'), args, workdirs=())
    assert git_calls == []                                   # refused before Git runs


def test_a_store_read_keeps_the_read_only_flags_the_callers_use(git_calls):
    pid = ids.new_id('project')
    LocalNode.store_read(pid, ['rev-parse', '--verify', '-q', 'HEAD'], workdirs=())
    LocalNode.store_read(pid, ['ls-tree', '-r', '-z', '-l', '--full-tree', 'HEAD'], workdirs=())
    LocalNode.store_read(pid, ['diff', '--stat', 'HEAD'], workdirs=())
    assert [args[0] for _, args in git_calls] == ['rev-parse', 'ls-tree', 'diff']
