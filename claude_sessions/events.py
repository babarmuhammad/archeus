"""archeus's own event log — what it did, and what failed.

Until this existed, a failure inside archeus was structurally invisible: the
`archeus` logger carried a NullHandler unless `ARCHEUS_DEBUG` was set, so
every background job crash, every faulted API handler, the bg-scan worker and
the failover proxy all wrote to nothing. The motivating case is the one the
comment in `gui_api._run_cancellable` already describes — a rate-limited
account producing six silent failures an hour, reported as "queued".

One append-only JSONL under `~/.claude/` (account-independent, like
`archeus.json` itself and like `failover.log`), because the interesting
failures are cross-process and usually belong to no project at all: the
scheduler, the proxy, the detached scan worker.

Two rules keep it cheap enough to leave on:

* **Nothing on a per-turn path writes here.** Every writer is an archeus-owned
  process (TUI, GUI server, scheduler, bg-scan, proxy). No hook records an
  event — the recall hook already taught this project what a per-prompt write
  costs.
* **`record()` never raises and never logs.** It sits on the error path; a
  writer that can fail is a second bug on top of the one being reported, and a
  writer that logs would recurse through the handler that called it. The one
  stderr line is a busy-lock drop, at most once a minute (`_busy_warned_at`).

Reading is `transcripts.iter_json` — the one streaming reader for this format,
exactly as `automode.denials` already does for `denied.jsonl`.
"""

import contextlib
import json
import os
import re
import sys
import time

from archeus.core.redact import redact

from . import config as _c
from . import term

__all__ = ['path', 'record', 'read', 'MAX_BYTES']

#: bounded in BYTES for the same reason automode's denial log is: an event has
#: no characteristic length, and a stack trace is not the same size as "claude
#: exited 1". 256 KB rather than that log's 64 KB because this one is the whole
#: application rather than one project's denials.
MAX_BYTES = 256 * 1024
_KEEP_BYTES = MAX_BYTES // 2

LEVELS = ('error', 'warn', 'info')

#: identical (src, msg) inside this window is dropped. failover warns once per
#: failed upstream request, so a 429 outage would otherwise churn the entire cap
#: in minutes and push every other event out of the file.
# ponytail: in-process dedupe loses the repeat count; carry an `n` if it matters
_DEDUPE_SEC = 60
_recent = {}
_busy_warned_at = float('-inf')

#: DECIMALS only. Collapsing integers too was over-broad: `failover` logs
#: 'HTTP %s' so a 429 and a 500 became one event, `gui_api` logs '... failed
#: for %s' so two project paths differing by a digit collapsed and the
#: second project's failure was silently dropped, and `diskgc` logs the
#: rejected path. The measured defect was 'slow: %.2fs' — a decimal.
_NUMS = re.compile(r'(?<![0-9.])[0-9]+\.[0-9]+(?![0-9]|\.[0-9])')


def _dedupe_shape(msg):
    """The message with every number collapsed, for the dedupe key only.

    A key that contains a measurement is not a key. `gui.py` formats the elapsed
    time into its slow-handler warning, so `slow: 1.55s` and `slow: 1.56s` were
    different messages and the window above never once fired: 609 of the 674
    events in this machine's log were slow-warnings differing only in the
    decimal, and they had pushed every real failure past MAX_BYTES. Collapsing
    digits fixes that for every numeric-varying message, not just this one —
    elapsed times, byte counts, PIDs, session ids.

    Only DECIMALS collapse. An integer usually IS the identity of the event —
    an HTTP status, a PID, a port, a digit inside a path — and folding those
    turned two different failures into one dropped one of them.

    The WRITTEN msg keeps its numbers; only the memo key is shaped.
    """
    return _NUMS.sub('#', msg)


def path():
    """`~/.claude/archeus-events.jsonl` — beside archeus.json, and
    account-independent for the same reason it is: an event from the scheduler
    or the proxy belongs to the machine, not to whichever account happened to
    be active."""
    return os.path.join(os.path.dirname(_c.settings_file),
                        'archeus-events.jsonl')


