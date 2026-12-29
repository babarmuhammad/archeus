"""T-3213 · a byte order mark in a skill template put the generated header above the frontmatter.

The two reads of `tools/gen_plugin.py` (source slice, lines 20-55 of the file as
it is after the fix; the one-word change of this card is `:54`, which used to be
`encoding='utf-8'` while `:28` already read `utf-8-sig`):

    NOTE = ('<!-- Generated from claude_sessions/skills_templates by '
            'tools/gen_plugin.py \u2014 do not edit here. -->\n')            # :20-21

    def _templates():                                                      # :24
        for name in sorted(os.listdir(SRC)):                               # claude_sessions/skills_templates
            p = os.path.join(SRC, name, 'SKILL.md')
            if os.path.isfile(p):
                yield name, open(p, encoding='utf-8-sig').read().replace('\r\n', '\n')   # :28

    def _wanted():                                                         # :31
        out = {}
        for name, text in _templates():
            lines = text.split('\n')
            # the note goes after the frontmatter, which must stay the first thing
            if lines and lines[0].strip() == '---':                        # :37 FRONTMATTER BRANCH
                end = lines.index('---', 1)
                text = '\n'.join(lines[:end + 1]) + '\n' + NOTE + '\n'.join(lines[end + 1:])
            else:                                                          # :40 ELSE BRANCH
                text = NOTE + text                                         # :41 header above everything
            out[os.path.join(name, 'SKILL.md')] = text
        return out

    def _have():                                                           # :46
        out = {}
        for root, _dirs, names in os.walk(DST):                            # plugin/skills
            for n in names:
                if n != 'SKILL.md':
                    continue
                p = os.path.join(root, n)
                out[os.path.relpath(p, DST)] = open(
                    p, encoding='utf-8-sig').read().replace('\r\n', '\n')   # :54 (was 'utf-8')
        return out

A template that starts with U+FEFF (what a Windows editor, `Out-File`,
`Set-Content` or a checkout through a smudge filter leaves behind) used to reach
`_wanted` with the mark inside the text. `'\ufeff'.isspace()` is False, so
`lines[0].strip()` did not remove it, `'\ufeff---' != '---'`, the `:40` else
branch ran and `NOTE` was prepended *before* the frontmatter: a SKILL.md whose
YAML block is no longer the first thing in the file, written out that way by
`main`. The same mark kept in `_have` made `main(['--check'])` report "out of
sync" for a byte-for-byte correct tree, so no run of the tool could ever settle
it. The fix is the one the package already uses for the same class of file
(`repos.head_branch`, `_gitdir`, `read_extra_paths`): read both with
`utf-8-sig`.

Which branch each probe catches:

* `test_a_marked_template_keeps_its_frontmatter_first` — the `:37` frontmatter
  branch, into which a marked first line must still fall (a mark pushed it to
  the `:40` else branch, header first).
* `test_sync_writes_the_skill_without_the_mark` — the same mis-branch, seen
  through `main([])`: the mark and the misplaced header used to be written out.
* `test_check_is_quiet_when_both_trees_carry_the_mark` — `:54`: `_have` kept the
  mark while `_wanted` stripped it, so `--check` returned 1 forever.
* `test_an_unmarked_template_is_unchanged` — the ordinary `:37` path, no mark
  anywhere: the fix must not disturb files that have none.
* `test_a_body_that_starts_with_a_mark_only_name_is_still_a_frontmatter_less_skill`
  — the `:40-41` else branch for a genuinely frontmatter-less template, which is
  what makes the first probe honest.

SRC and DST are monkeypatched to tmp_path in every probe: nothing under
claude_sessions/skills_templates or plugin/skills is read, written, deleted or
chmod-ed. Fixture shape is the one tests/v1/unit/test_r52_t2231_b.py:19-30 uses
for this tool.
"""

import os

import pytest

from tools import gen_plugin as GP

BOM = '\ufeff'
UTF8_BOM = b'\xef\xbb\xbf'
NOTE = GP.NOTE
ALPHA = os.path.join('alpha', 'SKILL.md')


