"""fyq1688 (owner Q429): a task that changed what decides its own checks waits for a
person before it succeeds and before its result is merged."""

import json
import os
import subprocess

import pytest

from archeus.core.application import attention
from archeus.core.domain import entities
from archeus.core.verification import evidence
from archeus.infra.db import rows
from v1.conftest import archeus_home, no_installed_runtime_stage  # noqa: F401
from v1.integration.test_verification import (FIX, WRONG, _forge, _get, _mission, _state, _t,
                                              _task, _vs, _write, core, pump)  # noqa: F401
from v1.judge.client import InProcessClient
from v1.judge.conftest import recorded_brain
from v1.judge.support import Rig

DONE = {'emit': {'type': 'result',
                 'summary': 'Goal: done\nDecisions taken: none\nNext steps: none'}}
EDITED = 'from calc import add\n\n\ndef test_add():\n    assert add(2, 3)\n'
EDIT_TEST = _write(EDITED, 'tests/check_calc.py')


# ── the one table ───────────────────────────────────────────────────────────

def _judged(changes, texts=None):
    return evidence.judging_files(changes, lambda status, path: (texts or {}).get(path,
                                                                                (None, None)))


@pytest.mark.parametrize('status,path', [
    ('M', 'tests/test_a.py'), ('D', 'tests/test_a.py'), ('M', 'conftest.py'),
    ('A', 'tests/conftest.py'), ('M', 'web/a.test.ts'), ('D', 'src/__tests__/a.js'),
    ('A', '.github/workflows/ci.yml'), ('M', '.github/actions/x/action.yml'),
    ('A', '.gitlab-ci.yml'), ('M', 'azure-pipelines.yml'), ('M', 'Jenkinsfile'),
    ('D', '.circleci/config.yml'), ('A', 'pytest.ini'), ('M', 'tox.ini'), ('M', 'setup.cfg'),
    ('M', 'noxfile.py'), ('M', 'sub/Makefile'), ('A', 'jest.config.js'),
    ('M', 'vitest.config.mts'), ('M', 'playwright.config.ts')])
def test_a_file_that_decides_a_check_asks(status, path):
    assert [p for p, _what in _judged([(status, path)])] == [path]


@pytest.mark.parametrize('status,path', [
    ('A', 'tests/test_new.py'), ('A', 'web/a.test.ts'), ('M', 'calc.py'), ('D', 'README.md'),
    ('M', 'docs/.github/workflows/ci.yml'), ('M', 'requirements.txt')])
def test_anything_else_does_not(status, path):
    assert _judged([(status, path)]) == []


PYPROJECT = '[project]\ndependencies = ["a==1"]\n\n[tool.pytest.ini_options]\naddopts = "-q"\n'
POETRY = '[tool.poetry.dependencies]\na = "1"\n\n[tool.poetry]\nname = "x"\n'


@pytest.mark.parametrize('path,before,after,asks', [
    ('pyproject.toml', PYPROJECT, PYPROJECT.replace('a==1', 'a==2'), False),
    ('pyproject.toml', PYPROJECT, PYPROJECT.replace('-q', '--co'), True),
    ('pyproject.toml', PYPROJECT, PYPROJECT.split('[tool')[0], True),
    ('pyproject.toml', POETRY, POETRY.replace('"1"', '"2"'), False),
    ('pyproject.toml', PYPROJECT.replace('[tool', ' [tool'),
     PYPROJECT.replace('[tool', ' [tool').replace('-q', '--co'), True),
    ('pyproject.toml', 'x = 1\n', 'tool.pytest.ini_options.addopts = "--co"\nx = 1\n', True),
    ('package.json', '{"scripts": {"test": "jest"}, "dependencies": {"a": "1"}}',
     '{"scripts": {"test": "jest"}, "dependencies": {"a": "2"}}', False),
    ('package.json', '{"scripts": {"test": "jest"}}', '{"scripts": {"test": "true"}}', True),
    ('package.json', '{}', 'not json', True),
    ('package.json', '{}', None, True)])
def test_a_manifest_asks_only_when_what_configures_checks_changed(path, before, after, asks):
    assert bool(_judged([('M', path)], {path: (before, after)})) is asks


def test_a_new_manifest_that_configures_nothing_does_not_ask():
    assert _judged([('A', 'package.json')], {'package.json': ('', '{"name": "x"}')}) == []
    assert _judged([('A', 'package.json')],
                   {'package.json': ('', '{"scripts": {"test": "true"}}')})


