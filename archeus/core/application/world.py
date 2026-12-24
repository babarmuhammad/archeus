"""World commands (P4, p4-design-gate §3.2): projects, repositories,
constraints, inspections, assessments and the digest cursor.

Each is `command(tx, **kwargs)` run by the writer, like every other command:
one transaction, the rows and the events recording them together. Discovery
of a project's repositories runs inside `create_project` so that an
idempotent replay is a replay: the key's hash covers what the client asked
for (name, roots), never what the filesystem said at the time.

Who may call what is the route scope's (admin for `create_project`, D7, and
for `add_folder`);
the inspection and assessment commands are the world worker's, acting as
Core's system principal.
"""

import json
import logging
import os
from datetime import datetime, timezone

from ...infra import folders
from ...infra.db import rows
from ...infra.eventlog import outbox
from ..domain import entities, guards, ids
from ..domain.events import new_event
from ..domain.values import Ref
from ..world import drift, inspection
from . import authorization as A, lifecycle
from .commands import AUTO_APPROVE_CEILING
from .queries import view

log = logging.getLogger(__name__)

#: Failures that say nothing about the repository, so they do not count
#: against the retry cap: the walk raced a commit, or Core died under it.
UNCOUNTED = ('revision_moved_during', 'core_restarted')
MAX_ATTEMPTS = 3


class Conflict(ValueError):
    """The thing already exists under another owner (`409 conflict`)."""

    def __init__(self, why, detail=None):
        super().__init__(why)
        self.detail = detail or {}


def _project(conn, project_id):
    row = rows.get(conn, entities.Project, project_id)
    if row is None:
        raise lifecycle.NotFound(project_id)
    return row


def carries_constraint(item):
    """A knowledge item that drift checks: every ARCHITECTURE item (a prose one is
    reported as uncheckable) and every DECISION that carries a constraint."""
    return item.type == 'ARCHITECTURE' or (item.type == 'DECISION'
                                           and item.constraint is not None)


def constraints(conn, project_id):
    """The project's CONFIRMED constraint items, as drift reads them."""
    out = []
    for r in rows.where(conn, entities.KnowledgeItem, project_id=project_id):
        k = r.entity
        if k.state != 'CONFIRMED':
            continue
        if carries_constraint(k):
            out.append({'id': k.id, 'version': r.version, 'statement': k.title,
                        'constraint': k.constraint})
    return out


def completed_inspection(conn, repository_id, revision):
    """The one COMPLETED inspection of *revision* by the current extractor."""
    hits = [r for r in rows.where(conn, entities.RepositoryInspection,
                                  repository_id=repository_id,
                                  extractor_version=inspection.EXTRACTOR_VERSION)
            if r.entity.state == 'COMPLETED' and r.entity.revision == revision]
    return hits[0] if hits else None


# ── projects and repositories ──────────────────────────────────────────────

#: discovery walks every root inside the writer transaction, so the list is bounded
MAX_ROOTS = 64


def create_project(tx, *, actor, name, root_paths, workspace_id=ids.GLOBAL_WORKSPACE):
    root_paths = tuple(root_paths)
    _count_roots(len(root_paths))
    if not all(isinstance(p, str) and os.path.isabs(p) for p in root_paths):
        raise ValueError('a project root is not absolute')
    if os.name == 'nt' and not all(os.path.splitdrive(p)[0] for p in root_paths):
        raise ValueError('a project root needs a drive on Windows')
    unique = {}
    for p in root_paths:
        unique.setdefault(inspection.portable_key(p), p)
    root_paths = tuple(unique.values())
    p = entities.Project(id=ids.new_id('project'), workspace_id=workspace_id, name=name,
                         root_paths=root_paths)                 # the guards run before any walk
    found = _discover(tx, root_paths, workspace_id)
    prow = tx.insert(p, actor=actor)
    tx.append(new_event('project.created', Ref('project', p.id), actor,
                        payload={'name': name, 'repositories': len(found)},
                        workspace=workspace_id, project=p.id))
    return {'project': view(prow),
            'repositories': _register(tx, actor, found, p.id, workspace_id)}


