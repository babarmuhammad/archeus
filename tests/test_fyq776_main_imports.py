from claude_sessions import main as main_mod


def test_main_does_not_hold_the_unused_mcp_snapshot_by_value():
    assert not hasattr(main_mod, 'mcp_servers')