def record(src, msg, *, level='error', detail='', proj=''):
    """Append one event. Returns True when it was written.

    Truncation happens HERE rather than at the call sites: a caller reporting a
    failure should not also have to remember the budget.
    """
    global _busy_warned_at
    try:
        msg = redact(str(msg or '')).strip()
        if not msg:
            return False
        src = redact(str(src or ''))
        level = level if level in LEVELS else 'error'
        key = (src, _dedupe_shape(msg))
        now = time.time()
        last = _recent.get(key)
        if last is not None and 0 <= now - last < _DEDUPE_SEC:
            return False
        line = json.dumps({'ts': round(now), 'lvl': level,
                           'src': src[:40],
                           'msg': msg[:200],
                           'detail': redact(str(detail or ''))[:1000],
                           'proj': redact(str(proj or ''))[:80]}, ensure_ascii=False)
        p = path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with _exclusive(p) as locked:
            if not locked:              # never append unlocked: a rotation may be running
                # record() returns False for dedupe too, so a lost event is named on
                # stderr, but at most once a minute: a busy lock under load must not flood it
                mono = time.monotonic()
                if mono - _busy_warned_at >= 60:
                    _busy_warned_at = mono
                    sys.stderr.write('archeus events: lock busy, dropped one event from %s\n' % src[:40])
                return False
            torn = False
            if os.path.isfile(p) and os.path.getsize(p):
                with open(p, 'rb') as f:
                    f.seek(-1, os.SEEK_END)
                    torn = f.read(1) != b'\n'
            with open(p, 'a', encoding='utf-8') as f:
                f.write(('\n' if torn else '') + line + '\n')
            _recent[key] = now
            if len(_recent) > 500:                 # bounded memo, oldest out
                for k, _ in sorted(_recent.items(), key=lambda kv: kv[1])[:250]:
                    _recent.pop(k, None)
            _rotate(p)
        return True
    except Exception:
        return False


def read(limit=200):
    """Most recent first. Each: {ts, lvl, src, msg, detail, proj}."""
    p = path()
    if not os.path.isfile(p):
        return []
    out = []
    try:
        from . import transcripts
        for obj in transcripts.iter_json(p):
            out.append(obj)
    except Exception:
        return []
    return list(reversed(out))[:limit]


#: how many lines of ONE (src, shape) survive a rotation.
#:
#: Dropping the oldest half is fair by age and useless by content: measured on
#: this machine the log held 1,589 events of which 1,270 were a single
#: slow-endpoint warning, so the kept half was also four-fifths that warning and
#: the 79 real subprocess errors it had already evicted did not come back. The
#: dedupe window stops a burst; nothing stopped a steady drip over two weeks.
#:
#: Applied only at rotation, which is rare, so the common append still costs one
#: getsize and no rewrite.
_SHAPE_KEEP = 40


def _thin(lines):
    """Keep at most _SHAPE_KEEP of each (src, shape), newest first.

    Order is preserved for what survives — this reduces a log, it does not
    reorder one.
    """
    seen = {}
    keep = []
    for raw in reversed(lines):
        try:
            o = json.loads(raw)
            k = (str(o.get('src', '')), _dedupe_shape(str(o.get('msg', ''))))
        except Exception:
            k = ('?', raw[:40])
        n = seen.get(k, 0)
        if n >= _SHAPE_KEEP:
            continue
        seen[k] = n + 1
        keep.append(raw)
    keep.reverse()
    return keep


