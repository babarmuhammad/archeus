"""Gap probes, round 27, card T-2110: proxy_base.py guard()/deny() framing and lock
freshness beyond what T-1813 and T-2083 pin, clientstate.py beyond _measure, and
the hookrules.read_stdin_json decode contract.

Strict xfails name the source line they fail on. Request headers are the stdlib's
own http.client.parse_headers over raw bytes, so repeated fields behave as they do
on a live socket. No socket is opened and no process is started; lock and config
files live under tmp_path. Hosts stay loopback literals or .invalid.
"""

import http.client
import io
import json
import os
import types

import pytest

from claude_sessions import clientstate as CS
from claude_sessions import config as _c
from claude_sessions import hookrules
from claude_sessions import proxy_base

PORT = 20137
LABEL = 'probe'
MARKER = '/__archeus_probe__/health'
KEY = 'k'
GOOD = b'Host: 127.0.0.1:%d\r\n' % PORT
EVIL = 'https://evil.invalid'
HUGE = '1' * 401          # json.loads takes it; math.isfinite does not
DEAD_PID = 99999999


@pytest.fixture(autouse=True)
def _pin_settings(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))


def _parse(raw):
    return http.client.parse_headers(io.BytesIO(raw))


class _Handler:
    def __init__(self, headers, path='/v1/messages'):
        self.headers = headers
        self.path = path
        self.server = types.SimpleNamespace(server_address=('127.0.0.1', PORT))
        self.close_connection = False
        self.reads = []
        self.code = None
        self.out = bytearray()
        self.rfile = types.SimpleNamespace(read=self._read)
        self.wfile = types.SimpleNamespace(write=self._write)

    def _read(self, n):
        self.reads.append(n)
        return b''

    def _write(self, b):
        self.out += b
        return len(b)

    def send_response(self, code):
        self.code = code

    def send_header(self, name, value):
        pass

    def end_headers(self):
        pass


def _write_lock(d, text):
    with open(d.lock_path(), 'w', encoding='utf-8') as f:
        f.write(text)


def _daemon():
    return proxy_base.Daemon(LABEL, '--probe')


# ── guard(): browser headers read from real repeated fields ──

def test_guard_admits_repeated_empty_browser_headers_as_absent():
    raw = GOOD + b'Authorization: Bearer k\r\nOrigin: \r\nOrigin: \r\nReferer: \r\n\r\n'
    h = _Handler(_parse(raw))
    assert proxy_base.guard(h, KEY, MARKER, LABEL) is True


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_sessions/proxy_base.py:320-322 reads one copy of each browser header '
    'through headers.get(), the first occurrence; an empty first Origin/Referer/Sec-Fetch '
    'copy hides a second, non-empty one from the browser check'))
def test_guard_refuses_a_browser_header_repeated_after_an_empty_copy():
    for name in ('Origin', 'Referer', 'Sec-Fetch-Site', 'Sec-Fetch-Mode'):
        raw = GOOD + ('Authorization: Bearer k\r\n%s: \r\n%s: %s\r\n\r\n'
                      % (name, name, EVIL)).encode('latin-1')
        h = _Handler(_parse(raw))
        assert proxy_base.guard(h, KEY, MARKER, LABEL) is False, name


# ── deny(): framing of the drain ──

@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_sessions/proxy_base.py:343-351 deny() frames the drain on the first '
    'Content-Length only and never sets close_connection for a conflicting pair; read_body '
    '(:368-369) refuses that framing and closes, so the 403 leaves body bytes on a '
    'keep-alive socket'))
def test_deny_closes_the_connection_when_content_length_conflicts():
    raw = GOOD + b'Content-Length: 0\r\nContent-Length: 500\r\n\r\n'
    h = _Handler(_parse(raw))
    assert proxy_base.deny(h, LABEL, 'bad host') is False
    assert h.close_connection is True


# ── claim and stop: a lock's start time ──

@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_sessions/proxy_base.py:59-63 _started_at() accepts a non-finite JSON '
    'number; claim_spawn (:134) then reads a dead claim started=1e400 as fresh and refuses '
    'to spawn, with no upper bound on the start time'))
def test_claim_spawn_takes_over_a_dead_claim_whose_start_is_infinite(monkeypatch):
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: False)
    d = _daemon()
    _write_lock(d, '{"pid": %d, "port": %d, "started": 1e400, "claim": true}'
                % (DEAD_PID, PORT))
    assert d.claim_spawn(PORT) is True


def test_claim_spawn_replaces_a_dead_claim_whose_start_is_nan(monkeypatch):
    """proxy_base.py:137 re-reads and compares the claim by dict equality. That holds
    only because json returns one shared NaN object; the pin records the outcome."""
    monkeypatch.setattr(proxy_base, 'pid_alive', lambda pid: False)
    d = _daemon()
    _write_lock(d, '{"pid": %d, "port": %d, "started": NaN, "claim": true}'
                % (DEAD_PID, PORT))
    assert d.claim_spawn(PORT) is True
    data = d.read_lock()
    assert data is not None and data['pid'] == os.getpid() and data.get('claim') is True


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_sessions/proxy_base.py:256 stop() tests _started_at() (:59-63) against '
    'READY_TIMEOUT; a claim started=1e400 reads as fresh, so stop() keeps answering '
    '"still starting" and never clears the dead claim'))
