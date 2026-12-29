"""World commands (P4, p4-design-gate §3.2): projects, repositories,
constraints, inspections, assessments and the digest cursor.

Each is `command(tx, **kwargs)` run by the writer, like every other command:
one transaction, the rows and the events recording them together. A project's
folders are searched before the transaction (`inspection.walk`: a network folder
may never answer) and what was found comes in as `walked`, which the key's hash
leaves out: it covers what the client asked for, never what the disk said.

Who may call what is the route scope's (admin for `create_project`, D7, and
for the folder commands);
the inspection and assessment commands are the world worker's, acting as
Core's system principal.
"""

import json
import logging
import os
from datetime import datetime, timezone

from ...infra import folders
from ...infra.db import rows
from ...infra.db.writer import check_expected
from ...infra.eventlog import outbox
from ..domain import entities, guards, ids, states
from ..domain.events import new_event
from ..domain.values import Ref
from ..world import drift, inspection
from . import authorization as A, lifecycle
from .commands import AUTO_APPROVE_CEILING
from .queries import view

log = logging.getLogger(__name__)

#: Failures that say nothing about the repository, so they do not count
#: against the retry cap: the walk raced a commit, Core died under it, or the
#: server its folder is on did not answer.
UNCOUNTED = ('revision_moved_during', 'core_restarted', inspection.SILENT)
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

#: every root is searched within one time limit, so the list is bounded
MAX_ROOTS = 64


def new_project(name, root_paths, workspace_id=ids.GLOBAL_WORKSPACE, *, here=True):
    """The project to create, or why not, with nothing searched. *here*: asked from this
    computer, the only place a network folder is taken from (Q511, Q496): looking there
    signs this computer in to that server."""
    root_paths = tuple(root_paths)
    _count_roots(len(root_paths))
    if not all(isinstance(p, str) and os.path.isabs(p) for p in root_paths):
        raise ValueError('a project root is not absolute')
    if os.name == 'nt' and not all(os.path.splitdrive(p)[0] for p in root_paths):
        raise ValueError('a project root needs a drive on Windows')
    for p in root_paths:
        _may_name(p, here)
    unique = {}
    for p in root_paths:
        unique.setdefault(_folder_key(p), p)
    return entities.Project(id=ids.new_id('project'), workspace_id=workspace_id, name=name,
                            root_paths=tuple(unique.values()))


def _may_name(path, here):
    why = folders.refused_here(path) if here else folders.refused(path)
    if why:
        raise ValueError(why)


def create_project(tx, *, actor, name, root_paths, walked=None,
                   workspace_id=ids.GLOBAL_WORKSPACE):
    p = new_project(name, root_paths, workspace_id)
    found, marked = _discover(tx, walked, workspace_id)
    prow = tx.insert(p, actor=actor)
    tx.append(new_event('project.created', Ref('project', p.id), actor,
                        payload={'name': name, 'repositories': len(found)},
                        workspace=workspace_id, project=p.id))
    return {'project': view(prow),
            'repositories': _register(tx, actor, found, marked, p.id, workspace_id)}


def _editable(conn, actor, project_id):
    if actor.kind != 'user_device':
        raise A.NotPermitted('only a user device changes a project\'s folders')
    row = _project(conn, project_id)
    if row.entity.state == 'ARCHIVED':
        raise ValueError('an archived project\'s folders do not change')
    return row


def _within_any(path, folders_):
    """*path* is, or lies inside, one of *folders_*: as text and as resolved where local, in
    any case, so no link, junction, short name or capital gets past."""
    def forms(p):
        return {os.path.normcase(os.path.abspath(p)).casefold(), _folder_key(p)}
    new = forms(path)
    return any(inspection._within(n, o) for f in folders_ for o in forms(f) for n in new)


def signs_in(windows):
    """Why the PIN is asked, and what the PIN does not cover, after the refusal's own words."""
    who = 'Windows' if windows else 'This computer'
    return ('. %s signs in to the server this path names. Archeus reads the folder again as long '
            'as it is in the project, and %s signs in each time without asking.'
            % (who, 'Windows' if windows else 'this computer'))


SIGNS_IN = signs_in(os.name == 'nt')
OWN_SILENT = ('A folder that only this computer may add did not answer, so it could not be told '
              'whether this is one of them. Nothing was saved.')
