"""T-1535: measure, palette, sibling, target and write logic of tools/optimize_images.py
(lines 112-216). Each test names the source branch whose removal or inversion it
catches. Images are built in memory under tmp_path, ROOT points at tmp_path, and no
subprocess, network or user config is used. Byte counts are never asserted, only outcomes.
"""

import importlib.util
import os
import random
from pathlib import Path

import pytest

Image = pytest.importorskip('PIL.Image')

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


@pytest.fixture
def opt(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'optimize_images_t1535', os.path.join(ROOT, 'tools', 'optimize_images.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path))
    return mod


def _save(im, path):
    im.save(str(path))
    return str(path)


def _put(root, rel, data=b'x'):
    path = os.path.join(str(root), rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Path(path).write_bytes(data)
    return path


def _ui_image():
    rng = random.Random(1)
    palette = [(rng.randrange(256), rng.randrange(256), rng.randrange(256)) for _ in range(16)]
    im = Image.new('RGB', (256, 256))
    im.putdata([rng.choice(palette) for _ in range(256 * 256)])
    return im


def test_rmse_is_zero_for_equal_images_and_the_offset_otherwise(opt):
    """Lines 118-125: identical images give 0.0; a constant offset of 2 gives 2.0."""
    a = Image.new('L', (8, 8), 10)
    assert opt._rmse(a, a) == 0.0
    assert opt._rmse(a, Image.new('L', (8, 8), 12)) == pytest.approx(2.0)


def test_rmse_counts_an_alpha_only_difference(opt):
    """Lines 113-117: same RGB, alpha 255 against 0, is scored over four bands, sqrt(255**2 / 4)."""
    a = Image.new('RGBA', (4, 4), (10, 20, 30, 255))
    b = Image.new('RGBA', (4, 4), (10, 20, 30, 0))
    assert opt._rmse(a, b) == pytest.approx(127.5)


def test_rmse_converts_a_palette_image_to_the_source_mode(opt):
    """Line 118: a 'P' image is converted to the source mode, so equal colours score 0.0."""
    src = Image.new('RGB', (4, 4), (200, 100, 50))
    palette = src.quantize(colors=16)
    assert palette.mode == 'P'
    assert opt._rmse(src, palette) == 0.0


def _with_transparency():
    im = Image.new('P', (2, 2))
    im.info['transparency'] = 0
    return im


@pytest.mark.parametrize('make, expected', [
    (lambda: Image.new('RGBA', (2, 2)), True),
    (lambda: Image.new('LA', (2, 2)), True),
    (lambda: Image.new('RGB', (2, 2)), False),
    (_with_transparency, True),
    (lambda: Image.new('P', (2, 2)), False),
], ids=['rgba', 'la', 'rgb', 'palette-with-transparency', 'palette-plain'])
def test_has_alpha_reads_the_band_and_the_transparency_key(opt, make, expected):
    """Line 134: an alpha band or a `transparency` info key counts; plain RGB does not."""
    assert opt._has_alpha(make()) is expected


def test_optimized_png_is_refused_above_rmse_max(opt, monkeypatch, tmp_path):
    """Lines 151-152: a lossy palette is refused above RMSE_MAX and accepted under a loose limit."""
    rng = random.Random(3)
    noise = Image.new('RGB', (128, 128))
    noise.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                   for _ in range(128 * 128)])
    noisy = _save(noise, tmp_path / 'noise.png')
    monkeypatch.setattr(opt, 'RMSE_MAX', 0.0)
    assert opt._optimized_png(noisy) is None
    monkeypatch.setattr(opt, 'RMSE_MAX', 1000.0)
    assert opt._optimized_png(noisy) is not None


def test_quantize_method_depends_on_alpha(opt, monkeypatch, tmp_path):
    """Line 147: FASTOCTREE with alpha, MAXCOVERAGE otherwise. The spy calls the real quantize."""
    rgb = _save(_ui_image(), tmp_path / 'rgb.png')
    rgba = _save(_ui_image().convert('RGBA'), tmp_path / 'rgba.png')
    methods = []
    real = Image.Image.quantize

    def spy(self, *args, **kwargs):
        methods.append(kwargs.get('method'))
        return real(self, *args, **kwargs)
    monkeypatch.setattr(Image.Image, 'quantize', spy)
    opt._optimized_png(rgb)
    opt._optimized_png(rgba)
    assert methods == [Image.MAXCOVERAGE, Image.FASTOCTREE]


def test_optimized_png_keeps_a_real_gain_and_refuses_no_gain(opt, tmp_path):
    """Lines 153-155: a palette at least MIN_GAIN smaller is returned within the bound;
    a flat image whose palette PNG is larger gives None."""
    ui = _save(_ui_image(), tmp_path / 'ui.png')
    data = opt._optimized_png(ui)
    assert data is not None
    assert len(data) <= os.path.getsize(ui) * (1 - opt.MIN_GAIN)
    flat = _save(Image.new('RGB', (256, 256), (10, 20, 30)), tmp_path / 'flat.png')
    assert opt._optimized_png(flat) is None


def test_webp_sibling_is_riff_for_flat_art_and_none_when_png_is_smaller(opt, tmp_path):
    """Line 164: a large flat image gives RIFF bytes; a 3x3 noise PNG (96 B) has a WebP of
    118 B, so no sibling."""
    flat = _save(Image.new('RGB', (256, 256), (10, 20, 30)), tmp_path / 'flat.png')
    data = opt._webp_sibling(flat)
    assert data is not None and data[:4] == b'RIFF'
    rng = random.Random(2)
    tiny = Image.new('RGB', (3, 3))
    tiny.putdata([(rng.randrange(256), rng.randrange(256), rng.randrange(256))
                  for _ in range(9)])
    assert opt._webp_sibling(_save(tiny, tmp_path / 'tiny.png')) is None


def test_targets_pair_docs_img_pngs_with_webp_and_put_www_pngs_alone(opt, tmp_path):
    """Lines 177-188: docs/img png gives png and webp, www/public/img gives png only,
    non-png names are ignored, and PNG_FILES and MIRRORS appear only when present."""
    png = Image.new('RGB', (4, 4), (1, 2, 3))
    for rel in ('docs/img/a.png', 'docs/img/c.png', 'www/public/img/d.png',
                'www/public/icon-512.png'):
        path = os.path.join(str(tmp_path), *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        png.save(path)
    _put(tmp_path, os.path.join('docs', 'img', 'b.txt'))
    _put(tmp_path, os.path.join('docs', 'graph-real.webp'), b'RIFF')
    a, c = os.path.join('docs', 'img', 'a.png'), os.path.join('docs', 'img', 'c.png')
    assert opt._targets() == [
        ('png', a), ('webp', a), ('png', c), ('webp', c),
        ('png', os.path.join('www', 'public', 'img', 'd.png')),
        ('png', os.path.join('www', 'public', 'icon-512.png')),
        ('mirror', os.path.join('docs', 'graph-real.webp')),
    ]


def test_targets_is_empty_when_nothing_exists(opt):
    """Lines 175-176 and 183-188: a missing directory is skipped; no source means no job."""
    assert opt._targets() == []


def test_write_none_retires_a_stale_file_and_check_keeps_it(opt, tmp_path, capsys):
    """Lines 196-204: data None removes the file and records it stale; with check the
    file is kept and still recorded."""
    out = _put(tmp_path, os.path.join('docs', 'x.webp'), b'old')
    stale = []
    assert opt._write('docs/x.webp', 'docs/x.png', None, stale, True, 'n') == 0
    assert os.path.isfile(out) and stale == ['docs/x.webp']
    stale = []
    assert opt._write('docs/x.webp', 'docs/x.png', None, stale, False, 'n') == 0
    assert not os.path.exists(out) and stale == ['docs/x.webp']
    assert 'removed' in capsys.readouterr().out


def test_write_leaves_an_identical_file_alone(opt, tmp_path):
    """Lines 205-206: an existing file with the same bytes is kept and not stale."""
    out = _put(tmp_path, os.path.join('docs', 'x.webp'), b'a' * 100)
    _put(tmp_path, os.path.join('docs', 'x.png'), b's' * 2000)
    stale = []
    assert opt._write('docs/x.webp', 'docs/x.png', b'a' * 100, stale, False, 'n') == 0
    assert stale == [] and Path(out).read_bytes() == b'a' * 100


def test_write_rewrites_a_near_identical_file(opt, tmp_path):
    """A same-size or near-size file with different bytes is stale: a size window
    cannot tell a screenshot apart from its predecessor."""
    out = _put(tmp_path, os.path.join('docs', 'x.webp'), b'a' * 100)
    _put(tmp_path, os.path.join('docs', 'x.png'), b's' * 2000)
    stale = []
    assert opt._write('docs/x.webp', 'docs/x.png', b'b' * 150, stale, False, 'n') == 1850
    assert stale == ['docs/x.webp'] and Path(out).read_bytes() == b'b' * 150


def test_write_rewrites_and_reports_the_saving(opt, tmp_path):
    """Lines 207-214: a change beyond 1024 bytes is written, recorded stale, and the saving
    is source size minus new size."""
    out = os.path.join(str(tmp_path), 'docs', 'x.webp')
    _put(tmp_path, os.path.join('docs', 'x.png'), b's' * 2000)
    stale = []
    assert opt._write('docs/x.webp', 'docs/x.png', b'w' * 500, stale, False, 'q80') == 1500
    assert Path(out).read_bytes() == b'w' * 500
    assert stale == ['docs/x.webp']