@pytest.fixture
def plugin_trees(monkeypatch, tmp_path):
    """Empty DST and a writable SRC, so the real trees are never touched."""
    src = tmp_path / 'templates'
    dst = tmp_path / 'skills'
    (src / 'alpha').mkdir(parents=True)
    dst.mkdir()
    monkeypatch.setattr(GP, 'SRC', str(src))
    monkeypatch.setattr(GP, 'DST', str(dst))
    return src, dst


def _template(src, data):
    path = src / 'alpha' / 'SKILL.md'
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, bytes):
        path.write_bytes(data)
    else:
        path.write_text(data, encoding='utf-8')
    return path


# ── probe 1: the :37 frontmatter branch must still be taken for a marked template ──

def test_a_marked_template_keeps_its_frontmatter_first(plugin_trees):
    src, _dst = plugin_trees
    _template(src, UTF8_BOM + b'---\nname: alpha\n---\nbody\n')
    text = GP._wanted()[ALPHA]
    assert text.startswith('---\n'), repr(text[:40])
    assert text.count(NOTE) == 1
    # the note sits after the closing '---' of the frontmatter, not before the opening one
    head, sep, rest = text.partition(NOTE)
    assert sep == NOTE
    assert head == '---\nname: alpha\n---\n', repr(head)
    assert rest == 'body\n'


# ── probe 2: main([]) used to write the mark and the header above the frontmatter ──

def test_sync_writes_the_skill_without_the_mark(plugin_trees):
    src, dst = plugin_trees
    _template(src, UTF8_BOM + b'---\nname: alpha\n---\nbody\n')
    assert GP.main([]) == 0
    out = (dst / 'alpha' / 'SKILL.md').read_bytes()
    assert not out.startswith(UTF8_BOM), repr(out[:40])
    assert not out.startswith(BOM.encode('utf-8'))
    assert out.decode('utf-8').splitlines()[0] == '---'
    assert out.decode('utf-8') == ('---\nname: alpha\n---\n' + NOTE + 'body\n')


# ── probe 3: :54 — _have kept the mark _wanted stripped, so --check never settled ──

def test_check_is_quiet_when_both_trees_carry_the_mark(plugin_trees, capsys):
    src, dst = plugin_trees
    _template(src, '---\nname: alpha\n---\nbody\n')
    assert GP.main([]) == 0
    # a Windows editor / smudge filter puts the mark on both sides afterwards
    produced = dst / 'alpha' / 'SKILL.md'
    produced.write_bytes(UTF8_BOM + produced.read_bytes())
    _template(src, UTF8_BOM + (src / 'alpha' / 'SKILL.md').read_bytes())
    assert GP.main(['--check']) == 0, capsys.readouterr().out


# ── probe 4: the ordinary, unmarked file is untouched by the fix ──

def test_an_unmarked_template_is_unchanged(plugin_trees, capsys):
    src, dst = plugin_trees
    _template(src, '---\nname: alpha\n---\nbody\n')
    assert GP._wanted()[ALPHA] == '---\nname: alpha\n---\n' + NOTE + 'body\n'
    assert GP.main([]) == 0
    assert (dst / 'alpha' / 'SKILL.md').read_bytes() == (
        '---\nname: alpha\n---\n' + NOTE + 'body\n').encode('utf-8')
    assert GP.main(['--check']) == 0, capsys.readouterr().out


# ── probe 5: the :40-41 else branch is for genuinely frontmatter-less templates ──

def test_a_body_that_starts_with_a_mark_only_name_is_still_a_frontmatter_less_skill(
        plugin_trees):
    src, _dst = plugin_trees
    # a 'name:' line with no '---' fence is NOT frontmatter: the else branch owns it
    _template(src, 'name: alpha\njust prose, no frontmatter at all\n')
    text = GP._wanted()[ALPHA]
    assert text == NOTE + 'name: alpha\njust prose, no frontmatter at all\n'
    assert text.startswith(NOTE)
