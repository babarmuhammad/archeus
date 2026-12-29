"""A gateway that answers with a non-object body is reachable, and every error body is released."""

import io
import json
import urllib.error

from claude_sessions import omniroute


def _ok_body(body):
    def fake_urlopen(req, timeout=None):
        return io.BytesIO(body)
    return fake_urlopen


def test_is_reachable_true_when_host_answers_with_a_json_array(monkeypatch):
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', _ok_body(b'[{"id": "a"}]'))
    assert omniroute.is_reachable('http://127.0.0.1:1') is True


def test_is_reachable_true_when_host_answers_with_an_html_page(monkeypatch):
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', _ok_body(b'<html>maintenance</html>'))
    assert omniroute.is_reachable('http://127.0.0.1:1') is True


def test_list_models_releases_the_error_body(monkeypatch):
    body = io.BytesIO(b'{"error": "nope"}')

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, 'err', None, body)

    monkeypatch.setattr(omniroute.urllib.request, 'urlopen', fake_urlopen)
    assert omniroute.list_models('http://127.0.0.1:1') == []
    assert body.closed


def test_list_models_still_reads_a_valid_object(monkeypatch):
    monkeypatch.setattr(omniroute.urllib.request, 'urlopen',
                        _ok_body(json.dumps({'data': [{'id': 'm1'}]}).encode()))
    assert omniroute.list_models('http://127.0.0.1:1') == [('m1', 'm1')]
