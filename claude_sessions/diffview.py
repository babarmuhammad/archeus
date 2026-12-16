"""Git-like colored diffs for generated/updated files.

Shows what changed (old → new) after CLAUDE.md / system-prompt / global MCP
updates, and snapshots the previous version under <project>/.archeus/snapshots
(fallback ~/.claude/projects/<encoded>/.archeus/snapshots) so the last change
can be reviewed later from the workspace screen. All helpers are best-effort —
a diff/snapshot failure never blocks the operation that triggered it.
"""

import contextlib
import os
import json
import re
import time
import difflib

from . import config as _c
from . import jsonstore
from . import render
from . import store
from . import term

_SNAP_SUBDIR = os.path.join(store.WORKDIR, 'snapshots')
_INDEX = 'index.json'
#: how many versions of each key to keep on disk. The index already remembered
#: the last 20 CHANGES, but only one `<key>.prev` file ever existed — so the
#: history listed edits whose content had already been overwritten. Versions are
#: stored as `<key>.<ts>.prev` now, and `<key>.prev` is kept as the newest one
#: so every existing load_prev() caller keeps working untouched.
KEEP_VERSIONS = 12
TITLES = {'claude_md': 'CLAUDE.md', 'system_prompt': 'system prompt',
          'global_claude_md': 'global CLAUDE.md', 'memory_graph': 'memory graph'}


# ── pure diff helpers ────────────────────────────────────────

def unified(old, new, label='file'):
    label = render.clean(label)
    return list(difflib.unified_diff(
        (old or '').splitlines(), (new or '').splitlines(),
        fromfile=f'{label} (before)', tofile=f'{label} (after)', lineterm=''))


def _kinds(diff_lines):
    """(line, is_file_header). A '+++ ' or '--- ' line is a header only before the
    first hunk: inside one, a removed '--x' line is content."""
    in_hunk = False
    for ln in diff_lines:
        if ln.startswith('@@'):
            in_hunk = True
        elif ln.startswith('diff '):    # next file of a multi-file diff: its headers follow
            in_hunk = False
        yield ln, not in_hunk and ln[:4] in ('--- ', '+++ ')


def stat(old, new):
    added = removed = 0
    for ln, header in _kinds(unified(old, new)):
        if header:
            continue
        if ln.startswith('+'):
            added += 1
        elif ln.startswith('-'):
            removed += 1
    return added, removed


def colorize(diff_lines):
    out = []
    for ln, header in _kinds([ln.replace('\t', '    ') for ln in diff_lines]):
        if header:
            out.append(f"{_c.C_DIM}{ln}{_c.C_RESET}")
        elif ln.startswith('@@'):
            out.append(f"{_c.C_ACCENT}{ln}{_c.C_RESET}")
        elif ln.startswith('+'):
            out.append(f"{_c.C_OK}{ln}{_c.C_RESET}")
        elif ln.startswith('-'):
            out.append(f"{_c.C_ERR}{ln}{_c.C_RESET}")
        else:
            out.append(ln)
    return out


# ── display ──────────────────────────────────────────────────

def show(old, new, title):
    """Open a colored unified diff in the pager. ESC/ENTER dismiss."""
    from .ui import pager
    title = label = render.clean(title)
    if (old or '').splitlines() == (new or '').splitlines():
        pager(('ARCHEUS', title, 'DIFF'),
              [f"{_c.C_DIM}(no changes){_c.C_RESET}"], hint='ESC back')
        return
    added, removed = stat(old, new)
    header = [f"{_c.C_OK}+{added}{_c.C_RESET}  {_c.C_ERR}-{removed}{_c.C_RESET}"
              f"   {_c.C_DIM}{label}{_c.C_RESET}"]
    body = colorize(unified(render.clean_block(old), render.clean_block(new), label))
    pager(('ARCHEUS', title, 'DIFF'), body, header_lines=header, hint='ESC back')


