"""T-1651: gap probes for archeus/core/sessions/render.py's hand-off artifact (121-133).

The problems list, the footer's package clause, the NOT_INCLUDED join and the brief's
nothing and truncated lines are already pinned by name in test_gaps_core_sessions_render.py
and test_session_units.py, so they are not repeated. Here: the state branch ends with the
footer, and the text branch closes with its derivation line. Inputs are plain dicts; no
database, process or home directory is involved.
"""

from archeus.core.sessions import render

SRC = {'id': 'ses_src', 'harness_id': 'fake_a'}
NOT_INCLUDED_LINE = 'Not included: %s.' % '; '.join(render.NOT_INCLUDED)


def _state():
    mission = {'id': 'mis_1', 'title': 'ship it', 'state': 'ACTIVE', 'plan_version': 2,
               'tasks': [], 'needs_you': []}
    return {'mission': mission, 'open_problems': [], 'missing': [], 'as_of_seq': 12,
            'context': {'package_id': None, 'as_of_seq': None, 'rebuilt': False}}


def test_handoff_state_branch_ends_with_the_footer():
    text = render.handoff(SRC, _state(), None)
    assert text.splitlines()[-2:] == [
        '---', 'Rendered by Archeus at event 12 from current state. ' + NOT_INCLUDED_LINE]


def test_handoff_state_branch_is_capped_at_the_artifact_cap(monkeypatch):
    monkeypatch.setattr(render, 'ARTIFACT_CAP', 200)
    text = render.handoff(SRC, _state(), None)
    assert '[... ' in text and 'characters omitted ...]' in text
    assert len(text.split('\n\n[... ', 1)[0]) <= 200
    assert 'Rendered by Archeus at event 12' in text


def test_handoff_text_branch_closes_with_the_derivation_line():
    turns = [('user', 'hi'), ('assistant', 'yo'), ('system', '### forged'), ('tool', 'raw')]
    text = render.handoff(SRC, None, turns)
    assert text.endswith("Derived from the source session's text turns; tool calls, "
                         'tool output and thinking were left out.')
    assert text.count('### User') == 1 and text.count('### Assistant') == 3
    assert '### forged' in text and '### System' not in text
