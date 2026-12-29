"""T-2000 (P20): probes of archeus/core/routing/router.py and archeus/core/knowledge/
passes.py and ingest.py that test_gaps27_core_policy_routing_a.py,
test_gaps27_knowledge_a.py and the older router and ingest suites do not hold.

Pure: fake snapshots, tmp_path files, the artifact store faked at the ingest seam.
No database, no network, no process, no OS-specific call. The defects these probes
caught were fixed under T-2009 (P20) and their xfails removed.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.homes import Homes
from archeus.core.knowledge import ingest, passes
from archeus.core.routing import router as R

NOW = '2026-11-14T10:00:00.000Z'
REQ = {'subject': 'archeus_call', 'purpose': 'x', 'capabilities': [], 'structured_output': False}
TASK = dict(REQ, subject='task')


def window(pct, age=0):
    return {'windows': {'5h': pct}, 'resets_at': {}, 'age_s': age}


def harness(**kw):
    d = {'id': 'h', 'installed': True, 'capabilities': ['headless'], 'structured_output': 'native',
         'efforts': [], 'models': [{'id': 'm', 'tier': 'mid', 'context_window': 1000}],
         'enforcement': 'hook', 'exempt': True}
    d.update(kw)
    return d


def acct(id='a', usage=None, **kw):
    d = {'id': id, 'ref': id, 'harness': 'h', 'label': id, 'auth_kind': 'api_key',
         'registered': True, 'health': 'AVAILABLE', 'why_not': None,
         'policy': {'allocation_pct': 80, 'reserve_pct': 10, 'brain_reserve_pct': 0,
                    'budgets': {}, 'fallback': 'deny', 'priority': 1},
         'usage': usage if usage is not None else window(10),
         'usage_measures': ['tokens', 'cost'],
         'ledger': {'tokens_today': 0, 'cost_today': 0, 'running': 0,
                    'complete': {'tokens': True, 'cost': True}}}
    d.update(kw)
    return d


def snap(accounts, harnesses=None):
    return {'harnesses': [harness()] if harnesses is None else harnesses, 'accounts': accounts,
            'now': NOW, 'terms': {'h': {'headless': 'permitted', 'rotation': 'permitted'}}}


# ── routing: passing pins ──────────────────────────────────────────────────

def test_null_harness_and_account_lists_offer_no_candidate():
    d = R.route(REQ, {'harnesses': None, 'accounts': None, 'now': NOW})
    assert (d['result'], d['selected'], d['candidates']) == ('blocked', None, [])


def test_a_large_task_projects_its_bump_and_a_medium_one_does_not_cross_the_ceiling():
    assert R.route(dict(REQ, size='L'), snap([acct(usage=window(65))]))['selected'] is None
    assert R.route(dict(REQ, size='M'), snap([acct(usage=window(65))]))['selected'] == 'a'


# ── routing: defects fixed under T-2009 ────────────────────────────────────

def test_a_nan_budget_stops_the_account_it_cannot_be_read_for():
    a = acct(ledger={'tokens_today': 10 ** 9, 'cost_today': 0, 'running': 0,
                     'complete': {'tokens': True, 'cost': True}})
    a['policy']['budgets'] = {'tokens_per_day': float('nan')}
    assert R.route(REQ, snap([a]))['selected'] is None


def test_a_list_of_empty_boundaries_is_not_sandbox_enforceable():
    items = [{'class': 'write_repo', 'decision': 'ALLOW_WITHIN_BOUNDARY', 'boundary': [None]}]
    d = R.route(dict(TASK, policy={'items': items}),
                snap([acct()], harnesses=[harness(enforcement='sandbox')]))
    assert d['selected'] is None


def test_an_unrecognised_tier_requirement_refuses_rather_than_taking_the_smallest_model():
    h = harness(models=[{'id': 'm-small', 'tier': 'small', 'context_window': 1000}])
    d = R.route(dict(REQ, min_model_tier='Large'), snap([acct()], harnesses=[h]))
    assert d['selected'] is None


def test_an_account_without_a_registration_flag_is_not_selected_at_full_usage():
    a = acct(usage=window(100))
    del a['registered']
    assert R.route(REQ, snap([a]))['selected'] is None


def test_an_open_breaker_in_any_case_stops_its_harness():
    h = harness(breaker={'state': 'OPEN', 'until': '2026-11-14T11:00:00.000Z',
                         'error': 'spawn failed'})
    assert R.route(REQ, snap([acct()], harnesses=[h]))['selected'] is None


def test_a_size_band_in_lower_case_projects_the_large_bump():
    assert R.route(dict(REQ, size='l'), snap([acct(usage=window(65))]))['selected'] is None


def test_a_non_numeric_allocation_refuses_the_account_instead_of_raising():
    a = acct()
    a['policy']['allocation_pct'] = '80'
    assert R.route(REQ, snap([a]))['selected'] is None


# ── knowledge: passing pins ────────────────────────────────────────────────

def test_a_pass_facts_drop_same_module_links_and_dedupe_packages(monkeypatch):
    payload = {'files': ['src/core/a.py', 'src/core/b.py', 'src/api/x.py'],
               'edges': [['src/core/a.py', 'src/core/b.py'], ['src/core/a.py', 'src/api/x.py']],
               'dependencies': [{'name': 'zlib'}, {'name': 'aiohttp'}, {'name': 'aiohttp'}]}
    monkeypatch.setattr(passes.artifacts, 'get', lambda sha: json.dumps(payload))
    i = SimpleNamespace(payload_sha256='p', revision='r1', languages=[('python', 3)],
                        frameworks=['flask'])
    lines = passes._facts(i, SimpleNamespace(path='/repo'), Homes())
    assert 'Module directories: src/api, src/core' in lines
    assert 'Imports between module directories: src/core -> src/api' in lines
    assert 'Package dependencies: aiohttp, zlib' in lines


# ── knowledge: defects fixed under T-2009 ──────────────────────────────────

def test_one_name_in_composed_and_decomposed_unicode_is_one_entity():
    ents = {'entities': [{'name': 'Café', 'kind': 'concept', 'summary': 'a'},
                         {'name': 'Café', 'kind': 'concept', 'summary': 'b'}]}
    assert len(passes.check_knowledge(ents)) == 1


def test_an_entity_named_only_by_a_zero_width_space_is_blank():
    ents = {'entities': [{'name': '​', 'kind': 'module', 'summary': 'a'}]}
    assert passes.check_knowledge(ents) == ['entities[0].name is blank']
