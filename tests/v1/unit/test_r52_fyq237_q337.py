"""Owner round 52, Q337: the four stored-timestamp readers take a seven-digit fraction
(a valid RFC 3339 time) and must read it as a time, as archeus/core/domain/instants.py
already does. Python 3.10's fromisoformat refuses it, so these readers used to give up.
"""

from archeus.core.application import authorization
from claude_sessions import statusline, transcripts, usage

SEVEN = '2026-11-23T10:00:00.1234567Z'


def test_q337_a_seven_digit_fraction_is_a_time_in_claude_sessions():
    assert transcripts.iso_to_epoch(SEVEN) is not None
    assert statusline._iso_age(SEVEN) is not None
    assert usage._fmt_reset(SEVEN) != '?'


def test_q337_b_seven_digit_fraction_is_a_valid_expiry():
    assert authorization._expiry(SEVEN) == '2026-11-23T10:00:00.123Z'
