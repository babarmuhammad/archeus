"""OWNER pins for T-9355/T-9356/T-9357/T-9358 findings that are confirmed in the
code and whose fix is a product or design ruling. Each is a strict xfail: it turns
into XPASS (a failure) the day the ruling lands, and the marker is then removed."""
import io
import json

import pytest

from claude_sessions import cluster_spec, flowgraph, logbash_hook, loops


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9355 #5): the blend and gold palette '
                   'rows still put ROLE_ERR (magenta) second, the slot the module comment says '
                   'must be cool; violet was moved, these two were not. Design ruling needed.')
def test_magenta_is_not_the_secondary_role_in_any_family():
    for weight, name, roles in cluster_spec.PALETTE_FAMILIES:
        assert roles[1] != cluster_spec.ROLE_ERR, name


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9356 F2): SUPPORTS declares codex and pi '
                   'tool/result lanes that flowgraph.py:68-73 says no real file has produced. '
                   'Whether to split the table into verified and unverified needs a ruling.')
def test_unverified_lanes_are_not_declared_supported():
    for harness in ('codex', 'pi'):
        assert not {'tool', 'result'} & set(flowgraph.SUPPORTS[harness]), harness


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9358 #8): the POSIX cron branch refuses a '
                   '2-day interval that the Windows schtasks branch accepts. Clamp or refuse on '
                   'both platforms is a product choice.')
def test_two_day_interval_is_schedulable_on_posix():
    assert loops._cron_spec(2880) is not None


@pytest.mark.xfail(strict=True, reason='OWNER (review T-9357 F2): the StopFailure template binds '
                   'logbash_hook.py, which only logs tool_input commands, so a turn-level failure '
                   'writes nothing. Log the error fields or drop the template: a ruling.')
def test_a_stop_failure_turn_is_logged(tmp_path, monkeypatch):
    payload = {'hook_event_name': 'StopFailure', 'cwd': str(tmp_path), 'error_type': 'rate_limit'}
    monkeypatch.setattr('sys.stdin', io.StringIO(json.dumps(payload)))
    logbash_hook.main([])
    assert list(tmp_path.rglob('bash-log.txt')), 'no line written for a StopFailure'
