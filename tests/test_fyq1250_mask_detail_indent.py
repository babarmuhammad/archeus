"""P24 MCP detail masking (fyq1250): tab and no-break-space indentation and a
same-indent continuation line inside an Environment or Headers block."""

from claude_sessions import mcp


def test_tab_indented_environment_block_is_masked():
    text = ('srv:\n'
            '\tScope: Local config\n'
            '\tEnvironment:\n'
            '\t\tPEM_KEY=-----BEGIN\n'
            '\t\tFAKEPEMLINE7749\n'
            '\tStatus: ok\n')
    out = mcp.mask_detail(text)
    assert 'FAKEPEMLINE7749' not in out
    assert 'PEM_KEY=[redacted]' in out
    assert '\tStatus: ok' in out.splitlines()


def test_nbsp_indented_environment_block_is_masked():
    text = ('srv:\n'
            '  Environment:\n'
            '    TOKEN_X=zzsecretnbsp5521\n'
            '  Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'zzsecretnbsp5521' not in out
    assert 'TOKEN_X=[redacted]' in out
    assert '  Status: ok' in out.splitlines()


def test_same_indent_continuation_line_is_masked():
    text = ('  Environment:\n'
            '    API_BASE=zzplain1\n'
            '  FAKECONT3381\n'
            '  Status: ✓ Connected\n')
    out = mcp.mask_detail(text)
    assert 'FAKECONT3381' not in out
    assert '  Status: ✓ Connected' in out.splitlines()


def test_tab_indented_pem_body_under_space_header_is_masked():
    text = ('  Environment:\n'
            '\t-----BEGIN FAKE\n'
            '\tFAKEPEMBODY1148\n'
            '  Status: ok\n')
    out = mcp.mask_detail(text)
    assert 'FAKEPEMBODY1148' not in out
    assert '  Status: ok' in out.splitlines()


def test_ordinary_next_key_at_same_indent_stays_printed():
    text = ('  Environment:\n'
            '    API_BASE=zzplain2\n'
            '  Command: npx\n')
    out = mcp.mask_detail(text)
    assert '  Command: npx' in out.splitlines()


def test_tab_indented_value_is_masked_and_next_key_stays_printed():
    text = ('\tEnvironment:\n'
            '\t\tAPI_BASE=zzplain3\n'
            '\tCommand: npx\n')
    out = mcp.mask_detail(text)
    assert 'zzplain3' not in out
    assert '\tCommand: npx' in out.splitlines()
