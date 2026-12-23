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


def test_a_full_width_name_on_the_next_line_does_not_hide_its_value():
    out = redact('password: hunter2x\nｓｅｃｒｅｔ: s3cr3tvalue99\n')
    assert 'hunter2x' not in out and 's3cr3tvalue99' not in out


def test_lines_after_the_secrets_stay():
    assert redact('password: hunter2x\nsecret: s3cr3tvalue99\nplain words here\n') \
        .endswith('\nplain words here\n')
