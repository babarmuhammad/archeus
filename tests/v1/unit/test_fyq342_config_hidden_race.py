"""Two load-mutate-save edits of archeus.json must not erase each other.

Thread A reads the settings, then stalls. Thread B hides another project and saves. When A
saves its stale copy, B's project must still be hidden. set_project_hidden takes the settings
lock, so B waits for A; A's stall times out and both edits land.
"""

import copy
import threading

from claude_sessions import config


def test_two_hide_edits_both_persist(monkeypatch):
    store = {}
    a_loaded, b_saved = threading.Event(), threading.Event()

    def load():
        snapshot = copy.deepcopy(store)
        if threading.current_thread().name == 'A':
            a_loaded.set()
            b_saved.wait(0.5)
        return snapshot

    def save(s):
        store.clear()
        store.update(copy.deepcopy(s))
        if threading.current_thread().name == 'B':
            b_saved.set()
        return True

    monkeypatch.setattr(config, 'load_settings', load)
    monkeypatch.setattr(config, 'save_settings', save)
    a = threading.Thread(target=config.set_project_hidden, args=('alpha',), name='A')
    b = threading.Thread(target=config.set_project_hidden, args=('beta',), name='B')
    a.start()
    assert a_loaded.wait(5)
    b.start()
    a.join(5)
    b.join(5)
    hidden = {k for k, v in store['project_defaults'].items() if v.get('hidden')}
    assert hidden == {'alpha', 'beta'}
