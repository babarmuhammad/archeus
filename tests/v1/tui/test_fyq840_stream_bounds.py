"""fyq840: the TUI's stream and refresh stay bounded under a burst or a malformed
stream, and a failed refresh never leaves cached output looking current.

Bounds asserted here: at most 256 pending stream items, at most 64 items worked
per pump() tick, and a stream data frame of more than the frame cap is MALFORMED.
"""

import io
import threading

from archeus.cli.tui import app as A, client as C, screens as SC, sync as S
from archeus.cli.tui.view import Style


class _Core:
    def __init__(self, events=(), data=None):
        self._events, self.data, self.gets = list(events), data or {}, []

    def events(self, last_id=None):
        yield from self._events
        raise C.CoreError(401, 'unauthorized')

    def get(self, path, timeout=None, **_k):
        self.gets.append(path)
        if path not in self.data:
            raise C.CoreError(503, 'unavailable')
        return self.data[path], 1

    def rediscover(self):
        pass


def _frame(n):
    return {'event': 'approval.state_changed', 'id': n, 'data': {'subject': {'kind': 'x', 'id': str(n)}}}


def test_a_burst_of_events_leaves_a_bounded_pending_queue():
    core = _Core(events=[_frame(n) for n in range(5000)])
    app = A.App(core, Style(), size=lambda: (100, 30))
    # the stream ends on 401 with a blocking put: nothing pumps here, so it waits on a daemon thread
    t = threading.Thread(target=app.stream.run, daemon=True)
    t.start()
    t.join(5)
    assert app.q.qsize() <= 256


def test_one_pump_call_does_bounded_work(monkeypatch):
    app = A.App(_Core(), Style(), size=lambda: (100, 30), stream=False)
    for n in range(200):
        app.q.put(('frame', _frame(n)))
    calls = []
    real = S.stale_by

    def counting(v):
        calls.append(v)
        return real(v)
    monkeypatch.setattr(A.S, 'stale_by', counting)
    app.pump()
    assert len(calls) <= 64


def test_a_repeated_empty_data_line_stream_trips_the_frame_cap(monkeypatch):
    monkeypatch.setattr(C, '_FRAME_MAX', 1000)

    class Response(io.BytesIO):
        status = 200

    monkeypatch.setattr(C.Core, '_open', lambda *a, **k: Response(b'data:\n' * 2000 + b'\n'))
    got = list(C.Core(9001, 'tok').events())
    assert any(f['event'] == C.MALFORMED for f in got)
    assert not any(f.get('data') for f in got)


def test_a_failed_refresh_after_a_good_read_is_marked_not_shown_as_current():
    path = '/v1/x/output'
    core = _Core(data={})
    app = A.App(core, Style(), size=lambda: (100, 30), stream=False)
    app.signal('stream_open')
    app.cache[path] = {'data': {'ok': 1}, 'error': C.CoreError(503, 'unavailable'), 'gen': app.conn['gen'],
                       'seq': 1, 'stale': False, 'retry_at': 10 ** 18}
    doc = SC.Doc(app, 100)
    doc.load(path, 'the output')
    text = '\n'.join(x['text'] for x in doc.lines)
    assert 'the output' in text.lower() and 'could not be refreshed' in text


def test_an_overflow_resync_keeps_the_queued_connection_signals():
    app = A.App(_Core(), Style(), size=lambda: (100, 30), stream=False)
    app.signal('stream_open')
    for n in range(A.QUEUE_MAX - 1):
        app.q.put(('frame', _frame(n)))
    app.q.put(('signal', 'unauthorized'))
    app.q.put(('frame', _frame(9999)))
    assert app.q.overflowed
    app.pump()
    assert app.conn['conn'] == 'unauthenticated'
    assert app.q.empty()
