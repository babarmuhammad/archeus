"""Commands: `command(tx, **kwargs) -> response`, run by the writer.

Each writes its rows and the events recording them through the `Tx` it is
given, so both commit together. The response is what the API will return for
the command: the new version and the resulting event seq (api-and-realtime §1).

Commands that need a port (policy, the guard snapshot) are methods of an
object built with those ports — `Missions(policy=...)` — so the writer still
runs `command(tx, **kwargs)` with JSON arguments, and later phases swap a
stub port without touching a caller.
"""

import hashlib
import hmac
import json
import logging
import secrets
from dataclasses import replace

from ...infra.db import rows
from ..context import assemble as context
from ..domain import entities, guards, ids, states
from ..domain.events import new_event
from ..domain.values import Ref
from . import authorization, grammar, lifecycle
from .public import public_context

log = logging.getLogger('archeus.core')


def register_principal(tx, *, kind, scopes=()):
    """A new actor, which is its own actor on its `principal.created` event.

    P2 BOOTSTRAP, not the security model: the only caller is the in-process
    client registering itself on first use, so persistence can run before any
    auth exists. Nothing here checks who may register a principal or with which
    scopes — that belongs to the auth layer (P3.5 local bootstrap, pairing) and
    policy (P9), which will gate this command rather than trust its caller."""
    p = entities.Principal(id=ids.new_id('principal'), kind=kind, scopes=tuple(scopes))
    actor = Ref(kind, p.id)
    tx.insert(p, actor=actor)
    e = tx.append(new_event('principal.created', Ref('principal', p.id), actor,
                            payload={'kind': kind, 'scopes': list(p.scopes)}))
    return {'id': p.id, 'version': 1, 'seq': e.seq}


def record_context_package(tx, *, actor, subject_kind, subject_id, query=None):
    """Assemble a context package from this transaction's own snapshot and
    record it: the one place a ContextPackage is built (P5). A mission's
    `context_ready` move records one for the mission; a knowledge pass records
    one for the project it reads, so every item it produces can cite it (P6)."""
    from . import resources
    homes = resources.bound_homes(tx.conn, tx.live)
    body = public_context(context.assemble(tx.conn, subject_kind, subject_id, query=query,
                                           homes=homes), homes)
    pkg = entities.ContextPackage(id=ids.new_id('context_package'), **body)
    tx.insert(pkg, actor=actor)
    tx.append(new_event('context_package.created', Ref('context_package', pkg.id), actor,
                        payload={'subject': {'kind': subject_kind, 'id': subject_id},
                                 'items': len(pkg.items),
                                 'used_tokens': pkg.budget['used_tokens']},
                        workspace=pkg.workspace_id, project=pkg.project_id))
    return pkg

def resumable(conn):
    """(the newest PauseBatch's id or None, the missions it still holds): those
    PAUSED with its `pause_batch_id`, in the order it paused them. What Resume
    all resumes, and what /v1/status reports it would: one rule for both."""
    last = conn.execute('SELECT * FROM %s ORDER BY rowid DESC LIMIT 1'
                        % rows.table(entities.PauseBatch)).fetchone()
    if last is None:
        return None, []
    b = rows.decode(entities.PauseBatch, last).entity
    held = []
    for mid in b.mission_ids:
        m = rows.get(conn, entities.Mission, mid)
        if m is not None and m.entity.state == 'PAUSED' and m.entity.pause_batch_id == b.id:
            held.append(mid)
    return b.id, held


#: how many of the newest live missions a new title is compared with
TWIN_WINDOW = 25


def _live_titles(conn):
    """(id, title) of the newest live missions; an unreadable row is left out, being no
    reason to refuse a new mission."""
    # ponytail: a window and no entities, because this runs inside the writer for every
    # mission made and only feeds a warning; an indexed title key if it must be complete
    done = sorted(states.terminal('mission'))
    out = []
    for mid, body in conn.execute(
            'SELECT id, body FROM %s WHERE state NOT IN (%s) ORDER BY rowid DESC LIMIT ?'
            % (rows.table(entities.Mission), ', '.join('?' for _ in done)),
            (*done, TWIN_WINDOW)):
        try:
            title = json.loads(body)['title']
        except (ValueError, KeyError, TypeError):
            continue
        if isinstance(title, str):
            out.append((mid, title))
    return out


