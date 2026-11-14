"""T-1917: core/policy (engine, rules) and core/routing (router) edge probes.

Passing probes pin edge behaviour nothing else names. Strict xfails name the
defect as file:line. Pure: no clock, no file, no process, no socket; the one
canonicaliser call is a pure function of its string. Each probe names the
lines it leans on.
"""

import math

import pytest

from archeus.core.domain.actions import Action
from archeus.core.execution.canonical import canonicalise
from archeus.core.policy import engine as E
from archeus.core.policy import rules as PR
from archeus.core.routing import router as R

NOW = '2026-11-14T10:00:00.000Z'
REQ = {'subject': 'archeus_call', 'purpose': 'x', 'capabilities': [], 'structured_output': False}


def act(cls='read', **kw):
    return Action(action_class=cls, target='t', **kw)


def ctx(**kw):
    return dict({'chain': {}, 'stage': 'action', 'now': NOW}, **kw)


def harness(id='h', **kw):
    d = {'id': id, 'installed': True, 'capabilities': ['headless'], 'structured_output': 'native',
         'efforts': ['low', 'medium', 'high'],
         'models': [{'id': 'm', 'tier': 'mid', 'context_window': 1000, 'efforts': None}],
         'enforcement': 'hook', 'exempt': True}
    d.update(kw)
    return d


def acct(id, h, usage=None, budgets=None, **kw):
    d = {'id': id, 'ref': id, 'harness': h, 'label': id, 'auth_kind': 'api_key',
         'registered': True, 'health': 'AVAILABLE', 'why_not': None,
         'policy': {'allocation_pct': 90, 'reserve_pct': 10, 'brain_reserve_pct': 5,
                    'budgets': budgets or {}, 'fallback': 'deny', 'priority': 1},
         'usage': usage if usage is not None else {'windows': {'5h': 10.0}, 'resets_at': {}, 'age_s': 0},
         'usage_measures': ['tokens', 'cost'],
         'ledger': {'tokens_today': 0, 'cost_today': 0, 'running': 0,
                    'complete': {'tokens': True, 'cost': True}}}
    d.update(kw)
    return d


def snap(harnesses, accounts):
    return {'harnesses': harnesses, 'accounts': accounts, 'now': NOW,
            'terms': {'h': {'headless': 'permitted', 'rotation': 'permitted'}}}


def window(pct):
    return {'windows': {'5h': pct}, 'resets_at': {}, 'age_s': 0}


def decide(rules, action, stage='action'):
    return E.evaluate_item(action, ctx(rules=rules, stage=stage))


def deny_host(host):
    return PR.rule(id='r:deny-host', scope_level='GLOBAL', action_class='external_comm',
                   decision='DENY', match={'host_glob': host})


# ── policy: empty and unknown rule sets ─────────────────────────────────────

def test_an_empty_user_rule_set_leaves_the_baseline_to_decide():
    """engine.py:_one, rules.py:builtin: no user rule is not no policy. The careful
    and standard profiles still answer read ALLOW and an unbounded exec ASK."""
    assert decide([], act('read'))['decision'] == 'ALLOW'
    assert decide([], act('exec'))['decision'] == 'ASK'


def test_a_rule_for_a_class_that_does_not_exist_applies_to_nothing():
    """engine.py:_one compares action_class by equality: a rule naming no real class
    is on no action, so a read is still ALLOW and nothing raises."""
    bogus = PR.rule(id='r:bogus', scope_level='GLOBAL', action_class='nope', decision='DENY')
    got = decide([bogus], act('read'))
    assert got['decision'] == 'ALLOW'
    assert 'r:bogus' not in got['effective']


# ── policy: long inputs and traversal ───────────────────────────────────────

def test_a_very_long_relative_path_inside_the_workspace_is_judged_inside():
    """rules.py:check_boundary -> inside: a 4000-character relative path with no
    '..' segment is checked against @workspace/** and holds."""
    long_path = 'a/' * 2000 + 'f.py'
    out = PR.check_boundary({'paths': ['@workspace/**']},
                            act('write_repo', paths=(long_path,)), 'action')
    assert out == {'checked': ['paths'], 'deferred': [], 'outside': []}


def test_a_long_argv_is_joined_and_still_meets_its_command_glob():
    """rules.py:_values command_glob: the whole argv is one string; length alone does
    not stop a deny on 'rm *' from matching."""
    rule = PR.rule(id='r:rm', scope_level='GLOBAL', action_class='destructive',
                   decision='DENY', match={'command_glob': 'rm *'})
    got = decide([rule], act('destructive', argv=('rm', 'x' * 5000)))
    assert got['decision'] == 'DENY'


@pytest.mark.parametrize('path', ['src/x/../../../etc/passwd', 'src\\..\\..\\etc\\passwd'],
                         ids=['slash', 'backslash'])
def test_a_traversal_that_climbs_out_of_the_boundary_is_outside_in_either_separator(path):
    """rules.py:_relative and inside: '..' is a whole segment after the separator
    is normalised, so both spellings leave src/**."""
    out = PR.check_boundary({'paths': ['src/**']}, act('write_repo', paths=(path,)), 'action')
    assert out['outside'] == ['paths'] and out['checked'] == []


# ── routing: no candidates, exhausted windows, required and forbidden names ─

