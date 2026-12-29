"""THE route table (api-and-realtime §1, p3.5b design gate §5.1) — all of it.

Each row is `(method, path, handler, scope, idempotent, request_schema,
response_schema)`. `scope` is the credential scope the route needs (None:
public — only the static SPA, `launch/redeem` and `pair/redeem`, which
authenticate by their code). `idempotent` is 'required' for a command that must carry an
`idempotency_key`, 'exempt' for `launch/*` (a response holding a secret must
not be stored in `idempotency_keys`), None for a read. The docs and the
TypeScript client are generated from this table (tools/gen_api_docs.py).

A handler only ever runs one application command through the writer
(`req.run`) or one query inside `Database.read()`. It never moves an
entity itself, never evaluates policy and never branches on an actor's kind:
those are the application layer's, and P9's.

P4 adds the world (p4-design-gate §10): status, projects, constraints,
inspections and the digest. P5 adds the context package and its preview
(p5-design-gate §6): the preview is a POST because it carries a request, and it
writes nothing, so it takes no idempotency key. P6 adds knowledge (its
lifecycle, forget, feedback), meeting import (admin: it reads a file), the
route decisions of Archeus's own calls, and the provider-terms answer
(ADR-0021; admin, and only the user may give it) (p6-design-gate §9). P7 adds
the conversation (a posted message is read by the intent worker; the reply
arrives as `message.created`), the intents, the challenge choice and the ideas
(p7-design-gate §9). P8 adds two reads: a mission's plan (the version in force
and every version) and one exact plan version — no command: planning is the
planning worker's, and editing a plan is P16's (p8-design-gate §19).

P13 adds verification and review (p13-design-gate §21): a mission's
verifications and reviews, one verification with its evidence's availability,
a user device's decision on what waits on a human, a user's review of a
REVIEWING mission, and abandoning a conflicting merge. No route accepts checks,
a revision or a verdict: only the verification worker records those.

Deliberately absent (a test pins the table): a mission's cancel (it is a card
confirmed through the conversation; one task's is a route, owner Q444), accept,
request-changes, approvals (P9), executions and routing (P10, P11), `/v1/now` and the execution
stream (P16), hooks (P11), a manual
re-inspect (the world worker covers it), `/v1/world/graph` (P18) and the rest
of knowledge (P6). A user accepts a result by reviewing it (P13).

P16 adds presentation reads, never decisions (p16-design-gate §3.2): what waits
on the user (`/v1/attention`), a mission's own events (`…/timeline`), an
execution's redacted output tail (`…/stream`, frozen to P16 by P3.5b D8), the
PWA's two root files, and the launch code's grant chosen by its minter (D2).
`/v1/now` is not built (the client composes it from three reads) and
`/v1/world/graph` stays P18's.

P15 adds access, never ownership (p15-design-gate §18): pairing a client
(start is local admin, redemption is public and spends its code), the client
list with presence, the resync anchor `/v1/sync`, stream narrowing
(`?project=`, `?type=`), and the optional `expected_version` P7's pause and
resume already took. A local-only route checks the Host as well as the peer,
because a tunnel forwards from loopback (§8.3).
"""

import logging
import re
import threading
import time
from collections import namedtuple
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timedelta, timezone

from ..core.application import commands, errors, graph, queries, world
from ..core.application import calls as own_calls
from ..core.application import conversation, executions, knowledge, resources, slash
from ..core.application import automations, hooklist, live, loadable, optins, sessions
from ..core.application import instructions, reviews, updates, verification
from ..core.application import legacy as legacy_history
from ..core.application.public import public_context, public_output, system_value
from ..core.context import assemble as context
from ..core.knowledge import ingest
from ..infra import folders
from ..harnesses.calls import real_callers
from ..core.world import digest as world_digest
from ..core.world import status as world_status
from ..core.world import inspection
from ..core.world import merge as worktree_merge
from ..core.world import worktrees
from ..core.domain import entities, ids
from ..infra.artifacts import store as artifacts
from ..legacy import inventory as legacy_inventory
from ..legacy import records as legacy_records
from ..infra.eventlog import outbox
from . import auth, presence, schemas
from .schemas import Invalid

log = logging.getLogger('archeus.core')

Route =namedtuple('Route', 'method path handler scope idempotent request_schema '
                            'response_schema')


class Refused(Exception):
    """A request refused at the HTTP layer: `status` + `code` (+ detail)."""

    def __init__(self, status, code, detail=None, headers=None):
        super().__init__('%s %s' % (status, code))
        self.status, self.code, self.detail = status, code, detail or {}
        self.headers = headers or {}


def _one(query, name):
    values = query.get(name)
    return None if not values else values[-1]


def _cursor(raw, field):
    if raw is None or not re.fullmatch(r'[0-9]{1,18}', raw):
        raise Invalid(field, 'is an integer >= 0')
    return int(raw)


def _loopback(req):
    """A local-only route: a loopback peer AND the loopback Host. A tunnel
    forwards from loopback, so the peer alone proves nothing once a remote host
    is enabled; its requests name the tunnel's host (p15-design-gate §8.3, D17)."""
    if not (auth.loopback_peer(req.peer) and req.api.origin.local_host(req.headers.get('Host'))):
        raise Refused(403, 'host_not_allowed', {'why': 'only from this machine'})


# ── handlers ──

def static_index(req):
    return req.api.static.index()


def static_asset(req):
    return req.api.static.asset(req.params['path'])


def health(req):
    return 200, req.api.health()


def version(req):
    return 200, {'version': req.api.version, 'api': 'v1'}


def list_missions(req):
    with req.api.db.read() as conn:
        return 200, {'missions': queries.list_missions(conn, _one(req.query, 'state'),
                                                       _one(req.query, 'project'),
                                                       homes=_read_homes(req, conn))}


def get_mission(req):
    with req.api.db.read() as conn:
        return 200, queries.get_mission(conn, req.params['id'], homes=_read_homes(req, conn))


def get_mission_plan(req):
    with req.api.db.read() as conn:
        return 200, queries.mission_plan(conn, req.params['id'])


def get_plan(req):
    with req.api.db.read() as conn:
        return 200, queries.get_plan(conn, req.params['id'])


def edit_plan(req):
    """A person's edit of the plan awaiting approval (P19 S2): the next version,
    through the validator and the plan gate, superseding its approvals."""
    b = req.body
    return 200, req.run(req.api.work.edit_plan, {
        'plan_id': req.params['id'], 'tasks': b['tasks'],
        'expected_version': b.get('expected_version')})


def create_mission(req):
    b = req.body
    # what the preference route takes: naming a session is not left to `control`
    if b.get('from_session') and 'admin' not in req.principal['scopes']:
        raise Refused(403, 'scope_required', {'scope': 'admin'})
    return 200, req.run(commands.create_mission, {
        'title': b['title'], 'objective': b['objective'], 'project_id': b.get('project_id'),
        'success_criteria': b.get('success_criteria', []),
        'from_session': b.get('from_session')})


def pause_mission(req):
    return 200, req.run(req.api.missions.pause, {
        'mission_id': req.params['id'], 'expected_version': req.body.get('expected_version')})


def resume_mission(req):
    return 200, req.run(req.api.missions.resume, {
        'mission_id': req.params['id'], 'expected_version': req.body.get('expected_version')})


def cancel_task(req):
    """Owner Q444: one task of the plan in force. The step-up as the mission's cancel
    (Q139): nothing brings the dropped work back."""
    b = req.body
    return 200, _with_step_up(req, b.get('step_up'), lambda verdict: req.run(
        req.api.work.cancel_task, {
            'task_id': req.params['id'], 'reason': b.get('reason'),
            'expected_version': b.get('expected_version'), 'step_up': verdict}))


def start_mission(req):
    return 200, req.run(req.api.authorization.request_start, {'mission_id': req.params['id']})


def pause_all(req):
    return 200, req.run(req.api.missions.pause_all, {})


def resume_all(req):
    return 200, req.run(req.api.missions.resume_all, {})


def reprioritise_mission(req):
    return 200, req.run(req.api.missions.reprioritise, {
        'mission_id': req.params['id'], 'priority': req.body['priority'],
        'expected_version': req.body.get('expected_version')})


def events(req):
    after = _cursor(_one(req.query, 'after') or '0', 'cursor')
    raw = _one(req.query, 'limit')
    limit = 500 if raw is None else _cursor(raw, 'limit')
    if not 1 <= limit <= 1000:
        raise Invalid('limit', 'is 1..1000')
    with req.api.db.read() as conn:
        return 200, {'events': queries.events(conn, after, limit=limit,
                                              homes=lambda: _read_homes(req, conn))}


def events_stream(req):
    raw = req.headers.get('Last-Event-ID')      # a reconnect carries it: it wins
    if raw is None:
        raw = _one(req.query, 'after')
    from . import sse                           # sse imports this module
    keep = sse.narrowing(req.query.get('project', ()), req.query.get('type', ()))
    return req.api.sse.serve(req, None if raw is None else _cursor(raw, 'cursor'), keep)


def launch_code(req):
    """The grant is the minter's to choose, bounded by its own scopes and never
    without `observe` (p16-design-gate D2); the default stays read-only."""
    _loopback(req)
    asked = (req.body or {}).get('scopes') or auth.LAUNCH_SCOPES
    if 'observe' not in asked:
        raise Invalid('scopes', 'always includes observe')
    for s in asked:
        if s not in req.principal['scopes']:
            raise Refused(403, 'scope_required', {'scope': s})
    scopes = [s for s in auth.SCOPES if s in asked]
    # P20 D1: a slot the redeem takes alone; minting it is `admin` (the route's
    # scope) on loopback, so the authority to supersede is the local machine's
    code = req.api.launch.mint(req.principal['principal_id'], req.principal['device_id'],
                               scopes, (req.body or {}).get('supersede'))
    return 200, {'code': code, 'expires_in': int(auth.LAUNCH_TTL_S), 'scopes': scopes}


def launch_redeem(req):
    _loopback(req)
    taken = req.api.launch.take(req.body['code'])
    if taken is None:
        raise Refused(401, 'invalid_launch_code')
    minter = taken[1]
    # the token is made here and only its hash enters the command, which runs
    # with no idempotency key: nothing stores the response that carries it (A4)
    token = auth.new_token()
    try:                                # a revoked minter's grant dies with it, checked in the commit
        out = req.run(commands.register_device, {
            'name': (req.body.get('name') or '').strip() or 'browser (%s)' % req.body['platform'],
            'platform': req.body['platform'],
            'token_hash': auth.token_hash(token), 'scopes': list(minter[2]),
            'expires_at': auth.iso_in(auth.PAIRED_TOKEN_DAYS * 86400),
            'supersede': minter[3], 'minted_by_device': minter[1]}, actor_id=minter[0], keyed=False)
    except errors.NotFound:
        raise Refused(401, 'invalid_launch_code') from None
    except FutureTimeout:               # the writer may still commit after the wait: the code stays spent
        raise
    except BaseException:               # a write that failed before its commit leaves the code usable
        req.api.launch.put_back(req.body['code'], taken)
        raise
    # a superseded client's streams end at this commit's wake (sse `_still_valid`)
    return 200, {'device_id': out['device_id'], 'token': token, 'scopes': list(minter[2])}


# ── clients: pairing, listing, resync (P15, p15-design-gate §6, §13, §18) ──

def _fits(field, value):
    # the Device row's cap, checked before a pairing code is spent: the register that
    # would refuse it runs only after the code is gone
    most = entities.Device._MAX_LEN[field]
    if value is not None and len(value) > most:
        raise Invalid(field, 'is longer than %d characters' % most)
    if value is not None and entities.CONTROL.search(value):
        raise Invalid(field, 'has a control character or line break')


