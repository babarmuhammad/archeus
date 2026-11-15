"""T-1984: round-27 second-round probes for claude_sessions/hooks.py, worktree pv20-fyd7.

Round one (tests/v1/unit/test_gaps27_cs_hooks_a.py) covers wrong-shaped blocks,
look-alike commands on uninstall, idempotent install, spaced and non-ASCII paths,
BOM and CRLF files, unreadable files, the account fan-out, `$` and `"` in a path,
and non-dict entries. This file covers what it does not:

Passing probes (pin the correct edge behaviour):
 1. config.py:835 quarantine        an unparseable or wrong-typed settings file is moved aside byte for byte
 2. hooks.py:685-689, 1184-1223     a foreign hook's extra keys and non-ASCII values survive install and uninstall
 3. hooks.py:1138-1173, 760         a pythonw-spelled hook is repaired in place, never duplicated
 4. hooks.py:1212-1220              add_hook refuses a command that differs only by interpreter spelling
 5. hooks.py:1184-1223, 111-116     `&` and `%` (without a %VAR% pair) in the path round-trip
 6. hooks.py:1184-1223              a matcher with regex metacharacters is stored verbatim
 7. hooks.py:1184-1199              None event or command is refused without a write
 8. hooks.py:1226-1229, 1138-1162   remove_hook with event None touches nothing
 9. config.py:879-882               an empty or blank CLAUDE_CONFIG_DIR falls back to the default account
10. config.py:902-921               an account listed twice through `..` is one account
11. hooks.py:685-689, config.py:786 a failed replace leaves the original bytes and no temp file

Strict xfails (each is a source defect, see the reason string):
 X1. hooks.py:760 `_PYEXE` strips any word before `python`, so `echo python lint.py` equals `python lint.py`
 X2. hooks.py:1164-1171 the same over-match makes a fan-out remove delete a user's hook in another account
 X3. hooks.py:1157 `int(index)` coerces None, 'x' (raises) and True (selects index 1) for remove and toggle
 X4. hooks.py:1197-1204 add_hook calls .strip() on raw non-string event, command or matcher and raises
 X5. hooks.py:1221-1222 add_hook writes the hook before set_label calls .strip() on a non-string name
 X6. config.py:835-841 write_atomic cleans its temp file only on Exception, not on KeyboardInterrupt
 X7. config.py:844-845, 812 a rewrite of settings.json drops a 0600 mode to 0644
 X8. config.py:914 a relative account dir is kept relative and resolves against the working directory
 X9. config.py:882 a relative CLAUDE_CONFIG_DIR is returned relative
 X10. hooks.py:111-116, 432-435 a `%NAME%` pair in the install path reaches a cmd.exe hook shell unchanged
      (conditional: only a defect if Claude Code runs hook commands through cmd.exe)
"""

import errno
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import config, events, hooks, jsonstore  # noqa: E402


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    monkeypatch.setattr(jsonstore, 'unreadable', set())
    d = tmp_path / 'acct'
    d.mkdir()
    return str(d)


def _settings(d):
    return os.path.join(d, 'settings.json')


def _raw(d):
    with open(_settings(d), 'rb') as f:
        return f.read()


def _seed(d, obj=None, text=None):
    with open(_settings(d), 'w', encoding='utf-8', newline='') as f:
        f.write(text if text is not None else json.dumps(obj, indent=2))


def _json(d):
    return json.loads(_raw(d).decode('utf-8-sig'))


def _repoint(monkeypatch, root, exe):
    monkeypatch.setattr(hooks, '__file__', os.path.join(str(root), 'claude_sessions', 'hooks.py'))
    monkeypatch.setattr(sys, 'executable', exe)


def _outcome(fn, *a, **kw):
    """The call's result, or ('raised', name) when it raised, so a strict xfail
    fails on its assertion rather than on an error inside the probe."""
    try:
        return fn(*a, **kw)
    except Exception as e:
        return ('raised', type(e).__name__)


def _cmds(d, event):
    return [h['command'] for e in _json(d)['hooks'].get(event, []) for h in e['hooks']]


# ── passing probes ────────────────────────────────────────────

