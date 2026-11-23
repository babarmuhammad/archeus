"""Strict xfail probes for round 52 owner decisions 221, 265, 268 and 323.

221: wire paths reaching writes and subprocess cwds must be a known project or repo.
265: a model-generated agent is written only after the user approves it (GUI job).
268 / 323: an AI or create flow must not silently replace an existing SKILL.md.

Each probe states the behaviour the fix must produce. Under --runxfail it fails
for the reason in its reason string. Probes that cover skill read, skill
destination and worktree merge live in tests/test_r52_t2223_a.py.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox  # noqa: E402
from claude_sessions import gui_api, memory, ui  # noqa: E402
from claude_sessions import claude_md  # noqa: E402


@pytest.fixture
def sandbox(monkeypatch, tmp_path):
    return Sandbox(monkeypatch, tmp_path)


def _unknown_dir(sandbox, name='elsewhere'):
    d = sandbox.root / name
    d.mkdir()
    return d


# ── 221: writes into a directory that is not a known project ──

@pytest.mark.xfail(strict=True, reason=(
    'api_ctxaudit_protect writes CLAUDE.md under the wire path with no '
    'known-project check; it accepts any existing directory'))
def test_fyq224_ctxaudit_protect_refuses_a_directory_that_is_not_a_project(sandbox):
    d = _unknown_dir(sandbox)
    (d / 'CLAUDE.md').write_text('## Rules\n\nkeep this rule\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_ctxaudit_protect({}, {'path': str(d), 'text': 'keep this rule'})


@pytest.mark.xfail(strict=True, reason=(
    'api_deny_apply merges into <path>/.claude/settings.json with no known-project '
    'check; it writes into any existing directory'))
def test_fyq224_deny_apply_refuses_a_directory_that_is_not_a_project(sandbox):
    d = _unknown_dir(sandbox)
    (d / '.claude').mkdir()
    settings = d / '.claude' / 'settings.json'
    settings.write_text('{"permissions": {"deny": []}}', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_deny_apply({}, {'path': str(d)})


@pytest.mark.xfail(strict=True, reason=(
    'api_agents_session syncs agents into <path>/.claude/agents with no '
    'known-project check, so an unknown directory gets agent files'))
def test_fyq224_agents_session_refuses_a_directory_that_is_not_a_project(sandbox):
    d = _unknown_dir(sandbox)
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_agents_session({}, {'path': str(d), 'enc': 'X--elsewhere',
                                        'cfgdir': str(sandbox.cfg), 'refs': ['reviewer']})
    assert not (d / '.claude').exists()


@pytest.mark.xfail(strict=True, reason=(
    'api_output_style_save writes <path>/.claude/output-styles for any existing '
    'or missing project path; it is not checked against the known projects'))
def test_fyq224_output_style_save_refuses_a_project_that_is_not_known(sandbox):
    missing = sandbox.root / 'nope'
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_output_style_save({}, {'name': 'probe-style', 'description': 'x',
                                           'body': 'x', 'scope': 'project',
                                           'path': str(missing)})
    assert not (missing / '.claude').exists()


@pytest.mark.xfail(strict=True, reason=(
    'api_worktree_diff runs git diff in the wire path with no known-repo check'))
def test_fyq224_worktree_diff_refuses_a_directory_that_is_not_a_repo(sandbox):
    missing = sandbox.root / 'nope'
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_worktree_diff({'wt': str(missing)}, {})


@pytest.mark.xfail(strict=True, reason=(
    'api_skill_install copies any folder holding a SKILL.md into every '
    'account skills root; the source is not checked against a skills root'))
def test_fyq224_skill_install_refuses_a_source_outside_a_skills_root(sandbox):
    src = sandbox.root / 'elsewhere-skill'
    src.mkdir()
    (src / 'SKILL.md').write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    with pytest.raises(gui_api.BadRequest):
        gui_api.api_skill_install({}, {'dir': str(src)})
    assert not any(sandbox.cfg.rglob('elsewhere-skill'))


@pytest.mark.xfail(strict=True, reason=(
    '_folder takes any cfgdir from a caller and joins it into the projects root; '
    'it does not check that the home is one archeus knows'))
def test_fyq224_folder_refuses_a_cfgdir_that_is_not_a_known_home(sandbox):
    other = sandbox.root / 'elsewhere'
    other.mkdir()
    with pytest.raises(gui_api.BadRequest):
        gui_api._folder(str(other), 'X--work-proj')


# ── 265: the GUI agent job writes generated markdown with no approval ──

@pytest.mark.xfail(strict=True, reason=(
    'the GUI agent_ai job calls agents.generate_agent_ai, which writes into '
    'the agents dir without asking the user; the TUI path asks first'))
def test_fyq224_gui_agent_job_writes_only_after_approval(sandbox, monkeypatch):
    from claude_sessions import agents
    asked = []
    started = []
    monkeypatch.setattr(gui_api, 'start_job',
                        lambda label, fn, inputs=None: started.append(fn) or 'jid')
    monkeypatch.setattr(memory, '_claude_stdin',
                        lambda *a, **k: '---\nname: reviewer\ndescription: x\n---\nbody\n')
    monkeypatch.setattr(claude_md, '_pager_confirm',
                        lambda title, content: asked.append(title) or False)
    gui_api.api_job_start(None, {'kind': 'agent_ai', 'name': 'reviewer',
                                 'description': 'x', 'scope': 'user'})
    started[0]()
    assert asked, 'no approval was asked before the agent was written'
    assert not os.path.exists(os.path.join(agents.user_agents_dir(), 'reviewer.md'))


# ── 268 / 323: an existing SKILL.md is not replaced without a confirm ──

def _project_with_skill(sandbox):
    proj = sandbox.root / 'proj'
    skill = proj / '.claude' / 'skills' / 'changelog'
    skill.mkdir(parents=True)
    (skill / 'SKILL.md').write_text('OLD\n', encoding='utf-8')
    return proj, skill / 'SKILL.md'


@pytest.mark.xfail(strict=True, reason=(
    'the GUI skill_ai job writes over an existing SKILL.md after the content '
    'approval and never asks about the existing file; the TUI asks to overwrite'))
def test_fyq224_skill_ai_job_asks_before_replacing_an_existing_skill(sandbox, monkeypatch):
    proj, md = _project_with_skill(sandbox)
    started = []
    monkeypatch.setattr(gui_api, 'start_job',
                        lambda label, fn, inputs=None: started.append(fn) or 'jid')
    monkeypatch.setattr(memory, '_claude_stdin',
                        lambda *a, **k: '---\nname: changelog\ndescription: x\n---\nNEW\n')
    monkeypatch.setattr(claude_md, '_pager_confirm', lambda title, content: True)
    monkeypatch.setattr(ui, 'confirm', lambda *a, **k: False)
    gui_api.api_job_start(None, {'kind': 'skill_ai', 'name': 'changelog',
                                 'description': 'x', 'scope': 'project',
                                 'path': str(proj)})
    started[0]()
    assert md.read_text(encoding='utf-8') == 'OLD\n'


@pytest.mark.xfail(strict=True, reason=(
    'api_skill_create overwrites an existing SKILL.md with no check and no '
    'confirmation; the TUI manual flow asks before it replaces a skill'))
def test_fyq224_skill_create_does_not_replace_an_existing_skill(sandbox):
    proj, md = _project_with_skill(sandbox)
    gui_api.api_skill_create({}, {'name': 'changelog', 'scope': 'project',
                                  'path': str(proj), 'description': 'x',
                                  'body': 'NEW\n'})
    assert md.read_text(encoding='utf-8') == 'OLD\n'
