"""`archeus migrate inventory` (P22-H, step H1): the old Archeus's stores under a
given home and the given projects, with size and hash, as one sorted manifest.

Read only: nothing under a source is written, locked, renamed or followed
through a link. No real home is ever guessed: no `~`, no environment variable.
"""

import ctypes
import hashlib
import json
import os
import re
import stat

from ..core import homes as H
from ..infra import folders, paths
from ..infra.artifacts import store
from . import sources

KIND = 'archeus-legacy-inventory'
#: the old app's workdir and what it manages in a project (survey §2); the rest
#: of a project is the project's own and is not walked
PROJECT_TOPS = ('.archeus', '.claude', 'CLAUDE.md', 'AGENTS.md', 'notes', 'docs')
_SETTINGS_MAX = 8 << 20
_NAME_SURROGATE = 0x20000000     # a symlink or junction; a cloud placeholder is neither


class Refused(ValueError):
    pass


def _long(path):
    return '\\\\?\\' + path if os.name == 'nt' else path


def _is_link(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_reparse_tag', 0) & _NAME_SURROGATE)


def _within(path, base):
    path, base = os.path.normcase(path), os.path.normcase(base)
    try:
        return os.path.commonpath([path, base]) == base
    except ValueError:          # another drive
        return False


def _remote_drive(path):
    return (os.name == 'nt' and path[1:2] == ':'
            and ctypes.windll.kernel32.GetDriveTypeW(path[:2] + '\\') == 4)


def _local(path):
    """*path* made absolute, refused before anything touches it if it is on a network."""
    for step in (str, os.path.abspath):
        path = step(path)
        s = path.replace('/', '\\')
        if re.match(r'\\\\\?\\[A-Za-z]:\\', s):
            path = s = s[4:]
        if s.startswith('\\\\') or _remote_drive(s):
            raise Refused('a network or device path is not inventoried')
    if folders.unlookable(path):            # a link above the source may lead to a share
        raise Refused('a path that leads to a network or device is not inventoried')
    return path


def _folder(path, what):
    """Refuse a source that is not a plain folder."""
    try:
        st = os.lstat(_long(path))
    except OSError:
        raise Refused('%s is not a folder that can be read' % what) from None
    if _is_link(st):
        raise Refused('%s is a link or junction: name the folder itself' % what)
    if not stat.S_ISDIR(st.st_mode):
        raise Refused('%s is not a folder that can be read' % what)


def _apart(path, mine):
    theirs = os.path.realpath(path)
    if _within(mine, theirs) or _within(theirs, mine):
        raise Refused("Archeus's own home is inside a source, or a source is inside it")


def _open_read(path):
    """Open for reading in a way that lets the old app rename or delete the file."""
    if os.name == 'nt':
        import _winapi
        import msvcrt
        handle = _winapi.CreateFile(_long(path), _winapi.GENERIC_READ, 7, 0,
                                    _winapi.OPEN_EXISTING, 0, 0)
        return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), 'rb')
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb')


def _digest(path):
    """The stat and sha256 of one unchanging read, or None if it never held still."""
    for _ in range(3):
        before = os.lstat(_long(path))
        with _open_read(path) as f:
            opened = os.fstat(f.fileno())
            if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
                continue        # swapped for another file or a link since the lstat
            sha, n = hashlib.sha256(), 0
            for chunk in iter(lambda: f.read(1 << 20), b''):
                sha.update(chunk)
                n += len(chunk)
            after = os.fstat(f.fileno())
        if (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns) == (
                n, after.st_mtime_ns):
            return after, sha.hexdigest()
    return None


def _settings(folder, notes):
    """The old settings, parsed from our own read: only to find the account folders."""
    for name in ('archeus.json', 'claudectl.json'):
        path = os.path.join(folder, name)
        try:
            if _is_link(os.lstat(_long(path))):
                notes.append('.claude/%s is a link: accounts named only there are not listed' % name)
                return {}
            with _open_read(path) as f:
                value = json.loads(f.read(_SETTINGS_MAX).decode('utf-8-sig'))
            if not isinstance(value, dict):
                raise ValueError
            return value
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            notes.append('.claude/%s could not be parsed: accounts named only there are not '
                         'listed' % name)
            return {}
    return {}


