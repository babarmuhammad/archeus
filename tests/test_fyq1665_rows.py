"""fyq1665: four rows of the qwen T-2814..T-2816 triage (.collab/runs/triage-qwen-T-2814-2817.md).

A. api/routes create_session: a blank or whitespace project_id is no project, so it
   cannot pass the admin check for a project-less session (Q372).
B. verification worker: a non-OSError from a confined or verify run leaves no row RUNNING.
C. calls: a refusal between attempts ends the call with the refusal's own state; a closed
   database during the retry check is a distinct 'failed' end.
D. conversation decline: the detail echoed to the user and kept in the intent is redacted.

Fixtures and fakes come from the unit files these rows are pinned by, not copied.
"""
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.core import calls as OC
from archeus.core.application import verification as V
from archeus.core.domain import entities, ids
from archeus.harnesses.fake import FakeCaller

from v1.conftest import archeus_home, no_installed_runtime_stage  # noqa: F401 (fixtures)
from v1.unit.test_gaps_core_application_conversation import (  # noqa: F401 (fixtures)
    actor_of, conversations, reply_message, tx, user_turn)
from v1.unit.test_gaps_core_calls import (  # noqa: F401 (fixtures)
    _actors, _own, _ask, db)
from v1.unit.test_gaps_core_verification_worker import (  # noqa: F401 (fixtures)
    IMP, REV, _Node, _result, _script, rig)


# ── A. create_session: a blank project_id is absent ──

class _Sessions:
    def __init__(self):
        self.registered = []

    def register(self, actor, key=None, **kw):
        self.registered.append(kw)
        return {'id': 's1'}


def _session_req(body, scopes):
    sessions = _Sessions()
    req = SimpleNamespace(
        body=dict({'idempotency_key': 'k', 'harness_id': 'h', 'cwd': '/w'}, **body),
        principal={'principal_id': 'p1', 'device_id': 'dev-a', 'scopes': scopes, 'paired': False},
        peer='127.0.0.1', headers={},
        api=SimpleNamespace(sessions=sessions, origin=SimpleNamespace(
            local_host=lambda host: True)))
    return req, sessions


@pytest.mark.parametrize('blank', ['', '   ', '\t\n'])
def test_a_blank_project_id_is_refused_for_a_non_admin(blank):
    req, sessions = _session_req({'project_id': blank}, ['control'])
    with pytest.raises(routes.Refused) as got:
        routes.create_session(req)
    assert (got.value.status, got.value.code) == (403, 'scope_required')
    assert sessions.registered == []


def test_a_blank_project_id_is_not_stored_for_an_admin():
    req, sessions = _session_req({'project_id': '  '}, ['control', 'admin'])
    assert routes.create_session(req) == (200, {'id': 's1'})
    assert 'project_id' not in sessions.registered[0]


def test_a_real_project_id_still_passes_the_admin_check_for_a_non_admin():
    req, sessions = _session_req({'project_id': 'p1'}, ['control'])
    assert routes.create_session(req) == (200, {'id': 's1'})
    assert sessions.registered[0]['project_id'] == 'p1'


# ── B. verification worker: a non-OSError settles the row, never leaves it RUNNING ──

def test_a_guarded_confined_run_cut_short_by_a_non_os_error_settles_its_row(rig, monkeypatch):
    monkeypatch.setattr(V, 'CONFINED_VERIFICATION_ENABLED', True)
    r = rig(isolated=True, process_seq=1, imported=IMP)
    monkeypatch.setattr(r.worker, '_confined_route',
                        lambda m, t, e: (('test', 'tool --check'), [], [], 'pj', IMP))

    def cut_short(*_a, **_k):
        raise RuntimeError('confined run cut short')
    monkeypatch.setattr(r.worker, '_run_confined', cut_short)
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_task'}
    v = r.one()
    assert v.state == 'ERROR' and v.checks[-1]['result'] == 'error'
    assert 'confined run cut short' in v.checks[-1]['detail']


