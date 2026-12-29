from types import SimpleNamespace

import pytest

from archeus.node import mxc_ledger as ledger


def create(journal, execution_id):
    return journal.create(execution_id, {'request': 'only'},
                          lambda: (SimpleNamespace(pid=41, create_time=900),
                                   {'applied': [], 'observed': {}, 'owned': []}),
                          lambda child: None, planned=['requested-grant'])


def test_reconcile_quarantines_every_journal_then_raises_first_failure(tmp_path, monkeypatch):
    journal = ledger.Ledger(tmp_path / 'ledger')
    create(journal, 'e1')
    create(journal, 'e2')
    original = journal.append
    failed = []

    def append(execution_id, op, **facts):
        if op == 'quarantine' and not failed:
            failed.append(execution_id)
            raise OSError('quarantine disk failed')
        return original(execution_id, op, **facts)

    monkeypatch.setattr(journal, 'append', append)
    with pytest.raises(OSError, match='quarantine disk failed'):
        journal.reconcile(lambda pid: None, lambda *args: False)

    assert len(failed) == 1
    other = 'e2' if failed[0] == 'e1' else 'e1'
    records, _ = ledger.read_records(journal.journals()[other], other)
    assert [r['op'] for r in records][-1] == 'quarantine'
