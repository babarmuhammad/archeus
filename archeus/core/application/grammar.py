"""The deterministic control grammar (ADR-0006, plan §11 step 1; P7).

A control verb is recognised and resolved without a model: `pause <mission>`,
`resume <mission>`, `stop <mission>` / `cancel <mission>`, `status [<project>]`,
`why <id>`, `remember [that] <text>`, `approve` / `reject` (bound to a card,
P19 S3), `pause all` / `resume all`, `start <mission>` (starts at once under `autonomous`, and
under `standard` for a mission not made from a chat or an idea; under `careful`, and under
`standard` for a chat or idea mission, it asks the Start card; a DENY rule refuses it),
`reprioritise <mission> [to] <n>`, and
`emergency stop` (P19 B10), which only asks: its card confirms it, and
`use` / `don't use <account|harness> [for <mission>]` (P19 B10, a directive for
that mission or the thread's: ADR-0042 §3 decides what it does). `stop` on an
EXECUTING mission is `stop_running`, one card that only pauses it (C-33, owner
Q332). A reference is an id, or the exact title (case, spacing and format
characters aside) of one open mission / one project; the bulk word `all` is
matched as typed, format characters and all. Anything that does
not match whole, or whose reference does not resolve to exactly one object, is
not a control verb, and goes to the brain — so a sentence that happens to
begin with "stop" is read, not obeyed. A title that two live missions fold to
is not obeyed either; `ambiguous_missions` names them and the conversation
replies with both (fyq1513b).

`parse` is pure. `resolve` reads one snapshot and writes nothing.
"""

import re
import unicodedata
from collections import namedtuple

from ...infra.db import rows
from ..domain import entities, ids, states

#: word -> verb
VERBS = {'pause': 'pause', 'resume': 'resume', 'stop': 'stop', 'cancel': 'cancel',
         'status': 'status', 'why': 'why', 'remember': 'remember', 'approve': 'approve',
         'reject': 'reject', 'reprioritise': 'reprioritise', 'reprioritize': 'reprioritise',
         'emergency': 'estop', 'use': 'use', 'start': 'start'}
MISSION_VERBS = ('pause', 'resume', 'cancel')
#: `pause all` / `resume all` (P19.5, ADR-0042 §1): the all-scope verb wins over a
#: mission titled "all", which stays reachable by its id
ALL_VERBS = {'pause': 'pause_all', 'resume': 'resume_all'}
#: `reprioritise <mission> [to] <integer>`: the mission, then its new priority
_PRIORITY = re.compile(r'^(.*?)\s+(?:to\s+)?([-+]?\d+)$', re.I)

Parsed = namedtuple('Parsed', 'verb arg')
#: `target` is a {kind, id} ref (or None for a bare `status`, `approve` or `reject`)
Control = namedtuple('Control', 'verb target arg')

_WORDS = re.compile(r'([A-Za-z]+)(?:\s+(.*))?[.!]*\s*$', re.S)
#: `don't use` / `do not use` (P19 B10): the one verb that is not one word
_DONT = re.compile(r"(?:don['\u2019]?t|do not)\s+use\s+(.+)$", re.I | re.S)
#: `<resource> for <mission>`
_FOR = re.compile(r'^(.*?)\s+for\s+(.+)$', re.I)


def _words(norm):
    """_WORDS over *norm* (whitespace already folded) with format (Cf) characters dropped
    from the verb word only (fyq1567 F11): `pa<ZWSP>use X` is the pause verb, as titles
    are Cf-folded. The rest stays as typed, so `all` and `stop` (_typed) stay strict."""
    verb, sep, rest = norm.partition(' ')
    return _WORDS.match(''.join(c for c in verb if unicodedata.category(c) != 'Cf') + sep + rest)


def key(text):
    # ponytail: Cf (zero-width, soft hyphen, BOM) dropped after casefold and NFC, so a pasted
    # or dictated title matches the plain one (T-2735 f9)
    folded = unicodedata.normalize('NFC', text.casefold())
    return ' '.join(''.join(c for c in folded if unicodedata.category(c) != 'Cf').split())


