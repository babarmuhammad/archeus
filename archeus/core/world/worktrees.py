"""The worktrees of one repository, listed and compared (inventory row 47, first half).
Read-only: nothing here writes, and git runs only through the node's guarded call.

The list is read from git's own records (`<common>/worktrees/*`), not asked of
`git worktree list`: that command looks at every folder a record names, a network share
included. A folder is judged from its text first, then its links, and only then read. That holds
inside a worktree too: what git may look at is what its index names, less every folder
that is a link, and new files are found by our own walk, never by git's."""

import hashlib
import os
import re
import stat
import sys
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
STATUS_READ, INDEX_READ = 4 * 1024 * 1024, 16 * 1024 * 1024
#: entries looked at in one walk (a worktree for new files, the git folder for links), records
#: looked at for the most recently used, folders behind a link that are named
LOOK, RECORDS, LINKS_SHOWN = 20000, 2000, 20
#: characters of pathspec handed to git, under the command line Windows allows
_EXCLUDE_CHARS = 16000
WINDOWS = sys.platform == 'win32'          # git runs in a project repository there only
OF = ('working', 'staged', 'branch')
_RECORD_BYTES = 64 * 1024
_MAIN = 'main-worktree/HEAD'        # git's name for the main worktree's HEAD, bare or not
_BARE = re.compile(r'(?im)^\s*bare\s*=\s*true\s*$')
_WORKTREE_KEY = re.compile(r'(?im)^\s*worktree\s*=\s*(.+?)\s*$')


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


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)


def _linked_inside(gitdir, common):
    """Whether something git reads inside the git folder leads elsewhere."""
    todo = [(os.path.join(common, *p), p == ('refs',)) for p in
            ((), ('objects',), ('objects', 'pack'), ('objects', 'info'), ('info',), ('refs',))]
    todo.append((gitdir, False))
    looked = 0
    while todo:
        folder, deeper = todo.pop()
        try:
            with os.scandir(folder) as it:
                for e in it:
                    looked += 1
                    if looked > LOOK or _is_link(e.stat(follow_symlinks=False)):
                        return True
                    if deeper and e.is_dir(follow_symlinks=False):
                        todo.append((e.path, True))
        except FileNotFoundError:
            pass
        except OSError:
            return True
    return False


def _used(record):
    """When git last wrote this worktree's index, else its HEAD."""
    for name in ('index', 'HEAD'):
        try:
            return os.lstat(os.path.join(record, name)).st_mtime
        except OSError:
            pass
    return 0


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
    # a `commondir` is believed only where git writes one: in <common>/worktrees/<name>,
    # for the folder that record names
    if os.path.lexists(os.path.join(gitdir, 'commondir')):
        back = _read(os.path.join(gitdir, 'gitdir')).strip()
        if os.path.normcase(os.path.dirname(os.path.dirname(gitdir))) != os.path.normcase(common) \
                or not back \
                or not _same(os.path.join(gitdir, back), os.path.join(repo_path, '.git')):
            return 'unreadable', [], False
    # what is read below the common directory must not be a link either
    for inner in (('worktrees',), ('objects', 'info')):
        if _state(os.path.join(common, *inner)) not in ('ok', 'gone'):
            return 'link', [], False
    # any alternates at all: git's quoting and chaining of them is not judged here
    try:
        if os.lstat(os.path.join(common, 'objects', 'info', 'alternates')).st_size:
            return 'alternates', [], False
    except FileNotFoundError:
        pass
    if _linked_inside(gitdir, common):
        return 'link', [], False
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
                'state': _state(path), 'record': record, 'common': common}

    first = entry(main, common, False)
    if first['state'] == 'ok':
        if bare:
            first['state'] = 'bare'
        else:
            dot = _gitdir(main)
            if dot is None or not _same(dot, common):
                first['state'] = 'unreadable'
    trees = [first]
    found, cut = [], False
    try:
        with os.scandir(os.path.join(common, 'worktrees')) as it:
            for n, e in enumerate(it):
                if n >= RECORDS:
                    cut = True
                    break
                if not _is_link(e.stat(follow_symlinks=False)):
                    found.append((_used(e.path), e.name))
    except FileNotFoundError:
        pass
    except OSError:
        return 'unreadable', [], False
    # the most recently used ones, shown in the order of their names
    for name in sorted(n for _, n in sorted(found, reverse=True)[:TREES - 1]):
        record = os.path.join(common, 'worktrees', name)
        if _state(record) != 'ok':
            continue
        dot = _read(os.path.join(record, 'gitdir')).strip()
        if not dot:
            continue
        path = os.path.dirname(os.path.normpath(os.path.join(record, dot)))
        t = entry(path, record, os.path.lexists(os.path.join(record, 'locked')))
        if t['state'] == 'ok':
            # git follows the folder's own `.git` and the record's `commondir`: one that
            # names anything else would send it elsewhere
            points = _gitdir(path)
            named = _read(os.path.join(record, 'commondir')).strip()
            if os.path.isdir(os.path.join(path, '.git')) or points is None \
                    or not _same(points, record) or not named \
                    or os.path.normcase(os.path.normpath(os.path.join(record, named))) \
                    != os.path.normcase(common) or _linked_inside(record, record):
                t['state'] = 'unreadable'
        trees.append(t)
    return 'ok', trees, cut or len(found) > TREES - 1


