"""fyq782 OWNER pins: each review fix below changes a pinned test, so the fix waits for an owner
ruling. Each strict xfail states the behaviour the review asks for; it turns into a failure
(and must be removed) once the owner rules in favour of the change. Pins are never rewritten."""
import pytest

from archeus.node import mxc, mxc_heartbeat as hb, mxc_watchdog as wd
from claude_sessions import agents, checkpoints


@pytest.mark.xfail(strict=True, reason=(
    'OWNER fyq782 T-9354 F2: select_session_agents returns [] when the library is empty, and '
    'session_menu saves [] as an explicit "no agents". Fixing it changes the pinned '
    'tests/test_tui_agents.py::test_select_empty_library_returns_empty (asserts res == []).'))
def test_an_empty_library_is_not_an_explicit_none(monkeypatch):
    monkeypatch.setattr(agents, 'list_categories', lambda: [])
    monkeypatch.setattr(agents, 'flash', lambda *a, **k: None)
    assert agents.select_session_agents('proj', ['01-core/rev']) is None


@pytest.mark.xfail(strict=True, reason=(
    'OWNER fyq782 T-9353 F8: a bare WatchdogProxy.report() quotes sorted(refused)[0], not the '
    'latest launch. Fixing it changes the pinned tests/v1/unit/test_gaps2_node_mxc_heartbeat.py::'
    'test_the_first_refusal_reported_is_the_lowest_refused_id (asserts the lowest refused id).'))
def test_a_bare_report_quotes_the_latest_launch_refusal(tmp_path):
    class Clock:
        now = 100.0

        def __call__(self):
            return self.now

    clock = Clock()
    channel = hb.Channel(tmp_path / 'chan')
    proxy = hb.WatchdogProxy(channel, clock, max_age_s=5.0)
    job = lambda name: {'execution_id': name, 'pid': 41, 'create_time': 900, 'job_ref': 'h'}
    channel.write_status({'at': clock.now, 'state': wd.ARMED, 'recorded': [], 'rejected': {}})
    proxy.record(job('exec-a'))
    proxy.record(job('exec-b'))
    channel.write_status({'at': clock.now, 'state': wd.ARMED, 'recorded': ['exec-a', 'exec-b'],
                          'rejected': {'exec-a': 'reason for a', 'exec-b': 'reason for b'}})
    assert 'the host refused exec-b: reason for b' in proxy.report()['reason']


@pytest.mark.xfail(strict=True, reason=(
    'OWNER fyq782 T-9355 #10: checkpoints._VER takes 8 to 64 hex digits. Tightening it to the 16 '
    'that _key() writes changes the pinned tests/v1/unit/test_gaps27_cs_checkpoints_a.py::'
    'test_version_names_accept_key_lengths_eight_to_sixty_four and the tests/test_gaps6_claude_'
    'sessions_checkpoints.py cases that name 8-digit keys.'))
def test_a_short_hex_name_is_not_a_snapshot(tmp_path):
    (tmp_path / 'deadbeef@v1').write_text('x', encoding='utf-8')
    assert list(checkpoints._versions(str(tmp_path))) == []


@pytest.mark.xfail(strict=True, reason=(
    'OWNER fyq782 T-9353 F2: FakeProcess.terminate then wait returns the scripted exit, while the '
    'real transport raises MxcUnavailable("launcher cancelled"). Fixing the fake changes the '
    'pinned tests/v1/unit/test_node_mxc_gaps.py::test_fake_process_terminate_marks_the_launcher_dead '
    '(asserts wait() == 1 after terminate).'))
def test_the_fake_wait_refuses_after_terminate_like_the_real_transport():
    proc = mxc.FakeProcess(mxc.FakeOutcome(launcher_exit=0), pid=7)
    proc.terminate()
    with pytest.raises(mxc.MxcUnavailable, match='launcher cancelled'):
        proc.wait(None)
