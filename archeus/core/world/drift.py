"""Architecture drift (p4-design-gate §6.4; context-and-knowledge §6 step 6).

`evaluate` is a pure function of an inspection payload and the project's
CONFIRMED constraints: every constraint gets one finding — `violated`,
`satisfied` or `unchecked` with its reason — and nothing is assumed
satisfied that could not be checked. Patterns are repository-relative and
matched with `fnmatch` on `/`-separated paths, so `*` also crosses `/`
(`app/core/*` and `app/core/**` both mean everything under `app/core/`).

`token` names the exact constraint set an assessment was made against, so a
constraint declared after the evaluation cannot pass for one it saw.
"""

import hashlib
import json
import re
from fnmatch import fnmatchcase

from .inspection import norm_package

MAX_LISTED = 20


def token(constraints):
    """The identity of a constraint set: its (id, version) pairs."""
    pairs = sorted([c['id'], c['version']] for c in constraints)
    return hashlib.sha256(json.dumps(pairs).encode('utf-8')).hexdigest()


def _finding(c, status, reason=None, violations=()):
    violations = sorted(violations)
    return {'constraint_id': c['id'], 'constraint': c['statement'],
            'kind': (c['constraint'] or {}).get('kind'), 'status': status, 'reason': reason,
            'violations': [list(v) for v in violations[:MAX_LISTED]],
            'violation_count': len(violations)}


def _edges_finding(c, payload, bad):
    if bad:
        return _finding(c, 'violated', '%d import(s) break it' % len(bad), bad)
    if payload['truncated']:
        return _finding(c, 'unchecked', 'graph_truncated')
    return _finding(c, 'satisfied')


#: specifier syntax that can cross a major version; `^19.3` and `~=1.9` stay on theirs
_RANGE = re.compile(r'[<>|]|!=|\s-\s')
#: what marks a specifier `_may_match` could not read as one that may still hold a version
_RANGE_SYNTAX = re.compile(r'[<>|^~*]|!=|\s-\s|^\s*[xX]\s*$')


def _versioned_part(spec):
    """Where a URL or `owner/repo` spec states a version: its ref, else its file name. A
    host's or owner's digits are no version."""
    if '/' not in spec:
        return spec
    url, _, fragment = spec.partition('#')
    if fragment and '=' not in fragment:    # `#v1.2` is a ref; `#egg=x`, `#sha256=…` are not
        return fragment
    last = url.rstrip('/').rsplit('/', 1)[-1]
    return last.rsplit('@', 1)[-1]


def _version_of(spec):
    """The version *spec* pins, or None: the `==`/`===` clause, else the first
    version-like token of a spec that is not a range."""
    exact = re.search(r'===?\s*v?(\d+(?:\.\d+)*)', spec or '')
    if exact:
        return exact.group(1)
    if _RANGE.search(spec or ''):
        return None
    m = re.search(r'\d+(?:\.\d+)*', _versioned_part(spec or ''))
    return m.group(0) if m else None


def _pins(spec, version):
    """Does a declared specifier pin *version* (itself, or a release of it:
    `19` is pinned by `^19.3.0`)? No resolver: an open range pins nothing."""
    got = _version_of(spec)
    return got is not None and (got == version or got.startswith(version + '.'))


_CLAUSE = re.compile(r'(\^|~=|~>|~|>=|<=|!=|===|==|>|<|=)?v?(\d+(?:\.\d+){0,5})(?:\.[xX*])*')


def _padded(parts):
    return tuple(parts) + (0,) * (6 - len(parts))


def _bump(parts, i):
    return _padded(parts[:i] + [parts[i] + 1])


def _bounds(op, version):
    """[low, high) holding every release the clause allows: never narrower, so `>` and `<=`,
    which npm and PEP 440 read differently at the edge, include it (`high` None: no upper)."""
    v = [int(x) for x in version.split('.')]
    low, last = _padded(v), len(v) - 1
    if op == '!=':
        return _padded([]), None        # it only removes, so it is not judged
    if op in ('>=', '>'):
        return low, None
    if op == '<':
        return _padded([]), low
    if op == '<=':
        return _padded([]), _bump(v, last)
    if op == '^':
        return low, _bump(v, next((i for i, n in enumerate(v) if n), last))
    if op in ('~', '~>'):
        return low, _bump(v, min(last, 1))
    if op == '~=':
        return low, _bump(v, max(last - 1, 0))
    return low, _bump(v, last)          # exact or `1.x`: the releases of what is written


