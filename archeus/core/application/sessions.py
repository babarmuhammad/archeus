"""Session commands (P12, p12-design-gate §7, §9, §10.2, §14): every function
is ONE writer transaction. A Session is a provider conversation; nothing here
moves a mission, a plan, a task or an execution, and nothing here authorises
anything (§16): a user's own session is the user's.

What an adapter has to find out about the world — is the provider session
still there, what does the target harness offer — is found out by the caller
(core/sessions/service.py) before the command and passed in as plain data;
launching a terminal happens after the command commits.

Only a user device changes a session; only Core (system) records what it
observed of one (`vanished`, `reappeared`, `observe`, a launch's outcome) and
writes the headless session an execution ran in.
"""

import time

from ...infra.artifacts import store as artifacts
from ...infra.db.writer import check_expected
from ...infra.eventlog import outbox
from ..domain import entities, ids
from ..domain.events import new_event
from ..domain.values import Ref
from ..homes import scrub_shape, scrub_text
from ..redact import redact
from ..sessions import continuity, render
from . import authorization, lifecycle
from .executions import LIVE
from .world import Conflict


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def _user(actor):
    if actor.kind != 'user_device':
        raise authorization.NotPermitted('only a user device changes a session')


def _core(actor):
    if actor.kind != 'system':
        raise authorization.NotPermitted('only Core records what it observed of a session')


def _event(tx, type_, s, actor, payload):
    return tx.append(new_event(type_, Ref('session', s.id), actor, payload=payload,
                               workspace=s.workspace_id, project=s.project_id))


def _fire(tx, s, trigger, actor, reason, fields=None):
    row, _ev = lifecycle.fire(tx, entities.Session, s.id, trigger, actor=actor, reason=reason,
                              fields=fields)
    return row.entity


def _kept(s):
    """*s*, when it is neither deleted nor being deleted."""
    if s.deleted_at or s.deleting_at:
        raise Conflict('session %s %s' % (s.id, 'was deleted' if s.deleted_at
                                          else 'is being deleted'))
    return s


def _mission_in_scope(tx, mission_id, workspace_id, project_id):
    """A session may continue a mission of its own workspace and project only (§17)."""
    m = lifecycle.load(tx, entities.Mission, mission_id).entity
    if m.workspace_id != workspace_id or m.project_id != project_id:
        raise authorization.NotPermitted(
            'mission %s is not of this session\'s workspace and project' % mission_id)
    return m


def _account_of(tx, account_id, harness_id):
    if account_id is None:
        return None
    a = lifecycle.load(tx, entities.Account, account_id).entity
    if a.harness_id != harness_id:
        raise ValueError('account %s is not a %s account' % (account_id, harness_id))
    if a.health == 'DISABLED':
        raise ValueError('account %s is disabled' % account_id)
    return a


def _vocabulary(value, offered, what, harness_id):
    """ADR-0022: a value the harness does not know is refused when asked for
    explicitly — never translated."""
    if value and value not in offered:
        raise ValueError('%s does not offer %s %r' % (harness_id, what, value))
    return value or None


# ── permission modes ────────────────────────────────────────────────────────

#: they let a tool go on without its permission checks: never started (owner Q491)
NEVER_MODES = ('bypassPermissions', 'dontAsk')
#: the modes a device elsewhere may start on a text the tool reads at once: they ask first
ASKING_MODES = ('default', 'plan')


def _permission(value, modes, harness_id):
    """*value* if *harness_id* offers it (`modes`, as its adapter lists them), else
    refused; None when nothing was asked for."""
    if value in NEVER_MODES:
        raise ValueError('permission mode %s is not offered: the tool would go on without '
                         'its permission checks' % value)
    if value and value not in [m['id'] for m in modes]:
        raise ValueError('%s does not offer permission mode %r' % (harness_id, value))
    return value or None


def _mode(picked, kept, model, modes, harness_id):
    """What the session holds: the picked mode, else the one it had; `account` is none.
    A mode that does not work with *model* is refused here, before anything starts:
    the tool would start in another one and not say so."""
    mode = _permission(picked or kept, modes, harness_id)
    if mode == 'account':
        return None
    if model and any(m['id'] == mode and model in m['not_for'] for m in modes):
        raise ValueError('%s mode does not work with %s: choose another mode or another model'
                         % (mode, model))
    return mode


