"""gaps27 file A: branches of `archeus/core/application/planning.py` and
`archeus/core/application/live.py` that tests/v1/unit/test_gaps_core_application_planning.py
(T-742) and test_gaps_core_application_live.py (T-739) do not reach.

    planning.py:86-92    apply: a REPLANNING round inside its budget records the next version
    planning.py:86-92    apply: a REPLANNING round over budget records nothing; the call ends ok, unplanned
    planning.py:106-108  hold: a challenge while REASONING goes to BLOCKED, and the text says to resume
    planning.py:109-110  hold: a clarification while PLANNING waits in place, with no resume line
    planning.py:123-127  deny: a denial while PLANNING or REPLANNING waits in place, with no block edge
    live.py:120-124      explain: a hand-off two places down the chain names its predecessor and counts the chain

Same seams as the T-742 file: Database.open() on the test's own ARCHEUS_HOME, one writer
command per call, the real Missions and Work over the Policy-port stub, no process, no
network, no sleep, no OS call. Seeds follow the T-742 pattern (every insert appends its event).
"""

import json

import pytest

from archeus.core import ports
from archeus.core.application import commands, live
from archeus.core.application import planning as PL
from archeus.core.application import work as W
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

OK = ({'text': 'it works', 'check': 'automatic'},)
CLARIFICATION = {'kind': 'clarification', 'questions': ['Which CLI, the core or the client?'],
                 'missing': [{'kind': 'service', 'name': 'the billing service'}],
                 'conflicts': []}


def who(kind='system'):
    return Ref(kind, ids.new_id('principal'))


def task(key='t1', **kw):
    return dict({'key': key, 'title': 'T %s' % key, 'objective': 'do %s' % key,
                 'kind': 'code_change', 'depends_on': (), 'action_classes': ('write_repo',),
                 'acceptance': OK}, **kw)


def proposal(*tasks, **kw):
    return dict({'spec': {'summary': 'a plan', 'tasks': list(tasks) or [task()]},
                 'explicit': (), 'asked': ()}, **kw)


