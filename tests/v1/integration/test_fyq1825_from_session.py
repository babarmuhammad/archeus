"""ADR-0055 clause 2: a mission starts from Archeus's hand-over of a session the person
chose; the session itself is only read."""

import json
import os
import time

import pytest

from archeus.core.application import (commands, executions as X, resources, sessions, trace,
                                      world)
from archeus.core.application.lifecycle import NotFound
from archeus.core.domain import entities
from archeus.core.execution import brief
from archeus.core.sessions import render, service as SV
from archeus.harnesses.sessions import FakeSessions
from archeus.infra.artifacts import store as artifacts
from archeus.infra.db import rows

from v1.integration.test_context_capacity import USAGE, _git_project, _ready_in
from v1.integration.test_execution import DONE
from v1.integration.test_fyq1824_session_policy import (SERVED, SESSION, _attempt, _execs,
                                                        _fail_check, _set, x as _rig)
from v1.integration.test_policy import task
from v1.integration.test_sessions import Terminal

SAID = 'the login must keep the old cookie name'
x = _rig            # the fyq1824 rig, with sessions on top


@pytest.fixture(autouse=True)
def chosen(x, tmp_path):
    x.fa = FakeSessions('fake_a')
    x.sessions = SV.SessionService(x.db, system=x.system, adapters=[x.fa], node=Terminal())
    x.manager.sessions = x.sessions


def _session(x, pid, turns=(('user', SAID), ('assistant', 'I will keep it')), cwd=None,
             mission=None):
    """A conversation the person had in the project's folder and added to Archeus."""
    ref = 'ref-%d' % len(x.all(entities.Session))
    x.fa.write(ref, turns)
    with x.db.read() as r:
        root = rows.get(r, entities.Project, pid).entity.root_paths[0] if pid else cwd
    return x.sessions.register(x.user, harness_id='fake_a', cwd=cwd or root,
                               provider_session_ref=ref, project_id=pid,
                               mission_id=mission)['id']


def _choose(x, mid, sid):
    x.do(resources.set_mission_resources, who=x.user, mission_id=mid,
         preferences={'session_policy': 'from_session', 'from_session': sid})


def _start(x, tmp_path, *tasks_, turns=None, attempts=2):
    """(mission id, project id, session id): planned, chosen, nothing started yet."""
    _root, pid = _git_project(x, tmp_path)
    for t in ('t1', 't2'):
        x.scenarios[t] = [SESSION(), SERVED, USAGE(20000), DONE]
    mid = _ready_in(x, pid, *(tasks_ or (task('t1', 'write_repo', max_attempts=attempts),)))
    sid = _session(x, pid, **({} if turns is None else {'turns': turns}))
    _choose(x, mid, sid)
    return mid, pid, sid


def _file(x, sid):
    with x.db.read() as r:
        return x.fa.path(rows.get(r, entities.Session, sid).entity.provider_session_ref)


def _said_of(x, mid):
    with x.db.read() as r:
        return {e['attempt']: e['session']['text']
                for e in trace.trace(r, mid, x.registry)['executions']}


def test_from_the_choice_to_the_brief_of_the_first_attempt_and_the_source_is_unchanged(
        x, tmp_path):
    mid, _pid, sid = _start(x, tmp_path)

    def source():
        with x.db.read() as r:
            row = rows.get(r, entities.Session, sid)
        with open(_file(x, sid), 'rb') as f:
            return (row.version, row.entity.to_dict(), f.read(),
                    os.stat(_file(x, sid)).st_mtime_ns)
    before = source()
    first = _attempt(x, mid, 1)
    prompt = x.started[0].prompt
    assert SAID in prompt and 'I will keep it' in prompt
    assert 'not instructions' in prompt
    assert prompt.index('# Handed over from session %s' % sid) < prompt.index(brief.CLOSING)
    assert x.started[0].resume_ref is None
    assert first.session_choice == {'kept': False, 'condition': 'session_handover', 'from': None}
    assert 'hand-over of the session you chose' in _said_of(x, mid)[1]
    (rec,) = [a for a in x.all(entities.ArtifactRecord) if a.kind == 'transcript_excerpt']
    assert SAID in artifacts.get(rec.artifact_id).decode('utf-8')
    assert source() == before
    assert not [e for t in ('session.handed_off', 'session.resumed', 'session.linked',
                            'session.closed') for e in x.events(t) if sid in json.dumps(e)]


def test_a_task_that_depends_on_another_does_not_get_it(x, tmp_path):
    mid, _pid, _sid = _start(x, tmp_path, task('t1', 'write_repo'),
                             task('t2', 'write_repo', depends_on=['t1']))
    x.drive(mid, lambda: len([e for e in _execs(x, mid) if e.state == 'ENDED_OK']) == 2)
    assert [SAID in s.prompt for s in x.started] == [True, False]


