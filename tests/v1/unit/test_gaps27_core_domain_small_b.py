"""T-2090: the small core domain modules (states, ids, words, actions, shapes,
instants, values) and core lifecycle.py, probed for what the existing gaps
probes leave open.

test_gaps_core_domain_{states,ids,words,actions,instants}.py and
test_gaps_core_application_lifecycle.py already pin most of this scope, so this
file adds the few pins no probe sends: the
END pseudo-state that IllegalTrigger hands to the HTTP 422, the field name
shapes gives an array element, and padded or control-suffixed text in the id
and instant parsers.
"""

import pytest

from archeus.core.application import lifecycle
from archeus.core.domain import ids, instants, shapes


def test_the_422_for_an_ending_trigger_does_not_report_the_pseudo_state():
    e = lifecycle.IllegalTrigger('device', 'PAIRING', 'code_expired')
    assert e.to is None


def test_a_top_level_array_refusal_names_no_none():
    with pytest.raises(shapes.Invalid) as e:
        shapes.validate(['x'], {'type': 'array', 'items': {'type': 'integer'}})
    assert 'None' not in str(e.value)


def test_a_bool_element_is_refused_with_its_nested_path():
    with pytest.raises(shapes.Invalid) as e:
        shapes.validate({'a': [1, True]}, {'type': 'object', 'properties': {
            'a': {'type': 'array', 'items': {'type': 'integer'}}}})
    assert e.value.field == 'a[1]'


@pytest.mark.parametrize('suffix', ['\x00', '\n', ' ', '​'], ids=['nul', 'lf', 'space', 'zwsp'])
def test_an_id_with_a_padding_or_control_suffix_is_refused(suffix):
    valid = ids.new_id('user', at_ms=1_700_000_000_000, entropy=12345)
    assert ids.is_id(valid, 'user')
    assert not ids.is_id(valid + suffix, 'user')
    assert ids.kind_of(valid + suffix) is None


@pytest.mark.parametrize('text', [
    ' 2026-11-15T10:00:00Z', '2026-11-15T10:00:00Z ', '2026-11-15T10:00:00Z\x00',
    '2026-11-15T10:00:00Z\n'], ids=['lead-space', 'trail-space', 'nul', 'lf'])
def test_padded_or_nul_text_is_no_instant(text):
    assert instants.instant(text) is None
