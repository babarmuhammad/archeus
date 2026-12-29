import pytest

from archeus.core.redact import redact

SECRET = 'hunter2xyz'


@pytest.mark.parametrize('blank', ['  ', '   ', '\t', ' \t', '\t '])
@pytest.mark.parametrize('key', ['password:', 'password=', '"token":', 'api_key ='])
@pytest.mark.parametrize('value', [SECRET, 'ab:cd9'])
def test_value_on_next_line_is_masked_after_separator_and_blanks(key, blank, value):
    assert redact(key + blank + '\n' + value) == key + blank + '\n[redacted]'