@pytest.mark.parametrize('text', [
    '{"permissions": {"allow": ["keep-me"]},}',
    '// the user comment\n{"permissions": {"allow": ["keep-me"]}}',
    '[{"permissions": {"allow": ["keep-me"]}}]',
], ids=['trailing-comma', 'line-comment', 'top-level-list'])
def test_an_unparseable_settings_file_is_moved_aside_byte_for_byte(acct, text):
    """config.py:835 and jsonstore.py:_quarantine: a file that will not load as a
    dict is renamed, never rewritten in place, so its bytes survive intact in the
    .corrupt- copy while the live file gets only the new hook."""
    _seed(acct, text=text)
    original = _raw(acct)
    assert hooks.install_memory_hook(cfgdir=acct) is True
    copies = [n for n in os.listdir(acct) if '.corrupt-' in n]
    assert len(copies) == 1
    with open(os.path.join(acct, copies[0]), 'rb') as f:
        assert f.read() == original
    assert hooks.memory_hook_installed(cfgdir=acct) is True


def test_a_foreign_hook_keeps_its_extra_keys_through_install_and_uninstall(acct):
    """hooks.py:685-689 and :1184-1223: archeus rewrites the whole settings dict.
    A hand-written hook's timeout, statusMessage and non-ASCII text must come back
    exactly as they were, not reduced to the command."""
    foreign = {'type': 'command', 'command': 'echo "ünï ✓"', 'timeout': 9,
               'statusMessage': 'checking — now'}
    entry = {'matcher': 'Edit', 'hooks': [foreign]}
    _seed(acct, {'permissions': {'allow': ['x']},
                 'hooks': {'PostToolUse': [entry]}})
    assert hooks.install_memory_hook(cfgdir=acct) is True
    assert hooks.uninstall_memory_hook(cfgdir=acct) is True
    got = _json(acct)
    assert got['hooks']['PostToolUse'] == [entry]
    assert got['permissions'] == {'allow': ['x']}


def test_the_same_script_under_pythonw_is_not_added_a_second_time(acct, tmp_path):
    """hooks.py:760 and :1212: the interpreter is not part of a hook's identity, so
    the same script under python.exe is the same hook as under pythonw.exe and
    add_hook must refuse it rather than append a duplicate."""
    script = str(tmp_path / 'tools' / 'lint_hook.py')
    pyw = str(tmp_path / 'Py' / 'pythonw.exe')
    py = str(tmp_path / 'Py' / 'python.exe')
    _seed(acct, {'hooks': {'PostToolUse': [
        {'hooks': [{'type': 'command', 'command': f'"{pyw}" "{script}"'}]}]}})
    ok, err = hooks.add_hook('PostToolUse', f'"{py}" "{script}"', cfgdir=acct)
    assert (ok, err) == (False, 'that hook is already installed')
    assert _cmds(acct, 'PostToolUse') == [f'"{pyw}" "{script}"']


def test_an_ampersand_and_a_bare_percent_in_the_path_round_trip(acct, monkeypatch, tmp_path):
    """hooks.py:111-116 quotes the path, and `&` and a lone `%` are literal inside
    double quotes in bash, PowerShell and cmd. The command must keep both and the
    uninstall must still recognise it."""
    root = tmp_path / 'R&D 100%' / 'checkout'
    exe = str(tmp_path / 'Tools & Co' / 'python.exe')
    _repoint(monkeypatch, root, exe)
    script = os.path.join(str(root), 'claude_sessions', 'recall_hook.py')
    assert hooks.install_memory_hook(cfgdir=acct) is True
    assert _cmds(acct, 'UserPromptSubmit') == [f'"{exe}" "{script}"']
    assert hooks.memory_hook_installed(cfgdir=acct) is True
    assert hooks.uninstall_memory_hook(cfgdir=acct) is True
    assert hooks.memory_hook_installed(cfgdir=acct) is False


@pytest.mark.parametrize('matcher', ['Edit|Write|MultiEdit', 'mcp__.*', 'Bash(git *)', r'\bsudo\b'])
def test_a_matcher_with_regex_metacharacters_is_stored_verbatim(acct, matcher):
    """hooks.py:1203-1204 strips whitespace and nothing else. Claude Code reads the
    matcher, so archeus must write the exact text the user typed."""
    ok, err = hooks.add_hook('PreToolUse', 'echo hi', matcher, cfgdir=acct)
    assert (ok, err) == (True, '')
    assert _json(acct)['hooks']['PreToolUse'][0]['matcher'] == matcher


@pytest.mark.parametrize('event, command', [(None, 'echo hi'), ('PreToolUse', None)])
def test_a_missing_event_or_command_is_refused_without_a_write(acct, event, command):
    _seed(acct, {'hooks': {}})
    before = _raw(acct)
    ok, err = hooks.add_hook(event, command, cfgdir=acct)
    assert ok is False and err
    assert _raw(acct) == before


