"""fyq660 OWNER pins (QWEN-REVIEW-T-2443 F4, F5): the corrupt-manifest sidecar copy.

workspace.update_manifest keeps the unreadable bytes with shutil.copyfile. Two defects
on base, both on the same line as the parked item in owner-questions-r55.md (item 5,
workspace.py:496-500, sidecar naming). Strict xfail: each pins the behaviour the
recommendation asks for; flip the marker when the owner decides.

- F4: copyfile drops mtime, so the corruption time is lost. Recommendation: shutil.copy2.
- F5: copyfile follows a symlink at the manifest path, so a planted link copies any
  readable file into the project tree. Recommendation: refuse a symlinked source.
"""
import json
import os
import time

import pytest


@pytest.fixture
def isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    return tmp_path


def _corrupt_project(tmp_path):
    from claude_sessions import workspace
    project = tmp_path / 'proj'
    man_dir = project / workspace.MANIFEST_DIR
    man_dir.mkdir(parents=True)
    return project, man_dir / workspace.MANIFEST_NAME


@pytest.mark.xfail(strict=True, reason='owner: copy2 instead of copyfile (fyq660 F4)')
def test_corrupt_sidecar_keeps_source_mtime(isolated_home, monkeypatch):
    from claude_sessions import workspace
    project, man = _corrupt_project(isolated_home)
    man.write_text('{not json', encoding='utf-8')
    old = 1_000_000_000
    os.utime(man, (old, old))
    monkeypatch.setattr(workspace, '_gather_live', lambda *a, **k: {
        'repo': {}, 'file_hashes': {}, 'claude_md_files': [], 'sessions': [],
        'mcp_live': [], 'mcp_ready': False})

    workspace.update_manifest(str(project), None, 'test')

    sidecars = list((project / workspace.MANIFEST_DIR).glob(workspace.MANIFEST_NAME + '.corrupt-*'))
    assert sidecars, 'the unreadable bytes must be kept'
    assert abs(sidecars[0].stat().st_mtime - old) < 2


@pytest.mark.xfail(strict=True, reason='owner: refuse a symlinked manifest source (fyq660 F5)')
def test_symlinked_manifest_is_not_copied_into_project(isolated_home, monkeypatch):
    from claude_sessions import workspace
    project, man = _corrupt_project(isolated_home)
    outside = isolated_home / 'outside-secret.txt'
    outside.write_text('SECRET-VALUE-fyq660', encoding='utf-8')
    try:
        os.symlink(outside, man)
    except (OSError, NotImplementedError):
        pytest.skip('symlinks need privilege on this platform')
    monkeypatch.setattr(workspace, '_gather_live', lambda *a, **k: {
        'repo': {}, 'file_hashes': {}, 'claude_md_files': [], 'sessions': [],
        'mcp_live': [], 'mcp_ready': False})

    workspace.update_manifest(str(project), None, 'test')

    for p in (project / workspace.MANIFEST_DIR).glob('*'):
        if p.is_file() and not p.is_symlink():
            assert 'SECRET-VALUE-fyq660' not in p.read_text(encoding='utf-8', errors='replace')
