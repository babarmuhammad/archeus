"""T-1349 · highest-risk test gaps in claude_sessions/hooks.py 1287-1318.

Card slice: `_toggle_or_remove` — claude_sessions/hooks.py 1287-1318 at tip
10d688c0. This container's checkout carries that function 58 lines later, at
1345-1380, and it is the only `_toggle_or_remove` in the file; the tip itself
is unreadable here (no git), so the mapping below was made by reading the
function in this checkout in full and matching each of the card's ten
candidates to a branch in it. Both numbers are quoted: `card -> checkout`.

Selected branches, ranked (denial/fail-closed first, then boundaries, then
error paths). These are hand-read candidates, NOT measured coverage:

 1. 1293-1294 -> 1351-1352 — menu answers None, 'cancel' or an unknown value:
    no toggle, label, remove, confirm or flash happens.
 2. 1315-1316 -> 1377-1378 — remove declined at confirm(danger=True):
    remove_hook never runs, nothing is flashed.
 3. 1317-1318 -> 1379-1380 — remove that fails to write flashes 'Write failed',
    never 'Hook removed', and carries ok=False.
 4. 1295-1296 -> 1353-1354 — toggle direction: state 'on' passes enabled False,
    state 'off' passes True.
 5. 1296-1298 -> 1354-1356 — toggle write failure flashes 'Write failed' once
    with ok=False and returns; no second action follows.
 6. 1287-1289 -> 1345-1347 — malformed selector (no ':', a non-integer index,
    the wrong number of parts) raises ValueError before any menu opens.
 7. 1299-1304 -> 1357-1362 — label with state 'off' reads `hooks_disabled`
    (through `_load(cfgdir)`, so the asked-for account); an index past the
    block end, and a missing/None block, return without a prompt or set_label.
 8. 1308-1312 -> 1366-1374 — label defaults fall back to `_hook_label` and
    `category_of` only when the saved row is empty; a blank name is saved as
    '' through set_label only; ESC (None from ui.text_input) on the Name OR on
    the Category prompt cancels without saving.
 9. 1317 -> 1379 — remove with state 'off' passes enabled False, so the
    disabled block is the one that loses the entry.
10. 1305-1306 -> 1363-1364 — the label path reads command keys from the
    SELECTED entry only: a middle index is used, and neither the block's first
    nor its last entry nor another event's entries are ever keyed on.

Mutation-checked against copies of the source in scratch: each probe below
fails when its own branch is removed, inverted or made tolerant.

Seams: hooks.menu, hooks.text_input, hooks.confirm, hooks.flash,
hooks.set_hook_enabled, hooks.remove_hook, hooks.set_label, hooks.label_of and
hooks._load are recording fakes. `_hook_label` and `category_of` stay real but
are reached only through the faked `label_of`, so nothing reads settings.
No TUI, no real config, no subprocess.
"""

import copy
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import hooks

A = {'hooks': [{'type': 'command', 'command': 'echo alpha'}]}
B = {'hooks': [{'type': 'command', 'command': 'echo beta'}]}
C = {'hooks': [{'type': 'command', 'command': 'echo gamma'}]}
D = {'hooks': [{'type': 'command', 'command': 'echo delta'}]}

CFG = 'synthetic-cfg'
MENU = ('menu', 'HOOK', ['toggle', 'label', 'remove', 'cancel'])


