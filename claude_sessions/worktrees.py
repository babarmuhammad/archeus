"""The worktree board: which agent is working where, and on what.

Every tool in the parallel-agent category — Conductor, Crystal/Nimbalyst, Claude
Squad, ccpm, vibe-kanban — is built on the same idea: run several agents at once
in isolated git worktrees, then review and merge the diffs in one place.
archeus could already *launch* into a worktree (`-w`) and had no idea what
happened next.

WHAT THIS IS NOT
----------------
Not a clone of Conductor. About 70% of the parts were already here — worktree
launch, background jobs with approval gates, `diffview`, multi-account, and the
semantic memory — and what was missing is only the view that joins them up.

The join is the interesting bit and it is one nobody else can make: archeus
knows which SESSION is in which worktree, because it knows both. A session's
transcript records its `cwd`; a worktree is a path. Match them and the board can
say "the refactor is running in ../wt-refactor, it has touched 9 files, and it
last spoke 40 seconds ago" — which is the question you actually have when three
agents are running.

And the differentiator none of the others have: every one of those sessions
reads the same semantic memory, so they are not each rediscovering the codebase.

COST
----
`git worktree list --porcelain` per project and a stat of each session's
transcript. No transcript parsing in the listing path — that happens only when
you open one.
"""

import os
import re
import stat
import time
from concurrent.futures import ThreadPoolExecutor, wait

from . import config as _c
from . import proc
from . import store
from .repos import _git      # module-level name so tests can still monkeypatch it
from .repos import _gitdir

#: a session whose transcript moved inside this window is "live" in its worktree
LIVE_WINDOW = 600

#: git state for many repos at once — the wall clock is one repo, not their sum
BOARD_WORKERS = 8
#: the whole board waits this long for its repos; a repo still running after it is left out, flagged partial
BOARD_DEADLINE_S = 20

#: above this many worktrees in one repo the overlap check is skipped: it costs
#: two git calls per worktree and the board is meant to open in one click
OVERLAP_MAX_TREES = 12

#: shared paths listed per pair; the count is always the full number
OVERLAP_SHOW = 5


#: git prints a non-ASCII path as an escaped, quoted string unless told not to, and
#: `status` and `diff` would then spell the same file two ways
_PLAIN = ['-c', 'core.quotepath=off']

#: git C-quotes a name holding `"`, `\` or a control character, even with quotepath off
_C_ESCAPES = {b'a': b'\a', b'b': b'\b', b't': b'\t', b'n': b'\n', b'v': b'\v',
              b'f': b'\f', b'r': b'\r', b'"': b'"', b'\\': b'\\'}


def _unquote(name):
    if len(name) < 2 or name[0] != '"' or name[-1] != '"':
        return name
    unescape = lambda m: bytes([int(m[1], 8)]) if len(m[1]) == 3 else _C_ESCAPES.get(m[1], m[1])
    return re.sub(rb'\\([0-7]{3}|.)', unescape, name[1:-1].encode()).decode(errors='replace')


def list_worktrees(project_path):
    """[{path, branch, head, bare, detached, main}] for a repo, or []."""
    out = _git(['worktree', 'list', '--porcelain'], project_path)
    if not out:
        return []
    trees, cur = [], {}
    for line in out.replace('\r\n', '\n').split('\n'):
        if not line.strip():
            if cur.get('path'):
                trees.append(cur)
                cur = {}
            continue
        key, _, val = line.partition(' ')
        if key == 'worktree':
            # an empty value is no tree: normpath('') is '.', so the entry is dropped here
            cur = {'path': os.path.normpath(val), 'branch': '', 'head': '',
                   'detached': False, 'bare': False} if val else {}
        elif key == 'HEAD':
            cur['head'] = val[:8]
        elif key == 'branch':
            cur['branch'] = val.removeprefix('refs/heads/')
        elif key == 'detached':
            cur['detached'] = True
        elif key == 'bare':
            cur['bare'] = True
    if cur.get('path'):
        trees.append(cur)
    # the first entry is always the main working tree
    for i, t in enumerate(trees):
        t['main'] = (i == 0)
    return trees


