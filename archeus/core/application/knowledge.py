"""Knowledge commands (P6; context-and-knowledge §3, state-machines §11,
p6-design-gate §6).

The invariant every command here keeps: **model output is never confirmed
truth.** What a call produced enters as CANDIDATE with its provenance (the
source it was read from, the RouteDecision naming harness, account and model,
and the ContextPackage it was given). CANDIDATE becomes CONFIRMED only by the
user, by an explicit origin, or — for a LESSON — by corroboration from two
distinct missions. Nothing is deleted: supersession keeps the old item as
history, retraction keeps the row, and purge keeps a tombstone.
"""

from ...infra.eventlog import retention
from ..domain import entities, ids, instants
from ..domain.events import new_event
from ..domain.values import Ref
from ..context import assemble as context
from . import authorization as A
from . import calls as C
from . import grammar
from . import lifecycle
from .queries import view

#: a relation's endpoints that a model may name (the rest are Core's)
FEEDBACK_SUBJECTS = ('message', 'mission', 'plan', 'route_decision', 'knowledge_item')
PROMOTABLE = ('PREFERENCE', 'LESSON')
#: what may be copied to every project: facts, decisions and architecture stay at home
SHAREABLE = ('LESSON', 'PREFERENCE', 'STANDARD')
#: distinct missions a LESSON needs before it confirms itself (§3)
CORROBORATION = 2
#: why a CANDIDATE predecessor leaves when its replacement is confirmed (P7 D4)
REPLACED = 'replaced before it was confirmed'


def key(title):
    """The identity two items share when they are the same claim: the title as
    grammar.key folds it (casefolded, format characters dropped, whitespace collapsed).
    Equality, never similarity (T-9682 F5)."""
    return grammar.key(title)


def _live(tx, *, type_, project_id, workspace_id, k, source_ref=None, source_kind=None):
    """A CANDIDATE or CONFIRMED item of this type and scope with key *k* (and,
    when given, from *source_ref* and *source_kind*), or None."""
    eq = {'type': type_, 'workspace_id': workspace_id}
    if project_id is not None:          # `= NULL` never matches in SQL: a None project stays in Python
        eq['project_id'] = project_id
    for r in tx.where(entities.KnowledgeItem, **eq):
        e = r.entity
        if (e.project_id == project_id and e.state in ('CANDIDATE', 'CONFIRMED')
                and e.workspace_id == workspace_id
                and key(e.title) == k
                and (source_ref is None or e.source_ref == Ref(**source_ref))
                and (source_kind is None or e.source_kind == source_kind)):
            return r
    return None


def new_item(tx, *, actor, **fields):
    k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'), observed_at=tx.now, **fields)
    tx.insert(k, actor=actor)
    # no title: events are never rewritten, so a purge could not reach it
    tx.append(new_event('knowledge_item.created', Ref('knowledge_item', k.id), actor,
                        payload={'type': k.type, 'origin': k.origin,
                                 'source_kind': k.source_kind},
                        workspace=k.workspace_id, project=k.project_id))
    return k


def relate(tx, *, actor, src, rel, dst, tier, project_id=None, source_kind=None,
           source_ref=None, route_decision_id=None):
    """A relation, or the identical one already there (same ends, same rel)."""
    for r in tx.where(entities.Relation, src_kind=src[0], src_id=src[1], rel=rel):
        if (r.entity.dst_kind, r.entity.dst_id) == tuple(dst) and r.entity.valid_until is None:
            return r.entity.id, False
    rel_ = entities.Relation(id=ids.new_id('relation'), src_kind=src[0], src_id=src[1],
                             rel=rel, dst_kind=dst[0], dst_id=dst[1], confidence_tier=tier,
                             project_id=project_id, source_kind=source_kind,
                             source_ref=source_ref, route_decision_id=route_decision_id)
    tx.insert(rel_, actor=actor)
    tx.append(new_event('relation.created', Ref('relation', rel_.id), actor,
                        payload={'src': list(src), 'rel': rel, 'dst': list(dst), 'tier': tier},
                        project=project_id))
    return rel_.id, True


# ── the lifecycle (state-machines §11) ─────────────────────────────────────

