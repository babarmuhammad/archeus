"""The TUI's screens (p17-design-gate §3–§5): one function per destination,
Control section and inspector, each the terminal form of the SPA surface of the
same name. A screen reads through the app's cache, writes lines into a `Doc`,
and offers commands only where the SPA does — each one Core command, disabled
with a reason where the row says so. Nothing here decides a state, a policy, a
route, a session or a verdict.
"""

import contextlib
import functools
import json
import logging
import math
import os
import time
import unicodedata

from .._api import endpoints
from . import present as P
from . import sync as S
from .client import CoreError
from ._tables import CONTROL_SECTIONS, DESTINATIONS, INSPECTOR_TABS, TABS

# what a digest headline means in words (Now.tsx HEADLINE)
HEADLINE = {'needs_you': 'needs you', 'drift_found': 'drift found', 'failed': 'failed',
            'completed': 'completed', 'drift_cleared': 'drift cleared',
            'progressed': 'progressed', 'new_messages': 'new messages'}
SETTLED = ('COMPLETED', 'CANCELLED', 'FAILED', 'BLOCKED', 'PAUSED', 'APPROVAL_REQUIRED')
# design system §7: the TUI's object-kind letters
LETTER = {'mission': 'M', 'project': 'P', 'repository': 'R', 'decision': 'D', 'person': '@',
          'meeting': 'N', 'knowledge_item': 'K', 'idea': 'I', 'automation': 'A',
          'account': '$'}
# objects named as a person would, from the list Core already returned (ui.tsx RefLabel);
# read from the cache only: a row never makes a request of its own (p17-design-gate §7)
LISTED = {'mission': (endpoints.list_missions, 'missions', lambda r: r.get('title')),
          'project': (endpoints.list_projects, 'projects', lambda r: r.get('name')),
          'knowledge_item': (endpoints.list_knowledge, 'knowledge', lambda r: r.get('title')),
          'session': (endpoints.list_sessions, 'sessions',
                      lambda r: '%s %s session' % (r.get('harness_id'), r.get('mode')))}
WORK_GROUPS = (('needs', 'Needs you', ('needs_you',)),
               ('active', 'Active', ('active', 'verifying', 'reviewing', 'approved')),
               ('planning', 'Planning', ('planning',)), ('blocked', 'Blocked', ('blocked',)),
               ('paused', 'Paused', ('paused',)), ('done', 'Done', ('done',)),
               ('ended', 'Failed or cancelled', ('failed', 'inactive')))
PAGE = 50
ATTENTION_KIND = {'approval': 'Approval', 'verification': 'Waiting for your acceptance',
                  'mission': 'Planning asks you', 'knowledge': 'Knowledge proposal',
                  'drift': 'Architecture drift', 'automation': 'Automation suspended',
                  'account': 'Account needs signing in'}
# a reason that changes what the item is (P21 D12; Attention.tsx REASON_LABEL)
ATTENTION_REASON = {'account.limited': 'Account at its usage limit',
                    'account.degraded': 'Account failing',
                    'account.open': 'Account stopped after repeated errors',
                    'mission.policy': 'The policy denies this plan',
                    'mission.denial_limit': 'Paused after repeated refusals',
                    'mission.no_resource': 'No resource can run this mission',
                    'mission.cancelled_tasks': 'Accept the result without cancelled tasks?',
                    'mission.all_cancelled': 'Every task was cancelled',
                    'mission.task_cancelled': 'Blocked after a task was cancelled',
                    'mission.review_stopped': 'The model review stopped: you decide',
                    'mission.objections_unconfirmed': 'No objection confirmed: you decide',
                    'mission.review_rejected': 'The review rejected the result: you decide',
                    'mission.stopped': 'Stopped: resume or cancel',
                    'mission.estopped': 'Stopped by the emergency stop',
                    'mission.replans_spent': 'No replan left: resume or cancel'}
ENDED_MISSION = ('COMPLETED', 'CANCELLED', 'FAILED')
ATTENTION_MACHINE = {'approval': 'approval', 'verification': 'verification',
                     'mission': 'mission', 'knowledge': 'knowledge_item',
                     'drift': 'architecture', 'automation': 'automation',
                     'account': 'account_health'}
# what a body of another shape raises while it is read into lines
SHAPE_ERRORS = (ArithmeticError, AttributeError, LookupError, TypeError, ValueError)
TAIL = 200
TIMELINE_PAGES = 8              # the first page plus the newest older pages; the middle ones are dropped
# ponytail: a dropped middle page leaves a gap with no marker; add one if a long timeline is read this way
KNOWLEDGE_STATES = P.KNOWLEDGE_STATES


def dest(id_):
    return next(d for d in DESTINATIONS if d['id'] == id_)


class Doc:
    """The body of one screen: lines, the rows a cursor can rest on (each with
    where Enter goes and the commands it offers), and the screen's commands."""

    def __init__(self, app, width):
        self.app, self.st, self.width = app, app.st, width
        self.lines, self.acts, self.title = [], [], ''
        self.item_rows = {}                 # attention ref id -> the line its card starts on
        self._changed = None

    def add(self, text='', target=None, acts=None):
        if (target and target[0] == 'open' and text.startswith('  ')
                and (target[1], target[2]) in self.changed()):
            # T2 (ADR-0026 §1; p19-design-gate B2): the row's own left edge
            # belongs to the thread; `›` beside it is the cursor's, never this
            text = self.st.paint('│', 'thread') + text[1:]
        self.lines.append({'text': text, 'target': target, 'acts': list(acts or ())})

    def changed(self):
        """The objects Core's digest names: changed since the user last looked."""
        if self._changed is None:
            d = self.app.read(endpoints.digest())['data']
            d = d if isinstance(d, dict) else {}
            self._changed = {o for o in map(_digest_obj, _rows(d, 'groups') or ()) if o}
        return self._changed

    def h(self, title):
        """A section heading; it often carries Core text, so it is cleaned."""
        if self.lines:
            self.add()
        self.add(self.st.t(title, 'text', bold=True))

    def hint(self, text, indent=2):
        from .view import wrap
        for x in wrap(text, self.width - 2, indent):
            self.add(self.st.paint(x, 'text-2'))

    def empty(self, text):
        self.hint(text)

    def para(self, core_text, indent=2, role=None):
        from .view import wrap
        for x in wrap(core_text, self.width - 2, indent):
            self.add(self.st.paint(x, role))

    def kv(self, rows, indent=2):
        w = max((len(k) for k, _ in rows), default=0)
        for k, v in rows:
            self.add(' ' * indent + self.st.t(k.ljust(w), 'text-2') + '  ' + v)

    def load(self, path, what):
        """Core's answer for *path*, or None after saying why there is none."""
        e = self.app.read(path)
        if e['data'] is None:
            if e['error'] is not None:
                self.add('  ' + self.st.paint('%s is unavailable: ' % what.capitalize(),
                                              'state.blocked')
                         + self.st.t(S.explain(e['error'].refusal()), 'state.blocked'))
            else:
                self.hint('Reading %s…' % what)
            return None
        if e['error'] is not None:
            self.add('  ' + self.st.paint('%s could not be refreshed, shown as last read: '
                                          % what.capitalize(), 'state.attention')
                     + self.st.t(S.explain(e['error'].refusal()), 'state.attention'))
        return e['data']

    def act(self, *a, **k):
        self.acts.append(Act(*a, **k))

    def fresh(self, path):
        f = fresh(self.app, path)
        if f:
            self.add(f)


@contextlib.contextmanager
def guarded(app, doc, what):
    """A part of a screen that Core's answer cannot be read into is taken out whole,
    its commands with it, and said in one line (fyq1704)."""
    lines, acts, rows = len(doc.lines), len(doc.acts), dict(doc.item_rows)
    try:
        yield
    except SHAPE_ERRORS as e:
        del doc.lines[lines:], doc.acts[acts:]
        doc.item_rows = rows
        seen = (what, type(e).__name__, str(e))
        if seen not in app.unread:          # a screen is built on every redraw: log it once
            app.unread.add(seen)
            logging.getLogger(__name__).exception('could not read %s', what)
        for x in app.cache.values():        # the next redraw asks Core again
            if x['error'] is None:          # failed reads keep their own schedule (fyq691)
                x['stale'] = True
        doc.hint('Could not read %s: unexpected answer from Core. Any key asks again.' % what)


def Act(key, label, scope, run, *, reread=(), confirm=None, disabled=None, fields=(),
        done=None, ident=None, sent=None, suggest=None, draft=None):
    """One Core command offered on screen (the SPA's ActionButton): *run* gets
    the action's idempotency key and the values of its *fields*. *suggest*: a field's
    name to the function answering folder suggestions for what is typed in it. *draft*:
    field name to what each prompt starts with."""
    return {'key': key, 'label': label, 'scope': scope, 'run': run, 'reread': list(reread),
            'confirm': confirm, 'disabled': disabled, 'fields': list(fields), 'done': done,
            'ident': ident or label, 'sent': sent, 'suggest': suggest or {},
            'draft': {} if draft is None else draft}


# ── shared pieces ────────────────────────────────────────────────────────────

def T(app, s, role=None, bold=False):
    return app.st.t(s, role, bold)


def fresh(app, path):
    """The freshness word, when a view is not current (ui.tsx Fresh)."""
    e = app.cache.get(path)
    if e is None:
        return ''
    f = S.freshness(app.conn, {'gen': e['gen'], 'error': e['error'], 'pending': e['stale'],
                               'hasData': e['data'] is not None})
    text = {'current': None, 'stale': 'updating…', 'reconnecting': 'may be out of date',
            'unavailable': 'unavailable'}[f]
    if not text:
        return ''
    seq = ' · as of event %s' % e['seq'] if e['seq'] is not None and f != 'unavailable' else ''
    return '  ' + app.st.paint(text + seq, 'state.attention')


def ago(app, iso):
    return P.ago(iso, app.now_ms())


def ref_text(app, kind, id_, name, fallback):
    lead = (LETTER[kind] + ' ') if kind in LETTER else kind.replace('_', ' ') + ' '
    return T(app, lead, 'text-2') + T(app, name or fallback)


def ref_label(app, kind, id_):
    """An object as a person would name it: its name from a cached list that holds
    it, else its kind and a short id."""
    n = LISTED.get(kind)
    name = None
    if n:
        rows = ((app.cache.get(n[0]()) or {}).get('data') or {}).get(n[1]) or ()
        row = next((r for r in rows if r.get('id') == id_), None)
        name = n[2](row) if row else None
    return ref_text(app, kind, id_, name, id_[:12] + '…')


def _digest_obj(x):
    """The (kind, id) a digest group names, or None when Core's row has no usable ref (owner 199)."""
    r = x.get('ref')
    if isinstance(r, dict) and isinstance(r.get('kind'), str) and isinstance(r.get('id'), str):
        return r['kind'], r['id']
    return None


def resources(app, r):
    """Harness, model, account (and effort) as separate labelled fields."""
    return '  '.join(app.st.paint(f['label'], 'text-2') + ' ' + T(app, f['value'])
                     for f in P.resource_line(r))


def open_(kind, id_, tab=None):
    return ('open', kind, id_, tab)


def go(**route):
    return ('go', route)


def relations(app, doc, kind, id_):
    """The Relations tab: an object's authoritative edges as a list grouped by
    relationship, each with the tier as a word and the field it was read from;
    a superseded or ended neighbour is marked, never shown as current. Core's
    graph route focused on the object is the one source (p19-design-gate B1)."""
    g = doc.load(endpoints.world_graph(focus='%s:%s' % (kind, id_), depth=1, limit=1000),
                 'the relationships')
    if g is None:
        return
    edges = P.edge_rows(g['edges'], {'kind': kind, 'id': id_})
    cut = 'The list is cut: not all relationships are shown.'
    if not edges:
        doc.empty(cut if g.get('truncated') else 'No recorded relationships.')
        return
    if g.get('truncated'):
        doc.hint(cut)
    groups = {}
    for e in edges:
        groups.setdefault(e['rel'], []).append(e)
    names = {(n['kind'], n['id']): n.get('label') for n in g.get('nodes') or () if isinstance(n, dict)}
    for rel, es in groups.items():
        doc.add('  ' + T(app, rel, 'text', bold=True))
        for e in es:
            to = e['to']
            bits = ['    ' + ref_text(app, to['kind'], to['id'], names.get((to['kind'], to['id'])),
                                     to['id'])]
            if e.get('tier'):
                bits.append(T(app, e['tier'].lower(), 'text-2'))
            if e.get('inactive'):
                bits.append(app.st.paint('no longer current', 'state.paused'))
            bits.append(T(app, 'from ' + e['field'], 'text-2'))     # it names Core's label
            doc.add('  '.join(bits), target=open_(e['to']['kind'], e['to']['id']))


def mission_row(app, doc, m, waiting=False):
    bits = [app.st.badge('mission', m['state']), T(app, m['title'], 'text')]
    if waiting:
        bits.append(app.st.paint('waiting on you', 'state.attention'))
    line = P.status_line(m)
    if line:
        bits.append(T(app, line, 'text-2'))
    if m.get('origin') == 'automation':
        bits.append(app.st.paint('from an automation', 'text-2'))
    bits.append(app.st.paint(ago(app, m.get('updated_at')), 'text-2'))
    doc.add('  ' + '  '.join(bits), target=open_('mission', m['id']))


def reread_mission(mid):
    return [endpoints.get_mission(mid), endpoints.list_missions(), endpoints.attention_items()]


def post(app, path):
    return lambda key, values, body=None: app.core.post(path, dict(body or {},
                                                                    idempotency_key=key))


# ── Now ──────────────────────────────────────────────────────────────────────

def _rows(body, key):
    """The list under *key* of a Core body, or None when the body or a row is not an object."""
    if not isinstance(body, dict):
        return None
    rows = body.get(key) or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        return None
    return rows


def now(app, doc):
    # a failed read or a body that is not an object is unknown (None), so the sentence says
    # unavailable, not idle; rows and digest entries of the wrong shape are skipped, not raised
    ml = app.read(endpoints.list_missions())['data']
    att = app.read(endpoints.attention_items())['data']
    att = att if isinstance(att, dict) else None
    rows = _rows(ml, 'missions')
    if rows is not None and not all(isinstance(m.get('state'), str) for m in rows):
        rows = None
    active = None if rows is None else [m for m in rows if m['state'] not in SETTLED]
    needs = None if att is None else P._count(att.get('count'))
    n_active = None if active is None else len(active)
    doc.add('  ' + app.st.paint(P.state_sentence(n_active, needs), 'text'))
    g = doc.load(endpoints.digest(), 'the digest')
    g = g if isinstance(g, dict) else None
    if g and P._count(g.get('count')):
        count = P._count(g['count'])
        doc.h('Since you last looked · %d %s' % (count, 'change' if count == 1 else 'changes'))
        up_to = g.get('up_to_seq')
        doc.act('D', 'Dismiss', 'control',
                lambda key, v: app.core.post(endpoints.ack_digest(), {'up_to_seq': up_to}),
                reread=[endpoints.digest()])
        if g.get('truncated'):
            doc.hint('Some older events are no longer kept; this is what remains.')
        skipped = 0
        groups = g.get('groups') if isinstance(g.get('groups'), list) else []
        for x in groups:
            if not isinstance(x, dict) or not isinstance(x.get('headline'), str) \
                    or P._count(x.get('count')) is None:
                skipped += 1
                continue
            n = P._count(x['count'])
            if x['headline'] == 'new_messages':          # R13-03: one row, no raw ids
                doc.add('  ' + T(app, '%d new %s' % (n, 'message' if n == 1 else 'messages')),
                        target=go(view='now'))
                continue
            o = _digest_obj(x)
            if o is None:          # owner 199: a group without a usable ref is skipped, counted, logged
                skipped += 1
                continue
            doc.add('  ' + ref_label(app, *o) + '  '
                    + T(app, HEADLINE.get(x['headline'], x['headline'])) + ' · %d %s'
                    % (n, 'event' if n == 1 else 'events'),
                    target=open_(*o))
        if skipped:
            logging.getLogger(__name__).warning('digest groups skipped (no ref): %d', skipped)
            doc.hint('%d rows could not be shown' % skipped)
    doc.h('Happening now' + fresh(app, endpoints.list_missions()))
    if active is None:
        doc.hint('The missions could not be shown.')
    elif active:
        for m in active:
            mission_row(app, doc, m)
    else:
        doc.empty('Nothing is in progress. Tell Archeus what you want: [M] Message.')
    doc.h('Needs you')
    attention_items(app, doc, limit=3)
    conversation(app, doc)


def conversation(app, doc, cid='primary', title='Conversation'):
    """The primary conversation on Now, a mission's thread on its Now tab (P19
    S1: a mission's id names its thread)."""
    doc.h(title)
    doc.act('M', 'Message', 'control',
            lambda key, v: app.core.post(endpoints.post_message(cid),
                                         {'text': v['text'], 'idempotency_key': key}),
            fields=[('text', 'Tell Archeus what you want', True)],
            reread=[endpoints.list_messages(cid)], ident='message:' + cid,
            sent='Sent — Archeus is reading it.')
    with guarded(app, doc, 'the conversation'):
        ml = doc.load(endpoints.list_messages(cid), 'the conversation')
        if ml is None:
            return
        msgs = ml['messages']
        shown = msgs[-100:]
        if not shown:
            doc.empty('No messages yet. Tell Archeus what you want: [M] Message.')
        if len(msgs) > len(shown):
            doc.hint('%d older messages are not shown.' % (len(msgs) - len(shown)))
        for m in shown:
            with guarded(app, doc, 'one message'):
                who = {'archeus': 'Archeus', 'user': 'You'}.get(m['author'], 'System')
                doc.add('  ' + app.st.paint(who, 'text', bold=True) + '  '
                        + app.st.paint(ago(app, m.get('created_at')), 'text-2')
                        + ('  ' + app.st.paint('(AI-generated)', 'text-2') if m['author'] == 'archeus'
                           else ''))
                doc.para(m['text'], indent=4)
                for i, c in enumerate(m.get('cards') or []):
                    card(app, doc, m, i, c, cid)


def card(app, doc, m, i, c, cid='primary'):
    """A card links the live object it names; a challenge or clarification is
    answered through P7's command."""
    kind, id_, type_ = c['ref']['kind'], c['ref']['id'], c['type']
    ident = 'card:%s:%d' % (m['id'], i)
    reread = [endpoints.list_messages(cid)]
    if type_ in ('challenge', 'clarification') and kind == 'intent':
        path = endpoints.clarify_intent(id_)
        if type_ == 'challenge':
            acts = [Act('Y', 'Proceed anyway', 'control',
                        lambda key, v: app.core.post(path, {'choice': 'proceed',
                                                            'idempotency_key': key}),
                        reread=reread, ident=ident + ':y'),
                    Act('N', 'Drop it', 'control',
                        lambda key, v: app.core.post(path, {'choice': 'drop',
                                                            'idempotency_key': key}),
                        reread=reread, ident=ident + ':n')]
            text = 'Archeus disagrees with what is recorded. Keep going, or drop it?'
        else:
            acts = [Act('W', 'Answer', 'control',
                        lambda key, v: app.core.post(path, {'text': v['answer'],
                                                            'idempotency_key': key}),
                        fields=[('answer', 'Your answer', True)], reread=reread,
                        ident=ident + ':w')]
            text = 'Archeus needs an answer before it can start.'
        doc.add('    ' + T(app, '[' + type_ + '] ', 'state.attention')
                + app.st.paint(text), acts=acts)
        return
    if type_ == 'approval' and kind == 'approval':
        return chat_approval(app, doc, id_, ident, cid)
    if type_ == 'estop':
        # the card is the confirmation; its command is the strip's (P19 B10, G2)
        armed = (app.read(endpoints.status())['data'] or {}).get('armed', True)
        acts = [] if not armed else [Act('E', 'Emergency stop', 'control',
                                         lambda key, v: app.core.post(endpoints.estop(),
                                                                      {'idempotency_key': key}),
                                         reread=[endpoints.health(), endpoints.status()],
                                         ident=ident + ':e')]
        doc.add('    ' + T(app, '[emergency stop] ', 'state.attention') + app.st.paint(
            'Every running execution is killed now and Archeus refuses new work until you '
            're-arm it.' if armed else 'The emergency stop is engaged.'), acts=acts)
        return
    if type_ == 'stop' and kind == 'mission':
        # one card: Core pauses the mission in the confirming turn; the work is kept (Q332)
        mi = app.read(endpoints.get_mission(id_))['data'] or {}
        live = mi.get('state') in ('EXECUTING', 'PAUSED')
        if not live:
            reason = 'This mission is %s.' % str(mi.get('state') or 'unknown').lower()
        elif c.get('based_on') != mi.get('version'):
            reason = 'This ask is not current.'
        else:
            reason = None
        acts = [Act('T', 'Stop mission', 'control',   # the mission screen's own Stop is S
                    lambda key, v: app.core.post(
                        endpoints.post_message(cid), {'text': 'stop', 'idempotency_key': key,
                                                      'confirm': {'message_id': m['id']}}),
                    reread=reread + [endpoints.get_mission(id_), endpoints.list_missions()],
                    disabled=reason, ident=ident + ':s')]
        doc.add('    ' + T(app, '[stop] ', 'state.attention') + T(
            app, 'Stop "%s": it is paused, the work is kept.' % (mi.get('title') or id_)),
            acts=acts)
        return
    if type_ in ('pause', 'resume', 'cancel') and kind == 'mission':
        # Core asks with this card (A-PAUSE-1206); confirming posts the verb in the turn
        # naming this message, and Core's stale-card check decides. The act is offered
        # only where Core would take it (fyq1537): the mission's state, the card's
        # based_on, and a card already confirmed in this session is no longer armed.
        label = {'pause': 'Pause mission', 'resume': 'Resume mission',
                 'cancel': 'Cancel mission'}[type_]
        key = {'pause': 'V', 'resume': 'Q', 'cancel': 'J'}[type_]   # the mission screen has P R S
        mi = app.read(endpoints.get_mission(id_))['data'] or {}
        verbs = {'pause': ('pause',), 'resume': ('resume', 'unblock'),
                 'cancel': ('cancel', 'reject')}     # reject: the edge a waiting plan has
        if m['id'] in app.ui.get('confirmed_cards', ()):
            reason = 'Already confirmed.'
        elif not P.offers('mission', mi.get('state'), *verbs[type_]):
            reason = 'This mission is %s.' % str(mi.get('state') or 'unknown').lower()
        elif type_ == 'resume' and mi.get('state') in ('PAUSED', 'BLOCKED') \
                and mi.get('held_from') is None:
            reason = 'This mission has no record of where it was held from.'
        elif c.get('based_on') != mi.get('version'):
            reason = 'This ask is not current.'
        else:
            reason = None

        # a cancel confirmation needs the step-up PIN from a paired client (fyq1601, Q139)
        sync = app.read(endpoints.sync())['data'] or {}
        capability = ((sync.get('client') or {}).get('capabilities') or {}).get('step_up')
        cancel = type_ == 'cancel'
        needs_pin = cancel and capability == 'pin'
        pin = [('step_up', 'This client’s PIN (step-up)', True)] if needs_pin else []
        cannot = ('This client has no PIN: it cannot satisfy a step-up.'
                  if cancel and capability not in ('local', 'pin') else None)

        def run(k, v):
            body = {'text': type_, 'idempotency_key': k, 'confirm': {'message_id': m['id']}}
            if v.get('step_up'):
                body['step_up'] = v['step_up']
            r = app.core.post(endpoints.post_message(cid), body)
            app.ui.setdefault('confirmed_cards', []).append(m['id'])
            return r
        # cancel is irreversible: it asks first, as its sibling Stop does (owner Q280)
        acts = [Act(key, label, 'control', run, reread=reread + reread_mission(id_),
                    confirm=('Cancel the mission now: a cancelled mission does not come back.'
                             if cancel else None),
                    disabled=reason or cannot, fields=pin, ident=ident + ':v')]
        doc.add('    ' + T(app, '[%s] ' % type_, 'state.attention')
                + T(app, c.get('says') or 'mission %s' % id_),
                target=None if c.get('says') else open_(kind, id_), acts=acts)
        return
    if type_ == 'change':
        # Core's proposal (P19 B10, ADR-0042 §3): confirming runs the existing
        # `admin` route with Core's own body; a mission's closes once re-set
        cmd = c['command']
        since = None
        if c['scope'] == 'mission':
            since = ((app.read(endpoints.get_mission(id_))['data'] or {})
                     .get('resource_preferences') or {}).get('since')
        stale = c['scope'] == 'mission' and since != c['based_on']
        if cmd['name'] == 'setMissionResources':
            act = Act('P', 'Set routing preferences', 'admin',
                      lambda key, v: app.core.post(endpoints.set_mission_resources(cmd['id']),
                                                   dict(cmd['body'], idempotency_key=key)),
                      reread=reread + [endpoints.get_mission(cmd['id'])], ident=ident + ':p',
                      disabled='The mission’s resources were set again since.' if stale
                      else None)
        elif cmd['name'] == 'setResourcePolicy':
            act = Act('P', 'Save policy', 'admin',
                      lambda key, v: app.core.post(endpoints.set_resource_policy(cmd['id']),
                                                   dict(cmd['body'], idempotency_key=key)),
                      reread=reread + [endpoints.list_accounts()], ident=ident + ':p')
        else:
            doc.add('    ' + T(app, '[change] ', 'state.attention') + T(app, c['says']))
            doc.hint('This change cannot be saved here: its command is unknown.')
            return
        doc.add('    ' + T(app, '[change] ', 'state.attention') + T(app, c['says']), acts=[act])
        return
    if type_ == 'route_explanation' and kind == 'route_decision':
        rd = app.read(endpoints.get_route_decision(id_))['data'] or {}
        doc.add('    ' + T(app, '[route explanation] ', 'text-2')
                + T(app, rd.get('explanation') or 'route decision %s' % id_),
                target=open_(kind, id_))
        return
    bits = ['    ' + T(app, '[' + type_.replace('_', ' ') + ']', 'text-2'),
            T(app, '%s %s' % (kind, id_))]
    if kind == 'mission':
        e = app.read(endpoints.get_mission(id_))
        if e['data']:
            bits += [T(app, e['data']['title']), app.st.badge('mission', e['data']['state'])]
    doc.add('  '.join(bits), target=open_(kind, id_))


