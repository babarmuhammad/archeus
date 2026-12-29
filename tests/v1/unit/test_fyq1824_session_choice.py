"""ADR-0055 clauses 3 and 4: the one pure decision. Every test starts from facts under
which the session is kept and changes only the one condition it names."""

import pytest

from archeus.core.execution import session_choice as S

ALL_HOLD = {
    'policy': 'auto', 'verifier': False, 'handed_off': False,
    'previous': True, 'resume_failed': False, 'ended_ok': True,
    'failed_attempts': 1, 'previous_failed': True,
    'isolated': False, 'previous_isolated': False,
    'harness': ('claude_code', 'claude_code'), 'account': ('acc_1', 'acc_1'),
    'home': ('/h', '/h'), 'model': ('opus', 'opus'), 'served_known': True, 'served_other': False, 'deleted': False,
    'effort': ('high', 'high'), 'permission': ('sha', 'sha'), 'folder': ('/w', '/w'),
    'pressure': 0.4, 'age_s': 60.0, 'can_resume': True, 'session': 's1', 'held': False,
}


def test_when_every_condition_holds_the_session_is_kept():
    assert S.decide(ALL_HOLD) == (True, 'first_correction')


@pytest.mark.parametrize('change, condition', [
    ({'policy': 'new'}, 'policy_new'),
    ({'verifier': True}, 'verifier'),
    ({'previous': False}, 'first_attempt'),
    ({'handed_off': True}, 'handed_off'),
    ({'resume_failed': True}, 'resume_failed'),
    ({'ended_ok': False}, 'not_ended_normally'),
    ({'previous_failed': False}, 'no_failed_check'),
    ({'failed_attempts': 2}, 'second_correction'),
    ({'isolated': True}, 'isolated'),
    ({'previous_isolated': True}, 'isolated'),
    ({'previous_isolated': None}, 'isolated'),
    ({'harness': ('claude_code', 'codex')}, 'harness_changed'),
    ({'account': ('acc_1', 'acc_2')}, 'account_changed'),
    ({'home': ('/h', '/other')}, 'account_changed'),
    # unknown means fresh: None on either side, or on both
    ({'harness': (None, None)}, 'harness_changed'),
    ({'home': (None, None)}, 'account_changed'),
    ({'home': (None, '/h')}, 'account_changed'),
    ({'permission': (None, None)}, 'permission_changed'),
    ({'permission': ('sha', None)}, 'permission_changed'),
    ({'served_known': False}, 'model_unknown'),
    ({'deleted': True}, 'session_deleted'),
    ({'model': ('opus', 'sonnet')}, 'model_changed'),
    ({'served_other': True}, 'model_changed'),
    ({'effort': ('high', 'low')}, 'effort_changed'),
    ({'permission': ('sha', 'other')}, 'permission_changed'),
    ({'folder': ('/w', '/elsewhere')}, 'folder_changed'),
    ({'folder': (None, None)}, 'folder_changed'),
    ({'pressure': None}, 'pressure_unknown'),
    ({'pressure': 0.5}, 'pressure_high'),
    ({'age_s': 300.0}, 'cache_cold'),
    ({'age_s': None}, 'age_unknown'),
    ({'age_s': -1.0}, 'age_unknown'),
    ({'can_resume': False}, 'cannot_resume'),
    ({'session': None}, 'no_session'),
    ({'held': True}, 'session_in_use'),
])
def test_one_condition_that_does_not_hold_starts_fresh_and_is_named(change, condition):
    assert S.decide(dict(ALL_HOLD, **change)) == (False, condition)


@pytest.mark.parametrize('name', ['account', 'model', 'effort'])
def test_the_tools_own_is_a_value_not_an_unknown(name):
    assert S.decide(dict(ALL_HOLD, **{name: (None, None)}))[0]


def test_every_condition_has_words_and_the_words_say_which_way_it_went():
    assert S.words({'kept': True, 'condition': 'first_correction'}).startswith('Kept the session')
    for condition, why in S.WHY.items():
        assert why and S.words({'kept': False, 'condition': condition}).startswith(
            'Fresh session: ')


@pytest.mark.parametrize('asked, served, other', [
    ('opus', 'claude-opus-5-6', False), ('opus[1m]', 'claude-opus-5-6', False),
    ('opus', 'claude-sonnet-5', True), (None, 'claude-sonnet-5', False),
    ('opus', None, False)])
def test_a_served_model_that_is_not_the_asked_one(asked, served, other):
    assert S.served_other(asked, served) is other
