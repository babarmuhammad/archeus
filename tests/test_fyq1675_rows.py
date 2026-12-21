"""fyq1675: six rows of the Qwen triage T-9687 (groups 3, 5, 6, 8 in the infra, api and cli
area). Each test fails on the base commit.

- T-9761 2: a stream frame nested past the JSON limit is a malformed frame that moves the
  cursor, not an error that makes the stream reconnect on the same id forever.
- T-9761 4: a boolean attention count is unknown, not 1.
- T-9761 6: attention items of the wrong shape do not crash the attention key.
- T-9881 3: the TUI probe covers every glyph the ASCII fallback replaces.
"""

import datetime

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import view
from archeus.cli.tui.view import Style

NOW_MS = int(datetime.datetime(2026, 10, 30, 12, 0,
                               tzinfo=datetime.timezone.utc).timestamp() * 1000)


class _Core:
    def __init__(self, answers):
        self.answers = answers

    def get(self, path, *_a, **_k):
        return self.answers.get(path), 5

    def post(self, path, body):
        return {}


def _app(answers):
    return A.App(_Core(answers), Style(False, 'dark', False), size=lambda: (100, 40),
                 clock=lambda: NOW_MS / 1000.0, stream=False)


# T-9761 2: a frame the JSON decoder cannot nest is malformed, and its id still advances
def test_a_frame_nested_past_the_decoder_limit_is_malformed_with_its_id(monkeypatch):
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    deep = b'data: ' + b'[' * 200000 + b'\n'
    lines = [b'id: 7\n', deep, b'\n']
    monkeypatch.setattr(C.Core, '_open', lambda self, *a, **k: _Resp())
    monkeypatch.setattr(C, '_lines', lambda r: iter(lines))
    core = C.Core.__new__(C.Core)
    got = list(core.events(None))
    assert got[0]['event'] == C.OPENED
    assert got[1]['event'] == C.MALFORMED
    assert got[1]['id'] == 7


# T-9761 4: a boolean count is not a count
def test_a_boolean_attention_count_is_shown_as_unknown_not_as_one():
    app = _app({})
    app.cache[endpoints.attention_items()] = {'data': {'count': True, 'items': []},
                                              'stale': False, 'gen': 0}
    line = app.top_line(120)
    assert 'unknown' in line
    assert ' 1 attention' not in line


# T-9761 6: attention items of the wrong shape neither crash nor count as items
@pytest.mark.parametrize('data', [{'items': 'x'}, {'items': [{'ref': None}]}, 'x'])
def test_attention_items_of_the_wrong_shape_do_not_crash_next_attention(data):
    app = _app({endpoints.attention_items(): data})
    app.next_attention()
    assert app.status is not None
    assert 'Nothing waits on you.' in app.status[0]


# T-9881 3: every glyph the ASCII fallback replaces is one the probe looks for
def test_the_terminal_probe_covers_every_glyph_the_ascii_fallback_replaces():
    replaced = {chr(k) for k in view._ASCII}
    assert replaced <= set(view._PROBE)