def confirm(old, new, title):
    """Preview a proposed change BEFORE writing: shows the colored diff
    (old → new) so the user approves/rejects based on what changed. `f`
    toggles between the diff and the full proposed content. ENTER approve,
    ESC reject. Returns True (approve) / False (reject)."""
    from .ui import flush_input, wait_event
    title = render.clean(title)
    has_old = bool((old or '').strip()) and old != new
    added, removed = stat(old, new) if has_old else (0, 0)
    # the file text is drawn inert: a concealed or coloured run in it must not change
    # what the approver sees, and the counts above are still the raw change
    diff_body = colorize(unified(render.clean_block(old), render.clean_block(new), title)) if has_old else []
    full_body = render.clean_block(new).splitlines()
    mode_diff = has_old

    flush_input()
    top = 0
    while True:
        body = diff_body if mode_diff else full_body
        page = max(4, render.frame_height() - 7)
        top = max(0, min(top, max(0, len(body) - page)))
        at_end = top + page >= len(body)
        if has_old:
            hdr = (f"{_c.C_OK}+{added}{_c.C_RESET}  {_c.C_ERR}-{removed}{_c.C_RESET}   "
                   f"{_c.C_DIM}{title} — {'diff' if mode_diff else 'full proposed'}{_c.C_RESET}")
        else:
            hdr = f"{_c.C_DIM}{title} — new content (nothing to compare){_c.C_RESET}"
        frame = [render.header('ARCHEUS', title, 'REVIEW'), '', '  ' + hdr, render.hline()]
        for ln in body[top:top + page]:
            frame.append(render.fit('  ' + render.sgr_safe(ln), render.content_width()))
        frame.append('')
        keys = [('↑↓', 'scroll'), ('←→/SPACE', 'page')]
        if has_old:
            keys.append(('f', 'full' if mode_diff else 'diff'))
        keys += [('ENTER', 'approve & write'), ('ESC', 'reject')]
        frame.append(render.hint_keys(
            keys, prefix=f"{min(top + page, len(body))}/{len(body)}"
                         + ("  (end)" if at_end else "")))
        render.render_frame(frame)

        ev = wait_event()
        if ev[0] == 'up':
            top -= 1
        elif ev[0] == 'down':
            top += 1
        elif ev[0] == 'left':
            top -= page
        elif ev[0] == 'right' or (ev[0] == 'char' and ev[1] == ' '):
            top += page
        elif ev[0] == 'char' and ev[1] == 'f' and has_old:
            mode_diff = not mode_diff
            top = 0
        elif ev[0] == 'enter':
            return True
        elif ev[0] == 'esc':
            return False


# ── snapshot store ───────────────────────────────────────────

def _candidate_dirs(project_path, proj_folder):
    out = []
    if project_path:
        out.append(os.path.join(project_path, _SNAP_SUBDIR))
    if proj_folder:
        out.append(os.path.join(proj_folder, _SNAP_SUBDIR))
    return out


def _read_text(p):
    """Snapshot contents, or '' if unreadable. A stale or corrupt snapshot must
    never raise into the operation that triggered the diff."""
    try:
        with open(p, encoding='utf-8', errors='ignore') as f:
            return f.read()
    except Exception:
        return ''


def _read_exact(p):
    """The file's bytes as text, as written: newline='' keeps CR, CRLF and LF, and
    surrogateescape keeps undecodable bytes, so write_atomic writes back what was read.
    None if unreadable: restore must abort, not write '' over the live file.
    A display read may use _read_text."""
    try:
        with open(p, encoding='utf-8', errors='surrogateescape', newline='') as f:
            return f.read()
    except Exception:
        return None


_SURROGATE = re.compile('[\udc80-\udcff]')


def _write_exact(path, text):
    """write_atomic for text that may carry undecodable bytes from _read_exact as surrogates;
    other text keeps the plain call."""
    if _SURROGATE.search(text) is None:
        return _c.write_atomic(path, text)
    return _c.write_atomic(path, text, errors='surrogateescape')


def _read_index(d, quarantine=True):
    data = jsonstore.load(os.path.join(d, _INDEX), default=[], expect=list, quarantine=quarantine)
    return [e for e in data if isinstance(e, dict)]


def _read_index_strict(d):
    """(rows, ok) from `<d>/index.json`, read DIRECTLY instead of through
    jsonstore.load, because the caller is about to OVERWRITE this file.

    jsonstore.load's default `quarantine=True` moves a file it cannot parse aside as
    `index.json.corrupt-<ts>` and hands back the default, so a reader that then writes
    the default back deletes the history the file still holds. Here nothing is moved,
    deleted, truncated or "repaired": a parse, decode or shape failure is reported as
    ([], False) and the file is left for the operator to look at. An ABSENT index is a
    fresh history and not a fault, so FileNotFoundError is ([], True).
    """
    path = os.path.join(d, _INDEX)
    try:
        with open(path, 'r', encoding='utf-8-sig') as f:
            data = json.load(f)
    except FileNotFoundError:
        jsonstore.unreadable.discard(os.path.abspath(path))
        return [], True
    except Exception:
        return [], False
    if not isinstance(data, list):
        return [], False
    # this read worked, so a latch an earlier transient OSError set in jsonstore.load is stale
    jsonstore.unreadable.discard(os.path.abspath(path))
    return data, True