def pair_start(req):
    """Local admin only — the user's confirmation (§6.1). The grant (scopes,
    name, host label) is fixed here and a redeemer cannot widen it (D9). The
    code is in the response once and in Core's memory as a hash for 120 s."""
    _loopback(req)
    b = req.body
    asked = b['scopes'] if b.get('scopes') is not None else auth.PAIR_SCOPES
    scopes = [s for s in auth.SCOPES if s in asked]
    if 'observe' not in scopes:
        raise Invalid('scopes', 'always includes observe')
    for s in scopes:
        if s not in req.principal['scopes']:
            raise Refused(403, 'scope_required', {'scope': s})
    for f in ('name', 'host_label'):
        if b.get(f) is not None and not b[f].strip():
            raise Invalid(f, 'is a non-empty string')
        _fits(f, b.get(f))
    code = req.api.pairing.mint({'starter': req.principal['principal_id'],
                                 'device_id': req.principal['device_id'], 'scopes': scopes,
                                 'name': b.get('name'), 'host_label': b.get('host_label')})
    remote = req.api.origin.remote
    return 200, {'code': code, 'expires_in': int(auth.PAIR_TTL_S), 'scopes': scopes,
                 'url': 'https://%s/#pair=%s' % (remote[0], code) if remote else None}


def pair_redeem(req):
    """Public: the code is the credential for this one call (§6.1 step 3).
    Everything checkable is checked before the code is spent; the token is
    made here and only its hash — and only the PIN's pbkdf2 record — enters
    the command, which runs with no idempotency key (P3.5b A4)."""
    b = req.body
    if b.get('pin') is not None and not auth.PIN.fullmatch(b['pin']):
        raise Invalid('pin', 'is 6 to 12 digits')
    if b.get('name') is not None and not b['name'].strip():
        raise Invalid('name', 'is a non-empty string')
    _fits('name', b.get('name'))
    taken = []                  # (expires, grant) of the code, to put back if nothing was written

    def pin_for_admin(hit):
        taken.append(hit)
        if 'admin' in hit[1]['scopes'] and not b.get('pin'):
            raise Invalid('pin', 'is needed: this code gives admin rights, so choose a PIN of '
                                 '6 to 12 digits')
    try:
        grant = req.api.pairing.redeem(b['code'], req.peer, check=pin_for_admin)
    except auth.PairingLocked:
        raise Refused(429, 'pairing_locked', headers={
            'Retry-After': str(int(auth.PairingCodes.FAIL_WINDOW_S))}) from None
    if grant is None:
        raise Refused(401, 'invalid_pairing_code')
    token = auth.new_token()
    expires = auth.iso(datetime.now(timezone.utc) + timedelta(days=auth.PAIRED_TOKEN_DAYS))
    try:
        out = req.run(commands.register_device, {
            'name': grant['name'] or (b.get('name') or '').strip() or 'paired %s' % b['platform'],
            'platform': b['platform'], 'token_hash': auth.token_hash(token),
            'scopes': grant['scopes'], 'expires_at': expires, 'origin': 'paired',
            'client_type': 'spa', 'host_label': grant['host_label'],
            'pin_hash': commands.hash_pin(b['pin']) if b.get('pin') else None,
            'minted_by_device': grant['device_id']},
            actor_id=grant['starter'], keyed=False)
    except errors.NotFound:
        raise Refused(401, 'invalid_pairing_code') from None
    except FutureTimeout:
        raise                   # the write may still commit: the code stays spent
    except BaseException:
        req.api.pairing.put_back(b['code'], taken[0])
        raise
    return 200, {'device_id': out['device_id'], 'token': token, 'scopes': grant['scopes'],
                 'expires_at': expires}


def pair_withdraw(req):
    """Local admin only, as pair_start: a shown code leaves Core when its device hides
    it. Another device's, an unknown or an expired code answers false: another device's
    stays live, an expired one is already gone (PairingCodes.withdraw sweeps first). It is
    not a failed redemption, so the breaker does not move."""
    _loopback(req)
    return 200, {'withdrawn': req.api.pairing.withdraw(req.body['code'],
                                                       req.principal['device_id'])}


def list_devices(req):
    with req.api.db.read() as conn:
        got = queries.devices(conn)
    return 200, {'devices': [dict(d, presence=presence.of(req.api, d)) for d in got]}


def sync(req):
    """The resync anchor (§13): who this client is, which Core process it is
    talking to, and the event cursor range to resume or restart from."""
    with req.api.db.read() as conn:
        head, floor = outbox.head(conn), outbox.floor(conn)
        mine = [d for d in queries.devices(conn) if d['id'] == req.principal['device_id']]
        if not mine:
            raise Refused(404, 'not_found', {'why': 'device not found'})
        me = mine[0]
    return 200, {'client': dict(me, presence=presence.of(req.api, me)),
                 'core': {'instance': req.api.instance, 'started_at': req.api.started_at,
                          'version': req.api.version},
                 'head_seq': head, 'floor_seq': floor, 'server_time': auth.now_iso()}


def status(req):
    from ..node.local import LocalNode
    project = _one(req.query, 'project')
    with req.api.db.read() as conn:
        # `armed`: the e-stop's state as Health reads it, for the operations strip;
        # `resumable`: the missions Resume all would resume now (workspace-wide,
        # like the command), from the rule the command itself runs
        h = _read_homes(req, conn)
        return 200, dict(world_status.status(conn, project, h),
                         live=live.live_work(conn, project, h), armed=not LocalNode.disarmed(),
                         resumable=commands.resumable(conn)[1])


def list_projects(req):
    with req.api.db.read() as conn:
        return 200, {'projects': world_status.projects(conn)}


def get_project(req):
    with req.api.db.read() as conn:
        p = world_status.project(conn, req.params['id'])
    if not (p['resource_preferences'] or p['session_defaults']):
        return 200, dict(p, defaults_notes=[], session_notes=[], session_defaults_now={})
    # the harnesses are probed outside the read, as list_harnesses does
    tools = [h['id'] for h in req.api.resources.harnesses() if h['installed']]
    with req.api.db.read() as conn:
        return 200, dict(p, **world.defaults_now(
            conn, p, tools, lambda h, a: req.api.sessions.adapter(h, account_id=a)[1:],
            lambda h: req.api.sessions.modes(h, [])))


def _network_too(req):
    """Whether this request may name a network folder: only one from this computer (Q511). A
    paired device never is this computer, whatever scopes it holds."""
    return _here(req) and not req.principal.get('paired', True)


def create_project(req):
    _loopback(req)
    kw = {'name': req.body['name'], 'root_paths': req.body['root_paths']}
    if not req.answered():          # a repeat is answered from its row: nothing is searched
        p = world.new_project(here=_network_too(req), **kw)
        kw['walked'] = inspection.walk(p.root_paths)
    return 200, req.run(world.create_project, kw)


def add_project_folder(req):
    # no loopback check, unlike create_project: owner decision, any `admin` device
    kw = {'project_id': req.params['id'], 'path': req.body['path'],
          'expected_version': req.body['expected_version']}
    def add(pin):
        if req.answered():          # a repeat: nothing is asked of the disk
            return req.run(world.add_folder, kw)
        here, r = _network_too(req), req.api.resources
        with req.api.db.read() as conn:
            own = () if here else resources.own_folders(conn, r.registry, r.callers)
            _e, path = world.folder_to_add(conn, actor=_device(req), here=here, own=own,
                                           **kw, **pin)
        if not here and world.needs_pin(path):
            world.refuse_own_on_disk(path, own)
        return req.run(world.add_folder, dict(kw, walked=inspection.walk([path]), **pin))
    return _proven(req, add)


def remove_project_folder(req):
    return 200, req.run(world.remove_folder, {'project_id': req.params['id'],
                                              'path': req.body['path'],
                                              'expected_version': req.body['expected_version']})


def set_first_project_folder(req):
    return 200, req.run(world.set_first_folder, {
        'project_id': req.params['id'], 'path': req.body['path'],
        'expected_version': req.body['expected_version']})


def hide_project(req):
    return 200, req.run(world.set_hidden, {'project_id': req.params['id'],
                                           'hidden': req.body['hidden']})


def set_project_defaults(req):
    """What the tool offers is asked outside the transaction (a probe), as session
    creation does."""
    b = req.body
    kw = {'project_id': req.params['id'], 'expected_version': b['expected_version'],
          'resource_preferences': b.get('resource_preferences'),
          'session_defaults': b.get('session_defaults'),
          'harnesses': [h['id'] for h in req.api.resources.harnesses()]}
    sd = b.get('session_defaults') or {}
    if sd.get('harness_id') in kw['harnesses']:
        _a, kw['models'], kw['efforts'] = req.api.sessions.adapter(
            sd['harness_id'], account_id=sd.get('account_id') or None)
        kw['modes'] = req.api.sessions.modes(sd['harness_id'], kw['models'])
    return _proven(req, lambda pin: req.run(world.set_project_defaults, dict(kw, **pin)))


def set_project_private(req):
    kw = {'project_id': req.params['id'], 'private': req.body['private'],
          'expected_version': req.body['expected_version']}
    return _proven(req, lambda pin: req.run(world.set_private, dict(kw, **pin)))


def folder_suggestions(req):
    _loopback(req)                      # as adding a project
    return 200, folders.suggest(_one(req.query, 'text') or '')


def declare_constraint(req):
    b = req.body
    return 200, req.run(world.declare_constraint, {
        'project_id': req.params['id'], 'statement': b['statement'],
        'kind': b.get('kind'), 'spec': b.get('spec')})


def list_inspections(req):
    raw = _one(req.query, 'limit')
    limit = 50 if raw is None else _cursor(raw, 'limit')
    if not 1 <= limit <= 500:
        raise Invalid('limit', 'is 1..500')
    with req.api.db.read() as conn:
        return 200, {'inspections': world_status.inspections(conn, req.params['id'], limit)}


def repository_worktrees(req):
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
        path, executions_, sessions_ = worktrees.recorded(conn, req.params['id'])
    return 200, worktrees.listing(req.params['id'], path, executions_, sessions_, shown)


def repository_worktree_diff(req):
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
        path = worktrees.recorded(conn, req.params['id'])[0]
    tree, of = _one(req.query, 'tree') or '', _one(req.query, 'of') or ''
    got = worktrees.diff(req.params['id'], path, tree, of, shown)
    with req.api.db.read() as conn:
        got['review'] = reviews.view(conn, req.params['id'], tree, of, got, shown,
                                     'admin' in req.principal['scopes'])
    return 200, got


def review_worktree(req):
    b = req.body
    return 200, req.run(reviews.request_review, {
        'repository_id': req.params['id'], 'tree': b['tree'], 'of': b['of'],
        'rules': 'admin' in req.principal['scopes']})       # the scope that reads a CLAUDE.md


def repository_worktree_merge(req):
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
        recorded = worktree_merge.recorded(conn, req.params['id'])
    return 200, worktree_merge.preview(req.params['id'], recorded[0],
                                       _one(req.query, 'tree') or '', *recorded[1:], shown)


def merge_worktree(req):
    b = req.body
    asked = {k: b[k] for k in ('tree', 'head', 'into', 'into_head')}
    asked['repository_id'] = req.params['id']
    actor = _device(req)
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
        recorded = worktree_merge.recorded(conn, req.params['id'])
        # git comes first and the writer after it: a key of another request stops here
        req.api.db.writer.check_key(conn, '%s:%s' % (actor.id, b['idempotency_key']),
                                    worktree_merge.record, dict(asked, actor=actor))
    # git runs here, not in the writer: a merge is not one transaction
    said, merged = worktree_merge.merge(
        req.params['id'], recorded[0], b['tree'], b['head'], b['into'], b['into_head'],
        *recorded[1:], shown)
    if merged:
        try:
            req.run(worktree_merge.record, dict(asked, derived=merged))
        except Exception:
            # the commit is the truth and the event a note: never answer a merge with an error
            logging.getLogger('archeus.api').exception('a worktree merge was not recorded')
            said = dict(said, says='Merged as commit %s, but not recorded in Archeus. Nothing '
                                   'was pushed.' % said['commit'][:8])
    return 200, said


def _graph_bounds(req, default_depth):
    raw = _one(req.query, 'depth')
    depth = default_depth if raw is None else _cursor(raw, 'depth')
    if depth is not None and not 1 <= depth <= graph.DEPTH_MAX:
        raise Invalid('depth', 'is 1..%d' % graph.DEPTH_MAX)
    raw = _one(req.query, 'limit')
    limit = graph.LIMIT_DEFAULT if raw is None else _cursor(raw, 'limit')
    if not 1 <= limit <= graph.LIMIT_MAX:
        raise Invalid('limit', 'is 1..%d' % graph.LIMIT_MAX)
    return depth, limit