OWN_REFUSED = ('a tool\u2019s account folder, Archeus\u2019s own data folder and a folder that '
               'contains one are added only from this computer')


def needs_pin(path):
    """A folder another device may name only with its PIN: a network one, never a device."""
    return folders.refused(path) == folders.NETWORK and folders.refused_here(path) is None


def refuse_own_on_disk(path, own):
    """`refuse_own` for a share, asked only once the PIN is given: a share of this computer
    is refused whole, and any other is compared by file with the folders only it may add."""
    try:
        why, named = inspection.called(inspection.share_check, path)
    except TimeoutError:
        raise ValueError(inspection.SLOW) from None
    if why:
        raise ValueError(why)
    try:
        found = inspection.called(inspection.same_files, path, own, named)
    except TimeoutError:
        raise ValueError(OWN_SILENT) from None
    if found:
        raise ValueError(OWN_REFUSED)


def refuse_own(path, own):
    """A folder another device may not add: one of *own*, inside one (Q519), or one that
    contains one (Q527)."""
    if _within_any(path, own) or any(_within_any(f, [path]) for f in own):
        raise ValueError(OWN_REFUSED)


def folder_to_add(conn, *, actor, project_id, path, expected_version, here=True, own=(),
                  step_up=None):
    """(project, the path to store), or why not, with nothing searched. *here* as in
    `new_project`; elsewhere, `refuse_own` applies and a network folder takes the PIN
    (Q522), *step_up* being its verdict."""
    row = _editable(conn, actor, project_id)
    e = row.entity
    # an update loads the row as stored, which skips the entity's own guard
    if entities.CONTROL.search(path):
        raise ValueError('a folder has no control character or line break')
    # before anything looks at the path; for a typed drive letter Windows is asked what kind it is
    if not here and needs_pin(path):
        # a folder the project has is not asked for again: its text says so
        text = os.path.normcase(os.path.normpath(path))
        if any(os.path.normcase(os.path.normpath(r)) == text for r in e.root_paths):
            raise ValueError('that folder is already in this project')
        why = A.step_up_missing(conn, actor, step_up)
        if why:
            raise A.step_up_refused(why if why == A.NO_PIN else why + SIGNS_IN)
    else:
        _may_name(path, here)
    path = os.path.abspath(path)            # text only: drops what Windows drops on opening
    if not here:
        refuse_own(path, own)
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
    check_expected(e.id, expected_version, row.version)
    return e, path


def add_folder(tx, *, actor, project_id, path, expected_version, walked=None, step_up=None):
    """One more root, last: instructions and missions use the first."""
    e, path = folder_to_add(tx.conn, actor=actor, project_id=project_id, path=path,
                            expected_version=expected_version)
    if needs_pin(path):                     # this computer passes: it is never asked
        A.require_step_up(tx, actor, step_up, SIGNS_IN)
    out = tx.update(entities.Project, e.id, {'root_paths': e.root_paths + (path,)},
                    actor=actor, expected_version=expected_version)
    found, marked = _discover(tx, walked, e.workspace_id)
    tx.append(new_event('project.folder_added', Ref('project', e.id), actor,
                        payload={'path': path, 'repositories': len(found)},
                        workspace=e.workspace_id, project=e.id))
    return {'project': view(out),
            'repositories': _register(tx, actor, found, marked, e.id, e.workspace_id)}


def remove_folder(tx, *, actor, project_id, path, expected_version):
    """Take a folder out of the list. Its repositories are marked, never deleted, unless
    another folder of the project still covers them. Nothing on disk is touched."""
    e = _editable(tx.conn, actor, project_id).entity
    i = _root_index(e, path)
    if i == 0:
        raise ValueError('the first folder cannot be removed: make another folder the first '
                         'one, then remove this one')
    rest = e.root_paths[:i] + e.root_paths[i + 1:]
    out = tx.update(entities.Project, e.id, {'root_paths': rest}, actor=actor,
                    expected_version=expected_version)

    def leaves(p):
        return bool(p) and _covers(e.root_paths[i], p) and not any(_covers(r, p) for r in rest)

    for m in _unended(tx, e.id):
        here = [x.entity.workdir for x in tx.where(entities.Execution, mission_id=m.id)]
        here += [x.entity.cwd for x in tx.where(entities.Session, mission_id=m.id, state='OPEN')
                 if not x.entity.deleted_at]
        if any(map(leaves, here)):
            raise Conflict('mission \u201c%s\u201d has not ended and works in that folder: '
                           'finish or cancel it first' % m.title, {'mission_id': m.id})
    gone = [r.entity.id for r in rows.repositories(tx.conn, project_id=e.id)
            if leaves(r.entity.path)]
    for repository_id in gone:
        tx.update(entities.Repository, repository_id, {'removed_at': tx.now}, actor=actor)
    tx.append(new_event('project.folder_removed', Ref('project', e.id), actor,
                        payload={'path': e.root_paths[i], 'repositories': len(gone)},
                        workspace=e.workspace_id, project=e.id))
    return view(out)


