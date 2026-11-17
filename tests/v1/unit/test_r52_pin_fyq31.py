"""R52 probe of commands.pin_matches (review note): the iteration count in a stored
PIN record has no upper bound, so a record with 10**9 iterations makes the check run
for minutes. The KDF is replaced by a spy that fails the test instead of running, so
the probe never hangs: a refusal must come before any KDF call.

The entity layer (entities.Device.pin_hash) already allows at most seven digits
(`[1-9][0-9]{4,6}`); the verifier applies the same bound.
"""

import pytest

from archeus.core.application import commands as C


def _record(n):
    return 'pbkdf2_sha256$%s$%s$%s' % (n, '1' * 32, '2' * 64)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='archeus/core/application/commands.py:106-110 pin_matches runs the KDF for any '
                          'iteration count in the stored record, with no bound (10**9 never returns)')
def test_a_record_with_a_huge_iteration_count_is_refused_before_the_kdf(monkeypatch):
    calls = []

    def spy(*args, **kwargs):
        calls.append(args[3])
        raise AssertionError('the KDF ran for %d iterations' % args[3])

    monkeypatch.setattr(C.hashlib, 'pbkdf2_hmac', spy)
    assert C.pin_matches(_record(1000000000), '2468') is False
    assert calls == []