def test_remove_with_no_event_touches_nothing(acct):
    _seed(acct, {'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'echo x'}]}]}})
    before = _raw(acct)
    assert hooks.remove_hook(None, 0, cfgdir=acct) is False
    assert _raw(acct) == before


@pytest.mark.parametrize('value', ['', '   '])
def test_an_empty_claude_config_dir_falls_back_to_the_default_account(monkeypatch, tmp_path, value):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', value)
    assert config.get_config_dir() == os.path.join(config._USERPROFILE, '.claude')


def test_an_account_reached_through_dotdot_is_one_account(tmp_path):
    """config.py:902-921 dedupes by normalised absolute path, so `a/../a` and `a`
    are one account and a fan-out writes that settings.json once."""
    a = str(tmp_path / 'a')
    got = config.named_dirs('default', a, [{'name': 'alias', 'dir': str(tmp_path / 'a' / '..' / 'a')}])
    assert [d for _n, d in got] == [a]


def test_a_failed_replace_keeps_the_original_bytes_and_leaves_no_temp_file(acct, monkeypatch):
    """config.py:786-841: the temp file is unlinked when os.replace fails, so a
    failed save neither truncates settings.json nor leaves *.tmp behind."""
    _seed(acct, {'hooks': {}, 'permissions': {'allow': ['keep-me']}})
    before = _raw(acct)
    real = os.replace
    target = os.path.abspath(_settings(acct))

    def fail(src, dst, *a, **k):
        if os.path.abspath(str(dst)) == target:
            raise OSError(errno.EIO, 'disk gone')
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', fail)
    assert hooks.install_memory_hook(cfgdir=acct) is False
    assert _raw(acct) == before
    assert not [n for n in os.listdir(acct) if n.endswith('.tmp')]


# ── strict xfails: source defects ──────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:760 _PYEXE is `^"?[^"]*?python...\\s+`, so any word '
                          'before python is stripped; `echo python lint.py` and `python lint.py` '
                          'share the key `lint.py`, and hooks.py:1212-1220 refuses the second as '
                          'already installed')
def test_a_hook_that_only_mentions_python_blocks_a_real_one(acct):
    _seed(acct, {'hooks': {'PostToolUse': [
        {'hooks': [{'type': 'command', 'command': 'echo python lint.py'}]}]}})
    ok, err = hooks.add_hook('PostToolUse', 'python lint.py', cfgdir=acct)
    assert ok is True, err
    assert _cmds(acct, 'PostToolUse') == ['echo python lint.py', 'python lint.py']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:1164-1171 _move_across fans out by _cmd_keys, and the '
                          'over-matching _PYEXE at hooks.py:760 makes the user hook '
                          '`echo python lint.py` equal to archeus `python lint.py`, so removing '
                          'the archeus one deletes the user one in the other account')
def test_removing_a_hook_in_every_account_spares_a_users_similar_hook(acct, monkeypatch, tmp_path):
    cfg = str(tmp_path / 'claude-cfg')
    other = tmp_path / 'other'
    other.mkdir()
    other = str(other)
    _seed(cfg, {'hooks': {'PostToolUse': [
        {'hooks': [{'type': 'command', 'command': 'python lint.py'}]}]}})
    _seed(other, {'hooks': {'PostToolUse': [
        {'hooks': [{'type': 'command', 'command': 'echo python lint.py'}]}]}})
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('default', cfg), ('other', other)])
    assert hooks.remove_hook('PostToolUse', 0, True) is True
    assert _cmds(other, 'PostToolUse') == ['echo python lint.py']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:1157 `idx = int(index)` coerces the request body: None '
                          'and "x" raise, and True selects index 1 and deletes that hook; the GUI '
                          'passes body["index"] through untouched (gui_api.py:1746)')
@pytest.mark.parametrize('index', [None, 'x', True])
def test_a_non_integer_index_is_refused_and_removes_nothing(acct, index):
    _seed(acct, {'hooks': {'Stop': [
        {'hooks': [{'type': 'command', 'command': 'echo zero'}]},
        {'hooks': [{'type': 'command', 'command': 'echo one'}]}]}})
    before = _raw(acct)
    assert _outcome(hooks.remove_hook, 'Stop', index, True, acct) is False
    assert _raw(acct) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:1197 and :1204 call .strip() on the raw event, command '
                          'and matcher; a number or list from the GUI body raises AttributeError '
                          'instead of the (ok, error) pair add_hook promises')
@pytest.mark.parametrize('field, value', [('event', 5), ('event', ['Stop']),
                                          ('command', 42), ('matcher', 5)])
