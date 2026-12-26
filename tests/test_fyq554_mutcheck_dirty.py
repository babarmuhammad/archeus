"""fyq554: mutcheck_stage._dirty runs git from the repo root, so it works from any cwd."""
import importlib.util
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(TOOLS))


def _load_mutcheck():
    spec = importlib.util.spec_from_file_location('mutcheck_stage', TOOLS / 'mutcheck_stage.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_dirty_check_works_from_a_directory_outside_the_repo(monkeypatch, tmp_path):
    mc = _load_mutcheck()
    monkeypatch.chdir(tmp_path)
    assert isinstance(mc._dirty(mc.SRC), str)
