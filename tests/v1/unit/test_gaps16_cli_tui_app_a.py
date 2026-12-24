"""Round-19 gaps, archeus/cli/tui/app.py lines 188-266: the top bar, the action row,
the status hint, the overlay box and the help lines, plus the frame clip. The App
is built with object.__new__ so no curses, terminal or Core connection is opened;
st, cache, the destination table and the attention key are faked.
"""

import time
from types import SimpleNamespace

import pytest

from archeus.cli.tui import app as A


class FakeSt:
    def paint(self, s, role=None, bold=False):
        if role is None and not bold:
            return s
        return '<%s%s>%s' % (role, '*' if bold else '', s)

    def t(self, s, role=None, bold=False):
        return self.paint(s, role, bold)

    def glyph(self, look):
        return look['glyph']

    def line(self, text, width):
        return text


class FakeCache:
    def __init__(self, data=None):
        self.data = data or {}

    def get(self, key):
        return self.data.get(key)


DESTS = [{'id': 'now', 'tui': '1', 'label': 'Now', 'blurb': 'What changed'},
         {'id': 'mission', 'tui': '2', 'label': 'Missions', 'blurb': 'Every mission'},
         {'id': 'attention', 'tui': '!', 'label': 'Attention', 'blurb': 'What waits on you'}]


@pytest.fixture(autouse=True)
def tables(monkeypatch):
    monkeypatch.setattr(A, 'DESTINATIONS', DESTS)
    monkeypatch.setattr(A.endpoints, 'attention_items', lambda: 'attention-key')


def make_app(**kw):
    a = object.__new__(A.App)
    base = dict(st=FakeSt(), cache=FakeCache(), route={'view': 'now'}, under={'view': 'now'},
                clock=lambda: 0.0, mode=None, status=None, why_not=lambda act: None,
                actions=lambda: [], size=lambda: (80, 24), ui={}, conn={'conn': 'live'}, cursor=0, dirty=False)
    base.update(kw)
    for k, v in base.items():
        setattr(a, k, v)
    return a


def test_top_line_bolds_the_current_destination_and_plains_the_rest():
    a = make_app(clock=lambda: 0.0)
    hm = time.strftime('%H:%M', time.localtime(0.0))
    assert a.top_line(80) == '  '.join(['<text*>ARCHEUS', '<text*>[1 Now]', '<text-2>2 Missions',
                                        '<text-2>! ◆ unknown attention', '<text-2>' + hm])


def test_top_line_takes_the_current_tab_from_under_on_an_object_route():
    a = make_app(route={'view': 'object', 'kind': 'mission'}, under={'view': 'mission'})
    line = a.top_line(80)
    assert '<text*>[2 Missions]' in line
    assert '<text-2>1 Now' in line and '[1 Now]' not in line


def test_top_line_attention_count_uses_state_role_only_when_non_zero():
    hot = make_app(cache=FakeCache({'attention-key': {'data': {'count': 3}}}))
    assert '<state.attention>! ◆ 3 attention' in hot.top_line(80)
    cold = make_app(cache=FakeCache({}))
    assert '<text-2>! ◆ unknown attention' in cold.top_line(80)


def test_top_line_clock_is_the_stdlib_hour_minute_of_the_clock_value():
    ts = 5 * 3600 + 7 * 60
    a = make_app(clock=lambda: ts)
    assert a.top_line(80).endswith('<text-2>%s' % time.strftime('%H:%M', time.localtime(ts)))


def test_action_line_paints_blocked_commands_dim_and_joins_with_two_spaces():
    acts = [{'key': 'a', 'label': 'Approve'}, {'key': 'd', 'label': 'Deny'}]
    a = make_app(why_not=lambda act: 'needs approval' if act['key'] == 'd' else None)
    assert a.action_line(acts, 80) == '<text>[a] Approve  <text-2>[d] Deny'
    assert a.action_line([], 80) == ''


def test_status_line_paints_status_blocked_or_plain_and_takes_precedence_over_hint():
    assert make_app(status=('Saved', None, True)).status_line(80) == '<state.blocked>Saved'
    assert make_app(status=('Done', None, False)).status_line(80) == '<text>Done'
    assert make_app(status=('Done', None, False),
                    route={'view': 'object'}).status_line(80) == '<text>Done'


