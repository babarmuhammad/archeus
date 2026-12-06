import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from harness import Sandbox
from claude_sessions import brief, lessons


@pytest.mark.xfail(strict=True, reason='OWNER (T-9317 #6): a failed brief source is only counted, never shown. '
                                       'Fix = an info row saying the list may be incomplete, but '
                                       'tests/test_gaps23_brief_a.py::test_ranking_skips_unranked_modules_and_survives_helper_errors '
                                       'pins the exact list with two sources failing; owner must pick the row')
def test_a_failed_source_is_named_in_the_list(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, _ = sb.add_project('alpha')

    def boom(*a, **k):
        raise RuntimeError('simulated')
    monkeypatch.setattr(lessons, 'pending_sids', boom)
    sug = brief.work_suggestions(actual, folder, refresh=True)
    assert any(tag == 'info' and 'could not be read' in text for tag, text in sug)