def world_graph(req):
    """A bounded neighbourhood of recorded relationships (p18-design-gate A6):
    `focus=<kind>:<id>` (the workspace when absent), read-only."""
    depth, limit = _graph_bounds(req, None)
    raw = _one(req.query, 'focus')
    focus = None
    if raw is not None:
        kind, _, fid = raw.partition(':')
        # credentials, devices, principals, events and accounts are never nodes (A2, A15)
        if kind not in graph.KINDS:
            raise Invalid('focus', 'is <kind>:<id> of a graph kind')
        if not ids.is_id(fid, kind):
            raise Invalid('focus', 'names a malformed %s id' % kind)
        focus = (kind, fid)
    with req.api.db.read() as conn:
        return 200, graph.world_graph(conn, focus, depth, limit)


def repository_graph(req):
    """The stored import graph of a repository, focused on a path (A5)."""
    depth, limit = _graph_bounds(req, 1)
    focus = _one(req.query, 'focus') or ''
    if (len(focus) > 1024 or '\\' in focus or focus.startswith('/') or ':' in focus
            or '//' in focus or focus.endswith('/') or '\x00' in focus
            or any(p in ('..', '.') for p in focus.split('/'))):
        raise Invalid('focus', 'is a path inside the repository')
    with req.api.db.read() as conn:
        return 200, graph.repository_graph(conn, req.params['id'], artifacts.get, focus, depth,
                                           limit)


def digest(req):
    with req.api.db.read() as conn:
        return 200, world_digest.digest(conn)


def ack_digest(req):
    return 200, req.run(world.ack_digest, {'up_to_seq': req.body['up_to_seq']}, keyed=False)


def get_context_package(req):
    with req.api.db.read() as conn:
        h = _read_homes(req, conn)
        return 200, queries.get_context_package(conn, req.params['id'], homes=h)


def preview_context(req):
    b = req.body
    kw = {k: b[k] for k in ('query', 'levels', 'limit_tokens') if b.get(k) is not None}
    if 'limit_tokens' in kw and (type(kw['limit_tokens']) is not int or kw['limit_tokens'] < 1):
        raise Invalid('limit_tokens', 'is an integer >= 1')
    with req.api.db.read() as conn:
        h, subject = _read_homes(req, conn), b['subject']
        body = context.assemble(conn, subject['kind'], subject['id'], homes=h, **kw)
        return 200, public_context(body, h)


def list_knowledge(req):
    with req.api.db.read() as conn:
        return 200, {'knowledge': queries.list_knowledge(
            conn, _one(req.query, 'project'), _one(req.query, 'state'), _one(req.query, 'type'),
            homes=_read_homes(req, conn))}


def search_titles(req):
    """P21 slice F (D7): the command bar's Core search, under `observe` like the
    three lists it reads."""
    needle = (_one(req.query, 'q') or '').strip()
    if not 1 <= len(needle) <= 200:
        raise Invalid('q', 'is 1..200 characters')
    with req.api.db.read() as conn:
        return 200, queries.search(conn, needle, homes=lambda: _read_homes(req, conn))


def get_knowledge(req):
    with req.api.db.read() as conn:
        return 200, queries.get_knowledge(conn, req.params['id'], homes=_read_homes(req, conn))


def _move(req):
    kw = {'knowledge_item_id': req.params['id']}
    for k in ('reason', 'expected_version'):
        if req.body.get(k) is not None:
            kw[k] = req.body[k]
    return kw


def confirm_knowledge(req):
    return 200, req.run(knowledge.confirm, _move(req))


def reject_knowledge(req):
    return 200, req.run(knowledge.reject, _move(req))


def retract_knowledge(req):
    return 200, req.run(knowledge.retract, _move(req))


def supersede_knowledge(req):
    return 200, req.run(knowledge.supersede, {'knowledge_item_id': req.params['id'],
                                              'title': req.body['title'],
                                              'text': req.body.get('text') or ''})


def forget_knowledge(req):
    b = req.body
    return 200, req.run(knowledge.forget, {
        'selector': b['selector'], 'mode': b.get('mode') or 'retract',
        'dry_run': True if b.get('dry_run') is None else b['dry_run']})


def consolidate_knowledge(req):
    """T-1093: the user's ask for one consolidation pass over a project's knowledge;
    the knowledge worker answers it, capped per day, with CANDIDATEs only."""
    b = req.body
    return 200, req.run(knowledge.request_consolidation, {
        'project_id': b['project_id'],
        'max_items': 20 if b.get('max_items') is None else b['max_items']})


def record_feedback(req):
    b = req.body
    return 200, req.run(knowledge.record_feedback, {
        'subject': b['subject'], 'signal': b['signal'], 'text': b.get('text') or '',
        'promote': b.get('promote')})


def import_meeting(req):
    _loopback(req)
    b = req.body
    with req.api.db.read() as conn:
        roots = world_status.project_roots(conn)
    if not ingest.under_roots(b['path'], roots):
        raise ValueError('the notes file is outside every project root')
    n = ingest.read_notes(b['path'], b.get('held_at'),
                          allow_undated=b.get('allow_undated') is True)
    return 200, req.run(knowledge.import_meeting, {
        'name': n['name'], 'held_at': n['held_at'], 'notes_sha256': n['sha256'],
        'notes_size': n['size'], 'imported_from': n['path'], 'project_id': b.get('project_id')})


def _read_homes(req, conn):
    r = req.api.resources
    return resources.homes(conn, r.registry, r.callers)


def list_route_decisions(req):
    with req.api.db.read() as conn:
        source = _one(req.query, 'source')
        if _one(req.query, 'latest') in ('1', 'true'):  # the documented boolean; a "latest" lookup: one at most
            one = queries.latest_route_decision(conn, source, purpose=_one(req.query, 'purpose'),
                                                homes=_read_homes(req, conn))
            return 200, {'route_decisions': [] if one is None else [one]}
        return 200, {'route_decisions': queries.route_decisions(
            conn, source, _one(req.query, 'purpose'), homes=_read_homes(req, conn))}


def get_route_decision(req):
    with req.api.db.read() as conn:
        return 200, queries.get_route_decision(conn, req.params['id'], homes=_read_homes(req, conn))


def list_provider_terms(req):
    with req.api.db.read() as conn:
        return 200, {'provider_terms': queries.provider_terms(
            conn, [c.id for c in real_callers()])}


def decide_provider_terms(req):
    b = req.body
    kw = {'harness_id': req.params['id'], 'headless': b['headless'],
          'rotation': b.get('rotation'), 'note': b.get('note') or ''}
    if b.get('expected_version') is not None:
        kw['expected_version'] = b['expected_version']
    return 200, req.run(own_calls.decide_provider_terms, kw)


def list_accounts(req):
    with req.api.db.read() as conn:
        return 200, {'accounts': resources.accounts(conn, _read_homes(req, conn))}


def register_account(req):
    """The adapter probes the login first (outside any transaction); the
    command records the account and the probe's answer."""
    _loopback(req)
    b = req.body
    probe = req.api.resources.probe(b['harness_id'], b.get('home_ref'))
    return 200, req.run(resources.register_account, {
        'harness_id': b['harness_id'], 'label': b['label'], 'auth_kind': b['auth_kind'],
        'home_ref': b.get('home_ref'), 'auth': probe})


def set_account_state(req):
    b = req.body
    with req.api.db.read() as conn:
        a = queries.get_account(conn, req.params['id'])
    probe = req.api.resources.probe(a['harness_id'], a['home_ref']) if b['enabled'] else None
    kw = {'account_id': req.params['id'], 'enabled': b['enabled'], 'auth': probe}
    if b.get('expected_version') is not None:
        kw['expected_version'] = b['expected_version']
    return 200, req.run(resources.set_account_enabled, kw)


def sign_in_account(req):
    """A terminal window with the tool's own sign-in, on this computer only (Q500)."""
    _loopback(req)
    return 200, req.api.sessions.sign_in(req.params['id'])


def set_resource_policy(req):
    """The adapter is asked what the account reports (outside any
    transaction); the command refuses a budget on any other measure."""
    b = req.body
    with req.api.db.read() as conn:
        a = queries.get_account(conn, req.params['id'])
    kw = dict({k: b[k] for k in resources.POLICY_FIELDS if k in b},
              account_id=req.params['id'], expected_version=b.get('expected_version'),
              usage_measures=req.api.resources.usage_measures(a['harness_id'], a['home_ref']))
    return _proven(req, lambda pin: req.run(resources.set_resource_policy, dict(kw, **pin)))


def get_claude_md(req):
    """An account's global CLAUDE.md as it is now, its kept versions, and with
    `version` one of those. Local only: the text goes to the person's screen."""
    _loopback(req)
    with req.api.db.read() as conn:
        return 200, instructions.read(conn, req.params['id'], _one(req.query, 'version'))


def save_claude_md(req):
    _loopback(req)
    b = req.body
    return 200, req.run(instructions.save, {
        'account_id': req.params['id'], 'base_hash': b['base_hash'], 'text': b['text']})


def restore_claude_md(req):
    _loopback(req)
    b = req.body
    return 200, req.run(instructions.restore, {
        'account_id': req.params['id'], 'base_hash': b['base_hash'], 'version': b['version']})


def get_project_claude_md(req):
    """A project's CLAUDE.md, the same answer as an account's."""
    _loopback(req)
    with req.api.db.read() as conn:
        return 200, instructions.read(conn, version=_one(req.query, 'version'),
                                      project_id=req.params['id'])


def get_loaded_claude_md(req):
    """Which CLAUDE.md files a session in this project loads: names, sizes and imports,
    never their text."""
    _loopback(req)
    with req.api.db.read() as conn:
        return 200, instructions.loaded(conn, req.params['id'], _one(req.query, 'account'),
                                        homes=_read_homes(req, conn))


def save_project_claude_md(req):
    _loopback(req)
    b = req.body
    return 200, req.run(instructions.save, {
        'project_id': req.params['id'], 'base_hash': b['base_hash'], 'text': b['text']})


def restore_project_claude_md(req):
    _loopback(req)
    b = req.body
    return 200, req.run(instructions.restore, {
        'project_id': req.params['id'], 'base_hash': b['base_hash'], 'version': b['version']})


def list_opt_ins(req):
    """P20 D6: every settings-source opt-in, in and out (read-only)."""
    with req.api.db.read() as conn:
        return 200, {'opt_ins': optins.listing(conn)}


def set_opt_in(req):
    """P20 D6 (ADR-0049): opt a source, plugin or MCP server in or out for an
    account's or a project's executions. `admin`, and a user device."""
    b = req.body
    if 'shown_digest' in b and 'digest' in b:
        raise Invalid('shown_digest', 'is not sent with digest')
    if 'opt_in_id' in b:
        if b['opted_in']:
            raise Invalid('opt_in_id', 'only switches off')
        return 200, req.run(loadable.switch_off, {
            'owner_id': b['owner_id'], 'kind': b['kind'], 'opt_in_id': b['opt_in_id'],
            'expected_version': b.get('expected_version')})
    extra = {k: b[k] for k in ('digest', 'shown_digest') if k in b}
    args = {'owner_id': b['owner_id'], 'kind': b['kind'], 'name': b['name'],
            'opted_in': b['opted_in'], 'expected_version': b.get('expected_version'), **extra}
    if 'shown_digest' in extra:
        if b['kind'] == 'mcp' and b['opted_in'] and not req.answered():
            with req.api.db.read() as conn:
                root = loadable.network_root(conn, b['owner_id'])
            if root:
                args['derived'] = [root, inspection.asked('mcp', root)]
        return 200, req.run(loadable.switch, args)
    return 200, req.run(optins.set_opt_in, args)


def list_loadable(req):
    """What is installed for an account or a project and whether runs load it."""
    with req.api.db.read() as conn:
        facts = loadable.facts(conn, _one(req.query, 'owner') or '')
    return 200, loadable.listing(facts, _network_too(req))


