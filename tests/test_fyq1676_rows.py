"""fyq1676 (pv20 card): owner answers Q420 and Q421.

Q420 (T-9761 1): an attention count that is missing, a boolean or text is unknown, so the
Now headline says the state is unavailable, never "Nothing needs you".
Q421 (T-9840 2): a negative Content-Length is framing the server cannot read; it is
answered 400 and the connection is closed, never treated as a no-body request.
"""

import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import screens as SC
from v1.unit.test_gaps18_api_server_f import _RFile, _handler, _serve
from v1.unit.test_gaps_cli_tui_screens import make_app, render, said


@pytest.mark.parametrize('attention', [
    {'items': []},
    {'count': None, 'items': []},
    {'count': True, 'items': []},
    {'count': '2', 'items': []},
])
def test_an_attention_count_that_is_not_a_number_is_unknown_not_nothing_needs_you(attention):
    app, _core = make_app({endpoints.list_missions(): {'missions': []},
                           endpoints.attention_items(): attention})
    line = said(render(app, SC.now))
    assert 'Archeus state is unavailable.' in line
    assert 'Nothing needs you' not in line


@pytest.mark.parametrize('length', ['-1', '-5'])
def test_a_negative_content_length_is_answered_400_and_the_connection_closed(monkeypatch,
                                                                              length):
    h = _serve(monkeypatch, [('Content-Length', length)], _RFile(b'{}'))
    assert [status for status, _obj, _hdrs in h.answers] == [400]
    assert h.close_connection is True


def test_a_negative_content_length_is_not_a_readable_length():
    assert _handler([('Content-Length', '-5')], _RFile())._length() is None
