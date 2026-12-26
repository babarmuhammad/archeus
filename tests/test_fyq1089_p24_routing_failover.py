"""P24 review fixes: failover key masking, banner URL, slow-drip budget, one-line
brief, unknown budget keys. Loopback fake upstream on port 0, fake keys only."""
import http.client
import http.server
import json
import logging
import threading
import time
import types

import pytest

from claude_sessions import config as c
from claude_sessions import failover as f
from archeus.core.routing import router

KEY = 'Zq9xLm4Wv7Rt2Hs8Kd3Bn6Yp1Jf5Gc0'


class _Up(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    routes = {}

    def log_message(self, *a):
        pass

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        model = json.loads(self.rfile.read(n))['model']
        type(self).routes[model](self)


def _reply(h, status, text, extra=()):
    data = text.encode()
    h.send_response(status)
    h.send_header('Content-Type', 'application/json')
    h.send_header('Content-Length', str(len(data)))
    for k, v in extra:
        h.send_header(k, v)
    h.end_headers()
    h.wfile.write(data)


def _ok(h):
    _reply(h, 200, '{"ok":1}')


def _echo_400(h):
    _reply(h, 400, json.dumps({'error': {'message': 'invalid api key %s: rejected' % KEY}}))


def _drip_headers(h):
    h.wfile.write(b'HTTP/1.1 500 X\r\n')
    h.wfile.flush()
    for i in range(40):
        h.wfile.write(b'X-%d: a\r\n' % i)
        h.wfile.flush()
        time.sleep(0.5)


@pytest.fixture
def rig(monkeypatch, tmp_path):
    monkeypatch.setattr(c, 'settings_file', str(tmp_path / 'archeus.json'))
    upstream = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Up)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    prof = c.new_profile(id='p24test', name='p24', api_key=KEY, failover_models=['B'],
                         base_url='http://127.0.0.1:%d' % upstream.server_address[1])
    monkeypatch.setattr(c, 'provider_profile', lambda pid, s=None: prof if pid == prof['id'] else None)
    monkeypatch.setattr(f, '_SERVING', prof['id'])
    f._cooling.clear()
    proxy = f.make_server(0)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    logged = []

    class Cap(logging.Handler):
        def emit(self, rec):
            logged.append(rec.getMessage())

    cap = Cap()
    c.log.addHandler(cap)
    yield types.SimpleNamespace(prof=prof, port=proxy.server_address[1], logged=logged,
                                routes=_Up.routes, tmp=tmp_path, upstream=upstream)
    c.log.removeHandler(cap)
    proxy.shutdown()
    proxy.server_close()
    upstream.shutdown()
    upstream.server_close()
    f._cooling.clear()


def _ask(port, model, timeout=60):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    conn.request('POST', '/v1/messages', body=json.dumps(
        {'model': model, 'max_tokens': 1, 'messages': []}),
        headers={'x-api-key': KEY, 'Content-Type': 'application/json'})
    r = conn.getresponse()
    body = r.read()
    conn.close()
    return r.status, body


def test_upstream_echoed_key_is_masked_in_main_log(rig, capsys):
    rig.routes.update({'A': _echo_400, 'B': _ok})
    status, _ = _ask(rig.port, 'A')
    assert status == 200
    assert any('failover: A -> HTTP 400' in m for m in rig.logged)
    assert not any(KEY in m for m in rig.logged)
    assert KEY not in capsys.readouterr().out


def test_banner_drops_query_string_and_fragment(rig, monkeypatch, capsys):
    url = 'https://user:pw@host.example:8443/v1?api_key=QQSECRET123&x=1#frag'
    prof = dict(rig.prof, base_url=url)
    monkeypatch.setattr(c, 'provider_profile', lambda pid, s=None: prof)
    monkeypatch.setattr(c, 'provider_upstream', lambda p: url)
    monkeypatch.setattr(f, 'make_server', lambda port: types.SimpleNamespace(
        serve_forever=lambda: (_ for _ in ()).throw(KeyboardInterrupt()),
        server_close=lambda: None))
    monkeypatch.setattr(f, '_daemon', lambda p: types.SimpleNamespace(
        write_lock=lambda port: None, clear_lock=lambda: None))
    assert f.serve_cli('0', prof['id']) == 0
    out = capsys.readouterr().out
    assert 'host.example:8443/v1' in out
    assert 'QQSECRET123' not in out
    assert '#frag' not in out
    assert 'QQSECRET123' not in open(f.log_path(), encoding='utf-8').read()


def test_slow_drip_headers_end_near_the_total_budget(rig, monkeypatch):
    monkeypatch.setattr(f, '_FIRST_BYTE_TIMEOUT', 2)
    monkeypatch.setattr(f, '_TOTAL_BUDGET', 4)
    rig.routes.update({'A': _drip_headers, 'B': _ok})
    t0 = time.monotonic()
    _ask(rig.port, 'A', timeout=60)
    assert time.monotonic() - t0 < 8


def test_brief_keeps_an_upstream_message_on_one_line():
    msg = f._brief(b'{"error":{"message":"rate ok\\n2026-12-07 WARNING forged"}}')
    assert '\n' not in msg and '\r' not in msg


def test_unknown_budget_key_is_reported_not_raised():
    a = {'ledger': {'tokens_today': 0, 'cost_today': 0, 'running': 0, 'complete': {}},
         'usage_measures': None}
    why = router._budgets({'requests_per_day': 5}, a)
    assert why == 'budget key not known to this build: requests_per_day'
