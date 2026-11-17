"""R52 probes for archeus/api/server.py, archeus/api/auth.py and archeus/api/origin.py:
the pairing breaker's boundary, step-up reservations counted against the limit, tunnel
host labels and ports, the evidence reason and identity bounds, the path-port registry,
the error translation of a path id, and a malformed bearer that never reads the
database. Fake clocks and fake databases only: no sockets, no OS calls.
"""

from contextlib import contextmanager

import pytest

from archeus.api import auth, origin, server
from archeus.core.application import errors


class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


class _CountingDb:
    def __init__(self):
        self.reads = 0

    @contextmanager
    def read(self):
        self.reads += 1
        yield 'conn'


def _context():
    return origin.ConnectionContext(socket=None, local_endpoint=('127.0.0.1', 7337),
                                    remote_endpoint=('127.0.0.1', 5000), accept_generation='gen_1')


def _evidence(**over):
    base = dict(origin=origin.OriginClass.USER, path=origin.PathClass.DIRECT_LOCAL,
                identity=None, process_binding=object(), accept_generation='gen_1',
                reason='ok')
    base.update(over)
    return origin.OriginEvidence(**base)


@pytest.mark.parametrize('port', [True, False, 0, 65536, '7337', 7337.0])
def test_a_core_path_registry_takes_only_integer_ports_in_range(port):
    with pytest.raises(ValueError):
        origin.CorePathRegistry([port])


def test_a_core_path_registry_takes_the_two_port_edges():
    origin.CorePathRegistry([1, 65535])


@pytest.mark.parametrize('reason,ok', [('a' * 64, True), ('a' * 65, False),
                                       ('ok\n', False), ('Ok', False), ('a-b', False)])
def test_an_evidence_reason_is_one_lowercase_tag_of_at_most_64_characters(reason, ok):
    assert origin.validate_evidence(_context(), _evidence(reason=reason)) is ok


@pytest.mark.parametrize('identity,ok', [('x' * 128, True), ('x' * 129, False), ('', False)])
def test_an_evidence_identity_is_one_to_128_characters_when_given(identity, ok):
    assert origin.validate_evidence(_context(), _evidence(identity=identity)) is ok


def test_the_pairing_breaker_opens_on_the_eleventh_failure_and_answers_the_window_after():
    clock = _Clock()
    codes = auth.PairingCodes(clock=clock)
    for _ in range(auth.PairingCodes.FAIL_LIMIT):
        assert codes.redeem('not-a-code') is None
    with pytest.raises(auth.PairingLocked):
        codes.redeem('not-a-code')
    live = codes.mint({'starter': 'prn_s'})
    with pytest.raises(auth.PairingLocked):
        codes.redeem(live)
    clock.t += auth.PairingCodes.FAIL_WINDOW_S
    assert codes.redeem(live) == {'starter': 'prn_s'}


def test_a_proof_in_flight_counts_toward_the_lockout_with_the_failures():
    s = auth.StepUpFailures()
    for _ in range(auth.StepUpFailures.LIMIT - 1):
        assert s.failed('dvc_1') is False
    assert s.begin('dvc_1') is True
    assert s.begin('dvc_1') is False
    s.end('dvc_1')
    assert s.begin('dvc_1') is True
    assert s.failed('dvc_1') is True


@pytest.mark.parametrize('label,ok', [('a' * 63, True), ('a' * 64, False)])
def test_a_tunnel_host_label_is_at_most_63_characters(label, ok):
    host = label + '.ts.net'
    if ok:
        assert auth.remote_host(host) == host
    else:
        with pytest.raises(ValueError):
            auth.remote_host(host)


@pytest.mark.parametrize('port,ok', [('65535', True), ('65536', False), ('0', False),
                                     ('99999', False)])
def test_a_tunnel_host_port_is_one_to_65535(port, ok):
    host = 'pc.tailnet.ts.net:' + port
    if ok:
        assert auth.remote_host(host) == host
    else:
        with pytest.raises(ValueError):
            auth.remote_host(host)


@pytest.mark.xfail(strict=True, reason="server.py:175 translate echoes a NotFound id "
                                       "unredacted; only the why text is scrubbed (translate)")
def test_a_not_found_id_is_scrubbed_like_a_why_before_the_reply_echoes_it():
    _status, _code, detail, _headers = server.translate(
        errors.NotFound('token=' + 'Abc123xyz9876543'))
    assert 'Abc123xyz9876543' not in detail['id']


def test_a_value_error_naming_a_password_is_scrubbed_before_the_reply():
    status, code, detail, _headers = server.translate(
        ValueError('password=' + 'Hunter2Zq81!'))
    assert (status, code) == (400, 'invalid_request')
    assert 'Zq81' not in detail['why'] and '[redacted]' in detail['why']


@pytest.mark.parametrize('header', [None, '', 'Basic abc', 'Bearer', 'Bearer dev',
                                    'Bearer pair_' + 'x' * 43])
def test_a_malformed_bearer_never_opens_a_database_read(header):
    api = object.__new__(server.Api)
    api.db = _CountingDb()
    assert api.authenticate(header) == (None, None)
    assert api.db.reads == 0