def chat_approval(app, doc, aid, ident, cid):
    """An approval asked for, in the conversation (P19 S3): its Approve and
    Reject send the turn with this card's hash and version, and Core decides
    it as Attention's commands do (G1); a step-up is given in Attention."""
    a = app.read(endpoints.get_approval(aid))['data']
    if a is None:
        doc.add('    ' + T(app, '[approval] approval %s' % aid, 'text-2'))
        return
    scope = (a.get('presented') or {}).get('scope') or a['kind']
    me = (app.read(endpoints.sync())['data'] or {}).get('client') or {}
    capability = (me.get('capabilities') or {}).get('step_up')
    # a local client's step-up is being local; a PIN is asked for in Attention
    step_up = (None if not a.get('step_up') else
               'It needs this client’s PIN, which Attention asks for.' if capability == 'pin'
               else 'This client has no PIN: it cannot satisfy a step-up.'
               if capability not in ('local', 'pin') else None)
    closed = ('This approval is %s.' % a['state'].lower() if a['state'] != 'PENDING'
              else 'Not decidable now: %s.' % (a.get('eligible_why') or 'no reason given')
              if not a.get('eligible') else step_up)
    # refusing has its own gate (fyq565): an approval Core will refuse stays rejectable
    refuse_closed = ('This approval is %s.' % a['state'].lower() if a['state'] != 'PENDING'
                     else None if a.get('refuse_eligible', a.get('eligible'))
                     else 'Not decidable now: %s.' % (a.get('eligible_why') or 'no reason given'))
    reread = [endpoints.list_messages(cid), endpoints.get_approval(aid),
              endpoints.attention_items(), endpoints.list_missions()]

    decision = {'approval_id': aid, 'action_hash': a['action_hash'],
                'expected_version': a['version']}

    def decide(text):
        return lambda key, v: app.core.post(endpoints.post_message(cid), {
            'text': text, 'decision': decision, 'idempotency_key': key})
    acts = [Act('A', 'Approve', 'approve', decide('approve'), reread=reread, disabled=closed,
                ident=ident + ':a', confirm='Approve %s.' % clean_title(scope)),
            Act('R', 'Reject', 'approve', decide('reject'), reread=reread, disabled=refuse_closed,
                ident=ident + ':r',
                confirm='Reject what this approval asks. A decided approval cannot be changed.')]
    doc.add('    ' + T(app, '[approval] ', 'state.attention') + T(app, 'Approve %s?' % scope)
            + ('  ' + T(app, closed, 'text-2') if closed else ''), acts=acts)
    if a['kind'] == 'action':
        for w in (a.get('presented') or {}).get('what') or []:
            doc.para(' '.join(x for x in (w.get('class'), w.get('target')) if x), indent=6)
            exactly(doc, w)


# ── Work ─────────────────────────────────────────────────────────────────────

def group_of(m, waiting):
    cls = P.present('mission', m.get('state'))['cls']
    if m['id'] in waiting and cls not in ('done', 'inactive', 'failed'):
        return 'needs'
    return next((g for g, _t, cs in WORK_GROUPS if cls in cs), 'ended')


def work(app, doc):
    project = app.route.get('project')
    path = endpoints.list_missions(project=project)
    if project:
        doc.hint('Missions of one project · [Esc] all missions')
    doc.fresh(path)
    ml = doc.load(path, 'the missions')
    att = app.read(endpoints.attention_items())['data'] or {}
    waiting = {i.get('mission_id') for i in att.get('items', []) if i.get('mission_id')}
    if ml is not None:
        if not ml['missions']:
            doc.empty('No missions yet. Tell Archeus what you want on Now.')
        # a row Core's schema marks required, missing, is skipped and counted, not drawn
        shown = [m for m in ml['missions']
                 if isinstance(m.get('id'), str) and isinstance(m.get('updated_at'), str)]
        if len(shown) < len(ml['missions']):
            import logging
            logging.getLogger(__name__).warning(
                'mission rows skipped: %s', [m.get('id') for m in ml['missions'] if m not in shown])
            doc.hint('%d rows could not be shown' % (len(ml['missions']) - len(shown)))
        for gid, title, _cs in WORK_GROUPS:
            ms = sorted((m for m in shown if group_of(m, waiting) == gid),
                        key=lambda m: m.get('updated_at') or '', reverse=True)
            if not ms:
                continue
            doc.h('%s · %d' % (title, len(ms)))
            for m in ms[:PAGE]:
                mission_row(app, doc, m, m['id'] in waiting)
            if len(ms) > PAGE:
                doc.hint('%d more not shown.' % (len(ms) - PAGE))
    ideas = (app.read(endpoints.list_ideas())['data'] or {}).get('ideas') or []
    if ideas:
        doc.h('Ideas · %d' % len(ideas))
        for i in ideas:
            target = open_('mission', i['promoted_mission_id']) if i.get('promoted_mission_id') \
                else None
            doc.add('  ' + app.st.badge('idea', i['state']) + '  '
                    + T(app, i.get('title') or i.get('text'))
                    + ('  ' + app.st.paint('its mission', 'text-2') if target else ''),
                    target=target)


# ── World ────────────────────────────────────────────────────────────────────

def review(app, doc):
    """One candidate after another (the SPA's Review.tsx). The order is fixed
    when the review starts; `app.ui['review']` holds it until the screen is left."""
    doc.title = 'To review'
    st = app.ui.setdefault('review', {})
    app.read(endpoints.list_projects())
    pid = st.get('project')
    doc.add('  ' + app.st.paint('Project: ', 'text-2')
            + (ref_label(app, 'project', pid) if pid else app.st.paint('all', 'text-2'))
            + app.st.paint('   [p] next project', 'text-2'))
    if 'order' not in st:
        kl = doc.load(endpoints.list_knowledge(state='CANDIDATE', project=pid),
                      'what waits for review')
        if kl is None:
            return
        rows = sorted(kl['knowledge'], key=lambda k: str(k.get('observed_at')))  # ties: Core's order
        st.update(order=[k['id'] for k in rows], pos=0, skipped=0, said='')

    def advance(kid, word, state=''):
        if st['pos'] < len(st['order']) and st['order'][st['pos']] == kid:
            st['pos'] += 1
            st['skipped'] += word == 'Skipped.'
            st['said'] = '%s %d left.' % (word, len(st['order']) - st['pos'])

    k = None
    while k is None and st['pos'] < len(st['order']):
        kid = st['order'][st['pos']]
        got = doc.load(endpoints.get_knowledge(kid), 'the knowledge item')
        if got is None:
            break
        if got['state'] == 'CANDIDATE':
            k = got
        else:
            advance(kid, '“%s” was already decided (%s); passed over.'
                    % (clean_title(str(got.get('title') or '')), got['state'].lower()))
    if st['said']:
        doc.para(st['said'])
    if st['pos'] >= len(st['order']):
        if not st['order']:
            return doc.empty('Nothing waits to be reviewed.')
        doc.h('None is left')
        if st['skipped']:
            doc.hint('1 was skipped; it comes back in the next review.' if st['skipped'] == 1
                     else '%d were skipped; they come back in the next review.' % st['skipped'])
        return
    kid = st['order'][st['pos']]
    left = len(st['order']) - st['pos']
    doc.hint('%d to review' % left)
    if k is not None:
        _review_item(app, doc, k)
        control = app.can('control')
        reread = [endpoints.get_knowledge(kid), endpoints.list_knowledge(),
                  endpoints.attention_items()]
        if control:
            for key, label, word, path in (
                    ('C', 'Confirm', 'Confirmed.', endpoints.confirm_knowledge),
                    ('R', 'Reject', 'Rejected.', endpoints.reject_knowledge)):
                doc.act(key, label, 'control', functools.partial(
                    lambda path, key, v: app.core.post(path(kid), {
                        'expected_version': int(k['version']), 'idempotency_key': key}), path),
                    reread=reread, done=lambda out, v, word=word: advance(kid, word),
                    sent='%s %d left.' % (word, left - 1), ident='%s:%s' % (label, kid))
        elif control is False:
            doc.hint('This client does not hold the “control” scope, so it can skip but not '
                     'decide.')
    doc.act('S', 'Skip', 'observe', lambda key, v: advance(kid, 'Skipped.'),
            sent='Skipped. %d left.' % (left - 1), ident='skip:' + kid)
    doc.hint('A confirmed item can be retracted on its page. A rejected item cannot be brought '
             'back. Skip leaves it for the next review.')


def _review_item(app, doc, k):
    doc.h(clean_title(str(k.get('title') or k['id'])))
    doc.para(str(k.get('text') or ''))
    pid, ref = k.get('project_id'), k.get('source_ref')
    doc.kv([('Type', T(app, str(k.get('type') or '').lower())),
            ('Project', ref_label(app, 'project', pid) if pid else app.st.paint('all projects')),
            ('Source', T(app, str(k.get('source_kind') or '—')) + ('  ' + ref_label(
                app, ref['kind'], ref['id']) if ref else '')),
            ('Observed', T(app, ago(app, k.get('observed_at'))))])
    doc.add('  ' + app.st.paint('Open its page', 'text'), target=open_('knowledge_item', k['id']))
    links = [(k['supersedes_id'], True)] if k.get('supersedes_id') else []
    for r in k.get('relations') or ():
        if (r.get('rel') == 'contradicts' and not r.get('valid_until')
                and r.get('src_kind') == r.get('dst_kind') == 'knowledge_item'):
            other = r['dst_id'] if r['src_id'] == k['id'] else r['src_id']
            if other not in [i for i, _ in links]:
                links.append((other, False))
    for other, replaces in links:
        o = app.read(endpoints.get_knowledge(other))['data']
        if not o or o.get('state') != 'CONFIRMED':   # only a confirmed item is in use
            continue
        doc.h('It would replace this confirmed item' if replaces
              else 'Marked as contradicting this confirmed item')
        doc.add('  ' + T(app, o.get('title')), target=open_('knowledge_item', other))
        doc.para(str(o.get('text') or ''))
        if replaces:
            doc.hint('Confirming ends this one. Retracting the new item later does not bring it '
                     'back.')


def world(app, doc):
    if app.route.get('review'):
        return review(app, doc)
    if app.route.get('trees'):
        return worktrees_page(app, doc, app.route['trees'])
    if app.route.get('related'):
        doc.title = 'Relationships'
        return relations(app, doc, 'project', app.route['related'])
    if app.route.get('project'):
        return project_page(app, doc, app.route['project'])
    tab = app.ui.get('world', 'projects')
    doc.add('  ' + '   '.join(app.st.paint('[%s]' % n if t == tab else n,
                                           'text' if t == tab else 'text-2', t == tab)
                              for t, n in (('projects', 'Projects'),
                                           ('knowledge', 'Knowledge')))
            + app.st.paint('   [Tab] switch', 'text-2'))
    if tab == 'knowledge':
        return knowledge_list(app, doc)
    doc.fresh(endpoints.list_projects())
    pl = doc.load(endpoints.list_projects(), 'the projects')
    if pl is not None:
        show = app.ui.get('show_hidden')
        hidden = sum(1 for x in pl['projects'] if x.get('hidden_at'))
        if not pl['projects']:
            doc.empty('No project yet. Create one: [N] New project.')
        elif hidden == len(pl['projects']) and not show:
            doc.empty('Every project is hidden.')
        for x in pl['projects']:
            if x.get('hidden_at') and not show:
                continue
            repos = x.get('repositories') or []
            doc.add('  ' + T(app, x['name'], 'text') + '  '
                    + app.st.paint('%d %s' % (len(repos), 'repository' if len(repos) == 1
                                              else 'repositories'), 'text-2') + '  '
                    + '  '.join(app.st.badge('architecture', r['architecture_state'])
                                for r in repos)
                    + (app.st.paint('  (hidden)', 'text-2') if x.get('hidden_at') else ''),
                    target=go(view='world', project=x['id']),
                    acts=[hide_act(app, x, x['id'])] if x.get('hidden_at') else [])
        if hidden:
            doc.add('  ' + app.st.paint('[h] %s hidden projects (%d)'
                                        % ('Leave out' if show else 'Show', hidden), 'text-2'))

    doc.act('N', 'New project', 'admin',
            lambda key, v: app.core.post(endpoints.create_project(), {'name': v['name'],
                                                         'root_paths': [os.path.expanduser(v['path'])],
                                                         'idempotency_key': key}),
            fields=[('name', 'Name', True),
                    ('path', 'Root path on the computer running Archeus', True)],
            reread=[endpoints.list_projects()], suggest={'path': functools.partial(folders, app)})


HIDE_SAYS = ('It leaves the lists and pickers only. Its missions, sessions, files and rules go '
             'on, and anything that needs you is still shown.')


def folders(app, text):
    return app.core.get(endpoints.folder_suggestions(text=text))[0]


WIDENS_SAYS = ('Archeus and its agents may work in that folder too: sessions can be started in '
               'it and its repositories are watched. Missions still run in the first folder.')


def hide_act(app, x, pid):
    hidden = bool(x.get('hidden_at'))
    return Act('H', 'Show again' if hidden else 'Hide project', 'control',
               lambda key, v: app.core.post(endpoints.hide_project(pid), {
                   'hidden': not hidden, 'idempotency_key': key}),
               reread=[endpoints.list_projects(), endpoints.get_project(pid)],
               confirm=None if hidden else HIDE_SAYS, ident='hide:%s:%s' % (hidden, pid))


REMOVE_FOLDER_SAYS = ('Archeus stops watching this folder and no longer lists or uses its '
                      'repositories. Nothing on disk is touched, and their history is kept. A '
                      'running session is not stopped.')

FIRST_FOLDER_SAYS = ('New missions will run in this folder, and its instructions are the ones '
                     'read. A running session is not stopped.')


def folder_acts(app, x, pid, root):
    def send(path):
        return lambda key, v: app.core.post(path, {
            'path': root, 'expected_version': x.get('version'), 'idempotency_key': key})
    reread = [endpoints.list_projects(), endpoints.get_project(pid),
              endpoints.get_project_claude_md(pid), endpoints.get_loaded_claude_md(pid)]
    return [Act('M', 'Make this the first folder', 'admin',
                send(endpoints.set_first_project_folder(pid)), reread=reread,
                confirm=FIRST_FOLDER_SAYS, ident='first-folder:%s:%s' % (pid, root)),
            Act('X', 'Remove folder', 'admin', send(endpoints.remove_project_folder(pid)),
                reread=reread, confirm=REMOVE_FOLDER_SAYS,
                ident='remove-folder:%s:%s' % (pid, root))]


def from_project(prefs):
    """Which of a mission's preferences came from its project, in words."""
    by = {}
    for d in prefs.get('from_project') or ():
        by.setdefault(d['key'], []).append(str(d['id']))
    return ' (from the project: %s)' % ', '.join(
        '%s %s' % (k.replace('_', ' '), ' '.join(v)) for k, v in by.items()) if by else ''


def _session_name(s):
    return s.get('title') or '%s session' % s.get('harness_id')


def _startable(app, m):
    """The sessions this mission may start from: its own workspace and project, and
    not an agent's run."""
    got = _rows(app.read(endpoints.list_sessions())['data'], 'sessions') or []
    return [s for s in got if s.get('mode') != 'headless'
            and (s.get('workspace_id'), s.get('project_id'))
            == (m.get('workspace_id'), m.get('project_id'))]


def _labels(app):
    return {a['id']: str(a.get('label'))
            for a in _rows(app.read(endpoints.list_accounts())['data'], 'accounts') or []}


def project_defaults(app, doc, x, pid):
    """What the project's new missions and sessions start with (ADR-0041 §4)."""
    labels = _labels(app)
    prefs, sd = x.get('resource_preferences') or {}, x.get('session_defaults') or {}
    modes = tool_modes(app).get(sd.get('harness_id')) or [] if sd.get('permission_mode') else []
    words = []
    for key, word in (('preferred_harnesses', 'prefers'), ('forbidden_harnesses', 'never'),
                      ('preferred_accounts', 'prefers account'),
                      ('forbidden_accounts', 'never account')):
        words += ['%s %s' % (word, labels.get(i, i)) for i in prefs.get(key) or ()]
    if prefs.get('max_cost_band'):
        words.append('cost ceiling %s' % prefs['max_cost_band'])
    if prefs.get('session_policy') == 'new':
        words.append('always a new session')
    doc.h('Defaults')
    doc.hint('New missions and sessions of this project start with these. Changes here do not '
             'change missions that already exist.')
    doc.kv([('Missions', T(app, ' · '.join(words) or 'nothing set')),
            ('Sessions', T(app, ' · '.join(
                '%s %s' % (name, mode_name(modes, sd[k]) if k == 'permission_mode'
                           else labels.get(sd[k], sd[k]))
                for k, name in zip(SESSION_KEYS, SESSION_NAMES)
                if sd.get(k)) or 'nothing set'))])
    for why in (x.get('defaults_notes') or []) + (x.get('session_notes') or []):
        doc.add('  ' + T(app, why, 'state.attention'))

    lists = ('preferred_harnesses', 'forbidden_harnesses', 'preferred_accounts',
             'forbidden_accounts')

    def save(key, v):
        # a prompt cannot be prefilled: an empty answer keeps what is set, `-` takes it out
        typed = {k: (t or '').strip() for k, t in v.items()}
        rp = {k: [i.strip() for i in typed.get(k, '').split(',') if i.strip() not in ('', '-')]
              if typed.get(k) else list(prefs.get(k) or ()) for k in lists}
        band = typed.get('max_cost_band') or prefs.get('max_cost_band')
        rp['max_cost_band'] = None if band == '-' else band
        policy = typed.get('session_policy') or prefs.get('session_policy')
        rp['session_policy'] = None if policy == '-' else policy
        named = {label: i for i, label in labels.items()}
        usable = x.get('session_defaults_now') or {}
        tool = typed.get('tool') or usable.get('harness_id')
        if tool != usable.get('harness_id'):
            usable = {}                     # another tool keeps none of the old one's choices
        session = {}
        for k, n in zip(SESSION_KEYS, SESSION_NAMES):
            value = typed.get(n) or usable.get(k)
            if value and value != '-':
                if k == 'permission_mode':
                    value = mode_id(tool_modes(app).get(tool) or [], value)
                session[k] = named.get(value, value) if k == 'account_id' else value
        if 'harness_id' not in session:
            session = {}
        return app.core.post(endpoints.set_project_defaults(pid), {
            'idempotency_key': key, 'expected_version': x.get('version'),
            'resource_preferences': rp, 'session_defaults': session})

    fields = [(k, '%s (comma-separated ids; empty: as now; -: none)'
               % k.replace('_', ' ').capitalize(), False) for k in lists]
    fields += [('max_cost_band', 'Cost ceiling: low or medium (empty: as now; -: none)', False),
               ('session_policy', 'Session for a correction: new (empty: as now; -: Archeus decides)',
                False),
               ('tool', 'New session tool (empty: as now; -: none)', False),
               ('account', 'New session account (empty: as now; -: the tool’s own)', False),
               ('model', 'New session model (empty: as now; -: the tool’s default)', False),
               ('effort', 'New session effort (empty: as now; -: the tool’s default)', False),
               ('mode', 'New session permission mode (empty: as now; -: the account’s own)',
                False)]
    reread = [endpoints.get_project(pid)]
    doc.act('D', 'Set defaults', 'admin', save, fields=fields, reread=reread,
            ident='defaults:' + pid)
    if prefs or sd:
        doc.act('C', 'Clear defaults', 'admin',
                lambda key, v: app.core.post(endpoints.set_project_defaults(pid), {
                    'idempotency_key': key, 'expected_version': x.get('version'),
                    'resource_preferences': {}, 'session_defaults': {}}),
                confirm='Clear this project’s defaults. Missions that exist keep theirs.',
                reread=reread, ident='cleardefaults:' + pid)


def project_privacy(app, doc, x, pid):
    """The private switch (fyq1837)."""
    on = bool(x.get('private'))
    doc.h('Privacy')
    doc.add('  Private project: %s.' % ('on' if on else 'off'))
    doc.hint('Archeus gives nothing from this project to work or chat about another one, and '
             'nothing another project taught reaches this one. What you typed for all projects '
             'still arrives.' if on else
             'A chat about another project, or about none, may use what Archeus records here.')
    doc.hint('A chat is about a private project in its mission threads, or when your message '
             'names it and no other. What was shared before stays shared. Your own screens and '
             'search still show everything, and what a coding tool loads by itself is not covered.')
    fields, cannot = [], None
    if on:                              # it lets things out: a paired client's PIN (Q518)
        sync = app.read(endpoints.sync())['data'] or {}
        capability = ((sync.get('client') or {}).get('capabilities') or {}).get('step_up')
        if capability == 'pin':
            fields = [('step_up', 'This client’s PIN (step-up)', True)]
        elif capability != 'local':
            cannot = 'This client has no PIN: it cannot satisfy a step-up.'

    def flip(key, v):
        body = {'idempotency_key': key, 'expected_version': x.get('version'), 'private': not on}
        if v.get('step_up'):
            body['step_up'] = v['step_up']
        return app.core.post(endpoints.set_project_defaults(pid), body)

    doc.act('P', 'Turn private off' if on else 'Make private', 'admin', flip, fields=fields,
            disabled=cannot, reread=[endpoints.get_project(pid)], ident='private:' + pid,
            confirm='Turn private off. What is recorded here may then be used outside this '
                    'project.' if on else None)


TREE_STATE = {'bare': 'Bare: it has no files of its own.', 'gone': 'The folder is gone.',
              'network': 'On a network path, so it is not looked into.',
              'link': 'Behind a junction or link, so it is not looked into.',
              'unreadable': 'Git could not read it.',
              'windows_only': 'Archeus reads worktrees on Windows only for now.',
              'too_large': 'Too large to read: more than Archeus looks through.',
              'alternates': 'This repository borrows objects from another one (alternates), so '
                            'it is not looked into.',
              'timed_out': 'Not read: the time limit was reached.',
              'unborn': 'It has no commit yet, so there is no branch to compare.',
              'main': 'This is the main worktree: there is nothing to compare its branch with.'}
COMPARISONS = (('working', 'Working tree, not staged'), ('staged', 'Staged'),
               ('branch', 'Branch against the main one'))


