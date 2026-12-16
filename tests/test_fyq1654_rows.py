"""fyq1654: node security rows (triage-qwen-T-9548-9622-tail 9563-4, 9563-6; owner Q371).

Ledger anchors use tmp_path only.
"""

import json
import os

import pytest

from archeus.node import mxc_ledger, mxc_pins

DIGEST = 'a' * 64


def _write_three(ledger, eid):
    ledger.append(eid, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(eid, 'ownership', pid=4242, create_time=99, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    ledger.append(eid, 'disposal', verified_absent=True)


@pytest.fixture
def ledger(tmp_path):
    return mxc_ledger.Ledger(tmp_path / 'root')


def test_a_deleted_anchor_after_writes_is_a_failed_verdict(ledger):
    _write_three(ledger, 'alpha')
    os.remove(ledger._anchor_path('alpha'))
    assert ledger.journal('alpha') == b'invalid\n'


def test_a_deleted_anchor_does_not_let_a_rewritten_last_record_pass(ledger):
    _write_three(ledger, 'alpha')
    lines = open(ledger._path('alpha'), 'rb').read().splitlines(keepends=True)
    record = json.loads(lines[2])['record']
    record['verified_absent'] = False
    forged = b''.join(lines[:2]) + mxc_ledger._line(record)
    with open(ledger._path('alpha'), 'wb') as stream:
        stream.write(forged)
    os.remove(ledger._anchor_path('alpha'))
    assert ledger.journal('alpha') == b'invalid\n'
    assert mxc_ledger.read_records(ledger.journal('alpha'), 'alpha')[1] is True


def test_append_after_a_deleted_anchor_needs_quarantine(ledger):
    _write_three(ledger, 'alpha')
    os.remove(ledger._anchor_path('alpha'))
    with pytest.raises(ValueError, match='corrupt ledger requires quarantine'):
        ledger.complete('alpha', 0)


def test_a_first_run_with_no_write_is_not_invalid(ledger):
    assert ledger.journal('alpha') is None
    ledger.append('alpha', 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    assert ledger.journal('alpha') is not None
    assert ledger.journal('alpha') != b'invalid\n'


@pytest.mark.parametrize('name', ['nul', 'NUL.txt', 'bin/con.json', 'sdk.', 'bin/tool. ', 'a/aux'])
def test_pin_names_refuse_windows_devices_and_trailing_dot_or_space(name):
    assert mxc_pins.safe_name(name) is False
