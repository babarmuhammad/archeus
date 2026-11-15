"""T-1986 (P20 probe, round two): the argv and child environment that
claude_sessions/launch.py builds, and the codex and pi argv builders it
dispatches to. Round one is test_gaps27_cs_launch_a.py and
test_gaps27_cs_argv_guards_a.py; this file covers what they leave out.

Passing probes pin edges that are correct today. Strict xfails mark a real
source defect, and each reason names its file:line. Every seam that starts a
process or reads an account is replaced, and nothing spawns.
"""

import os
from types import SimpleNamespace

import pytest

from claude_sessions import config, harnesses, launch, rotate, sessions

ENC = 'proj-enc'
SHELL = 'a&b|c%PATH%^d"e f\'g'
DASH = '-x'


@pytest.fixture
def seams(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('APPDATA', str(home / 'AppData' / 'Roaming'))
    monkeypatch.setenv('LOCALAPPDATA', str(home / 'AppData' / 'Local'))
    for k in ('CLAUDE_CONFIG_DIR', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN',
              'ANTHROPIC_BASE_URL', 'OPENAI_API_KEY', 'ARCHEUS_HOOK_TOKEN', 'CODEX_HOME'):
        monkeypatch.delenv(k, raising=False)
    s = SimpleNamespace(home=str(home), elected=str(tmp_path / 'elected acct'),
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


def use_harness(monkeypatch, hid):
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: harnesses.descriptor(hid))
    monkeypatch.setattr(harnesses, 'exe', lambda hid_=None: 'C:/fake/%s.exe' % hid)


def opts(**kw):
    base = {'cfgdir': '', 'model': '', 'effort': '', 'perm': '', 'name': '', 'worktree': '',
            'agent': '', 'prompt': '', 'provider': '', 'provider_model': ''}
    base.update(kw)
    return base


def build(choice='new', **kw):
    return launch.build_launch_command('C:/work/proj', ENC, choice, opts(**kw))


def tail(args, flag):
    return args[args.index(flag) + 1]


def test_shell_metacharacters_stay_one_argv_element(seams):
    args, _, _ = build(model=SHELL, name=SHELL, agent=SHELL)
    assert tail(args, '--model') == SHELL
    assert tail(args, '--agent') == SHELL
    assert tail(args, '-n') == SHELL


def test_unc_and_non_ascii_config_dir_reach_env_whole(seams):
    cfg = r'\\server\share\アカウント one'
    _, env, _ = build(cfgdir=cfg)
    assert env['CLAUDE_CONFIG_DIR'] == cfg


def test_long_prompt_is_passed_whole_after_separator(seams):
    prompt = 'x' * 40000
    args, _, _ = build(prompt=prompt)
    assert args[-2:] == ['--', prompt]


@pytest.mark.parametrize('choice', [
    'resume:abc\n', 'resume:abc\x00', 'resume:\u00e9t\u00e9', 'resume:..',
])
def test_resume_ids_with_control_or_non_ascii_refused(seams, choice):
    with pytest.raises(RuntimeError, match='not a plain session id'):
        build(choice)


def test_explicit_config_dir_overrides_a_parent_claude_config_dir(seams, monkeypatch, tmp_path):
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'other acct'))
    mine = str(tmp_path / 'mine')
    _, env, _ = build(cfgdir=mine)
    assert os.path.normpath(env['CLAUDE_CONFIG_DIR']) == os.path.normpath(mine)


def test_child_env_keeps_the_base_variables_it_needs(seams, monkeypatch):
    monkeypatch.setenv('SYSTEMROOT', 'C:/fake-sysroot')
    monkeypatch.setenv('TERM', 'fake-term')
    _, env, _ = build()
    assert env['SYSTEMROOT'] == 'C:/fake-sysroot'
    assert env['TERM'] == 'fake-term'


def test_a_file_in_project_add_dirs_is_dropped(seams, tmp_path):
    f = tmp_path / 'not-a-dir.txt'
    f.write_text('x', encoding='utf-8')
    seams.add_dirs = [str(f)]
    args, _, _ = build()
    assert '--add-dir' not in args


def test_codex_model_and_effort_stay_one_value_each(seams, monkeypatch):
    use_harness(monkeypatch, 'codex')
    args, _, _ = build(model='gpt-5.5 "x"', effort='high')
    assert tail(args, '-m') == 'gpt-5.5 "x"'
    assert args.count('-m') == 1


def test_codex_child_gets_its_home_and_drops_the_openai_key(seams, monkeypatch, tmp_path):
    use_harness(monkeypatch, 'codex')
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-openai')
    home = str(tmp_path / 'codex home')
    _, env, _ = build(cfgdir=home)
    assert 'OPENAI_API_KEY' not in env
    assert os.path.normpath(env['CODEX_HOME']) == os.path.normpath(home)


@pytest.mark.xfail(strict=True, reason="launch.py:97-98 returns from the alternate-harness branch before the "
                   "plain-id check at launch.py:116-117, so codex.py:326 passes a dash-led resume id "
                   "as `resume -x`; the refusal exists only on the Claude path")
