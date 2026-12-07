"""fyq772: a hand-edited episode with a foreign ended_at or tool_errors renders no bad date or count."""
import pytest

from claude_sessions import recall


@pytest.mark.parametrize('ep', [
    {'summary': 'warmed', 'ended_at': True, 'outcome': 'ok', 'tool_errors': 0},
    {'summary': 'warmed', 'ended_at': 1732000000, 'outcome': 'ok', 'tool_errors': 0},
], ids=['bool-date', 'int-date'])
def test_a_non_string_ended_at_renders_no_date(ep):
    mem = {'entities': [], 'relations': [], 'module_edges': []}
    text, _t = recall.render_context([], mem, 600, episodes=[(1.0, ep)])
    assert text.splitlines()[-1] == '> ~ warmed'


def test_a_negative_tool_error_count_renders_no_note():
    ep = {'summary': 'warmed', 'ended_at': '2026-11-01', 'outcome': 'ok', 'tool_errors': -3}
    mem = {'entities': [], 'relations': [], 'module_edges': []}
    text, _t = recall.render_context([], mem, 600, episodes=[(1.0, ep)])
    assert text.splitlines()[-1] == '> ~ 2026-11-01: warmed'
