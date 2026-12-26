"""R52 duplicate-key probes: a pinned MCP file that names one server twice must not
load (fail closed, as malformed JSON does). The guard is harnesses/base.py `_unique`,
which refuses a repeated field name; `sources._parse` read the file without it, so
json.loads kept the last definition and the approved digest covered both.
Tmp files only.
"""

import hashlib
import json

import pytest

from archeus.core.domain import ids
from archeus.harnesses import hook, sources

DUPLICATE = ('{"mcpServers": {"db": {"command": "first-reviewed"}, '
             '"db": {"command": "second-unreviewed"}}}')


def _take(home, work, opt_ins, pins=()):
    return sources.take(str(home), str(work), opt_ins, recorded_only=(),
                        managed=str(home / 'managed.json'), pins=pins)


@pytest.fixture
def dirs(tmp_path):
    home, work = tmp_path / 'home', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    return home, work


def test_a_pinned_mcp_file_with_a_duplicate_server_name_admits_nothing(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    path.write_text(DUPLICATE, encoding='utf-8')
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    inv = _take(home, work, (('project', 'mcp', 'db'),), pins=(('project', 'mcp', 'db', pin),))
    assert inv['flags']['mcp_servers'] == []
    assert sources.mcp_config(str(home), str(work), [{'owner': 'project', 'name': 'db',
                                                      'digest': pin}]) == {'mcpServers': {}}


def test_a_duplicate_key_is_recorded_as_an_unreadable_file_like_malformed_json(dirs):
    home, work = dirs
    (work / '.mcp.json').write_text(DUPLICATE, encoding='utf-8')
    inv = _take(home, work, ())
    assert [(i['type'], i['error']) for i in inv['items'] if i['type'] == 'unreadable'] == [
        ('unreadable', 'a repeated key: the file is refused whole')]


def test_a_mcp_file_without_duplicates_still_loads_its_servers(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    path.write_text(json.dumps({'mcpServers': {'db': {'command': 'one'}}}), encoding='utf-8')
    pin = hashlib.sha256(path.read_bytes()).hexdigest()
    inv = _take(home, work, (('project', 'mcp', 'db'),), pins=(('project', 'mcp', 'db', pin),))
    assert [s['name'] for s in inv['flags']['mcp_servers']] == ['db']


# ── harnesses/hook.py: Core's answer file ───────────────────────────────────

NONCE = bytes(range(16)).hex()
EXEC_ID = ids.new_id('execution')


def _answer_setup(tmp_path, monkeypatch, body_text):
    """One hook request whose answer file holds `body_text`. The nonce is pinned so the
    answer can echo it; the digest is the hook's own, computed the way run() does."""
    home = tmp_path / 'home'
    cwd = tmp_path / 'work'
    cwd.mkdir(parents=True, exist_ok=True)
    exec_dir = home / 'run' / 'exec' / EXEC_ID
    (exec_dir / 'res').mkdir(parents=True)
    monkeypatch.setattr(hook.os, 'urandom', lambda n: bytes(range(n)))
    monkeypatch.setattr(hook, 'WAIT_S', 0.05)
    tool_input = {'command': 'ls'}
    digest = hook.request_digest({'token': 'hook_' + 'T' * 43, 'tool': 'Bash',
                                  'input': tool_input, 'cwd': str(cwd), 'nonce': NONCE,
                                  'tool_use_id': None, 'seq': 1})
    (exec_dir / 'res' / '1.res.json').write_text(
        body_text.replace('NONCE', NONCE).replace('DIGEST', digest), encoding='utf-8')
    env = {'ARCHEUS_HOME': str(home), 'ARCHEUS_EXECUTION_ID': EXEC_ID,
           'ARCHEUS_HOOK_TOKEN': 'hook_' + 'T' * 43}
    payload = {'tool_name': 'Bash', 'tool_input': tool_input, 'cwd': str(cwd)}
    return payload, env


def test_an_answer_with_a_repeated_decision_key_is_never_an_allow(tmp_path, monkeypatch):
    body = ('{"nonce": "NONCE", "digest": "DIGEST", "decision": "deny", "decision": "allow"}')
    payload, env = _answer_setup(tmp_path, monkeypatch, body)
    kind, _reason = hook.run(payload, env)
    assert kind != 'allow'


def test_an_answer_with_a_repeated_decision_key_is_read_as_no_answer_and_halts(tmp_path,
                                                                              monkeypatch):
    body = ('{"nonce": "NONCE", "digest": "DIGEST", "decision": "allow", "decision": "allow"}')
    payload, env = _answer_setup(tmp_path, monkeypatch, body)
    kind, reason = hook.run(payload, env)
    assert kind == 'halt' and 'did not answer' in reason


def test_a_single_allow_answer_is_still_an_allow(tmp_path, monkeypatch):
    body = '{"nonce": "NONCE", "digest": "DIGEST", "decision": "allow"}'
    payload, env = _answer_setup(tmp_path, monkeypatch, body)
    assert hook.run(payload, env)[0] == 'allow'
