import pytest

from archeus.core.redact import redact

SECRET = 'hunter2xyz'


@pytest.mark.parametrize('text, out', [
    ('password=\n' + SECRET, 'password=\n[redacted]'),
    ('password=\nabc:def123', 'password=\n[redacted]'),
    ('password=\nab=cd9', 'password=\n[redacted]'),
    ('"token":\n"ab:cd9"', '"token":\n"[redacted]"'),
    # fyq1287 (owner Q116): the first word of prose after a separator line break is accepted loss
    ('set the password:\nThis is an ordinary sentence about the weather today.\n',
     'set the password:\n[redacted] is an ordinary sentence about the weather today.\n'),
])
def test_value_after_separator_is_masked_even_with_inner_separator(text, out):
    assert redact(text) == out


@pytest.mark.parametrize('text', [
    'password=\nuser=bob\n',
    'password=\nDB_HOST=localhost\n',
    'password=\n\n# Heading\nSome text\n',
    'DB_PASSWORD=\nDB_HOST=localhost\n',
    'PASSWORD=\nexport FOO=bar\n',
])
def test_next_line_that_is_a_key_or_prose_is_not_masked(text):
    assert redact(text) == text
