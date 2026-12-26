"""Read-only view of Claude Code's file checkpoints.

Claude Code snapshots a file before it edits it, so `/rewind` can restore an
earlier state. The store is `~/.claude/file-history/<session-id>/<name>@v<n>`,
where each file is the *whole* contents at that version — not a diff.

THE FORMAT IS NOT DOCUMENTED, so this module never assumes it.
------------------------------------------------------------
`<name>` is `sha256(<the absolute path exactly as the tool recorded it>)[:16]`.
That was established by hashing the file paths out of a real transcript and
matching them against the real directory — all 6 matched, none left over — and
it is re-established the same way on every call: we hash the paths *this*
session touched and look for them on disk. Nothing is decoded from the name.

The consequence is the important part: if Claude Code changes the scheme, the
lookup simply finds nothing and `history()` returns `recognised: False`. It
cannot mis-attribute one file's contents to another file's name, and the UI
turns the panel off rather than showing something invented. That is the only
honest posture for reading a private format, and it is why this is read-only:
archeus never writes here, never deletes here, and `/rewind` remains the only
thing that restores.
"""

import hashlib
import os
import re

from . import config as _c

_VER = re.compile(r'^([0-9a-f]{8,64})@v(0|[1-9][0-9]*)\Z')
_PLAIN_SID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]*\Z')


def store_dir(cfgdir=None):
    return os.path.join(cfgdir or _c.config_dir, 'file-history')


def _sdir(sid, cfgdir=None):
    if not _PLAIN_SID.match(sid):
        raise ValueError(f'not a plain session id: {sid!r}')
    return os.path.join(store_dir(cfgdir), sid)


def _key(path):
    """The on-disk name for a path, under the scheme observed on disk."""
    return hashlib.sha256(path.encode('utf-8', 'surrogatepass')).hexdigest()[:16]


def _versions(sdir):
    """{key: [(n, fullpath, size, mtime)]} for one session's snapshot dir."""
    out = {}
    try:
        names = os.listdir(sdir)
    except OSError:
        return out
    for name in names:
        m = _VER.match(name)
        if not m:
            continue
        full = os.path.join(sdir, name)
        try:
            st = os.stat(full)
        except OSError:
            continue
        out.setdefault(m.group(1), []).append(
            (int(m.group(2)), full, st.st_size, st.st_mtime))
    for v in out.values():
        v.sort(key=lambda t: t[0])
    return out


def _edited_paths(jsonl):
    """Absolute paths this session wrote to, in first-touch order.

    Read straight off the tool calls — the same source `filesS` uses — so no
    extra parse pass is introduced for this feature.
    """
    from . import transcripts
    seen, order = set(), []
    for o in transcripts.iter_json(jsonl, prefilter=('file_path', 'notebook_path')):
        msg = o.get('message')
        content = msg.get('content') if isinstance(msg, dict) else None
        if not isinstance(content, list):
            continue
        for c in content:
            if not isinstance(c, dict) or c.get('type') != 'tool_use':
                continue
            if c.get('name') not in ('Write', 'Edit', 'NotebookEdit', 'MultiEdit'):
                continue
            inp = c.get('input')
            if not isinstance(inp, dict):
                continue
            fp = inp.get('file_path') or inp.get('notebook_path')
            if isinstance(fp, str) and fp and fp not in seen:
                seen.add(fp)
                order.append(fp)
    return order


def history(sid, jsonl, cfgdir=None):
    """Checkpoints for one session.

    {recognised, files: [{path, name, versions: [{v, size, mtime}]}], orphans}

    `recognised` is False when the store exists but none of the paths this
    session edited resolve to a snapshot — i.e. the naming scheme moved. The
    caller must hide the panel in that case rather than guess.
    """
    sdir = _sdir(sid, cfgdir)
    if not os.path.isdir(sdir):
        return {'recognised': True, 'files': [], 'orphans': 0, 'store': False}
    bykey = _versions(sdir)
    if not bykey:
        return {'recognised': True, 'files': [], 'orphans': 0, 'store': False}
    files, matched = [], set()
    for path in _edited_paths(jsonl):
        vs = bykey.get(_key(path))
        if not vs:
            continue
        matched.add(_key(path))
        files.append({
            'path': path,
            'name': os.path.basename(path),
            'versions': [{'v': n, 'size': size, 'mtime': int(mt)}
                         for n, _f, size, mt in vs],
        })
    files.sort(key=lambda f: -f['versions'][-1]['mtime'])
    return {
        'recognised': bool(matched),
        'files': files,
        # snapshots we cannot name: an edit made before the transcript we have,
        # or a scheme change. Counted, never guessed at.
        'orphans': len(bykey) - len(matched),
        'store': True,
    }


