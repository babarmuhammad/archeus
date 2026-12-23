"""An account's own global CLAUDE.md: read, save, keep earlier versions, restore.

The person wrote this file and Claude Code reads it, so losing text is the worst
outcome. The path comes only from the registered account's home. Before a write
the bytes on disk are kept under `<ARCHEUS_HOME>/backups/claude-md/<account>/`;
if that fails, nothing is written. The text never enters an event, a log or an
error: only its hash and size do.

Ceiling: Claude Code can write the file between the last hash check and the
rename; no portable lock stops that.
"""

import difflib
import hashlib
import os
import re
import stat
import time

from ...infra import paths
from ...infra.db import rows
from ..domain import entities
from ..domain.events import new_event
from ..domain.values import Ref
from . import errors, lifecycle

NAME = 'CLAUDE.md'
MAX_BYTES = 256 * 1024
#: ponytail: a count, not a size budget: 50 versions of at most 256 KiB
KEEP = 50
#: the hash of "there is no file"
NO_FILE = 'none'
BOM = b'\xef\xbb\xbf'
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


def _target(conn, account_id):
    """The file of a registered account, from its home and nothing else."""
    row = rows.get(conn, entities.Account, account_id)
    if row is None:
        raise lifecycle.NotFound(account_id)
    a = row.entity
    if a.harness_id != 'claude_code' or a.node_id is not None:
        _refuse('only a Claude Code account on this computer has a CLAUDE.md')
    if a.home_ref:
        home = os.path.abspath(os.path.expanduser(a.home_ref))
    else:
        from claude_sessions import config      # the default login, as the adapter resolves it
        home = os.path.abspath(config.resolve_config_dir(None))
    if not os.path.isdir(home):
        _refuse('the login folder of this account does not exist on this computer')
    real = os.path.realpath(os.path.join(home, NAME))
    root = os.path.normcase(os.path.realpath(home))
    if not os.path.normcase(real).startswith(os.path.join(root, '')):
        _refuse('CLAUDE.md is a link that leaves the login folder: Archeus does not follow it')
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


def _text(data):
    """(had a BOM, the text with its endings as they are)."""
    bom = data.startswith(BOM)
    try:
        return bom, data[len(BOM) if bom else 0:].decode('utf-8')
    except UnicodeDecodeError:
        _refuse('CLAUDE.md is not UTF-8: Archeus leaves it as it is')


def _lf(text):
    return re.sub(r'\r\n?', '\n', text)


def _with_endings(new, old):
    """*new* (LF only, as a text box gives it) with the endings *old* has: an
    unchanged line keeps its own, a new one takes the file's commonest."""
    parts = re.split(r'(\r\n|\r|\n)', old)
    lines, ends = parts[::2], parts[1::2] + ['']
    common = max(set(ends[:-1]), key=ends.count) if len(ends) > 1 else '\n'
    if set(ends[:-1]) <= {common}:
        return new.replace('\n', common)
    new_lines = new.split('\n')
    out = [common] * len(new_lines)
    same = difflib.SequenceMatcher(None, lines, new_lines, autojunk=False)
    for i, j, n in same.get_matching_blocks():
        for k in range(n):
            out[j + k] = ends[i + k] or common
    out[-1] = ''
    return ''.join(x + e for x, e in zip(new_lines, out))


def _blocks(text):
    """[(name, start, end)] of the machine-written blocks. A START with no END
    owns the rest of the file; a lone END owns its own line."""
    marks, out, i = list(_MARKER.finditer(text)), [], 0
    while i < len(marks):
        m = marks[i]
        if m[2] == 'END':
            out.append((m[1], m.start(), m.end()))
            i += 1
            continue
        j = next((k for k in range(i + 1, len(marks))
                  if marks[k][1] == m[1] and marks[k][2] == 'END'), None)
        if j is None:
            out.append((m[1], m.start(), len(text)))
            break
        out.append((m[1], m.start(), marks[j].end()))
        i = j + 1
    return out


def _spans(text):
    return [text[s:e] for _n, s, e in _blocks(text)]


def _dir(account_id):
    return os.path.join(paths.archeus_home(), 'backups', 'claude-md', account_id)


def _stored(account_id):
    """The kept versions' ids, oldest first."""
    try:
        names = os.listdir(_dir(account_id))
    except FileNotFoundError:
        return []
    return sorted(n[:-3] for n in names if n.endswith('.md') and VERSION.fullmatch(n[:-3]))