def worktrees_page(app, doc, rid):
    """A repository's git worktrees and one's changes, read only (inventory row 47)."""
    doc.title = 'Worktrees'
    listing = endpoints.repository_worktrees(rid)
    chosen, of = app.route.get('tree'), app.route.get('of') or 'working'
    # nothing watches the folders: the list is read again on coming here, a comparison on
    # choosing it (each is several git runs, so not on every paint or choice)
    if app.ui.get('trees_listed') != rid:
        app.ui['trees_listed'] = rid
        app.invalidate(lambda p: p == listing)
    d = doc.load(listing, 'the worktrees')
    if d is None:
        return
    if d['status'] != 'ok':
        doc.empty({'missing': 'The repository folder is gone.',
                   'network': 'This repository is on a network path, or one of its stores is, '
                              'so it is not looked into.',
                   'link': TREE_STATE['link'].replace('Behind', 'This repository is behind'),
                   'alternates': TREE_STATE['alternates'],
                   'too_large': TREE_STATE['too_large']}.get(d['status'],
                                        'Git\u2019s records of this repository could not be read.'))
        return
    doc.hint('Nothing is removed here. Secrets and home folders are masked. Enter shows what '
             'changed, and merges a worktree when this device holds the \u201cadmin\u201d scope.')
    doc.hint('New files not added yet are not counted here; a worktree\u2019s working tree '
             'comparison names them.')
    if len(d['trees']) < 2:
        doc.empty('This repository has no other worktree.')
    names = {t['id']: t['name'] for t in d['trees']}
    for t in d['trees']:
        words = ['main worktree'] if t['main'] else []
        if t['unborn']:
            words.append('no commit yet')
        elif t['detached'] or t['branch']:
            words.append('detached at ' + t['head'] if t['detached'] else 'branch ' + t['branch'])
        if t['changed'] is not None:
            words.append('%d%s %s changed' % (t['changed'], ' or more' if t['changed_cut'] else '',
                                              'file' if t['changed'] == 1 and not t['changed_cut']
                                              else 'files'))
        if t['ahead'] is not None:
            words.append('%d ahead, %d behind %s' % (t['ahead'], t['behind'], 'the main one'
                                                     if t['against'] == 'main' else 'its upstream'))
        if t['locked']:
            words.append('locked')
        doc.add('  ' + T(app, t['name'], bold=t['id'] == chosen),
                target=go(**dict(app.route, tree=t['id'], of=None)))
        doc.hint(' \u00b7 '.join(words), indent=4)
        doc.hint(t['path'], indent=4)
        if t['state'] in TREE_STATE:
            doc.hint(TREE_STATE[t['state']], indent=4)
        if t.get('behind_links'):
            doc.hint('Behind a link, not looked at: ' + ', '.join(t['behind_links']), indent=4)
        for e in t['executions']:
            doc.add('    Archeus works here  ' + app.st.badge('execution', e['state']),
                    target=open_('execution', e['id']))
        for s in t['sessions']:
            doc.add('    Open session here  ' + T(app, s['title'] or s['id']),
                    target=open_('session', s['id']))
        for o in d['overlaps']:
            if t['id'] in (o['a'], o['b']):
                more = o['count'] - len(o['files'])
                doc.hint('Changed the same %s as %s: %s%s'
                         % ('file' if o['count'] == 1 else '%d files' % o['count'],
                            names.get(o['b'] if o['a'] == t['id'] else o['a'], ''),
                            ', '.join(o['files']), ' and %d more' % more if more else ''),
                         indent=4)
    if d['trees_cut']:
        doc.hint('Only the %d most recently used worktrees are listed.' % d['bounds']['trees'])
    if d['time_cut']:
        doc.hint('Reading stopped at %d seconds, so some worktrees are not read.'
                 % d['bounds']['seconds'])
    if d['overlaps_unknown']:
        doc.hint('Git could not say what %d of them changed, so shared files may be missing.'
                 % len(d['overlaps_unknown']))
    if chosen not in names:
        return
    doc.h(clean_title(names[chosen]))
    if chosen != d['trees'][0]['id'] and app.can('admin') is not False:
        merge_block(app, doc, rid, chosen)
    for key, label in COMPARISONS:
        doc.add('    ' + app.st.paint('[%s]' % label if key == of else label,
                                      'text' if key == of else 'text-2', key == of),
                target=go(**dict(app.route, of=key)))
    path = endpoints.repository_worktree_diff(rid, tree=chosen, of=of)
    if app.ui.get('trees_compared') != path:
        app.ui['trees_compared'] = path
        app.invalidate(lambda p: p == path)
    x = doc.load(path, 'the changes')
    if x is None:
        return
    if x['status'] != 'ok':
        doc.empty(TREE_STATE.get(x['status'], 'The changes could not be read.'))
        review_block(app, doc, x.get('review'))
        return
    if not x['lines']:
        doc.empty('Nothing changed in this comparison.')
    diff_lines(app, doc, x['lines'])
    if x['cut']:
        doc.hint('The changes are too long to read whole; the last files are left out.')
    if x['files_omitted']:
        doc.hint('%d files are not shown.' % x['files_omitted'])
    if x['cut_lines']:
        doc.hint('%d long lines were cut.' % x['cut_lines'])
    if x['omitted']:
        doc.hint('%d more lines of this diff are not shown.' % x['omitted'])
    if x['lines']:
        asked = x.get('review') or {}
        doc.hint('A review is one model call of Archeus\u2019s own, without tools, on this masked '
                 'text. The project\u2019s CLAUDE.md goes with it when this device holds the '
                 '\u201cadmin\u201d scope.')
        doc.act('V', 'Review these changes', 'control',
                lambda key, v: app.core.post(endpoints.review_worktree(rid), {
                    'tree': chosen, 'of': of, 'idempotency_key': key}),
                reread=(path,), ident='review:%s:%s' % (chosen, of),
                disabled=asked['says'] if asked.get('state') == 'pending' else None)
    review_block(app, doc, x.get('review'))


#: a merge is several git runs and the merge itself: longer than a read
MERGE_SECONDS = 200


def merge_block(app, doc, rid, tree):
    """Bringing the chosen worktree's commits into the main one (inventory row 47)."""
    said = app.ui.get('merged')
    if said and said[0] == tree:
        doc.hint(said[1])
    path = endpoints.repository_worktree_merge(rid, tree=tree)
    if app.ui.get('merge_read') != path:
        app.ui['merge_read'] = path
        app.invalidate(lambda p: p == path)
    x = doc.load(path, 'whether it can be merged')
    if x is None:
        return
    if x['why']:
        doc.hint(x['why'])
    if x['status'] != 'ok':
        return
    doc.act('M', 'Merge into %s' % x['into'], 'admin',
            lambda key, v: app.core.post(endpoints.merge_worktree(rid), {
                'tree': tree, 'head': x['head'], 'into': x['into'], 'into_head': x['into_head'],
                'idempotency_key': key}, timeout=MERGE_SECONDS),
            confirm=x['confirm'], ident='merge:%s:%s:%s' % (tree, x['head'], x['into_head']),
            done=lambda out, v: app.ui.__setitem__('merged', (tree, out['says'])),
            reread=(endpoints.repository_worktrees(rid),))


def review_block(app, doc, asked):
    """What a model said about the comparison above; text only, nothing here acts on it."""
    if not asked:
        return
    from .view import clean_lines, wrap_exact

    def say(text, role=None, indent=2):
        for line in clean_lines(text):
            for part in wrap_exact(line, doc.width - indent - 2):
                doc.add(' ' * indent + T(app, part, role))
    if asked['says']:
        say(asked['says'], 'text-2')
    w = asked['withheld']
    if w:
        say('%s Made %s.' % (w['says'], ago(app, w['at'])), 'text-2')
    r = asked['review']
    if not r:
        return
    if w:
        doc.hint('The newest review made without the rules:')
    elif asked['state'] != 'ok':
        doc.hint('The review before that:')
    say(r['summary'])
    for f in r['findings']:
        where = f['file'] if f['line'] is None else '%s:%d' % (f['file'], f['line'])
        say('%s \u00b7 %s \u00b7 confidence %d \u00b7 %s'
            % (f['severity'], f['category'], f['confidence'], where), 'text-2', 4)
        say(f['summary'], None, 6)
        say(f['detail'], 'text-2', 6)
    for note in r['notes']:
        say(note, 'text-2')


def diff_lines(app, doc, lines):
    from .view import clean_lines, wrap_exact
    for line in lines:
        sign, role = {'add': ('+', 'state.done'), 'del': ('-', 'state.blocked'),
                      'context': (' ', None), 'hunk': ('', 'text-2'),
                      'note': ('', 'text-2')}[line['kind']]
        for part in wrap_exact(sign + ''.join(clean_lines(line['text'])), doc.width - 4):
            doc.add('  ' + app.st.paint(part, role))


def project_page(app, doc, pid):
    x = doc.load(endpoints.get_project(pid), 'the project')
    if x is None:
        return
    doc.title = clean_title(x['name'])
    doc.fresh(endpoints.get_project(pid))
    doc.add('  ' + app.st.paint('Its missions in Work', 'text'), target=go(view='work',
                                                                             project=pid))
    if len(x['root_paths']) < 2:
        doc.hint('roots ' + ', '.join(x['root_paths']))
    else:
        doc.hint('Folders: new missions run in the first folder, and its instructions are the '
                 'ones read. To remove it, make another folder the first one.')
        for i, root in enumerate(x['root_paths']):
            doc.add('  ' + T(app, root, 'text') + ('' if i else T(app, '  (first)', 'text-2')),
                    acts=folder_acts(app, x, pid, root) if i else [])
    if x.get('hidden_at'):
        doc.hint('Hidden: it is left out of the lists and pickers. Nothing else changed.')
    doc.act(**hide_act(app, x, pid))
    doc.act('F', 'Add a folder', 'admin',
            lambda key, v: app.core.post(endpoints.add_project_folder(pid), {
                'path': os.path.expanduser(v['path']), 'expected_version': x.get('version'),
                'idempotency_key': key}),
            fields=[('path', 'Folder on the computer running Archeus', True)],
            confirm=WIDENS_SAYS, reread=[endpoints.list_projects(), endpoints.get_project(pid)],
            suggest={'path': functools.partial(folders, app)}, ident='folder:' + pid)
    new_session(app, doc, x)
    project_privacy(app, doc, x, pid)
    project_defaults(app, doc, x, pid)
    known(app, doc, pid)
    for r in x.get('repositories') or []:
        doc.h(r['kind'] + ' · ' + r['path'])
        doc.add('  ' + app.st.badge('architecture', r['architecture_state'])
                + ('  ' + T(app, 'at ' + str(r['last_revision'])[:10], 'text-2')
                   if r.get('last_revision') else ''))
        findings = r.get('findings') or []
        if not findings:
            doc.empty('No declared constraint has been checked here.')
        for f in findings:
            doc.add('  ' + T(app, f['constraint'], 'text') + '  ' + T(app, f['status'], 'text-2')
                    + '  ' + T(app, f.get('reason') or '—'))
            for v in f['violations'][:10]:
                doc.add('      ' + T(app, ' → '.join(v), 'text-2'))
        ins = app.read(endpoints.list_inspections(r['id'], limit=5))['data']
        if ins:
            doc.add('  ' + app.st.paint('Recent inspections', 'text-2'))
            for i in ins['inspections']:
                doc.add('    ' + app.st.badge('repository_inspection', i['state']) + '  '
                        + T(app, str(i.get('revision') or '')[:10])
                        + (' — ' + T(app, i['failure']) if i.get('failure') else ''))
        doc.add('  ' + app.st.paint('Worktrees', 'text'),
                target=go(view='world', project=pid, trees=r['id']))
    if app.can('admin') is False:
        doc.h('CLAUDE.md')
        doc.hint('This client does not hold the \u201cadmin\u201d scope, so it cannot read or '
                 'change a CLAUDE.md.')
    else:
        claude_md_loaded(app, doc, pid)
        claude_md_file(app, doc, 'CLAUDE.md', endpoints.get_project_claude_md(pid),
                       functools.partial(endpoints.get_project_claude_md, pid),
                       endpoints.restore_project_claude_md(pid),
                       'This project has no CLAUDE.md yet.',
                       also=[endpoints.get_loaded_claude_md(pid)],
                       note='Of the first root. Edit it in the app. It belongs to your repository: '
                            'a restore is an uncommitted change of yours, and Archeus commits '
                            'nothing.')
    doc.act('K', 'Declare constraint', 'control',
            lambda key, v: app.core.post(endpoints.declare_constraint(pid),
                                         {'statement': v['statement'], 'idempotency_key': key}),
            fields=[('statement', 'The rule, in words (a checkable rule needs a kind and '
                                  'spec; the CLI takes those)', True)],
            reread=[endpoints.get_project(pid)], ident='constraint:' + pid)


def clean_title(s):
    from .view import clean
    return clean(s)


def known(app, doc, pid):
    """What Archeus believes about one project and what waits for the person
    (World.tsx Known)."""
    path = endpoints.list_knowledge(project=pid)
    doc.h('What Archeus knows' + fresh(app, path))
    got = doc.load(path, 'the knowledge')
    if got is None:
        return
    items = got['knowledge']
    if not items:
        doc.empty('Nothing known yet.')
    else:
        def number(x, lead='  '):
            n, words, state, type_ = x
            doc.add(lead + app.st.paint(words, 'text' if n else 'text-2'), target=go(
                view='world', knowledge={'project': pid, 'state': state, 'type': type_})
                if n else None)

        totals, types = P.known_numbers(items, app.now_ms())
        for x in totals:
            number(x)
        for t, nums in types:
            for x in nums:
                number(x, '    ' + app.st.paint(t.lower() + ': ', 'text-2'))
        if any(k['state'] == 'CANDIDATE' for k in items):
            doc.add('  ' + app.st.paint('Review what waits', 'text'),
                    target=go(view='world', review=True, project=pid))
    doc.hint('Rules that hold everywhere are not counted here.')
    # the terminal draws no graph: the same edges, as the Relations tab lists them
    doc.add('  ' + app.st.paint('Show its relationships', 'text'),
            target=go(view='world', related=pid))


def knowledge_list(app, doc):
    state, type_ = app.ui.get('knowledge_state', ''), app.ui.get('knowledge_type', '')
    pid = app.ui.get('knowledge_project', '')
    one = pid if pid not in ('', P.NO_PROJECT) else None
    path = endpoints.list_knowledge(state='CONFIRMED' if state == 'PAST' else state or None,
                                    **{k: v for k, v in (('project', one), ('type', type_)) if v})
    said = P.PAST_WORDS if state == 'PAST' else state.lower() or 'all'
    doc.add('  ' + app.st.paint('State: %s   [F] next filter' % said, 'text-2') + fresh(app, path))
    if one:
        app.read(endpoints.list_projects())
    doc.add('  ' + app.st.paint('Project: ', 'text-2')
            + (ref_label(app, 'project', one) if one else app.st.paint(
                P.NO_PROJECT_WORDS if pid else 'All projects', 'text-2'))
            + app.st.paint('   [p] next project', 'text-2'))
    doc.add('  ' + app.st.paint('Type: %s   [t] next type' % (type_.lower() or 'all'), 'text-2'))
    kl = doc.load(path, 'the knowledge')
    if kl is None:
        return
    items = P.filter_items(kl['knowledge'], pid, state, type_, app.now_ms())
    # counted from the list already read; a narrower list says nothing of the rest
    whole = state in ('', 'CANDIDATE') and not type_ and pid != P.NO_PROJECT
    waiting = sum(k['state'] == 'CANDIDATE' for k in items) if whole else 0
    if waiting or not whole:
        doc.add('  ' + app.st.paint('To review' + (' · %d' % waiting if waiting else ''), 'text'),
                target=go(view='world', review=True, **({'project': one} if one else {})))
    if not items:
        doc.empty('Nothing matches these filters.' if state or type_ or pid
                  else 'Nothing known yet.')
    for k in items:
        inactive = k['state'] in ('SUPERSEDED', 'RETRACTED', 'EXPIRED')
        doc.add('  ' + app.st.badge('knowledge_item', k['state']) + '  '
                + T(app, k['title'], 'text-2' if inactive else 'text') + '  '
                + T(app, k['type'].lower(), 'text-2') + '  '
                + T(app, k.get('source_kind') or '', 'text-2'),
                target=open_('knowledge_item', k['id']))


# ── Attention ────────────────────────────────────────────────────────────────

def attention(app, doc):
    doc.fresh(endpoints.attention_items())
    attention_items(app, doc)
    a = app.read(endpoints.attention_items())['data']
    with guarded(app, doc, 'the review link'):
        if a and any(i['kind'] == 'knowledge' for i in a['items']):
            doc.add('  ' + app.st.paint('Review what Archeus learned, one by one', 'text'),
                    target=go(view='world', review=True))


def attention_items(app, doc, limit=None):
    a = doc.load(endpoints.attention_items(), 'Attention')
    if a is None:
        return
    items = a['items'][:limit] if limit else a['items']
    if not a['items']:
        doc.empty('Nothing waits on you.')
    for i in items:
        with guarded(app, doc, 'one item that waits on you'):
            entry(app, doc, i)
    if limit and len(a['items']) > limit:
        doc.add('  ' + app.st.paint('All %d items that wait on you' % len(a['items']), 'text'),
                target=go(view='attention'))


def entry(app, doc, item):
    doc.item_rows[item['ref']['id']] = len(doc.lines)
    title = (ATTENTION_REASON.get('%s.%s' % (item['kind'], item.get('reason_code')))
             or ATTENTION_KIND.get(item['kind'], item['kind']))
    head = ('  ' + app.st.badge(ATTENTION_MACHINE.get(item['kind'], item['kind']), item['state'])
            + '  ' + T(app, title, 'text', bold=True) + '  '
            + app.st.paint(ago(app, item.get('since')), 'text-2'))
    if item['kind'] == 'approval':
        return approval_card(app, doc, item['ref']['id'], head)
    if item['kind'] == 'verification':
        return verification_decision(app, doc, item, head)
    if item['kind'] == 'knowledge':
        return knowledge_proposal(app, doc, item, head)
    link = {'mission': open_('mission', item['ref']['id']),
            'drift': go(view='world', project=item.get('project_id')) if item.get('project_id')
            else go(view='world'),
            'automation': go(view='control', section='automations'),
            'account': go(view='control', section='resources')}.get(item['kind'])
    doc.add(head, target=link)
    if item.get('reason'):
        doc.add('    ' + T(app, item['reason']))
    if item.get('until'):
        doc.add('    ' + T(app, P.reset_text(item['until'], app.now_ms()), 'text-2'))


def exactly(doc, w):
    """What else the approval is bound to, wrapped: a command is never cut (Attention.tsx Exactly)."""
    for k, name in (('command', 'Command'), ('branch', 'Branch'), ('environment', 'Environment'),
                    ('diff_hash', 'Diff hash')):
        if w.get(k):
            doc.para('%s: %s' % (name, w[k]), indent=6)


def approval_card(app, doc, aid, head=None):
    """The canonical action as Core rendered it, why it asks, what each answer
    does and when it expires (Attention.tsx ApprovalCard)."""
    a = doc.load(endpoints.get_approval(aid), 'the approval')
    sync = app.read(endpoints.sync())['data'] or {}
    if a is None:
        if head:
            doc.add(head)
        return
    p = a.get('presented') or {}
    step_up = bool(a.get('step_up'))
    capability = ((sync.get('client') or {}).get('capabilities') or {}).get('step_up')
    needs_pin = step_up and capability == 'pin'
    cannot = ('This client has no PIN: it cannot satisfy a step-up.'
              if step_up and capability not in ('local', 'pin') else None)
    closed = 'This approval is %s.' % a['state'].lower() if a['state'] != 'PENDING' else None
    why = 'Not decidable now: %s.' % (a.get('eligible_why') or 'no reason given')
    not_eligible = closed or (None if a.get('eligible') else why)
    # refusing has its own gate: an expired approval cannot be approved but can still be rejected (fyq557)
    not_refusable = closed or (None if a.get('refuse_eligible', a.get('eligible')) else why)
    reread = [endpoints.list_approvals(), endpoints.attention_items(), endpoints.list_missions()]
    path = endpoints.decide_approval(aid)
    pin = [('step_up', 'This client’s PIN (step-up)', True)] if needs_pin else []

    def decide(decision):
        return lambda key, v: app.core.post(path, S.decide_body(
            echoed, decision, key, {k: v[k] for k in ('step_up', 'note') if v.get(k)}))
    # read while the card is built: a decision must not fail on a field once confirmed
    echoed = {k: a[k] for k in ('action_hash', 'version')}
    cons = p.get('consequences') or {}
    # a decision is final: it is confirmed in prose, in Core's own words when it
    # gave them (p17-design-gate §8, T03)
    acts = [Act('A', 'Approve plan' if a['kind'] == 'plan' else 'Approve', 'approve',
                decide('approve'), reread=reread, disabled=not_eligible or cannot, fields=pin,
                confirm='Approve: ' + clean_title(cons.get('approve')
                                                  or 'the action runs as shown.'),
                ident='approve:' + aid),
            Act('R', 'Reject', 'approve', decide('reject'), reread=reread,
                disabled=not_refusable, ident='reject:' + aid,
                confirm='Reject: ' + clean_title(cons.get('reject')
                                                 or 'the action does not run.'))]
    if a['kind'] == 'plan' and a['state'] == 'PENDING' and app.can('approve'):
        acts.append(Act('C', 'Request changes', 'approve', decide('request_changes'),
                        reread=reread, disabled=None if a.get('refuse_eligible', a.get('eligible'))
                        else 'Not decidable now.',
                        fields=[('note', 'What should change? (the planner reads this)', True)],
                        ident='changes:' + aid))
    doc.add(head or ('  ' + app.st.badge('approval', a['state']) + '  '
                     + app.st.paint('Approval', 'text', bold=True)), acts=acts)
    against = p.get('against') or {}
    ask = []
    if p.get('scope'):
        ask.append(app.st.paint('Approve ', 'text', bold=True) + T(app, p['scope'], bold=True))
    if against.get('mission'):
        ask.append(app.st.paint('for ') + T(app, against['mission']['title']))
    if against.get('plan'):
        ask.append(T(app, 'plan v%s' % against['plan']['version']))
    if ask:
        doc.add('    ' + ' · '.join(ask))
    for w in p.get('what') or []:
        target = w.get('target') or ', '.join(w.get('paths') or []) or '—'
        doc.add('    ' + T(app, w['task'] + (' · ' + w['title'] if w.get('title') else ''))
                + '  ' + T(app, w['class'], 'text-2') + '  ' + T(app, target) + '  '
                + T(app, w['decision'] + (' — ' + w['why'] if w.get('why') else ''), 'text-2'))
        exactly(doc, w)
    doc.kv([('Why it asks', T(app, p.get('why') or '—')),
            ('If you approve', T(app, cons.get('approve') or '—')),
            ('If you reject', T(app, cons.get('reject') or '—')),
            ('Expires', T(app, '%s (%s)' % (a['expires_at'], ago(app, a['expires_at'])))),
            ('Covers', T(app, p.get('reusable') or '—')),
            ('Action hash', T(app, a['action_hash']))], indent=4)
    plan = against.get('plan') or {}
    if plan.get('summary'):
        doc.add('    ' + T(app, 'Plan summary, %s: ' % (plan.get('summary_by')
                                                      or 'model-written'), 'text-2')
                + T(app, plan['summary']))
    if a.get('decided_by'):
        me = (sync.get('client') or {}).get('principal_id')
        doc.hint('Decided %s%s' % (ago(app, str(a.get('decided_at'))),
                                   ' on this client' if a['decided_by'] == me
                                   else ' on another client'), indent=4)


def verification_decision(app, doc, item, head):
    human = item['state'] == 'AWAITING_HUMAN'
    vid = item['ref']['id']
    reread = [endpoints.attention_items(), endpoints.get_verification(vid), endpoints.list_missions()]
    path = endpoints.decide_verification(vid)
    note = [('note', 'Note (optional)', False)]
    acts = []
    # Core gives a waiting request a reason only when the task changed what decides its checks
    why = item.get('reason') if human else None
    vpath = endpoints.get_verification(vid)
    unread = ('Not decidable now: what it asks was not read.'
              if why and app.read(vpath)['data'] is None else None)
    if human:
        acts = [Act('A', 'Mark passed', 'approve',
                    lambda key, v: app.core.post(path, {'decision': 'accept',
                                                        'note': v.get('note', ''),
                                                        'idempotency_key': key}),
                    fields=note, reread=reread, ident='accept:' + vid, disabled=unread,
                    confirm='Mark this verification passed? It cannot be undone.'),
                Act('R', 'Mark failed', 'approve',
                    lambda key, v: app.core.post(path, {'decision': 'reject',
                                                        'note': v.get('note', ''),
                                                        'idempotency_key': key}),
                    fields=note, reread=reread, ident='rejectv:' + vid, disabled=unread,
                    confirm='Mark this verification failed? It cannot be undone.')]
    doc.add(head, target=open_('verification', vid), acts=acts)
    if why:
        doc.para(why, indent=4)
        v = doc.load(vpath, 'the verification') or {}
        also = [c['text'] for c in v.get('criteria') or () if c.get('index') is not None]
        if also:
            doc.hint('It also asks you to judge:', indent=4)
            for text in also:
                doc.para(text, indent=6)
    else:
        doc.add('    ' + (app.st.paint('Nothing deterministic could check this: it waits for you '
                                       'to accept or reject the result.') if human else
                          app.st.paint('The verifier broke (') + T(app, item.get('reason')
                                                                   or 'no reason')
                          + app.st.paint(') — this is not a failure of the work.')))
    if item.get('mission_id'):
        doc.add('    ' + app.st.paint('Mission evidence', 'text'),
                target=open_('mission', item['mission_id'], 'evidence'))


def knowledge_proposal(app, doc, item, head):
    kid = item['ref']['id']
    reread = [endpoints.attention_items(), endpoints.list_knowledge()]
    acts = [Act('C', 'Confirm', 'control',
                lambda key, v: app.core.post(endpoints.confirm_knowledge(kid),
                                             {'idempotency_key': key}),
                reread=reread, ident='confirm:' + kid),
            Act('D', 'Dismiss', 'control',
                lambda key, v: app.core.post(endpoints.reject_knowledge(kid),
                                             {'idempotency_key': key}),
                reread=reread, ident='dismiss:' + kid,
                confirm='Dismiss this proposal: Archeus will not remember it.')]
    doc.add(head, target=open_('knowledge_item', kid), acts=acts)
    doc.add('    ' + app.st.paint('Remember: ') + T(app, item.get('reason'), bold=True) + ' '
            + T(app, '(%s)' % (item.get('reason_code') or '').lower(), 'text-2'))


# ── Control ──────────────────────────────────────────────────────────────────

def control(app, doc):
    cur = app.route.get('section') or 'autonomy'
    doc.add('  ' + '  '.join(app.st.paint('[%s]' % s['label'] if s['id'] == cur else s['label'],
                                          'text' if s['id'] == cur else 'text-2',
                                          s['id'] == cur) for s in CONTROL_SECTIONS)
            + app.st.paint('   [Tab] next section', 'text-2'))
    {'autonomy': autonomy, 'automations': automations, 'resources': resources_section,
     'sessions': sessions, 'devices': devices, 'instructions': instructions,
     'usage': usage, 'logs': logs,
     'appearance': appearance, 'help': help_section,
     'about': about}[cur](app, doc)


