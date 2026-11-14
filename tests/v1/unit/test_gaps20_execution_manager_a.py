"""T-1650: gap probes for archeus/core/execution/manager.py's output tail, pressure and
progress record (580-641).

Probes already pinned by name in test_pins_core_execution_manager.py (the model event,
the limit event once, the quiet read, the handoff latch, the progress early return) are
not repeated. Here: a billed event merging into the served model, the pressure maximum
and an unmeasured figure, and the counter reset after a progress record. The adapter is
a fake with inspect(); the writer, the clock and the pressure figure are faked, so no
process, harness or OS call runs.
"""

from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.core.execution import manager as M
from archeus.core.execution import pressure as P


class _Snap:
    def __init__(self, events, offset):
        self.events, self.offset = tuple(events), offset


def _mgr():
    m = M.ExecutionManager.__new__(M.ExecutionManager)
    m.node = None
    m._procs = {}
    m.calls = []
    m._reload = lambda e: e

    def _do(command, **kw):
        m.calls.append((command.__name__, kw))
        return {'refused': False, 'moved': 0}
    m._do = _do
    return m


def _e(**over):
    e = {'id': ids.new_id('execution'), 'state': 'RUNNING', 'mission_id': 'mission-1',
         'harness_id': 'fake', 'task_id': 't1', 'account_id': None, 'stream_offset': 0,
         'context': None, 'pressure': None, 'served_level': None, 'served_model': None}
    e.update(over)
    return SimpleNamespace(**e)


def _proc(m, e, **over):
    p = M.ExecutionManager._fresh(SimpleNamespace(), SimpleNamespace(), 1, 0, None)
    p.update(over)
    m._procs[e.id] = p
    return p


def _names(m):
    return [n for n, _ in m.calls]


def _kw(m, name):
    return [kw for n, kw in m.calls if n == name]


def _tail_rig(events, offset=40):
    m, e = _mgr(), _e()

    class Adapter:
        def inspect(self, handle, off):
            return _Snap(events, offset)

    p = _proc(m, e, adapter=Adapter(), handle=None, offset=0)
    m._progress = lambda e, p: m.calls.append(('progress', {}))
    m._stop_account = lambda aid, reason, why: m.calls.append(('stop_account', {}))
    m._window = lambda e, adapter: (None, 'none')
    return m, e, p


@pytest.mark.parametrize('served_model,billed,want', [
    ('m1', ['m1', 'm2'], {'level': 'BILLED', 'model': 'm1'}),
    ('m9', ['m2'], {'level': 'BILLED', 'model': 'm2'}),
    ('m9', ['m1', 'm2'], {'level': 'SERVED', 'model': 'm9'}),
], ids=['served-is-billed', 'only-one-billed', 'ambiguous-keeps-served'])
def test_a_billed_event_merges_into_the_served_model_or_keeps_it(served_model, billed, want):
    m, e, p = _tail_rig([{'type': 'assistant', 'text': 'x', 'billed': billed}])
    p['served'] = {'level': 'SERVED', 'model': served_model}
    assert m._tail(e, p) is True
    assert p['served'] == want


def test_pressure_keeps_the_maximum_and_an_unmeasured_figure_hands_nothing_off(monkeypatch):
    m, e = _mgr(), _e()
    p = _proc(m, e, window=1000, window_source='offer')
    reads = iter([('basis-1', 0.6), ('basis-2', 0.4), ('basis-3', None)])
    seen = []

    def reported(usage, window, source, at_seq, prev=None):
        seen.append((window, source))
        return next(reads)
    monkeypatch.setattr(P, 'reported', reported)
    handed = []
    m._maybe_handoff = lambda e, p: handed.append(p['pressure'])

    m._pressure(e, p, {'input_tokens': 5})
    assert (p['pressure'], p['context']) == (0.6, 'basis-1') and handed == [0.6]
    m._pressure(e, p, {'input_tokens': 4})
    assert p['pressure'] == 0.6 and handed == [0.6, 0.6]
    m._pressure(e, p, {'input_tokens': 3})
    assert p['pressure'] == 0.6 and handed == [0.6, 0.6]
    assert seen == [(1000, 'offer')] * 3


def test_pressure_resolves_an_unknown_window_once_and_keeps_its_source(monkeypatch):
    m, e = _mgr(), _e()
    p = _proc(m, e)
    m._window = lambda e, adapter: (500, 'offer')
    seen = []
    monkeypatch.setattr(P, 'reported', lambda usage, window, source, at_seq, prev=None:
                        seen.append((window, source)) or (prev, None))
    m._maybe_handoff = lambda e, p: None
    m._pressure(e, p, {'input_tokens': 1})
    m._pressure(e, p, {'input_tokens': 1})
    assert (p['window'], p['window_source']) == (500, 'offer')
    assert seen == [(500, 'offer'), (500, 'offer')]


def test_progress_reports_the_counters_then_resets_them(monkeypatch):
    monkeypatch.setattr(M, 'time', SimpleNamespace(monotonic=lambda: 123.0))
    m, e = _mgr(), _e()
    p = _proc(m, e, offset=7, events=3, lines=['assistant: x'],
              usage={'input_tokens': 1}, pressure=0.2)
    m._progress(e, p)
    assert _names(m) == ['record_progress']
    kw = _kw(m, 'record_progress')[0]
    assert (kw['execution_id'], kw['offset'], kw['events'], kw['lines'], kw['usage'],
            kw['pressure']) == (e.id, 7, 3, ['assistant: x'], {'input_tokens': 1}, 0.2)
    assert (p['reported'], p['events'], p['lines']) == (123.0, 0, [])