def _rotate(p):
    """Drop the oldest half once the log passes MAX_BYTES, then thin what is
    left so no single repeated message owns the window."""
    try:
        if os.path.getsize(p) <= MAX_BYTES:
            return
        with open(p, 'rb') as f:
            f.seek(-_KEEP_BYTES, os.SEEK_END)
            tail = f.read()
            f.seek(-_KEEP_BYTES - 1, os.SEEK_END)
            before_cut = f.read(1)
        # a newline before the cut means the cut is on a line start, so the first
        # segment is a whole record; otherwise it is the end of one and is dropped
        if before_cut != b'\n':
            tail = tail.split(b'\n', 1)[1] if b'\n' in tail else b''
        lines = [ln.rstrip('\r') for ln in tail.decode('utf-8', 'ignore').split('\n')
                 if ln.strip()]
        # write_atomic: a temp name unique per call (two rotations never share
        # one) and a swap that an interrupted write cannot leave half-done
        _c.write_atomic(p, ''.join(ln + '\n' for ln in _thin(lines)))
    except Exception:
        pass


@contextlib.contextmanager
def _exclusive(p):
    """Cross-process lock for an append or a rotation of `p`. The TUI, GUI
    server, scheduler and proxy all write this file, and a rotation that reads
    the tail and then replaces the file drops any append made in between."""
    with open(p + '.lock', 'a+b') as f:
        yield term.lock_file(f)


# ── TUI screen ───────────────────────────────────────────────

def _fmt_time(ts):
    try:
        return time.strftime('%d %b %H:%M', time.localtime(float(ts)))
    except (TypeError, ValueError, OverflowError, OSError):
        return '?'


def _lines(evs, width):
    """Render events as pager lines. Colours are read off the config module at
    call time, never bound at import — apply_theme rebinds them."""
    from . import render
    lv_col = {'error': _c.C_ERR, 'warn': _c.C_WARN, 'info': _c.C_OK}
    out = []
    for e in evs:
        lvl = str(e.get('lvl') or 'error')
        col = lv_col.get(lvl, _c.C_ERR)
        head = (f"  {_c.C_DIM}{_fmt_time(e.get('ts'))}{_c.C_RESET}  "
                f"{col}{lvl.upper():<5}{_c.C_RESET} "
                f"{_c.C_TITLE}{render.clean(str(e.get('src') or '?'))[:18]:<18}{_c.C_RESET} ")
        out.append(head + render.trunc(render.clean(str(e.get('msg') or '')), max(20, width - 42)))
        if e.get('proj'):
            out.append(f"      {_c.C_DIM}{render.trunc(render.clean(str(e['proj'])), width - 10)}{_c.C_RESET}")
        for d in str(e.get('detail') or '').splitlines():
            d = render.clean(d).strip()
            if d:
                out.append(f"      {_c.C_DIM}{render.trunc(d, width - 10)}{_c.C_RESET}")
        out.append('')
    return out


def logs_screen():
    """What archeus did and what failed, newest first.

    A pager rather than a hand-drawn list: the stream is flat and nothing in it
    is actionable, and the pager's in-content search already IS the filter.
    """
    from .ui import pager, flash
    from . import render
    while True:
        evs = read()
        width = render.content_width()
        if evs:
            lines = _lines(evs, width)
            counts = {}
            for e in evs:
                counts[e.get('lvl')] = counts.get(e.get('lvl'), 0) + 1
            summary = '  '.join(f"{k}: {v}" for k, v in counts.items() if k)
            header = [f"  {_c.C_DIM}{len(evs)} events   {summary}{_c.C_RESET}",
                      f"  {_c.C_DIM}{render.trunc(path(), width - 4)}{_c.C_RESET}", '']
        else:
            lines = ['', '  Nothing recorded yet.', '',
                     f"  {_c.C_DIM}archeus writes here when one of its own Claude calls,",
                     f"  background jobs or scheduled passes fails.{_c.C_RESET}", '']
            header = []
        key = pager(('ARCHEUS', 'LOGS'), lines,
                    hint='e  open the raw file   /  search',
                    header_lines=header, extra_keys=('e',))
        if key != 'e':
            return
        if os.path.isfile(path()):
            _c.open_in_editor(path())
        else:
            flash('Nothing recorded yet', ok=False, secs=1.2)