def list_hooks(req):
    """The hooks of an account or a project, command lines included: local only."""
    _loopback(req)
    with req.api.db.read() as conn:
        facts = loadable.facts(conn, _one(req.query, 'owner') or '')
        known = _read_homes(req, conn)
    return 200, hooklist.listing(facts, known)


def list_harnesses(req):
    """Each harness with its O7 start breaker, None when closed (T-106)."""
    hs, now = req.api.resources.harnesses(), time.time()
    with req.api.db.read() as conn:
        return 200, {'harnesses': [dict(h, breaker=resources.breaker(conn, h['id'], now),
                                        **req.api.sessions.offers(h))
                                   for h in hs]}


def list_updates(req):
    """P22-42: installed versions and the stored result of the last check."""
    return 200, req.api.sessions.offer_updates(updates.report())


def check_updates(req):
    """The one request that asks the release feeds; no transaction is open."""
    updates.check()
    return 200, req.api.sessions.offer_updates(updates.report())


def run_update(req):
    """A terminal window with the tool's own updater, on this computer only (fyq1811)."""
    _loopback(req)
    return 200, req.api.sessions.update_tool(req.params['id'])


def preview_disk_cleanup(req):
    """P22-43: what a clean-up would remove. A POST because the person starts it: no screen or
    sweep of the reads walks a disk on its own."""
    return 200, req.api.cleanup.preview()


def apply_disk_cleanup(req):
    return 200, req.api.cleanup.remove(_device(req), req.body['preview_id'], req.body['groups'])


def import_records(req):
    """`migrate import --records-only` (P22-H step H3): Core reads the snapshot from its own
    store. This computer only (Q507): `_loopback`, and a paired device keeps no `admin` here."""
    _loopback(req)
    try:
        run, batches = legacy_history.prepare(req.body['snapshot'], req.api.version)
    except legacy_inventory.Refused:
        raise Refused(404, 'snapshot_not_found') from None
    except legacy_records.Damaged as e:
        raise Refused(409, 'snapshot_damaged', {'why': str(e)}) from None
    state = req.run(legacy_history.start_run, {'run': run}, keyed=False)['state']
    already, added = state != 'SNAPSHOTTING', 0
    if not already:
        for batch in batches:       # one command each: the writer is free in between
            added += req.run(legacy_history.record_sources,
                             {'run_id': run['id'], 'batch': batch}, keyed=False)['added']
        state = req.run(legacy_history.finish_run, {'run_id': run['id']})['state']
    return 200, {'id': run['id'], 'state': state, 'snapshot_id': run['snapshot_id'],
                 'records': run['records'], 'added': added, 'already': already}


def migration_report(req):
    _loopback(req)
    with req.api.db.read() as conn:
        try:
            return 200, legacy_history.report(conn, req.params['id'])
        except errors.NotFound:
            raise Refused(404, 'run_not_found') from None


def list_models(req):
    with req.api.db.read() as conn:
        return 200, req.api.resources.models(conn, _read_homes(req, conn))


def set_mission_resources(req):
    b = req.body
    kw = {'mission_id': req.params['id'],
          'preferences': {k: b[k] for k in ('preferred_accounts', 'preferred_harnesses',
                                            'forbidden_accounts', 'forbidden_harnesses',
                                            'max_cost_band', 'max_parallel',
                                            'session_policy', 'from_session')
                          if b.get(k) is not None}}
    if b.get('expected_version') is not None:
        kw['expected_version'] = b['expected_version']
    return _proven(req, lambda pin: req.run(resources.set_mission_resources, dict(kw, **pin)))


def get_execution(req):
    with req.api.db.read() as conn:
        return 200, executions.view(conn, req.params['id'], homes=_read_homes(req, conn))


def execution_stream(req):
    """P16 (D4): the output tail of one execution, from a byte offset, redacted.
    The row is read in the snapshot; the stream file is read after it."""
    from ..core.execution import output
    raw = _one(req.query, 'from')
    offset = 0 if raw is None else _cursor(raw, 'from')
    with req.api.db.read() as conn:
        e = executions.entity(conn, req.params['id'])
        homes = _read_homes(req, conn)
    reg = req.api.resources.registry
    adapter = reg.get(e.harness_id) if e.harness_id in reg.ids() else None
    return 200, public_output(output.read(e, adapter, offset), homes)


def attention_items(req):
    """P16 (D3): what waits on the user, from rows."""
    from ..core.application import attention
    with req.api.db.read() as conn:
        return 200, attention.attention(conn, now=queries._now(), homes=_read_homes(req, conn))


def metrics_days(req):
    """P21 slice D Health (D2, D12): the newest finished days of metrics_daily."""
    from ..core import metrics
    raw = _one(req.query, 'days')
    days = 14 if raw is None else _cursor(raw, 'days')
    if not 1 <= days <= metrics.MAX_DAYS:
        raise Invalid('days', 'is 1..%d' % metrics.MAX_DAYS)
    with req.api.db.read() as conn:
        return 200, metrics.daily(conn, days)


def usage_by(req):
    """T-1098: what the usage ledger came to, by account, mission, project, day or learning pass. An
    account is shown as its public id, as everywhere else."""
    from ..core.application import outcomes
    by = _one(req.query, 'by') or 'account'
    if by not in outcomes.USAGE_BY:
        raise Invalid('by', 'is one of %s' % ', '.join(outcomes.USAGE_BY))
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
        out = outcomes.usage(conn, by, lambda key: system_value(
            {'account': key}, shown, path_keys=('account',))['account'])
        return 200, {'by': by, 'rows': system_value(out, shown, path_keys=('account',))}


def mission_timeline(req):
    """P16 (D5): the events of the mission's own rows, newest first."""
    from ..core.application import attention
    raw_b, raw_l = _one(req.query, 'before'), _one(req.query, 'limit')
    limit = 50 if raw_l is None else _cursor(raw_l, 'limit')
    if not 1 <= limit <= attention.MAX_TIMELINE:
        raise Invalid('limit', 'is 1..%d' % attention.MAX_TIMELINE)
    with req.api.db.read() as conn:
        return 200, attention.timeline(conn, req.params['id'],
                                       None if raw_b is None else _cursor(raw_b, 'before'),
                                       limit, homes=_read_homes(req, conn))


def mission_trace(req):
    """P21 slice C (p21-design-gate D3, D14): the mission's events, decisions
    and per-execution lanes, read together."""
    from ..core.application import trace
    with req.api.db.read() as conn:
        return 200, trace.trace(conn, req.params['id'], req.api.resources.registry,
                               homes=_read_homes(req, conn))


def mission_replay(req):
    """Replay & Recovery read: row evidence, settlement attribution and retention limits."""
    from ..core.application import replay
    with req.api.db.read() as conn:
        return 200, replay.replay(conn, req.params['id'], homes=_read_homes(req, conn))


def service_worker(req):
    return req.api.static.root_file('sw.js')


def manifest(req):
    return req.api.static.root_file('manifest.webmanifest')


def list_task_executions(req):
    with req.api.db.read() as conn:
        return 200, {'executions': executions.of_task(
            conn, req.params['id'], homes=_read_homes(req, conn))}


def stop_execution(req):
    return 200, req.run(req.api.executions.stop_execution,
                        {'execution_id': req.params['id']})


def stop_mission(req):
    return 200, req.run(req.api.executions.stop_mission, {'mission_id': req.params['id']})


def estop(req):
    """The sentinel first (every hook halts on it even if Core dies next), then
    the record; the execution thread kills every live process by identity."""
    from ..node.local import LocalNode
    LocalNode.engage_estop()
    out = req.run(req.api.executions.estop, {})
    return 200, dict(out, armed=False)


def rearm(req):
    """From a paired client, its PIN (D10): a wrong one counts toward the same
    proof lockout as an approval's (`_step_up_failed`). The sentinel file alone gates the
    e-stop; core.estopped and core.rearmed in the event log corroborate it, they do not read it."""
    from ..node.local import DANGLING_SENTINEL, LocalNode
    before = LocalNode.estop_token()
    if before == DANGLING_SENTINEL:     # the sentinel is a dangling link: clear it by hand first
        raise Refused(409, 'estop_sentinel_dangling')
    out = _with_step_up(req, req.body.get('step_up'),
                        lambda verdict: req.run(req.api.executions.rearm, {'step_up': verdict}))
    if req.replayed:            # nothing re-armed, and the answer says what Core is (T-107)
        return 200, dict(out, armed=not LocalNode.disarmed())
    LocalNode.clear_estop(before)               # an e-stop that engaged meanwhile keeps its sentinel
    return 200, out


# ── sessions and checkpoints (P12, p12-design-gate §19) ──

def _here(req):
    """Asked from this computer (`_loopback`'s test, as a question)."""
    return auth.loopback_peer(req.peer) and req.api.origin.local_host(req.headers.get('Host'))


def _device(req):
    from ..core.domain.values import Ref
    return Ref('user_device', req.principal['principal_id'])


def list_sessions(req):
    with req.api.db.read() as conn:
        return 200, {'sessions': sessions.listing(
            conn, project_id=_one(req.query, 'project'), mission_id=_one(req.query, 'mission'),
            state=_one(req.query, 'state'))}


def get_session(req):
    with req.api.db.read() as conn:
        return 200, sessions.view(conn, req.params['id'])


def session_brief(req):
    with req.api.db.read() as conn:
        h = lambda: _read_homes(req, conn)
        return 200, sessions.preview_brief(conn, req.params['id'], homes=h)


def session_transcript(req):
    try:
        offset = max(0, int(_one(req.query, 'offset') or 0))
    except ValueError:
        raise Refused(400, 'bad_request') from None
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
    return 200, req.api.sessions.transcript(req.params['id'], offset, shown)


def outside_conversations(req):
    try:
        offset = max(0, int(_one(req.query, 'offset') or 0))
    except ValueError:
        raise Refused(400, 'bad_request') from None
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
    return 200, req.api.sessions.outside(
        req.params['id'], shown, folder=_one(req.query, 'folder') or '',
        word=_one(req.query, 'q') or '', offset=offset,
        deleted=_one(req.query, 'deleted') in ('1', 'true'))


def session_file_versions(req):
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
    return 200, req.api.sessions.file_versions(req.params['id'], shown)


def session_file_diff(req):
    with req.api.db.read() as conn:
        shown = _read_homes(req, conn)
    return 200, req.api.sessions.file_diff(
        req.params['id'], _one(req.query, 'file') or '', _one(req.query, 'from_v') or '',
        _one(req.query, 'to_v') or '', shown)


def create_session(req):
    b = dict(req.body)
    key, launch = b.pop('idempotency_key'), b.pop('launch', None)
    b = {k: v for k, v in b.items() if v is not None}
    if isinstance(b.get('project_id'), str) and not b['project_id'].strip():
        del b['project_id']                                           # blank is no project (Q372)
    # outside every project only admin opens or names a session (Q372); adding a
    # conversation the account holds needs control only (Q490)
    if ('project_id' not in b and (launch or not b.get('provider_session_ref'))
            and 'admin' not in req.principal['scopes']):
        raise Refused(403, 'scope_required', {'scope': 'admin'})
    svc = req.api.sessions
    if launch:
        b.pop('provider_session_ref', None)
        return 200, svc.launch(_device(req), key=key, network=_network_too(req), **b)
    return 200, svc.register(_device(req), key=key, network=_network_too(req), **b)


def resume_session(req):
    b = req.body
    return 200, req.api.sessions.resume(
        _device(req), session_id=req.params['id'], request_id=b['request_id'],
        model=b.get('model'), effort=b.get('effort'),
        permission_mode=b.get('permission_mode'), here=_here(req),
        deliver_brief=bool(b.get('deliver_brief')), key=b['idempotency_key'],
        network=_network_too(req))