def _typed(text):
    # the bulk keyword `all` matches only as typed (casefold and whitespace, no Cf dropping):
    # key() would let `a<ZWSP>ll` act on every mission
    return ' '.join(text.casefold().split())


def parse(text):
    """Parsed(verb, arg) when *text* begins with a control verb, else None."""
    norm = ' '.join((text or '').split())
    d = _DONT.match(norm)
    if d is not None:
        return Parsed('dont_use', d.group(1).strip().rstrip('.!'))
    m = _words(norm)
    if m is None or m.group(1).lower() not in VERBS:
        return None
    verb = VERBS[m.group(1).lower()]
    arg = (m.group(2) or '').strip().rstrip('.!')
    if verb == 'remember':
        arg = re.sub(r'^that\b', '', arg, flags=re.I).strip()
        return Parsed(verb, arg) if arg else None
    return Parsed(verb, arg)


def _raw_arg(text):
    """The argument as typed, sentence punctuation and all: a title may end in '!'."""
    m = _words(' '.join((text or '').split()))
    return (m.group(2) or '').strip() if m else ''


def _one(matches):
    return matches[0] if len(matches) == 1 else None


def _live_missions(conn):
    return [r.entity for r in rows.where(conn, entities.Mission)
            if r.entity.state not in states.terminal('mission')]


def _mission(conn, arg):
    live = _live_missions(conn)
    if ids.is_id(arg, 'mission'):
        return _one([m for m in live if m.id == arg] or
                    [r.entity for r in rows.where(conn, entities.Mission) if r.entity.id == arg])
    return _one([m for m in live if key(m.title) == key(arg)])


def _titles(text, p):
    """The mission title(s) *p* names, read the way `resolve` reads them (fyq1513c)."""
    if p.verb in MISSION_VERBS + ('stop', 'start'):
        return list(dict.fromkeys((_raw_arg(text), p.arg)))
    if p.verb == 'reprioritise':
        got = _PRIORITY.match(p.arg)
        return [got.group(1) if got else p.arg]
    if p.verb in ('use', 'dont_use'):
        got = _FOR.match(p.arg)                    # no `for <mission>`: the thread's, no title
        return [got.group(2)] if got else []
    return []


def typed_priority(text):
    """The priority number as the user typed it in `reprioritise <mission> [to] <n>`, or None
    (fyq1577: the ambiguity reply's example uses it)."""
    p = parse(text)
    got = _PRIORITY.match(p.arg) if p is not None and p.verb == 'reprioritise' else None
    return got.group(2) if got else None


def typed_resource(text):
    """The resource as the user typed it in `use <resource> for <mission>`, or None
    (fyq1577: the ambiguity reply's example uses it). `don't use` is not `use`: None."""
    p = parse(text)
    got = _FOR.match(p.arg) if p is not None and p.verb == 'use' else None
    return got.group(1) if got else None


def ambiguous_missions(conn, text):
    """The ids of the live missions a mission verb's title names when two or more
    fold to one key (T-2735 f10, owner Q202 A; fyq1513c: also `reprioritise` and
    `use` / `don't use ... for`). `resolve` is None for such a text (the brain's,
    unchanged); the caller reports these missions to the user. [] otherwise."""
    p = parse(text)
    if p is None or not p.arg:
        return []
    titles = _titles(text, p)
    if any(ids.is_id(t, 'mission') for t in titles):
        return []
    live = _live_missions(conn)
    hits = [[m for m in live if key(m.title) == key(t)] for t in titles]
    if any(len(h) == 1 for h in hits):             # resolve obeys one of them
        return []
    return [m.id for m in next((h for h in hits if len(h) > 1), [])]


def _thread_mission(conn, mission):
    row = rows.get(conn, entities.Mission, mission) if mission else None
    return row.entity if row else None


def _project(conn, arg):
    every = [r.entity for r in rows.where(conn, entities.Project)]
    if ids.is_id(arg, 'project'):
        return _one([p for p in every if p.id == arg])
    return _one([p for p in every if key(p.name) == key(arg)])