def insert_mission(tx, m, actor):
    """(mission, row). The one place a new mission is stored, so every creator takes
    its project's resource preferences here (ADR-0041 §4): copied, so a later change
    of the project's does not reach it, and each entry marked `from_project`."""
    got = m.project_id and tx.get(entities.Project, m.project_id).entity.resource_preferences
    if got:
        marks = [{'key': k, 'id': i} for k, v in got.items()
                 for i in (v if isinstance(v, (list, tuple)) else (v,))]
        m = replace(m, resource_preferences=dict(got, from_project=marks))
    return m, tx.insert(m, actor=actor)


def create_mission(tx, *, actor, title, objective, project_id=None,
                   workspace_id=ids.GLOBAL_WORKSPACE, success_criteria=(), max_replans=2,
                   origin='api', origin_ref=None, cause=(), from_session=None):
    """A mission in CREATED. `origin`/`origin_ref`/`cause` are for Core's own
    callers (an automation run, P14, a chat message's mission): the API default is
    `api`, so only a chat-made mission is `conversation` (T-150 (a))."""
    if project_id is not None and tx.get(entities.Project, project_id) is None:
        raise lifecycle.NotFound(project_id)     # a mission names a registered project (P4)
    m = entities.Mission(id=ids.new_id('mission'), workspace_id=workspace_id,
                         project_id=project_id, title=title, objective=objective,
                         success_criteria=tuple(dict(c) for c in success_criteria),
                         max_replans=max_replans, origin=origin, origin_ref=origin_ref)
    folded = grammar.key(title)
    twins = [mid for mid, other in _live_titles(tx.conn) if grammar.key(other) == folded]
    # fyq1611 F7: the chat grammar cannot tell these apart; not refused. Said once, when a
    # title first collides: an automation makes the same title every run, and a log line
    # costs this transaction a file write
    if len(twins) == 1:
        log.warning('mission %s title %r folds to the same key as live mission %s',
                    m.id, title, twins[0])
    m, row = insert_mission(tx, m, actor)
    e = tx.append(new_event('mission.created', Ref('mission', m.id), actor,
                            payload={'title': title}, workspace=workspace_id,
                            project=project_id, cause_chain=cause))
    version = row.version
    if from_session:
        # in this transaction: the engine starts a new mission by itself
        from . import resources                 # resources imports from here
        prefs = dict(m.resource_preferences or {}, session_policy='from_session',
                     from_session=from_session)
        if 'from_project' in prefs:
            prefs['from_project'] = [d for d in prefs['from_project']
                                     if d['key'] != 'session_policy']
        version = resources.set_mission_resources(tx, actor=actor, mission_id=m.id,
                                                  preferences=prefs)['version']
    return {'id': m.id, 'state': m.state, 'version': version, 'seq': e.seq}


# ── devices and their tokens (P3.5b local auth) ──────────────────────────

#: pbkdf2 work for a step-up PIN at rest (p15-design-gate D19).
PIN_ITERATIONS = 200_000
PIN_MAX_ITERATIONS = 9_999_999     # the largest count entities.Device.pin_hash accepts (seven digits)


def hash_pin(pin):
    """The at-rest record of a step-up PIN. Run on an HTTP thread, never in a
    command: the writer only ever receives the record."""
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac('sha256', pin.encode('utf-8'), salt, PIN_ITERATIONS)
    return 'pbkdf2_sha256$%d$%s$%s' % (PIN_ITERATIONS, salt.hex(), h.hex())


def pin_matches(record, pin):
    """True when *pin* is the PIN *record* was made from (compared as bytes)."""
    if not (isinstance(record, str) and record.startswith('pbkdf2_sha256$')
            and isinstance(pin, str) and pin):
        return False
    try:
        pin_bytes = pin.encode('utf-8')     # the codec hash_pin uses: a PIN it refuses never matches
    except UnicodeEncodeError:
        return False
    try:
        _algo, n, salt, want = record.split('$')
        # the entity's bound, checked before the KDF runs; a count past 18 digits is refused
        # before int() sees it
        if not (n.isdigit() and len(n) <= 18 and 0 < int(n) <= PIN_MAX_ITERATIONS):
            return False
        got = hashlib.pbkdf2_hmac('sha256', pin_bytes, bytes.fromhex(salt), int(n)).hex()
        return hmac.compare_digest(got.encode('ascii'), want.encode('ascii'))
    except ValueError:         # not a record hash_pin wrote: a mismatch, never a crash
        return False


