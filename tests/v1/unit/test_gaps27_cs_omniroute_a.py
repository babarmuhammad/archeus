"""T-1864: claude_sessions/omniroute.py edge probes not pinned by the existing
omniroute tests (test_omniroute.py, test_gaps8_omniroute_a/b.py,
test_gaps12_omniroute_a.py, test_gaps21_omniroute_a.py, tests/v1/unit/
test_gaps27_omniroute_a.py).

Covered here: _without_userinfo on odd URLs, odd ports through is_reachable,
non-string and None config values in prepare_launch and context_warning, BOM
and unreadable cache files, and secrets in the refusal text.

Strict xfails name the defect and file:line in their reason. Every network and
process seam is faked; the autouse fixture makes an unfaked urlopen or proc.run
raise a BaseException so no socket or process is ever reached.
"""

import builtins
import json
import os
import time
import urllib.error

import pytest

from claude_sessions import config as c
from claude_sessions import failover
from claude_sessions import omniroute
from claude_sessions import proc

KEY = 'sk-probe-cs-omni-KEY'
BOM = b'\xef\xbb\xbf'
REAL_OPEN = builtins.open


class _NoNetwork(BaseException):
    pass


class _NoProcess(BaseException):
    pass


@pytest.fixture(autouse=True)
def _sealed(monkeypatch, tmp_path):
    def no_net(*a, **k):
        raise _NoNetwork('unfaked urlopen')

    def no_proc(*a, **k):
        raise _NoProcess('unfaked proc.run')

    monkeypatch.setattr(c, 'settings_file', str(tmp_path / 'home' / 'archeus.json'))
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', no_net)
    monkeypatch.setattr(proc, 'run', no_proc)
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: None)


def _launch_seams(monkeypatch):
    monkeypatch.setattr(omniroute, 'is_reachable', lambda *a, **k: False)
    monkeypatch.setattr(omniroute, 'ensure_running', lambda *a, **k: (False, 'could not start OmniRoute'))
    monkeypatch.setattr(c, 'provider_env', lambda prof, model=None: {'ANTHROPIC_BASE_URL': 'http://h'})
    monkeypatch.setattr(failover, 'enabled', lambda prof: False)


def _cache_path(tmp_path):
    p = tmp_path / 'home' / 'omniroute-dead.json'
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- _without_userinfo

@pytest.mark.parametrize('url, expected', [
    ('http://u:p@[::1]:8080/x', 'http://[::1]:8080/x'),
    ('http://host/a@b', 'http://host/a@b'),
    ('http://u:p@host/a@b?x=1', 'http://host/a@b?x=1'),
    ('http://us%40er:p%40ss@host:1/', 'http://host:1/'),
    ('//u:p@host', '//host'),
    ('host:99999', 'host:99999'),
    ('http://u:p@host:abc/', 'http://host:abc/'),
    ('', ''),
    (None, ''),
])
def test_without_userinfo_strips_only_the_netloc_credentials(url, expected):
    assert omniroute._without_userinfo(url) == expected


def test_refusal_hides_password_behind_an_ipv6_host(monkeypatch):
    _launch_seams(monkeypatch)
    with pytest.raises(RuntimeError) as info:
        omniroute.prepare_launch('m', {'kind': 'generic', 'base_url': 'http://u:hunter2@[::1]:1'})
    assert 'hunter2' not in str(info.value)
    assert '[::1]:1' in str(info.value)


@pytest.mark.xfail(strict=True, reason="omniroute.py:129-130 _without_userinfo only rewrites a netloc, so a "
                   "scheme-less base_url keeps its password; prepare_launch:105 prints it in the RuntimeError")
def test_refusal_hides_password_in_scheme_less_base_url(monkeypatch):
    _launch_seams(monkeypatch)
    with pytest.raises(RuntimeError) as info:
        omniroute.prepare_launch('m', {'kind': 'generic', 'base_url': 'admin:hunter2@127.0.0.1:1'})
    assert 'hunter2' not in str(info.value)


@pytest.mark.xfail(strict=True, reason="omniroute.py:129 urlsplit raises ValueError on a malformed IPv6 host, "
                   "so the refusal at :105 escapes as ValueError (the model-not-served signal) instead of RuntimeError")
def test_malformed_ipv6_base_url_is_refused_as_unreachable(monkeypatch):
    _launch_seams(monkeypatch)
    with pytest.raises(RuntimeError):
        omniroute.prepare_launch('m', {'kind': 'generic', 'base_url': 'http://[::1/'})


# ---------------------------------------------------------------- ports

@pytest.mark.parametrize('port', ['99999', 'abc', '-1'])
def test_odd_ports_reach_the_wire_unchanged_and_read_as_unreachable(monkeypatch, port):
    calls = []

    def refuse(req, timeout=None):
        calls.append(req.full_url)
        raise urllib.error.URLError('refused')

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', refuse)
    assert omniroute.is_reachable(f'http://h:{port}') is False
    assert calls == [f'http://h:{port}/v1/models']