def resource(conn, name, kinds=('account', 'harness'), harnesses=()):
    """The one account (by label or id) or harness (by id, among the
    execution *harnesses* Core has) *name* names, as a `{kind, id}` ref, or
    None. "account X" / "harness X" says which."""
    n = key(name)
    for word in ('account', 'harness'):
        if n.startswith(word + ' ') and word in kinds:
            n, kinds = n[len(word) + 1:], (word,)
    got = []
    if 'account' in kinds:
        got += [{'kind': 'account', 'id': r.entity.id} for r in rows.where(conn, entities.Account)
                if n in (key(r.entity.id), key(r.entity.label))]
    if 'harness' in kinds:
        got += [{'kind': 'harness', 'id': h} for h in sorted(harnesses) if key(h) == n]
    return _one(got)


def resolve(conn, text, mission=None, harnesses=()):
    """The Control *text* is, resolved against the rows, or None (the brain's).
    In a mission's thread (*mission*, P19 S1) a mission verb with no object is
    about that mission."""
    p = parse(text)
    if p is None:
        return None
    if p.verb in ('approve', 'reject'):
        return Control(p.verb, None, p.arg)       # bound to a card, never to its words
    if p.verb == 'remember':
        return Control('remember', None, p.arg)
    if p.verb in ('use', 'dont_use'):
        # a directive for a named mission, or the thread's (ADR-0042 §1, P19 B10);
        # with no mission named its scope is ambiguous, read as the mission's
        got = _FOR.match(p.arg)
        name, named = (got.group(1), got.group(2)) if got else (p.arg, None)
        m = _mission(conn, named) if named else _thread_mission(conn, mission)
        r = resource(conn, name, harnesses=harnesses) if name else None
        if m is None or r is None:
            return None                     # what does not resolve is the brain's
        return Control(p.verb, {'kind': 'mission', 'id': m.id},
                       {'resource': r, 'scope': 'mission' if named else 'ambiguous'})
    if p.verb == 'estop':
        # `emergency stop` only asks: the card confirms it (P19 B10, ADR-0042 §1); a format
        # character inside `stop` is tolerated (fyq1611 F2), unlike the bulk word below
        return Control('estop', None, '') if key(p.arg) == 'stop' else None
    if p.verb in ALL_VERBS and key(p.arg) == 'all':
        # a near miss (`al<ZWSP>l`) is the brain's, never a mission titled `all` (fyq1611 F3)
        return Control(ALL_VERBS[p.verb], None, '') if _typed(p.arg) == 'all' else None
    if p.verb == 'reprioritise':
        got = _PRIORITY.match(p.arg)
        m = _mission(conn, got.group(1) if got else p.arg) if p.arg else None
        if m is None:
            return None                     # an object that does not resolve: the brain's
        return Control('reprioritise', {'kind': 'mission', 'id': m.id},
                       got.group(2) if got else '')
    if p.verb in MISSION_VERBS + ('stop', 'start'):
        m = (_mission(conn, _raw_arg(text)) or _mission(conn, p.arg)) if p.arg else None
        if m is None and not p.arg:
            m = _thread_mission(conn, mission)
        if m is None:
            return None
        verb = p.verb
        if verb == 'stop':
            # a running mission has no cancel edge: one card that only pauses it
            # (C-33, Q332); any other mission is cancelled as before
            verb = 'stop_running' if m.state == 'EXECUTING' else 'cancel'
        return Control(verb, {'kind': 'mission', 'id': m.id}, p.arg)
    if p.verb == 'status':
        if not p.arg:
            return Control('status', None, '')
        proj = _project(conn, p.arg)
        return None if proj is None else Control('status', {'kind': 'project', 'id': proj.id},
                                                  p.arg)
    if p.verb == 'why':
        if not p.arg:       # in a mission's thread: why this mission (R13-05)
            return Control('why', {'kind': 'mission', 'id': mission}, '') if mission else None
        kind = ids.kind_of(p.arg)
        return None if kind is None else Control('why', {'kind': kind, 'id': p.arg}, p.arg)
    return None