def _dirty_files(path):
    """Paths with uncommitted work, or None. Untracked directories are listed file by
    file and a rename counts as both its paths."""
    out = _git(_PLAIN + ['status', '--porcelain', '-z', '-uall'], path)
    if out is None:
        return None
    # -z: each record is "XY path" then NUL; an index rename/copy is "XY new" NUL "old" NUL,
    # and names are never C-quoted, so a name holding ' -> ' or '"' is taken as is
    paths, recs, i = [], out.split('\0'), 0
    while i < len(recs):
        rec = recs[i]
        i += 1
        if not rec.strip():
            continue
        if rec[0] in 'RC' and i < len(recs):
            paths.extend([recs[i], rec[3:]])
            i += 1
        else:
            paths.append(rec[3:])
    return paths


def dirty(path):
    """(changed_files, insertions_estimate) for uncommitted work, or (None, 0) when
    git could not say."""
    files = _dirty_files(path)
    return (len(files), 0) if files is not None else (None, 0)


def _changed_files(path, main_head, dirty_files):
    """Every file a worktree changed against its merge-base with `main_head` (a full
    sha), plus its dirty ones; `None` when git could not say. Renames are not
    detected, so both sides of one are listed. The main tree has no base of its own."""
    out = _git(_PLAIN + ['diff', '--name-only', '--no-renames', f'{main_head}...HEAD'],
               path) if main_head else ''
    if out is None or dirty_files is None:
        return None
    return {_unquote(f) for f in out.split('\n') if f} | set(dirty_files)


def _overlaps(changed):
    """[{a, b, count, files}] for every pair of paths in `changed` ({path: files})
    that share files. Compared with `normcase`, so `Src/A.py` and `src/a.py`
    are one file on Windows; the paths shown are the first tree's spelling."""
    keyed = {p: {os.path.normcase(f): f for f in fs} for p, fs in changed.items()
             if fs is not None}
    paths = list(keyed)
    out = []
    for i, a in enumerate(paths):
        for b in paths[i + 1:]:
            both = sorted(set(keyed[a]) & set(keyed[b]))
            if both:
                out.append({'a': a, 'b': b, 'count': len(both),
                            'files': [keyed[a][f] for f in both[:OVERLAP_SHOW]]})
    return out


def ahead_behind(path, base='HEAD@{upstream}'):
    """(ahead, behind) against the upstream; (None, None) when git cannot say, which
    includes a branch with no upstream."""
    out = _git(['rev-list', '--left-right', '--count', f'{base}...HEAD'], path)
    if not out:
        return None, None
    try:
        behind, ahead = out.split()[:2]
        return int(ahead), int(behind)
    except Exception:
        return None, None


def _key(p):
    """One path, one key, on both sides of the board join.

    normcase+normpath alone missed every project reached through a symlink:
    the transcript records the cwd the user opened, `git worktree list`
    prints the path git resolved, and only realpath brings the two together.
    A path that does not exist is keyed as spelled (nothing to resolve).
    """
    try:
        if os.path.exists(p):
            p = os.path.realpath(p)
    except OSError:                      # a link loop must not lose the row
        pass
    return os.path.normcase(os.path.normpath(p))


def _sessions_by_cwd(project_path, proj_folder):
    """{normalised cwd -> newest session touching it}.

    The join that makes this a BOARD rather than a list of directories. A
    transcript records the cwd it ran in, so a worktree path resolves to the
    session working in it — which is the thing you want to know and the thing
    only a tool that owns both halves can answer.
    """
    from .sessions import account_folders_for, scan_sessions
    from .stats import get_session_stats_cached
    out = {}
    try:
        enc = os.path.basename(proj_folder or '')
        folders = account_folders_for(enc) if enc else []
    except Exception:
        folders = []
    for acct, folder in folders:
        try:
            rows = scan_sessions(folder)
        except Exception:
            continue
        for mtime, sid, _preview, count in rows:
            try:
                st = get_session_stats_cached(store.transcript_path(folder, sid))
            except Exception:
                continue
            cwd = (st.get('cwd') or '').strip()
            if not cwd:
                continue
            key = _key(cwd)
            prev = out.get(key)
            if prev and prev['mtime'] >= mtime:
                continue
            out[key] = {'sid': sid, 'mtime': mtime, 'account': acct,
                        'msgs': count, 'branch': st.get('branch', ''),
                        'title': st.get('title', ''), 'cfgdir':
                            os.path.dirname(os.path.dirname(folder))}
    return out


