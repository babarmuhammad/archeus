"""T-1853: claude_sessions/harnesses.py branches no earlier test pins (gaps27 cs-harnesses A).

Source lines leaned on: harnesses.py:448-450 (home_dir), 458-461 (descriptor), 464-476
(of), 530-549 (homes), 557-571 (disabled), 574-589 (instances), 592-633 (launch_targets),
636-647 (skill_roots), 692-705 (project_skill_roots), 708-720 (default_target),
723-749 (exe), 671-676 (login_argv), 774-779 (cap), 782-785 (home_env), 788-816
(of_argv), 108-111 and 315-326 (the home_env and home_rel descriptor entries),
config.py:902-923 (named_dirs), config.py:942-963 (account_env), codex.py:310-358
(launch_argv, prompt at 357-358), pi.py:271-306 (launch_argv, prompt at 304-305),
skills.py:544-549 (install_personal), skills.py:553-570 (delete_personal),
skills.py:420-425 (delete_skill).

Not repeated, already pinned by tests/test_harnesses.py, tests/test_gaps11_harnesses_a.py,
tests/test_gaps27_harnesses_a.py, tests/test_gaps3_claude_sessions_harnesses.py and
tests/test_gaps7_claude_sessions_harnesses.py: the of_path nesting, descriptor unknown
id, impl key errors, the homes dedupe within one harness, exe override and glob order,
is_inference verbs, the malformed-config-is-a-miss premise (test_harnesses.py:801).

Everything is faked: the profile, HOME and USERPROFILE point at tmp_path, the settings
read is replaced by a dict, proc.which is stubbed, and no CLI is ever started.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import harnesses as h  # noqa: E402
from claude_sessions import proc as _proc  # noqa: E402
from claude_sessions import skills  # noqa: E402


@pytest.fixture
def profile(tmp_path, monkeypatch):
    prof = tmp_path / 'profile'
    prof.mkdir()
    monkeypatch.setattr(_c, '_USERPROFILE', str(prof))
    monkeypatch.setenv('USERPROFILE', str(prof))
    monkeypatch.setenv('HOME', str(prof))
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(_proc, 'which', lambda name, *a, **k: None)
    return prof


@pytest.fixture
def settings(monkeypatch):
    s = {}
    monkeypatch.setattr(_c, 'load_settings', lambda: s)
    return s


def _install(prof, *names):
    bin_dir = prof / '.local' / 'bin'
    bin_dir.mkdir(parents=True, exist_ok=True)
    for name in names:
        (bin_dir / name).write_bytes(b'')


def test_home_dir_is_built_from_the_profile_for_every_harness(profile):
    """home_dir (448-450) joins the profile with home_rel. pi's home has two parts
    (315-326), so the join must produce the nested directory, not a flat name."""
    assert h.home_dir('claude') == os.path.join(str(profile), '.claude')
    assert h.home_dir('codex') == os.path.join(str(profile), '.codex')
    assert h.home_dir('pi') == os.path.join(str(profile), '.pi', 'agent')


def test_home_dir_with_no_or_unknown_id_is_claude_home(profile):
    """descriptor (458-461) falls back to the default for None, '' and an id no
    version knows, so home_dir follows it rather than failing."""
    claude = os.path.join(str(profile), '.claude')
    assert h.home_dir(None) == claude
    assert h.home_dir('') == claude
    assert h.home_dir('from-a-newer-version') == claude


def test_of_expands_a_tilde_against_the_profile(profile):
    """of (471-476) runs expanduser on the argument before it compares, so a
    '~/.codex/' typed in settings or a request lands on the Codex home. HOME and
    USERPROFILE are both pinned to the sandbox profile so no real home is read."""
    codex_home = os.path.join(str(profile), '.codex')
    os.makedirs(codex_home)
    assert h.of('~/.codex')['id'] == 'codex'
    assert h.of('~' + os.sep + '.codex' + os.sep)['id'] == 'codex'
    assert h.of('~/.pi/agent')['id'] == 'pi'


def test_of_trailing_separator_is_the_same_home(profile):
    """of (471-476) compares abspath, which drops a trailing separator, so the
    spelling with one must answer the same as the bare path."""
    codex_home = os.path.join(str(profile), '.codex')
    assert h.of(codex_home + os.sep)['id'] == 'codex'
    assert h.of(codex_home)['id'] == 'codex'


def test_of_empty_none_and_no_argument_are_claude_code(profile):
    """of (471) only consults the homes when the argument is truthy, so '', None
    and no argument all answer Claude Code without touching the registry."""
    assert h.of('')['id'] == 'claude'
    assert h.of(None)['id'] == 'claude'
    assert h.of()['id'] == 'claude'


def test_home_env_for_an_empty_cfgdir_is_the_configured_claude_home(profile, monkeypatch):
    """home_env (782-785) with no cfgdir gives resolve_config_dir(None), which is
    the module-level config_dir (config.py resolve_config_dir). That must be the
    variable Claude Code reads, CLAUDE_CONFIG_DIR, and it must not be blank."""
    monkeypatch.setattr(_c, 'config_dir', os.path.join(str(profile), 'acct'))
    assert h.home_env('') == {'CLAUDE_CONFIG_DIR': os.path.join(str(profile), 'acct')}
    assert h.home_env(None) == {'CLAUDE_CONFIG_DIR': os.path.join(str(profile), 'acct')}


def test_home_env_expands_a_tilde_into_the_codex_variable(profile):
    """home_env (782-785) names the harness's own variable (108-111, 210) and feeds
    the cfgdir through resolve_config_dir, which expands '~'. The value must be the
    expanded directory, not the literal tilde."""
    codex_env = h.home_env('~/.codex')
    assert list(codex_env) == ['CODEX_HOME']
    assert os.path.normpath(codex_env['CODEX_HOME']) == os.path.join(str(profile), '.codex')
    pi_env = h.home_env('~/.pi/agent')
    assert list(pi_env) == ['PI_CODING_AGENT_DIR']
    assert os.path.normpath(pi_env['PI_CODING_AGENT_DIR']) == os.path.join(
        str(profile), '.pi', 'agent')


def test_skill_roots_one_row_per_installed_cli_in_registry_order(profile, settings):
    """skill_roots (636-647) walks instances() (574-589), which skips a CLI with no
    binary. Claude Code is always present; Codex and pi appear once each, in the
    order ids() gives (453-455), each joined with its skills_rel (155, 231, 360)."""
    _install(profile, 'codex.exe', 'pi.exe')
    assert h.skill_roots() == [
        ('default', os.path.join(str(profile), '.claude', 'skills')),
        ('Codex', os.path.join(str(profile), '.codex', 'skills')),
        ('pi', os.path.join(str(profile), '.pi', 'agent', 'skills')),
    ]


def test_skill_roots_leaves_out_a_cli_that_is_not_installed(profile, settings):
    """instances (586) skips a non-default harness whose exe() is None, so an
    uninstalled CLI never receives a copy of a personal skill."""
    _install(profile, 'codex.exe')
    names = [name for name, _root in h.skill_roots()]
    assert names == ['default', 'Codex']


def test_skill_roots_with_no_cli_installed_is_the_claude_root_alone(profile, settings):
    """With no binary anywhere, only Claude Code's own root remains, and the
    project scope (692-705) still has the one project folder for Claude Code."""
    assert h.skill_roots() == [
        ('default', os.path.join(str(profile), '.claude', 'skills'))]
    assert h.project_skill_roots('P') == [os.path.join('P', '.claude', 'skills')]


def test_delete_personal_removes_a_skill_once_even_when_two_roots_are_the_same_folder(
        profile, settings, monkeypatch):
    """delete_personal (553-570) acts on every root from skill_roots. When two rows
    name one folder, the first delete_skill removes the copy and the second pass
    finds nothing with isdir (564-570), so the skill is removed exactly once."""
    claude_root = os.path.join(str(profile), '.claude', 'skills')
    settings['homes'] = {'codex': [{'name': 'Dup', 'dir': os.path.join(str(profile), '.claude')}]}
    _install(profile, 'codex.exe')
    skill = os.path.join(claude_root, 'deck')
    os.makedirs(skill)
    with open(os.path.join(skill, 'SKILL.md'), 'w', encoding='utf-8') as f:
        f.write('---\nname: deck\ndescription: x\n---\n')
    gone = skills.delete_personal(os.path.join(str(profile), 'deck'))
    assert [root_name for root_name, _d in gone] == ['default']
    assert not os.path.isdir(skill)


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: harnesses.py:646-647 skill_roots() does not dedupe roots; a directory '
           'listed under two harnesses gets two rows, so install_personal (skills.py:544-549) '
           'copies and reports it twice. project_skill_roots (harnesses.py:700-704) dedupes.')
def test_skill_roots_lists_one_directory_once_when_two_homes_resolve_to_it(
        profile, settings):
    """skill_roots (646-647) returns one row per home. A codex extra home that is
    the Claude home yields the same skills folder under two names, and nothing
    removes the second row."""
    settings['homes'] = {'codex': [{'name': 'Dup', 'dir': os.path.join(str(profile), '.claude')}]}
    _install(profile, 'codex.exe')
    dirs = [d for _n, d in h.skill_roots()]
    assert len(dirs) == len(set(dirs))


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: config.py:914-915 named_dirs keeps a relative settings dir as typed '
           '(no abspath), so harnesses.py:646-647 and skills.py:547 install into a folder '
           'relative to the process working directory.')
def test_skill_roots_gives_an_absolute_directory_for_a_relative_extra_home(
        profile, settings):
    """A settings home typed without a drive or leading separator must not become a
    cwd-relative install target. The row should be absolute."""
    settings['homes'] = {'codex': [{'name': 'Work', 'dir': 'work-codex'}]}
    _install(profile, 'codex.exe')
    rows = dict(h.skill_roots())
    assert os.path.isabs(rows['Work'])


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: config.py:913-915 named_dirs reads a.get("dir") and calls expandvars on '
           'it without checking the type, so one numeric dir raises from instances() and '
           'every of()/homes() caller, including Claude Code, instead of being skipped.')
def test_a_settings_home_with_a_non_string_dir_is_skipped_not_a_crash(profile, settings):
    """named_dirs (config.py:913) keeps only dict entries, which says entries it
    cannot use are meant to be dropped. A numeric dir is one of those."""
    settings['homes'] = {'codex': [{'name': 'Bad', 'dir': 5},
                                   {'name': 'Work', 'dir': os.path.join(str(profile), 'w')}]}
    names = [n for n, _d in h.homes('codex')]
    assert names == ['Codex', 'Work']


def test_settings_homes_of_the_wrong_inner_shape_are_ignored(profile, settings):
    """homes (530-549) passes the per-harness value to named_dirs, which only
    walks a list (config.py:912). A bare string or a dict there adds no homes."""
    settings['homes'] = {'codex': 'not-a-list', 'pi': {'dir': 'x'}}
    assert [n for n, _d in h.homes('codex')] == ['Codex']
    assert [n for n, _d in h.homes('pi')] == ['pi']


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: harnesses.py:549 calls .get on the top-level settings "homes" value; a '
           'list there raises AttributeError from homes() and everything built on it '
           '(instances, skill_roots, of).')
def test_settings_homes_of_the_wrong_outer_type_is_treated_as_empty(profile, settings):
    """A settings file written by hand can carry `"homes": []`. The per-harness
    lookup should treat that as no extra homes, like `"homes": {}`."""
    settings['homes'] = ['not', 'a', 'mapping']
    assert [n for n, _d in h.homes('codex')] == ['Codex']


def test_disabled_ignores_empty_and_claude_code_is_never_listed(profile, settings):
    """disabled (557-571) treats a missing or null value as nothing disabled and
    drops the default id, which can never be switched off (565-571)."""
    settings['harnesses_disabled'] = None
    assert h.disabled() == set()
    settings['harnesses_disabled'] = ['claude', 'pi']
    assert h.disabled() == {'pi'}


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: harnesses.py:570-571 disabled() iterates the setting, so a bare string '
           '"codex" becomes the set of its characters and Codex stays enabled.')
def test_a_bare_string_in_harnesses_disabled_disables_that_harness(profile, settings):
    """A hand-edited `"harnesses_disabled": "codex"` is an obvious way to say the same
    thing as the list form. It should switch Codex off, and it does not."""
    settings['harnesses_disabled'] = 'codex'
    assert 'codex' in h.disabled()
    _install(profile, 'codex.exe')
    assert 'codex' not in [hid for _n, _d, hid in h.instances()]


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: harnesses.py:719 calls .strip() on launch_default without checking it is '
           'a string, so a numeric value raises from default_target() instead of falling back '
           'to Claude Code (harnesses.py:720 is the fallback the docstring promises).')
def test_default_target_with_a_non_string_launch_default_falls_back_to_claude(
        profile, settings):
    """default_target's docstring (708-718) says a saved key that names nothing usable
    falls back to Claude Code. A number names nothing, so it should fall back too."""
    settings['launch_default'] = 5
    assert h.default_target() == 'claude'


def test_default_target_falls_back_when_the_saved_cli_is_switched_off(profile, settings):
    """default_target (719-720) keeps the saved key only if launch_targets (612-613)
    still offers it. Turning Codex off therefore sends the picker back to Claude Code."""
    _install(profile, 'codex.exe')
    settings['launch_default'] = 'codex'
    assert h.default_target() == 'codex'
    settings['harnesses_disabled'] = ['codex']
    assert h.default_target() == 'claude'


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: harnesses.py:461 does HARNESSES.get(hid) before any type check, so an '
           'unhashable id from settings or a request (a list) raises instead of falling back '
           'to the default, which descriptor (459-460) promises for an unknown id.')
def test_descriptor_with_an_unhashable_id_is_the_default(profile):
    """A harness id read from JSON can be a list. An unknown id must still be the
    default rather than an exception, as the docstring at 459-460 states."""
    assert h.descriptor(['codex'])['id'] == 'claude'


def test_descriptor_with_non_string_or_odd_ids_is_the_default(profile):
    """descriptor (461) returns the default for every id it does not hold, including
    a number, an empty string, bytes and a differently cased name. Nothing raises."""
    for hid in (5, '', b'codex', 'CODEX', 'codex '):
        assert h.descriptor(hid)['id'] == 'claude', hid


def test_cap_of_an_unknown_id_is_supported_and_an_unknown_key_still_raises(profile):
    """cap (774-779) lets an unknown harness id read as the default, so it returns
    (True, '') for any key listed in CAPS, and only an unknown key is an error."""
    assert h.cap('from-a-newer-version', 'hooks') == (True, '')
    with pytest.raises(KeyError):
        h.cap('codex', 'not-a-capability')


def test_a_missing_cli_has_no_binary_no_login_argv_and_no_row(profile, settings):
    """exe (723-749) returns None when nothing is installed, login_argv (671-676)
    then returns [] instead of an argv with a None in it, and the CLI is absent from
    instances (586), launch_targets (613) and skill_roots."""
    assert h.exe('codex') is None
    assert h.login_argv('codex') == []
    assert 'codex' not in [hid for _n, _d, hid in h.instances()]
    assert 'codex' not in [row['key'] for row in h.launch_targets()]
    assert 'pi' not in [name for name, _root in h.skill_roots()]


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: harnesses.py:732-733 os.path.exists is called on the raw setting, so a '
           'list in codex_exe raises from exe() and every caller, instead of being a miss that '
           'falls through to the install directory (the malformed-config premise in '
           'tests/test_harnesses.py:801).')
def test_an_exe_override_of_the_wrong_type_falls_through_to_the_install(profile, settings):
    """A wrong-typed override is a miss, the same as an override that names a file
    which is not there. The install directory answers."""
    _install(profile, 'codex.exe')
    settings['codex_exe'] = ['not', 'a', 'path']
    assert h.exe('codex') == os.path.normpath(os.path.join(str(profile), '.local', 'bin', 'codex.exe'))


def test_login_argv_is_the_binary_then_the_harness_login_words(profile, settings):
    """login_argv (671-676) is [exe] + login_argv words (185, 241, 371). Codex's is
    `login`; Claude Code's is empty, so only the binary is returned."""
    _install(profile, 'codex.exe', 'pi.exe')
    exe_codex = os.path.join(str(profile), '.local', 'bin', 'codex.exe')
    assert h.login_argv('codex') == [exe_codex, 'login']
    assert h.login_argv('pi') == [os.path.join(str(profile), '.local', 'bin', 'pi.exe')]


