"""fyq1184 (P24 R5, memory_graph branch): a restore of the memory graph must not
overwrite a graph a running session changed after the restore read it. Same
shape as tests/test_fyq1163_restore_race.py; the fake writes the live graph
between record() and the write. No threads, no sleeps. Files under tmp_path."""

import json
import os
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


def test_memory_restore_refuses_when_a_session_wrote_after_the_read(tmp_path, monkeypatch, ticking_clock):
    root = str(tmp_path)
    live = D.target_path(root, '', 'memory_graph')
    old = json.dumps({'entities': [{'name': 'old'}]})
    newer = json.dumps({'entities': [{'name': 'session'}]})
    session = json.dumps({'entities': [{'name': 'wrote after the read'}]})

    D.record(root, '', 'memory_graph', old, newer)
    ts = D.versions(root, '', 'memory_graph')[0]['ts']
    os.makedirs(os.path.dirname(live), exist_ok=True)
    with open(live, 'w', encoding='utf-8') as f:
        f.write(newer)

    real_record = D.record

    def record_then_session_writes(*args, **kwargs):
        out = real_record(*args, **kwargs)
        with open(live, 'w', encoding='utf-8') as f:
            f.write(session)
        return out

    monkeypatch.setattr(D, 'record', record_then_session_writes)
    ok, msg = D.restore(root, '', 'memory_graph', ts)

    assert (ok, msg) == (False, 'changed since you opened it')
    with open(live, encoding='utf-8') as f:
        assert json.loads(f.read()) == json.loads(session)