def help_section(app, doc):
    doc.h('Places')
    for line in app.place_lines(doc.width - 2):
        doc.add(app.st.paint(line))
    doc.h('In Control')
    for s in CONTROL_SECTIONS:
        doc.hint('%s  %s' % (s['label'], s['blurb']))
    doc.h('Keys')
    for line in app.key_lines(doc.width - 2):
        doc.add(app.st.paint(line))
    doc.hint('An upper-case letter runs the command shown beside it. On an object, its '
             'letters open its tabs: ? lists them there.')
    doc.hint('Command line: archeus --help lists the commands.')


def instructions(app, doc):
    """The SPA's CLAUDE.md page (fyq1768), read and restore: a terminal line editor
    would not keep a multi-line file, so editing is done in the app."""
    doc.h('Global CLAUDE.md')
    doc.hint('Claude Code reads this file in every session of its account. Edit it in the '
             'app; an earlier version can be put back here.')
    al = doc.load(endpoints.list_accounts(), 'the accounts')
    if al is None:
        return
    claude = [x for x in al['accounts'] if x.get('harness_id') == 'claude_code']
    if not claude:
        doc.empty('No Claude Code account is registered.')
    for a in claude:
        aid = a['id']
        claude_md_file(app, doc, str(a.get('label')), endpoints.get_claude_md(aid),
                       functools.partial(endpoints.get_claude_md, aid),
                       endpoints.restore_claude_md(aid), 'This account has no CLAUDE.md yet.')


UNREAD = {'link': 'a link or junction: not followed',
          'too_large': 'larger than 256 KiB: not read',
          'network': 'on a network or device path: not looked at',
          'no_permission': 'no permission to read it', 'not_a_file': 'not an ordinary file',
          'unreadable': 'cannot be read', 'time': 'not looked at: the time limit ran out'}
KIND = {'account': 'Account file', 'parent': 'Parent folder', 'project': 'Project',
        'local': 'Local', 'agents': 'AGENTS.md'}
#: whether Claude Code reads an AGENTS.md (the server decides)
AGENTS_READ = {
    True: 'Claude Code reads it: there is no CLAUDE.md or CLAUDE.local.md here or above.',
    False: 'Claude Code does not read it unless a CLAUDE.md imports it: there is a CLAUDE.md '
           'or CLAUDE.local.md here or above.',
    None: 'Not known whether Claude Code reads it: a CLAUDE.md place was not looked at.'}


def claude_md_loaded(app, doc, pid):
    """Which CLAUDE.md and AGENTS.md files a session in the project loads (fyq1796), never
    their text."""
    path = endpoints.get_loaded_claude_md(pid)
    doc.h('What Claude Code loads here' + fresh(app, path))
    got = doc.load(path, 'the list')
    if got is None:
        return
    doc.hint('A session you start yourself in the first folder of this project reads these, '
             'broadest first; each AGENTS.md says whether it is one of them. Runs that '
             'Archeus starts load only the settings sources you switched on.')
    # a folder above the project rarely has one: the empty places are counted, not listed
    shown = [f for f in got['files'] if f['kind'] != 'parent' or f['exists'] or f['unread']]
    for f in shown:
        who = KIND[f['kind']] + (' \u00b7 ' + f['account'] if f['account'] is not None else '')
        doc.add('  ' + T(app, who, bold=True) + '  ' + T(app, f['path'], 'text-2'))
        size = None if f['size'] is None else '{:,} bytes'.format(f['size'])
        if f['unread']:
            said = ' \u00b7 '.join(x for x in (UNREAD[f['unread']], size) if x)
        elif f['exists']:
            said = '%s \u00b7 about %s tokens' % (size, '{:,}'.format(f['tokens']))
        else:
            said = 'not there'
        if f['editable']:
            said += ' \u00b7 shown below; edit it in the app'
        doc.add('    ' + T(app, said, 'text-2'))
        if f['kind'] == 'agents':
            doc.hint(AGENTS_READ[f.get('claude_reads')], indent=4)
        for m in f['imports']:
            doc.add('      ' + T(app, 'imports %s: %s' % (m['name'], {
                True: 'there', False: 'missing', None: 'not looked at'}[m['exists']])))
        if f['more_imports']:
            doc.add('      ' + T(app, 'and %d more imports, not listed' % f['more_imports'],
                                 'text-2'))
    if not any(f['kind'] == 'account' for f in got['files']):
        doc.hint('No Claude Code account is registered, so no account file is listed.')
    if len(got['files']) > len(shown):
        doc.hint('%d more places in parent folders have no file.' % (len(got['files']) - len(shown)))
    doc.add('  ' + T(app, 'About %s tokens in the files read%s. An estimate; imports are not '
                     'counted.' % ('{:,}'.format(got['tokens']),
                                   ', plus the account file of the account a session uses'
                                   if got['per_account'] else '')))
    limits = got['limits']
    if got['cut']:
        doc.hint('The time limit ran out: some were not looked at.')
    if got['more_files']:
        doc.hint('%d parent-folder places past the limit of %d are left out.'
                 % (got['more_files'], limits['files']))
    doc.hint('Codex and pi follow their own rules: Codex reads AGENTS.md (or an '
             'AGENTS.override.md, not listed) from the repository root down, and its guide does '
             'not name CLAUDE.md. Claude Code\u2019s own setting \u201cProject instructions\u201d '
             'can change its rule. Files under '
             '.claude/rules are loaded too and are not listed. An import inside an imported '
             'file is not followed. At most %d files, %d imports of each and %g seconds are '
             'looked at.' % (limits['files'], limits['imports'], limits['seconds']))


def claude_md_file(app, doc, title, path, at, restore, none, note=None, also=()):
    """One CLAUDE.md, an account's or a project's: each part with its estimated cost,
    then the kept versions."""
    doc.h(title + fresh(app, path))
    if note:
        doc.hint(note)
    got = doc.load(path, 'the file')
    if got is None:
        return
    if not got['exists']:
        doc.empty(none)
    parts = got['parts']
    if parts:
        doc.hint('Cost in every session: about {:,} tokens, an estimate. A tool\u2019s block '
                 'is never changed by a save.'.format(sum(x['tokens'] for x in parts)))
    for x in parts:
        who = '%s, written by a tool' % x['block'] if x['block'] else 'your text'
        doc.add('  ' + T(app, '%s \u00b7 about %s tokens' % (who, '{:,}'.format(x['tokens'])),
                         bold=True))
        for line in x['text'].removesuffix('\n').split('\n'):
            doc.add('  ' + T(app, line, 'text-2' if x['block'] else 'text'))
    if got['imports']:
        doc.add('  ' + T(app, 'Not counted, the files this one imports: '
                         + ', '.join(got['imports']), 'text-2'))
    if got['versions']:
        doc.add('  ' + T(app, 'Earlier versions', bold=True))
    for v in got['versions']:
        vid, shown = v['id'], app.ui.get('claude_md_version') == v['id']

        def view(k, values, vid=None if shown else vid):
            app.ui['claude_md_version'] = vid

        def put_back(k, values, vid=vid):
            return app.core.post(restore, {
                'base_hash': got['hash'], 'version': vid, 'idempotency_key': k})
        doc.add('    ' + T(app, 'replaced %s \u00b7 %s bytes' % (ago(app, v['at']),
                                                             '{:,}'.format(v['size']))),
                acts=[Act('V', 'Hide' if shown else 'View', 'admin', view,
                          sent='Hidden.' if shown else 'Shown.', ident='claude-md-view:' + vid),
                      Act('R', 'Restore', 'admin', put_back, reread=[path, *also],
                          confirm='Put this version back? The file as it is now is kept as '
                                  'an earlier version, so you can undo it.',
                          ident='claude-md-restore:' + vid)])
        if shown:
            old = doc.load(at(version=vid), 'that version')
            for line in ((old or {}).get('version') or {}).get('text', '').split('\n'):
                doc.add('      ' + T(app, line, 'text-2'))


def usage(app, doc):
    """The SPA's Usage page (fyq1766), its three main groupings one under another."""
    al = doc.load(endpoints.list_accounts(), 'the accounts') or {'accounts': []}
    pl = doc.load(endpoints.list_projects(), 'the projects') or {'projects': []}
    names = {'account': {x['id']: x.get('label') for x in al['accounts']},
             'project': {x['id']: x.get('name') for x in pl['projects']}, 'day': {}}
    for by, title in (('account', 'Usage by account'), ('project', 'Usage by project'),
                      ('day', 'Usage by day (UTC)')):
        doc.h(title + fresh(app, endpoints.usage_by(by=by)))
        u = doc.load(endpoints.usage_by(by=by), 'the usage')
        if u is None:
            continue
        if not u['rows']:
            doc.empty('No usage recorded yet.')
        rows = u['rows']
        if by == 'day':             # newest first, the unattributed row last
            rows = sorted(rows, key=lambda r: r['day'] or '', reverse=True)
        for r in rows:
            name = 'not attributed' if r[by] is None else names[by].get(r[by]) or r[by]
            figures = ['%d calls' % r['calls']]
            for key, label in (('tokens_in', 'tokens in'), ('tokens_out', 'tokens out'),
                               ('cache_read', 'cache read'), ('cache_write', 'cache write'),
                               ('cost_usd', 'cost')):
                v = r[key]
                said = ('unknown' if v is None else
                        '$%.4f' % v if key == 'cost_usd' else '{:,}'.format(v))
                figures.append('%s %s%s' % (label, '' if r['complete'] or v is None
                                            else 'at least ', said))
            doc.add('  ' + T(app, name, bold=True))
            doc.add('    ' + T(app, ' · '.join(figures), 'text-2'))


def logs(app, doc):
    """The SPA's Logs page (fyq1766): the newest entries, never their payload."""
    doc.h('Logs')
    doc.act('R', 'Show newer', 'observe', lambda k, v: None,
            reread=[endpoints.sync(), endpoints.events()], ident='logs:newer')
    sy = doc.load(endpoints.sync(), 'this client')
    if sy is None:
        return
    # progress ticks (up to one a second per running attempt) would bury what was done, so
    # far more is read than shown; to the end, for what arrived since the head was read
    after = max(0, sy['floor_seq'] - 1, sy['head_seq'] - 950)
    path = endpoints.events(after=after, limit=1000)
    got = doc.load(path, 'the log')
    if got is None:
        return
    events = [e for e in got['events'] if e['type'] != 'execution.progress'][-50:]
    if not events:
        doc.empty('Only progress of running work in the last entries; the app shows older ones.'
                  if after else 'Nothing has been recorded yet.')
    for e in reversed(events):
        kind, to = e['subject']['kind'], e['payload'].get('to')
        said = e['type']
        if said.endswith('.state_changed') and isinstance(to, str):
            said = '%s: %s' % (kind.replace('_', ' ').capitalize(), P.badge(kind, to)['label'])
        doc.add('  ' + T(app, said) + '  '
                + T(app, '%s · by %s · %s' % (kind.replace('_', ' '), e['actor']['kind'],
                                             ago(app, e['at'])), 'text-2'),
                target=open_(kind, e['subject']['id']) if kind in INSPECTOR_TABS else None)


def autonomy(app, doc):
    p = doc.load(endpoints.get_policies(), 'the policy')
    if p is None:
        return
    doc.h('Your default profile' + fresh(app, endpoints.get_policies()))
    doc.add('  ' + T(app, p['user_profile'], bold=True) + app.st.paint(' · policy version ')
            + T(app, p['policy_version'][:12]))
    for key, name in (('C', 'careful'), ('S', 'standard'), ('U', 'autonomous')):
        doc.act(key, 'Use ' + name, 'admin',
                lambda k, v, name=name: app.core.post(endpoints.set_profile(),
                                                      {'scope': 'user', 'profile': name,
                                                       'idempotency_key': k}),
                disabled='This is the profile in force.' if p['user_profile'] == name else None,
                reread=[endpoints.get_policies()])
    names = list(p['profiles'])
    # the classes are Core's: every profile names each one (P19 B6 added one)
    classes = list(p['profiles'][names[0]])
    cell = {(c, n): str(((p['profiles'][n] or {}).get(c) or {}).get('decision') or '—')
            for c in classes for n in names}
    w = {n: max([len(n)] + [len(cell[c, n]) for c in classes]) + 2 for n in names}
    doc.add('  ' + T(app, 'Action class'.ljust(16) + ''.join(n.ljust(w[n]) for n in names),
                     'text-2'))
    for c in classes:
        doc.add('  ' + T(app, c.ljust(16)) + ''.join(T(app, cell[c, n].ljust(w[n]))
                                                     for n in names))
    doc.h('Your rules · %d' % len(p['rules']))
    if not p['rules']:
        doc.empty('No rule of your own: the profile decides.')
    for r in p['rules']:
        acts = [] if r.get('retired_at') else [
            Act('T', 'Retire', 'admin',
                lambda k, v, rid=r['id']: app.core.post(endpoints.retire_rule(rid),
                                                        {'idempotency_key': k}),
                reread=[endpoints.get_policies()], ident='retire:' + r['id'],
                confirm='Retire this rule: the policy stops applying it.')]
        limits = P.rule_limits(r)
        on = r.get('scope_ref') if r['scope_level'] in ('PROJECT', 'MISSION') else None
        name = on and ref_label(app, r['scope_level'].lower(), on)
        doc.add('  ' + T(app, r['scope_level']) + (' ' + name if name else '')
                + T(app, ' · %s → ' % r['action_class']) + T(app, r['decision'], bold=True)
                + (T(app, ' · ' + limits, 'text-2') if limits else '')
                + ('  ' + app.st.paint('locked', 'text-2') if r.get('locked') else '')
                + ('  ' + app.st.paint('retired', 'state.paused') if r.get('retired_at') else ''),
                acts=acts)
    add_rule(app, doc, classes)
    unused_rules(app, doc, p['rules'])
    doc.h('What would happen if…')
    got = app.ui.get('simulation')

    def keep(out, values):
        app.ui['simulation'] = out
    doc.act('W', 'Simulate', 'observe',
            lambda k, v: app.core.post(endpoints.simulate_policy(),
                                       {'action': {'class': v['class'],
                                                   'target': v.get('target') or '(any)'}}),
            fields=[('class', 'Action class (%s)' % ', '.join(classes), True),
                    ('target', 'Target (optional)', False)],
            done=keep, sent='Simulated — nothing was done.')
    if got:
        doc.add('  ' + app.st.paint('The policy would decide ') + T(app, got['decision'],
                                                                    bold=True)
                + app.st.paint(': ') + T(app, got['reason'])
                + app.st.paint(' (nothing was done)', 'text-2'))
    else:
        doc.empty('[W] asks the policy about one action; nothing is done.')


_DECISION_WORDS = {'allow': 'ALLOW', 'ask': 'ASK', 'deny': 'DENY',
                   'limit': 'LIMIT'}


def add_rule(app, doc, classes):
    """`N` tries a rule of the person's own with the route's extra rule; `V` saves that
    same rule. A new try replaces the draft."""
    doc.h('Add a rule')
    tried = app.ui.get('rule_tried')

    def listed(path, key):
        return (app.read(path)['data'] or {}).get(key) or []

    def run(key, v):
        def text(k, empty=''):
            return (v.get(k) or '').strip() or empty
        where, said = text('where', 'all').lower(), text('decision').lower()
        cls, limit = text('cls'), text('limit', 'branches').lower()
        outside = text('outside', 'ask').upper()
        missions = listed(endpoints.list_missions(), 'missions')
        ref = text('ref')
        why = None
        if where not in ('all', 'project', 'mission'):
            why = 'Applies to all, project or mission.'
        elif said not in _DECISION_WORDS:
            why = 'The decision is allow, ask, deny or limit.'
        elif cls not in classes:
            why = 'The action class is one of: %s.' % ', '.join(classes)
        elif limit not in ('branches', 'paths', 'hosts', 'environments'):
            why = 'A limit is on branches, paths, hosts or environments.'
        elif outside not in ('ASK', 'DENY'):
            why = 'Outside the limit it asks or denies.'
        elif where != 'all' and ref:
            rows, name = ((listed(endpoints.list_projects(), 'projects'), 'name')
                          if where == 'project' else (missions, 'title'))
            found = [x['id'] for x in rows if ref in (x['id'], x.get(name))]
            if len(found) != 1:
                why = 'Name exactly one %s, or give its id.' % where
            else:
                ref = found[0]
        if why is None:
            form = P.rule_form({'where': where, 'ref': '' if where == 'all' else ref, 'cls': cls,
                                'decision': _DECISION_WORDS[said], 'limit': limit,
                                'patterns': text('patterns'), 'outside': outside,
                                'expires': text('expires'), 'example': text('example')},
                               time.strftime('%Y-%m-%d', time.gmtime()), missions)
            why = form['why']
        if why:
            raise CoreError(400, 'invalid_request', {'why': why})
        got = None
        if not form['untried']:
            got = app.core.post(endpoints.simulate_policy(), {
                'action': form['action'], 'mission_id': form['mission_id'],
                'extra_rules': [form['rule']]})
        return dict(form, got=got)

    def keep(out, values):
        app.ui['rule_tried'] = out
    doc.act('N', 'Try a new rule', 'admin', run, done=keep, sent='Tried — nothing was saved.',
            fields=[('where', 'Applies to: all (default), project or mission', False),
                    ('ref', 'Which project or mission (name or id; empty for all)', False),
                    ('cls', 'Action class (%s)' % ', '.join(classes), True),
                    ('decision', 'Decision: allow, ask, deny or limit (allow within a limit)',
                     True),
                    ('limit', 'For limit: branches (default), paths, hosts or environments',
                     False),
                    ('patterns', 'For limit: allowed values, comma-separated (archeus/*, src/**)',
                     False),
                    ('outside', 'For limit: outside it ask (default) or deny', False),
                    ('example', 'For limit: one value to try it on', False),
                    ('expires', 'Expires at the end of (YYYY-MM-DD, UTC; empty: never)', False)])
    if not tried:
        doc.empty('[N] tries a rule first; nothing is saved until you save it.')
        return
    rule = tried['rule']
    doc.add('  ' + T(app, '%s · %s → ' % (rule['scope_level'], rule['action_class']))
            + T(app, rule['decision'], bold=True)
            + T(app, ' · ' + P.rule_limits(rule) if P.rule_limits(rule) else '', 'text-2'))
    if tried['warning']:
        doc.hint(tried['warning'])
    got = tried['got']
    doc.para(tried['untried'] if got is None else 'With this rule the policy would decide %s: %s'
             % (got['decision'], got['reason']))

    def saved(out, values):
        app.ui.pop('rule_tried', None)
    doc.act('V', 'Save the rule', 'admin',
            lambda k, v: app.core.post(endpoints.create_rule(), dict(rule, idempotency_key=k)),
            done=saved, reread=[endpoints.get_policies()], ident='rule:' + json.dumps(rule),
            confirm='Save this rule? It applies from now on.')


def unused_rules(app, doc, rules):
    """The ALLOW rules Core calls unused (Q430), and the one action that retires those shown."""
    unused = [r for r in rules if r.get('unused')]
    if not unused:
        return
    doc.h('Not used for 30 days · %d' % len(unused))
    for r in unused:
        doc.add('  ' + T(app, '%s · %s → %s' % (r['scope_level'], r['action_class'], r['decision']))
                + app.st.paint(' · last used: ', 'text-2')
                + T(app, str(r.get('last_used_at') or 'never')[:10]))
    ids = [r['id'] for r in unused]
    doc.act('R', 'Retire all %d' % len(ids), 'admin',
            lambda k, v: app.core.post(endpoints.retire_unused_rules(),
                                       {'rule_ids': ids, 'idempotency_key': k}),
            reread=[endpoints.get_policies()], ident='retire-unused:' + ','.join(ids),
            confirm='Retire these rules: the policy stops applying them.')


def _said_rows(app, doc, rows, indent=4):
    """`Doc.kv` whose values wrap: a mission's words are longer than a line."""
    from .view import wrap
    w = max(len(k) for k, _ in rows)
    at = indent + w + 2
    for k, v in rows:
        for i, line in enumerate(wrap(v, doc.width - 2, at)):
            head = ' ' * indent + T(app, k.ljust(w), 'text-2') + '  ' if not i else ' ' * at
            doc.add(head + T(app, line[at:]))


def _try(app, aid):
    def done(out, _values):
        app.ui.setdefault('automation_tried', {})[aid] = P.simulation_text(out)
    return Act('T', 'Try it', 'observe',
               lambda k, v: app.core.get(endpoints.simulate_automation(aid))[0],
               done=done, ident='try:' + aid, sent='Tried — nothing was started.')


_PERIOD_UNITS = {'m': 'm', 'minute': 'm', 'minutes': 'm', 'h': 'h', 'hour': 'h', 'hours': 'h',
                 'd': 'd', 'day': 'd', 'days': 'd'}


def _new_automation(app, doc):
    """`N` creates a scheduled automation, as Draft (fyq1793)."""
    listed = (app.read(endpoints.list_projects())['data'] or {}).get('projects') or []
    projects = [x for x in listed if not x.get('hidden_at')]
    draft = app.ui.setdefault('automation_draft', {})

    def run(key, v):
        draft.clear()
        draft.update(v)                     # a refusal keeps what was typed
        ref = (v.get('project') or '').strip()
        found = [x['id'] for x in projects if ref in (x['id'], x.get('name'))]
        unit = (v.get('unit') or '').strip().lower()
        form = P.automation_form({
            'name': v.get('name') or '', 'project': found[0] if ref and len(found) == 1 else '',
            'count': v.get('count') or '', 'unit': _PERIOD_UNITS.get(unit, unit),
            'title': v.get('title') or '', 'objective': v.get('objective') or '',
            'criteria': (v.get('criteria') or '').replace(';', '\n')})
        why = ('Name exactly one project, or give its id.' if ref and len(found) != 1
               else form['why'])
        if why:
            raise CoreError(400, 'invalid_request', {'why': why})
        return app.core.post(endpoints.create_automation(),
                             dict(form['body'], idempotency_key=key))

    doc.act('N', 'New automation', 'admin', run, draft=draft,
            done=lambda out, v: draft.clear(), reread=[endpoints.list_automations()],
            sent='Created as Draft — nothing happens until you turn it on (E).',
            fields=[('name', 'Name', True),
                    ('project', 'Project, by name or id', False),
                    ('count', 'How often: a number (first run one period after turning on)',
                     True),
                    ('unit', 'Of what: minutes, hours or days', True),
                    ('title', 'Mission title', True),
                    ('objective', 'Mission objective', True),
                    ('criteria', 'True at the end, checked by you (separate with ;)', False)])
    doc.hint('N makes a scheduled automation. A trigger on an event is written with the command '
             'line (`archeus automation create`).')


def automations(app, doc):
    al = doc.load(endpoints.list_automations(), 'the automations')
    if al is None:
        return
    _new_automation(app, doc)
    if not al['automations']:
        doc.empty('No automation yet.')
    tried = app.ui.get('automation_tried') or {}
    for a in al['automations']:
        reread = [endpoints.list_automations()]

        # the version is read while the screen is built: a press must not fail on a field
        def set_state(action, aid=a['id'], version=a['version']):
            return lambda k, v: app.core.post(endpoints.set_automation_state(aid), {
                'action': action, 'expected_version': version, 'idempotency_key': k})
        acts = []
        if a['state'] == 'ENABLED':
            acts.append(Act('D', 'Disable', 'admin', set_state('disable'), reread=reread,
                            ident='disable:' + a['id']))
        if a['state'] in ('DRAFT', 'DISABLED', 'SUSPENDED'):
            acts.append(Act('E', 'Enable', 'admin', set_state('enable'), reread=reread,
                            ident='enable:' + a['id']))
        if a['state'] in ('ENABLED', 'DISABLED'):
            acts.append(Act('X', 'Archive', 'admin', set_state('archive'), reread=reread,
                            confirm='Archive this automation: it never fires again. It cannot '
                                    'be undone.', ident='archive:' + a['id']))
        if a['state'] != 'ARCHIVED':
            acts.append(_try(app, a['id']))
        doc.add()
        doc.add('  ' + T(app, a['name'], 'text', bold=True) + '  '
                + app.st.badge('automation', a['state']), acts=acts)
        _said_rows(app, doc, [('When', P.trigger_text(a['trigger']))]
                   + ([('Waiting', a['waiting'])] if a.get('waiting') else [])
                   + ([('Next run', ago(app, a['next_run_at']))]
                      if a['state'] == 'ENABLED' and a.get('next_run_at') and not a.get('waiting')
                      else [])
                   + [('Archeus will', P.template_text(a['template'])),
                      ('Depth limit · rate limit', '%s · %s per hour' % (
                          a.get('max_depth', '—'), a.get('rate_limit', '—')))])
        if a['state'] == 'DRAFT':
            doc.hint('Draft: nothing happens until you turn it on.', 4)
        if a['id'] in tried:
            for line in tried[a['id']]:
                doc.para(line, 4)
        runs = (app.read(endpoints.get_automation(a['id']))['data'] or {}).get('runs') or []
        if not runs:
            doc.hint('It has not fired yet.', indent=4)
        for r in list(reversed(runs[-20:])):
            doc.add('    ' + app.st.badge('automation_run', r['state']) + '  '
                    + T(app, 'run on event %s · depth %s' % (r['triggering_event_seq'],
                                                             r['depth']))
                    + (' · ' + T(app, r['reason']) if r.get('reason') else ''),
                    target=open_('automation_run', r['id']))