def _load(tx, knowledge_item_id):
    return lifecycle.load(tx, entities.KnowledgeItem, knowledge_item_id)


def confirm(tx, *, actor, knowledge_item_id, reason='confirmed by the user',
            expected_version=None):
    """CANDIDATE -> CONFIRMED. An item that supersedes a CONFIRMED one sets it
    SUPERSEDED in the same move (valid_until, superseded_by_id): only a
    confirmed item can be superseded. One that replaces a predecessor still a
    CANDIDATE (P7, p7-design-gate D4) rejects it instead — it was replaced
    before it was confirmed, so it never becomes authoritative and is never
    SUPERSEDED — and keeps the chain (superseded_by_id, the `supersedes`
    relation). A predecessor that is no longer live refuses the confirm."""
    row = _load(tx, knowledge_item_id)
    old = row.entity.supersedes_id
    was = None if old is None else _load(tx, old).entity.state
    if old is not None and was not in ('CONFIRMED', 'CANDIDATE'):
        raise ValueError('%s supersedes %s, which is %s' % (knowledge_item_id, old, was))
    krow, e = lifecycle.fire(tx, entities.KnowledgeItem, knowledge_item_id, 'confirm',
                             actor=actor, reason=reason, expected_version=expected_version)
    moved = [e]
    _constraints_moved(tx, actor, row.entity, 'constraint %s confirmed' % knowledge_item_id)
    if old is not None:
        trigger, why = (('superseded', 'superseded by %s' % knowledge_item_id)
                        if was == 'CONFIRMED' else
                        ('reject', '%s by %s' % (REPLACED, knowledge_item_id)))
        _r, e2 = lifecycle.fire(tx, entities.KnowledgeItem, old, trigger, actor=actor,
                                reason=why, fields={'valid_until': tx.now,
                                                    'superseded_by_id': knowledge_item_id})
        moved.append(e2)
        if was == 'CONFIRMED':
            _constraints_moved(tx, actor, _load(tx, old).entity, 'constraint %s ended' % old)
    return {'knowledge_item': view(krow), 'changed': True,
            'superseded': old if was == 'CONFIRMED' else None,
            'replaced': old if was == 'CANDIDATE' else None, 'seq': moved[-1].seq}


def reject(tx, *, actor, knowledge_item_id, reason='rejected by the user',
           expected_version=None):
    krow, e = lifecycle.fire(tx, entities.KnowledgeItem, knowledge_item_id, 'reject',
                             actor=actor, reason=reason, expected_version=expected_version)
    return {'knowledge_item': view(krow), 'changed': True, 'seq': e.seq}


def _constraints_moved(tx, actor, item, reason):
    """A constraint (an item world.carries_constraint) entering or leaving the active set
    moves the project's assessed repositories to STALE, as declare_constraint does."""
    # not at module top: world pulls git inspection and subprocess into the plan engine's imports
    from . import world
    if world.carries_constraint(item):
        world.constraints_moved(tx, actor=actor, project_id=item.project_id, reason=reason)


def retract(tx, *, actor, knowledge_item_id, reason='retracted by the user',
            expected_version=None):
    item = _load(tx, knowledge_item_id).entity
    krow, e = lifecycle.fire(tx, entities.KnowledgeItem, knowledge_item_id, 'retract',
                             actor=actor, reason=reason, expected_version=expected_version)
    _constraints_moved(tx, actor, item, 'constraint %s retracted' % knowledge_item_id)
    return {'knowledge_item': view(krow), 'changed': True, 'seq': e.seq}


