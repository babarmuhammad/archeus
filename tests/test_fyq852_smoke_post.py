import importlib
import io
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
SG = importlib.import_module('smoke_gui')


def _post(path, body):
    sent = []
    fake = SimpleNamespace(headers={'Content-Length': str(len(body))}, rfile=io.BytesIO(body),
                           path=path, _j=sent.append)
    SG.H.do_POST(fake)
    return sent


def test_hide_with_an_unparseable_body_is_acked_as_a_failure():
    assert _post('/api/project/hide', b'{not json') == [{'ok': False}]


def test_hide_with_a_parseable_body_is_acked_as_success():
    assert _post('/api/project/hide', b'{"enc": "x", "hidden": true}') == [{'ok': True}]
