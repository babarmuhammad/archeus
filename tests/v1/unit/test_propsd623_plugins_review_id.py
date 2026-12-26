"""T-3491: claude_sessions/plugins.py:471-513 — `review_plugin` never applied `_ID`.

`_ID` (plugins.py:341) is the module's own rule for what a plugin name may be, and
every sibling mutation applies it: `add_marketplace` (:414), `update_marketplace`
(:430), `install_plugin` (:446, on `f'{name}@{marketplace}'`), `remove_plugin`
(:453) and `update_plugin` (:466). `review_plugin` was the only one that did not:
after its docstring it went straight to the marketplace lookup and then to
`os.path.join(base, name)` (:483) on whatever the wire sent, whose only test was
the prefix check at :484-486 — which a `sub/deeper` name passes while
`_ID.match('sub/deeper')` is None. The review screen therefore blessed a tree the
installer would refuse: the human approves a *different* artifact than the one
that lands.

Two consequences of the unvalidated name, one per RED probe below:
· a `name` carrying a NUL reaches `os.path.realpath`, and posixpath's
  `islink`→`os.stat` raises `ValueError: embedded null byte` — not an `OSError`,
  so nothing in the call chain catches it;
· an option-shaped name (`-p`) reaches the gate, or the consent arm at
  :488-496 that asks the human to "Install without review?".

Probes, with the branch each one reaches:
1. RED   :483  a name carrying a NUL is refused before any path math (realpath spy empty).
2. RED   :482-486 `sub/deeper` is refused although its copy sits under the marketplace —
       with the green companion that `install_plugin` already refuses the same name
       without ever reaching `_cli`.
3. RED   :486-496 `-p` is not offered as "install without review" — with the green
       companion for `install_plugin`.
4. GREEN    a legal name still reaches the gate with `source='p@m'` and does real path
       math (so 1-3 cannot pass by making the function dead).
5. GREEN    `p@m` — the spelling `_ID` accepts and `install_plugin` builds — still takes
       the consent arm when no such directory exists.
6. GREEN    an unregistered marketplace still asks for consent (`marketplace` is
       deliberately NOT validated with `_ID`; see the card's notes).
7. GREEN    the pins of tests/test_gaps22_plugins_a.py:77-85 (`''`, `'.'`, an absolute
       path) plus the traversal names, all still `False` with no gate and no prompt.

Seams: `plugins.known_marketplaces`, `plugins._cli`, `skillscan.review_gate`,
`diffview.confirm` and a `plugins.os.path.realpath` spy that delegates to the
original (bound before the patch, so it cannot recurse). The real gate and the
real confirm never run; nothing is read outside the test's own `tmp_path`; no CLI,
no clone, no network, no subprocess, no thread, no sleep.
"""

import os
import types

import pytest

from claude_sessions import diffview, plugins, skillscan


@pytest.fixture
def review(monkeypatch, tmp_path):
    """Verbatim from tests/test_gaps22_plugins_a.py:31-44 — one marketplace 'm', the
    gate and the prompt recorded instead of run."""
    root = tmp_path / 'market'
    (root / 'plugins').mkdir(parents=True)
    rec = types.SimpleNamespace(gate=[], confirms=[])
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [
        {'name': 'm', 'path': str(root), 'source': '', 'repo': '', 'updated': ''}])
    monkeypatch.setattr(skillscan, 'review_gate',
                        lambda *a, **k: rec.gate.append(a) or True)
    monkeypatch.setattr(diffview, 'confirm',
                        lambda *a: rec.confirms.append(a) or True)
    return rec


@pytest.fixture
def seen_realpaths(monkeypatch):
    """Every path `review_plugin` asked `os.path.realpath` about.

    `real` is bound BEFORE the patch so the spy delegates to the original instead of
    calling itself; the spy records and returns, it never changes an answer.
    """
    seen = []
    real = os.path.realpath

    def spy(path, *a, **k):
        seen.append(str(path))
        return real(path, *a, **k)

    monkeypatch.setattr(plugins.os.path, 'realpath', spy)
    return seen


def _write(market_plugins, *rel):
    for r in rel:
        p = market_plugins / r
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('x\n', encoding='utf-8')


# ── RED: the two ways an unvalidated name escapes ──────────────────────────

def test_a_name_carrying_a_nul_is_refused_before_any_path_math(review, seen_realpaths):
    """plugins.py:483 joins `name` and hands it to realpath: a NUL makes posixpath's
    islink→os.stat raise ValueError, which is not an OSError and so escapes the
    module. The refusal must be the same `False` the other names get, with no path
    computed at all."""
    assert plugins.review_plugin('\x00evil', 'm') is False
    assert seen_realpaths == []
    assert review.gate == [] and review.confirms == []


