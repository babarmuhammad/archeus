import pytest

from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_ledger
from archeus.node import mxc_watchdog_host as host_mod

CORE_PID, CORE_TIME = 900, 9000


@pytest.mark.xfail(strict=True, reason='OWNER: test_gaps5 tick pins a failed status write as a tick failure')
def test_a_status_file_that_cannot_be_written_does_not_end_the_supervisor(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    host = host_mod.WatchdogHost(
        channel=hb.Channel(tmp_path / 'chan'), clock=lambda: 100.0, deadline_s=10.0,
        core=(CORE_PID, CORE_TIME), identity_reader={CORE_PID: CORE_TIME}.get,
        terminate=lambda pid, create_time: False,
        engage_sentinel=lambda: True, journals=ledger.journals)

    def refuse(status):
        raise OSError('disk full')
    monkeypatch.setattr(host.channel, 'write_status', refuse)
    host.tick()
    assert host.status_failures == 1
