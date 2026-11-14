"""Round-26 gap probes for skills (card T-1730).

SKILL.md frontmatter parsing, name slugging and install destinations. Two strict
xfails are source defects: a BOM-prefixed SKILL.md loses its frontmatter, and
install_skill given a relative '.' source deletes the destination root.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import skills


def _skill(root, name, text):
    d = os.path.join(str(root), name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'SKILL.md'), 'wb') as fh:
        fh.write(text)
    return d


def test_a_hostile_skill_name_is_slugged_into_the_skills_root(tmp_path):
    root = tmp_path / 'skills'

    got = skills.write_skill_raw(str(root), '../../escape', 'body\n')

    assert os.path.dirname(got) == str(root)
    assert os.path.isfile(os.path.join(got, 'SKILL.md'))
    assert not (tmp_path / 'escape').exists()
    assert sorted(os.listdir(tmp_path)) == ['skills']


def test_crlf_skill_md_yields_name_description_and_its_folded_continuation(tmp_path):
    text = (b"---\r\nname: crlf-skill\r\ndescription: >-\r\n  first part\r\n"
            b"  second part\r\n---\r\n\r\nbody here\r\n")
    d = _skill(tmp_path, 'crlf', text)

    meta, body = skills.parse_skill(d)

    assert meta['name'] == 'crlf-skill'
    assert meta['description'] == 'first part second part'
    assert 'body here' in body


def test_skill_md_with_no_closing_fence_has_no_meta_and_keeps_the_whole_text_as_body(tmp_path):
    text = b"---\nname: open-ended\ndescription: never closed\n\nbody\n"
    d = _skill(tmp_path, 'unclosed', text)

    meta, body = skills.parse_skill(d)

    assert meta == {}
    assert body == text.decode('utf-8')
    assert [n for n, _desc, _d in skills.list_skills(str(tmp_path))] == ['unclosed']


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/skills.py:113 tests text.startswith('---') on text read with "
    "encoding='utf-8' (skills.py:108), which keeps a UTF-8 BOM as U+FEFF; a BOM "
    "SKILL.md (common from Windows editors) loses its name and description"))
def test_a_bom_prefixed_skill_md_still_yields_its_frontmatter(tmp_path):
    d = _skill(tmp_path, 'bom-skill',
               b"\xef\xbb\xbf---\nname: bom-skill\ndescription: byte order mark survives parsing\n---\n\nbody\n")

    meta, _body = skills.parse_skill(d)

    assert meta.get('name') == 'bom-skill'
    assert meta.get('description') == 'byte order mark survives parsing'


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/skills.py:402 takes basename(normpath(src)); for a relative '.' "
    "source that is '.', so dest is dest_root itself and the rmtree at :409 deletes the "
    "whole skills root (siblings included). The self-install guard at :404 compares "
    "realpath(src) with realpath(dest) and does not catch it"))
def test_installing_a_relative_dot_source_does_not_wipe_its_sibling_skills(tmp_path, monkeypatch):
    root = tmp_path / 'skills'
    _skill(root, 'keep', b"---\nname: keep\n---\nkeep\n")
    src = _skill(root, 'mine', b"---\nname: mine\n---\nmine\n")
    monkeypatch.chdir(src)

    skills.install_skill('.', str(root))

    assert os.path.isfile(os.path.join(str(root), 'keep', 'SKILL.md'))
