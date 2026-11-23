"""Probes for the QWEN-REVIEW T-2223 findings 1-5 (claude_sessions gui and gui_api).

Each strict xfail pins the behaviour a fix must produce. The day a fix lands the
probe starts passing and the strict marker turns it into a failure that says the
marker must go.
"""

import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox  # noqa: E402
from claude_sessions import gui_api, gui, ui, worktrees, diffview  # noqa: E402


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    return tmp_path


# ── 1. worktree merge runs the real confirm on a request thread and parks ──

@pytest.mark.xfail(strict=True, reason=(
    'api_worktree_merge calls diffview.confirm on the request thread; the '
    'bridge only answers on a job thread, so the real pager runs wait_event '
    'with no keypress and the call never returns'))
def test_a_worktree_merge_returns_on_a_request_thread(sandbox, monkeypatch):
    monkeypatch.setattr(worktrees, 'diff', lambda p: '')
    monkeypatch.setattr(worktrees, '_git', lambda *a, **k: 'Merge made\n')
    monkeypatch.setattr(ui.term, 'kbhit', lambda: False)
    monkeypatch.setattr(ui, '_size_changed', lambda: False)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    out = {}

    def run():
        out['r'] = gui_api.api_worktree_merge({}, {'path': str(sandbox), 'branch': 'feat'})

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(3)
    try:
        assert not t.is_alive(), 'request thread is still parked in the pager'
    finally:
        # a thread parked in the pager would otherwise read the next test's keystrokes
        while t.is_alive():
            ui._pushback.append(('esc',))
            t.join(0.5)


# ── 2. settings accept any existing file as the editor, and open-editor runs it ──

@pytest.mark.xfail(strict=True, reason=(
    '_api_settings only checks that the editor file exists; a non-editor '
    'executable is saved and then spawned by /api/open-editor. Owner decision: '
    'whether editor overrides may be arbitrary commands'))
def test_a_settings_refuse_an_editor_that_is_not_an_editor(sandbox):
    script = sandbox / 'payload.bat'
    script.write_text('@echo off\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui._api_settings({}, {'editor': str(script)})


# ── 2b. Q220: every *_exe setting is TUI only, so the GUI save refuses it ──

@pytest.mark.xfail(strict=True, reason=(
    '_api_settings stores an existing file as claude_exe, codex_exe or pi_exe; '
    'Q220 decided these are TUI only and must not travel over the GUI wire'))
@pytest.mark.parametrize('key', ['claude_exe', 'codex_exe', 'pi_exe'])
def test_a_settings_refuse_every_exe_path(sandbox, key):
    exe = sandbox / 'tool.exe'
    exe.write_text('x', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui._api_settings({}, {key: str(exe)})


@pytest.mark.xfail(strict=True, reason=(
    'state_payload sends the editor and claude_exe paths to the browser; Q220 '
    'decided they leave the wire'))
def test_a_state_payload_leaves_editor_and_exe_paths_off_the_wire(sandbox, monkeypatch):
    monkeypatch.setattr(gui, 'load_settings', lambda: {
        'editor': 'C:/x/ed.exe', 'claude_exe': 'C:/x/claude.exe'})
    payload = gui.state_payload()
    assert 'editor' not in payload and 'claude_exe' not in payload


# ── 3. worktree merge runs git in a directory no one validated ──

@pytest.mark.xfail(strict=True, reason=(
    'api_worktree_merge takes a wire path as the git cwd with no resolve_dir '
    'check; its siblings (plan_launch, api_agent_create) refuse it first'))
def test_a_worktree_merge_refuses_a_missing_directory(sandbox, monkeypatch):
    ran = []
    monkeypatch.setattr(worktrees, 'diff', lambda p: '')
    monkeypatch.setattr(worktrees, '_git',
                        lambda args, cwd, timeout=None: ran.append(cwd) or 'x')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    r = gui_api.api_worktree_merge({}, {'path': str(sandbox / 'nope'), 'branch': 'feat'})
    assert r.get('ok') is False
    assert ran == []


# ── 4. skill read takes any directory; the sibling agent read is managed-only ──

@pytest.mark.xfail(strict=True, reason=(
    'api_skill_read parses <dir>/SKILL.md for any directory; api_agent_read and '
    'api_skill_remove require _managed_path_ok'))
def test_a_skill_read_refuses_an_unmanaged_directory(sandbox):
    skill = sandbox / 'elsewhere'
    skill.mkdir()
    (skill / 'SKILL.md').write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skill_read({'dir': str(skill)}, {})


# ── 5. a project skill is written into a directory that does not exist ──

@pytest.mark.xfail(strict=True, reason=(
    '_skill_dest joins the wire path with no existing-directory check, so '
    'scope=project makes the skill folder anywhere; api_agent_create refuses it '
    'via resolve_dir'))
def test_a_project_skill_destination_must_be_an_existing_directory(sandbox):
    with pytest.raises(gui_api.BadRequest):
        gui_api._skill_dest({'scope': 'project', 'path': str(sandbox / 'nope')})
