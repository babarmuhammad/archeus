"""Gap probes for archeus/core/policy/engine.py, rules.py and worker.py, and
archeus/core/missions/intent.py (round 47, card T-2112). Pure: no database, no
clock, no OS path lookups, no process, no network. Every path and timestamp is a
literal, so nothing here depends on the platform.

Strict xfails name the source line that lets the defect through. Passing pins
cover behaviour the existing pins leave open:

- rule order does not change the decision,
- an unknown action class never decides,
- a permissive path match is exact-case,

Not probed here, already pinned or caller-only: expiry (authorization._expiry
normalises user rules to UTC; the engine compares program-built times),
intent._asked (test_gaps27_core_intent_calls_metrics_a), worker expiry
(test_gaps3_core_policy_worker).
"""

import pytest

from archeus.core.domain.actions import Action
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R

CHAIN = {'USER': 'usr_1', 'WORKSPACE': 'ws_global', 'PROJECT': 'prj_1',
         'MISSION': 'msn_1', 'TASK': 'tsk_1'}


def act(cls, **kw):
    return Action(action_class=cls, target=kw.pop('target', 'task:t1'), **kw)


def rule(level, cls, decision, **kw):
    kw.setdefault('scope_ref', None if level == 'GLOBAL' else CHAIN.get(level))
    return R.rule(id=kw.pop('id', 'r:%s:%s:%s' % (level, cls, decision)),
                  scope_level=level, action_class=cls, decision=decision, **kw)


def ev(action, *user_rules, **ctx):
    ctx.setdefault('chain', CHAIN)
    return E.evaluate_item(action, dict(ctx, rules=list(user_rules)))


# ── passing pins ────────────────────────────────────────────────────────────

def test_a_permissive_path_match_is_exact_case():
    """rules.py:209 with fold=False for an allow: an ALLOW for docs/** does not
    widen to DOCS/a.md, which the allow never named (fail closed)."""
    allow = rule('USER', 'write_repo', 'ALLOW', match={'paths': ['docs/**']})
    assert R.matches(allow, act('write_repo', paths=['docs/a.md'])) is True
    assert R.matches(allow, act('write_repo', paths=['DOCS/a.md'])) is False


def test_the_order_of_user_rules_does_not_change_the_decision():
    """engine.py:41 `_order` ends on the rule id, so two same-depth rules in any
    list order give the same deciding rule, the same effective list and the same
    conflicts."""
    allow = rule('USER', 'web', 'ALLOW', id='z')
    ask = rule('USER', 'web', 'ASK', id='a')
    forward = ev(act('web'), allow, ask)
    backward = ev(act('web'), ask, allow)
    assert forward['decision'] == backward['decision'] == 'ASK'
    assert forward['deciding_rule'] == backward['deciding_rule'] == 'a'
    assert forward['effective'] == backward['effective']
    assert forward['conflicts'] == backward['conflicts'] == ['a', 'z']


def test_an_allow_for_an_unknown_action_class_never_decides():
    """A misspelt class (rules.py action_class vocabulary) matches nothing: the
    action keeps its built-in answer and the typo'd allow is never the decider."""
    typo = rule('USER', 'write_rpo', 'ALLOW', id='typo')
    r = ev(act('write_repo'), typo, stage='action')
    assert r['decision'] == 'ASK'
    assert r['deciding_rule'] != 'typo'


# ── strict xfails ───────────────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/policy/rules.py:209 `any(glob(...) for w in wants for v in vals)`: an "
    "ALLOW whose paths match ANY touched path matches the whole action, so an action "
    "touching docs/a.md and secrets/key is covered by an allow for docs/** alone "
    "(a permissive rule must need every value; the restrictive side keeps any)"))
def test_an_allow_scoped_to_docs_does_not_cover_an_action_that_also_touches_secrets():
    allow = rule('USER', 'write_repo', 'ALLOW', match={'paths': ['docs/**']})
    assert R.matches(allow, act('write_repo', paths=['docs/a.md', 'secrets/key'])) is False


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/policy/rules.py:139 and :146 (glob): a restrictive rule for "
    "secrets/** does not match './secrets/key', while inside() (rules.py:164-166) strips "
    "the './' before its containment test, so the same file is inside a boundary but "
    "not covered by the DENY"))
def test_a_deny_for_secrets_also_covers_the_dot_slash_spelling():
    deny = rule('USER', 'write_repo', 'DENY', match={'paths': ['secrets/**']})
    assert R.matches(deny, act('write_repo', paths=['./secrets/key'])) is True


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/policy/rules.py:139 (glob, fold on for restrictive rules only): "
    "Windows strips a trailing dot from a path component, so 'secrets./key' opens "
    "secrets\\key (checked on this machine), but the DENY for secrets/** does not match it"))
def test_a_deny_for_secrets_covers_the_trailing_dot_spelling():
    deny = rule('USER', 'write_repo', 'DENY', match={'paths': ['secrets/**']})
    assert R.matches(deny, act('write_repo', paths=['secrets./key'])) is True


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/policy/rules.py:139 (glob) versus rules.py:174 (inside): the same "
    "pattern base/** holds the directory itself in a boundary (inside: p == base) but not "
    "in a restrictive match, so a DENY for secrets/** does not cover an action on the "
    "secrets directory itself"))
def test_a_deny_for_secrets_covers_the_directory_it_guards():
    deny = rule('USER', 'write_repo', 'DENY', match={'paths': ['secrets/**']})
    assert R.matches(deny, act('write_repo', paths=['secrets'])) is True


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/policy/rules.py:201-209: a restrictive rule whose match value is not a "
    "string (None, an int) matches nothing, so the DENY is silently ignored and the broad "
    "ALLOW decides; entities.py:1818-1820 checks only the match KEYS and the API takes "
    "match as a free object (schemas.py:1144 _OBJ)"))
@pytest.mark.parametrize('bad', [5, None], ids=['int', 'none'])
def test_a_deny_with_a_malformed_match_value_still_denies(bad):
    allow = rule('USER', 'write_repo', 'ALLOW')
    deny = rule('USER', 'write_repo', 'DENY', match={'paths': bad})
    r = ev(act('write_repo', paths=['secrets/key']), allow, deny, stage='action')
    assert r['decision'] == 'DENY'
