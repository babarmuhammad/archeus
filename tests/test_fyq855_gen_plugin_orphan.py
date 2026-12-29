"""A template folder without a SKILL.md must stop the sync, not delete the
shipped plugin copy of that skill."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'gen_plugin', os.path.join(ROOT, 'tools', 'gen_plugin.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gp = _load()


@pytest.fixture
def trees(tmp_path, monkeypatch):
    src = tmp_path / 'src'
    dst = tmp_path / 'dst'
    src.mkdir()
    dst.mkdir()
    monkeypatch.setattr(gp, 'SRC', str(src))
    monkeypatch.setattr(gp, 'DST', str(dst))
    return src, dst


def test_a_template_folder_without_skill_md_stops_the_sync(trees):
    src, dst = trees
    (src / 'alpha').mkdir()
    (src / 'alpha' / 'SKILL.md').write_bytes(b'body\n')
    (src / 'beta').mkdir()
    (src / 'beta' / 'SKILL.bak').write_bytes(b'body\n')
    shipped = dst / 'beta' / 'SKILL.md'
    shipped.parent.mkdir()
    shipped.write_text('shipped', encoding='utf-8')
    assert gp.main([]) == 1
    assert shipped.read_text(encoding='utf-8') == 'shipped'
