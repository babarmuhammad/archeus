"""The worktrees of one repository, listed and compared (inventory row 47, first half).
Read-only: nothing here writes, and git runs only through the node's guarded call.

The list is read from git's own records (`<common>/worktrees/*`), not asked of
`git worktree list`: that command looks at every folder a record names, a network share
included. A folder is judged from its text first, then its links, and only then read."""

import hashlib
import os
import re
import stat
import time
from concurrent.futures import ThreadPoolExecutor

from ...infra import folders
from ..application import lifecycle
from ..domain import entities, states
from ..sessions.service import (DIFF_BYTES, DIFF_LINE_CHARS, DIFF_SHOWN, _NotShown, _shown_path,
                                drawn, masked)
from .inspection import path_key

#: bounds, each said in the answer when it was hit
TREES, FILES, SHARED_SHOWN = 32, 2000, 5
#: seconds: the whole list or comparison (under the terminal client's 10 s read, or a slow
#: repository reads there as Core being away), and one git question
SECONDS, GIT_SECONDS = 8, 8
#: a comparison: bytes of patch read, files drawn, characters redacted in all
DIFF_READ, DIFF_FILES, DIFF_REDACT = 4 * 1024 * 1024, 200, 2 * DIFF_BYTES
STATUS_READ = 4 * 1024 * 1024
OF = ('working', 'staged', 'branch')
_RECORD_BYTES = 64 * 1024
_MAIN = 'main-worktree/HEAD'        # git's name for the main worktree's HEAD, bare or not
_BARE = re.compile(r'(?im)^\s*bare\s*=\s*true\s*$')
_WORKTREE_KEY = re.compile(r'(?im)^\s*worktree\s*=\s*(.+?)\s*$')


class _Late(Exception):
    pass


def _read(path):
    """A small record file of git's, or '' when it is not a plain readable file."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return ''
        with open(path, 'rb') as f:
            return f.read(_RECORD_BYTES).decode('utf-8', 'replace')
    except OSError:
        return ''


def _state(path):
    """'ok', 'network', 'link' or 'gone' for a folder git's records name."""
    if folders._refusal(path) or folders._leads_away(path):
        return 'network'
    if not os.path.lexists(path):
        return 'gone'
    from ...node.local import _reparse_free     # local: top-level loads subprocess
    try:
        _reparse_free(path)
    except OSError:
        return 'link'
    return 'ok'


def _gitdir(root):
    """The git directory the folder *root* names, from its text; None when it names none."""
    dot = os.path.join(root, '.git')
    try:
        st = os.lstat(dot)
    except OSError:
        return None
    if stat.S_ISDIR(st.st_mode):
        # a junction is a directory too: it is not followed to see where it goes
        return None if getattr(st, 'st_file_attributes', 0) & 0x400 else dot
    text = _read(dot)
    if not text.startswith('gitdir: '):
        return None
    return os.path.normpath(os.path.join(root, text[8:].strip()))


def _same(a, b):
    if os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b)):
        return True
    return _state(a) == 'ok' and path_key(a) == path_key(b)


def _head(record):
    head = _read(os.path.join(record, 'HEAD')).strip()
    if head.startswith('ref: refs/heads/'):
        return head[16:], False
    return head[:8], bool(head)


def records(repo_path):
    """(status, trees, cut): the worktrees git has on record for the repository at
    *repo_path*, the main one first. No folder of theirs is read unless it may be."""
    state = _state(repo_path)
    if state != 'ok':
        return ('missing' if state == 'gone' else state), [], False
    gitdir = _gitdir(repo_path)
    if gitdir is None or _state(gitdir) != 'ok':
        return ('network' if gitdir and _state(gitdir) == 'network' else 'unreadable'), [], False
    named = _read(os.path.join(gitdir, 'commondir')).strip()
    common = os.path.normpath(os.path.join(gitdir, named)) if named else gitdir
    if _state(common) != 'ok':
        return 'unreadable', [], False
    # what is read below the common directory must not be a link either
    for inner in (('worktrees',), ('objects', 'info')):
        if _state(os.path.join(common, *inner)) not in ('ok', 'gone'):
            return 'link', [], False
    for line in _read(os.path.join(common, 'objects', 'info', 'alternates')).splitlines():
        if folders._away(line):
            return 'network', [], False
    config = _read(os.path.join(common, 'config'))
    bare = bool(_BARE.search(config))
    if os.path.basename(common) == '.git':
        main = os.path.dirname(common)
    elif bare:
        main = common
    elif _same(gitdir, common):                  # a submodule, or a separate git directory
        main = repo_path
    else:
        set_to = _WORKTREE_KEY.search(config)
        main = os.path.normpath(os.path.join(common, set_to[1])) if set_to else common

    def entry(path, record, locked):
        branch, detached = _head(record)
        return {'path': path, 'main': record == common, 'branch': '' if detached else branch,
                'head': branch if detached else '', 'detached': detached, 'locked': locked,
                'state': _state(path), 'record': record}

    first = entry(main, common, False)
    if first['state'] == 'ok':
        if bare:
            first['state'] = 'bare'
        else:
            dot = _gitdir(main)
            if dot is None or not _same(dot, common):
                first['state'] = 'unreadable'
    trees = [first]
    try:
        with os.scandir(os.path.join(common, 'worktrees')) as it:
            names = sorted(e.name for e in it)
    except FileNotFoundError:
        names = []
    except OSError:
        return 'unreadable', [], False
    for name in names[:TREES - 1]:
        record = os.path.join(common, 'worktrees', name)
        if _state(record) != 'ok':
            continue
        dot = _read(os.path.join(record, 'gitdir')).strip()
        if not dot:
            continue
        path = os.path.dirname(os.path.normpath(os.path.join(record, dot)))
        t = entry(path, record, os.path.lexists(os.path.join(record, 'locked')))
        if t['state'] == 'ok':
            # git follows the folder's own `.git`: one that names anything but this
            # record would send it elsewhere
            points = _gitdir(path)
            if os.path.isdir(os.path.join(path, '.git')) or points is None \
                    or not _same(points, record):
                t['state'] = 'unreadable'
        trees.append(t)
    return 'ok', trees, len(names) > TREES - 1


