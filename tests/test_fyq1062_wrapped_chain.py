import random
import string

import pytest

from archeus.core.redact import redact

_ALNUM = string.ascii_letters + string.digits
_BREAKS = ['\n', '\r\n', '\n    ']


def _key(rng, kind):
    if kind == 'sk':
        return 'sk-' + ''.join(rng.choice(_ALNUM) for _ in range(rng.randint(20, 40)))
    if kind == 'ghp':
        return 'ghp_' + ''.join(rng.choice(_ALNUM) for _ in range(rng.randint(20, 40)))
    return ''.join(rng.choice(_ALNUM) for _ in range(rng.randint(40, 60)))


def _cut(rng, key, cuts):
    out, prev = '', 0
    for c in sorted(rng.sample(range(4, len(key) - 4), cuts)) + [len(key)]:
        out += key[prev:c]
        prev = c
        if c != len(key):
            out += rng.choice(_BREAKS)
    return out


@pytest.mark.parametrize('kind', ['sk', 'ghp', 'b64'])
def test_token_cut_into_two_to_five_pieces_leaks_no_run(kind):
    rng = random.Random(1062)
    for trial in range(400):
        key = _key(rng, kind)
        cuts = rng.randint(2, 5)
        text = 'log %d: token=%s end' % (trial, _cut(rng, key, cuts))
        out = redact(text)
        leaked = [key[i:i + 12] for i in range(len(key) - 11) if key[i:i + 12] in out]
        assert not leaked, (text, out)


def test_three_piece_letters_only_token_is_redacted_whole():
    text = 'token=ghp_abcdefghijklmnop\nqrstuvwxyzABCDEF\nGHIJKLMNOPQRSTUV end'
    assert redact(text) == 'token=[redacted] end'
