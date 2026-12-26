"""Policy rules as data: the built-in floor, the autonomy profiles and the
predicates rules are made of (p9-design-gate §4-§6). Pure: no I/O, no clock
(the caller passes `now`), nothing but its arguments.

A rule here is a plain dict — the same shape for a built-in rule, an expanded
profile rule and a user's `PolicyRule` row (`from_entity`) — so a decision can
snapshot every rule it read and replay from the snapshot alone.
"""

import copy
import os
import re

from ..domain.actions import RULE_CLASSES
from ...infra.paths import device_name

LEVELS = ('GLOBAL', 'USER', 'WORKSPACE', 'PROJECT', 'MISSION', 'TASK')
#: DENY > ASK > ALLOW_WITHIN_BOUNDARY > ALLOW (plan §13)
STRICTNESS = {'ALLOW': 0, 'ALLOW_WITHIN_BOUNDARY': 1, 'ASK': 2, 'DENY': 3}
#: an attribute the action does not carry matches only these (§6.1, D3)
RESTRICTIVE = ('ASK', 'DENY')
#: an ASK for these needs a step-up proof (domain-model §9.3)
STEP_UP_CLASSES = ('deploy', 'destructive')
#: what a task's capabilities make inevitable (§3.3, D6)
IMPLIED = {'code_edit': 'write_repo', 'shell': 'exec', 'web': 'web'}
COST_BANDS = ('low', 'medium', 'high')
PROFILES_VERSION = 2          # 2: `mission.start` (P19 B6)
ENGINE_VERSION = 2            # 2: a held call is judged as its label too (Q510)
#: the task's own workspace: its worktree, or the execution's own directory (§5.2)
WORKSPACE = '@workspace'

AWB = 'ALLOW_WITHIN_BOUNDARY'
_IN_WORKSPACE = {'paths': [WORKSPACE + '/**']}
_TASK_BRANCHES = {'branches': ['archeus/*']}


def _profile(overrides):
    table = {c: ('ASK', None) for c in RULE_CLASSES}
    table.update(read=('ALLOW', None), web=('ALLOW', None))
    table.update(overrides)
    return table


#: The three autonomy profiles (§5.2): class -> (decision, boundary). Only
#: `careful` asks before a mission starts (P19 B6).
PROFILES = {
    'careful': _profile({}),
    'standard': _profile({'mission.start': ('ALLOW', None),
                          'write_repo': (AWB, _IN_WORKSPACE), 'exec': (AWB, _IN_WORKSPACE),
                          'git_commit': (AWB, _TASK_BRANCHES)}),
    'autonomous': _profile({'mission.start': ('ALLOW', None),
                            'write_repo': (AWB, _IN_WORKSPACE), 'exec': (AWB, _IN_WORKSPACE),
                            'git_commit': (AWB, _TASK_BRANCHES),
                            'git_push': (AWB, _TASK_BRANCHES)}),
}


def rule(*, id, scope_level, action_class, decision, scope_ref=None, locked=None, match=None,
         boundary=None, outside='ASK', source='user', expires_at=None, **_ignored):
    """The one rule shape the engine reads."""
    return {'id': id, 'scope_level': scope_level, 'scope_ref': scope_ref,
            'action_class': action_class, 'decision': decision,
            'locked': bool(decision == 'DENY' if locked is None else locked or decision == 'DENY'),
            'match': copy.deepcopy(match or {}), 'boundary': copy.deepcopy(boundary) if boundary else None,
            'outside': outside or 'ASK', 'source': source, 'expires_at': expires_at}


#: GLOBAL, locked, not a profile (plan §13 spec examples).
FLOOR = (
    rule(id='builtin:floor:destructive-prod', scope_level='GLOBAL', action_class='destructive',
         decision='DENY', match={'environment': 'prod'}, source='builtin'),
    rule(id='builtin:floor:deploy-prod', scope_level='GLOBAL', action_class='deploy',
         decision='ASK', locked=True, match={'environment': 'prod'}, source='builtin'),
)
#: the dispatch contract (§4.4): a class the task did not declare asks
TASK_CONTRACT = rule(id='builtin:task-contract', scope_level='TASK', action_class='read',
                     decision='ASK', locked=True, source='builtin')
ESTOP = rule(id='builtin:estop', scope_level='GLOBAL', action_class='read', decision='DENY',
             source='builtin')
MISSING = rule(id='builtin:policy-missing', scope_level='GLOBAL', action_class='read',
               decision='DENY', source='builtin')


def profile_rules(name, level, scope_ref=None):
    """A profile expanded at *level*: one unlocked rule per class."""
    return [rule(id='profile:%s@%d:%s:%s' % (name, PROFILES_VERSION, level, c),
                 scope_level=level, scope_ref=scope_ref, action_class=c, decision=d,
                 boundary=b, source='profile')
            for c, (d, b) in PROFILES[name].items()]


