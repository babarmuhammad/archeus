"""Probes for archeus/core/verification/ (evidence.py, reviewer.py) and the harness
seams: archeus/harnesses/claude_code/adapter.py, tools.py, registry.py and fake_agent.py
(T-2008, P20 probe card, round 2).

A correct edge is a plain assertion. A real defect is a strict xfail that names its
file:line. Nothing spawns a process, opens a socket or reads a credential: the
adapter's execution paths are monkeypatched into tmp_path, and the review prompt is
built from SimpleNamespace rows.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import entities, shapes
from archeus.core.domain.values import Ref
from archeus.core.verification import evidence, reviewer
from archeus.harnesses import base, fake_agent
from archeus.harnesses.claude_code import adapter as cc
from archeus.harnesses.claude_code import tools
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.registry import AdapterRegistry

SECRET = 'sk-' + 'k' * 30


def _paths(monkeypatch, tmp_path):
    monkeypatch.setattr(base, 'ExecPaths', lambda eid: SimpleNamespace(
        res=str(tmp_path / 'res'), config=str(tmp_path / 'cfg')))


def _spec(tmp_path, **kw):
    spec = dict(execution_id='exe_1', task_contract={'estimate': 3, 'action_classes': ('read',)},
                inventory=None, workdir=str(tmp_path), account=None, isolation=None,
                resume_ref=None, model=None, effort=None, hook_settings=(), broker=None,
                env={}, opt_ins=(), opt_pins=None, prompt='p')
    spec.update(kw)
    return SimpleNamespace(**spec)


# ── passing pins ──────────────────────────────────────────────────────────

@pytest.mark.parametrize('answer', [
    {'verdict': True, 'summary': 'ok'},
    {'verdict': 'accept', 'summary': 1.0},
    {'verdict': 'accept', 'summary': 'ok', 'risks': [True]},
    {'verdict': 'accept', 'summary': 'x' * 2001},
])
def test_a_review_answer_of_the_wrong_type_or_size_is_refused_by_its_schema(answer):
    with pytest.raises(shapes.Invalid):
        shapes.validate(answer, reviewer.SCHEMA)


def test_an_accepting_review_that_lists_a_missing_requirement_is_flagged():
    assert reviewer.check({'verdict': 'accept', 'requirements_missing': ['docs']}) != []
    assert reviewer.check({'verdict': 'accept', 'requirements_missing': []}) == []


def test_an_unfinished_check_is_an_error_never_a_pass():
    r = {'output': b'', 'exit_code': None, 'duration_ms': 1, 'output_bytes': 0,
         'truncated': False, 'error': 'timed out after 5s'}
    check = evidence.check_of('test', 'pytest', ['pytest'], r)
    assert check['result'] == 'error'


def test_a_change_with_no_base_revision_is_an_error_never_a_pass():
    check = evidence.changes_check(None, None, None, 'abc')
    assert check['result'] == 'error'


def test_tool_argv_offers_only_the_mapped_tools_and_never_pre_approves():
    a = tools.tool_argv(('read',), None)
    assert '--allowedTools' not in a
    names = a[a.index('--tools') + 1].split(',')
    assert set(names) <= {'Read', 'Glob', 'Grep', 'Skill'} and 'Bash' not in names
    assert a[a.index('--disallowedTools') + 1] == 'mcp__*'


@pytest.mark.parametrize('flags, name, offered', [
    ({}, 'Bash', True),
    ({'--tools': ['Read']}, 'Bash', False),
    ({'--disallowedTools': ['mcp__*']}, 'mcp__s__t', False),
    ({'--disable-slash-commands': []}, 'Skill', False),
])
def test_the_fake_agent_offers_a_tool_only_as_claude_code_would(flags, name, offered):
    assert fake_agent.available(flags, name) is offered


def test_a_hook_part_with_a_double_quote_is_refused_before_any_file_is_written(tmp_path,
                                                                             monkeypatch):
    _paths(monkeypatch, tmp_path)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude')._settings(_spec(tmp_path, hook_settings=('a"b',)))
    assert not os.path.exists(str(tmp_path / 'res' / 'settings.json'))


def test_the_claim_line_carries_the_agent_text_when_it_holds_no_secret(monkeypatch):
    text = _review_prompt(monkeypatch, 'deploy used plain text')
    assert 'CLAIM by the agent (attempt 1): deploy used plain text' in text


# ── defects ───────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:167-168 a hook part with a NUL byte is not "
    "refused: the command is cut at NUL, so the PreToolUse gate may not run (fails open)"))
def test_a_hook_part_with_a_nul_byte_is_refused_not_written(tmp_path, monkeypatch):
    _paths(monkeypatch, tmp_path)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter(exe='claude')._settings(
            _spec(tmp_path, hook_settings=('/opt/hooks/python', 'hook\x00.py')))


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:195-196 a model shaped like an option is "
    "passed as the value of --model with no check (the sessions path refuses it)"))
def test_a_model_shaped_like_an_option_never_becomes_a_model_argument(tmp_path, monkeypatch):
    _paths(monkeypatch, tmp_path)
    spec = _spec(tmp_path, model='--dangerously-skip-permissions')
    try:
        args = cc.ClaudeCodeAdapter(exe='claude').argv(spec, 'sess-1')
    except base.SpawnFailed:
        return
    assert '--dangerously-skip-permissions' not in args


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/claude_code/adapter.py:194 a resume ref shaped like an option is "
    "passed as the value of --resume with no check (ClaudeCodeSessions refuses it)"))
@pytest.mark.parametrize('ref', ['-x', '--dangerously-skip-permissions'], ids=['short', 'long'])
def test_a_resume_ref_shaped_like_an_option_never_becomes_a_resume_argument(
        tmp_path, monkeypatch, ref):
    _paths(monkeypatch, tmp_path)
    spec = _spec(tmp_path, resume_ref=ref)
    try:
        args = cc.ClaudeCodeAdapter(exe='claude').argv(spec, ref)
    except base.SpawnFailed:
        return
    assert ref not in args


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/registry.py:61 an unhashable id raises TypeError from the dict "
    "lookup instead of the KeyError an unknown id gets"))
@pytest.mark.parametrize('bad', [['fake'], {'id': 'fake'}], ids=['list', 'dict'])
def test_an_unhashable_harness_id_is_refused_as_an_unknown_one(bad):
    reg = AdapterRegistry(SimpleNamespace(is_stub=True))
    reg.register(FakeHarness('fake'))
    with pytest.raises(KeyError):
        reg.get(bad)


def _review_prompt(monkeypatch, summary=None, finding=None):
    plan = SimpleNamespace(entity=SimpleNamespace(id='plan_1', plan_version=1))
    monkeypatch.setattr(reviewer, 'active_plan', lambda conn, mid: plan)
    task = SimpleNamespace(id='task_1', key='T1', title='t', state='DONE', objective='o',
                           acceptance=[], plan_id='plan_1')
    checks = [{'name': 'test: x', 'result': 'pass', 'findings': [finding]}] if finding else []
    ver = SimpleNamespace(subject=Ref('task', 'task_1'), state='PASSED', verifier='code',
                          revision=None, verifier_version='1', checks=checks, criterion=None,
                          execution_id='exe_1')
    execution = SimpleNamespace(task_id='task_1', summary=summary, attempt=1,
                                route_decision_id=None, id='exe_1')
    table = {entities.Task: [SimpleNamespace(entity=task)],
             entities.Verification: [SimpleNamespace(entity=ver)],
             entities.Execution: [SimpleNamespace(entity=execution)] if summary else []}
    monkeypatch.setattr(reviewer.rows, 'where', lambda conn, cls, **eq: table.get(cls, []))
    m = SimpleNamespace(id='m1', objective='o', desired_outcome=None, requirements=[],
                        constraints=[], success_criteria=[], integration_head=None,
                        integration_base=None, project_id='p')
    homes = SimpleNamespace(_key_rx=None, keys={}, patterns=[])
    return reviewer.prompt(None, m, None, homes)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/verification/reviewer.py:105-106 the agent's CLAIM text goes into the review "
    "prompt through scrub_text only, never redact(): a key-shaped secret reaches the reviewer"))
def test_a_secret_in_the_agent_claim_never_reaches_the_review_prompt(monkeypatch):
    text = _review_prompt(monkeypatch, summary='deploy used %s' % SECRET)
    assert SECRET not in text


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/verification/reviewer.py:101-102 an advisory finding quotes the agent's own "
    "added line through scrub_text only, never redact(): a key-shaped secret reaches the reviewer"))
def test_a_secret_in_a_quoted_finding_never_reaches_the_review_prompt(monkeypatch):
    finding = 'skip/xfail/only marker added: tests/test_a.py: @pytest.mark.skip("%s")' % SECRET
    text = _review_prompt(monkeypatch, finding=finding)
    assert SECRET not in text