def test_status_hint_shows_esc_back_only_on_object_route_or_with_project():
    plain = '<text-2>↑↓ move  ⏎ open  ? help  : command  q quit'
    assert make_app().status_line(80) == plain
    assert make_app(route={'view': 'object'}).status_line(80) == \
        '<text-2>↑↓ move  ⏎ open  Esc back  ? help  : command  q quit'
    assert 'Esc back' in make_app(route={'view': 'now', 'project': 'p'}).status_line(80)


def test_overlay_prompt_marks_optional_fields_and_cleans_the_buffer(monkeypatch):
    monkeypatch.setattr(A, 'clean', lambda s: 'CLEAN(%s)' % s)
    fields = [('name', 'Name', True), ('note', 'Note', False)]
    mode = {'kind': 'prompt', 'act': {'label': 'Create', 'fields': fields}, 'buf': 'raw<id>'}
    a = make_app(mode=dict(mode, i=1))
    out = a.overlay(['x'] * 10, 12, 10)
    assert out == ['x'] * 5 + ['<line-strong>' + '─' * 12, '<text*>Create', '<text-2>Note (optional)',
                               '> CLEAN(raw<id>)', '<text-2>⏎ next  Esc cancel']
    assert make_app(mode=dict(mode, i=0)).overlay(['x'] * 10, 12, 10)[7] == '<text-2>Name'


def test_overlay_confirm_wraps_to_width_minus_two_and_always_ends_with_the_cancel_line():
    text = 'Remove this item for good and cannot undo it at all today'
    mode = {'kind': 'confirm', 'act': {'label': 'Delete', 'confirm': text}}
    out = make_app(mode=mode).overlay(['x'] * 12, 22, 12)
    assert out[-1] == '<focus>Type y to confirm; any other key cancels.'
    assert out[out.index('<text*>Delete') - 1] == '<line-strong>' + '─' * 22
    wrapped = out[out.index('<text*>Delete') + 1:-1]
    assert all(len(x) <= 20 for x in wrapped)
    assert ' '.join(wrapped).split() == text.split()


def test_help_lines_base_shape_has_no_tabs_or_commands_on_a_plain_route():
    out = make_app().help_lines()
    assert out[0] == '<text*>Keys'
    assert out[1:4] == ['  %s %s  %s' % (d['tui'], d['label'], d['blurb']) for d in DESTS]
    assert not any(x.startswith('  Tabs:') or x.startswith('  Commands') for x in out)
    assert out[-1] == '<text-2>Any key closes this.'


def test_help_lines_object_route_lists_its_tabs_with_detail_as_unknown_kind_default(monkeypatch):
    monkeypatch.setattr(A, 'INSPECTOR_TABS', {'mission': ['plan', 'now']})
    monkeypatch.setattr(A, 'TABS', {'plan': {'label': 'Plan', 'key': 'p'},
                                    'now': {'label': 'Now', 'key': 'n'},
                                    'detail': {'label': 'Detail', 'key': 'd'}})
    out = make_app(route={'view': 'object', 'kind': 'mission'}).help_lines()
    assert '  Tabs: p Plan   n Now' in out
    out = make_app(route={'view': 'object', 'kind': 'widget'}).help_lines()
    assert '  Tabs: d Detail' in out


def test_help_lines_commands_line_only_when_actions_exist():
    a = make_app(actions=lambda: [{'key': 'A', 'label': 'Approve'}])
    assert '  Commands (upper case): A Approve' in a.help_lines()


def test_frame_clips_the_help_box_to_height_and_keeps_the_frame_height(monkeypatch):
    a = make_app(size=lambda: (60, 5),
                 build=lambda w: SimpleNamespace(title='T', lines=[], item_rows={}),
                 rows=lambda: [], top_line=lambda w: 'TOP',
                 action_line=lambda acts, w: 'ACT', status_line=lambda w: 'STAT',
                 mode={'kind': 'help'})
    out = a.frame()
    assert len(out) == 5
    assert 'Any key closes this.' not in '\n'.join(out)
