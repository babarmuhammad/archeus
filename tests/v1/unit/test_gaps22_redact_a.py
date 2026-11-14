"""T-1710: gap probes for archeus/core/redact.py: secrets that could slip through, and
text that must not be over-redacted.

Probes (file: archeus/core/redact.py):
 1. :37    a word ending in `sk-` is not a key: `risk-management` must stay (strict xfail)
 2. :62-63 a quoted value with spaces is one value: no word of it may leak (strict xfail)
 3. :62-63 a value on the line after a bare `password:` is masked (strict xfail)
 4. a token at the tail of a 1 MB text is masked and the text before it is kept
 5. a Bearer header inside JSON-escaped text is masked
 6. URL userinfo and a query-string token are masked, the host is kept
 7. prose naming secrets without a value, and a SHA and a UUID, are left alone

Every secret is assembled at run time from parts, so no token-shaped literal sits in this file.
"""

import pytest

from archeus.core.redact import redact

GH_TOKEN = 'gh' + 'p_' + 'A' * 36
BEARER_TOKEN = 'ab' + 'cdefghij' + '1234'
URL_PASSWORD = 'S3cr' + 'etPa55'
URL_TOKEN = 'abc' + 'def123456'


@pytest.mark.xfail(strict=True, reason="archeus/core/redact.py:37 the sk- key rule has no "
                   "word edge, so the tail of a word like risk-management is masked")
def test_a_word_ending_in_sk_is_not_a_key():
    assert redact('risk-management plan') == 'risk-management plan'


@pytest.mark.xfail(strict=True, reason="archeus/core/redact.py:63 a quoted value stops at its "
                   "first space: the rest of a quoted password leaks")
def test_a_quoted_value_with_spaces_is_masked_whole():
    out = redact('password="correct horse battery"')
    assert 'horse' not in out
    assert 'battery' not in out


@pytest.mark.xfail(strict=True, reason="archeus/core/redact.py:62-63 the value must start on "
                   "the same line as its name, so a block value under `password:` leaks")
def test_a_value_on_the_next_line_under_a_bare_name_is_masked():
    out = redact('password:\n  ' + 'hunter2' + 'hunter2')
    assert 'hunter2hunter2' not in out


def test_a_token_at_the_tail_of_a_megabyte_is_masked_and_the_head_kept():
    head = 'plain prose line with no secret in it ' * 26000
    out = redact(head + GH_TOKEN + ' end')
    assert GH_TOKEN not in out
    assert out.startswith('plain prose line with no secret in it')
    assert out.endswith('[redacted] end')


def test_a_bearer_header_in_json_escaped_text_is_masked_and_its_name_kept():
    text = '{\\"Authorization\\": \\"Bearer ' + BEARER_TOKEN + '\\"}'
    out = redact(text)
    assert BEARER_TOKEN not in out
    assert 'Authorization' in out


def test_url_userinfo_and_a_query_token_are_masked_and_the_host_kept():
    out = redact('https://deploy:' + URL_PASSWORD + '@host.example/x?token=' + URL_TOKEN)
    assert URL_PASSWORD not in out
    assert URL_TOKEN not in out
    assert 'host.example' in out


def test_prose_naming_secrets_and_plain_identifiers_are_left_alone():
    text = ('Rotate the token, reset the password, keep the secret in the vault, '
            'read the cookie policy, bypass the gate, the api key is a noun. '
            'commit ' + '3f2a' * 10 + ' id 3f2a1b4c-0d5e-4f6a-8b7c-9d0e1f2a3b4c')
    assert redact(text) == text