def test_no_harness_at_all_blocks_and_offers_no_candidate():
    """router.py:route with an empty snapshot: nothing to eliminate, nothing to
    fall back to, so blocked, with no candidate and no unblock time."""
    d = R.route(REQ, snap([], []))
    assert (d['result'], d['selected'], d['candidates'], d['unblock_at']) == (
        'blocked', None, [], None)


@pytest.mark.parametrize('pct', [1e308, math.inf], ids=['huge', 'inf'])
def test_an_enormous_or_infinite_window_exhausts_the_account(pct):
    """router.py:_health: a finite-or-infinite reading >= 100 is exhausted; the
    formatted reason still names it."""
    d = R.route(REQ, snap([harness()], [acct('a', 'h', usage=window(pct))]))
    assert d['selected'] is None
    assert d['candidates'][0]['reason'].startswith('a usage window is exhausted')


def test_an_empty_window_dict_is_no_reading_and_never_selects():
    """router.py:_allocation: no window and no budget is the fallback-only case. This
    is the reference the NaN xfail below is held to."""
    d = R.route(REQ, snap([harness()], [acct('a', 'h', usage={'windows': {}, 'resets_at': {}, 'age_s': 0})]))
    assert d['selected'] is None


def test_a_required_harness_nobody_has_blocks_every_candidate_by_name():
    """router.py:_restriction: a required harness that no candidate is blocks all of
    them, each named as not the one required."""
    req = dict(REQ, required={'harnesses': ['ghost'], 'accounts': []})
    d = R.route(req, snap([harness()], [acct('a', 'h')]))
    assert (d['result'], d['candidates'][0]['reason']) == (
        'blocked', 'is not the one you required')


def test_a_forbidden_harness_nobody_has_changes_nothing():
    """router.py:_restriction: forbidding a name no candidate carries removes nobody."""
    req = dict(REQ, forbidden={'harnesses': ['ghost'], 'accounts': []})
    d = R.route(req, snap([harness()], [acct('a', 'h')]))
    assert d['selected'] == 'a'


def test_a_preference_listed_twice_is_the_same_preference():
    """router.py:_ids returns a set: a duplicated preference orders exactly as one."""
    accounts = [acct('a', 'h'), acct('b', 'h')]
    once = R.route(dict(REQ, preferred={'harnesses': [], 'accounts': ['b']}),
                   snap([harness()], accounts))
    twice = R.route(dict(REQ, preferred={'harnesses': [], 'accounts': ['b', 'b']}),
                    snap([harness()], accounts))
    assert once['selected'] == twice['selected'] == 'b'


@pytest.mark.parametrize('estimate,band', [(0, 'S'), (1, 'S'), (2, 'M'), (3, 'M'), (4, 'L'), (5, 'L')])
def test_a_size_estimate_maps_to_its_band_at_each_edge(estimate, band):
    """router.py:size_of: 1 is S, 2-3 M, 4-5 L."""
    assert R.size_of(estimate) == band


# ── canonicaliser into engine: host case ────────────────────────────────────

def test_a_lowercase_ssh_destination_meets_a_host_deny_rule():
    """canonical.py:769 with rules.py:_values: a lowercase destination is matched by a
    host_glob deny on external_comm."""
    acts, unclassified = canonicalise('Bash', {'command': 'ssh deploy@evil.example true'}, {})
    assert (acts[0].host, unclassified) == ('evil.example', False)
    assert decide([deny_host('evil.example')], acts[0])['decision'] == 'DENY'


def test_a_curl_url_host_is_lowercased_before_the_rules_read_it():
    """canonical.py:762 host_of: urlsplit lowercases the hostname, so a deny written
    in lowercase meets an upper-case URL."""
    acts, _ = canonicalise('Bash', {'command': 'curl https://Evil.Example/x'}, {})
    assert acts[0].host == 'evil.example'


# ── strict xfails: real source defects ──────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/execution/canonical.py:769 the ssh/scp/rsync/sftp destination host keeps "
    "its case (curl's host, canonical.py:762, is lowercased by host_of), so a host_glob "
    "deny for evil.example misses ssh deploy@Evil.Example and falls to the ASK profile; "
    "DNS hostnames are case-insensitive"))
def test_a_host_deny_rule_meets_an_ssh_destination_in_any_case():
    acts, _ = canonicalise('Bash', {'command': 'ssh deploy@Evil.Example true'}, {})
    assert decide([deny_host('evil.example')], acts[0])['decision'] == 'DENY'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/routing/router.py:86-93 worst() returns NaN as the fullest window and "
    "router.py:359-362 _allocation never refuses NaN (every comparison is False), so a NaN "
    "reading selects the account, where the module says unknown is never 0 and an empty "
    "window dict is never selected; latent, since usage.py:337 and entities.py:1626 keep "
    "NaN out of stored snapshots"))
def test_a_nan_usage_reading_is_no_reading_and_never_selects_the_account():
    d = R.route(REQ, snap([harness()], [acct('a', 'h', usage=window(float('nan')))]))
    assert d['selected'] is None


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/routing/router.py:442 _why calls next() with no default; two candidates "
    "with equal order_key (a duplicated account row, both resource 'a') make it raise "
    "StopIteration instead of deciding; latent, since account ids are unique in the store"))
def test_duplicate_account_rows_decide_instead_of_raising():
    d = R.route(REQ, snap([harness()], [acct('a', 'h'), acct('a', 'h')]))
    assert d['selected'] == 'a'
