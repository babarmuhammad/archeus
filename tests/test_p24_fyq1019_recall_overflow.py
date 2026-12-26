"""An episode whose tool_errors is a JSON Infinity must not crash the recall render (T-2536 F5)."""
import json

from claude_sessions import recall


def test_infinite_tool_errors_renders(monkeypatch):
    ep = json.loads('{"ended_at": "2026-11-01T10:00:00Z", "outcome": "ok", "tool_errors": Infinity, '
                    '"summary": "did the thing"}')
    text, _tok = recall.render_context([], {}, 600, episodes=[(1.0, ep)])
    assert 'did the thing' in text