def add_folder(tx, *, actor, project_id, path, expected_version):
    """One more root, last: instructions and missions use the first."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only a user device adds a folder to a project')
    e = _project(tx.conn, project_id).entity
    if e.state == 'ARCHIVED':
        raise ValueError('an archived project takes no new folder')
    # an update loads the row as stored, which skips the entity's own guard
    if entities.CONTROL.search(path):
        raise ValueError('a folder has no control character or line break')
    why = folders.refused(path)             # before anything looks at the path
    if why:
        raise ValueError(why)
    path = os.path.abspath(path)            # text only: drops what Windows drops on opening
    new = _folder_key(path)
    for root in e.root_paths:
        old = _folder_key(root)
        if new == old:
            raise ValueError('that folder is already in this project')
        if inspection._within(new, old):
            raise ValueError('that folder is inside a folder of this project')
        if inspection._within(old, new):
            raise ValueError('that folder contains a folder of this project')
    _count_roots(len(e.root_paths) + 1)
    out = tx.update(entities.Project, e.id, {'root_paths': e.root_paths + (path,)},
                    actor=actor, expected_version=expected_version)      # stale: no walk
    found = _discover(tx, (path,), e.workspace_id)
    tx.append(new_event('project.folder_added', Ref('project', e.id), actor,
                        payload={'path': path, 'repositories': len(found)},
                        workspace=e.workspace_id, project=e.id))
    return {'project': view(out),
            'repositories': _register(tx, actor, found, e.id, e.workspace_id)}


def _folder_key(path):
    """`portable_key`, or the text alone for a stored root that may not be looked at."""
    if folders.unlookable(path):
        return os.path.normcase(os.path.normpath(path)).casefold()
    return inspection.portable_key(path)


def _count_roots(n):
    if n > MAX_ROOTS:
        raise ValueError('a project has at most %d root paths' % MAX_ROOTS)


def _discover(tx, root_paths, workspace_id):
    """[(path, kind)] of the repositories under *root_paths*, none of them taken."""
    found = inspection.discover(list(root_paths))
    keys = [inspection.portable_key(path) for path, _kind in found]
    same = [path for (path, _kind), k in zip(found, keys) if keys.count(k) > 1]
    if same:
        # possible only on a case-sensitive disk; the stored key folds case on every platform
        raise Conflict('repository paths differ only in case', {'paths': same})
    known = {}
    for r in tx.where(entities.Repository, workspace_id=workspace_id):
        # a row stored before portable_key keeps its old path_key: its path still matches
        for k in {r.entity.path_key, inspection.portable_key(r.entity.path)}:
            known.setdefault(k, []).append(r.entity)
    taken = [{'path': path, 'repository_id': e.id, 'project_id': e.project_id}
             for (path, _kind), k in zip(found, keys) for e in known.get(k, ())]
    if taken:
        raise Conflict('repository already registered: %s' % taken[0]['path'],
                       {'repositories': taken})
    return found


def _register(tx, actor, found, project_id, workspace_id):
    repos_out = []
    for path, kind in found:
        r = entities.Repository(id=ids.new_id('repository'), workspace_id=workspace_id,
                                project_id=project_id, path=path, path_key=inspection.portable_key(path),
                                kind=kind)
        repos_out.append(view(tx.insert(r, actor=actor)))
        tx.append(new_event('repository.registered', Ref('repository', r.id), actor,
                            payload={'path': path, 'kind': kind},
                            workspace=workspace_id, project=project_id))
    return repos_out


def set_hidden(tx, *, actor, project_id, hidden):
    """Out of the lists and pickers, or back. Nothing about its work changes."""
    e = _project(tx.conn, project_id).entity
    if hidden != (e.hidden_at is not None):
        tx.update(entities.Project, e.id, {
            'hidden_at': datetime.now(timezone.utc).isoformat() if hidden else None}, actor=actor)
        tx.append(new_event('project.hidden', Ref('project', e.id), actor,
                            payload={'hidden': hidden}, workspace=e.workspace_id, project=e.id))
    return view(_project(tx.conn, e.id))


# ── a project's defaults (ADR-0041 §4) ────────────────────────────────────

def set_project_defaults(tx, *, actor, project_id, expected_version, resource_preferences=None,
                         session_defaults=None, harnesses=(), models=(), efforts=(), modes=()):
    """Replace a part that is given ({} clears it); a part not given stays.
    `harnesses`, `models`, `efforts`: what Core offers now, asked by the caller.
    Only a user device: an inherited preference lifts `last_resort` for its missions."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only a user device sets a project\'s defaults')
    e = _project(tx.conn, project_id).entity
    changed = {}
    if resource_preferences is not None:
        changed['resource_preferences'] = _preferences(tx, resource_preferences, harnesses)
    if session_defaults is not None:
        changed['session_defaults'] = _session_defaults(tx, session_defaults, harnesses,
                                                        models, efforts, modes)
    out = tx.update(entities.Project, e.id, changed, actor=actor,
                    expected_version=expected_version)
    tx.append(new_event('project.defaults_changed', Ref('project', e.id), actor,
                        payload={'fields': sorted(changed)}, workspace=e.workspace_id,
                        project=e.id))
    return view(out)


