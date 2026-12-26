"""Cross-project convention memory — the one memory layer that spans ALL
projects. Preference/correction lessons that recur across repos (or are pinned)
are promoted into a small block in the user-level ~/.claude/CLAUDE.md, so a
convention learned in one project ("this machine uses PowerShell 5.1", "prefer
pytest") is remembered everywhere. Token-frugal (≤ ~200 tok), fully automatic.
"""

import os
import json
import threading

from archeus.core.domain.values import finite_number
from archeus.core.redact import redact

from . import config as _c
from . import render
from .memory import _tokens, tokens_estimate, _repo_graph_tracked, _repo_graph_blocked

MAX_CONVENTIONS = 12
MAX_TOKENS = 220
#: A `decision` travels: "we use pytest, not unittest" is as much a convention
#: as a stated preference. `error_fix` deliberately does not — it is about one
#: codebase's bug, and promoting it would put project noise in the file every
#: session on this account reads.
_KINDS = ('preference', 'correction', 'decision')
#: how many DISTINCT projects must show a rule before it is promoted. Reviewed
#: lessons need two; an unreviewed one needs three, because recurrence at that
#: scale is its own evidence and waiting for a manual approval that never comes
#: is why this feature sat empty.
MIN_PROJECTS = 2
MIN_PROJECTS_UNREVIEWED = 3
_LIVE_STATUS = ('approved', 'pinned', 'pending')
#: token overlap above which two lessons are the same rule. `_candidates` and
#: `pin_convention` MUST agree — pinning is meant to pin exactly what the
#: clustering counted, and a second copy of this number is how they stop
#: agreeing.
CLUSTER_OVERLAP = 0.6


def _same_rule(a, b):
    """True when two summary token sets describe the same convention."""
    return len(a & b) / (len(a | b) or 1) > CLUSTER_OVERLAP


def _iter_project_graphs():
    """Yield (project_key, graph, project_path, proj_folder) for every project
    of EVERY account.

    Three things were wrong with reading `_c.projects_dir` directly: it is an
    import-time constant, so only the account active at import was scanned; it
    only looked at the mirrored copy under the encoded folder, so a project
    whose graph was written to its working directory was invisible; and the
    same project reached through two accounts counted twice toward the
    threshold. Deduped by encoded name, so it counts once.

    The write targets come back with the graph because promoting a rule means
    pinning it where it lives — re-deriving those paths in a second walk is how
    the two halves drift apart.
    """
    from . import store
    seen = set()
    read = set()
    paths = {}
    try:
        from . import gui
        for row in gui.list_projects():
            if row.get('encoded'):
                paths[row['encoded']] = row.get('path') or ''
    except Exception:
        pass
    for _acct, cfgdir in _c.all_config_dirs():
        root = store.projects_root(cfgdir)
        try:
            names = os.listdir(root) if os.path.isdir(root) else []
        except OSError:
            continue
        for enc in names:
            folder = os.path.join(root, enc)
            ppath = paths.get(enc) or _actual(enc, folder)
            # the working copy first, as load_memory reads it: the mirror can be
            # behind it, and a write of a stale mirror reverts the live graph. Once
            # the working copy exists it is the live graph even when it has no
            # entities, so the mirror is read only for a project with no working copy.
            # A git-tracked working copy is the shipped one, never the live graph (fyq1636)
            work = store.workfile(ppath, 'memory', 'graph.json') if ppath and not _repo_graph_tracked(ppath) else ''
            live = _parse_graph(work) if work and os.path.exists(work) else None
            if live is None:        # no working copy, or one that does not parse: the mirror
                if work and os.path.exists(work):
                    ppath = ''      # a write must not replace the unparseable working copy
                live = _parse_graph(store.workfile(folder, 'memory', 'graph.json'))
            d = live if live and live.get('entities') else None
            if live is not None:
                # an account graph that parses is the live one even with no entities: the
                # shipped copy below must not bring back the lessons the owner removed (fyq1644)
                read.add(enc)
            if d and enc not in seen:
                seen.add(enc)
                # the working-dir path matters for WRITES: save_memory mirrors
                # to both, and pinning only the encoded copy leaves the working
                # one (which load_memory reads first) to win the next read
                yield enc, d, ppath, folder
    # working-directory copies, for projects whose mirror was never written: only an
    # approved shipped graph, and its write target is the account folder (a write into
    # the shipped directory is refused, fyq1636)
    accounts = list(_c.all_config_dirs())
    for enc, ppath in paths.items():
        if enc in seen or enc in read or not ppath or _repo_graph_blocked(ppath):
            continue
        d = _load_graph(store.workfile(ppath, 'memory', 'graph.json'))
        if d:
            seen.add(enc)
            account = os.path.join(store.projects_root(accounts[0][1]), enc) if accounts else ''
            yield enc, d, ppath, account