def _may_match(spec, version):
    """False only when *spec* surely allows no release of *version*. Exact versions and `^ ~
    >= < x || a - b` forms are judged; a range holding anything else may match."""
    if not spec:
        return False
    want = _bounds('=', version) if re.fullmatch(r'\d+(\.\d+){0,5}', version) else None
    alternatives = []
    for alt in re.split(r'\|\|?', spec):
        hyphen = re.fullmatch(r'\s*v?([\d.]+)\s+-\s+v?([\d.]+)\s*', alt)
        alt = '>=%s <=%s' % hyphen.groups() if hyphen else alt
        clauses = [_CLAUSE.fullmatch(t) for t in
                   re.split(r'[\s,]+', re.sub(r'([<>=~^])\s+', r'\1', alt).strip())]
        if want is None or not all(clauses):
            return bool(_RANGE_SYNTAX.search(spec))     # not understood: only a range is unsure
        alternatives.append([_bounds(*m.groups()) for m in clauses])
    for bounds in alternatives:
        low = max([want[0]] + [b[0] for b in bounds])
        high = min([want[1]] + [b[1] for b in bounds if b[1] is not None])
        if low < high:
            return True
    return False


def evaluate(payload, constraints):
    """One finding per constraint, in constraint-id order. *constraints* are
    `{id, version, statement, constraint}` (`constraint` None: prose)."""
    files, edges = payload['files'], [tuple(e) for e in payload['edges']]
    out = []
    for c in sorted(constraints, key=lambda x: x['id']):
        con = c['constraint']
        if con is None:
            out.append(_finding(c, 'unchecked', 'prose: cannot check automatically'))
            continue
        kind, spec = con['kind'], con['spec']
        if kind == 'forbid_dependency':
            bad = [(s, d) for s, d in edges
                   if fnmatchcase(s, spec['from']) and fnmatchcase(d, spec['to'])]
            out.append(_edges_finding(c, payload, bad))
        elif kind == 'require_layering':
            def layer(path, layers=spec['layers']):
                return next((i for i, g in enumerate(layers) if fnmatchcase(path, g)), None)
            bad = [(s, d) for s, d in edges
                   if layer(s) is not None and layer(d) is not None and layer(d) < layer(s)]
            out.append(_edges_finding(c, payload, bad))
        elif kind == 'module_exists':
            if any(fnmatchcase(f, spec['path']) for f in files):
                out.append(_finding(c, 'satisfied'))
            elif payload['truncated']:
                out.append(_finding(c, 'unchecked', 'graph_truncated'))
            else:
                out.append(_finding(c, 'violated', 'no file matches %s' % spec['path']))
        elif kind == 'framework_pinned':
            want = norm_package(spec['package'])
            found = [d for d in payload['dependencies'] if d['name'] == want]
            if not found and payload.get('manifests_unread'):
                out.append(_finding(c, 'unchecked', 'a manifest could not be read'))
            elif not found:
                out.append(_finding(c, 'violated', '%s is not a dependency' % want))
            elif spec.get('version') is None:
                out.append(_finding(c, 'satisfied'))
            else:
                v = spec['version']
                ok = [d for d in found if _pins(d['spec'], v)]
                declared = ', '.join(d['spec'] or '(unpinned)' for d in found)
                if ok:
                    out.append(_finding(c, 'satisfied'))
                elif payload.get('manifests_unread'):   # it may hold the pin
                    out.append(_finding(c, 'unchecked', 'a manifest could not be read'))
                elif any(_may_match(d['spec'], v) for d in found):
                    out.append(_finding(c, 'unchecked', '%s is declared as the range %r, '
                                        'which pins no version' % (want, declared)))
                else:
                    out.append(_finding(c, 'violated', '%s is declared as %r, not %s'
                                        % (want, declared, v)))
        else:           # doc_matches_code: no deterministic definition exists
            out.append(_finding(c, 'unchecked', '%s: cannot check automatically' % kind))
    return out


def violated(findings):
    return any(f['status'] == 'violated' for f in findings)
