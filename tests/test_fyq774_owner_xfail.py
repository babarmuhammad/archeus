"""fyq774 OWNER pins: each xfail states the behaviour a finding asks for. Strict, so the
day the owner decision lands and the code matches, these turn into failures to remove the mark.

  - prune / lessons / toggles: pinned tests (test_gaps11_gui_api_a.py, _c.py) pass raw '/p'
    paths through these handlers; a known-project check breaks those pins.
  - ui_confirm: a job thread is approved without a human (gui_api.py ui_confirm comment
    ruling "GUI flows pre-confirm destructive actions"); the per-job opt-in is an owner call.
  - choice file perm: config.py perm passthrough is in the owned-file list.
  - diff_versions: docstring ruling "a cap would hide every change past it".
"""

import pytest

from claude_sessions import checkpoints, claude_md, gui_api, lessons, main, memhub, ui


@pytest.mark.xfail(strict=True, reason='OWNER: prune_claude_md takes raw path; pins test_gaps11_gui_api_a.py:141')
def test_prune_refuses_a_path_that_is_not_a_known_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(claude_md, 'prune_claude_md', lambda *a: calls.append(a))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_ctxaudit_prune, {}, {'enc': 'e', 'path': str(tmp_path / 'x')})
    assert calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: lessons_post takes raw path; pins test_gaps11_gui_api_a.py:46')
def test_lessons_post_refuses_a_path_that_is_not_a_known_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(lessons, '_evict', lambda *a: calls.append(a))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_lessons_post, {}, {'enc': 'e', 'path': str(tmp_path / 'x'),
                                                    'action': 'evict', 'id': 'l1'})
    assert calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: memory toggles take raw path; pin test_gaps11_gui_api_c.py:104')
def test_memory_toggles_refuses_a_path_that_is_not_a_known_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(memhub, 'set_memory_rules', lambda *a: calls.append(a))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_memory_toggles, {},
                     {'rules': True, 'path': str(tmp_path / 'x'), 'enc': 'e'})
    assert calls == []


@pytest.mark.xfail(strict=True, reason='OWNER: ui_confirm approves on job threads (gui_api.py ruling)')
def test_ui_confirm_on_a_job_thread_is_refused_without_a_human(monkeypatch):
    gui_api._JOBCTX.job = {}
    try:
        assert ui.confirm('delete everything', danger=True) is False
    finally:
        gui_api._JOBCTX.job = None


@pytest.mark.xfail(strict=True, reason='OWNER: config.py perm passthrough is owned; allowlist decision needed')
def test_choice_file_refuses_a_permission_mode_outside_the_picker(monkeypatch, tmp_path):
    choice = tmp_path / 'choice.txt'
    choice.write_text('|'.join(['v8', str(tmp_path), 'enc', 'new', '', '', 'bypassPermissions',
                                '', '', '', '']) + '\n', encoding='utf-8')
    launched = []
    monkeypatch.setattr(main, 'choice_file', str(choice))
    monkeypatch.setattr(main, '_direct_launch', lambda *a, **k: launched.append(a))
    monkeypatch.setattr('claude_sessions.gui_api.known_repo_dir', lambda p: True)
    monkeypatch.setattr(main, 'pause', lambda *a, **k: None)
    main.launch_from_choice()
    assert launched == []


@pytest.mark.xfail(strict=True, reason='OWNER: diff_versions has no size bound (docstring ruling)')
def test_diff_versions_skips_an_oversized_pair(monkeypatch):
    ta = ''.join('l%d\n' % i for i in range(250000))
    tb = ta + 'changed\n'
    monkeypatch.setattr(checkpoints, 'read_version',
                        lambda sid, path, v, cfgdir=None, limit=None: ta if v == 'a' else tb)
    assert 'skipped' in checkpoints.diff_versions('s', 'f.py', 'a', 'b')