def tree_id(repo_id, path):
    return hashlib.sha256(('%s\0%s' % (repo_id, os.path.normcase(os.path.normpath(path)))).encode(
        'utf-8', 'surrogatepass')).hexdigest()[:24]


def _session(t, deadline, body):
    """*body*'s result for worktree *t*, or ('timed_out' | 'unreadable')."""
    from ...node.local import LocalNode         # local: top-level loads subprocess
    got = None
    if time.monotonic() < deadline:
        got = LocalNode.tree_session(t['path'], body, timeout=GIT_SECONDS, deadline=deadline,
                                     expect=(t['record'], t['common']))
    if got is None:
        return 'timed_out' if time.monotonic() >= deadline else 'unreadable'
    return got


def _leads_out(name):
    """Whether an index name could open something git's own commands would never have
    written: whoever writes the index's bytes can put any name in it."""
    return any(part in ('', '.', '..') or part.lower() == '.git' or part[-1] in '. '
               or ':' in part or '\\' in part or folders._DEVICE.match(part)
               for part in name.split('/'))


def _index(root, ask):
    """(tracked names, submodule names, folders behind a link) from the index alone, so it
    is known what git may not look into before it looks at anything; None when unreadable."""
    got = ask(['ls-files', '-s', '-z'], INDEX_READ)
    if got is None or got[1]:
        return None
    tracked, modules = set(), set()
    for rec in got[0].split('\0')[:-1]:
        head, _, name = rec.partition('\t')
        tracked.add(name)
        if head.startswith('160000 '):
            modules.add(name)
    linked, judged = set(), set()
    for name in sorted(tracked):
        if _leads_out(name):
            return None
        parts = name.split('/')
        # every folder on the way, outermost first, never one below a link
        for n in range(1, len(parts) + (name in modules)):
            folder = '/'.join(parts[:n])
            if folder in linked:
                break
            if folder in judged:
                continue
            judged.add(folder)
            try:
                if _is_link(os.lstat(os.path.join(root, folder))):
                    linked.add(folder)
                    break
            except (FileNotFoundError, NotADirectoryError):
                break
            except OSError:
                return None
    return tracked, modules, sorted(linked)


def _exclude(names):
    """The pathspec that keeps git out of *names*; None when it is too long to pass."""
    out = [':(exclude,literal)' + n for n in sorted(names)]
    return None if sum(map(len, out)) > _EXCLUDE_CHARS else out


def _status(ask, exclude):
    """{oid, branch, ab, files, conflicted, cut} of one worktree, or None. Untracked files
    are not asked for: git would walk every folder to find them."""
    got = ask(['status', '--porcelain=v2', '--branch', '-z', '-uno', '--no-renames',
               '--ignore-submodules=all', '--', *exclude], STATUS_READ)
    if got is None:
        return None
    out = {'oid': '', 'branch': '', 'ab': None, 'files': [], 'conflicted': [], 'cut': got[1]}
    for rec in got[0].split('\0')[:-1]:         # a cut output ends inside a record
        if rec.startswith('# branch.oid '):
            out['oid'] = rec[13:]
        elif rec.startswith('# branch.head '):
            out['branch'] = rec[14:]
        elif rec.startswith('# branch.ab '):
            out['ab'] = tuple(abs(int(x)) for x in rec[12:].split()[:2])
        elif rec.startswith('1 '):
            out['files'].append(rec.split(' ', 8)[8])
        elif rec.startswith('u '):
            out['files'].append(rec.split(' ', 10)[10])
            out['conflicted'].append(rec.split(' ', 10)[10])
    return out


