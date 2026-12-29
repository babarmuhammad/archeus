"""T-1713: failover branches no existing test pins: a malformed upstream status
line on one candidate and on every candidate (a real loopback socket), the
truncate-at-cap and unwritable-log paths of `_emit`, and an empty primary model
in `candidates()`.

Fake upstream is a raw http.server on 127.0.0.1:0 and the proxy is
failover.make_server(0). Nothing spawns a process or touches the real home.
"""

import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from claude_sessions import config as _c
from claude_sessions import failover


@pytest.fixture(autouse=True)
def _isolate_state(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))


class _Upstream:
    """Answers POST for the models in `bad` with bytes that are not an HTTP status
    line, and with a 200 JSON body for any other model."""

    def __init__(self, bad):
        self.seen = []
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get('Content-Length') or 0)
                model = json.loads(self.rfile.read(n) or b'{}').get('model')
                outer.seen.append(model)
                if model in bad:
                    self.wfile.write(b'NOT AN HTTP RESPONSE\r\n')
                    self.wfile.flush()
                    self.close_connection = True
                    return
                body = b'{"ok":true}'
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = 'http://127.0.0.1:%d' % self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def _wire(monkeypatch, url, models, pid='p1'):
    prof = _c.new_profile(id=pid, name='test', kind='generic', base_url=url,
                          api_key='k', failover_models=models, port=20129)
    monkeypatch.setattr(_c, 'load_settings',
                        lambda: {'providers': [prof], 'provider_active': pid})
    monkeypatch.setattr(failover, '_SERVING', pid)


def _proxy():
    srv = failover.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _post(port, payload):
    req = urllib.request.Request(
        'http://127.0.0.1:%d/v1/messages' % port, data=json.dumps(payload).encode(),
        method='POST', headers={'Content-Type': 'application/json',
                                'Authorization': 'Bearer k'})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read()), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), dict(e.headers)


def test_a_malformed_status_line_is_a_failed_candidate_and_the_next_one_serves(monkeypatch):
    up = _Upstream(bad={'a'})
    _wire(monkeypatch, up.url, ['b'])
    px = _proxy()
    try:
        status, _body, headers = _post(px.server_address[1], {'model': 'a'})
    finally:
        px.shutdown()
        px.server_close()
        up.close()
    assert status == 200
    assert headers['X-Archeus-Model'] == 'b' and headers['X-Archeus-Attempts'] == '2'
    assert up.seen == ['a', 'b']


def test_every_candidate_malformed_gives_one_502_listing_each_as_an_error(monkeypatch):
    up = _Upstream(bad={'a', 'b', 'c'})
    _wire(monkeypatch, up.url, ['b', 'c'])
    px = _proxy()
    try:
        status, body, _headers = _post(px.server_address[1], {'model': 'a'})
    finally:
        px.shutdown()
        px.server_close()
        up.close()
    assert status == 502
    assert body['error']['type'] == 'failover_exhausted'
    attempts = body['error']['attempts']
    assert [a['model'] for a in attempts] == ['a', 'b', 'c']
    assert all(a['error'] and 'status' not in a for a in attempts)
    assert up.seen == ['a', 'b', 'c']


def test_the_failover_log_is_appended_below_its_cap_and_truncated_past_it(monkeypatch, tmp_path):
    p = tmp_path / 'failover.log'
    monkeypatch.setattr(failover, 'log_path', lambda: str(p))
    p.write_text('old\n', encoding='utf-8')
    failover._emit('first')
    assert p.read_text(encoding='utf-8') == 'old\nfirst\n'
    p.write_bytes(b'x' * (failover._LOG_MAX + 1))
    failover._emit('fresh')
    assert p.read_text(encoding='utf-8') == 'fresh\n'


def test_a_log_that_cannot_be_written_is_swallowed_and_the_line_still_printed(
        monkeypatch, tmp_path, capsys):
    blocker = tmp_path / 'blocker'
    blocker.write_text('x', encoding='utf-8')
    monkeypatch.setattr(failover, 'log_path', lambda: str(blocker / 'failover.log'))
    failover._emit('still printed')
    assert 'still printed' in capsys.readouterr().out


def test_an_empty_primary_model_falls_back_to_the_profile_list_alone():
    assert failover.candidates('', {'failover_models': ['m1', 'm2', 'm1']}) == ['m1', 'm2']
    assert failover.candidates(None, {'failover_models': [' m3 ']}) == ['m3']
