"""A hand-edited episode whose files field has the wrong type must not take the episodic layer down."""

import pytest

from claude_sessions import recall

GOOD = {'session_id': 'good', 'summary': 'fix the parser', 'files': ['parser.py'],
        'ended_at': '2026-01-01T00:00:00Z', 'outcome': 'ok'}


@pytest.mark.parametrize('files', [3, {'a.py': 1}])
def test_score_episodes_keeps_the_good_episode_when_files_is_foreign(files):
    bad = dict(GOOD, session_id='bad', files=files)
    index = recall.build_index({'entities': []})
    scored = recall.score_episodes([bad, GOOD], index, 'parser fix')
    assert 'good' in [e['session_id'] for _s, e in scored]


def test_render_context_takes_only_string_files_from_the_first_three_slots():
    ep = dict(GOOD, files=[{'x': 1}, 'a.py', 'b.py', 'c.py', 'd.py'])
    text, _tokens = recall.render_context([], {'entities': []}, 600, episodes=[(1.0, ep)])
    assert '[files: a.py, b.py, c.py]' in text
