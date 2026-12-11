"""fyq1495 (P24 fix, owner Q151 option 3): inside an armed Headers / Environment block, entries
nest one level deeper than the field labels, so every entry value is masked whatever its name,
and a field label at the label depth still prints. Values are marker strings built at run time."""
from claude_sessions import mcp


def test_entry_named_like_a_field_label_is_masked_at_entry_depth():
    value = 'zz' + 'depth' + '1'
    out = mcp.mask_detail(f'  Headers:\n    Status: {value}\n')
    assert value not in out
    assert '    Status: [redacted]' in out.splitlines()


def test_entry_named_url_or_type_is_masked_at_entry_depth():
    value = 'zz' + 'depth' + '2'
    out = mcp.mask_detail(f'  Environment:\n    URL={value}\n    Type=x\n')
    assert value not in out


def test_field_label_after_an_armed_block_still_prints():
    out = mcp.mask_detail('  Headers:\n    Authorization: zz' + 'depth3' + '\n  Status: ok\n')
    assert '  Status: ok' in out.splitlines()