def supersede(tx, *, actor, knowledge_item_id, title, text=''):
    """The user states the replacement of a CONFIRMED item: a new item of the
    same type and scope, origin explicit, so it confirms itself at once
    (state-machines §11) and the older one becomes SUPERSEDED. Nothing is
    deleted; the chain is `supersedes_id` / `superseded_by_id`."""
    old = _load(tx, knowledge_item_id).entity
    if old.state != 'CONFIRMED':
        raise ValueError('only a CONFIRMED item can be superseded, %s is %s'
                         % (old.id, old.state))
    k = new_item(tx, actor=actor, workspace_id=old.workspace_id, project_id=old.project_id,
                 type=old.type, title=title, text=text, origin='explicit',
                 supersedes_id=old.id, source_kind='user',
                 source_ref=Ref('knowledge_item', old.id), anchors=old.anchors)
    relate(tx, actor=actor, src=('knowledge_item', k.id), rel='supersedes',
           dst=('knowledge_item', old.id), tier='EXTRACTED', project_id=old.project_id,
           source_kind='user')
    return confirm(tx, actor=actor, knowledge_item_id=k.id,
                   reason='stated by the user (origin explicit)')


def _selected(tx, selector):
    if not isinstance(selector, dict) or not selector:
        raise ValueError('a selector names ids, or a project (and optionally a type/source)')
    if any(not isinstance(selector.get(k), (str, type(None))) for k in
           ('project_id', 'type', 'source_id')):
        raise ValueError("a selector's project_id, type and source_id are strings")
    if 'ids' in selector:
        if not (isinstance(selector['ids'], list)
                and all(isinstance(i, str) for i in selector['ids'])):
            raise ValueError("a selector's ids are a list of strings")
        return [_load(tx, i) for i in dict.fromkeys(selector['ids'])]
    eq = {k: selector[k] for k in ('project_id', 'type') if selector.get(k) is not None}
    if 'project_id' not in eq:
        raise ValueError('a selector without ids needs a project_id')
    got = tx.where(entities.KnowledgeItem, **eq)
    if selector.get('source_id'):
        got = [r for r in got if r.entity.source_ref is not None
               and r.entity.source_ref.id == selector['source_id']]
    return got


def forget(tx, *, actor, selector, mode='retract', dry_run=True):
    """The one forget entry point (§3, Cognee's shape). `retract` keeps the
    row and takes it out of context; `purge` also blanks its content and keeps
    a tombstone with its provenance. A dry run (the default) says what would
    change and changes nothing."""
    if mode not in ('retract', 'purge'):
        raise ValueError('mode is retract or purge')
    changes = []
    chosen = {r.entity.id: r for r in _selected(tx, selector)}
    if mode == 'purge':                 # a copy holds the same words: it goes with its origin
        for origin_id in list(chosen):
            chosen.update((i, _load(tx, i)) for i in _copies(tx, origin_id))
    for r in chosen.values():
        e = r.entity
        trigger = {'CONFIRMED': 'retract', 'CANDIDATE': 'reject'}.get(e.state)
        purge = mode == 'purge' and not e.purged
        if trigger is None and not purge:
            continue
        changes.append({'id': e.id, 'from': e.state, 'to': 'RETRACTED' if trigger else e.state,
                        'purge': purge})
        if dry_run:
            continue
        if trigger:
            lifecycle.fire(tx, entities.KnowledgeItem, e.id, trigger, actor=actor,
                           reason='forgotten (%s)' % mode)
            if trigger == 'retract':
                _constraints_moved(tx, actor, e, 'constraint %s forgotten' % e.id)
        if purge:
            tx.update(entities.KnowledgeItem, e.id,
                      {'title': '[purged]', 'text': '', 'anchors': (), 'constraint': None,
                       'purged': True}, actor=actor)
            # the kept answers of keyed commands (confirm, declare ...) hold the item too
            retention.drop_answers(tx, e.id)
            tx.append(new_event('knowledge_item.purged', Ref('knowledge_item', e.id), actor,
                                payload={'provenance': {'source_kind': e.source_kind,
                                                        'route_decision_id':
                                                            e.route_decision_id}},
                                workspace=e.workspace_id, project=e.project_id))
    return {'dry_run': dry_run, 'mode': mode, 'changes': changes, 'changed': bool(
        changes) and not dry_run}


# ── sharing across projects (fyq1842) ──────────────────────────────────────

def _copies(tx, origin_id):
    return [r.entity.src_id for r in tx.where(
        entities.Relation, dst_kind='knowledge_item', dst_id=origin_id, rel='copied_from')]