def test_codex_launch_argv_keeps_spaced_and_option_shaped_values_in_their_own_slots(profile):
    """launch_argv (codex.py:310-358) appends each value as its own list element, so
    a model or effort with a space and a sandbox that looks like a flag stay single
    items next to their flag, and the result is still a list."""
    argv = h.impl('launch_argv', 'codex')(
        'codex.exe', 'new',
        {'model': 'gpt 5', 'effort': 'x y', 'sandbox': '--danger', 'add_dirs': ['-d e']},
        'C:/work dir')
    assert isinstance(argv, list)
    assert argv[argv.index('-m') + 1] == 'gpt 5'
    assert argv[argv.index('-c') + 1] == 'model_reasoning_effort=x y'
    assert argv[argv.index('-s') + 1] == '--danger'
    assert argv[argv.index('--add-dir') + 1] == '-d e'
    assert argv[argv.index('-C') + 1] == 'C:/work dir'


def test_codex_resume_and_fork_put_the_id_in_its_own_slot(profile):
    """launch_argv (codex.py:323-330) takes the session id after `resume` or `fork`
    as one element, spaces included, and a named resume keeps only the id before '::'."""
    impl = h.impl('launch_argv', 'codex')
    assert impl('codex.exe', 'resume:abc def', {}, '') == ['codex.exe', 'resume', 'abc def']
    assert impl('codex.exe', 'fork:s1', {}, '') == ['codex.exe', 'fork', 's1']
    assert impl('codex.exe', 'resume-named::id9::My name', {}, '') == [
        'codex.exe', 'resume', 'id9']
    assert impl('codex.exe', 'continue', {}, '') == ['codex.exe', 'resume', '--last']


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: codex.py:357-358 appends the prompt with no "--" before it, so a prompt '
           'that starts with "-" is read by Codex as a flag. pi.py:304-305 separates its prompt '
           'with "--" for exactly this reason.')
