"""T-1482: the Event checks in `archeus/core/domain/events.py` that the existing gap
tests leave open: a bool payload key, a key nested inside a tuple or a list, and
the seq boundary for a missing and for a first sequence number. Pure data; the
event is the valid `mission.state_changed` one the gap tests build."""

import pytest

from archeus.core.domain import events, ids
from archeus.core.domain.values import Ref

ULID = ids.new_ulid(at_ms=1_700_000_000_123, entropy=42)
PRN = 'prn_' + ULID
MSN = ids.new_id('mission')


def _event(**kw):
    kw.setdefault('type', 'mission.state_changed')
    kw.setdefault('id', ULID)
    kw.setdefault('at', events.now_iso())
    kw.setdefault('subject', Ref('mission', MSN))
    kw.setdefault('actor', Ref('user_device', PRN))
    return events.Event(**kw)


@pytest.mark.parametrize('payload', [{True: 'a'}, {'a': {False: 1}}])
def test_a_bool_payload_key_is_refused_as_a_non_string_key(payload):
    with pytest.raises(ValueError, match='a key is not a string'):
        _event(payload=payload)


def test_a_key_nested_inside_a_tuple_or_a_list_is_refused_and_string_keys_are_kept():
    with pytest.raises(ValueError, match='a key is not a string'):
        _event(payload={'a': ({2: 'x'},)})
    with pytest.raises(ValueError, match='a key is not a string'):
        _event(payload={'a': [{'b': [{3: 4}]}]})
    nested = {'a': ({'b': [{'c': 1}]},)}
    assert _event(payload=nested).payload == nested


@pytest.mark.parametrize('seq', [None, 1])
def test_a_missing_or_first_sequence_number_is_accepted(seq):
    assert _event(seq=seq).seq == seq
