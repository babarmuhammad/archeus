import pytest

from archeus.core.redact import redact


@pytest.mark.parametrize('text, want', [
    ('mysql -u root -p”Sup3r secret”', 'mysql -u root -p”[redacted]”'),
    ('mysql -u root -p“Sup3r secret” db', 'mysql -u root -p“[redacted]” db'),
    ('mysql -u root –p"Sup3r secret" db', 'mysql -u root –p"[redacted]" db'),
    ('mysql -u root -p＂Sup3r secret＂', 'mysql -u root -p＂[redacted]＂'),
])
def test_curly_double_quotes_are_masked_like_straight_ones(text, want):
    assert redact(text) == want


@pytest.mark.parametrize('text, want', [
    ('mysql -u root -p"Sup3r secret" db', 'mysql -u root -p"[redacted]" db'),
    ("mysql -u root -p'Sup3r secret' db", "mysql -u root -p'[redacted]' db"),
    ('mysql -u root -pSup3r db', 'mysql -u root -p[redacted] db'),
    ('mysql -u root -p"S3cr3t prod" mydb > /tmp/d.sql', 'mysql -u root -p"[redacted]" mydb > /tmp/d.sql'),
    ('curl -H "Authorization: Bearer SYNTHab\\"TAILSYN" x', 'curl -H "Authorization: [redacted]" x'),
    ('password=ab"cd', 'password=[redacted]'),
    ('password=abc”cd', 'password=[redacted]'),
    ('password=abc”!def', 'password=[redacted]'),
    ('mysql -u root -p"say ＂hi＂ now" db', 'mysql -u root -p"[redacted]" db'),
    ('mysql -u root -p"say “hi” now" db', 'mysql -u root -p"[redacted]" db'),
    ('Cookie: a=1; t=“x”; sess=zzz999', 'Cookie: [redacted]'),
    ('token=abc"x"', 'token=[redacted]"'),
    ("mysql -u root -p'don’t tell' db", "mysql -u root -p'[redacted]' db"),
    ("password='don’t tell'", "password='[redacted]'"),
    ('Cookie: pref=it’s; sid=a1b2c3', 'Cookie: [redacted]'),
    ("Cookie: sid=a1b2c3; theme='dark'", 'Cookie: [redacted]'),
])
def test_controls_keep_the_output_they_have_on_base(text, want):
    assert redact(text) == want


@pytest.mark.xfail(strict=True, reason='OWNER: single curly quotes are not folded (U+2019 is also an apostrophe)')
def test_single_curly_quotes_around_a_password_are_masked():
    out = redact('mysql -u root -p‘Sup3r secret’ db')
    assert 'secret' not in out


@pytest.mark.xfail(strict=True, reason='OWNER: residue after a quote is eaten, see the decision note in the verdict')
def test_cookie_attribute_after_a_secret_is_kept():
    assert redact('Cookie: sid=a1b2c3; theme="dark"') == 'Cookie: [redacted]"dark"'
