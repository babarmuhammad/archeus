"""An execution's output, read for a client (p16-design-gate D4; frozen to P16
by P3.5b D8 and P11 §14): the normalised events the harness adapter reads from
the process's stream file, from a byte offset, every string passed through the
one redactor. A read of the stream file, never a write; nothing here moves the
execution or trusts what the output says."""

import collections
import json
import os

from ...harnesses import base
from ...infra.paths import ExecPaths
from ..homes import scrub_shape
from ..redact import redact_json

#: The most events one answer carries: a client tails, it does not archive.
MAX_EVENTS = 1000
#: The most stream bytes one answer reads: the newest whole lines, so a long
#: stream costs a tail's memory, not its own (a read from 0 skips the older part).
MAX_BYTES = 4 << 20


def _shape(obj):
    r"""Every string leaf of *obj* through `homes.scrub_shape` (`/home/<user>`, `C:\Users\<name>`)."""
    if isinstance(obj, str):
        return scrub_shape(obj)
    if isinstance(obj, dict):
        return {k: _shape(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_shape(v) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_shape(v) for v in obj)
    return obj


def _size(path):
    try:
        with open(path, 'rb') as f:
            return os.fstat(f.fileno()).st_size
    except OSError:
        return 0


def _window(path, offset):
    """(start, cut): from *offset*, at most the last MAX_BYTES (a read starting inside
    a line skips to the next one) and the newest MAX_EVENTS + 1 lines: a window of
    tiny lines costs a tail too."""
    try:
        f = open(path, 'rb')
    except OSError:
        return offset, False
    with f:
        size = os.fstat(f.fileno()).st_size
        start = max(offset, size - MAX_BYTES)
        f.seek(min(start, size))    # POSIX refuses a huge offset with EINVAL
        tail = f.read(max(0, size - start))
    end = len(tail)
    for _ in range(MAX_EVENTS + 2):
        end = tail.rfind(b'\n', 0, end)
        if end < 0:
            return start, start > offset
    return start + end + 1, True


def read(execution, adapter, offset=0):
    """`{events, offset, next_offset, truncated, available}` for *execution*
    (an Execution entity) from byte *offset*; no process yet, or no adapter
    for its harness, is an empty, `available: false` answer."""
    out = {'execution_id': execution.id, 'offset': offset, 'next_offset': offset,
           'events': [], 'truncated': False, 'available': False}
    if execution.pid is None or adapter is None:
        return out
    handle = base.ProcessHandle(execution.id, execution.pid, execution.create_time,
                                ExecPaths(execution.id).dir)
    path = ExecPaths(execution.id).stream
    # taken once, before the reads: a writer that appends during them does not extend this call
    end = _size(path)
    start, cut = _window(path, offset)
    # one inspect reads one budget (fyq1332): read the window on, while full batches come back
    cur, kept, total = start, collections.deque(maxlen=MAX_EVENTS), 0
    while True:
        snap = adapter.inspect(handle, cur)
        kept.extend(snap.events)
        total += len(snap.events)
        if snap.offset >= end or snap.offset - cur < base.READ_BUDGET:
            break
        cur = snap.offset
    events = [_shape(redact_json(e)) for e in kept]
    return dict(out, events=events,
                truncated=cut or snap.offset < end or total > MAX_EVENTS,
                next_offset=snap.offset, available=True)