def builtin():
    """Core's GLOBAL rules: the floor and the `careful` baseline."""
    return list(FLOOR) + profile_rules('careful', 'GLOBAL')


def from_entity(r):
    """A PolicyRule row as the engine's rule dict."""
    return rule(**{k: getattr(r, k) for k in (
        'id', 'scope_level', 'action_class', 'decision', 'scope_ref', 'locked', 'match',
        'boundary', 'outside', 'source', 'expires_at')})


def implied(action_classes, capabilities=()):
    """[(class, implied_by or None)]: the declared classes, then what the
    task's capabilities make inevitable, each once, in a stable order."""
    out = [(c, None) for c in dict.fromkeys(action_classes)]
    seen = {c for c, _ in out}
    for cap in capabilities:
        c = IMPLIED.get(cap)
        if c and c not in seen:
            out.append((c, cap))
            seen.add(c)
    return out


# ── predicates (§6) ─────────────────────────────────────────────────────────

def _norm(s):
    return str(s).replace('\\', '/')


def _clean(s):
    """The one spelling of a path that containment and globbing both read: one
    separator, no leading './', and on Windows no trailing dot or space in a segment (Windows
    drops them; on POSIX `docs.` is another directory). A segment of only dots and spaces
    is its dots with the spaces dropped, two or more of them the parent, so `.. /x` and
    `.. ./x` are `../x`, and `a/.../x` is `a/../x` on Windows, the same segments `_parent_step`
    refuses there. On POSIX a dot run is kept as it is."""
    p = re.sub(r'/+', '/', _norm(s))
    while p.startswith('./'):
        p = p[2:]
    p = re.sub(r'/\.(?=/|$)', '', p)
    if os.name == 'nt':
        p = '/'.join(_nt_segment(seg) for seg in p.split('/'))
    return re.sub(r'/+', '/', p)


def _nt_segment(seg):
    if seg.strip(' .'):
        return seg.rstrip(' .')
    dots = seg.replace(' ', '')
    return '..' if len(dots) > 1 else dots


def _without_streams(p):
    """*p* with each segment's NTFS stream name cut on Windows: `src/a.py:x` names
    `src/a.py`. A drive letter is not a stream name, so `C:/a` keeps its drive. On POSIX
    a colon is an ordinary name character."""
    if os.name != 'nt':
        return p
    return '/'.join(s if re.fullmatch(r'[A-Za-z]:', s) else s.split(':', 1)[0]
                    for s in p.split('/'))


def _regex(pattern, loose, fold):
    out, i, p = [], 0, _norm(pattern)
    while i < len(p):
        if p.startswith('**/', i):
            out.append('(?:.*/)?')      # zero or more segments: src/**/.env matches src/.env
            i += 3
        elif p.startswith('**', i):
            out.append('.*')
            i += 2
        elif p[i] == '*':
            out.append(r'[\s\S]*' if loose else '[^/]*')    # loose: a newline in argv too
            i += 1
        elif p[i] == '?':
            out.append('[^/]')
            i += 1
        else:
            out.append(re.escape(p[i]))
            i += 1
    return re.compile(''.join(out) + r'\Z', re.IGNORECASE if fold else 0)


def glob(pattern, value, loose=False, fold=True):
    """`*` stays within a path segment, `**` crosses them. `loose` (a restrictive
    rule's reading, D3) lets `*` cross segments too; `fold` ignores case, as a
    case-insensitive filesystem does."""
    return _regex(pattern, loose, fold).match(_norm(value)) is not None


def _device_segment(segment):
    """A segment whose stem (before the first dot, trailing spaces dropped) is a
    Windows device name."""
    return device_name(segment)


def _parent_step(segment):
    """A segment that is the parent (owner decision 116; the one place the platform is
    read for this). On POSIX only the exact `..`: a space is an ordinary name character
    there, so `.. ` is a directory name, and `...` is a name. On Windows every segment
    made only of dots, two or more of them (`..`, `...`, `....`), is the parent, and so is
    a `..` with spaces or dots after it (`.. `, `..  `, `.. .`), since Windows drops those.
    `_clean` rewrites the same segments to `..` on Windows, so containment and globbing agree."""
    if os.name != 'nt':
        return segment == '..'
    return (re.fullmatch(r'\.{2,}', segment) is not None
            or (re.fullmatch(r'\.\.[ .]*', segment) is not None and ' ' in segment))


def _relative(path):
    p = _norm(path)
    return not ('\x00' in p or p.startswith('/') or re.match(r'[A-Za-z]:', p)
                or any(_parent_step(s) for s in p.split('/')))