@pytest.fixture
def rig(monkeypatch):
    r = SimpleNamespace(log=[], menu_answer=None, texts=[], confirm_answer=True,
                        enabled_ok=True, removed_ok=True, doc={}, label_row={})

    def menu(items, title, **kw):
        r.log.append(('menu', title, [v for _, v in items]))
        return r.menu_answer

    def text_input(prompt, default=''):
        r.log.append(('text', prompt, default))
        if not r.texts:
            raise AssertionError('unexpected prompt: %s' % prompt)
        return r.texts.pop(0)

    def confirm(question, danger=False, **kw):
        r.log.append(('confirm', question, danger))
        return r.confirm_answer

    def flash(msg, ok=True, secs=0.8):
        r.log.append(('flash', msg, ok))

    def set_hook_enabled(event, index, enabled, cfgdir=None, problems=None):
        r.log.append(('enable', event, index, enabled, cfgdir))
        return r.enabled_ok

    def remove_hook(event, index, enabled=True, cfgdir=None, problems=None):
        r.log.append(('remove', event, index, enabled, cfgdir))
        return r.removed_ok

    def set_label(event, cmds, name=None, cat=None):
        r.log.append(('label', event, list(cmds), name, cat))
        return True

    def label_of(event, cmds):
        r.log.append(('label_of', event, list(cmds)))
        return dict(r.label_row)

    def _load(cfgdir=None):
        r.log.append(('load', cfgdir))
        return copy.deepcopy(r.doc)

    monkeypatch.setattr(hooks, 'menu', menu)
    monkeypatch.setattr(hooks, 'text_input', text_input)
    monkeypatch.setattr(hooks, 'confirm', confirm)
    monkeypatch.setattr(hooks, 'flash', flash)
    monkeypatch.setattr(hooks, 'set_hook_enabled', set_hook_enabled)
    monkeypatch.setattr(hooks, 'remove_hook', remove_hook)
    monkeypatch.setattr(hooks, 'set_label', set_label)
    monkeypatch.setattr(hooks, 'label_of', label_of)
    monkeypatch.setattr(hooks, '_load', _load)
    return r


def _effects(rig):
    """Every call that changes something, or tells the user it did."""
    return [e for e in rig.log if e[0] in ('enable', 'remove', 'label', 'confirm', 'flash')]


def _prompts(rig):
    return [e for e in rig.log if e[0] == 'text']


def _flashes(rig):
    return [e for e in rig.log if e[0] == 'flash']


def _writes(rig):
    return [e for e in rig.log if e[0] in ('enable', 'remove', 'label')]


def _snapshot(rig):
    """What the SOURCE called, taken right after the action. `_hook_label` and
    `category_of` are left real and both reach the faked `label_of`, so any
    expected value a test computes afterwards would append to the same log."""
    return list(rig.log)


# ── 1 · menu refusal (1293-1294 -> 1351-1352) ────────────────
@pytest.mark.parametrize('answer', [None, 'cancel', 'bogus', ''])
def test_menu_refusal_touches_nothing(rig, answer):
    """Catches: the `act not in (...)` guard dropped or widened to 'cancel' —
    an answer that is not an action would still fall through to a write."""
    rig.menu_answer = answer
    rig.doc = {'hooks': {'Stop': [A]}}
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert rig.log == [MENU]


# ── 2 · declined removal (1315-1316 -> 1377-1378) ────────────
def test_declined_remove_never_calls_remove_hook(rig):
    """Catches: `if not confirm(...)` removed, or the danger flag lost —
    a declined deletion would still reach remove_hook."""
    rig.menu_answer = 'remove'
    rig.confirm_answer = False
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert ('confirm', 'Remove this hook?', True) in rig.log
    assert not [e for e in rig.log if e[0] == 'remove']
    assert _flashes(rig) == []


# ── 3 · remove write failure (1317-1318 -> 1379-1380) ────────
@pytest.mark.parametrize('removed, message', [(True, 'Hook removed'), (False, 'Write failed')])
def test_remove_flashes_the_outcome_of_the_write(rig, removed, message):
    """Catches: the success message shown unconditionally on failure."""
    rig.menu_answer = 'remove'
    rig.removed_ok = removed
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _flashes(rig)[-1][:2] == ('flash', message)


def test_remove_write_failure_is_flashed_as_a_failure(rig):
    """Catches: `ok=ok` replaced by `ok=True` — a delete that did not stick
    would flash green."""
    rig.menu_answer = 'remove'
    rig.removed_ok = False
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _flashes(rig) == [('flash', 'Write failed', False)]


