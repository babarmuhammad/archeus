"""P24 MCP detail masking (fyq1286): a colon value at the header's depth must not
release the block, a column-0 header must arm, and a known field label ends the block."""

from claude_sessions import mcp


def test_colon_value_at_environment_depth_stays_masked():
    text = ('  Environment:\n'
            '    API_BASE=zzplain4\n'
            '  TOKEN: zzabc:zzdef123\n'
            '  DSN=pg://u:zzdsnpw9912@h\n'
            '  Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'zzabc' not in out and 'zzdef123' not in out
    assert 'zzdsnpw9912' not in out
    assert '  Status: ok' in out.splitlines()


def test_authorization_line_at_headers_depth_stays_masked():
    text = ('  Headers:\n'
            '    X-Key: zzhdr1\n'
            '  Authorization: Bearer zzauthtok4417\n'
            '  Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'zzauthtok4417' not in out
    assert '  Status: ok' in out.splitlines()


def test_column_zero_environment_header_arms_and_masks_its_values():
    text = ('Environment:\n'
            '    TOKEN_Z=zzcol0val\n'
            'Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'zzcol0val' not in out
    assert 'TOKEN_Z=[redacted]' in out
    assert 'Status: ok' in out.splitlines()


def test_column_zero_headers_header_arms_and_masks_its_values():
    text = ('Headers:\n'
            '    Authorization: zzcol0hdr\n'
            'Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'zzcol0hdr' not in out
    assert 'Status: ok' in out.splitlines()


def test_shallower_known_label_does_not_end_an_armed_block():
    # fyq1376: a label shallower than the block may continue a masked value, so it stays masked
    text = ('srv:\n'
            '  Environment:\n'
            '    API_BASE=zzplain5\n'
            'Command: node\n'
            'Type: stdio\n')
    out = mcp.mask_detail(text)
    assert 'zzplain5' not in out
    assert 'Command: node' not in out
    assert 'Type: stdio' not in out


def test_shallower_unknown_key_line_keeps_the_block_masked():
    text = ('  Environment:\n'
            '    API_BASE=zzplain6\n'
            'Proc-Type: 4,ENCRYPTED\n'
            'zzfakebody8810\n')
    out = mcp.mask_detail(text)
    assert 'zzfakebody8810' not in out
    assert 'Proc-Type: 4,ENCRYPTED' not in out
