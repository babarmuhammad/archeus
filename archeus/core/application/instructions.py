"""A CLAUDE.md, an account's global one or a project's: read, save, keep earlier
versions, restore.

The person wrote this file and Claude Code reads it, so losing text is the worst
outcome. The path comes only from the registered account's home or project's
first root. Before a write the bytes on disk are kept under
`<ARCHEUS_HOME>/backups/claude-md/<owner id>/`, never in the project; if that
fails, nothing is written. The text never enters an event, a log or an
error: only its hash and size do.

Ceiling: Claude Code can write the file between the last hash check and the
rename; no portable lock stops that. Archeus's own block writers
(`claude_md.upsert_block`) are racing writers too.
"""

import base64
import collections
import difflib
import hashlib
import os
import re
import stat
import threading
import time

from claude_sessions.lexical import tokens_estimate

from ...harnesses import sources
from ...infra import folders, paths
from ...infra.db import rows
from ..domain import entities
from ..world import inspection
from ..domain.events import new_event
from ..domain.values import Ref
from ..redact import redact
from . import errors, lifecycle
from .public import scrub_text

NAME = 'CLAUDE.md'
MAX_BYTES = 256 * 1024
#: ponytail: a count, not a size budget: 50 versions of at most 256 KiB
KEEP = 50
#: the hash of "there is no file"
NO_FILE = 'none'
BOM = b'\xef\xbb\xbf'
#: the name `_replace` gives its temporary file; one older than STALE_S is a killed save's
_TMP = re.compile(r'\.claude-md-[0-9]+\.tmp')
STALE_S = 60
_WRITING = threading.Lock()
#: a rename already sent to a server can land after its process is killed, so no time limit
#: can promise that a save given up on was not made: none is made there
ON_NETWORK = ('This project is on a network folder, where Archeus does not write CLAUDE.md. '
              'Nothing was saved: edit the file itself.')
#: ponytail: difflib is quadratic or worse on many or repeated lines. Past either
#: bound the lines are paired by position, so in a file with mixed endings an ending
#: can move (a tool's block is guarded regardless: the save is refused instead)
MATCH_LINES = 6_000
MATCH_BUDGET = 100_000
#: what one answer of `loaded` looks at: files, imports of one file, seconds in all
MAX_FILES = 100
MAX_IMPORTS = 30
SECONDS = 2.0
#: a reparse point with this bit stands for another path: a symlink, a junction, a mount
_SURROGATE = 0x20000000
VERSION = re.compile(r'[0-9]{20}-[0-9a-f]{64}')
#: a marker on a line of its own. Every block a program rewrites; the person's
#: own ARCHEUS:KEEP fence is not one
_MARKER = re.compile(
    r'(?<![^\r\n])[ \t]*<!-- (AUTOGEN|SESSIONS|ARCHEUS:(?:MEMORY|AGENTS|LOOP|CONVENTIONS)'
    r'|MCP:[^\r\n]+?):(START|END) -->[ \t]*(?![^\r\n])')


def _sha(data):
    return NO_FILE if data is None else hashlib.sha256(data).hexdigest()


def _refuse(why, **detail):
    raise errors.Conflict(why, detail)


def _owner(account_id, project_id):
    return Ref('project', project_id) if account_id is None else Ref('account', account_id)


def _entity(conn, owner):
    row = rows.get(conn, entities.Project if owner.kind == 'project' else entities.Account,
                   owner.id)
    if row is None:
        raise lifecycle.NotFound(owner.id)
    return row.entity


def _has_claude_md(a):
    return a.harness_id == 'claude_code' and a.node_id is None


def _home_path(a):
    """The account's login folder as text: nothing is looked at."""
    if not _has_claude_md(a):
        _refuse('only a Claude Code account on this computer has a CLAUDE.md')
    if a.home_ref:
        return os.path.abspath(os.path.expanduser(a.home_ref))
    from claude_sessions import config          # the default login, as the adapter resolves it
    return os.path.abspath(config.resolve_config_dir(None))


def _account_home(a):
    home = _home_path(a)
    if not os.path.isdir(home):
        _refuse('the login folder of this account does not exist on this computer')
    return home


