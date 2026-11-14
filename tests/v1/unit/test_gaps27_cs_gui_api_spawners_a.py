"""T-1899: gap probes for the body-driven spawner handlers of claude_sessions/gui_api.py
at worktree pv20-fxz3.

Handlers covered (8): api_accounts_terminal, api_open_v1, api_open_editor,
api_inject_launch, api_loop_start, api_plugin_install, api_plugin_marketplace_add,
api_worktree_merge.

Source lines leaned on: gui_api.py:2370-2388 (api_accounts_terminal), 2930-2932
(api_open_editor), 3077-3125 (api_loop_start), 3241-3256 (api_open_v1), 3269-3352
(api_inject_launch), 4223-4248 (api_plugin_marketplace_add), 4250-4271
(api_plugin_install), 4292-4311 (api_worktree_merge); gui_api.py:837-950 (the
call() wrapper and PARAM_CHECKS); plugins.py:387-410 and 433-445 (add_marketplace,
install_plugin); worktrees.py:356-372 (merge_into_main); config.py:1014-1046
(open_in_editor, _spawn_editor); paths.py:20-29 (resolve_dir); store.py:60-64
(is_encoded).

Faked: every config root and the user home (tmp_path, via monkeypatch of the config
module and the USERPROFILE/HOME environment), subprocess.Popen (a recorder that
records argv and starts nothing), webbrowser.open, os.startfile, the CLI runner
plugins._cli, git (worktrees._git), the merge gate (diffview.confirm), the process
spawner (proc.spawn_terminal), the launch builder inputs (get_claude_exe,
launch_defaults, context file writer) and the loop registry and OS scheduler (loops).
Nothing spawns a process, opens a socket or reads the real home.
"""

import os
import subprocess
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import diffview, gui, gui_api, harnesses, loops, plugins, proc  # noqa: E402
from claude_sessions import context_inject, worktrees  # noqa: E402
from claude_sessions.paths import encode_component  # noqa: E402

_REAL_SPAWN_EDITOR = _c._spawn_editor


class _FakeProc:
    pid = 4242


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    root = tmp_path / 'cfg'
    root.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setattr(_c, '_USERPROFILE', str(home))
    monkeypatch.setattr(_c, 'config_dir', str(root))
    monkeypatch.setattr(_c, 'settings_file', str(root / 'archeus.json'))
    monkeypatch.setattr(context_inject, 'CTX_FILE', str(tmp_path / 'ctx.md'))
    return root


@pytest.fixture
def spawned(monkeypatch):
    calls = []

    def _popen(args, *a, **k):
        calls.append(('popen', list(args) if isinstance(args, (list, tuple)) else args))
        return _FakeProc()

    monkeypatch.setattr(subprocess, 'Popen', _popen)
    monkeypatch.setattr(os, 'startfile', lambda *a, **k: calls.append(('startfile', a)),
                        raising=False)
    monkeypatch.setattr(webbrowser, 'open',
                        lambda *a, **k: (calls.append(('browser', a)), True)[1])
    return calls


def _popen_calls(calls):
    return [c for c in calls if c[0] == 'popen']


# ── api_accounts_terminal ────────────────────────────────────

def test_terminal_refuses_when_the_cli_is_not_installed(monkeypatch, spawned):
    monkeypatch.setattr(gui_api._harnesses, 'login_argv', lambda hid=None: [])
    r = gui_api.api_accounts_terminal({}, {})
    assert r['ok'] is False and 'not found' in r['error']
    assert spawned == []


def test_terminal_unknown_harness_id_falls_back_to_claude_login(monkeypatch, spawned, tmp_path):
    seen = []
    monkeypatch.setattr(gui_api._harnesses, 'login_argv',
                        lambda hid=None: (seen.append(hid), ['claude', 'login'])[1])
    monkeypatch.setattr(proc, 'spawn_terminal', lambda argv, **k: (_FakeProc(), ''))
    r = gui_api.api_accounts_terminal({}, {'hid': 'no-such-harness', 'dir': str(tmp_path)})
    assert r == {'ok': True}
    assert seen == [harnesses.DEFAULT]


