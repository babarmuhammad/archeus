"""archeus/node/mxc_ledger.py (journal chain, anchor, transitions, reconcile),
archeus/node/mxc_pins.py (pins file shape, digest, hex and name rules) and
archeus/node/mxc_outcome.py (launcher exit binding and the workload's own report).
Journals live under pytest's tmp_path; the pins file is replaced by a temporary copy
with its digest set to that copy's content. A strict xfail marks a real defect."""

import json

import pytest

from archeus.node import mxc_ledger, mxc_outcome, mxc_pins

EID = 'exe_1'
DIGEST = 'a' * 64


def _journal(eid, specs):
    """A journal written line by line the way Ledger.append writes it."""
    recs, data = [], b''
    for op, fields in specs:
        rec = dict(fields, execution_id=eid, op=op, seq=len(recs), version=1,
                   prev=mxc_ledger._prev(recs))
        data += mxc_ledger._line(rec)
        recs.append(rec)
    return data


INTENT = ('intent', dict(requested_policy_digest=DIGEST, planned=[], applied=[], observed={}))
OWNER = ('ownership', dict(pid=7, create_time=100, requested_policy_digest=DIGEST, applied=[],
                           observed={}, owned=[]))
DISPOSAL = ('disposal', dict(verified_absent=True))
COMPLETION = ('completion', dict(outcome=0))


def _line_of(rec):
    return mxc_ledger._line(rec)


# ── ledger: the chain ──


def test_a_clean_chain_reads_whole_and_is_not_invalid():
    records, invalid = mxc_ledger.read_records(
        _journal(EID, [INTENT, OWNER, DISPOSAL, COMPLETION]), EID)
    assert invalid is False and [r['op'] for r in records] == [
        'intent', 'ownership', 'disposal', 'completion']


def test_a_repeated_line_is_refused_by_its_sequence():
    line = _journal(EID, [INTENT])
    assert mxc_ledger.read_records(line + line, EID)[1] is True


def test_an_out_of_order_disposal_before_ownership_is_refused():
    assert mxc_ledger.read_records(_journal(EID, [INTENT, DISPOSAL]), EID)[1] is True


def test_an_ownership_whose_pid_is_a_bool_is_refused():
    bad = ('ownership', dict(OWNER[1], pid=True))
    assert mxc_ledger.read_records(_journal(EID, [INTENT, bad]), EID)[1] is True


def test_an_ownership_with_a_zero_creation_time_is_refused():
    bad = ('ownership', dict(OWNER[1], create_time=0))
    assert mxc_ledger.read_records(_journal(EID, [INTENT, bad]), EID)[1] is True


def test_a_completion_whose_outcome_is_a_bool_is_refused():
    bad = ('completion', dict(outcome=False))
    assert mxc_ledger.read_records(_journal(EID, [INTENT, OWNER, DISPOSAL, bad]), EID)[1] is True


def test_an_unknown_op_is_refused():
    bad = ('nuke', dict())
    assert mxc_ledger.read_records(_journal(EID, [INTENT, bad]), EID)[1] is True


def test_a_record_with_an_extra_field_is_refused():
    bad = ('disposal', dict(verified_absent=True, extra='x'))
    assert mxc_ledger.read_records(_journal(EID, [INTENT, OWNER, bad]), EID)[1] is True


def test_a_record_without_its_sequence_number_is_refused():
    rec = {'execution_id': EID, 'op': 'intent', 'version': 1, 'prev': '0' * 64,
           'requested_policy_digest': DIGEST, 'planned': [], 'applied': [], 'observed': {}}
    assert mxc_ledger.read_records(_line_of(rec), EID)[1] is True


def test_an_envelope_whose_declared_length_is_wrong_is_refused():
    line = json.loads(_journal(EID, [INTENT]))
    line['length'] += 1
    assert mxc_ledger.read_records((json.dumps(line) + '\n').encode(), EID)[1] is True


def test_a_nan_inside_a_record_is_refused_and_never_read_as_a_number():
    raw = b'{"length":1,"record":{"x":NaN},"sha256":"00"}\n'
    assert mxc_ledger.read_records(raw, EID) == ([], True)


# ── ledger: the anchor and the files ──


