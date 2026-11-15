"""Edge probes for archeus/node/mxc_ledger.py, mxc_outcome.py and mxc_verifier.py.

Pure calls with tmp_path. The verifier child gets a scripted launch and a thread, no
process, container, job or socket. Strict xfails name a source defect at file:line.
"""

import hashlib
import json
import os
import re

import pytest

from archeus.node import mxc_ledger as ledger
from archeus.node import mxc_outcome as outcome
from archeus.node import mxc_verifier

EID = 'e1'
POLICY = {'grant': 'workspace'}
NOW = 1000
MAX_AGE = 60
EXEC = 'exec-7'
NONCE = 'nonce-a'
DIGEST = 'a' * 64


class Child:
    def __init__(self, pid=4242, create_time=1700000000):
        self.pid, self.create_time = pid, create_time


def owned_journal(root, child=None):
    journal = ledger.Ledger(root)
    facts = {'applied': [], 'observed': {}, 'owned': []}
    journal.create(EID, POLICY, lambda: (child or Child(), facts), lambda c: None)
    return journal


def issued(**change):
    binding = {'execution_id': EXEC, 'nonce': NONCE, 'digest': DIGEST,
               'now': NOW, 'max_age': MAX_AGE}
    binding.update(change)
    return binding


def reported(**change):
    record = {'execution_id': EXEC, 'nonce': NONCE, 'payload_digest': DIGEST,
              'timestamp': NOW - 5, 'status': 'succeeded', 'workload_exit': 0}
    record.update(change)
    return record


def once(value):
    calls = []

    def read():
        calls.append(1)
        return value
    read.calls = calls
    return read


# ---- mxc_ledger ---------------------------------------------------------------------

def test_a_missing_root_is_created_and_holds_no_journal(tmp_path):
    root = tmp_path / 'made' / 'later'
    journal = ledger.Ledger(root)
    assert root.is_dir()
    assert journal.journals() == {}
    assert journal.reconcile(lambda pid: None, lambda eid, owner: True) == {}


@pytest.mark.parametrize('data', [b'', b'\n', b'  \n'], ids=['empty', 'blank', 'spaces'])
def test_an_empty_or_blank_journal_is_never_a_dead_clean_verdict(data):
    results = ledger.reconcile({EID: data}, lambda pid: None, lambda eid, owner: True)
    assert results == {EID: ledger.DEAD_UNVERIFIED}


@pytest.mark.parametrize('line', [b'[]\n', b'42\n', b'null\n', b'"record"\n', b'true\n',
                                  b'{}\n', b'{"record": 7}\n', b'{"record": []}\n'],
                         ids=['list', 'int', 'null', 'string', 'bool', 'empty-object',
                              'record-int', 'record-list'])
def test_non_dict_json_lines_are_damage(line):
    assert ledger.read_records(line, EID) == ([], True)


def test_a_non_bytes_journal_is_damage_and_never_records(tmp_path):
    assert ledger.read_records(None, EID) == ([], True)
    assert ledger.read_records(bytearray(b''), EID) == ([], True)


def test_an_unmodified_intent_line_reads_clean(tmp_path):
    journal = ledger.Ledger(tmp_path / 'j')
    journal.append(EID, 'intent', requested_policy_digest='a' * 64, planned=[], applied=[],
                   observed={})
    records, invalid = ledger.read_records(journal.journals()[EID], EID)
    assert invalid is False and [r['op'] for r in records] == ['intent']


@pytest.mark.parametrize('token', [b'NaN', b'Infinity', b'-Infinity'],
                         ids=['nan', 'inf', 'neg-inf'])
def test_a_non_finite_envelope_length_is_damage(tmp_path, token):
    journal = ledger.Ledger(tmp_path / 'j')
    journal.append(EID, 'intent', requested_policy_digest='a' * 64, planned=[], applied=[],
                   observed={})
    data = re.sub(rb'^\{"length":\d+', b'{"length":' + token, journal.journals()[EID], count=1)
    assert data != journal.journals()[EID]
    assert ledger.read_records(data, EID) == ([], True)


def test_huge_identities_compare_exactly_and_never_overflow(tmp_path):
    big = 10 ** 400
    data = owned_journal(tmp_path / 'j', Child(pid=big, create_time=big)).journals()[EID]
    assert ledger.reconcile({EID: data}, lambda pid: big, lambda e, o: True) \
        == {EID: ledger.STILL_RUNNING}
    assert ledger.reconcile({EID: data}, lambda pid: big + 1, lambda e, o: True) \
        == {EID: ledger.UNKNOWN_OWNER}
    assert ledger.reconcile({EID: data}, lambda pid: None, lambda e, o: True) \
        == {EID: ledger.DEAD_CLEAN}