def _untracked(root, tracked, modules, ask, deadline):
    """(new files git does not ignore, whether some were not looked for), found level by
    level: never into a link or a folder holding a `.git`, never into an ignored folder."""
    known = {os.path.normcase(n) for n in tracked}
    skip = {os.path.normcase(n) for n in modules}
    out, level, looked, cut = [], [''], 0, False
    while level:
        found = []
        for rel in level:
            if time.monotonic() > deadline or looked > LOOK:
                return sorted(out), True
            try:
                with os.scandir(os.path.join(root, rel)) as it:
                    entries = []
                    for e in it:
                        looked += 1
                        if looked > LOOK:
                            cut = True
                            break
                        entries.append((e.name, e.stat(follow_symlinks=False)))
            except OSError:
                cut = True
                continue
            # git would read a linked `.gitignore` on the way down
            if rel and any(n.lower() == '.git' for n, _ in entries) \
                    or any(n.lower() == '.gitignore' and _is_link(st) for n, st in entries):
                continue
            for name, st in entries:
                child = rel + name
                if name.lower() == '.git' or _is_link(st) or os.path.normcase(child) in skip:
                    continue
                if stat.S_ISDIR(st.st_mode):
                    found.append(child + '/')
                elif os.path.normcase(child) not in known:
                    found.append(child)
        if not found:
            break
        got = ask(['check-ignore', '-z', '--stdin'], text=''.join(n + '\0' for n in found),
                  codes=(0, 1))
        if got is None:
            return sorted(out), True
        ignored = set(got[0].split('\0'))
        found = [n for n in found if n not in ignored]
        out += [n for n in found if not n.endswith('/')]
        level = [n for n in found if n.endswith('/')]
    return sorted(out), cut


def _measure(t, deadline):
    """Fills *t* from git and returns the files it changed, None when git could not say."""
    def body(ask):
        index = _index(t['path'], ask)
        if index is None:
            return None
        _tracked, modules, linked = index
        t['behind_links'] = linked[:LINKS_SHOWN]
        exclude = _exclude(modules | set(linked))
        s = None if exclude is None else _status(ask, exclude)
        if s is None:
            return None
        files, cut = set(s['files']), s['cut']
        if exclude:
            # staged changes of what status was kept out of: the index alone says them
            got = ask(['diff', '--cached', '--name-only', '-z', '--no-renames', '--no-ext-diff',
                       '--ignore-submodules=dirty', '--'], STATUS_READ)
            if got is None:
                return None
            files |= set(got[0].split('\0')[:-1])
            cut = cut or got[1]
        t['unborn'] = s['oid'] == '(initial)'
        t['detached'] = s['branch'] == '(detached)'
        t['branch'] = '' if t['detached'] else s['branch']
        t['head'] = '' if t['unborn'] else s['oid'][:8]
        t['changed'] = min(len(files), FILES)
        t['changed_cut'] = cut or len(files) > FILES
        if t['main']:
            if s['ab']:
                (t['ahead'], t['behind']), t['against'] = s['ab'], 'upstream'
            return files
        if t['unborn']:
            return files
        counts = ask(['rev-list', '--left-right', '--count', _MAIN + '...HEAD'])
        if counts is None:
            return _UNKNOWN
        t['behind'], t['ahead'] = (int(x) for x in counts[0].split()[:2])
        t['against'] = 'main'
        if not t['ahead']:
            return files
        names = ask(['diff', '--name-only', '-z', '--no-renames', '--no-ext-diff',
                     '--ignore-submodules=dirty', _MAIN + '...HEAD', '--'], STATUS_READ)
        return _UNKNOWN if names is None or names[1] \
            else files | set(filter(None, names[0].split('\0')))

    got = _session(t, deadline, body)
    if isinstance(got, str):
        t['state'] = got
        return None
    return None if got is _UNKNOWN else got