def test_terminal_option_shaped_name_only_reaches_the_window_title(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr(gui_api._harnesses, 'login_argv', lambda hid=None: ['claude', 'login'])

    def _spawn(argv, env=None, title=''):
        seen.update(argv=list(argv), title=title)
        return _FakeProc(), ''

    monkeypatch.setattr(proc, 'spawn_terminal', _spawn)
    monkeypatch.setattr('claude_sessions.accounts._env_for', lambda d, hid: {})
    gui_api.api_accounts_terminal({}, {'name': '--dangerously-skip-permissions', 'dir': str(tmp_path)})
    assert seen['argv'] == ['claude', 'login']
    assert '--dangerously-skip-permissions' in seen['title']


def test_terminal_spawn_failure_is_reported_not_raised(monkeypatch, tmp_path):
    monkeypatch.setattr(gui_api._harnesses, 'login_argv', lambda hid=None: ['claude', 'login'])
    monkeypatch.setattr(proc, 'spawn_terminal', lambda argv, **k: (None, 'refused'))
    monkeypatch.setattr('claude_sessions.accounts._env_for', lambda d, hid: {})
    assert gui_api.api_accounts_terminal({}, {'dir': str(tmp_path)}) == {'ok': False, 'error': 'refused'}


# ── api_open_v1 ──────────────────────────────────────────────

def test_open_v1_reports_core_not_running_and_opens_nothing(monkeypatch, spawned):
    from archeus.infra import discovery
    monkeypatch.setattr(discovery, 'discover', lambda: ('stopped', None))
    r = gui_api.api_open_v1({}, {})
    assert r['ok'] is False and 'not running' in r['error']
    assert not [c for c in spawned if c[0] == 'browser']


def test_open_v1_without_a_launch_code_opens_nothing(monkeypatch, spawned):
    from archeus.cli import main as v1
    from archeus.infra import discovery
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', {'port': 1}))
    monkeypatch.setattr(v1, 'launch_url', lambda info: None)
    r = gui_api.api_open_v1({}, {})
    assert r['ok'] is False and 'launch code' in r['error']
    assert not [c for c in spawned if c[0] == 'browser']


def test_open_v1_opens_only_the_url_core_built_ignoring_the_body(monkeypatch, spawned):
    from archeus.cli import main as v1
    from archeus.infra import discovery
    url = 'http://127.0.0.1:1/#launch=code'
    monkeypatch.setattr(discovery, 'discover', lambda: ('running', {'port': 1}))
    monkeypatch.setattr(v1, 'launch_url', lambda info: url)
    assert gui_api.api_open_v1({}, {'url': 'file:///etc/passwd'}) == {'ok': True}
    assert [c for c in spawned if c[0] == 'browser'] == [('browser', (url,))]


# ── api_open_editor ──────────────────────────────────────────

def test_open_editor_without_a_body_file_is_bad_request():
    with pytest.raises(gui_api.BadRequest, match='missing parameter: file'):
        gui_api.call(gui_api.api_open_editor, body={})


def test_open_editor_without_an_installed_editor_returns_false(monkeypatch, spawned):
    monkeypatch.setattr(_c, 'find_editor', lambda: None)
    assert gui_api.api_open_editor({}, {'file': 'a.md'}) == {'ok': False}
    assert _popen_calls(spawned) == []


def test_open_editor_hands_the_file_to_the_editor_unshown_in_front(monkeypatch, spawned, tmp_path):
    monkeypatch.setattr(_c, '_spawn_editor', _REAL_SPAWN_EDITOR)
    monkeypatch.setattr(_c, 'find_editor', lambda: 'C:/fake/editor.exe')
    target = str(tmp_path / 'notes.md')
    assert gui_api.api_open_editor({}, {'file': target}) == {'ok': True}
    assert _popen_calls(spawned) == [('popen', ['C:/fake/editor.exe', target])]


@pytest.mark.xfail(strict=True, reason="config.py:1038-1042 + gui_api.py:2932: body['file'] is "
                   "handed to the editor argv unchecked, so a value starting '-' is read as an "
                   "editor option (e.g. VS Code --extensionDevelopmentPath)")
def test_open_editor_option_shaped_file_must_not_reach_editor_argv(monkeypatch, spawned):
    monkeypatch.setattr(_c, '_spawn_editor', _REAL_SPAWN_EDITOR)
    monkeypatch.setattr(_c, 'find_editor', lambda: 'C:/fake/code.exe')
    gui_api.api_open_editor({}, {'file': '--extensionDevelopmentPath=C:/evil'})
    argv = _popen_calls(spawned)[0][1]
    assert not argv[1].startswith('-')


# ── api_inject_launch ────────────────────────────────────────

def test_inject_without_a_body_path_is_bad_request(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='missing parameter: path'):
        gui_api.call(gui_api.api_inject_launch, body={'enc': 'x', 'sid': 's'})


def test_inject_nonexistent_or_dotdot_cwd_is_refused_before_spawn(monkeypatch, spawned, tmp_path):
    monkeypatch.setattr(proc, 'spawn_terminal', lambda *a, **k: pytest.fail('spawned'))
    gone = str(tmp_path / 'gone')
    r = gui_api.api_inject_launch({}, {'path': gone, 'enc': 'x', 'sid': 's',
                                       'cfgdir': str(tmp_path)})
    assert r['ok'] is False and 'not a directory' in r['error']
    assert gui_api.api_inject_launch({}, {'path': '', 'enc': 'x', 'sid': 's'})['ok'] is False


def test_inject_bad_session_id_is_bad_request_before_any_work(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='invalid sid'):
        gui_api.call(gui_api.api_inject_launch,
                     body={'path': str(tmp_path), 'enc': 'proj', 'sid': '../../x'})


def test_inject_target_cfgdir_must_name_a_known_home(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='invalid target_cfgdir'):
        gui_api.call(gui_api.api_inject_launch,
                     body={'path': str(tmp_path), 'enc': 'proj', 'sid': 's1',
                           'target_cfgdir': str(tmp_path / 'elsewhere')})


def _inject_fakes(monkeypatch, cfg, exe='C:/fake/claude.exe'):
    seen = {'spawn': None, 'defaults': []}
    monkeypatch.setattr(context_inject, '_write_context_file',
                        lambda *a, **k: (str(cfg / 'ctx.md'), 'Title'))
    monkeypatch.setattr(_c, 'get_claude_exe', lambda: exe)
    monkeypatch.setattr(_c, 'launch_defaults',
                        lambda enc: (seen['defaults'].append(enc), ('', ''))[1])

    def _spawn(argv, cwd=None, env=None, title=''):
        seen['spawn'] = {'argv': list(argv), 'cwd': cwd, 'env': env}
        return _FakeProc(), ''

    monkeypatch.setattr(proc, 'spawn_terminal', _spawn)
    return seen


def test_inject_launches_claude_in_the_project_folder_with_its_config_dir(monkeypatch, tmp_path, spawned):
    proj = tmp_path / 'proj'
    proj.mkdir()
    path = str(proj)
    seen = _inject_fakes(monkeypatch, tmp_path / 'cfg')
    r = gui_api.api_inject_launch({}, {'path': path, 'enc': encode_component(path),
                                       'sid': 'sess1', 'cfgdir': str(tmp_path / 'cfg')})
    assert r == {'ok': True}
    assert seen['spawn']['argv'][0] == 'C:/fake/claude.exe'
    assert '--append-system-prompt' in seen['spawn']['argv']
    assert seen['spawn']['cwd'] == path
    assert seen['spawn']['env']['CLAUDE_CONFIG_DIR'] == str(tmp_path / 'cfg')
    assert _popen_calls(spawned) == []


def test_inject_without_claude_exe_reports_and_spawns_nothing(monkeypatch, tmp_path, spawned):
    proj = tmp_path / 'proj'
    proj.mkdir()
    seen = _inject_fakes(monkeypatch, tmp_path / 'cfg', exe=None)
    r = gui_api.api_inject_launch({}, {'path': str(proj), 'enc': encode_component(str(proj)),
                                       'sid': 's1', 'cfgdir': str(tmp_path / 'cfg')})
    assert r == {'ok': False, 'error': 'claude.exe not found'}
    assert seen['spawn'] is None


@pytest.mark.xfail(strict=True, reason="gui_api.py:3285-3289: resolve_dir() validates the relative "
                   "path but its resolved result is discarded; encode_component(path) keys "
                   "launch_defaults (gui_api.py:3338) by the raw relative string")
def test_inject_relative_path_must_key_defaults_by_the_resolved_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    os.mkdir('proj')
    enc = encode_component(os.path.abspath('proj'))
    seen = _inject_fakes(monkeypatch, tmp_path / 'cfg')
    gui_api.api_inject_launch({}, {'path': 'proj', 'enc': enc, 'sid': 's1',
                                   'cfgdir': str(tmp_path / 'cfg')})
    assert seen['defaults'] == [enc]


# ── api_loop_start ───────────────────────────────────────────

def test_loop_start_unknown_permission_mode_is_bad_request(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='unknown permission mode'):
        gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p', 'perm': 'bypass'})


def test_loop_start_option_shaped_permission_never_reaches_the_launch(monkeypatch, tmp_path):
    launched = []
    monkeypatch.setattr(gui, 'launch_session', lambda *a, **k: (launched.append(a), (True, '', 1))[1])
    with pytest.raises(gui_api.BadRequest, match='unknown permission mode'):
        gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p',
                                    'perm': '--dangerously-skip-permissions'})
    assert launched == []


