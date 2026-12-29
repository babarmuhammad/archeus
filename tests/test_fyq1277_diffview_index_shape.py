"""P24 fyq1277 (T-2637 #3): diffview.record must not overwrite an index holding non-dict
entries. The index is the only copy of the .prev list, so record() keeps every non-dict
entry verbatim in the list it writes back (owner decision, triage-fyq1313 / fyq1318).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402
from claude_sessions import diffview, events, jsonstore  # noqa: E402

ROW = {'ts': 1, 'key': 'k', 'added': 0, 'removed': 0}


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    monkeypatch.setattr(jsonstore, 'last_corruption', {})


def _write_index(proj, entries):
    d = os.path.join(str(proj), diffview._SNAP_SUBDIR)
    os.makedirs(d, exist_ok=True)
    raw = json.dumps(entries).encode('utf-8')
    path = os.path.join(d, diffview._INDEX)
    with open(path, 'wb') as f:
        f.write(raw)
    return path, raw


def test_index_with_non_dict_entries_records_and_keeps_them_verbatim(tmp_path):
    proj = str(tmp_path / 'proj')
    path, _ = _write_index(proj, [ROW, 'junk', 7])

    assert diffview.record(proj, None, 'k', 'old', 'new') is True

    with open(path, encoding='utf-8') as f:
        rows = json.load(f)
    assert rows[0] == ROW and rows[1:3] == ['junk', 7] and rows[-1]['key'] == 'k'


def test_index_of_dicts_only_still_records(tmp_path):
    proj = str(tmp_path / 'proj')
    path, _ = _write_index(proj, [ROW])

    assert diffview.record(proj, None, 'k', 'old', 'new') is True

    with open(path, encoding='utf-8') as f:
        rows = json.load(f)
    assert len(rows) == 2 and rows[-1]['key'] == 'k'


def test_non_dict_row_survives_the_forty_dict_row_cap(tmp_path):
    proj = str(tmp_path / 'proj')
    path, _ = _write_index(proj, ['junk'] + [dict(ROW, ts=i) for i in range(40)])

    assert diffview.record(proj, None, 'k', 'old', 'new') is True

    with open(path, encoding='utf-8') as f:
        rows = json.load(f)
    assert rows[0] == 'junk' and len(rows) == 41 and rows[-1]['key'] == 'k'
