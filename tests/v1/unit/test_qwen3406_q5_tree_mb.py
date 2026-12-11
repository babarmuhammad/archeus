"""T-3406: q5_measure.tree_mb must fail loudly when a measured folder is missing.

The module is loaded by file path with importlib (it is not a package). If the
isdir check in tree_mb is removed, the missing-folder test fails: os.walk
yields nothing for a missing folder and the size silently becomes 0.0.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
MODULE_PATH = REPO_ROOT / "tools" / "v2_research" / "a0c_run" / "q5_measure.py"


def load_q5_measure():
    # q5_measure does `from a0c_common import check_run` at import time; its
    # sibling folder must be importable. a0c_common itself is stdlib-only
    # defs and constants, so importing it has no side effects.
    sys.path.insert(0, str(MODULE_PATH.parent))
    try:
        spec = importlib.util.spec_from_file_location("q5_measure", MODULE_PATH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(MODULE_PATH.parent))
    return mod


def test_tree_mb_missing_folder_raises(tmp_path):
    q5 = load_q5_measure()
    with pytest.raises(FileNotFoundError):
        q5.tree_mb(tmp_path / "missing")


def test_tree_mb_one_meb_file(tmp_path):
    q5 = load_q5_measure()
    folder = tmp_path / "pkg"
    folder.mkdir()
    (folder / "blob.bin").write_bytes(b"x" * (1024 * 1024))
    assert q5.tree_mb(folder) == 1.0