def read_version(sid, path, v, cfgdir=None, limit=400000):
    """One snapshot's contents, or None. Read-only: nothing here restores.
    limit=None reads the whole snapshot."""
    full = os.path.join(_sdir(sid, cfgdir), f'{_key(path)}@v{int(v)}')
    if os.path.islink(full) or not os.path.isfile(full):    # a link could name any file
        return None
    try:
        with open(full, encoding='utf-8', errors='replace', newline='') as fh:
            return fh.read(limit)
    except OSError:
        return None


#: line pairs one pass of a comparison may look at, about a second of work
_DIFF_WORK = 5_000_000


def _matcher(x, y):
    """A SequenceMatcher with bounded work: its cost is lines times their repeats, and a
    small file of one repeated line would take minutes. An exact pass first; when it runs
    out, one that starts no match at a very common line (blank, a lone brace), which only
    then may show such a line as changed. Where that runs out too, a stretch counts as
    changed whole: coarser and still right."""
    import difflib

    class Bounded(difflib.SequenceMatcher):
        left = _DIFF_WORK

        def find_longest_match(self, alo=0, ahi=None, blo=0, bhi=None):
            ahi = len(self.a) if ahi is None else ahi
            self.left -= ahi - alo + sum(len(self.b2j.get(l, ())) for l in self.a[alo:ahi])
            if self.left < 0:
                return difflib.Match(alo, blo, 0)
            return super().find_longest_match(alo, ahi, blo, len(self.b) if bhi is None else bhi)

    for common in (False, True):
        m = Bounded(None, x, y, autojunk=common)
        m.get_opcodes()                 # kept by the matcher, so the caller does not pay again
        if m.left >= 0:
            break
    return m


def diff_versions(sid, path, a, b, cfgdir=None, clean=None):
    """Unified diff between two snapshots, for the read-only viewer. Both are
    read whole: a cap would hide every change past it and show no diff. *clean* rewrites
    each whole text before they are compared, so a redaction sees across lines."""
    ta, tb = (read_version(sid, path, a, cfgdir, limit=None),
              read_version(sid, path, b, cfgdir, limit=None))
    if ta is None or tb is None:
        return ''
    if clean is not None:
        ta, tb = clean(ta), clean(tb)
    name = os.path.basename(path)
    return unified(ta, tb, name + "@v%s" % a, name + "@v%s" % b)


def unified(ta, tb, name_a, name_b):
    """Unified diff of two whole texts, in bounded time; '' when they are the same."""
    import io
    # newline='\n' only: splitlines() also breaks on form feed and U+2028, which made a
    # content line look unterminated
    x, y = (list(io.StringIO(t, newline='\n')) for t in (ta, tb))
    groups = list(_matcher(x, y).get_grouped_opcodes(3))
    if not groups:
        return ''
    from . import render
    def line(prefix, l):
        # a last line without a newline would weld onto the next emitted line
        if l.endswith('\n'):
            return prefix + l
        return prefix + l + '\n\\ No newline at end of file\n'
    out = [f'--- {render.clean(name_a)}\n', f'+++ {render.clean(name_b)}\n']
    for g in groups:
        out.append('@@ -%s +%s @@\n' % (_hunk_range(g[0][1], g[-1][2]),
                                       _hunk_range(g[0][3], g[-1][4])))
        for tag, i1, i2, j1, j2 in g:
            if tag == 'equal':
                out.extend(line(' ', l) for l in x[i1:i2])
                continue
            if tag in ('replace', 'delete'):
                out.extend(line('-', l) for l in x[i1:i2])
            if tag in ('replace', 'insert'):
                out.extend(line('+', l) for l in y[j1:j2])
    return ''.join(out)


def _hunk_range(start, stop):
    """difflib's own hunk range format: 1-based start, count, '0' for empty."""
    length = stop - start
    if length == 1:
        return str(start + 1)
    return f'{start + 1 if length else start},{length}'