ACCOUNT_KEYS = ('id', 'harness_id', 'label', 'auth_kind', 'health', 'resource_policy', 'usage',
                'consumers', 'ledger')
POLICY_KEYS = ('priority', 'allocation_pct', 'reserve_pct', 'brain_reserve_pct', 'fallback')


def _account_shaped(x):
    rp = x.get('resource_policy')
    return all(k in x for k in ACCOUNT_KEYS) and (rp is None or all(k in rp for k in POLICY_KEYS))


#: an offer's state in words (ADR-0036); the web client's are state/models.ts
OFFER_WORDS = {'AVAILABLE': 'Ready', 'NOT_CONFIGURED': 'Not set up', 'DISABLED': 'Turned off',
               'HARNESS_UNSUPPORTED': 'Cannot run here', 'AUTH_REQUIRED': 'Sign-in needed',
               'HEALTH_CHECK_FAILED': 'Not responding', 'UNAVAILABLE': 'At its limit'}
SOURCE_WORDS = {'bundled': 'built-in list', 'cache': 'list saved from the provider',
                'pi_package': 'list shipped with pi'}
#: a catalogue can hold over a thousand names; the screen names this many
CATALOGUE_NAMES = 40


def _offer_words(app, o):
    said = OFFER_WORDS.get(o['state'], 'Cannot run')
    if o['state'] == 'AVAILABLE':
        said += (' · last answered %s' % ago(app, o['served_at']) if o['served_at']
                 else ' · unproven, no answer from it recorded yet')
        return '%s. %s' % (said, o['reason']) if o['reason'] else said
    if o['until']:
        said += ' until %s UTC' % o['until'][:16].replace('T', ' ')
    return '%s: %s' % (said, o['reason'])


def _models_part(app, doc):
    doc.h('Models' + fresh(app, endpoints.list_models()))
    got = doc.load(endpoints.list_models(), 'the models')
    if got is None:
        return
    if not got['tools']:
        doc.empty('Archeus knows of no tool that runs models.')
    for t in got['tools']:
        hid = t['harness_id']
        doc.add('  ' + T(app, t['name'], bold=True) + app.st.paint(
            '' if t['installed'] else ' · not installed on this computer', 'text-2'))
        offers = [o for o in got['offers'] if o['harness_id'] == hid]
        for o in offers:
            doc.add('    ' + T(app, o['name']) + app.st.paint(' · ', 'text-2')
                    + T(app, o['account_label']))
            doc.hint(_offer_words(app, o), indent=6)
        for n in t['notes']:
            doc.hint(n, indent=4)
        if not offers and not t['notes']:
            doc.hint('No model of %s is listed as runnable.' % t['name'], indent=4)
        rows = [m for m in got['catalogue'] if m['harness_id'] == hid]
        if rows:
            first = rows[0]
            doc.hint('%d %s in its catalogue (%s%s)' % (
                len(rows), 'model' if len(rows) == 1 else 'models',
                SOURCE_WORDS.get(first['source'], first['source']),
                ', %s' % ago(app, first['observed_at']) if first['observed_at'] else ''),
                indent=4)
            more = len(rows) - CATALOGUE_NAMES
            doc.hint(', '.join(m['name'] for m in rows[:CATALOGUE_NAMES])
                     + (' and %d more' % more if more > 0 else ''), indent=6)


def _tool_setup(app, doc):
    """fyq1802: one answer per tool, from reads this screen and About already make."""
    def got(path, key):
        return (app.read(path)['data'] or {}).get(key)

    doc.h('Can Archeus use it?')
    rows = P.tool_setup(got(endpoints.list_harnesses(), 'harnesses'),
                        got(endpoints.list_updates(), 'tools'),
                        got(endpoints.list_accounts(), 'accounts'),
                        got(endpoints.list_provider_terms(), 'provider_terms'))
    if not rows:
        doc.empty('The list of tools could not be read.')
    for x in rows:
        u, here = x['update'], _here(app)
        offered = u and u.get('confirm')
        doc.add('  ' + T(app, x['name'], bold=True) + '  ' + T(app, P.TOOL_STATES[x['state']]),
                acts=_update(app, x['id'], offered) if offered and here else [])
        if offered and not here:
            doc.hint('Run its updater on the computer running Archeus: its window opens there.', 4)
        elif offered and x['id'] in app.ui.get('updating', ()):
            doc.add('    ' + T(app, app.ui['updating'][x['id']]), acts=[_check_updates(app)])
        doc.hint(x['why'], 4)
        doc.hint('Next: ' + x['next'], 4)
        if u:
            doc.hint('Version %s · newest known %s · %s%s' % (
                u['installed'] or '—', u['newest'] or '—', u['status'],
                ', checked %s' % ago(app, u['checked_at']) if u['checked_at'] else ''), 4)
        if x['programs']:
            doc.hint('Looks for: ' + ', '.join(x['programs']), 4)
        if x['can']:
            doc.hint('Archeus can: ' + ', '.join(x['can']), 4)
        for line in x['accounts']:
            doc.hint('Account ' + line, 4)


def _update(app, tool, confirm):
    """The tool's own updater in a window on this computer (fyq1811)."""
    path = endpoints.run_update(tool)

    def done(out, _v):
        app.ui.setdefault('updating', {})[tool] = out['text']

    def run(_key, _v):
        app.ui.get('updating', {}).pop(tool, None)      # said again only if this one opens
        return app.core.post(path, {})

    return [Act('U', 'Run its updater', 'admin', run, done=done, confirm=confirm, ident='update:' + tool,
                sent='Window opened.', reread=[])]


def _check_updates(app):
    return Act('U', 'Check for updates', 'control',
               lambda k, v: app.core.post(endpoints.check_updates(), {}),
               reread=[endpoints.list_updates()])


def resources_section(app, doc):
    doc.h('Harnesses' + fresh(app, endpoints.list_harnesses()))
    hl = doc.load(endpoints.list_harnesses(), 'the harnesses')
    if hl is not None:
        for x in hl['harnesses']:
            models = ', '.join(str(m.get('id') or m.get('model') or '') for m in x['models']
                               if m.get('id') or m.get('model')) or '—'
            doc.add('  ' + T(app, x['id'], bold=True) + '  ' + app.st.paint(
                'installed %s · runs executions %s · own calls %s · enforcement ' % (
                    'yes' if x['installed'] else 'no', 'yes' if x['execution'] else 'no',
                    'yes' if x['calls'] else 'no'), 'text-2')
                    + T(app, x.get('enforcement') or '—'))
            doc.add('    ' + app.st.paint('models ', 'text-2') + T(app, models))
            b = x.get('breaker')
            if b:                           # O7's start breaker (T-106)
                doc.add('    ' + app.st.paint('cannot start ', 'text-2') + T(app, '%s · %s' % (
                    'next try at %s' % b['until'] if b['state'] == 'open'
                    else 'one task may try now', b.get('error') or 'no reason recorded')))
    with guarded(app, doc, 'the tools'):
        _tool_setup(app, doc)
    with guarded(app, doc, 'the models'):
        _models_part(app, doc)
    doc.h('Accounts')
    _add_account(app, doc, hl)
    al = doc.load(endpoints.list_accounts(), 'the accounts')
    if al is not None:
        if not al['accounts']:
            doc.empty('No account registered.')
            doc.hint('Press A to add one: Archeus needs an account to run a mission.')
        # a row Core's schema marks required, missing, is skipped and counted, not drawn
        shown = [x for x in al['accounts'] if _account_shaped(x)]
        if len(shown) < len(al['accounts']):
            logging.getLogger(__name__).warning(
                'account rows skipped: %s', [x.get('id') for x in al['accounts'] if x not in shown])
            doc.hint('%d rows could not be shown' % (len(al['accounts']) - len(shown)))
        for x in shown:
            rp = x['resource_policy']
            doc.add('  ' + app.st.badge('account_health', x['health']) + '  '
                    + T(app, x['label'], bold=True) + app.st.paint(' · harness ')
                    + T(app, x['harness_id']) + app.st.paint(' · ') + T(app, x['auth_kind']),
                    acts=_check_again(app, x) + _sign_in(app, x))
            if x['auth_kind'] == 'subscription_oauth' and not _here(app):
                doc.hint('Sign in on the computer running Archeus: its window opens there.', 4)
            said = app.ui.get('signed_in', {}).get(x['id'])
            if said and said[1] != x['health']:        # the account changed since that press
                del app.ui['signed_in'][x['id']]
            elif said:
                doc.hint(said[0], 4)
            if x['health'] == 'UNAUTHENTICATED':
                how = ('Press G to sign in, then C on its line.'
                       if x['auth_kind'] == 'subscription_oauth' and _here(app)
                       else 'Log in to this account’s folder, then press C on its line.')
                if x['harness_id'] == 'pi':
                    how += ' A pi account is found only if it has a folder of its own.'
                doc.hint('%s. %s' % (
                    'Checked again: still no login found'
                    if x['id'] in app.ui.get('account_still', ()) else 'No login was found', how), 4)
            if rp is None:            # no policy row: Core keeps it out of routing
                doc.kv([('Policy', T(app, 'none set, so not routed (%s)'
                                     % x.get('why_not', 'policy_missing')))], indent=4)
                continue
            doc.kv([('Priority', T(app, str(rp['priority']))),
                    ('Allocation ceiling', T(app, '%s%% (reserve %s%%, own-call reserve %s%%)'
                                             % (rp['allocation_pct'], rp['reserve_pct'],
                                                rp['brain_reserve_pct']))),
                    ('Fallback to it', T(app, rp['fallback'])),
                    ('Latest usage', T(app, P.usage_text(x['usage'], time.time() * 1000))
                     if x.get('usage') else app.st.paint('not observed')),
                    ('Running now', T(app, P.consumers_text(x['consumers']))),
                    ('Today (UTC)', T(app, P.consumption_text(x['ledger'])))], indent=4)
    _loadable(app, doc, al)
    doc.h('Recent routing decisions')
    rl = doc.load(endpoints.list_route_decisions(), 'the route decisions')
    if rl is not None:
        if not rl['route_decisions']:
            doc.empty('Nothing was routed yet.')
        for d in list(reversed(rl['route_decisions'][-20:])):
            doc.add('  ' + T(app, str(d.get('purpose') or 'task')) + app.st.paint(' · ')
                    + T(app, str(d.get('result') or '—')) + '  ' + resources(app, d),
                    target=open_('route_decision', d['id']))


_KINDS = {'source': 'settings', 'plugin': 'plugin', 'mcp': 'MCP server',
          'context': 'added to prompts', 'verify': 'added to verification'}


def _capital(s):
    return s[:1].upper() + s[1:] if s.startswith('this ') else s


def _loadable(app, doc, al):
    """Rows 33-35: what one account or project has, and each switch (ADR-0049)."""
    doc.h('What runs started by Archeus may load')
    doc.hint('A run Archeus starts loads none of these settings, plugins or MCP servers unless '
             'they are switched on. Switching changes nothing in Claude Code.')
    if app.can('control') is False:
        doc.empty('This client does not hold the “control” scope, so it cannot list what is '
                  'installed.')
        return
    pl = doc.load(endpoints.list_projects(), 'the projects')
    if al is None or pl is None:
        return
    owners = [(a['id'], 'account %s' % a.get('label')) for a in al['accounts'] if a.get('id')]
    owners += [(p['id'], 'project %s' % p.get('name')) for p in pl['projects']
               if not p.get('hidden_at')]
    if not owners:
        doc.empty('No account or project yet: there is nothing to list.')
        return
    ids_ = [i for i, _ in owners]
    cur = app.ui.get('loadable_owner')
    cur = cur if cur in ids_ else ids_[0]

    def other(_key, _values):
        app.ui['loadable_owner'] = ids_[(ids_.index(cur) + 1) % len(ids_)]

    doc.add('  ' + T(app, 'Showing %s (%d of %d)' % (
        dict(owners)[cur], ids_.index(cur) + 1, len(ids_)), bold=True))
    doc.acts.append(Act('O', 'Next account or project', 'observe', other, sent='Shown.'))
    got = doc.load(endpoints.list_loadable(owner=cur), 'what is installed')
    if got is None:
        return
    for note in got['notes']:
        doc.hint(note)
    for u in got['unreadable']:
        doc.hint('Could not read %s (%s): what it holds is not listed.'
                 % (u['file'], u['error']))
    if not got['items']:
        doc.empty('Nothing to switch here.')
    for x in got['items']:
        doc.add('  ' + T(app, _capital(x['title']), bold=True)
                + T(app, ' · %s · %s · %s' % (x['state'], _KINDS[x['kind']], x['from']), 'text-2'),
                acts=_switches(app, cur, x))
        hooked = 'hook' in x['brings'] and app.can('admin') is not False
        for line in (x['brings'] and 'Brings ' + x['brings'] + (' (H lists hooks)' if hooked
                                                              else ''),
                     x['skills'] and 'Skills: ' + ', '.join(x['skills']), x['elsewhere'],
                     x['note'], x['fixed']):
            if line:
                doc.hint(line, 4)
    _hooks(app, doc, cur)


def _hooks(app, doc, owner):
    """Row 37, list only: which hooks the files of the picked owner hold. No switch."""
    doc.h('Hooks of this account or project')
    if app.can('admin') is False:
        doc.empty('This client does not hold the “admin” scope, so it cannot list the hooks.')
        return
    shown = app.ui.get('hooks_shown')

    def toggle(_key, _values):
        app.ui['hooks_shown'] = not shown

    doc.acts.append(Act('H', 'Hide hooks' if shown else 'Show hooks', 'admin', toggle,
                        sent='Hidden.' if shown else 'Shown.'))
    if not shown:
        doc.hint('Press H to list each hook: when it runs, its command and where it comes from.')
        return
    got = doc.load(endpoints.list_hooks(owner=owner), 'the hooks')
    if got is None:
        return
    for note in got['notes']:
        doc.hint(note)
    for u in got['unreadable']:
        doc.hint('Could not read %s (%s): its hooks are not listed.' % (u['file'], u['error']))
    if got['skipped']:
        doc.hint('%d %s not in a shape Archeus can read and %s not listed.' % (
            (got['skipped'], 'entry is', 'is') if got['skipped'] == 1 else
            (got['skipped'], 'entries are', 'are')))
    if not got['hooks'] and got['read']:
        doc.empty('No hook in what was read.')
    for h in got['hooks']:
        doc.add('  ' + T(app, _capital_first(h['when']), bold=True)
                + T(app, ' · %s%s' % (h['event'], ' · for ' + h['matcher'] if h['matcher']
                                      else ''), 'text-2'))
        doc.para(h['command'] + (' … (cut)' if h['cut'] else '') if h['command'] is not None
                 else 'A %s hook: what it sends or asks is not shown.' % h['type'], 4)
        doc.hint(' · '.join(x for x in (
            'From ' + h['from'], h['timeout'] is not None and 'time limit %g s' % h['timeout'],
            'On' if h['on'] else 'Switched off. ' + h['off']) if x), 4)
    if got['more']:
        doc.hint('%d more %s not shown.' % (got['more'],
                                           'hook is' if got['more'] == 1 else 'hooks are'))


def _capital_first(s):
    return s[:1].upper() + s[1:]


def _switches(app, owner, x):
    def act(key, on):
        def run(k, _values):
            body = {'owner_id': owner, 'kind': x['kind'], 'name': x['name'], 'opted_in': on,
                    'idempotency_key': k}
            if on and x['digest']:
                body['shown_digest'] = x['digest']
            if not on and x['opt_in_id']:
                body['opt_in_id'] = x['opt_in_id']
            return app.core.post(endpoints.set_opt_in(), body)
        word = 'on' if on else 'off'
        return Act(key, 'Switch ' + word, 'admin', run, reread=[endpoints.list_opt_ins()],
                   confirm=x['confirm'] if on else None,
                   ident='switch-%s:%s:%s:%s' % (word, owner, x['kind'], x['name']))
    if x['fixed']:
        return []
    # an approval the file outgrew is on neither side: it can be renewed or removed
    on = [act('S', True)] if not x['on'] and (not x['opted_in'] or x['digest']) else []
    return on + ([act('F', False)] if x['opted_in'] else [])


def _add_account(app, doc, hl):
    """`A` registers an account (POST /v1/accounts, this computer only), then says what
    Core's login check found."""
    known = [x['id'] for x in hl['harnesses']] if hl is not None else []
    said = app.ui.get('account_added')
    if said:
        doc.para(said['text'])
        for step in said['steps']:
            doc.para(step, 4)
    if not known:
        return
    doc.hint('Add an account with A. %s' % ' '.join(P.account_form(h, '', '')['hint']
                                                    for h in known if h in ('claude_code', 'pi')))
    here = _here(app)

    def fields(v):
        return ((v.get('harness_id') or '').strip(), (v.get('auth_kind') or '').strip()
                or 'subscription_oauth', (v.get('folder') or '').strip())

    def add(key, v):
        harness, kind, folder = fields(v)
        why = ('harness is one of: %s' % ', '.join(known) if harness not in known
               else P.account_form(harness, kind, folder)['why'])
        if why:
            raise CoreError(400, 'invalid_request', {'why': why})
        return app.core.post(endpoints.register_account(), {
            'harness_id': harness, 'label': v['label'].strip(), 'auth_kind': kind,
            'home_ref': folder or None, 'idempotency_key': key})

    def done(out, v):
        harness, kind, folder = fields(v)
        app.ui['account_added'] = P.account_added(harness, kind, out.get('health'), folder)

    doc.act('A', 'Add account', 'admin', add, done=done,
            disabled=None if here
            else 'An account can only be added on the computer running Archeus.',
            reread=[endpoints.list_accounts(), endpoints.list_route_decisions(),
                    endpoints.attention_items()],
            fields=[('harness_id', 'Harness (%s)' % ', '.join(known), True),
                    ('label', 'Name for this account', True),
                    ('auth_kind', 'Login: subscription_oauth if empty, api_key, provider_proxy',
                     False),
                    ('folder', 'Login folder, full path (empty: the default)', False)])


def _sign_in(app, x):
    """The tool's own sign-in in a window (Q500): a subscription account, this computer only."""
    if x['auth_kind'] != 'subscription_oauth' or not _here(app):
        return []
    path = endpoints.sign_in_account(x['id'])

    def run(_key, _v):
        app.ui.get('signed_in', {}).pop(x['id'], None)      # not the last press's words
        return app.core.post(path, {})

    def done(out, _v):
        app.ui.setdefault('signed_in', {})[x['id']] = out['text'], x['health']

    return [Act('G', 'Sign in', 'admin', run, done=done,
                ident='sign-in:' + x['id'], sent='Opening a window.',
                reread=[endpoints.list_accounts()])]


def _here(app):
    """Is this client on the computer running Archeus?"""
    return ((app.read(endpoints.sync())['data'] or {}).get('client') or {}).get('origin') == 'local'


def _check_again(app, x):
    if not P.offers('account_health', x['health'], 'relogin'):
        return []

    def done(out, _v):
        if out.get('health') == 'UNAUTHENTICATED':   # the steps on screen are still the way
            app.ui.setdefault('account_still', set()).add(x['id'])
            return
        app.ui['account_added'] = P.account_added(
            x['harness_id'], x['auth_kind'], out.get('health'), '')

    return [Act('C', 'Check login again', 'admin', lambda key, _v: app.core.post(
        endpoints.set_account_state(x['id']), {
            'enabled': True, 'expected_version': x.get('version'), 'idempotency_key': key}),
        done=done, ident='check:' + x['id'], sent='Checked.',
        reread=[endpoints.list_accounts(), endpoints.list_route_decisions(),
                endpoints.attention_items()])]


def launch_problem(error):
    if not error:
        return ''
    return 'Launch failed: ' + ('Core restarted before the window was opened.'
                                if error == 'launch_expired' else str(error))


def session_badge(app, x):
    """A session whose window never opened is not shown as open (NewSession.tsx)."""
    if x['state'] == 'OPEN' and x.get('launch_error'):
        return app.st.paint('Launch failed', 'state.blocked')
    return app.st.badge('session', x['state'])


SESSION_KEYS = ('harness_id', 'account_id', 'model', 'effort', 'permission_mode')
SESSION_NAMES = ('tool', 'account', 'model', 'effort', 'mode')


def mode_list(modes):
    return ', '.join('%s (%s)' % (m['id'], m['meaning']) for m in modes)


def tool_modes(app):
    """{tool: its permission modes}, as Core lists them."""
    return {h['id']: h.get('permission_modes') or [] for h in _rows(
        app.read(endpoints.list_harnesses())['data'], 'harnesses') or ()}


def mode_id(modes, typed):
    """The id of a mode typed by its name (`manual`), else *typed* as it is."""
    return next((m['id'] for m in modes
                 if str(typed).casefold() == str(m.get('name')).casefold()), typed)


def mode_name(modes, held):
    return next((m['name'] for m in modes if m['id'] == held), held)


def new_session(app, doc, project=None):
    """Start a session in a terminal window on the computer that runs Archeus. An
    empty choice is sent as not chosen, so Core takes its own default."""
    if not app.can('control'):
        return

    def listed(path, key):
        return _rows(app.read(path)['data'], key) or []     # a bad answer offers nothing

    tools = [h for h in listed(endpoints.list_harnesses(), 'harnesses')
             if h.get('installed') and 'interactive' in (h.get('capabilities') or ())]
    accounts = [a for a in listed(endpoints.list_accounts(), 'accounts')
                if a.get('health') != 'DISABLED']
    projects = [] if project else [p for p in listed(endpoints.list_projects(), 'projects')
                                   if p.get('state') != 'ARCHIVED' and not p.get('hidden_at')]
    roots = (project.get('root_paths') or []) if project else []
    disabled = ('This project has no folder, so a session has nowhere to start.'
                if project and not roots else
                None if tools else 'No coding tool that Archeus can start is installed.')
    doc.hint('New session opens a terminal window on the computer that runs Archeus, in the '
             'project’s folder. It does not open on a phone or another device you use to reach '
             'it.')
    for h in tools:
        doc.hint(clean_title('%s · models: %s · effort: %s · accounts: %s' % (
            h.get('id'),
            ', '.join(str(m.get('id')) for m in _rows(h, 'models') or []) or '—',
            ', '.join(map(str, h.get('efforts') or [])) or '—',
            ', '.join(str(a.get('label')) for a in accounts
                      if a.get('harness_id') == h.get('id')) or '—')))
        if h.get('permission_modes'):
            doc.hint(clean_title('%s · permission modes: %s'
                                 % (h.get('id'), mode_list(h['permission_modes']))))
            for m in h['permission_modes']:
                if m.get('not_for'):
                    doc.hint(clean_title('%s does not work with %s'
                                         % (m['id'], ', '.join(m['not_for']))))
        if h.get('presets'):
            doc.hint(clean_title('%s · presets: %s' % (h.get('id'), '; '.join(
                '%s: %s, %s' % (x['name'], x['model'], x['effort']) for x in h['presets']))))
    # a project's page preselects its defaults: an empty answer takes them, `-` the tool's own.
    # With the project typed in the sessions list they are read when it is sent
    now = (project or {}).get('session_defaults_now') or {}
    usual = now.get('harness_id') or (tools[0].get('id') if tools else None)

    def empty(key, otherwise):
        if not now.get(key):
            return 'empty: %s' % otherwise
        said = next((a.get('label') for a in accounts if a.get('id') == now[key]), now[key])
        return 'empty: the project’s: %s; -: %s' % (said, otherwise)

    for why in (project or {}).get('session_notes') or []:
        doc.hint(clean_title(why))
    if not project:
        doc.hint('An empty answer takes the project’s default, where it has one; - takes the '
                 'tool’s own.')
    fields = [] if project else [('project', 'Project (%s)'
                                  % ', '.join(str(p.get('name')) for p in projects), True)]
    if len(roots) > 1:
        fields.append(('folder', 'Folder (empty: %s)' % roots[0], False))
    fields += [('tool', 'Tool (empty: %s)' % (usual or '—'), False),
               ('account', 'Account (%s)' % empty('account_id', 'the tool’s own'), False)]
    if any(h.get('presets') for h in tools):
        fields.append(('preset', 'Preset: a name fills an empty model and effort (empty: none)',
                       False))
    fields += [('model', 'Model (%s)' % empty('model', 'the tool’s default'), False),
               ('effort', 'Effort (%s)' % empty('effort', 'the tool’s default'), False)]
    if any(h.get('permission_modes') for h in tools):
        fields.append(('mode', 'Permission mode (%s)'
                       % empty('permission_mode', 'the account’s own'), False))

    def run(key, v):
        typed = {k: (x or '').strip() for k, x in v.items()}
        p = project or next((p for p in projects
                             if typed.get('project') in (p.get('id'), p.get('name'))), None)
        if p is None or not p.get('root_paths'):
            why = ('No project of that name.' if p is None else
                   'This project has no folder, so a session has nowhere to start.')
            raise CoreError(400, 'invalid_request', {'why': why})
        got = now if project else app.core.get(endpoints.get_project(p['id']))[0].get(
            'session_defaults_now') or {}
        tool = typed.get('tool') or got.get('harness_id') or tools[0]['id']
        if tool != got.get('harness_id'):
            got = {}                        # another tool takes none of the default's choices

        def pick(name, key):
            said = typed.get(name)
            return None if said == '-' else said or got.get(key)

        account = pick('account', 'account_id')
        account = next((a['id'] for a in accounts
                        if a.get('harness_id') == tool and a.get('label') == account), account)
        preset = {}
        if typed.get('preset'):
            offers = next((h.get('presets') or [] for h in tools if h.get('id') == tool), [])
            preset = next((x for x in offers
                           if x['name'].casefold() == typed['preset'].casefold()), None)
            if preset is None:
                raise CoreError(400, 'invalid_request', {'why': '%s offers no preset of that '
                                                         'name.' % tool})
        body = {
            'harness_id': tool, 'cwd': typed.get('folder') or p['root_paths'][0], 'launch': True,
            'project_id': p['id'], 'account_id': account or None,
            'idempotency_key': key}
        for name in ('model', 'effort'):
            body[name] = pick(name, name) if typed.get(name) else (preset.get(name)
                                                                   or pick(name, name))
        if any(h.get('permission_modes') for h in tools):
            mode = pick('mode', 'permission_mode')
            body['permission_mode'] = mode and mode_id(
                next((h.get('permission_modes') or [] for h in tools if h.get('id') == tool), []),
                mode)
        return app.core.post(endpoints.create_session(), body)

    doc.act('N', 'New session', 'control', run, fields=fields, disabled=disabled,
            done=lambda out, _v: app.open('session', out['id']),
            reread=[endpoints.list_sessions()],
            ident='newsession:%s' % (project or {}).get('id', ''),
            sent='Asked — the session shows how its launch went.')


