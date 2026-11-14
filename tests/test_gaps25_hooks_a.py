"""T-1743 · gap probes in claude_sessions/hooks.py for the recall, recent-work,
limit and purge writers. Every path is under tmp_path; no subprocess, no network.

Slice: the user-scope installers and readers for the recall, worklog and limit
hooks (hooks.py 437-716), `_purge_legacy` (1062-1090) and the settings load they
share (`_load`, 753-759, through jsonstore.load). Ten probes, highest risk first:

 1. 479-483 — `memory_hook_installed` reads only the `hooks` block, so a recall
    hook the user disabled reads as absent and the UI offers to install it again.
    HOOK_STATE_KEYS (390-393) names this exact failure as the bug to avoid.
    Strict xfail.
 2. 548-555 — `worklog_hook_installed` has the same blind spot. Strict xfail.
 3. 712-716 — `limit_hook_installed` has the same blind spot. Strict xfail.
 4. 441-455 — `install_memory_hook` appends a second ENABLED copy beside a copy
    the user turned OFF. add_hook (1250-1251) and _add_template (1036-1037)
    refuse exactly that duplicate. Strict xfail.
 5. 508-523 (worklog) and 666-689 (limit) — the same duplicate, one probe per
    installer. Strict xfail, parametrized.
 6. 441-443 is refused for a non-list event value, but the `hooks` block itself
    is not checked: install_memory_hook (441-442), install_worklog_hook (504-509)
    and install_limit_hook (666-667) call `setdefault` on a list and crash with
    AttributeError. install_status_hook refuses the same shape (593-594). Strict
    xfail, parametrized.
 7. 678-681 — repairing a stale matcher writes `entry['matcher']` on the WHOLE
    entry, so a foreign hook sharing that entry changes its matcher too. Strict
    xfail.
 8. 447 (memory) and 514 (worklog) — a non-dict item in a hand-edited event list
    crashes the installer on `entry.get`. install_status_hook survives the same
    junk (pinned by tests/test_hooks_status.py). Strict xfail, parametrized.
 9. 1072 — `_purge_legacy` calls `h.get` on a non-dict hook item and the menu
    action dies, where the hooks menu (972, through _entry_commands 772) lists
    the same item. Strict xfail.
10. jsonstore.py:35 (utf-8-sig) — a settings.json with a UTF-8 BOM keeps its
    hooks and its other keys when install_memory_hook rewrites it, and is not
    moved aside as corrupt. Passing guard.

Pins already in tests/ and not repeated here: corrupt or wrong-type settings
(test_gaps3_claude_sessions_hooks_a), StopFailure block refusal, foreign
sibling on uninstall, purge of broken hooks and the empty-entry xfail
(test_gaps18_hooks_a), move and index guards (test_gaps9_hooks_a/b), status hook
install and disabled state (test_hooks_status).
"""

import json

import pytest

from claude_sessions import config, hooks


@pytest.fixture
def home(monkeypatch, tmp_path):
    d = tmp_path / 'acct'
    d.mkdir()
    monkeypatch.setattr(hooks, 'settings_path', str(tmp_path / 'decoy' / 'settings.json'))
    monkeypatch.setattr(config, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(hooks, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(hooks, 'flash', lambda *a, **k: None)
    return d


def _seed(d, doc):
    text = doc if isinstance(doc, str) else json.dumps(doc)
    (d / 'settings.json').write_text(text, encoding='utf-8')


def _read(d):
    return json.loads((d / 'settings.json').read_text(encoding='utf-8'))


def _copies(block, event, script):
    return sum(1 for e in (block or {}).get(event) or []
               if isinstance(e, dict)
               for h in e.get('hooks') or []
               if isinstance(h, dict) and script in str(h.get('command', '')))


def _ours_cmd(cmd_fn):
    return {'type': 'command', 'command': cmd_fn(), 'timeout': 5}


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:479-483 memory_hook_installed reads only the `hooks` block; a '
    'recall hook the user disabled (hooks_disabled) reports as not installed, '
    'the exact failure HOOK_STATE_KEYS (hooks.py:390-393) says to avoid'))
def test_memory_hook_installed_sees_a_disabled_copy(home):
    _seed(home, {'hooks_disabled': {'UserPromptSubmit': [
        {'hooks': [_ours_cmd(hooks._memory_hook_command)]}]}})
    assert hooks.memory_hook_installed(cfgdir=str(home)) is True


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:548-555 worklog_hook_installed reads only the `hooks` block; a '
    'disabled recent-work hook reports as not installed (see HOOK_STATE_KEYS, '
    'hooks.py:390-393)'))
def test_worklog_hook_installed_sees_a_disabled_copy(home):
    _seed(home, {'hooks_disabled': {'SessionEnd': [
        {'hooks': [_ours_cmd(hooks._worklog_hook_command)]}]}})
    assert hooks.worklog_hook_installed(cfgdir=str(home)) is True


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:712-716 limit_hook_installed reads only the `hooks` block; a '
    'disabled rotation hook reports as not installed (see HOOK_STATE_KEYS, '
    'hooks.py:390-393)'))
def test_limit_hook_installed_sees_a_disabled_copy(home):
    _seed(home, {'hooks_disabled': {'StopFailure': [
        {'matcher': 'rate_limit', 'hooks': [_ours_cmd(hooks._limit_hook_command)]}]}})
    assert hooks.limit_hook_installed(cfgdir=str(home)) is True


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:441-455 install_memory_hook checks only the `hooks` block and '
    'appends a second enabled copy beside a disabled one; add_hook (1250-1251) '
    'and _add_template (1036-1037) refuse that duplicate on purpose'))