def board(project_path, proj_folder=None, by_cwd=None):
    """Everything the board renders, in one call.

    {worktrees: [{path, name, branch, head, main, dirty, ahead, behind,
    session}], overlaps: [{a, b, count, files}], repo} where `session` is the
    newest session running in that worktree, or None. `overlaps` is advisory:
    each pair of worktrees whose changes since the merge-base with the main worktree's
    HEAD (a bare main repo's default branch), plus dirty files, share files;
    `overlaps_skipped` is set instead when there are more than OVERLAP_MAX_TREES
    worktrees. `dirty`, `ahead` and `behind` are None where git could not say.

    `by_cwd` lets a multi-repo caller scan sessions ONCE and share the result;
    left alone it scans for itself, which is what the single-repo path does.
    """
    trees = list_worktrees(project_path)
    if not trees:
        # git could not list this repo: a separate state from "not a repo", so the board can show it
        return {'worktrees': [], 'repo': 'unavailable'}
    if by_cwd is None:
        by_cwd = _sessions_by_cwd(project_path, proj_folder)
    now = time.time()
    rows = []
    changed = {}
    check = sum(not t.get('bare') for t in trees) <= OVERLAP_MAX_TREES
    base = ((_git(['rev-parse', 'HEAD'], trees[0]['path']) or '').strip()
            if check else '')
    for t in trees:
        if t.get('bare'):
            continue
        key = _key(t['path'])
        s = by_cwd.get(key)
        files = _dirty_files(t['path'])
        n_dirty = None if files is None else len(files)
        if check:
            changed[t['path']] = _changed_files(
                t['path'], '' if t['main'] else base, files)
        ahead, behind = ahead_behind(t['path'])
        if s:
            age = now - s['mtime']
            s = dict(s, age=int(age), live=age < LIVE_WINDOW)
        rows.append({
            'path': t['path'],
            'name': os.path.basename(t['path']) or t['path'],
            'branch': t['branch'] or (t['head'] and 'detached @ ' + t['head']),
            'head': t['head'], 'main': t['main'],
            'dirty': n_dirty, 'ahead': ahead, 'behind': behind,
            'session': s,
        })
    # live first, then dirtiest, then the main tree last — the board is for
    # finding the one that needs you, not for browsing directories
    rows.sort(key=lambda r: (r['main'],
                             not (r['session'] or {}).get('live'),
                             -(r['dirty'] or 0)))
    out = {'worktrees': rows, 'repo': True, 'overlaps': _overlaps(changed),
           # git could not list these trees' changes, so "no overlap" would be a guess
           'overlaps_unknown': sorted(p for p, fs in changed.items() if fs is None)}
    if not check:
        out['overlaps_skipped'] = True
    return out