def test_loop_start_scheduled_loop_needs_an_interval(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='needs an interval'):
        gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p', 'kind': 'schedule',
                                    'interval': '  '})


def test_loop_start_missing_path_is_bad_request(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='missing parameter: path'):
        gui_api.api_loop_start({}, {'enc': 'p'})


def test_loop_start_bad_encoded_project_is_refused_by_the_wrapper(tmp_path):
    with pytest.raises(gui_api.BadRequest, match='invalid enc'):
        gui_api.call(gui_api.api_loop_start, body={'path': str(tmp_path), 'enc': '../x'})


def test_loop_start_session_launches_records_the_pid_and_defaults_to_auto(monkeypatch, tmp_path):
    launched, recorded = [], []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda path, enc, choice, opts, want_pid=False:
                        (launched.append((path, enc, choice, dict(opts))), (True, '', 4242))[1])
    monkeypatch.setattr(loops, 'record',
                        lambda *a, **k: (recorded.append((a, k)), {'id': 'L1'})[1])
    r = gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p', 'interval': '5m',
                                    'prompt': 'check'})
    assert r['ok'] is True and r['loop'] == {'id': 'L1'}
    assert launched[0][:3] == (str(tmp_path), 'p', 'new')
    assert launched[0][3]['perm'] == ''
    assert recorded[0][0][5] == 4242


