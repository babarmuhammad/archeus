import os
import time

import pytest

from claude_sessions import lessons, omniroute, paths, store


def test_a_project_folder_that_vanishes_costs_only_itself(tmp_path, monkeypatch):
    root = store.projects_root(str(tmp_path))
    for enc in ('C-gone', 'C-keep'):
        os.makedirs(os.path.join(root, enc))
    monkeypatch.setattr(paths, 'find_actual_path', lambda enc, folder=None: 'path of ' + enc)
    real = os.path.getmtime

    def getmtime(p):
        if os.path.basename(p) == 'C-gone':
            raise FileNotFoundError(2, 'gone', p)
        return real(p)

    monkeypatch.setattr(os.path, 'getmtime', getmtime)
    assert [enc for _, _, enc in store._projects_claude(str(tmp_path))] == ['C-keep']


def test_a_transcript_that_vanishes_during_the_listing_does_not_end_it(tmp_path, monkeypatch):
    old = time.time() - 10 * lessons.MIN_AGE_SEC
    for sid, at in (('a', old), ('b', old - 60)):
        p = tmp_path / (sid + '.jsonl')
        p.write_text('x' * 600, encoding='utf-8')
        os.utime(p, (at, at))
    monkeypatch.setattr(lessons, '_all_folders', lambda f: [str(tmp_path)])
    real, seen = os.path.getmtime, set()

    def getmtime(p):
        if p in seen:
            raise FileNotFoundError(2, 'gone', p)
        seen.add(p)
        return real(p)

    monkeypatch.setattr(os.path, 'getmtime', getmtime)
    assert lessons.pending_sids(str(tmp_path), {}) == ['b', 'a']


@pytest.mark.parametrize('detail, kind', [
    ('HTTP 429 from upstream', 'limited'), ('status=401', 'auth'), ('error 403: no', 'auth'),
    ('request 142911 failed', 'error'), ('trace 9401372', 'error'), ('port 14030 closed', 'error'),
])
def test_a_status_code_counts_only_as_a_whole_number(detail, kind):
    assert omniroute.classify_failure(detail) == kind
