"""render_context must degrade on foreign episode field types (T-2440 F11).

An episode hand-edited or written by an older version can carry a number where a
string is expected, or a non-str file name. The episode render raised TypeError and
the whole recall render failed, so the redaction never ran on that line."""

from claude_sessions import recall


def test_episode_with_foreign_field_types_renders():
    ep = {'ended_at': 1234567890, 'files': [7, 'a.py'], 'outcome': 'error',
          'last_error': 5, 'tool_errors': '3', 'summary': 'did the thing'}
    text, _tok = recall.render_context([], {}, 600, episodes=[(1.0, ep)])
    assert 'did the thing' in text
    assert 'a.py' in text
    assert 'PAST SESSIONS' in text
