"""fyq496 — triage round 59 rows G92, G93, G95, G96, G97.

Each test pins one claim from D:\\Archeus\\.collab\\runs\\triage-r59.md against the code it names.
Every test that touches a config or home directory points ARCHEUS_HOME and CLAUDE_CONFIG_DIR at tmp_path.
"""

import json
import os
import shutil
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import harnesses, outputstyles, proc, sessions, skillscan, skills, system_prompt  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))


# ── G92 outputstyles ─────────────────────────────────────────

def _styles_dir(tmp_path):
    d = tmp_path / 'cfg' / 'output-styles'
    d.mkdir(parents=True)
    return d, str(tmp_path / 'cfg')


def test_g92_utf16_style_is_listed_as_unreadable_and_save_refuses(tmp_path):
    """T-2358 F2: a UTF-16 BOM style used to be read as garbage and offered for save."""
    d, cfg = _styles_dir(tmp_path)
    path = d / 'Old.md'
    raw = '---\nname: Old\ndescription: x\n---\n\nold body\n'.encode('utf-16')
    path.write_bytes(raw)

    rows = [s for s in outputstyles.listing(cfgdir=cfg) if s['name'] == 'Old']
    assert rows and rows[0].get('unreadable') is True

    ok, msg = outputstyles.save('Old', 'new', 'new body', cfgdir=cfg)

    assert ok is False
    assert path.read_bytes() == raw


def test_g92_latin1_style_is_not_overwritten_by_save(tmp_path):
    """T-2358 F3: a non-UTF-8 but readable style was read with replacement characters and then
    written back with them, which lost the original bytes."""
    d, cfg = _styles_dir(tmp_path)
    path = d / 'Cafe.md'
    raw = b'---\nname: Cafe\ndescription: x\n---\n\ncaf\xe9 body\n'
    path.write_bytes(raw)

    ok, msg = outputstyles.save('Cafe', 'new', 'new body', cfgdir=cfg)

    assert ok is False
    assert path.read_bytes() == raw


# ── G93 sessions ─────────────────────────────────────────────

def test_g93_save_add_dirs_refuses_to_overwrite_an_unreadable_file(tmp_path):
    """T-9134 F4: save_add_dirs replaced add-dirs.txt even when its current bytes were UTF-16."""
    proj = tmp_path / 'proj'
    proj.mkdir()
    path = proj / 'add-dirs.txt'
    raw = '/some/dir\n'.encode('utf-16')
    path.write_bytes(raw)

    assert sessions.save_add_dirs(str(proj), ['/other']) is False
    assert path.read_bytes() == raw


def _tool_line(inp):
    return json.dumps({'message': {'content': [
        {'type': 'tool_use', 'name': 'Edit', 'input': inp}]}})


def test_g93_list_input_on_a_tool_call_does_not_raise(tmp_path):
    """T-2356 F3: a tool_use whose input is a list (not an object) crashed session_changed_files."""
    jsonl = tmp_path / 's.jsonl'
    jsonl.write_text('\n'.join([
        _tool_line(['file_path', 'x']),
        _tool_line({'file_path': '/a.py'}),
    ]) + '\n', encoding='utf-8')

    assert sessions.session_changed_files(str(jsonl)) == [('/a.py', 1)]


def test_g93_changed_files_are_bounded_at_2000_paths(tmp_path):
    """T-2356 F2: a transcript touching more files than the cap returned them all."""
    jsonl = tmp_path / 's.jsonl'
    jsonl.write_text('\n'.join(_tool_line({'file_path': f'/f{i}.py'}) for i in range(2500)) + '\n',
                     encoding='utf-8')

    assert len(sessions.session_changed_files(str(jsonl))) == 2000


# ── G95 skills ───────────────────────────────────────────────

SKILL_TEXT = '---\nname: deck\ndescription: d\n---\n\nbody\n'


