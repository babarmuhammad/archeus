"""fyq1617 (Qwen T-2779 F3): an idle check that finds the execution already moved on (a halt or a
wait sent this pass) stops nothing and reports no work done. `did` is set only by the branch that
acts, so `_watch` returns False there and the tick does not count a stop that did not happen."""

from test_fyq1493_open_call_bounds import IDLE, _rig, clock  # noqa: F401 (clock fixture)


def test_an_idle_pass_that_finds_the_execution_moved_reports_no_work(clock):
    m, e, p = _rig(clock)
    m._watch(e, None, False)                       # baseline: the last real output is here
    clock.t += IDLE + 1
    m.state_now = 'PAUSED'
    assert m._watch(e, None, False) is False
    assert not [kw for command, kw in m.calls if kw.get('stop_reason') == 'output_idle']
