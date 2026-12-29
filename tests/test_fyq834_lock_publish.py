from claude_sessions import config as _c
from claude_sessions import failover
from claude_sessions import proxy_base


def test_a_lock_publish_that_fails_once_is_retried_and_lands(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(proxy_base.time, 'sleep', lambda s: None)
    real = _c.write_json_atomic
    calls = []

    def flaky(path, obj, *a, **k):
        calls.append(path)
        if len(calls) == 1:
            return False
        return real(path, obj, *a, **k)
    monkeypatch.setattr(_c, 'write_json_atomic', flaky)
    d = failover._daemon(_c.new_profile(id='fyq834', name='t', kind='generic', port=20129))
    d.write_lock(20129)
    assert len(calls) == 2
    assert d.read_lock()['port'] == 20129
