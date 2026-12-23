"""What waits on the user (p16-design-gate §6.3, D3): a read over rows, never
a store of its own. Each item names the row that makes it (its kind and ref),
the state that row is in, and the row's own reason; the order is fixed — kind,
then oldest first — and nothing is scored. Whether an approval can be decided
now is P9's `approval_view`, reused, not re-judged here.

Also the mission timeline (D5): the events of a mission's own rows."""

import json

from ...infra.db import rows
from ...infra.db.writer import NotFound
from ...infra.eventlog import outbox
from ..domain import entities
from .commands import active_plan, cancelled_tasks
from .queries import _homes, approval_view
from .public import public_event, system_value

#: The kinds, in the order they are listed.
KINDS = ('approval', 'verification', 'mission', 'knowledge', 'drift', 'automation', 'account')
#: how the reason of a pause by the hook's denial limit starts (executions._denied): the
#: mission's last move is the only record of why it is held, so it is told apart by this
DENIAL_PAUSE = 'stopped after repeated refusals: '
#: the reasons of the two blocks a stop makes (executions), told apart the same way
STOPPED_BY_USER, ESTOPPED = 'stopped by the user', 'emergency stop'
STOPS = {STOPPED_BY_USER: ('stopped', 'You stopped this mission. Resume it to give the work '
                                     'out again, or cancel it.'),
         ESTOPPED: ('estopped', 'The emergency stop stopped this mission. Re-arm, then resume '
                                'it, or cancel it.')}
#: Account health that waits on the user, with its reason code (P21 D12, K7):
#: signing in again, and the three a provider or the breaker put it in
ACCOUNT = (('UNAUTHENTICATED', 'reauth'), ('LIMITED', 'limited'), ('DEGRADED', 'degraded'),
           ('OPEN', 'open'))


def _body(text):
    """The route row's JSON as a dict, or None when the column is not readable JSON:
    the same fail-closed answer the `'null'` body gets (T-736 pin, tests/v1/unit/
    test_gaps_core_application_attention.py:415). A body that is not an object is not
    a route either, which is what the `.get` below was already assuming. A body
    nested so deep the parser gives up raises `RecursionError`, not a
    `ValueError` (T-3409), and is answered the same way."""
    try:
        value = json.loads(text)
    except (ValueError, TypeError, RecursionError):      # JSONDecodeError is a ValueError
        return None
    return value if isinstance(value, dict) else None


def _no_resource(conn, mission_id):
    """The route that left this BLOCKED mission with no eligible resource (P10:
    routing blocks the task and its mission), or None. Every BLOCKED task must
    have a last route that blocked: one task stopped for another reason means
    the mission is not waiting on a resource alone."""
    found = None
    for t in rows.where(conn, entities.Task, mission_id=mission_id, **{'state': 'BLOCKED'}):
        last = conn.execute('SELECT body FROM route_decisions WHERE task_id = ? '
                            'ORDER BY created_at DESC, rowid DESC LIMIT 1',
                            (t.entity.id,)).fetchone()
        route = _body(last[0]) if last else None
        if not route or route.get('result') != 'blocked':
            return None
        found = found or route
    return found


def _all_cancelled(conn, mission_id):
    plan = active_plan(conn, mission_id)
    work = plan and [t.entity for t in rows.where(conn, entities.Task, plan_id=plan.entity.id)
                     if t.entity.kind != 'human']
    return bool(work) and all(t.state == 'CANCELLED' for t in work)


def _last_reason(conn, mission_id):
    """The reason recorded with the mission's last move."""
    last = conn.execute("SELECT payload FROM events WHERE subject_kind = 'mission' AND "
                        "subject_id = ? AND type = 'mission.state_changed' "
                        "ORDER BY seq DESC LIMIT 1", (mission_id,)).fetchone()
    return (_body(last[0]) or {}).get('reason') if last else None


def _denial_pause(conn, mission_id):
    """Why the denial limit paused this PAUSED mission, or None: its last move says so."""
    said = _last_reason(conn, mission_id)
    return said if isinstance(said, str) and said.startswith(DENIAL_PAUSE) else None