def test_codex_prompt_that_starts_with_a_dash_is_not_read_as_a_flag(profile):
    """The prompt is free text, so a leading dash must not turn it into an option. The
    argv should end with `--` then the prompt, the way pi's does."""
    argv = h.impl('launch_argv', 'codex')('codex.exe', 'new', {'prompt': '--help'}, '')
    assert argv[-2:] == ['--', '--help']


def test_pi_prompt_is_separated_and_option_shaped_values_stay_in_their_slots(profile):
    """pi.launch_argv (pi.py:271-306) places the prompt after `--` (304-305) and
    keeps a model, a system-prompt path and a name as single elements."""
    argv = h.impl('launch_argv', 'pi')(
        'pi.exe', 'new',
        {'model': 'provider/with space', 'system_prompt_file': '--odd path',
         'name': '-n', 'prompt': '--help'},
        '')
    assert argv[argv.index('--model') + 1] == 'provider/with space'
    assert argv[argv.index('--append-system-prompt') + 1] == '--odd path'
    assert argv[argv.index('-n') + 1] == '-n'
    assert argv[-2:] == ['--', '--help']


def test_pi_resume_fork_and_continue_use_their_own_flags(profile):
    """pi.launch_argv (pi.py:281-288) maps continue, resume and fork to -c,
    --session and --fork, and keeps the id as one element."""
    impl = h.impl('launch_argv', 'pi')
    assert impl('pi.exe', 'continue', {}, '') == ['pi.exe', '-c']
    assert impl('pi.exe', 'resume:a b', {}, '') == ['pi.exe', '--session', 'a b']
    assert impl('pi.exe', 'fork:x', {}, '') == ['pi.exe', '--fork', 'x']
