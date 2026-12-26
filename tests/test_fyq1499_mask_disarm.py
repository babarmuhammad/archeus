"""fyq1499 (P24 fix, F8 of the fyq1495 triage): the bidi isolate characters U+2066 to U+2069 are
stripped like the other invisible characters before the label match. F7 (an armed block never
disarms) stays as the fail-safe the fyq1286, fyq1314 and fyq1376 pins hold: owner Q161, 2026-12-12.
Values are marker strings built at run time."""
import pytest

from claude_sessions import mcp


@pytest.mark.parametrize('code', [0x2066, 0x2067, 0x2068, 0x2069])
def test_bidi_isolate_before_a_secret_label_does_not_dodge_the_match(code):
    value = 'zz' + 'bidi' + str(code % 10)
    out = mcp.mask_detail(chr(code) + 'Environment: TOKEN=' + value + '\n')
    assert value not in out