def _review_wait(conn, mission_id):
    """(reason code, reason) of a REVIEWING mission that waits on the person for more than
    the verdict: cancelled tasks (Q438), objections none of which was confirmed (Q433), or
    a model review that is no longer bought (Q445)."""
    plan = active_plan(conn, mission_id)
    if plan is None:
        return None
    done = rows.where(conn, entities.Review, plan_id=plan.entity.id)
    last = done[-1].entity if done else None
    if last is not None and last.state == 'ACCEPTED' and last.principal_id is not None:
        return None                             # accepted; a hand-back waiver is what is left
    gone = cancelled_tasks(conn, plan.entity.id)
    if gone:
        return 'cancelled_tasks', ('Cancelled and not done: %s. Accept the result without them, '
                                   'request changes, or reject.'
                                   % ', '.join('%s (%s)' % (t.title, t.key) for t in gone))
    if last is None:
        from .verification import review_stopped    # verification imports this, via executions
        why = review_stopped(conn, mission_id, plan)
        if why:
            return 'review_stopped', why + ' Accept the result, request changes, or reject.'
    if last is not None and last.state == 'REJECTED':
        return 'review_rejected', ('The review rejected the result. On the Evidence tab, accept '
                                   'it anyway or request changes.')
    if last is not None and last.state == 'CHANGES_REQUESTED' and last.dropped:
        return 'objections_unconfirmed', ('None of the reviewer\'s objections was confirmed. '
                                          'Accept the result, request changes, or reject.')
    return None


def _mission_of_task(conn, task_id):
    t = rows.get(conn, entities.Task, task_id)
    return t.entity.mission_id if t else None


def _project(conn, mission_id):
    m = mission_id and rows.get(conn, entities.Mission, mission_id)
    return m.entity.project_id if m else None


def _item(kind, ref_kind, row, state, reason_code, reason=None, mission_id=None,
          project_id=None, **extra):
    return dict({'kind': kind, 'ref': {'kind': ref_kind, 'id': row.entity.id},
                 'state': state, 'reason_code': reason_code, 'reason': reason,
                 'mission_id': mission_id, 'project_id': project_id,
                 'since': row.updated_at}, **extra)


def attention(conn, now=None, *, homes=None):
    from .verification import asked     # verification imports executions, which imports this
    homes = _homes(conn, homes)
    items = []
    for r in rows.where(conn, entities.Approval, **{'state': 'PENDING'}):
        a = approval_view(conn, r, now, homes=homes)
        items.append(_item('approval', 'approval', r, 'PENDING', r.entity.kind,
                           a['eligible_why'], r.entity.mission_id,
                           _project(conn, r.entity.mission_id),
                           eligible=a['eligible'], expires_at=r.entity.expires_at,
                           step_up=bool(r.entity.step_up)))
    for state in ('AWAITING_HUMAN', 'ERROR'):
        for r in rows.where(conn, entities.Verification, **{'state': state}):
            v = r.entity
            if state == 'ERROR' and not v.holds_mission:
                continue                # an ERROR retried by Core waits on nobody
            mid = v.subject.id if v.subject.kind == 'mission' else _mission_of_task(conn, v.subject.id)
            said = v.error if state == 'ERROR' else asked(v.criteria)
            items.append(_item('verification', 'verification', r, state,
                               'acceptance' if state == 'AWAITING_HUMAN' else 'verifier_error',
                               system_value(said, homes) if said else None,
                               mid, _project(conn, mid)))
    # a terminal mission matches neither branch below: skip its decode
    for r in rows.where_not(conn, entities.Mission, 'state',
                            ('COMPLETED', 'CANCELLED', 'FAILED')):
        pb, m = r.entity.planning_blocked, r.entity
        # a planning round that asked a question or was denied waits for the user,
        # in BLOCKED or in place in PLANNING/REPLANNING (P8 D6, P9)
        if pb and m.state not in ('COMPLETED', 'CANCELLED', 'FAILED'):
            asked = system_value('; '.join(pb.get('questions') or ()), homes) or None
            items.append(_item('mission', 'mission', r, m.state, pb.get('kind') or 'blocked',
                               asked, m.id, m.project_id))
        elif m.state == 'REVIEWING':
            wait = _review_wait(conn, m.id)
            if wait:
                items.append(_item('mission', 'mission', r, m.state, wait[0],
                                   system_value(wait[1], homes), m.id, m.project_id))
        elif m.state == 'BLOCKED' and m.held_from == 'EXECUTING':
            if _all_cancelled(conn, m.id):
                items.append(_item('mission', 'mission', r, m.state, 'all_cancelled',
                                   'Every task was cancelled, so there is no result. Cancel the '
                                   'mission.', m.id, m.project_id))
                continue
            route = _no_resource(conn, m.id)
            if route:
                said = route.get('explanation')
                items.append(_item('mission', 'mission', r, m.state, 'no_resource',
                                   system_value(said, homes) if said else None, m.id,
                                   m.project_id,
                                   unblock_at=route.get('unblock_at')))
            elif (cancelled_tasks(conn, active_plan(conn, m.id).entity.id)
                  and not any(a.entity.state == 'PENDING' for a in rows.where(
                      conn, entities.Approval, mission_id=m.id))):
                # Q444: cancelling the task it waited on leaves nothing else to say so
                items.append(_item('mission', 'mission', r, m.state, 'task_cancelled',
                                   'A task was cancelled and the mission is still blocked. '
                                   'Resume it to go on without that task, or cancel the '
                                   'mission.', m.id, m.project_id))
            else:
                # a stop of its one execution names that execution before the same words
                said = str(_last_reason(conn, m.id))
                stop = next((v for k, v in STOPS.items() if said.endswith(k)), None)
                if stop:
                    items.append(_item('mission', 'mission', r, m.state, stop[0], stop[1],
                                       m.id, m.project_id))
        elif m.state == 'BLOCKED' and m.held_from == 'REPLANNING':
            # its one way in without a question is the spent budget (guards)
            items.append(_item('mission', 'mission', r, m.state, 'replans_spent',
                               'No replan is left. Resume it to start over from understanding, '
                               'or cancel it.', m.id, m.project_id))
        elif m.state == 'PAUSED':
            said = _denial_pause(conn, m.id)
            if said:                     # resume after changing a rule, or cancel
                items.append(_item('mission', 'mission', r, m.state, 'denial_limit',
                                   system_value(said, homes), m.id, m.project_id))
    for r in rows.where(conn, entities.KnowledgeItem, **{'state': 'CANDIDATE'}):
        items.append(_item('knowledge', 'knowledge_item', r, 'CANDIDATE', r.entity.type,
                           r.entity.title, project_id=r.entity.project_id))
    for r in rows.where(conn, entities.Repository,
                        **{'architecture_state': 'DRIFTED'}):
        items.append(_item('drift', 'repository', r, 'DRIFTED', 'drifted',
                           system_value(r.entity.path, homes),
                           project_id=r.entity.project_id))
    for r in rows.where(conn, entities.Automation, **{'state': 'SUSPENDED'}):
        items.append(_item('automation', 'automation', r, 'SUSPENDED', 'suspended',
                           r.entity.name, project_id=r.entity.project_id))
    for health, code in ACCOUNT:
        for r in rows.where(conn, entities.Account, health=health):
            items.append(_item('account', 'account', r, health, code, r.entity.label,
                               **({'until': r.entity.limited_until} if health == 'LIMITED'
                                  else {})))
    order = {k: i for i, k in enumerate(KINDS)}
    items.sort(key=lambda i: (order[i['kind']], i['since'], i['ref']['id']))
    return {'items': items, 'count': len(items)}


