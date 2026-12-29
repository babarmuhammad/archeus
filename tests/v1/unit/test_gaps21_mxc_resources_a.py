"""T-1683: round-24 gap probes for `archeus/node/mxc_resources.py`, synthetic facts only.

  1 a grant that nothing requested or applied, but the host observed, is reported under both
    of its differences, in one exact list
  2 an effective-policy refusal names every difference it found, in order
  3 an execution whose observation is missing still counts toward reuse detection

Already pinned elsewhere and not repeated: control characters in text (test_mxc_resources.py
test_invalid_execution_id_refuses), malformed grant entries and bare mappings
(test_gaps2_node_mxc_resources.py, test_gaps8_mxc_resources.py), duplicate grants, deny access,
capability SID sorting and dedupe (test_pins_node_mxc_resources.py), reuse with an observed pair
(test_mxc_resources.py test_reusing_an_execution_id_for_another_process_fails_closed).
"""

import pytest

from archeus.node import mxc_resources as resources

SID = 'S-1-15-3-1'
OWNER = 'S-1-15-2-999999'
BACKEND = 'processcontainer'
TIER = 'base-container'


def grants(*pairs):
    return [{'resource': resource, 'access': access} for resource, access in pairs]


def planned(*pairs):
    return {'backend': BACKEND, 'tier': TIER, 'grants': grants(*pairs)}


def observed(pid=41, create_time=900, *, backend=BACKEND, tier=TIER, effective=(), sids=(SID,)):
    return {'pid': pid, 'create_time': create_time, 'backend': backend, 'tier': tier,
            'effective_grants': grants(*effective), 'workload_identity': OWNER,
            'capability_sids': list(sids)}


PAIRS = (('toolchain', 'ro'), ('workspace', 'rw'))


def test_a_grant_nothing_requested_or_applied_is_reported_under_both_differences():
    rec = resources.build_record(
        execution_id='exec-1', pid=41, create_time=900, planned=planned(*PAIRS),
        applied=grants(*PAIRS),
        observed=observed(effective=PAIRS + (('stray', 'rw'),)))
    assert resources.observed_matches_requested(rec) == [
        'grant stray observed, never requested',
        'grant stray observed, not applied by Core',
    ]


def test_an_effective_policy_refusal_names_every_difference_in_order():
    rec = resources.build_record(
        execution_id='exec-1', pid=41, create_time=900, planned=planned(*PAIRS),
        applied=grants(*PAIRS),
        observed=observed(backend='other', tier='lite', effective=PAIRS))
    with pytest.raises(resources.ResourceRecordError) as exc:
        resources.effective_policy(rec)
    assert str(exc.value) == (
        'effective policy differs from the requested policy: '
        'backend observed other, requested processcontainer; '
        'tier observed lite, requested base-container')


def test_an_unobserved_record_still_counts_toward_reuse_of_its_execution_id():
    unobserved = resources.build_record(
        execution_id='exec-1', pid=41, create_time=900, planned=planned(*PAIRS),
        applied=grants(*PAIRS))
    reused = resources.build_record(
        execution_id='exec-1', pid=42, create_time=900, planned=planned(*PAIRS),
        applied=grants(*PAIRS), observed=observed(pid=42, create_time=900, effective=PAIRS))
    assert resources.separation_problems([unobserved, reused]) == [
        'execution exec-1: observation missing, separation unverified',
        'execution exec-1: execution id reused by another process',
    ]