def share(tx, *, actor, knowledge_item_id):
    """Copy a CONFIRMED item of an open project into an item of no project: a
    CANDIDATE linked `copied_from`, delivered once confirmed and only while the
    origin stands. The words alone cross: no anchors, constraint or project."""
    old = _load(tx, knowledge_item_id).entity
    if old.state != 'CONFIRMED' or old.project_id is None:
        raise ValueError('only a CONFIRMED item of a project is shared')
    if old.type not in SHAREABLE or old.source_kind == 'review':
        raise ValueError('only a LESSON, PREFERENCE or STANDARD is shared, and never what '
                         'came from a review')
    if not context.gives(tx.conn, old.project_id):
        raise ValueError('%s belongs to a private project' % old.id)
    if _copies(tx, old.id):
        raise ValueError('%s was already shared' % old.id)
    k = new_item(tx, actor=actor, workspace_id=old.workspace_id, project_id=None,
                 type=old.type, title=old.title, text=old.text, origin='inferred',
                 source_kind='user', source_ref=Ref('knowledge_item', old.id))
    relate(tx, actor=actor, src=('knowledge_item', k.id), rel='copied_from',
           dst=('knowledge_item', old.id), tier='EXTRACTED', source_kind='user')
    return {'knowledge_item': view(_load(tx, k.id)), 'changed': True}


# ── feedback (domain-model §7.8) ───────────────────────────────────────────

def feedback_scope(tx, subject):
    """The (workspace, project) that feedback on *subject* and its promotion land in."""
    if subject.kind == 'mission':
        m = lifecycle.load(tx, entities.Mission, subject.id).entity
        return m.workspace_id, m.project_id
    if subject.kind == 'knowledge_item':
        k = _load(tx, subject.id).entity
        return k.workspace_id, k.project_id
    if subject.kind == 'message':
        row = tx.get(entities.Message, subject.id)
        own = row and context.own_private(tx.conn, row.entity)
        if own:
            return lifecycle.load(tx, entities.Project, own).entity.workspace_id, own
    return ids.GLOBAL_WORKSPACE, None


def record_feedback(tx, *, actor, subject, signal, text='', promote=None, project_id=None):
    """Feedback is history. With `promote` it is also the explicit step that
    proposes a PREFERENCE or LESSON: a CANDIDATE (§3: feedback never
    auto-confirms), optionally naming the live item (CONFIRMED, or since P7 a
    CANDIDATE) it replaces — linked `supersedes` now, and taking effect only
    when the new candidate is confirmed (`confirm`). Neither item changes state
    here, and neither is promoted."""
    subject = Ref.from_wire(subject)
    if subject.kind not in FEEDBACK_SUBJECTS:
        raise ValueError('feedback is about one of %s' % (FEEDBACK_SUBJECTS,))
    workspace, project = feedback_scope(tx, subject)
    if project_id is not None:          # said about a private project: it stays there
        workspace = lifecycle.load(tx, entities.Project, project_id).entity.workspace_id
        project = project_id
    fb =entities.Feedback(id=ids.new_id('feedback'), subject=subject, signal=signal,
                           text=text, workspace_id=workspace, project_id=project,
                           principal_id=actor.id)
    promoted = None
    if promote is not None:
        if promote.get('type') not in PROMOTABLE:
            raise ValueError('feedback promotes into one of %s' % (PROMOTABLE,))
        sup = promote.get('supersedes_id')
        if sup is not None:
            old = _load(tx, sup).entity
            if old.state not in ('CONFIRMED', 'CANDIDATE'):
                raise ValueError('%s is no longer live, so nothing can supersede it' % sup)
            if (old.workspace_id, old.project_id) != (workspace, project):
                raise ValueError('%s belongs to another project, so this promotion cannot '
                                 'supersede it' % sup)
        promoted = new_item(tx, actor=actor, workspace_id=workspace, project_id=project,
                            type=promote['type'], title=promote['title'],
                            text=promote.get('text', ''), origin='explicit',
                            supersedes_id=sup, source_kind='user',
                            source_ref=Ref('feedback', fb.id))
        fb = entities.Feedback(**dict(fb.to_dict(), subject=subject,
                                      promoted_knowledge_id=promoted.id))
        if sup is not None:
            relate(tx, actor=actor, src=('knowledge_item', promoted.id), rel='supersedes',
                   dst=('knowledge_item', sup), tier='EXTRACTED', project_id=project,
                   source_kind='user', source_ref=Ref('feedback', fb.id))
    tx.insert(fb, actor=actor)
    krow = None if promoted is None else tx.get(entities.KnowledgeItem, promoted.id)
    e = tx.append(new_event('feedback.received', Ref('feedback', fb.id), actor,
                            payload={'signal': signal, 'subject': {'kind': subject.kind,
                                                                   'id': subject.id},
                                     'promoted': None if krow is None else {
                                         f: v for f, v in view(krow).items()
                                         if f not in ('title', 'text', 'anchors', 'constraint')}},
                            workspace=workspace, project=project))
    return {'feedback_id': fb.id, 'promoted': None if krow is None else view(krow),
            'seq': e.seq}


