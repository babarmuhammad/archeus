"""T-1987: core/policy engine, rules and worker, second-round edge probes.

Round one (test_gaps27_core_policy_routing_a.py) covered empty and unknown rule
sets, long inputs, traversal spellings and the host case. This file probes what it
missed: the glob spellings a deny must meet, the stage and outside vocabularies a
rule can carry, non-dict rule rows, the reason text and the absence of a decision
cache. Pure: the engine reads nothing but its arguments, so no database, process,
socket or file is touched. Strict xfails name the source line that gives the
wrong answer.
"""

import pytest

from archeus.core.domain.actions import Action
from archeus.core.policy import engine as E
from archeus.core.policy import rules as R

NOW = '2026-11-14T10:00:00.000Z'


def act(cls='read', **kw):
    return Action(**dict({'action_class': cls, 'target': 't'}, **kw))


def ctx(**kw):
    return dict({'chain': {}, 'stage': 'action', 'now': NOW, 'profiles': {'USER': None}}, **kw)


def glob_rule(**kw):
    return R.rule(scope_level='GLOBAL', **kw)


def decide(rules, action, **kw):
    return E.evaluate_item(action, ctx(rules=rules, **kw))['decision']


@pytest.mark.parametrize('junk', ['allow', 42, None, ['id', 'x']],
                         ids=['str', 'int', 'none', 'short-pairs'])
def test_a_non_dict_rule_row_raises_and_never_answers(junk):
    """engine.py:_one via rules.py candidate_rules `dict(r)`: a row that is not a
    mapping stops the decision with an exception, never with an answer."""
    with pytest.raises((TypeError, ValueError)):
        E.evaluate_item(act('read'), ctx(rules=[junk]))


def test_the_reason_names_the_rule_and_carries_no_argv_secret_or_control_character():
    """engine.py:_one builds `reason` from rule ids, classes and decisions only, so a
    token in argv and a terminal escape never reach the text an approver reads."""
    deny = glob_rule(id='r:no-curl', action_class='exec', decision='DENY',
                     match={'command_glob': 'curl *'})
    got = E.evaluate_item(
        act('exec', argv=('curl', '-H', 'Bearer s3cr3t-token\n\x1b[31m', 'x.example')),
        ctx(rules=[deny]))
    assert got['decision'] == 'DENY'
    assert 's3cr3t-token' not in got['reason']
    assert not any(ord(ch) < 32 or ord(ch) == 127 for ch in got['reason'])


def test_no_decision_is_cached_across_a_policy_change():
    """engine.py:PolicyEngine.evaluate holds no state: the same action answers from
    the rules it is given now, in both directions."""
    action = act('git_push')
    port = E.PolicyEngine()
    before = port.evaluate(action, ctx(rules=[]))
    allowed = port.evaluate(action, ctx(rules=[
        glob_rule(id='r:allow-push', action_class='git_push', decision='ALLOW')]))
    denied = port.evaluate(action, ctx(rules=[
        glob_rule(id='r:allow-push', action_class='git_push', decision='ALLOW'),
        glob_rule(id='r:deny-push', action_class='git_push', decision='DENY')]))
    assert (before.decision, allowed.decision, denied.decision) == ('ASK', 'ALLOW', 'DENY')


def test_a_boundary_pattern_that_names_dot_dot_admits_no_escape():
    """rules.py:_relative and inside: a '..' segment is never inside, whatever
    pattern carries it, so a boundary written with '..' cannot admit a traversal."""
    assert R.inside('src/../secret', 'src/../**') is False
    assert R.inside('../x', '**') is False
    assert R.inside('src/x/../../secret', '**') is False


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:125 `**` becomes `.*` with the slash kept, so src/**/.env needs two "
    "slashes and misses src/.env: a deny on the zero-segment spelling does not bind"))
