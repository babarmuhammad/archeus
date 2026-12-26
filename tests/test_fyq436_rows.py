"""Triage r56 rows built in fyq436 (G11: attest stamps accepted_at before the OS reads)."""

from archeus.node.attest import PeerOwner, ProcessInfo, attest_owner, binding_valid

PORT = 54321
PID = 4124
GOOD = ProcessInfo(alive=True, creation_time=100.0,
                   ancestors=('wxc-exec', 'services.exe'), in_core_job=True)


def test_accepted_at_is_stamped_before_the_process_read_so_a_slow_read_expires_the_binding():
    now = [1000.0]

    def slow_read(pid):
        now[0] += 100.0
        return GOOD

    result = attest_owner(remote_port=PORT, resolve_owner=lambda port: PeerOwner(pid=PID),
                          read_process=slow_read, clock=lambda: now[0])
    assert result.ok and result.binding.accepted_at == 1000.0

    recheck = binding_valid(result.binding, read_process=lambda pid: GOOD,
                            clock=lambda: 1100.0, max_age_s=60.0)
    assert not recheck.ok and recheck.failures == ('expired',)
