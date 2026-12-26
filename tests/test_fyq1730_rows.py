"""fyq1730: small defects from the Qwen reviews that were true on the current code."""
import importlib.util
import io
import json
import os
import stat

import pytest

from claude_sessions import (claude_md, config, connections, context_inject as ci, denygen, gui,
                             gui_api, launch, mcp, omniroute, outputstyles, pi, plan_execute,
                             proc, repos, sessions, ui, workspace, worktrees)
from test_fyq1108_launch_path import Sandbox, encode_component
from test_fyq498_rows import _isolated_home, _project, plan_run  # noqa: F401 (fixtures)
from test_gaps21_context_inject_a import _msgs, ctx  # noqa: F401 (fixture)

SHIM = 'C:/fake/claude.cmd'


# ── a metacharacter must not reach a .cmd shim ──

def test_plan_execute_refuses_a_metacharacter_for_a_cmd_shim(plan_run, monkeypatch, tmp_path):
    bad = tmp_path / 'a&b'
    bad.mkdir()
    monkeypatch.setattr(config, 'get_claude_exe', lambda: SHIM)
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda folder: [str(bad)])
    monkeypatch.setattr('subprocess.call', lambda args, **k: plan_run['launched'].append(args) or 0)
    assert plan_execute.run(_project(tmp_path), str(tmp_path / 'pf'), 'p') is False
    assert not plan_run['launched']
    assert proc._CMD_REFUSED in plan_run['flash']


def test_mcp_refuses_a_metacharacter_for_a_cmd_shim(monkeypatch):
    ran, flashed = [], []
    monkeypatch.setattr(mcp, 'get_claude_exe', lambda: SHIM)
    monkeypatch.setattr(mcp, 'run_with_progress', lambda *a, **k: ran.append(a) or ('', False))
    monkeypatch.setattr(mcp, 'flash', lambda msg, **k: flashed.append(msg))
    assert mcp._mcp_run(['get', 'x&calc'], 'l') == (None, False)
    assert not ran and flashed == [proc._CMD_REFUSED]
    mcp._mcp_run(['get', 'x'], 'l')
    assert len(ran) == 1


def test_claude_md_generation_refuses_a_metacharacter_in_the_model(monkeypatch, tmp_path):
    from claude_sessions import memory, quota
    scaffolded = []
    monkeypatch.setattr(config, 'get_claude_exe', lambda: SHIM)
    monkeypatch.setattr(claude_md, 'get_claude_exe', lambda: SHIM)
    monkeypatch.setattr(memory, 'extract_model', lambda: 'x&calc')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (env, ''))
    monkeypatch.setattr(claude_md, 'scaffold_claude_md', lambda *a: scaffolded.append(a))
    monkeypatch.setattr('subprocess.Popen', lambda *a, **k: pytest.fail('spawned'))
    monkeypatch.setattr('time.sleep', lambda s: None)
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(claude_md, '_cls', lambda: None)
    monkeypatch.setattr(claude_md, '_on_job_thread', lambda: True)
    monkeypatch.setattr(claude_md, 'text_input', lambda *a, **k: '')
    claude_md.ai_scaffold_claude_md(str(tmp_path), str(tmp_path))
    assert scaffolded


# ── a bad add-dir or model is a message, not a traceback ──

def _bad_dirs(folder):
    raise RuntimeError("add dir 'x' is not a plain string; session not started")


def test_context_inject_reports_a_bad_add_dir(ctx, monkeypatch):  # noqa: F811
    _msgs(monkeypatch, [{'role': 'user', 'text': 'hi'}])
    flashed = []
    monkeypatch.setattr(ui, 'menu', lambda items, title, *a, **k: 0)
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashed.append(msg))
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'account_env', lambda d=None: {})
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda f: [])
    monkeypatch.setattr(launch, 'project_add_dirs', _bad_dirs)
    monkeypatch.setattr(ci.subprocess, 'call', lambda *a, **k: pytest.fail('spawned'))
    assert ci.run(str(ctx.proj), str(ctx.folder), 'proj') is False
    assert 'add dir' in flashed[-1]


