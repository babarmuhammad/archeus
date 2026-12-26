import hashlib
import random
import string
import time

import pytest

from archeus.core.redact import redact

_LOWER = string.ascii_lowercase


@pytest.mark.xfail(strict=True, reason='OWNER Q44: plain lines after a keyword are masked up to _CHAIN_MAX (4000); '
                   'a lower cap would leak the tail of a long wrapped token')
def test_keyword_then_long_run_of_plain_lines_leaves_the_far_lines_unmasked():
    rnd = random.Random(5)
    lines = [''.join(rnd.choice(_LOWER) for _ in range(60)) for _ in range(60)]
    out = redact('token=' + '\n'.join(lines) + '\nend of list')
    assert lines[0] not in out
    assert all(line not in out for line in lines[:10])
    assert lines[-1] in out
    assert out.endswith('\nend of list')


# sha256 of redact() output on the base code (before the span rewrite and the cap change).
_SPAN_INPUT = 'token=ab1\ncd2 ' * 8000
_SPAN_80K = 'token=ab1\ncd2 ' * 80000
_SPAN_8K_SHA = 'ef0c0d77766561c40007a246c05fd38f5b9238a43aec13f165b1445e9fcfa429'
_SPAN_80K_SHA = '8c9f39fe4e3b30ab9a4ac342331924c6a1bd2f0744c765c5e35598d2a7c8bc83'


def test_span_rewrite_output_is_unchanged_for_many_spans():
    out = redact(_SPAN_INPUT)
    assert hashlib.sha256(out.encode('utf-8')).hexdigest() == _SPAN_8K_SHA


def test_80k_spans_rewrite_is_linear_and_output_unchanged():
    start = time.perf_counter()
    out = redact(_SPAN_80K)
    elapsed = time.perf_counter() - start
    assert elapsed < 5, 'redact took %.2f s on 80k spans' % elapsed
    assert hashlib.sha256(out.encode('utf-8')).hexdigest() == _SPAN_80K_SHA