def _account(named, home, kind, notes):
    """The account folder *named* in the settings, or None when it is not read."""
    if named == '~' or named[:2] in ('~/', '~\\'):
        named = home + named[1:]      # `~` is the home being inventoried, never this user's
    path = os.path.normpath(named) if os.path.isabs(named) else None
    if path is None or not _within(path, home) or os.path.normcase(path) == os.path.normcase(home):
        notes.append('a %s account folder named in the settings is not inside --home: not read'
                     % kind)
        return None
    step = home
    for part in os.path.relpath(path, home).split(os.sep):
        step = os.path.join(step, part)
        try:
            _folder(step, 'an account folder named in the settings')
        except Refused:
            if os.path.lexists(_long(step)):
                raise
            notes.append('a %s account folder named in the settings is not there' % kind)
            return None
    return path


def _roots(home, projects, notes):
    """[(id, kind, path, the names to walk or None for all)]"""
    mine = os.path.realpath(paths.archeus_home())
    _folder(home, '--home')
    if _within(os.path.realpath(home), mine):
        raise Refused("--home is inside Archeus's own home")
    found = {'claude': [], 'codex': [], 'pi': []}
    builtin = {'claude': ('.claude',), 'codex': ('.codex',), 'pi': ('.pi', 'agent')}
    for kind, parts in builtin.items():
        step = home
        for part in parts:
            step = os.path.join(step, part)
            if not os.path.lexists(_long(step)):
                break
            _folder(step, '/'.join(parts))
        else:
            found[kind].append(step)
    settings = _settings(found['claude'][0], notes) if found['claude'] else {}
    named = {'claude': [settings.get('claude_config_dir')], 'codex': [], 'pi': []}
    extra = settings.get('homes') if isinstance(settings.get('homes'), dict) else {}
    for kind, entries in (('claude', settings.get('accounts')), ('codex', extra.get('codex')),
                          ('pi', extra.get('pi'))):
        named[kind] += [e.get('dir') for e in entries if isinstance(e, dict)] \
            if isinstance(entries, list) else []
    seen = {os.path.normcase(p) for ps in found.values() for p in ps}
    for kind, dirs in named.items():
        for d in dirs:
            path = _account(d, home, kind, notes) if isinstance(d, str) and d else None
            if path and os.path.normcase(path) not in seen:
                seen.add(os.path.normcase(path))
                found[kind].append(path)
    backups = sorted(n for n in os.listdir(_long(home)) if n.startswith('.claude.json'))
    roots = [('home', 'home', home, tuple(backups))]
    roots += [('%s%d' % (kind, i), kind, p, None)
              for kind, ps in found.items() for i, p in enumerate(ps, 1)]
    for i, p in enumerate(sorted({os.path.normcase(p): p for p in projects}.values(),
                                 key=os.path.normcase), 1):
        _folder(p, '--project')
        handoffs = [n for n in os.listdir(_long(p)) if re.fullmatch(r'.*handoff.*\.md', n, re.I)]
        roots.append(('project%d' % i, 'project', p, (*PROJECT_TOPS, *handoffs)))
    for _id, kind, path, _tops in roots:
        if kind != 'home':
            _apart(path, mine)
    return roots


