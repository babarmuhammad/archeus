import pytest

from archeus.core.redact import redact

SECRET = 'hunter2supersecretvalue'


@pytest.mark.parametrize('text, out', [
    ('password\n  = ' + SECRET + '\n', 'password\n  = [redacted]\n'),
    ('password\r\n  = ' + SECRET + '\n', 'password\r\n  = [redacted]\n'),
    ('password\n\t= ' + SECRET + '\n', 'password\n\t= [redacted]\n'),
])
def test_value_after_a_break_in_the_keyword_is_masked(text, out):
    assert redact(text) == out


@pytest.mark.parametrize('text', [
    'password\n= \n',
    'DB_PASSWORD=\nDB_HOST=localhost\n',
    'PASSWORD=\nexport FOO=bar\n',
])
def test_harmless_keyword_line_pair_is_not_mangled(text):
    assert redact(text) == text
