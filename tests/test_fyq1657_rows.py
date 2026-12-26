"""fyq1657 (triage group 8, owner Q380, Q382, Q389): one time grammar for `instant` and the
expiry check, knowledge identity folds format characters like grammar.key, and a policy
glob with a backslash is refused at write.

T-9681 F1/F2/F4 and T-9685 F2: the zone tail is checked by `instants._shaped`, so the
bare `+HHMM`, `+HH` and lower-case `z` forms are no instant on every Python (3.11+ reads
some of them through fromisoformat). authorization._ZONE is the same regex, not a second one.
T-9682 F5: knowledge.key strips Cf like grammar.key.
T-9685 F5: PolicyRule refuses a backslash in its match and boundary globs.
"""

import pytest

from archeus.core.application import authorization, grammar, knowledge
from archeus.core.domain import entities, ids, instants


@pytest.mark.parametrize('text', [
    '2026-09-26T12:00:01+0200',
    '2026-09-26T12:00:01+02',
    '2026-09-26T12:00:01-0000',
    '2026-09-26T10:00:01z',
])
def test_a_zone_that_is_not_upper_z_or_colon_offset_is_no_instant(text):
    assert not instants._shaped(text)
    assert instants.instant(text) is None


def test_the_colon_offset_is_still_an_instant_and_the_expiry_check_uses_the_same_zone_regex():
    assert instants.instant('2026-09-26T12:00:01+02:00') is not None
    assert instants.instant('2026-09-26T10:00:01Z') is not None
    assert authorization.ZONE is instants.ZONE


@pytest.mark.parametrize('title', [
    'Use​ the cache',
    'Use­ the cache',
    'Use﻿ the cache',
])
def test_a_knowledge_identity_ignores_format_characters_like_grammar_key(title):
    assert knowledge.key(title) == knowledge.key('Use the cache')
    assert knowledge.key(title) == grammar.key(title)


def test_a_policy_match_glob_with_a_backslash_is_refused_at_write():
    with pytest.raises(ValueError):
        authorization.refuse_backslash_glob(entities.PolicyRule(
            id=ids.new_id('policy_rule'), scope_level='USER', scope_ref='u',
            action_class='read', decision='ASK', match={'path_glob': 'src\\*.py'}))


def test_a_policy_boundary_path_with_a_backslash_is_refused_at_write():
    with pytest.raises(ValueError):
        authorization.refuse_backslash_glob(entities.PolicyRule(
            id=ids.new_id('policy_rule'), scope_level='USER', scope_ref='u',
            action_class='read', decision='ALLOW_WITHIN_BOUNDARY',
            boundary={'paths': ['src\\x']}))


def test_a_policy_glob_with_slashes_is_accepted():
    rule = entities.PolicyRule(id=ids.new_id('policy_rule'), scope_level='USER', scope_ref='u',
                               action_class='read', decision='ALLOW_WITHIN_BOUNDARY',
                               boundary={'paths': ['src/**/*.py']})
    assert rule.boundary == {'paths': ['src/**/*.py']}
