"""T-1835: round-27 gap probes for claude_sessions/hooks.py, worktree pv20-fxt8.

Source slice: the memory, limit, worklog and status installers and uninstallers
(hooks.py:437-456, 458-476, 498-541, 585-635, 660-707), the shared file layer
(_load and _save, hooks.py:748-763), command identity (_OUR_CMD and _is_ours,
hooks.py:398-428), the command writers (_py_hook and _memory_hook_command,
hooks.py:110-115 and :431-434), add_hook (hooks.py:1223-1260) and across_accounts
(hooks.py:735-745).

Probes, each docstring names the lines it leans on:
 1. hooks.py:442-446, 590-591, 601-603, 666-668 a wrong-shaped hooks or event block is refused, no write (passes)
 2. hooks.py:418, 466-476     a non-string command is kept and never claimed as ours (passes)
 3. hooks.py:398, 414-428, 466-476 uninstall keeps every look-alike the user wrote (passes)
 4. hooks.py:437-455, 498-541, 584-635 install and uninstall are idempotent (passes)
 5. hooks.py:434, 417-428     spaces, unicode and a spaced interpreter round trip (passes)
 6. hooks.py:748-763          a BOM and CRLF settings file keeps every key, not quarantined (passes)
 7. hooks.py:748-763, jsonstore.py:44-46 an unreadable settings file is never written (passes)
 8. hooks.py:463, 476, 541, 635, 707 uninstall from an unreadable file reports success (STRICT XFAIL)
 9. hooks.py:1256-1257        add_hook on an unreadable file says "already installed" (STRICT XFAIL)
10. hooks.py:735-745          one unreadable account does not stop the others (passes)
11. hooks.py:466, 531, 697    uninstall crashes on a non-dict entry beside ours (STRICT XFAIL)
12. hooks.py:461, 527, 692    uninstall crashes on a hooks block that is a list (STRICT XFAIL)
13. hooks.py:111-115, 434     a dollar sign in the path reaches the hook shell unescaped (STRICT XFAIL)
14. hooks.py:398, 454         a double quote in the path makes install non-idempotent (STRICT XFAIL)
15. hooks.py:516-520, 499-500 worklog install returns True with a SessionEnd block that cannot take it (STRICT XFAIL)
"""

import builtins
import errno
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import events, hooks, jsonstore  # noqa: E402


FAMILIES = {
    'memory': (hooks.install_memory_hook, hooks.uninstall_memory_hook,
               hooks.memory_hook_installed, ('UserPromptSubmit',)),
    'limit': (hooks.install_limit_hook, hooks.uninstall_limit_hook,
              hooks.limit_hook_installed, ('StopFailure',)),
    'worklog': (hooks.install_worklog_hook, hooks.uninstall_worklog_hook,
                hooks.worklog_hook_installed, ('SessionStart', 'SessionEnd')),
    'status': (hooks.install_status_hook, hooks.uninstall_status_hook,
               hooks.status_hook_installed,
               ('UserPromptSubmit', 'Notification', 'Stop', 'SessionEnd')),
}

WRONG_SHAPES = {
    'list-block': lambda ev: {'hooks': []},
    'string-block': lambda ev: {'hooks': 'x'},
    'string-event': lambda ev: {'hooks': {ev: 'x'}},
}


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


def _deny_reads(monkeypatch, d):
    target = os.path.abspath(_settings(d))
    real = builtins.open

    def fake(file, mode='r', *a, **kw):
        if mode == 'r' and os.path.abspath(str(file)) == target:
            raise PermissionError(errno.EACCES, 'denied', str(file))
        return real(file, mode, *a, **kw)

    monkeypatch.setattr(builtins, 'open', fake)


def _repoint(monkeypatch, root, exe):
    monkeypatch.setattr(hooks, '__file__', os.path.join(str(root), 'claude_sessions', 'hooks.py'))
    monkeypatch.setattr(sys, 'executable', exe)


