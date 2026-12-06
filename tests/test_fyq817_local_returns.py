from types import SimpleNamespace

import pytest

from archeus.node import local
from archeus.node.local import LocalNode


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by test_gaps19 (listed means True); '
                   'owner decides whether a refused removal answers False')
def test_a_worktree_git_refused_to_remove_is_not_reported_as_removed(monkeypatch, tmp_path):
    path = str(tmp_path / 'wt')
    monkeypatch.setattr(local, '_project_git_text',
                        lambda root, args, timeout=60: 'worktree %s\n' % path)
    monkeypatch.setattr(local, '_project_git', lambda root, args, timeout=60:
                        SimpleNamespace(returncode=1, stdout='', stderr='locked'))
    assert LocalNode.remove_worktree(str(tmp_path), path) is False


@pytest.mark.xfail(strict=True, reason='OWNER: boot would abort on a refused compaction; '
                   'owner decides fail-closed boot')
def test_a_registry_that_cannot_be_compacted_raises(monkeypatch, tmp_path):
    monkeypatch.setattr(local, 'run_dir', lambda: str(tmp_path))
    monkeypatch.setattr(local, 'processes_registry', lambda: str(tmp_path / 'reg.jsonl'))
    monkeypatch.setattr(local.config, 'write_atomic', lambda path, text, **kw: False)
    node = LocalNode.__new__(LocalNode)
    monkeypatch.setattr(node, 'unended', lambda: [], raising=False)
    with pytest.raises(OSError, match='registry'):
        node.compact_registry()
