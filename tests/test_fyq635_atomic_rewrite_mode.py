"""PV-20 fyq635: a rewrite through write_atomic must not expose the new content
under the umask default while the temp still carries the default mode.

write_atomic with mode=None creates the temp at 0666 (umask applies), writes and
fsyncs the content, and only then copies the existing target's mode onto the temp.
For a 0600 target the content sits in a world-readable file until that chmod runs.
"""
import os

import pytest

from claude_sessions import config as _c


def _order_log(monkeypatch):
    log = []
    real_chmod, real_fsync = os.chmod, os.fsync

    def chmod(path, mode, *a, **kw):
        log.append(('chmod', os.path.basename(str(path)), mode))
        return real_chmod(path, mode, *a, **kw)

    def fsync(fd):
        log.append(('fsync', None, None))
        return real_fsync(fd)

    monkeypatch.setattr(os, 'chmod', chmod)
    monkeypatch.setattr(os, 'fsync', fsync)
    return log


def test_existing_mode_is_applied_to_temp_before_content_is_written(tmp_path, monkeypatch):
    p = tmp_path / 'secret.json'
    p.write_text('{"old": 1}', encoding='utf-8')
    os.chmod(p, 0o600)
    log = _order_log(monkeypatch)
    assert _c.write_atomic(str(p), '{"new": 2}') is True
    temp_chmods = [i for i, e in enumerate(log) if e[0] == 'chmod' and e[1].endswith('.tmp')]
    fsyncs = [i for i, e in enumerate(log) if e[0] == 'fsync']
    assert temp_chmods and fsyncs
    assert temp_chmods[0] < fsyncs[0]


@pytest.mark.skipif(os.name == 'nt', reason="POSIX mode bits; Windows reports only the read-only flag")
def test_rewrite_of_0600_file_keeps_temp_at_0600_while_writing(tmp_path, monkeypatch):
    p = tmp_path / 'secret.json'
    p.write_text('old', encoding='utf-8')
    os.chmod(p, 0o600)
    seen = []
    real_fsync = os.fsync

    def fsync(fd):
        seen.append(os.fstat(fd).st_mode & 0o777)
        return real_fsync(fd)

    monkeypatch.setattr(os, 'fsync', fsync)
    assert _c.write_atomic(str(p), 'new') is True
    assert seen == [0o600]
    assert p.stat().st_mode & 0o777 == 0o600