# ── meeting import (context-and-knowledge §8) ──────────────────────────────

def import_meeting(tx, *, actor, name, held_at, notes_sha256, notes_size, imported_from,
                   project_id=None):
    """A Meeting over notes already in the artifact store. Importing the same
    notes into the same scope again returns the meeting there (idempotent).
    `held_at` None is notes that carry no date, imported only when the import
    path opted in (P7 D2): the meeting stays undated and Archeus asks for the
    date in the primary conversation, in this transaction."""
    if held_at is not None and instants.instant(held_at) is None:
        raise ValueError('held_at is an ISO date or time: %r' % (held_at,))
    workspace = ids.GLOBAL_WORKSPACE
    if project_id is not None:
        workspace = lifecycle.load(tx, entities.Project, project_id).entity.workspace_id
    for r in tx.where(entities.Meeting):
        if r.entity.project_id == project_id and r.entity.notes_artifact_id == notes_sha256:
            return {'meeting': view(r), 'changed': False}
    if tx.get(entities.Artifact, notes_sha256) is None:
        tx.insert(entities.Artifact(id=notes_sha256, media_type='text/markdown',
                                    size=notes_size), actor=actor)
    m = entities.Meeting(id=ids.new_id('meeting'), workspace_id=workspace, name=name,
                         held_at=held_at, project_id=project_id,
                         notes_artifact_id=notes_sha256, imported_from=imported_from)
    tx.insert(m, actor=actor)
    tx.append(new_event('meeting.imported', Ref('meeting', m.id), actor,
                        payload={'name': name, 'held_at': held_at}, workspace=workspace,
                        project=project_id))
    if held_at is None:
        from .conversation import ask_meeting_date
        ask_meeting_date(tx, actor=actor, meeting_id=m.id, name=name)
    return {'meeting': view(tx.get(entities.Meeting, m.id)), 'changed': True}


# ── recording what a call produced, with the call's end, in one command ─────

def _end(tx, actor, called, **counts):
    C.end_call(tx, actor=actor, route_decision_id=called['route_decision_id'],
               outcome={'state': 'ok', 'attempts': called['attempts'],
                        'account_ref': called['account_ref'], **counts},
               usage=called['usage'] or None)


def _provenance(called, source_kind, source_ref):
    return {'origin': 'inferred', 'source_kind': source_kind, 'source_ref': source_ref,
            'route_decision_id': called['route_decision_id'],
            'context_package_id': called['context_package_id']}


