"""R52 probes for the harness files without R52 coverage: `archeus/harnesses/sources.py`
(the MCP config reads and the inventory record: BOM, malformed and huge files, a pinned
project file, secrets kept out of the record, arguments with spaces and Unicode, and a
definition that is not an object), `archeus/harnesses/registry.py` (the P9 gate by class
identity and by an exact `is_stub = False`, re-checked at every lookup) and
`archeus/harnesses/sessions.py` (the plain-ref rule and the capability vocabulary).
Fake harness doubles are not probed. Tmp files and in-memory objects only.
"""

import hashlib
import json

import pytest

from archeus.harnesses import registry, sessions, sources
from archeus.harnesses.fake import FakeHarness

_METHODS = ('discover', 'capabilities', 'default_account', 'authenticate', 'start', 'send',
            'pause', 'resume', 'stop', 'inspect', 'status', 'collect_result')
RealAdapter = type('RealAdapter', (), dict(
    {'id': 'real'}, **{m: (lambda self, *a, **k: None) for m in _METHODS}))
SECRET_VALUE = 'sk-' + 'ant-' + 'v' * 24


class SubFake(FakeHarness):
    """A subclass of the fake: a real adapter as far as the gate is concerned."""


def _write(path, text, encoding='utf-8'):
    path.write_bytes(text.encode(encoding))
    return path


def _pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _take(home, work, opt_ins, pins=()):
    return sources.take(str(home), str(work), opt_ins, recorded_only=(), managed=str(
        home / 'managed.json'), pins=pins)


@pytest.fixture
def dirs(tmp_path):
    home, work = tmp_path / 'home', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    return home, work


# ── sources: the MCP files ──────────────────────────────────────────────────

