"""fyq697: a full-width hyphen before `p` is a mysql `-p` flag, so the curly
quoted password after it is folded and masked whole (Qwen T-2519 F9)."""
from archeus.core import redact


def test_a_full_width_dash_p_flag_masks_the_whole_quoted_password():
    out = redact.redact('mysql -h h －p“hunter2 second”')
    assert 'second' not in out