# ── the mission timeline (D5) ──

#: The rows of a mission whose events are its history, by the column that
#: names the mission; verifications name a plan instead.
_OWN = (('plan', entities.Plan), ('task', entities.Task), ('execution', entities.Execution),
        ('approval', entities.Approval), ('review', entities.Review),
        ('session', entities.Session), ('checkpoint', entities.Checkpoint))
MAX_TIMELINE = 100


def timeline(conn, mission_id, before=None, limit=50, *, homes=None):
    """The newest *limit* events (before seq *before*) whose subject is the
    mission or one of its own rows — never another mission's."""
    if rows.get(conn, entities.Mission, mission_id) is None:
        raise NotFound(mission_id)
    subjects = {'mission': [mission_id]}
    for kind, cls in _OWN:
        subjects[kind] = [r.entity.id for r in rows.where(conn, cls, mission_id=mission_id)]
    subjects['verification'] = [r.entity.id for p in subjects['plan']
                                for r in rows.where(conn, entities.Verification, plan_id=p)]
    seqs = []
    for kind, ids in subjects.items():
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            sql = ('SELECT seq FROM events WHERE subject_kind = ? AND subject_id IN (%s)'
                   % ','.join('?' * len(chunk)))
            args = [kind, *chunk]
            if before is not None:
                sql += ' AND seq < ?'
                args.append(before)
            sql += ' ORDER BY seq DESC LIMIT ?'
            args.append(limit)
            seqs += [r['seq'] for r in conn.execute(sql, args)]
    seqs = sorted(set(seqs), reverse=True)[:limit]
    if not seqs:
        return {'mission_id': mission_id, 'events': [], 'next_before': None}
    got = []
    for i in range(0, len(seqs), 500):      # chunked like the scan: SQLite caps bound values
        part = seqs[i:i + 500]
        got += conn.execute('SELECT * FROM events WHERE seq IN (%s)' % ','.join('?' * len(part)),
                            part)
    got.sort(key=lambda r: -r['seq'])
    shown = _homes(conn, homes)
    events = [public_event(outbox.decode(r).to_envelope(), shown) for r in got]
    return {'mission_id': mission_id, 'events': events,
            'next_before': events[-1]['seq'] if len(events) == limit else None}