SESSION_STATES = {'open': 'Open', 'closed': 'Closed', 'lost': 'Lost',
                  'launch_failed': 'Launch failed', 'archived': 'Archived'}
SESSIONS_PAGE = 100
FINISHED_MISSIONS = ('COMPLETED', 'FAILED', 'CANCELLED')


def _fold(s):
    return unicodedata.normalize('NFKC', str(s)).casefold()


def _state_of(x):
    """A session's state as the list shows it (sessions.ts)."""
    if x.get('archived_at'):
        return 'archived'
    return 'launch_failed' if x['state'] == 'OPEN' and x.get('launch_error') else x['state'].lower()


def _named(app, path, key, field):
    """{id: name} of a list; empty when it could not be read."""
    return {r['id']: str(r.get(field)) for r in _rows(app.read(path)['data'], key) or ()}


def _find_sessions(got, f, projects, missions):
    q = _fold(f.get('q', ''))
    return [x for x in got
            if all(f.get(k) in (None, '', v) for k, v in (
                ('project', x.get('project_id') or 'none'), ('tool', x['harness_id']),
                ('account', x.get('account_id') or 'none'), ('state', _state_of(x))))
            and (not q or any(q in _fold(t) for t in (
                x.get('title'), projects.get(x.get('project_id')),
                missions.get(x.get('mission_id'))) if t))]


#: what the account's answer says when it holds no list (Control.tsx OUTSIDE_WHY)
OUTSIDE_WHY = {'unsupported': 'Archeus cannot list the conversations of this account’s tool.',
               'no_folder': 'This account’s folder is not on this computer.',
               'unreadable': 'This account’s folder could not be read.'}


def outside_sessions(app, doc):
    """Conversations started outside Archeus: choose an account, then add one."""
    if not app.can('control'):
        return
    accounts = _rows(app.read(endpoints.list_accounts())['data'], 'accounts') or []
    chosen = app.ui.get('outside')

    def choose(_key, v):
        typed = {k: (x or '').strip() for k, x in v.items()}
        a = next((a for a in accounts
                  if typed.get('account') in (a.get('label'), a.get('id'))), None)
        if a is None:
            raise CoreError(400, 'invalid_request', {'why': 'No account of that name.'})
        app.ui['outside'] = {'account': a['id'], 'folder': typed.get('folder'),
                             'q': typed.get('q'),
                             'deleted': _fold(typed.get('deleted', '')) == 'yes', 'offset': 0}
        app.cursor = 0

    doc.act('O', 'Conversations started outside Archeus', 'control', choose, fields=[
        ('account', 'Account (%s)' % ', '.join(str(a.get('label')) for a in accounts), True),
        ('folder', 'Folder contains (empty: any)', False),
        ('q', 'Title contains (empty: any)', False),
        ('deleted', 'Show the ones deleted in Archeus? (yes, or empty)', False)],
        disabled=None if accounts else
        'No account is registered. Add one in Resources (A), then come back.',
        ident='sessions:outside', sent='Listed.')
    if not chosen:
        return
    doc.h('Conversations started outside Archeus')
    doc.hint('Adding one makes it a session here. It starts nothing and changes nothing in '
             'the account’s folder. Z closes this list.')
    doc.act('Z', 'Close the list', 'observe', lambda k, v: app.ui.pop('outside', None),
            ident='sessions:outside:close', sent='Closed.')
    path = endpoints.outside_conversations(
        chosen['account'], folder=chosen['folder'] or None, q=chosen['q'] or None,
        offset=chosen['offset'] or None, deleted=chosen['deleted'] or None)
    got = doc.load(path, 'the conversations')
    if got is None:
        return
    if got['status'] != 'ok':
        doc.empty(OUTSIDE_WHY[got['status']])
        return
    harness = next((a.get('harness_id') for a in accounts if a['id'] == chosen['account']), None)
    if got['cut']:
        doc.hint('There are too many to look through at once, so this list is not complete.')
    if got['links']:
        doc.hint('%d linked files or folders were not followed.' % got['links'])
    if got['deleted'] and not chosen['deleted']:
        doc.hint('%d more were deleted in Archeus and are not listed. Ask for them with O.'
                 % got['deleted'])
    if not got['conversations']:
        doc.empty('None found.' if got['next_offset'] is None else 'None on this page.')
    for c in got['conversations']:
        def add(key, _v, c=c):
            return app.core.post(endpoints.create_session(), {
                'harness_id': harness, 'account_id': chosen['account'],
                'provider_session_ref': c['ref'], 'project_id': c['project_id'],
                'idempotency_key': key})
        held = c['held_by']
        doc.add('  ' + T(app, c['title'] or '(no title)', bold=True) + '  '
                + T(app, c['project'] or 'no project', 'text-2') + '  '
                + T(app, 'used ' + ago(app, c['last_used']), 'text-2'),
                acts=[] if held is not None else [
                    Act('A', 'Add to Archeus', 'control', add,
                        done=lambda out, _v: app.open('session', out['id']),
                        reread=[path, endpoints.list_sessions()], ident='outside:add:' + c['ref'])])
        doc.add('    ' + T(app, c['folder'], 'text-2'))
        if c['folder_gone']:
            doc.hint('Its folder is no longer there: it can be added, not resumed.', indent=4)
        if c['folder_unchecked']:
            doc.hint('Its folder is on a network drive or behind a link to one, so it was not '
                     'checked.', indent=4)
        if held is not None:
            doc.hint('Already in Archeus under the account “%s”.' % held, indent=4)
    if got['next_offset'] is not None:
        doc.act('J', 'Next page', 'observe',
                lambda k, v: app.ui.__setitem__('outside', dict(chosen,
                                                               offset=got['next_offset'])),
                ident='sessions:outside:next', sent='The next page.')


def sessions(app, doc):
    doc.h('Sessions' + fresh(app, endpoints.list_sessions()))
    doc.hint('A session is one provider conversation on one harness and account. It is not a '
             'mission: a mission may continue across several sessions and harnesses.')
    new_session(app, doc)
    with guarded(app, doc, 'the conversations started outside Archeus'):
        outside_sessions(app, doc)
    sl = doc.load(endpoints.list_sessions(), 'the sessions')
    if sl is None:
        return
    if not sl['sessions']:
        doc.empty('No session is known to Archeus yet.')
        return
    projects = _named(app, endpoints.list_projects(), 'projects', 'name')
    missions = _named(app, endpoints.list_missions(), 'missions', 'title')
    accounts = _named(app, endpoints.list_accounts(), 'accounts', 'label')
    f = app.ui.get('sessions', {})
    if any((app.cache.get(p) or {}).get('data') is None
           for p in (endpoints.list_projects(), endpoints.list_missions())):
        doc.hint('Project or mission names could not be read, so a search may miss them.')
    if (app.cache.get(endpoints.list_accounts()) or {}).get('data') is None:
        doc.hint('Account names could not be read, so a filter by account may miss them.')

    def find(_key, v):
        typed = {k: (x or '').strip() for k, x in v.items()}

        def ident(word, names):
            return next((i for i, n in names.items() if _fold(word) in (_fold(n), _fold(i))), word)
        state = _fold(typed.get('state', ''))
        got = {'q': typed.get('q'), 'tool': typed.get('tool'),
               'project': ident(typed.get('project', ''), dict(projects, none='no project')),
               'account': ident(typed.get('account', ''), dict(accounts, none='none')),
               'state': next((k for k, w in SESSION_STATES.items()
                              if state in (k, _fold(w))), state)}
        app.ui['sessions'] = {k: x for k, x in got.items() if x}
        app.ui.pop('sessions_shown', None)
        app.cursor = 0

    doc.act('F', 'Find', 'observe', find, fields=[
        ('q', 'Search title, project and mission (empty fields: any)', False),
        ('project', 'Project (name, or none)', False), ('tool', 'Tool', False),
        ('account', 'Account (name, or none for the tool’s own)', False),
        ('state', 'State (%s)' % ', '.join(SESSION_STATES.values()), False)],
        ident='sessions:find', sent='Filtered.')
    def clear(_key, _v):
        app.ui.pop('sessions_shown', None)
        app.ui.pop('sessions', None)

    if f:
        doc.act('X', 'Clear filters', 'observe', clear,
                ident='sessions:clear', sent='Filters cleared.')
    found = _find_sessions(sl['sessions'], f, projects, missions)
    doc.add('  ' + T(app, '%d of %d' % (len(found), len(sl['sessions'])), 'text-2'))
    words = {'q': lambda v: 'search “%s”' % v,
             'project': lambda v: 'project ' + ('no project' if v == 'none'
                                                else projects.get(v, v)),
             'tool': lambda v: 'tool ' + v,
             'account': lambda v: 'account ' + ('the tool’s own' if v == 'none'
                                                else accounts.get(v, v)),
             'state': lambda v: 'state ' + SESSION_STATES.get(v, v)}
    on = ', '.join(words[k](f[k]) for k in words if k in f)
    if f:
        doc.hint(clean_title('Filters: %s. X clears them.' % on))
    if not found:
        doc.empty(clean_title('No session matches %s.' % on))

    def row(x):
        pid = x.get('project_id')
        aid = x.get('account_id')
        doc.add('  ' + session_badge(app, x) + '  '
                + T(app, x.get('title') or x['id']) + '  '
                + T(app, projects.get(pid, pid) if pid else 'no project', 'text-2') + '  '
                + T(app, x['mode'], 'text-2') + '  '
                + T(app, 'used ' + ago(app, x.get('last_active_at')), 'text-2') + '  '
                + resources(app, dict(x, account_id=accounts.get(aid, aid))),
                target=open_('session', x['id']))

    ordered = sorted(found, key=lambda x: bool(x.get('archived_at')))
    shown = app.ui.get('sessions_shown', SESSIONS_PAGE)
    heading = False
    for x in ordered[:shown]:
        if x.get('archived_at') and not heading:
            doc.h('Archived')
            heading = True
        row(x)
    if len(ordered) > shown:
        doc.act('M', 'Show more', 'observe',
                lambda k, v: app.ui.__setitem__('sessions_shown', shown + SESSIONS_PAGE),
                ident='sessions:more', sent='More shown.')


def pairing_left(code):
    """Whole seconds left on a shown pairing code, from its monotonic deadline; None when
    Core sent no expires_in (the code is then shown with no countdown)."""
    if code.get('deadline') is None:
        return None
    return max(0, math.ceil(code['deadline'] - time.monotonic()))


def devices(app, doc):
    doc.h('Clients' + fresh(app, endpoints.list_devices()))
    doc.hint('A client is one registered installation of an Archeus app. “Connected” means an '
             'event stream is open — not that someone is using it. The platform is what the '
             'client declared.')
    dl = doc.load(endpoints.list_devices(), 'the clients')
    me = ((app.read(endpoints.sync())['data'] or {}).get('client') or {})
    if dl is not None:
        groups = {}
        # a client row Core's schema marks required, missing, is skipped and counted
        shown = [x for x in dl['devices'] if isinstance(x.get('presence'), dict)
                 and 'state' in x['presence'] and 'connections' in x['presence']]
        if len(shown) < len(dl['devices']):
            import logging
            logging.getLogger(__name__).warning(
                'client rows skipped: %s', [x.get('id') for x in dl['devices'] if x not in shown])
            doc.hint('%d rows could not be shown' % (len(dl['devices']) - len(shown)))
        for x in shown:
            groups.setdefault(x.get('host_label') or 'unlabelled', []).append(x)
        for label, ds in groups.items():
            doc.add('  ' + T(app, label, bold=True))
            for x in ds:
                acts = []
                if x['state'] == 'ACTIVE':
                    def done(out, values, x=x):
                        if x['id'] == me.get('id'):
                            app.signal('self_revoked')
                    acts.append(Act(
                        'V', 'Revoke', 'admin',
                        lambda k, v, did=x['id']: app.core.post(endpoints.revoke_device(did),
                                                                {'idempotency_key': k}),
                        confirm='This client loses access at once and its open streams close. '
                                'It cannot be undone: the client must be paired again.',
                        reread=[endpoints.list_devices()], done=done, ident='revoke:' + x['id']))
                pres = x['presence']
                doc.add('    ' + T(app, x['name'], bold=True)
                        + ('  ' + app.st.paint('this client', 'state.active')
                           if x['id'] == me.get('id') else '')
                        + app.st.paint(' · ') + T(app, x['client_type'])
                        + app.st.paint(' · platform ') + T(app, x['platform'])
                        + app.st.paint(' (declared) · ')
                        + app.st.paint('paired' if x['origin'] == 'paired'
                                       else 'on this computer'), acts=acts)
                doc.add('      ' + app.st.badge('device', x['state']) + app.st.paint(' · ')
                        + T(app, P.presence_label(pres))
                        + (app.st.paint(' · last seen ') + T(app, ago(app, pres['last_seen_at']))
                           if pres.get('last_seen_at') else '')
                        + app.st.paint(' · scopes ') + T(app, ', '.join(x['scopes']))
                        + app.st.paint(' · step-up ') + T(app, x['capabilities']['step_up'])
                        + (app.st.paint(' · expires ') + T(app, x['expires_at'][:10])
                           if x.get('expires_at') else ''))
                if x['origin'] == 'paired' and 'admin' in x['scopes']:
                    doc.add('      ' + app.st.paint('has admin rights', 'state.attention'))
    if me.get('origin') != 'local':
        doc.hint('Pairing a new client starts on the computer running Archeus.')
        return
    doc.h('Pair a client')
    code = app.ui.get('pairing')
    admin = app.ui.get('pair_admin', False)

    def tick(_key, _values):
        app.ui['pair_admin'] = not admin
    doc.acts.append(Act('G', 'Untick admin rights' if admin else 'Tick admin rights', 'admin', tick,
                        sent='Unticked.' if admin else 'Ticked: read what it allows.'))
    doc.add('  ' + app.st.paint('[x]' if admin else '[ ]') + ' Give this device admin rights (G)')
    if admin:
        doc.hint(P.ADMIN_WARNING)

    def keep(out, values):
        app.ui.pop('pair_admin', None)
        secs = out.get('expires_in')
        deadline = time.monotonic() + secs if isinstance(secs, (int, float)) else None
        app.ui['pairing'] = dict(out, deadline=deadline)
    doc.act('P', 'Start pairing', 'admin',
            lambda k, v: app.core.post(endpoints.pair_start(), dict(
                {'name': v.get('name') or None, 'host_label': v.get('label') or None},
                **({'scopes': ['observe', 'control', 'approve', 'admin']} if admin else {}))),
            fields=[('name', 'Name (what the new client is called here)', False),
                    ('label', 'Host label (your name for the machine or phone it runs on)',
                     False)],
            done=keep, sent='A pairing code was made.',
            disabled=('A code is shown: Esc clears it before a new one is made.'
                      if code else None))
    if code:
        left = pairing_left(code)
        if left == 0:
            app.ui.pop('pairing', None)
            doc.empty('[P] makes a code that works once, for two minutes.')
            return
        scopes = ', '.join(code['scopes']) if code.get('scopes') else ''
        head = ('Valid for %d s, once.' % left) if left is not None else 'Single use.'
        doc.add('  ' + app.st.paint(head + (' Scopes: ' if scopes else ''))
                + (T(app, scopes) if scopes else ''))
        if 'admin' in (code.get('scopes') or ()):
            doc.hint('This code gives admin rights to the device that uses it.')
        if code.get('code') and code['code'] not in (code.get('url') or ''):
            doc.add('  ' + app.st.paint('Code: ') + T(app, code['code'], bold=True))
        if code.get('url'):
            doc.add('  ' + T(app, code['url'], bold=True))
            doc.hint('The terminal shows no QR code: open this link on the new client.')
        else:
            doc.hint('No remote host is configured, so a phone cannot reach this computer yet: '
                     'start Core with archeus core --remote-host <name> behind an HTTPS tunnel.')
    else:
        doc.empty('[P] makes a code that works once, for two minutes.')


def appearance(app, doc):
    # ADR-0044 §6: the terminal keeps its own theme and reads no app preference
    doc.h('Theme')
    doc.add('  ' + app.st.paint(app.st.theme.capitalize(), 'text', True)
            + app.st.paint(" — this terminal's own: archeus tui --light, or ARCHEUS_TUI_THEME"
                           ' (dark, light). The app chooses its own.', 'text-2'))
    doc.h('Motion')
    doc.hint('Nothing in the terminal moves: a change is shown when it is read.')


def about(app, doc):
    doc.h('This Core')
    h = doc.load(endpoints.health(), "Core's health")
    if h is not None:
        doc.kv([('Version', T(app, h['core']['version'])),
                ('Schema', T(app, str(h['core']['schema']))),
                ('Started', T(app, ago(app, h['core']['started_at']))),
                ('Engine', T(app, '%s (%s parked)' % (h['engine']['state'],
                                                      h['engine']['parked']))),
                ('Workers', T(app, 'world %s · knowledge %s · intent %s · plan %s · policy %s' % (
                    h['world']['state'], h['knowledge']['state'], h['intent']['state'],
                    h['plan']['state'], h['policy']['state'])))])
    _versions(app, doc)
    _disk(app, doc)
    doc.h('This client')
    s = doc.load(endpoints.sync(), 'this client')
    if s is not None:
        doc.kv([('Registered as', T(app, '%s (%s)' % (s['client']['name'],
                                                      s['client']['origin']))),
                ('Scopes', T(app, ', '.join(s['client']['scopes']))),
                ('Core instance', T(app, s['core']['instance'])),
                ('Events kept', T(app, '%s – %s' % (s['floor_seq'], s['head_seq'])))])
    doc.h('Emergency stop')
    doc.add('  ' + app.st.paint('Stops every running execution now and refuses new work until '
                                'you re-arm.'))
    doc.act('E', 'Emergency stop', 'control',
            lambda k, v: app.core.post(endpoints.estop(), {'idempotency_key': k}),
            confirm='Every running execution is killed now and Archeus refuses new work until '
                    'you re-arm it. Missions are not lost; they wait.', reread=[endpoints.health()])
    doc.act('R', 'Re-arm', 'control', lambda k, v: app.core.post(endpoints.rearm(),
                                                                  {'idempotency_key': k}),
            reread=[endpoints.health()])


def _versions(app, doc):
    """P22-42: Core words the status; nothing is checked until asked."""
    doc.h('Installed tools and updates' + fresh(app, endpoints.list_updates()))
    u = doc.load(endpoints.list_updates(), 'the versions')
    if u is not None:
        for x in u['tools']:
            doc.add('  ' + T(app, x['name'], bold=True) + '  ' + app.st.paint('installed ', 'text-2')
                    + T(app, x['installed'] or '—') + app.st.paint(' · newest known ', 'text-2')
                    + T(app, x['newest'] or '—')
                    + app.st.paint(' · checked %s' % ago(app, x['checked_at'])
                                   if x['checked_at'] else '', 'text-2'))
            doc.add('    ' + T(app, x['status']))
            if x['command']:
                doc.add('    ' + app.st.paint('update with ', 'text-2') + T(app, x['command']))
        if u['checking']:
            doc.add('  ' + app.st.paint('A check is still running.', 'text-2'))
    a = _check_updates(app)
    doc.act(a['key'], a['label'], a['scope'], a['run'], reread=a['reread'])


def _size(n):
    for unit in ('B', 'KB', 'MB'):
        if n < 1024:
            return '%d %s' % (n, unit) if unit == 'B' else '%.1f %s' % (n, unit)
        n /= 1024
    return '%.1f GB' % n


def _files(n):
    return '%d %s' % (n, 'file' if n == 1 else 'files')


def _disk(app, doc):
    """P22-43: nothing is looked at or removed until asked; old conversations are
    left out of a removal until they are included."""
    doc.h('Disk clean-up')
    p, done = app.ui.get('disk'), app.ui.get('disk_done')
    chats = app.ui.get('disk_conversations', False)
    dim = lambda s: app.st.paint(s, 'text-2')
    if done:
        doc.add('  Removed %s (%s). %d kept because they changed or are in use, %d could '
                'not be removed.' % (_files(done['removed']), _size(done['bytes']), done['kept'],
                                     done['failed']))
        if done['stopped']:
            doc.add('  The removal stopped before the end. Look again for what is left.')
        for x in done['skipped']:
            doc.add('  ' + T(app, x['account'], bold=True) + ' skipped: ' + T(app, x['why']))
    ready, wait = p is not None, app.ui.get('disk_wait')
    if wait:
        doc.add('  ' + dim('A removal is running: [L] again in a moment says what it did.'
                           if wait == 'removing' else 'Still looking: [L] again in a moment.'))
    elif p is None and not done:
        doc.hint('[L] looks for what Claude Code leaves behind. Looking removes nothing.')
    if ready:
        for a in p['accounts']:
            if a['skipped']:
                doc.add('  ' + T(app, a['account'], bold=True))
                doc.add('    Skipped: ' + T(app, a['skipped']))
                continue
            doc.add('  ' + T(app, a['account'], bold=True) + dim(
                '  older than %d days (%s)' % (a['days'], 'your Claude Code setting'
                                               if a['days_from'] == 'settings'
                                               else 'the Claude Code default')))
            for s in a['linked']:
                doc.add('    ' + T(app, s) + ' skipped: linked folder')
            for s in a['caches']:
                doc.add('    ' + T(app, s['store'])
                        + dim('  %s, %s' % (_files(s['files']), _size(s['bytes']))))
            if not (a['caches'] or a['conversations'] or a['linked']):
                doc.add('    ' + dim('Nothing to remove.'))
            if a['conversations']:
                doc.add('    Old conversations (%s):' % ('selected' if chats else 'not selected'))
                for c in a['conversations']:
                    doc.add('      %s  ' % c['date'] + T(app, c['project'])
                            + dim('  ' + _size(c['bytes'])))

    if app.ui.get('disk_removing') and ready:
        doc.add('  ' + dim('Still removing: [X] again in a moment says what happened.'))

    def looked(out, _values):
        # a list and an outcome on screen stay until there is a new list to show
        app.ui['disk_wait'] = None if out['state'] == 'ready' else out['state']
        if out['state'] != 'ready':
            return
        app.ui.pop('disk_removing', None)
        app.ui.pop('disk_conversations', None)
        app.ui['disk'], app.ui['disk_done'] = out, out['removal']

    doc.act('L', 'Look for leftovers', 'control',
            lambda k, v: app.core.post(endpoints.preview_disk_cleanup(), {}), done=looked,
            sent='Asked. Looking removes nothing.')
    if not ready:
        return
    old = p['conversations']
    if old['files']:
        doc.act('O', 'Leave old conversations out' if chats else
                'Include old conversations (%d, %s)' % (old['files'], _size(old['bytes'])),
                'control', lambda k, v: None,
                done=lambda _o, _v: app.ui.update(disk_conversations=not chats),
                sent='Selection changed.', ident='disk-select')
    groups = ['caches'] + (['conversations'] if chats and old['files'] else [])
    files = sum(p[g]['files'] for g in groups)
    if not files:
        return
    total = '%s (%s)' % (_files(files), _size(sum(p[g]['bytes'] for g in groups)))
    pid = p['preview_id']

    def removed(out, _values):
        if out['state'] == 'done':
            app.ui['disk_done'] = out
            app.ui.pop('disk_removing', None)
            app.ui.pop('disk_wait', None)
            app.ui.pop('disk', None)
        else:
            app.ui['disk_removing'] = True

    doc.act('X', 'Remove ' + total, 'admin', lambda k, v: app.core.post(
        endpoints.apply_disk_cleanup(),
        {'preview_id': pid, 'groups': groups, 'idempotency_key': k}), done=removed,
        confirm='Remove the %s listed here? %sThis cannot be undone.' % (
            total, 'Old conversations among them: %d. They cannot be brought back. '
            % old['files'] if 'conversations' in groups else ''),
        ident='disk:' + pid)


# ── inspectors ───────────────────────────────────────────────────────────────

