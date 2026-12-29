"""A failed write to the agents temp file leaves no half-written file behind
(Qwen T-2452 F12)."""
import os
import tempfile

from claude_sessions import agents


def test_a_failed_write_removes_the_temp_file(monkeypatch, tmp_path):
    made = []
    real_mkstemp = tempfile.mkstemp

    def recording(**kw):
        fd, path = real_mkstemp(dir=str(tmp_path), **kw)
        made.append(path)
        return fd, path
    monkeypatch.setattr(tempfile, 'mkstemp', recording)
    monkeypatch.setattr(agents, 'build_agents_json', lambda refs: '{"a": 1}')

    def no_fdopen(fd, *a, **k):
        raise OSError('no')
    monkeypatch.setattr(agents.os, 'fdopen', no_fdopen)
    assert agents.write_agents_json_tempfile(['x']) == ''
    assert made and not os.path.exists(made[0])