def _target(conn, owner):
    """The file of a registered account or project, from its record and nothing else."""
    e = _entity(conn, owner)
    if owner.kind == 'project':
        where, home = 'project', e.root_paths[0] if e.root_paths else ''
        if not os.path.isdir(home):
            _refuse('the folder of this project does not exist on this computer')
    else:
        where, home = 'login', _account_home(e)
    return _file(where, home)


def _file(where, home):
    real = os.path.realpath(os.path.join(home, NAME))
    root = os.path.normcase(os.path.realpath(home))
    if not os.path.normcase(real).startswith(os.path.join(root, '')):
        _refuse('CLAUDE.md is a link that leaves the %s folder: Archeus does not follow it' % where)
    if not real.lower().endswith('.md'):        # a link to the login or settings file
        _refuse('CLAUDE.md is a link to a file that is not Markdown: Archeus does not follow it')
    return real


def _read(path):
    """The file's bytes, or None when there is none. Never a part of it."""
    try:
        st = os.stat(path)
        if not stat.S_ISREG(st.st_mode):
            _refuse('CLAUDE.md is not an ordinary file')
        with open(path, 'rb') as f:
            data = f.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as e:
        _refuse('CLAUDE.md cannot be read: %s' % (e.strerror or type(e).__name__))
    if len(data) > MAX_BYTES:
        _refuse('CLAUDE.md is larger than %d KiB: edit it with a text editor' % (MAX_BYTES // 1024))
    return data


def _disk(root):
    """A project's file, base64, or None: run in a process of its own for a network folder."""
    if not os.path.isdir(root):
        _refuse('the folder of this project does not exist on this computer')
    data = _read(_file('project', root))
    return None if data is None else base64.b64encode(data).decode('ascii')


def _current(conn, owner):
    """`_read` of the owner's file; a network project's within a time limit."""
    roots = _entity(conn, owner).root_paths if owner.kind == 'project' else ()
    if not (roots and folders.unlookable(os.path.normpath(
            os.path.join(roots[0], NAME))) == folders.NETWORK):
        return _read(_target(conn, owner))
    try:
        data = inspection.called(_disk, roots[0])
    except TimeoutError:
        _refuse('The folder of this project did not answer in time.')
    except ValueError as e:
        _refuse(str(e))
    return None if data is None else base64.b64decode(data)


def _text(data):
    """(had a BOM, the text with its endings as they are)."""
    bom = data.startswith(BOM)
    try:
        text = data[len(BOM) if bom else 0:].decode('utf-8')
    except UnicodeDecodeError:
        _refuse('CLAUDE.md is not UTF-8: Archeus leaves it as it is')
    if '\x00' in text:
        _refuse('CLAUDE.md is not plain text: Archeus leaves it as it is')
    return bom, text


def _lf(text):
    return re.sub(r'\r\n?', '\n', text)


def _own_neighbours(lines, ends, old):
    """(before, after): for each line index of *old*, the ending of the nearest line of
    the person's own text before it, and at or after it; None where there is none."""
    blocks, k, at, own = _blocks(old), 0, 0, []
    for line, end in zip(lines, ends):
        while k < len(blocks) and blocks[k][2] <= at:
            k += 1
        own.append(None if k < len(blocks) and blocks[k][1] <= at else end or None)
        at += len(line) + len(end)
    before, after = [None], [None]
    for e in own:
        before.append(e or before[-1])
    for e in reversed(own):
        after.append(e or after[-1])
    return before, after[::-1]


def _pairing(lines, new_lines):
    """difflib opcodes from the old lines to the new ones."""
    n, m = len(lines), len(new_lines)
    head = 0
    while head < min(n, m) and lines[head] == new_lines[head]:
        head += 1
    tail = 0
    while tail < min(n, m) - head and lines[n - 1 - tail] == new_lines[m - 1 - tail]:
        tail += 1
    a, b = lines[head:n - tail], new_lines[head:m - tail]
    count = collections.Counter(a)
    if len(a) + len(b) > MATCH_LINES or sum(count[x] for x in b) > MATCH_BUDGET:
        middle = [('replace', 0, len(a), 0, len(b))]
    else:
        middle = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()
    return ([('equal', 0, head, 0, head)]
            + [(t, i1 + head, i2 + head, j1 + head, j2 + head) for t, i1, i2, j1, j2 in middle]
            + [('equal', n - tail, n, m - tail, m)])


def _with_endings(new, old):
    """*new* (LF only, as a text box gives it) with the endings *old* has: an
    unchanged line keeps its own, a changed one that of the line it replaces, and
    an added one that of its neighbour in the person's own text."""
    parts = re.split(r'(\r\n|\r|\n)', old)
    lines, ends = parts[::2], parts[1::2] + ['']
    kinds = list(dict.fromkeys(ends[:-1]))       # in file order: a tie has one answer
    if len(kinds) <= 1:
        return new.replace('\n', kinds[0] if kinds else '\n')
    fallback = max(kinds, key=ends.count)
    before, after = _own_neighbours(lines, ends, old)
    new_lines = new.split('\n')
    out = [fallback] * len(new_lines)
    for _tag, i1, i2, j1, j2 in _pairing(lines, new_lines):
        for k in range(j2 - j1):
            i = min(i1 + k, i2)
            out[j1 + k] = (ends[i] if i < i2 and ends[i] else
                           before[i] or after[i] or fallback)
    out[-1] = ''
    return ''.join(x + e for x, e in zip(new_lines, out))


def _tool_spans(text):
    """[(name, start, end)] of what Archeus's own block writers take as their blocks:
    the guard must hold for their reading, not only for this module's."""
    from claude_sessions import claude_md, config    # config reads the Claude home on import
    named = [(config._GMCP_START.format(name=n), config._GMCP_END.format(name=n))
             for n in sorted({m[1][4:] for m in _MARKER.finditer(text) if m[1].startswith('MCP:')})]
    pairs = claude_md._ALL_BLOCKS + ((config._CONV_START, config._CONV_END), *named)
    return [(start[5:-len(':START -->')], a, b)
            for start, end in pairs for a, b in claude_md.block_spans(text, start, end)]


def _blocks(text):
    """[(name, start, end, shape)] of the machine-written blocks, in file order: this
    module's reading widened by the writers'. A marker without its partner (no END
    before the next START of its name, or a lone END) owns its own line only, so
    the person's text after it stays theirs; its shape says which marker it is.
    A CRLF's carriage return belongs to the block it closes."""
    marks, found, i = list(_MARKER.finditer(text)), [], 0
    while i < len(marks):
        m = marks[i]
        j = next((k for k in range(i + 1, len(marks)) if marks[k][1] == m[1]), None)
        if m[2] == 'END' or j is None or marks[j][2] == 'START':
            found.append((m[1], m.start(), m.end(), m[2]))
            i += 1
            continue
        found.append((m[1], m.start(), marks[j].end(), 'whole'))
        i = j + 1
    found += [(name, a, b, 'whole') for name, a, b in _tool_spans(text)]
    out = []
    for name, a, b, shape in sorted(found, key=lambda x: (x[1], -x[2])):
        b += text[b - 1:b] != '\r' and text[b:b + 1] == '\r'
        if out and a < out[-1][2]:
            out[-1] = (out[-1][0], out[-1][1], max(out[-1][2], b), out[-1][3])
        else:
            out.append((name, a, b, shape))
    return out


def _kept(text):
    """What a write must leave byte for byte: the blocks as shown, and each block as
    its writer finds it."""
    return ([text[a:b] for _n, a, b, _s in _blocks(text)],
            [(name, text[a:b]) for name, a, b in _tool_spans(text)])


def _parts(text):
    """The text cut into the person's own and each tool block, in file order; the
    parts joined are the text. Blank space between blocks goes with its neighbour."""
    cuts, pos = [], 0
    for name, start, end, _shape in _blocks(text) + [(None, len(text), len(text), None)]:
        gap = text[pos:start]
        if gap.strip():
            cuts.append([None, pos])
        if name is not None:
            end += text[end:end + 1] == '\n'
            cuts.append([name, start if cuts else 0])
        pos = end
    if text and not cuts:
        cuts.append([None, 0])
    stops = [c[1] for c in cuts[1:]] + [len(text)]
    return [{'block': name, 'text': text[a:b], 'tokens': tokens_estimate(text[a:b])}
            for (name, a), b in zip(cuts, stops)]


def _imports(text):
    """The `@path` files the text names, outside code. Never opened: they are
    listed as not counted."""
    plain = re.sub(r'```.*?(?:```|\Z)|`[^`\n]*`', ' ', text, flags=re.S)
    names = (n.rstrip('.,;:)') for n in re.findall(r'(?<!\S)@(\S+)', plain))
    return list(dict.fromkeys(n for n in names if re.search(r'[./\\]', n)))


def _dir(owner_id):
    return os.path.join(paths.archeus_home(), 'backups', 'claude-md', owner_id)


def _stored(owner_id):
    """The kept versions' ids, oldest first."""
    try:
        names = os.listdir(_dir(owner_id))
    except FileNotFoundError:
        return []
    return sorted(n[:-3] for n in names if n.endswith('.md') and VERSION.fullmatch(n[:-3]))


def _stored_bytes(owner_id, version):
    if not VERSION.fullmatch(version) or version not in _stored(owner_id):
        raise lifecycle.NotFound(version)
    data = _read(os.path.join(_dir(owner_id), version + '.md'))
    if _sha(data) != version[21:]:
        _refuse('that kept version is damaged')
    return data


def _sweep(folder):
    """Remove the temporary files that a killed save left in *folder*. A young one may
    be another process's save in progress."""
    try:
        with os.scandir(folder) as found:
            names = [e for e in found if _TMP.fullmatch(e.name)]
    except OSError:
        return
    for e in names:
        try:
            if (e.is_file(follow_symlinks=False)
                    and time.time() - e.stat(follow_symlinks=False).st_mtime > STALE_S):
                os.remove(e.path)
        except OSError:
            pass                                # tried again at the next write


def _create(tmp, path, data, mode):
    """*tmp* at *path* only while nothing is there: FileExistsError otherwise."""
    try:
        if os.name == 'nt':
            os.rename(tmp, path)                # on Windows it never replaces
        else:
            os.link(tmp, path)
        return
    except FileExistsError:
        raise
    except OSError:
        pass                                    # a file system without hard links
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), mode)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    except BaseException:
        os.remove(path)
        raise