def tree_id(repo_id, path):
    return hashlib.sha256(('%s\0%s' % (repo_id, os.path.normcase(os.path.normpath(path)))).encode(
        'utf-8', 'surrogatepass')).hexdigest()[:24]


def _git(path, args, deadline, max_bytes=STATUS_READ):
    from ...node.local import LocalNode         # local: top-level loads subprocess
    left = deadline - time.monotonic()
    if left <= 0:
        raise _Late
    got = LocalNode.tree_git(path, args, timeout=min(GIT_SECONDS, left), max_bytes=max_bytes)
    if got is None and time.monotonic() >= deadline:
        raise _Late
    return got


def _status(path, deadline):
    """{oid, branch, ab, files, untracked, conflicted, cut} of one worktree, or None."""
    got = _git(path, ['status', '--porcelain=v2', '--branch', '-z', '-uall', '--no-renames',
                      '--ignore-submodules=all'], deadline)
    if got is None:
        return None
    out = {'oid': '', 'branch': '', 'ab': None, 'files': [], 'untracked': [], 'conflicted': [],
           'cut': got[1]}
    records_ = got[0].split('\0')[:-1]           # a cut output ends inside a record
    for rec in records_:
        if rec.startswith('# branch.oid '):
            out['oid'] = rec[13:]
        elif rec.startswith('# branch.head '):
            out['branch'] = rec[14:]
        elif rec.startswith('# branch.ab '):
            out['ab'] = tuple(abs(int(x)) for x in rec[12:].split()[:2])
        elif rec.startswith('? '):
            out['files'].append(rec[2:])
            out['untracked'].append(rec[2:])
        elif rec.startswith('1 '):
            out['files'].append(rec.split(' ', 8)[8])
        elif rec.startswith('u '):
            out['files'].append(rec.split(' ', 10)[10])
            out['conflicted'].append(rec.split(' ', 10)[10])
    return out


def _measure(t, deadline):
    """Fills *t* from git and returns the files it changed, None when git could not say."""
    try:
        s = _status(t['path'], deadline)
        if s is None:
            t['state'] = 'unreadable'
            return None
        t['unborn'] = s['oid'] == '(initial)'
        t['detached'] = s['branch'] == '(detached)'
        t['branch'] = '' if t['detached'] else s['branch']
        t['head'] = '' if t['unborn'] else s['oid'][:8]
        t['changed'] = min(len(s['files']), FILES)
        t['changed_cut'] = s['cut'] or len(s['files']) > FILES
        files = set(s['files'])
        if t['main']:
            if s['ab']:
                (t['ahead'], t['behind']), t['against'] = s['ab'], 'upstream'
            return files
        if t['unborn']:
            return files
        counts = _git(t['path'], ['rev-list', '--left-right', '--count', _MAIN + '...HEAD'],
                      deadline)
        if counts is None:
            return None
        t['behind'], t['ahead'] = (int(x) for x in counts[0].split()[:2])
        t['against'] = 'main'
        if not t['ahead']:
            return files
        names = _git(t['path'], ['diff', '--name-only', '-z', '--no-renames', '--no-ext-diff',
                                 '--ignore-submodules=all', _MAIN + '...HEAD', '--'], deadline)
        return None if names is None or names[1] else files | set(filter(None, names[0].split('\0')))
    except _Late:
        t['state'] = 'timed_out'
        return None


