"""T-3483: git's `--work-tree` value is consumed but never judged.

`_git_split` (archeus/core/execution/canonical.py:1031-1052) walks git's global options and
skips `--work-tree` with its value (`i += 2` at :1042-1043, the glued `--work-tree=<dir>`
spelling through `name in _GIT_VALUE` at :1044) without ever looking at that value. The
`sub in GIT_WRITE` arm (:1127-1130) then records a `write_repo` whose paths are
`_git_operands(...) or ('.',)` (:1199-1210 — a `checkout` naming only a revision-shaped word
takes the `('.',)` floor at :1207). So `git --work-tree=/home/<user> checkout -f HEAD` is
judged as a write to the workspace while git rebuilds the tree at `<dir>`.

This file pins the containment rule for that one option. It deliberately does not touch
`-C`, `--git-dir` or `--exec-path`: the log cases are pinned by
tests/v1/unit/test_gaps_core_execution_canonical_b.py:112-128 (re-pinned unchanged below)
and the glued exec-path form stays the owner decision recorded as the strict xfail in
tests/test_fyq673_owner_pins.py.

Pure: `command(cmd, ctx)` is driven directly, as
tests/v1/unit/test_gaps_core_execution_canonical_b.py does it — no DB, no process, no
network, and every path is under the test's own `tmp_path`.

The line numbers cited below are the ones the finding was written against (the state before
this fix landed), the same convention the sibling gaps file uses.
"""
import os

from archeus.core.execution import canonical as C


def classified(cmd, ctx):
    """The actions of *cmd*, asserting the classifier classified it."""
    actions, unclassified = C.command(cmd, dict(ctx))
    assert unclassified is False, (cmd, 'must classify', [(a.action_class, a.target, a.paths)
                                                          for a in actions])
    return actions


def refuses(cmd, ctx):
    """The unclassified exec *cmd* must produce, asserting it refused git."""
    actions, unclassified = C.command(cmd, dict(ctx))
    assert unclassified is True, (cmd, 'must refuse', [(a.action_class, a.target, a.paths)
                                                       for a in actions])
    assert [a.action_class for a in actions] == ['exec'], (cmd, actions)
    assert actions[0].target == 'git', (cmd, actions[0].target)
    return actions


def rig(tmp_path):
    """(ctx, workspace, outside): a workspace under *tmp_path* and a second directory under
    the same *tmp_path* that is not under the workspace. Neither is created on disk — the
    classifier judges the words, it does not open them."""
    inside = str(tmp_path / 'ws')
    outside = str(tmp_path / 'outside')
    ctx = {'workdir': inside, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}
    return ctx, inside, outside


# ── the finding: an outside --work-tree is not a workspace write ─────────────

def test_a_work_tree_outside_the_workspace_is_not_a_workspace_write(tmp_path):
    """canonical.py:1042-1045 and :1127-1130: the glued `--work-tree=<dir>` is skipped with
    its value and the value is never judged, so before the fix this came back one action, `(
    'write_repo', ('.',))` — the workspace forged as the target of a write that lands at
    `<dir>`. An absolute directory that is not under `workdir` must instead be one
    unclassified exec (`workspace_path`, :606, is the module's own inside test)."""
    ctx, _inside, outside = rig(tmp_path)
    refuses('git --work-tree=%s checkout -f HEAD' % outside, ctx)


def test_the_spaced_work_tree_spelling_is_refused_too(tmp_path):
    """canonical.py:1042-1043 (`if a in _GIT_VALUE: i += 2`): the two-word spelling is the
    same option and is skipped the same blind way (also `write_repo` on `('.',)` before the
    fix), so it must be refused the same way."""
    ctx, _inside, outside = rig(tmp_path)
    refuses('git --work-tree %s checkout -f HEAD' % outside, ctx)


def test_an_abbreviated_work_tree_option_is_refused_too(tmp_path):
    """git takes any unique prefix of a long option, and the module matches options that way
    (`_abbrev` at :239). Today `--work-t=` is refused only because `_git_split` does not
    know the name (:1048-1049, the unknown global option), so this test is green on both
    sides of the fix; it pins the shape of the match — the guard must not be written so that
    the abbreviated spelling becomes the unguarded one, an abbreviation of `--work-tree`
    names the same tree and is refused too."""
    ctx, _inside, outside = rig(tmp_path)
    refuses('git --work-t=%s checkout -f HEAD' % outside, ctx)


