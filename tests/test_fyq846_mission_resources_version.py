"""The mission preferences save must send the version it was opened at. Without
it Core writes over a change made meanwhile (another tab, the CLI) silently;
the same route is called with expected_version from the chat card."""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MISSION = os.path.join(ROOT, 'clients', 'app', 'src', 'surfaces', 'Mission.tsx')


def test_save_preferences_sends_the_version_it_was_opened_at():
    with open(MISSION, encoding='utf-8') as f:
        src = f.read()
    at = src.index('api.setMissionResources(')
    call = src[at: src.index('})', at) + 2]
    assert 'expected_version: m.version' in call
