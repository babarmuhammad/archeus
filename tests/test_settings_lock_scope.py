"""Every settings.json read-modify-write takes the one settings lock (Q282).

A writer that skips the lock can read the file while another writer is between
its read and its save, and the later save erases the earlier edit. The probe
holds the lock on a second thread and checks that the writer waits.
"""
import threading

import pytest

from claude_sessions import automode, ccsettings, config, hooks, statusline


def _writer_waits_for_lock(lock, fn):
    held = threading.Event()
    release = threading.Event()

    def holder():
        with lock:
            held.set()
            release.wait(5)

    h = threading.Thread(target=holder, daemon=True)
    h.start()
    assert held.wait(5)
    worker = threading.Thread(target=fn, daemon=True)
    worker.start()
    worker.join(0.5)
    waited = worker.is_alive()
    release.set()
    worker.join(5)
    h.join(5)
    return waited


def test_ccsettings_write_waits_for_the_settings_lock(tmp_path):
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: ccsettings.write('fileCheckpointingEnabled', True, str(tmp_path)))


def test_automode_set_environment_waits_for_the_settings_lock(tmp_path):
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: automode.set_environment(['trusted repo'], str(tmp_path)))


def test_statusline_install_waits_for_the_settings_lock(tmp_path):
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: statusline.install(str(tmp_path)))


def test_hook_label_rename_waits_for_the_settings_lock(monkeypatch):
    saved = []
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(s) or True)
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: hooks.set_label('Stop', ['/opt/x/run.js'], name='rename'))


def test_hook_label_rekey_waits_for_the_settings_lock(monkeypatch):
    from claude_sessions import hooks
    monkeypatch.setattr(config, 'load_settings', lambda: {'hook_labels': {}})
    monkeypatch.setattr(config, 'save_settings', lambda s: True)
    monkeypatch.setattr(hooks, 'label_of', lambda event, cmds: {'name': 'x'})
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: hooks.rekey_label('Stop', ['/a.js'], ['/b.js']))


def test_outputstyles_select_waits_for_the_settings_lock(tmp_path):
    from claude_sessions import outputstyles
    (tmp_path / '.claude').mkdir()
    (tmp_path / '.claude' / 'settings.json').write_text('{}', encoding='utf-8')
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: outputstyles.select('Explanatory', str(tmp_path)))