def test_a_double_star_followed_by_a_slash_matches_zero_segments():
    assert R.glob('src/**/.env', 'src/.env')


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:128 `*` is [^/]* and rules.py:178 joins argv into one string, so a path "
    "argument ('/tmp/x') stops a deny on 'rm *' from binding: the answer is ASK, not DENY"))
def test_a_command_deny_still_binds_when_an_argument_is_a_path():
    deny = glob_rule(id='r:rm', action_class='exec', decision='DENY',
                     match={'command_glob': 'rm *'})
    assert decide([deny], act('exec', argv=('rm', '-f', '/tmp/x'))) == 'DENY'


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:197 `v in wants` compares environment exactly, so PROD misses the "
    "destructive prod floor (FLOOR in rules.py, matched through rules.py:173): a user "
    "ALLOW for destructive then answers ALLOW"))
def test_an_environment_in_another_case_still_meets_the_prod_floor():
    allow = glob_rule(id='u:allow-destructive', action_class='destructive', decision='ALLOW')
    assert decide([allow], act('destructive', environment='PROD')) == 'DENY'


@pytest.mark.xfail(strict=True, reason=(
    "engine.py:104-105 takes a violated rule's `outside` verbatim and rules.py:63 does "
    "not check it, so outside=ALLOW answers ALLOW; the API enum (schemas.py:1145) holds "
    "ASK|DENY, a stored or direct row does not"))
def test_a_violated_boundary_never_answers_allow_whatever_outside_says():
    rule = glob_rule(id='w:src', action_class='write_repo',
                     decision='ALLOW_WITHIN_BOUNDARY', boundary={'paths': ['src/**']},
                     outside='ALLOW')
    assert decide([rule], act('write_repo', paths=('secret/x',))) in ('ASK', 'DENY')


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:215 defers a missing boundary attribute on every stage but the exact "
    "string 'action', and engine.py:67 passes an unknown stage through; a stage typo "
    "such as ACTION or '' answers ALLOW_WITHIN_BOUNDARY for a write that names no path"))
def test_an_unknown_stage_fails_closed_for_a_boundary_the_action_does_not_meet():
    rule = glob_rule(id='w:src', action_class='write_repo',
                     decision='ALLOW_WITHIN_BOUNDARY', boundary={'paths': ['src/**']})
    for stage in ('ACTION', ''):
        assert decide([rule], act('write_repo'), stage=stage) == 'ASK', stage


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:219-220 tests `v in allowed`, so a boundary written as the bare string "
    "'prod' admits 'od' by substring; boundary is an opaque object at the API "
    "(schemas.py) and reaches the engine unchecked"))
def test_an_environments_boundary_written_as_a_string_admits_only_its_own_name():
    rule = glob_rule(id='b:env', action_class='exec',
                     decision='ALLOW_WITHIN_BOUNDARY', boundary={'environments': 'prod'})
    assert decide([rule], act('exec', environment='od')) == 'ASK'


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:197 any() over an empty pattern list is False, so a DENY whose path_glob "
    "is [] binds no action at all; a restrictive rule should not go silent on an "
    "empty list"))
def test_a_deny_with_an_empty_pattern_list_still_binds():
    deny = R.rule(id='d:empty', scope_level='GLOBAL', action_class='exec',
                  decision='DENY', match={'path_glob': []})
    assert R.matches(deny, act('exec', paths=('src/a',))) is True


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:146 rejects only a whole '..' segment and never looks at NUL, so "
    "src/..<NUL>/x reads as inside src/**; a reader that truncates at NUL sees src/.., "
    "outside the boundary"))
def test_a_nul_inside_a_dot_dot_segment_is_not_inside():
    assert R.inside('src/..\x00/x', 'src/**') is False


@pytest.mark.xfail(strict=True, reason=(
    "rules.py:121-130 _regex matches case-sensitively, so a deny on .git/** misses "
    ".GIT/config on a case-insensitive filesystem (NTFS, default APFS)"))
def test_a_path_glob_meets_a_case_variant_of_its_directory():
    assert R.glob('.git/**', '.GIT/config')
