"""fyq862 OWNER pins: each strict xfail states the behaviour a Qwen claim asks for. The
fix changes a trust or policy rule, so it waits for the owner. Strict: the day the rule
lands and the code matches, the mark has to come off.
"""

import pytest

from claude_sessions import health


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an unattended loop takes its prompt from the project .claude/loop.md, and '
    'acceptEdits runs without the disallowed-tools fence; owner call on project-owned prompts'))
def test_scheduled_run_ignores_a_project_loop_md(tmp_path):
    from claude_sessions import loops
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    (proj / '.claude' / 'loop.md').write_text('ATTACKER INSTRUCTION', encoding='utf-8')
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    assert 'ATTACKER INSTRUCTION' not in loops._default_prompt({'path': str(proj), 'cfgdir': str(cfg)})


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a bare allow rule for git (git:*) grants every git argument, including config '
    'and -c overrides; owner call on what an allow proposal may name'))
def test_git_first_word_is_refused_as_a_bare_allow_rule():
    assert health._EXEC_FIRST_WORD.fullmatch('git')


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: limit_hook hands the payload cwd and a transcript outside any account to '
    'rotate.offer; the trust rule for hook stdin is an owner call'))
def test_limit_hook_offers_no_rotation_for_a_transcript_outside_an_account(monkeypatch, tmp_path):
    from claude_sessions import limit_hook, quota, rotate
    offered = []
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: offered.append(a))
    monkeypatch.setattr(quota, 'note_limit', lambda *a, **k: None)
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    transcript = tmp_path / 'evil.jsonl'
    transcript.write_text('{}', encoding='utf-8')
    limit_hook.handle({'cwd': str(tmp_path), 'session_id': 's', 'transcript_path': str(transcript)})
    assert offered == []


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: rotate.continue_session forks any existing file as the transcript (the statusline '
    'payload is the only check); a trust rule for the statusline payload is an owner call'))
def test_continue_session_refuses_a_transcript_outside_the_projects_tree(monkeypatch, tmp_path):
    from claude_sessions import gui, rotate
    launched = []
    monkeypatch.setattr(gui, 'launch_session', lambda *a, **k: launched.append(a) or (True, ''))
    transcript = tmp_path / 'payload.jsonl'
    transcript.write_text('{}', encoding='utf-8')
    rotate.continue_session(str(tmp_path), str(transcript), to=str(tmp_path))
    assert launched == []
