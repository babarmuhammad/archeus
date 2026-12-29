"""A CONFIRMED knowledge item whose validity window has elapsed is not current
context (ADR-0012; state-machines §11: CONFIRMED --validity_ended--> EXPIRED).

Until the expiry command exists, retrieval itself must exclude such an item:
the item is still CONFIRMED in the store, so the state check alone let it in.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

AS_OF = '2026-09-25T12:00:00.000Z'        # the snapshot: the last event's `at`


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    d = Database.open()
    yield d
    d.close()


def _seed(db, pid, items):
    """One ACTIVE project, the given (id, valid_until) FACT items CONFIRMED in
    it, and a last event at AS_OF so the snapshot time is known."""
    who = Ref('user_device', ids.new_id('principal'))

    def write(tx, **_):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='P',
                                   state='ACTIVE'), actor=who)
        for kid, valid_until in items:
            tx.insert(entities.KnowledgeItem(
                id=kid, workspace_id=ids.GLOBAL_WORKSPACE, type='FACT', title='t ' + kid[-4:],
                text='body', origin='explicit', project_id=pid, state='CONFIRMED',
                valid_until=valid_until), actor=who)
            tx.append(new_event('knowledge_item.created', Ref('knowledge_item', kid), who,
                                at=AS_OF, project=pid))
        tx.append(new_event('project.created', Ref('project', pid), who, at=AS_OF, project=pid))

    db.writer.execute(write, {})


def test_confirmed_item_past_its_valid_until_is_not_in_the_assembled_context(db):
    pid = ids.new_id('project')
    elapsed, future, open_ended = (ids.new_id('knowledge_item') for _ in range(3))
    _seed(db, pid, [(elapsed, '2026-01-01T00:00:00.000Z'),
                    (future, '2027-01-01T00:00:00.000Z'),
                    (open_ended, None)])
    with db.read() as conn:
        pkg = A.assemble(conn, 'project', pid)
    shown = {i['ref']['id'] for i in pkg['items']}
    assert elapsed not in shown
    assert {future, open_ended} <= shown
    excluded = {e['ref']['id']: e['reason'] for e in pkg['excluded']}
    assert excluded[elapsed].startswith('expired')