def test_install_memory_hook_does_not_duplicate_a_disabled_copy(home):
    _seed(home, {'hooks_disabled': {'UserPromptSubmit': [
        {'hooks': [_ours_cmd(hooks._memory_hook_command)]}]}})
    hooks.install_memory_hook(cfgdir=str(home))
    assert _copies(_read(home).get('hooks'), 'UserPromptSubmit', 'recall_hook.py') == 0


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:508-523 (worklog) and hooks.py:666-689 (limit) append a second '
    'enabled copy beside a disabled one; add_hook (1250-1251) refuses that '
    'duplicate on purpose'))
@pytest.mark.parametrize('install, event, matcher, script, cmd_fn', [
    (hooks.install_worklog_hook, 'SessionEnd', None, 'worklog_hook.py', hooks._worklog_hook_command),
    (hooks.install_limit_hook, 'StopFailure', 'rate_limit', 'limit_hook.py', hooks._limit_hook_command),
])
def test_installers_do_not_duplicate_a_disabled_copy(home, install, event, matcher, script, cmd_fn):
    disabled = {'hooks': [_ours_cmd(cmd_fn)]}
    if matcher:
        disabled['matcher'] = matcher
    _seed(home, {'hooks_disabled': {event: [disabled]}})
    install(cfgdir=str(home))
    assert _copies(_read(home).get('hooks'), event, script) == 0


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:441-442, 504-509 and 666-667 call setdefault on the `hooks` value '
    'without a dict check, so a hooks block that is a list crashes with '
    'AttributeError; install_status_hook refuses the same shape (hooks.py:593-594)'))
@pytest.mark.parametrize('install', [
    hooks.install_memory_hook, hooks.install_worklog_hook, hooks.install_limit_hook,
])
def test_installers_refuse_a_hooks_block_that_is_not_a_dict(home, install):
    _seed(home, {'hooks': []})
    assert install(cfgdir=str(home)) is False
    assert _read(home) == {'hooks': []}


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:447 install_memory_hook calls entry.get on every item of the event '
    'list, so one non-dict item from a hand edit raises AttributeError; '
    'install_status_hook skips such junk (hooks.py:584-585)'))
def test_install_memory_hook_survives_a_non_dict_item(home):
    _seed(home, {'hooks': {'UserPromptSubmit': ['junk']}})
    assert hooks.install_memory_hook(cfgdir=str(home)) is True
    assert 'junk' in _read(home)['hooks']['UserPromptSubmit']


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:514 install_worklog_hook calls entry.get on every item of the event '
    'list, so one non-dict item raises AttributeError; install_status_hook skips '
    'such junk (hooks.py:584-585)'))
def test_install_worklog_hook_survives_a_non_dict_item(home):
    _seed(home, {'hooks': {'SessionStart': ['junk']}})
    assert hooks.install_worklog_hook(cfgdir=str(home)) is True
    assert 'junk' in _read(home)['hooks']['SessionStart']


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:678-681 repairs a stale matcher by assigning entry["matcher"] on '
    'the whole entry, so a foreign hook sharing the entry has its matcher '
    'rewritten to rate_limit; the repair should touch only our hook'))
def test_limit_repair_does_not_rewrite_a_foreign_sibling_matcher(home):
    theirs = {'type': 'command', 'command': '"python" "/elsewhere/their_hook.py"'}
    ours = _ours_cmd(hooks._limit_hook_command)
    ours['timeout'] = 3
    _seed(home, {'hooks': {'StopFailure': [
        {'matcher': 'server_error', 'hooks': [theirs, ours]}]}})
    assert hooks.install_limit_hook(cfgdir=str(home)) is True
    entry = _read(home)['hooks']['StopFailure'][0]
    assert entry['matcher'] == 'server_error'
    assert theirs in entry['hooks']


@pytest.mark.xfail(strict=True, reason=(
    'hooks.py:1072 _purge_legacy calls h.get on every hook item; a non-dict item '
    'raises AttributeError and the menu action dies, though the hooks menu lists '
    'the same item without error (_entry_commands, hooks.py:772)'))
def test_purge_legacy_skips_a_non_dict_hook_item(home):
    healthy = {'type': 'command', 'command': 'git status -sb'}
    doc = {'hooks': {'Stop': [{'hooks': ['junk', healthy]}]}}
    _seed(home, doc)
    hooks._purge_legacy(cfgdir=str(home))
    assert _read(home) == doc


def test_install_memory_hook_keeps_hooks_and_other_keys_through_a_bom(home):
    doc = {'permissions': {'allow': ['Read']},
           'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'git status -sb'}]}]}}
    (home / 'settings.json').write_bytes(b'\xef\xbb\xbf' + json.dumps(doc).encode('utf-8'))
    assert hooks.install_memory_hook(cfgdir=str(home)) is True
    after = _read(home)
    assert after['permissions'] == {'allow': ['Read']}
    assert after['hooks']['Stop'] == doc['hooks']['Stop']
    assert _copies(after['hooks'], 'UserPromptSubmit', 'recall_hook.py') == 1
    assert not [p for p in home.iterdir() if '.corrupt-' in p.name]
