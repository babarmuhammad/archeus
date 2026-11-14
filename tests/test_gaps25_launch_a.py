"""T-1753: claude_sessions/launch.py build_launch_command, the Claude Code argv
values and the child environment, at the fxj5 worktree tip. Candidate probes,
not measured coverage.

Strict xfails (source defects):
1. launch.py:199 a worktree name starting with '-' follows '-w' as a bare
   option token. Premise: worktrees.py:355 refuses a branch that starts with '-'.
2. launch.py:195 a session name starting with '-' follows '-n' as an option.
3. launch.py:189 an agent name starting with '-' follows '--agent' as an option.
4. launch.py:143-145 a model id starting with '-' follows '--model' as an option.

Passing probes (behaviour nothing else pins):
5. launch.py:143-145 a model id with spaces and quotes stays one argv element.
6. launch.py:43-48 an account home with spaces reaches CLAUDE_CONFIG_DIR whole
   and never reaches argv.
7. launch.py:113 an empty claude path is refused like a missing one.
8. launch.py:112-113 and 166 a missing claude.exe writes no provider record.
9. launch.py:48 OTel headers (may carry a bearer token) go to the child env only,
   never argv; OTEL_LOG_USER_PROMPTS is never set from settings.
10. launch.py:176-177 a routed session with perm 'auto' passes no
    --permission-mode, using the real config.effective_perm.

Every process and path is faked or under tmp_path; nothing starts claude.
"""

import os
from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, launch, omniroute, sessions, store


@pytest.fixture
def seams(monkeypatch, tmp_path):
    s = SimpleNamespace(profiles={}, saved=[], acct=str(tmp_path / 'acct'),
                        settings={'launch_fallback_models': []})

    monkeypatch.setattr(launch, 'load_settings', lambda: s.settings)
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'provider_profile', lambda pid, st=None: s.profiles.get(pid))
    monkeypatch.setattr(omniroute, 'prepare_launch',
                        lambda model, prof, ctx_bytes=0: ({'ANTHROPIC_BASE_URL': 'http://127.0.0.1:9'}, ''))
    monkeypatch.setattr(sessions, 'save_session_provider',
                        lambda proj, sid, pid: s.saved.append((proj, sid, pid)) or True)
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda p: [])
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: [])
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: harnesses.descriptor())
    return s


def opts(acct, **kw):
    base = {'cfgdir': acct, 'model': '', 'effort': '', 'perm': '', 'name': '', 'worktree': '',
            'agent': '', 'prompt': '', 'provider': '', 'provider_model': ''}
    base.update(kw)
    return base


def build(s, choice, **kw):
    return launch.build_launch_command('p-x', 'p-x', choice, opts(s.acct, **kw))


@pytest.mark.xfail(strict=True, reason="launch.py:199 worktree value starting with '-' is read as an option by claude")
def test_worktree_name_starting_with_dash_is_not_taken_as_an_option(seams):
    try:
        args, _env, _ = build(seams, 'new', worktree='--flag')
    except (ValueError, RuntimeError):
        return
    assert not args[args.index('-w') + 1].startswith('-')


@pytest.mark.xfail(strict=True, reason="launch.py:195-196 session name starting with '-' is read as an option by claude")
def test_session_name_starting_with_dash_is_not_taken_as_an_option(seams):
    try:
        args, _env, _ = build(seams, 'new', name='--flag')
    except (ValueError, RuntimeError):
        return
    assert not args[args.index('-n') + 1].startswith('-')


@pytest.mark.xfail(strict=True, reason="launch.py:189 agent name starting with '-' is read as an option by claude")
def test_agent_name_starting_with_dash_is_not_taken_as_an_option(seams):
    try:
        args, _env, _ = build(seams, 'new', agent='--flag')
    except (ValueError, RuntimeError):
        return
    assert not args[args.index('--agent') + 1].startswith('-')


@pytest.mark.xfail(strict=True, reason="launch.py:143-145 model id starting with '-' is read as an option by claude")
def test_model_id_starting_with_dash_is_not_taken_as_an_option(seams):
    try:
        args, _env, _ = build(seams, 'new', model='--flag')
    except (ValueError, RuntimeError):
        return
    assert not args[args.index('--model') + 1].startswith('-')


def test_model_id_with_spaces_and_quotes_stays_one_argv_element(seams):
    value = 'my model "x" & y'
    args, _env, _ = build(seams, 'new', model=value)
    assert args[args.index('--model') + 1] == value
    assert args.count(value) == 1


def test_account_home_with_spaces_reaches_child_env_whole_not_argv(seams, tmp_path):
    acct = str(tmp_path / 'my acct dir')
    seams.acct = acct
    args, env, proj = build(seams, 'new')
    assert env['CLAUDE_CONFIG_DIR'] == acct
    assert proj == store.project_folder(acct, 'p-x')
    assert not any(acct in a for a in args)


def test_empty_claude_path_refused_like_a_missing_one(seams, monkeypatch):
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: '')
    with pytest.raises(RuntimeError, match='claude.exe not found'):
        build(seams, 'new')


def test_missing_claude_exe_writes_no_provider_record(seams, monkeypatch):
    seams.profiles = {'p1': {'id': 'p1', 'model': 'm'}}
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: None)
    with pytest.raises(RuntimeError, match='claude.exe not found'):
        build(seams, 'new', provider='p1')
    assert seams.saved == []


def test_otel_headers_stay_in_child_env_and_never_reach_argv(seams, monkeypatch):
    seams.settings = dict(seams.settings, otel_enabled=True,
                          otel_endpoint='http://collector.invalid:4318',
                          otel_headers='Authorization=Bearer synthetic-token',
                          OTEL_LOG_USER_PROMPTS='1')
    args, env, _ = build(seams, 'new')
    assert env['OTEL_EXPORTER_OTLP_HEADERS'] == 'Authorization=Bearer synthetic-token'
    assert 'OTEL_LOG_USER_PROMPTS' not in env
    assert not any('synthetic-token' in a for a in args)


def test_routed_session_with_auto_permission_passes_no_permission_flag(seams):
    seams.profiles = {'p1': {'id': 'p1', 'model': 'prov-model'}}
    args, _env, _ = build(seams, 'new', provider='p1', perm='auto')
    assert '--permission-mode' not in args