def test_add_hook_answers_a_wrong_typed_field_with_an_error_pair(acct, field, value):
    _seed(acct, {'hooks': {}})
    before = _raw(acct)
    kwargs = {'event': 'Stop', 'command': 'echo hi', 'matcher': ''}
    kwargs[field] = value
    got = _outcome(hooks.add_hook, cfgdir=acct, **kwargs)
    assert isinstance(got, tuple) and len(got) == 2 and got[0] is False
    assert _raw(acct) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:1221-1222 writes the hook at :1215-1216, then calls '
                          'set_label, whose hooks.py:861 `name.strip()` raises for a non-string '
                          'name from api_hooks_create (gui_api.py:1721); the hook is saved and the '
                          'request fails')
def test_add_hook_refuses_a_non_string_name_before_it_writes(acct):
    _seed(acct, {'hooks': {}})
    before = _raw(acct)
    got = _outcome(hooks.add_hook, 'Stop', 'echo hi', '', acct, name=42)
    assert isinstance(got, tuple) and got[0] is False
    assert _raw(acct) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='config.py:835-841 write_atomic removes its temp file only on '
                          '`except Exception`; a KeyboardInterrupt or SystemExit during the replace '
                          'leaves a *.tmp beside settings.json')
def test_an_interrupted_save_leaves_no_temp_file(acct, monkeypatch):
    _seed(acct, {'hooks': {}})
    real = os.replace
    target = os.path.abspath(_settings(acct))

    def interrupt(src, dst, *a, **k):
        if os.path.abspath(str(dst)) == target:
            raise KeyboardInterrupt
        return real(src, dst, *a, **k)

    monkeypatch.setattr(os, 'replace', interrupt)
    with pytest.raises(KeyboardInterrupt):
        hooks.install_memory_hook(cfgdir=acct)
    assert not [n for n in os.listdir(acct) if n.endswith('.tmp')]


@pytest.mark.skipif(os.name == 'nt', reason='POSIX file modes; Windows ignores chmod')
@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='config.py:844-845 write_json_atomic passes no mode, so config.py:812 '
                          'creates the temp file 0666 and os.replace installs it: a settings.json '
                          'the user made 0600 (it can hold env secrets) becomes 0644 on the first '
                          'hook install')
def test_rewriting_settings_keeps_its_owner_only_mode(acct):
    old = os.umask(0o022)
    try:
        _seed(acct, {'hooks': {}, 'env': {'TOKEN_NAME': 'x'}})
        os.chmod(_settings(acct), 0o600)
        assert hooks.install_memory_hook(cfgdir=acct) is True
        assert os.stat(_settings(acct)).st_mode & 0o777 == 0o600
    finally:
        os.umask(old)


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='config.py:914 named_dirs keeps a relative account dir as typed, '
                          'so hooks.py:1247 writes its settings.json under the process working '
                          'directory (config.py:902-921)')
def test_a_relative_account_dir_is_not_written_under_the_working_directory(acct, monkeypatch, tmp_path):
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setattr(config, 'all_config_dirs', lambda: config.named_dirs(
        'default', str(tmp_path / 'home' / '.claude'), [{'name': 'rel', 'dir': 'rel_acct'}]))
    hooks.across_accounts(hooks.install_memory_hook)
    assert not (work / 'rel_acct' / 'settings.json').exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='config.py:879-882 get_config_dir returns a relative '
                          'CLAUDE_CONFIG_DIR unchanged, so settings_path (hooks.py:23) and every '
                          'cfgdir=None write resolve against whatever the working directory is '
                          '(conditional: depends on how archeus is launched)')
def test_a_relative_claude_config_dir_resolves_to_an_absolute_path(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', 'rel' + os.sep + 'acct')
    assert os.path.isabs(config.get_config_dir())


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='hooks.py:111-116 _py_hook and hooks.py:432-435 '
                          '_memory_hook_command put the install path inside double quotes with no '
                          'escape, so a `%NAME%` pair is expanded by cmd.exe (conditional: only if '
                          'Claude Code runs hook commands through cmd.exe)')
def test_a_percent_name_pair_in_the_install_path_is_not_left_for_cmd_to_expand(acct, monkeypatch, tmp_path):
    _repoint(monkeypatch, tmp_path / 'a%TEMP%b', sys.executable)
    assert hooks.install_memory_hook(cfgdir=acct) is True
    cmd = _cmds(acct, 'UserPromptSubmit')[0]
    assert not re.search(r'%[A-Za-z_][A-Za-z0-9_]*%', cmd), cmd
