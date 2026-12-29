"""fyq849 (review T-9337 #6): a WebP sibling whose PNG was deleted is retired, and --check
reports it. OWNER pin: docs/img/tour-gui-short.webp and tour-tui-short.webp have no PNG
beside them by design (the tour tool makes them and docs/getting-started.md links them),
so the sweep cannot be added before the owner rules which .webp files are derived."""
import importlib.util
import os
from pathlib import Path

import pytest

pytest.importorskip('PIL.Image')

ROOT = Path(__file__).resolve().parents[1]


def _load(monkeypatch, root):
    spec = importlib.util.spec_from_file_location(
        'optimize_images_fyq849', str(ROOT / 'tools' / 'optimize_images.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(root))
    monkeypatch.setattr(mod, 'PNG_DIRS', ['shots'])
    monkeypatch.setattr(mod, 'WEBP_DIR', 'shots')
    monkeypatch.setattr(mod, 'PNG_FILES', [])
    monkeypatch.setattr(mod, 'MIRRORS', {})
    return mod


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9337 #6): a .webp whose PNG was deleted '
                   'is never retired; tour-gui-short.webp / tour-tui-short.webp have no PNG by '
                   'design, so the owner must rule which WebPs are derived before a sweep')
def test_a_webp_without_its_png_is_reported_by_check_and_removed_by_a_run(tmp_path, monkeypatch, capsys):
    (tmp_path / 'shots').mkdir()
    orphan = tmp_path / 'shots' / 'gone.webp'
    orphan.write_bytes(b'RIFF-stale')

    mod = _load(monkeypatch, tmp_path)
    assert mod.main(check=True) == 1
    assert os.path.join('shots', 'gone.webp') in capsys.readouterr().out
    mod = _load(monkeypatch, tmp_path)
    mod.main(check=False)
    assert not orphan.exists()
