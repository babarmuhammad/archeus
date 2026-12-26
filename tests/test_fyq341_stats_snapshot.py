"""today_tokens walks a snapshot of the disk cache, so a write that adds an entry
while it counts does not raise and drop the badge to zero."""

import time

from claude_sessions import stats


def test_today_tokens_survives_an_entry_added_while_it_counts(monkeypatch):
    now = time.time()
    cache = {'a': {'stats': {'last_ts': now}}, 'b': {'stats': {'last_ts': now}}}
    monkeypatch.setattr(stats, '_load_disk_cache', lambda: cache)

    def sum_usage(_stats):
        cache.setdefault('late', {})      # another process writes while we count
        return {'in': 1, 'out': 0}

    monkeypatch.setattr(stats, '_sum_usage', sum_usage)
    assert stats.today_tokens() == 2
