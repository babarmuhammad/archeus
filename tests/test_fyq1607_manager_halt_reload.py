"""fyq1607: _watch reloads the execution after a halt sent by the hooks stage (Codex delta55 #3).

An unreadable stream with a due request past UNREADABLE_GRACE_S: _hooks refuses the request and
_halt latches the stop. _watch's own _halt then returns False, so the row was not reloaded before
_control, and an armed emergency stop called X.stop on a STOPPING row (IllegalTrigger).

Fakes from test_fyq1596_manager (the stop write that refuses a STOPPING row, the reload stub)."""

import os

from archeus.core.execution import manager as M
from test_fyq1596_manager import _ready, _tool, _watch_rig  # noqa: F401  (fixtures come with the import)
from test_fyq1483_request_hold import clock  # noqa: F401


def _unreadable(_handle, _offset):
    raise OSError(5, 'the stream is locked')


def test_an_emergency_stop_after_a_hook_halt_reloads_before_control(tmp_path, clock):
    m, e, row, kills = _watch_rig(tmp_path, clock)
    p = m._procs[e.id]
    p.pop('halt_why')                                    # the halt comes from the hooks stage
    p['adapter'].inspect = _unreadable
    m.node.pending = [(1, _tool('toolu_1'))]
    now = clock[0]
    p['held'] = {1: now - M.TOOL_HOLD_S - 1}             # due now
    p['unreadable_since'] = now - M.UNREADABLE_GRACE_S - 1   # past the grace
    m._watch(e, None, True)                              # emergency stop armed
    assert row['stops'] == ['stream_unreadable'], 'the hooks halt is the one stop sent'
    assert kills == ['disarmed'], 'the emergency stop kills the process after the halt'
    assert m.node.responses == [(1, 'deny')]
    assert p['halted'] is True