def _keys(got, allowed):
    if set(got) - set(allowed):
        raise ValueError('project defaults hold only %s: %s' % (', '.join(allowed), sorted(got)))


def _preferences(tx, got, harnesses):
    _keys(got, entities.PROJECT_PREFERENCE_KEYS)
    out = {}
    for key in entities.PROJECT_PREFERENCE_KEYS[:4]:
        ids_ = got.get(key) or []
        if not (isinstance(ids_, (list, tuple)) and all(isinstance(x, str) and x for x in ids_)):
            raise ValueError('%s is a list of ids' % key)
        for i in ids_:
            if key.endswith('harnesses') and i not in harnesses:
                raise ValueError('no tool %r' % i)
            if key.endswith('accounts') and tx.get(entities.Account, i) is None:
                raise ValueError('no account %r' % i)
        if ids_:
            out[key] = list(ids_)
    band = got.get('max_cost_band')
    if band is not None:
        # a default loosens nothing: a mission's own command may still raise it
        usual = entities.COST_BANDS.index(AUTO_APPROVE_CEILING)
        if band not in entities.COST_BANDS[:usual + 1]:
            raise ValueError('a project default may only lower the cost ceiling: one of %s'
                             % ', '.join(entities.COST_BANDS[:usual + 1]))
        out['max_cost_band'] = band
    return out or None


def _session_defaults(tx, got, harnesses, models, efforts, modes):
    from .sessions import _account_of, _mode, _vocabulary      # sessions imports Conflict from here
    _keys(got, entities.SESSION_DEFAULT_KEYS)
    got = {k: v for k, v in got.items() if v}
    if not got:
        return None
    harness = got.get('harness_id')
    if harness not in harnesses:
        raise ValueError('session defaults name a tool Core offers, not %r' % harness)
    account = got.get('account_id')
    if account and tx.get(entities.Account, account) is None:
        raise ValueError('no account %r' % account)          # a bad body, not a missing thing
    _account_of(tx, account, harness)
    _vocabulary(got.get('model'), models, 'model', harness)
    _vocabulary(got.get('effort'), efforts, 'effort', harness)
    if not _mode(got.get('permission_mode'), None, got.get('model'), modes, harness):
        got.pop('permission_mode', None)
    return got


