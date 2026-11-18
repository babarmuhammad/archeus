"""R52 probes for owner question 126: an automation objective has no length cap, but a
Mission objective is at most 10 000 characters (archeus/core/domain/entities.py Mission
_MAX_LEN). validate_template (archeus/core/automation/matcher.py) accepts any literal
length, and render adds placeholder values on top, so a rule can be saved and then fail
every time it fires. Both probes are strict xfail until the owner decides whether the
rule is refused at write, the rendered text is cut, or the Mission limit is raised.
Pure functions: no files, no processes, no network.
"""

import pytest

from archeus.core.automation import matcher

MISSION_OBJECTIVE_MAX = 10_000        # entities.Mission._MAX_LEN['objective']


@pytest.mark.xfail(strict=True, reason=(
    "automation/matcher.py validate_template checks only that the objective is text with "
    "legal placeholders, so a literal longer than the Mission objective limit is stored and "
    "its mission fails at every fire (owner question 126)"))
def test_an_objective_longer_than_the_mission_limit_is_refused_at_write():
    template = {'title': 'Nightly', 'objective': 'o' * (MISSION_OBJECTIVE_MAX + 1)}
    with pytest.raises(matcher.Invalid):
        matcher.validate_template(template)


@pytest.mark.xfail(strict=True, reason=(
    "automation/matcher.py render adds placeholder values to the objective with no cut, so a "
    "rendered objective can exceed the Mission limit and fail the mission (owner question 126)"))
def test_a_rendered_objective_fits_the_mission_limit():
    template = {'title': 'Nightly', 'objective': 'o' * 9_990 + ' {payload.x}'}
    rendered = matcher.render(template, 'mission.created', 1, ('mission', 'm1'),
                              {'x': 'y' * 200})
    assert len(rendered['objective']) <= MISSION_OBJECTIVE_MAX
