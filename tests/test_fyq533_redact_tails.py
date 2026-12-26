"""fyq533: secret tails that the redaction rules let through (Qwen review T-2406 F3, F4, F7, F9).
Every value is synthetic; `TAILSYN` is the part that must never come out."""

import pytest

from archeus.core.redact import redact


@pytest.mark.parametrize('text, out', [
    # a backslash inside a single-quoted flag value
    ("tool --password 'SYNTHab\\'TAILSYN' next", "tool --password [redacted] next"),
    ("tool --token 'SYNTH\\yTAILSYN' next", "tool --token [redacted] next"),
    # a mysql -p value in quotes with a space
    ('mysql -u root -p"SYNTH pw TAILSYN" db', 'mysql -u root -p"[redacted]" db'),
    ("mysql -u root -p'SYNTH pw TAILSYN' db", "mysql -u root -p'[redacted]' db"),
    # a header value cut by an escaped quote or a backslash
    ('curl -H "Authorization: Bearer SYNTHab\\"TAILSYN" x', 'curl -H "Authorization: [redacted]" x'),
    ('Authorization: token SYNTHab\\cdTAILSYN', 'Authorization: [redacted]'),
    # shell quoting glued to a value: every piece is masked
    ("tool --password 'SYNTHa'bbTAILSYN'cc' x", 'tool --password [redacted] x'),
    ("tool --password='SYNTHa'bbTAILSYN'cc' x", "tool --password='[redacted] x"),
])
def test_a_secret_tail_is_masked(text, out):
    assert redact(text) == out


def test_a_quoted_value_ends_at_the_space_after_it():
    assert redact("tool --password 'SYNTHa' && echo ok") == 'tool --password [redacted] && echo ok'
