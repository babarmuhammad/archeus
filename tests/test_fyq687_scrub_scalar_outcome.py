"""fyq687: a string outcome or usage of an archeus_call.ended event is scrubbed too."""

from archeus.core.application.public import public_event
from archeus.core.homes import Homes

FAKE_PATH = '/home/testuser/x'


def _ended(outcome=None, usage=None):
    payload = {}
    if outcome is not None:
        payload['outcome'] = outcome
    if usage is not None:
        payload['usage'] = usage
    return {'type': 'archeus_call.ended', 'payload': payload}


def test_a_string_outcome_does_not_leak_a_home_path():
    out = public_event(_ended(outcome='ok ' + FAKE_PATH + '/.aws'), Homes())
    assert FAKE_PATH not in repr(out['payload'])


def test_a_string_usage_does_not_leak_a_home_path():
    out = public_event(_ended(usage=FAKE_PATH), Homes())
    assert FAKE_PATH not in repr(out['payload'])
