"""Gaps-27 probes for the V1 TUI screens, view helpers and app loop (archeus/cli/tui/
screens.py, view.py, app.py, plus the present.py and sync.py helpers they call).

A fake Core answers from a dict of paths, a real Style draws the frame at a fixed
size, and nothing opens a terminal, a process, a socket or a file. Probes pin the
edge behaviour that holds today. A strict xfail marks a real source defect and names
its file:line; the reason string is the defect, not the fixture.
"""

import unicodedata

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui import client as C
from archeus.cli.tui import present as P
from archeus.cli.tui import sync as S
from archeus.cli.tui import view
from archeus.core.redact import redact
from claude_sessions import render

SIZE = (100, 30)
SECRET = 'sk-live-AAAA1111BBBB2222CCCC3333'


class FakeCore:
    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.posts = []

    def get(self, path, *a, **k):
        if path in self.routes:
            return self.routes[path], None
        raise C.CoreError(404, 'not_found')

    def post(self, path, body):
        self.posts.append((path, body))
        return {}


def make_app(routes=None):
    core = FakeCore(routes)
    app = A.App(core, view.Style(colour=False, theme='dark', ascii=False),
                size=lambda: SIZE, clock=lambda: 0.0, stream=False)
    return app, core


def seed(app, path, data):
    app.cache[path] = {'data': data, 'error': None, 'gen': app.conn['gen'], 'seq': None,
                       'stale': False}


def missions(n, **extra):
    return {'missions': [dict({'id': 'm%d' % i, 'title': 'Mission %d' % i,
                               'state': 'EXECUTING', 'updated_at': None}, **extra)
                         for i in range(n)]}


def frame_text(app):
    return '\n'.join(app.frame())


# ── passing probes ──────────────────────────────────────────────────────────

def test_two_thousand_missions_fill_exactly_the_screen_height():
    app, _ = make_app({endpoints.list_missions(): missions(2000)})
    lines = app.frame()
    assert len(lines) == SIZE[1]
    assert any('Mission 0' in x for x in lines)


def test_hostile_mission_title_leaves_no_escape_bell_bidi_or_line_break_on_the_frame():
    hostile = '\x1b]0;pwned\x07\x1b[2J‮evil\nline\x9b31m'
    app, _ = make_app({endpoints.list_missions(): missions(1, title=hostile)})
    lines = app.frame()
    for line in lines:
        for bad in ('\x1b', '\x07', '\x9b', '‮', '\n', '\r'):
            assert bad not in line
    text = '\n'.join(lines)
    assert 'evil' in text and 'line' in text


def test_null_mission_fields_are_drawn_as_nothing_never_as_the_word_none():
    app, _ = make_app({endpoints.list_missions(): missions(1, title=None)})
    text = frame_text(app)
    assert 'None' not in text


def test_very_long_wide_title_is_cut_to_the_frame_width_on_every_line():
    app, _ = make_app({endpoints.list_missions(): missions(1, title='あ' * 3000)})
    lines = app.frame()
    assert all(render.disp_width(x) == SIZE[0] for x in lines)


def test_keys_on_an_empty_list_and_unknown_keys_send_nothing_and_change_no_cursor():
    app, core = make_app({endpoints.list_missions(): missions(0)})
    app.frame()
    for ev in [('enter',), ('up',), ('down',), ('tab',), ('esc',), ('char', 'j'),
               ('char', 'k'), ('char', '['), ('char', ']'), ('char', 'X'), ('char', 'z'),
               ('char', '\x7f'), ('wat',)]:
        app.handle(ev)
        app.frame()
    assert core.posts == []
    assert app.cursor == 0
    assert app.quit is False
    assert app.route == {'view': 'now'}


def test_selection_past_the_end_after_the_list_shrinks_is_clamped_and_enter_opens_the_last():
    app, core = make_app({endpoints.list_missions(): missions(5)})
    app.frame()
    app.cursor = 4
    core.routes[endpoints.list_missions()] = missions(2)
    app.invalidate(lambda p: p == endpoints.list_missions())
    app.frame()
    assert app.cursor == 1
    app.handle(('enter',))
    assert app.route['view'] == 'object'
    assert (app.route['kind'], app.route['id']) == ('mission', 'm1')


def test_huge_integers_render_in_full_in_the_consumption_line():
    big = 10 ** 30
    led = {'running': 0, 'tokens_today': big, 'cost_today': 0,
           'complete': {'tokens': True, 'cost': True}}
    text = P.consumption_text(led)
    assert text.startswith('{:,} tokens'.format(big))


def test_huge_attention_count_is_drawn_in_full_on_the_top_line():
    app, _ = make_app()
    seed(app, endpoints.attention_items(), {'count': 10 ** 30, 'items': []})
    assert str(10 ** 30) + ' attention' in app.top_line(SIZE[0])


def test_say_of_none_is_an_empty_status_line_not_the_word_none():
    app, _ = make_app()
    app.say(None)
    assert app.status[0] == ''


def test_redaction_module_masks_the_token_the_xfail_probes_use():
    assert SECRET not in redact('api_key=' + SECRET)


# ── real defects ─────────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/app.py:198-200 a null attention "
                   "count reaches '%d' and raises TypeError, so the whole frame dies")
def test_null_attention_count_does_not_kill_the_top_line():
    app, _ = make_app()
    seed(app, endpoints.attention_items(), {'count': None, 'items': []})
    assert isinstance(app.top_line(SIZE[0]), str)


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/app.py:375 hits() indexes "
                   "m['title'] with no default, so one mission row without a title "
                   "breaks the ':' picker")
def test_mission_without_a_title_does_not_break_the_picker():
    app, _ = make_app()
    seed(app, endpoints.list_missions(), {'missions': [{'id': 'm1'}]})
    app.hits('')


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:235 "
                   "datetime.fromtimestamp takes any Core number: 1e20 overflows, NaN and "
                   "inf raise, so the Resources screen dies")
@pytest.mark.parametrize('observed', [1e20, float('nan'), float('inf')],
                         ids=['huge', 'nan', 'inf'])
def test_usage_observed_at_out_of_range_still_draws_a_usage_line(observed):
    assert isinstance(P.usage_text({'windows': {'five_hour': 5}, 'observed_at': observed},
                                   0), str)


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/present.py:213-217 a non-finite "
                   "cost from Core is shown as '$nan' or '$inf' instead of as unknown")
@pytest.mark.parametrize('cost', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_non_finite_cost_is_not_drawn_as_a_dollar_figure(cost):
    led = {'running': 0, 'tokens_today': 5, 'cost_today': cost,
           'complete': {'tokens': True, 'cost': True}}
    text = P.consumption_text(led)
    assert '$nan' not in text and '$inf' not in text


@pytest.mark.xfail(strict=True, reason="archeus/cli/tui/sync.py:132,157 explain() "
                   "passes Core's refusal detail through raw, and archeus.core.redact "
                   "is never applied on the TUI's error path (app.py:110 say)")
def test_secret_in_a_refusal_detail_is_not_shown_on_the_status_line():
    text = S.explain({'status': 403, 'code': 'refused', 'detail': {'why': 'api_key=' + SECRET}})
    assert SECRET not in text


@pytest.mark.xfail(strict=True, reason="claude_sessions/render.py:39 _CTRL strips bidi "
                   "marks but not the rest of Cf: zero-width space, word joiner, BOM and "
                   "tag characters survive view.clean, so hidden text reaches the terminal")
def test_cf_format_characters_are_removed_from_core_text():
    out = view.clean('a​b\U000E0061c⁠d﻿e')
    assert not any(unicodedata.category(ch) == 'Cf' for ch in out)
