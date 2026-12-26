"""R52 domain edge probes (Qwen T-2213, third part): inputs outside the constructors for the
public functions of events.py, instants.py and application/public.py. Each refusal is in the
module's own ValueError family; a probe here passes when that holds.

Latent, not probed as failures (recorded in the report): instants.instant and ahead return None
for a bad stamp (a safe value); events.caused_by raises AttributeError for None (not on a request
path); public.system_value passes nan and inf through (event payloads refuse them, so none reaches
it today); the event payload size bound is the owner question on F2.
"""

import pytest

from archeus.core.domain import events, ids, instants


SUBJECT = {'kind': 'mission', 'id': ids.new_id('mission')}
ACTOR = {'kind': 'system', 'id': ids.new_id('principal')}


@pytest.mark.parametrize('payload', [5, [1, 2], 'text', float('nan'), float('inf')])
def test_an_event_payload_that_is_not_a_json_object_is_refused(payload):
    with pytest.raises(ValueError):
        events.new_event('mission.state_changed', SUBJECT, ACTOR, payload=payload,
                         workspace='ws_global')


@pytest.mark.parametrize('stamp', [None, 5, '', '2026-13-01T00:00:00Z', 'x' * 5000, '\x00',
                                   '2026-11-01T00:00:00\ud800'])
def test_a_bad_stamp_reads_as_no_instant_never_as_a_crash(stamp):
    assert instants.instant(stamp) is None


def test_a_naive_stamp_and_a_z_stamp_are_the_same_instant():
    assert instants.instant('2026-11-01T01:30:00') == instants.instant('2026-11-01T01:30:00Z')


@pytest.mark.parametrize('kind', ['', None, 5])
def test_an_event_subject_of_a_bad_kind_is_refused_by_the_envelope_check(kind):
    with pytest.raises(ValueError):
        events.new_event('mission.state_changed', {'kind': kind, 'id': SUBJECT['id']}, ACTOR,
                         workspace='ws_global')
