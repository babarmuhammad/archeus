"""fyq835: writers must not replace a store they could not read, and must
report a save that did not land."""

import os

from claude_sessions import config as _c
from claude_sessions import session_menu, sessions as s, stats, store, system_prompt


def test_an_unparseable_last_session_store_is_moved_aside_before_the_write(monkeypatch, tmp_path):
    last = tmp_path / 'last-session.json'
    last.write_text('not json {', encoding='utf-8')
    monkeypatch.setattr(s, 'last_session_file', str(last))
    s.save_last_session(str(tmp_path), 'enc-x', 'x', cfgdir=str(tmp_path))
    moved = list(tmp_path.glob('last-session.json.corrupt-*'))
    assert [m.read_text(encoding='utf-8') for m in moved] == ['not json {']
    assert '"x"' in last.read_text(encoding='utf-8')


def test_a_last_session_store_that_cannot_be_read_is_not_replaced(monkeypatch, tmp_path):
    last = tmp_path / 'last-session.json'
    last.write_text('[]', encoding='utf-8')
    monkeypatch.setattr(s, 'last_session_file', str(last))
    real_open = open

    def locked(p, *a, **k):
        if os.path.abspath(p) == str(last):
            raise PermissionError('locked')
        return real_open(p, *a, **k)
    monkeypatch.setattr('builtins.open', locked)
    try:
        s.save_last_session(str(tmp_path), 'enc-x', 'x', cfgdir=str(tmp_path))
    finally:
        monkeypatch.undo()
    assert last.read_text(encoding='utf-8') == '[]'


def test_codex_style_transcript_that_survives_is_reported_as_a_failed_delete(monkeypatch, tmp_path):
    folder = tmp_path / 'sessions'
    folder.mkdir()
    rollout = tmp_path / 'rollout-elsewhere.jsonl'
    rollout.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(store, 'transcript_path', lambda f, sid: str(rollout))
    errs = session_menu._delete_session(str(folder), 'abc')
    assert errs, 'a transcript that is still on disk was reported as deleted'


def test_stats_cache_stays_dirty_when_the_write_fails(monkeypatch):
    monkeypatch.setattr(stats, '_disk_cache', {'p': {}})
    monkeypatch.setattr(stats, '_cache_dirty', True)
    monkeypatch.setattr(_c, 'write_json_atomic', lambda *a, **k: False)
    stats.save_disk_cache()
    assert stats._cache_dirty is True


