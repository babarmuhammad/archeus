"""Round-23 gaps: mxc_native.Process._use refuses a closed handle before the OS call and
holds the lock around it, _buffer routes only the two stream names, and attach is
refused after close without losing the sink. The api is a recording stub; no handle
or process is ever touched."""

from types import SimpleNamespace

import pytest

from archeus.node import mxc, mxc_native as native


class Api:
    def __init__(self):
        self.closed, self.removed = [], []

    def close_handle(self, handle):
        self.closed.append(handle)

    def remove_policy(self, *args):
        self.removed.append(args)


def process(api):
    transport = SimpleNamespace(api=api)
    return native.Process(transport, 'P', 'T', 1, 0, ('O', 'E'), ('path', 'lease'), 1.0)


def test_use_refuses_a_closed_handle_without_calling_the_os():
    api = Api()
    child = process(api)
    child._close('T')
    calls = []
    with pytest.raises(mxc.MxcUnavailable, match='launcher closed during drain'):
        child._use(lambda handle, *args: calls.append((handle, args)), 'T', 1)
    assert calls == []
    assert api.closed == ['T']


def test_use_returns_the_call_result_while_holding_the_lock():
    child = process(Api())
    seen = {}

    def call(handle, *args):
        seen.update(locked=child._lock.locked(), handle=handle, args=args)
        return 'result'

    assert child._use(call, 'O', 3, 'x') == 'result'
    assert seen == {'locked': True, 'handle': 'O', 'args': (3, 'x')}


def test_buffer_routes_stdout_and_stderr():
    child = process(Api())
    child._buffer('stdout', b'a')
    child._buffer('stderr', b'b')
    child._buffer('stdout', b'c')
    assert child.stdout.getvalue() == b'ac'
    assert child.stderr.getvalue() == b'b'


@pytest.mark.parametrize('name', ['nope', 'api'])
def test_buffer_refuses_any_other_name(name):
    child = process(Api())
    with pytest.raises(AttributeError):
        child._buffer(name, b'x')
    assert child.stdout.getvalue() == b'' and child.stderr.getvalue() == b''


def test_attach_is_refused_after_close_and_an_unset_sink_keeps_the_old_one():
    child = process(Api())

    def first(name, data):
        return None

    child.attach(sink=first)
    child.attach(sink=None)
    assert child._sink is first
    child.close()
    with pytest.raises(mxc.MxcUnavailable, match='launcher is not attachable'):
        child.attach(sink=lambda name, data: None)
    assert child._sink is first
