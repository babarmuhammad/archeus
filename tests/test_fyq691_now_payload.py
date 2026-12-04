"""fyq691 (T-2508 F1-F3): the Now screen reads Core's bodies as untrusted.

A figure that is not a number is unknown, never 0 ("Nothing needs you" would be
a false reassurance); a body or list of the wrong shape must not raise out of
the screen.
"""

import datetime

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import screens as SC
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)
EMPTY_ATTN = {'count': 0, 'items': []}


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


def _now_lines(missions, attention, digest=None):
    answers = {endpoints.list_missions(): missions, endpoints.attention_items(): attention,
               endpoints.digest(): digest}
    app = A.App(_Core(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                clock=lambda: NOW_MS / 1000.0, stream=False)
    app.signal('stream_open')
    doc = SC.Doc(app, 100)
    SC.now(app, doc)
    return [ln['text'] for ln in doc.lines]


@pytest.mark.xfail(strict=True, reason='OWNER: a non-number count reads as 0 and says "Nothing needs '
                   'you"; test_r52_fyq233 pins that wording, the owner must rule (T-2508 F1)')
def test_a_count_sent_as_text_is_unknown_not_nothing_needs_you():
    lines = _now_lines({'missions': []}, {'count': '12', 'items': []})
    assert 'Nothing needs you' not in lines[0]
    assert 'unavailable' in lines[0]


@pytest.mark.xfail(strict=True, reason='OWNER: same ruling as the text count (T-2508 F1)')
def test_a_count_that_is_missing_is_unknown_not_nothing_needs_you():
    lines = _now_lines({'missions': []}, {'items': []})
    assert 'Nothing needs you' not in lines[0]


def test_a_real_zero_count_still_says_nothing_needs_you():
    assert 'Nothing needs you.' in _now_lines({'missions': []}, EMPTY_ATTN)[0]


def test_a_mission_row_without_a_state_does_not_raise():
    lines = _now_lines({'missions': [{}]}, EMPTY_ATTN)
    assert 'unavailable' in lines[0]


def test_a_mission_row_that_is_not_an_object_does_not_raise():
    lines = _now_lines({'missions': ['x']}, EMPTY_ATTN)
    assert 'unavailable' in lines[0]


def test_a_missions_value_that_is_not_a_list_does_not_raise():
    lines = _now_lines({'missions': 5}, EMPTY_ATTN)
    assert 'unavailable' in lines[0]


def test_a_digest_body_that_is_a_list_does_not_raise():
    _now_lines({'missions': []}, EMPTY_ATTN, digest=[{'e': 1}])


def test_a_digest_without_groups_or_up_to_seq_does_not_raise():
    _now_lines({'missions': []}, EMPTY_ATTN, digest={'count': 3})


def test_a_digest_with_a_text_count_does_not_raise():
    _now_lines({'missions': []}, EMPTY_ATTN, digest={'count': '3', 'up_to_seq': 7, 'groups': []})
