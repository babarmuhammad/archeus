"""Owner answer 95 (owner-answers-r52.md:129): a sync request for a device Archeus does not
know says "device not found". The route refuses with 404 `not_found` and carries that text
as `why`, the way other routes carry a human message; the TUI explains it from there."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.api import routes
from archeus.cli.tui import sync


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


def test_sync_for_an_unknown_device_answers_404_device_not_found(monkeypatch, no_outbox):
    monkeypatch.setattr(routes.queries, 'devices', lambda conn: [{'id': 'dvc_other'}])
    with pytest.raises(routes.Refused) as err:
        routes.sync(_req('dvc_unknown'))
    assert err.value.status == 404
    assert err.value.code == 'not_found'
    assert err.value.detail == {'why': 'device not found'}


def test_the_tui_shows_device_not_found_for_that_refusal():
    r = {'status': 404, 'code': 'not_found', 'detail': {'why': 'device not found'}}
    assert sync.explain(r) == 'device not found'


def test_the_tui_keeps_the_generic_not_found_text_without_a_message():
    r = {'status': 404, 'code': 'not_found', 'detail': {'id': 'x'}}
    assert sync.explain(r) == 'It no longer exists.'
