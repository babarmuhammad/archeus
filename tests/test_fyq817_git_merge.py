from types import SimpleNamespace

import pytest

from archeus.node import local
from archeus.node.local import LocalNode

OK = SimpleNamespace(returncode=0, stdout='', stderr='')
CONFLICT = SimpleNamespace(returncode=1, stdout='', stderr='CONFLICT')
SHA = 'a' * 40


def _git(monkeypatch, abort, head=SHA):
    def run(root, args, timeout=60, **kw):
        if 'merge' in args and '--abort' not in args:
            return CONFLICT
        if '--abort' in args:
            return abort
        return OK

    def text(root, args, timeout=60):
        if args[0] == 'diff':
            return 'a.py\n'
        if args[0] == 'rev-parse':
            return head
        return ''

    monkeypatch.setattr(local, '_project_git', run)
    monkeypatch.setattr(local, '_project_git_text', text)


def test_a_conflict_whose_abort_fails_raises_instead_of_reporting_a_clean_conflict(
        monkeypatch, tmp_path):
    _git(monkeypatch, abort=None)
    with pytest.raises(OSError, match='abort'):
        LocalNode.git_merge(str(tmp_path), SHA, 'merge it')


def test_a_merge_whose_head_cannot_be_read_is_not_reported_as_merged(monkeypatch, tmp_path):
    _git(monkeypatch, abort=OK, head='')
    monkeypatch.setattr(local, '_project_git', lambda root, args, timeout=60: OK)
    with pytest.raises(OSError, match='head'):
        LocalNode.git_merge(str(tmp_path), SHA, 'merge it')
