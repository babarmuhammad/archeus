import importlib.util
import os
import random

import pytest

Image = pytest.importorskip('PIL.Image')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tree(root):
    d = root / 'shots'
    d.mkdir(parents=True)
    rnd = random.Random(0)
    im = Image.new('RGB', (200, 200))
    im.putdata([tuple(rnd.randrange(2) * 255 for _ in range(3)) for _ in range(200 * 200)])
    im.save(str(d / 'a.png'), compress_level=0)


def _load(monkeypatch, root):
    spec = importlib.util.spec_from_file_location(
        'optimize_images_fyq715', os.path.join(ROOT, 'tools', 'optimize_images.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(root))
    monkeypatch.setattr(mod, 'PNG_DIRS', ['shots'])
    monkeypatch.setattr(mod, 'WEBP_DIR', 'shots')
    monkeypatch.setattr(mod, 'PNG_FILES', [])
    monkeypatch.setattr(mod, 'MIRRORS', {})
    return mod


def test_check_and_run_agree_on_the_webp_sibling(tmp_path, monkeypatch, capsys):
    check_root, run_root = tmp_path / 'check', tmp_path / 'run'
    _tree(check_root)
    _tree(run_root)
    mod = _load(monkeypatch, check_root)
    mod.main(check=True)
    flagged = os.path.join('shots', 'a.webp') in capsys.readouterr().out

    mod = _load(monkeypatch, run_root)
    mod.main(check=False)
    assert flagged == os.path.isfile(str(run_root / 'shots' / 'a.webp'))


def test_check_after_a_run_is_clean(tmp_path, monkeypatch):
    _tree(tmp_path)
    mod = _load(monkeypatch, tmp_path)
    mod.main(check=False)
    assert mod.main(check=True) == 0
