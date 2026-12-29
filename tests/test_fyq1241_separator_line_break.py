import pytest

from archeus.core.redact import redact

SECRET = 'hunter2SecretValue99'
TOKEN = 'abcd1234efgh5678ijkl9012mnop'


@pytest.mark.parametrize('text, out', [
    ('password=\n' + SECRET, 'password=\n[redacted]'),
    ('password=\n  ' + SECRET + '\n', 'password=\n  [redacted]\n'),
    ('password:\n' + SECRET + '\n', 'password:\n[redacted]\n'),
    ('"token":\n"' + TOKEN + '"\n', '"token":\n"[redacted]"\n'),
    ('api_key: \n' + TOKEN + '\n', 'api_key: \n[redacted]\n'),
    # fyq1287 (owner Q116): the first word of prose after a separator line break is accepted loss
    ('set the password:\nThis is an ordinary sentence about the weather today.\n',
     'set the password:\n[redacted] is an ordinary sentence about the weather today.\n'),
])
def test_value_on_the_line_after_its_separator_is_masked(text, out):
    assert redact(text) == out


@pytest.mark.parametrize('text', [
    'password=\n\n# Heading\nSome text\n',
    'password=\nuser=bob\n',
    'password=\nDB_HOST=localhost\n',
])
def test_separator_line_break_before_a_key_or_prose_is_not_masked(text):
    assert redact(text) == text
