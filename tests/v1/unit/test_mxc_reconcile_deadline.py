import math
from types import SimpleNamespace

import pytest

from archeus.node import mxc_ledger as ledger


@pytest.fixture
def journal(tmp_path):
    return ledger.Ledger(tmp_path / 'ledger')


def create(journal):
    return journal.create('e1', {'request': 'only'},
                          lambda: (SimpleNamespace(pid=41, create_time=900),
                                   {'applied': [], 'observed': {}, 'owned': []}),
                          lambda child: None, planned=['requested-grant'])


def test_past_deadline_skips_the_process_reader_and_records_timed_out(journal):
    create(journal)
    journals = journal.journals()
    assert ledger.reconcile(journals, lambda pid: pytest.fail('polled'),
                            lambda *args: pytest.fail('resource read'),
                            deadline=-math.inf) == {'e1': 'timed_out'}


def test_past_deadline_quarantines_the_entry_on_restart(journal):
    create(journal)
    assert journal.reconcile(lambda pid: pytest.fail('polled'),
                             lambda *args: pytest.fail('resource read'),
                             deadline=-math.inf) == {'e1': 'timed_out'}
    result, invalid = ledger.read_records(journal.journals()['e1'], 'e1')
    assert not invalid
    assert result[-1]['op'] == 'quarantine'
    assert result[-1]['reason'] == 'restart_unverified'


def test_reader_that_takes_deadline_receives_it(journal):
    create(journal)
    got = []

    def process_reader(pid, deadline=None):
        got.append(('process', deadline))
        return None

    def resource_reader(execution_id, owner, deadline=None):
        got.append(('resource', deadline))
        return True

    assert ledger.reconcile(journal.journals(), process_reader, resource_reader,
                            deadline=math.inf) == {'e1': ledger.DEAD_CLEAN}
    assert got == [('process', math.inf), ('resource', math.inf)]


def test_legacy_readers_without_deadline_parameter_still_work(journal):
    create(journal)
    assert ledger.reconcile(journal.journals(), lambda pid: None, lambda eid, owner: True,
                            deadline=math.inf) == {'e1': ledger.DEAD_CLEAN}


def test_no_deadline_calls_readers_without_the_argument(journal):
    create(journal)
    seen = []

    def process_reader(pid, deadline='unset'):
        seen.append(deadline)
        return None

    assert ledger.reconcile(journal.journals(), process_reader,
                            lambda eid, owner: True) == {'e1': ledger.DEAD_CLEAN}
    assert seen == ['unset']