def project_board(root, proj_folder=None):
    """The board for a project that may hold MANY repos.

    A project is often a parent directory — `D:/repos` holds 15 repos, one of
    which carries 7 submodules — and `git worktree list` in such a directory
    simply fails, which is why the tab used to say "not a git repository".

    Three things make this cheap enough to be one click:
      · the session scan runs ONCE and is shared, not per repo (it walks every
        transcript, so per-repo would dominate everything else here)
      · the repos are polled in parallel; the wall clock is the slowest single
        repo rather than their sum
      · every repo's state is written back to the shared cache, so the next
        statusline turn is free

    A submodule never gets `git worktree list`: run inside one, it reports the
    GITDIR (`…/.git/modules/<name>`) rather than the working directory, which
    would silently break the session-to-path join.
    """
    from . import repos as _repos
    try:
        from .connections import _discover_repos
        found = _discover_repos(os.path.abspath(root), proj_folder)
    except Exception:
        found = _repos.find_git_repos(root)
    if not found:
        return {'repo': False, 'repos': [], 'root': root}

    shared = _sessions_by_cwd(root, proj_folder)
    kinds = {p: _repos.classify(p) for p in found}

    def one(path):
        if kinds.get(path) == 'submodule':
            st = _repos.state(path)
            # git did not answer now (old cached numbers are not current) or never did
            unread = st.get('failed') or (st['stale'] and not st['head'])
            return {'worktrees': [{
                'path': path, 'name': os.path.basename(path) or path,
                'branch': st['branch'] or (st['head'] and 'detached @ ' + st['head']),
                'head': st['head'], 'main': True,
                'dirty': None if unread else st['dirty'],
                'ahead': None if unread else st['ahead'],
                'behind': None if unread else st['behind'],
                'session': shared.get(_key(path)),
            }], 'repo': True}
        return board(path, proj_folder, by_cwd=shared)

    pool = ThreadPoolExecutor(max_workers=BOARD_WORKERS)
    futures = [pool.submit(one, path) for path in found]
    done, _ = wait(futures, timeout=BOARD_DEADLINE_S)
    pool.shutdown(wait=False, cancel_futures=True)
    # a completed-with-exception future is as unmeasured as a timed-out one: dropped, counted
    ok = [f for f in futures if f in done and f.exception() is None]
    boards = [f.result() if f in ok else None for f in futures]

    by_path = {}
    for path, b in zip(found, boards):
        if b is None:
            continue
        trees = b.get('worktrees') or []
        unavailable = b.get('repo') == 'unavailable'
        if not trees and not unavailable:
            continue
        main = next((t for t in trees if t.get('main')), trees[0] if trees else {})
        by_path[path] = {
            'path': path, 'name': os.path.basename(path) or path,
            'kind': kinds.get(path) or 'repo',
            'branch': main.get('branch', ''), 'head': main.get('head', ''),
            'dirty': None if unavailable else main.get('dirty', 0),
            'ahead': None if unavailable else main.get('ahead', 0),
            'behind': None if unavailable else main.get('behind', 0),
            'worktrees': trees, 'children': [],
            'overlaps': b.get('overlaps', []),
            'overlaps_skipped': b.get('overlaps_skipped', False),
            'overlaps_unknown': b.get('overlaps_unknown', []),
            'unavailable': unavailable,
        }

    # nest by longest path prefix — the same shape connections._cluster_of uses
    tops, ordered = [], sorted(by_path, key=len)
    for path in ordered:
        parent = next((p for p in reversed(ordered)
                       if p != path and path.startswith(p + os.sep)), None)
        (by_path[parent]['children'] if parent else tops).append(by_path[path])

    for entry in by_path.values():
        entry['sublabel'] = ('submodules'
                             if os.path.isfile(os.path.join(entry['path'], '.gitmodules'))
                             else 'nested repos')

    def live(entry):
        return any((t.get('session') or {}).get('live') for t in entry['worktrees'])

    tops.sort(key=lambda e: (not live(e), -(e['dirty'] or 0), e['name'].lower()))
    # a repo git did not answer for was never measured: it must not reach the cache
    _repos.remember({e['path']: e for e in by_path.values() if e['dirty'] is not None})
    return {'repo': True, 'root': root, 'repos': tops,
            'multi': len(by_path) > 1, 'partial': len(ok) < len(futures)}


def diff(path, staged=False):
    """The uncommitted diff of one worktree, for review before merging."""
    args = ['diff', '--stat=200', '--patch']
    if staged:
        args.insert(1, '--cached')
    return _git(args, path) or ''


def _enclosing_gitdir(path):
    """The git directory git itself uses from *path*: the nearest `.git` walking up,
    so a project folder inside a repo finds that repo's MERGE_HEAD."""
    p = os.path.abspath(path)
    while not os.path.exists(os.path.join(p, '.git')):
        parent = os.path.dirname(p)
        if parent == p:
            return ''
        p = parent
    return _gitdir(p)


def _merge_head_is_ours(merge_head, project_path, branch):
    """MERGE_HEAD names the commit of the branch this call tried to merge. A merge another
    process started during ours points at its own commit, and is left alone."""
    try:
        with open(merge_head, encoding='utf-8', errors='replace') as f:
            theirs = f.read().strip()
    except OSError:
        return False
    ours = (_git(['rev-parse', '--verify', '--quiet', branch + '^{commit}'], project_path) or '').strip()
    return bool(ours) and theirs == ours