def handoff_session(req):
    b = req.body
    # it opens a new session in the same folder: the rule of create_session (Q372)
    if 'admin' not in req.principal['scopes'] and get_session(req)[1]['project_id'] is None:
        raise Refused(403, 'scope_required', {'scope': 'admin'})
    return 200, req.api.sessions.handoff(
        _device(req), source_session_id=req.params['id'], request_id=b['request_id'],
        harness_id=b['harness_id'], account_id=b.get('account_id'), model=b.get('model'),
        effort=b.get('effort'), permission_mode=b.get('permission_mode'), here=_here(req),
        reason=b.get('reason') or '', key=b['idempotency_key'],
        network=_network_too(req))


def link_session(req):
    return 200, req.run(sessions.link, {'session_id': req.params['id'],
                                        'mission_id': req.body.get('mission_id')})


def close_session(req):
    kw = {'session_id': req.params['id']}
    if req.body.get('reason'):
        kw['reason'] = req.body['reason']
    return 200, req.run(sessions.close, kw)


def rename_session(req):
    return 200, req.run(sessions.rename, {'session_id': req.params['id'],
                                          'title': req.body['title']})


def archive_session(req):
    return 200, req.run(sessions.archive, {'session_id': req.params['id'],
                                           'archived': req.body['archived']})


def delete_session(req):
    return 200, req.api.sessions.delete(_device(req), session_id=req.params['id'],
                                        expected_version=req.body['expected_version'],
                                        only_entry=bool(req.body.get('only_entry')))


def list_checkpoints(req):
    with req.api.db.read() as conn:
        h = lambda: _read_homes(req, conn)
        return 200, {'checkpoints': executions.checkpoints(conn, req.params['id'], homes=h)}


def handoff_execution(req):
    return 200, req.run(executions.handoff_execution, {'execution_id': req.params['id']})


def list_messages(req):
    with req.api.db.read() as conn:
        return 200, {'messages': queries.messages(conn, req.params['id'],
                                                  _one(req.query, 'after'),
                                                  homes=_read_homes(req, conn))}


def list_commands(req):
    return 200, {'commands': slash.catalogue()}


def post_message(req):
    """A user turn. One carrying the displayed approval card's `decision` is
    the card's decision (P19 S3, G1): the `approve` scope, the step-up and the
    hash exactly as `/decide`, decided in the same transaction as the turn."""
    b = req.body
    d = b.get('decision')
    if d is not None and b.get('confirm') is not None:
        raise ValueError('a message carries a decision or a confirmation, not both')
    if b.get('confirm') is not None:
        # a `stop` card's confirmation (P19 B10, C-33): the route's `control` scope. A
        # `cancel` card's also needs the step-up PIN (fyq1601, owner Q139): cancel drops
        # the mission's work and no resume brings it back
        confirm = {'text': b['text'], 'conversation_id': req.params['id'],
                   'message_id': b['confirm']['message_id']}
        if not _is_cancel(b['text']):
            return 200, req.run(req.api.conversations.confirm_by_message, confirm)
        return 200, _with_step_up(req, b.get('step_up'), lambda verdict: req.run(
            req.api.conversations.confirm_by_message, dict(confirm, step_up=verdict)))
    if d is None:
        kw = {'text': b['text'], 'conversation_id': req.params['id'],
              'in_reply_to': b.get('in_reply_to')}
        if b.get('command') is not None:
            kw['command'] = b['command']
        kw['homes'] = lambda conn: _read_homes(req, conn)     # a READ command's homes (writer thread)
        return 200, req.run(conversation.post_message, kw)
    if 'approve' not in req.principal['scopes']:
        raise Refused(403, 'scope_required', {'scope': 'approve'})
    out = _with_step_up(req, b.get('step_up'), lambda verdict: req.run(
        req.api.authorization.decide_by_message, {
            'text': b['text'], 'conversation_id': req.params['id'],
            'approval_id': d['approval_id'], 'action_hash': d['action_hash'],
            'expected_version': d.get('expected_version'), 'step_up': verdict}))
    decided = out.pop('decided')
    if decided.get('denied'):
        raise Refused(423, 'policy_denied', dict(decided['denied'],
                                                 approval_id=decided['approval_id']))
    return 200, out


def _is_cancel(text):
    """The confirmation text reads as the verb `cancel` (the grammar Core confirms by)."""
    from ..core.application import grammar
    p = grammar.parse(text) if isinstance(text, str) else None
    return p is not None and p.verb == 'cancel'


def get_intent(req):
    with req.api.db.read() as conn:
        return 200, queries.get_intent(conn, req.params['id'], homes=_read_homes(req, conn))


def clarify_intent(req):
    """A challenge's choice (`proceed` | `drop`), or the answer to a
    clarification as `text` — posted as a reply to the question, which the
    intent worker reads with the question in view."""
    b = req.body
    if (b.get('choice') is None) == (b.get('text') is None):
        raise Invalid('choice', 'give exactly one of choice and text')
    if b.get('choice') is not None:
        return 200, req.run(req.api.conversations.choose, {'intent_id': req.params['id'],
                                                           'choice': b['choice']})
    # a clarification is plain text: a READ command's answer has no message_id to return
    p = slash.parse(b['text']) if isinstance(b['text'], str) else None
    if p is not None and not isinstance(p, slash.Escaped):
        raise Invalid('text', 'a clarification is plain text; send the command as its own '
                              'message, or start with // to send the rest as text')
    with req.api.db.read() as conn:
        asked = queries.question_of(conn, req.params['id'])
    out = req.run(conversation.post_message, {
        'text': b['text'], 'conversation_id': asked['conversation_id'],
        'in_reply_to': asked['id']})
    return 200, {'reply_id': None, 'intent_id': None, 'resolution': None,
                 'message_id': out['message_id']}


def list_ideas(req):
    with req.api.db.read() as conn:
        return 200, {'ideas': queries.list_ideas(conn, _one(req.query, 'state'))}


# ── policy and approvals (P9, p9-design-gate §18) ──

def get_policies(req):
    with req.api.db.read() as conn:
        return 200, queries.policies(conn)


def create_rule(req):
    b = req.body
    kw = {k: b.get(k) for k in ('scope_level', 'scope_ref', 'action_class', 'decision', 'locked',
                                'match', 'boundary', 'expires_at', 'supersedes_rule_id')}
    kw.update(outside=b.get('outside') or 'ASK', note=b.get('note') or '')
    return _proven(req, lambda pin: req.run(req.api.authorization.create_rule, dict(kw, **pin)))


def retire_rule(req):
    return _proven(req, lambda pin: req.run(req.api.authorization.retire_rule,
                                            dict(pin, rule_id=req.params['id'])))


def retire_unused_rules(req):
    return 200, req.run(req.api.authorization.retire_unused_rules,
                        {'rule_ids': req.body['rule_ids']})


def set_profile(req):
    b = req.body
    kw = {'scope': b['scope'], 'profile': b['profile'], 'mission_id': b.get('mission_id')}
    return _proven(req, lambda pin: req.run(req.api.authorization.set_profile, dict(kw, **pin)))


def simulate_policy(req):
    b = req.body
    with req.api.db.read() as conn:
        return 200, req.api.authorization.simulate(
            conn, now=queries._now(), action=b['action'], mission_id=b.get('mission_id'),
            task_id=b.get('task_id'), stage=b.get('stage') or 'plan',
            extra_rules=b.get('extra_rules') or ())


def list_policy_decisions(req):
    with req.api.db.read() as conn:
        h = _read_homes(req, conn)
        return 200, {'policy_decisions': queries.list_policy_decisions(
            conn, _one(req.query, 'mission'), _one(req.query, 'stage'), homes=h)}


def get_policy_decision(req):
    with req.api.db.read() as conn:
        h = _read_homes(req, conn)
        return 200, queries.get_policy_decision(conn, req.params['id'], homes=h)


def list_approvals(req):
    with req.api.db.read() as conn:
        return 200, {'approvals': queries.list_approvals(
            conn, _one(req.query, 'state'), _one(req.query, 'mission'),
            homes=_read_homes(req, conn))}


def get_approval(req):
    with req.api.db.read() as conn:
        return 200, queries.get_approval(conn, req.params['id'], homes=_read_homes(req, conn))


def decide_approval(req):
    """The client echoes the `action_hash` it displayed (X02). A DENY found at
    approve time is recorded and answered `423 policy_denied`."""
    b = req.body
    out = _with_step_up(req, b.get('step_up'), lambda verdict: req.run(
        req.api.authorization.decide, {
            'approval_id': req.params['id'], 'decision': b['decision'],
            'action_hash': b['action_hash'], 'note': b.get('note'), 'step_up': verdict,
            'expected_version': b.get('expected_version')}))
    if out.get('denied'):
        raise Refused(423, 'policy_denied', dict(out['denied'], approval_id=out['approval_id']))
    return 200, out


def _proven(req, call):
    """A command that may ask this client's PIN (Q518): it judges whether it must. *call*
    runs it, adding what it is given to the arguments: the verdict, where a PIN was sent."""
    proof = req.body.get('step_up')
    if proof is None:
        return 200, call({})
    return 200, _with_step_up(req, proof, lambda verdict: call({'step_up': verdict}))


def _with_step_up(req, proof, call):
    """`call(verdict)`, with a paired client's PIN proof counted: it is reserved
    against the lockout before the command is queued, so a burst cannot run more
    than `LIMIT` guesses before the lockout lands (p15-design-gate §6.6, D19).
    A given PIN is checked here, on the HTTP thread, and the writer gets only the
    verdict (Q140); no PIN goes through as None. Whether the approval needed the
    proof, and whether this one was valid, is P9's guard; this is access control only."""
    from ..core.application import authorization
    device = req.principal['device_id']
    counted = proof is not None and req.principal['paired']
    if counted and (not _lockout_audit_owed(req) or not req.api.step_up.begin(device)):
        left = req.api.step_up.lock_of(device) if req.api.step_up.locked(device) else None
        wait = left[1] if left else 1
        raise Refused(429, 'step_up_locked', {'retry_after_s': wait},
                      headers={'Retry-After': str(wait)})
    try:
        try:
            verdict = None
            if proof is not None:
                verdict = authorization.pin_verdict(req.api.db, _device(req), proof)
            out = call(verdict)
        except errors.GuardFailed as e:
            if counted and 'step-up' in e.result.reason:
                _step_up_failed(req)
            raise
        if req.proven:
            req.api.step_up.reset(device)
        return out
    finally:
        if counted:
            req.api.step_up.end(device)


def _step_up_failed(req):
    """A paired client's wrong PIN proof, counted; the 5th in a row locks its proofs
    out for a wait and owes the lockout to the audit log (A-PIN-1206e). The device
    and its tokens are not revoked."""
    device = req.principal['device_id']
    if req.principal['paired'] and req.api.step_up.failed(device):
        # a correct proof may have reset the count since failed(): the lockout still
        # happened, so its row is owed; with no lock left its wait is unknown and it ends now
        wait, left = req.api.step_up.lock_of(device) or (None, 0)
        with _owed_lock:
            entry = _owed_audit.get(id(req.api.step_up))
            if entry is None or entry[0] is not req.api.step_up:
                entry = _owed_audit[id(req.api.step_up)] = (req.api.step_up, [])
            entry[1].append({'device_id': device, 'attempts': auth.StepUpFailures.LIMIT,
                             'wait_s': wait, 'ends_at': auth.iso_in(left)})
        _lockout_audit_owed(req)


# The lockout rows the writer has not taken yet, per StepUpFailures object, oldest
# first, and the rows a write is running for now. Kept here and not in StepUpFailures
# so the step-up stand-ins in the tests keep their methods. A row is claimed under
# _owed_lock and written outside it, so a slow write holds up no other request; a
# claimed row sits in one list only, so two requests never write it twice.
# ponytail: one global lock for the claim. A row the writer keeps refusing (its
# device is gone) is retried and logged on each pass, not given up: A-PIN-1206e says
# every lockout is written.
_owed_audit = {}
_writing_audit = {}
_owed_lock = threading.Lock()