#: the worktree was read, what it changed since the main one was not
_UNKNOWN = object()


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
                 against=None, behind_links=[])
        if t['state'] == 'ok' and not WINDOWS:
            t['state'] = 'windows_only'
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
            'behind_links': [shown(p) for p in t['behind_links']],
            'sessions': [dict(s, title=shown(s['title'])) for s in t['sessions']]})
    return {'status': status, 'trees': out, 'overlaps': overlaps,
            'overlaps_unknown': sorted(i for i, files in changed.items() if files is None),
            'new_files_counted': False,
            'trees_cut': cut, 'time_cut': any(t['state'] == 'timed_out' for t in trees),
            'bounds': {'trees': TREES, 'files': FILES, 'seconds': SECONDS}}


def _raw(out):
    """([(letter, name, old mode, new mode)], patch) of one `--patch-with-raw -z` answer."""
    files = []
    while out.startswith(':'):
        parts = out.split('\0', 2)
        if len(parts) < 3:                       # cut inside the list of names
            return files, ''
        old, new, *_, letter = parts[0][1:].split()
        files.append((letter[0], parts[1], old, new))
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


def _file(name, letter, modes, lines, homes, room):
    """The diff lines of one file, the characters redacted for it and its kind."""
    from claude_sessions import checkpoints
    note = lambda text: '\\ ' + text
    head = note('%s (%s)' % (name, {'A': 'new file', 'D': 'deleted'}.get(letter, 'changed')))
    kind = 'submodule' if '160000' in modes else \
        {'A': 'new', 'D': 'deleted'}.get(letter, 'changed')
    old, new, binary = _sides(lines)
    if binary:
        return [head, note('Not a text file: its contents are not shown.')], 0, 'not_text'
    size = len(old) + len(new)
    if max(len(old), len(new)) > DIFF_BYTES or size > room:
        return [head, note('Too large to show here.')], 0, kind
    try:
        a, b = masked(old, homes), masked(new, homes)
    except _NotShown as e:
        return [head, note('Not a text file: its contents are not shown.' if str(e) == 'binary'
                           else 'Too large to show here.')], 0, \
            'not_text' if str(e) == 'binary' else kind
    got = checkpoints.unified(a, b, 'a', 'b').split('\n')[2:-1]
    mode = []
    if modes[0] != modes[1] and '000000' not in modes:
        mode = [note('%s (%s to %s).' % ('The file mode changed' if old != new else
                                         'Only the file mode changed', *modes))]
    # git's own patch has lines, yet the two texts read alike: the bytes that differ were
    # both replaced when the output was decoded
    hunks = lines[next((n for n, x in enumerate(lines) if x.startswith('@@')), len(lines)):]
    rewritten = any(x[:1] in ('+', '-') for x in hunks)
    if not got and old == new and rewritten:
        got = [note('Bytes that are not UTF-8 text changed: the text reads the same.')]
    elif not got and old != new:
        unix = lambda t: t.replace('\r\n', '\n').replace('\r', '\n')
        got = [note('Only the line endings changed.' if unix(old) == unix(new)
                    else 'The only changes are inside masked values.')]
    elif not got and not mode:
        got = [note('No text changed.')]
    if mode and old == new and not rewritten:
        kind = 'mode'
    return [head, *mode, *got], size, kind


def _compare(t, of, deadline):
    """The body of one comparison: {raw, cut, conflicted, untracked, ...} or a status."""
    def body(ask):
        more = {'conflicted': [], 'untracked': [], 'linked': [], 'modules': False,
                'status_cut': False, 'walk_cut': False}
        what, exclude, submodules = [], [], 'dirty'
        born = ask(['rev-parse', '-q', '--verify', 'HEAD'], codes=(0, 1))
        if born is None:
            return 'unreadable'
        more['oid'] = born[0].strip()
        if of == 'branch' and (t['main'] or not more['oid']):
            return dict(more, status='main' if t['main'] else 'unborn')
        if of == 'working':
            index = _index(t['path'], ask)
            if index is None:
                return 'unreadable'
            tracked, modules, linked = index
            exclude, submodules = _exclude(modules | set(linked)), 'all'
            s = None if exclude is None else _status(ask, exclude)
            if s is None:
                return 'unreadable'
            more.update(conflicted=s['conflicted'], status_cut=s['cut'], linked=linked,
                        modules=bool(modules))
        else:
            what = ['--cached'] if of == 'staged' else [_MAIN + '...HEAD']
        # names and patch from one answer: a file saved between two would be listed by one
        got = ask(['diff', '--no-color', '--no-ext-diff', '--no-textconv', '--no-renames',
                   '--ignore-submodules=' + submodules, '--diff-filter=u', *what,
                   '--patch-with-raw', '-z', '-U1000000', '--src-prefix=a/', '--dst-prefix=b/',
                   '--', *exclude], DIFF_READ)
        if got is None:
            return 'unreadable'
        if of == 'working':
            more['untracked'], more['walk_cut'] = _untracked(t['path'], tracked, modules, ask,
                                                             deadline)
        return dict(more, raw=got[0], cut=got[1])
    return _session(t, deadline, body)