def inside(path, pattern):
    """Conservative containment of a path (or glob) in `base/**`, or in the
    workspace: provable or not inside, never guessed (§6.2)."""
    if os.name == 'nt' and any(_device_segment(s.split(':', 1)[0]) for s in _norm(path).split('/')):
        return False            # Windows reads CON, NUL, COM1 ... as the device, whatever the extension or stream
    if not _relative(path):
        return False
    if _norm(pattern).startswith(('./', '/')):
        return False            # a dot- or slash-prefixed boundary fails closed (T-2485 #1): _clean strips it, and '/**' would contain everything
    pat = _clean(pattern)
    if pat.startswith(WORKSPACE):
        pat = pat[len(WORKSPACE):].lstrip('/')
    p = _clean(path)
    if '..' in p.split('/'):
        return False            # the cleaner spelled a parent step the guards above did not see
    if not pat.endswith('**'):
        return p == pat
    base = pat[:-2].rstrip('/')
    if base == '':
        return True
    wild = re.search(r'[*?\[]', p)
    if wild:
        return p[:wild.start()].startswith(base + '/')
    return p == base or p.startswith(base + '/')


_PATH_KEYS = ('path_glob', 'paths')


def _values(action, key):
    """What an action says about an attribute; None when it does not say."""
    if key in ('environment', 'environments'):
        return None if action.environment in (None, '') else [action.environment]
    if key in _PATH_KEYS:
        return [_clean(p) for p in action.paths] if action.paths else None
    if key == 'command_glob':
        return [' '.join(action.argv)] if action.argv else None
    if key in ('branch_glob', 'branches'):
        return None if action.branch is None else [action.branch]
    if key in ('host_glob', 'hosts'):
        return None if action.host is None else [action.host]
    return None     # cost band: never an action's (a plan's band is judged at the gate)


def matches(r, action):
    """Does rule *r* apply to *action*? A key the action says nothing about
    matches a restrictive rule and never a permissive one (D3). A restrictive rule
    reads its patterns loosely (`*` crosses segments, case folds); a permissive one
    reads them exactly, so an allow never widens with the filesystem. Pure: no disk
    read; an 8.3 short name is spelt long by canonicalise before it gets here."""
    loose = r['decision'] in RESTRICTIVE
    for key, want in (r.get('match') or {}).items():
        vals = _values(action, key)
        wants = want if isinstance(want, (list, tuple)) else [want]
        if not vals or not wants or not all(isinstance(w, str) for w in wants):
            if r['decision'] in RESTRICTIVE:
                continue
            return False
        if key == 'environment':
            norm = (lambda s: str(s).lower()) if loose else (lambda s: s)
            ok = any(norm(v) == norm(w) for w in wants for v in vals)
        else:
            if key in _PATH_KEYS:
                wants = [_clean(w) for w in wants]     # the values are cleaned; the patterns must be too
            if loose and key in _PATH_KEYS:
                # a restrictive rule also reads the file a stream names (`.env::$DATA` is `.env`)
                vals = vals + [_without_streams(v) for v in vals]
            wants = (list(wants) + [_without_streams(w) for w in wants]
                     if loose and key in _PATH_KEYS else wants)
            hits = [any(glob(w, v, loose=loose, fold=loose) for w in wants) for v in vals]
            ok = any(hits) if loose else all(hits)
        if not ok:
            return False
    return True


def check_boundary(boundary, action, stage):
    """{checked, deferred, outside}: which predicates hold, which a
    plan-level item cannot know yet (enforced at the action stage), and which
    do not hold. The plan and dispatch stages judge the same plan-level items,
    so both defer; `start` (the mission's own start, no paths) defers likewise.
    Any other stage, a typo included, demands every predicate (fail closed)."""
    out = {'checked': [], 'deferred': [], 'outside': []}
    for key in sorted(boundary):
        allowed = boundary[key]
        vals = _values(action, key)
        if not vals:
            out['deferred' if stage in ('plan', 'dispatch', 'start') else 'outside'].append(key)
            continue
        if isinstance(allowed, str) and key != 'max_cost_band':
            allowed = [allowed]         # a bare string is one pattern, never its characters
        if key in _PATH_KEYS:
            ok = all(any(inside(v, a) for a in allowed) for v in vals)
        elif key in ('environment', 'environments'):
            ok = all(v in allowed for v in vals)
        elif key == 'max_cost_band':
            ok = all(COST_BANDS.index(v) <= COST_BANDS.index(allowed) for v in vals)
        else:
            ok = all(any(glob(a, v, fold=False) for a in allowed) for v in vals)
        out['checked' if ok else 'outside'].append(key)
    return out