def _lockout_audit_owed(req):
    """Write the lockout rows still owed, oldest first. A row the writer refuses stays
    owed and does not stop the rows behind it. False while this device has a row owed
    or being written: its lock stays armed and the request is refused, so a failing
    audit write never lets guesses through (fail closed). Other devices are not held."""
    step_up, device = req.api.step_up, req.principal['device_id']
    with _owed_lock:
        entry = _owed_audit.get(id(step_up))
        if entry is None or entry[0] is not step_up:
            return True
        owed = entry[1]
        claimed = owed[:]
        taken = list(claimed)
        del owed[:]
        if claimed:
            writing = _writing_audit.setdefault(id(step_up), [])
            writing.extend(claimed)
    kept = []
    try:
        while taken:
            row = taken[0]
            try:
                req.run(commands.record_step_up_lockout, row, keyed=False)
            except Exception as exc:
                log.warning('step-up lockout for %s is not in the audit log yet, retried on the next request: %s',
                            row['device_id'], exc)
                kept.append(row)
            taken.pop(0)
    finally:
        with _owed_lock:
            if claimed:
                for row in claimed:
                    writing.remove(row)
                owed[:0] = kept + taken
                if not writing:
                    _writing_audit.pop(id(step_up), None)
                    if not owed:
                        _owed_audit.pop(id(step_up), None)
            # read the live lists: a request that claimed nothing holds none, and the
            # lists it saw earlier may have been emptied and replaced since
            live = _owed_audit.get(id(step_up))
            pending = (live[1] if live and live[0] is step_up else []) + _writing_audit.get(id(step_up), [])
            armed = any(row['device_id'] == device for row in pending)
    return not armed


def list_verifications(req):
    with req.api.db.read() as conn:
        return 200, queries.list_verifications(conn, req.params['id'], homes=_read_homes(req, conn))


def get_verification(req):
    with req.api.db.read() as conn:
        return 200, queries.get_verification(conn, req.params['id'], homes=_read_homes(req, conn))


# ── P14: automations (p14-design-gate §17) ──

def list_automations(req):
    with req.api.db.read() as conn:
        return 200, automations.list_automations(conn, req.api.schedule_faults())


def get_automation(req):
    with req.api.db.read() as conn:
        h = lambda: _read_homes(req, conn)
        return 200, automations.get_automation(conn, req.params['id'], homes=h,
                                               schedule_faults=req.api.schedule_faults())


def simulate_automation(req):
    raw = _one(req.query, 'days')
    days = 30 if raw is None else _cursor(raw, 'days')
    if not 1 <= days <= 180:
        raise Invalid('days', 'is 1..180')
    with req.api.db.read() as conn:
        h = lambda: _read_homes(req, conn)
        return 200, automations.simulate(conn, req.params['id'], now=queries._now(), days=days, homes=h)


def get_automation_run(req):
    with req.api.db.read() as conn:
        h = lambda: _read_homes(req, conn)
        return 200, automations.explain(conn, req.params['id'], homes=h)


def create_automation(req):
    b = req.body
    kw = {k: b[k] for k in ('max_depth', 'rate_limit') if b.get(k) is not None}
    kw.update(name=b['name'], trigger=b['trigger'], template=b['template'],
              project_id=b.get('project_id'))
    return _proven(req, lambda pin: req.run(automations.create, dict(kw, **pin)))


def set_automation_state(req):
    b = req.body
    kw = {'automation_id': req.params['id'], 'action': b['action'],
          'expected_version': b.get('expected_version')}
    return _proven(req, lambda pin: req.run(automations.set_state, dict(kw, **pin)))


def decide_verification(req):
    b = req.body
    return 200, req.run(req.api.decisions.decide, {
        'verification_id': req.params['id'], 'decision': b['decision'],
        'note': b.get('note') or ''})


def list_reviews(req):
    with req.api.db.read() as conn:
        return 200, queries.list_reviews(conn, req.params['id'], homes=_read_homes(req, conn))


def review_mission(req):
    """A user's own review (state-machines §7: the user overrides a verdict by
    recording a second review)."""
    b = req.body
    return 200, req.run(req.api.decisions.review, {
        'mission_id': req.params['id'], 'verdict': b['verdict'], 'note': b.get('note') or '',
        'requirements_met': b.get('requirements_met') or [],
        'requirements_missing': b.get('requirements_missing') or []})


def waive_execution_handback(req):
    """fyq1594 (Q321): the waiver an incomplete hand-back needs before its mission's accept."""
    return 200, req.run(req.api.executions.waive_handback,
                        {'execution_id': req.params['id'], 'reason': req.body['reason']})


def abandon_integration(req):
    return 200, req.run(verification.abandon_integration, {
        'task_id': req.params['id'], 'reason': (req.body or {}).get('reason') or ''})


def revoke_device(req):
    # a paired device never cuts off this computer's own clients, so that one is always
    # left to revoke it from (fyq1815)
    if req.principal['paired'] and req.params['id'] != req.principal['device_id']:
        with req.api.db.read() as conn:
            mine = any(d['id'] == req.params['id'] and d['capabilities']['step_up'] == 'local'
                       for d in queries.devices(conn))       # 'local': not a paired client
        if mine:
            raise errors.NotPermitted('a paired device cannot revoke a client of this computer')
    out = req.run(commands.revoke_device, {'device_id': req.params['id']})
    req.api.sse.close_device(req.params['id'])          # before we answer (§3 D2)
    return 200, out


