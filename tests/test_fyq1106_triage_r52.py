"""T-2567 triage (fyq1106): usage readings past the cap are refused at write, and a
stored null in a _TYPED text field still decodes."""
import json
import time
from types import SimpleNamespace

from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.application import resources
from archeus.infra.db import rows


ACC = ids.new_id('account')


def _recording_tx(monkeypatch):
    monkeypatch.setattr(resources, 'latest_usage', lambda conn, aid: None)
    monkeypatch.setattr(resources, 'new_event', lambda *a, **k: None)
    inserted = []
    tx = SimpleNamespace(conn=None, insert=lambda s, actor: inserted.append(s),
                         append=lambda e: None)
    return tx, inserted


def test_observe_refuses_a_reading_dated_past_the_usage_future_cap(monkeypatch):
    tx, inserted = _recording_tx(monkeypatch)
    resources.observe(tx, actor='core', readings={
        ACC: {'observed_at': time.time() + 3600, 'windows': {'5h': 10}, 'source': 'scripted'}})
    assert inserted == []


def test_observe_keeps_a_reading_within_the_usage_future_cap(monkeypatch):
    tx, inserted = _recording_tx(monkeypatch)
    resources.observe(tx, actor='core', readings={
        ACC: {'observed_at': time.time(), 'windows': {'5h': 10}, 'source': 'scripted'}})
    assert len(inserted) == 1


def test_a_stored_null_in_a_typed_text_field_still_decodes():
    fb = entities.Feedback(id=ids.new_id('feedback'), subject=Ref('mission', 'm_1'), signal='positive')
    data = fb.to_dict()
    data['text'] = None
    record = {'body': json.dumps(data), **{m: 'x' for m in rows.META}}
    assert rows.decode(entities.Feedback, record).entity.text is None