def _stored_bytes(account_id, version):
    if not VERSION.fullmatch(version) or version not in _stored(account_id):
        raise lifecycle.NotFound(version)
    data = _read(os.path.join(_dir(account_id), version + '.md'))
    if _sha(data) != version[21:]:
        _refuse('that kept version is damaged')
    return data


def _replace(path, data, mode, expected=None):
    """*data* at *path*, whole or not at all; with *expected*, only while the
    file still has that hash."""
    tmp = os.path.join(os.path.dirname(path), '.claude-md-%d.tmp' % time.time_ns())
    # made with the mode it will have (less the umask): Archeus changes no file's mode
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0),
                 0o600 if mode is None else mode)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if expected is not None and _sha(_read(path)) != expected:
            _refuse('CLAUDE.md changed while it was being saved; nothing was written',
                    changed=True)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _keep(account_id, data):
    have = _stored(account_id)
    if have and have[-1][21:] == _sha(data):
        return
    os.makedirs(_dir(account_id), mode=0o700, exist_ok=True)
    stamp = max(time.time_ns(), int(have[-1][:20]) + 1 if have else 0)
    _replace(os.path.join(_dir(account_id), '%020d-%s.md' % (stamp, _sha(data))), data, None)


def _write(tx, actor, account_id, path, current, data, restored):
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
            _keep(account_id, current)          # first: no kept version, no write
        _replace(path, data, mode, expected=_sha(current))
    except OSError as e:
        _refuse('CLAUDE.md was not written: %s' % (e.strerror or type(e).__name__))
    for old in _stored(account_id)[:-KEEP]:
        try:
            os.remove(os.path.join(_dir(account_id), old + '.md'))
        except OSError:
            pass                                # pruned again after the next write
    tx.append(new_event('account.instructions_saved', Ref('account', account_id), actor,
                        payload={'hash': _sha(data), 'size': len(data), 'restored': restored}))
    return {'hash': _sha(data), 'size': len(data), 'changed': True}


def _opened(tx, actor, account_id, base_hash):
    """(path, the bytes on disk) for a write based on *base_hash*."""
    if actor.kind != 'user_device':
        raise errors.NotPermitted('only a user device writes a CLAUDE.md')
    path = _target(tx.conn, account_id)
    current = _read(path)
    if _sha(current) != base_hash:
        _refuse('CLAUDE.md changed since you opened it; nothing was written', changed=True)
    return path, current


def save(tx, *, actor, account_id, base_hash, text):
    path, current = _opened(tx, actor, account_id, base_hash)
    bom, old = (False, '') if current is None else _text(current)
    new = _with_endings(_lf(text), old)
    if _spans(new) != _spans(old):
        _refuse('the edit touches a machine-written block (between its START and END markers): '
                'those are kept exactly, so nothing was written', blocks=True)
    try:
        data = (BOM if bom else b'') + new.encode('utf-8')
    except UnicodeEncodeError:
        raise ValueError('the text is not valid Unicode') from None
    return _write(tx, actor, account_id, path, current, data, False)


def restore(tx, *, actor, account_id, base_hash, version):
    """An earlier version back, as a write like any other. Machine-written blocks
    stay as they are now, put in the places the old version had them."""
    path, current = _opened(tx, actor, account_id, base_hash)
    data = _stored_bytes(account_id, version)
    if current is not None:
        bom, old = _text(data)
        now = _text(current)[1]
        then, kept = _blocks(old), _blocks(now)
        if [b[0] for b in then] != [b[0] for b in kept]:
            _refuse('that version has different machine-written blocks than the file has now, so '
                    'restoring it would change them; copy the text you need instead', blocks=True)
        for (_n, s, e), (_m, s2, e2) in reversed(list(zip(then, kept))):
            old = old[:s] + now[s2:e2] + old[e:]
        data = (BOM if bom else b'') + old.encode('utf-8')
    return _write(tx, actor, account_id, path, current, data, True)


def read(conn, account_id, version=None):
    """What the file holds now, and the kept versions newest first; with
    *version*, that version's text too."""
    data = _read(_target(conn, account_id))
    out = {'exists': data is not None, 'hash': _sha(data),
           'size': 0 if data is None else len(data),
           'text': '' if data is None else _lf(_text(data)[1]), 'versions': []}
    for v in reversed(_stored(account_id)):
        out['versions'].append({
            'id': v, 'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(int(v[:20]) // 10**9)),
            'size': os.path.getsize(os.path.join(_dir(account_id), v + '.md'))})
    if version is not None:
        out['version'] = {'id': version, 'text': _lf(_text(_stored_bytes(account_id, version))[1])}
    return out