def test_gui_inject_reports_a_bad_add_dir(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    repo = str(tmp_path / 'repo')
    os.makedirs(repo)
    monkeypatch.setattr(config, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(gui_api, '_known_repo', lambda p: p)
    monkeypatch.setattr(ci, '_write_context_file', lambda *a: (str(tmp_path / 'ctx.md'), 'T'))
    monkeypatch.setattr(launch, 'project_add_dirs', _bad_dirs)
    monkeypatch.setattr(proc, 'spawn_terminal', lambda *a, **k: pytest.fail('spawned'))
    got = gui_api.api_inject_launch(None, {
        'path': repo, 'enc': encode_component(repo), 'sid': 'abcdef1234567890',
        'cfgdir': str(sb.cfg), 'target_cfgdir': str(sb.cfg), 'account': 'work'})
    assert got['ok'] is False and 'add dir' in got['error']


def test_plan_execute_reports_a_bad_model(plan_run, monkeypatch, tmp_path):
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(config, 'load_settings', lambda: {'exec_model': '-x'})
    monkeypatch.setattr('subprocess.call', lambda *a, **k: pytest.fail('spawned'))
    assert plan_execute.run(_project(tmp_path), str(tmp_path / 'pf'), 'p') is False
    assert 'starts with "-"' in plan_run['flash'][-1]


# ── a failed refresh is not fresh ──

def test_a_submodule_whose_refresh_failed_is_not_republished(monkeypatch, tmp_path):
    old = {'dirty': 3, 'ahead': 1, 'behind': 2, 'head': 'abc1234', 'idx': 'gone', 'at': 0}
    key = os.path.normcase(os.path.abspath(str(tmp_path)))
    monkeypatch.setattr(repos, '_load_cache', lambda: {'repos': {key: dict(old)}})
    monkeypatch.setattr(connections, '_discover_repos', lambda *a, **k: [str(tmp_path)])
    monkeypatch.setattr(repos, 'classify', lambda p: 'submodule')
    monkeypatch.setattr(repos, '_git', lambda *a, **k: None)
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda *a, **k: {})
    saved = []
    monkeypatch.setattr(repos, 'remember', lambda m: saved.append(dict(m)))
    (repo,) = worktrees.project_board(str(tmp_path))['repos']
    assert (repo['dirty'], repo['ahead'], repo['behind']) == (None, None, None)
    assert saved == [{}]


def test_a_submodule_with_no_head_at_all_has_no_branch_text(monkeypatch, tmp_path):
    monkeypatch.setattr(connections, '_discover_repos', lambda *a, **k: [str(tmp_path)])
    monkeypatch.setattr(repos, 'classify', lambda p: 'submodule')
    monkeypatch.setattr(repos, '_load_cache', lambda: {})
    monkeypatch.setattr(repos, '_git', lambda *a, **k: None)
    monkeypatch.setattr(worktrees, '_sessions_by_cwd', lambda *a, **k: {})
    monkeypatch.setattr(repos, 'remember', lambda m: None)
    (repo,) = worktrees.project_board(str(tmp_path))['repos']
    assert repo['branch'] == ''


# ── pi session store ──

def test_one_vanished_session_file_does_not_hide_an_unreadable_one(monkeypatch, tmp_path):
    d = tmp_path / 'sessions' / (pi._WRAP + 'proj' + pi._WRAP)
    d.mkdir(parents=True)
    for n in ('a.jsonl', 'b.jsonl'):
        (d / n).write_text('{}', encoding='utf-8')
    real = io.open
    listdir = os.listdir
    monkeypatch.setattr(pi.os, 'listdir', lambda p: sorted(listdir(p)))

    def fake(path, *a, **k):
        if str(path).endswith('a.jsonl'):
            raise FileNotFoundError(path)
        if str(path).endswith('b.jsonl'):
            raise PermissionError(path)
        return real(path, *a, **k)
    monkeypatch.setattr('builtins.open', fake)
    with pytest.raises(PermissionError):
        pi.check_readable(str(tmp_path))


def test_a_fifo_among_the_session_files_is_never_opened(monkeypatch, tmp_path):
    d = tmp_path / 'sessions' / (pi._WRAP + 'proj' + pi._WRAP)
    d.mkdir(parents=True)
    (d / 'f.jsonl').write_text('', encoding='utf-8')
    real_stat, real_open = os.stat, io.open

    def fake_stat(p, *a, **k):
        st = real_stat(p, *a, **k)
        if str(p).endswith('f.jsonl'):
            return os.stat_result((stat.S_IFIFO | 0o600,) + tuple(st)[1:])
        return st

    def fake_open(p, *a, **k):
        if str(p).endswith('f.jsonl'):
            pytest.fail('opened a FIFO')
        return real_open(p, *a, **k)
    monkeypatch.setattr(pi.os, 'stat', fake_stat)
    monkeypatch.setattr('builtins.open', fake_open)
    pi.check_readable(str(tmp_path))
    assert pi._files(str(d)) == []


# ── the rest ──

def test_a_bak_sidecar_that_was_not_written_is_not_git_ignored(monkeypatch, tmp_path):
    excluded = []
    monkeypatch.setattr(config, 'write_atomic', lambda *a, **k: False)
    monkeypatch.setattr(config, 'exclude_created', lambda p, path, existed: excluded.append(path))
    bak = tmp_path / 'CLAUDE.md.bak'
    bak.write_text('x', encoding='utf-8')
    claude_md._ignore_new_bak(str(tmp_path), str(bak), False)
    assert excluded == [str(bak)]


def test_an_int_provider_id_is_updated_not_duplicated(monkeypatch):
    s = {'providers': [{'id': 19, 'name': 'lab', 'base_url': 'http://h', 'api_key': 'k',
                        'port': 4100}], 'provider_active': 19}
    monkeypatch.setattr(gui, 'load_settings', lambda: s)
    monkeypatch.setattr(gui, 'save_settings', lambda s: None)
    gui._api_provider_save({}, {'id': '19', 'name': 'lab2', 'kind': 'generic', 'base_url': 'http://h'})
    assert [(p['id'], p['name'], p['api_key'], p['port']) for p in s['providers']] == [
        ('19', 'lab2', 'k', 4100)]
    gui._api_provider_delete({}, {'id': '19'})
    assert s['providers'] == [] and s['provider_active'] == ''


def test_an_int_active_provider_is_still_found():
    s = {'providers': [{'id': 19}], 'provider_active': 19}
    assert config.active_provider(s)['id'] == '19'


@pytest.mark.parametrize('call', [
    lambda root: connections._rel(root, 'p'),
    lambda root: config._created_rel(root, 'p'),
])
def test_a_backslash_in_a_posix_name_stays(monkeypatch, tmp_path, call):
    monkeypatch.setattr(config, 'git_tracks', lambda *a, **k: False)
    monkeypatch.setattr(os.path, 'relpath', lambda *a, **k: 'a\\b.md')
    monkeypatch.setattr(os, 'sep', '/')
    assert call(str(tmp_path)) == 'a\\b.md'


def test_a_bak_sidecar_keeps_a_backslash_in_a_posix_name(monkeypatch, tmp_path):
    written = []
    monkeypatch.setattr(config, 'write_atomic', lambda p, text, **k: written.append(text) or True)
    monkeypatch.setattr(config, 'exclude_created', lambda *a: None)
    with monkeypatch.context() as m:
        m.setattr(os.path, 'relpath', lambda *a, **k: 'a\\b.bak')
        m.setattr(os, 'sep', '/')
        claude_md._ignore_new_bak(str(tmp_path), str(tmp_path / 'x.bak'), False)
    assert json.loads(written[0]) == {'baks': ['a\\b.bak']}


def test_a_deny_pattern_keeps_a_backslash_in_a_posix_name(monkeypatch, tmp_path):
    (tmp_path / 'node_modules').mkdir()
    with monkeypatch.context() as m:
        m.setattr(os.path, 'relpath', lambda *a, **k: 'a\\b/node_modules')
        m.setattr(os, 'sep', '/')
        out = str(denygen.scan_heavy(str(tmp_path)))
    assert 'a\\\\b/node_modules' in out


def test_a_hard_linked_style_says_why_it_shows_nothing(monkeypatch, tmp_path):
    f = tmp_path / 'Explanatory.md'
    f.write_text('secret', encoding='utf-8')
    os.link(f, tmp_path / 'other.md')
    monkeypatch.setattr(outputstyles, '_find', lambda *a: str(f))
    assert outputstyles.read('Explanatory') == '(not shown: hard-linked to another file)'


def test_ci_diag_reads_a_file_cut_inside_a_character(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location(
        'archeus_ci_diag', os.path.join(os.path.dirname(__file__), os.pardir, 'tools', 'ci_diag.py'))
    ci_diag = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ci_diag)
    p = tmp_path / 'diag.jsonl'
    p.write_bytes(b'{"job": "j"}\n{"kind": "\xc3')
    ci_diag.show(str(p))
    assert 'records=1' in capsys.readouterr().out


@pytest.mark.parametrize('detail,cls', [
    ('upstream_status_429', 'limited'), ('upstream_status_401', 'auth'),
    ('error_410_gone', 'gone'), ('request a429f failed', 'error'),
])
def test_a_status_code_behind_an_underscore_is_read(detail, cls):
    assert omniroute.classify_failure(detail) == cls


def test_repo_changed_is_not_answered_without_a_baseline(monkeypatch, tmp_path):
    monkeypatch.setattr(workspace, '_last_gen', lambda m: None)
    live = {'repo': {'head_sha': 'abc'}, 'repo_ready': True, 'git_repo': True,
            'file_hashes': {}, 'claude_md_files': [], 'sessions': {'analyzed_count': 0}, 'mcp_live': {}}
    checks = workspace._evaluate({'operations': {}}, live)[0]
    assert workspace._state_of(checks, 'repo') == 'n/a'


def test_a_plan_runs_with_the_folder_of_the_account_it_runs_under(plan_run, monkeypatch, tmp_path):  # noqa: F811
    from claude_sessions import store
    seen = []
    monkeypatch.setattr(config, 'active_provider', lambda s=None: {})
    monkeypatch.setattr(plan_execute, 'build_exec_launch',
                        lambda path, folder, *a, **k: seen.append(folder) or (['x'], {}))
    monkeypatch.setattr('subprocess.call', lambda args, **k: 0)
    proj = _project(tmp_path)
    plan_execute.run(proj, str(tmp_path / 'another-account'), 'p')      # the menu shows that one
    assert seen == [store.project_folder(config.config_dir, encode_component(proj))]
