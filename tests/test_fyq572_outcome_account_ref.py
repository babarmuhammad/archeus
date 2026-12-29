from archeus.core.application.public import public_event
from archeus.core.application.queries import _public_decision
from archeus.core.homes import Homes

UNREGISTERED = 'claude:c:\\users\\alice\\.claude'


def test_fyq572_unregistered_profile_in_call_outcome_account_ref_is_not_read_back():
    env = {'type': 'archeus_call.ended', 'payload': {
        'purpose': 'brain', 'usage': {}, 'outcome': {'state': 'invalid', 'account_ref': UNREGISTERED}}}
    payload = public_event(env, Homes())['payload']
    assert 'alice' not in repr(payload).lower()


def test_fyq572_unregistered_profile_in_decision_outcome_account_ref_is_not_read_back():
    decision = {'purpose': 'brain', 'candidates': [], 'input_snapshot': None,
                'outcome': {'state': 'invalid', 'account_ref': UNREGISTERED}}
    assert 'alice' not in repr(_public_decision(decision, Homes())).lower()
