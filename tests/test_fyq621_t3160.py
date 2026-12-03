import json
import os
import tempfile
import threading

_HOME = tempfile.mkdtemp(prefix='fyq621-t3160-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

from claude_sessions import omniroute, proc  # noqa: E402


def test_save_dead_waits_for_a_concurrent_probe_and_keeps_its_verdict(tmp_path, monkeypatch):
    path = tmp_path / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(path))
    with proc.file_lock(str(path) + '.lock'):
        t = threading.Thread(target=omniroute.save_dead, args=([{'id': 'm1', 'ok': True}],))
        t.start()
        t.join(0.3)
        assert t.is_alive()    # the read-modify-write waits for the other probe's lock
        path.write_text(json.dumps({'other': {'status': 'gone', 'ts': 1}}), encoding='utf-8')
    t.join(10)
    assert set(json.loads(path.read_text(encoding='utf-8'))) == {'other', 'm1'}
