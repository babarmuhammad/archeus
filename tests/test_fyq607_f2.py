import logging
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq607_f2_')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = _HOME

import pytest  # noqa: E402

from archeus.infra import paths  # noqa: E402


def test_an_unreadable_sentinel_still_reads_present_but_is_logged(tmp_path, monkeypatch, caplog):
    sentinel = os.path.abspath(str(tmp_path / 'STOP'))
    real_lstat = os.lstat

    def lstat(p, *a, **k):
        if os.path.abspath(p) == sentinel:
            raise PermissionError(13, 'Access is denied', p)
        return real_lstat(p, *a, **k)

    monkeypatch.setattr(os, 'lstat', lstat)
    with caplog.at_level(logging.WARNING, logger='archeus.infra.paths'):
        assert paths.sentinel_present(sentinel) is True
    assert any(r.levelno == logging.WARNING and 'STOP' in r.getMessage() for r in caplog.records)
