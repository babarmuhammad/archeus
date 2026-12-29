"""The worktrees of one repository, listed and compared (inventory row 47, first half).
Read-only: nothing here writes, and git runs only through the node's guarded call. Git is
given objects, refs and the index, never a worktree's folder: working files are listed,
judged and read by Core alone (`node/treeread.py`), so no name is resolved twice.

The list is read from git's own records (`<common>/worktrees/*`), not asked of
`git worktree list`: that command looks at every folder a record names, a network share
included. A folder is judged from its text first, then its links, and only then read."""

import hashlib
import os
import re
import stat
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial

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
NAMES_READ, INDEX_READ = 4 * 1024 * 1024, 64 * 1024 * 1024
#: the largest file hashed to see whether it changed, and the largest ignore file read
HASH_BYTES, IGNORE_BYTES = 16 * 1024 * 1024, 1024 * 1024
#: entries looked at in one walk (a worktree for new files, the git folder for links), records
#: looked at for the most recently used, folders behind a link that are named
LOOK, RECORDS, LINKS_SHOWN = 20000, 2000, 20
#: files that look unchanged are asked for their size and time by this many threads, this
#: many at a time, and the asking stops this long before the deadline so that the rest of
#: the answer can still be made
ASKERS, ASKED_AT_ONCE, ASK_RESERVE = 4, 256, 2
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
    """'link' when something git reads inside the git folder leads elsewhere, 'too_large'
    when it holds more than can be looked through, else ''."""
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
                    if looked > LOOK:
                        return 'too_large'
                    if _is_link(e.stat(follow_symlinks=False)):
                        return 'link'
                    if deeper and e.is_dir(follow_symlinks=False):
                        todo.append((e.path, True))
        except FileNotFoundError:
            pass
        except OSError:
            return 'link'
    return ''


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
    inside = _linked_inside(gitdir, common)
    if inside:
        return inside, [], False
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


class _Folders:
    """A worktree as Core sees it: a folder is listed once, from the handle it was judged
    by (`node/treeread.py`)."""

    def __init__(self, root):
        self.root = root
        self.links = set()                   # links met on the way to a tracked name
        self._listed, self._final = {}, None

    def final(self):
        from ...node import treeread          # local: Windows only
        if self._final is None:
            self._final = treeread.final_path(self.root)
        return self._final

    def listing(self, parts, limit=None, deadline=None):
        """({name: stat}, {folded name: name}, whether cut) of the folder *parts*, cut
        one name past *limit* or at *deadline*."""
        from ...node import treeread
        got = self._listed.get(parts)
        if got is None:
            names, cut = treeread.listing(self.root, self.final(), parts, limit, deadline)
            got = names, {n.lower(): n for n in names}, cut
            if not cut:
                self._listed[parts] = got
        names, folded, cut = got
        if limit is not None and len(names) > limit + 1:
            return dict(list(names.items())[:limit + 1]), folded, True
        return got

    def find(self, name, deadline):
        """(kind, listed parts, stat) of the tracked *name*: 'file', 'folder', 'missing'
        or 'link'. Only a name its folder lists is found, so no alias, stream or device
        name is."""
        parts, at = name.split('/'), ()
        for n, part in enumerate(parts):
            try:
                names, folded, cut = self.listing(at, deadline=deadline)
            except (FileNotFoundError, NotADirectoryError):
                break
            if cut:                              # a name not met yet is not a missing one
                raise _Late()
            listed = part if part in names else folded.get(part.lower())
            if listed is None:
                break
            st = names[listed]
            if _is_link(st):
                self.links.add('/'.join(parts[:n + 1]))
                return 'link', None, None
            at += (listed,)
            if n == len(parts) - 1:
                return ('folder' if stat.S_ISDIR(st.st_mode) else 'file'), at, st
            if not stat.S_ISDIR(st.st_mode):
                break
        return 'missing', None, None

    def read(self, parts, limit):
        from ...node import treeread
        return treeread.read(self.root, self.final(), parts, limit)