def _bare_in_double_quotes(cmd, chars):
    """True when a double-quoted run of *cmd* holds one of *chars* unescaped.
    POSIX shells expand $ and ` inside double quotes."""
    for run in re.findall(r'"((?:[^"\\]|\\.)*)"', cmd):
        for c in chars:
            if re.search(r'(?<!\\)' + re.escape(c), run):
                return True
    return False


@pytest.mark.parametrize('shape', sorted(WRONG_SHAPES))
@pytest.mark.parametrize('name', ['memory', 'limit', 'status'])
def test_a_wrong_shaped_block_is_refused_and_the_file_is_untouched(acct, name, shape):
    """hooks.py:442-446 (memory), :590-591 and :601-603 (status), :666-668 (limit).
    Whatever the hand-written shape, the installer returns False and never saves
    over the user's keys."""
    install = FAMILIES[name][0]
    ev = FAMILIES[name][3][0]
    body = WRONG_SHAPES[shape](ev)
    body['permissions'] = {'allow': ['keep-me']}
    _seed(acct, body)
    before = _raw(acct)
    assert install(cfgdir=acct) is False
    assert _raw(acct) == before


def test_a_non_string_command_is_kept_and_never_claimed(acct):
    """hooks.py:418 str() of a non-string command never matches our shape, and
    hooks.py:466-476 keeps every hook that is not ours, so an uninstall writes
    nothing and a later install adds ours beside them."""
    _seed(acct, {'hooks': {'UserPromptSubmit': [
        {'hooks': [{'type': 'command', 'command': 42}]},
        {'hooks': [{'type': 'command', 'command': None}]},
    ]}})
    before = _raw(acct)
    assert hooks.memory_hook_installed(cfgdir=acct) is False
    assert hooks.uninstall_memory_hook(cfgdir=acct) is True
    assert _raw(acct) == before
    assert hooks.install_memory_hook(cfgdir=acct) is True
    assert len(_json(acct)['hooks']['UserPromptSubmit']) == 3


def test_uninstall_keeps_every_lookalike_the_user_wrote(acct, tmp_path):
    """hooks.py:398 (_OUR_CMD fullmatch) and :414-428 (_is_ours): a command with
    extra arguments, an echo wrapper, a different file name, an unquoted path or a
    same-named script under another directory is the user's hook. Uninstall removes
    none of them (hooks.py:466-476)."""
    ours = os.path.join(os.path.dirname(os.path.abspath(hooks.__file__)), 'recall_hook.py')
    py = sys.executable
    elsewhere = str(tmp_path / 'elsewhere' / 'recall_hook.py')
    cmds = [
        f'"{py}" "{ours}" --verbose',
        f'echo "{ours}"',
        f'"{py}" "{ours}.bak"',
        f'{py} {ours}',
        f'"{py}" "{elsewhere}"',
    ]
    _seed(acct, {'hooks': {'UserPromptSubmit': [
        {'hooks': [{'type': 'command', 'command': c}]} for c in cmds]}})
    before = _raw(acct)
    assert hooks.memory_hook_installed(cfgdir=acct) is False
    assert hooks.uninstall_memory_hook(cfgdir=acct) is True
    assert _raw(acct) == before
    assert hooks.install_memory_hook(cfgdir=acct) is True
    got = [h['command'] for e in _json(acct)['hooks']['UserPromptSubmit'] for h in e['hooks']]
    assert got[:len(cmds)] == cmds
    assert len(got) == len(cmds) + 1


@pytest.mark.parametrize('name', sorted(FAMILIES))
def test_install_and_uninstall_are_idempotent(acct, name):
    """hooks.py:448-455 (memory), :505-520 (worklog), :598-606 (status),
    :676-687 (limit): a second install with the same command writes nothing, and
    a second uninstall of an absent hook returns True without a write."""
    install, uninstall, installed, evs = FAMILIES[name]
    assert install(cfgdir=acct) is True
    once = _raw(acct)
    assert install(cfgdir=acct) is True
    assert _raw(acct) == once, 'a second install rewrote an unchanged file'
    hk = _json(acct)['hooks']
    assert all(len(hk[e]) == 1 for e in evs)
    assert installed(cfgdir=acct) is True
    assert uninstall(cfgdir=acct) is True
    after = _raw(acct)
    assert uninstall(cfgdir=acct) is True
    assert _raw(acct) == after
    assert installed(cfgdir=acct) is False


