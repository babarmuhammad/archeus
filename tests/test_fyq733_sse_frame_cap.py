"""T-9416 #5: one SSE frame's data lines are capped in total, like one answer is,
so a misbehaving Core cannot make the stream thread buffer an unbounded frame."""

import contextlib
import io

from archeus.cli.tui import client


def _events(monkeypatch, body):
    monkeypatch.setattr(client.Core, '_open',
                        lambda self, *a, **k: contextlib.nullcontext(io.BytesIO(body)))
    return list(client.Core(1, 'tok').events())


def test_a_frame_whose_data_lines_exceed_the_cap_is_malformed_not_handed_on(monkeypatch):
    monkeypatch.setattr(client, '_FRAME_MAX', 4, raising=False)
    out = _events(monkeypatch, b'data: [1,\ndata: 2]\n\n')
    assert [f['event'] for f in out[1:]] == [client.MALFORMED]
    assert all('data' not in f for f in out)


def test_a_frame_within_the_cap_is_still_handed_on(monkeypatch):
    monkeypatch.setattr(client, '_FRAME_MAX', 10, raising=False)
    out = _events(monkeypatch, b'data: [1,\ndata: 2]\n\n')
    assert out[1].get('data') == [1, 2]
