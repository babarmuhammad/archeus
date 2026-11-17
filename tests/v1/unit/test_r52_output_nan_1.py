"""R52 output-side NaN/Infinity probe: the archeus API reply encoder (api/server.py,
_respond) must never write a bare NaN or Infinity. json.dumps writes them by default,
which is not valid JSON: browsers' JSON.parse and the TUI client reject the reply.

The reply must parse with a strict parser (any NaN, Infinity or -Infinity token
raises), or be a clean 5xx.
"""

import io
import json

import pytest

from archeus.api import server as S


def _strict(raw):
    def refuse(token):
        raise ValueError('non-standard JSON token %s' % token)
    return json.loads(raw, parse_constant=refuse)


class _Fake:
    def __init__(self):
        self.wfile = io.BytesIO()
        self.code = None
        self.command = 'GET'
        self.close_connection = False

    def send_response(self, code, *_a):
        self.code = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


@pytest.mark.xfail(strict=True, raises=ValueError,
                   reason='archeus/api/server.py:390 _respond writes json.dumps with the default allow_nan=True, '
                          'so a NaN or Infinity in a reply is emitted as a bare token')
@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')])
def test_a_reply_with_a_non_finite_number_is_strict_json_or_a_server_error(value):
    fake = _Fake()
    S.Handler._respond(fake, 200, {'usage': {'cost_usd': value}}, None)
    body = fake.wfile.getvalue()
    if fake.code >= 500:
        return
    _strict(body)
