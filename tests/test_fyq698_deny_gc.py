"""fyq698 triage: GET /api/deny walks only known projects; /api/disk/gc maps a bad
`days` to 400 (review T-9356 F5, F7)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui_api


def test_deny_scan_refuses_a_folder_archeus_does_not_know(monkeypatch, tmp_path):
    monkeypatch.setattr(gui_api, 'known_project_dir', lambda raw: None)
    (tmp_path / 'node_modules').mkdir()
    with pytest.raises(gui_api.BadRequest, match='not a known project folder'):
        gui_api.call(gui_api.api_deny_scan, {'path': str(tmp_path)}, None)


@pytest.mark.parametrize('days', [['0'], {'a': 1}, 'abc'])
def test_disk_gc_non_numeric_days_is_a_bad_request(days):
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_disk_gc, {}, {'days': days})
