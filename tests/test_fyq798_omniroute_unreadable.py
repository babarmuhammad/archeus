import os

import pytest

from claude_sessions import jsonstore, omniroute


def test_merge_dead_does_not_overwrite_a_cache_it_could_not_read(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    p = omniroute.dead_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write('[1, 2]')

    def unreadable_load(path, default=None, *, expect=dict, quarantine=True):
        jsonstore.unreadable.add(os.path.abspath(path))
        return {}
    monkeypatch.setattr(jsonstore, 'load', unreadable_load)

    omniroute._merge_dead(p, [{'id': 'm1', 'ok': True}], False)
    with open(p, encoding='utf-8') as f:
        assert f.read() == '[1, 2]'
