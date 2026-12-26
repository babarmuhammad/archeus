"""fyq843 (T-2390 review 1), OWNER pin: a quarantine whose ledger append fails is never written
to the ledger, because the record is marked first and the next pass sees it as unchanged.
Fixing it (ledger first, or a pending flag) breaks test_pv20_isolation.py
TestPersistenceFaults::test_one_executions_failed_release_does_not_stop_the_next, which pins the
record as 'quarantined' after a lost ledger line. Owner must choose the order."""

import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from archeus.node import isolation


@pytest.mark.xfail(strict=True, reason='OWNER: quarantine marks the record before the ledger append; '
                   'a busy ledger loses the entry (see test_pv20_isolation.py:3627)')
def test_a_failed_ledger_append_is_retried_on_the_next_quarantine(monkeypatch):
    appended = []
    calls = []

    def ledger(line):
        calls.append(line)
        if len(calls) == 1:
            raise OSError('the isolation record is busy')
        appended.append(line)

    monkeypatch.setattr(isolation, '_append_ledger', ledger)
    iso = isolation.Isolation.__new__(isolation.Isolation)
    iso._save = lambda rec: None
    iso._note = lambda line: None
    rec = SimpleNamespace(state='active', reason='', attempts=0, execution_id='exe_1',
                          sid='', planned=[], profile='p')
    with pytest.raises(OSError):
        iso.quarantine(rec, 'boom')
    iso.quarantine(rec, 'boom')
    assert len(appended) == 1
