"""T-1623 · the uncovered probes of archeus/node/mxc_ledger.py lines 55-128.

Already asserted: the record field sets, the digest shape, the disposal and completion
type and order checks, the intent position and the ownership pid and create_time types
(test_gaps_node_mxc_ledger.py:145-177, 279-297, 343-349; test_mxc_ledger_gaps.py:143-146,
test_mxc_ledger_gaps.py:189-191 for a quarantine read first), the trailing newline, the
envelope framing, the foreign execution id and the anchor (test_mxc_ledger_gaps.py,
test_mxc_ledger_tamper.py:186-208, test_gaps15_node_mxc_ledger_a.py). This file writes the
version chain fields, the unversioned-after-versioned refusal, the ownership digest and
container types, and a sequence gap that stops the read.
"""

import pytest

from archeus.node import mxc_ledger as ledger

DIGEST = 'a' * 64


def intent(seq=0):
    return {'execution_id': 'e1', 'op': 'intent', 'seq': seq,
            'requested_policy_digest': DIGEST, 'planned': [], 'applied': [], 'observed': {}}


def owner(seq):
    return {'execution_id': 'e1', 'op': 'ownership', 'seq': seq, 'pid': 41,
            'create_time': 900, 'requested_policy_digest': DIGEST, 'applied': [],
            'observed': {}, 'owned': []}


def versioned(record, previous):
    return dict(record, version=ledger.FORMAT_VERSION, prev=ledger._prev(previous))


@pytest.mark.parametrize('version', [True, '1', 2], ids=str)
def test_a_version_that_is_not_int_one_is_an_invalid_chain(version):
    first = intent()
    row = dict(owner(1), version=version, prev=ledger._prev([first]))
    with pytest.raises(ValueError, match='invalid chain'):
        ledger._validate(row, [first])


def test_a_versioned_record_must_chain_to_the_hash_of_its_predecessor():
    first = versioned(intent(), [])
    ledger._validate(versioned(owner(1), [first]), [first])
    with pytest.raises(ValueError, match='invalid chain'):
        ledger._validate(dict(versioned(owner(1), [first]), prev='0' * 64), [first])


def test_an_unversioned_record_after_a_versioned_one_is_refused():
    first = versioned(intent(), [])
    with pytest.raises(ValueError, match='unversioned record after versioned'):
        ledger._validate(owner(1), [first])


@pytest.mark.parametrize('change', [{'requested_policy_digest': 'b' * 64}, {'observed': []},
                                    {'applied': {}}, {'owned': None}], ids=str)
def test_an_ownership_must_match_the_intent_digest_and_have_its_container_types(change):
    with pytest.raises(ValueError, match='invalid ownership'):
        ledger._validate(dict(owner(1), **change), [intent()])


def test_a_seq_gap_stops_the_read_and_nothing_after_it_is_appended():
    data = ledger._line(intent(0)) + ledger._line(owner(2)) + ledger._line(owner(2))
    assert ledger.read_records(data, 'e1') == ([intent(0)], True)