def place(trees, key, rows_):
    """Each of *rows_* ((folder, what)) into the `key` list of the deepest worktree
    holding its folder. Compared as text: a recorded folder is never looked at."""
    norm = lambda p: os.path.normcase(os.path.normpath(p))
    for t in trees:
        t[key] = []
    held = sorted(trees, key=lambda t: -len(norm(t['path'])))
    for folder, what in rows_:
        here = norm(folder) if folder else ''
        for t in held:
            root = norm(t['path'])
            if here == root or here.startswith(root.rstrip(os.sep) + os.sep):
                t[key].append(what)
                break


def recorded(conn, repo_id):
    """(folder, live executions, open sessions) from Core's records."""
    from ...infra.db import rows
    repo = rows.get(conn, entities.Repository, repo_id)
    if repo is None:
        raise lifecycle.NotFound(repo_id)
    live = [s for s in states.states('execution') if s not in states.terminal('execution')]
    executions = [(r.entity.workdir, {'id': r.entity.id, 'mission_id': r.entity.mission_id,
                                      'state': r.entity.state})
                  for state in live
                  for r in rows.where(conn, entities.Execution, state=state)]
    sessions = [(r.entity.cwd, {'id': r.entity.id, 'state': r.entity.state,
                                'title': r.entity.title or ''})
                for r in rows.where(conn, entities.Session, state='OPEN')
                if not r.entity.deleted_at and not r.entity.archived_at]
    return repo.entity.path, executions, sessions


def listing(repo_id, path, executions, sessions, homes):
    status, trees, cut = records(path)
    shown = lambda p: _shown_path(p, '', homes)
    deadline = time.monotonic() + SECONDS
    for t in trees:
        t.update(unborn=False, changed=None, changed_cut=False, ahead=None, behind=None,
                 against=None)
    ready = [t for t in trees if t['state'] == 'ok']
    with ThreadPoolExecutor(max_workers=4) as pool:
        changed = dict(zip((tree_id(repo_id, t['path']) for t in ready),
                           pool.map(lambda t: _measure(t, deadline), ready)))
    place(trees, 'executions', executions)
    place(trees, 'sessions', sessions)
    overlaps = []
    ids = [i for i, files in changed.items() if files]
    keyed = {i: {os.path.normcase(f): f for f in changed[i]} for i in ids}
    for n, a in enumerate(ids):
        for b in ids[n + 1:]:
            both = sorted(set(keyed[a]) & set(keyed[b]))
            if both:
                overlaps.append({'a': a, 'b': b, 'count': len(both),
                                 'files': [shown(keyed[a][f]) for f in both[:SHARED_SHOWN]]})
    out = []
    for t in trees:
        out.append({
            'id': tree_id(repo_id, t['path']),
            'name': shown(os.path.basename(t['path']) or t['path']),
            'path': shown(t['path']), 'branch': shown(t['branch']),
            **{k: t[k] for k in ('head', 'main', 'state', 'detached', 'unborn', 'locked',
                                 'changed', 'changed_cut', 'ahead', 'behind', 'against',
                                 'executions')},
            'sessions': [dict(s, title=shown(s['title'])) for s in t['sessions']]})
    return {'status': status, 'trees': out, 'overlaps': overlaps,
            'overlaps_unknown': sorted(i for i, files in changed.items() if files is None),
            'trees_cut': cut, 'time_cut': any(t['state'] == 'timed_out' for t in trees),
            'bounds': {'trees': TREES, 'files': FILES, 'seconds': SECONDS}}


def _raw(out):
    """([(letter, name)], patch) of one `--patch-with-raw -z` answer."""
    files = []
    while out.startswith(':'):
        parts = out.split('\0', 2)
        if len(parts) < 3:                       # cut inside the list of names
            return files, ''
        files.append((parts[0].split()[-1][0], parts[1]))
        out = parts[2]
    return files, out.removeprefix('\0')


