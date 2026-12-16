"""fyq1328 pins: gateway non-stream cap, _warned keeps 'cache', non-str block type;
omniroute error-body read guard; flowgraph negative offset; status hook fsync and restore log.
Fakes only: no network, no real upstream, no real model."""
import contextlib
import json
import os
import time
import urllib.error

from claude_sessions import flowgraph, gateway, omniroute, status_hook


class _Body:
    def __init__(self, raw):
        self._raw = raw

    def read(self, n=-1):
        return self._raw if n < 0 else self._raw[:n]


class _Upstream:
    def __init__(self, raw):
        self._raw = raw

    def _upstream_call(self, body, prof):
        return contextlib.nullcontext(_Body(self._raw))


def test_non_stream_reply_over_the_sse_cap_is_a_502(monkeypatch):
    sent = []
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    monkeypatch.setattr(gateway._proxy, 'write_json', lambda h, code, obj: sent.append((code, obj)))
    gateway._Handler._once(_Upstream(b'{"choices": []}' + b' ' * 100), {'model': 'm'}, {}, {})
    code, obj = sent[0]
    assert code == 502
    assert 'over 64 bytes' in obj['error']['message']


def test_non_stream_reply_under_the_cap_is_relayed(monkeypatch):
    sent = []
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    monkeypatch.setattr(gateway._proxy, 'write_json', lambda h, code, obj: sent.append((code, obj)))
    gateway._Handler._once(_Upstream(b'{"choices": []}'), {'model': 'm'}, {}, {})
    assert sent[0][0] == 200


def test_warned_clear_keeps_the_permanent_cache_key(monkeypatch):
    monkeypatch.setattr(gateway, '_warned', {'cache', 'blk:a', 'blk:b'})
    monkeypatch.setattr(gateway, '_WARNED_MAX', 3)
    monkeypatch.setattr(gateway, '_emit', lambda line: None)
    gateway._warn_once('blk:c', 'line')
    assert gateway._warned == {'cache', 'blk:c'}, gateway._warned


def test_non_str_block_type_is_reported_not_a_502(monkeypatch):
    lines = []
    monkeypatch.setattr(gateway, '_warned', set())
    monkeypatch.setattr(gateway, '_emit', lines.append)
    out = gateway.to_openai_request({'messages': [{'role': 'user', 'content': [{'type': 5}]}]})
    assert out['messages'] == []
    assert any('5 block dropped' in line for line in lines), lines


class _UnreadableBody:
    def read(self, n=-1):
        raise ConnectionResetError(104, 'reset by peer')

    def close(self):
        pass


def test_test_live_returns_its_shape_when_the_error_body_cannot_be_read(monkeypatch):
    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError('http://127.0.0.1:1/v1/messages', 500, 'boom', {},
                                     _UnreadableBody())
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)
    ok, used, msg = omniroute.test_live('http://127.0.0.1:1', 'm', '')
    assert ok is False and used == ''
    assert msg == 'HTTP 500: '


def _fake_events(events):
    def build(path, *, harness='claude', limit=None, offset=0):
        return iter(events)
    return build


def test_tail_events_clamps_a_negative_offset_to_zero(tmp_path, monkeypatch):
    f = tmp_path / 'session.jsonl'
    f.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(flowgraph, 'build_events', _fake_events([{'o': 1, 'type': 'user'}]))
    assert flowgraph.tail_events(str(f), -5) == flowgraph.tail_events(str(f), 0)


def test_tail_events_returns_zero_not_a_negative_next_offset(tmp_path, monkeypatch):
    f = tmp_path / 'empty.jsonl'
    f.write_text('', encoding='utf-8')
    monkeypatch.setattr(flowgraph, 'build_events', _fake_events([]))
    assert flowgraph.tail_events(str(f), -5) == ([], 0)


def _refuse_replace(monkeypatch):
    def refuse(src, dst):
        raise PermissionError(13, 'the file is in use', dst)
    monkeypatch.setattr(status_hook.os, 'replace', refuse)


def test_windows_in_place_fallback_fsyncs_before_returning(tmp_path, monkeypatch):
    cfg = tmp_path / 'claude'
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    fsyncs = []
    real_fsync = os.fsync
    monkeypatch.setattr(status_hook.os, 'fsync',
                        lambda fd: (fsyncs.append(fd), real_fsync(fd)))
    _refuse_replace(monkeypatch)

    status_hook.handle({'session_id': 's1', 'hook_event_name': 'UserPromptSubmit'})

    assert len(fsyncs) == 2, 'the tmp write and the in-place write must both be fsynced'
    state = json.loads((cfg / status_hook.DIRNAME / 's1.json').read_text(encoding='utf-8'))
    assert state['state'] == 'working'


def test_a_failed_restore_is_logged_by_error_class_without_the_state_bytes(
        tmp_path, monkeypatch, capsys):
    cfg = tmp_path / 'claude'
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(cfg))
    d = cfg / status_hook.DIRNAME
    d.mkdir(parents=True)
    secret = 'SECRET-STATE-BYTES'
    (d / 's1.json').write_text(json.dumps({'state': 'idle', 'ts': time.time(),
                                           'note': secret}), encoding='utf-8')
    real_open = open

    def broken(file, mode='r', *a, **k):
        if str(file).endswith('s1.json') and 'w' in mode:
            raise OSError(28, 'No space left on device')
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(status_hook, 'open', broken, raising=False)
    _refuse_replace(monkeypatch)

    try:
        status_hook.handle({'session_id': 's1', 'hook_event_name': 'Stop'})
    except OSError:
        pass
    err = capsys.readouterr().err
    assert 'restore failed: OSError' in err, err
    assert secret not in err