def test_a_journal_cut_back_against_its_anchor_is_reported_invalid(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append(EID, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(EID, 'ownership', pid=7, create_time=100, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    path = tmp_path / (EID + '.jsonl')
    first = path.read_bytes().split(b'\n', 1)[0] + b'\n'
    path.write_bytes(first)
    assert ledger.journals()[EID] == b'invalid\n'


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/mxc_ledger.py:207 _anchored "
                   "returns the raw bytes when the anchored read and the plain read both fail, "
                   "so a corrupt journal with an anchor reaches the reader unmarked")
def test_a_corrupt_journal_with_an_anchor_is_reported_invalid(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append(EID, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    with open(tmp_path / (EID + '.jsonl'), 'ab') as stream:
        stream.write(b'this is not a record\n')
    assert ledger.journals()[EID] == b'invalid\n'


def test_an_append_out_of_order_is_refused_before_anything_is_written(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    with pytest.raises(ValueError, match='intent required'):
        ledger.append(EID, 'ownership', pid=7, create_time=100, requested_policy_digest=DIGEST,
                      applied=[], observed={}, owned=[])
    assert not (tmp_path / (EID + '.jsonl')).exists()


def test_a_journal_name_differing_only_by_case_is_refused(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append('Exe_1', 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    with pytest.raises(ValueError, match='collides'):
        ledger.append('exe_1', 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                      observed={})


def test_reconcile_a_recorded_pid_now_holding_another_creation_time_is_unknown_owner(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append(EID, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(EID, 'ownership', pid=7, create_time=100, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    got = mxc_ledger.reconcile(ledger.journals(), lambda pid: 999, lambda e, o: None)
    assert got == {EID: mxc_ledger.UNKNOWN_OWNER}


def test_reconcile_a_missing_process_is_clean_only_with_proof_of_its_resources(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append(EID, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(EID, 'ownership', pid=7, create_time=100, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    gone = lambda pid: None
    assert mxc_ledger.reconcile(ledger.journals(), gone, lambda e, o: True) == {
        EID: mxc_ledger.DEAD_CLEAN}
    assert mxc_ledger.reconcile(ledger.journals(), gone, lambda e, o: None) == {
        EID: mxc_ledger.DEAD_UNVERIFIED}


def test_reconcile_a_process_reader_answering_a_bool_is_unverified(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    ledger.append(EID, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(EID, 'ownership', pid=7, create_time=100, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    got = mxc_ledger.reconcile(ledger.journals(), lambda pid: True, lambda e, o: None)
    assert got == {EID: mxc_ledger.DEAD_UNVERIFIED}


# ── pins ──


def _pins_doc(**over):
    doc = {'pins_version': 1,
           'mxc_sdk': {'version': 'UNSET', 'files': {'package.json': 'UNSET'}},
           'policy_schema': {'path': 'UNSET'},
           'claude_code': {'version': 'UNSET', 'files': {'claude.exe': 'UNSET'}}}
    doc.update(over)
    return doc


def _use_pins(monkeypatch, tmp_path, text):
    path = tmp_path / 'mxc_pins.json'
    path.write_bytes(text)
    monkeypatch.setattr(mxc_pins, 'PINS_FILE', str(path))
    monkeypatch.setattr(mxc_pins, 'PINS_DIGEST', mxc_pins.digest(json.loads(text)))


def test_a_pins_file_that_is_not_json_is_refused(monkeypatch, tmp_path):
    path = tmp_path / 'mxc_pins.json'
    path.write_bytes(b'{"pins_version": 1,')
    monkeypatch.setattr(mxc_pins, 'PINS_FILE', str(path))
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.load()


def test_a_pins_file_that_is_not_the_reviewed_one_is_refused(tmp_path, monkeypatch):
    path = tmp_path / 'mxc_pins.json'
    path.write_bytes(json.dumps(_pins_doc()).encode())
    monkeypatch.setattr(mxc_pins, 'PINS_FILE', str(path))
    with pytest.raises(mxc_pins.PinError, match='not the reviewed one'):
        mxc_pins.load()


def test_a_pins_version_that_is_a_bool_is_an_unknown_shape(monkeypatch, tmp_path):
    _use_pins(monkeypatch, tmp_path, json.dumps(_pins_doc(pins_version=True)).encode())
    with pytest.raises(mxc_pins.PinError, match='unknown shape'):
        mxc_pins.load()


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/mxc_pins.py:61 json.loads keeps "
                   "the last of two equal keys, so a file whose first value is wrong is "
                   "accepted when the parsed content still matches the reviewed digest")
def test_a_pins_file_with_a_duplicate_key_is_refused(monkeypatch, tmp_path):
    text = ('{"pins_version": 2, "pins_version": 1, "mxc_sdk": {"version": "UNSET", '
            '"files": {"package.json": "UNSET"}}, "policy_schema": {"path": "UNSET"}, '
            '"claude_code": {"version": "UNSET", "files": {"claude.exe": "UNSET"}}}').encode()
    _use_pins(monkeypatch, tmp_path, text)
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.load()


def test_a_required_file_that_is_unset_is_refused_by_check_files():
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.check_files({'package.json': 'UNSET'}, ('package.json',))


def test_an_uppercase_or_short_hash_is_refused_by_check_files():
    for bad in ('A' * 64, 'a' * 63, 'g' * 64):
        with pytest.raises(mxc_pins.PinError):
            mxc_pins.check_files({'x.dll': bad}, ())


@pytest.mark.parametrize('rel', ['../x', 'a\\b', 'C:x', 'a\nb', '', 'a//b', 'a/./b'],
                         ids=['dotdot', 'backslash', 'drive', 'newline', 'empty', 'double-slash',
                              'dot'])
def test_a_pinned_name_that_is_not_safe_is_refused(rel):
    assert mxc_pins.safe_name(rel) is False
    with pytest.raises(mxc_pins.PinError):
        mxc_pins.check_files({rel: 'a' * 64}, ())


# ── outcome: the launcher exit and the workload's own report ──


def _rec(**over):
    rec = dict(execution_id='exe_1', nonce='n1', payload_digest=DIGEST, timestamp=100.0,
               status='succeeded', workload_exit=0)
    rec.update(over)
    return rec


def _want(**over):
    want = dict(execution_id='exe_1', nonce='n1', digest=DIGEST, now=100.0, max_age=60)
    want.update(over)
    return want


def test_an_outcome_exactly_at_the_age_limit_is_bound_and_one_past_it_is_forged():
    at = mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=40.0), _want())
    assert at.state == mxc_outcome.SUCCEEDED
    past = mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=39.999), _want())
    assert past.state == mxc_outcome.OUTCOME_FORGED


def test_an_outcome_stamped_in_the_future_is_forged():
    got = mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=101.0), _want())
    assert got.state == mxc_outcome.OUTCOME_FORGED


def test_a_succeeded_outcome_with_a_nonzero_exit_is_malformed():
    got = mxc_outcome.bind_outcome(0, lambda: _rec(workload_exit=1), _want())
    assert got.state == mxc_outcome.OUTCOME_UNVERIFIED


def test_a_nothing_reported_is_missing_and_an_empty_report_is_not_missing():
    assert mxc_outcome.bind_outcome(0, lambda: None, _want()).state == mxc_outcome.OUTCOME_MISSING
    for empty in ({}, '', 0):
        got = mxc_outcome.bind_outcome(0, lambda e=empty: e, _want())
        assert got.state == mxc_outcome.OUTCOME_UNVERIFIED


def test_a_bool_workload_exit_or_bool_timestamp_is_malformed():
    assert mxc_outcome.bind_outcome(0, lambda: _rec(workload_exit=False),
                                    _want()).state == mxc_outcome.OUTCOME_UNVERIFIED
    assert mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=True),
                                    _want()).state == mxc_outcome.OUTCOME_UNVERIFIED


def test_a_launcher_that_did_not_exit_cleanly_is_never_asked_for_the_outcome():
    asked = []
    got = mxc_outcome.bind_outcome(3, lambda: asked.append(1) or _rec(), _want())
    assert got.state == mxc_outcome.LAUNCHER_FAILED and asked == []


def test_a_reader_that_raises_is_unverified_not_missing():
    def boom():
        raise OSError('disk gone')
    assert mxc_outcome.bind_outcome(0, boom, _want()).state == mxc_outcome.OUTCOME_UNVERIFIED


def test_an_absurdly_large_timestamp_is_forged_and_does_not_raise():
    got = mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=10 ** 400), _want())
    assert got.state == mxc_outcome.OUTCOME_FORGED


def test_a_float_timestamp_against_a_huge_clock_is_forged_not_a_crash():
    got = mxc_outcome.bind_outcome(0, lambda: _rec(timestamp=1.0),
                                   _want(now=10 ** 400))
    assert got.state == mxc_outcome.OUTCOME_FORGED
