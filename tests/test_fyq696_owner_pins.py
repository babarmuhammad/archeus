import urllib.request

import pytest

from claude_sessions import gui_api, omniroute
from tools import set_domain as SD


class _Body:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, n=-1):
        return b'\xef\xbb\xbf{"data": []}'


@pytest.mark.xfail(strict=True, reason='OWNER: is_reachable True for a 200 non-object body; '
                   'pinned by test_gaps27_omniroute_a.py:214 (see QWEN-REVIEW-T-2514 F1)')
def test_bom_object_body_is_not_a_reachable_gateway(monkeypatch):
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: _Body())
    assert omniroute.is_reachable('http://h:1') is False


@pytest.mark.xfail(strict=True, reason='OWNER: job_cancel returns False (404) for a finished job; '
                   'pinned by test_fyq687_job_cancel_reaped.py (see QWEN-REVIEW-T-2516 #2)')
def test_cancel_of_a_finished_job_reports_ok(monkeypatch):
    job = gui_api.new_job('probe')
    job['status'] = 'done'
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    assert gui_api.job_cancel(job['id']) is True


@pytest.mark.xfail(strict=True, reason='OWNER: --check fails on any tracked link, named host or not; '
                   'pinned by test_fyq687_link_skip_reported.py (see QWEN-REVIEW-T-2515 F5)')
def test_check_passes_when_an_unnamed_tracked_link_is_skipped(monkeypatch):
    monkeypatch.setattr(SD, 'occurrences', lambda: {})
    monkeypatch.setattr(SD, 'unreadable_tracked', lambda: [])
    monkeypatch.setattr(SD, 'untracked_files', lambda: [])
    monkeypatch.setattr(SD, 'link_skipped', lambda: ['linkdir'])
    assert SD.main(['set_domain.py', '--check']) == 0