@pytest.mark.parametrize('observed', [True, False, float('nan'), float('inf'), 7.0, '7'],
                         ids=['true', 'false', 'nan', 'inf', 'float', 'str'])
def test_a_process_observation_that_is_not_a_positive_int_is_unverified(tmp_path, observed):
    data = owned_journal(tmp_path / 'j').journals()[EID]
    results = ledger.reconcile({EID: data}, lambda pid: observed, lambda e, o: True)
    assert results == {EID: ledger.DEAD_UNVERIFIED}


@pytest.mark.parametrize('bad', ['a/b', '..', '.', 'a.b', 'a\n', 'a\x00', 'café', 'a\\b'],
                         ids=['slash', 'dotdot', 'dot', 'dotted', 'newline', 'nul', 'accent',
                              'backslash'])
def test_an_execution_id_outside_the_plain_set_writes_nothing(tmp_path, bad):
    journal = ledger.Ledger(tmp_path / 'ids')
    with pytest.raises(ValueError, match='invalid execution ID'):
        journal.append(bad, 'intent', requested_policy_digest='a' * 64, planned=[],
                       applied=[], observed={})
    assert os.listdir(journal.root) == []


def test_a_bad_verifier_key_error_never_carries_a_raw_control_character():
    with pytest.raises(ValueError) as caught:
        ledger.journal_name('verify/\x1b[2Jx.1', 1)
    assert '\x1b' not in str(caught.value)


def test_a_quarantine_reason_with_line_breaks_stays_one_physical_record(tmp_path):
    journal = owned_journal(tmp_path / 'j')
    reason = 'disposal_unverified\n{"forged":true}\x1b[31m'
    journal.append(EID, 'quarantine', reason=reason)
    data = journal.journals()[EID]
    assert len(data.splitlines()) == 3
    records, invalid = ledger.read_records(data, EID)
    assert invalid is False and records[-1]['reason'] == reason


def test_a_failed_anchor_write_leaves_no_temp_file_behind(tmp_path, monkeypatch):
    journal = ledger.Ledger(tmp_path / 'j')
    journal.append(EID, 'intent', requested_policy_digest='a' * 64, planned=[], applied=[],
                   observed={})

    def refuse(source, target):
        raise OSError('disk full')
    monkeypatch.setattr(os, 'replace', refuse)
    with pytest.raises(OSError, match='ledger anchor write failed'):
        journal.append(EID, 'ownership', pid=4242, create_time=1700000000,
                       requested_policy_digest='a' * 64, applied=[], observed={}, owned=[])
    monkeypatch.undo()
    assert not [name for name in os.listdir(journal.root) if name.endswith('.tmp')]


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/mxc_ledger.py:114 the envelope length is compared with != only, so a float "
    "5.0 equal to the payload length 5 is accepted as a frame"))
def test_a_float_envelope_length_is_damage_not_a_frame(tmp_path):
    journal = ledger.Ledger(tmp_path / 'j')
    journal.append(EID, 'intent', requested_policy_digest='a' * 64, planned=[], applied=[],
                   observed={})
    data = journal.journals()[EID]
    match = re.match(rb'\{"length":(\d+),', data)
    floated = b'{"length":%s.0,' % match.group(1) + data[match.end():]
    assert ledger.read_records(floated, EID) == ([], True)


# ---- mxc_outcome --------------------------------------------------------------------

def test_huge_integers_are_compared_exactly():
    big = 10 ** 400
    result = outcome.bind_outcome(0, once(reported(timestamp=big - 5)), issued(now=big))
    assert result.state == outcome.SUCCEEDED
    result = outcome.bind_outcome(0, once(reported(timestamp=1)), issued(now=big,
                                                                        max_age=big))
    assert result.state == outcome.SUCCEEDED
    result = outcome.bind_outcome(0, once(reported(timestamp=1)), issued(now=big))
    assert result.state == outcome.OUTCOME_FORGED


