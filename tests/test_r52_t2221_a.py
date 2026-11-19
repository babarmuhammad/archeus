"""T-2221 review probes (Qwen hypotheses F1-F9), strict xfail: each states the
correct behaviour and fails today for the reason in its docstring. Remove the
marker when the matching fix lands."""

import http.client
import io
import json

import pytest

from claude_sessions import accounts, config, failover, omniroute, rotate, usage


def _handler():
    h = object.__new__(failover._Handler)
    h.command, h.path = 'POST', '/v1/messages'
    h._fwd_headers = lambda length, prof: {}
    return h


class _RecordingConn:
    seen = []

    def __init__(self, host, port=None, timeout=None):
        self.host, self.sock = host, None

    def request(self, method, path, body=None, headers=None):
        _RecordingConn.seen.append(path)

    def getresponse(self):
        raise http.client.HTTPException('probe stops after the request line')

    def close(self):
        pass


@pytest.mark.xfail(strict=True, reason='F1: _open sends self.path and drops the base_url path prefix')
def test_f1_upstream_path_prefix_is_kept_when_failover_forwards(monkeypatch):
    """A base_url of https://gw.example.com/anthropic must send the request to
    /anthropic/v1/messages, not /v1/messages."""
    _RecordingConn.seen = []
    monkeypatch.setattr(http.client, 'HTTPSConnection', _RecordingConn)
    h = _handler()
    h._upstream = lambda prof: 'https://gw.example.com/anthropic'
    with pytest.raises(http.client.HTTPException):
        h._open({}, b'{}')
    assert _RecordingConn.seen == ['/anthropic/v1/messages']


@pytest.mark.xfail(strict=True, reason='F2: a 401 from one candidate is recorded as a verdict on the model')
def test_f2_key_refusal_from_one_candidate_is_not_a_model_verdict(monkeypatch):
    """An 'invalid x-api-key' 401 is about the credential, so the model cache
    must not learn anything about candidate 'a'."""
    learned = []
    monkeypatch.setattr(omniroute, 'record_result', lambda mid, ok, detail='': learned.append((mid, ok)))
    h = _handler()
    h._profile = lambda: {}
    h._note = lambda *a: None
    h._json = lambda *a: None
    h._relay = lambda resp, conn, extra: None
    monkeypatch.setattr(failover, 'candidates', lambda model, prof: ['a', 'b'])

    class _Resp:
        def __init__(self, status, body=b''):
            self.status, self._body = status, body

        def read(self, n=None):
            return self._body

        def getheader(self, name, default=None):
            return default

        def getheaders(self):
            return []

    class _Conn:
        sock = None

        def close(self):
            pass

    answers = {'a': _Resp(401, b'{"error":{"message":"invalid x-api-key"}}'), 'b': _Resp(200)}
    h._open = lambda prof, body, timeout=0: (
        _Conn(), answers[json.loads(body)['model']])
    h._failover(b'{"model":"a"}')
    assert ('a', False) not in learned


@pytest.mark.xfail(strict=True, reason='F3: _env_for drops the harness, so a Codex home gets CLAUDE_CONFIG_DIR')
def test_f3_login_into_a_codex_home_exports_codex_home(tmp_path):
    home = str(tmp_path / 'codex-work')
    env = accounts._env_for(home, 'codex')
    assert env.get('CODEX_HOME') == config.resolve_config_dir(home)


def test_f4_request_handler_has_a_read_timeout():
    """Pin for the refuted F4: the handler sets a 30 s socket timeout, so a
    stalled client is dropped after 30 s rather than parking its thread forever."""
    assert failover._Handler.timeout is not None


@pytest.mark.xfail(strict=True, reason='F5: a 204 relayed with an upstream Content-Length promises a body that never comes')
def test_f5_a_204_is_relayed_without_content_length(monkeypatch):
    sent = []
    h = _handler()
    h.send_response = lambda code: sent.append(('status', code))
    h.send_header = lambda k, v: sent.append((k, v))
    h.end_headers = lambda: None
    h.wfile = io.BytesIO()
    h.close_connection = False

    class _Resp:
        status = 204

        def getheader(self, name, default=None):
            return '5' if name == 'Content-Length' else default

        def getheaders(self):
            return [('Content-Length', '5')]

        def read(self, n=None):
            return b''

    class _Conn:
        sock = None

        def close(self):
            pass

    h._relay(_Resp(), _Conn(), {})
    assert 'Content-Length' not in [k for k, _v in sent]


@pytest.mark.xfail(strict=True, reason='F6: the allocator skips a non-numeric port that the readers still bind at PROFILE_PORT_BASE')
def test_f6_allocator_reserves_the_port_a_profile_really_binds():
    base = config.PROFILE_PORT_BASE
    assert config.free_profile_port({'providers': [{'id': 'a', 'port': 'abc'}]}) != base


@pytest.mark.xfail(strict=True, reason='F7: display_name from the usage response reaches the terminal uncleaned')
def test_f7_limit_labels_from_the_usage_response_carry_no_escapes():
    data = {'limits': [{'kind': 'weekly_scoped', 'percent': 5,
                        'scope': {'model': {'display_name': '\x1b]0;owned\x07Fable'}}}]}
    labels = [lbl for lbl, _pct, _reset in usage._extract_windows(data)]
    assert labels and all('\x1b' not in lbl and '\x07' not in lbl for lbl in labels)


@pytest.mark.xfail(strict=True, reason='F8: the budget gates only the start of a candidate, so its timeout is not clamped to what is left')
def test_f8_each_candidate_timeout_fits_the_remaining_budget(monkeypatch):
    granted = []
    monkeypatch.setattr(failover, '_TOTAL_BUDGET', 5)
    monkeypatch.setattr(failover, 'candidates', lambda model, prof: ['a', 'b', 'c'])

    def fake_open(prof, body, timeout=failover._FIRST_BYTE_TIMEOUT):
        granted.append(timeout)
        raise OSError('probe: no answer')

    h = _handler()
    h._profile = lambda: {}
    h._note = lambda *a: None
    h._json = lambda *a: None
    h._open = fake_open
    h._failover(b'{"model":"a"}')
    assert granted and max(granted) <= failover._TOTAL_BUDGET


@pytest.mark.xfail(strict=True, reason='F9: the rotation prompt says 50-100 but a typed -5 is saved as-is')
def test_f9_threshold_typed_out_of_range_is_saved_clamped(monkeypatch):
    saved = []
    monkeypatch.setattr(rotate, 'state', lambda: {'mode': 'ask', 'threshold': 98.0,
                                                  'accounts': []})
    menu_answers = iter(['__thr__', 'back'])
    monkeypatch.setattr(accounts, 'menu', lambda items, title='': next(menu_answers))
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: '-5')
    monkeypatch.setattr(accounts, 'flash', lambda *a, **k: None)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(dict(s)) or True)
    accounts._rotation_menu()
    assert saved and 50.0 <= saved[-1]['rotate_threshold'] <= 100.0
