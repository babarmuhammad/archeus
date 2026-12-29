"""T-9416 #6: pressing [L] twice before the redraw must add the older-events
cursor once, not twice, so the page list (and the reads per frame) stay short."""

from archeus.cli.tui import screens


class _Style:
    def paint(self, text, *a, **k):
        return text


class _App:
    def __init__(self, reads):
        self.reads, self.ui, self.st = reads, {}, _Style()

    def read(self, path):
        return self.reads[path]


class _Doc:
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


def test_a_second_load_older_press_before_the_redraw_adds_the_cursor_once():
    first = screens.endpoints.mission_timeline('mis_1', limit=50, before=None)
    app = _App({first: {'data': {'events': [], 'next_before': 'c1'}, 'error': None}})
    app.ui['timeline:mis_1'] = [None]
    doc = _Doc(app)
    screens.timeline(app, doc, {'id': 'mis_1'}, None)
    run = doc.acts[0][1]
    run('L', None)
    run('L', None)
    assert app.ui['timeline:mis_1'] == [None, 'c1']
