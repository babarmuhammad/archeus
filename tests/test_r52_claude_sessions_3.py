"""R52 probes for claude_sessions/workspace.py (manifest reading), plugins.py (the
marketplace and installed-plugin JSON readers) and render.py (sanitising and width
helpers for transcript and frame text).

Strict xfail names the source line it fails on:

Every other probe is a branch no existing test names. No process is started and
every file lives under tmp_path.
"""

import json
import os

import pytest

from claude_sessions import plugins
from claude_sessions import render
from claude_sessions import workspace


def _manifest_path(root):
    return os.path.join(str(root), workspace.MANIFEST_DIR, workspace.MANIFEST_NAME)


def _put_manifest(root, text):
    p = _manifest_path(root)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


@pytest.mark.parametrize('flag', ['true', 'false'])
def test_a_boolean_schema_version_is_refused_not_migrated_as_current(tmp_path, flag):
    _put_manifest(tmp_path, '{"schema_version": %s, "safe_to_launch": true}' % flag)
    got = workspace.load_manifest(str(tmp_path))
    assert got.get('_corrupt') or got.get('_newer')


def test_a_manifest_that_vanishes_after_the_listing_is_flagged_unreadable(tmp_path, monkeypatch):
    target = _manifest_path(tmp_path)
    real_isfile = os.path.isfile
    monkeypatch.setattr(os.path, 'isfile',
                        lambda p: True if os.path.normcase(p) == os.path.normcase(target)
                        else real_isfile(p))
    got = workspace.load_manifest(str(tmp_path))
    assert got.get('_unreadable') is True


def test_a_marketplace_file_with_a_bom_is_read_like_any_other(tmp_path):
    mdir = tmp_path / 'plugins'
    mdir.mkdir()
    body = json.dumps({'m1': {'source': {'source': 'github', 'repo': 'o/r'},
                              'installLocation': str(tmp_path / 'x')}})
    (mdir / 'known_marketplaces.json').write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    rows = plugins.known_marketplaces(str(tmp_path))
    assert [(r['name'], r['repo']) for r in rows] == [('m1', 'o/r')]


def test_a_missing_marketplace_file_reads_as_no_marketplaces(tmp_path):
    assert plugins.known_marketplaces(str(tmp_path)) == []


def test_a_non_text_install_path_gives_no_contents_instead_of_a_crash():
    assert plugins.contents(5) == {}
    assert plugins.contents(['not', 'a', 'path']) == {}


def test_a_non_dict_installed_entry_is_skipped_and_the_rest_kept(tmp_path):
    (tmp_path / 'plugins').mkdir()
    doc = {'plugins': {'p@m': ['junk', {'scope': 'user', 'installPath': 'x'}]}}
    (tmp_path / 'plugins' / 'installed_plugins.json').write_text(json.dumps(doc), encoding='utf-8')
    rows = plugins.installed(str(tmp_path))
    assert [(r['name'], r['scope']) for r in rows] == [('p', 'user')]


def test_empty_inputs_render_as_empty_text_and_pad_to_their_width():
    assert render.clean(None) == ''
    assert render.clean('') == ''
    assert render.trunc('', 0) == ''
    assert render.fit('', 3) == '   '


def test_a_carriage_return_in_a_row_becomes_one_space_and_the_width_holds():
    assert render.sgr_safe('a\rb') == 'a b'
    assert render.disp_width(render.fit('a\rb', 5)) == 5