def test_loop_start_session_launch_failure_records_nothing(monkeypatch, tmp_path):
    recorded = []
    monkeypatch.setattr(gui, 'launch_session', lambda *a, **k: (False, 'nope', 0))
    monkeypatch.setattr(loops, 'record', lambda *a, **k: recorded.append(a) or {})
    assert gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p'}) == {'ok': False,
                                                                              'error': 'nope'}
    assert recorded == []


def test_loop_start_scheduler_failure_forgets_the_row(monkeypatch, tmp_path):
    forgotten = []
    monkeypatch.setattr(loops, 'record', lambda *a, **k: {'id': 'S1'})
    monkeypatch.setattr(loops, 'schedule', lambda *a, **k: (False, 'no scheduler'))
    monkeypatch.setattr(loops, 'forget', lambda row_id, cfg: forgotten.append(row_id))
    r = gui_api.api_loop_start({}, {'path': str(tmp_path), 'enc': 'p', 'kind': 'schedule',
                                    'interval': '1h'})
    assert r == {'ok': False, 'error': 'no scheduler'}
    assert forgotten == ['S1']


# ── api_plugin_install ───────────────────────────────────────

@pytest.fixture
def cli(monkeypatch, tmp_path):
    calls = []

    def _fake(op, args, cfgdir=None, timeout=120):
        calls.append((op, list(args), cfgdir))
        return True, 'ok'

    monkeypatch.setattr(plugins, '_cli', _fake)
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    monkeypatch.setattr(_c, 'all_config_dirs', lambda: [('a', a), ('b', b)])
    return calls


def test_install_fans_out_to_every_account_by_default(cli):
    r = gui_api.api_plugin_install({}, {'name': 'code-review', 'marketplace': 'm'})
    assert r['ok'] is True and r['accounts'] == ['a', 'b']
    assert [c[:2] for c in cli] == [('install', ['code-review@m'])] * 2


def test_install_with_a_cfgdir_touches_only_that_account(cli, tmp_path):
    gui_api.api_plugin_install({}, {'name': 'p', 'marketplace': 'm',
                                    'cfgdir': str(tmp_path / 'one')})
    assert cli == [('install', ['p@m'], str(tmp_path / 'one'))]


def test_install_option_shaped_name_never_reaches_the_cli(cli):
    r = gui_api.api_plugin_install({}, {'name': '--dangerously-skip-permissions'})
    assert r['ok'] is False and cli == []


