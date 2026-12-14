"""fyq1616: the REAL findings of Qwen audit T-9489 (triage-qwen-T-9480-9489.md, pass 14).

1. compact_registry rewrites the registry while a concurrent append is in progress.
2. A failed os.remove of an isolation record is swallowed after the profile is saved torn_down.
3. broker_listener refuses a connection on an exception without logging it.
4. The broker and bridge 500 paths return without logging the exception.
5. send_upstream's response and connection are not closed after the relay.
6. _project_git turns an unexpected exception into the git-cannot-tell answer without logging it.
"""
import http.client
import io
import logging
import os
import secrets
import socket
import threading
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import broker as B
from archeus.node import broker_bridge as W
from archeus.node import broker_listener as L
from archeus.node import isolation
from archeus.node import local
from archeus.node.local import LocalNode
from archeus.node.isolation import IsolationRecord

SECRET = secrets.token_hex(8)     # a runtime value: never a literal in a source line the log may quote


# ── 1. compact_registry keeps an append made while it reads ──

def test_compact_keeps_a_registry_line_appended_while_it_reads(monkeypatch, tmp_path):
    import json
    reg = tmp_path / 'reg.jsonl'
    reg.write_text(json.dumps({'op': 'spawn', 'execution_id': 'e1'}) + '\n', encoding='utf-8')
    monkeypatch.setattr(local, 'run_dir', lambda: str(tmp_path))
    monkeypatch.setattr(local, 'processes_registry', lambda: str(reg))
    node = LocalNode.__new__(LocalNode)
    real_unended = LocalNode.unended
    appenders = []

    def racing_unended():
        rows = real_unended()
        appender = threading.Thread(target=node._registry,
                                    args=({'op': 'spawn', 'execution_id': 'e2'},))
        appenders.append(appender)
        appender.start()
        appender.join(0.5)          # without the lock the append lands here, and the rewrite drops it
        return rows
    monkeypatch.setattr(node, 'unended', racing_unended)
    node.compact_registry()
    for appender in appenders:
        appender.join(5)
    assert '"e2"' in reg.read_text(encoding='utf-8')


# ── 2. a failed record removal is reported, and the next pass retries it ──

def test_a_failed_isolation_record_removal_is_reported_and_retried(monkeypatch, tmp_path):
    path = str(tmp_path / 'e1.json')
    open(path, 'w').close()
    real_remove = os.remove
    refuse = [True]

    def remove(p):
        if p == path and refuse[0]:
            raise OSError('in use')
        real_remove(p)
    obj = object.__new__(isolation.Isolation)
    obj._boundary = object()
    monkeypatch.setattr(isolation, 'isolation_state', lambda execution_id: path)
    monkeypatch.setattr(isolation, '_stored_record', lambda p, execution_id, boundary: {'gen': 3})
    monkeypatch.setattr(isolation.os, 'remove', remove)
    monkeypatch.setattr(obj, '_remove_profile', lambda rec, wait: 'torn_down', raising=False)
    monkeypatch.setattr(obj, '_save', lambda rec: None, raising=False)
    rec = IsolationRecord(execution_id='e1', profile='p', state='quarantined', gen=3,
                          sid='s', owned=True, preexisting=False)
    assert obj._delete_profile(rec, reason='reclaimed') == 'record_kept'
    refuse[0] = False
    assert obj._delete_profile(rec, reason='reclaimed') == 'torn_down'
    assert not os.path.exists(path)


def test_a_failed_record_removal_converges_through_reclaim(monkeypatch, tmp_path):
    path = str(tmp_path / 'e1.json')
    open(path, 'w').close()
    real_remove = os.remove
    refuse = [True]

    def remove(p):
        if p == path and refuse[0]:
            refuse[0] = False
            raise OSError('in use')
        real_remove(p)
    saved, released = {}, []
    obj = object.__new__(isolation.Isolation)
    obj._boundary, obj._released, obj._ledger_seen = object(), set(), {}
    monkeypatch.setattr(isolation, 'isolation_state', lambda execution_id: path)
    monkeypatch.setattr(isolation, '_stored_record', lambda p, execution_id, boundary: {'gen': 3})
    monkeypatch.setattr(isolation.os, 'remove', remove)
    monkeypatch.setattr(obj, '_close_job', lambda execution_id: False, raising=False)
    monkeypatch.setattr(obj, 'release', released.append, raising=False)
    monkeypatch.setattr(obj, '_remove_profile', lambda rec, wait: 'torn_down', raising=False)
    monkeypatch.setattr(obj, '_save', lambda rec: saved.update(state=rec.state, sid=rec.sid),
                        raising=False)
    monkeypatch.setattr(obj, 'record', lambda execution_id: IsolationRecord(
        execution_id=execution_id, profile='p', gen=3, owned=True, preexisting=False,
        state=saved.get('state', 'quarantined'), sid=saved.get('sid', 's')), raising=False)
    entry = {'op': 'quarantined', 'sid': 's', 'reason': 'x'}
    assert obj._reclaim_entry('e1', 1, entry) is False and released == []
    assert obj._reclaim_entry('e1', 2, entry) is True and released == ['e1']
    assert not os.path.exists(path)


def test_send_upstream_closes_the_connection_when_the_request_fails(monkeypatch):
    closed = []

    class Conn:
        def __init__(self, *a, **kw):
            pass

        def request(self, *a, **kw):
            raise OSError('reset')

        def close(self):
            closed.append(True)
    monkeypatch.setattr(http.client, 'HTTPConnection', Conn)
    with pytest.raises(OSError):
        B.send_upstream(B.Upstream('http://127.0.0.1:8080', 'provider_proxy'), ['127.0.0.1'],
                        'POST', '/v1/messages', {}, b'{}', 5)
    assert closed == [True]


