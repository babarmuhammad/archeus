"""fyq812 (Qwen T-2523 F1, F9, F10): a failing discovery read must not end the TUI
stream thread, and the Now missions section reads the missions list once."""
import queue

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style


class _Halt:
    def __init__(self):
        self.waits = []

    def is_set(self):
        return len(self.waits) >= 3

    def set(self):
        pass

    def wait(self, delay):
        self.waits.append(delay)


class _Core:
    def rediscover(self):
        raise OSError('run dir is read-only')

    def get(self, path):
        return None, 5

    def events(self, last_id=None):
        yield from ()


def test_a_failing_rediscover_does_not_end_the_stream_thread():
    s = C.Stream(_Core(), queue.Queue())
    s._halt = _Halt()
    s.run()
    assert s._halt.waits == [0.25, 0.5, 1.0]


class _NowCore:
    def __init__(self, missions):
        self.missions = missions
        self.app = None
        self.gets = []
        self.failing = False

    def get(self, path):
        self.gets.append(path)
        if path == endpoints.list_missions():
            if self.failing:
                raise C.CoreError(503, 'busy')
            return self.missions, 5
        if path == endpoints.attention_items():
            # the list is stale from here on: a second read of it would now fail
            self.app.invalidate(lambda p: p == endpoints.list_missions())
            self.failing = True
            return {'count': 0, 'items': []}, 5
        return None, 5

    def post(self, path, body):
        return {}


def _now(missions):
    core = _NowCore(missions)
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: 1_800_000_000.0, stream=False)
    core.app = app
    app.signal('stream_open')
    doc = SC.Doc(app, 100)
    SC.now(app, doc)
    return ' '.join(ln['text'] for ln in doc.lines), core


def test_now_reads_the_missions_list_once_and_draws_its_rows():
    text, core = _now({'missions': [{'id': 'm1', 'title': 'Ship the docs', 'state': 'running'}]})
    assert core.gets.count(endpoints.list_missions()) == 1
    assert 'Ship the docs' in text
    assert 'is unavailable' not in text


@pytest.mark.parametrize('bad_row', [None, 'x'])
def test_a_missions_body_with_a_bad_row_says_it_could_not_be_shown(bad_row):
    text, _core = _now({'missions': [bad_row]})
    assert 'could not be shown' in text
    assert 'The missions are unavailable' not in text
