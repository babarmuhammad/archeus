"""archeus/api/routes.py sync(): the resync anchor for the calling device. When the device's own
row is not in the listing (it was unreadable, or it is gone), the route refuses with the same
404 `not_found` the other routes give for an unknown id, instead of failing to unpack a list.
The database and the device listing are stubbed; nothing else is read."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import routes


class _Db:
    @contextmanager
    def read(self):
        yield None


def _req(device_id):
    api = SimpleNamespace(db=_Db(), instance='inst_1', started_at=0, version='test')
    return SimpleNamespace(api=api, principal={'device_id': device_id})


@pytest.fixture
def no_outbox(monkeypatch):
    monkeypatch.setattr(routes.outbox, 'head', lambda conn: 0)
    monkeypatch.setattr(routes.outbox, 'floor', lambda conn: 0)


@pytest.mark.xfail(strict=True, reason="defect: archeus/api/routes.py:322 sync() unpacks the "
                   "device listing with (me,) = [...], so a missing own-device row raises "
                   "ValueError (a 500) instead of the 404 not_found the other routes give")
def test_sync_refuses_with_not_found_when_the_own_device_row_is_not_listed(monkeypatch, no_outbox):
    monkeypatch.setattr(routes.queries, 'devices', lambda conn: [])
    with pytest.raises(routes.Refused) as err:
        routes.sync(_req('dvc_missing'))
    assert err.value.status == 404
    assert err.value.code == 'not_found'


def test_sync_answers_when_the_own_device_row_is_listed(monkeypatch, no_outbox):
    mine = {'id': 'dvc_mine', 'name': 'me'}
    monkeypatch.setattr(routes.queries, 'devices', lambda conn: [mine, {'id': 'dvc_other'}])
    monkeypatch.setattr(routes.presence, 'of', lambda api, d: 'connected')
    status, body = routes.sync(_req('dvc_mine'))
    assert status == 200
    assert body['client']['id'] == 'dvc_mine'
