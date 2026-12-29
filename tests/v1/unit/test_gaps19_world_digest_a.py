"""T-1616 to T-1619 round, premise check: how the since-you-left digest groups an
approval.requested event, and whether GET /v1/digest reaches that code.

The premise is that digest.py has no branch for the approval subject: _OF_MISSION
lists plan, task, execution, review and verification but not approval, so the event
forms its own group ('approval', id) and its headline falls through to 'progressed',
never 'needs_you'. The code does that. It is not a contract breach: p4-design-gate.md
section 9 derives needs_you from a mission in APPROVAL_REQUIRED, REVIEW or BLOCKED at
the head, and digest.py's docstring lists the subjects a group can be about without an
approval. Nothing pins the approval group either way (test_gaps_core_world_digest.py
names 'approval' only as a mission state), so these tests characterise the behaviour and
carry no strict xfail. Whether an owner's pending approval should read needs_you on its
own group is a product question for the owner, not a defect.

The seams follow tests/v1/unit/test_gaps_core_world_digest.py: a real Database.open() on
the test's own ARCHEUS_HOME, one writer command per seed, events built through
new_event. The route check calls routes.digest with a recording fake of the digest
function; nothing listens on a socket.
"""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.world import digest
from archeus.infra.db import Database


@pytest.fixture
def rdb():
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def who():
    return Ref('user_device', ids.new_id('principal'))


def _seed(db, who, entities_=(), events=()):
    def cmd(tx, *, actor):
        for e in entities_:
            tx.insert(e, actor=actor)
        for e in events:
            tx.append(e)
        if entities_ and not events:
            tx.append(new_event('context_package.created',
                                Ref('context_package', ids.new_id('context_package')), actor))
    db.writer.execute(cmd, {'actor': who})


def _ev(who, type_, skind, sid, **payload):
    return new_event(type_, Ref(skind, sid), who, payload=payload)


def _mission(mid, state):
    return entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                            objective='o', state=state)


def _read(conn):
    return digest.digest(conn)


def test_an_approval_requested_event_is_its_own_group_headed_progressed(rdb, who):
    aid, mid = ids.new_id('approval'), ids.new_id('mission')
    _seed(rdb, who, entities_=[_mission(mid, 'APPROVAL_REQUIRED')],
          events=[_ev(who, 'approval.requested', 'approval', aid, kind='action',
                      mission_id=mid, plan_id=None, task_id=None, action_hash='h',
                      step_up=False, expires_at='2026-12-01T00:00:00.000Z')])
    with rdb.read() as conn:
        d = _read(conn)
    (g,) = d['groups']
    assert g['ref'] == {'kind': 'approval', 'id': aid}
    assert (g['headline'], g['count'], g['types']) == \
        ('progressed', 1, ['approval.requested'])


def test_a_pending_approval_does_not_fold_into_its_mission_group(rdb, who):
    aid, mid = ids.new_id('approval'), ids.new_id('mission')
    _seed(rdb, who, entities_=[_mission(mid, 'APPROVAL_REQUIRED')],
          events=[_ev(who, 'mission.state_changed', 'mission', mid, to='APPROVAL_REQUIRED'),
                  _ev(who, 'approval.requested', 'approval', aid, kind='action',
                      mission_id=mid, plan_id=None, task_id=None, action_hash='h',
                      step_up=False, expires_at='2026-12-01T00:00:00.000Z')])
    with rdb.read() as conn:
        d = _read(conn)
    assert [(g['ref']['kind'], g['headline']) for g in d['groups']] == \
        [('mission', 'needs_you'), ('approval', 'progressed')]


def test_get_digest_reads_the_owners_cursor_through_the_default_call(monkeypatch):
    seen = []

    @contextmanager
    def read():
        yield 'CONN'

    def fake(conn, **kw):
        seen.append((conn, kw))
        return {'groups': []}

    monkeypatch.setattr(routes.world_digest, 'digest', fake)
    req = SimpleNamespace(api=SimpleNamespace(db=SimpleNamespace(read=read)))
    assert routes.digest(req) == (200, {'groups': []})
    assert seen == [('CONN', {})]
