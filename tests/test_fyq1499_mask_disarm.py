"""fyq1499 (P24 fix, F7 and F8 of the fyq1495 triage): a shallower field label closes an armed
Headers / Environment block, and the bidi isolate characters U+2066 to U+2069 are stripped like the
other invisible characters before the label match. Values are marker strings built at run time."""
import pytest

from claude_sessions import mcp


# OWNER (fyq1499 F7): a shallower field label that closes the block would unmask values that the
# fyq1286 / fyq1314 / fyq1376 pins keep masked (a column-0 label may continue a value). Strict xfail
# until the owner picks: keep the fail-safe over-masking, or close the block on a shallower label.
@pytest.mark.xfail(strict=True, reason='OWNER fyq1499 F7: conflicts with fyq1376 column-0 pin')
def test_later_section_after_a_block_prints_its_deeper_values():
    value = 'zz' + 'later' + '1'
    out = mcp.mask_detail('  Headers:\n    Authorization: zz' + 'hdr1' + '\nScope: local\n'
                          '  Command: npx\n    B=' + value + '\n')
    assert value in out.splitlines()[-2]


@pytest.mark.parametrize('code', [0x2066, 0x2067, 0x2068, 0x2069])
def test_bidi_isolate_before_a_secret_label_does_not_dodge_the_match(code):
    value = 'zz' + 'bidi' + str(code % 10)
    out = mcp.mask_detail(chr(code) + 'Environment: TOKEN=' + value + '\n')
    assert value not in out