def _odd(name):
    """Whether an index name is one no file of a worktree has."""
    return name is None or '\\' in name or ':' in name or any(
        part in ('', '.', '..') or part.lower() == '.git' for part in name.split('/'))


def _text(raw):
    return raw.decode('utf-8', 'backslashreplace')


#: `ls-files -s -z --debug`: the entry, then what the index remembers of the file
_ENTRY = re.compile(rb'(\d{6}) ([0-9a-f]{40,64}) ([0-3])\t([^\0]*)\0')
_STAT = re.compile(rb'  ctime: \d+:\d+\n  mtime: (\d+):(\d+)\n  dev: \d+\tino: \d+\n'
                   rb'  uid: \d+\tgid: \d+\n  size: (\d+)\tflags: ([0-9a-f]+)\n')
_SKIP_WORKTREE, _INTENT_TO_ADD = 0x40000000, 0x20000000


def _index(t, ask):
    """(entries, when the index was written) of *t*, or a status. An entry is (mode, id,
    stage, name bytes, (mtime ns, size, flags) or None when the debug lines surprise)."""
    try:
        written = os.lstat(os.path.join(t['record'], 'index')).st_mtime_ns
    except OSError:
        written = 0                              # every file is read
    for extra in (['--debug'], []):
        got = ask(['ls-files', '-s', '-z', *extra], INDEX_READ)
        if got is None:
            return 'unreadable'
        if got[1]:
            return 'too_large'
        data, at, out = got[0], 0, []
        while at < len(data):
            head = _ENTRY.match(data, at)
            info = head and extra and _STAT.match(data, head.end())
            if not head or (extra and not info):
                break
            meta = info and (int(info[1]) * 10 ** 9 + int(info[2]), int(info[3]),
                             int(info[4], 16))
            out.append((head[1].decode(), head[2].decode(), int(head[3]), head[4], meta))
            at = (info or head).end()
        else:
            return out, written
    return 'unreadable'


def _blob(data, oid):
    h = hashlib.sha1 if len(oid) == 40 else hashlib.sha256
    return h(b'blob %d\0' % len(data) + data).hexdigest()


def _only_endings(data, oid):
    """Whether *data* is the object *oid* with its line endings written the other way."""
    if b'\r\n' in data:
        return _blob(data.replace(b'\r\n', b'\n'), oid) == oid
    return b'\r' not in data and _blob(data.replace(b'\n', b'\r\n'), oid) == oid


class _Late(Exception):
    pass


def _unchanged(st, meta, written):
    """Whether size and time are what the index remembers; as new as the index, or
    remembered as empty, says nothing."""
    size = st.st_size & 0xffffffff
    return bool(meta and size and meta[1] == size and meta[0] == st.st_mtime_ns
                and st.st_mtime_ns < written
                and not st.st_file_attributes & 0x410)       # a folder or a link now


def _found(folders_, index, deadline, odd):
    """(rows, submodules?): for each file of the index that needs a look, in its order,
    (None, the change) or ((mode, id, name, what the index remembers, letter), parts,
    stat)."""
    rows_, modules = [], False
    conflicted = {e[3] for e in index if e[2]}
    for mode, oid, stage, raw, meta in index:
        if stage or raw in conflicted:
            continue
        if time.monotonic() > deadline:
            raise _Late()
        try:
            name = raw.decode('utf-8')
        except UnicodeError:
            name = None
        if _odd(name):
            odd.append(('not a file name of this computer', _text(raw)))
            continue
        flags = meta[2] if meta else 0
        try:
            kind, parts, st = folders_.find(name, deadline)
            if mode == '160000':
                modules = True
                # its HEAD is in a repository of its own, which is not read
                if kind == 'folder' and '.git' in folders_.listing(parts)[1]:
                    odd.append(('a submodule, whose commit is not read', name))
                continue
        except OSError:
            odd.append(('cannot be read', name))
            continue
        if kind == 'link':
            continue
        if kind in ('missing', 'folder'):
            if not flags & _SKIP_WORKTREE:
                rows_.append((None, ('D', name, mode, '000000', oid, b''), None))
            continue
        letter = 'A' if flags & _INTENT_TO_ADD else 'M'
        rows_.append(((mode, oid, name, meta, letter), parts, st))
    return rows_, modules