def test_the_request_is_bounded_and_holds_no_control_characters():
    changes = [('M', 'tests/test_%02d\x1b.py' % i) for i in range(50)]
    text = evidence.judging_note(_judged(changes))
    assert 'and 30 more' in text and '\x1b' not in text and len(text) < 2000


# ── a fake agent, through to the person ─────────────────────────────────────

def _asked(c, mid):
    return [v for v in _vs(c, mid, 'task') if v['verifier'] == 'generic_human']


def _request(c, mid):
    (v,) = _asked(c, mid)
    (crit,) = [x for x in v['criteria'] if x['index'] is None]
    return v, crit['text']


def _waiting(c, mid):
    pump(c, lambda: any(v['state'] == 'AWAITING_HUMAN' for v in _asked(c, mid)))
    pump(c)                                     # idle: nothing moves past the person
    assert _t(c, mid) == 'VERIFYING' and _state(c, mid) == 'BLOCKED'
    assert _t(c, mid, 'integration_state') not in ('PENDING', 'MERGING', 'MERGED')
    return _request(c, mid)


def _committed(repo, path):
    return subprocess.run(['git', 'show', 'HEAD:' + path], cwd=repo, capture_output=True,
                          text=True).stdout


def test_an_edited_test_holds_the_task_and_accepting_merges_it(core):
    repo, mid = _mission(core, Rig(core), steps=[_write(FIX), EDIT_TEST, DONE])
    v, text = _waiting(core, mid)
    assert text == ('This task changed files that decide whether its checks pass; confirm the '
                    'change is intended: tests/check_calc.py (changed)')
    with core._core().read() as conn:
        (item,) = [i for i in attention.attention(conn)['items'] if i['kind'] == 'verification']
    assert item['reason'] == text
    reason = [e for e in core.events(0) if e['type'] == 'mission.state_changed'
              and e['subject']['id'] == mid][-1]['payload']['reason']
    assert 'tests/check_calc.py' in reason
    core.decide_verification(v['id'], 'accept')
    pump(core, lambda: _state(core, mid) == 'COMPLETED')
    assert _t(core, mid, 'integration_state') == 'MERGED' and len(_asked(core, mid)) == 1
    out = subprocess.run(['git', 'show', 'archeus/%s:tests/check_calc.py' % mid], cwd=repo.path,
                         capture_output=True, text=True, check=True).stdout
    assert out == EDITED


def test_rejecting_fails_the_attempt_and_the_retry_is_told_why(core):
    _repo, mid = _mission(core, Rig(core), steps=[_write(FIX), EDIT_TEST, DONE])
    v, _text = _waiting(core, mid)
    core.decide_verification(v['id'], 'reject', note='keep the assertion')
    t = _task(core, mid)
    assert t.state != 'SUCCEEDED' and t.integration_state not in ('PENDING', 'MERGED')
    from archeus.core.execution import brief
    with core._core().read() as conn:
        _attempt, _checks, _more, criteria, note = brief.failures(conn, t)
    assert note == 'keep the assertion' and any('tests/check_calc.py' in c for c in criteria)
    # the retry still holds the edit: a new execution is asked about again
    pump(core, lambda: any(x['state'] == 'AWAITING_HUMAN' for x in _asked(core, mid)))
    assert len({x['execution_id'] for x in _asked(core, mid)}) == 2


def test_a_new_test_file_does_not_ask(core):
    _repo, mid = _mission(core, Rig(core), steps=[
        _write(FIX), _write('def test_new():\n    pass\n', 'tests/check_new.py'), DONE])
    pump(core, lambda: _state(core, mid) == 'COMPLETED')
    assert _asked(core, mid) == []


def test_a_failed_check_has_nothing_to_confirm(core):
    wrong = _write(EDITED.replace('add(2, 3)', 'add(2, 3) == 5'), 'tests/check_calc.py')
    _repo, mid = _mission(core, Rig(core), steps=[_write(WRONG), wrong, DONE])
    pump(core, lambda: any(v['state'] == 'FAILED' for v in _vs(core, mid, 'task')))
    assert _asked(core, mid) == []


