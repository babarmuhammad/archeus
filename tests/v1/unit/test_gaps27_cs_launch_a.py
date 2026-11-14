"""T-1865: claude_sessions/launch.py build_launch_command probes. Option-shaped
values, non-str settings and env values, path shapes, the missing system prompt
file and CLAUDE_CONFIG_DIR. Every seam that starts a process or reads an
account is replaced; the function under test only builds argv and env.
"""

import os
import uuid
from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, launch, rotate, sessions, store

ENC = 'proj-enc'


@pytest.fixture
def seams(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.delenv('CLAUDE_CONFIG_DIR', raising=False)
    s = SimpleNamespace(home=str(home), elected=str(tmp_path / 'acct one' / 'elected $x'),
                        settings={'launch_fallback_models': []}, extra=[], add_dirs=[],
                        saved=[])
    monkeypatch.setattr(rotate, 'elect', lambda current=None: s.elected)
    monkeypatch.setattr(launch, 'load_settings', lambda: s.settings)
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'otel_env', lambda st=None: {})
    monkeypatch.setattr(sessions, 'read_extra_paths', lambda p: list(s.extra))
    monkeypatch.setattr(sessions, 'load_add_dirs', lambda p: list(s.add_dirs))
    monkeypatch.setattr(sessions, 'save_session_provider',
                        lambda p, sid, pid: s.saved.append((sid, pid)) or True)
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: harnesses.descriptor())
    return s


def opts(**kw):
    base = {'cfgdir': '', 'model': '', 'effort': '', 'perm': '', 'name': '', 'worktree': '',
            'agent': '', 'prompt': '', 'provider': '', 'provider_model': ''}
    base.update(kw)
    return base


def build(choice='new', **kw):
    return launch.build_launch_command('C:/work/proj', ENC, choice, opts(**kw))


def tail(args, flag):
    return args[args.index(flag) + 1]


def test_model_option_shaped_refused(seams):
    with pytest.raises(RuntimeError, match='starts with "-"'):
        build(model='-x')


def test_agent_name_and_worktree_option_shaped_refused(seams):
    with pytest.raises(RuntimeError):
        build(agent='-x')
    with pytest.raises(RuntimeError):
        build(name='-x')
    with pytest.raises(RuntimeError):
        build(worktree='-x')


@pytest.mark.parametrize('choice', ['resume:-x', 'fork:-x', 'resume-named::-x::name'])
def test_resume_and_fork_ids_must_be_plain(seams, choice):
    with pytest.raises(RuntimeError, match='not a plain session id'):
        build(choice)


def test_prompt_option_shaped_stays_positional(seams):
    args, _, _ = build(prompt='--dangerously-skip-permissions')
    assert args[-2:] == ['--', '--dangerously-skip-permissions']


def test_multiline_prompt_is_one_argument(seams):
    prompt = 'first line\nsecond "quoted" $HOME'
    args, _, _ = build(prompt=prompt)
    assert args[-2:] == ['--', prompt]


def test_new_session_id_is_a_uuid_and_recorded(seams):
    args, _, _ = build()
    sid = tail(args, '--session-id')
    assert str(uuid.UUID(sid)) == sid
    assert seams.saved == [(sid, '')]


def test_resume_keeps_its_id_and_mints_none(seams):
    args, _, _ = build('resume:abc-123')
    assert tail(args, '-r') == 'abc-123'
    assert '--session-id' not in args
    assert seams.saved == [('abc-123', '')]


@pytest.mark.parametrize('model', ['', None])
def test_blank_or_none_model_omits_flag(seams, model):
    args, _, _ = build(model=model)
    assert '--model' not in args


def test_explicit_config_dir_expands_home_and_keeps_spaces_and_dollar(seams, monkeypatch):
    monkeypatch.delenv('zz9', raising=False)
    _, env, _ = build(cfgdir='~/acct one/$zz9')
    expected = os.path.join(seams.home, 'acct one', '$zz9')
    assert os.path.normpath(env['CLAUDE_CONFIG_DIR']) == os.path.normpath(expected)


@pytest.mark.xfail(strict=True, reason="launch.py:39 store.project_folder gets the raw cfgdir "
                   "(not expanded like CLAUDE_CONFIG_DIR), so the project folder is a relative "
                   "'~' path under the cwd")
def test_project_folder_follows_expanded_config_dir(seams, monkeypatch):
    monkeypatch.delenv('zz9', raising=False)
    _, env, proj = build(cfgdir='~/acct one/$zz9')
    assert os.path.normpath(proj) == os.path.normpath(
        store.project_folder(env['CLAUDE_CONFIG_DIR'], ENC))


def test_empty_config_dir_uses_elected_account(seams):
    _, env, proj = build(cfgdir='')
    assert os.path.normpath(env['CLAUDE_CONFIG_DIR']) == os.path.normpath(seams.elected)
    assert proj == store.project_folder(seams.elected, ENC)


