"""R52 probe of the TUI stream's SSE id parse (archeus/cli/tui/client.py Core.events
and Stream.run). A frame whose `id:` is 5000 digits is a poisoned frame: with
CPython's 4300-digit limit, int() raises ValueError inside events(), run() catches
it and reconnects, and the same bytes come back. The probe feeds canned SSE bytes
through the real events() parser and asserts that the good frame behind the
poisoned one is delivered.

The limit is applied as a shim in the client module (the local interpreter has no
limit), so the probe fails the same way on every Python.
"""

import builtins
import io
import queue
import time

import pytest

from archeus.cli.tui import client as C

_LIMIT = 4300


def _limited_int(x, *args):
    if isinstance(x, str) and len(x) > _LIMIT:
        raise ValueError('Exceeds the limit (%d digits) for integer string conversion' % _LIMIT)
    return builtins.int(x, *args)


def _sse():
    return (b'id: ' + b'9' * 5000 + b'\nevent: message\ndata: poison\n\n'
            b'id: 2\nevent: message\ndata: good\n\n')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='archeus/cli/tui/client.py:263 int(v) on an unbounded SSE id: the poisoned frame '
                          'raises ValueError inside events(), run() (:329) reconnects and replays it, '
                          'so the good frame behind it is never delivered')
def test_a_five_thousand_digit_sse_id_does_not_stop_the_good_frame_behind_it(monkeypatch):
    monkeypatch.setattr(C, 'int', _limited_int, raising=False)

    class Response(io.BytesIO):
        status = 200

        def getheader(self, *_a):
            return None

    monkeypatch.setattr(C.Core, '_open', lambda *a, **k: Response(_sse()))
    q = queue.Queue()
    s = C.Stream(C.Core(9001, 'tok'), q)
    s.start()
    try:
        deadline = time.monotonic() + 3
        seen = []
        while time.monotonic() < deadline:
            try:
                kind, item = q.get(timeout=0.2)
            except queue.Empty:
                continue
            seen.append((kind, item))
            if kind == 'frame' and item.get('data') == 'good':
                break
        assert any(k == 'frame' and f.get('data') == 'good' for k, f in seen), \
            'the good frame behind the poisoned one never arrived'
    finally:
        s.stop()
