"""fyq877: `automations.enabled` decodes only the ENABLED rows, not every automation."""

import pytest

from archeus.core.application import automations as A, commands
from archeus.core.domain import entities
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

SEED = {'type': 'mission.created', 'where': {'title': 'seed'}}
FOLLOW = {'title': 'follow up {subject.id}', 'objective': 'look at {event.type} #{event.seq}'}


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _admin(db):
    return Ref('user_device', db.writer.execute(commands.register_principal, {
        'kind': 'user_device', 'scopes': ('observe', 'control', 'approve', 'admin')})['id'])


def _automation(db, admin, enable):
    aid = db.writer.execute(A.create, {'actor': admin, 'name': 'rule', 'trigger': SEED,
                                       'template': FOLLOW})['id']
    db.writer.execute(A.set_state, {'actor': admin, 'automation_id': aid, 'action': 'enable'})
    if not enable:
        db.writer.execute(A.set_state, {'actor': admin, 'automation_id': aid,
                                        'action': 'disable'})
    return aid


def test_enabled_decodes_only_the_enabled_rows(db, monkeypatch):
    admin = _admin(db)
    on = _automation(db, admin, enable=True)
    for _ in range(5):
        _automation(db, admin, enable=False)
    decoded = []
    real = rows.decode

    def counting(cls, record):
        if cls is entities.Automation:
            decoded.append(record['id'])
        return real(cls, record)
    monkeypatch.setattr(rows, 'decode', counting)
    with db.read() as conn:
        out = A.enabled(conn)
    assert [a.id for a in out] == [on]
    assert len(decoded) == 1