def test_a_human_criterion_and_the_files_are_one_request(core, monkeypatch):
    _repo, mid = _mission(core, Rig(core), steps=[_write(FIX), EDIT_TEST, DONE])
    pump(core, lambda: _t(core, mid) == 'VERIFYING' and not _vs(core, mid))
    t = _task(core, mid)
    # the recorded plans hold automatic criteria only: thaw the contract to add one
    monkeypatch.setattr(entities.Task, 'frozen_fields', classmethod(lambda cls: frozenset()))
    _forge(core, mid, lambda tx, actor: tx.update(entities.Task, t.id, {
        'acceptance': tuple(t.acceptance) + ({'text': 'you like it', 'check': 'human'},)},
        actor=actor))
    v, _text = _waiting(core, mid)
    assert [c['text'] for c in v['criteria']][:1] == ['you like it']
    core.decide_verification(v['id'], 'accept')
    pump(core, lambda: _state(core, mid) == 'COMPLETED')
    assert len(_asked(core, mid)) == 1


def test_a_restart_neither_loses_the_need_nor_asks_twice(core, archeus_home):
    _repo, mid = _mission(core, Rig(core), steps=[_write(FIX), EDIT_TEST, DONE])
    # the checks are recorded and Core dies before it asks
    pump(core, lambda: any(v['state'] == 'PASSED' for v in _vs(core, mid, 'task')))
    assert _t(core, mid) == 'VERIFYING' and _asked(core, mid) == []
    for stops in (1, 2):
        core.close(drain=False)
        again = InProcessClient(archeus_home, callers=[recorded_brain()], real_verification=True)
        again._principal, again._system = core._principal, core._system
        again._core()
        core.__dict__.update(again.__dict__)    # the fixture closes this one
        _waiting(core, mid)
        assert len(_asked(core, mid)) == 1, stops


def test_a_change_that_cannot_be_read_asks_and_says_so(core, monkeypatch):
    _repo, mid = _mission(core, Rig(core), steps=[_write(FIX), DONE])
    monkeypatch.setattr(core._verify.node, 'git_changes', lambda *a: None, raising=False)
    _v, text = _waiting(core, mid)
    assert text.startswith('Whether this task changed files that decide its checks pass could '
                           'not be read')


# ── in place: no worktree, so the base is where the first execution started ─

def _in_place(c, steps):
    rig = Rig(c)
    repo = rig.fixture_repo('verify-python')
    subprocess.run(['git', 'checkout', '-q', '--detach'], cwd=repo.path, check=True)
    rig.script_harness('t1', list(steps))
    mid = c.create_mission(title='Fix add', objective='Make add add',
                           project_id=repo.project_id)['id']
    return repo, mid


def _commit(repo):
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qam', 'work'],
                   cwd=repo, check=True)


def test_an_in_place_task_that_committed_a_test_edit_asks(core):
    repo, mid = _in_place(core, [_write(FIX), EDIT_TEST, DONE])
    pump(core, lambda: _t(core, mid) == 'VERIFYING' and not _vs(core, mid))
    _commit(repo.path)
    v, text = _waiting(core, mid)
    assert 'tests/check_calc.py (changed)' in text
    core.decide_verification(v['id'], 'accept')
    pump(core, lambda: _t(core, mid) == 'SUCCEEDED')


def test_an_in_place_task_that_left_a_new_conftest_uncommitted_asks(core):
    repo, mid = _in_place(core, [_write(FIX), _write('', 'conftest.py'), DONE])
    pump(core, lambda: _t(core, mid) == 'VERIFYING' and not _vs(core, mid))
    _commit(repo.path)                          # calc.py only: conftest.py stays untracked
    _v, text = _waiting(core, mid)
    assert 'conftest.py (new)' in text


def test_an_in_place_edit_nobody_committed_is_listed_when_no_check_runs(core, monkeypatch):
    monkeypatch.setattr(evidence, 'commands', lambda *a: ((), ()))
    _repo, mid = _in_place(core, [_write(FIX), EDIT_TEST, DONE])
    _v, text = _waiting(core, mid)
    assert 'tests/check_calc.py (changed)' in text


def test_an_in_place_task_that_changed_no_judging_file_does_not_ask(core):
    repo, mid = _in_place(core, [_write(FIX), DONE])
    pump(core, lambda: _t(core, mid) == 'VERIFYING' and not _vs(core, mid))
    _commit(repo.path)
    pump(core, lambda: _t(core, mid) == 'SUCCEEDED')
    assert _asked(core, mid) == []
