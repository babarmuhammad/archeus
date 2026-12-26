"""fyq1163 (P24 R5): a restore must not overwrite a file a running session changed
after the restore read it. The fake writes the live file between record() and
the replace; no threads, no sleeps. Files under tmp_path only."""

import types

import pytest

from claude_sessions import diffview as D


@pytest.fixture
def ticking_clock(monkeypatch):
    now = [1_700_000_000.0]

    def tick():
        now[0] += 10
        return now[0]

    monkeypatch.setattr(D, 'time', types.SimpleNamespace(time=tick))


def test_restore_refuses_when_a_session_wrote_after_the_read(tmp_path, monkeypatch, ticking_clock):
    root = str(tmp_path)
    live = tmp_path / 'CLAUDE.md'
    D.record(root, '', 'claude_md', 'v1\n', 'v2\n')
    ts = D.versions(root, '', 'claude_md')[0]['ts']
    live.write_text('live\n', encoding='utf-8')

    real_record = D.record

    def record_then_session_writes(*args, **kwargs):
        out = real_record(*args, **kwargs)
        live.write_text('session wrote\n', encoding='utf-8')
        return out

    monkeypatch.setattr(D, 'record', record_then_session_writes)
    ok, msg = D.restore(root, '', 'claude_md', ts)

    assert (ok, msg) == (False, 'changed since you opened it')
    assert live.read_text(encoding='utf-8') == 'session wrote\n'
