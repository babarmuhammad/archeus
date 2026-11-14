"""T-1611 — claude_sessions/gui_html.py vendor allowlist, content types and page
assembly (lines 1-80: _read, _scan_vendor, VENDOR_FILES, _VENDOR_TYPES,
vendor_asset, _build_html, PAGE).

The vendor tree and the web tree are redirected to tmp_path where a test writes
files. The real web directory is only read, never written. No network, no
subprocess, nothing under ~/.claude.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pathlib import Path

import pytest

from claude_sessions import gui_html


def _vendor(monkeypatch, tmp_path, files):
    root = tmp_path / 'vendor'
    for rel, data in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    monkeypatch.setattr(gui_html, '_VENDOR', root)
    return root


def _allowlist(monkeypatch, tmp_path, files):
    root = _vendor(monkeypatch, tmp_path, files)
    allow = {rel: root / rel for rel in files}
    monkeypatch.setattr(gui_html, 'VENDOR_FILES', allow)
    return allow


# ── traversal and normalisation ───────────────────────────────

@pytest.mark.parametrize('rel', ['../x', '/../x', 'a/../../x', '..\\x', '', None])
def test_vendor_asset_refuses_traversal_forms(monkeypatch, tmp_path, rel):
    _allowlist(monkeypatch, tmp_path, {'x': b'secret'})
    assert gui_html.vendor_asset(rel) is None


def test_leading_slash_and_dot_segments_normalise(monkeypatch, tmp_path):
    _allowlist(monkeypatch, tmp_path, {'anime.esm.min.js': b'anime'})
    for rel in ('anime.esm.min.js', '/anime.esm.min.js', './anime.esm.min.js', '/./anime.esm.min.js'):
        assert gui_html.vendor_asset(rel) == (b'anime', 'text/javascript'), rel


# ── content types ─────────────────────────────────────────────

@pytest.mark.parametrize('name, ctype', [
    ('a.js', 'text/javascript'),
    ('a.JS', 'text/javascript'),
    ('a.mjs', 'text/javascript'),
    ('a.css', 'text/css'),
    ('a.txt', 'text/plain'),
    ('a.map', 'application/json'),
    ('a.woff2', 'application/octet-stream'),
])
def test_content_type_table(monkeypatch, tmp_path, name, ctype):
    _allowlist(monkeypatch, tmp_path, {name: b'x'})
    assert gui_html.vendor_asset(name) == (b'x', ctype)


def test_vendor_asset_returns_bytes_and_type(monkeypatch, tmp_path):
    _allowlist(monkeypatch, tmp_path, {'lib/three.js': b'abc'})
    assert gui_html.vendor_asset('lib/three.js') == (b'abc', 'text/javascript')


# ── allowlist scan ────────────────────────────────────────────

def test_scan_vendor_uses_relative_posix_keys(monkeypatch, tmp_path):
    _vendor(monkeypatch, tmp_path, {'lib/x.js': b'1', 'top.css': b'2'})
    found = gui_html._scan_vendor()
    assert set(found) == {'lib/x.js', 'top.css'}
    assert all('\\' not in k for k in found)


def test_vendor_files_is_built_at_import_time(monkeypatch, tmp_path):
    _vendor(monkeypatch, tmp_path, {'a.js': b'1'})
    snapshot = dict(gui_html.VENDOR_FILES)
    _vendor(monkeypatch, tmp_path, {'a.js': b'1', 'b.js': b'2'})
    assert gui_html.VENDOR_FILES == snapshot
    assert 'b.js' in gui_html._scan_vendor()


def test_missing_vendor_dir_scans_to_empty(monkeypatch, tmp_path):
    monkeypatch.setattr(gui_html, '_VENDOR', tmp_path / 'absent')
    assert gui_html._scan_vendor() == {}


@pytest.mark.xfail(strict=True, reason=(
    'gui_html.py:48-52 _scan_vendor uses rglob and is_file(), which follow symlinks, so a link '
    'planted under the vendor tree is allowlisted and vendor_asset serves its target (:71); '
    'the docstring at :41-44 claims the allowlist is traversal-safe'))
def test_symlink_out_of_vendor_is_not_served(monkeypatch, tmp_path):
    outside = tmp_path / 'outside.txt'
    outside.write_bytes(b'not vendored')
    root = _vendor(monkeypatch, tmp_path, {'ok.js': b'1'})
    link = root / 'evil.js'
    try:
        os.symlink(str(outside), str(link))
    except (OSError, NotImplementedError) as e:
        pytest.skip('this account cannot create a symlink: %s' % e)
    assert 'evil.js' not in gui_html._scan_vendor()


# ── page assembly ─────────────────────────────────────────────

def test_js_bundle_order_and_files_exist():
    names = list(gui_html._JS)
    for n in names:
        assert (Path(gui_html._WEB) / n).is_file(), n
    assert names.index('app.js') < names.index('tour.js')
    assert names[0] == 'cluster-spec.js'


def test_placeholders_are_present_in_index_html():
    html = gui_html._read('index.html')
    assert '<!--CSS-->' in html
    assert '<!--JS-->' in html


def test_missing_index_html_fails_to_build(monkeypatch, tmp_path):
    monkeypatch.setattr(gui_html, '_WEB', tmp_path / 'empty-web')
    monkeypatch.setattr(gui_html, '_cache', {})
    with pytest.raises(FileNotFoundError):
        gui_html._build_html()