def _actual(enc, folder):
    """The real working directory for an encoded project folder, or ''."""
    try:
        from .paths import find_actual_path
        return find_actual_path(enc, folder=folder) or ''
    except Exception:
        return ''


def _confidence(e):
    c = e.get('confidence')
    return c if finite_number(c) else 0


def _live_lessons(g):
    """The convention-shaped lessons in one graph that can still be promoted. A
    graph or entry of the wrong shape is skipped, not allowed to abort the scan."""
    ents = g.get('entities')
    if not isinstance(ents, list):
        return []
    return [e for e in ents
            if isinstance(e, dict) and e.get('type') == 'lesson'
            and e.get('kind') in _KINDS and e.get('status') in _LIVE_STATUS
            and isinstance(e.get('summary'), str) and e['summary'].strip()]


def _parse_graph(p):
    """The JSON object in *p*, or None when it is missing, unreadable or not an object."""
    try:
        with open(p, encoding='utf-8-sig') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def _load_graph(p):
    d = _parse_graph(p)
    return d if d and d.get('entities') else None


def _candidates():
    """Every convention-shaped lesson across every project, clustered.

    Returns [{'text','projects','pinned','reviewed','confidence','promoted'}].
    Kept separate from the promotion decision so the UI can show what ALMOST
    qualified: an empty card that cannot say why it is empty is a card nobody
    ever fills."""
    seen = []   # [tokenset, summary, projects:set, pinned, reviewed, conf]
    for key, g, _ppath, _folder in _iter_project_graphs():
        for e in _live_lessons(g):
            status = e.get('status')
            summ = e['summary'].strip()
            tk = _tokens(summ)
            hit = next((rec for rec in seen if _same_rule(tk, rec[0])), None)
            if hit:
                hit[2].add(key)
                hit[3] = hit[3] or status == 'pinned'
                hit[4] = hit[4] or status in ('approved', 'pinned')
                hit[5] = max(hit[5], _confidence(e))
            else:
                seen.append([tk, summ, {key}, status == 'pinned',
                             status in ('approved', 'pinned'),
                             _confidence(e)])
    out = []
    for _tk, summ, projs, pinned, reviewed, conf in seen:
        n = len(projs)
        promoted = bool(pinned
                        or (reviewed and n >= MIN_PROJECTS)
                        or n >= MIN_PROJECTS_UNREVIEWED)
        out.append({'text': summ, 'projects': n, 'pinned': pinned,
                    'reviewed': reviewed, 'confidence': conf,
                    'score': n * 10 + (5 if pinned else 0) + conf,
                    'promoted': promoted})
    out.sort(key=lambda r: -r['score'])
    return out


def _approved_texts():
    return {t for t in _c.load_settings().get('conventions_approved') or [] if isinstance(t, str)}


def collect_conventions():
    """The rules that qualify for the global CLAUDE.md. Each carries `approved`:
    only approved ones are written there.

    Returns [{'text','score','projects','pinned','approved'}] — objects, not tuples: the
    old (summary, score) pair JSON-serialized as an array and the GUI rendered
    it through JSON.stringify, so the one time this feature produced output it
    displayed as `["...",30]`."""
    approved = _approved_texts()
    return [{'text': r['text'], 'score': r['score'], 'projects': r['projects'],
             'pinned': r['pinned'], 'approved': r['text'] in approved}
            for r in _candidates() if r['promoted']][:MAX_CONVENTIONS]


def approve_convention(text, cfgdir=None):
    return approve_convention_status(text, cfgdir)[0]


def approve_convention_status(text, cfgdir=None):
    """The owner's approval of one promoted lesson: only approved lessons are
    written to the global CLAUDE.md. Matched by exact text, then the file is synced.
    Returns (stored, synced): stored is the approval saved in settings, synced is
    whether the global CLAUDE.md was written."""
    if not (text or '').strip():
        return False, False
    from .config import SETTINGS_EDIT, load_settings, save_settings
    with SETTINGS_EDIT:
        s = load_settings()
        cur = [t for t in s.get('conventions_approved') or [] if isinstance(t, str)]
        if text not in cur:
            cur.append(text)
        s['conventions_approved'] = cur
        if not save_settings(s):
            return False, False
    if not load_settings().get('conventions_to_global', True):
        return True, True       # the setting is off: nothing to write, by design
    return True, bool(sync_to_global(cfgdir))


