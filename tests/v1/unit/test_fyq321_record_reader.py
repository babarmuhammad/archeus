"""fyq321 (triage r53 T-9012.1): the stored isolation record is read with the strict JSON hook.

`_stored_record` used plain json.load, so a record that repeats a key (`"gen":4,"gen":0`)
read as its last value and passed the generation guard. The write path already refuses
repeated keys; the read path now refuses them too, as unknown.
"""

import json

from archeus.node import isolation as iso


def test_stored_record_with_a_repeated_key_is_not_trusted(tmp_path, monkeypatch):
    monkeypatch.setattr(iso, '_record_problem', lambda d, execution_id, api: '')
    path = tmp_path / 'record.json'
    path.write_text('{"execution_id": "x", "gen": 4, "gen": 0}', encoding='utf-8')
    assert iso._stored_record(str(path), 'x', None) == {'gen': None}


def test_stored_record_without_repeats_is_read(tmp_path, monkeypatch):
    monkeypatch.setattr(iso, '_record_problem', lambda d, execution_id, api: '')
    path = tmp_path / 'record.json'
    doc = {'execution_id': 'x', 'gen': 4}
    path.write_text(json.dumps(doc), encoding='utf-8')
    assert iso._stored_record(str(path), 'x', None) == doc
