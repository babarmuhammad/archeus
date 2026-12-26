"""Template sync in tools/gen_plugin.py, run on temp trees only.

SRC and DST are pointed at directories under tmp_path, so the real plugin/ and
claude_sessions/ trees are never read or written by these tests.
"""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTE = ('<!-- Generated from claude_sessions/skills_templates by '
        'tools/gen_plugin.py — do not edit here. -->\n')


def _load():
    spec = importlib.util.spec_from_file_location(
        'gen_plugin', os.path.join(ROOT, 'tools', 'gen_plugin.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


gp = _load()


@pytest.fixture
def trees(tmp_path, monkeypatch):
    src = tmp_path / 'src'
    dst = tmp_path / 'dst'
    src.mkdir()
    dst.mkdir()
    monkeypatch.setattr(gp, 'SRC', str(src))
    monkeypatch.setattr(gp, 'DST', str(dst))
    return src, dst


def _template(src, name, data, rel='SKILL.md'):
    path = src / name / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def test_note_after_frontmatter(trees):
    src, _ = trees
    _template(src, 'alpha', b'---\nname: x\n---\nbody')
    assert gp._wanted()[os.path.join('alpha', 'SKILL.md')] == '---\nname: x\n---\n' + NOTE + 'body'


def test_note_first_without_frontmatter(trees):
    src, _ = trees
    _template(src, 'alpha', b'body')
    assert gp._wanted()[os.path.join('alpha', 'SKILL.md')] == NOTE + 'body'


def test_crlf_normalised(trees):
    src, _ = trees
    _template(src, 'alpha', b'---\r\nname: x\r\n---\r\nbody\r\n')
    out = gp._wanted()[os.path.join('alpha', 'SKILL.md')]
    assert '\r' not in out
    assert out == '---\nname: x\n---\n' + NOTE + 'body\n'


def test_check_passes_and_fails(trees, capsys):
    src, dst = trees
    _template(src, 'alpha', b'---\nname: x\n---\nbody\n')
    assert gp.main([]) == 0
    assert gp.main(['--check']) == 0

    stale = dst / 'stale' / 'SKILL.md'
    stale.parent.mkdir()
    stale.write_text('old', encoding='utf-8')
    assert gp.main(['--check']) == 1
    assert 'out of sync' in capsys.readouterr().out

    stale.unlink()
    stale.parent.rmdir()
    (dst / 'alpha' / 'SKILL.md').unlink()
    assert gp.main(['--check']) == 1
    assert 'out of sync' in capsys.readouterr().out


def test_no_templates_and_stale_sweep(trees, capsys):
    src, dst = trees
    assert gp.main([]) == 1
    assert 'no templates found' in capsys.readouterr().out

    _template(src, 'alpha', b'body\n')
    orphan = dst / 'gone' / 'SKILL.md'
    orphan.parent.mkdir()
    orphan.write_text('left behind', encoding='utf-8')
    assert gp.main([]) == 0
    assert not orphan.exists()
    assert (dst / 'alpha' / 'SKILL.md').is_file()


@pytest.mark.xfail(strict=True, reason=(
    "gen_plugin.py:24-26 reads only <name>/SKILL.md, so a nested template "
    "file is never synced, and --check stays green; the module docstring "
    "(lines 6-7) promises a test fails when the trees differ"))
def test_extra_template_file_is_synced(trees):
    src, dst = trees
    _template(src, 'alpha', b'---\nname: x\n---\nbody\n')
    _template(src, 'alpha', b'ref\n', rel='references/x.md')
    assert gp.main([]) == 0
    assert (dst / 'alpha' / 'references' / 'x.md').is_file()


def test_unclosed_frontmatter_raises(trees):
    src, _ = trees
    _template(src, 'alpha', b'---\nname: x\nbody\n')
    with pytest.raises(ValueError):
        gp._wanted()
