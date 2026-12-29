import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'optimize_images_fyq724', os.path.join(ROOT, 'tools', 'optimize_images.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_put_never_writes_through_a_planted_tmp_name(tmp_path):
    pytest.importorskip('PIL.Image')          # the tool imports it at its top
    mod = _load()
    victim = tmp_path / 'outside.bin'
    victim.write_bytes(b'KEEP')
    master = tmp_path / 'desktop.png'
    master.write_bytes(b'OLD')
    try:
        os.link(victim, str(master) + '.tmp')
    except OSError:
        pytest.skip('hard links not available here')
    mod._put(str(master), b'NEW')
    assert victim.read_bytes() == b'KEEP'
    assert master.read_bytes() == b'NEW'
