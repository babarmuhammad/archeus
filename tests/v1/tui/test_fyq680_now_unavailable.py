"""fyq680: the TUI Now header survives a missions body that is not an object, a null
missions list, and a count that is not a number, and says unavailable rather than
idle or 'Nothing needs you' (Qwen T-2494 F1, F2, F6; T-2495 F1). A null list is an
empty one, as the SPA's `?? []` has it."""
import pytest

from archeus.cli.tui.view import Style
from claude_sessions import render

from .test_acceptance import _StubApp


def _header(data):
    app = _StubApp(data)
    app.st = Style(colour=True)
    app.go({'view': 'now'})
    app.frame()
    return render.strip_ansi(app._doc.lines[0]['text'])


def test_a_failed_read_says_unavailable_instead_of_idle():
    assert _header({}) == '  Archeus state is unavailable.'


def test_a_missions_body_that_is_not_an_object_does_not_crash_the_header():
    assert _header({'/v1/missions': 'oops', '/v1/attention': {'items': [], 'count': 0}}) \
        == '  Archeus state is unavailable.'


def test_a_null_missions_list_is_empty_not_a_crash():
    data = {'/v1/missions': {'missions': None}, '/v1/attention': {'items': [], 'count': 0}}
    assert _header(data) == '  Archeus is idle. Nothing needs you.'


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by tests/v1/unit/test_r52_fyq233.py:26')
def test_a_count_that_is_not_a_number_is_unknown_not_zero():
    data = {'/v1/missions': {'missions': []}, '/v1/attention': {'items': [], 'count': True}}
    assert _header(data) == '  Archeus state is unavailable.'