def _asks_first(mode, picked, kept, account_asks, modes):
    """A device elsewhere starts a tool on a text: no person is at the terminal yet, so
    *mode* must not let the tool act by itself, nor drop an asking mode it had. The
    account's own (None) passes only when Core found that it asks (*account_asks*)."""
    if mode in ASKING_MODES or (mode is None and account_asks
                                and not (picked and kept in ASKING_MODES)):
        return
    pick = [m['id'] for m in modes if m['id'] in ASKING_MODES]
    why = 'the tool would act on the brief before anyone is at its terminal'
    if not pick:
        why += ', and Archeus cannot tell that it asks first: do this on this computer'
    else:
        if mode is None and not account_asks:
            why += (', and Archeus cannot tell that the account’s own permission mode asks '
                    'first')
        why += ': from another device pick %s, or do this on this computer' % ' or '.join(
            'manual' if m == 'default' else m for m in ASKING_MODES)
    refused = authorization.NotPermitted(why)
    refused.pick = pick             # what the screens offer in the refusal itself
    raise refused


# ── creating a session ──────────────────────────────────────────────────────

def open_session(tx, *, actor, harness_id, cwd, mode, workspace_id=ids.GLOBAL_WORKSPACE,
                 project_id=None, mission_id=None, account_id=None, provider_session_ref=None,
                 transcript_path=None, model=None, effort=None, models=(), efforts=(),
                 permission_mode=None, modes=(), launch=False, title=None, used_at=None, derived=None):
    """A new Session: `manual` (the user registers one they started),
    `interactive_attached` with `launch` (Archeus opens it in a terminal after
    this commits). Its cursor starts at now: it has seen nothing before."""
    _user(actor)
    if mode not in ('manual', 'interactive_attached'):
        raise ValueError('a user registers or launches a manual or interactive session')
    if derived:     # a listed conversation: what Core read from its file
        cwd, title, used_at, transcript_path = (
            derived[k] for k in ('cwd', 'title', 'used_at', 'transcript_path'))
        same = [o for o in (r.entity for r in tx.where(entities.Session))
                if not o.deleted_at and o.harness_id == harness_id
                and (o.provider_session_ref or '').casefold() == provider_session_ref.casefold()]
        for o in same:      # adding it twice gives the one record
            if o.account_id in (account_id, None):
                return view_of(o)
        if same:
            holder = tx.get(entities.Account, same[0].account_id).entity
            raise Conflict('this conversation is already recorded for the account %r'
                           % holder.label)
    if project_id is not None:
        lifecycle.load(tx, entities.Project, project_id)
    if mission_id is not None:
        _mission_in_scope(tx, mission_id, workspace_id, project_id)
    _account_of(tx, account_id, harness_id)
    if title:       # a conversation's opening message: masked whole, then cut
        title = ' '.join(scrub_shape(scrub_text(redact(title), _live_homes(tx))).split())[:200]
    s = entities.Session(
        id=ids.new_id('session'), harness_id=harness_id, workspace_id=workspace_id, cwd=cwd,
        mode=mode, account_id=account_id, project_id=project_id, mission_id=mission_id,
        provider_session_ref=provider_session_ref, transcript_path=transcript_path,
        model=_vocabulary(model, models, 'model', harness_id),
        effort=_vocabulary(effort, efforts, 'effort', harness_id),
        permission_mode=_mode(permission_mode, None, model, modes, harness_id),
        last_seen_seq=outbox.head(tx.conn), launch_seq=1 if launch else 0,
        started_at=_now(), last_active_at=used_at or _now(), title=title or None)
    tx.insert(s, actor=actor)
    _event(tx, 'session.created', s, actor, {'mode': mode, 'harness_id': harness_id,
                                             'account_id': account_id, 'mission_id': mission_id,
                                             'handoff_from': None})
    return view_of(s)


