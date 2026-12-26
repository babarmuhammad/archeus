"""fyq728 rows (dev tools): the predictable temp name in tools/_rename_brand.py _put and the
case-sensitive home-path match in tools/shot_tui.py demoise. Nothing outside tmp_path is written."""

import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / 'tools'


def _load(name):
    sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location('fyq728_' + name, TOOLS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_put_never_touches_a_preexisting_tmp_sibling(tmp_path):
    rename = _load('_rename_brand')
    target = tmp_path / 'notes.txt'
    target.write_text('old', encoding='utf-8')
    sibling = tmp_path / 'notes.txt.tmp'
    sibling.write_text('someone else data', encoding='utf-8')

    rename._put(str(target), 'new')

    assert target.read_text(encoding='utf-8') == 'new'
    assert sibling.read_text(encoding='utf-8') == 'someone else data'


def test_demoise_replaces_home_path_in_any_case(monkeypatch, tmp_path):
    shot_tui = _load('shot_tui')
    home = tmp_path / 'Users' / 'MabUser'
    home.mkdir(parents=True)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    sandbox = tmp_path / 'sandbox'

    text = 'project ' + str(home).upper() + os.sep + 'proj | ' + str(sandbox) + os.sep + 'x'
    out = shot_tui.demoise(text, str(sandbox))

    assert 'MABUSER' not in out.upper()
    assert shot_tui.DEMO_ROOT in out