def merge_into_main(project_path, branch):
    """Merge a worktree's branch into the current branch of the main tree.

    Gated by the caller through `diffview.confirm` — the same approval path
    every other write in archeus goes through — so nothing here decides on
    its own that a merge is a good idea. `--no-ff` keeps the parallel work
    legible as its own line in the history, which is the whole reason it was
    run in a separate worktree.
    """
    # a ref beginning `-` is an option, not a branch — and this one arrives from
    # a request body
    # plus git's ref-name rules that merge would otherwise pass on: control characters,
    # ~^:?*[\ , '..' and '@{' (spaces and shell metacharacters stay allowed: pinned)
    if (not isinstance(branch, str) or not branch or branch.startswith('-') or len(branch) > 200
            or re.search(r'[\x00-\x1f\x7f~^:?*\[\\]|\.\.|@\{', branch)):
        return False, 'not a branch name'
    # sampled before the merge: a merge already in progress makes ours fail too, and
    # aborting that would throw away the user's own conflict resolution
    gitdir = _enclosing_gitdir(project_path)
    merge_head = os.path.join(gitdir, 'MERGE_HEAD') if gitdir else None
    was_merging = bool(merge_head) and os.path.exists(merge_head)
    out = _git(['merge', '--no-ff', '--no-edit', '--', branch],
               project_path, timeout=60)
    if out is None:
        timed_out = proc.timed_out()
        if merge_head and not was_merging and _merge_head_is_ours(merge_head, project_path, branch):
            if _git(['merge', '--abort'], project_path, timeout=30) is None:
                return False, (f'merge of {branch} failed and the rollback failed too: the '
                               f'tree may still be mid-merge — run git merge --abort in '
                               f'{project_path}')
            return False, (f'merge of {branch} timed out — rolled back' if timed_out
                           else f'merge of {branch} failed (conflicts) — rolled back')
        # a merge left behind that was not rolled back (MERGE_HEAD unreadable, dangling, or
        # another merge's): the tree is mid-merge, and the message has to say so
        left_behind = bool(merge_head) and not was_merging and os.path.lexists(merge_head)
        if left_behind and timed_out:
            return False, (f'merge of {branch} timed out and the tree is mid-merge — run git '
                           f'merge --abort in {project_path}')
        if left_behind:
            return False, (f'merge of {branch} failed and the tree is mid-merge — run git merge '
                           f'--abort in {project_path}')
        if timed_out:
            # MERGE_HEAD is gone once the merge commits, so a slow post-merge hook leaves no
            # marker: the timeout cannot prove that nothing was committed
            return False, (f'merge of {branch} timed out — outcome unconfirmed, check git log '
                           f'in {project_path}')
        if was_merging:
            # git refuses a merge while another is open: nothing merged, nothing aborted
            return False, (f'merge of {branch} refused: a merge was already in progress in '
                           f'{project_path} — nothing merged or aborted; finish or abort it first')
        return False, f'merge of {branch} failed (conflicts, or not a repo)'
    return True, out.strip()[:400] or f'Merged {branch}'


_REPARSE = 0x400      # FILE_ATTRIBUTE_REPARSE_POINT: a junction or a symlink
_DIRECTORY = 0x10     # FILE_ATTRIBUTE_DIRECTORY: a junction or directory link is removed by rmdir


def _is_link(st):
    return bool(getattr(st, 'st_file_attributes', 0) & _REPARSE) or stat.S_ISLNK(st.st_mode)


def _inner_links(root):
    """Every link entry under *root*. A link is listed, never entered."""
    links, stack = [], [root]
    while stack:
        with os.scandir(stack.pop()) as entries:
            for e in entries:
                if _is_link(e.stat(follow_symlinks=False)):
                    links.append(e.path)
                elif e.is_dir(follow_symlinks=False):
                    stack.append(e.path)
    return links


def _unlink_inner(link, root):
    """Remove one link entry as a link, never its target. Refuses an entry that is not a
    link, or whose folder is not inside *root*."""
    parent = os.path.normcase(os.path.realpath(os.path.dirname(link)))
    base = os.path.normcase(os.path.realpath(root))
    if parent != base and not parent.startswith(base + os.sep):
        raise OSError('link outside the worktree')
    st = os.lstat(link)
    if not _is_link(st):
        raise OSError('not a link')
    if getattr(st, 'st_file_attributes', 0) & _DIRECTORY:
        os.rmdir(link)                  # a junction or directory link: removes the link only
    else:
        os.unlink(link)


