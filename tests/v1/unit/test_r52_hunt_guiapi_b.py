"""fyq186: probes for GUI API write endpoints not covered by fyq182.

Every write goes into tmp_path: config root, project folder, harness home and
agents dir are all monkeypatched, so a probe that fails by writing never reaches
the real account. Probes are strict xfails; they flip to plain tests in the fix
commits.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import agents, harnesses, jsonstore  # noqa: E402
from claude_sessions import config as _c  # noqa: E402
from claude_sessions import gui_api  # noqa: E402

ENC = 'proj-a'


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    root = tmp_path / 'cfg'
    root.mkdir()
    folder = tmp_path / 'folder'
    folder.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(root))
    monkeypatch.setattr(_c, 'settings_file', str(root / 'archeus.json'))
    monkeypatch.setattr(_c, 'global_claude_md_for', lambda cfgdir=None: str(root / 'CLAUDE.md'))
    monkeypatch.setattr(agents, 'user_agents_dir', lambda cfgdir=None: str(root / 'agents'))
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(gui_api, '_folder', lambda cfgdir, enc: str(folder))
    return root, folder


@pytest.mark.xfail(strict=True, reason=(
    'api_claude_md_save reads body.get("text", "") so a request without text '
    'clears the hand-written prose of the project CLAUDE.md'))
def test_claude_md_save_without_text_keeps_the_prose(sandbox, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    md = proj / 'CLAUDE.md'
    md.write_text('# Proj\n\nHand written prose.\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_claude_md_save, {}, {'path': str(proj), 'enc': ENC})
    assert 'Hand written prose.' in md.read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, reason=(
    'api_global_claude_md_save reads body.get("text", "") so a request without '
    'text empties the account-global CLAUDE.md'))
def test_global_claude_md_save_without_text_keeps_the_file(sandbox):
    root, _folder = sandbox
    md = root / 'CLAUDE.md'
    md.write_text('Hand prose.\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_global_claude_md_save, {}, {})
    assert md.read_text(encoding='utf-8') == 'Hand prose.\n'


@pytest.mark.xfail(strict=True, reason=(
    'api_system_prompt_set reads body.get("text", "") and opens the file with '
    'mode w, so a request without text truncates system-prompt.txt'))
def test_system_prompt_save_without_text_keeps_the_file(sandbox):
    _root, folder = sandbox
    sp = folder / 'system-prompt.txt'
    sp.write_text('Be terse.\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_system_prompt_set, {}, {'enc': ENC})
    assert sp.read_text(encoding='utf-8') == 'Be terse.\n'


@pytest.mark.xfail(strict=True, reason=(
    'api_agent_delete accepts any .md under a harness home, so the account '
    'CLAUDE.md sitting in the home is deleted through the agent endpoint'))
def test_agent_delete_refuses_the_account_claude_md(sandbox, monkeypatch):
    home, _folder = sandbox
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', str(home))])
    monkeypatch.setattr(harnesses, 'managed_dir_names', lambda: {'.claude'})
    md = home / 'CLAUDE.md'
    md.write_text('Global prose.\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_delete, {}, {'file': str(md)})
    assert md.exists()


@pytest.mark.xfail(strict=True, reason=(
    'api_add_dirs_set has no all-strings check (api_extra_paths_set has one), '
    'so a number in dirs reaches .strip() and answers 500 instead of 400'))
def test_add_dirs_set_non_string_entry_is_bad_request(sandbox):
    _root, folder = sandbox
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_add_dirs_set, {}, {'enc': ENC, 'dirs': [5]})
    assert not (folder / 'add-dirs.txt').exists()


@pytest.mark.xfail(strict=True, reason=(
    'api_agent_create calls .strip() on body["category"], which check_params '
    'does not type-check, so a number answers 500 instead of 400'))
def test_agent_create_non_string_category_is_bad_request(sandbox):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agent_create, {}, {'name': 'reviewer', 'category': 5})


@pytest.mark.xfail(strict=True, reason=(
    'api_project_hide passes bool(body.get("hidden", True)) straight through, '
    'so the string "false" hides the project'))
def test_project_hide_string_false_is_refused(sandbox, monkeypatch):
    seen = []
    monkeypatch.setattr(_c, 'set_project_hidden', lambda enc, hidden=True: seen.append(hidden))
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_project_hide, {}, {'enc': ENC, 'hidden': 'false'})
    assert seen == []


@pytest.mark.xfail(strict=True, reason=(
    'api_project_hide discards the result of set_project_hidden, so a refused '
    'settings save still answers ok'))
def test_project_hide_reports_a_refused_save(sandbox, monkeypatch):
    monkeypatch.setattr(_c, 'load_settings', lambda *a, **k: {})
    monkeypatch.setattr(_c, 'save_settings', lambda *a, **k: False)
    out = gui_api.call(gui_api.api_project_hide, {}, {'enc': ENC, 'hidden': True})
    assert out.get('ok') is False


@pytest.mark.xfail(strict=True, reason=(
    'api_agents_session saves the session agents before it reads body["path"], '
    'so a request that answers 400 has already rewritten session-agents.json'))
def test_agents_session_checks_the_path_before_saving(sandbox):
    _root, folder = sandbox
    rec = folder / 'session-agents.json'
    rec.write_text('{}', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_agents_session, {}, {'enc': ENC, 'refs': ['reviewer-agent']})
    assert rec.read_text(encoding='utf-8') == '{}'
