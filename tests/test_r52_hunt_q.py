"""R52 hunt Q: wire-value type and containment probes for claude_sessions/gui_api.py.

Each probe goes through gui_api.call, so the shared parameter checks and the
request-side error path are what it exercises. Start handlers are stubbed where a
real job would spawn `claude`; the Sandbox keeps every config and settings path
inside tmp_path.
"""

import math

import pytest

from harness import Sandbox  # noqa: E402
from claude_sessions import config as _config
from claude_sessions import gui_api
from claude_sessions.paths import encode_component

_REAL_ALL_CONFIG_DIRS = _config.all_config_dirs


@pytest.fixture
def started(monkeypatch):
    jobs = []
    monkeypatch.setattr(gui_api, 'start_job',
                        lambda label, fn, inputs=None: jobs.append(label) or 'jid')
    return jobs


@pytest.mark.xfail(strict=True, reason="a non-string path/name/kind reaches os.path.basename, "
                   "str.strip or str.startswith in gui_api.api_job_start and api_mcp_add: "
                   "TypeError/AttributeError, so a 500 where a 400 belongs")
@pytest.mark.parametrize('route, body', [
    (gui_api.api_job_start, {'kind': 'memory_queue', 'path': 5}),
    (gui_api.api_job_start, {'kind': 'memory_queue', 'path': ['x']}),
    (gui_api.api_job_start, {'kind': 'agent_ai', 'name': 5}),
    (gui_api.api_mcp_add, {'name': 5, 'command': 'x'}),
    (gui_api.api_loop_start, {'path': 'x', 'enc': 'x', 'perm': ['auto']}),
])
def test_non_string_wire_value_is_a_400(monkeypatch, tmp_path, started, route, body):
    Sandbox(monkeypatch, tmp_path)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(route, None, body)
    assert not started


@pytest.mark.xfail(strict=True, reason="a JSON Infinity (or 1e999) passes json.loads as "
                   "float('inf'); int(inf) raises OverflowError, which gui._api does not map "
                   "to 400, so the request is a 500")
@pytest.mark.parametrize('route, body', [
    (gui_api.api_memory_toggles, {'budget': math.inf}),
    (gui_api.api_disk_gc, {'days': math.inf}),
    (gui_api.api_memory_auto_set, {'interval': math.inf}),
    (gui_api.api_plan_edit, {'plan': 'x', 'action': 'delete', 'index': math.inf}),
])
def test_infinite_number_in_body_is_a_400(monkeypatch, tmp_path, route, body):
    Sandbox(monkeypatch, tmp_path)
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(route, None, body)


@pytest.mark.xfail(strict=True, reason="plan_launch takes body['account'] as a config dir "
                   "(CLAUDE_CONFIG_DIR of the spawned claude) but check_params only checks "
                   "cfgdir and target_cfgdir, so an unknown directory is accepted")
def test_plan_launch_refuses_an_account_that_is_not_a_known_home(monkeypatch, tmp_path, started):
    Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    proj.mkdir()
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    body = {'kind': 'plan_launch', 'path': str(proj), 'enc': encode_component(str(proj)),
            'account': str(elsewhere), 'task': 't'}
    with pytest.raises(gui_api.BadRequest):
        gui_api.call(gui_api.api_job_start, None, body)
    assert not started


def test_plan_launch_still_takes_a_known_account(monkeypatch, tmp_path, started):
    # control for the probe above: the same request with a home the sandbox knows
    # must still start the job, or the refusal would be a refusal of everything
    sb = Sandbox(monkeypatch, tmp_path)
    proj = tmp_path / 'proj'
    proj.mkdir()
    body = {'kind': 'plan_launch', 'path': str(proj), 'enc': encode_component(str(proj)),
            'account': str(sb.cfg), 'task': 't'}
    gui_api.call(gui_api.api_job_start, None, body)
    assert started


@pytest.mark.xfail(strict=True, reason="accounts/add registers any directory as an account, "
                   "and _cfgdir_ok trusts every registered home, so the cfgdir check does not "
                   "contain a traversal to a directory added this way (owner question 287)")
def test_accounts_add_does_not_make_an_outside_directory_a_trusted_home(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    # the sandbox patches all_config_dirs to its one home; the add goes through the
    # real enumeration, which reads the settings file the add writes
    monkeypatch.setattr(_config, 'all_config_dirs', _REAL_ALL_CONFIG_DIRS)
    outside = tmp_path / 'elsewhere'
    gui_api.call(gui_api.api_accounts_post, None,
                 {'action': 'add', 'name': 'probe', 'dir': str(outside)})
    assert not gui_api._cfgdir_ok(str(outside))
