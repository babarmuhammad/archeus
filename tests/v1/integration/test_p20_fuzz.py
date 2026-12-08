"""P20 D12 in CI: tools/fuzz_p20.py with a fixed seed and a small budget. The
large budget is `py tools/fuzz_p20.py --budget N --seed S`, on demand."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import fuzz_p20  # noqa: E402

SEED = 20


def test_no_fuzzed_command_body_is_a_500(tc):
    assert fuzz_p20.fuzz_routes(tc.core.api, tc.token, SEED, 3000) == []


@pytest.mark.xfail(strict=True, reason="OWNER Q75 (fyq1205): canonical now parses tool 'bash' as Bash, "
                   "but tools/fuzz_p20.py PARSED lists only 'Bash', so the oracle flags it; "
                   "recommendation: add 'bash' to PARSED in tools/fuzz_p20.py (outside this card)")
def test_the_canonicaliser_answers_every_fuzzed_call_conservatively():
    assert fuzz_p20.fuzz_canonical(SEED, 10000) == []


def test_the_harness_request_carries_the_headers_the_server_reads(tc):
    tc.core.api.attestor = lambda peer: fuzz_p20.auth.USER
    body = b'{"title": "t", "objective": "o", "idempotency_key": "k-harness"}'
    made = fuzz_p20._Request(tc.core.api, 'POST', '/v1/missions', body, tc.token)
    assert made.wfile.getvalue().startswith(b'HTTP/1.0 200')