def test_a_work_tree_that_cannot_be_proven_inside_the_workspace_is_refused(tmp_path):
    """The forms a plain outside-the-workspace word would miss: a Windows drive/UNC tree, a
    relative value that climbs out of the workspace with `..`, and the workspace's own parent
    spelled as an absolute path. None is provably inside (`workspace_path` :606-622 returns
    an absolute path for each), so none is a write the policy can see. Before the fix each was
    classified `write_repo` on `('.',)`, the same forged reading as the finding (checked with
    the guard disabled)."""
    ctx, inside, _outside = rig(tmp_path)
    # elsewhere `C:/outside` is a relative path, a folder inside the workspace
    if os.name == 'nt':
        refuses('git --work-tree=C:/outside checkout -f HEAD', ctx)
    else:
        (action,) = classified('git --work-tree=C:/outside checkout -f HEAD', ctx)
        assert (action.action_class, action.paths) == ('write_repo', ('.',))
    refuses('git --work-tree=../outside checkout -f HEAD', ctx)
    # the workspace's own parent, spelled as an absolute path: one level up is not the workspace
    refuses('git --work-tree=%s checkout -f HEAD' % os.path.dirname(inside), ctx)


# ── controls: what this card must leave alone ────────────────────────────────

def test_an_in_workspace_work_tree_keeps_the_write_repo_reading(tmp_path):
    """The green side of the rule: `--work-tree=.` names the workspace itself, so the call
    keeps the single `write_repo` reading with the workspace as its path (:1127-1130,
    :1210). A guard that refused every `--work-tree` would fail here, and so would one that
    refused a value the workspace rule already proves inside."""
    ctx, inside, _outside = rig(tmp_path)
    (action,) = classified('git --work-tree=. checkout -f HEAD', ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('.',))
    (action,) = classified('git --work-tree=sub checkout -f HEAD', ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('.',))
    # the workspace spelled as an absolute path is the same tree (`archeus/node/local.py:2188`
    # builds git argv in exactly that shape): the rule is containment, not "no absolute value".
    # Forward slashes: `_pieces` splits shell text on blanks and quotes only, so a backslash
    # path in a command string reaches the rule as a drive-relative `C:x` and is refused.
    inside_fwd = inside.replace('\\', '/')
    (action,) = classified('git --work-tree=%s checkout -f HEAD' % inside_fwd, ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('.',))
    (action,) = classified('git --work-tree %s checkout -f HEAD' % inside_fwd, ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('.',))


def test_the_pinned_global_option_split_is_unchanged(tmp_path):
    """tests/v1/unit/test_gaps_core_execution_canonical_b.py:112-128 re-pinned here against
    this card's edit: `-C`, `--git-dir` and `--exec-path` are still skipped with their value,
    a bare `--exec-path` and an unknown global option are still refused, and none of them
    gained the containment rule this card added for `--work-tree` alone (the owner decision
    for the glued `--exec-path=<dir>` stays the xfail in tests/test_fyq673_owner_pins.py)."""
    ctx, _inside, _outside = rig(tmp_path)
    (action,) = classified('git -C dir log', ctx)
    assert (action.action_class, action.target) == ('read', 'git log')
    (action,) = classified('git --git-dir=/x log', ctx)
    assert (action.action_class, action.target) == ('read', 'git log')
    (action,) = classified('git --exec-path=/x log', ctx)
    assert (action.action_class, action.target) == ('read', 'git log')
    refuses('git --weird log', ctx)
    refuses('git --exec-path /x log', ctx)


def test_the_option_name_is_matched_as_a_name_and_never_as_a_substring(tmp_path):
    """tests/v1/unit/test_gaps_core_execution_command_allowlist.py:530 pins
    `git --no-pager rev-parse --is-inside-work-tree x`: `--is-inside-work-tree` is an operand
    after the subcommand and is not git's global option. A guard that looked for the text
    `work-tree` in the words, or one that scanned every word instead of the global-option
    region, would refuse it (and would refuse the pinned
    `--work-tree=.` form below); the name is matched before `=` and by prefix only. The
    workspace-rooted form with the operand after it is still classified."""
    ctx, _inside, _outside = rig(tmp_path)
    (action,) = classified('git --no-pager rev-parse --is-inside-work-tree x', ctx)
    assert (action.action_class, action.target) == ('read', 'git rev-parse')
    (action,) = classified('git --work-tree=. checkout -f HEAD -- is-inside-work-tree', ctx)
    assert (action.action_class, action.target) == ('write_repo', 'git checkout')
    # after `--` every word is a path: one that merely carries the option text and an
    # absolute-looking value is judged as a path, never read as the option's value
    (action,) = classified('git --work-tree=. checkout -f HEAD -- work-tree=/etc/passwd', ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('work-tree=/etc/passwd',))
    # and only the global-option region before the subcommand is scanned: a word shaped like the
    # option after the subcommand is the subcommand's own operand (git rejects it there), so a
    # guard that scanned every word would refuse this call the classifier must still judge
    (action,) = classified('git checkout --work-tree=/etc/passwd -- f', ctx)
    assert (action.action_class, action.paths) == ('write_repo', ('f',))