def test_a_confined_retry_cut_short_by_a_non_os_error_settles_its_row(rig, monkeypatch):
    monkeypatch.setattr(V, 'CONFINED_VERIFICATION_ENABLED', True)
    r = rig(isolated=True, process_seq=1, imported=IMP)
    monkeypatch.setattr(r.worker, '_confined_route',
                        lambda m, t, e: (('test', 'tool --check'), [], [], 'pj', IMP))

    def cut_short(*_a, **_k):
        raise RuntimeError('confined retry cut short')
    monkeypatch.setattr(r.worker, '_run_confined', cut_short)
    vid = r.vrow(state='ERROR', errors=1, holds_mission=False, revision=IMP,
                 verifier_version=V.CONFINED_VERIFIER)
    assert r.worker._retry(vid) is True
    v = r.verification(vid)
    assert v.state == 'ERROR' and v.checks[-1]['result'] == 'error'
    assert 'confined retry cut short' in v.checks[-1]['detail']


def test_an_unconfined_run_cut_short_by_a_non_os_error_settles_its_row(rig, monkeypatch):
    r = rig(workdir='ws', node=_Node(git_head=_script(REV), branch_exists=_script(False),
                                     run_check=_script(_result())))

    def cut_short(*_a, **_k):
        raise RuntimeError('run cut short')
    monkeypatch.setattr(r.worker, '_run_and_record', cut_short)
    assert r.worker.pass_once() == {'changed': True, 'did': 'verify_task'}
    v = r.one()
    assert v.state == 'ERROR' and v.checks[-1]['result'] == 'error'
    assert 'run cut short' in v.checks[-1]['detail']


# ── C. calls: a refusal between attempts keeps its own end state ──

def test_an_e_stop_between_attempts_ends_the_call_with_the_e_stop_state(db, tmp_path, monkeypatch):
    stop = tmp_path / 'STOP'
    monkeypatch.setattr(OC, 'stop_sentinel', lambda: str(stop))

    caller = FakeCaller('pi', replies={'*': [{'text': 'not json at all'}]})
    answer = caller.call

    def engage(spec):
        stop.write_bytes(b'')
        return answer(spec)
    caller.call = engage
    got = _ask(_own(db, _actors(db)[0], [caller]))
    assert (got.state, got.attempts, got.parsed) == ('unavailable', 1, None)
    assert 'emergency stop' in got.detail and 'the retry did not run' in got.detail
    assert len(caller.sent) == 1


def test_a_closed_database_at_the_retry_check_ends_the_call_failed(db, tmp_path, monkeypatch):
    closed = {'on': False}

    def sentinel():
        if closed['on']:
            raise RuntimeError('database is closed')
        return str(tmp_path / 'STOP')
    monkeypatch.setattr(OC, 'stop_sentinel', sentinel)

    caller = FakeCaller('pi', replies={'*': [{'text': 'not json at all'}]})
    answer = caller.call

    def close_db(spec):
        closed['on'] = True
        return answer(spec)
    caller.call = close_db
    got = _ask(_own(db, _actors(db)[0], [caller]))
    assert (got.state, got.attempts) == ('failed', 1)
    assert 'database is closed' in got.detail
    assert len(caller.sent) == 1


# ── D. conversation decline: the detail is redacted in the reply and the intent ──

def test_decline_never_echoes_a_secret_from_its_detail(tx):
    posted = user_turn(tx, text='what now?')
    out = conversations().decline(
        tx, actor=actor_of(tx), message_id=posted['message_id'],
        route_decision_id=ids.new_id('route_decision'), state='invalid',
        detail='bad output, token sk-ant-api03-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')
    assert 'sk-ant-api03' not in reply_message(tx, out).text
    assert 'did not pass validation' in reply_message(tx, out).text
    (it,) = [r.entity for r in tx.where(entities.Intent)]
    assert 'sk-ant-api03' not in repr(it)