def test_a_spaced_unicode_path_and_interpreter_round_trip(acct, monkeypatch, tmp_path):
    """hooks.py:434 quotes the interpreter and the script; hooks.py:417-428
    recognises the written command by its path. A space and non-ASCII in both must
    survive the JSON round trip and the uninstall match."""
    root = tmp_path / 'my checkout ünï'
    exe = str(tmp_path / 'Py Home ünï' / 'python.exe')
    _repoint(monkeypatch, root, exe)
    script = os.path.join(str(root), 'claude_sessions', 'recall_hook.py')
    assert hooks.install_memory_hook(cfgdir=acct) is True
    cmd = _json(acct)['hooks']['UserPromptSubmit'][0]['hooks'][0]['command']
    assert cmd == f'"{exe}" "{script}"'
    assert hooks.memory_hook_installed(cfgdir=acct) is True
    assert hooks.uninstall_memory_hook(cfgdir=acct) is True
    assert hooks.memory_hook_installed(cfgdir=acct) is False


def test_a_bom_and_crlf_settings_file_keeps_every_key(acct):
    """jsonstore.py:33 reads utf-8-sig and hooks.py:748-763 rewrites the file
    through the atomic writer. Line endings and a BOM must not drop the user's
    keys or get the file moved aside as corrupt."""
    text = '﻿' + json.dumps({
        'permissions': {'allow': ['keep-me']},
        'outputStyle': 'x',
        'hooks': {'UserPromptSubmit': [
            {'hooks': [{'type': 'command', 'command': 'echo hi'}]}]},
    }, indent=2).replace('\n', '\r\n')
    _seed(acct, text=text)
    assert hooks.install_memory_hook(cfgdir=acct) is True
    got = _json(acct)
    assert got['permissions'] == {'allow': ['keep-me']}
    assert got['outputStyle'] == 'x'
    assert [h['command'] for e in got['hooks']['UserPromptSubmit'] for h in e['hooks']][0] == 'echo hi'
    assert not [n for n in os.listdir(acct) if '.corrupt-' in n]


@pytest.mark.parametrize('name', sorted(FAMILIES))
def test_an_unreadable_settings_file_is_never_written(acct, monkeypatch, name):
    """hooks.py:754 (_load) reads through jsonstore, which records an OSError as
    unreadable (jsonstore.py:44-46) instead of quarantining it. hooks.py:761-762
    (_save) then refuses the write. The file keeps every byte and nothing is moved
    aside."""
    install = FAMILIES[name][0]
    _seed(acct, {'hooks': {}, 'permissions': {'allow': ['keep-me']}})
    before = _raw(acct)
    _deny_reads(monkeypatch, acct)
    assert install(cfgdir=acct) is False
    assert os.path.abspath(_settings(acct)) in jsonstore.unreadable
    assert _raw(acct) == before
    assert not [n for n in os.listdir(acct) if '.corrupt-' in n]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py:463 (memory), :541 (worklog), :635 (status), '
                          ':707 (limit) return True after an unreadable read, so the '
                          'caller reports the hook removed while it is still in the file')
@pytest.mark.parametrize('name', sorted(FAMILIES))
def test_uninstalling_from_an_unreadable_file_does_not_report_success(acct, monkeypatch, name):
    install, uninstall, _installed, _evs = FAMILIES[name]
    assert install(cfgdir=acct) is True
    _deny_reads(monkeypatch, acct)
    assert uninstall(cfgdir=acct) is False


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py:1256-1257 reports "that hook is already installed" '
                          'when the write was refused because settings.json is unreadable')
def test_add_hook_on_an_unreadable_file_does_not_say_already_installed(acct, monkeypatch):
    _seed(acct, {'hooks': {}})
    _deny_reads(monkeypatch, acct)
    ok, err = hooks.add_hook('UserPromptSubmit', 'echo hi', cfgdir=acct)
    assert ok is False
    assert err != 'that hook is already installed'


