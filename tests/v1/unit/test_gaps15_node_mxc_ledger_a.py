"""T-1515: the uncovered branches of `archeus/node/mxc_ledger.py` 184-260 (the journal anchor's
rollback check, its validation, and the journals() fallback), at tip d90db18a.

Ranked, each name is the branch its assertion catches:

  1 `_anchored` 202-206                 a journal truncated by its last record is refused by its anchor
  2 `_anchored` 204-205                 a journal that matches its anchor is returned unchanged
  3 `_anchored` 202-206                 a self-consistent journal whose last record changed is refused
  4 `_anchored` 206                     an internally corrupt journal is passed on raw (plain pin)
  5 `_anchor` 196-199                   a zero count and a bool count are refused
  6 `_anchor` 197-198                   a non-64-lowercase-hex digest is refused, a valid one passes
  7 `_anchor` 192-193                   no anchor file means the journal is judged on its own lines
  8 `_anchor` 195, `journals` 215-217   an empty anchor makes that journal invalid, others keep bytes
  9 `_anchor` 195-196, `append` 235-236 an anchor missing 'sha256' raises KeyError (plain pin)
 10 `journals` 213-217                   an anchor that cannot be read makes that journal invalid only

Closest existing tests, for comparison only: tests/v1/unit/test_mxc_ledger_gaps.py,
tests/v1/unit/test_gaps_node_mxc_ledger.py and tests/v1/unit/test_pins_node_mxc_ledger.py (read_records
and append, not _anchor or _anchored).

Ledgers live under tmp_path only.
"""

import hashlib
import json
import os

import pytest

from archeus.node import mxc_ledger

DIGEST = 'a' * 64


def journal(ledger, eid):
    ledger.append(eid, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(eid, 'ownership', pid=4242, create_time=99, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    ledger.append(eid, 'disposal', verified_absent=True)
    return open(ledger._path(eid), 'rb').read()


def set_anchor(ledger, eid, value):
    with open(ledger._anchor_path(eid), 'wb') as stream:
        stream.write(value if isinstance(value, bytes) else json.dumps(value).encode())


@pytest.fixture
def ledger(tmp_path):
    return mxc_ledger.Ledger(tmp_path / 'root')


def test_a_journal_truncated_by_its_last_record_is_refused_by_its_anchor(ledger):
    data = journal(ledger, 'alpha')
    lines = data.splitlines(keepends=True)
    assert ledger._anchor('alpha') == (3, hashlib.sha256(lines[2]).hexdigest())
    truncated = b''.join(lines[:2])
    assert mxc_ledger.read_records(truncated, 'alpha')[1] is False
    assert ledger._anchored('alpha', truncated) == b'invalid\n'


def test_a_journal_that_matches_its_anchor_is_returned_unchanged(ledger):
    data = journal(ledger, 'alpha')
    assert ledger._anchored('alpha', data) == data


def test_a_self_consistent_journal_whose_last_record_changed_is_refused(ledger):
    journal_intent_ownership = _intent_and_ownership(ledger, 'alpha')
    lines = journal_intent_ownership.splitlines(keepends=True)
    record = json.loads(lines[1])['record']
    record['pid'] = 4343
    edited = lines[0] + mxc_ledger._line(record)
    assert mxc_ledger.read_records(edited, 'alpha')[1] is False
    assert ledger._anchored('alpha', edited) == b'invalid\n'


def test_an_internally_corrupt_journal_is_passed_on_raw_and_the_reader_marks_it_invalid(ledger):
    original = _intent_and_ownership(ledger, 'alpha')
    corrupt = original.splitlines(keepends=True)[0] + b'{corrupt\n'
    assert ledger._anchored('alpha', corrupt) == corrupt


def _intent_and_ownership(ledger, eid):
    ledger.append(eid, 'intent', requested_policy_digest=DIGEST, planned=[], applied=[],
                  observed={})
    ledger.append(eid, 'ownership', pid=4242, create_time=99, requested_policy_digest=DIGEST,
                  applied=[], observed={}, owned=[])
    return open(ledger._path(eid), 'rb').read()


@pytest.mark.parametrize('count', [0, True])
def test_an_anchor_count_that_is_not_a_positive_int_is_refused(ledger, count):
    set_anchor(ledger, 'alpha', {'records': count, 'sha256': DIGEST})
    with pytest.raises(ValueError, match='invalid ledger anchor'):
        ledger._anchor('alpha')


@pytest.mark.parametrize('digest, accepted', [
    ('A' * 64, False), ('a' * 63, False), ('a' * 64, True)])
def test_only_a_64_char_lowercase_hex_digest_is_accepted(ledger, digest, accepted):
    set_anchor(ledger, 'alpha', {'records': 1, 'sha256': digest})
    if accepted:
        assert ledger._anchor('alpha') == (1, digest)
    else:
        with pytest.raises(ValueError, match='invalid ledger anchor'):
            ledger._anchor('alpha')


def test_no_anchor_file_with_lines_is_a_failed_verdict(ledger):
    assert ledger._anchor('gamma') is None
    assert ledger._anchored('gamma', b'whatever') == b'invalid\n'
    assert ledger._anchored('gamma', b'') == b''


def test_an_empty_anchor_makes_only_its_own_journal_invalid(ledger):
    journal(ledger, 'alpha')
    beta = journal(ledger, 'beta')
    set_anchor(ledger, 'alpha', b'')
    result = ledger.journals()
    assert result['alpha'] == b'invalid\n'
    assert result['beta'] == beta


def test_an_anchor_missing_its_digest_raises_key_error_on_append(ledger):
    journal(ledger, 'alpha')
    set_anchor(ledger, 'alpha', {'records': 1})
    with pytest.raises(KeyError):
        ledger.append('alpha', 'ownership', pid=1, create_time=1,
                      requested_policy_digest=DIGEST, applied=[], observed={}, owned=[])


def test_an_anchor_that_cannot_be_read_makes_only_its_journal_invalid(ledger):
    journal(ledger, 'alpha')
    beta = journal(ledger, 'beta')
    os.remove(ledger._anchor_path('alpha'))
    os.mkdir(ledger._anchor_path('alpha'))
    result = ledger.journals()
    assert result['alpha'] == b'invalid\n'
    assert result['beta'] == beta
