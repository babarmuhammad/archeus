"""R52 hunt probe for archeus/infra/eventlog/consumers.py deliver and outbox.decode (Codex
hunt-api finding 2): a stored payload nested past the JSON decoder's recursion limit raises
RecursionError, which deliver's `except ValueError` does not catch. The readable rows before
it are then never handed to the handler, against the owner answer for poison rows (r51:
deliver every readable row before the poison row, then halt at it and report).
Real Database under ARCHEUS_HOME, as in test_gaps27_infra_eventlog_b.py."""

import pytest

from archeus.core.application import commands
from archeus.core.domain import ids
from archeus.core.domain.values import Ref
from archeus.infra.db import Database
from archeus.infra.eventlog import consumers

NESTED = '{"a":' * 100000 + '1' + '}' * 100000


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def new_mission(db):
    actor = Ref('user_device', ids.new_id('principal'))

    def make(title='M'):
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': title, 'objective': 'o'})
    return make


def _seqs(db):
    with db.read() as r:
        return [x[0] for x in r.execute('SELECT seq FROM events ORDER BY seq')]


def _cursor(db, name):
    with db.read() as r:
        return consumers.cursor(r, name)


def _raw_row(db, payload):
    cols = ('id', 'type', 'at', 'actor_kind', 'actor_id', 'cause_chain', 'subject_kind',
            'subject_id', 'workspace_id', 'project_id', 'visibility', 'payload')
    row = {'id': ids.new_ulid(), 'type': 'mission.created', 'at': '2000-01-01T00:00:00.000Z',
           'actor_kind': 'system', 'actor_id': ids.new_id('principal'), 'cause_chain': '[]',
           'subject_kind': 'mission', 'subject_id': ids.new_id('mission'),
           'workspace_id': ids.GLOBAL_WORKSPACE, 'project_id': None, 'visibility': 'system',
           'payload': payload}

    def insert(tx, *, values):
        sql = 'INSERT INTO events (%s) VALUES (%s)' % (','.join(cols), ','.join('?' * len(cols)))
        return tx.execute(sql, [values[c] for c in cols]).lastrowid
    return db.writer.execute(insert, {'values': row})


@pytest.mark.xfail(strict=True, reason='deliver: consumers.py:60 catches ValueError only; '
                   'outbox.decode json.loads raises RecursionError on a payload nested past '
                   'the decoder limit, so the readable prefix before it is never delivered '
                   'and the error escapes instead of halting at the row (r51 poison-row answer)')
def test_a_payload_nested_past_the_decoder_limit_halts_at_its_row_after_the_readable_prefix(
        db, new_mission):
    new_mission()
    good = _seqs(db)
    _raw_row(db, NESTED)
    seen = []
    with pytest.raises(ValueError):
        consumers.deliver(db, 'c', lambda e: seen.append(e.seq) or 'ok')
    assert seen == good
    assert _cursor(db, 'c') == good[-1]
