"""fyq672: scrub_outcome reaches nested values and keys of a call's outcome and usage.

Findings from the round-52 reviews (2464 F3, 2469 F1/F2): the shape scrub ran one level
deep over values only, so a home path under a nested list or as a usage key reached
/v1/events verbatim when the profile is not in the homes registry.
"""

from archeus.core.application import public
from archeus.core.homes import Homes

UNREGISTERED = '/home/analyst/.aws'


def _homes():
    return Homes([], [], shorts=lambda _: None, path_flavour='posix')


def _ended(outcome, usage):
    return {'seq': 1, 'id': 'ev', 'type': 'archeus_call.ended', 'at': 'then',
            'actor': {'kind': 'system', 'id': 'sys'}, 'cause_chain': [],
            'subject': {'kind': 'call', 'id': 'cal_x'},
            'scope': {'workspace': 'w', 'project': None}, 'visibility': 'user',
            'payload': {'outcome': outcome, 'usage': usage}}


def test_a_home_nested_in_an_outcome_list_is_scrubbed():
    env = _ended({'state': 'failed', 'flagged': ['waiting on ' + UNREGISTERED]}, {})
    out = public.public_event(env, _homes())
    assert UNREGISTERED not in repr(out), out


def test_a_home_as_a_usage_key_is_scrubbed():
    env = _ended({'state': 'ok'}, {'input_tokens': 10, UNREGISTERED: 1})
    out = public.public_event(env, _homes())
    assert UNREGISTERED not in repr(out), out
    assert out['payload']['usage']['input_tokens'] == 10