def set_first_folder(tx, *, actor, project_id, path, expected_version):
    """Missions run in the first folder and its instructions are the ones read; the
    others keep their order."""
    e = _editable(tx.conn, actor, project_id).entity
    i = _root_index(e, path)
    if i == 0:
        raise ValueError('that folder is already the first one')
    roots = (e.root_paths[i],) + e.root_paths[:i] + e.root_paths[i + 1:]
    out = tx.update(entities.Project, e.id, {'root_paths': roots}, actor=actor,
                    expected_version=expected_version)
    for m in _unended(tx, e.id):
        raise Conflict('mission \u201c%s\u201d has not ended, and missions run in the first '
                       'folder: finish or cancel it first' % m.title, {'mission_id': m.id})
    tx.append(new_event('project.first_folder_changed', Ref('project', e.id), actor,
                        payload={'path': roots[0]}, workspace=e.workspace_id, project=e.id))
    return view(out)


def _unended(tx, project_id):
    done = states.terminal('mission')
    return [r.entity for r in tx.where(entities.Mission, project_id=project_id)
            if r.entity.state not in done]


def _root_index(project, path):
    if path in project.root_paths:
        return project.root_paths.index(path)
    # only stored roots are looked at: the text given is compared with them and no more
    text = os.path.normcase(os.path.normpath(path))
    for i, root in enumerate(project.root_paths):
        if os.path.normcase(os.path.normpath(root)) == text:
            return i
    raise ValueError('that is not a folder of this project')


def _covers(root, path):
    return inspection._within(_folder_key(path), _folder_key(root))


def _folder_key(path):
    """`portable_key`, or the text alone for a stored root that may not be looked at."""
    return inspection.known_key(path).casefold()


def _count_roots(n):
    if n > MAX_ROOTS:
        raise ValueError('a project has at most %d root paths' % MAX_ROOTS)


def _discover(tx, walked, workspace_id):
    """(*walked*, as `inspection.walk` answers, none of it in use; {path: id} of those that
    have a marked row to take up again). Nothing on the disk is read for what was found."""
    if walked is None:
        raise ValueError('the folders were not searched')
    keys = [k for _path, _kind, k in walked]
    same = [path for path, _kind, k in walked if keys.count(k) > 1]
    if same:
        # possible only on a case-sensitive disk; the stored key folds case on every platform
        raise Conflict('repository paths differ only in case', {'paths': same})
    known = {}
    for r in tx.where(entities.Repository, workspace_id=workspace_id):
        # a row stored before portable_key keeps its old path_key: its path still matches
        for k in {r.entity.path_key, _folder_key(r.entity.path)}:
            known.setdefault(k, []).append(r.entity)
    taken = [{'path': path, 'repository_id': e.id, 'project_id': e.project_id}
             for path, _kind, k in walked for e in known.get(k, ()) if not e.removed_at]
    if taken:
        raise Conflict('repository already registered: %s' % taken[0]['path'],
                       {'repositories': taken})
    return walked, {path: known[k][-1].id for path, _kind, k in walked if k in known}


def _register(tx, actor, found, marked, project_id, workspace_id):
    repos_out = []
    for path, kind, key in found:
        fields = {'project_id': project_id, 'path': path, 'path_key': key, 'kind': kind}
        if path in marked:
            row = _revive(tx, actor, marked[path], fields)
        else:
            row = tx.insert(entities.Repository(id=ids.new_id('repository'),
                                                workspace_id=workspace_id, **fields), actor=actor)
        repos_out.append(view(row))
        tx.append(new_event('repository.registered', Ref('repository', row.entity.id), actor,
                            payload={'path': path, 'kind': kind},
                            workspace=workspace_id, project=project_id))
    return repos_out


