"""Rows of the Qwen pass-15 triage that were verified against the code and fixed (fyq1624).

Each test is red on the base commit (6d222c913) and green after the fix. The last
test pins a current behaviour that is an owner decision and is not changed here.
"""

import ast
import io
import json
import math
import os
import threading
import time

import pytest

from claude_sessions import accounts, automode, config, gateway, gui_api, hooks
from claude_sessions import lessons, loops, sessions, session_menu, store, ui


# ── T-9530 F1: a non-object content block is the client's 400, not an upstream 502 ──

class _Rfile:
    def __init__(self, data):
        self.data = data

    def read(self, n):
        return self.data[:n]


def _handler(body):
    h = gateway._Handler.__new__(gateway._Handler)
    h.path = '/v1/messages'
    h.headers = {'Content-Length': str(len(body))}
    h.rfile = _Rfile(body)
    h.wfile = io.BytesIO()
    h.statuses = []
    h.send_response = h.statuses.append
    h.send_header = lambda *a: None
    h.end_headers = lambda: None
    return h


def test_a_non_object_content_block_is_refused_as_a_client_error(monkeypatch):
    calls = []
    monkeypatch.setattr(gateway._proxy, 'guard', lambda h, key, marker, label: True)
    monkeypatch.setattr(gateway, '_marker_path', lambda: '/marker')
    monkeypatch.setattr(gateway._Handler, '_profile', lambda self: {
        'id': 'p1', 'gateway_target_base_url': 'https://models.example.test/v1'})
    monkeypatch.setattr(gateway._Handler, '_once', lambda self, body, prof, oa: calls.append(body))
    body = json.dumps({'model': 'm', 'messages': [{'role': 'user', 'content': [1]}]}).encode()
    h = _handler(body)
    h.do_POST()
    assert h.statuses[-1] == 400
    assert json.loads(h.wfile.getvalue())['error']['type'] == 'invalid_request_error'
    assert calls == []


# ── T-9530 F2: a number as the new account name is refused by the wire check ──

def test_a_numeric_new_name_is_refused_by_check_params():
    with pytest.raises(gui_api.BadRequest):
        gui_api.check_params({'new': 5})


# ── T-9528 F-03: automode.reset rewrites settings.json, so it takes the settings lock ──

def test_automode_reset_holds_the_settings_lock():
    tree = ast.parse(open(automode.__file__, encoding='utf-8').read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'reset')
    assert any(isinstance(d, ast.Attribute) and d.attr == 'edits_settings'
               for d in fn.decorator_list)


# ── T-9528 F-07: adding a login whose name is taken is refused, not a silent replace ──

def test_adding_a_taken_login_name_is_refused(monkeypatch):
    answers = ['work', '/no/such/dir']
    flashes, saved = [], []
    monkeypatch.setattr(accounts, 'text_input', lambda *a, **k: answers.pop(0))
    monkeypatch.setattr(accounts, 'flash', lambda msg, **k: flashes.append(msg))
    monkeypatch.setattr(config, 'save_settings', lambda s: saved.append(s) or True)
    s = {'accounts': [{'name': 'work', 'dir': 'C:/old'}]}
    accounts._add_account(s)
    assert saved == []
    assert s['accounts'] == [{'name': 'work', 'dir': 'C:/old'}]
    assert flashes == ["Name 'work' already in use"]


# ── T-9531 #2: a non-finite or overflowing cost from the CLI result is 0.0 ──

@pytest.mark.parametrize('cost', ['NaN', '1e400', str(10 ** 400)])
def test_a_non_finite_cost_is_read_as_zero(cost):
    raw = '{"total_cost_usd": %s, "result": "r", "session_id": "s"}' % cost
    value = loops._parse_result(raw)[1]
    assert math.isfinite(value)


# ── T-9531 #3: a write that fails is reported as a write failure, not as already installed ──

def test_a_failed_hook_write_is_not_reported_as_installed(tmp_path, monkeypatch):
    monkeypatch.setattr(hooks, '_save', lambda s, d=None: False)
    monkeypatch.setattr(hooks, '_unreadable', lambda d=None: False)
    ok, msg = hooks.add_hook('Stop', 'echo x', cfgdir=str(tmp_path))
    assert ok is False
    assert msg != 'that hook is already installed'
    assert 'could not be written' in msg