def test_one_unreadable_account_does_not_stop_the_others(acct, monkeypatch, tmp_path):
    """hooks.py:735-745 (across_accounts) gives each account its own result, so one
    unreadable settings file yields False for that account and True for the rest,
    and only the readable accounts are written."""
    dirs = {}
    for name in ('a', 'b', 'c'):
        d = tmp_path / name
        d.mkdir()
        dirs[name] = str(d)
    _seed(dirs['b'], {'hooks': {}})
    before_b = _raw(dirs['b'])
    monkeypatch.setattr(hooks, 'account_dirs', lambda: list(dirs.items()))
    _deny_reads(monkeypatch, dirs['b'])
    assert hooks.across_accounts(hooks.install_memory_hook) == {'a': True, 'b': False, 'c': True}
    assert _raw(dirs['b']) == before_b
    for name in ('a', 'c'):
        assert hooks.memory_hook_installed(cfgdir=dirs[name]) is True


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: hooks.py:466 (memory), :531 (worklog) and :697 (limit) call '
                          'entry.get on a non-dict item, so uninstall dies where install '
                          'survives (install side is xfail in test_gaps25_hooks_a)')
@pytest.mark.parametrize('name', ['memory', 'limit', 'worklog'])
def test_uninstall_survives_a_non_dict_entry_beside_ours(acct, name):
    install, uninstall, installed, evs = FAMILIES[name]
    assert install(cfgdir=acct) is True
    data = _json(acct)
    data['hooks'][evs[0]].insert(0, 'junk')
    _seed(acct, data)
    assert uninstall(cfgdir=acct) is True
    assert installed(cfgdir=acct) is False
    assert 'junk' in _json(acct)['hooks'][evs[0]]


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: hooks.py:461 (memory), :527 (worklog) and :692 (limit) call '
                          '.get on the hooks block without checking it is a dict, so a '
                          'list-shaped block crashes uninstall that install refuses')
@pytest.mark.parametrize('name', ['memory', 'limit', 'worklog'])
def test_uninstall_leaves_a_hooks_list_alone(acct, name):
    uninstall = FAMILIES[name][1]
    _seed(acct, {'hooks': ['x'], 'permissions': {'allow': ['keep']}})
    before = _raw(acct)
    assert uninstall(cfgdir=acct) is True
    assert _raw(acct) == before


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py:115 (_py_hook) and :434 (_memory_hook_command) wrap '
                          'the path in double quotes without escaping $, so the hook shell '
                          'expands it; the comment at :111-112 says the command does not '
                          'depend on $-expansion')
def test_a_dollar_sign_in_the_install_path_is_escaped_for_the_hook_shell(acct, monkeypatch, tmp_path):
    _repoint(monkeypatch, tmp_path / 'cost$HOME', sys.executable)
    assert hooks.install_memory_hook(cfgdir=acct) is True
    cmd = _json(acct)['hooks']['UserPromptSubmit'][0]['hooks'][0]['command']
    assert not _bare_in_double_quotes(cmd, '$`'), cmd


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py:398 (_OUR_CMD) cannot match a quoted path that holds '
                          'a double quote, so _is_ours misses it and :454 appends a second copy '
                          'on every install')
def test_a_double_quote_in_the_path_does_not_duplicate_the_hook(acct, monkeypatch, tmp_path):
    _repoint(monkeypatch, tmp_path / 'say "hi"', sys.executable)
    assert hooks.install_memory_hook(cfgdir=acct) is True
    assert hooks.install_memory_hook(cfgdir=acct) is True
    assert len(_json(acct)['hooks']['UserPromptSubmit']) == 1


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: hooks.py:516-517 skips a SessionEnd block that is not a list, '
                          'then hooks.py:520 returns True with the hook not installed; the '
                          'docstring at :499-500 promises True only when present, and the '
                          'status installer returns False for the same shape (:602-603)')
def test_worklog_install_refuses_when_one_event_block_cannot_take_it(acct):
    _seed(acct, {'hooks': {'SessionEnd': 'junk'}})
    assert hooks.install_worklog_hook(cfgdir=acct) is False
    assert hooks.worklog_hook_installed(cfgdir=acct) is False
