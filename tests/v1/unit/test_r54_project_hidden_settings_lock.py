"""T-3167: set_project_hidden must run load -> mutate -> save under SETTINGS_EDIT.

Two request threads hiding two different projects used to read the same
settings.json before either saved, and the later save erased the earlier
flag. The first test pins the lock discipline (the writer must wait for
config.SETTINGS_EDIT); the second pins the consequence the review names
(both hidden flags survive an interleaved read/save). `_writer_waits_for_lock`
is copied from tests/test_settings_lock_scope.py rather than imported, so
this file is one self-contained unit. Every wait is a bounded Event.wait or
a bounded join, every event is released and every thread joined in `finally`,
and config.settings_file is pinned to a tmp_path file before any call, so no
real settings file is opened.
"""

import json
import threading

from claude_sessions import config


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


def test_set_project_hidden_waits_for_the_settings_lock(tmp_path, monkeypatch):
    path = tmp_path / 'archeus.json'
    path.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(config, 'settings_file', str(path))
    assert _writer_waits_for_lock(config.SETTINGS_EDIT,
                                  lambda: config.set_project_hidden('enc-a', True))


def test_two_hide_edits_from_two_threads_keep_both_flags(tmp_path, monkeypatch):
    path = tmp_path / 'archeus.json'
    path.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(config, 'settings_file', str(path))

    loaded_a = threading.Event()  # thread A has finished its read
    saved_b = threading.Event()   # thread B has finished its save
    proceed = threading.Event()   # releases A's park between read and save
    real_load = config.load_settings
    real_save = config.save_settings

    def paused_load():
        s = real_load()
        if threading.current_thread().name == 'hide-a':
            loaded_a.set()
            proceed.wait(5)  # parked between read and save, holding the lock
        return s

    def signalling_save(s):
        ok = real_save(s)
        if threading.current_thread().name == 'hide-b':
            saved_b.set()
        return ok

    monkeypatch.setattr(config, 'load_settings', paused_load)
    monkeypatch.setattr(config, 'save_settings', signalling_save)

    a = threading.Thread(target=config.set_project_hidden,
                         args=('enc-a', True), name='hide-a')
    b = threading.Thread(target=config.set_project_hidden,
                         args=('enc-b', True), name='hide-b')
    try:
        a.start()
        assert loaded_a.wait(5)
        b.start()
        # A parks inside the settings lock, so an honest B cannot have
        # saved yet; without the lock B saves immediately and this fails.
        assert not saved_b.wait(0.5)
        proceed.set()
        assert saved_b.wait(5)
        a.join(5)
        b.join(5)
    finally:
        proceed.set()
        for t in (a, b):
            if t.is_alive():
                t.join(5)
    assert not a.is_alive() and not b.is_alive()
    saved = json.loads(path.read_text(encoding='utf-8'))
    pd = saved.get('project_defaults', {})
    assert pd.get('enc-a', {}).get('hidden') is True
    assert pd.get('enc-b', {}).get('hidden') is True