def defaults_now(conn, project, tools, offered, modes=lambda harness: ()):
    """What the stored defaults of *project* mean today: which session defaults New
    session starts with, and a sentence for each thing that is gone. `tools` are the
    installed ones; `offered(harness, account)` is (models, efforts), or it raises;
    `modes(harness)` lists its permission modes."""
    def account(i, harness=None):
        row = rows.get(conn, entities.Account, i)
        if row is None or (harness and row.entity.harness_id != harness):
            return 'Account %s no longer exists' % i
        if row.entity.health == 'DISABLED':
            return 'Account “%s” is disabled' % row.entity.label

    prefs = project.get('resource_preferences') or {}
    notes = []
    for key in ('preferred_accounts', 'forbidden_accounts'):
        notes += [why + '.' for why in map(account, prefs.get(key) or ()) if why]
    for key in ('preferred_harnesses', 'forbidden_harnesses'):
        notes += ['Tool %s is not available on this computer.' % h
                  for h in prefs.get(key) or () if h not in tools]
    now, said = dict(project.get('session_defaults') or {}), []
    harness = now.get('harness_id')
    if harness:
        why = account(now['account_id'], harness) if now.get('account_id') else None
        if why:
            del now['account_id']
            said.append(why + ', so New session uses the tool’s own account.')
        try:
            models, efforts = offered(harness, now.get('account_id'))
        except Exception as e:          # not installed, or its probe broke: offers nothing
            log.warning('session defaults of %s ignored: %s', harness, type(e).__name__)
            now, said = {}, ['The default tool %s is no longer offered, so New session ignores '
                             'the saved tool, account, model and effort.' % harness]
        else:
            for key, have in (('model', models), ('effort', efforts)):
                if now.get(key) and now[key] not in have:
                    said.append('%s %s is no longer offered, so New session uses the tool’s '
                                'default.' % (key.capitalize(), now.pop(key)))
            mode = now.get('permission_mode')
            if mode and mode not in [m['id'] for m in modes(harness)]:
                said.append('Permission mode %s is not offered, so New session uses the '
                            'account’s own.' % now.pop('permission_mode'))
    return {'defaults_notes': notes, 'session_notes': said, 'session_defaults_now': now}


# ── constraints (the P4 slice of knowledge, D3) ───────────────────────────

def declare_constraint(tx, *, actor, project_id, statement, kind=None, spec=None):
    """A user-declared ARCHITECTURE item, auto-confirmed because its origin
    is explicit (state-machines §11). With no kind it is prose, which drift
    lists as uncheckable. An identical CONFIRMED one already there is returned
    unchanged: a duplicate would report every violation twice. Every
    repository of the project assessed against the old set goes STALE."""
    prow = _project(tx.conn, project_id)
    if kind is None and spec is not None:
        raise ValueError('a spec needs a kind')
    constraint = None if kind is None else {'kind': kind, 'spec': spec}
    if constraint is not None:
        entities.check_constraint(constraint)
    canon = json.dumps(constraint, sort_keys=True)
    for r in tx.where(entities.KnowledgeItem, project_id=project_id):
        k = r.entity
        same = json.dumps(k.constraint, sort_keys=True) == canon
        if (k.state == 'CONFIRMED' and k.type == 'ARCHITECTURE' and same
                and (constraint is not None or k.title == statement)):
            return {'knowledge_item': view(r), 'changed': False, 'stale': []}
    k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'),
                               workspace_id=prow.entity.workspace_id, type='ARCHITECTURE',
                               title=statement, origin='explicit', project_id=project_id,
                               constraint=constraint)
    tx.insert(k, actor=actor)
    tx.append(new_event('knowledge_item.created', Ref('knowledge_item', k.id), actor,
                        payload={'type': k.type, 'kind': kind},
                        workspace=k.workspace_id, project=project_id))
    krow, _e = lifecycle.fire(tx, entities.KnowledgeItem, k.id, 'confirm', actor=actor,
                              reason='declared by the user (origin explicit)')
    stale = constraints_moved(tx, actor=actor, project_id=project_id,
                              reason='constraint %s declared' % k.id)
    return {'knowledge_item': view(krow), 'changed': True, 'stale': stale}


