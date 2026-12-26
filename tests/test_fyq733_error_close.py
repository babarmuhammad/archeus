"""T-9416 #8: the HTTP error response is closed once its body is read, not left
for the garbage collector to close."""

import io
import urllib.error

from archeus.cli.tui import client


def test_the_error_response_is_closed_after_its_body_is_read():
    fp = io.BytesIO(b'{"error": "not_found"}')
    e = urllib.error.HTTPError('http://127.0.0.1/', 404, 'Not Found', {}, fp)
    err = client._error(e)
    assert err.code == 'not_found'
    assert fp.closed
