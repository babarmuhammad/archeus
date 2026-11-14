"""T-1684: round-24 gap probes for `archeus/node/mxc_watchdog_host.py`. Fakes only: the channel
is files under tmp_path, identities and terminations are a fake process table, nothing is
spawned or killed.

  1 a fresh host reports 'idle' while Core lives and 'core gone with nothing watched' once it
    is gone; a stop asked before the first pass makes run() return with no tick and no sleep
  2 a non-numeric or fractional numeric option is refused by the parser, before the closed
    switch or any binding is read

Already pinned and not repeated: closed-host refusal and exit codes (test_gaps12 test_main_*),
malformed identity answers (test_gaps5 tick), channel damage (test_mxc_watchdog_host
test_a_damaged_line_is_never_guessed_past).
"""

import pytest

from archeus.node import mxc_heartbeat as hb
from archeus.node import mxc_ledger
from archeus.node import mxc_watchdog_host as host_mod

CORE_PID, CORE_TIME = 900, 9000


@pytest.fixture
def host_factory(tmp_path, monkeypatch):
    monkeypatch.setattr(hb, 'HEARTBEAT_ENABLED', True)
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')

    def make(*, core_alive):
        table = {CORE_PID: CORE_TIME} if core_alive else {}
        calls = []
        host = host_mod.WatchdogHost(
            channel=hb.Channel(tmp_path / 'chan'), clock=lambda: 100.0, deadline_s=10.0,
            core=(CORE_PID, CORE_TIME), identity_reader=table.get,
            terminate=lambda pid, create_time: calls.append((pid, create_time)) or False,
            engage_sentinel=lambda: calls.append('sentinel') or True, journals=ledger.journals)
        return host, calls

    return make


def test_a_fresh_host_is_idle_while_core_lives_and_ends_idle_once_core_is_gone(host_factory):
    host, calls = host_factory(core_alive=True)
    assert host.tick() == host_mod.IDLE
    report = host.report()
    assert report['reason'] == 'idle'
    assert report['core_stop'] is None and report['sentinel'] is None
    assert host.done() is False

    gone, gone_calls = host_factory(core_alive=False)
    assert gone.tick() == host_mod.IDLE
    assert gone.report()['reason'] == 'core gone with nothing watched'
    assert gone.done() is True
    assert gone_calls == [] and calls == []


def test_run_returns_at_once_when_asked_to_stop_before_its_first_pass(host_factory):
    host, calls = host_factory(core_alive=True)
    naps = []
    report = host.run(0.5, sleep=naps.append, stop=lambda: True)
    assert naps == []
    assert report['state'] == host_mod.IDLE
    assert calls == []


@pytest.mark.parametrize('option, value', [
    ('--deadline-s', 'soon'),
    ('--poll-s', ''),
    ('--core-pid', '900.5'),
])
def test_a_malformed_numeric_option_is_refused_by_the_parser_before_bindings_are_read(
        tmp_path, option, value):
    argv = ['--root', str(tmp_path), '--ledger', str(tmp_path), '--core-pid', '900',
            '--core-create-time', '9000', '--deadline-s', '10', '--poll-s', '1']
    argv[argv.index(option) + 1] = value
    with pytest.raises(SystemExit) as exc:
        host_mod.main(argv, bindings={'switches': {'host': True}})
    assert exc.value.code == 2