def record(project_path, proj_folder, key, old, new):
    """Persist the pre-update version + an index entry. Best-effort.

    Writes BOTH `<key>.<ts>.prev` (the browsable history) and `<key>.prev` (the
    newest, which every existing caller already reads). Older versions past
    KEEP_VERSIONS are removed here rather than by a separate sweep, because a
    cleanup nobody runs is a disk leak."""
    added, removed = stat(old, new)
    now = int(time.time())
    for d in _candidate_dirs(project_path, proj_folder):
        try:
            os.makedirs(d, exist_ok=True)
            with _index_lock(d):
                ts = now
                while os.path.exists(os.path.join(d, f'{key}.{ts}.prev')):
                    ts += 1
                try:
                    if not (_write_exact(os.path.join(d, f'{key}.{ts}.prev'), old or '')
                            and _write_exact(os.path.join(d, f'{key}.prev'), old or '')):
                        continue
                    idx, ok = _read_index_strict(d)
                    if not ok:
                        # the index is the operator's, and it is the ONLY copy of the list
                        # of .prev files: refuse the record rather than rebuild it from []
                        _note_index_unreadable(d)
                        return False
                    idx.append({'ts': ts, 'key': key, 'added': added, 'removed': removed})
                    # the 40-row cap counts dict rows only: a foreign non-dict row is never dropped
                    dicts = [e for e in idx if isinstance(e, dict)]
                    gone = {id(e) for e in dicts[:-40]}
                    idx = [e for e in idx if id(e) not in gone]
                    # jsonstore.save, not _c.write_json_atomic: it refuses a path this
                    # process could not read (jsonstore.unreadable), which is the fault a
                    # plain atomic overwrite walks straight through
                    if not jsonstore.save(os.path.join(d, _INDEX), idx):
                        _note_index_unreadable(d)
                        return False
                    return True
                finally:
                    # every path above may have written a version, refused ones included
                    _trim_versions(d, key)
        except _IndexBusy:
            # contention is not a missing directory: the second dir would split the history
            _note_busy()
            return False
        except Exception:
            continue
    return False


class _IndexBusy(OSError):
    pass


def _note_busy():
    try:
        from . import events
        events.record('diffview', 'snapshot index lock busy, this change was not kept in history',
                      level='warn')
    except Exception:
        pass


def _note_index_unreadable(d):
    """Report an index this record refused to touch. The `.prev` files already written
    are kept on purpose — that content is what a restore reads — and so is the index,
    unreadable as it is. Saying so must name both halves, or the operator reads
    'nothing happened' where 'nothing was destroyed' is the truth.
    """
    try:
        from . import events
        msg = 'snapshot index unreadable; the .prev files were kept and the index left alone'
        events.record('diffview', msg, level='warn', detail=os.path.join(d, _INDEX))
    except Exception:
        pass


@contextlib.contextmanager
def _index_lock(d):
    """Cross-process lock on index.json.lock in `d`, held while a snapshot picks
    its timestamp and rewrites the index: two writers in one second must not
    share a ts or drop each other's entry. Same scheme as events._exclusive."""
    with open(os.path.join(d, _INDEX + '.lock'), 'a+b') as f:
        if not term.lock_file(f):
            raise _IndexBusy('index.json.lock busy')
        yield


def _version_files(d, key):
    """[(ts, path)] newest first for one key in one snapshot dir."""
    out = []
    try:
        for nm in os.listdir(d):
            if nm.startswith(key + '.') and nm.endswith('.prev'):
                mid = nm[len(key) + 1:-len('.prev')]
                if mid.isdigit():
                    out.append((int(mid), os.path.join(d, nm)))
    except Exception:
        return []
    return sorted(out, reverse=True)


def _trim_versions(d, key):
    for _ts, p in _version_files(d, key)[KEEP_VERSIONS:]:
        try:
            os.remove(p)
        except OSError:
            pass