ROUTES = (
    Route('GET', '/', static_index, None, None, None, None),
    Route('GET', '/assets/*', static_asset, None, None, None, None),
    # P16 (p16-design-gate D6): the PWA's two root files, public like the page
    Route('GET', '/sw.js', service_worker, None, None, None, None),
    Route('GET', '/manifest.webmanifest', manifest, None, None, None, None),
    Route('GET', '/v1/health', health, 'observe', None, None, 'Health'),
    Route('GET', '/v1/metrics', metrics_days, 'observe', None, None, 'MetricsDaily'),
    Route('GET', '/v1/usage', usage_by, 'observe', None, None, 'Usage'),
    Route('GET', '/v1/version', version, 'observe', None, None, 'Version'),
    Route('GET', '/v1/missions', list_missions, 'observe', None, None, 'MissionList'),
    Route('GET', '/v1/missions/{id}', get_mission, 'observe', None, None, 'Mission'),
    Route('GET', '/v1/missions/{id}/plan', get_mission_plan, 'observe', None, None,
          'MissionPlan'),
    Route('GET', '/v1/plans/{id}', get_plan, 'observe', None, None, 'Plan'),
    # P19 S2 (p19-design-gate B4): only the plan in force, while it awaits approval
    Route('POST', '/v1/plans/{id}/edit', edit_plan, 'approve', 'required', schemas.EDIT_PLAN,
          'PlanEdited'),
    Route('POST', '/v1/missions', create_mission, 'control', 'required',
          schemas.CREATE_MISSION, 'Created'),
    Route('POST', '/v1/missions/{id}/pause', pause_mission, 'control', 'required',
          schemas.KEYED_VERSIONED, 'CommandResult'),
    Route('POST', '/v1/missions/{id}/resume', resume_mission, 'control', 'required',
          schemas.KEYED_VERSIONED, 'CommandResult'),
    # T-150 (a): a waiting (declined or unasked) mission asks to start again, once, by request
    Route('POST', '/v1/missions/{id}/start', start_mission, 'control', 'required',
          schemas.KEYED, 'CommandResult'),
    # P19.5 Core slice (ADR-0030, ADR-0042 §1): the same control scope as one mission's
    Route('POST', '/v1/missions/pause-all', pause_all, 'control', 'required',
          schemas.KEYED, 'PauseBatchResult'),
    Route('POST', '/v1/missions/resume-all', resume_all, 'control', 'required',
          schemas.KEYED, 'PauseBatchResult'),
    Route('POST', '/v1/missions/{id}/reprioritize', reprioritise_mission, 'control',
          'required', schemas.REPRIORITIZE, 'CommandResult'),
    Route('GET', '/v1/events', events, 'observe', None, None, 'EventPage'),
    Route('GET', '/v1/events/stream', events_stream, 'observe', None, None, 'StreamFrame'),
    Route('POST', '/v1/devices/launch/code', launch_code, 'admin', 'exempt', schemas.LAUNCH_CODE,
          'LaunchCode'),
    Route('POST', '/v1/devices/launch/redeem', launch_redeem, None, 'exempt', schemas.REDEEM,
          'Redeemed'),
    Route('POST', '/v1/devices/{id}/revoke', revoke_device, 'admin', 'required', schemas.KEYED,
          'CommandResult'),
    # P15: pairing, the client list, the resync anchor (p15-design-gate §18) —
    # access to the service only: no route here decides, routes or runs anything
    Route('POST', '/v1/devices/pair/start', pair_start, 'admin', 'exempt', schemas.PAIR_START,
          'PairingCode'),
    Route('POST', '/v1/devices/pair/redeem', pair_redeem, None, 'exempt', schemas.PAIR_REDEEM,
          'Paired'),
    Route('POST', '/v1/devices/pair/withdraw', pair_withdraw, 'admin', 'exempt',
          schemas.PAIR_WITHDRAW, 'PairWithdrawn'),
    Route('GET', '/v1/devices', list_devices, 'observe', None, None, 'DeviceList'),
    Route('GET', '/v1/sync', sync, 'observe', None, None, 'Sync'),
    # ── the world (P4) ──
    Route('GET', '/v1/status', status, 'observe', None, None, 'Status'),
    Route('GET', '/v1/projects', list_projects, 'observe', None, None, 'ProjectList'),
    Route('GET', '/v1/projects/{id}', get_project, 'observe', None, None, 'Project'),
    Route('POST', '/v1/projects', create_project, 'admin', 'required', schemas.CREATE_PROJECT,
          'ProjectCreated'),
    Route('POST', '/v1/projects/{id}/folders', add_project_folder, 'admin', 'required',
          schemas.ADD_FOLDER, 'ProjectCreated'),
    Route('POST', '/v1/projects/{id}/folders/remove', remove_project_folder, 'admin', 'required',
          schemas.FOLDER, 'Project'),
    Route('POST', '/v1/projects/{id}/folders/first', set_first_project_folder, 'admin',
          'required', schemas.FOLDER, 'Project'),
    Route('POST', '/v1/projects/{id}/hide', hide_project, 'control', 'required',
          schemas.HIDE_PROJECT, 'Project'),
    Route('POST', '/v1/projects/{id}/defaults', set_project_defaults, 'admin', 'required',
          schemas.PROJECT_DEFAULTS, 'Project'),
    Route('POST', '/v1/projects/{id}/private', set_project_private, 'admin', 'required',
          schemas.PROJECT_PRIVATE, 'Project'),
    Route('GET', '/v1/folders', folder_suggestions, 'admin', None, None, 'FolderSuggestions'),
    Route('POST', '/v1/projects/{id}/constraints', declare_constraint, 'control', 'required',
          schemas.DECLARE_CONSTRAINT, 'ConstraintDeclared'),
    # P18 (p18-design-gate A5, A6): the graph reads — GET, observe, read-only
    Route('GET', '/v1/world/graph', world_graph, 'observe', None, None, 'WorldGraph'),
    Route('GET', '/v1/repositories/{id}/graph', repository_graph, 'observe', None, None,
          'RepositoryGraph'),
    Route('GET', '/v1/repositories/{id}/inspections', list_inspections, 'observe', None, None,
          'InspectionList'),
    Route('GET', '/v1/repositories/{id}/worktrees', repository_worktrees, 'control', None,
          None, 'WorktreeList'),
    Route('GET', '/v1/repositories/{id}/worktrees/diff', repository_worktree_diff, 'control',
          None, None, 'WorktreeDiff'),
    Route('POST', '/v1/repositories/{id}/worktrees/review', review_worktree, 'control',
          'required', schemas.WORKTREE_REVIEW, 'WorktreeReviewRequested'),
    Route('GET', '/v1/repositories/{id}/worktrees/merge', repository_worktree_merge, 'admin',
          None, None, 'WorktreeMergePreview'),
    Route('POST', '/v1/repositories/{id}/worktrees/merge', merge_worktree, 'admin', 'required',
          schemas.WORKTREE_MERGE, 'WorktreeMerged'),
    Route('GET', '/v1/digest', digest, 'observe', None, None, 'Digest'),
    Route('POST', '/v1/digest/ack', ack_digest, 'control', None, schemas.ACK, 'Acked'),
    # ── context (P5) ──
    Route('GET', '/v1/context/{id}', get_context_package, 'observe', None, None,
          'ContextPackage'),
    Route('POST', '/v1/context/preview', preview_context, 'observe', None,
          schemas.CONTEXT_PREVIEW, 'ContextPreview'),
    # ── knowledge and own calls (P6) ──
    Route('GET', '/v1/knowledge', list_knowledge, 'observe', None, None, 'KnowledgeList'),
    Route('GET', '/v1/search', search_titles, 'observe', None, None, 'SearchResult'),
    Route('GET', '/v1/knowledge/{id}', get_knowledge, 'observe', None, None,
          'KnowledgeDetail'),
    Route('POST', '/v1/knowledge/{id}/confirm', confirm_knowledge, 'control', 'required',
          schemas.KNOWLEDGE_MOVE, 'KnowledgeChanged'),
    Route('POST', '/v1/knowledge/{id}/reject', reject_knowledge, 'control', 'required',
          schemas.KNOWLEDGE_MOVE, 'KnowledgeChanged'),
    Route('POST', '/v1/knowledge/{id}/retract', retract_knowledge, 'control', 'required',
          schemas.KNOWLEDGE_MOVE, 'KnowledgeChanged'),
    Route('POST', '/v1/knowledge/{id}/supersede', supersede_knowledge, 'control', 'required',
          schemas.SUPERSEDE, 'KnowledgeChanged'),
    Route('POST', '/v1/knowledge/forget', forget_knowledge, 'control', 'required',
          schemas.FORGET, 'Forgotten'),
    Route('POST', '/v1/knowledge/consolidate', consolidate_knowledge, 'control', 'required',
          schemas.CONSOLIDATE, 'ConsolidationRequested'),
    Route('POST', '/v1/feedback', record_feedback, 'control', 'required', schemas.FEEDBACK,
          'FeedbackRecorded'),
    Route('POST', '/v1/meetings/import', import_meeting, 'admin', 'required',
          schemas.IMPORT_MEETING, 'MeetingImported'),
    Route('GET', '/v1/route-decisions', list_route_decisions, 'observe', None, None,
          'RouteDecisionList'),
    Route('GET', '/v1/route-decisions/{id}', get_route_decision, 'observe', None, None,
          'RouteDecision'),
    Route('GET', '/v1/provider-terms', list_provider_terms, 'observe', None, None,
          'ProviderTermsList'),
    Route('POST', '/v1/provider-terms/{id}', decide_provider_terms, 'admin', 'required',
          schemas.PROVIDER_TERMS, 'ProviderTermsDecided'),
    # P10: resources and routing (p10-design-gate §10)
    Route('GET', '/v1/harnesses', list_harnesses, 'observe', None, None, 'HarnessList'),
    Route('GET', '/v1/accounts', list_accounts, 'observe', None, None, 'AccountList'),
    Route('GET', '/v1/models', list_models, 'observe', None, None, 'ModelList'),
    Route('GET', '/v1/updates', list_updates, 'observe', None, None, 'UpdateList'),
    Route('POST', '/v1/updates/check', check_updates, 'control', None, schemas.EMPTY,
          'UpdateList'),
    Route('POST', '/v1/updates/{id}/run', run_update, 'admin', None, schemas.EMPTY,
          'UpdateOpened'),
    Route('POST', '/v1/disk-cleanup/preview', preview_disk_cleanup, 'control', None, schemas.EMPTY,
          'DiskPreview'),
    Route('POST', '/v1/disk-cleanup/apply', apply_disk_cleanup, 'admin', 'required',
          schemas.APPLY_DISK_CLEANUP, 'DiskResult'),
    Route('POST', '/v1/migrations', import_records, 'admin', 'required', schemas.IMPORT_RECORDS,
          'MigrationRecorded'),
    Route('GET', '/v1/migrations/{id}', migration_report, 'admin', None, None, 'MigrationReport'),
    Route('POST', '/v1/accounts', register_account, 'admin', 'required',
          schemas.REGISTER_ACCOUNT, 'Account'),
    Route('POST', '/v1/accounts/{id}/state', set_account_state, 'admin', 'required',
          schemas.ACCOUNT_STATE, 'Account'),
    Route('POST', '/v1/accounts/{id}/sign-in', sign_in_account, 'admin', None, schemas.EMPTY,
          'SignInOpened'),
    Route('GET', '/v1/accounts/{id}/claude-md', get_claude_md, 'admin', None, None, 'ClaudeMd'),
    Route('POST', '/v1/accounts/{id}/claude-md', save_claude_md, 'admin', 'required',
          schemas.SAVE_CLAUDE_MD, 'ClaudeMdSaved'),
    Route('POST', '/v1/accounts/{id}/claude-md/restore', restore_claude_md, 'admin', 'required',
          schemas.RESTORE_CLAUDE_MD, 'ClaudeMdSaved'),
    Route('GET', '/v1/projects/{id}/claude-md', get_project_claude_md, 'admin', None, None,
          'ClaudeMd'),
    Route('GET', '/v1/projects/{id}/claude-md/loaded', get_loaded_claude_md, 'admin', None,
          None, 'LoadedClaudeMd'),
    Route('POST', '/v1/projects/{id}/claude-md', save_project_claude_md, 'admin', 'required',
          schemas.SAVE_CLAUDE_MD, 'ClaudeMdSaved'),
    Route('POST', '/v1/projects/{id}/claude-md/restore', restore_project_claude_md, 'admin',
          'required', schemas.RESTORE_CLAUDE_MD, 'ClaudeMdSaved'),
    Route('POST', '/v1/resource-policies/{id}', set_resource_policy, 'admin', 'required',
          schemas.RESOURCE_POLICY, 'ResourcePolicy'),
    Route('POST', '/v1/missions/{id}/resources', set_mission_resources, 'admin', 'required',
          schemas.MISSION_RESOURCES, 'Mission'),
    # P20 D6 (ADR-0049): what an execution may load from its settings sources
    Route('GET', '/v1/opt-ins', list_opt_ins, 'observe', None, None, 'OptInList'),
    Route('GET', '/v1/opt-ins/available', list_loadable, 'control', None, None,
          'Loadable'),
    Route('GET', '/v1/opt-ins/hooks', list_hooks, 'admin', None, None, 'HookList'),
    Route('POST', '/v1/opt-ins', set_opt_in, 'admin', 'required', schemas.SET_OPT_IN,
          'OptInChanged'),
    # P11: executions (p11-design-gate §21)
    Route('GET', '/v1/executions/{id}', get_execution, 'observe', None, None, 'Execution'),
    Route('GET', '/v1/tasks/{id}/executions', list_task_executions, 'observe', None, None,
          'ExecutionList'),
    Route('POST', '/v1/tasks/{id}/cancel', cancel_task, 'control', 'required',
          schemas.CANCEL_TASK, 'TaskCancelled'),
    # P16 (p16-design-gate D4): an execution's output tail, read-only and redacted
    Route('GET', '/v1/executions/{id}/stream', execution_stream, 'observe', None, None,
          'ExecutionOutput'),
    Route('POST', '/v1/executions/{id}/stop', stop_execution, 'control', 'required',
          schemas.KEYED, 'ExecutionStopped'),
    Route('POST', '/v1/missions/{id}/stop', stop_mission, 'control', 'required',
          schemas.KEYED, 'MissionStopped'),
    Route('POST', '/v1/estop', estop, 'control', 'required', schemas.KEYED, 'Estopped'),
    Route('POST', '/v1/rearm', rearm, 'control', 'required', schemas.REARM, 'Rearmed'),
    # P12: sessions and checkpoints (p12-design-gate §19)
    Route('GET', '/v1/sessions', list_sessions, 'observe', None, None, 'SessionList'),
    Route('GET', '/v1/sessions/{id}', get_session, 'observe', None, None, 'Session'),
    Route('GET', '/v1/sessions/{id}/brief', session_brief, 'observe', None, None,
          'SessionBrief'),
    Route('GET', '/v1/accounts/{id}/conversations', outside_conversations, 'control', None,
          None, 'OutsideConversations'),
    Route('GET', '/v1/sessions/{id}/transcript', session_transcript, 'control', None, None,
          'SessionTranscript'),
    Route('GET', '/v1/sessions/{id}/file-versions', session_file_versions, 'control', None,
          None, 'SessionFileVersions'),
    Route('GET', '/v1/sessions/{id}/file-versions/diff', session_file_diff, 'control', None,
          None, 'SessionFileDiff'),
    Route('POST', '/v1/sessions', create_session, 'control', 'required',
          schemas.CREATE_SESSION, 'SessionOutcome'),
    Route('POST', '/v1/sessions/{id}/resume', resume_session, 'control', 'required',
          schemas.RESUME_SESSION, 'SessionOutcome'),
    Route('POST', '/v1/sessions/{id}/handoff', handoff_session, 'control', 'required',
          schemas.HANDOFF_SESSION, 'SessionOutcome'),
    Route('POST', '/v1/sessions/{id}/link', link_session, 'control', 'required',
          schemas.LINK_SESSION, 'Session'),
    Route('POST', '/v1/sessions/{id}/close', close_session, 'control', 'required',
          schemas.CLOSE_SESSION, 'Session'),
    Route('POST', '/v1/sessions/{id}/rename', rename_session, 'control', 'required',
          schemas.RENAME_SESSION, 'Session'),
    Route('POST', '/v1/sessions/{id}/archive', archive_session, 'control', 'required',
          schemas.ARCHIVE_SESSION, 'Session'),
    Route('POST', '/v1/sessions/{id}/delete', delete_session, 'admin', 'required',
          schemas.DELETE_SESSION, 'Session'),
    Route('GET', '/v1/executions/{id}/checkpoints', list_checkpoints, 'observe', None, None,
          'CheckpointList'),
    Route('POST', '/v1/executions/{id}/handoff', handoff_execution, 'control', 'required',
          schemas.KEYED, 'ExecutionStopped'),
    # P7: conversation and intent (p7-design-gate §9)
    Route('GET', '/v1/conversations/{id}/messages', list_messages, 'observe', None, None,
          'MessageList'),
    Route('POST', '/v1/conversations/{id}/messages', post_message, 'control', 'required',
          schemas.POST_MESSAGE, 'MessagePosted | ReadAnswer'),
    Route('GET', '/v1/chat/commands', list_commands, 'observe', None, None, 'CommandList'),
    Route('GET', '/v1/intents/{id}', get_intent, 'observe', None, None, 'Intent'),
    Route('POST', '/v1/intents/{id}/clarify', clarify_intent, 'control', 'required',
          schemas.CLARIFY, 'Replied'),
    Route('GET', '/v1/ideas', list_ideas, 'observe', None, None, 'IdeaList'),
    Route('GET', '/v1/policies', get_policies, 'observe', None, None, 'Policies'),
    Route('POST', '/v1/policies/rules', create_rule, 'admin', 'required',
          schemas.CREATE_RULE, 'RuleWritten'),
    Route('POST', '/v1/policies/rules/{id}/retire', retire_rule, 'admin', 'required',
          schemas.RETIRE_RULE, 'RuleWritten'),
    Route('POST', '/v1/policies/rules/retire-unused', retire_unused_rules, 'admin', 'required',
          schemas.RETIRE_UNUSED, 'RulesRetired'),
    Route('POST', '/v1/policies/profile', set_profile, 'admin', 'required',
          schemas.SET_PROFILE, 'ProfileSet'),
    Route('POST', '/v1/policies/simulate', simulate_policy, 'observe', None, schemas.SIMULATE,
          'Simulation'),
    Route('GET', '/v1/policy-decisions', list_policy_decisions, 'observe', None, None,
          'PolicyDecisionList'),
    Route('GET', '/v1/policy-decisions/{id}', get_policy_decision, 'observe', None, None,
          'PolicyDecision'),
    Route('GET', '/v1/approvals', list_approvals, 'observe', None, None, 'ApprovalList'),
    Route('GET', '/v1/approvals/{id}', get_approval, 'observe', None, None, 'Approval'),
    Route('POST', '/v1/approvals/{id}/decide', decide_approval, 'approve', 'required',
          schemas.DECIDE, 'Decided'),
    # P13: verification and review (p13-design-gate §21)
    Route('GET', '/v1/missions/{id}/verifications', list_verifications, 'observe', None, None,
          'VerificationList'),
    Route('GET', '/v1/verifications/{id}', get_verification, 'observe', None, None,
          'Verification'),
    Route('POST', '/v1/verifications/{id}/decide', decide_verification, 'approve', 'required',
          schemas.DECIDE_VERIFICATION, 'VerificationDecided'),
    Route('GET', '/v1/missions/{id}/reviews', list_reviews, 'observe', None, None,
          'ReviewList'),
    Route('POST', '/v1/missions/{id}/review', review_mission, 'approve', 'required',
          schemas.USER_REVIEW, 'ReviewRecorded'),
    Route('POST', '/v1/tasks/{id}/integration/abandon', abandon_integration, 'control',
          'required', schemas.ABANDON_INTEGRATION, 'IntegrationAbandoned'),
    # fyq1594 (Q321): waives an incomplete hand-back; approve, as the review that accepts
    Route('POST', '/v1/executions/{id}/handback/waive', waive_execution_handback, 'approve',
          'required', schemas.HANDBACK_WAIVER, 'HandbackWaived'),
    # P14: automations (p14-design-gate §17) — no route appends an event, runs one
    # now, or approves anything: an automation only asks for missions
    # P16 (p16-design-gate D3, D5): what waits on the user, and a mission's own events
    Route('GET', '/v1/attention', attention_items, 'observe', None, None, 'Attention'),
    Route('GET', '/v1/missions/{id}/timeline', mission_timeline, 'observe', None, None,
          'Timeline'),
    # P21 slice C (p21-design-gate D3, D14): the mission's trace
    Route('GET', '/v1/missions/{id}/trace', mission_trace, 'observe', None, None, 'Trace'),
    Route('GET', '/v1/missions/{id}/replay', mission_replay, 'observe', None, None, 'Replay'),
    Route('GET', '/v1/automations', list_automations, 'observe', None, None, 'AutomationList'),
    Route('GET', '/v1/automations/{id}', get_automation, 'observe', None, None, 'Automation'),
    Route('GET', '/v1/automations/{id}/simulate', simulate_automation, 'observe', None, None,
          'AutomationSimulation'),
    Route('GET', '/v1/automation-runs/{id}', get_automation_run, 'observe', None, None,
          'AutomationExplanation'),
    Route('POST', '/v1/automations', create_automation, 'admin', 'required',
          schemas.CREATE_AUTOMATION, 'AutomationWritten'),
    Route('POST', '/v1/automations/{id}/state', set_automation_state, 'admin', 'required',
          schemas.AUTOMATION_STATE, 'AutomationWritten'),
)