def register_device(tx, *, actor, name, platform, token_hash, scopes, expires_at=None,
                    origin='local', client_type=None, host_label=None, pin_hash=None,
                    supersede=None, minted_by_device=None):
    """A client with its first credential, in one transaction: a `user_device`
    principal holding *scopes*, its client row (entity `Device`, PAIRING ->
    ACTIVE by `code_redeemed`) and the `tokens` row. Only the token's sha256
    arrives here: the token itself never enters a command, its arguments or its
    response; likewise only a PIN's pbkdf2 record (P15). *actor* is who vouched
    for the client (Core's system principal for the local token, the minting
    client for a launch code, the starting client for a pairing). Deciding who
    may do that is the caller's (a route scope); nothing here checks it.

    *supersede* (p20-design-gate D1): the slot this client takes alone. Every
    ACTIVE client holding the same slot is revoked in this transaction, so a
    crashed shell's credential dies at the next launch; a client redeemed
    without a slot is never touched.

    *minted_by_device* is the client whose launch or pairing code this redeems: it
    must still be ACTIVE in this transaction, so a revoke that lands after the
    route looked cannot be outrun by a redeem already on its way."""
    if minted_by_device is not None:
        minter = tx.get(entities.Device, minted_by_device)
        if minter is None or minter.entity.state != 'ACTIVE':
            raise lifecycle.NotFound(minted_by_device)
    if not (isinstance(token_hash, str) and entities._HEX64.fullmatch(token_hash)):
        raise ValueError('token_hash is a sha256 hex digest')
    if supersede is not None:
        for r in tx.where(entities.Device):
            if r.entity.supersede == supersede and r.entity.state == 'ACTIVE':
                revoke_device(tx, actor=actor, device_id=r.entity.id,
                              reason='superseded by a new %s' % supersede)
    p = entities.Principal(id=ids.new_id('principal'), kind='user_device', scopes=tuple(scopes))
    tx.insert(p, actor=actor)
    tx.append(new_event('principal.created', Ref('principal', p.id), actor,
                        payload={'kind': p.kind, 'scopes': list(p.scopes)}))
    d = entities.Device(id=ids.new_id('device'), principal_id=p.id, name=name, platform=platform,
                        origin=origin, host_label=host_label, pin_hash=pin_hash,
                        supersede=supersede,
                        client_type=client_type or ('cli' if platform == 'tui' else 'spa'))
    tx.insert(d, actor=actor)
    row, e = lifecycle.fire(tx, entities.Device, d.id, 'code_redeemed', actor=actor,
                            reason='a %s device was issued its token' % platform)
    tx.insert_token(token_hash=token_hash, kind='device', principal_id=p.id, scopes=p.scopes,
                    actor=actor, expires_at=expires_at, device_id=d.id)
    return {'device_id': d.id, 'principal_id': p.id, 'state': row.entity.state,
            'version': row.version, 'seq': e.seq}


def revoke_device(tx, *, actor, device_id, reason='revoked on request'):
    """ACTIVE -> REVOKED, and every token of its principal revoked with it."""
    row, e = lifecycle.fire(tx, entities.Device, device_id, 'revoke', actor=actor, reason=reason)
    tx.revoke_tokens(row.entity.principal_id)
    return _result(row, [e])


def record_connection(tx, *, actor, device_id, connection_id, opened, reason=None):
    """The durable trace of presence (p15-design-gate §5, D4): the client went
    from no event stream to one (`device.stream_opened`) or from one to none
    (`device.stream_closed`, with why). A fact about transport, written for the
    audit trail; nothing reads it to decide anything, and it moves no entity."""
    if tx.get(entities.Device, device_id) is None:
        raise lifecycle.NotFound(device_id)
    payload = {'connection_id': connection_id}
    if not opened:
        payload['reason'] = reason
    e = tx.append(new_event('device.stream_opened' if opened else 'device.stream_closed',
                            Ref('device', device_id), actor, payload=payload))
    return {'seq': e.seq}