def constraints_moved(tx, *, actor, project_id, reason):
    """The project's constraint set changed (declared, retracted, superseded, or its
    validity ended): every CONSISTENT or DRIFTED repository was assessed against the old
    set, so it goes STALE. Returns the ids moved."""
    stale = []
    for r in tx.where(entities.Repository, project_id=project_id):
        if r.entity.architecture_state in ('CONSISTENT', 'DRIFTED'):
            lifecycle.fire(tx, entities.Repository, r.entity.id, 'constraints_changed',
                           actor=actor, reason=reason)
            stale.append(r.entity.id)
    return stale


# ── inspections (the world worker's) ───────────────────────────────────────

def begin_inspection(tx, *, actor, repository_id, revision, retry_of=None):
    """A new inspection of *revision*, or FAILED -> SCHEDULED for *retry_of*,
    then RUNNING. A repository assessed at another revision goes STALE here:
    that is when Core notices HEAD moved."""
    repo = lifecycle.load(tx, entities.Repository, repository_id)
    if revision is not None and completed_inspection(tx.conn, repository_id, revision):
        raise Conflict('revision already inspected', {'revision': revision})
    if retry_of is None:
        i = entities.RepositoryInspection(id=ids.new_id('repository_inspection'),
                                          repository_id=repository_id, revision=revision,
                                          extractor_version=inspection.EXTRACTOR_VERSION)
        tx.insert(i, actor=actor)
        iid = i.id
    else:
        old = lifecycle.load(tx, entities.RepositoryInspection, retry_of)
        if (old.entity.repository_id, old.entity.revision) != (repository_id, revision):
            raise ValueError('a retry is of the same repository and revision')
        lifecycle.fire(tx, entities.RepositoryInspection, retry_of, 'retry', actor=actor,
                       reason='retry after %s' % old.entity.failure)
        iid = retry_of
    row, _e = lifecycle.fire(tx, entities.RepositoryInspection, iid, 'start', actor=actor,
                             reason='inspecting %s' % (revision or 'an unreadable repository'))
    moved = (revision is not None and repo.entity.architecture_state in ('CONSISTENT', 'DRIFTED')
             and revision != repo.entity.last_revision)
    if moved:
        lifecycle.fire(tx, entities.Repository, repository_id, 'revision_moved', actor=actor,
                       reason='HEAD is %s, assessed at %s' % (revision, repo.entity.last_revision))
    return {'inspection_id': iid, 'state': row.entity.state, 'stale': moved}


def complete_inspection(tx, *, actor, inspection_id, observation, payload_sha256, payload_size,
                        diff_from_previous=None, models_added=()):
    """RUNNING -> COMPLETED with what the pass observed. A second completion
    of the same inspection is a no-op returning the first; completing a
    revision another inspection already completed is refused, so there is one
    COMPLETED observation per (repository, revision, extractor)."""
    row = lifecycle.load(tx, entities.RepositoryInspection, inspection_id)
    if row.entity.state == 'COMPLETED':
        return {'inspection': view(row), 'changed': False}
    other = completed_inspection(tx.conn, row.entity.repository_id, row.entity.revision)
    if other is not None:
        raise Conflict('revision already inspected', {'inspection_id': other.entity.id})
    if tx.get(entities.Artifact, payload_sha256) is None:
        tx.insert(entities.Artifact(id=payload_sha256, media_type='application/json',
                                    size=payload_size), actor=actor)
    fields = dict(observation, payload_sha256=payload_sha256, inspected_at=tx.now,
                  diff_from_previous=diff_from_previous, failure=None)
    row, _e = lifecycle.fire(tx, entities.RepositoryInspection, inspection_id, 'inspected',
                             actor=actor, reason='inspected %s' % row.entity.revision,
                             fields=fields)
    # P14 (p14-design-gate D16): one fact per new model/schema file, with the
    # inspection that found it, for automations to react to
    repo = tx.get(entities.Repository, row.entity.repository_id).entity
    for path in models_added:
        tx.append(new_event('repository.model_added', Ref('repository', repo.id), actor,
                            payload={'path': path, 'revision': row.entity.revision,
                                     'inspection': inspection_id},
                            workspace=repo.workspace_id, project=repo.project_id))
    return {'inspection': view(row), 'changed': True}


