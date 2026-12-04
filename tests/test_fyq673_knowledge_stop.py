"""fyq673: a stop that closes the writer is not the knowledge event's failure.

The automation worker re-raises WriterClosed (Core is stopping), and WorkerLoop
turns that escape into a clean stop. The knowledge worker recorded it as the
event's effect instead, so the cursor moved past a pass that never ran, and
the gated rerun went on calling sources against a closing Core.
"""

from types import SimpleNamespace

import pytest

from archeus.core.knowledge import worker as KW
from archeus.infra.db.writer import WriterClosed


def _worker(passes=None):
    return KW.Knowledge(db=None, actor=None, passes=passes)


def test_a_writer_closed_pass_is_raised_not_recorded_as_the_effect():
    k = _worker()

    def dispatch(e):
        raise WriterClosed('the writer is closed')

    k._dispatch = dispatch
    with pytest.raises(WriterClosed):
        k._handle(SimpleNamespace(seq=7))


def test_a_writer_closed_mid_rerun_stops_the_rerun():
    calls = []

    def knowledge(sid):
        calls.append(sid)
        raise WriterClosed('the writer is closed')

    passes = SimpleNamespace(knowledge=knowledge, decisions=lambda sid: '', lessons=lambda sid: '')
    k = _worker(passes)
    row = SimpleNamespace(source=SimpleNamespace(kind='repository_inspection', id='r1'),
                          outcome={'state': 'gated'})
    k._decisions = lambda purpose: [row] if purpose == 'knowledge_extraction' else []
    with pytest.raises(WriterClosed):
        k._rerun_gated()
    assert calls == ['r1']
