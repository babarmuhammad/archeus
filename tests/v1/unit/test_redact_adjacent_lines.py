"""Secrets on adjacent lines: rejoining a wrapped token must not swallow the name of the next
line and leave its value bare (fyq1784)."""
import itertools

import pytest

from archeus.core.redact import redact

#: (line, the part that must never be shown)
LINES = [
    ('password: hunter2x', 'hunter2x'),
    ('secret: s3cr3tvalue99', 's3cr3tvalue99'),
    ('API_KEY=abcdefgh12345678', 'abcdefgh12345678'),
    ('export TOKEN=zyxwvuts87654321', 'zyxwvuts87654321'),
    ('"password": "tr0ub4dor"', 'tr0ub4dor'),
    ('Authorization: Bearer q1w2e3r4t5y6u7i8o9', 'q1w2e3r4t5y6u7i8o9'),
    ('ghp_' + 'Ab1' * 12, 'Ab1' * 12),
    ('sk-ant-api03-' + 'xY9_' * 12, 'xY9_' * 12),
    ('123456789:' + 'AAH' + 'q7Z_' * 8, 'q7Z_' * 8),
    ('redis-cli -a pl4inpass', 'pl4inpass'),
    ('mysql -u root -pr00tpw99', 'r00tpw99'),
]


@pytest.mark.parametrize('eol', ['\n', '\r\n', '\n  '])
@pytest.mark.parametrize('size', [2, 3])
def test_no_secret_survives_beside_another(eol, size):
    alone = [(line, s) for line, s in LINES if s not in redact(line)]
    assert len(alone) == len(LINES)                 # each one is masked on a line of its own
    leaks = []
    for combo in itertools.permutations(LINES, size):
        out = redact(eol.join(line for line, _s in combo) + '\nthe end\n')
        # half of a secret is a leak too
        leaks += [(line, out) for line, s in combo if s[-8:] in out or s[:8] in out]
    assert not leaks, (len(leaks), leaks[0])


def test_a_quoted_scoped_password_after_a_secret_is_masked_to_its_quote():
    for q, r in (('"', '"'), ("'", "'"), ('\u201c', '\u201d')):
        for line, _s in LINES:
            out = redact(line + '\nmysql -u root -p%smy secret pass9%s db\n' % (q, r))
            assert 'pass9' not in out and 'secret p' not in out, (line, out)


@pytest.mark.parametrize('eol', ['\n', '\r\n', '\n  '])
@pytest.mark.parametrize('second', [
    'token: abc123xyz9{}def456ghj7', 'export TOKEN=abc123xyz9{}def456ghj7',
    '"token": "abc123xyz9{}def456ghj7"', 'ghp_Ab1Ab1Ab1Ab1{}def456ghj7',
    '123456789:AAHq7Z_q7Z_q7Z_{}def456ghj7_q7Z_q7Z_q7Z_'])
def test_a_wrapped_secret_after_another_is_masked_whole(eol, second):
    for line, _s in LINES:
        out = redact(line + eol + second.format(eol) + '\nthe end\n')
        assert 'def456' not in out and 'ghj7' not in out, (line, out)


@pytest.mark.parametrize('second', ['--token pwd: %s', 'pwd: Bearer %s', 'token: --token %s',
                                    'secret = %s', 'passwd: pwd: %s'])
def test_a_name_taken_for_a_value_does_not_bare_what_it_names(second):
    for first in ('password: hunter2x', 'pwd:k', 'API_KEY=abcdefgh12345678'):
        out = redact(first + '\n' + second % 'Zk9qLm2XvT7pRw4sB8nD' + '\n')
        assert 'Zk9qLm2X' not in out, (first, out)


def test_a_full_width_name_on_the_next_line_does_not_hide_its_value():
    out = redact('password: hunter2x\nｓｅｃｒｅｔ: s3cr3tvalue99\n')
    assert 'hunter2x' not in out and 's3cr3tvalue99' not in out


def test_a_long_line_of_names_after_a_secret_is_read_in_linear_time():
    # each name is a match to the end of the line: read once, not once for every name
    import time
    text = 'password=ab\ncd,password=Cookie: a=' + 'password=' * 9000
    start = time.process_time()
    out = redact(text)
    assert time.process_time() - start < 3 and 'Cookie' not in out


def test_lines_after_the_secrets_stay():
    # a bare word right after a secret may be its wrapped tail and goes with it (Q44): two
    # secrets take no more of the text than one does
    one = redact('password: hunter2x\nplain words here\nand more\n')
    two = redact('password: hunter2x\nsecret: s3cr3tvalue99\nplain words here\nand more\n')
    assert one == two and two.endswith(' words here\nand more\n')
