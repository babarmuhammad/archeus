"""fyq913: a failing settings migration at startup is logged, not swallowed."""
import logging

import pytest

from claude_sessions import config as _c
from claude_sessions import main as main_mod


def test_a_settings_migration_failure_is_logged(monkeypatch, tmp_path, caplog):
    from harness import Sandbox
    Sandbox(monkeypatch, tmp_path)

    def boom(*a, **k):
        raise RuntimeError('settings migration boom')

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop()

    monkeypatch.setattr(_c, 'migrate_settings', boom)
    monkeypatch.setattr(main_mod, 'pause', stop)
    with caplog.at_level(logging.ERROR, logger='archeus'):
        with pytest.raises(Stop):
            main_mod.run()
    assert any(r.exc_info and 'settings migration boom' in str(r.exc_info[1])
               for r in caplog.records)