def record_step_up_lockout(tx, *, actor, device_id, attempts, wait_s, ends_at):
    """The durable record of a step-up lockout (A-PIN-1206e): the device, the wrong
    proofs that started it, the wait and when it ends. Never the PIN or a proof."""
    device = tx.get(entities.Device, device_id)
    if device is None:
        raise lifecycle.NotFound(device_id)
    # the owed row is flushed by whichever device's request runs next: the lockout is
    # recorded as the locked device's own principal, never the flushing caller's
    e = tx.append(new_event('device.step_up_locked', Ref('device', device_id),
                            Ref('user_device', device.entity.principal_id),
                            payload={'attempts': attempts, 'wait_s': wait_s, 'ends_at': ends_at}))
    return {'seq': e.seq}


# ── mission lifecycle (state-machines §2) ──────────────────────────────────

#: The cost band a plan may reach and still be approved without asking, unless
#: the mission's resource preferences say otherwise (P10, resource-router §3
#: `max_cost_band`; set only by a user device).
AUTO_APPROVE_CEILING = 'medium'


def auto_approve_ceiling(mission):
    return (mission.resource_preferences or {}).get('max_cost_band') or AUTO_APPROVE_CEILING


def active_plan(conn, mission_id):
    """The plan in force: the mission's highest `plan_version` (a replan is a
    new row, never an edit), or None before the first proposal. *conn* is a
    transaction's or a read snapshot's connection."""
    plans = rows.where(conn, entities.Plan, mission_id=mission_id)
    return max(plans, key=lambda r: r.entity.plan_version, default=None)


def persisted_facts(tx, row):
    """The guard snapshot from what the database holds (P3.5): the active
    plan's tasks with their attempt counts, the mission's success criteria with
    the latest verification of each UNDER THAT PLAN AT THE MISSION BRANCH'S
    RECORDED HEAD (P13 D10: one of another revision is stale), and whether the
    plan's cost band is under the ceiling. Whatever is missing stays unknown, so
    the guards that need it refuse: fail closed, never a vacuous pass."""
    m = row.entity
    plan = active_plan(tx.conn, m.id)
    checked = {}
    if plan is not None:
        for v in tx.where(entities.Verification, plan_id=plan.entity.id):
            if (v.entity.subject == Ref('mission', m.id)
                    and v.entity.revision == m.integration_head):
                checked[v.entity.criterion] = v.entity.state     # oldest first: latest wins
    criteria = tuple(guards.CriterionFact(c['check'], checked.get(i))
                     for i, c in enumerate(m.success_criteria))
    if plan is None:
        return guards.MissionFacts(criteria=criteria)
    tasks = tuple(
        guards.TaskFact(t.key, t.kind, t.state, t.action_classes,
                        attempts=len(tx.where(entities.Execution, task_id=t.id)),
                        max_attempts=t.max_attempts, failure_class=t.failure_class,
                        integration=t.integration_state)
        for t in (r.entity for r in tx.where(entities.Task, plan_id=plan.entity.id)))
    band = plan.entity.estimated_cost
    reviews = tx.where(entities.Review, plan_id=plan.entity.id)
    return guards.MissionFacts(
        plan_version=plan.entity.plan_version, tasks=tasks, criteria=criteria,
        explicit_plan_approval=authorization.asks_before_start(tx.conn, m),
        review=reviews[-1].entity.state if reviews else None,
        review_by_user=bool(reviews) and reviews[-1].entity.principal_id is not None,
        handback_open=open_handbacks(tx.conn, plan.entity.id),
        cost_within_ceiling=None if band is None else (
            entities.COST_BANDS.index(band)
            <= entities.COST_BANDS.index(auto_approve_ceiling(m))))


def cancelled_tasks(conn, plan_id):
    """Q438: the plan's cancelled tasks, by key. A result without them is the person's to accept."""
    return sorted((t.entity for t in rows.where(conn, entities.Task, plan_id=plan_id)
                   if t.entity.state == 'CANCELLED'), key=lambda t: t.key)


def open_handbacks(conn, plan_id):
    """Q321: (execution id, report_status) of the plan's ended executions whose hand-back is
    incomplete and unwaived. The accept guard refuses while there are any."""
    return tuple(
        (x.id, x.report_status)
        for t in rows.where(conn, entities.Task, plan_id=plan_id)
        for x in (r.entity for r in rows.where(conn, entities.Execution, task_id=t.entity.id))
        if x.report_status is not None and x.handback_waiver is None)


