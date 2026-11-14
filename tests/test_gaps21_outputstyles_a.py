"""T-1671 — claude_sessions/outputstyles.py: hand-edited files and the branches no test pins yet.

Probes, highest risk first:
  1. :181-187 current() with a settings.json whose top level is a JSON array, number or string
     must not raise. Strict xfail: _load (:168-178) returns non-object JSON unchecked, so
     `.get` raises AttributeError.
  2. :116-135 _parse of a style saved with a UTF-8 byte-order mark keeps its frontmatter.
     Strict xfail: :118 opens with encoding='utf-8', so the BOM stays in the text and `^---` misses.
  3. :237-251 read() of a custom style whose frontmatter name differs from its file name must
     return its own body. Strict xfail: read resolves by file name (:237-240), listing by name.
  4. :301-310 delete() of the same style by its listed name must remove the file. Strict xfail,
     same cause as 3 (:302-303).
  5. :116-135 CRLF frontmatter (a file edited on Windows) parses name and description.
  6. :125-129 a frontmatter line without a colon is skipped and the other keys still parse.
  7. :130 an empty `name:` value falls back to the file stem.
  8. :122-123 unclosed frontmatter: the whole text is the body and nothing raises.
  9. :143-147 a styles directory that is a regular file is skipped; built-ins and user rows remain.
  10. :162-165, :209 select() into a project with no .claude directory creates settings.json.

Seams: tmp_path only. cfgdir and project_path are always passed, so no real config dir is read
or written. No subprocess, no network.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import outputstyles


def _proj(tmp_path):
    proj = tmp_path / 'proj'
    (proj / '.claude' / 'output-styles').mkdir(parents=True)
    return str(proj)


def _cfg(tmp_path):
    cfg = tmp_path / 'cfg'
    (cfg / 'output-styles').mkdir(parents=True, exist_ok=True)
    return str(cfg)


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:172 _load returns non-object JSON unchecked and current() (:184-187) "
    "calls .get on it: a hand-edited settings.json holding [1], 42 or \"text\" raises "
    "AttributeError instead of falling back to 'default'"))
@pytest.mark.parametrize('body', ['[1]', '42', '"text"'])
def test_non_object_settings_json_falls_back_to_default(tmp_path, body):
    cfg = _cfg(tmp_path)
    (tmp_path / 'cfg' / 'settings.json').write_text(body, encoding='utf-8')
    assert outputstyles.current(None, cfg) == 'default'


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:118 opens the style with encoding='utf-8', so a UTF-8 byte-order mark "
    "(what Windows PowerShell 5.1 -Encoding utf8 writes) stays in the text and the frontmatter "
    "regex at :103 never matches: the name falls back to the file stem"))
def test_style_saved_with_a_byte_order_mark_keeps_its_frontmatter(tmp_path):
    path = tmp_path / 'bommed.md'
    path.write_bytes(b'\xef\xbb\xbf---\nname: Bommed\ndescription: Saved on Windows\n---\n\nbody\n')
    parsed = outputstyles._parse(str(path))
    assert parsed['name'] == 'Bommed'
    assert parsed['description'] == 'Saved on Windows'


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:237-240 read() looks for '<slugified listed name>.md' only, while "
    "listing() (:141-155) shows the frontmatter name: a style named Reviewer in notes.md is "
    "listed but read() falls through to the built-in starter body"))
def test_read_returns_a_custom_style_by_its_listed_name(tmp_path):
    proj = _proj(tmp_path)
    cfg = _cfg(tmp_path)
    style = tmp_path / 'proj' / '.claude' / 'output-styles' / 'notes.md'
    style.write_text('---\nname: Reviewer\ndescription: Mine\n---\n\nCustom body.\n',
                     encoding='utf-8')
    assert outputstyles.read('Reviewer', proj, cfg) == 'Custom body.'


@pytest.mark.xfail(strict=True, reason=(
    "outputstyles.py:302-303 delete() removes '<slugified listed name>.md' only: a style "
    "listed as Reviewer from notes.md answers 'Reviewer not found' and the file stays"))
def test_delete_removes_a_custom_style_by_its_listed_name(tmp_path):
    proj = _proj(tmp_path)
    cfg = _cfg(tmp_path)
    style = tmp_path / 'proj' / '.claude' / 'output-styles' / 'notes.md'
    style.write_text('---\nname: Reviewer\n---\n\nCustom body.\n', encoding='utf-8')
    ok, _msg = outputstyles.delete('Reviewer', proj, cfg)
    assert ok is True
    assert not style.exists()


def test_crlf_frontmatter_from_a_windows_edit_parses(tmp_path):
    path = tmp_path / 'crlf.md'
    path.write_bytes(b'---\r\nname: Crlf\r\ndescription: Windows edited\r\n---\r\n\r\nbody\r\n')
    parsed = outputstyles._parse(str(path))
    assert parsed['name'] == 'Crlf'
    assert parsed['description'] == 'Windows edited'
    assert parsed['body'] == 'body'


def test_a_frontmatter_line_without_a_colon_is_skipped_and_the_rest_parses(tmp_path):
    path = tmp_path / 'junk.md'
    path.write_text('---\nname: Junked\nthis line has no colon\n'
                    'description: still here\n---\nbody\n', encoding='utf-8')
    parsed = outputstyles._parse(str(path))
    assert parsed['name'] == 'Junked'
    assert parsed['description'] == 'still here'


def test_an_empty_name_value_falls_back_to_the_file_stem(tmp_path):
    path = tmp_path / 'stem-wins.md'
    path.write_text('---\nname:\ndescription: d\n---\nbody\n', encoding='utf-8')
    parsed = outputstyles._parse(str(path))
    assert parsed['name'] == 'stem-wins'
    assert parsed['description'] == 'd'


def test_unclosed_frontmatter_is_the_whole_body_and_does_not_raise(tmp_path):
    path = tmp_path / 'unclosed.md'
    path.write_text('---\nname: Open\nstill typing', encoding='utf-8')
    parsed = outputstyles._parse(str(path))
    assert parsed['name'] == 'unclosed'
    assert parsed['description'] == ''
    assert 'name: Open' in parsed['body']


def test_a_styles_path_that_is_a_file_is_skipped_and_the_rest_still_lists(tmp_path):
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'output-styles').write_text('not a directory', encoding='utf-8')
    cfg = _cfg(tmp_path)
    (tmp_path / 'cfg' / 'output-styles' / 'mine.md').write_text('---\nname: Mine\n---\nb\n',
                                                               encoding='utf-8')
    rows = outputstyles.listing(str(proj), cfg)
    names = [s['name'] for s in rows]
    assert names[:3] == [n for n, _d in outputstyles.BUILTIN]
    assert 'Mine' in names
    assert all(s['scope'] != 'project' for s in rows)


def test_select_into_a_project_with_no_claude_directory_creates_its_settings(tmp_path):
    proj = tmp_path / 'fresh'
    proj.mkdir()
    ok, msg = outputstyles.select('Learning', str(proj), _cfg(tmp_path))
    assert ok is True
    settings = proj / '.claude' / 'settings.json'
    assert json.loads(settings.read_text(encoding='utf-8')) == {'outputStyle': 'Learning'}
    assert 'this project' in msg
    assert os.path.isfile(settings)