def _replace(path, data, mode, expected=None, new_mode=0o600):
    """*data* at *path*, whole or not at all; with *expected*, only while the
    file still has that hash."""
    folder = os.path.dirname(path)
    # made with the mode it will have (less the umask): Archeus changes no file's mode
    mode = new_mode if mode is None else mode
    with _WRITING:
        _sweep(folder)
        tmp = os.path.join(folder, '.claude-md-%d.tmp' % time.time_ns())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), mode)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            if expected is not None and _sha(_read(path)) != expected:
                _refuse('CLAUDE.md changed while it was being saved; nothing was written',
                        changed=True)
            if expected == NO_FILE:
                try:
                    _create(tmp, path, data, mode)
                except FileExistsError:
                    _refuse('CLAUDE.md changed while it was being saved; nothing was written',
                            changed=True)
            else:
                os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


def _keep(owner_id, data):
    have = _stored(owner_id)
    if have and have[-1][21:] == _sha(data):
        return
    os.makedirs(_dir(owner_id), mode=0o700, exist_ok=True)
    stamp = max(time.time_ns(), int(have[-1][:20]) + 1 if have else 0)
    _replace(os.path.join(_dir(owner_id), '%020d-%s.md' % (stamp, _sha(data))), data, None)


def _write(tx, actor, owner, path, current, data, restored):
    if data == current:
        return {'hash': _sha(current), 'size': len(current), 'changed': False}
    if len(data) > MAX_BYTES:
        raise ValueError('CLAUDE.md holds at most %d KiB' % (MAX_BYTES // 1024))
    try:
        mode = None if current is None else stat.S_IMODE(os.stat(path).st_mode)
        # the person locked it; a rename would get round that on POSIX, and on Windows
        # would fail and leave a read-only copy of the new text behind
        if mode is not None and not mode & stat.S_IWUSR:
            _refuse('CLAUDE.md is read-only: nothing was written')
        if current is not None:
            _keep(owner.id, current)            # first: no kept version, no write
        # a file new to a repository gets what an editor would give it; the umask applies
        _replace(path, data, mode, expected=_sha(current),
                 new_mode=0o666 if owner.kind == 'project' else 0o600)
    except OSError as e:
        _refuse('CLAUDE.md was not written: %s' % (e.strerror or type(e).__name__))
    for old in _stored(owner.id)[:-KEEP]:
        try:
            os.remove(os.path.join(_dir(owner.id), old + '.md'))
        except OSError:
            pass                                # pruned again after the next write
    tx.append(new_event('%s.instructions_saved' % owner.kind, owner, actor,
                        payload={'hash': _sha(data), 'size': len(data), 'restored': restored},
                        **({'project': owner.id} if owner.kind == 'project' else {})))
    return {'hash': _sha(data), 'size': len(data), 'changed': True}


def _opened(tx, actor, owner, base_hash):
    """(path, the bytes on disk) for a write based on *base_hash*."""
    if actor.kind != 'user_device':
        raise errors.NotPermitted('only a user device writes a CLAUDE.md')
    if owner.kind == 'project':             # before `_target`, which looks at the folder
        for root in _entity(tx.conn, owner).root_paths[:1]:
            if folders.unlookable(os.path.normpath(os.path.join(root, NAME))) == folders.NETWORK:
                _refuse(ON_NETWORK)
    path = _target(tx.conn, owner)
    current = _read(path)
    if _sha(current) != base_hash:
        _refuse('CLAUDE.md changed since you opened it; nothing was written', changed=True)
    return path, current


def save(tx, *, actor, base_hash, text, account_id=None, project_id=None):
    owner = _owner(account_id, project_id)
    path, current = _opened(tx, actor, owner, base_hash)
    if '\x00' in text:
        raise ValueError('the text is not plain text')
    bom, old = (False, '') if current is None else _text(current)
    new = _with_endings(_lf(text), old)
    if _kept(new) != _kept(old):
        lf = [_kept(re.sub(r'\r\n?', '\n', t)) for t in (new, old)]
        if lf[0] == lf[1]:      # only the endings differ: the box never sends any
            _refuse('saving would change the line endings inside a machine-written block: this '
                    'file mixes line endings, so nothing was written. Give it one kind of line '
                    'ending in a text editor', blocks=True)
        _refuse('the edit touches a machine-written block (between its START and END markers): '
                'those are kept exactly, so nothing was written', blocks=True)
    try:
        data = (BOM if bom else b'') + new.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('the text is not valid Unicode') from None
    return _write(tx, actor, owner, path, current, data, False)


def restore(tx, *, actor, base_hash, version, account_id=None, project_id=None):
    """An earlier version back, as a write like any other. Machine-written blocks
    stay as they are now, put in the places the old version had them."""
    owner = _owner(account_id, project_id)
    path, current = _opened(tx, actor, owner, base_hash)
    data = _stored_bytes(owner.id, version)
    if current is not None:
        bom, old = _text(data)
        now = _text(current)[1]
        then, kept = _blocks(old), _blocks(now)
        if [(b[0], b[3]) for b in then] != [(b[0], b[3]) for b in kept]:
            _refuse('that version has different machine-written blocks than the file has now, so '
                    'restoring it would change them; copy the text you need instead', blocks=True)
        for (_n, s, e, _s), (_m, s2, e2, _t) in reversed(list(zip(then, kept))):
            piece, rest = now[s2:e2], old[e:]
            if piece.endswith('\r') and not rest.startswith('\n'):
                rest = '\n' + rest                # the version ended where today's line goes on
            old = old[:s] + piece + rest
        if _kept(old) != _kept(now):
            _refuse('restoring that version would change a machine-written block; copy the text '
                    'you need instead', blocks=True)
        data = (BOM if bom else b'') + old.encode('utf-8')
    return _write(tx, actor, owner, path, current, data, True)


def read(conn, account_id=None, version=None, *, project_id=None):
    """What the file holds now, by part, and the kept versions newest first; with
    *version*, that version's text too."""
    owner = _owner(account_id, project_id)
    data = _current(conn, owner)
    text = '' if data is None else _lf(_text(data)[1])
    out = {'exists': data is not None, 'hash': _sha(data),
           'size': 0 if data is None else len(data), 'text': text,
           'parts': _parts(text), 'imports': _imports(text), 'versions': []}
    for v in reversed(_stored(owner.id)):
        out['versions'].append({
            'id': v, 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(int(v[:20]) // 10**9)),
            'size': os.path.getsize(os.path.join(_dir(owner.id), v + '.md'))})
    if version is not None:
        out['version'] = {'id': version, 'text': _lf(_text(_stored_bytes(owner.id, version))[1])}
    return out


def _look(path):
    """(lstat of *path*, None), (None, None) when there is nothing, or (None, why it is
    not looked at). Every part is read before the next, so no link or junction is followed."""
    if folders._away(path):
        return None, 'network'
    drive, rest = os.path.splitdrive(path)
    at, st = drive + os.sep, None
    for part in rest.replace(os.altsep or os.sep, os.sep).split(os.sep):
        if not part:
            continue
        at = os.path.join(at, part)
        try:
            st = os.lstat(at)
        except (FileNotFoundError, NotADirectoryError):
            return None, None
        except PermissionError:
            return None, 'no_permission'
        except (OSError, ValueError):
            return None, 'unreadable'
        if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_reparse_tag', 0) & _SURROGATE:
            return None, 'link'
    return st, None


def _within(path, roots):
    here = os.path.normcase(path)
    return any(here.startswith(os.path.join(os.path.normcase(os.path.normpath(r)), ''))
               for r in roots)


def _import_path(name, folder):
    """The path an import names, or None when its text alone says not to look."""
    if len(name) > 1024 or '\0' in name:
        return None
    if name.startswith('~'):
        if name[1:2] not in ('/', '\\'):
            return None
        name = os.path.expanduser('~') + name[1:]
    if folders._away(name):
        return None
    drive, rest = os.path.splitdrive(name)
    if ':' in rest or (drive and rest[:1] not in ('/', '\\')):
        return None
    # Windows drops a trailing dot or space and opens a device by its bare name
    if any(x not in ('', '.', '..') and (x[-1] in '. ' or folders._DEVICE.match(x))
           for x in re.split(r'[\\/]', rest)):
        return None
    return os.path.normpath(os.path.join(folder, name))


def _import_exists(name, folder, roots):
    """Whether the imported file is there; None when it is not looked at."""
    path = _import_path(name, folder)
    if path is None or not _within(path, roots):
        return None
    st, why = _look(path)
    return None if why else st is not None and stat.S_ISREG(st.st_mode)


def _loaded_file(path):
    """(what one CLAUDE.md is, the names its text imports)."""
    out = {'exists': None, 'size': None, 'tokens': None, 'unread': None}
    st, why = _look(path)
    if why:
        return dict(out, unread=why), []
    if st is None:
        return dict(out, exists=False), []
    out['exists'] = True
    if not stat.S_ISREG(st.st_mode):
        return dict(out, unread='not_a_file'), []
    out['size'] = st.st_size
    if st.st_size > MAX_BYTES:
        return dict(out, unread='too_large'), []
    # ponytail: a part swapped for a link between the walk and this open is followed; the
    # answer holds no text, only a size, a count and the names after `@`
    try:
        with open(path, 'rb') as f:
            data = f.read(MAX_BYTES + 1)
    except PermissionError:
        return dict(out, unread='no_permission'), []
    except OSError:
        return dict(out, unread='unreadable'), []
    if len(data) > MAX_BYTES:
        return dict(out, unread='too_large'), []
    text = _lf(data.decode('utf-8-sig', 'replace'))
    return dict(out, size=len(data), tokens=tokens_estimate(text)), _imports(text)


def _candidates(accounts, root):
    """[(kind, account, path)], broadest first: each account's own file, then what a run in
    *root* discovers (`sources`), the farthest parent folder first."""
    found = [('account', a, os.path.join(_home_path(a), NAME)) for a in accounts]
    own = {os.path.normcase(p) for _k, _a, p in found}
    mds, step = sources._claude_mds(root), len(sources._MDS)
    for i in range(len(mds) - step, 0, -step):
        found += [('parent', None, p) for _s, _l, p in mds[i:i + step]
                  if os.path.normcase(p) not in own]
    return found + [('local' if src == 'local' else 'project', None, p)
                    for src, _l, p in mds[:step]]


def _agents(root):
    """[('agents', None, path)] of every place Claude Code reads an AGENTS.md from for a
    session in *root* (the folders it looks in for a CLAUDE.md), broadest first."""
    folders_up = [os.path.dirname(p) for _s, _l, p in
                  sources._claude_mds(root)[::len(sources._MDS)]]
    return [('agents', None, os.path.join(d, rel)) for d in reversed(folders_up)
            for rel in ('AGENTS.md', os.path.join('.claude', 'AGENTS.md'))]


def _claude_reads_agents(found, files, unseen):
    """Claude Code's default rule (its memory page): AGENTS.md only when no CLAUDE.md,
    .claude/CLAUDE.md or CLAUDE.local.md is in the folder or above; the person's own
    ~/.claude/CLAUDE.md does not count. None: a place was not looked at."""
    own = os.path.normcase(os.path.join(os.path.expanduser('~'), '.claude', NAME))
    there = [f['exists'] for (kind, _a, path), f in zip(found, files)
             if kind != 'account' and os.path.normcase(path) != own]
    if True in there:
        return False
    return None if unseen or None in there else True


def loaded(conn, project_id, account_id=None, homes=None):
    """The CLAUDE.md files a Claude Code session in the project's first root loads, the
    AGENTS.md files there are and whether it reads them, and
    whether what each imports is there. Never a file's text. `homes` masks the paths as
    other reads do."""
    project = _entity(conn, Ref('project', project_id))
    if not project.root_paths:
        _refuse('this project has no folder')
    root = os.path.abspath(project.root_paths[0])
    if account_id is None:
        accounts = [r.entity for r in rows.where(conn, entities.Account)
                    if _has_claude_md(r.entity)]
    else:
        accounts = [_entity(conn, Ref('account', account_id))]
    account_homes = {a.id: _home_path(a) for a in accounts}
    found = _candidates(accounts, root)
    # over the limit, the farthest parent folders go first
    spare = [i for i, c in enumerate(found) if c[0] == 'parent'][:max(0, len(found) - MAX_FILES)]
    found = [c for i, c in enumerate(found) if i not in spare]
    claude = len(found)
    # inside the same cap, the farthest first out
    agents = _agents(root)
    found += agents[max(0, len(agents) - (MAX_FILES - claude)):]

    def shown(text):
        return text if homes is None else scrub_text(redact(text), homes)

    deadline = time.monotonic() + SECONDS
    files, cut = [None] * len(found), False
    # the person's own and the project's files before any parent folder's, nearest first
    for i in sorted(range(len(found)),
                    key=lambda i: (i >= claude, found[i][0] == 'parent', -i)):
        kind, account, path = found[i]
        if time.monotonic() > deadline:
            cut = True
            facts, names = {'exists': None, 'size': None, 'tokens': None, 'unread': 'time'}, []
        else:
            facts, names = _loaded_file(path)
        roots = [root, *([account_homes[account.id]] if account else account_homes.values())]
        imports = []
        for name in names[:MAX_IMPORTS]:
            late = time.monotonic() > deadline
            cut = cut or late
            imports.append({'name': shown(name)[:200], 'exists': None if late else
                            _import_exists(name, os.path.dirname(path), roots)})
        files[i] = dict(facts, kind=kind, account=account and account.label, path=shown(path),
                        editable=kind == 'project' and path == os.path.join(root, NAME),
                        imports=imports, more_imports=max(0, len(names) - MAX_IMPORTS))
    reads = _claude_reads_agents(found[:claude], files[:claude], spare or cut)
    # most folders have no AGENTS.md: only the ones there are listed
    files = files[:claude] + [dict(f, claude_reads=reads) for f in files[claude:] if f['exists']]
    # a session uses one account: with several, their files are not added together
    per_account = len(accounts) > 1
    return {'files': files, 'more_files': len(spare), 'cut': cut,
            'tokens': sum(f['tokens'] or 0 for f in files
                          if not (per_account and f['kind'] == 'account')
                          and f.get('claude_reads', True) is True),
            'per_account': per_account,
            'limits': {'files': MAX_FILES, 'imports': MAX_IMPORTS, 'seconds': SECONDS}}