def test_install_non_string_name_is_refused_without_the_cli(cli):
    r = gui_api.api_plugin_install({}, {'name': 5, 'marketplace': 'm'})
    assert r['ok'] is False and cli == []


def test_install_list_marketplace_is_refused_by_the_name_check(cli):
    r = gui_api.api_plugin_install({}, {'name': 'code-review', 'marketplace': ['m']})
    assert r['ok'] is False and cli == []


# ── api_plugin_marketplace_add ───────────────────────────────

def test_marketplace_option_shaped_source_is_refused(cli):
    r = gui_api.api_plugin_marketplace_add({}, {'source': '--scope=user'})
    assert r['ok'] is False and r['accounts'] == []
    assert cli == []


def test_marketplace_ext_transport_source_is_refused(cli):
    r = gui_api.api_plugin_marketplace_add({}, {'source': 'ext::sh -c touch-x'})
    assert r['ok'] is False and cli == []


def test_marketplace_owner_repo_source_is_added_to_every_account(cli):
    r = gui_api.api_plugin_marketplace_add({}, {'source': 'acme/market'})
    assert r['ok'] is True and r['accounts'] == ['a', 'b']
    assert [c[:2] for c in cli] == [('mkt_add', ['acme/market'])] * 2


@pytest.mark.xfail(strict=True, reason="plugins.py:396 `(source or '').strip()` raises AttributeError "
                   "for a non-string body source; gui_api.py:4236 does not catch it, so the request "
                   "gets an exception instead of the module's (False, msg) error result")
def test_marketplace_non_string_source_is_an_error_result_not_an_exception(cli):
    r = gui_api.api_plugin_marketplace_add({}, {'source': 5, 'cfgdir': 'ignored-home'})
    assert r['ok'] is False and cli == []


# ── api_worktree_merge ───────────────────────────────────────

@pytest.fixture
def merge(monkeypatch):
    seen = {'git': [], 'confirm': []}
    monkeypatch.setattr(worktrees, 'diff', lambda p: '')
    monkeypatch.setattr(worktrees, '_git',
                        lambda args, cwd, timeout=None: (seen['git'].append((list(args), cwd)),
                                                         'Merge made\n')[1])
    monkeypatch.setattr(diffview, 'confirm',
                        lambda *a, **k: (seen['confirm'].append(a), seen.get('answer', True))[1])
    return seen


def test_worktree_merge_missing_path_or_branch_is_a_plain_refusal(merge):
    assert gui_api.api_worktree_merge({}, {'path': '/x'}) == {
        'ok': False, 'message': 'path and branch required'}
    assert gui_api.api_worktree_merge({}, {'branch': 'feat'}) == {
        'ok': False, 'message': 'path and branch required'}
    assert merge['git'] == []


def test_worktree_merge_cancelled_at_the_gate_never_merges(merge, tmp_path):
    merge['answer'] = False
    r = gui_api.api_worktree_merge({}, {'path': str(tmp_path), 'branch': 'feat'})
    assert r == {'ok': False, 'message': 'Cancelled'}
    assert merge['git'] == []


def test_worktree_merge_option_shaped_branch_is_refused_before_git(merge, tmp_path):
    r = gui_api.api_worktree_merge({}, {'path': str(tmp_path), 'branch': '--force'})
    assert r == {'ok': False, 'message': 'not a branch name'}
    assert merge['git'] == []


def test_worktree_merge_approved_branch_merges_with_no_ff_after_the_gate(merge, tmp_path):
    r = gui_api.api_worktree_merge({}, {'path': str(tmp_path), 'branch': 'feat'})
    assert r == {'ok': True, 'message': 'Merge made'}
    assert merge['confirm'] and merge['confirm'][0][2] == 'Merge feat'
    assert merge['git'] == [(['merge', '--no-ff', '--no-edit', '--', 'feat'], str(tmp_path))]


@pytest.mark.xfail(strict=True, reason="worktrees.py:367 `branch.startswith('-')` raises AttributeError "
                   "for a non-string body branch, past the `not branch` guard; gui_api.py:4309 does not "
                   "catch it, so the request raises instead of returning the module's (False, msg)")
def test_worktree_merge_non_string_branch_is_an_error_result_not_an_exception(merge, tmp_path):
    r = gui_api.api_worktree_merge({}, {'path': str(tmp_path), 'branch': 5})
    assert r['ok'] is False and merge['git'] == []
