from types import SimpleNamespace

from archeus.core.application import commands
from archeus.core.domain import ids
from archeus.core.domain.values import Ref


class _Tx:
    def __init__(self, device_id, principal_id):
        self.device_id, self.device, self.events = device_id, SimpleNamespace(entity=SimpleNamespace(principal_id=principal_id)), []

    def get(self, entity, id):
        return self.device if id == self.device_id else None

    def append(self, event):
        self.events.append(event)
        return SimpleNamespace(seq=len(self.events))


def test_lockout_row_is_recorded_as_the_locked_devices_principal_not_the_flusher():
    device_id, owner = ids.new_id('device'), ids.new_id('principal')
    tx = _Tx(device_id, owner)
    flusher = Ref('user_device', ids.new_id('principal'))   # device B's request flushes A's owed row
    commands.record_step_up_lockout(tx, actor=flusher, device_id=device_id, attempts=5,
                                    wait_s=900.0, ends_at='2026-12-08T00:15:00Z')
    (event,) = tx.events
    assert (event.actor.kind, event.actor.id) == ('user_device', owner)
    assert (event.subject.kind, event.subject.id) == ('device', device_id)
