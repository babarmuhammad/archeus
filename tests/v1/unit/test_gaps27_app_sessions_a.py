"""T-1801: branches of `archeus/core/application/sessions.py` that no test reached at
tip, checked against the source at this worktree's HEAD. Each probe names its lines:

1. 267-270 resume: a headless session continues by hand-off, not by resume; refused
   with IllegalTrigger and nothing written.
2. 274-275 and 284 resume: a CLOSED session is reopened by the resume, its closed
   reason cleared, and the reopen is recorded as 'resumed by the user'.
3. 142-146 close: without a reason the default 'closed by the user' is recorded.
4. 149-153 reopen: clears the closed reason and records 'reopened by the user'.
5. 362-364 view: an unknown session raises NotFound instead of an empty view.
6. 393-395 preview_brief: an unknown session raises NotFound instead of a brief.

Fakes: none. The seams are the real one writer, the one reader and the ARCHEUS_HOME
under tmp_path that tests/v1/conftest.py gives every V1 test. Nothing runs a process,
a thread or a network. The seeding helper is copied from
tests/v1/unit/test_gaps_core_application_sessions.py (the World there), trimmed to the
rows these probes need.
"""

import pytest

from archeus.core.application import lifecycle, queries, sessions as S
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

USER = Ref('user_device', ids.new_id('principal'))
SYSTEM = Ref('system', ids.new_id('principal'))
AT = '2026-11-01T09:00:00Z'
NO_SUCH = 'ses_01GONEGONEGONEGONEGONEGONE'


def _seed(tx, *, add, subject, actor):
    for r in add:
        cls = getattr(entities, r['kind'])
        tx.insert(cls(**r['fields']), actor=actor)
    tx.append(new_event('mission.updated', Ref(subject[0], subject[1]), actor, payload={},
                        workspace=ids.GLOBAL_WORKSPACE))


class World:
    def __init__(self):
        self.db = Database.open()
        self.pid = ids.new_id('project')
        self.mid = ids.new_id('mission')
        self.hid = ids.new_id('session')
        self.eid = ids.new_id('execution')
        self.plan_id = ids.new_id('plan')
        self.tid = ids.new_id('task')
        self.db.writer.execute(_seed, {'actor': SYSTEM, 'subject': ('mission', self.mid), 'add': [
            {'kind': 'Project', 'fields': {'id': self.pid, 'workspace_id': ids.GLOBAL_WORKSPACE,
                                           'name': 'P'}},
            {'kind': 'Mission', 'fields': {'id': self.mid, 'workspace_id': ids.GLOBAL_WORKSPACE,
                                           'project_id': self.pid, 'title': 'M',
                                           'objective': 'o'}},
            {'kind': 'Plan', 'fields': {'id': self.plan_id, 'mission_id': self.mid,
                                        'state': 'APPROVED'}},
            {'kind': 'Task', 'fields': {'id': self.tid, 'plan_id': self.plan_id,
                                        'mission_id': self.mid, 'key': 't1', 'title': 'T',
                                        'kind': 'code_change', 'state': 'RUNNING'}},
            {'kind': 'Session', 'fields': {'id': self.hid, 'harness_id': 'fake_a',
                                           'workspace_id': ids.GLOBAL_WORKSPACE, 'cwd': 'w',
                                           'mode': 'headless', 'mission_id': self.mid,
                                           'project_id': self.pid, 'state': 'CLOSED',
                                           'execution_id': self.eid, 'started_at': AT,
                                           'last_active_at': AT}},
            {'kind': 'Execution', 'fields': {'id': self.eid, 'task_id': self.tid,
                                             'mission_id': self.mid, 'attempt': 1,
                                             'harness_id': 'fake_a', 'session_id': self.hid}},
        ]})

    def do(self, command, who=USER, **kw):
        return self.db.writer.execute(command, dict(kw, actor=who))

    def row(self, cls, id_):
        with self.db.read() as r:
            return rows.get(r, cls, id_)

    def s(self, id_):
        return self.row(entities.Session, id_)

    def events(self, type_, subject_id=None):
        with self.db.read() as r:
            return [e for e in queries.events(r) if e['type'] == type_
                    and (subject_id is None or e['subject']['id'] == subject_id)]

    def session(self, **f):
        f.setdefault('id', ids.new_id('session'))
        f.setdefault('harness_id', 'fake_a')
        f.setdefault('workspace_id', ids.GLOBAL_WORKSPACE)
        f.setdefault('cwd', 'w')
        f.setdefault('mode', 'manual')
        f.setdefault('state', 'OPEN')
        f.setdefault('started_at', AT)
        f.setdefault('last_active_at', AT)
        self.db.writer.execute(_seed, {'actor': SYSTEM, 'subject': ('mission', self.mid),
                                       'add': [{'kind': 'Session', 'fields': f}]})
        return f['id']

    def close(self):
        self.db.close()


