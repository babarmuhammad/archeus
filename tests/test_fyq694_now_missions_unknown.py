"""fyq694 F3: a missions list with a non-object row is unknown, not 'Nothing is in progress'.

The header already says unavailable (state_sentence gets active None); the missions
section must not then claim there is nothing in progress. An empty list still says so.
"""
import datetime

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)
EMPTY_ATTN = {'count': 0, 'items': []}


class _Core:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path):
        return self.answers.get(path), 5

    def post(self, path, body):
        return {}


def _now_text(missions):
    answers = {endpoints.list_missions(): missions, endpoints.attention_items(): EMPTY_ATTN,
               endpoints.digest(): None}
    app = A.App(_Core(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    doc = SC.Doc(app, 100)
    SC.now(app, doc)
    return ' '.join(ln['text'] for ln in doc.lines)


def test_a_missions_row_that_is_null_does_not_say_nothing_is_in_progress():
    text = _now_text({'missions': [None]})
    assert 'Nothing is in progress' not in text
    assert 'unavailable' in text


def test_an_empty_missions_list_still_says_nothing_is_in_progress():
    assert 'Nothing is in progress' in _now_text({'missions': []})