def record_knowledge_pass(tx, *, actor, called, project_id, workspace_id, inspection_id,
                          result, known_items=()):
    """Entities the model described, as INFERRED ENTITY CANDIDATEs citing the
    inspection; their relations INFERRED; a `contradicts` only towards a
    knowledge item the call was actually shown (`known_items`). An entity
    already live under the same name is not duplicated. Dangling relation ends
    are dropped and counted (the partial result the contract permits)."""
    src = Ref('repository_inspection', inspection_id)
    names, created, dup, rels, dropped = {}, 0, 0, 0, 0
    for e in result['entities']:
        k = key(e['name'])
        live = _live(tx, type_='ENTITY', project_id=project_id, workspace_id=workspace_id, k=k)
        if live is not None:
            names[k], dup = live.entity.id, dup + 1
            continue
        item = new_item(tx, actor=actor, workspace_id=workspace_id, project_id=project_id,
                        type='ENTITY', title=e['name'].strip(), text=e.get('summary') or '',
                        anchors=(e['module'],) if e.get('module') else (),
                        **_provenance(called, 'inspection', src))
        names[k], created = item.id, created + 1
    for r in result.get('relations') or ():
        a, b = names.get(key(r['from'])), names.get(key(r['to']))
        if a is None or b is None or a == b:
            dropped += 1
            continue
        rels += relate(tx, actor=actor, src=('knowledge_item', a), rel=r['rel'],
                       dst=('knowledge_item', b), tier='INFERRED', project_id=project_id,
                       source_kind='inspection', source_ref=src,
                       route_decision_id=called['route_decision_id'])[1]
    for c in result.get('contradicts') or ():
        a = names.get(key(c['entity']))
        if a is None or c['existing'] not in known_items:
            dropped += 1
            continue
        rels += relate(tx, actor=actor, src=('knowledge_item', a), rel='contradicts',
                       dst=('knowledge_item', c['existing']), tier='INFERRED',
                       project_id=project_id, source_kind='inspection', source_ref=src,
                       route_decision_id=called['route_decision_id'])[1]
    _end(tx, actor, called, items=created, duplicates=dup, relations=rels, dropped=dropped)
    return {'items': created, 'duplicates': dup, 'relations': rels, 'dropped': dropped}


def record_decisions(tx, *, actor, called, meeting_id, result):
    """DECISION candidates read from a meeting's notes (§8: never auto-confirmed),
    each linked `decided_in` to the meeting (EXTRACTED: that link is a fact)."""
    m = lifecycle.load(tx, entities.Meeting, meeting_id).entity
    src = Ref('meeting', meeting_id)
    created, dup = 0, 0
    for d in result['decisions']:
        k = key(d['statement'])
        if _live(tx, type_='DECISION', project_id=m.project_id, workspace_id=m.workspace_id,
                 k=k, source_ref={'kind': 'meeting', 'id': meeting_id}) is not None:
            dup += 1
            continue
        item = new_item(tx, actor=actor, workspace_id=m.workspace_id, project_id=m.project_id,
                        type='DECISION', title=d['statement'].strip(),
                        text=d.get('rationale') or '', **_provenance(called, 'import', src))
        relate(tx, actor=actor, src=('knowledge_item', item.id), rel='decided_in',
               dst=('meeting', meeting_id), tier='EXTRACTED', project_id=m.project_id,
               source_kind='import', source_ref=src)
        created += 1
    _end(tx, actor, called, items=created, duplicates=dup)
    return {'items': created, 'duplicates': dup}


def record_lessons(tx, *, actor, called, mission_id, result):
    """LESSON candidates from a mission that ended. The same lesson (same key,
    same scope) from another mission is not a second item: it is a second
    `learned_from`, and at CORROBORATION distinct missions the lesson confirms
    itself. Model confidence plays no part (p6-design-gate D4). Without a project it
    waits for the person: confirmed, it would reach every project (fyq1837)."""
    m = lifecycle.load(tx, entities.Mission, mission_id).entity
    src = Ref('mission', mission_id)
    created, corroborated, confirmed = 0, 0, 0
    for les in result['lessons']:
        k = key(les['title'])
        # matched among 'execution' only: a stored 'review' twin must neither swallow
        # nor be corroborated by this one
        kind = 'execution'
        live = _live(tx, type_='LESSON', project_id=m.project_id, workspace_id=m.workspace_id,
                     k=k, source_kind=kind)
        if live is None:
            item = new_item(tx, actor=actor, workspace_id=m.workspace_id,
                            project_id=m.project_id, type='LESSON', title=les['title'].strip(),
                            text=les.get('text') or '', **_provenance(called, kind, src))
            lid, created = item.id, created + 1
        else:
            lid = live.entity.id
        if relate(tx, actor=actor, src=('knowledge_item', lid), rel='learned_from',
                  dst=('mission', mission_id), tier='EXTRACTED', project_id=m.project_id,
                  source_kind=kind, source_ref=src,
                  route_decision_id=called['route_decision_id'])[1] and live is not None:
            corroborated += 1
        missions = {r.entity.dst_id for r in tx.where(
            entities.Relation, src_kind='knowledge_item', src_id=lid, rel='learned_from')}
        if (m.project_id is not None and len(missions) >= CORROBORATION
                and tx.get(entities.KnowledgeItem, lid).entity.state == 'CANDIDATE'):
            try:
                confirm(tx, actor=actor, knowledge_item_id=lid,
                        reason='corroborated by %d missions: %s' % (
                            len(missions), ', '.join(sorted(missions))))
            except ValueError:    # its predecessor has ended: this lesson waits, the pass goes on
                continue
            confirmed += 1
    _end(tx, actor, called, items=created, corroborated=corroborated, confirmed=confirmed)
    return {'items': created, 'corroborated': corroborated, 'confirmed': confirmed}


