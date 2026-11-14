"""T-1723: branches of claude_sessions/versions.py that no test pins yet.

Strict xfails (source defects, not fixture mistakes):
- versions.py:153   released(): float() on a non-numeric cached 'fetched' raises outside the try.
- versions.py:362   self_released(): the same on the PyPI cache.
- versions.py:166   released(): http.client.HTTPException (BadStatusLine) escapes the except.
- versions.py:371   self_released(): a non-object PyPI reply escapes at versions.py:375.
- versions.py:336   self_install_mode(): a direct_url.json that is JSON but not an object escapes.

No network: urllib.request.urlopen is replaced in-process. The config dir, the clock and
netsafe are tmp_path-backed or replaced. No subprocess.
"""

import http.client
import json
import os
import types
import urllib.request

import pytest

from claude_sessions import config, netsafe, versions

NOW = 1_800_000_000.0

RELEASES = {'dist-tags': {'latest': '9.9.9', 'stable': '9.9.8'},
            'versions': {'9.9.9': {}, '9.9.8': {}}}
PYPI = {'info': {'version': '1.7.0'}}


class _Resp:
    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


@pytest.fixture
def env(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(netsafe, 'install', lambda: None)
    monkeypatch.setattr(versions, 'time', types.SimpleNamespace(time=lambda: NOW))
    calls = []

    def serve(body=None, exc=None):
        def fake(req, timeout=None):
            calls.append(req.full_url)
            if exc is not None:
                raise exc
            return _Resp(json.dumps(body).encode('utf-8'))
        monkeypatch.setattr(urllib.request, 'urlopen', fake)

    return types.SimpleNamespace(calls=calls, serve=serve)


def _write(path, obj):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def test_both_caches_expire_exactly_at_their_ttl(env):
    _write(versions._cache_path(), {'latest': '9.9.8', 'stable': '9.9.8',
                                    'versions': ['9.9.8'],
                                    'fetched': NOW - versions.CACHE_TTL + 1})
    env.serve(RELEASES)
    assert versions.released()['latest'] == '9.9.8'
    assert env.calls == []

    _write(versions._cache_path(), {'latest': '9.9.8', 'stable': '9.9.8',
                                    'versions': ['9.9.8'],
                                    'fetched': NOW - versions.CACHE_TTL})
    assert versions.released()['latest'] == '9.9.9'
    assert len(env.calls) == 1

    _write(versions._self_cache_path(), {'latest': '1.6.0', 'fetched': NOW - versions.SELF_TTL + 1})
    assert versions.self_released()['latest'] == '1.6.0'
    assert len(env.calls) == 1

    _write(versions._self_cache_path(), {'latest': '1.6.0', 'fetched': NOW - versions.SELF_TTL})
    env.serve(PYPI)
    assert versions.self_released()['latest'] == '1.7.0'
    assert len(env.calls) == 2


@pytest.mark.xfail(strict=True, reason=(
    "versions.py:153 float() on a non-numeric cached 'fetched' raises ValueError outside the "
    "try, so released() crashes instead of refetching; jsonstore.load treats corrupt files as absent"))
def test_released_refetches_when_the_cached_timestamp_is_garbage(env):
    _write(versions._cache_path(), {'latest': '1', 'versions': ['1'], 'fetched': 'yesterday'})
    env.serve(RELEASES)
    assert versions.released()['latest'] == '9.9.9'


@pytest.mark.xfail(strict=True, reason=(
    "versions.py:362 float() on a non-numeric cached 'fetched' raises ValueError outside the "
    "try, so self_released() crashes instead of refetching"))
def test_self_released_refetches_when_the_cached_timestamp_is_garbage(env):
    _write(versions._self_cache_path(), {'latest': '1.6.0', 'fetched': 'yesterday'})
    env.serve(PYPI)
    assert versions.self_released()['latest'] == '1.7.0'


@pytest.mark.xfail(strict=True, reason=(
    "versions.py:166 catches URLError, OSError and ValueError only; urllib can raise "
    "http.client.BadStatusLine (an HTTPException), which escapes released()"))
def test_a_malformed_http_reply_keeps_the_cache_and_reports_the_error(env):
    _write(versions._cache_path(), {'latest': '1', 'versions': ['1'], 'fetched': NOW - 10 ** 6})
    env.serve(exc=http.client.BadStatusLine('not an http reply'))
    out = versions.released()
    assert out['error']
    assert out['versions'] == ['1']


@pytest.mark.xfail(strict=True, reason=(
    "versions.py:375 calls .get on a PyPI reply that is a JSON list; AttributeError is not "
    "caught by the except at versions.py:371, so self_released() raises"))
def test_a_pypi_reply_that_is_not_an_object_is_reported_not_raised(env):
    env.serve([1, 2])
    out = versions.self_released(refresh=True)
    assert out['error']
    assert out['latest'] == ''


class _Dist:
    version = '1.6.0'

    def __init__(self, direct_url, root):
        self._direct = direct_url
        self._root = root

    def read_text(self, name):
        return self._direct if name == 'direct_url.json' else None

    def locate_file(self, name):
        return os.path.join(self._root, name)


@pytest.mark.xfail(strict=True, reason=(
    "versions.py:336 calls .get on json.loads(direct_url.json); a JSON list raises AttributeError, "
    "and only ValueError is caught at versions.py:338"))
def test_a_direct_url_that_is_json_but_not_an_object_means_not_editable(monkeypatch, tmp_path):
    monkeypatch.delenv('PIPX_HOME', raising=False)
    monkeypatch.setattr(versions, '_dist', lambda: _Dist('[]', str(tmp_path / 'site')))
    assert versions.self_install_mode() == 'pip'


@pytest.mark.parametrize('installed, latest, behind', [
    ('1.9.9', '1.10.0', True),
    ('1.10.0', '1.9.9', False),
    ('1.10.0', '1.10.0', False),
])
def test_self_status_compares_versions_numerically_not_as_text(env, monkeypatch,
                                                              installed, latest, behind):
    monkeypatch.setattr(versions, '_SELF_VER', installed)
    monkeypatch.setattr(versions, 'self_install_mode', lambda: 'pip')
    _write(versions._self_cache_path(), {'latest': latest, 'fetched': NOW})
    st = versions.self_status()
    assert st['update'] is behind
    assert st['current'] is (not behind)
