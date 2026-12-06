"""T-3217: N2's journal append and results write must pin newline='\\n'.

Without it, text mode on Windows writes '\\r\\n', so the same verdict journals and
hashes differently per machine. Sibling checkers already pin it.
"""

import builtins
import json
import os

import pytest

from tools.pv20_mxc.native import common, n2_check as n2
from tools.pv20_mxc.native.common import StopRun
from tools.pv20_mxc.protocol import STAGES


def _drive_evidence(tmp_path, monkeypatch):
    assert STAGES['N2'].cases
    monkeypatch.setattr(common, '_username', lambda: 'zed_user')
    monkeypatch.setattr(common, '_machine_name', lambda: 'box-7')
    rec = n2._Rec('N2')
    rec.journal = str(tmp_path / 'j.jsonl')
    rec.record('revocation', 'PASS', 'ok')
    with pytest.raises(StopRun):
        rec.record('effective-policy', 'FAIL', 'owner zed_user on box-7 S-1-5-21-1-2-3')
    assert n2.write_results(str(tmp_path), {'case': 'revocation', 'status': 'PASS'}) is True


def test_every_evidence_write_states_the_newline_it_will_use(tmp_path, monkeypatch):
    real_open = builtins.open
    seen = []

    def spy(file, mode='r', *a, **kw):
        if any(c in mode for c in 'wax'):
            seen.append((str(file), mode, dict(kw)))
        return real_open(file, mode, *a, **kw)

    monkeypatch.setattr(n2, 'open', spy, raising=False)
    _drive_evidence(tmp_path, monkeypatch)
    assert {os.path.basename(call[0]) for call in seen} == {'j.jsonl', n2.RESULTS}
    assert all(call[2].get('newline') == '\n' for call in seen), \
        'every appending or creating evidence write must state newline=\'\\n\' -- got %r' % (seen,)


def test_the_journal_and_the_results_file_hold_exactly_one_line_ending_per_record(tmp_path, monkeypatch):
    _drive_evidence(tmp_path, monkeypatch)
    journal = (tmp_path / 'j.jsonl').read_bytes()
    assert b'\r' not in journal
    lines = journal.split(b'\n')
    assert lines[-1] == b'' and len(lines) == 3
    for line in lines[:2]:
        json.loads(line.decode('utf-8'))
    results = (tmp_path / n2.RESULTS).read_bytes()
    assert b'\r' not in results
    assert results.endswith(b'\n')
    json.loads(results.decode('utf-8'))
