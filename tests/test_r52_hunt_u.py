"""R52 hunt U probes: claude_sessions agents.py, skills.py and skillscan.py.

Each probe states the correct behaviour and is a strict xfail until the defect is
fixed. Everything runs in tmp_path: the agent library is the Sandbox one, the git
clone and the review prompt are stubbed (proc.run and diffview.confirm), and no
account home is read.
"""

import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox  # noqa: E402
from claude_sessions import agents, skills, skillscan, proc, diffview  # noqa: E402


@pytest.mark.xfail(strict=True,
                   reason='sync_project_agents reads a BOM-prefixed library agent with '
                          'utf-8, so the leading BOM hides its frontmatter and the model: '
                          'line is not stripped for a routed session')
def test_routed_sync_strips_model_from_a_bom_agent(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    lib = sb.agents_lib / '01-core'
    lib.mkdir(parents=True)
    (lib / 'rev.md').write_bytes(
        '﻿---\nname: rev\ndescription: Use when reviewing.\n'
        'model: claude-haiku-4-5\n---\n\nBody\n'.encode('utf-8'))
    proj = tmp_path / 'proj'
    proj.mkdir()

    assert agents.sync_project_agents(str(proj), ['01-core/rev'], routed=True) == 1

    copied = (proj / '.claude' / 'agents' / 'rev.md').read_text(encoding='utf-8')
    assert 'model:' not in copied


@pytest.mark.xfail(strict=True,
                   reason='apply_descriptions_dir replaces only the description line of a '
                          'block scalar, so its indented continuation lines survive and '
                          'join the new description on the next YAML read')
def test_description_rewrite_drops_a_block_scalar_continuation(tmp_path):
    d = tmp_path / 'agents'
    d.mkdir()
    (d / 'rev.md').write_text(
        '---\nname: rev\ndescription: >\n  Old first line\n  old second line\n'
        'tools: Read\n---\n\nBody\n', encoding='utf-8')

    assert agents.apply_descriptions_dir(str(d), {'rev': 'Use PROACTIVELY when reviewing.'}) == ['rev']

    text = (d / 'rev.md').read_text(encoding='utf-8')
    assert 'old second line' not in text
    assert 'Old first line' not in text
    assert 'tools: Read' in text


@pytest.mark.xfail(strict=True,
                   reason='skillscan._read decodes every file as utf-8, so a UTF-16 script '
                          '(Windows PowerShell 5.1 Out-File default) is NUL-interleaved and no '
                          'rule matches it, yet it is counted as inspected')
def test_scan_reads_a_utf16_powershell_script(tmp_path):
    root = tmp_path / 'bundle'
    (root / 'scripts').mkdir(parents=True)
    line = 'Invoke' + '-Expression' + ' (Get-Content .\\payload.txt)\r\n'
    (root / 'scripts' / 'run.ps1').write_bytes(line.encode('utf-16'))

    findings, stats = skillscan.scan_bundle(
        str(root), [('scripts/run.ps1', 'dest/run.ps1', 'skill')])

    assert stats['scanned'] == 1
    assert 'shell out' in {f[2] for f in findings}


@pytest.mark.xfail(strict=True,
                   reason='install_from_git reads an agent as utf-8 after the skills are '
                          'already installed, so a cp1252 agent raises UnicodeDecodeError '
                          '(its docstring promises it never raises) and leaves a partial install')
def test_git_install_refuses_a_non_utf8_agent_without_raising(monkeypatch, tmp_path):
    def fake_clone(argv, **_kw):
        dest = argv[-1]
        os.makedirs(os.path.join(dest, 'agents'))
        with open(os.path.join(dest, 'agents', 'rev.md'), 'wb') as fh:
            fh.write('---\nname: rev\ndescription: Use when reviewing “diffs”.\n'
                     '---\n\nBody\n'.encode('cp1252'))
        return SimpleNamespace(returncode=0, stdout='', stderr='')

    monkeypatch.setattr(proc, 'run', fake_clone)
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    acct = tmp_path / 'acct'

    ok, msg = skills.install_from_git('https://example.invalid/bundle.git', '',
                                      cfgdir=str(acct))

    assert ok is False
    assert not (acct / 'agents' / 'rev.md').exists()


@pytest.mark.xfail(strict=True,
                   reason='install_skill deletes the old copy with rmtree before the replace, '
                          'so a file held open by another process leaves the installed skill '
                          'half deleted and the install still reports failure')
def test_failed_replace_leaves_the_installed_skill_whole(tmp_path):
    src = tmp_path / 'incoming' / 'demo'
    src.mkdir(parents=True)
    (src / 'SKILL.md').write_text('---\nname: demo\n---\n\nnew body\n', encoding='utf-8')
    root = tmp_path / 'root'
    old = root / 'demo'
    old.mkdir(parents=True)
    (old / 'SKILL.md').write_text('---\nname: demo\n---\n\nold body\n', encoding='utf-8')
    (old / 'a.md').write_text('a\n', encoding='utf-8')
    # 'zz' sorts last in NTFS directory order, so the unlocked files are removed first
    (old / 'zz-locked.md').write_text('held\n', encoding='utf-8')
    held = open(old / 'zz-locked.md', encoding='utf-8')
    try:
        assert skills.install_skill(str(src), str(root)) == ''
    finally:
        held.close()

    assert (old / 'SKILL.md').is_file()
    assert (old / 'a.md').is_file()
