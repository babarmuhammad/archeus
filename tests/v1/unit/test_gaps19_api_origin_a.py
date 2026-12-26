"""T-1620 · the uncovered probes of archeus/api/origin.py lines 154-223.

Most of the card's ten probes are already asserted: tests/v1/unit/test_gaps2_api_origin.py
(direct_loopback both ends, CorePathRegistry port types and range, approved for a
non-loopback host and a swapped port, validate_evidence reason and identity bounds) and
tests/v1/unit/test_api_origin.py Q258 (authorize_transport over every OriginClass,
PathClass, credential and tunnel flag, which covers probes 6, 7, 8 and 10) and
tests/v1/unit/test_origin_gaps.py (raw strings for probe 9, the truthiness of the host and
tunnel flags, process_binding None and the generation mismatch for probe 5). This file
writes only the two gaps those files leave open.
"""

from archeus.api import origin

CORE_PORT, PEER_PORT, GEN = 8731, 54321, 'g1'


def _context(local=('127.0.0.1', CORE_PORT), remote=('127.0.0.1', PEER_PORT)):
    return origin.ConnectionContext(object(), local, remote, GEN)


def _evidence():
    return origin.OriginEvidence(origin=origin.OriginClass.USER,
                                 path=origin.PathClass.DIRECT_LOCAL,
                                 identity='process:4124:100.0', process_binding=object(),
                                 accept_generation=GEN, reason='attested')


def test_loopback_accepts_only_v4_and_v6_loopback():
    assert origin._loopback(('127.0.0.1', CORE_PORT)) is True
    assert origin._loopback(('::1', CORE_PORT)) is True
    assert origin._loopback(('::ffff:127.0.0.1', CORE_PORT)) is False
    assert origin._loopback(('10.0.0.5', CORE_PORT)) is False
    assert origin._loopback(None) is False
    assert origin._loopback(('', CORE_PORT)) is False
    assert origin._loopback(()) is False


def test_approved_refuses_a_non_context_and_a_non_evidence():
    registry = origin.CorePathRegistry((CORE_PORT,))
    assert registry.approved(_context(), _evidence()) is True
    assert registry.approved(None, _evidence()) is False
    assert registry.approved(_context(), None) is False
    assert registry.approved(_context(), 'user') is False