@pytest.fixture
def clone(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    personal = tmp_path / 'roots' / 'acct' / 'skills'
    bundle = tmp_path / 'bundle'
    (bundle / 'skills' / 'deck').mkdir(parents=True)
    (bundle / 'skills' / 'deck' / 'SKILL.md').write_text(SKILL_TEXT, encoding='utf-8')
    (bundle / 'agents').mkdir()
    (bundle / 'agents' / 'w.md').write_text('---\nname: w\n---\n', encoding='utf-8')
    monkeypatch.setattr(_c, 'config_dir', str(home))
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(personal))])
    monkeypatch.setattr(harnesses, 'project_skill_roots',
                        lambda p: [os.path.join(p, '.claude', 'skills')])

    def fake_run(args, **kw):
        shutil.copytree(str(bundle), args[-1], dirs_exist_ok=True)
        return SimpleNamespace(returncode=0, stderr='', stdout='')

    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate', lambda root, plan, source='': True)
    return SimpleNamespace(home=home, personal=personal)


def test_g95_agent_write_failure_reports_the_skills_already_installed(clone):
    """T-9134 F2: the skill is live before the agent write; a failed agent write reported only
    the agent error, hiding that one skill was already installed."""
    (clone.home / 'agents').write_text('not a directory', encoding='utf-8')

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert ok is False
    assert 'Installed 1 skill(s)' in msg
    assert 'could not install agents' in msg


def test_g95_failed_copytree_is_not_marked_migrated_and_is_retried(tmp_path, monkeypatch):
    """T-9134 F3: a failed copy left a half-copied skill and still set skills_migrated, so the
    skill was never completed."""
    src = tmp_path / 'legacy'
    (src / 'deck').mkdir(parents=True)
    (src / 'deck' / 'SKILL.md').write_text(SKILL_TEXT, encoding='utf-8')
    acct = tmp_path / 'acct'
    acct.mkdir()
    saved = []
    monkeypatch.setattr(_c, 'skills_library_dir', str(src))
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('one', str(acct))])
    monkeypatch.setattr(_c, 'save_settings', lambda s: saved.append(dict(s)))

    real_copytree = shutil.copytree

    def half_copy(s, d, *a, **k):
        os.makedirs(d)
        raise OSError('disk full')

    monkeypatch.setattr(skills.shutil, 'copytree', half_copy)
    settings = {}
    assert skills.migrate_library(settings) == []
    assert not settings.get('skills_migrated')
    assert not os.path.exists(os.path.join(skills.personal_dir(str(acct)), 'deck'))

    monkeypatch.setattr(skills.shutil, 'copytree', real_copytree)
    assert skills.migrate_library(settings) == [(str(acct), 'deck')]
    assert settings.get('skills_migrated') is True


# ── G96 skillscan ────────────────────────────────────────────

def test_g96_over_cap_file_yields_a_partly_inspected_finding(tmp_path):
    """T-9134 F10: a body over _MAX_BYTES was scanned only up to the cap, with no finding that
    the rest was never inspected."""
    big = tmp_path / 'big.md'
    big.write_bytes(b'a' * (skillscan._MAX_BYTES + 100))

    findings, stats = skillscan.scan_bundle(str(tmp_path), [('big.md', 'dest', 'skill')])

    assert any(f[1] == 'big.md' and f[2] == 'too large, partly inspected' for f in findings)


# ── G97 system_prompt ────────────────────────────────────────

def test_g97_merged_prompt_is_written_through_write_atomic(tmp_path, monkeypatch):
    """T-9134 F6: merged_system_prompt wrote with a plain open(), so a crash mid-write left a
    truncated prompt for Claude to read."""
    sp = tmp_path / 'system-prompt.txt'
    sp.write_text('base prompt', encoding='utf-8')
    out = tmp_path / 'merged.txt'
    calls = []

    def fake_write_atomic(path, text, mode=None):
        calls.append((path, text))
        return True

    monkeypatch.setattr(_c, 'write_atomic', fake_write_atomic)

    system_prompt.merged_system_prompt(str(sp), 'POINTER', str(out))

    assert calls == [(str(out), 'base prompt\n\nPOINTER')]


def test_g97_failed_merged_prompt_write_raises(tmp_path, monkeypatch):
    """A failed atomic write must not pass silently: the caller would launch on a stale file."""
    monkeypatch.setattr(_c, 'write_atomic', lambda path, text, mode=None: False)

    with pytest.raises(OSError):
        system_prompt.merged_system_prompt(None, 'POINTER', str(tmp_path / 'merged.txt'))