def _seed(db, actor, state='PLANNING', **over):
    m = dict(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
             title='Ship it', objective='Ship the thing.', state=state,
             origin='api', success_criteria=OK)
    m.update(over or {})

    def run(tx, **_):
        tx.insert(entities.Mission(**m), actor=actor)
        tx.append(new_event('mission.created', Ref('mission', m['id']), actor,
                            payload={'fields': []}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return m['id']


def _package(db, actor, mid):
    pkg = ids.new_id('context_package')
    with db.read() as c:
        head = c.execute('SELECT COALESCE(MAX(seq), 0) FROM events').fetchone()[0]

    def run(tx, **_):
        tx.insert(entities.ContextPackage(id=pkg, workspace_id=ids.GLOBAL_WORKSPACE,
                                          subject_kind='mission', subject_id=mid,
                                          as_of_seq=head), actor=actor)
        tx.append(new_event('context_package.created', Ref('context_package', pkg), actor,
                            payload={'subject': {'kind': 'mission', 'id': mid}, 'items': 0},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return pkg


def _plan_of_round(db, actor, mid, round_seq):
    pid = ids.new_id('plan')

    def run(tx, **_):
        tx.insert(entities.Plan(id=pid, mission_id=mid, plan_version=1,
                                round_seq=round_seq, state='PROPOSED'), actor=actor)
        tx.append(new_event('plan.created', Ref('plan', pid), actor,
                            payload={'round_seq': round_seq}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return pid


def _call(db, actor, mid, pkg):
    rd = entities.RouteDecision(
        id=ids.new_id('route_decision'), subject=Ref('archeus_call', ids.new_id('route_decision')),
        purpose='planner', decided_by='router', result='selected', harness_id='fake',
        mission_id=mid, context_package_id=pkg)

    def run(tx, **_):
        tx.insert(rd, actor=actor)
        tx.append(new_event('route.decided', Ref('route_decision', rd.id), actor,
                            payload={'result': 'selected'}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return {'route_decision_id': rd.id, 'attempts': 2, 'account_ref': 'fake:default',
            'usage': None, 'context_package_id': pkg}


def _row(db, cls, entity_id):
    with db.read() as c:
        r = rows.get(c, cls, entity_id)
    return None if r is None else r.entity


def _all(db, cls, **eq):
    with db.read() as c:
        return [r.entity for r in rows.where(c, cls, **eq)]


def _events(db, type_):
    with db.read() as c:
        return [json.loads(p) for (p,) in c.execute(
            'SELECT payload FROM events WHERE type = ? ORDER BY seq', (type_,))]


def planning(policy='ALLOW'):
    ms = commands.Missions(policy=ports.FixedPolicy(policy))
    return PL.Planning(work=W.Work(missions=ms, router=ports.FixedCandidateRouter('fake')))


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _do(db, command, **kw):
    return db.writer.execute(command, dict(kw))


def _task(db, actor, mid):
    pid, tid = ids.new_id('plan'), ids.new_id('task')

    def run(tx, **_):
        tx.insert(entities.Plan(id=pid, mission_id=mid, plan_version=1, state='APPROVED'),
                  actor=actor)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1',
                                title='The first step', kind='code_change', state='RUNNING',
                                max_attempts=3), actor=actor)
        tx.append(new_event('task.created', Ref('task', tid), actor, payload={}))
    db.writer.execute(run, {})
    return tid


def _execution(db, actor, mid, tid, attempt, state, **fields):
    eid = ids.new_id('execution')

    def run(tx, **_):
        tx.insert(entities.Execution(id=eid, task_id=tid, mission_id=mid, state=state,
                                     attempt=attempt, **fields), actor=actor)
        tx.append(new_event('execution.intent', Ref('execution', eid), actor, payload={}))
    db.writer.execute(run, {})
    return eid


def _moved(db, actor, eid, to, reason, frm='RUNNING'):
    def run(tx, **_):
        tx.append(new_event('execution.state_changed', Ref('execution', eid), actor,
                            payload={'from': frm, 'to': to, 'reason': reason}))
    db.writer.execute(run, {})


def _why(db, eid):
    with db.read() as c:
        return live.explain(c, rows.get(c, entities.Execution, eid).entity, None)


# ── planning.py:86-92 — apply inside the replan budget records the next version ─

def test_a_replan_inside_its_budget_records_the_next_version(db):
    """planning.py:86-92 (apply's recorded side) with work.py:161-164 on its false
    branch: a REPLANNING mission with one replan left takes the round's plan as
    version 2, supersedes version 1, and the ALLOW gate approves it."""
    actor = who()
    mid = _seed(db, actor, 'REPLANNING', max_replans=1)
    _plan_of_round(db, actor, mid, 1)
    pkg = _package(db, actor, mid)
    c = _call(db, actor, mid, pkg)
    out = _do(db, planning().apply, actor=actor, mission_id=mid, during='REPLANNING',
              round_seq=5, called=c, proposal=proposal())
    assert out['recorded'] is True and out['plan_id'] is not None
    versions = sorted((p.plan_version, p.state) for p in _all(db, entities.Plan, mission_id=mid))
    assert versions == [(1, 'SUPERSEDED'), (2, 'APPROVED')]
    assert _row(db, entities.Mission, mid).state == 'APPROVED'
    rd = _row(db, entities.RouteDecision, c['route_decision_id'])
    assert (rd.outcome['state'], rd.outcome['plan_id']) == ('ok', out['plan_id'])


# ── planning.py:86-92 — apply over the replan budget records nothing ────────────

def test_a_replan_over_budget_records_no_version_and_the_call_ends_ok_unplanned(db):
    """planning.py:86-92 with work.py:161-164 (`spent is not None: return {'plan_id':
    None, ...}`): a REPLANNING mission with no replan left goes BLOCKED on the
    budget edge; apply writes no version and no task, and the call ends `ok` with
    `plan_id` None and `recorded` False. The version in force is the one that stays."""
    actor = who()
    mid = _seed(db, actor, 'REPLANNING', max_replans=0)
    first = _plan_of_round(db, actor, mid, 1)
    pkg = _package(db, actor, mid)
    c = _call(db, actor, mid, pkg)
    out = _do(db, planning().apply, actor=actor, mission_id=mid, during='REPLANNING',
              round_seq=5, called=c, proposal=proposal())
    assert out['recorded'] is False and out['plan_id'] is None
    assert out['mission']['state'] == 'BLOCKED'
    assert [p.id for p in _all(db, entities.Plan, mission_id=mid)] == [first]
    assert _all(db, entities.Task) == []
    m = _row(db, entities.Mission, mid)
    assert (m.state, m.held_from) == ('BLOCKED', 'REPLANNING')
    rd = _row(db, entities.RouteDecision, c['route_decision_id'])
    assert (rd.outcome['state'], rd.outcome['plan_id']) == ('ok', None)


# ── planning.py:106-108 + 61, 68-69 — a challenge while REASONING blocks, says resume ─

def test_a_challenge_while_reasoning_blocks_the_mission_and_says_to_resume(db):
    """planning.py:106-108 (`if m.state == 'REASONING': self.missions.challenge`) for
    the challenge kind, with planning.py:61 (the challenge head) and planning.py:68-69
    (the REASONING resume line). The T-742 challenge test runs in REPLANNING; this is
    the other half: a challenge in REASONING takes the real challenge_raised edge."""
    actor = who()
    mid = _seed(db, actor, 'REASONING')
    pkg = _package(db, actor, mid)
    c = _call(db, actor, mid, pkg)
    block = {'kind': 'challenge', 'questions': [], 'missing': [],
             'conflicts': [{'ref': {'kind': 'knowledge_item', 'id': 'kni_y'},
                            'why': 'it bypasses the rule'}]}
    out = _do(db, planning().hold, actor=actor, mission_id=mid, during='REASONING',
              round_seq=5, called=c, block=block)
    assert out == {'recorded': False, 'blocked': 'challenge'}
    m = _row(db, entities.Mission, mid)
    assert (m.state, m.held_from) == ('BLOCKED', 'REASONING')
    assert m.planning_blocked['kind'] == 'challenge'
    assert m.planning_blocked['round_seq'] == 5
    (msg,) = _all(db, entities.Message)
    assert msg.text.splitlines() == [
        'Planning "Ship it" goes against what is recorded:',
        '- against knowledge_item kni_y: it bypasses the rule',
        'Reply to this message; nothing is planned until you do. Then resume the mission.']
    rd = _row(db, entities.RouteDecision, c['route_decision_id'])
    assert (rd.outcome['state'], rd.outcome['planned'], rd.outcome['blocked']) == (
        'ok', False, 'challenge')


# ── planning.py:109-110 — a clarification while PLANNING waits in place ──────────

def test_a_clarification_while_planning_waits_in_place_without_the_resume_line(db):
    """planning.py:109-110 (`else: _block(...)`, the branch a PLANNING round takes) with
    planning.py:68-69 on its false side: the mission keeps PLANNING and no held_from,
    the question is posted, and the text does not tell the user to resume a mission
    that was never blocked by an edge."""
    actor = who()
    mid = _seed(db, actor, 'PLANNING')
    pkg = _package(db, actor, mid)
    c = _call(db, actor, mid, pkg)
    out = _do(db, planning().hold, actor=actor, mission_id=mid, during='PLANNING',
              round_seq=5, called=c, block=CLARIFICATION)
    assert out == {'recorded': False, 'blocked': 'clarification'}
    m = _row(db, entities.Mission, mid)
    assert (m.state, m.held_from) == ('PLANNING', None)
    assert m.planning_blocked['kind'] == 'clarification'
    assert m.planning_blocked['round_seq'] == 5
    (msg,) = _all(db, entities.Message)
    assert msg.text.splitlines()[-1] == \
        'Reply to this message; nothing is planned until you do.'
    assert [e['fields'] for e in _events(db, 'mission.updated')] == [['planning_blocked']]
    assert _events(db, 'mission.state_changed') == []


# ── planning.py:123-127 — a denial while PLANNING or REPLANNING waits in place ───

@pytest.mark.parametrize('state', ['PLANNING', 'REPLANNING'])
def test_a_denial_while_planning_or_replanning_waits_in_place_with_no_block_edge(db, state):
    """planning.py:123-127 (deny's recorded side) with authorization.py:472-476 (the
    non-REASONING branch): the denial is recorded and the mission gets the policy
    `planning_blocked` by a field update only. A REASONING mission takes the
    `plan_denied` edge (T-742); a PLANNING or REPLANNING one must not, or the replan
    budget would be bypassed."""
    actor = who()
    mid = _seed(db, actor, state)
    pkg = _package(db, actor, mid)
    c = _call(db, actor, mid, pkg)
    out = _do(db, planning('DENY').deny, actor=actor, mission_id=mid, during=state,
              round_seq=5, called=c, specs=[task()])
    assert out['recorded'] is True and out['planned'] is False and out['policy_decision_id']
    (d,) = _all(db, entities.PolicyDecision)
    assert (d.stage, d.outcome, d.mission_id) == ('plan', 'denied', mid)
    m = _row(db, entities.Mission, mid)
    assert (m.state, m.held_from) == (state, None)
    assert m.planning_blocked['kind'] == 'policy'
    assert m.planning_blocked['policy_decision_id'] == d.id
    assert _events(db, 'mission.state_changed') == []
    assert _all(db, entities.Plan, mission_id=mid) == []
    rd = _row(db, entities.RouteDecision, c['route_decision_id'])
    assert (rd.outcome['state'], rd.outcome['denied'], rd.outcome['planned']) == (
        'ok', d.id, False)


# ── live.py:120-124 — the hand-off sentence counts the chain and names its predecessor ─

def test_a_hand_off_two_places_down_names_its_predecessor_and_counts_the_whole_chain(db):
    """live.py:120-124 (the `'It continues execution %s in a fresh session (hand-off %d
    of its chain)%s.'` sentence) with live.py:45-52 (`chain`) and live.py:55-59 (the
    count and the predecessor's asking). The T-739 file checks the count and the reason
    in `handoff_of`, not the sentence `explain` writes for a chain of two. The third
    execution is told it continues the second, counted as hand-off 2 and given the
    second's last asking; the second says who continues it."""
    actor = who('system')
    mid = _seed(db, actor, 'EXECUTING')
    tid = _task(db, actor, mid)
    first = _execution(db, actor, mid, tid, 1, 'ENDED_HANDOFF')
    second = _execution(db, actor, mid, tid, 2, 'ENDED_HANDOFF', handoff_from=first)
    third = _execution(db, actor, mid, tid, 3, 'RUNNING', handoff_from=second)
    _moved(db, actor, first, 'HANDING_OFF', 'the account ran out of room')
    _moved(db, actor, second, 'HANDING_OFF', 'context pressure 0.80')
    _moved(db, actor, second, 'ENDED_HANDOFF', 'its checkpoint was written')
    assert ('It continues execution %s in a fresh session (hand-off 2 of its chain): '
            'context pressure 0.80.' % second) in _why(db, third)
    assert ('It continues execution %s in a fresh session (hand-off 1 of its chain): '
            'the account ran out of room.' % first) in _why(db, second)
    assert 'Continued by execution %s.' % third in _why(db, second)