def test_alternate_harness_refuses_a_dash_led_resume_id(seams, monkeypatch):
    use_harness(monkeypatch, 'codex')
    with pytest.raises(RuntimeError, match='not a plain session id'):
        build('resume:-x')


@pytest.mark.xfail(strict=True, reason="launch.py:58 env['PATH'] joins extra + [env.get('PATH', '')]; "
                   "with no PATH set the value ends in an empty entry, which POSIX reads as the "
                   "current directory")
def test_absent_path_leaves_no_empty_entry_after_extras(seams, monkeypatch, tmp_path):
    monkeypatch.delenv('PATH', raising=False)
    seams.extra = [str(tmp_path / 'bin a')]
    _, env, _ = build()
    assert '' not in env['PATH'].split(os.pathsep)


@pytest.mark.xfail(strict=True, reason="config.py:977 resolve_config_dir returns a relative cfgdir "
                   "unchanged; the child resolves CLAUDE_CONFIG_DIR against its own cwd")
def test_relative_config_dir_is_made_absolute(seams, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    _, env, _ = build(cfgdir='acct rel')
    assert os.path.isabs(env['CLAUDE_CONFIG_DIR'])


@pytest.mark.xfail(strict=True, reason="launch.py:19-20 _value refuses only a leading '-'; a NUL "
                   "in the model reaches argv and the spawn fails later")
def test_nul_in_model_refused_before_argv(seams):
    with pytest.raises(RuntimeError):
        build(model='opus\x00x')


@pytest.mark.xfail(strict=True, reason="launch.py:150-152 only '' and None mean no model; a "
                   "whitespace-only model reaches --model as a blank value")
def test_whitespace_only_model_omits_the_flag(seams):
    args, _, _ = build(model='   ')
    assert '--model' not in args


@pytest.mark.xfail(strict=True, reason="launch.py:190-195 iterates launch_fallback_models without a "
                   "type check: an int raises TypeError and a non-str list entry breaks the join, "
                   "where the None and 0 settings are already ignored")
@pytest.mark.parametrize('setting, expected', [(5, None), (['m1', 5], 'm1')])
def test_non_string_fallback_setting_is_ignored_not_fatal(seams, setting, expected):
    seams.settings['launch_fallback_models'] = setting
    args, _, _ = build()
    if expected is None:
        assert '--fallback-model' not in args
    else:
        assert tail(args, '--fallback-model') == expected


@pytest.mark.xfail(strict=True, reason="launch.py:19-20 _value calls str.startswith on any value, so a "
                   "non-string option raises AttributeError where every other refusal is RuntimeError")
@pytest.mark.parametrize('field', ['model', 'effort', 'perm', 'agent'])
def test_non_string_option_refused_as_runtime_error(seams, field):
    with pytest.raises(RuntimeError):
        build(**{field: 5})


@pytest.mark.xfail(strict=True, reason="codex.py:331-332 appends opts['model'] after -m with no "
                   "leading-'-' guard; launch.py:97 dispatches to it without launch.py:152's _value")
def test_codex_model_option_shaped_refused(seams, monkeypatch):
    use_harness(monkeypatch, 'codex')
    with pytest.raises(RuntimeError):
        build(model=DASH)


@pytest.mark.xfail(strict=True, reason="pi.py:300-301 appends opts['model'] after --model with no "
                   "leading-'-' guard; launch.py:97 dispatches to it without launch.py:152's _value")
def test_pi_model_option_shaped_refused(seams, monkeypatch):
    use_harness(monkeypatch, 'pi')
    with pytest.raises(RuntimeError):
        build(model=DASH)


@pytest.mark.xfail(strict=True, reason="config.py:958-963 account_env copies all of os.environ and pops "
                   "only the harness's own keys, so another account's CLAUDE_CONFIG_DIR reaches a "
                   "Codex child; test_codex.py:524 asserts only that it differs from the home")
def test_codex_child_does_not_inherit_a_parent_claude_config_dir(seams, monkeypatch, tmp_path):
    use_harness(monkeypatch, 'codex')
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'other acct'))
    _, env, _ = build(cfgdir=str(tmp_path / 'codex home'))
    assert 'CLAUDE_CONFIG_DIR' not in env


@pytest.mark.xfail(strict=True, reason="config.py:960-962 pops only ANTHROPIC_API_KEY (harnesses.py:125), "
                   "so a bearer token from another account reaches the Claude child and is expected "
                   "to shadow the account login the same way the key does")
def test_claude_child_drops_a_parent_auth_token(seams, monkeypatch):
    monkeypatch.setenv('ANTHROPIC_AUTH_TOKEN', 'fake-token')
    _, env, _ = build()
    assert 'ANTHROPIC_AUTH_TOKEN' not in env


@pytest.mark.xfail(strict=True, reason="config.py:958 account_env copies all of os.environ, so the v1 "
                   "execution hook token reaches a legacy session; archeus/harnesses/base.py:571-590 "
                   "allows an isolated child only the variables it names")
def test_claude_child_does_not_inherit_the_execution_hook_token(seams, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOOK_TOKEN', 'hook_fake')
    _, env, _ = build()
    assert 'ARCHEUS_HOOK_TOKEN' not in env