def headless_session(tx, *, actor, execution, provider_session_ref=None):
    """The session an execution ran in, written at its end (§6): OPEN and then
    closed in the same transaction, so nothing can resume a session an
    execution owned — its work continues by checkpoint hand-off (§10.1)."""
    _core(actor)
    m = lifecycle.load(tx, entities.Mission, execution.mission_id).entity
    source = None
    if execution.handoff_from is not None:
        prev = tx.get(entities.Execution, execution.handoff_from)
        source = prev.entity.session_id if prev else None
    s = entities.Session(
        id=ids.new_id('session'), harness_id=execution.harness_id or 'unknown',
        workspace_id=m.workspace_id, cwd=execution.workdir or '.', mode='headless',
        account_id=execution.account_id, project_id=m.project_id, mission_id=m.id,
        provider_session_ref=provider_session_ref, model=execution.model,
        effort=execution.effort, handoff_from_session_id=source, execution_id=execution.id,
        last_seen_seq=outbox.head(tx.conn), started_at=execution.started_at or _now(),
        last_active_at=_now())
    tx.insert(s, actor=actor)
    _event(tx, 'session.created', s, actor, {'mode': 'headless', 'harness_id': s.harness_id,
                                             'account_id': s.account_id, 'mission_id': m.id,
                                             'handoff_from': source})
    s = _fire(tx, s, 'close', actor, 'the execution ended', {'closed_reason': 'execution ended'})
    tx.update(entities.Execution, execution.id, {'session_id': s.id}, actor=actor)
    return s


# ── lifecycle ───────────────────────────────────────────────────────────────

