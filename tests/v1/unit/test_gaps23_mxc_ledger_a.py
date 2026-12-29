"""Gap probes for archeus/node/mxc_ledger.py (T-1727).

Probes the name and generation guards, the fail-closed reconcile reading, the
quarantine record's reason and digest checks, and a record with an extra field.
A damaged or unreadable journal must never read as clean. Journals live in
tmp_path; no process is read, created or killed (the reader callables are fakes).
"""

import os

import pytest

from archeus.node import mxc_ledger as L

EXEC = 'exec1'
DIGEST = '0' * 64


def _intent(ledger, execution_id=EXEC):
    return ledger.append(execution_id, 'intent', requested_policy_digest=DIGEST,
                         planned=[], applied=[], observed={})


def _journal_path(root, execution_id=EXEC):
    return os.path.join(str(root), execution_id + '.jsonl')


@pytest.mark.parametrize('process_seq', [0, -1, True, '1'])
def test_journal_name_refuses_a_process_generation_that_is_not_a_positive_int(process_seq):
    with pytest.raises(ValueError, match='invalid process generation'):
        L.journal_name(EXEC, process_seq)


@pytest.mark.parametrize('key', ['a-b', 'verify_x', ''])
def test_journal_name_refuses_a_key_that_is_not_a_plain_execution_key(key):
    with pytest.raises(ValueError, match='invalid execution key'):
        L.journal_name(key, 1)


def test_reconcile_treats_a_non_positive_process_observation_as_unverified(tmp_path):
    ledger = L.Ledger(tmp_path)

    class Child:
        pid, create_time = 5, 50

    ledger.create(EXEC, {'v': 1}, lambda: (Child(), {'applied': [], 'observed': {},
                                                   'owned': []}), lambda child: None)
    assert L.reconcile(ledger.journals(), lambda pid: 0, lambda e, o: True) == {
        EXEC: L.DEAD_UNVERIFIED}
    assert L.reconcile(ledger.journals(), lambda pid: 50, lambda e, o: True) == {
        EXEC: L.STILL_RUNNING}
    results = ledger.reconcile(lambda pid: 0, lambda e, o: True)
    assert results == {EXEC: L.DEAD_UNVERIFIED}
    records = L.read_records(ledger.journals()[EXEC], EXEC)[0]
    assert records[-1]['op'] == 'quarantine'
    assert records[-1]['reason'] == 'restart_unverified'


def test_a_quarantine_with_no_reason_is_refused_and_writes_nothing(tmp_path):
    ledger = L.Ledger(tmp_path)
    _intent(ledger)
    path = _journal_path(tmp_path)
    before = open(path, 'rb').read()
    with pytest.raises(ValueError, match='invalid quarantine'):
        ledger.append(EXEC, 'quarantine', reason='')
    assert open(path, 'rb').read() == before


def test_an_intent_with_a_malformed_policy_digest_is_refused_before_it_is_written(tmp_path):
    ledger = L.Ledger(tmp_path)
    with pytest.raises(ValueError, match='invalid requested policy digest'):
        ledger.append(EXEC, 'intent', requested_policy_digest='XYZ', planned=[], applied=[],
                      observed={})
    assert L.read_records(ledger.journals()[EXEC], EXEC)[0] == []


def test_a_record_with_an_extra_field_is_damage_even_with_a_matching_checksum(tmp_path):
    record = {'execution_id': EXEC, 'op': 'intent', 'seq': 0, 'version': 1,
              'prev': L.GENESIS, 'requested_policy_digest': DIGEST, 'planned': [],
              'applied': [], 'observed': {}}
    records, invalid = L.read_records(L._line(record), EXEC)
    assert (len(records), invalid) == (1, False)
    records, invalid = L.read_records(L._line(dict(record, extra=1)), EXEC)
    assert (records, invalid) == ([], True)