def _ask_files(folders_, rows_, written, deadline, askers):
    """{row number: the file's own answer} for the rows whose listing looks unchanged."""
    from ...node import treeread              # local: Windows only
    looks = [n for n, (file, _parts, st) in enumerate(rows_)
             if file and file[4] == 'M' and _unchanged(st, file[3], written)]
    chunks = [looks[n:n + ASKED_AT_ONCE] for n in range(0, len(looks), ASKED_AT_ONCE)]
    asked = partial(treeread.stats, folders_.root, deadline - ASK_RESERVE)
    answers = askers.map(asked, [[rows_[n][1] for n in chunk] for chunk in chunks])
    return {n: st for chunk, got in zip(chunks, answers) for n, st in zip(chunk, got)}


def _working(folders_, index, deadline, keep, askers):
    """(changes, not compared, submodules?, names whose line endings alone differ, whether
    some were not asked in time) of the files against the index. A change is
    (letter, name, old mode, new mode, old id, new bytes); the bytes are None when not
    kept (*keep* says how many files' are) or too large to show."""
    from ...node import treeread              # local: Windows only
    entries, written = index
    changes, odd, endings, unasked = [], [], [], False
    rows_, modules = _found(folders_, entries, deadline, odd)
    answers = _ask_files(folders_, rows_, written, deadline, askers)

    for n, (file, parts, st) in enumerate(rows_):
        if file is None:
            changes.append(parts)
            continue
        if time.monotonic() > deadline:
            raise _Late()
        mode, oid, name, meta, letter = file
        if n in answers:
            st = answers[n]
            if st is None:
                unasked = True                   # not called changed, nor the count exact
                continue
            if isinstance(st, OSError):
                odd.append(('cannot be read', name))
                continue
            if _unchanged(st, meta, written):
                continue
        size = st.st_size & 0xffffffff
        try:
            if st.st_size > HASH_BYTES:
                if meta and meta[1] == size:
                    odd.append(('too large to compare', name))
                else:
                    changes.append((letter, name, mode, mode, oid, None))
                continue
            data = folders_.read(parts, HASH_BYTES)
        except treeread.HardLinked:
            odd.append(('it has more than one name, a hard link', name))
            continue
        except OSError:
            odd.append(('cannot be read', name))
            continue
        if letter == 'M' and _blob(data, oid) == oid:
            continue
        if letter == 'M' and _only_endings(data, oid):
            # a size the index remembers is git's own writing (core.autocrlf): nothing to say
            if not (meta and meta[1] == size):
                endings.append(name)
            continue
        kept = data if len(changes) < keep and len(data) <= DIFF_BYTES else None
        changes.append((letter, name, '000000' if letter == 'A' else mode, mode, oid, kept))
    return changes, odd, modules, endings, unasked


def _named(raw):
    """[(letter, name, old mode, new mode, old id, new id)] of a `diff --raw -z` answer."""
    parts = raw.split(b'\0')[:-1]                # a cut output ends inside a record
    out = []
    for head, name in zip(parts[::2], parts[1::2]):
        old, new, was, now, letter = head[1:].decode().split()
        out.append((letter[0], _text(name), old, new, was, now))
    return out


def _raw_diff(ask, *what):
    got = ask(['diff', '--raw', '-z', '--no-renames', '--no-abbrev', '--no-ext-diff',
               '--no-textconv', '--ignore-submodules=dirty', *what, '--'], NAMES_READ)
    return None if got is None else (_named(got[0]), got[1])


