"""R52 output-side NaN/Infinity probe for the proxy daemons: proxy_base.write_json is
the reply writer of the failover and gateway daemons. The gateway relays a translated
upstream reply through it, so a NaN in an upstream usage field would reach Claude Code
as a bare token, which is not valid JSON.

The reply must parse with a strict parser, or be a clean 5xx.
"""

import io
import json

import pytest

from claude_sessions import proxy_base


def _strict(raw):
    def refuse(token):
        raise ValueError('non-standard JSON token %s' % token)
    return json.loads(raw, parse_constant=refuse)


class _Fake:
    def __init__(self):
        self.wfile = io.BytesIO()
        self.code = None

    def send_response(self, code, *_a):
        self.code = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


@pytest.mark.xfail(strict=True, raises=ValueError,
                   reason='claude_sessions/proxy_base.py:405 write_json encodes with json.dumps at the default '
                          'allow_nan=True, so a NaN in a relayed upstream reply is written as a bare token')
@pytest.mark.parametrize('value', [float('nan'), float('inf')])
def test_a_relayed_reply_with_a_non_finite_number_is_strict_json_or_a_server_error(value):
    fake = _Fake()
    proxy_base.write_json(fake, 200, {'usage': {'input_tokens': value}})
    if fake.code >= 500:
        return
    _strict(fake.wfile.getvalue())
