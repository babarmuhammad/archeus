"""T-3476: the tail of `events()` must hand on a frame cut off by EOF as MALFORMED,
exactly like the blank-line path does — never swallow it in silence, never raise."""

import contextlib
import io

from archeus.cli.tui import client


def _events(monkeypatch, body):
    monkeypatch.setattr(client.Core, '_open',
                        lambda self, *a, **k: contextlib.nullcontext(io.BytesIO(body)))
    return list(client.Core(1, 'tok').events())


def test_a_frame_cut_off_at_the_end_of_the_stream_signals_malformed(monkeypatch):
    # complete except for its terminating blank line: EOF ends the loop
    out = _events(monkeypatch, b'id: 7\ndata: {"a": 1}\n')
    assert [f['event'] for f in out[1:]] == [client.MALFORMED]
    assert out[1].get('id') == 7


def test_a_cut_off_frame_of_rubbish_signals_malformed_instead_of_raising(monkeypatch):
    # today this raises ValueError out of the generator; the comment promises MALFORMED
    out = _events(monkeypatch, b'id: 9\ndata: {"a":\n')
    assert [f['event'] for f in out[1:]] == [client.MALFORMED]
    assert out[1].get('id') == 9


def test_a_frame_closed_by_its_blank_line_before_eof_is_still_handed_on(monkeypatch):
    # the pin against the tail becoming an unconditional yield
    out = _events(monkeypatch, b'id: 3\ndata: {"a": 1}\n\n')
    assert [f['event'] for f in out[1:]] == ['message']
    assert out[-1]['data'] == {'a': 1}
    assert all(f['event'] != client.MALFORMED for f in out)