def test_stop_clears_a_dead_claim_whose_start_is_infinite():
    d = _daemon()
    _write_lock(d, '{"pid": %d, "port": %d, "started": 1e400, "claim": true}'
                % (DEAD_PID, PORT))
    ok, _msg = d.stop()
    assert ok is True
    assert not os.path.exists(d.lock_path())


# ── clientstate: .claude.json values of the wrong type ──

def _client(tmp_path, text):
    (tmp_path / '.claude.json').write_text(text, encoding='utf-8')
    return str(tmp_path)


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    'defect: claude_sessions/clientstate.py:93 math.isfinite(used) raises OverflowError for '
    'an int beyond float range, so one oversized usageCount in ~/.claude.json takes down '
    'usage_rollup for the whole Usage view'))
def test_usage_rollup_survives_an_oversized_usage_count(tmp_path):
    cfg = _client(tmp_path, '{"skillUsage": {"s": {"usageCount": %s, "lastUsedAt": 0}}}'
                  % HUGE)
    rows = CS.usage_rollup(cfg)['skills']
    assert [r['name'] for r in rows] == ['s']


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    'defect: claude_sessions/clientstate.py:204 _age() calls math.isfinite(ms) before the '
    'bool/number check, so an oversized lastUsedAt raises OverflowError out of usage_rollup'))
def test_usage_rollup_survives_an_oversized_last_used(tmp_path):
    cfg = _client(tmp_path, '{"skillUsage": {"s": {"usageCount": 1, "lastUsedAt": %s}}}'
                  % HUGE)
    rows = CS.usage_rollup(cfg)['skills']
    assert [r['name'] for r in rows] == ['s']


@pytest.mark.xfail(strict=True, raises=OverflowError, reason=(
    'defect: claude_sessions/clientstate.py:258 passes updatedAt to _age() (:204), which '
    'calls math.isfinite on an oversized int and raises OverflowError out of daemon_roster'))
def test_daemon_roster_survives_an_oversized_updated_at(tmp_path):
    (tmp_path / 'daemon').mkdir()
    (tmp_path / 'daemon' / 'roster.json').write_text(
        '{"workers": {}, "updatedAt": %s}' % HUGE, encoding='utf-8')
    got = CS.daemon_roster(str(tmp_path))
    assert got['recognised'] is True


@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_sessions/clientstate.py:93 isinstance(used, (int, float)) accepts bool, '
    'so usageCount true is reported as count True; _age (:204) already rejects bool for '
    'the same reason'))
def test_usage_rollup_treats_a_boolean_count_as_absent(tmp_path):
    cfg = _client(tmp_path, '{"skillUsage": {"s": {"usageCount": true, "lastUsedAt": 0}}}')
    rows = CS.usage_rollup(cfg)['skills']
    assert rows[0]['count'] == 0


def test_usage_rollup_counts_nan_and_infinity_as_zero(tmp_path):
    cfg = _client(tmp_path, '{"skillUsage": {"a": {"usageCount": NaN}, '
                            '"b": {"usageCount": Infinity}, "c": {"usageCount": 3}}}')
    rows = CS.usage_rollup(cfg)['skills']
    assert [(r['name'], r['count']) for r in rows] == [('c', 3), ('a', 0), ('b', 0)]


def test_usage_rollup_reads_boolean_dates_as_no_date(tmp_path):
    cfg = _client(tmp_path, '{"skillUsage": {"s": {"usageCount": 2, "lastUsedAt": true}}, '
                            '"agentLastUsed": {"x": true}}')
    got = CS.usage_rollup(cfg)
    assert got['skills'][0]['last_used'] == ''
    assert got['agents'][0]['last_used'] == ''


def test_client_json_reads_a_utf8_bom_file(tmp_path):
    (tmp_path / '.claude.json').write_bytes(b'\xef\xbb\xbf{"projects": {}}')
    assert CS.client_json(str(tmp_path)) == {'projects': {}}


@pytest.mark.parametrize('raw', [
    b'{"projects": {"x": ',
    b'[1, 2]',
    '{"projects": {}}'.encode('utf-16'),
    b'\xff\xfe\x00',
], ids=['truncated', 'list', 'utf16', 'undecodable'])
def test_client_json_returns_empty_and_leaves_the_users_file_alone(tmp_path, raw):
    p = tmp_path / '.claude.json'
    p.write_bytes(raw)
    assert CS.client_json(str(tmp_path)) == {}
    assert p.read_bytes() == raw
    assert not list(tmp_path.glob('.claude.json.corrupt-*'))


# ── hookrules.read_stdin_json decode contract ──

def test_read_stdin_json_refuses_utf16_with_a_value_error():
    raw = json.dumps({'cwd': '/p'}).encode('utf-16')
    with pytest.raises(ValueError):
        hookrules.read_stdin_json(types.SimpleNamespace(buffer=io.BytesIO(raw)))