def link_refusal(path):
    """Why the worktree at *path* cannot be removed at all, or None. Removal deletes what a
    junction or symlink points to, and Python 3.10 does not call a junction a link, so
    the test reads the reparse attribute. The path itself must not be a link and must be
    spelled as its real path. Read only: the links inside are handled by clear_links,
    which every removal path calls right before git runs."""
    if not os.path.lexists(path):
        return None                     # no folder, so no link to follow
    if os.path.islink(path) or getattr(os.lstat(path), 'st_file_attributes', 0) & _REPARSE:
        return 'the worktree path is a junction or link — nothing removed'
    if os.path.normcase(os.path.realpath(path)) != os.path.normcase(os.path.abspath(path)):
        return 'the worktree path goes through a junction or link — nothing removed'
    return None


def link_left(path):
    """True when a junction or link is still inside the worktree at *path* (or cannot be
    read, which counts as left). Read only."""
    if not os.path.lexists(path):
        return False
    try:
        return bool(_inner_links(os.path.abspath(path)))
    except OSError:
        return True


def clear_links(path):
    """Remove every junction or link inside the worktree at *path*, each as a link, never
    its target (owner Q73), so git then deletes only the worktree's own files. Call it
    right before git removes the worktree, after every other refusal has passed: a
    refused removal must leave the links in place. Returns a refusal or None."""
    if not os.path.lexists(path):
        return None                     # no folder, so no link inside
    root = os.path.abspath(path)
    try:
        links = _inner_links(root)
    except OSError:
        return 'could not read the worktree — nothing removed'
    for link in links:
        try:
            _unlink_inner(link, root)
        except OSError:
            return 'could not remove a junction or link in the worktree — the worktree is kept'
    return None


def remove(path, force=False):
    """Drop a worktree. Refuses to discard uncommitted work unless forced."""
    # an absolute path cannot be read as an option (`--force`) or resolve to a sibling
    # of the caller's cwd; git's usage line for `worktree remove` shows no `--`
    if not os.path.isabs(path):
        return False, 'worktree path must be absolute — nothing removed'
    path = os.path.normpath(path)       # a trailing separator made dirname the tree itself
    refusal = link_refusal(path)        # before any git call: git follows a junction's target
    if refusal:
        return False, refusal
    n_dirty, _ = dirty(path)
    if n_dirty is None:
        return False, 'could not read the worktree state — nothing removed'
    if n_dirty and not force:
        return False, f'{n_dirty} uncommitted change(s) — nothing removed'
    trees = list_worktrees(path)
    linked = [t['path'] for t in trees if not t['main']]
    if _key(path) not in {_key(p) for p in linked}:
        return False, 'not a linked worktree git lists — nothing removed'
    main = next((t['path'] for t in trees if t['main']), None)
    if main is None:
        return False, 'git does not name the main worktree — nothing removed'
    refusal = clear_links(path)         # last: every refusal above leaves the links alone
    if refusal:
        return False, refusal
    args = ['worktree', 'remove']
    if force:
        args.append('--force')
    # git refuses to remove a worktree from a folder beside its repo, so it runs in the main tree
    out = _git(args + [path], main, timeout=30)
    if out is None:
        return _after_refusal(path, main)
    return True, f'Removed {os.path.basename(path)}'


def _after_refusal(path, main):
    """Say what a refused removal left: one new listing, read from the main tree (the
    folder's own .git file may be gone). A listed folder with its .git file is whole; a
    listed folder without one is partly deleted; a folder git no longer lists still
    holds files."""
    base = 'git refused to remove that worktree'
    has_files = os.path.lexists(path)
    trees = list_worktrees(main)
    if not any(t['main'] for t in trees):
        return False, (f'{base}; git could not list the worktrees, so the state of '
                       f'{path} is unknown') if has_files else base
    registered = _key(path) in {_key(t['path']) for t in trees if not t['main']}
    if registered:
        if not has_files:
            return False, base
        if os.path.isfile(os.path.join(path, '.git')):
            return False, f'{base}; it is still registered and whole: {path}'
        return False, (f'{base}; it is registered but partly removed: {path}. Close what '
                       'holds a file in it, then retry')
    if not has_files:
        return True, f'Removed {os.path.basename(path)}'
    return False, (f'{base}; it is gone from the worktree list but files are left in {path}. '
                   'Close what holds a file in it, then delete that folder')
