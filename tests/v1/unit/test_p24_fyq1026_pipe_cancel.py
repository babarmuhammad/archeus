"""Triage fyq1026 (Qwen T-2558 F6): a pipe created after cancel() is closed, not kept open."""
import types

import pytest

from archeus.node import broker as B
from archeus.node import pipe_transport as P


def test_create_after_cancel_closes_the_new_pipe_and_refuses():
    closed = []
    t = P.PipeTransport(open_pair=lambda name: types.SimpleNamespace(
        close=lambda: closed.append(name)))
    t.cancel()
    with pytest.raises(B.BrokerClosed):
        t.create('archeus.late', 'archeus.x')
    assert closed == ['archeus.late']