def test_a_byte_order_mark_on_the_mcp_file_is_read_and_the_server_is_admitted(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    path.write_bytes(b'\xef\xbb\xbf' + json.dumps({'mcpServers': {'gh': {'command': 'x'}}})
                     .encode('utf-8'))
    pin = _pin(path)
    inv = _take(home, work, (('project', 'mcp', 'gh'),), pins=(('project', 'mcp', 'gh', pin),))
    assert [s['name'] for s in inv['flags']['mcp_servers']] == ['gh']


def test_a_malformed_mcp_file_admits_no_server_and_says_so(dirs):
    home, work = dirs
    _write(work / '.mcp.json', '{"mcpServers": {"gh": ')
    inv = _take(home, work, (('project', 'mcp', 'gh'),))
    assert inv['flags']['mcp_servers'] == []
    assert any(i['type'] == 'unreadable' and i['error'] == 'not JSON' for i in inv['items'])
    assert [i['status'] for i in inv['items'] if i['name'] == 'gh'] == ['not_found']


def test_an_mcp_file_over_the_read_limit_is_not_read_at_all(dirs, monkeypatch):
    home, work = dirs
    monkeypatch.setattr(sources, 'MAX_READ', 64)
    _write(work / '.mcp.json', json.dumps({'mcpServers': {'gh': {'command': 'x' * 200}}}))
    inv = _take(home, work, (('project', 'mcp', 'gh'),))
    assert inv['flags']['mcp_servers'] == []
    assert any(i.get('error') == 'too large' for i in inv['items'])


def test_a_secret_in_a_server_environment_is_never_in_the_record(dirs):
    home, work = dirs
    (home / '.claude.json').write_text(json.dumps({'mcpServers': {'gh': {
        'command': 'gh-mcp', 'env': {'TOKEN': SECRET_VALUE}}}}), encoding='utf-8')
    inv = _take(home, work, (('account', 'mcp', 'gh'),))
    assert [s['name'] for s in inv['flags']['mcp_servers']] == ['gh']
    assert SECRET_VALUE not in json.dumps(inv)
    assert SECRET_VALUE in json.dumps(sources.mcp_config(str(home), str(work),
                                                         inv['flags']['mcp_servers']))


def test_arguments_with_spaces_and_unicode_reach_the_config_unchanged(dirs):
    home, work = dirs
    args = ['--root', 'C:\\Projects\\My Notes', '--label', 'caf\u00e9 \u65e5\u672c']
    (home / '.claude.json').write_text(json.dumps({'mcpServers': {'fs': {
        'command': 'fs-mcp', 'args': args}}}), encoding='utf-8')
    inv = _take(home, work, (('account', 'mcp', 'fs'),))
    cfg = sources.mcp_config(str(home), str(work), inv['flags']['mcp_servers'])
    assert cfg == {'mcpServers': {'fs': {'command': 'fs-mcp', 'args': args}}}


def test_a_non_object_project_definition_is_never_recorded_as_opted_in(dirs):
    home, work = dirs
    path = work / '.mcp.json'
    _write(path, json.dumps({'mcpServers': {'plain': 'not-an-object'}}))
    pin = _pin(path)
    inv = _take(home, work, (('project', 'mcp', 'plain'),), pins=(('project', 'mcp', 'plain',
                                                                    pin),))
    assert not [i for i in inv['items'] if i['type'] == 'mcp_server' and i['name'] == 'plain'
                and i['status'] == 'opted_in']
    assert 'plain' not in [s['name'] for s in inv['flags']['mcp_servers']]


# ── registry: the P9 gate ───────────────────────────────────────────────────

class _Policy:
    def __init__(self, **attrs):
        for k, v in attrs.items():
            setattr(self, k, v)


def test_a_real_adapter_is_refused_while_policy_has_no_declared_state():
    reg = registry.AdapterRegistry(_Policy())
    with pytest.raises(registry.PolicyStubError):
        reg.register(RealAdapter())


@pytest.mark.parametrize('value', [True, 0, None, 'no'])
def test_only_an_exact_false_declares_a_real_policy(value):
    reg = registry.AdapterRegistry(_Policy(is_stub=value))
    with pytest.raises(registry.PolicyStubError):
        reg.register(RealAdapter())


def test_the_fake_is_admitted_under_a_stub_and_a_subclass_of_it_is_not():
    reg = registry.AdapterRegistry(_Policy(is_stub=True))
    assert reg.register(FakeHarness()).id == 'fake'
    with pytest.raises(registry.PolicyStubError):
        reg.register(SubFake())


def test_swapping_in_a_stub_policy_refuses_an_adapter_already_admitted():
    policy = _Policy(is_stub=False)
    reg = registry.AdapterRegistry(policy)
    reg.register(RealAdapter())
    policy.is_stub = True
    with pytest.raises(registry.PolicyStubError):
        reg.get('real')


def test_a_registry_id_is_unique_and_an_unhashable_lookup_is_a_plain_miss():
    reg = registry.AdapterRegistry(_Policy(is_stub=False))
    reg.register(RealAdapter())
    with pytest.raises(ValueError, match='already registered'):
        reg.register(RealAdapter())
    with pytest.raises(KeyError):
        reg.get(['real'])
    assert reg.ids() == ['real']


def test_something_that_is_not_an_adapter_is_refused_at_registration():
    with pytest.raises(TypeError):
        registry.AdapterRegistry(_Policy(is_stub=False)).register(object())


# ── sessions: refs and capability vocabulary ────────────────────────────────

@pytest.mark.parametrize('ref', ['', '..', 'a/b', 'x..y', 'a\x00b'])
def test_a_session_ref_that_is_a_path_or_empty_is_never_plain(ref):
    assert sessions._plain_ref(ref) is False


@pytest.mark.parametrize('ref', ['abc', 'a-b_c', 'session 7', 'caf\u00e9'])
def test_a_session_ref_naming_one_file_is_plain(ref):
    assert sessions._plain_ref(ref) is True


def test_a_session_ref_that_is_not_text_is_never_plain():
    assert sessions._plain_ref(None) is False and sessions._plain_ref(7) is False


def test_capabilities_keep_only_the_efforts_a_harness_names():
    caps = sessions._caps([], ['low', '', None, 'high'])
    assert caps.efforts == ('low', 'high')
    assert caps.capabilities == frozenset({'interactive', 'resume'})
    assert json.dumps(sorted(caps.capabilities)) == json.dumps(['interactive', 'resume'])