def _untracked(folders_, tracked, modules, ask, deadline, mirror):
    """(new files git does not ignore, [(why, name)] not looked into, whether some were
    not looked for), level by level. Git judges the names in *mirror*, which holds the
    folders and the ignore files Core read, so it never walks the worktree."""
    known = {n.lower() for n in tracked}
    skip = {n.lower() for n in modules}
    out, skipped, level, looked, short = [], [], [()], 0, False
    while level:
        found, links = [], set()
        for at in level:
            if short or time.monotonic() > deadline or looked > LOOK:
                short = True
                break
            rel = ''.join(n + '/' for n in at)
            try:
                names, folded, short = folders_.listing(at, LOOK - looked, deadline)
            except OSError:
                skipped.append(('cannot be listed', rel or '.'))
                continue
            looked += len(names)
            if at and any(n.lower() == '.git' for n in names):
                skipped.append(('holds its own .git', rel))
                continue
            # git opens `.gitignore`, which here finds it under any case
            listed = '.gitignore' if '.gitignore' in names else folded.get('.gitignore')
            ignore = names.get(listed)
            # a cut listing may not have met it: it is asked for by its name
            if short if ignore is None else \
                    stat.S_ISREG(ignore.st_mode) and not _is_link(ignore):
                try:
                    data = folders_.read(at + (listed or '.gitignore',), IGNORE_BYTES)
                    with open(os.path.join(mirror, *at, '.gitignore'), 'wb') as f:
                        f.write(data)
                except FileNotFoundError:
                    pass
                except OSError:
                    skipped.append(('cannot be read', rel + '.gitignore'))
            for name, st in names.items():
                child = rel + name
                if name.lower() == '.git' or child.lower() in skip:
                    continue
                # a junction says it is a folder by its attribute, not by its mode
                folder = stat.S_ISDIR(st.st_mode) or bool(
                    getattr(st, 'st_file_attributes', 0) & 0x10)
                try:
                    child.encode('utf-8')
                except UnicodeError:
                    skipped.append(('a name that cannot be written',
                                    child.encode('utf-8', 'backslashreplace').decode()))
                    continue
                if _is_link(st):
                    links.add(child + '/' * folder)
                elif folder and name.endswith(('.', ' ')):
                    skipped.append(('Windows would rewrite its name', child + '/'))
                    continue
                elif folder:
                    try:
                        os.mkdir(os.path.join(mirror, *at, name))
                    except OSError:
                        skipped.append(('cannot be listed', child))
                        continue
                elif child.lower() in known:
                    continue
                found.append(child + '/' * folder)
        if not found:
            break
        got = ask(['check-ignore', '-z', '--stdin'], text=''.join(n + '\0' for n in found),
                  codes=(0, 1), tree=mirror.removeprefix('\\\\?\\'))
        if got is None or got[1]:
            return sorted(out), skipped, True
        ignored = {_text(n) for n in got[0].split(b'\0')}
        found = [n for n in found if n not in ignored]
        skipped += [('link', n.rstrip('/')) for n in found if n in links]
        found = [n for n in found if n not in links]
        out += [n for n in found if not n.endswith('/')]
        level = [tuple(n[:-1].split('/')) for n in found if n.endswith('/')]
    return sorted(out), skipped, short


def _born(ask):
    """(HEAD's commit or '', its branch or '') or None."""
    head = ask(['rev-parse', '-q', '--verify', 'HEAD'], codes=(0, 1))
    branch = ask(['symbolic-ref', '-q', '--short', 'HEAD'], codes=(0, 1))
    if head is None or branch is None:
        return None
    return _text(head[0]).strip(), _text(branch[0]).strip()


