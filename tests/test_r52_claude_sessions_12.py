"""R52 output-side NaN/Infinity probe: the GUI reply encoder (gui._Handler._send) must
never write a bare NaN or Infinity. json.dumps writes them by default; browsers'
JSON.parse rejects the whole reply. A stored upstream NaN (for example a model's
context length from the catalogue) reaches this encoder through the UI.

The reply must parse with a strict parser, or be a clean 5xx.
"""

import io
import json

import pytest

from claude_sessions import gui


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
                   reason='claude_sessions/gui.py:561 _send encodes with json.dumps at the default '
                          'allow_nan=True, so a NaN or Infinity in a reply is written as a bare token')
@pytest.mark.parametrize('value', [float('nan'), float('inf'), float('-inf')])
def test_a_gui_reply_with_a_non_finite_number_is_strict_json_or_a_server_error(value):
    fake = _Fake()
    gui._Handler._send(fake, 200, {'context': value})
    if fake.code >= 500:
        return
    _strict(fake.wfile.getvalue())
