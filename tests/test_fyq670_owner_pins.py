import pytest

from claude_sessions import automode


@pytest.mark.xfail(strict=True, reason='OWNER: reset cap 5 s (pinned by test_fyq517_rows); '
                   'a reset that rewrites settings.json may need more than 5 s')
def test_reset_cap_leaves_room_for_a_slow_settings_rewrite():
    assert automode._RESET_TIMEOUT >= 15