def fail_inspection(tx, *, actor, inspection_id, failure):
    """RUNNING -> FAILED. `failure` is the reason recorded; unless it is one
    of UNCOUNTED it counts toward MAX_ATTEMPTS for that revision."""
    row = lifecycle.load(tx, entities.RepositoryInspection, inspection_id)
    reason = failure.split(':', 1)[0]
    attempts = row.entity.attempts + (0 if reason in UNCOUNTED else 1)
    row, _e = lifecycle.fire(tx, entities.RepositoryInspection, inspection_id, 'error',
                             actor=actor, reason=failure,
                             fields={'failure': failure, 'failed_at': tx.now,
                                     'attempts': attempts})
    return {'inspection': view(row)}


def record_assessment(tx, *, actor, repository_id, inspection_id, findings, evaluated_against):
    """The repository's architecture assessment: *findings* evaluated on
    *inspection_id* against the constraint set named *evaluated_against*. If
    the project's constraints changed after the evaluation, this is refused
    (VersionConflict, a lost race the worker re-evaluates) — an assessment is
    never recorded against a set it did not see. The edge is chosen from the
    findings and its guard re-checks them against the inspection."""
    repo = lifecycle.load(tx, entities.Repository, repository_id)
    current = constraints(tx.conn, repo.entity.project_id)
    now = drift.token(current)
    if now != evaluated_against:
        raise lifecycle.VersionConflict(repo.entity.project_id, evaluated_against, now)
    ins = lifecycle.load(tx, entities.RepositoryInspection, inspection_id)
    bad = drift.violated(findings)
    state = repo.entity.architecture_state
    if state in ('CONSISTENT', 'DRIFTED'):
        if (repo.entity.last_inspection_id, repo.entity.evaluated_against) == (inspection_id, now):
            return {'repository': view(repo), 'changed': False}
        if repo.entity.last_revision == ins.entity.revision:
            raise lifecycle.IllegalTrigger('architecture', state, 'reinspected_drift' if bad
                                           else 'reinspected_no_drift',
                                           'a current assessment is only replaced after STALE')
        # HEAD went back to a revision inspected before: no new walk, but the
        # assessment is of another revision, so it goes stale first
        lifecycle.fire(tx, entities.Repository, repository_id, 'revision_moved', actor=actor,
                       reason='HEAD is %s, assessed at %s' % (ins.entity.revision,
                                                              repo.entity.last_revision))
        state = 'STALE'
    trigger = {('UNKNOWN', False): 'first_inspection', ('UNKNOWN', True): 'first_inspection_drift',
               ('UNREADABLE', False): 'first_inspection',
               ('UNREADABLE', True): 'first_inspection_drift',
               ('STALE', False): 'reinspected_no_drift', ('STALE', True): 'reinspected_drift'}[
        (state, bad)]
    facts = guards.ArchitectureFacts.of(ins.entity, bad)
    row, _e = lifecycle.fire(
        tx, entities.Repository, repository_id, trigger, actor=actor, facts=facts,
        reason='%d violated, %d unchecked at %s' % (
            sum(f['status'] == 'violated' for f in findings),
            sum(f['status'] == 'unchecked' for f in findings), ins.entity.revision),
        fields={'last_inspection_id': inspection_id, 'last_revision': ins.entity.revision,
                'findings': tuple(findings), 'evaluated_against': now,
                'evaluated_constraints': tuple((c['id'], c['version']) for c in current)})
    return {'repository': view(row), 'changed': True}


