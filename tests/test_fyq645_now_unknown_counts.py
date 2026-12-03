"""fyq645 (pv20 card): the Now headline must not reassure when a read failed.

A failed or missing missions/attention read leaves its count unknown (None),
never 0, so the state sentence says the state is unavailable instead of
'Archeus is idle. Nothing needs you.' (p17-design-gate section 0: present
authoritative rows only).
"""

import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)


class _Core:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        v = self.answers.get(path)
        if isinstance(v, C.CoreError):
            raise v
        return v, 5

    def post(self, path, body):
        return {}


def _now_text(missions, attention):
    answers = {endpoints.list_missions(): missions, endpoints.attention_items(): attention}
    app = A.App(_Core(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    doc = SC.Doc(app, 100)
    SC.now(app, doc)
    return doc.lines[0]['text']


REFUSED = C.CoreError(0, 'network', {'why': 'TimeoutError'})


def test_a_failed_missions_read_is_not_reported_as_idle():
    t = _now_text(REFUSED, {'count': 0, 'items': []})
    assert 'Archeus is idle' not in t and 'Nothing needs you.' not in t
    assert 'unavailable' in t


def test_a_failed_attention_read_is_not_reported_as_nothing_needs_you():
    t = _now_text({'missions': []}, REFUSED)
    assert 'Nothing needs you.' not in t
    assert 'unavailable' in t


def test_both_reads_failing_shows_unavailable():
    t = _now_text(REFUSED, REFUSED)
    assert 'unavailable' in t and 'idle' not in t