def inspector(app, doc, kind, id_, tab):
    tabs = INSPECTOR_TABS.get(kind, ['detail'])
    tab = tab if tab in tabs else tabs[0]
    doc.title = clean_title('%s %s' % (kind.replace('_', ' '), id_))    # until its row is read
    fn = {'mission': mission_insp, 'execution': execution_insp, 'session': session_insp,
          'knowledge_item': knowledge_insp}.get(kind)
    if kind == 'approval':
        doc.title = 'Approval'
        return approval_card(app, doc, id_)
    if fn is None and kind not in ROW_PATH:
        doc.title = kind.replace('_', ' ') + ' ' + id_
        doc.empty('This client has no view of a %s yet.' % kind.replace('_', ' '))
        return
    head = len(doc.lines)
    (fn or row_insp)(app, doc, kind, id_, tab)
    if len(tabs) > 1:
        doc.lines.insert(head, {'text': '  ' + '  '.join(
            app.st.paint('[%s] %s' % (TABS[t]['key'], TABS[t]['label']),
                         'text' if t == tab else 'text-2', t == tab) for t in tabs),
            'target': None, 'acts': []})


def _header(app, doc, title, machine, state, path, extra='', badge=None):
    doc.title = clean_title(title)
    doc.add('  ' + (badge or app.st.badge(machine, state)) + ('  ' + extra if extra else '')
            + fresh(app, path))


def mission_insp(app, doc, kind, mid, tab):
    path = endpoints.get_mission(mid)
    m = doc.load(path, 'the mission')
    mp = app.read(endpoints.get_mission_plan(mid))['data']
    if m is None:
        return
    line = P.status_line(dict(m, pending_approval={'kind': 'plan'} if m.get('pending_approval_id')
                              else None, tasks=((mp or {}).get('plan') or {}).get('tasks')))
    _header(app, doc, m['title'], 'mission', m['state'], path, T(app, line, 'text-2'))
    if m.get('project_id'):
        doc.add('  ' + app.st.paint('project', 'text'), target=go(view='world',
                                                                   project=m['project_id']))
    reread, v = reread_mission(mid), {'expected_version': m['version']}
    if P.offers('mission', m['state'], 'pause'):
        doc.act('P', 'Pause', 'control', lambda k, _v: app.core.post(
            endpoints.pause_mission(mid), dict(v, idempotency_key=k)), reread=reread, ident='pause:' + mid)
    if P.offers('mission', m['state'], 'resume', 'unblock'):
        doc.act('R', 'Resume', 'control', lambda k, _v: app.core.post(
            endpoints.resume_mission(mid), dict(v, idempotency_key=k)), reread=reread, ident='resume:' + mid)
    if m['state'] in ('EXECUTING', 'PAUSED'):
        doc.act('S', 'Stop', 'control', lambda k, _v: app.core.post(
            endpoints.stop_mission(mid), {'idempotency_key': k}), reread=reread, ident='stop:' + mid,
            confirm=P.stop_confirm(m['state']))
    if P.offers('mission', m['state'], 'cancel', 'reject'):    # reject: a plan that waits
        def asked(out, v):
            app.route, app.cursor = dict(app.route, tab='now'), 0
        doc.act('K', 'Cancel mission…', 'control', lambda k, _v: app.core.post(
            endpoints.post_message(mid), {'text': '/cancel', 'idempotency_key': k}),
            done=asked, reread=[endpoints.list_messages(mid)], ident='ask-cancel:' + mid,
            sent='Asked — confirm on the card below when it appears.')
    {'outcome': outcome, 'plan': plan_tab, 'now': now_tab, 'evidence': evidence, 'why': why,
     'timeline': timeline, 'trace': trace,
     'relations': lambda app, doc, m, _mp: relations(app, doc, 'mission', m['id'])}[tab](
        app, doc, m, mp)


def outcome(app, doc, m, mp):
    doc.h('Objective')
    doc.para(m['objective'])
    doc.h('Success criteria')
    crit = m.get('success_criteria') or []
    if not crit:
        doc.empty('No success criteria recorded yet.')
    for c in crit:
        doc.add('  ' + T(app, c['text']) + '  ' + T(app, c['check'], 'text-2')
                + ('  ' + app.st.paint('inferred', 'state.thinking')
                   if c.get('origin') == 'inferred' else ''))
    reqs = m.get('requirements') or []
    if reqs:
        doc.h('Requirements')
        for r in reqs:
            doc.add('  ' + T(app, r['text']) + ('  ' + app.st.paint('inferred', 'state.thinking')
                                                if r.get('origin') == 'inferred' else ''))
    doc.h('Scope and control')
    prefs = m.get('resource_preferences') or {}
    choices = _startable(app, m)
    source = prefs.get('from_session')
    names = {s['id']: _session_name(s) for s in choices}
    # the session setting has its own line
    others = {k: v for k, v in prefs.items()
              if k not in ('from_project', 'session_policy', 'from_session')}
    doc.kv([('Origin', T(app, str(m.get('origin') or '—'))),
            ('Autonomy profile', T(app, str(m.get('autonomy_profile') or 'the user default'))),
            ('Replans allowed', T(app, str(m.get('max_replans', '—')))),
            ('Workers at once', T(app, str(prefs.get('max_parallel') or 3))),
            ('Session', T(app, 'starts from %s' % names.get(source, source)) if source
             else 'always a new one' if prefs.get('session_policy') == 'new'
             else 'Archeus decides'),
            ('Mission branch', T(app, str(m.get('integration_branch') or '—'))),
            ('Resource preferences', T(app, json.dumps(others) + from_project(prefs))
             if others else app.st.paint('none'))])
    doc.hint('These are preferences. Archeus still checks capability, policy, health '
             'and allocation, and records why it chose what it chose.')
    if choices:
        doc.hint('Sessions this mission can start from:')
        for s in choices[:20]:
            doc.add('  ' + T(app, '%s  %s' % (s['id'], _session_name(s))))

    def lst(s):
        s = (s or '').strip()
        return [x.strip() for x in s.split(',') if x.strip()]

    def whole(s):
        s = (s or '').strip()
        return int(s) if s.isdecimal() else s or None      # Core refuses what is no number
    def session(v):
        typed = (v.get('session_policy') or '').strip()
        if typed.startswith('ses_'):
            return {'session_policy': 'from_session', 'from_session': typed}
        if not typed and source:
            return {'session_policy': 'from_session', 'from_session': source}
        return {'session_policy': typed or None}

    doc.act('F', 'Set routing preferences', 'admin',
            lambda k, v: app.core.post(endpoints.set_mission_resources(m['id']), {
                'idempotency_key': k,
                'preferred_harnesses': lst(v.get('preferred_harnesses')),
                'forbidden_harnesses': lst(v.get('forbidden_harnesses')),
                'preferred_accounts': lst(v.get('preferred_accounts')),
                'forbidden_accounts': lst(v.get('forbidden_accounts')),
                'max_cost_band': (v.get('max_cost_band') or '').strip() or None,
                'max_parallel': whole(v.get('max_parallel')),
                **session(v)}),
            fields=[('preferred_harnesses', 'Preferred harnesses (comma-separated ids)', False),
                    ('forbidden_harnesses', 'Forbidden harnesses (comma-separated ids)', False),
                    ('preferred_accounts', 'Preferred accounts (comma-separated ids)', False),
                    ('forbidden_accounts', 'Forbidden accounts (comma-separated ids)', False),
                    ('max_cost_band', 'Cost ceiling: low, medium or high (empty: none)',
                     False),
                    ('max_parallel', 'Workers at once, 1 to 10 (empty: 3)', False),
                    ('session_policy', 'Session: auto, new, or the id (ses_…) of one to '
                     'start from (empty: auto, or the session chosen)', False)],
            reread=[endpoints.get_mission(m['id'])], ident='prefs:' + m['id'])


def _cancel_task(app, t):
    def run(key, v):
        body = {'idempotency_key': key, 'expected_version': t.get('version')}
        if v.get('step_up'):
            body['step_up'] = v['step_up']
        return app.core.post(endpoints.cancel_task(t['id']), body)
    return run


def plan_tab(app, doc, m, mp):
    if mp is None:
        doc.load(endpoints.get_mission_plan(m['id']), 'the plan')
        return
    p = mp.get('plan')
    if not p:
        doc.empty('No plan yet: the mission is still being understood or planned.')
        return
    by_key = {t['key']: t for t in p['tasks']}
    # a task's cancel needs the step-up PIN from a paired client, as the mission's (Q139)
    sync = app.read(endpoints.sync())['data'] or {}
    capability = ((sync.get('client') or {}).get('capabilities') or {}).get('step_up')
    pin = [('step_up', 'This client’s PIN (step-up)', True)] if capability == 'pin' else []
    cannot = (None if capability in ('local', 'pin')
              else 'This client has no PIN: it cannot satisfy a step-up.')
    reread = [endpoints.get_mission_plan(m['id']), endpoints.list_approvals(),
              endpoints.attention_items()] + reread_mission(m['id'])
    doc.h('Plan v%s' % p['plan_version'])
    facts = [app.st.badge('plan', p['state'])]
    if p.get('estimated_cost'):
        facts.append(T(app, 'cost band: ' + p['estimated_cost'], 'text-2'))
    facts.append(app.st.paint('in force' if p.get('in_force') else 'not in force', 'text-2'))
    if p.get('edited_by'):                  # P19 S2: the TUI shows an edit, never makes one
        facts.append(app.st.paint('edited by a person', 'text-2'))
    if not p.get('current'):
        facts.append(app.st.paint('planned from context that has changed: ', 'state.attention')
                     + T(app, p.get('current_why'), 'state.attention'))
    doc.add('  ' + '  '.join(facts))
    if isinstance(p.get('summary'), str):
        doc.add('  ' + app.st.paint('Summary (planner, model-written): ', 'text-2')
                + T(app, p['summary']))
    for i, wave in enumerate(p['waves']):
        doc.add('  ' + app.st.paint('Step %d%s' % (i + 1, ' · %d in parallel' % len(wave)
                                                   if len(wave) > 1 else ''), 'text-2'))
        for k in wave:
            t = by_key.get(k)
            if t is None:
                continue
            after = [d for d in t.get('depends_on') or () if d in by_key]
            said = P.task_cancel(m.get('state'), p.get('in_force'), p['tasks'], k)
            closed = (t['state'] in ('SUCCEEDED', 'FAILED', 'SKIPPED', 'CANCELLED')
                      or not p.get('in_force') or m.get('state') in ENDED_MISSION)
            acts = [] if closed else [
                Act('X', 'Cancel task', 'control', _cancel_task(app, t),
                    reread=reread, disabled=said['why'] or cannot, fields=pin,
                    confirm=clean_title(said['confirm']), ident='cancel:' + t['id'])]
            doc.add('    ' + app.st.badge('task', t['state']) + '  ' + T(app, t['key'])
                    + '  ' + T(app, t['title']) + '  ' + T(app, t['kind'], 'text-2')
                    + (app.st.paint('  after ', 'text-2') + T(app, ', '.join(after), 'text-2')
                       if after else '')
                    + (app.st.paint('  merge: ', 'text-2')
                       + T(app, t['integration_state'].lower(), 'text-2')
                       if t.get('integration_state') else ''), acts=acts)
    ser = p.get('serialised') or []
    if ser:
        doc.hint('Added by Core so tasks that may touch the same files run one after the '
                 'other: ' + ', '.join('%s → %s' % (s['after'], s['task']) for s in ser))
    doc.h('Versions')
    for v in reversed(mp['versions']):
        inactive = v['state'] in ('SUPERSEDED', 'REJECTED')
        old = next((x['plan_version'] for x in mp['versions']
                    if x['id'] == v.get('supersedes_plan_id')), '?')
        doc.add('  ' + T(app, 'v%s' % v['plan_version'], 'text-2' if inactive else 'text')
                + '  ' + app.st.badge('plan', v['state'])
                + (T(app, '  replaces v%s' % old, 'text-2') if v.get('supersedes_plan_id')
                   else '')
                + (app.st.paint('  in force', 'text-2') if v['id'] == p['id'] and p.get('in_force')
                   else ''), target=open_('plan', v['id']))


def now_tab(app, doc, m, mp):
    conversation(app, doc, m['id'], "This mission's conversation")
    doc.add()
    tasks = ((mp or {}).get('plan') or {}).get('tasks') or []
    live = [t for t in tasks if t['state'] in ('ROUTING', 'RUNNING', 'AWAITING_APPROVAL',
                                               'VERIFYING', 'PAUSED', 'BLOCKED')]
    shown = live or tasks
    if not shown:
        doc.empty('Nothing is running: there is no plan in force yet.')
        return
    if not live:
        doc.hint('Nothing is running now. Every task of the plan in force:')
    for t in shown:
        doc.h(t['key'] + ' · ' + clean_title(t['title']))
        doc.add('  ' + app.st.badge('task', t['state']))
        xl = doc.load(endpoints.list_task_executions(t['id']), 'the executions')
        if xl is None:
            continue
        if not xl['executions']:
            doc.empty('No attempt yet.')
        for e in reversed(xl['executions']):
            execution_row(app, doc, e)


def execution_row(app, doc, e):
    bits = ['  ' + T(app, 'attempt %s' % e['attempt'], 'text'),
            app.st.badge('execution', e['state']), resources(app, e)]
    if e.get('handoff_from'):
        bits.append(app.st.paint('continues an earlier execution (hand-off)', 'text-2'))
    if e.get('stop_reason') or e.get('exit_reason'):
        bits.append(T(app, str(e.get('stop_reason') or e.get('exit_reason')), 'text-2'))
    doc.add('  '.join(bits), target=open_('execution', e['id']))


def evidence(app, doc, m, mp):
    current = ((mp or {}).get('plan') or {}).get('id')
    doc.h('Verification')
    vl = doc.load(endpoints.list_verifications(m['id']), 'the verifications')
    if vl is not None:
        if not vl['verifications']:
            doc.empty('Nothing has been verified yet.')
        for x in vl['verifications']:
            what = ('criterion ' + str(x.get('criterion') or '')) if x['subject']['kind'] == \
                'mission' else 'task check'
            doc.add('  ' + app.st.badge('verification', x['state']) + '  ' + T(app, what) + '  '
                    + T(app, x['verifier'], 'text-2')
                    + (T(app, ' at ' + str(x['revision'])[:10], 'text-2') if x.get('revision')
                       else ''), target=open_('verification', x['id']))
            for c in x['checks']:
                mark = {'pass': '✓', 'fail': '✕', 'skip': '-'}.get(c['result'], '!')
                doc.add('      ' + app.st.paint(mark) + ' ' + T(app, c['name']) + ' — '
                        + T(app, c['result'])
                        + (T(app, ' (exit %s)' % c['exit_code']) if c.get('exit_code') is not None
                           else ''))
    doc.h('Review')
    rl = doc.load(endpoints.list_reviews(m['id']), 'the reviews')
    if rl is not None:
        if not rl['reviews']:
            doc.empty('No review yet.')
        for x in rl['reviews']:
            doc.add('  ' + app.st.badge('review', x['state']) + '  ' + T(app, x['reviewer'])
                    + app.st.paint(' · verdict ') + T(app, x.get('verdict') or '—'))
            if not x.get('independent'):
                doc.hint('Not an independent review: no other resource was free, or no agent '
                         'had done the work.', indent=4)
            if x.get('requirements_missing'):
                doc.add('    ' + app.st.paint('Missing: ') + T(app, '; '.join(
                    x['requirements_missing'])))
            for d in x.get('dropped') or ():
                doc.add('    ' + app.st.paint('Dropped, not confirmed: ')
                        + T(app, '%s (%s)' % (d['objection'], d['reason'])))
            if m['state'] == 'REVIEWING' and x.get('dropped') \
                    and current in (None, x.get('plan_id')) \
                    and not (x.get('requirements_missing') or x.get('regressions')):
                doc.hint('No objection was confirmed. The decision is yours.', indent=4)
    if m['state'] == 'REVIEWING':
        gone = [t for t in ((mp or {}).get('plan') or {}).get('tasks') or ()
                if t['state'] == 'CANCELLED']
        if gone:
            doc.add('  ' + app.st.paint('Cancelled and not done: ') + T(app, '; '.join(
                '%s · %s' % (t['key'], clean_title(t['title'])) for t in gone) + '.'))
            doc.hint('Accept the result without them, request changes, or reject.')
        handbacks(app, doc, m, mp)
        doc.hint('Your review is recorded as a review of its own; accepting completes the '
                 'mission.')
        reread, path = reread_mission(m['id']), endpoints.review_mission(m['id'])
        note = [('note', 'Note (optional)', False)]
        for key, label, verdict in (('A', 'Accept result', 'accept'),
                                    ('C', 'Request changes', 'changes_requested'),
                                    ('X', 'Reject', 'reject')):
            doc.act(key, label, 'approve',
                    lambda k, v, verdict=verdict: app.core.post(path, {
                        'verdict': verdict, 'note': v.get('note', ''), 'idempotency_key': k}),
                    fields=note, reread=reread, ident='review:%s:%s' % (m['id'], verdict),
                    confirm={'accept': 'Accept the result: the mission completes. It cannot be '
                                       'undone.',
                             'reject': 'Reject the result. It cannot be undone.'}.get(verdict))


def handbacks(app, doc, m, mp):
    """Q321: an incomplete hand-back holds the accept; here it is waived with a reason."""
    for t in ((mp or {}).get('plan') or {}).get('tasks') or ():
        if not t.get('id'):
            continue
        xl = doc.load(endpoints.list_task_executions(t['id']), 'the executions')
        for e in (xl or {}).get('executions') or ():
            said = P.handback_said(e, '%s · %s' % (t['key'], clean_title(t['title'])))
            if not said:
                continue
            doc.hint(said)
            doc.add('    ' + T(app, 'attempt %s' % e['attempt']), acts=[Act(
                'W', 'Waive the report', 'approve',
                lambda k, v, eid=e['id']: app.core.post(
                    endpoints.waive_execution_handback(eid),
                    {'reason': v['reason'], 'idempotency_key': k}),
                fields=[('reason', 'Why you accept it without the report (recorded)', True)],
                reread=[endpoints.list_task_executions(t['id']), endpoints.list_reviews(m['id'])]
                + reread_mission(m['id']), ident='waive:' + e['id'])])


def why(app, doc, m, mp):
    pdl = app.read(endpoints.list_policy_decisions(mission=m['id']))['data']
    rdl = app.read(endpoints.list_route_decisions(source=m['id']))['data']
    pds = (pdl or {}).get('policy_decisions') or []
    rds = (rdl or {}).get('route_decisions') or []
    last_policy = pds[-1] if pds else None
    # a task's route explains the work; an own call after the end does not
    task_routes = [d for d in rds if (d.get('subject') or {}).get('kind') == 'task']
    last_route = task_routes[-1] if task_routes else None
    reasons = P.explain_state({
        'mission': m,
        'policy': {'decision': last_policy['decision'], 'reason': last_policy['reason']}
        if last_policy else None,
        'route': {'result': last_route.get('result'), 'explanation': last_route.get('explanation'),
                  'unblock_at': last_route.get('unblock_at')} if last_route else None})
    doc.h('Why it is in this state')
    for w in reasons:
        doc.add('  ' + T(app, w['text']) + '  ' + T(app, '(%s)' % w['source'], 'text-2'))
    doc.h('Context used')
    ctx = m.get('context_package')
    if not ctx:
        doc.empty('No context package recorded yet.')
    else:
        doc.add('  ' + app.st.paint('Package ', 'text-2') + T(app, ctx['id'])
                + app.st.paint(' · as of event %s · %s of %s tokens' % (
                    ctx['as_of_seq'], ctx['budget']['used_tokens'],
                    ctx['budget']['limit_tokens']), 'text-2'),
                target=open_('context_package', ctx['id']))
        for it in ctx['items']:
            doc.add('    ' + T(app, str(it['level'])) + '  ' + T(app, it['type']) + '  '
                    + T(app, it['store'], 'text-2') + '  ' + T(app, it['freshness']) + '  '
                    + T(app, it['reason'], 'text-2'), target=open_(it['ref']['kind'],
                                                                   it['ref']['id']))
        if ctx['excluded']:
            doc.add('  ' + app.st.paint('%d excluded' % len(ctx['excluded']), 'text-2'))
            for x in ctx['excluded']:
                doc.add('    ' + T(app, '%s %s (%s): %s' % (x['ref']['kind'], x['ref']['id'],
                                                           x['freshness'], x['reason']),
                                  'text-2'))
        for c in ctx['conflicts']:
            doc.add('  ' + T(app, 'Conflict (%s): %s — preferred %s' % (
                c['kind'], c['reason'], c['preferred']), 'state.attention'))
    doc.h('Policy decisions')
    if pdl is None:
        doc.load(endpoints.list_policy_decisions(mission=m['id']), 'the policy decisions')
    elif not pds:
        doc.empty('No policy decision yet.')
    for d in pds:
        doc.add('  ' + T(app, d['stage']) + app.st.paint(' · ') + T(app, d['decision'], bold=True)
                + (T(app, ' (%s)' % d['outcome']) if d.get('outcome') else '')
                + app.st.paint(' — ') + T(app, d['reason']),
                target=open_('policy_decision', d['id']))
    doc.h('Where the work was routed')
    if rdl is None:
        doc.load(endpoints.list_route_decisions(source=m['id']), 'the route decisions')
    elif not rds:
        doc.empty('Nothing was routed yet.')
    for d in rds:
        doc.add('  ' + T(app, str(d.get('purpose') or (d.get('subject') or {}).get('kind')
                                  or 'route')) + app.st.paint(' · ')
                + T(app, str(d.get('result') or ('selected' if d.get('selected') else 'none')))
                + '  ' + resources(app, d), target=open_('route_decision', d['id']))
        doc.para(d.get('explanation') or '', indent=4, role='text-2')


def _older(pages, nb):
    if nb not in pages:
        pages.append(nb)
        del pages[1:-(TIMELINE_PAGES - 1)]


def timeline(app, doc, m, mp):
    pages = app.ui.setdefault('timeline:' + m['id'], [None])
    nb = None
    for before in pages:
        path = endpoints.mission_timeline(m['id'], limit=50, before=before or None)
        t = doc.load(path, 'the timeline')
        if t is None:
            if before is None:
                return
            pages.remove(before)    # a page that did not load is not kept; [L] asks again
            break
        if not t['events'] and before is None:
            doc.empty('No events yet.')
        for e in t['events']:
            pl = e.get('payload') or {}
            bits = ['  ' + T(app, str(e['seq']), 'text-2'), T(app, e['type']),
                    T(app, e['subject']['kind'])]
            if isinstance(pl.get('reason'), str):
                bits.append(app.st.paint('— ', 'text-2') + T(app, pl['reason'], 'text-2'))
            if isinstance(pl.get('to'), str):
                bits.append(app.st.paint('→ ', 'text-2') + T(app, pl['to'], 'text-2'))
            bits.append(app.st.paint(ago(app, e.get('at')), 'text-2'))
            if e.get('cause_chain'):
                bits.append(app.st.paint('caused by %d earlier event(s)' % len(e['cause_chain']),
                                         'text-2'))
            doc.add(' '.join(bits), target=open_(e['subject']['kind'], e['subject']['id']))
        nb = t.get('next_before')
    if nb:
        doc.act('L', 'Load older events', 'observe',
                lambda k, v: _older(pages, nb), sent='Older events read.',
                ident='older:' + m['id'])


def trace(app, doc, m, mp):
    """P21 slice C (p21-design-gate D3, D14): the mission's events oldest first
    and each attempt's lanes, a call paired with its result. The replay with
    its own clock is the SPA's; here the trace is read as it stands."""
    t = doc.load(endpoints.mission_trace(m['id']), 'the trace')
    if t is None:
        return
    if not t['events']:
        doc.empty('No events yet.')
    if t['truncated']:
        doc.hint('Only the most recent events are shown.')
    for e in t['events']:
        bits = ['  ' + T(app, e['type']), T(app, e['subject']['kind']),
                app.st.paint(ago(app, e.get('at')), 'text-2')]
        if e.get('cause_chain'):
            bits.append(app.st.paint('caused by %d earlier event(s)' % len(e['cause_chain']),
                                     'text-2'))
        doc.add(' '.join(bits), target=open_(e['subject']['kind'], e['subject']['id']))
    if t.get('executions_truncated'):
        doc.hint('Only the most recent attempts are shown.')
    for x in t['executions']:
        b = P.badge('execution', x['state'])
        doc.h('Attempt %s · %s' % (x['attempt'], b['label']))
        if x.get('session'):
            doc.add('  ' + T(app, x['session']['text'], 'text-2'))
        doc.add('  ' + app.st.paint('open the execution', 'text'),
                target=open_('execution', x['id']))
        if not x['available']:
            doc.empty('No output was read for this attempt.')
        for lane in x['lanes']:
            doc.add('  ' + T(app, 'Main conversation' if lane['lane'] == 'main' else
                              'A subagent' if lane['from'] is None else
                              'Subagent of step %d' % (lane['from'] + 1), 'text-2'))
            for st in lane['steps']:
                n = '    %d ' % (st['i'] + 1)
                if st['type'] == 'assistant':
                    doc.add(n + T(app, (st.get('text') or '')[:200]))
                elif st['type'] == 'tool':
                    doc.add(n + T(app, st.get('name') or '?') + ' ' + app.st.paint(
                        'no result yet' if 'result' not in st else
                        '→ step %d' % (st['result'] + 1), 'text-2'))
                else:
                    doc.add(n + app.st.paint('failed' if st.get('is_error') else 'returned',
                                             'state.blocked' if st.get('is_error') else 'text-2'))
    doc.h('Lessons learned')
    if not t['lessons']:
        doc.empty('None recorded. Lessons are written after a mission ends.')
    for k in t['lessons']:
        doc.add('  ' + ref_label(app, 'knowledge_item', k), target=open_('knowledge_item', k))
    if t['lessons_more']:
        doc.add('  and more')
    doc.hint('%d policy and %d route decisions: the Why tab explains them.'
             % (len(t['policy_decisions']), len(t['route_decisions'])))


