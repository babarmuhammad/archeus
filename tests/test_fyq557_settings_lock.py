"""fyq557: propose_allowlist re-reads, merges and writes settings.json under SETTINGS_EDIT."""
import json
import os
import threading

from claude_sessions import config as _c
from claude_sessions import diffview
from claude_sessions import health


def test_allowlist_final_write_holds_the_settings_lock(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    (proj / '.claude').mkdir(parents=True)
    sp = proj / '.claude' / 'settings.json'
    sp.write_text(json.dumps({'permissions': {'allow': []}}), encoding='utf-8')
    monkeypatch.setattr(health, 'frequent_bash_commands', lambda pf, **k: [('mytool', 3)])
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: True)
    seen = []
    real_write = _c.write_atomic

    def probe_from_another_thread(path, text):
        if os.path.basename(path) == 'settings.json':
            def try_lock():
                got = _c.SETTINGS_EDIT.acquire(timeout=0.5)
                seen.append(got)
                if got:
                    _c.SETTINGS_EDIT.release()
            t = threading.Thread(target=try_lock)
            t.start()
            t.join()
        return real_write(path, text)

    monkeypatch.setattr(_c, 'write_atomic', probe_from_another_thread)
    assert health.propose_allowlist(str(proj), str(tmp_path)) == (1, '')
    assert seen == [False], 'another settings writer could enter between the re-read and the save'
