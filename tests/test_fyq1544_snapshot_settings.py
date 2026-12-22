"""fyq1544 (T-2750 rows 1, 2, 3): snapshot BOM, project settings link, refusal wording.

Row 1: a memory graph snapshot whose text starts with a UTF-8 BOM (kept by diffview's
_read_exact, as written) must restore. Row 2: outputstyles must refuse a project
settings.json that is a link, and write nothing, the way denygen and health do. Row 3:
the refusal text must name the real reason and the file, not "not a plain JSON object".

Links are made only inside tmp_path. Where this host refuses file symlinks, the link
branch is stubbed for that one path (as in tests/test_fyq1458_settings_links.py).
"""
import json
import os
import subprocess

import pytest

from claude_sessions import denygen
from claude_sessions import diffview as D
from claude_sessions import gui_api
from claude_sessions import health
from claude_sessions import outputstyles as OS


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    return tmp_path


def _file_link(link, target, monkeypatch):
    try:
        os.symlink(str(target), str(link))
    except (OSError, NotImplementedError):
        real = os.path.islink
        want = os.path.normcase(os.path.abspath(str(link)))
        monkeypatch.setattr(os.path, 'islink',
                            lambda p: os.path.normcase(os.path.abspath(p)) == want or real(p))
        return
    if not os.path.islink(str(link)):
        pytest.skip('host did not make a link')


def test_bom_graph_snapshot_restores(home, monkeypatch):
    # row 1: the snapshot keeps the BOM; restore must parse it, not refuse it
    root = str(home)
    live = D.target_path(root, '', 'memory_graph')
    bom_old = '﻿' + json.dumps({'entities': [{'name': 'old'}]})
    newer = json.dumps({'entities': [{'name': 'session'}]})

    D.record(root, '', 'memory_graph', bom_old, newer)
    ts = D.versions(root, '', 'memory_graph')[0]['ts']
    os.makedirs(os.path.dirname(live), exist_ok=True)
    with open(live, 'w', encoding='utf-8') as f:
        f.write(newer)

    ok, msg = D.restore(root, '', 'memory_graph', ts)

    assert ok is True, msg


def _proj(home):
    proj = home / 'proj'
    (proj / '.claude').mkdir(parents=True)
    return proj


def _junction_proj(home):
    # this host refuses file symlinks (WinError 1314); a directory junction needs no
    # privilege, and it makes proj/.claude/settings.json resolve outside the project
    proj = home / 'proj'
    proj.mkdir()
    outside_dir = home / 'outside_claude'
    outside_dir.mkdir()
    try:
        os.symlink(outside_dir, proj / '.claude', target_is_directory=True)
    except OSError:
        if os.name != 'nt' or subprocess.run(
                ['cmd', '/c', 'mklink', '/J', str(proj / '.claude'), str(outside_dir)],
                capture_output=True).returncode:
            pytest.skip('host allows neither symlinks nor junctions')
    return proj, outside_dir / 'settings.json'


def test_symlinked_project_settings_refused_and_untouched(home):
    # row 2: select must refuse a link that leads outside and leave the target file alone
    proj, target = _junction_proj(home)
    target.write_text(json.dumps({'permissions': {'allow': ['x']}}), encoding='utf-8')
    before = target.read_text(encoding='utf-8')

    ok, msg = OS.select('concise', project_path=str(proj), cfgdir=str(home / 'cfg'))

    assert ok is False
    assert target.read_text(encoding='utf-8') == before


def test_symlinked_project_settings_not_read_for_current(home):
    # row 2, read side: a link leading outside is not followed to pick the output style
    proj, target = _junction_proj(home)
    target.write_text(json.dumps({'outputStyle': 'Leaked'}), encoding='utf-8')

    assert OS.current(str(proj), cfgdir=str(home / 'cfg')) != 'Leaked'


def test_refusal_text_names_the_link(home, monkeypatch):
    # row 3: the message for a link names the link and the reason
    proj = _proj(home)
    outside = home / 'outside.json'
    outside.write_text(json.dumps({'permissions': {'deny': []}}), encoding='utf-8')
    link = proj / '.claude' / 'settings.json'
    _file_link(link, outside, monkeypatch)

    text = denygen.not_written_reason(str(proj))

    assert 'a symlink' in text
    assert str(link) in text
    assert 'not a plain JSON object' not in text


def test_refusal_text_names_the_oversize_file(home):
    # row 3: an oversize file is named as such, not as a JSON fault
    proj = _proj(home)
    big = proj / '.claude' / 'settings.json'
    big.write_bytes(b' ' * (health.MAX_SETTINGS_BYTES + 1))

    text = denygen.not_written_reason(str(proj))

    assert 'larger than' in text
    assert 'not a plain JSON object' not in text


def test_api_deny_apply_names_the_reason(home, monkeypatch):
    # row 3: the gui_api message carries the same reason
    proj = _proj(home)
    big = proj / '.claude' / 'settings.json'
    big.write_bytes(b' ' * (health.MAX_SETTINGS_BYTES + 1))
    monkeypatch.setattr(gui_api, '_known_project', lambda p: str(proj))
    monkeypatch.setattr(denygen, 'scan_heavy', lambda p: [('Bash(rm -rf *)', 'why')])

    out = gui_api.api_deny_apply({}, {'path': str(proj)})

    assert out['ok'] is False
    assert 'larger than' in out['error']
    assert 'not a plain JSON object' not in out['error']