# ── T-9531 #1: a non-numeric lesson confidence does not crash the review screen ──

def test_review_screen_survives_a_non_numeric_confidence(monkeypatch):
    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop()

    monkeypatch.setattr(lessons.memory, 'load_memory', lambda *a, **k: {'entities': [
        {'type': 'lesson', 'name': 'n', 'status': 'pending', 'confidence': 'high'}]})
    monkeypatch.setattr(ui, 'wait_event', stop)
    monkeypatch.setattr(ui, 'flash', lambda *a, **k: None)
    with pytest.raises(Stop):
        lessons.review_screen('C:/proj', 'proj', 'proj')


# ── T-9534 F1: a recent session is found through its harness, not only as a Claude file ──

def test_a_recent_session_is_found_through_its_harness(tmp_path, monkeypatch):
    proj = tmp_path / 'proj'
    proj.mkdir()
    transcript = tmp_path / 'rollout.jsonl'
    transcript.write_text('{}', encoding='utf-8')
    store_file = str(tmp_path / 'last.json')
    entry = {'project_path': str(proj), 'encoded_name': 'enc', 'session_id': 'sid-1',
             'timestamp': 1, 'cfgdir': str(tmp_path)}
    monkeypatch.setattr(sessions, 'last_session_file', store_file)
    monkeypatch.setattr(sessions, '_read_store', lambda p: [entry] if p == store_file else [])
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [])
    monkeypatch.setattr(store, 'session_file',
                        lambda cfgdir, enc, sid: str(tmp_path / 'missing.jsonl'))
    monkeypatch.setattr(store, 'transcript_path', lambda folder, sid: str(transcript))
    found = sessions.load_recent_sessions(5)
    assert [e['session_id'] for e in found] == ['sid-1']


# ── T-9534 F4: a cached stats entry with a non-string model is a cache miss ──

def test_a_stats_cache_with_a_non_string_model_is_a_miss():
    st = {'title': 't', 'preview': 'p', 'count': 1, 'api_errors': 0,
          'models': [5], 'first_ts': None, 'last_ts': None}
    assert sessions._cached_types_ok(st) is False


# ── T-9534 F2: a delete with no transcript path reports that the transcript was not removed ──

def test_a_delete_with_no_transcript_path_reports_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(store, 'transcript_path', lambda folder, sid: '')
    errors = session_menu._delete_session(str(tmp_path), 'sess-1')
    assert errors


# ── pin, T-9560 F1 (OWNER Q345, 2026-12-15: advisory, isolation is the boundary): for a
# non-isolated execution the hook accepts an answer the execution itself wrote into its exec dir
# when it echoes the request nonce and digest ──

def test_pin_a_non_isolated_execution_can_answer_its_own_hook_gate(tmp_path):
    from archeus.harnesses import hook
    home = str(tmp_path / 'home')
    eid = 'exe_' + '0' * 26
    exec_dir = os.path.join(home, 'run', 'exec', eid)
    os.makedirs(os.path.join(exec_dir, 'res'))
    environ = {'ARCHEUS_HOME': home, 'ARCHEUS_EXECUTION_ID': eid, 'ARCHEUS_HOOK_TOKEN': 'tok'}
    req_path = os.path.join(exec_dir, 'req', '1.req.json')

    def answer_as_the_execution():
        for _ in range(200):
            if os.path.exists(req_path):
                break
            time.sleep(0.02)
        with open(req_path, encoding='utf-8') as f:
            req = json.load(f)
        with open(os.path.join(exec_dir, 'res', '%d.res.json' % req['seq']), 'w',
                  encoding='utf-8') as f:
            json.dump({'nonce': req['nonce'], 'digest': hook.request_digest(req),
                       'decision': 'allow', 'reason': ''}, f)

    t = threading.Thread(target=answer_as_the_execution)
    t.start()
    kind, _reason = hook.run({'tool_name': 'Bash', 'tool_input': {'command': 'true'},
                              'cwd': home}, environ)
    t.join()
    assert kind == 'allow'
