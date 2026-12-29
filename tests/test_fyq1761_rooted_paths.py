"""From Python 3.13 on, Windows' `os.path.isabs` answers False for a path with a root and no
drive (`/x`). What refuses such a path must not depend on the version."""

import ntpath
import os

import pytest

from archeus.core.execution import canonical
from archeus.harnesses import fake_agent
from archeus.infra import paths


@pytest.fixture(autouse=True)
def python_313(monkeypatch):
    if os.name == 'nt':
        monkeypatch.setattr(ntpath, 'isabs', lambda p: os.fspath(p).replace('/', '\\')[:2] == '\\\\'
                            or os.fspath(p).replace('/', '\\')[1:3] == ':\\')


def test_a_work_tree_with_a_root_is_never_taken_for_the_workspace():
    assert canonical._tree_not_inside('/outside', None) is True
    assert canonical._tree_not_inside('sub', None) is False


@pytest.mark.parametrize('path', ['/out.txt', '/a/out.txt'] + (['\\out.txt'] if os.name == 'nt' else []))
def test_the_fake_agent_writes_nothing_at_a_rooted_path(monkeypatch, path):
    monkeypatch.setattr(fake_agent.os, 'makedirs', lambda *a, **k: pytest.fail('went on to write'))
    fake_agent.write({'file_path': path, 'content': 'x'})


def test_a_linux_home_is_judged_by_linux_rules():
    assert paths.archeus_home({'HOME': '/fake', 'XDG_DATA_HOME': ''}, 'linux').endswith(
        os.path.join('fake', '.local', 'share', 'archeus'))
    with pytest.raises(ValueError):
        paths.archeus_home({'HOME': 'fake', 'XDG_DATA_HOME': ''}, 'linux')
