"""fyq1592 (Q246, NQ-4): text the owner sends to a running execution is held until its next tool
boundary. `serve_hook` takes it there and answers that request with a deny, so the call is not run
and the worker is told to retry it. A held text is delivered once; it expires after EXPIRY_S; at
most HOLD_MAX are held per execution, the oldest going first. Text over the Core text cap is refused.

ponytail: held in this Core process's memory. A Core restart drops held text; a stored row (a
migration) is the upgrade when that has to survive. `executions.hold_text` is the one caller.
"""

import threading
import time

from ..domain import entities

CAP = entities.Message._MAX_LEN['text']
EXPIRY_S = 300
HOLD_MAX = 100

_lock = threading.Lock()
_held = {}                     # execution_id -> [(until, text), ...]


def reset():
    with _lock:
        _held.clear()


def hold(execution_id, text, now=None):
    """Hold *text* for the execution. None when refused (not text, or over the cap); else the
    number of older held texts dropped to make room (0 unless the hold was full, NQ-4)."""
    if not isinstance(text, str) or len(text) > CAP:
        return None
    now = time.monotonic() if now is None else now
    with _lock:
        live = [h for h in _held.get(execution_id, []) if h[0] > now]
        kept = (live + [(now + EXPIRY_S, text)])[-HOLD_MAX:]
        _held[execution_id] = kept
    return len(live) + 1 - len(kept)


def take(execution_id, now=None):
    """The live held texts of the execution, joined, or None. They are gone after this call."""
    now = time.monotonic() if now is None else now
    with _lock:
        rows = _held.pop(execution_id, [])
    live = [text for until, text in rows if until > now]
    return '\n\n'.join(live) if live else None