def _revive(tx, actor, repository_id, fields):
    """The same row again, so what names it still does. Its assessment was against the old
    project's constraints: it is STALE, and the world worker assesses it again, from the
    stored inspection only if HEAD is still at that revision."""
    repo = lifecycle.load(tx, entities.Repository, repository_id).entity
    if repo.architecture_state in ('CONSISTENT', 'DRIFTED'):
        lifecycle.fire(tx, entities.Repository, repository_id, 'constraints_changed',
                       actor=actor, reason='its folder is in a project again')
    return tx.update(entities.Repository, repository_id, dict(
        fields, removed_at=None, findings=(), evaluated_against=None, evaluated_constraints=(),
        unreadable_attempts=0, unreadable_inspection_id=None), actor=actor)


def set_hidden(tx, *, actor, project_id, hidden):
    """Out of the lists and pickers, or back. Nothing about its work changes."""
    e = _project(tx.conn, project_id).entity
    if hidden != (e.hidden_at is not None):
        tx.update(entities.Project, e.id, {
            'hidden_at': datetime.now(timezone.utc).isoformat() if hidden else None}, actor=actor)
        tx.append(new_event('project.hidden', Ref('project', e.id), actor,
                            payload={'hidden': hidden}, workspace=e.workspace_id, project=e.id))
    return view(_project(tx.conn, e.id))


def set_private(tx, *, actor, project_id, private, expected_version, step_up=None):
    """The private switch (fyq1837; context/assemble). Only a user device; turning it
    off lets things out again, so a paired one gives its PIN for that (Q518)."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only a user device makes a project private or not')
    if not isinstance(private, bool):
        raise ValueError('private is true or false')
    row = _project(tx.conn, project_id)
    e = row.entity
    if e.private == private:            # no news: a package made since stays good
        return view(row)
    if e.private and not private:
        A.require_step_up(tx, actor, step_up)
    out = tx.update(entities.Project, e.id, {'private': private}, actor=actor,
                    expected_version=expected_version)
    tx.append(new_event('project.defaults_changed', Ref('project', e.id), actor,
                        payload={'fields': ['private']}, workspace=e.workspace_id,
                        project=e.id))
    return view(out)


# ── a project's defaults (ADR-0041 §4) ────────────────────────────────────

def set_project_defaults(tx, *, actor, project_id, expected_version, resource_preferences=None,
                         session_defaults=None, harnesses=(), models=(), efforts=(), modes=(),
                         step_up=None):
    """Replace a part that is given ({} clears it); a part not given stays.
    `harnesses`, `models`, `efforts`: what Core offers now, asked by the caller.
    Only a user device: an inherited preference lifts `last_resort` for its missions."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only a user device sets a project\'s defaults')
    e = _project(tx.conn, project_id).entity
    changed = {}
    if resource_preferences is not None:
        changed['resource_preferences'] = _preferences(tx, resource_preferences, harnesses)
        # every new mission copies these, so loosening them is loosening a mission (Q518)
        from .resources import _resources_loosen
        if _resources_loosen(tx, e.resource_preferences or {},
                             changed['resource_preferences'] or {}):
            A.require_step_up(tx, actor, step_up)
    if session_defaults is not None:
        changed['session_defaults'] = _session_defaults(tx, session_defaults, harnesses,
                                                        models, efforts, modes)
        from .sessions import ASKING_MODES
        mode = (changed['session_defaults'] or {}).get('permission_mode')
        was = (e.session_defaults or {}).get('permission_mode')
        # a mode that does not ask; or a stored asking one given up for the account's own
        if (mode not in ASKING_MODES) if mode else (was in ASKING_MODES):
            A.require_step_up(tx, actor, step_up)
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
    policy = got.get('session_policy')
    if policy not in (None, 'auto', 'new'):
        raise ValueError("a project's session_policy is auto or new")
    if policy == 'new':             # 'auto' is what a mission does with nothing set
        out['session_policy'] = policy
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
    for r in rows.in_use(tx.where(entities.Repository, project_id=project_id)):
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
    for path in () if repo.removed_at else models_added:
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
    if repo.entity.removed_at:              # removed while its pass ran
        return {'repository': view(repo), 'changed': False}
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