# ── 4 · toggle direction (1295-1296 -> 1353-1354) ────────────
@pytest.mark.parametrize('state, enabled', [('on', False), ('off', True)])
def test_toggle_maps_the_state_to_the_opposite_direction(rig, state, enabled):
    """Catches: `state == 'off'` inverted or pinned — the hook would be moved
    into the block it already sits in, or an index kept as text."""
    rig.menu_answer = 'toggle'
    hooks._toggle_or_remove(state + ':PreToolUse:2', CFG)
    assert _effects(rig) == [('enable', 'PreToolUse', 2, enabled, CFG),
                             ('flash', 'Toggled', True)]


# ── 5 · toggle write failure (1296-1298 -> 1354-1356) ────────
def test_toggle_write_failure_flashes_once_and_stops(rig):
    """Catches: the failure branch flashing 'Toggled', and the `return` after
    it being dropped (which would fall through to the remove path)."""
    rig.menu_answer = 'toggle'
    rig.enabled_ok = False
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _effects(rig) == [('enable', 'Stop', 0, False, CFG),
                             ('flash', 'Write failed', False)]


# ── 6 · malformed selector (1287-1289 -> 1345-1347) ──────────
@pytest.mark.parametrize('selector', ['Stop', 'on:Stop', 'on:Stop:x', 'on:Stop:', 'on:Stop:1:2'])
def test_malformed_selector_raises_before_the_menu(rig, selector):
    """Catches: a tolerant parse (pad/`isdigit` fallback) — a broken selector
    would open a menu and act on the wrong row."""
    with pytest.raises(ValueError):
        hooks._toggle_or_remove(selector, CFG)
    assert rig.log == []


# ── 7 · label block selection and bounds (1299-1304 -> 1357-1362) ──
def test_label_off_state_reads_the_disabled_block(rig):
    """Catches: the block expression pinned to 'hooks' — an off-state rename
    would read and key the enabled entry instead. The read goes through
    `_load(cfgdir)`, so the account the caller is looking at is the one asked."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}, 'hooks_disabled': {'Stop': [B]}}
    rig.texts = ['', '']
    hooks._toggle_or_remove('off:Stop:0', CFG)
    calls = _snapshot(rig)
    assert hooks._hook_label(B, 'Stop') != hooks._hook_label(A, 'Stop')
    assert ('load', CFG) in calls
    assert [e for e in calls if e[0] == 'text'][0] == (
        'text', 'Name:', hooks._hook_label(B, 'Stop'))
    assert ('label', 'Stop', hooks._cmd_keys(B), '', '') in calls
    assert not [e for e in calls if e[0] in ('label_of', 'label')
                and e[2] == hooks._cmd_keys(A)]


def test_label_index_past_the_block_end_returns_quietly(rig):
    """Catches: `if idx >= len(block): return` dropped — the rename would walk
    off the end of the list and still save."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    hooks._toggle_or_remove('on:Stop:1', CFG)
    assert rig.log == [MENU, ('load', CFG)]


def test_label_on_a_missing_state_block_returns_quietly(rig):
    """Catches: the `or {}` / `or []` guards on the block expression being
    dropped — a hand-edited settings.json with `hooks_disabled: null` would
    raise, and a rename would be offered for a hook that is not there."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}, 'hooks_disabled': None}
    hooks._toggle_or_remove('off:Stop:0', CFG)
    assert rig.log == [MENU, ('load', CFG)]


# ── 8 · label defaults, blank name, ESC (1308-1312 -> 1366-1374) ──
def test_label_defaults_fall_back_to_the_hook_and_its_category(rig):
    """Catches: `or _hook_label(...)` / `or category_of(...)` dropped from the
    prompt defaults — the user would be asked to retype a name from scratch."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    rig.texts = ['named', 'filed']
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _prompts(rig)[0] == ('text', 'Name:', hooks._hook_label(A, 'Stop'))
    assert _prompts(rig)[1] == ('text', 'Category:', hooks.category_of(A, 'Stop'))