@pytest.fixture
def world():
    made = []

    def make():
        w = World()
        made.append(w)
        return w
    yield make
    for w in made:
        w.close()


def test_resume_refuses_a_headless_session_and_moves_nothing(world):
    """sessions.py:267-270 — `if s.mode == 'headless': raise IllegalTrigger(... 'an
    execution's session continues by hand-off, not by resume')`. Dropped, a resume
    could reopen the session an execution owned and launch a second run in it."""
    w = world()
    before = w.s(w.hid)
    with pytest.raises(lifecycle.IllegalTrigger) as e:
        w.do(S.resume, session_id=w.hid, request_id='r1')
    assert 'continues by hand-off, not by resume' in str(e.value)
    after = w.s(w.hid)
    assert (after.entity.state, after.entity.last_request) == ('CLOSED', None)
    assert after.version == before.version
    assert w.events('session.resumed', w.hid) == []


def test_resuming_a_closed_session_reopens_it_and_drops_its_closed_reason(world):
    """sessions.py:274-275 — a CLOSED session is reopened by the resume itself with
    closed_reason cleared (sessions.py:284 keeps the new state), and the reopen is
    recorded as 'resumed by the user' (sessions.py:275)."""
    w = world()
    sid = w.session(state='CLOSED', closed_reason='paused by the user')
    out = w.do(S.resume, session_id=sid, request_id='r1')
    assert (out['duplicate'], out['state']) == (False, 'OPEN')
    s = w.s(sid).entity
    assert (s.state, s.closed_reason, s.last_request) == ('OPEN', None, 'r1')
    moves = [(e['payload']['from'], e['payload']['to'], e['payload']['reason'])
             for e in w.events('session.state_changed', sid)]
    assert moves == [('CLOSED', 'OPEN', 'resumed by the user')]


def test_closing_without_a_reason_records_the_user_as_the_reason(world):
    """sessions.py:142-146 — `reason='closed by the user'` is the default, and it is
    both the audit reason of the transition and the stored closed_reason."""
    w = world()
    sid = w.session()
    out = w.do(S.close, session_id=sid)
    assert out['state'] == 'CLOSED'
    s = w.s(sid).entity
    assert (s.state, s.closed_reason) == ('CLOSED', 'closed by the user')
    assert [e['payload']['reason'] for e in w.events('session.state_changed', sid)] == [
        'closed by the user']


def test_reopening_clears_the_closed_reason_and_names_the_user_as_the_cause(world):
    """sessions.py:149-153 — `reopen` fires the reopen trigger with reason 'reopened by
    the user' and fields {'closed_reason': None}. Dropped, a reopened session would
    still read as closed for the reason that closed it."""
    w = world()
    sid = w.session(state='CLOSED', closed_reason='paused by the user')
    out = w.do(S.reopen, session_id=sid)
    assert out['state'] == 'OPEN'
    s = w.s(sid).entity
    assert (s.state, s.closed_reason) == ('OPEN', None)
    assert [e['payload']['reason'] for e in w.events('session.state_changed', sid)] == [
        'reopened by the user']


def test_a_view_of_a_session_that_is_not_there_says_so(world):
    """sessions.py:362-364 — `view` raises NotFound for an id with no row. Answering an
    empty view instead would show a session the user never registered."""
    w = world()
    with w.db.read() as r:
        with pytest.raises(lifecycle.NotFound):
            S.view(r, NO_SUCH)


def test_a_preview_of_a_session_that_is_not_there_says_so(world):
    """sessions.py:393-395 — `preview_brief` raises NotFound before it reads any
    package or builds a brief for an id with no row."""
    w = world()
    with w.db.read() as r:
        with pytest.raises(lifecycle.NotFound):
            S.preview_brief(r, NO_SUCH)