def test_api_key_popped_so_the_account_login_wins(seams, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-test')
    _, env, _ = build()
    assert 'ANTHROPIC_API_KEY' not in env


def test_none_and_falsy_settings_add_no_flags(seams):
    seams.settings.update(launch_fallback_models=None, launch_autocompact=None)
    args, _, _ = build()
    assert '--fallback-model' not in args
    assert '--autocompact' not in args


def test_fallback_chain_drops_blank_and_falsy_entries(seams):
    seams.settings['launch_fallback_models'] = [None, '', 'm1', 0, 'm2']
    args, _, _ = build()
    assert tail(args, '--fallback-model') == 'm1,m2'


def test_max_thinking_is_stringified_into_env(seams):
    _, env, _ = build(max_thinking=8000)
    assert env['MAX_THINKING_TOKENS'] == '8000'


def test_missing_system_prompt_file_adds_no_flag(seams):
    args, _, _ = build()
    assert '--system-prompt-file' not in args


def test_system_prompt_file_path_is_one_argument(seams):
    proj = store.project_folder(seams.elected, ENC)
    os.makedirs(proj)
    sp = os.path.join(proj, 'system-prompt.txt')
    with open(sp, 'w', encoding='utf-8') as f:
        f.write('be brief')
    args, _, _ = build()
    assert tail(args, '--system-prompt-file') == sp


def test_project_add_dirs_keep_existing_directories_only(seams, tmp_path):
    real = tmp_path / 'extra dir $1'
    real.mkdir()
    seams.add_dirs = [str(real), str(tmp_path / 'missing'), '-nope']
    args, _, _ = build()
    i = args.index('--add-dir')
    assert args[i:] == ['--add-dir', str(real)]


def test_extra_path_is_prepended_to_path(seams, monkeypatch, tmp_path):
    monkeypatch.setenv('PATH', 'base-bin')
    seams.extra = [str(tmp_path / 'bin a')]
    _, env, _ = build()
    assert env['PATH'].startswith(str(tmp_path / 'bin a'))
    assert env['PATH'].endswith('base-bin')


def test_terminal_choice_returns_no_argv(seams):
    args, env, proj = build('terminal')
    assert args is None
    assert env['CLAUDE_CONFIG_DIR']
    assert proj == store.project_folder(seams.elected, ENC)


@pytest.mark.xfail(strict=True, reason="launch.py:134-135 --effort value is appended without "
                   "_value, so an option-shaped effort reaches argv as an option")
def test_effort_option_shaped_refused(seams):
    with pytest.raises(RuntimeError):
        build(effort='-x')


@pytest.mark.xfail(strict=True, reason="launch.py:185-186 --permission-mode value is appended "
                   "without _value, so an option-shaped mode reaches argv as an option")
def test_permission_mode_option_shaped_refused(seams):
    with pytest.raises(RuntimeError):
        build(perm='-x')


@pytest.mark.xfail(strict=True, reason="launch.py:210-211 an explicit add_dirs entry skips the "
                   "isdir filter and _value, so an option-shaped dir reaches argv as an option")
def test_explicit_add_dir_option_shaped_refused(seams):
    with pytest.raises(RuntimeError):
        build(add_dirs=['--dangerously-skip-permissions'])


@pytest.mark.xfail(strict=True, reason="launch.py:79 os.path.exists accepts a directory, so "
                   "--system-prompt-file is given a folder")
def test_system_prompt_directory_is_not_passed(seams):
    os.makedirs(os.path.join(store.project_folder(seams.elected, ENC), 'system-prompt.txt'))
    args, _, _ = build()
    assert '--system-prompt-file' not in args


@pytest.mark.xfail(strict=True, reason="launch.py:58 extra PATH entries are joined with a "
                   "literal ';' instead of os.pathsep, which breaks PATH on POSIX")
def test_extra_path_joined_with_platform_separator(seams, monkeypatch, tmp_path):
    monkeypatch.setattr(os, 'pathsep', ':')
    monkeypatch.setenv('PATH', 'base')
    seams.extra = [str(tmp_path / 'bin a'), str(tmp_path / 'bin b')]
    _, env, _ = build()
    assert env['PATH'] == os.pathsep.join(seams.extra + ['base'])


@pytest.mark.xfail(strict=True, reason="launch.py:190 a string launch_fallback_models is "
                   "iterated per character, giving --fallback-model o,p,u,s")
def test_fallback_setting_string_is_one_model(seams):
    seams.settings['launch_fallback_models'] = 'opus'
    args, _, _ = build()
    assert tail(args, '--fallback-model') == 'opus'


@pytest.mark.xfail(strict=True, reason="launch.py:194 a non-str launch_autocompact is put into "
                   "argv unchanged, and argv must be all str")
def test_autocompact_setting_is_str_in_argv(seams):
    seams.settings['launch_autocompact'] = 200000
    args, _, _ = build()
    assert all(isinstance(a, str) for a in args)


@pytest.mark.xfail(strict=True, reason="launch.py:106 subagent_model goes into env unconverted, "
                   "unlike max_thinking at launch.py:104")
def test_subagent_model_env_value_is_str(seams):
    _, env, _ = build(subagent_model=5)
    assert isinstance(env['CLAUDE_CODE_SUBAGENT_MODEL'], str)