def near_misses(limit=8):
    """What did NOT qualify, and the one fact that would change that."""
    out = []
    for r in _candidates():
        if r['promoted']:
            continue
        n = r['projects']
        need = (MIN_PROJECTS if r['reviewed'] else MIN_PROJECTS_UNREVIEWED) - n
        more = f"needs {need} more, or " if need > 0 else ''
        out.append({
            'text': r['text'], 'projects': n,
            'why': f"seen in {n} project{'' if n == 1 else 's'} — "
                   f"{more}pin it to promote it now",
        })
    return out[:limit]


def pin_convention(text):
    """Pin every lesson that clusters with `text`, wherever it lives.

    Pinning is the manual override the promotion rules already respect, so this
    is the one action that turns a near-miss into a convention immediately. It
    pins in EVERY project the rule appears in, because the clustering is what
    made it a candidate and pinning one copy would leave the others to decay.
    Returns the number of lessons pinned."""
    want = _tokens(text or '')
    if not want:
        return 0
    n = 0
    for _key, g, ppath, folder in _iter_project_graphs():
        touched = 0
        for e in _live_lessons(g):
            if _same_rule(_tokens(e['summary']), want) and e.get('status') != 'pinned':
                e['status'] = 'pinned'
                touched += 1
        if touched:
            from .memory import save_memory
            if save_memory(ppath, folder, g):
                n += touched
    return n


def build_block():
    convs = [c for c in collect_conventions() if c['approved']]
    if not convs:
        return ''
    lines = ["## Conventions (archeus — learned across your projects)"]
    for c in convs:
        line = "- " + ' '.join(render.clean(redact(c['text'])).replace('<!--', '<!- -').split())
        if tokens_estimate('\n'.join(lines + [line])) > MAX_TOKENS:
            break
        lines.append(line)
    return '\n'.join(lines) if len(lines) > 1 else ''   # a bare heading is no block


# ponytail: one lock for every sync_to_global call; provision and mcp writers of the
# same file are not covered, per-file locking if they start racing
_SYNC_LOCK = threading.RLock()


def sync_to_global(cfgdir=None):
    """Write/replace the CONVENTIONS block in ~/.claude/CLAUDE.md. Only that
    block is touched. Returns True if written. Gated by conventions_to_global."""
    with _SYNC_LOCK:
        return _sync_to_global(cfgdir)


def _sync_to_global(cfgdir):
    from .config import load_settings, _CONV_START, _CONV_END, global_claude_md_for
    global_claude_md = global_claude_md_for(cfgdir)
    if not load_settings().get('conventions_to_global', True):
        return False
    from .claude_md import block_span, splice_block, well_formed
    block_body = build_block()
    old = ''
    if os.path.isfile(global_claude_md):
        try:
            with open(global_claude_md, encoding='utf-8-sig', newline='') as f:
                old = f.read()
        except Exception as e:
            # type and strerror only: str(e) carries the account-home path
            _c.log.warning('conventions: CLAUDE.md cannot be read (%s: %s); not rewritten',
                           type(e).__name__, getattr(e, 'strerror', None) or '')
            return False   # its text is unknown: not ours to replace
    span = block_span(old, _CONV_START, _CONV_END)
    if not well_formed(old, _CONV_START, _CONV_END):
        # a stray start or end marker: appending or splicing would leave the file
        # unbalanced for every later sync, so refuse, and say why
        _c.log.warning('conventions: CLAUDE.md has stray CONVENTIONS markers; not rewritten')
        return False
    if not block_body:
        # nothing to promote — strip any existing block, leave the rest
        if span is None:
            return False
        new = splice_block(old, span, '').rstrip('\n') + '\n'
    else:
        from .config import generated_note
        note = generated_note('conventions that recur across your projects',
                              "archeus's Global CLAUDE.md page")
        section = f"{_CONV_START}\n{note}\n{block_body}\n{_CONV_END}"
        if span:
            new = splice_block(old, span, section)
        elif old.strip():
            new = old.rstrip('\n') + '\n\n' + section + '\n'
        else:
            new = section + '\n'
    if new == old:
        return True
    os.makedirs(os.path.dirname(global_claude_md), exist_ok=True)
    if not _c.write_atomic(global_claude_md, new):
        _c.log.error('conventions: global write failed')
        return False
    return True
