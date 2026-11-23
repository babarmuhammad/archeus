"""Owner round 52, Q126: an automation template's literal text is sanitised like a substituted
value (C0 and bidi controls scrubbed), and the mission objective is capped at the Mission
objective cap. Today only the substituted values are scrubbed, so an ESC or a bidi override
the rule author typed reaches the mission title.
"""

import pytest

from archeus.core.automation import matcher
from archeus.core.domain import entities

SUBJECT = ('mission', 'msn_x')


def test_q126_a_literal_control_characters_are_scrubbed_from_the_title():
    template = {'title': 'Ship\x1b[31m it‮', 'objective': 'Do it'}
    out = matcher.render(template, 'x.y', 1, SUBJECT, {})
    assert '\x1b' not in out['title'] and '‮' not in out['title']


def test_q126_b_the_objective_is_capped_at_the_mission_cap():
    template = {'title': 'Ship it', 'objective': 'o' * (entities.Mission._MAX_LEN['objective'] + 5)}
    out = matcher.render(template, 'x.y', 1, SUBJECT, {})
    assert len(out['objective']) <= entities.Mission._MAX_LEN['objective']
