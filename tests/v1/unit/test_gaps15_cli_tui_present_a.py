"""T-1510: uncovered branches of archeus/cli/tui/present.py lines 155-260 (_round, _fmt,
consumption_text, consumers_text). Pure functions called with plain dicts; no TUI, Core
or network.

Ranked as the card asks: the unknown-versus-zero wording first (ADR-0048 G12), then
rounding and boundaries, then the dangling-text cases. Each test names the source
branch whose removal or inversion it catches.
"""

import pytest

from archeus.cli.tui import present as P


def _led(running=0, tokens=0, cost=0.0, tok_done=True, cost_done=True):
    return {'running': running, 'tokens_today': tokens, 'cost_today': cost,
            'complete': {'tokens': tok_done, 'cost': cost_done}}


def test_unreported_tokens_read_unknown_never_zero():
    # present.py:203-217: an incomplete token figure with nothing counted is unknown, not
    # 0; while work runs the unknown says so, and a complete zero cost stays '$0.00'
    assert P.consumption_text(_led(running=2, tok_done=False, cost_done=False)) == \
        'tokens unknown (2 running) · cost unknown (2 running)'
    assert P.consumption_text(_led(tok_done=False, cost=0.0)) == 'tokens unknown · $0.00'


def test_complete_idle_figures_are_exact_with_separators_and_two_decimals():
    # present.py:207-211
    assert P.consumption_text(_led(tokens=1234, cost=0.5)) == '1,234 tokens · $0.50'


def test_in_flight_work_makes_complete_figures_lower_bounds():
    # present.py:210-213: work still running has not written its usage, so 'at least'
    assert P.consumption_text(_led(running=2, tokens=1234, cost=0.5)) == \
        'at least 1,234 tokens · at least $0.50'


def test_cost_half_is_independent_of_the_token_half():
    # present.py:212-213: an incomplete token count does not make the exact cost a bound
    assert P.consumption_text(_led(tokens=500, cost=0.5, tok_done=False)) == \
        'at least 500 tokens · $0.50'


@pytest.mark.parametrize('seconds, text', [
    (0, '1 min'),        # max(1, ...) floor for the minute branch
    (3600, '1 h'),
    (86399, '24 h'),    # just under a day still reads hours
    (86400, '1 d'),
])
def test_fmt_boundaries_between_minutes_hours_and_days(seconds, text):
    # present.py:159-164
    assert P._fmt(seconds) == text


def test_fmt_rounds_half_minutes_up_like_javascript_not_bankers():
    # present.py:156: 2.5 minutes is 3, where Python's round() would give 2
    assert P._fmt(150) == '3 min'
    assert P._fmt(90) == '2 min'


def test_consumers_of_nothing_read_nothing_for_none_and_empty():
    # present.py:242-244
    assert P.consumers_text(None) == 'nothing'
    assert P.consumers_text([]) == 'nothing'


def test_own_call_purpose_underscores_become_spaces():
    # present.py:246
    assert P.consumers_text([{'kind': 'own_call', 'purpose': 'title_generation'}]) == \
        'an own call for the title generation'


def test_own_call_without_purpose_keeps_its_trailing_space():
    # present.py:246: plain pin of the current wording for a missing purpose, not a defect claim
    assert P.consumers_text([{'kind': 'own_call', 'purpose': None}]) == 'an own call for the '


def test_attempt_entries_name_the_task_and_join_with_semicolons():
    # present.py:247-249
    assert P.consumers_text([{'kind': 'attempt', 'task_key': 'T-9', 'attempt': 2},
                             {'kind': 'own_call', 'purpose': 'planner'}]) == \
        'T-9 attempt 2; an own call for the planner'