def close(tx, *, actor, session_id, reason='closed by the user'):
    _user(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    s = _fire(tx, s, 'close', actor, reason, {'closed_reason': reason})
    return view_of(s)


def reopen(tx, *, actor, session_id):
    _user(actor)
    s = _kept(lifecycle.load(tx, entities.Session, session_id).entity)
    s = _fire(tx, s, 'reopen', actor, 'reopened by the user', {'closed_reason': None})
    return view_of(s)


def vanished(tx, *, actor, session_id, reason):
    """Core looked for the provider session and it is gone."""
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    return view_of(_fire(tx, s, 'vanished', actor, reason))


def reappeared(tx, *, actor, session_id, transcript_path=None):
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    if s.deleted_at or s.deleting_at:
        return view_of(s)
    return view_of(_fire(tx, s, 'reappeared', actor, 'the provider session is there again',
                         {'transcript_path': transcript_path or s.transcript_path}))


def link(tx, *, actor, session_id, mission_id):
    """Continue a mission in this session (§17: its own workspace and project)."""
    _user(actor)
    s = _kept(lifecycle.load(tx, entities.Session, session_id).entity)
    if mission_id is not None:
        _mission_in_scope(tx, mission_id, s.workspace_id, s.project_id)
    if s.mission_id == mission_id:
        return view_of(s)
    tx.update(entities.Session, s.id, {'mission_id': mission_id}, actor=actor)
    _event(tx, 'session.linked', s, actor, {'from': s.mission_id, 'to': mission_id})
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


def rename(tx, *, actor, session_id, title):
    """The user's own name for a session; blank goes back to none."""
    _user(actor)
    s = _kept(lifecycle.load(tx, entities.Session, session_id).entity)
    title = (title or '').strip() or None
    if title is not None:
        title = scrub_shape(scrub_text(redact(title), _live_homes(tx)))
    if title != s.title:
        tx.update(entities.Session, s.id, {'title': title}, actor=actor)
        _event(tx, 'session.renamed', s, actor, {'title': title})
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


def archive(tx, *, actor, session_id, archived):
    """Out of the normal list, or back in it. The state and the provider
    session are not touched."""
    _user(actor)
    s = _kept(lifecycle.load(tx, entities.Session, session_id).entity)
    if archived != (s.archived_at is not None):
        tx.update(entities.Session, s.id, {'archived_at': _now() if archived else None},
                  actor=actor)
        _event(tx, 'session.archived', s, actor, {'archived': archived})
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


def _shared(s, records):
    """Does another record that is not deleted name the conversation of *s*? One
    whose delete is not settled yet counts: its file may stay. Whatever the account:
    accounts can share one folder, and keeping a file loses nothing."""
    ref = (s.provider_session_ref or '').casefold()
    return bool(ref) and any(
        o.id != s.id and not o.deleted_at and o.harness_id == s.harness_id
        and (o.provider_session_ref or '').casefold() == ref for o in records)


def request_delete(tx, *, actor, session_id, expected_version, again=False,
                   only_entry=False, unremovable=None):
    """The intent, recorded before the file is touched. *expected_version* is the row
    the person saw: the confirmation of this session as it was. Refuses whatever
    could still be using the conversation. *again*: it was deleted and its file is
    back.

    While another record names the same conversation only this one is deleted, here
    and whole (Q485). *only_entry*: the person was told so, and the file must not go
    if that record is gone by now. *unremovable*: why this file could not be removed."""
    _user(actor)
    row = lifecycle.load(tx, entities.Session, session_id)
    s = row.entity
    shared = _shared(s, (r.entity for r in tx.where(entities.Session)))
    if s.deleted_at and (shared or not again):
        return dict(view_of(s), already=True)
    if s.deleting_at:
        raise Conflict('session %s is being deleted' % s.id)
    if expected_version is None:
        raise ValueError('a delete names the version of the session it saw')
    check_expected(s.id, expected_version, row.version)
    if s.state == 'OPEN':
        raise Conflict('the session is open: close it first')
    if s.launch_seq > s.launched_seq:
        raise Conflict('the session is being opened in a terminal')
    ref = s.provider_session_ref
    for e in (r.entity for r in tx.where(entities.Execution)):
        if e.state in LIVE and (e.id == s.execution_id or e.session_id == s.id or (
                ref and e.harness_id == s.harness_id
                and str((e.adapter_state or {}).get('session')).casefold() == ref.casefold())):
            raise Conflict('an execution is still using this session')
    if shared:
        tx.update(entities.Session, s.id, {'deleted_at': _now(), 'delete_error': None},
                  actor=actor)
        _event(tx, 'session.delete_requested', s, actor, {})
        _event(tx, 'session.deleted', s, actor, {'file': 'kept'})
        return dict(view_of(lifecycle.load(tx, entities.Session, s.id).entity),
                    already=False, only_entry=True)
    if only_entry:
        raise Conflict('the other entry that used this conversation is gone, so this delete '
                       'would now remove the conversation: confirm it again')
    if unremovable:
        raise Conflict(unremovable)
    tx.update(entities.Session, s.id, {'deleting_at': _now(), 'deleted_at': None,
                                       'delete_error': None}, actor=actor)
    _event(tx, 'session.delete_requested', s, actor, {})
    return dict(view_of(lifecycle.load(tx, entities.Session, s.id).entity), already=False)


def settle_delete(tx, *, actor, session_id, file=None, error=None):
    """What became of a requested delete: *file* is 'removed' or 'already_gone', else
    *error* says why it was kept. Settled once."""
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    if s.deleting_at:
        got = {'deleting_at': None}
        got.update({'deleted_at': _now()} if file else {'delete_error': error})
        tx.update(entities.Session, s.id, got, actor=actor)
        _event(tx, 'session.deleted' if file else 'session.delete_failed', s, actor,
               {'file': file} if file else {'reason': error})
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


def observe(tx, *, actor, session_id, provider_session_ref=None, transcript_path=None):
    """What Core found of a session it could not name before (a pi session,
    §13.3): recorded once, never overwritten."""
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    got = {}
    if provider_session_ref and not s.provider_session_ref:
        got['provider_session_ref'] = provider_session_ref
    if transcript_path and transcript_path != s.transcript_path:
        got['transcript_path'] = transcript_path
    if got:
        tx.update(entities.Session, s.id, got, actor=actor)
        _event(tx, 'session.observed', s, actor, dict(got))
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


# ── launches (§14.4) ────────────────────────────────────────────────────────

def launched(tx, *, actor, session_id, launch_seq, provider_session_ref=None, error=None):
    """The outcome of launch *launch_seq*: settled once. A stale or repeated
    report changes nothing."""
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    if launch_seq != s.launch_seq or s.launched_seq >= launch_seq:
        return view_of(s)
    if error:
        from . import resources
        error = resources.cut_bound(tx, scrub_text(redact(error), _live_homes(tx)), 300)
    got = {'launched_seq': launch_seq, 'launch_error': error}
    if provider_session_ref and not s.provider_session_ref:
        got['provider_session_ref'] = provider_session_ref
    tx.update(entities.Session, s.id, got, actor=actor)
    _event(tx, 'session.observed', s, actor, {'launch_seq': launch_seq, 'error': error,
                                              'provider_session_ref': got.get(
                                                  'provider_session_ref')})
    return view_of(lifecycle.load(tx, entities.Session, s.id).entity)


def claim_launch(tx, *, actor, session_id, launch_seq):
    """Launch *launch_seq* is given to exactly one request (T-116). The writer
    runs one command at a time, so of two requests that carry the same launch -
    an idempotency-key replay, a duplicate resume - only the first claim wins;
    the other opens nothing. A claim never launched is settled at boot like any
    unsettled launch (expire_launches)."""
    _core(actor)
    s = lifecycle.load(tx, entities.Session, session_id).entity
    if launch_seq != s.launch_seq or max(s.launched_seq, s.launch_claimed_seq) >= launch_seq:
        return {'won': False}
    tx.update(entities.Session, s.id, {'launch_claimed_seq': launch_seq}, actor=actor)
    _event(tx, 'session.observed', s, actor, {'launch_seq': launch_seq, 'claimed': True})
    return {'won': True}


def expire_launches(tx, *, actor):
    """Boot (D21): a launch asked of a previous Core is settled as expired,
    never replayed — a restarted Core opens no terminal nobody asks for now."""
    _core(actor)
    out = []
    for r in tx.where(entities.Session):
        s = r.entity
        if s.launch_seq > s.launched_seq:
            tx.update(entities.Session, s.id, {'launched_seq': s.launch_seq,
                                               'launch_error': 'launch_expired'}, actor=actor)
            _event(tx, 'session.observed', s, actor, {'launch_seq': s.launch_seq,
                                                      'error': 'launch_expired'})
            out.append(s.id)
    return {'expired': out}


def _live_homes(tx):
    from . import resources
    return resources.bound_homes(tx.conn, tx.live)


# ── resume (§9) ─────────────────────────────────────────────────────────────

def never_opened(s):
    """Core's records say no window ever opened for *s*: it launched *s* itself, that
    launch is settled as failed, and no ref is held (a new one is recorded only when its
    window opened). A launch that expired after it was claimed may have opened."""
    return (s.mode == 'interactive_attached' and not s.provider_session_ref
            and s.launch_seq == s.launched_seq and bool(s.launch_error)
            and (s.launch_error != 'launch_expired' or s.launch_claimed_seq < s.launch_seq))


def resume(tx, *, actor, session_id, request_id, models=(), efforts=(), model=None,
           effort=None, permission_mode=None, modes=(), with_brief=False, here=False,
           account_asks=False):
    """Resume a user's session: reopen it if closed, read the world now, the
    brief since its own cursor, a fresh context package, and ask for a launch.
    The same request id twice changes nothing (D10)."""
    _user(actor)
    if not request_id:
        raise ValueError('a resume names its request id')
    s = _kept(lifecycle.load(tx, entities.Session, session_id).entity)
    if s.last_request == request_id:
        return dict(view_of(s), duplicate=True, brief=None, artifact_sha=None)
    if s.mode == 'headless':
        raise lifecycle.IllegalTrigger('session', s.state, 'resume',
                                       'an execution\'s session continues by hand-off, '
                                       'not by resume')
    if s.state == 'LOST':
        raise lifecycle.IllegalTrigger('session', s.state, 'resume',
                                       'its provider session is gone')
    # no ref yet and a launch in flight: a second one would open a second new session
    if (s.mode == 'interactive_attached' and not s.provider_session_ref
            and s.launch_seq > s.launched_seq):
        raise Conflict('session %s is being opened in a terminal' % s.id)
    # nothing ran yet, so the session starts now: pi's own session is looked for since then
    started = {'started_at': _now()} if never_opened(s) else {}
    _account_of(tx, s.account_id, s.harness_id)
    if s.state == 'CLOSED':
        s = _fire(tx, s, 'reopen', actor, 'resumed by the user', {'closed_reason': None})
    model = _vocabulary(model, models, 'model', s.harness_id) or s.model
    effort = _vocabulary(effort, efforts, 'effort', s.harness_id) or s.effort
    mode = _mode(permission_mode, s.permission_mode, model, modes, s.harness_id)
    if not here and (with_brief or (never_opened(s) and s.handoff_artifact_sha)):
        _asks_first(mode, permission_mode, s.permission_mode, account_asks, modes)
    head = outbox.head(tx.conn)
    ctx = continuity.package(tx, actor, s)
    b = continuity.brief(tx.conn, s, ctx, head=head, homes=_live_homes(tx))
    sha = artifacts.put(render.brief(b).encode('utf-8'))
    tx.update(entities.Session, s.id, {
        'last_seen_seq': head, 'context_package_id': ctx['package_id'],
        'last_active_at': _now(), 'model': model, 'effort': effort, 'permission_mode': mode,
        'launch_seq': s.launch_seq + 1, 'last_request': request_id, **started}, actor=actor)
    _event(tx, 'session.resumed', s, actor, {
        'request': request_id, 'model': model, 'effort': effort, 'permission_mode': mode,
        'package': ctx['package_id'], 'rebuilt': ctx['rebuilt'],
        'changes': b['changes']['count'], 'brief': sha})
    s = lifecycle.load(tx, entities.Session, s.id).entity
    return dict(view_of(s), duplicate=False, brief=b, artifact_sha=sha)


# ── hand-off (§10.2) ────────────────────────────────────────────────────────

def startable_from(tx, mission, session_id):
    """The session *mission* may start from (ADR-0055 clause 2): one of its own
    workspace and project, not an agent's run, that was not deleted."""
    row = tx.get(entities.Session, session_id)
    if row is None:
        raise ValueError('there is no session %s' % session_id)
    s = row.entity
    if s.mode == 'headless':
        raise ValueError("session %s is an agent's run, not a conversation of yours" % s.id)
    if s.deleted_at or s.deleting_at:
        raise ValueError('session %s was deleted' % s.id)
    if (s.workspace_id, s.project_id) != (mission.workspace_id, mission.project_id):
        raise ValueError("session %s is not of this mission's workspace and project" % s.id)
    return s


def handover_text(tx, *, actor, src, turns, lead=None):
    """§12.2: (the artifact's text, the context it was rendered from, the event it
    describes). A source linked to a mission is told from current state; any
    other from *turns*, its own text."""
    head = outbox.head(tx.conn)
    if src.mission_id is not None:
        ctx = continuity.package(tx, actor, src)
        text = render.handoff(view_of(src), continuity.handoff_state(
            tx.conn, src, ctx, head, _live_homes(tx)), None, lead)
    elif turns:
        ctx = continuity.package(tx, actor, src)
        homes = _live_homes(tx)
        text = render.handoff(view_of(src), None, [
            (role, body if role == 'user' else scrub_text(body, homes)) for role, body in turns],
            lead)
    else:
        raise lifecycle.IllegalTrigger('session', src.state, 'handoff',
                                       'it continues no mission and has no readable '
                                       'transcript: there is nothing to hand over')
    return text, ctx, head


def mission_handover(tx, *, actor, mission_id, session_id, turns=None):
    """The text a mission that starts from *session_id* gives its first attempts.
    The source's row is not written."""
    _core(actor)
    m = lifecycle.load(tx, entities.Mission, mission_id).entity
    src = startable_from(tx, m, session_id)
    return {'text': handover_text(tx, actor=actor, src=src, turns=turns,
                                  lead=render.BACKGROUND)[0]}

def handoff(tx, *, actor, source_session_id, request_id, harness_id, account_id=None,
            model=None, effort=None, reason='', turns=None, models=(), efforts=(),
            permission_mode=None, modes=(), here=False, account_asks=False):
    """A new Session on *harness_id* that continues *source_session_id*, with a
    Core-rendered artifact; the source row is not written (ADR-0023). `turns`
    are the source's text turns, read by the source's adapter — used only when
    the source continues no mission. The same request id twice makes one
    target (D10)."""
    from . import resources
    _user(actor)
    if not request_id:
        raise ValueError('a hand-off names its request id')
    src = lifecycle.load(tx, entities.Session, source_session_id).entity
    got = tx.where(entities.Session, handoff_from_session_id=src.id, handoff_request=request_id)
    if got:
        return dict(view_of(got[0].entity), duplicate=True)
    _kept(src)
    _account_of(tx, account_id, harness_id)
    same = harness_id == src.harness_id
    model = _vocabulary(model, models, 'model', harness_id) or (
        src.model if same and src.model in models else None)
    effort = _vocabulary(effort, efforts, 'effort', harness_id) or (
        src.effort if same and src.effort in efforts else None)
    kept = src.permission_mode if same else None
    mode = _mode(permission_mode, kept, model, modes, harness_id)
    if not here:        # a hand-off always opens with a text
        _asks_first(mode, permission_mode, src.permission_mode, account_asks, modes)
    text, ctx, head = handover_text(tx, actor=actor, src=src, turns=turns)
    sha = artifacts.put(text.encode('utf-8'))
    t = entities.Session(
        id=ids.new_id('session'), harness_id=harness_id, workspace_id=src.workspace_id,
        cwd=src.cwd, mode='interactive_attached', account_id=account_id,
        project_id=src.project_id, mission_id=src.mission_id, model=model, effort=effort,
        handoff_from_session_id=src.id, handoff_request=request_id, handoff_artifact_sha=sha,
        permission_mode=mode,
        context_package_id=ctx['package_id'], last_seen_seq=head, launch_seq=1,
        started_at=_now(), last_active_at=_now())
    tx.insert(t, actor=actor)
    _event(tx, 'session.created', t, actor, {'mode': t.mode, 'harness_id': harness_id,
                                             'account_id': account_id,
                                             'mission_id': t.mission_id, 'handoff_from': src.id})
    _event(tx, 'session.handed_off', t, actor, {'from': src.id, 'to': t.id,
                                                'reason': resources.cut_bound(tx, reason, 500),
                                                'artifact': sha})
    return dict(view_of(t), duplicate=False)


# ── reads ───────────────────────────────────────────────────────────────────

def view_of(s):
    """A session as the API shows it: its identity, cursor and lineage. The
    transcript path stays inside Core."""
    d = s.to_dict()
    d.pop('transcript_path', None)
    d.pop('launch_claimed_seq', None)
    return d


def view(conn, session_id):
    from ...infra.db import rows
    row = rows.get(conn, entities.Session, session_id)
    if row is None:
        raise lifecycle.NotFound(session_id)
    out = view_of(row.entity)
    out['version'] = row.version
    # what a delete would do now, for its confirmation; the delete decides again
    out['shared_conversation'] = _shared(row.entity, (
        r.entity for r in rows.listed(conn, entities.Session)))
    out['targets'] = [r.entity.id for r in rows.listed(
        conn, entities.Session, handoff_from_session_id=session_id)]
    lineage, cur = [], row.entity
    while cur.handoff_from_session_id is not None and len(lineage) < 50:
        lineage.append(cur.handoff_from_session_id)
        prev = rows.get(conn, entities.Session, cur.handoff_from_session_id)
        if prev is None:
            break
        cur = prev.entity
    out['lineage'] = lineage
    return out


def listing(conn, *, project_id=None, mission_id=None, state=None):
    from ...infra.db import rows
    eq = {k: v for k, v in (('project_id', project_id), ('mission_id', mission_id),
                            ('state', state)) if v is not None}
    got = [r.entity for r in rows.listed(conn, entities.Session, **eq)
           if not r.entity.deleted_at]
    got.sort(key=lambda s: (s.last_active_at or '', s.id), reverse=True)
    return [view_of(s) for s in got]


def preview_brief(conn, session_id, homes=None):
    """The brief now, without moving the cursor or recording a package."""
    from ...infra.db import rows
    from ..context import assemble as C
    row = rows.get(conn, entities.Session, session_id)
    if row is None:
        raise lifecycle.NotFound(session_id)
    s = row.entity
    ctx = {'package_id': None, 'as_of_seq': None, 'rebuilt': False}
    if s.context_package_id is not None:
        p = rows.get(conn, entities.ContextPackage, s.context_package_id)
        if p is not None:
            ctx = {'package_id': p.entity.id, 'as_of_seq': p.entity.as_of_seq,
                   'rebuilt': False, 'fresh': C.fresh(conn, p.entity)}
    return continuity.brief(conn, s, ctx, homes=homes)
