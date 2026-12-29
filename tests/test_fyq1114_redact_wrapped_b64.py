import random
import string

import pytest

from archeus.core.redact import redact

_ALNUM = string.ascii_letters + string.digits
_B64URL = _ALNUM + '-_'
_B64 = _ALNUM + '+/'
_HEX = '0123456789abcdef'


def _run(rng, alphabet, n):
    return ''.join(rng.choice(alphabet) for _ in range(n))


# A value that starts with `-` is not masked after a keyword (an owner item, pinned by the
# strict xfail F11 in test_r52_t2235_a.py), so the first character is never a dash here.
def _token(rng, alphabet, n):
    if alphabet == 'jwt':
        a = n // 3
        return 'eyJ' + _run(rng, _B64URL, a) + '.' + _run(rng, _B64URL, a) + '.' + _run(rng, _B64URL, n - 2 * a)
    if alphabet == 'b64pad':
        return _run(rng, _B64, n - 2) + '=='
    if alphabet == 'hex':
        return _run(rng, _HEX, n)
    return _run(rng, _ALNUM, 1) + _run(rng, _B64URL, n - 1)


def _wrap(token, width):
    return '\n'.join(token[i:i + width] for i in range(0, len(token), width))


_PREFIXES = ['Authorization: Bearer ', 'token=', 'api_key: ', '"access_token": "']


@pytest.mark.parametrize('width', [48, 64, 76, 100])
@pytest.mark.parametrize('alphabet', ['jwt', 'b64pad', 'hex', 'b64url'])
@pytest.mark.parametrize('prefix', _PREFIXES)
@pytest.mark.parametrize('length', [600, 1500, 3000])
def test_wrapped_token_is_masked_on_every_line(width, alphabet, prefix, length):
    rng = random.Random(f'{width}:{alphabet}:{prefix}:{length}')
    body = _wrap(_token(rng, alphabet, length), width)
    closer = '"' if prefix.endswith('"') else ''
    out = redact(prefix + body + closer + '\n\nplain sentence here.')
    survivors = [line for line in body.split('\n') if line in out]
    assert not survivors, out
    assert out.endswith('\n\nplain sentence here.')
