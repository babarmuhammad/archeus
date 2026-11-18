"""Strict xfail probes for the claude_sessions defect hunt (r52, cs-1).

Each probe pins the behaviour a fix must produce. A probe that passes today is
a defect that is still open, so the marker is strict: the day the fix lands
the probe turns into a failure that says the marker must go.
"""

import http.client
import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox  # noqa: E402
from claude_sessions import config, gui, jsonstore  # noqa: E402

#: built at runtime so the file itself carries no literal non-finite token
_INF = 'Infi' + 'nity'


def _serve():
    srv = gui.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _post(srv, path, raw):
    conn = http.client.HTTPConnection('127.0.0.1', srv.server_address[1], timeout=20)
    conn.request('POST', path, body=raw, headers={
        'X-Archeus': gui.TOKEN, 'Content-Type': 'application/json',
        'Host': '127.0.0.1:%d' % srv.server_address[1]})
    resp = conn.getresponse()
    data = resp.read()
    conn.close()
    try:
        return resp.status, json.loads(data or b'{}')
    except ValueError:
        return resp.status, {'raw': data[:200].decode('utf-8', 'replace')}


@pytest.fixture
def server(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    srv = _serve()
    yield srv
    srv.shutdown()
    srv.server_close()


# ── 1. inbound non-finite numbers reach int() and come back as 500 ──

@pytest.mark.xfail(strict=True, reason=(
    'gui.py do_POST json.loads accepts Infinity; int(inf) raises OverflowError, '
    'which gui._api does not map, so /api/memory/toggles answers 500'))
def test_a_post_infinity_is_refused_not_500(server):
    code, _ = _post(server, '/api/memory/toggles',
                    ('{"enc": "", "budget": %s}' % _INF).encode())
    assert 400 <= code < 500


@pytest.mark.xfail(strict=True, reason=(
    'gui_api.api_hooks_label catches IndexError/ValueError/TypeError around '
    'int(index) but not OverflowError, so Infinity answers 500'))
def test_a_hooks_label_infinity_index_is_refused_not_500(server):
    code, _ = _post(server, '/api/hooks/label',
                    ('{"event": "PreToolUse", "index": %s}' % _INF).encode())
    assert 400 <= code < 500


# ── 2. a settings save that did not reach disk is reported as saved ──

@pytest.mark.xfail(strict=True, reason=(
    'gui._api_settings ignores the save_settings result and always returns '
    '{"ok": true}; api_memory_auto_set checks the same result'))
def test_a_settings_save_that_fails_is_not_reported_ok(server, monkeypatch):
    monkeypatch.setattr(config, 'write_atomic', lambda *a, **k: False)
    code, d = _post(server, '/api/settings', b'{"ui_mode": "tui"}')
    assert code >= 400 or d.get('ok') is False


# ── 3. jsonstore quarantines a file another writer has just replaced ──

@pytest.mark.xfail(strict=True, reason=(
    'jsonstore.load moves the file aside on a decode error without checking '
    'it is still the bytes that failed, so a valid file written in the gap is '
    'moved to .corrupt-* and load returns the empty default'))
def test_a_load_keeps_a_file_replaced_during_its_read(tmp_path, monkeypatch):
    path = str(tmp_path / 'state.json')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{"broken": ')
    fresh = {'kept': True}

    real_load = json.load

    def replace_then_fail(fp, *a, **k):
        config.write_json_atomic(path, fresh)
        raise json.JSONDecodeError('Expecting value', '', 0)

    monkeypatch.setattr(jsonstore.json, 'load', replace_then_fail)
    try:
        got = jsonstore.load(path, expect=dict)
    finally:
        monkeypatch.setattr(jsonstore.json, 'load', real_load)
    assert got == fresh


# ── 4. the atomic writer never flushes the temp file to disk ──

@pytest.mark.xfail(strict=True, reason=(
    'config.write_atomic calls os.replace without os.fsync on the temp file, so '
    'a crash after the rename can leave an empty file under the real name'))
def test_a_write_atomic_fsyncs_before_rename(tmp_path, monkeypatch):
    synced = []
    real_fsync = os.fsync
    monkeypatch.setattr(os, 'fsync', lambda fd: (synced.append(fd), real_fsync(fd)))
    assert config.write_atomic(str(tmp_path / 'x.json'), '{}') is True
    assert synced, 'no fsync before os.replace'


# ── 5. owner decision: settings save accepts a null/wrong-typed interval ──

@pytest.mark.xfail(strict=True, reason=(
    'OWNER DECISION (see owner-question text): _api_settings stores any JSON '
    'type for a generic key; auto_memory_interval null persists and makes '
    'GET /api/memory/state answer 500 (int(None) in api_memory_state)'))
def test_a_settings_refuses_a_null_auto_memory_interval(server):
    code, _ = _post(server, '/api/settings', b'{"auto_memory_interval": null}')
    assert 400 <= code < 500