def test_a_name_naming_a_deeper_tree_is_refused_although_its_copy_is_sitting_there(
        review, tmp_path, monkeypatch):
    """plugins.py:482-486: `sub/deeper` is still under `base`, so the prefix test
    passes, the tree is walked and skillscan.review_gate is called with
    source='sub/deeper@m' — a name `_ID` refuses and no sibling mutation accepts.
    The installer half of the asymmetry is asserted too: it never reaches `_cli`."""
    _write(tmp_path / 'market' / 'plugins', 'sub/deeper/SKILL.md')
    assert plugins.review_plugin('sub/deeper', 'm') is False
    assert review.gate == [] and review.confirms == []

    ran = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: ran.append(a) or (True, ''))
    assert plugins.install_plugin('sub/deeper', 'm')[0] is False
    assert ran == []


def test_an_option_shaped_name_is_not_offered_as_install_without_review(
        review, tmp_path, monkeypatch):
    """plugins.py:486-496: `_ID` refuses `-p`, so no caller should ever get here; the
    review path today runs the gate on it, and had the directory been absent it would
    have asked the human to install something never inspected."""
    _write(tmp_path / 'market' / 'plugins', '-p/SKILL.md')
    assert plugins.review_plugin('-p', 'm') is False
    assert review.gate == [] and review.confirms == []

    ran = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: ran.append(a) or (True, ''))
    assert plugins.install_plugin('-p', 'm') == (
        False, 'not a plugin name — use name or name@marketplace')
    assert ran == []


# ── GREEN: what a legal review still does ──────────────────────────────────

def test_a_legal_name_still_reaches_the_gate_with_its_plan(
        review, tmp_path, monkeypatch, seen_realpaths):
    """plugins.py:499-513: the walk, the plan and the gate call are unchanged by the
    guard. The fixture's gate records positionals only, so this probe re-seats the spy
    to catch the `source` keyword too; the real gate still never runs."""
    _write(tmp_path / 'market' / 'plugins', 'p/SKILL.md')
    calls = []
    monkeypatch.setattr(skillscan, 'review_gate',
                        lambda *a, **k: calls.append((a, k)) or True)
    assert plugins.review_plugin('p', 'm') is True
    assert len(calls) == 1
    (root, plan), kwargs = calls[0]
    assert kwargs == {'source': 'p@m'}
    assert os.path.normpath(root) == os.path.normpath(
        str(tmp_path / 'market' / 'plugins' / 'p'))
    assert plan == [('SKILL.md', '(plugin p@m) SKILL.md', 'skill')]
    assert seen_realpaths != []          # 1-3 may not pass by killing the function
    assert review.confirms == []


def test_a_name_shaped_like_the_installers_id_still_reaches_the_gate(review):
    """`p@m` is the spelling `_ID` accepts (and the one install_plugin builds), so the
    guard must not refuse it. No such directory exists, so it takes the consent arm at
    :488-496 — today's behaviour, unchanged."""
    assert plugins.review_plugin('p@m', 'm') is True
    assert len(review.confirms) == 1
    assert review.gate == []


def test_an_unregistered_marketplace_still_asks_before_installing(review, tmp_path):
    """plugins.py:478-479 and :488-496: `marketplace` is only compared against the
    registry's own rows and formatted into the prompt label — never path-joined — so
    this card leaves it unvalidated (`owner/repo` names legitimately contain `/`) and
    the `'ghost'` consent path stays green."""
    _write(tmp_path / 'market' / 'plugins', 'p/SKILL.md')
    assert plugins.review_plugin('p', 'ghost') is True
    assert len(review.confirms) == 1
    assert review.gate == []


@pytest.mark.parametrize('name', ['', '.', '..', '../evil', 'p/../../outside'])
def test_the_marketplace_root_and_traversal_names_keep_returning_false_as_they_do_today(
        review, tmp_path, name):
    """tests/test_gaps22_plugins_a.py:77-85 re-asserted (the `''`, `'.'` and
    absolute-path refusals, with no gate and no prompt) plus the traversal names: all
    of them were `False` before the guard and must stay `False` — the promotion may
    not regress what the neighbouring cards filed."""
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'x.md').write_text('x\n', encoding='utf-8')
    _write(tmp_path / 'market' / 'plugins', 'p/SKILL.md')
    assert plugins.review_plugin(name, 'm') is False
    assert review.gate == [] and review.confirms == []


def test_an_absolute_path_name_is_still_refused_without_a_gate_or_a_prompt(
        review, tmp_path):
    """The third pin of tests/test_gaps22_plugins_a.py:83-85, kept as its own test so a
    parametrised row cannot quietly drop it: an absolute name is refused outright."""
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'x.md').write_text('x\n', encoding='utf-8')
    assert plugins.review_plugin(str(outside), 'm') is False
    assert review.gate == [] and review.confirms == []
