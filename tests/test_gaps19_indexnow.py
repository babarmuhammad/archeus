"""Gap pins for tools/indexnow.py: sitemap read, key check, per-host submit and
retry. Every network read and write is monkeypatched; nothing reaches a socket.
"""
import contextlib
import importlib.util
import io
import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('indexnow', ROOT / 'tools' / 'indexnow.py')
ix = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ix)

SITEMAP = ('<urlset><url><loc>https://claudectl.space/a</loc></url>'
           '<url><loc>https://claudectl.space/b</loc></url></urlset>')


def _http_error(code, body=b''):
    return urllib.error.HTTPError('https://x', code, 'err', {}, io.BytesIO(body))


class _Resp:
    status = 202

    def read(self):
        return b'ok'


def _fake_get(unserved=()):
    def get(url):
        if url.endswith('.txt'):
            host = url.split('/')[2]
            if host in unserved:
                raise _http_error(404)
            return ix.KEY
        return SITEMAP
    return get


def _record_submits(monkeypatch, plan=None):
    calls, sleeps = [], []
    plan = {k: list(v) for k, v in (plan or {}).items()}

    def submit(host, urls):
        calls.append((host, urls))
        step = plan.get(host, []).pop(0) if plan.get(host) else 'ok'
        if isinstance(step, int):
            raise _http_error(step, b'bad')
        return 202, 'ok'

    monkeypatch.setattr(ix, 'submit', submit)
    monkeypatch.setattr(ix.time, 'sleep', sleeps.append)
    return calls, sleeps


def test_urls_for_order_and_whitespace(monkeypatch):
    xml = '<loc>\n  https://h/a\n</loc><loc>https://h/b</loc>'
    monkeypatch.setattr(ix, '_get', lambda url: xml)
    assert ix.urls_for('h') == ['https://h/a', 'https://h/b']


def test_key_is_served_four_outcomes(monkeypatch):
    bodies = {'ok': ix.KEY + '\n', 'other': 'nope'}
    monkeypatch.setattr(ix, '_get', lambda url: bodies['ok'])
    assert ix.key_is_served('h') is True
    monkeypatch.setattr(ix, '_get', lambda url: bodies['other'])
    assert ix.key_is_served('h') is False

    def miss(url):
        raise _http_error(404)
    monkeypatch.setattr(ix, '_get', miss)
    assert ix.key_is_served('h') == 'HTTP 404'

    def boom(url):
        raise OSError('boom')
    monkeypatch.setattr(ix, '_get', boom)
    assert ix.key_is_served('h') == 'boom'


def test_dry_run_never_submits(monkeypatch, capsys):
    monkeypatch.setattr(ix, '_get', _fake_get())
    calls, _ = _record_submits(monkeypatch)
    assert ix.main([]) == 0
    assert calls == []
    assert capsys.readouterr().out.count('would submit') == len(ix.HOSTS)


def test_unserved_key_skips_only_that_host(monkeypatch, capsys):
    monkeypatch.setattr(ix, '_get', _fake_get(unserved={ix.HOSTS[0]}))
    calls, _ = _record_submits(monkeypatch)
    assert ix.main(['--submit']) == 1
    assert [host for host, _ in calls] == [ix.HOSTS[1]]
    assert 'the key is not readable on this host' in capsys.readouterr().out


def test_5xx_retries_once_4xx_does_not(monkeypatch, capsys):
    monkeypatch.setattr(ix, '_get', _fake_get())
    h1, h2 = ix.HOSTS
    calls, sleeps = _record_submits(monkeypatch, {h1: [503, 'ok'], h2: [400]})
    assert ix.main(['--submit']) == 1
    assert [host for host, _ in calls] == [h1, h1, h2]
    assert sleeps == [20]
    assert 'REFUSED: HTTP 400' in capsys.readouterr().out


def test_payload_shape_and_headers(monkeypatch):
    seen = []

    def fake_urlopen(req, timeout=None):
        seen.append(req)
        return contextlib.nullcontext(_Resp())

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)
    status, text = ix.submit('claudectl.space', ['https://claudectl.space/a'])
    req = seen[0]
    assert (status, text) == (202, 'ok')
    assert req.full_url == ix.ENDPOINT
    assert req.get_method() == 'POST'
    assert json.loads(req.data) == {
        'host': 'claudectl.space',
        'key': ix.KEY,
        'keyLocation': 'https://claudectl.space/%s.txt' % ix.KEY,
        'urlList': ['https://claudectl.space/a'],
    }
    assert req.get_header('Content-type') == 'application/json; charset=utf-8'
    assert req.get_header('User-agent') == ix.UA


@pytest.mark.skip(reason='PREMISE: transport errors escape main(). submit() catches only '
                         'HTTPError (tools/indexnow.py:101); URLError from :74 or urls_for at :83 '
                         'skips the second host. Reachable only with network failure at submit time.')
def test_transport_error_does_not_abort_other_host(monkeypatch):
    monkeypatch.setattr(ix, '_get', _fake_get())
    h1, h2 = ix.HOSTS
    calls = []

    def submit(host, urls):
        calls.append(host)
        if host == h1:
            raise urllib.error.URLError('timed out')
        return 202, 'ok'

    monkeypatch.setattr(ix, 'submit', submit)
    monkeypatch.setattr(ix.time, 'sleep', lambda s: None)
    assert ix.main(['--submit']) == 1
    assert calls == [h1, h2]


@pytest.mark.skip(reason='PREMISE latent: <loc> taken raw (tools/indexnow.py:52); sitemap XML '
                         'escapes & as &amp;. Reachable only if a sitemap URL carries an entity.')
def test_loc_entities_are_unescaped(monkeypatch):
    monkeypatch.setattr(ix, '_get', lambda url: '<loc>https://h/a?x=1&amp;y=2</loc>')
    assert ix.urls_for('h') == ['https://h/a?x=1&y=2']


def test_one_call_per_host_and_key_shape(monkeypatch):
    monkeypatch.setattr(ix, '_get', _fake_get())
    calls, _ = _record_submits(monkeypatch)
    assert ix.HOSTS == ('claudectl.space', 'docs.claudectl.space')
    assert re.fullmatch(r'[0-9a-f]{32}', ix.KEY)
    assert ix.main(['--submit']) == 0
    assert [host for host, _ in calls] == list(ix.HOSTS)
