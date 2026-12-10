"""pv20-fyq1314 (P24 fix, T-2657 F1/F2/F4): mask_detail masks an inline Environment or
Headers value, a shallower indented known label does not release an armed block, and
the TUI detail pane masks `mcp get` output like the GUI does."""

import pytest

from claude_sessions import mcp


def test_inline_environment_value_is_masked():
    out = mcp.mask_detail('Environment: API_KEY=zzinline1\nStatus: ok\n')
    assert 'zzinline1' not in out
    assert 'Environment: API_KEY=[redacted]' in out.splitlines()
    assert 'Status: ok' in out.splitlines()


def test_inline_headers_value_is_masked():
    out = mcp.mask_detail('Headers: Authorization: Bearer zzinlinehdr\n')
    assert 'zzinlinehdr' not in out
    assert 'Headers: Authorization: [redacted]' in out.splitlines()


def test_shallower_indented_known_label_does_not_release_the_block():
    text = ('srv:\n'
            '  Environment:\n'
            '      API_BASE=zzplain7\n'
            ' Status: x\n'
            '      TOKEN=zzafter7\n')
    out = mcp.mask_detail(text)
    assert 'zzplain7' not in out
    assert 'zzafter7' not in out


@pytest.mark.xfail(strict=True, reason='OWNER: the TUI pager shows mcp get values verbatim '
                   '(pinned by test_fyq981 and test_gaps27_cs_mcp_a); recommend routing '
                   '_mcp_detail through mcp.mask_detail as the GUI does')
def test_tui_detail_pane_masks_mcp_get_output(monkeypatch):
    shown = []
    monkeypatch.setattr(mcp, '_mcp_run',
                        lambda args, label, **kw: ('Environment:\n  TOKEN=zztui1\n', False))
    monkeypatch.setattr(mcp, 'pager', lambda crumbs, lines, **kw: shown.extend(lines))
    mcp._mcp_detail('srv')
    assert 'zztui1' not in '\n'.join(shown)
    assert '  TOKEN=[redacted]' in shown