def diff(repo_id, path, tree, of, homes):
    if of not in OF:
        raise ValueError('a comparison is working, staged or branch')
    status, trees, _cut = records(path)
    out = {'status': 'ok', 'of': of, 'lines': [], 'omitted': 0, 'cut_lines': 0,
           'files_omitted': 0, 'cut': False, 'head': '', 'files': []}
    if status != 'ok':
        return dict(out, status=status)
    t = next((t for t in trees if tree_id(repo_id, t['path']) == tree), None)
    if t is None:
        raise lifecycle.NotFound(tree)
    if t['state'] != 'ok':
        return dict(out, status=t['state'])
    if not WINDOWS:
        return dict(out, status='windows_only')
    deadline = time.monotonic() + SECONDS
    got = _compare(t, of, deadline)
    if isinstance(got, str):
        return dict(out, status=got)
    out['head'] = got['oid'][:8]
    if 'status' in got:
        return dict(out, status=got['status'])
    shown = lambda p: _shown_path(p, '', homes)
    files, patch = _raw(got['raw'])
    sections = _sections(patch)
    if got['cut']:
        out['cut'] = True
        sections = sections[:-1]                 # the last file is not whole
    # by name, never by position: git lists a file it then finds nothing to print for
    bodies = dict(sections)
    if not got['cut']:                           # touched, not changed: nothing to show
        files = [f for f in files if f[1] in bodies]
    lines, room, drawn_files, named = [], DIFF_REDACT, 0, []
    for letter, name, *modes in files[:DIFF_FILES]:
        if time.monotonic() > deadline or (got['cut'] and name not in bodies):
            break
        said, used, kind = _file(shown(name), letter, modes, bodies.get(name, []), homes, room)
        # shown: a line of its text is among those the answer keeps
        named.append({'name': shown(name), 'kind': kind, 'shown': any(
            not x.startswith('\\') for x in said[:max(0, DIFF_SHOWN - len(lines))])})
        lines += said
        room -= used
        drawn_files += 1
    out['files_omitted'] = len(files) - drawn_files
    for kind, names, bound, said in (
            ('conflicted', got['conflicted'], FILES, 'In a merge conflict'),
            ('untracked', got['untracked'], FILES, 'New file, not tracked yet'),
            ('behind_link', got['linked'], LINKS_SHOWN, 'Behind a link, not looked at')):
        for n in names[:bound]:
            lines.append('\\ %s: %s' % (said, shown(n)))
            named.append({'name': shown(n), 'kind': kind, 'shown': False})
        out['files_omitted'] += max(0, len(names) - bound)
    out['files'] = named
    if got['modules']:
        lines.append('\\ Submodules are not compared here.')
    if got['walk_cut'] or len(got['untracked']) > FILES:
        lines.append('\\ Not every new file was looked for.')
    if got['status_cut']:
        out['cut'] = True
        lines.append('\\ Git\u2019s list of changed files was cut: not every conflict is named.')
    out['omitted'] = max(0, len(lines) - DIFF_SHOWN)
    out['lines'], out['cut_lines'] = drawn(lines[:DIFF_SHOWN], DIFF_LINE_CHARS)
    # a note's marker is git's, not part of the words
    for line in out['lines']:
        if line['kind'] == 'note':
            line['text'] = line['text'].removeprefix('\\ ')
    return out