def _measure(t, deadline, askers):
    """Fills *t* and returns the files it changed, None when that could not be said."""
    def body(ask):
        born = _born(ask)
        index = born and _index(t, ask)
        if not born or isinstance(index, str):
            return index or 'unreadable'
        oid, branch = born
        staged = _raw_diff(ask, '--cached')
        if staged is None:
            return 'unreadable'
        folders_ = _Folders(t['path'])
        try:
            changes, odd, _modules, _endings, unasked = _working(
                folders_, index, deadline, 0, askers)
        except _Late:
            return 'timed_out'
        files = {f[1] for f in staged[0]} | {c[1] for c in changes} \
            | {_text(e[3]) for e in index[0] if e[2]}
        t['behind_links'] = sorted(folders_.links)[:LINKS_SHOWN]
        t['unborn'], t['detached'] = not oid, not branch
        t['branch'], t['head'] = branch, oid[:8]
        t['changed'] = min(len(files), FILES)
        t['changed_cut'] = staged[1] or bool(odd) or unasked or len(files) > FILES
        if not oid:
            return files
        counts = ask(['rev-list', '--left-right', '--count',
                      ('@{upstream}' if t['main'] else _MAIN) + '...HEAD'])
        if counts is None:
            return files if t['main'] else _UNKNOWN          # main may have no upstream
        t['behind'], t['ahead'] = (int(x) for x in counts[0].split()[:2])
        t['against'] = 'upstream' if t['main'] else 'main'
        if t['main'] or not t['ahead']:
            return files
        names = _raw_diff(ask, _MAIN + '...HEAD')
        return _UNKNOWN if names is None or names[1] else files | {f[1] for f in names[0]}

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
    if repo is None or repo.entity.removed_at:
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
    with ThreadPoolExecutor(ASKERS) as askers, ThreadPoolExecutor(max_workers=4) as pool:
        changed = dict(zip((tree_id(repo_id, t['path']) for t in ready),
                           pool.map(lambda t: _measure(t, deadline, askers), ready)))
    place(trees, 'executions', executions)
    place(trees, 'sessions', sessions)
    overlaps = []
    ids = [i for i, files in changed.items() if files]
    keyed = {i: {f.lower(): f for f in changed[i]} for i in ids}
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


def _blobs(ask, oids):
    """{id: its bytes, or None when too large to show}; an object git cannot give is
    absent."""
    def asked(flag, ids):
        got = ask(['cat-file', flag], text=''.join(i + '\n' for i in ids))
        return None if got is None else got[0]
    out, wanted = {}, []
    if not oids:
        return out
    for line in (asked('--batch-check', sorted(oids)) or b'').split(b'\n'):
        head = line.decode('utf-8', 'replace').split()
        if len(head) == 3 and head[1] == 'blob':
            if int(head[2]) <= DIFF_BYTES:
                wanted.append(head[0])
            else:
                out[head[0]] = None
    data, at = (asked('--batch', wanted) if wanted else b'') or b'', 0
    while at < len(data):
        end = data.index(b'\n', at)
        oid, _kind, size = data[at:end].decode().split()
        out[oid] = data[end + 1:end + 1 + int(size)]
        at = end + int(size) + 2
    return out


def _texts(ask, changes):
    """(changes as (letter, name, modes, old bytes, new bytes), whether cut): the old and
    new content of the first files, None for what is too large to show."""
    shown_ = changes[:DIFF_FILES]
    ids = {c[n] for c in shown_ for n, m in ((4, 2), (5, 3))
           if c[m] not in ('000000', '160000') and isinstance(c[n], str)}
    blobs = _blobs(ask, ids)

    def side(mode, what):
        if mode == '000000':
            return b''
        if mode == '160000':
            return b'Subproject commit %s\n' % what.encode()
        return blobs[what] if isinstance(what, str) else what

    out, read = [], 0
    for letter, name, old_mode, new_mode, old, new in shown_:
        try:
            a, b = side(old_mode, old), side(new_mode, new)
        except KeyError:
            a = b = b'\0'                       # an object git cannot give: not shown
        read += len(a or b'') + len(b or b'')
        if read > DIFF_READ:
            return out, True
        out.append((letter, name, (old_mode, new_mode), a, b))
    return out, False