def _walk(rid, kind, base, rel, others, out, take):
    path = os.path.join(base, *rel.split('/'))
    entry = {'root': rid, 'path': rel, 'status': 'ok'}
    try:
        st = os.lstat(_long(path))
        link = _is_link(st)
        if stat.S_ISDIR(st.st_mode) and not link:
            if os.path.normcase(path) in others:
                return                                    # walked as its own root
            exists = sources.exists_only(kind, rel)
            if not exists:
                for name in sorted(os.listdir(_long(path))):
                    _walk(rid, kind, base, '%s/%s' % (rel, name) if rel else name, others, out,
                          take)
                return
            out.append(dict(entry, store=exists, category='D', format='folder'))
            return
        name, category, read = sources.classify(kind, rel)
        entry.update(store=name, category=category,
                     format=os.path.splitext(rel)[1][1:].lower() or 'none')
        if link:
            entry['status'] = 'link'
        elif not stat.S_ISREG(st.st_mode):
            entry['status'] = 'unreadable'
        else:
            if read and take:
                got = take(path)
                if got:
                    st, entry['sha256'] = got
                else:
                    entry['status'] = 'changed'
            if category != 'C':          # a login file or key is listed by path only
                entry.update(size=st.st_size, mtime_ns=st.st_mtime_ns)
    except FileNotFoundError:
        entry['status'] = 'vanished'
    except OSError:
        entry['status'] = 'unreadable'
    out.append(entry)


def scan(home, projects, take):
    """(the roots as [(id, kind, path, names)], the same as shown, notes, entries), sorted.
    *take* reads each file that may be read; None lists without reading."""
    try:
        home, projects, notes = _local(home), [_local(p) for p in projects], []
        roots = _roots(home, projects, notes)
    except Refused:
        raise
    except ValueError as e:              # ARCHEUS_HOME itself is unusable
        raise Refused(str(e)) from None
    except OSError:
        raise Refused('a source folder could not be read') from None
    scrub = H.Homes([home])
    every, entries = {os.path.normcase(r[2]) for r in roots if r[1] not in ('home', 'project')}, []
    listed = []
    for rid, kind, base, tops in roots:
        others = every - {os.path.normcase(base)}
        for top in (('',) if tops is None else tops):
            if not top or os.path.lexists(_long(os.path.join(base, top))):
                _walk(rid, kind, base, top, others, entries, take)
        shown = H.scrub_shape(H.scrub_text(base, scrub)).replace('\\', '/')
        listed.append({'id': rid, 'kind': kind, 'path': shown})
    return (roots, sorted(listed, key=lambda r: r['id']), sorted(notes),
            sorted(entries, key=lambda e: (e['root'], e['path'])))


def encode(manifest):
    return (json.dumps(manifest, sort_keys=True, indent=1) + '\n').encode('ascii')


def build(home, projects):
    """The manifest bytes: sorted, and the same trees give the same bytes."""
    _, listed, notes, entries = scan(home, projects, _digest)
    listed = [r for r in listed                    # the home itself only when it holds something
              if r['kind'] != 'home' or any(e['root'] == r['id'] for e in entries)]
    return encode({'kind': KIND, 'version': 1, 'roots': listed, 'notes': notes,
                   'entries': entries})


def load(sha):
    try:
        manifest = json.loads(store.get(sha))
        if manifest['kind'] != KIND:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise Refused('no inventory at %.64s' % sha) from None
    return manifest


def _shown(text):
    return ''.join(c if c.isprintable() else '?' for c in text)


def _line(e):
    return _shown('%s  %-18s %12s  %s  %s/%s' % (
        e['category'] or '-', e['store'], e.get('size', '-'),
        e.get('sha256', 'not read' if e['status'] == 'ok' else e['status']), e['root'], e['path']))


def summary(manifest):
    entries = manifest['entries']
    counts = ', '.join('%s %d' % (label, sum(e['category'] == c for e in entries))
                       for c, label in (('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D'),
                                        (None, 'unsupported')))
    return (['%d entries, %d bytes: %s' % (len(entries), sum(e.get('size', 0) for e in entries),
                                           counts)]
            + ['note: ' + _shown(n) for n in manifest['notes']]
            + [_line(e) for e in entries if e['status'] != 'ok'])


def report(manifest):
    return (['%s  %s' % (r['id'], _shown(r['path'])) for r in manifest['roots']]
            + summary(dict(manifest, entries=[]))[1:]
            + [_line(e) for e in manifest['entries']]
            + summary(manifest)[:1])