def record_unreadable(tx, *, actor, repository_id, inspection_id):
    """One assessment of COMPLETED *inspection_id* could not read its payload back. The
    count is per inspection and kept on the repository row (so a restart keeps it); the
    MAX_ATTEMPTS-th one makes the repository UNREADABLE, which the worker's plan() skips
    until HEAD moves. Its findings are dropped: there is no evaluation of them to keep."""
    repo = lifecycle.load(tx, entities.Repository, repository_id)
    ins = lifecycle.load(tx, entities.RepositoryInspection, inspection_id)
    same = repo.entity.unreadable_inspection_id == inspection_id
    n = (repo.entity.unreadable_attempts if same else 0) + 1
    fields = {'unreadable_inspection_id': inspection_id, 'unreadable_attempts': n}
    if n >= MAX_ATTEMPTS:
        # the constraint set seen now: plan() skips the capped repository until it changes (Q403)
        current = constraints(tx.conn, repo.entity.project_id)
        fields.update(last_inspection_id=inspection_id, last_revision=ins.entity.revision,
                      findings=(), evaluated_against=drift.token(current),
                      evaluated_constraints=tuple((c['id'], c['version']) for c in current))
        if repo.entity.architecture_state == 'UNREADABLE':
            row = tx.update(entities.Repository, repository_id, fields, actor=actor)
        else:
            row, _e = lifecycle.fire(
                tx, entities.Repository, repository_id, 'unreadable_payload', actor=actor,
                reason='payload of %s unreadable on %d assessments' % (inspection_id, n),
                fields=fields)
    else:
        row = tx.update(entities.Repository, repository_id, fields, actor=actor)
    tx.append(new_event('repository.unreadable', Ref('repository', repository_id), actor,
                        payload={'inspection': inspection_id, 'attempts': n},
                        workspace=row.entity.workspace_id, project=row.entity.project_id))
    return {'repository': view(row), 'changed': n >= MAX_ATTEMPTS}


def sweep_inspections(tx, *, actor):
    """Boot: an inspection RUNNING now was running under a Core that died."""
    out = []
    for r in tx.where(entities.RepositoryInspection):
        if r.entity.state != 'RUNNING':
            continue
        fail_inspection(tx, actor=actor, inspection_id=r.entity.id, failure='core_restarted')
        out.append(r.entity.id)
    return {'failed': out}


# ── the digest cursor ───────────────────────────────────────────────────────

def owner(conn):
    """The one user of this Core (V1 is single-user), or None before the
    first acknowledgement writes the row."""
    got = rows.where(conn, entities.User)
    return got[0] if got else None


def ack_digest(tx, *, actor, up_to_seq):
    """Advance the owner's cursor to *up_to_seq*: never backwards (a stale
    device cannot un-see anything) and never past the head."""
    if isinstance(up_to_seq, bool) or not isinstance(up_to_seq, int) or up_to_seq < 0:
        raise ValueError('up_to_seq is an integer >= 0')
    head = outbox.head(tx.conn)
    if up_to_seq > head:
        raise ValueError('up_to_seq %d is ahead of the head (%d)' % (up_to_seq, head))
    row = owner(tx.conn)
    if row is None:
        u = entities.User(id=ids.new_id('user'), display_name='owner',
                          last_ack_event_seq=up_to_seq)
        row = tx.insert(u, actor=actor)
    elif up_to_seq <= row.entity.last_ack_event_seq:
        return {'up_to_seq': row.entity.last_ack_event_seq, 'changed': False}
    else:
        row = tx.update(entities.User, row.entity.id, {'last_ack_event_seq': up_to_seq},
                        actor=actor)
    tx.append(new_event('user.digest_acked', Ref('user', row.entity.id), actor,
                        payload={'up_to_seq': up_to_seq}))
    return {'up_to_seq': row.entity.last_ack_event_seq, 'changed': True}