def test_label_saved_values_override_the_defaults(rig):
    """Catches: the saved row being ignored in favour of the derived label."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    rig.label_row = {'name': 'mine', 'cat': 'Mine'}
    rig.texts = ['mine', 'Mine']
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _prompts(rig)[0] == ('text', 'Name:', 'mine')
    assert _prompts(rig)[1] == ('text', 'Category:', 'Mine')


def test_blank_name_is_saved_as_empty_through_set_label_only(rig):
    """Catches: an empty answer being coerced to None (which `set_label` reads
    as "leave that field alone" instead of "clear it"), the Saved flash going
    missing, and the label branch falling through into the remove path."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    rig.texts = ['', 'Filed']
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _effects(rig) == [('label', 'Stop', hooks._cmd_keys(A), '', 'Filed'),
                             ('flash', 'Saved', True)]
    assert not [e for e in rig.log if e[0] in ('enable', 'remove', 'confirm')]


def test_escape_on_the_name_prompt_leaves_the_saved_label_alone(rig):
    """Catches: the `name is None` guard dropped — ESC would save the old name
    back (or an empty one) instead of cancelling."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    rig.label_row = {'name': 'mine', 'cat': 'Mine'}
    rig.texts = [None, 'Mine']
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _writes(rig) == []
    assert _flashes(rig) == []
    assert _prompts(rig) == [('text', 'Name:', 'mine')]


def test_escape_on_the_category_prompt_leaves_the_saved_label_alone(rig):
    """Catches: the `cat is None` guard dropped — ESC on the second prompt
    would call set_label with cat=None, keeping the old category while the
    name half of the edit is thrown away."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'Stop': [A]}}
    rig.label_row = {'name': 'mine', 'cat': 'Mine'}
    rig.texts = ['mine', None]
    hooks._toggle_or_remove('on:Stop:0', CFG)
    assert _writes(rig) == []
    assert _flashes(rig) == []
    assert _prompts(rig) == [('text', 'Name:', 'mine'),
                             ('text', 'Category:', 'Mine')]


# ── 9 · remove targets the state block (1317 -> 1379) ────────
def test_remove_in_the_off_state_targets_the_disabled_block(rig):
    """Catches: `state == 'on'` pinned to True or inverted — the enabled copy
    would be deleted instead of the disabled one the user pointed at — and the
    cfgdir being dropped, which fans the delete out to every account."""
    rig.menu_answer = 'remove'
    hooks._toggle_or_remove('off:Stop:0', CFG)
    assert _effects(rig) == [('confirm', 'Remove this hook?', True),
                             ('remove', 'Stop', 0, False, CFG),
                             ('flash', 'Hook removed', True)]


# ── 10 · keys come from the selected entry (1305-1306 -> 1363-1364) ──
def test_label_reads_command_keys_from_the_selected_entry_only(rig):
    """Catches: `_cmd_keys(entry)` replaced by `block[0]` or `block[-1]` — the
    middle row would be renamed by its index but labelled under whichever
    entry happens to sit at the end of the block, and another event's entries
    would never be touched."""
    rig.menu_answer = 'label'
    rig.doc = {'hooks': {'PreToolUse': [C], 'Stop': [A, B, D]}}
    rig.texts = ['named', 'filed']
    hooks._toggle_or_remove('on:Stop:1', CFG)
    calls = _snapshot(rig)
    keys = hooks._cmd_keys(B)
    assert hooks._cmd_keys(A) != keys != hooks._cmd_keys(D)
    assert ('load', CFG) in calls
    assert ('label_of', 'Stop', keys) in calls
    assert ('label', 'Stop', keys, 'named', 'filed') in calls
    prompts = [e for e in calls if e[0] == 'text']
    assert prompts[0] == ('text', 'Name:', hooks._hook_label(B, 'Stop'))
    assert prompts[1] == ('text', 'Category:', hooks.category_of(B, 'Stop'))
    others = [hooks._cmd_keys(e) for e in (A, C, D)]
    assert not [e for e in calls if e[0] in ('label_of', 'label') and e[2] in others]
