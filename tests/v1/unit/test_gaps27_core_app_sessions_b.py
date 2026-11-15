"""T-2193: probes of `archeus/core/application/sessions.py` against what the code
and docs/architecture/p12-design-gate.md say it must do. Each entry names its lines:

1. 256-291 resume: an account the user has since DISABLED still resumes (xfail,
   strict: p12-design-gate §3 step 3 says "not disabled"; open_session and handoff
   refuse it, resume does not).
2. 76-77 _vocabulary: a refused model is echoed once, %r-quoted, on one line (pin;
   reached by POST /v1/sessions, /resume and /handoff; server.translate redacts `why`).
3. 142-146 close and 156-160 vanished: from LOST both are refused and nothing is
   written (pin; the other no-edge cases are in test_gaps_core_application_sessions.py).
4. 296-346 handoff: a CLOSED source keeps its state and version; the target is new
   and OPEN (pin; the open-source case is integration T20).

Not probed, and why: 113-137 headless_session can open a second session for one
execution, but its only caller (executions.py:611) checks `e.session_id is None`
first, so only a buggy internal caller reaches it (house rule). 218-246 claim and
expire, 166-167 reappear, and the lineage walk are already pinned.

Nothing runs a process, thread or network: the seams are the one writer, the one
reader and the ARCHEUS_HOME under tmp_path that tests/v1/conftest.py gives each test.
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


def _seed(tx, *, add, subject, actor):
    for r in add:
        cls = getattr(entities, r['kind'])
        tx.insert(cls(**r['fields']), actor=actor)
    tx.append(new_event('mission.updated', Ref(subject[0], subject[1]), actor, payload={},
                        workspace=ids.GLOBAL_WORKSPACE))


def _disable(tx, *, actor, aid):
    """What the user does to an account: its health takes the user_disables edge
    (states.py:301) after the session that uses it already exists."""
    lifecycle.fire(tx, entities.Account, aid, 'user_disables', actor=actor,
                   reason='disabled by the user')


class World:
    """A real database: one project, one mission with a plan and a task, and one
    account of harness fake_a that starts AVAILABLE."""

    def __init__(self):
        self.db = Database.open()
        self.pid = ids.new_id('project')
        self.mid = ids.new_id('mission')
        self.plan_id = ids.new_id('plan')
        self.tid = ids.new_id('task')
        self.aid = ids.new_id('account')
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
            {'kind': 'Account', 'fields': {'id': self.aid, 'harness_id': 'fake_a',
                                           'label': 'a', 'auth_kind': 'api_key',
                                           'health': 'AVAILABLE'}},
        ]})

    def do(self, command, who=USER, **kw):
        return self.db.writer.execute(command, dict(kw, actor=who))

    def row(self, cls, id_):
        with self.db.read() as r:
            return rows.get(r, cls, id_)

    def s(self, id_):
        return self.row(entities.Session, id_)

    def events(self, type_):
        with self.db.read() as r:
            return [e for e in queries.events(r) if e['type'] == type_]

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

    def disable(self):
        self.db.writer.execute(_disable, {'actor': SYSTEM, 'aid': self.aid})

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


# ── 1. resume and a disabled account ───────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='sessions.py:256-291 resume never checks the account '
                   'is not DISABLED (open_session :97 and handoff :311 do; p12-design-gate '
                   '§3 step 3 requires "not disabled")')
def test_resume_refuses_an_account_the_user_has_since_disabled(world):
    """A user disables an account. A session that already runs on it must not be
    resumed on it: resume launches a terminal with that account's home, and
    open_session and handoff refuse the same account by name."""
    w = world()
    sid = w.session(account_id=w.aid, mission_id=w.mid, project_id=w.pid)
    w.disable()
    before = w.s(sid).version
    with pytest.raises(ValueError, match='is disabled'):
        w.do(S.resume, session_id=sid, request_id='r1')
    assert w.s(sid).version == before
    assert w.events('session.resumed') == []


# ── 2. the refusal echoes the caller's value ───────────────────────────────

def test_a_refused_model_name_is_echoed_once_and_quoted_on_one_line(world):
    """sessions.py:76-77 — `'%s does not offer %s %r'` puts the caller's value in the
    refusal as a repr. A value with a newline must not split the message into two
    lines, and the value must appear once, exactly as sent, not translated."""
    w = world()
    value = 'gpt-x\nnext line'
    with pytest.raises(ValueError) as e:
        w.do(S.open_session, harness_id='fake_a', cwd='w', mode='manual', model=value,
             models=('opus',))
    msg = str(e.value)
    assert '\n' not in msg
    assert msg == "fake_a does not offer model %r" % value
    assert msg.count('gpt-x') == 1


# ── 3. close and vanished from LOST ───────────────────────────────────────

@pytest.mark.parametrize('cmd', ['close', 'vanished'], ids=['close', 'vanished'])
def test_a_lost_session_takes_no_close_and_no_second_vanish(world, cmd):
    """sessions.py:142-146 and 156-160 go through `_fire` -> lifecycle.fire. LOST
    has no edge to CLOSED (states.py:210-216) and no edge to LOST again, so both
    are refused by name and the row, its version and its state history stay put."""
    w = world()
    sid = w.session(state='LOST')
    before = w.s(sid).version
    who = USER if cmd == 'close' else SYSTEM
    kw = {'session_id': sid} if cmd == 'close' else {'session_id': sid, 'reason': 'gone'}
    with pytest.raises(lifecycle.IllegalTrigger):
        w.do(getattr(S, cmd), who=who, **kw)
    assert w.s(sid).entity.state == 'LOST'
    assert w.s(sid).version == before
    assert w.events('session.state_changed') == []


# ── 4. hand-off from a closed source ──────────────────────────────────────

def test_a_hand_off_from_a_closed_session_leaves_the_source_closed_and_unwritten(world):
    """sessions.py:296-346 with a mission source. Hand-off is not a state (p12
    §7): the source keeps CLOSED and its version, and the target is a new OPEN
    session that names the source in its lineage."""
    w = world()
    src = w.session(state='CLOSED', mission_id=w.mid, project_id=w.pid)
    before = w.s(src).version
    out = w.do(S.handoff, source_session_id=src, request_id='h1', harness_id='fake_a')
    assert out['duplicate'] is False
    assert out['handoff_from_session_id'] == src
    assert out['state'] == 'OPEN'
    now = w.s(src).entity
    assert now.state == 'CLOSED' and w.s(src).version == before
    assert w.s(out['id']).entity.handoff_from_session_id == src
    assert [e['subject']['id'] for e in w.events('session.created')][-1] == out['id']