# ── 3. broker_listener logs the exception before it refuses ──

def test_broker_listener_logs_the_exception_it_refuses_on(monkeypatch, caplog):
    a, b = socket.socketpair()
    try:
        obj = L._Listener.__new__(L._Listener)
        obj._closed, obj._conns, obj._lock = False, set(), threading.Lock()
        obj.backend = SimpleNamespace(attest=lambda ctx: None, release=lambda ctx, ev: None)
        refused = []
        obj._refused = refused.append

        def boom(ctx, evidence):
            raise RuntimeError(SECRET)
        monkeypatch.setattr(obj, '_admit', boom)
        with caplog.at_level(logging.ERROR):
            obj.handle(a)
        assert refused == ['error']
        assert 'RuntimeError' in caplog.text and SECRET not in caplog.text
    finally:
        b.close()


# ── 4. the broker 500 path logs server side, never into the response ──

class _Transport:
    def __init__(self):
        self.created, self.closed = [], []

    def create(self, name, principal):
        self.created.append((name, principal))
        return 'ep%d' % len(self.created)

    def cancel(self):
        pass

    def launch_bridge(self, endpoint, binding):
        return 4321

    def close(self, endpoint):
        self.closed.append(endpoint)


class _Resp:
    def __init__(self, status=200, headers=(), chunks=(b'ok',), reason='OK'):
        self.status, self.reason, self._h, self._c = status, reason, list(headers), list(chunks)

    def getheaders(self):
        return self._h

    def read1(self, n):
        return self._c.pop(0) if self._c else b''

    def read(self, n):
        data = b''.join(self._c)
        self._c = []
        return data[:n]


_MODEL = 'claude-x'
_KEY = 'sk-ant-api03-UPSTREAM-SECRET'
_BODY = b'{"model":"claude-x","messages":[{"role":"user","content":"hi"}]}'


def _broker(send):
    def default_send(up, addrs, method, path, headers, body, timeout):
        return _Resp(headers=[('content-type', 'application/json')])
    return B.Broker(core_instance='core1', live=lambda bd, d: True,
                    credentials=lambda bd: {'x-api-key': _KEY},
                    upstream_of=lambda a: B.Upstream('https://api.example.com'),
                    transport=_Transport(), send=send or default_send,
                    resolve=lambda host, port: ['93.184.216.34'],
                    limits=B.BrokerLimits(max_requests=100, concurrent=B.POOL))


def _binding():
    return B.BrokerBinding(core_instance='core1', execution_id=ids.new_id('execution'),
                           process_seq=1, principal='archeus.x', route_decision_id='rte_1',
                           account_id='acc_1', harness_id='claude_code', model=_MODEL,
                           upstream=B.Upstream('https://api.example.com'),
                           limits=B.BrokerLimits(max_requests=3))


def _request(token):
    lines = ['POST /v1/messages HTTP/1.1', 'Host: 127.0.0.1:4321',
             'Authorization: Bearer %s' % token, 'Content-Length: %d' % len(_BODY)]
    return io.BytesIO(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1') + _BODY)


def test_a_broker_500_is_logged_server_side_and_its_text_stays_out_of_the_response(caplog):
    def boom(*a):
        raise RuntimeError(SECRET)
    b = _broker(boom)
    token, d, ep, port = b.issue(_binding())[0:4]
    out = []
    with caplog.at_level(logging.ERROR):
        row = b.serve(_request(token), out.append, 'archeus.x')
    body = b''.join(out)
    assert row['status'] == 500 and body == W.local_reply(500, 'Internal Error')
    assert SECRET.encode() not in body
    assert 'RuntimeError' in caplog.text and SECRET not in caplog.text


# ── 4b. the bridge 500 path logs server side ──

def test_a_bridge_500_is_logged_server_side_and_its_text_stays_out_of_the_response(caplog):
    obj = W.Bridge.__new__(W.Bridge)

    def boom(sock):
        raise RuntimeError(SECRET)
    obj._serve = boom
    a, b = socket.socketpair()
    try:
        with caplog.at_level(logging.ERROR):
            obj.serve(a)
        data = b''
        while True:
            chunk = b.recv(4096)
            if not chunk:
                break
            data += chunk
    finally:
        b.close()
    assert data.startswith(b'HTTP/1.1 500 Internal Error')
    assert SECRET.encode() not in data
    assert 'RuntimeError' in caplog.text and SECRET not in caplog.text


# ── 5. the upstream response and its connection are closed after the relay ──

def test_the_upstream_connection_is_closed_after_the_relay():
    closed = []

    class Conn:
        def close(self):
            closed.append('conn')

    resp = _Resp(headers=[('content-type', 'application/json')])
    resp.conn = Conn()
    b = _broker(lambda *a: resp)
    token, d, ep, port = b.issue(_binding())[0:4]
    out = []
    b.serve(_request(token), out.append, 'archeus.x')
    assert closed == ['conn']


# ── 6. _project_git logs an unexpected exception before answering None ──

def test_project_git_logs_an_unexpected_exception_and_answers_none(monkeypatch, tmp_path, caplog):
    def broken(*a, **k):
        raise RuntimeError('core bug in the git call')
    monkeypatch.setattr(local, '_frozen_config', broken)
    with caplog.at_level(logging.ERROR):
        assert local._project_git(str(tmp_path), ['status']) is None
    assert any(r.exc_info and 'core bug in the git call' in str(r.exc_info[1])
               for r in caplog.records)