# ── consolidation, asked for by the user (T-1093) ──────────────────────────

#: the most items one consolidation call may re-check
CONSOLIDATE_MAX = 50


def request_consolidation(tx, *, actor, project_id, max_items=20):
    """The user's explicit ask for one consolidation pass over a project's
    knowledge: an event the knowledge worker answers (one call, capped per day).
    Nothing else ever starts one."""
    if actor.kind != 'user_device':
        raise A.NotPermitted('only the user asks for a consolidation (T-1093)')
    if isinstance(max_items, bool) or not isinstance(max_items, int) or not (
            1 <= max_items <= CONSOLIDATE_MAX):
        raise ValueError('max_items is an integer from 1 to %d' % CONSOLIDATE_MAX)
    p = lifecycle.load(tx, entities.Project, project_id).entity
    e = tx.append(new_event('project.consolidation_requested', Ref('project', p.id), actor,
                            payload={'max_items': max_items}, workspace=p.workspace_id,
                            project=p.id))
    return {'project_id': p.id, 'max_items': max_items, 'seq': e.seq}


def record_consolidation(tx, *, actor, called, project_id, shown, sources, result):
    """What a consolidation call answered, with its call's end. It only adds: a
    `supersede` becomes a CANDIDATE naming the item it would replace
    (`supersedes_id`), which takes effect only when the user confirms it; the old
    item is not touched. An id the call was not shown is dropped; a supersede whose
    quote is not in the facts it was given, or for an item that already has a
    replacement waiting, is flagged instead, as is every `flag`. Nothing is deleted
    and nothing is confirmed."""
    created, kept, flagged, dropped = 0, 0, [], 0
    waiting = {r.entity.supersedes_id for r in tx.where(entities.KnowledgeItem,
                                                         project_id=project_id)
               if r.entity.state == 'CANDIDATE' and r.entity.supersedes_id}
    for a in result['items']:
        if a['id'] not in shown:
            dropped += 1
            continue
        if a['verdict'] == 'keep':
            kept += 1
            continue
        old = tx.get(entities.KnowledgeItem, a['id']).entity
        quote = (a.get('quote') or '').strip()
        if (a['verdict'] == 'flag' or not quote or old.id in waiting or old.source_ref is None
                or quote not in sources.get(old.source_ref.id, '')):
            flagged.append(old.id)
            continue
        k = new_item(tx, actor=actor, workspace_id=old.workspace_id, project_id=old.project_id,
                     type=old.type, title=a['title'].strip(), text=a.get('text') or '',
                     anchors=old.anchors, supersedes_id=old.id,
                     **_provenance(called, 'inspection', old.source_ref))
        relate(tx, actor=actor, src=('knowledge_item', k.id), rel='supersedes',
               dst=('knowledge_item', old.id), tier='INFERRED', project_id=old.project_id,
               source_kind='inspection', source_ref=old.source_ref,
               route_decision_id=called['route_decision_id'])
        waiting.add(old.id)
        created += 1
    _end(tx, actor, called, items=created, kept=kept, flagged=flagged, dropped=dropped)
    return {'items': created, 'kept': kept, 'flagged': flagged, 'dropped': dropped}
