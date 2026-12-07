"""Triage fyq1026 (Qwen T-2558 F6): a pipe created after cancel() is closed, not kept open."""
import types

import pytest

from archeus.node import broker as B
from archeus.node import pipe_transport as P


def binding():
    return types.SimpleNamespace(core_instance='core1', execution_id='exec1', process_seq=3)


def test_create_after_cancel_closes_the_new_pipe_and_refuses():
    closed = []
    t = P.PipeTransport(create_pipe=lambda name: 'h-' + name, close_pipe=closed.append,
                        launch=lambda *a: None, accept=lambda h: None, client_pid=lambda c: 1)
    t.cancel()
    with pytest.raises(B.BrokerClosed):
        t.create('archeus.late', 'archeus.x')
    assert closed == ['h-archeus.late']
