"""pv20-fyq1380 (P24 fix, triage-qwen-r67-1373 F3, triage-qwen-r67-1374 F1 and F2): mask_detail
must not let a line separator inside a value close the armed block, and must read a
BOM or zero-width prefix on every line, not only the first. The column-0 label
case is an OWNER pin: the block-end rule is pinned by test_fyq1314 and test_fyq1376.
"""
import pytest

from claude_sessions import mcp


@pytest.mark.parametrize('sep', ['\u2028', '\u2029', '\u0085', '\x0b', '\x1c'])
def test_a_separator_inside_a_header_value_does_not_close_the_block(sep):
    out = mcp.mask_detail(f'Headers:\n  Authorization: Bearer s1{sep}Status: ok\n  Authorization: s2\n')
    assert 'Bearer' not in out
    assert 'Status' not in out
    assert 's2' not in out


@pytest.mark.parametrize('prefix', ['\ufeff', '\u200b'])
def test_a_prefix_on_a_later_label_line_still_arms_the_block(prefix):
    out = mcp.mask_detail(f'Scope: local\n{prefix}Environment:\n  TOKEN=zzbom3\n')
    assert 'zzbom3' not in out


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a column-0 field label at the block depth ends the armed block, so an indented '
    'value after it prints raw (T-2705 F1). Pinned by test_fyq1314 and test_fyq1376. '
    'Recommendation: the owner decides whether an indented line after a same-depth label '
    'still belongs to the block.'))
def test_owner_same_depth_label_does_not_unmask_a_later_value():
    out = mcp.mask_detail('Environment:\n  TOKEN=zzlab2\nStatus: ok\n  SECRET=zzsec2\n')
    assert 'zzsec2' not in out
