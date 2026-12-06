"""fyq751: claude_sessions/clientstate.py _hook_activity. The disk cache is keyed by
account only, so a walk over the newest `limit` sessions was served to a later
question with a different `limit`. The cache must record the bound it answers and
only serve a question its walk covered.
"""
import json
import os
import time

import pytest

from claude_sessions import clientstate, store


@pytest.fixture
def transcripts(tmp_path, monkeypatch):
    root = tmp_path / 'projects'
    proj = root / 'project'
    proj.mkdir(parents=True)
    account = tmp_path / 'acct'
    account.mkdir()
    monkeypatch.setattr(store, 'projects_root', lambda cfgdir: str(root))
    now = time.time()
    for i in range(5):
        f = proj / ('s%d.jsonl' % i)
        f.write_text(json.dumps({'attachment': {'type': 'hook_success', 'hookName': 'sample'}})
                     + '\n', encoding='utf-8')
        os.utime(f, (now - i, now - i))
    return str(account)


@pytest.mark.xfail(strict=True, reason=(
    'OWNER fyq751 F-367-4: clientstate.py _hook_activity caches one walk per account whatever '
    'limit it used. Fixing it changes the cache payload that the pinned '
    'tests/test_gaps6_claude_sessions_clientstate.py::test_failed_cache_write_recomputes asserts '
    'exactly. Owner decision: store the bound and update that pin.'))
def test_a_warm_cache_is_not_an_answer_to_a_different_limit(transcripts):
    assert clientstate.hook_activity(transcripts, limit=2)['sessions'] == 2
    out = clientstate.hook_activity(transcripts, limit=5)
    assert out['sessions'] == 5, 'a cache written for limit 2 answered limit 5'
    assert out['hits']['sample']['sessions'] == 5


def test_a_wider_cached_walk_answers_a_narrower_question(transcripts, monkeypatch):
    assert clientstate.hook_activity(transcripts, limit=5)['sessions'] == 5
    monkeypatch.setattr(clientstate.transcripts, 'iter_json',
                        lambda *a, **k: pytest.fail('a cached wider walk was re-read'))
    assert clientstate.hook_activity(transcripts, limit=2)['sessions'] == 5