#: `advance`: the exits each decision point tries, in this order; the first
#: that may be taken is taken (state-machines §2, "Orchestration").
DECISIONS = {
    'PLANNING': ('plan_auto_approved', 'plan_needs_approval'),
    'REPLANNING': ('replan_budget_exhausted', 'plan_auto_approved', 'plan_needs_approval'),
    'EXECUTING': ('unrecoverable', 'task_failed_retryable', 'all_tasks_done'),
    'VERIFYING': ('verification_failed', 'awaiting_human_acceptance', 'verified'),
}
#: `resume` goes back to execution only from where an approved plan was in
#: force; from anywhere else the mission starts over from understanding.
PLAN_IN_FORCE = guards.PLAN_IN_FORCE
#: Entering one of these records `Mission.held_from`, which `resume` reads.
HOLDS = ('BLOCKED', 'PAUSED')
#: Taking one of these records `Mission.decided_plan_version`, which both read.
PLAN_DECISIONS = ('plan_auto_approved', 'plan_needs_approval')


def _record_hold(row, to):
    """Set on the way into a hold, cleared on the way out of RESUMED, so the
    value is only ever about the hold the mission is in now; and the Pause all
    that paused it is forgotten the moment it leaves PAUSED by any edge, so
    Resume all can only ever resume what that batch still holds."""
    out = {}
    if to in HOLDS:
        out['held_from'] = row.entity.state
    elif row.entity.state == 'RESUMED':
        out['held_from'] = None
    if row.entity.state == 'PAUSED' and row.entity.pause_batch_id is not None:
        out['pause_batch_id'] = None
    return out or None


def _result(row, events=(), considered=None):
    out = {'id': row.entity.id, 'state': row.entity.state, 'version': row.version,
           'changed': bool(events), 'seq': events[-1].seq if events else None,
           'transitions': [{'from': e.payload['from'], 'to': e.payload['to'],
                            'trigger': e.payload['trigger'], 'seq': e.seq} for e in events]}
    if considered is not None:
        out['considered'] = considered
    return out


