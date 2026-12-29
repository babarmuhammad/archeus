"""fyq872: three TUI growth points stay bounded: the data lines of one SSE frame, the
timeline's loaded pages, and the App read cache.

Bounds asserted here: a stream frame of more than the line cap is MALFORMED, the
timeline keeps at most TIMELINE_PAGES pages (the first one included), and the App
cache holds at most CACHE_MAX paths.
"""

import io

from archeus.cli.tui import app as A, client as C, screens as SC
from archeus.cli.tui.view import Style


class _Style:
    def paint(self, text, *a, **k):
        return text


class _TimelineApp:
    def __init__(self, reads):
        self.reads, self.ui, self.st = reads, {}, _Style()

    def read(self, path):
        return self.reads[path]


class _TimelineDoc:
    def __init__(self, app):
        self.app, self.acts = app, []

    def load(self, path, what):
        return self.app.read(path)['data']

    def add(self, *a, **k):
        pass

    def empty(self, text):
        pass

    def act(self, key, label, scope, run, **kw):
        self.acts.append((key, run))


class _Core:
    def get(self, path, timeout=None, **_k):
        return {'path': path}, 1


def test_a_stream_frame_with_more_data_lines_than_the_cap_is_malformed(monkeypatch):
    monkeypatch.setattr(C, '_FRAME_LINES_MAX', 100, raising=False)

    class Response(io.BytesIO):
        status = 200

    monkeypatch.setattr(C.Core, '_open', lambda *a, **k: Response(b'data:\n' * 500 + b'\n'))
    got = list(C.Core(9001, 'tok').events())
    assert any(f['event'] == C.MALFORMED for f in got)
    assert not any(f.get('data') for f in got)


def test_the_timeline_keeps_the_first_page_and_only_the_newest_older_pages():
    cursors = [None] + ['c%d' % i for i in range(29)]
    reads = {}
    for prev, nxt in zip(cursors, cursors[1:] + [None]):
        path = SC.endpoints.mission_timeline('mis_1', limit=50, before=prev)
        reads[path] = {'data': {'events': [], 'next_before': nxt}, 'error': None}
    app = _TimelineApp(reads)
    for _ in range(29):
        doc = _TimelineDoc(app)
        SC.timeline(app, doc, {'id': 'mis_1'}, None)
        doc.acts[0][1]('L', None)
    pages = app.ui['timeline:mis_1']
    assert len(pages) <= SC.TIMELINE_PAGES
    assert pages[0] is None and pages[-1] == 'c28'


def test_the_app_read_cache_holds_at_most_cache_max_paths(monkeypatch):
    monkeypatch.setattr(A, 'CACHE_MAX', 4, raising=False)
    app = A.App(_Core(), Style(), size=lambda: (100, 30), stream=False)
    for n in range(10):
        app.read('/v1/p/%d' % n)
    assert len(app.cache) == 4
    assert '/v1/p/9' in app.cache and '/v1/p/0' not in app.cache
