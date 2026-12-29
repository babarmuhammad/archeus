"""P24 fixes from the versions review: an offline read backs off instead of
re-fetching on every call, and a registry reply has a size bound."""
import io
import json
import time
import urllib.request

import pytest

from harness import Sandbox
from claude_sessions import jsonstore
from claude_sessions import versions as v


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _dead_network(monkeypatch, calls):
    def boom(req, timeout=0):
        calls.append(getattr(req, 'full_url', req))
        raise OSError('no route to host')
    monkeypatch.setattr(urllib.request, 'urlopen', boom)


def test_an_offline_claude_read_fetches_once_inside_the_back_off(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    calls = []
    _dead_network(monkeypatch, calls)
    for _ in range(3):
        out = v.released()
        assert 'no route' in out['error']
    assert len(calls) == 1


def test_an_offline_archeus_read_fetches_once_inside_the_back_off(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    calls = []
    _dead_network(monkeypatch, calls)
    for _ in range(3):
        assert 'no route' in v.self_released()['error']
    assert len(calls) == 1


def test_an_explicit_refresh_still_goes_to_the_network(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    calls = []
    _dead_network(monkeypatch, calls)
    v.released()
    v.released(refresh=True)
    assert len(calls) == 2


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: the registry body is read without a bound. Recommend: read at most '
    '8 MiB (about 80x the ~100 KB npm document) and treat more as a failed fetch. '
    'The bound needs a size argument on the read() fakes in '
    'tests/test_gaps23_versions_a.py (4 fakes take none); owner decides.'))
def test_a_registry_reply_over_the_bound_is_a_failed_fetch(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    pad = 'x' * (8 * 1024 * 1024 + 1)
    doc = ('{"dist-tags":{"latest":"9.9.9"},"versions":{"9.9.9":{}},"pad":"%s"}'
           % pad).encode()
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=0: _Resp(doc))
    out = v.released()
    assert not out.get('latest') and not out.get('versions')
    assert out['error']


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: same unbounded body read as the npm feed; see the test above.'))
def test_a_pypi_reply_over_the_bound_is_a_failed_fetch(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    pad = 'x' * (8 * 1024 * 1024 + 1)
    doc = ('{"info":{"version":"9.9.9"},"pad":"%s"}' % pad).encode()
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=0: _Resp(doc))
    out = v.self_released()
    assert out['latest'] == ''
    assert out['error']


def test_a_stale_cache_inside_the_back_off_is_served_without_a_fetch(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    jsonstore.save(v._cache_path(), {'latest': '2.1.241', 'versions': ['2.1.241'],
                                     'fetched': time.time() - v.CACHE_TTL * 10})
    calls = []
    _dead_network(monkeypatch, calls)
    assert v.released()['latest'] == '2.1.241'
    assert v.released()['latest'] == '2.1.241'
    assert len(calls) == 1