# ---------------------------------------------------------------- None and non-string config

def test_prepare_launch_without_a_profile_returns_no_env():
    assert omniroute.prepare_launch('m', None) == ({}, '')


def test_refusal_names_a_none_base_url_as_unset(monkeypatch):
    _launch_seams(monkeypatch)
    with pytest.raises(RuntimeError, match=r'Provider not reachable at \(unset\)'):
        omniroute.prepare_launch('m', {'kind': 'generic', 'base_url': None, 'api_key': None})


@pytest.mark.parametrize('bad', [None, [8192], {'n': 1}])
def test_context_warning_non_scalar_window_falls_back_to_the_floor(bad):
    out = omniroute.context_warning({'kind': 'generic', 'context_tokens': bad}, 40000)
    assert 'num_ctx' in out


@pytest.mark.xfail(strict=True, reason="omniroute.py:589-590 builds the Request outside the try at :594, so a "
                   "non-string base_url raises AttributeError instead of the (ok, model, message) it documents; "
                   "probe_models would abort the whole verify run")
def test_test_live_non_string_base_url_returns_a_failed_verdict():
    ok, used, msg = omniroute.test_live(5, 'm')
    assert ok is False


@pytest.mark.xfail(strict=True, reason="omniroute.py:282 uses the row's owned_by as a dict key, so one catalogue "
                   "row with a list owner raises TypeError and aborts classify_models for every other row")
def test_classify_models_list_owner_does_not_abort_other_rows():
    entries = [
        {'id': 'bad/x', 'owned_by': ['x'], 'context_length': 8, 'capabilities': {'tool_calling': True}},
        {'id': 'ok/y', 'owned_by': 'ok', 'context_length': 8, 'capabilities': {'tool_calling': True}},
    ]
    usable, _, _ = omniroute.classify_models(entries, {'providers': [], 'lockouts': []})
    assert 'ok/y' in [u['id'] for u in usable]


# ---------------------------------------------------------------- cache files: BOM and unreadable

def test_bom_prefixed_cache_file_is_read_for_its_verdicts(tmp_path):
    p = _cache_path(tmp_path)
    p.write_bytes(BOM + json.dumps({'a/gone': {'status': 'gone', 'ts': time.time()}}).encode('utf-8'))
    assert omniroute.load_dead() == {'a/gone': 'gone'}


@pytest.mark.xfail(strict=True, reason="omniroute.py:386 save_dead reads with encoding='utf-8', so a BOM-prefixed "
                   "cache is treated as corrupt and rewritten with only the new rows; load_dead (jsonstore, "
                   "utf-8-sig) sees the same 'gone' verdict, which save_dead then drops")
def test_save_dead_keeps_verdicts_in_a_bom_prefixed_cache(tmp_path):
    p = _cache_path(tmp_path)
    p.write_bytes(BOM + json.dumps({'a/gone': {'status': 'gone', 'ts': time.time()}}).encode('utf-8'))
    omniroute.save_dead([{'id': 'b/works', 'ok': True}])
    rows = json.loads(p.read_text(encoding='utf-8'))
    assert rows['a/gone']['status'] == 'gone'


@pytest.mark.xfail(strict=True, reason="omniroute.py:386-389 save_dead treats an OSError on read (a lock held by "
                   "another process) as an empty cache and rewrites the file, dropping stored verdicts; jsonstore.load "
                   "marks such a file unreadable and does not overwrite it")
def test_save_dead_does_not_rewrite_a_file_it_could_not_read(monkeypatch, tmp_path):
    p = _cache_path(tmp_path)
    p.write_text(json.dumps({'a/gone': {'status': 'gone', 'ts': time.time()}}), encoding='utf-8')

    def locked_for_read(file, mode='r', *a, **k):
        if os.fspath(file) == str(p) and 'r' in mode:
            raise PermissionError(13, 'locked by another process', str(p))
        return REAL_OPEN(file, mode, *a, **k)

    monkeypatch.setattr(omniroute, 'open', locked_for_read, raising=False)
    omniroute.save_dead([{'id': 'b/works', 'ok': True}])
    rows = json.loads(p.read_text(encoding='utf-8'))
    assert rows['a/gone']['status'] == 'gone'


# ---------------------------------------------------------------- secrets in the refusal text

def test_omniroute_refusal_text_never_carries_the_api_key(monkeypatch):
    _launch_seams(monkeypatch)
    with pytest.raises(RuntimeError) as info:
        omniroute.prepare_launch('m', {'kind': 'omniroute', 'base_url': 'http://h:1', 'api_key': KEY})
    assert KEY not in str(info.value)