class Missions:
    """Mission actions. Each method is a writer command.

    `policy` is the Policy port (P1 stub until P9); `facts(tx, row)` returns
    the guard snapshot without its policy part, which is added here — the one
    place a mission guard's inputs meet the Policy port."""

    def __init__(self, *, policy, facts=None):
        self.policy = policy
        self.facts = facts or persisted_facts

    def snapshot(self, tx, row, actor=None, declared=False):
        """The facts plus the policy decisions for them. The acting principal
        is passed to the Policy port as context — deciding what it may do is
        the port's job (P9), never this layer's. `declared` marks an explicit
        request (not the engine's `advance`), which is all `unrecoverable`
        reads of the actor.

        P9: every task is judged on its declared and implied items, in the
        context `authorization.context` gathers from this transaction; the
        evaluations ride on the facts (`evaluated`), so what a plan decision
        records is exactly what its guard judged; `plan_approval` is the state
        of the approval of exactly the plan in force (hash recomputed)."""
        f = self.facts(tx, row)
        m = row.entity
        prow = active_plan(tx.conn, m.id)
        plan = None if prow is None else prow.entity
        by_key = ({} if plan is None else
                  {t.entity.key: t.entity for t in tx.where(entities.Task, plan_id=plan.id)})
        evaluated = []
        for tf in f.tasks:
            t = by_key.get(tf.key)
            got, _ctx = authorization.evaluate_task(
                self.policy, tx.conn, m, tf.key, tf.action_classes, now=tx.now, task=t,
                capabilities=() if t is None else t.capabilities_required,
                touches=() if t is None else t.touches, actor=actor, plan=plan)
            evaluated += got
        decided = tuple((r['task'], r['class'], r['decision']) for r in evaluated)
        approval = (f.plan_approval if f.plan_approval is not None
                    else authorization.plan_approval_state(tx.conn, plan))
        return replace(f, policy=decided, evaluated=tuple(evaluated), plan_approval=approval,
                       declared_by=actor.kind if declared and actor is not None else None)

    def _fire(self, tx, mission_id, trigger, *, actor, reason, expected_version=None,
              facts=None, extra=None):
        """The ONE place a mission moves (a scan in test_skeleton keeps it so):
        every mission transition records `held_from` and `decided_plan_version`
        here, so no path can take a plan decision without recording it."""
        given = facts or (lambda row: self.snapshot(tx, row, actor, declared=True))
        judged = []

        def facts_of(row):          # gathered by the guard, after the version check
            judged.append(given(row) if callable(given) else given)
            return judged[-1]

        def fields(row, to):
            out = dict(extra or {}, **(_record_hold(row, to) or {}))
            if trigger in PLAN_DECISIONS:   # the plan the guard judged is the one decided
                out['decided_plan_version'] = judged[-1].plan_version
            return out or None
        moved = lifecycle.fire(
            tx, entities.Mission, mission_id, trigger, actor=actor, reason=reason,
            expected_version=expected_version, fields=fields, facts=facts_of)
        if judged and trigger in PLAN_DECISIONS:
            # P9 (§12.1): the evaluation this guard judged is the one recorded
            authorization.record_plan_decision(tx, actor=actor, mission=moved[0].entity,
                                               trigger=trigger, facts=judged[-1])
        elif judged and trigger == 'unrecoverable':
            authorization.record_unrecoverable(tx, actor=actor, mission=moved[0].entity,
                                               facts=judged[-1])
        return moved

    # ── actions ──

    def fire(self, tx, *, actor, mission_id, trigger, reason, expected_version=None):
        """Any mission trigger, by name: what the engine and later phases use.
        A guarded trigger is judged with the actor as the declaring party (a
        user device firing `unrecoverable` declares the failure)."""
        row, e = self._fire(tx, mission_id, trigger, actor=actor, reason=reason,
                            expected_version=expected_version)
        return _result(row, [e])

    def context_ready(self, tx, *, actor, mission_id, expected_version=None):
        """CONTEXT_GATHERING -> REASONING with the mission's context package
        (P5). Assembled from this transaction's own snapshot, so the package
        says exactly what the rows said when it was recorded; inserted once and
        never edited; linked from the mission in the same move."""
        pkg = record_context_package(tx, actor=actor, subject_kind='mission',
                                     subject_id=mission_id)
        row, e = self._fire(tx, mission_id, 'context_ready', actor=actor,
                            reason='context package %s assembled (%d items)' % (
                                pkg.id, len(pkg.items)),
                            expected_version=expected_version,
                            extra={'context_package_id': pkg.id})
        return dict(_result(row, [e]), context_package_id=pkg.id)

    def understand(self, tx, *, actor, mission_id, expected_version=None):
        """UNDERSTANDING -> CONTEXT_GATHERING (P7). A mission is created only
        once its intent is understood (the intent pipeline asks first when it is
        not), so this records where the understanding came from: the message
        and intent it was read from, the idea it was promoted from, or the
        explicit title and objective it was created with. No clarification step
        is taken here (p7-design-gate §6)."""
        m = lifecycle.load(tx, entities.Mission, mission_id).entity
        read = []
        if m.origin == 'conversation' and m.origin_ref:
            read = [r.entity for r in tx.where(entities.Intent, message_id=m.origin_ref)]
        if read:
            why = 'understood from message %s (intent %s, read by the %s)' % (
                m.origin_ref, read[0].id, read[0].via)
        elif m.origin == 'idea' and m.origin_ref:
            why = 'understood from idea %s, which you made into this mission' % m.origin_ref
        else:
            why = 'understood from its explicit title and objective'
        row, e = self._fire(tx, mission_id, 'understood', actor=actor, reason=why,
                            expected_version=expected_version)
        return _result(row, [e])

    def reasoned(self, tx, *, actor, mission_id, reason, success_criteria=None):
        """REASONING -> PLANNING with the plan just proposed; a mission without
        success criteria takes the plan's (`inferred`) in the same move."""
        extra = None if success_criteria is None else {'success_criteria': success_criteria}
        row, e = self._fire(tx, mission_id, 'reasoned', actor=actor, reason=reason, extra=extra)
        return _result(row, [e])

    def challenge(self, tx, *, actor, mission_id, reason, planning_blocked, card_id):
        """REASONING -> BLOCKED (`challenge_raised`) with why planning could not
        record a plan (P8, p8-design-gate D6): the mission-level challenge the P7
        gate deferred to the planner. Leaving it is the explicit `resume`. The
        edge is judged on `card_id`, the card message recorded in this transaction
        (fyq1656, Q378): no card, no challenge."""
        card = rows.get(tx.conn, entities.Message, card_id) if card_id else None
        msg = card.entity if card else None
        refs = [dict(c.get('ref') or {})
                for c in (msg.cards if msg else ())]
        if not any(r.get('kind') == 'mission' and r.get('id') == mission_id for r in refs):
            raise ValueError('a challenge is raised on a card recorded for this mission')
        row, e = self._fire(tx, mission_id, 'challenge_raised', actor=actor, reason=reason,
                            facts=guards.MissionFacts(challenge=card_id),
                            extra={'planning_blocked': dict(planning_blocked)})
        return _result(row, [e])

    def pause(self, tx, *, actor, mission_id, reason='paused on request',
              expected_version=None):
        row, e = self._fire(tx, mission_id, 'pause', actor=actor, reason=reason,
                            expected_version=expected_version)
        return _result(row, [e])

    def pause_all(self, tx, *, actor, reason='paused by Pause all'):
        """Pause every EXECUTING mission (P19.5; ADR-0042 §1), each by its own
        `pause` edge, as one batch Resume all can invert exactly. Nothing else
        is held: an approved mission may still start, and only the e-stop
        guarantees that nothing does. Pausing nothing records nothing."""
        running = [r.entity.id for r in tx.where(entities.Mission)
                   if r.entity.state == 'EXECUTING']
        if not running:
            return {'pause_batch_id': None, 'changed': False, 'missions': []}
        b = entities.PauseBatch(id=ids.new_id('pause_batch'), mission_ids=tuple(running))
        tx.insert(b, actor=actor)
        out = []
        for mid in running:
            row, e = self._fire(tx, mid, 'pause', actor=actor, reason=reason,
                                extra={'pause_batch_id': b.id})
            out.append(_result(row, [e]))
        tx.append(new_event('pause_batch.created', Ref('pause_batch', b.id), actor,
                            payload={'mission_ids': list(running)}))
        return {'pause_batch_id': b.id, 'changed': True, 'missions': out}

    def resume_all(self, tx, *, actor, reason='resumed by Resume all'):
        """Resume exactly the missions the newest Pause all paused that it still
        holds (PAUSED with its `pause_batch_id`): never one paused on its own,
        never a BLOCKED one. A second call finds none and changes nothing."""
        batch, held = resumable(tx.conn)
        out = [self.resume(tx, actor=actor, mission_id=mid, reason=reason) for mid in held]
        if held:
            tx.append(new_event('pause_batch.resumed', Ref('pause_batch', batch), actor,
                                payload={'mission_ids': list(held)}))
        return {'pause_batch_id': batch, 'changed': bool(held), 'missions': out}

    def reprioritise(self, tx, *, actor, mission_id, priority, expected_version=None):
        """Set the mission's priority (P19.5): dispatch order across missions
        when capacity is contended, higher first. It changes nothing else —
        no routing input, no account, no state."""
        if not isinstance(priority, int) or isinstance(priority, bool):
            raise ValueError('a priority is an integer, higher first: %r' % (priority,))
        if not -entities.PRIORITY_LIMIT <= priority <= entities.PRIORITY_LIMIT:
            raise ValueError('a priority is an integer from -(2**53-1) to 2**53-1: %r'
                             % (priority,))
        row = lifecycle.load(tx, entities.Mission, mission_id)
        m = row.entity
        if m.state in states.terminal('mission'):
            raise lifecycle.IllegalTrigger('mission', m.state, 'reprioritise',
                                           'the mission has ended')
        lifecycle.check_expected(mission_id, expected_version, row.version)
        if m.priority == priority:
            return _result(row)
        out = tx.update(entities.Mission, mission_id, {'priority': priority}, actor=actor,
                        expected_version=expected_version)
        e = tx.append(new_event('mission.updated', Ref('mission', mission_id), actor,
                                payload={'priority': priority, 'was': m.priority},
                                workspace=m.workspace_id, project=m.project_id))
        return dict(_result(out), changed=True, seq=e.seq)

    def resume(self, tx, *, actor, mission_id, reason='resumed on request',
               expected_version=None):
        """PAUSED -> resume, BLOCKED -> unblock, then out of RESUMED in the same
        transaction: `redispatch` when the mission was held from a state with
        an approved plan in force, `redispatch_before_plan` otherwise. Where it
        was held from is `Mission.held_from`, recorded with the move into the
        hold — current state, so event retention cannot change the answer. A
        hold with no record is refused rather than guessed."""
        row = lifecycle.load(tx, entities.Mission, mission_id)
        trigger = {'PAUSED': 'resume', 'BLOCKED': 'unblock'}.get(row.entity.state)
        if trigger is None:
            raise lifecycle.IllegalTrigger('mission', row.entity.state, 'resume')
        held_from = row.entity.held_from
        if held_from is None:
            raise lifecycle.IllegalTrigger(
                'mission', row.entity.state, 'resume',
                'no record of where the mission was held from; resuming would guess')
        _row, first = self._fire(tx, mission_id, trigger, actor=actor, reason=reason,
                                 expected_version=expected_version)
        then = 'redispatch' if held_from in PLAN_IN_FORCE else 'redispatch_before_plan'
        row, second = self._fire(tx, mission_id, then, actor=actor,
                                 reason='%s (held from %s)' % (reason, held_from))
        return _result(row, [first, second])

    def cancel(self, tx, *, actor, mission_id, reason='cancelled on request',
               expected_version=None):
        """The edge into CANCELLED from where the mission is: `cancel`, or
        `reject` for a plan awaiting approval. EXECUTING has none: pause first."""
        out = self._by_state(tx, mission_id, 'cancel', actor=actor, reason=reason,
                             expected_version=expected_version,
                             pick=lambda to, t: to == 'CANCELLED')
        authorization.withdraw(tx, actor=actor, mission_id=mission_id,
                               reason='the mission was cancelled: %s' % reason)
        return out

    def request_changes(self, tx, *, actor, mission_id, reason, expected_version=None):
        """A plan sent back (APPROVAL_REQUIRED -> PLANNING), or a review
        verdict overridden by the user (REVIEWING -> REPLANNING)."""
        return self._by_state(tx, mission_id, 'request_changes', actor=actor, reason=reason,
                              expected_version=expected_version,
                              pick=lambda to, t: t in ('request_changes', 'changes_requested'))

    def accept(self, tx, *, actor, mission_id, reason='accepted on review',
               expected_version=None):
        """REVIEWING -> COMPLETED, guarded by `accepted`: the latest review of the
        plan in force must accept it (a human overrides a verdict by recording
        their own review, `work.record_review`). REVIEWING is reachable only
        through `verified`, so nothing completes unverified or unreviewed."""
        row, e = self._fire(tx, mission_id, 'accepted', actor=actor, reason=reason,
                            expected_version=expected_version)
        return _result(row, [e])

    def advance(self, tx, *, actor, mission_id, reason=None, expected_version=None):
        """At a decision point (DECISIONS), take the first exit the facts allow;
        elsewhere, or when none is allowed yet, change nothing. This is the
        engine's step, never a declaration: `unrecoverable` is judged without
        the actor. `considered` says which exits were tried and why."""
        row = lifecycle.load(tx, entities.Mission, mission_id)
        lifecycle.check_expected(mission_id, expected_version, row.version)
        state, considered, f = row.entity.state, [], None
        for trigger in DECISIONS.get(state, ()):
            # every decision exit is a guarded edge: advance holds no legality
            # of its own, it only chooses the order (a test keeps it so)
            f = f or self.snapshot(tx, row, actor)
            verdict = guards.evaluate('mission', trigger, row.entity, f, version=row.version)
            ok, why = verdict.passed, verdict.reason
            considered.append({'trigger': trigger, 'taken': ok, 'reason': why})
            if ok:
                row, e = self._fire(tx, mission_id, trigger, actor=actor,
                                    reason=reason or why,
                                    facts=f or (lambda r: self.snapshot(tx, r, actor)))
                return _result(row, [e], considered)
        return _result(row, [], considered)

    def _by_state(self, tx, mission_id, verb, *, actor, reason, expected_version, pick):
        row = lifecycle.load(tx, entities.Mission, mission_id)
        frm = row.entity.state
        found = [t for f, to, t, _g in states.edges('mission') if f == frm and t and pick(to, t)]
        if not found:
            raise lifecycle.IllegalTrigger('mission', frm, verb)
        row, e = self._fire(tx, mission_id, found[0], actor=actor, reason=reason,
                            expected_version=expected_version)
        return _result(row, [e])
