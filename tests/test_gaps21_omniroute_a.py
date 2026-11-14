"""T-1698: claude_sessions/omniroute.py malformed payloads, odd model ids and error
decoding. Candidate probes, not measured coverage.

Not covered by the existing omniroute tests (tests/test_omniroute.py,
tests/test_gaps8_omniroute_a/b.py, tests/test_gaps12_omniroute_a.py):
  list_models and catalog given a 200 body that is valid JSON but not an object
  (lines 166-174, 206-209), a non-numeric context_tokens in the advisory
  (line 136), odd model ids in prepare_launch validation (lines 118-122),
  test_live decoding of an HTTP error body that is not UTF-8 (line 585),
  order_fairly on ids with several slashes or none (lines 352-353), and the
  defaults cli_connections fills in for sparse provider rows (lines 544-547).

Strict xfails (source defects, file:line in each reason):
  omniroute.py:170 list_models, :209 catalog, :136 context_warning. The premise
  is the module's own contract: list_models and catalog degrade to [] and never
  raise, and context_warning is "returned, not raised".

HTTP is faked by replacing urllib.request.urlopen; no socket is opened.
"""

import io
import json
import urllib.error

import pytest

from claude_sessions import config as c
from claude_sessions import omniroute
from claude_sessions import proc


class _Resp:
    def __init__(self, body, headers=None):
        self._body = body
        self.headers = headers or {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _serve(monkeypatch, body, headers=None):
    def fake_urlopen(req, timeout=None):
        return _Resp(body, headers)
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)


def _fake_cli(monkeypatch, stdout):
    monkeypatch.setattr(omniroute.shutil, 'which', lambda name: '/bin/omniroute')

    class _Done:
        pass

    done = _Done()
    done.stdout = stdout
    monkeypatch.setattr(proc, 'run', lambda *a, **k: done)


@pytest.mark.xfail(strict=True, reason=(
    'omniroute.py:170 list_models: a 200 body that is a JSON array raises '
    'AttributeError outside any try; the docstring promises [] on failure'))
def test_list_models_non_object_body_does_not_raise(monkeypatch):
    _serve(monkeypatch, b'["x"]')
    assert isinstance(omniroute.list_models('http://127.0.0.1:1', ''), list)


@pytest.mark.xfail(strict=True, reason=(
    'omniroute.py:209 catalog: a non-object entry in data raises AttributeError '
    'in the filter comprehension instead of degrading like the unreachable path'))
def test_catalog_non_object_entry_does_not_raise(monkeypatch):
    body = json.dumps({'data': [{'id': 'ok/m', 'owned_by': 'p'}, 'junk']}).encode()
    _serve(monkeypatch, body)
    assert isinstance(omniroute.catalog('http://127.0.0.1:1', ''), list)


@pytest.mark.xfail(strict=True, reason=(
    'omniroute.py:136 context_warning: int() of a non-numeric context_tokens '
    'raises ValueError, and prepare_launch (line 123) lets it escape as a model error; '
    'the docstring says the advisory is returned, not raised'))
def test_context_warning_non_numeric_window_does_not_raise():
    prof = {'context_tokens': 'abc'}
    assert isinstance(omniroute.context_warning(prof, 100), str)


def test_prepare_launch_validates_odd_model_ids_exactly(monkeypatch):
    monkeypatch.setattr(omniroute, 'ensure_running', lambda *a, **k: (True, 'running'))
    catalogue = [('openrouter/meta/llama-3.1:free', 'L'), ('a/b/c', 'ABC')]
    monkeypatch.setattr(omniroute, 'list_models', lambda *a, **k: catalogue)
    prof = c.new_profile(id='p', kind='omniroute', model='a/b/c',
                         base_url='http://127.0.0.1:1', api_key='')

    env, warn = omniroute.prepare_launch('openrouter/meta/llama-3.1:free', prof)
    assert isinstance(env, dict) and warn == ''
    omniroute.prepare_launch('a/b/c', prof)

    with pytest.raises(ValueError):
        omniroute.prepare_launch('openrouter/meta/llama-3.1:free ', prof)
    with pytest.raises(ValueError, match='auto/fast'):
        omniroute.prepare_launch('auto/fast', prof)


def test_test_live_decodes_non_utf8_error_body_and_truncates(monkeypatch):
    raw = b'\xff' * 500

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError('http://127.0.0.1:1/v1/messages', 500,
                                     'boom', {}, io.BytesIO(raw))
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)

    ok, used, msg = omniroute.test_live('http://127.0.0.1:1', 'm', '')
    assert ok is False and used == ''
    assert msg == 'HTTP 500: ' + '�' * 200
    assert omniroute.classify_failure(msg) == 'error'


def test_order_fairly_keeps_every_odd_id_exactly_once():
    ids = ['a/b/c', '/lead', 'plain', 'a/x', '', 'b/', 'x:y/z', 'a/b/c/d']
    out = omniroute.order_fairly(ids)
    assert len(out) == len(ids)
    assert sorted(out) == sorted(ids)


def test_cli_test_connection_surfaces_the_error_message(monkeypatch):
    _fake_cli(monkeypatch, '{"valid": false, "error": "bad key"}')
    assert omniroute.cli_test_connection('openai') == (False, 'bad key')


def test_cli_connections_fills_defaults_for_sparse_rows(monkeypatch):
    _fake_cli(monkeypatch, '{"providers": [{"id": "x"}]}')
    assert omniroute.cli_connections() == [
        {'id': 'x', 'provider': '', 'name': '', 'status': 'unknown', 'error': ''}]
