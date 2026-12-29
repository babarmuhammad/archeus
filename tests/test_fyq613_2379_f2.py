"""fyq613 2379-F2: a version check that cannot start its thread must not stop startup.

versions.start_background_check re-raises RuntimeError (pinned by test_fyq340 and
test_fyq362); the startup call in main.run is the only caller and must absorb it,
as main.run already does for models.refresh_in_background (fyq610 F3)."""
import atexit
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq613_2379_')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from claude_sessions import (config, gui, main as main_mod, migrate, models, render,  # noqa: E402
                             rotate, skills, versions)


class _Stop(Exception):
    pass


def test_startup_continues_when_the_version_thread_cannot_start(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(atexit, 'register', lambda *a, **k: None)
    monkeypatch.setattr(os, 'system', lambda cmd: 0)
    monkeypatch.setattr(main_mod, 'load_settings', lambda: {'ui_mode': 'tui'})
    monkeypatch.setattr(main_mod, 'projects_dir', str(tmp_path / 'no-projects'))
    monkeypatch.setattr(migrate, 'pending', lambda: False)
    monkeypatch.setattr(migrate, 'repair_commands', lambda *a, **k: None)
    monkeypatch.setattr(migrate, 'sweep', lambda *a, **k: ([], []))
    monkeypatch.setattr(migrate, 'coinstalled_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_env_warning', lambda: None)
    monkeypatch.setattr(migrate, 'stale_plugin_warning', lambda *a, **k: None)
    monkeypatch.setattr(rotate, 'ensure_hook', lambda: None)
    monkeypatch.setattr(config, 'migrate_settings', lambda s: (s, False))
    monkeypatch.setattr(skills, 'migrate_library', lambda *a, **k: None)
    monkeypatch.setattr(models, 'refresh_in_background', lambda: None)
    monkeypatch.setattr(versions, 'update_on_quit', lambda: None)
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: seen.append(('gui',)))

    def cannot_start():
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(versions, 'start_background_check', cannot_start)
    monkeypatch.setattr(versions, 'restore_orphans', lambda: None)

    def tui():
        seen.append(('tui',))
        raise _Stop

    monkeypatch.setattr(render, 'screen_init', tui)
    monkeypatch.setattr(sys, 'argv', ['archeus', '--tui'])
    with pytest.raises(_Stop):
        main_mod.run()
    assert seen == [('tui',)]