@pytest.mark.parametrize('change', [
    {'now': float('nan')}, {'now': float('inf')}, {'now': True},
    {'max_age': float('nan')}, {'max_age': float('inf')}, {'max_age': -1}, {'max_age': True},
], ids=['now-nan', 'now-inf', 'now-bool', 'max-nan', 'max-inf', 'max-negative', 'max-bool'])
def test_a_window_that_is_not_a_finite_non_negative_number_is_unverified(change):
    read = once(reported())
    result = outcome.bind_outcome(0, read, issued(**change))
    assert result.state == outcome.OUTCOME_UNVERIFIED
    assert result.workload_exit is None
    assert read.calls == [1]


@pytest.mark.parametrize('launcher, record, binding', [
    (0, reported(nonce='TOKEN\x1b[2J'), issued()),
    (0, reported(execution_id='TOKEN\x1b'), issued()),
    (0, reported(payload_digest='b' * 64), issued()),
    (0, reported(timestamp=NOW + 9999), issued()),
    (0, reported(status='TOKEN\x1b'), issued()),
    (0, 'TOKEN\x1b', issued()),
    ('TOKEN\x1b', reported(), issued()),
], ids=['nonce', 'execution', 'digest', 'future', 'status', 'string-report', 'launcher'])
def test_denial_reasons_are_fixed_text_that_never_echoes_the_report(launcher, record,
                                                                     binding):
    result = outcome.bind_outcome(launcher, once(record), binding)
    assert result.state != outcome.SUCCEEDED
    assert result.reason.isascii() and result.reason.isprintable()
    assert 'TOKEN' not in result.reason


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/mxc_outcome.py:64 `record['status'] not in _STATUS` raises TypeError for an "
    "unhashable status, and bind_outcome lets it escape instead of answering UNVERIFIED"))
@pytest.mark.parametrize('status', [['succeeded'], {'status': 'succeeded'}], ids=['list', 'dict'])
def test_an_unhashable_status_is_unverified_not_an_exception(status):
    result = outcome.bind_outcome(0, once(reported(status=status)), issued())
    assert result.state == outcome.OUTCOME_UNVERIFIED


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/mxc_outcome.py:124 `expected['now'] - record['timestamp']` raises OverflowError "
    "when a float meets a 10**400 int; the report is outside the window, so it is FORGED"))
@pytest.mark.parametrize('now, stamp', [(1000.0, 10 ** 400), (10 ** 400, 1000.0)],
                         ids=['float-clock', 'float-stamp'])
def test_a_huge_int_against_a_float_is_forged_not_an_exception(now, stamp):
    result = outcome.bind_outcome(0, once(reported(timestamp=stamp)), issued(now=now))
    assert result.state == outcome.OUTCOME_FORGED


# ---- mxc_verifier -------------------------------------------------------------------

class Launch:
    def __init__(self, result=7):
        self.result, self.process, self.stop_reason = result, self, None

    def attach(self, sink, stdin_reader):
        self.attached = (sink, stdin_reader)

    def cancel(self, *, reason):
        return {'reason': reason}

    def wait(self, cancelled=lambda: False):
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result


@pytest.fixture
def files(tmp_path):
    stdin, out = tmp_path / 'stdin', tmp_path / 'out.log'
    stdin.write_bytes(b'')
    out.write_bytes(b'')
    return str(stdin), str(out)


@pytest.mark.parametrize('exit_code', [-1, 255, 10 ** 400], ids=['negative', 'byte', 'huge'])
def test_a_non_zero_exit_is_passed_on_unchanged_and_never_normalised(files, exit_code):
    assert mxc_verifier.ConfinedChild(Launch(exit_code), 7, *files).wait(5) == exit_code


def test_an_unexpected_error_from_the_launch_is_raised_and_never_a_verdict(files):
    with pytest.raises(RuntimeError, match='boom'):
        mxc_verifier.ConfinedChild(Launch(RuntimeError('boom')), 7, *files).wait(5)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/mxc_verifier.py:78 wait returns the launch's exit verbatim; False and 0.0 "
    "equal 0, so evidence.py:98 reads them as a clean pass"))
@pytest.mark.parametrize('odd', [False, 0.0], ids=['false', 'float-zero'])
def test_an_odd_exit_shape_fails_closed_as_a_fault(files, odd):
    result = mxc_verifier.ConfinedChild(Launch(odd), 7, *files).wait(5)
    assert type(result) is int and result == 1


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/mxc_verifier.py:78 wait returns None after the drain has ended, though its "
    "contract says None only while the child runs; isolation.py:1568 then polls to the deadline"))
def test_a_drain_that_ended_without_an_exit_fails_closed_as_a_fault(files):
    result = mxc_verifier.ConfinedChild(Launch(None), 7, *files).wait(5)
    assert result == 1