def _file(name, letter, modes, old, new, homes, room):
    """The diff lines of one file, the characters redacted for it and its kind."""
    from claude_sessions import checkpoints
    note = lambda text: '\\ ' + text
    head = note('%s (%s)' % (name, {'A': 'new file', 'D': 'deleted'}.get(letter, 'changed')))
    kind = 'submodule' if '160000' in modes else \
        {'A': 'new', 'D': 'deleted'}.get(letter, 'changed')
    if old is None or new is None:
        return [head, note('Too large to show here.')], 0, kind
    if b'\0' in old[:8000] or b'\0' in new[:8000]:        # git's own test for binary
        return [head, note('Not a text file: its contents are not shown.')], 0, 'not_text'
    was, now = (x.decode('utf-8', 'replace') for x in (old, new))
    size = len(was) + len(now)
    if max(len(was), len(now)) > DIFF_BYTES or size > room:
        return [head, note('Too large to show here.')], 0, kind
    try:
        a, b = masked(was, homes), masked(now, homes)
    except _NotShown as e:
        return [head, note('Not a text file: its contents are not shown.' if str(e) == 'binary'
                           else 'Too large to show here.')], 0, \
            'not_text' if str(e) == 'binary' else kind
    got = checkpoints.unified(a, b, 'a', 'b').split('\n')[2:-1]
    mode = []
    if modes[0] != modes[1] and '000000' not in modes:
        mode = [note('%s (%s to %s).' % ('The file mode changed' if old != new else
                                         'Only the file mode changed', *modes))]
    if not got and was == now and old != new:
        got = [note('Bytes that are not UTF-8 text changed: the text reads the same.')]
    elif not got and was != now:
        unix = lambda t: t.replace('\r\n', '\n').replace('\r', '\n')
        got = [note('Only the line endings changed.' if unix(was) == unix(now)
                    else 'The only changes are inside masked values.')]
    elif not got and not mode:
        got = [note('No text changed.')]
    if mode and old == new:
        kind = 'mode'
    return [head, *mode, *got], size, kind


def _compare(t, of, deadline):
    """The body of one comparison: what it found, or a status."""
    def body(ask):
        more = {'conflicted': [], 'untracked': [], 'skipped': [], 'modules': False,
                'names_cut': False, 'walk_cut': False, 'endings': [],
                'unasked': False}
        born = _born(ask)
        if born is None:
            return 'unreadable'
        more['oid'] = born[0]
        if of == 'branch' and (t['main'] or not more['oid']):
            return dict(more, status='main' if t['main'] else 'unborn')
        if of == 'working':
            index = _index(t, ask)
            if isinstance(index, str):
                return index
            folders_ = _Folders(t['path'])
            try:
                with ThreadPoolExecutor(ASKERS) as askers:
                    changes, odd, more['modules'], more['endings'], more['unasked'] = _working(
                        folders_, index, deadline, DIFF_FILES, askers)
            except _Late:
                return 'timed_out'
            tracked = {_text(e[3]) for e in index[0]}
            modules = {_text(e[3]) for e in index[0] if e[0] == '160000'}
            # as written, so that a deep folder or a device's name is made as it is named
            temp = tempfile.gettempdir()
            if temp[1:3] == ':\\':
                temp = '\\\\?\\' + temp
            with tempfile.TemporaryDirectory(dir=temp, ignore_cleanup_errors=True) as mirror:
                more['untracked'], skipped, more['walk_cut'] = _untracked(
                    folders_, tracked, modules, ask, deadline, mirror)
            more['conflicted'] = sorted({_text(e[3]) for e in index[0] if e[2]})
            linked = [('link', n) for n in folders_.links]
            more['skipped'] = sorted(set(odd + linked + skipped), key=lambda x: x[::-1])
        else:
            got = _raw_diff(ask, '--diff-filter=u',
                            *(['--cached'] if of == 'staged' else [_MAIN + '...HEAD']))
            if got is None:
                return 'unreadable'
            changes, more['names_cut'] = got
        files, cut = _texts(ask, changes)
        return dict(more, files=files, total=len(changes), cut=cut)
    return _session(t, deadline, body)


