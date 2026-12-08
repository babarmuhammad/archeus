"""fyq610 F3: a catalogue refresh that cannot start its thread must not stop startup.
models.refresh_in_background re-raises (the latch is released, pinned by test_fyq432_rows);
the startup call in main.run is the only caller and must absorb it."""
import atexit
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq610_f3_')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

import pytest  # noqa: E402

from claude_sessions import (config, gui, main as main_mod, migrate, models, render,  # noqa: E402
                             rotate, skills, versions)


class _Stop(Exception):
    pass


def test_startup_continues_when_the_catalogue_thread_cannot_start(monkeypatch, tmp_path):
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
    monkeypatch.setattr(versions, 'start_background_check', lambda: None)
    monkeypatch.setattr(versions, 'restore_orphans', lambda: None)
    monkeypatch.setattr(versions, 'update_on_quit', lambda: None)
    monkeypatch.setattr(gui, 'run_gui', lambda *a, **k: seen.append(('gui',)))

    def cannot_start():
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(models, 'refresh_in_background', cannot_start)

    def tui():
        seen.append(('tui',))
        raise _Stop

    monkeypatch.setattr(render, 'screen_init', tui)
    monkeypatch.setattr(sys, 'argv', ['archeus', '--tui'])
    with pytest.raises(_Stop):
        main_mod.run()
    assert seen == [('tui',)]