def execution_insp(app, doc, kind, eid, tab):
    path = endpoints.get_execution(eid)
    x = doc.load(path, 'the execution')
    if x is None:
        return
    _header(app, doc, 'Execution · attempt %s' % x['attempt'], 'execution', x['state'], path)
    doc.add('  ' + app.st.paint('mission', 'text'), target=open_('mission', x['mission_id'],
                                                                'now'))
    doc.add('  ' + resources(app, x))
    # P20 (ADR-0049): what its settings sources load, and what became of each
    doc.kv([(label, T(app, text)) for label, text in P.inventory_lines(x.get('inventory'))])
    if x['state'] in ('STARTING', 'RUNNING', 'PAUSING', 'HANDING_OFF'):
        doc.act('S', 'Stop', 'control', lambda k, v: app.core.post(
            endpoints.stop_execution(eid), {'idempotency_key': k}), reread=[path], ident='stopx:' + eid,
            confirm='Stop this execution now: its process is killed. The task and mission '
                    'then wait or move on, as Archeus decides.')
    if x['state'] == 'RUNNING':
        doc.act('H', 'Hand off', 'control', lambda k, v: app.core.post(
            endpoints.handoff_execution(eid), {'idempotency_key': k}), reread=[path], ident='handoffx:' + eid)
    if tab == 'output':
        o = doc.load(endpoints.execution_stream(eid), 'the output')
        if o is None:
            return
        if not o['available']:
            doc.empty('No output yet: the process has not started, or its harness is not '
                      'available here.')
            return
        if o.get('truncated') or len(o['events']) > TAIL:
            doc.hint('Showing the last %d events.' % min(TAIL, len(o['events'])))
        for ev in o['events'][-TAIL:]:
            text = ev['text'] if isinstance(ev.get('text'), str) else json.dumps(ev)
            doc.add('  ' + T(app, str(ev.get('type')), 'text-2') + '  ' + T(app, text))
    elif tab == 'checkpoints':
        cl = doc.load(endpoints.list_checkpoints(eid), 'the checkpoints')
        if cl is None:
            return
        if not cl['checkpoints']:
            doc.empty('No checkpoint: one is derived when an execution that ran ends.')
        for k in cl['checkpoints']:
            doc.kv([('Trigger', T(app, k['trigger'])),
                    ('Next action', T(app, k.get('next_action') or '—')),
                    ('Files changed', T(app, ', '.join(k.get('files_changed') or []) or '—')),
                    ('Open problems', T(app, '; '.join(k.get('open_problems') or []) or '—')),
                    ('As of event', T(app, str(k.get('as_of_seq', '—'))))])
            doc.add()
    else:
        relations(app, doc, 'execution', eid)


ONLY_ENTRY = 'Removed this entry only. The conversation stays, because another entry uses it.'


def offering(app, sid, label, path, body):
    """A resume or hand-off that keeps what Core's refusal offers: the asking modes, to
    send the same again in one of them (owner Q502)."""
    def run(k, mode=None):
        sent = dict(body, request_id=k, idempotency_key=k)
        if mode:
            sent['permission_mode'] = mode
        app.ui.pop('offer', None)
        try:
            return app.core.post(path, sent)
        except CoreError as e:
            if (e.detail or {}).get('pick'):
                app.ui['offer'] = (sid, label, path, body, e.detail['pick'])
            raise
    return run


def session_insp(app, doc, kind, sid, tab):
    path = endpoints.get_session(sid)
    x = doc.load(path, 'the session')
    if x is None:
        return
    _header(app, doc, x.get('title') or 'Session', 'session', x['state'], path,
            T(app, x['id']) + app.st.paint(' · ') + T(app, x['mode']),
            badge=session_badge(app, x) if x.get('launch_error') else None)
    doc.add('  ' + resources(app, x))
    tools = tool_modes(app)
    modes = tools.get(x.get('harness_id')) or []
    if modes:
        doc.add('  ' + app.st.paint('Permissions: ')
                + T(app, mode_name(modes, x.get('permission_mode') or 'account')))
    if x.get('launch_error'):
        doc.para(clean_title(launch_problem(x['launch_error'])), role='state.blocked')
    if x.get('deleted_at'):
        doc.hint('This session was deleted. Archeus keeps this record of it for the missions '
                 'that used it.')
        if app.ui.get('only_entry') == sid:
            doc.hint(ONLY_ENTRY)
        return
    session_mission(app, doc, x)
    # the request id is the idempotency key: a retry sends the same body (p17 §8, fyq1548)
    reread = [endpoints.list_sessions()]
    if x.get('delete_error'):
        doc.hint('The last delete did not finish: ' + clean_title(x['delete_error']))
    if x['state'] != 'LOST' and x['mode'] != 'headless':
        resume = endpoints.resume_session(sid)
        doc.act('R', 'Resume', 'control', lambda k, v: offering(
            app, sid, 'Resume', resume, {'deliver_brief': True})(k),
            reread=reread, ident='resumes:' + sid)
        if modes:
            doc.act('P', 'Resume with permissions', 'control', lambda k, v: offering(
                app, sid, 'Resume', resume, {
                    'deliver_brief': True,
                    'permission_mode': mode_id(modes, (v.get('mode') or '').strip()) or None})(k),
                fields=[('mode', 'Permission mode (empty: as before): %s' % mode_list(modes),
                         False)], reread=reread, ident='resumemode:' + sid)
    if x['state'] == 'OPEN':
        doc.act('C', 'Close', 'control', lambda k, v: app.core.post(endpoints.close_session(sid), {
            'idempotency_key': k}), reread=reread, ident='close:' + sid)
    archived = bool(x.get('archived_at'))
    doc.act('A', 'Restore to the list' if archived else 'Archive', 'control',
            lambda k, v: app.core.post(endpoints.archive_session(sid), {
                'archived': not archived, 'idempotency_key': k}),
            reread=reread, ident='archive:%s:%s' % (archived, sid))
    doc.act('N', 'Rename', 'control', lambda k, v: app.core.post(endpoints.rename_session(sid), {
        'title': v.get('title') or None, 'idempotency_key': k}),
        fields=[('title', 'Name (empty goes back to none)', False)],
        reread=reread, ident='rename:' + sid)
    shared = bool(x.get('shared_conversation'))
    goes = ('Only this entry is removed. The conversation stays, because another entry uses it.'
            if shared else
            'Its conversation file on this computer is removed; so is the folder of the same '
            'name (subagents, tool results and anything else in it). Close its terminal first.')

    def deleted(out, _v):
        if out.get('only_entry'):
            app.ui['only_entry'] = sid
    doc.act('D', 'Delete', 'admin', lambda k, v: app.core.post(endpoints.delete_session(sid), {
        'expected_version': x.get('version'), 'only_entry': shared, 'idempotency_key': k}),
        confirm='Delete “%s” (%s)? %s This cannot be undone. Missions and their history stay.'
                % (clean_title(x.get('title') or '%s session' % x.get('harness_id')), x['id'], goes),
        disabled='Close the session first.' if x['state'] == 'OPEN' else None,
        done=deleted, reread=reread + [path], ident='delete:' + sid)
    fields = [('harness', 'Target harness (required): %s' % (', '.join(tools) or '—'), True),
              ('account', 'Account (optional)', False),
              ('model', 'Model (optional, in that harness’s own names)', False),
              ('reason', 'Reason', False)]
    offered = ['%s: %s' % (h, ', '.join(m['id'] for m in ms)) for h, ms in tools.items() if ms]
    if offered:
        fields.append(('mode', 'Permission mode (empty: as here, on the same harness) · %s'
                       % '; '.join(offered), False))

    def hand_off(k, v):
        body = {'harness_id': v['harness'],
                'account_id': v.get('account') or None, 'model': v.get('model') or None,
                'reason': v.get('reason') or None}
        if (v.get('mode') or '').strip():
            body['permission_mode'] = mode_id(tools.get(v['harness']) or [], v['mode'].strip())
        return offering(app, sid, 'Hand off', endpoints.handoff_session(sid), body)(k)

    # outside every project only admin opens a session, and a hand-off opens one
    doc.act('H', 'Hand off', 'control' if x.get('project_id') else 'admin', hand_off,
            fields=fields, reread=reread, ident='handoffs:' + sid)
    doc.hint('Hand off: a new session starts on the harness you choose, with what Core renders '
             'of the current state. This session is not changed.')
    offer = app.ui.get('offer')
    if offer and offer[0] == sid:
        _sid, label, at, body, pick = offer
        names = tools.get(body.get('harness_id') or x.get('harness_id')) or []
        scope = 'control' if label == 'Resume' or x.get('project_id') else 'admin'
        for key, mode in zip('MO', pick):
            doc.act(key, '%s in %s' % (label, mode_name(names, mode)), scope,
                    lambda k, v, mode=mode: offering(app, sid, label, at, body)(k, mode),
                    reread=reread, ident='offer:%s:%s:%s' % (label, mode, sid))
    if tab == 'brief':
        session_brief(app, doc, sid)
    elif tab == 'transcript':
        session_transcript(app, doc, sid)
    elif tab == 'versions':
        session_files(app, doc, sid)
    elif tab == 'lineage':
        for y in (x.get('lineage') or []) + [x] + (x.get('targets') or []):
            me = y['id'] == x['id']
            doc.add('  ' + (app.st.paint('this session', 'text', bold=True) if me
                            else T(app, y['id'])) + app.st.paint(' · harness ')
                    + T(app, y['harness_id']) + '  ' + app.st.badge('session', y['state']),
                    target=None if me else open_('session', y['id']))
    else:
        relations(app, doc, 'session', sid)


def session_mission(app, doc, x):
    """Which mission this session continues: said, chosen, changed or taken back."""
    sid, now = x['id'], x.get('mission_id')
    got = _rows(app.read(endpoints.list_missions())['data'], 'missions')
    title = next((m.get('title') for m in got or () if m['id'] == now), now)
    doc.add('  ' + (app.st.paint('Continues mission: ') + T(app, title) if now
                    else app.st.paint('Not for a mission.')),
            target=open_('mission', now) if now else None)
    if x['mode'] == 'headless':              # the record of an execution, not a choice
        return
    if not app.can('control'):
        doc.hint('This client does not hold the “control” scope.')
        return
    if got is None:
        doc.hint('The missions could not be read.')
    # Core takes a mission of the session's own workspace and project; it does not refuse a
    # finished one, so that is left out here
    choices = [m for m in got or () if m['id'] != now
               and m.get('workspace_id') == x.get('workspace_id')
               and m.get('project_id') == x.get('project_id')
               and m.get('state') not in FINISHED_MISSIONS]
    reread = [endpoints.list_sessions(), endpoints.get_session(sid)]

    def link(mission_id, key):
        return app.core.post(endpoints.link_session(sid), {'mission_id': mission_id,
                                                           'idempotency_key': key})

    def chosen(key, v):
        typed = (v.get('mission') or '').strip()
        hits = [m for m in choices if typed in (m['id'], m.get('title'))]
        if len(hits) != 1:
            raise CoreError(400, 'invalid_request', {
                'why': 'Two missions have that title: give the id.' if hits
                else 'No unfinished mission of this session’s project is called that.'})
        return link(hits[0]['id'], key)

    if choices:
        doc.act('L', 'Change mission' if now else 'Continue mission', 'control', chosen,
                fields=[('mission', clean_title('Mission: %s' % ', '.join(
                    str(m.get('title')) for m in choices)), True)],
                reread=reread, ident='link:' + sid)
    if now:
        doc.act('U', 'Not for a mission', 'control', lambda k, v: link(None, k),
                reread=reread, ident='unlink:' + sid)


def session_transcript(app, doc, sid):
    t = doc.load(endpoints.session_transcript(sid), 'the transcript')
    if t is None:
        return
    if t['status'] != 'ok':
        doc.empty({'none': 'Core holds no transcript for this session.',
                   'gone': 'The transcript is gone: the harness no longer has this session’s file.',
                   'too_large': 'The transcript file is too large to read here.'}.get(
                       t['status'], 'The transcript could not be read.'))
        return
    if not t['total']:
        doc.empty('Nothing has been said in this session.')
    for m in t['messages']:
        doc.add('  ' + app.st.paint('You' if m['role'] == 'user' else 'Assistant', 'text', bold=True))
        for line in m['text'].split('\n'):
            doc.add('    ' + T(app, line))
    if t['next_offset'] is not None:
        doc.hint('Messages %d to %d of %d. The web app shows the rest and exports them.'
                 % (t['offset'] + 1, t['next_offset'], t['total']))


def session_files(app, doc, sid):
    """Saved file versions: the files, and the diff of the one chosen (the route keeps the choice)."""
    d = doc.load(endpoints.session_file_versions(sid), 'the saved file versions')
    if d is None:
        return
    doc.h('Saved file versions')
    if d['status'] != 'ok':
        doc.empty({'unsupported': 'This tool saves no file versions.',
                   'none': 'Core does not know which conversation this session is, so it has no '
                           'saved versions to show.',
                   'no_folder': 'The account folder of this session is not on this computer.',
                   'gone': 'The session’s transcript is gone, so its saved versions cannot be named.',
                   'too_large': 'The session’s transcript is too large to read here.'}.get(
                       d['status'], 'The saved versions could not be read.'))
        return
    if not d['recognised']:
        doc.empty('%d files have saved versions, but Archeus cannot tell which files they are, so '
                  'nothing is shown.' % d['orphans'])
        return
    if not d['files']:
        doc.empty('No versions saved for this session.')
        return
    doc.hint('Read-only. Secrets and home folders are masked. Enter shows what changed.')
    if d['orphans']:
        doc.hint('%d more saved files cannot be named and are not listed.' % d['orphans'])
    stamp = lambda v: 'v%d %s' % (v['v'], time.strftime('%Y-%m-%d %H:%M', time.localtime(v['mtime'])))
    chosen = app.route.get('file')
    for f in d['files']:
        doc.add('  ' + T(app, f['name'], bold=f['id'] == chosen),
                target=go(**dict(app.route, file=f['id'], from_v=None, to_v=None)))
        doc.hint(', '.join(map(stamp, f['versions'])), indent=4)
    f = next((f for f in d['files'] if f['id'] == chosen), None)
    if f is None:
        return
    doc.h(clean_title(f['name']))
    held = [v['v'] for v in f['versions']]
    if len(held) < 2:
        doc.empty('Only one version is saved, so there is nothing to compare.')
        return
    old, new = app.route.get('from_v'), app.route.get('to_v')
    old = old if old in held else held[-2]
    new = new if new in held else held[-1]
    doc.hint('Changes from v%d to v%d.' % (old, new))
    for v in held:
        for side, key in (('from', 'from_v'), ('to', 'to_v')):
            if v != (old if side == 'from' else new):
                doc.add('    Compare %s v%d' % (side, v), target=go(**dict(
                    app.route, **{'from_v': old, 'to_v': new, key: v})))
    x = doc.load(endpoints.session_file_diff(sid, file=chosen, from_v=old, to_v=new), 'the changes')
    if x is None:
        return
    if x['status'] != 'ok':
        doc.empty({'binary': 'Not a text file: its contents are not shown.',
                   'too_large': 'These versions are too large to compare here.',
                   'gone': 'The transcript or one of the two versions is no longer there.'}.get(
                       x['status'], 'The two versions could not be compared.'))
        return
    if not x['lines']:
        doc.empty('The only changes are inside masked values.' if x['masked_only']
                  else 'Only the line endings changed.' if x['line_endings_changed']
                  else 'No difference between these two versions.')
    elif x['line_endings_changed']:
        doc.hint('The line endings changed too. They are not marked below.')
    diff_lines(app, doc, x['lines'])
    if x['cut_lines']:
        doc.hint('%d long lines were cut.' % x['cut_lines'])
    if x['omitted']:
        doc.hint('%d more lines of this diff are not shown.' % x['omitted'])


def session_brief(app, doc, sid):
    b = doc.load(endpoints.session_brief(sid), 'the brief')
    if b is None:
        return
    m, ch, ctx = b.get('mission'), b.get('changes') or {}, b.get('context') or {}
    doc.hint('As of event %s. This is rebuilt from current state; the transcript is not '
             'replayed.' % b['as_of_seq'])
    doc.h('What mattered')
    if m:
        doc.add('  ' + T(app, m.get('title')) + app.st.paint(' — ') + T(app, m.get('objective'))
                + ('  ' + app.st.badge('mission', m['state']) if m.get('state') else ''),
                target=open_('mission', m['id']))
    else:
        doc.empty('This session continues no mission.')
    doc.h('What changed since this session last looked')
    if not ch.get('groups'):
        doc.empty('Nothing changed.')
    for g in ch.get('groups') or []:
        doc.add('  ' + T(app, '%s %s · %s · %s' % (g['ref']['kind'], g['ref']['id'],
                                                   g['headline'], g['count'])),
                target=open_(g['ref']['kind'], g['ref']['id']))
    doc.h('What is unresolved')
    if not ctx.get('missing_information'):
        doc.empty('No missing information recorded.')
    for s in ctx.get('missing_information') or []:
        doc.add('  ' + T(app, s))
    if ctx.get('stale'):
        doc.add('  ' + app.st.paint('The context this session had is stale: resuming rebuilds '
                                    'it.', 'state.attention'))
    doc.h('What to see next')
    if m and m.get('id'):
        doc.add('  ' + app.st.paint('Why the mission is where it is', 'text'),
                target=open_('mission', m['id'], 'why'))
    else:
        doc.empty('Nothing waits here.')


def knowledge_insp(app, doc, kind, kid, tab):
    path = endpoints.get_knowledge(kid)
    k = doc.load(path, 'the knowledge item')
    if k is None:
        return
    _header(app, doc, str(k.get('title') or k['id']), 'knowledge_item', k['state'], path,
            T(app, str(k.get('type') or '').lower(), 'text-2'))
    reread = [endpoints.list_knowledge(), endpoints.attention_items()]
    ver = {'expected_version': int(k['version'])}
    if k['state'] == 'CANDIDATE':
        doc.act('C', 'Confirm', 'control', lambda key, v: app.core.post(
            endpoints.confirm_knowledge(kid), dict(ver, idempotency_key=key)), reread=reread,
            ident='confirmk:' + kid)
        doc.act('R', 'Reject', 'control', lambda key, v: app.core.post(
            endpoints.reject_knowledge(kid), dict(ver, idempotency_key=key)), reread=reread,
            ident='rejectk:' + kid, confirm='Reject this item: it is never used as context.')
    if k['state'] == 'CONFIRMED':
        doc.act('X', 'Retract', 'control', lambda key, v: app.core.post(
            endpoints.retract_knowledge(kid), dict(ver, idempotency_key=key)), reread=reread,
            confirm='Retract this item: it stops being used as context. The row and its '
                    'provenance are kept.', ident='retract:' + kid)
    if tab != 'detail':
        return relations(app, doc, 'knowledge_item', kid)
    doc.para(str(k.get('text') or ''))
    doc.kv([('Origin', T(app, str(k.get('origin') or '—'))),
            ('Source', T(app, '%s %s' % (k.get('source_kind') or '—',
                                         json.dumps(k['source_ref']) if k.get('source_ref')
                                         else ''))),
            ('Observed', T(app, ago(app, k.get('observed_at')))),
            ('Produced by (route)', T(app, str(k['route_decision_id'])) if k.get(
                'route_decision_id') else app.st.paint('the user or a deterministic pass'))])
    doc.h('Supersession chain (oldest first)')
    for c in k['chain']:
        doc.add('  ' + (T(app, c + ' (this item)', bold=True) if c == kid else T(app, c)),
                target=None if c == kid else open_('knowledge_item', c))


ROW_PATH = {'plan': lambda i: endpoints.get_plan(i),
            'verification': lambda i: endpoints.get_verification(i),
            'route_decision': lambda i: endpoints.get_route_decision(i),
            'policy_decision': lambda i: endpoints.get_policy_decision(i),
            'context_package': lambda i: endpoints.get_context_package(i),
            'automation_run': lambda i: endpoints.get_automation_run(i),
            'project': lambda i: endpoints.get_project(i),
            'repository': lambda i: endpoints.list_inspections(i)}
ROW_TITLE = {'plan': 'Plan version', 'verification': 'Verification',
             'route_decision': 'Route decision', 'policy_decision': 'Policy decision',
             'context_package': 'Context package', 'automation_run': 'Automation run'}
ROW_MACHINE = {'plan': 'plan', 'verification': 'verification', 'automation_run': 'automation_run'}


def row_insp(app, doc, kind, id_, tab):
    path = ROW_PATH[kind](id_)
    r = doc.load(path, 'the ' + kind.replace('_', ' '))
    if r is None:
        return
    doc.title = ROW_TITLE.get(kind, kind.replace('_', ' '))
    meta = [app.st.badge(ROW_MACHINE[kind], r['state'])] if isinstance(r.get('state'), str) \
        and kind in ROW_MACHINE else []
    doc.add('  ' + '  '.join(meta + [T(app, id_)]) + fresh(app, path))
    if tab == 'relations':
        return relations(app, doc, kind, id_)
    {'plan': plan_detail, 'verification': verification_detail,
     'route_decision': route_detail, 'automation_run': run_detail}.get(kind, fields)(app, doc, r)


def plan_detail(app, doc, p):
    doc.kv([('Version', T(app, 'v%s' % p['plan_version'])),
            ('In force', T(app, str(p.get('in_force')))),
            ('Cost band', T(app, str(p.get('estimated_cost') or '—'))),
            ('Digest', T(app, str(p.get('digest') or '—')))])
    for t in p['tasks']:
        doc.add('  ' + app.st.badge('task', t['state']) + '  ' + T(app, t['key']) + '  '
                + T(app, t['title']))


def verification_detail(app, doc, v):
    doc.kv([('Verifier', T(app, v['verifier'])),
            ('Revision checked', T(app, str(v.get('revision') or '—')))])
    if v.get('execution_id'):
        doc.add('  ' + app.st.paint('Of execution ', 'text-2') + T(app, v['execution_id']),
                target=open_('execution', v['execution_id']))
    ev = {e['check']: e for e in v.get('evidence') or []}
    for c in v['checks']:
        doc.add('  ' + T(app, c['name']) + ': ' + T(app, c['result'])
                + (' — ' + T(app, c['detail']) if c.get('detail') else '') + '  '
                + app.st.paint('(evidence kept)' if (ev.get(c['name']) or {}).get('available')
                               else '(no evidence file)', 'text-2'))


def route_detail(app, doc, d):
    """A routing decision as P10 recorded it: what was selected, the result, what
    it fell back from, every candidate with the step that eliminated it and why,
    and Core's own explanation. No model reasoning exists here to show."""
    doc.add('  ' + resources(app, d))
    doc.kv([('Result', T(app, str(d.get('result') or '—'))),
            ('Fell back from', T(app, str(d.get('fallback_from') or '—'))),
            ('Decided by', T(app, str(d.get('decided_by') or '—')))])
    doc.para(d.get('explanation') or '')
    doc.h('Candidates')
    for c in d.get('candidates') or []:
        doc.add('  ' + T(app, json.dumps(c.get('resource') or c.get('candidate') or c)) + '  '
                + T(app, str(c.get('eliminated_at_step') or c.get('eliminated_at') or 'kept'),
                    'text-2') + '  ' + T(app, str(c.get('reason') or '—')))


def run_detail(app, doc, x):
    """An automation run's causal chain, top to bottom: the event and what caused
    it, the automation and the run, and what the run caused."""
    doc.h('Triggering event')
    if x.get('event'):
        doc.kv([('Type', T(app, str(x['event']['type']))),
                ('Event', T(app, str(x['event']['seq']))),
                ('Caused by', T(app, '%d earlier event(s)' % len(x['event'].get('cause_chain')
                                                                 or [])))])
    else:
        doc.empty('The event is no longer kept.')
    doc.h('The run')
    doc.add('  ' + app.st.badge('automation_run', x['run']['state']))
    doc.kv([('Depth', T(app, str(x['run']['depth']))),
            ('Reason', T(app, str(x['run'].get('reason') or '—'))),
            ('Why', T(app, json.dumps(x.get('why'))))])
    doc.h('What it caused')
    if x.get('mission'):
        doc.add('  ' + T(app, str(x['mission'].get('title') or x['mission']['id'])),
                target=open_('mission', str(x['mission']['id'])))
    else:
        doc.empty('No mission.')


def fields(app, doc, row):
    doc.kv([(k, T(app, json.dumps(v) if isinstance(v, (dict, list)) else str(v)))
            for k, v in row.items()])


# ── the navigation table's screens ───────────────────────────────────────────

SCREENS = {'now': now, 'work': work, 'world': world, 'attention': attention, 'control': control}