def _named(header):
    """The file a `diff --git a/X b/X` header is about (no renames: both sides are X)."""
    from claude_sessions.worktrees import _unquote
    both = header[len('diff --git '):]
    if both.endswith('"'):
        return _unquote(both[both.rindex(' "') + 1:])[2:]
    return both[2:2 + (len(both) - 5) // 2]


def _sections(patch):
    """[(name, lines)] of a patch, a file's two halves of a type change kept together."""
    out = []
    for line in patch.split('\n'):
        if line.startswith('diff --git ') and (not out or out[-1][0] != _named(line)):
            out.append((_named(line), []))
        elif out:
            out[-1][1].append(line)
    return out


def _sides(lines):
    """The whole old and new text of one file from its full-context patch, and whether
    git called it binary."""
    old, new, inside, last = [], [], False, ()
    for line in lines:
        if line.startswith('@@'):
            inside = True
        elif line.startswith('diff --git '):
            inside = False
        elif not inside:
            if line.startswith('Binary files '):
                return '', '', True
        elif line[:1] == '\\':                   # no newline at the end of the line before
            for side in last:
                side[-1] = side[-1][:-1]
        elif line[:1] in (' ', '-', '+'):
            last = {' ': (old, new), '-': (old,), '+': (new,)}[line[0]]
            for side in last:
                side.append(line[1:] + '\n')
    return ''.join(old), ''.join(new), False


def _file(name, letter, lines, homes, room):
    """The diff lines of one file and the characters redacted for it."""
    from claude_sessions import checkpoints
    note = lambda text: '\\ ' + text
    head = note('%s (%s)' % (name, {'A': 'new file', 'D': 'deleted'}.get(letter, 'changed')))
    old, new, binary = _sides(lines)
    if binary:
        return [head, note('Not a text file: its contents are not shown.')], 0
    size = len(old) + len(new)
    if max(len(old), len(new)) > DIFF_BYTES or size > room:
        return [head, note('Too large to show here.')], 0
    try:
        a, b = masked(old, homes), masked(new, homes)
    except _NotShown as e:
        return [head, note('Not a text file: its contents are not shown.' if str(e) == 'binary'
                           else 'Too large to show here.')], 0
    got = checkpoints.unified(a, b, 'a', 'b').split('\n')[2:-1]
    if not got:
        unix = lambda t: t.replace('\r\n', '\n').replace('\r', '\n')
        got = [note('No text changed.' if old == new else 'Only the line endings changed.'
                    if unix(old) == unix(new) else 'The only changes are inside masked values.')]
    return [head, *got], size


def diff(repo_id, path, tree, of, homes):
    if of not in OF:
        raise ValueError('a comparison is working, staged or branch')
    status, trees, _cut = records(path)
    t = next((t for t in trees if tree_id(repo_id, t['path']) == tree), None)
    if t is None:
        raise lifecycle.NotFound(tree)
    out = {'status': 'ok', 'of': of, 'lines': [], 'omitted': 0, 'cut_lines': 0,
           'files_omitted': 0, 'cut': False}
    if t['state'] != 'ok':
        return dict(out, status=t['state'])
    if of == 'branch' and t['main']:
        return dict(out, status='main')
    deadline = time.monotonic() + SECONDS
    what = {'working': [], 'staged': ['--cached'], 'branch': [_MAIN + '...HEAD']}[of]
    common = ['diff', '--no-color', '--no-ext-diff', '--no-textconv', '--no-renames',
              '--ignore-submodules=all', '--diff-filter=u', *what]
    try:
        s = _status(t['path'], deadline)
        if s is None:
            return dict(out, status='unreadable')
        if of == 'branch' and s['oid'] == '(initial)':
            return dict(out, status='unborn')
        out['head'] = '' if s['oid'] == '(initial)' else s['oid'][:8]
        # names and patch from one answer: a file saved between two would be listed by one
        got = _git(t['path'], [*common, '--patch-with-raw', '-z', '-U1000000', '--src-prefix=a/',
                               '--dst-prefix=b/', '--'], deadline, DIFF_READ)
    except _Late:
        return dict(out, status='timed_out')
    if got is None:
        return dict(out, status='unreadable')
    files, patch = _raw(got[0])
    sections = _sections(patch)
    if got[1]:
        out['cut'] = True
        sections = sections[:-1]                 # the last file is not whole
    # by name, never by position: git lists a file it then finds nothing to print for
    bodies = dict(sections)
    lines, room, drawn_files = [], DIFF_REDACT, 0
    for letter, name in files[:DIFF_FILES]:
        if time.monotonic() > deadline or (got[1] and name not in bodies):
            break
        body = bodies.get(name, [])
        got, used = _file(_shown_path(name, '', homes), letter, body, homes, room)
        lines += got
        room -= used
        drawn_files += 1
    out['files_omitted'] = len(files) - drawn_files
    if of == 'working':
        lines += ['\\ In a merge conflict: %s' % _shown_path(n, '', homes)
                  for n in s['conflicted']]
        lines += ['\\ New file, not tracked yet: %s' % _shown_path(n, '', homes)
                  for n in s['untracked']]
    out['omitted'] = max(0, len(lines) - DIFF_SHOWN)
    out['lines'], out['cut_lines'] = drawn(lines[:DIFF_SHOWN], DIFF_LINE_CHARS)
    # a note's marker is git's, not part of the words
    for line in out['lines']:
        if line['kind'] == 'note':
            line['text'] = line['text'].removeprefix('\\ ')
    return out
