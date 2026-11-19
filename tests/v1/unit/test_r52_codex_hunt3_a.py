"""Strict probes for the codex hunt 3 findings on the harness and execution code.

Each probe is a strict xfail: it fails today for the reason in its name and flips
to a plain pass when the one-guard fix lands in its own commit.
"""

import pytest

from archeus.harnesses.calls import is_cost
from archeus.harnesses.claude_code.adapter import normalise


@pytest.mark.xfail(strict=True, reason='calls.py:41 is_cost calls math.isfinite on an int past float '
                   'range, OverflowError escapes normalise and aborts the result processing')
def test_a_child_cost_too_large_for_a_float_is_dropped_not_raised():
    out = normalise({'type': 'result', 'result': 'done', 'is_error': False,
                     'total_cost_usd': 10 ** 400, 'usage': {'input_tokens': 3}})
    result = [e for e in out if e['type'] == 'result'][0]
    assert 'total_cost_usd' not in result['usage']
    assert result['usage'].get('input_tokens') == 3


@pytest.mark.xfail(strict=True, reason='calls.py:41 is_cost raises OverflowError on an int past '
                   'float range instead of answering no')
def test_is_cost_refuses_an_int_past_float_range():
    assert is_cost(10 ** 400) is False


@pytest.mark.xfail(strict=True, reason='manager.py:609 _tail moves p offset to the whole batch end before '
                   'the batch is read; a pressure hand-off persists that offset while the later model '
                   'event is still unprocessed, so a crash there skips it on adoption')
def test_a_progress_write_mid_batch_does_not_persist_the_batch_end_offset():
    from types import SimpleNamespace
    from archeus.core.execution import manager as M

    e = SimpleNamespace(id='ex_1', state='RUNNING', stream_offset=0, context=None, pressure=None,
                        served_level=None, served_model=None, process_seq=1, account_id=None)

    class Adapter:
        def inspect(self, handle, off):
            return SimpleNamespace(offset=40, events=[
                {'type': 'usage', 'usage': {'input_tokens': 99}},
                {'type': 'model', 'model': 'm2'}])

    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.calls = []
    m._do = lambda command, **kw: (m.calls.append((command.__name__, kw)), None)[1]
    m._reload = lambda e: e
    m._pressure = lambda e, p, usage: (p.update(pressure=0.99), m._maybe_handoff(e, p))
    p = M.ExecutionManager._fresh(Adapter(), object(), 1, 0, None)
    p['adapter'], p['handle'] = Adapter(), object()
    m._procs = {e.id: p}
    m._tail(e, p)
    progress = [kw for name, kw in m.calls if name == 'record_progress']
    assert progress, 'the pressure hand-off writes progress'
    assert not (progress[0]['offset'] == 40 and progress[0]['served'] is None)
