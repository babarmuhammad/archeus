"""Two callers that find the hook-activity cache expired walk the transcripts once, not twice.

hook_activity checked the cache and walked the transcripts with no lock, so two threads that
both saw an expired cache both walked. The walk now runs under one lock; the second caller
reads the cache the first one wrote.
"""

import threading
import time

from claude_sessions import clientstate, transcripts


def test_two_threads_on_an_expired_cache_walk_once(tmp_path, monkeypatch):
    proj = tmp_path / 'projects' / 'p1'
    proj.mkdir(parents=True)
    (proj / 's1.jsonl').write_text('{}\n', encoding='utf-8')
    walks = []

    def counting_iter(path, prefilter=None):
        walks.append(path)
        time.sleep(0.2)
        return iter(())

    monkeypatch.setattr(transcripts, 'iter_json', counting_iter)
    start = threading.Barrier(2)

    def call():
        start.wait()
        clientstate.hook_activity(cfgdir=str(tmp_path))

    threads = [threading.Thread(target=call) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)
    assert len(walks) == 1