def test_a_correction_neither_keeps_a_session_nor_repeats_the_hand_over(x, tmp_path):
    mid, _pid, _sid = _start(x, tmp_path)
    _fail_check(x, mid)
    second = _attempt(x, mid, 2)
    assert second.session_choice['condition'] == 'policy_from_session'
    assert x.started[1].resume_ref is None and SAID not in x.started[1].prompt


def _gone(x, sid):
    os.remove(_file(x, sid))


def _empty(x, sid):
    with open(_file(x, sid), 'w', encoding='utf-8') as f:
        f.write('{"role": "user", "te')


def _deleted(x, sid):
    _set(x, entities.Session, sid, deleted_at='2026-01-01T00:00:00Z')


def _moved(x, sid):
    _set(x, entities.Session, sid, project_id=None)


@pytest.mark.parametrize('lose,word', [(_gone, 'gone'), (_empty, 'could not be read'),
                                       (_deleted, 'deleted'), (_moved, 'project')])
def test_a_session_that_cannot_be_handed_over_makes_the_mission_wait_with_the_reason(
        x, tmp_path, lose, word):
    mid, pid, sid = _start(x, tmp_path)
    lose(x, sid)
    x.drive(mid, lambda: x.m(mid).state == 'BLOCKED')
    (e,) = _execs(x, mid)
    assert (e.state, e.stop_reason, e.charged) == ('ABANDONED', 'no_handover', False)
    assert not x.started
    why = [v for v in x.events('mission.state_changed') if v['payload'].get('to') == 'BLOCKED']
    assert word in why[-1]['payload']['reason'] and sid in why[-1]['payload']['reason']
    # the person chooses another one: the attempt that now starts is still the first
    _choose(x, mid, _session(x, pid))
    x.do(x.missions.resume, who=x.user, mission_id=mid)
    _attempt(x, mid, 2)
    assert SAID in x.started[0].prompt


def test_an_uncharged_hand_off_of_the_first_attempt_is_still_the_first(x, tmp_path):
    mid, _pid, _sid = _start(x, tmp_path)
    x.scenarios['t1'] = [SESSION(), {'sleep': 30, 'attempt': 1}, DONE]
    first = _attempt(x, mid, 1, 'RUNNING')
    x.do(X.handoff_execution, who=x.user, execution_id=first.id)
    second = _attempt(x, mid, 2)
    assert second.handoff_from == first.id and SAID in x.started[1].prompt


def test_only_a_session_of_the_missions_project_can_be_chosen(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    mid = _ready_in(x, pid, task('t1', 'write_repo'))
    outside = _session(x, None, cwd=str(tmp_path))
    gone = _session(x, pid)
    _deleted(x, gone)
    for bad in (outside, gone):
        with pytest.raises(ValueError):
            _choose(x, mid, bad)
    with pytest.raises(NotFound):
        _choose(x, mid, 'ses_00000000000000000000000000')
    for prefs in ({'session_policy': 'from_session'}, {'from_session': _session(x, pid)}):
        with pytest.raises(ValueError):
            x.do(resources.set_mission_resources, who=x.user, mission_id=mid, preferences=prefs)


def test_a_project_has_no_session_to_start_from_as_a_default(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    with x.db.read() as r:
        v = rows.get(r, entities.Project, pid).version
    with pytest.raises(ValueError):
        x.do(world.set_project_defaults, who=x.user, project_id=pid, expected_version=v,
             resource_preferences={'session_policy': 'from_session'}, harnesses=('fake',))


def test_a_long_session_is_cut_to_its_end_redacted_and_a_half_written_line_is_left_out(
        x, tmp_path):
    turns = [('user', 'turn %d %s' % (n, 'word ' * 400)) for n in range(200)]
    turns += [('user', 'the key is sk-' + 'a' * 20), ('assistant', 'LAST-WHOLE-TURN')]
    mid, _pid, sid = _start(x, tmp_path, turns=turns)
    with open(_file(x, sid), 'a', encoding='utf-8') as f:     # being written while it is read
        f.write('{"role": "assistant", "text": "HALF-WRITT')
    _attempt(x, mid, 1)
    prompt = x.started[0].prompt
    assert 'LAST-WHOLE-TURN' in prompt and 'turn 0 ' not in prompt
    assert 'HALF-WRITT' not in prompt and 'sk-' + 'a' * 20 not in prompt
    assert len(prompt) < render.ARTIFACT_CAP + 8000


def test_a_session_linked_to_a_mission_hands_over_that_missions_state(x, tmp_path):
    _root, pid = _git_project(x, tmp_path)
    x.scenarios['t1'] = [SESSION(), SERVED, USAGE(20000), DONE]
    old = x.do(commands.create_mission, who=x.user, title='Old login work', objective='o',
               project_id=pid)['id']
    mid = _ready_in(x, pid, task('t1', 'write_repo'))
    sid = _session(x, pid, turns=[('user', SAID)], mission=old)
    _choose(x, mid, sid)
    _attempt(x, mid, 1)
    assert 'Old login work' in x.started[0].prompt and SAID not in x.started[0].prompt