def uncommitted(t, deadline):
    """(how many files of worktree *t* hold work that is not committed, whether there may be
    more), Core reading the files itself; (None, True) when that cannot be told."""
    names, more = set(), False
    for of in ('working', 'staged'):
        got = _compare(t, of, deadline)
        if isinstance(got, str):
            return None, True
        names.update(f[1] for f in got['files'])
        names.update(got['untracked'], got['conflicted'])
        more = more or got['total'] > len(got['files']) or got['walk_cut'] or got['names_cut'] \
            or got['unasked'] or bool(got['skipped'])
    return len(names), more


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
    out['cut'] = got['cut'] or got['names_cut']
    lines, room, drawn_files, named = [], DIFF_REDACT, 0, []
    for letter, name, modes, old, new in got['files']:
        if time.monotonic() > deadline:
            break
        said, used, kind = _file(shown(name), letter, modes, old, new, homes, room)
        # shown: a line of its text is among those the answer keeps
        named.append({'name': shown(name), 'kind': kind, 'shown': any(
            not x.startswith('\\') for x in said[:max(0, DIFF_SHOWN - len(lines))])})
        lines += said
        room -= used
        drawn_files += 1
    out['files_omitted'] = got['total'] - drawn_files
    for kind, names, bound, said in (
            ('conflicted', got['conflicted'], FILES, 'In a merge conflict'),
            ('untracked', got['untracked'], FILES, 'New file, not tracked yet'),
            ('behind_link', [n for why, n in got['skipped'] if why == 'link'], LINKS_SHOWN,
             'Behind a link, not looked at'),
            ('not_compared', [x for x in got['skipped'] if x[0] != 'link'], LINKS_SHOWN, '')):
        for n in names[:bound]:
            why = said
            if kind == 'not_compared':
                why, n = {'holds its own .git': 'Not looked into (it holds its own .git)',
                          'cannot be listed': 'Not looked into (it cannot be listed)',
                          'Windows would rewrite its name':
                              'Not looked into (Windows would rewrite its name)'}.get(
                    n[0], 'Not compared (%s)' % n[0]), n[1]
            lines.append('\\ %s: %s' % (why, shown(n)))
            named.append({'name': shown(n), 'kind': kind, 'shown': False})
        out['files_omitted'] += max(0, len(names) - bound)
    out['files'] = named
    lines += ['\\ Only line endings differ: %s' % shown(n) for n in got['endings'][:LINKS_SHOWN]]
    if len(got['endings']) > LINKS_SHOWN:
        lines.append('\\ Only line endings differ in %d more files.'
                     % (len(got['endings']) - LINKS_SHOWN))
    if got['unasked']:
        lines.append('\\ Time ran out before every unchanged-looking file was asked: some may '
                     'have changed.')
    if got['modules']:
        lines.append('\\ Submodules are not compared here.')
    if got['walk_cut'] or len(got['untracked']) > FILES:
        lines.append('\\ Not every new file was looked for.')
    if got['names_cut']:
        lines.append('\\ Git\u2019s list of changed files was cut: not every change is named.')
    out['omitted'] = max(0, len(lines) - DIFF_SHOWN)
    out['lines'], out['cut_lines'] = drawn(lines[:DIFF_SHOWN], DIFF_LINE_CHARS)
    # a note's marker is git's, not part of the words
    for line in out['lines']:
        if line['kind'] == 'note':
            line['text'] = line['text'].removeprefix('\\ ')
    return out
