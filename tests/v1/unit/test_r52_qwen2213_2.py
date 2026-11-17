"""R52 probes for the Qwen T-2213 review, second part: the event subject id (F7) and the
domain inputs the constructors do not check (verified on pv20-fyq28, from pv20-int25)."""

import pytest

from archeus.core.domain import ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref


def test_qwen2213_f7_an_event_whose_subject_id_is_not_of_its_kind_is_refused():
    with pytest.raises(ValueError):
        new_event('mission.state_changed', Ref('mission', 'nonsense'),
                  Ref('user_device', ids.new_id('principal')), workspace='ws_global')


@pytest.mark.xfail(strict=True, reason='actions.py:76-78 Action accepts a float member (nan included) and '
                   'stringifies it, though its own message says members are text, int or bool')
def test_r52_qwen2213_action_refuses_a_float_member_as_its_message_says():
    from archeus.core.domain.actions import Action
    with pytest.raises(ValueError):
        Action(action_class='exec', target='x', argv=['a', float('nan')])