def versions(project_path, proj_folder, key):
    """[{'ts','added','removed'}] newest first — the versions whose CONTENT is
    still on disk, joined to their index stats. An entry with no file left is
    not offered, because offering a restore that cannot happen is worse than
    showing a shorter list."""
    for d in _candidate_dirs(project_path, proj_folder):
        files = _version_files(d, key)
        if not files:
            continue
        stats = {_as_ts(e.get('ts')): e for e in _read_index(d, quarantine=False) if e.get('key') == key}
        return [{'ts': ts, 'added': stats.get(ts, {}).get('added', 0),
                 'removed': stats.get(ts, {}).get('removed', 0)}
                for ts, _p in files]
    return []


def _as_ts(ts):
    try:
        return int(float(ts))
    except (TypeError, ValueError, OverflowError):
        return None


def _version_file(project_path, proj_folder, key, ts):
    """Path of the stored file for one version, or None if the timestamp is bad or the version is gone."""
    t = _as_ts(ts)
    if t is None:
        return None
    for d in _candidate_dirs(project_path, proj_folder):
        for vts, p in _version_files(d, key):
            if vts == t:
                return p
    return None


def version_exists(project_path, proj_folder, key, ts):
    """True if a stored file exists for this version, even when it cannot be read."""
    return _version_file(project_path, proj_folder, key, ts) is not None


def read_version(project_path, proj_folder, key, ts):
    """The stored text of one version; None if the timestamp is bad, the version is gone, or it is unreadable."""
    p = _version_file(project_path, proj_folder, key, ts)
    return None if p is None else _read_exact(p)


def target_path(project_path, proj_folder, key):
    """The live file a snapshot key restores into, or '' if it has none."""
    if key == 'claude_md':
        return os.path.join(project_path, 'CLAUDE.md') if project_path else ''
    if key == 'system_prompt':
        return os.path.join(proj_folder, 'system-prompt.txt') if proj_folder else ''
    if key == 'memory_graph':
        # the copy save_memory writes: the account copy for a tracked (shipped) graph (fyq1644)
        from .memory import _write_dirs, GRAPH_NAME
        dirs = _write_dirs(project_path, proj_folder)
        return os.path.join(dirs[0], GRAPH_NAME) if dirs else ''
    return ''


def restore(project_path, proj_folder, key, ts):
    """Put a stored version back. Returns (ok, message).

    Snapshots the CURRENT content first, so restoring is itself undoable — an
    undo you cannot undo is just a second way to lose the file."""
    p = target_path(project_path, proj_folder, key)
    if not p:
        return False, f'nothing to restore for {key}'
    text = read_version(project_path, proj_folder, key, ts)
    if text is None or _as_ts(ts) is None:
        return False, 'that version is no longer on disk'
    cur = _read_exact(p) if os.path.isfile(p) else ''
    if cur is None:
        return False, 'could not read the live file'
    if cur == text:
        return True, 'already at that version'
    if not record(project_path, proj_folder, key, cur, text):
        return False, 'could not record an undo snapshot of the current file, so nothing was restored'
    # ponytail: no lock on the live file (a session writes it directly), so a write
    # between this read and the replace still wins; add a shared lock if that matters
    if (_read_exact(p) if os.path.isfile(p) else '') != cur:
        return False, 'changed since you opened it'
    if key == 'memory_graph':
        # the graph lives in TWO mirrored locations and load_memory takes
        # whichever it finds first — restoring one of them would leave the
        # other to win the next read
        from .memory import save_memory
        try:
            # the snapshot is _read_exact text, BOM kept: decode it as the record path does
            data = jsonstore.parse(text.encode('utf-8', 'surrogateescape'))
        except ValueError:
            return False, 'that snapshot is not valid JSON'
        return (True, 'restored memory graph') if save_memory(
            project_path, proj_folder, data) else (False, 'write failed')
    os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
    if not _write_exact(p, text):
        return False, 'write failed'
    return True, f'restored {TITLES.get(key, key)}'


def load_prev(project_path, proj_folder, key):
    for d in _candidate_dirs(project_path, proj_folder):
        p = os.path.join(d, f'{key}.prev')
        if os.path.isfile(p):
            return _read_text(p)
    return ''


def last_change(project_path, proj_folder, key):
    """Latest index entry for `key`, or None."""
    for d in _candidate_dirs(project_path, proj_folder):
        for e in reversed(_read_index(d, quarantine=False)):
            if e.get('key') == key:
                return e
    return None