#: R1-A (ADR-0053; T-053 §4 P1, P2, P7): every route's class. PV-20 §3.6 is the
#: canonical privileged list and this is its route projection; a route whose
#: class is unclear counts as privileged. Every observe-scoped route is
#: 'observe' (a read, or a query that writes nothing); every other route is
#: named below, and a test fails on one that is not.
_NAMED = {
    'public': ('GET /', 'GET /assets/*', 'GET /sw.js', 'GET /manifest.webmanifest'),
    # creates or extends a credential: only the user's origin reaches the code
    'authority': ('POST /v1/devices/launch/code', 'POST /v1/devices/launch/redeem',
                  'POST /v1/devices/pair/start', 'POST /v1/devices/pair/redeem'),
    # presentation state, monotone and replayable (p15-design-gate D18)
    'ordinary': ('POST /v1/digest/ack',),
    'privileged': (
        'POST /v1/migrations', 'GET /v1/migrations/{id}',
        'POST /v1/missions', 'POST /v1/missions/{id}/pause', 'POST /v1/missions/{id}/resume',
        'POST /v1/missions/{id}/start',
        'POST /v1/missions/pause-all', 'POST /v1/missions/resume-all',
        'POST /v1/missions/{id}/reprioritize', 'POST /v1/missions/{id}/stop',
        'POST /v1/executions/{id}/stop', 'POST /v1/estop', 'POST /v1/rearm',
        'POST /v1/sessions/{id}/handoff', 'POST /v1/executions/{id}/handoff',
        'POST /v1/sessions', 'POST /v1/sessions/{id}/resume', 'POST /v1/sessions/{id}/link',
        'POST /v1/sessions/{id}/close', 'POST /v1/sessions/{id}/rename',
        'POST /v1/sessions/{id}/archive', 'POST /v1/sessions/{id}/delete',
        'POST /v1/plans/{id}/edit', 'POST /v1/approvals/{id}/decide',
        'POST /v1/verifications/{id}/decide', 'POST /v1/missions/{id}/review',
        'POST /v1/tasks/{id}/integration/abandon', 'POST /v1/executions/{id}/handback/waive',
        'POST /v1/tasks/{id}/cancel',
        'POST /v1/policies/rules', 'POST /v1/policies/rules/{id}/retire',
        'POST /v1/policies/rules/retire-unused', 'POST /v1/policies/profile',
        'POST /v1/devices/{id}/revoke', 'POST /v1/devices/pair/withdraw',
        'POST /v1/projects', 'POST /v1/projects/{id}/folders', 'POST /v1/provider-terms/{id}',
        'POST /v1/projects/{id}/folders/remove', 'POST /v1/projects/{id}/folders/first',
        'POST /v1/projects/{id}/hide', 'GET /v1/folders',
        'POST /v1/accounts', 'POST /v1/accounts/{id}/state', 'POST /v1/resource-policies/{id}',
        'POST /v1/accounts/{id}/sign-in',
        'GET /v1/accounts/{id}/claude-md', 'POST /v1/accounts/{id}/claude-md',
        'GET /v1/sessions/{id}/transcript', 'GET /v1/accounts/{id}/conversations',
        'GET /v1/sessions/{id}/file-versions', 'GET /v1/sessions/{id}/file-versions/diff',
        'GET /v1/repositories/{id}/worktrees', 'GET /v1/repositories/{id}/worktrees/diff',
        'POST /v1/repositories/{id}/worktrees/review',
        'GET /v1/repositories/{id}/worktrees/merge',
        'POST /v1/repositories/{id}/worktrees/merge',
        'POST /v1/accounts/{id}/claude-md/restore',
        'GET /v1/opt-ins/available', 'GET /v1/opt-ins/hooks',
        'GET /v1/projects/{id}/claude-md', 'POST /v1/projects/{id}/claude-md',
        'GET /v1/projects/{id}/claude-md/loaded',
        'POST /v1/projects/{id}/claude-md/restore',
        'POST /v1/missions/{id}/resources', 'POST /v1/projects/{id}/defaults',
        'POST /v1/projects/{id}/private',
        'POST /v1/opt-ins', 'POST /v1/automations',
        'POST /v1/updates/check', 'POST /v1/updates/{id}/run',
        'POST /v1/disk-cleanup/preview', 'POST /v1/disk-cleanup/apply',
        'POST /v1/automations/{id}/state', 'POST /v1/meetings/import',
        # unclear against §3.6, so privileged
        'POST /v1/projects/{id}/constraints', 'POST /v1/conversations/{id}/messages',
        'POST /v1/intents/{id}/clarify', 'POST /v1/knowledge/{id}/confirm',
        'POST /v1/knowledge/{id}/reject', 'POST /v1/knowledge/{id}/retract',
        'POST /v1/knowledge/{id}/supersede', 'POST /v1/knowledge/forget',
        'POST /v1/knowledge/consolidate', 'POST /v1/feedback'),
}
CLASS = {**{(r.method, r.path): 'observe' for r in ROUTES if r.scope == 'observe'},
         **{tuple(k.split(' ', 1)): c for c, keys in _NAMED.items() for k in keys}}
PRIVILEGED = frozenset(k for k, c in CLASS.items() if c in ('privileged', 'authority'))

#: The only routes a paired device keeps `admin` on (fyq1815, p15-design-gate §6.5). Server
#: drops the scope from the request everywhere else, so a new route is refused until listed
#: here. A command's own check reads the stored principal, which keeps `admin`.
PAIRED_ADMIN = frozenset(tuple(k.split(' ', 1)) for k in (
    'POST /v1/devices/{id}/revoke', 'POST /v1/projects/{id}/folders',
    'POST /v1/projects/{id}/folders/remove', 'POST /v1/projects/{id}/folders/first',
    'GET /v1/repositories/{id}/worktrees/merge', 'POST /v1/repositories/{id}/worktrees/merge',
    'POST /v1/projects/{id}/defaults', 'POST /v1/projects/{id}/private',
    'POST /v1/resource-policies/{id}', 'POST /v1/missions/{id}/resources',
    'POST /v1/policies/rules', 'POST /v1/policies/rules/{id}/retire',
    'POST /v1/policies/rules/retire-unused', 'POST /v1/policies/profile',
    'POST /v1/automations', 'POST /v1/automations/{id}/state',
    # a `control` route: its one inner check, the session a mission starts from, is a choice
    # the missions/{id}/resources route above already gives
    'POST /v1/missions'))

#: The query parameters each GET route reads (for the docs and the client).
QUERY = {'/v1/missions': ('state', 'project'), '/v1/events': ('after', 'limit'),
         '/v1/sessions': ('project', 'mission', 'state'),
         '/v1/sessions/{id}/transcript': ('offset',),
         '/v1/accounts/{id}/conversations': ('folder', 'q', 'offset', 'deleted'),
         '/v1/sessions/{id}/file-versions/diff': ('file', 'from_v', 'to_v'),
         '/v1/events/stream': ('after', 'project', 'type'), '/v1/status': ('project',),
         '/v1/repositories/{id}/inspections': ('limit',),
         '/v1/repositories/{id}/worktrees/diff': ('tree', 'of'),
         '/v1/repositories/{id}/worktrees/merge': ('tree',),
         '/v1/opt-ins/available': ('owner',),
         '/v1/opt-ins/hooks': ('owner',),
         '/v1/accounts/{id}/claude-md': ('version',),
         '/v1/projects/{id}/claude-md': ('version',),
         '/v1/projects/{id}/claude-md/loaded': ('account',),
         '/v1/knowledge': ('project', 'state', 'type'), '/v1/search': ('q',),
         '/v1/metrics': ('days',),
         '/v1/usage': ('by',),
         '/v1/folders': ('text',),
         '/v1/route-decisions': ('source', 'purpose', 'latest'),
         '/v1/conversations/{id}/messages': ('after',), '/v1/ideas': ('state',),
         '/v1/policy-decisions': ('mission', 'stage'), '/v1/approvals': ('state', 'mission'),
         '/v1/automations/{id}/simulate': ('days',),
         '/v1/executions/{id}/stream': ('from',),
         '/v1/missions/{id}/timeline': ('before', 'limit'),
         '/v1/world/graph': ('focus', 'depth', 'limit'),
         '/v1/repositories/{id}/graph': ('focus', 'depth', 'limit')}

STREAM = '/v1/events/stream'

#: The commands a client may replay from an offline queue (p15-design-gate §12,
#: D18): only the digest ack, which is monotone. Every other command sent with
#: `X-Archeus-Queued` is refused `409 queued_intent_refused`, unwritten.
REPLAYABLE = frozenset({('POST', '/v1/digest/ack')})


def _compile(path):
    if path.endswith('/*'):
        return re.compile(r'^%s/(?P<path>.+)\Z' % re.escape(path[:-2]))
    parts = re.split(r'\{(\w+)\}', path)
    rx = ''.join(re.escape(p) if i % 2 == 0 else '(?P<%s>[^/]+)' % p
                 for i, p in enumerate(parts))
    return re.compile(r'^%s\Z' % rx)


_COMPILED = [(r, _compile(r.path)) for r in ROUTES]


def match(method, path):
    """(route, params) for a request; raises Refused 404 / 405."""
    known = False
    for route, rx in _COMPILED:
        m = rx.match(path)
        if m:
            known = True
            if route.method == method:
                return route, m.groupdict()
    if known:
        raise Refused(405, 'method_not_allowed')
    raise Refused(404, 'not_found')
