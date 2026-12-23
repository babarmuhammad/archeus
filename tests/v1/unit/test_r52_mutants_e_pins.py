"""Pins for the T-2219 and T-2220 fixes that their probes do not guard (tools/mutate_r52_e.py).
"""

import ntpath
import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base, fake, fake_agent, sources
from archeus.infra.paths import ExecPaths


def test_fake_start_refuses_a_spawn_marker_before_it_builds_argv(tmp_path, monkeypatch):
    spec = base.ExecutionSpec(execution_id=ids.new_id('execution'), prompt='p',
                              workdir=str(tmp_path), task_contract={})
    paths = ExecPaths(spec.execution_id)
    os.makedirs(os.path.dirname(paths.spawning), exist_ok=True)
    with open(paths.spawning, 'w', encoding='utf-8') as f:
        f.write('{}')

    def no_spawn(*args, **kwargs):
        raise AssertionError('the fake start reached spawn past a spawn marker')

    monkeypatch.setattr(base, 'spawn', no_spawn)
    with pytest.raises(base.AlreadySpawned):
        fake.FakeHarness().start(spec)


def _refused_open(opened):
    def _open(*args, **kwargs):
        opened.append(args)
        raise AssertionError('a Write outside the workdir was opened')
    return _open


def test_fake_write_refuses_an_absolute_path_without_opening_it(monkeypatch):
    opened = []
    monkeypatch.setitem(fake_agent.__dict__, 'open', _refused_open(opened))
    monkeypatch.setattr(fake_agent.os, 'makedirs', lambda *a, **k: None)
    fake_agent.write({'file_path': '/outside.txt', 'content': 'x'})
    assert opened == []


def test_fake_write_refuses_a_drive_relative_path_without_opening_it(monkeypatch):
    opened = []
    monkeypatch.setitem(fake_agent.__dict__, 'open', _refused_open(opened))
    # drive letters are Windows': ntpath reads one on every system
    monkeypatch.setattr(fake_agent, 'os', SimpleNamespace(
        path=ntpath, sep='\\', getcwd=os.getcwd, makedirs=lambda *a, **k: None))
    fake_agent.write({'file_path': 'C:outside.txt', 'content': 'x'})
    assert opened == []


def test_a_cut_keeps_a_not_excludable_item_over_an_unloaded_one(tmp_path, monkeypatch):
    monkeypatch.setattr(sources, 'MAX_ITEMS', 1)
    managed = tmp_path / 'managed.json'
    managed.write_text('{"permissions": {"deny": ["a"]}}', encoding='utf-8')
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'settings.json').write_text('{', encoding='utf-8')
    work = tmp_path / 'work'
    work.mkdir()
    inv = sources.take(str(home), str(work), [], managed=str(managed))
    assert inv['truncated'] is True
    assert [i['status'] for i in inv['items']] == ['not_excludable']
