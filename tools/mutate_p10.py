"""The P10 mutation suite (p10-design-gate §19): break each invariant the
resource router keeps, run the tests that guard it, and require them to fail.

    py tools/mutate_p10.py            every mutation
    py tools/mutate_p10.py R05 R12    only these

Each mutation replaces one exact snippet (which must occur once), runs its
tests, and restores the file whatever happens. A mutation the tests do not
catch ("survived") fails the run. It edits sources: run it with nothing else
running against the tree.
"""

import os
import subprocess
import sys

from mutate_p11 import as_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RT = 'archeus/core/routing/router.py'
RES = 'archeus/core/application/resources.py'
WORK = 'archeus/core/application/work.py'
MGR = 'archeus/core/execution/manager.py'
EXE = 'archeus/core/application/executions.py'
CALLS = 'archeus/core/calls.py'
ENT = 'archeus/core/domain/entities.py'
OUT = 'archeus/core/application/outcomes.py'
CLI = 'archeus/cli/main.py'
CLIT = 'tests/v1/unit/test_cli_wait_top.py'
CLIENT = 'archeus/cli/tui/client.py'
CLIENTT = 'tests/v1/tui/test_client.py'
U = 'tests/v1/unit/test_routing_units.py'
OC = 'tests/v1/unit/test_outcomes_cache.py'
OR = 'tests/v1/unit/test_outcomes_rework.py'
OP = 'tests/v1/unit/test_outcomes_by_pass.py'
BC = 'tests/v1/unit/test_outcomes_by_context.py'
OU = 'tests/v1/unit/test_outcomes_usage.py'
MC = 'tests/v1/unit/test_memory_consolidation.py'
RR = 'tests/v1/unit/test_review_rules.py'
I = 'tests/v1/integration/test_routing.py'
B = 'tests/v1/unit/test_routing_boundaries.py'
K1 = 'tests/v1/judge/test_k01_knowledge_without_claude.py'
S4 = 'tests/v1/judge/test_s04_limit_and_fallback.py'

MUTATIONS = [
    # ── eligibility (the elimination steps) ──
    ('R01', 'an incapable harness selected', RT,
     "    if missing:\n        return 'lacks %s' % ', '.join(missing)\n",
     "    if False:\n        return 'lacks %s' % ', '.join(missing)\n",
     [U + '::test_an_incapable_harness_is_never_selected_even_alone']),
    ('R02', 'a preferred resource overriding capability', RT,
     "    if missing:\n        return 'lacks %s' % ', '.join(missing)\n",
     "    if missing and c['harness'] not in _ids(req.get('preferred'), 'harnesses'):\n"
     "        return 'lacks %s' % ', '.join(missing)\n",
     [U + '::test_a_preferred_or_required_harness_lacking_a_capability_is_still_eliminated']),
    ('R03', 'native structured output required', RT,
     "    if req.get('structured_output') and h.get('structured_output') not in ('native', "
     "'prompted'):",
     "    if req.get('structured_output') and h.get('structured_output') != 'native':",
     [U + '::test_structured_output_is_met_natively_or_in_the_prompt',
      U + '::test_native_unavailable_but_prompted_available_selects_the_prompted_one']),
    ('R04', 'prompted structured output rejected at the snapshot', RES,
     "            'structured_output': caps.structured_output if caps else None,",
     "            'structured_output': (caps.structured_output if caps.structured_output\n"
     "                                  != 'prompted' else None) if caps else None,",
     [K1 + '::test_the_pass_runs_on_a_harness_that_is_not_claude_code']),
    ('R05', 'a model leaked across harnesses', RT,
     "    want = (req.get('models') or {}).get(h['id'])",
     "    want = next(iter((req.get('models') or {}).values()), None)",
     [U + '::test_switching_harness_never_carries_the_previous_harness_model']),
    ('R06', 'a model that is not an offer used anyway', RT,
     "    if want and want in offers and fits(offers[want]):",
     "    if want:",
     [U + '::test_a_model_that_is_not_an_offer_is_dropped_never_translated']),
    ('R07', 'the tier minimum ignored', RT,
     "        return (_rank(m.get('tier')) >= _rank(need)",
     "        return (True",
     [U + '::test_a_tier_minimum_picks_the_smallest_offer_that_meets_it_and_excludes_unknown',
      I + '::test_I_R5_a_task_needing_a_tier_no_account_offers_is_blocked_with_the_reason']),
    ('R08', 'enforcement ignored', RT,
     "    if mode == 'hook':\n        return None\n",
     "    if True:\n        return None\n",
     [U + '::test_enforcement_follows_the_authorised_items']),
    ('R09', 'provider terms (first check) ignored', RT,
     "    if h.get('exempt'):\n        return None\n",
     "    if True:\n        return None\n",
     [U + '::test_a_real_harness_needs_permitted_terms_and_a_scripted_one_never_does',
      I + '::test_I_T1_a_real_execution_adapter_needs_permitted_terms_to_be_routed']),
    ('R10', 'rotation across subscriptions not gated', RT,
     "        if first['id'] != a['id']:",
     "        if False:",
     [U + '::test_rotation_across_subscriptions_needs_its_own_permission']),
    ('R11', 'a disabled account routed', RT,
     "    if a['health'] not in ROUTABLE:",
     "    if False:",
     [U + '::test_a_disabled_or_unverified_account_is_never_routed_and_degraded_only_by_fallback',
      I + '::test_I_R2_the_probe_decides_health_and_only_available_accounts_are_routed']),
    # ── allocation ──
    ('R12', 'the allocation ceiling ignored', RT,
     "        if w + bump >= cap:\n            c['fallbackable'] = True\n",
     "        if False:\n            c['fallbackable'] = True\n",
     [U + '::test_a_task_starts_only_under_the_ceiling_minus_the_projected_bump',
      S4 + '::test_no_execution_starts_on_an_account_at_its_ceiling']),
    ('R13', 'the brain reserve not kept from tasks', RT,
     "    return eff if subject == 'archeus_call' else eff - policy['brain_reserve_pct']",
     "    return eff",
     [U + '::test_an_own_call_may_use_the_brain_reserve_a_task_may_not']),
    ('R14', 'unknown usage read as 0%', RT,
     "    if not windows:\n        return None\n",
     "    if not windows:\n        return 0\n",
     [U + '::test_unknown_usage_is_never_zero']),
    ('R15', 'the stale-usage penalty dropped', RT,
     "    if penalty and (usage.get('age_s') or 0) > STALE_S:",
     "    if False:",
     [U + '::test_stale_usage_carries_the_penalty']),
    ('R16', 'the projected bump dropped (a ceiling exceeded at start)', RT,
     "        bump = PROJECTED.get(str(req.get('size') or '').upper(), 0)",
     "        bump = 0",
     [U + '::test_a_task_starts_only_under_the_ceiling_minus_the_projected_bump']),
    # ── ordering, continuity, determinism ──
    ('R17', 'fallback skipped', RT,
     "                or next((c for c in fb if c['fallback'] == 'allow'), None))",
     "                )",
     [U + '::test_fallback_follows_the_account_policy',
      U + '::test_fallback_is_never_skipped_while_one_is_allowed']),
    ('R18', 'the router answers its own `ask` (self-approval)', RT,
     "                or next((c for c in fb if c['fallback'] == 'allow'), None))",
     "                or next((c for c in fb if c['fallback'] in ('allow', 'ask')), None))",
     [U + '::test_fallback_follows_the_account_policy', S4 + '::test_fallback_follows_the_'
      'account_policy']),
    ('R19', 'nondeterministic candidate ordering (input order)', RT,
     "    for h in sorted(snap.get('harnesses') or (), key=lambda h: h['id']):",
     "    for h in (snap.get('harnesses') or ()):",
     [U + '::test_P_properties_over_generated_worlds']),
    ('R20', 'no stable tie-break', RT,
     "            _rank(tier) if c['model'] else 0, 1 if c['constrained'] else 0, c['resource'])",
     "            _rank(tier) if c['model'] else 0, 1 if c['constrained'] else 0)",
     [U + '::test_multiple_accounts_at_the_same_priority_break_ties_by_id',
      U + '::test_P_properties_over_generated_worlds']),
    ('R21', 'continuity overriding allocation', RT,
     "    p, usage = a['policy'], a.get('usage')\n",
     "    p, usage = a['policy'], a.get('usage')\n"
     "    if (snap.get('affinity') or {}).get('account') == _key(c):\n        return None\n",
     [U + '::test_continuity_never_overrides_capability_or_allocation']),
    ('R37', 'continuity overriding capability', RT,
     "    if missing:\n        return 'lacks %s' % ', '.join(missing)\n",
     "    if missing and (snap.get('affinity') or {}).get('harness') != c['harness']:\n"
     "        return 'lacks %s' % ', '.join(missing)\n",
     [U + '::test_continuity_never_overrides_capability_or_allocation']),
    ('R22', 'priority ignored', RT,
     "    return (0 if affine else 1, 0 if pref else 1, c['priority'],",
     "    return (0 if affine else 1, 0 if pref else 1, 0,",
     [U + '::test_a_preferred_account_wins_over_priority_when_valid',
      U + '::test_the_allocation_is_a_ceiling_not_a_share_that_must_be_used']),
    # ── the P9 -> P10 contract ──
    ('R23', 'a pending approval routed (dispatch skips the P9 outcome)', WORK,
     "        if auth['outcome'] != 'covered':\n",
     "        if False:\n",
     [I + '::test_I_A3_a_task_waiting_on_an_approval_is_never_routed']),
    ('R24', 'a non-covered decision accepted by the router', RES,
     "    if (d.stage, d.outcome, d.task_id) != ('dispatch', 'covered', task.id):",
     "    if (d.stage, d.task_id) != ('dispatch', task.id):",
     [I + '::test_I_A4_a_stale_superseded_or_foreign_authorisation_cannot_route']),
    ('R25', 'a superseded authorisation accepted', RES,
     "    if latest[-1].id != d.id:",
     "    if False:",
     [I + '::test_I_A4_a_stale_superseded_or_foreign_authorisation_cannot_route']),
    ('R26', 'a DENY in the record ignored (router bypassing P9)', RES,
     "    if d.decision == 'DENY' or any(i.get('decision') == 'DENY' for i in d.items):",
     "    if False:",
     [I + '::test_I_A6_a_forged_covered_decision_that_carries_a_deny_cannot_route']),
    ('R27', 'another plan version accepted', RES,
     "    if (d.plan_id, d.plan_digest) != (plan.id, plan.digest):",
     "    if False:",
     [I + '::test_I_A4_a_stale_superseded_or_foreign_authorisation_cannot_route']),
    ('R28', 'the router creates an approved approval', RES,
     "        id=ids.new_id('approval'), kind='route', subject=Ref('task', task.id), "
     "action_hash=h,",
     "        id=ids.new_id('approval'), kind='route', subject=Ref('task', task.id), "
     "action_hash=h, state='APPROVED',",
     [I + '::test_I_F2_fallback_ask_asks_through_p9_and_only_a_user_device_answers',
      B + '::test_B4_p10_never_authorises_approves_or_changes_policy']),
    # ── provider terms, history, usage ──
    ('R29', 'the own-call terms re-check removed', CALLS,
     "        if not is_fake_caller(adapter):\n            with self.db.read() as conn:",
     "        if False:\n            with self.db.read() as conn:",
     [I + '::test_I_T3_an_own_call_is_checked_again_before_its_spawn']),
    # P11 moved the re-check into the execution manager, immediately before the spawn
    ('R30', 'the execution terms re-check removed', MGR,
     "        if not permitted:\n            self._do(X.refuse",
     "        if False:\n            self._do(X.refuse",
     [I + '::test_I_T2_terms_revoked_between_routing_and_the_adapter_block_the_start']),
    ('R31', 'a historical routing decision mutable', ENT,
     "    _FROZEN = ('subject', 'selected', 'explanation',",
     "    _FROZEN = ('subject', 'explanation',",
     [I + '::test_I_H1_a_route_decision_never_changes_and_a_later_one_is_a_new_row',
      B + '::test_B10_a_router_decision_is_frozen_but_for_an_own_calls_outcome']),
    ('R32', 'usage detached from its routing decision (entity)', ENT,
     "        if self.route_decision_id is None:\n            raise ValueError('a usage row "
     "belongs",
     "        if False:\n            raise ValueError('a usage row belongs",
     [B + '::test_B10_a_router_decision_is_frozen_but_for_an_own_calls_outcome']),
    # P11 moved the ledger write into the execution's end (executions._ended)
    ('R33', 'an execution\'s usage not ledgered against its decision', EXE,
     "    if e.route_decision_id is None or e.process_seq < 1:\n        return",
     "    if True:\n        return",
     [I + '::test_I_U1_an_executions_usage_points_at_its_route_decision_and_counts_for_budgets']),
    ('R34', 'an own call run on a different account than decided', CALLS,
     "        account = base.AccountRef(d['account_id'] or d['account_ref'], acct.get('home_ref'))",
     "        account = base.AccountRef(d['account_ref'] or d['harness_id'], acct.get('home_ref'))",
     [I + '::test_I_U2_an_own_calls_usage_points_at_its_route_decision_and_account']),
    ('R35', 'a blocked task leaves its mission running', WORK,
     "            self.missions._fire(tx, m.id, 'block', actor=actor, reason=why)\n",
     "",
     [I + '::test_I_F4_nothing_eligible_blocks_the_mission_and_a_resume_routes_again',
      S4 + '::test_fallback_follows_the_account_policy']),
    ('R36', 'affinity never cleared by the mission\'s own resources', RES,
     "           and r.created_at > since and r.entity.id not in dropped]",
     "           and r.entity.id not in dropped]",
     [I + '::test_I_R3_a_mission_stays_where_it_runs_until_its_resources_are_set']),
    ('R38', 'a cache figure nobody reported read as 0', OUT,
     "    return total if n is None else (total or 0) + n\n",
     "    return (total or 0) + (n or 0)\n",
     [OC + '::test_nothing_reported_stays_none_never_zero']),
    ('R39', 'cache totals not split by account', OUT,
     "(d.harness_id, d.account_ref, d.model), {",
     "(d.harness_id, d.model), {",
     [OC + '::test_cache_totals_sum_what_was_reported_and_split_by_route']),
    ('R40', 'a first verification counted as a retry', OUT,
     "(g['verification_attempts'] or 0) + retries.get(e.id, 0)",
     "(g['verification_attempts'] or 0) + retries.get(e.id, 0) + 1",
     [OR + '::test_a_verified_once_execution_made_no_extra_attempt_but_is_not_absent']),
    ('R41', 'every review verdict counted as changes requested', OUT,
     "lambda v: v.verdict == 'changes_requested')",
     "lambda v: True)",
     [OR + '::test_changes_requested_counts_that_verdict_on_the_groups_missions']),
    ('R42', 'a stop that spent no attempt counted as a rerun', OUT,
     "lambda e: e.charged is not False and e.state != 'INTENT')",
     "lambda e: e.state != 'INTENT')",
     [OR + '::test_a_stop_that_spent_no_attempt_is_not_a_second_run']),
    ('R43', 'rework nobody could count read as 0', OUT,
     "'verification_attempts': None, 'changes_requested': None, 'reworked': 0,",
     "'verification_attempts': 0, 'changes_requested': 0, 'reworked': 0,",
     [OR + '::test_nothing_to_count_is_none_but_for_the_executions_themselves']),
    ('R44', 'a meeting call read as the knowledge pass', OUT,
     "('knowledge_extraction', 'meeting'): 'decisions'",
     "('knowledge_extraction', 'meeting'): 'knowledge'",
     [OP + '::test_each_pass_sums_its_own_calls_and_figures']),
    ('R45', 'a pass figure nobody reported read as 0', OUT,
     "g[f] = _add(g[f], getattr(u, f))",
     "g[f] = (g[f] or 0) + (getattr(u, f) or 0)",
     [OP + '::test_nothing_reported_stays_none_never_zero_and_a_reported_zero_is_kept']),
    ('R46', 'a partial pass call still complete', OUT,
     "g['complete'] &= u.basis == 'reported_total'",
     "g['complete'] &= True",
     [OP + '::test_one_partial_call_makes_the_pass_incomplete']),
    ('R47', 'a pass call not counted', OUT,
     "g['calls'] += 1",
     "g['calls'] += 0",
     [OP + '::test_each_pass_sums_its_own_calls_and_figures']),
    ('R48', 'every own call read as a pass', OUT,
     "and (r.entity.purpose, r.entity.source.kind) in PASSES}",
     "and r.entity.purpose in {p for p, _ in PASSES}}",
     [OP + '::test_calls_that_are_not_learning_passes_are_left_out']),
    ('R49', 'a pending execution counted as a rerun', OUT,
     "lambda e: e.charged is not False and e.state != 'INTENT')",
     "lambda e: e.charged is not False)",
     [OR + '::test_an_execution_still_pending_is_not_a_second_run']),
    ('R50', 'every verification transition counted as a retry', OUT,
     "if isinstance(value, dict) and value.get('trigger') == 'retry':",
     "if True:",
     [OR + '::test_a_crashed_verifier_retried_on_its_one_row_counts_each_retry']),
    ('R51', 'a verification row beyond the first counted as a retry', OUT,
     "retries[of_check.get(v)] = retries.get(of_check.get(v), 0) + 1",
     "retries[of_check.get(v)] = 1",
     [OR + '::test_a_crashed_verifier_retried_on_its_one_row_counts_each_retry']),
    ('R52', 'one run of a task read as rework', OUT,
     "g['reworked'] += runs[e.task_id] > 1",
     "g['reworked'] += runs[e.task_id] > 0",
     [OR + '::test_nothing_to_count_is_none_but_for_the_executions_themselves']),
    ('R53', 'by_route left in arrival order', OUT,
     "g['by_route'] = [g['by_route'][b] for b in sorted(\n"
     "            g['by_route'], key=lambda b: tuple(x or '' for x in b))]",
     "g['by_route'] = list(g['by_route'].values())",
     [OC + '::test_by_route_is_sorted_whatever_the_order_the_rows_arrived_in']),
    ('R54', 'the under 1k band reaching 1000 tokens', OUT,
     "return 'under 1k' if tokens < 1000 else",
     "return 'under 1k' if tokens <= 1000 else",
     [BC + '::test_a_package_size_lands_in_its_band_at_the_edges']),
    ('R55', 'the 1k to 4k band stopping short of 4000', OUT,
     "'1k to 4k' if tokens <= 4000 else",
     "'1k to 4k' if tokens < 4000 else",
     [BC + '::test_a_package_size_lands_in_its_band_at_the_edges']),
    ('R56', 'a package that reports no figure read as the none band', OUT,
     "(budget or {}).get('used_tokens')",
     "(budget or {}).get('used_tokens', 0)",
     [BC + '::test_a_mission_without_a_package_or_a_figure_has_band_none_not_the_none_band']),
    ('R57', 'the context band left out of the group', OUT,
     "(kinds[e.task_id], e.model, e.effort, band)",
     "(kinds[e.task_id], e.model, e.effort)",
     [BC + '::test_counts_and_sample_size_per_band']),
    ('R58', 'an execution that never started counted per band', OUT,
     "or e.charged is False:\n            continue\n        band =",
     "or False:\n            continue\n        band =",
     [BC + '::test_counts_and_sample_size_per_band']),
    ('R59', 'a cost nobody reported read as 0 per band', OUT,
     "g['cost_usd'] = _add(g['cost_usd'], u.cost_usd)",
     "g['cost_usd'] = (g['cost_usd'] or 0) + (u.cost_usd or 0)",
     [BC + '::test_tokens_and_cost_sum_what_was_reported_and_stay_none_otherwise']),
    ('R60', 'the token total of a band nobody reported read as 0', OUT,
     "'unverified': 0, 'tokens': None,\n            'cost_usd': None})",
     "'unverified': 0, 'tokens': 0,\n            'cost_usd': None})",
     [BC + '::test_tokens_and_cost_sum_what_was_reported_and_stay_none_otherwise']),
    ('R61', 'the harness account read before the registered one', OUT,
     "(lambda u: u.account_id or u.account_ref)",
     "(lambda u: u.account_ref or u.account_id)",
     [OU + '::test_the_registered_account_wins_over_the_harness_account_and_none_sorts_last']),
    ('R62', 'an own call not attributed to the mission it is about', OUT,
     " or (s.id if s and s.kind == 'mission' else None)",
     "",
     [OU + '::test_a_mission_sums_its_executions_and_the_own_calls_about_it']),
    ('R63', 'a usage figure nobody reported read as 0', OUT,
     "name: key, 'calls': 0, 'tokens_in': None,",
     "name: key, 'calls': 0, 'tokens_in': 0,",
     [OU + '::test_an_account_sums_its_rows_and_an_unreported_figure_stays_none']),
    ('R64', 'a row that names no mission dropped', OUT,
     "sorted(out, key=lambda k: (k is None, k or ''))]",
     "sorted(out, key=lambda k: (k is None, k or '')) if k is not None]",
     [OU + '::test_an_own_call_about_no_mission_is_kept_under_none_not_dropped']),
    # opus review of T-1095/T-1098 (fx18); R65-R149 left free
    ('R150', 'a band with a partial or missing figure still complete', OUT,
     "g['complete'] &= bool(spent) and all(u.basis == 'reported_total' for u in spent)",
     "g['complete'] &= True",
     [BC + '::test_a_band_is_complete_only_while_every_execution_reported_its_total']),
    ('R151', 'accounts shown alike kept as two rows', OUT,
     "(lambda u: public(key(u))) if by == 'account' else key",
     "key",
     [OU + '::test_accounts_shown_alike_are_one_row']),
    # ── T-1093: a consolidation is a pass; the graph size ratio ──
    ('R65', 'a consolidation call not a pass of its own', OUT,
     "          ('knowledge_extraction', 'project'): 'consolidate'}",
     "          }",
     [OP + '::test_a_consolidation_the_user_asked_for_is_a_pass_of_its_own']),
    ('R66', 'a retracted item counted in the graph', OUT,
     "        if k.project_id is not None and k.state in ('CANDIDATE', 'CONFIRMED'):",
     "        if k.project_id is not None:",
     [MC + '::test_the_ratio_is_live_item_bytes_over_the_latest_inspection_payload']),
    ('R67', 'no source read as a zero source', OUT,
     "        source = None\n        for repo in",
     "        source = 0\n        for repo in",
     [MC + '::test_a_project_with_no_inspected_source_has_no_ratio_never_zero']),
    ('R68', 'graph bytes counted as characters', OUT,
     "            g[1] += len((k.title + k.text).encode('utf-8'))",
     "            g[1] += len(k.title + k.text)",
     [MC + '::test_the_ratio_is_live_item_bytes_over_the_latest_inspection_payload']),
    # ── T-1106: the deterministic recurrence read ──
    ('R69', 'findings compared without normalising', OUT,
     "                k = _finding_key(text)",
     "                k = text",
     [RR + '::test_a_finding_in_three_missions_recurs_after_normalising_and_two_do_not']),
    ('R70', 'every review counted, not the last window', OUT,
     "               if r.entity.mission_id in missions][-RECUR_WINDOW:]",
     "               if r.entity.mission_id in missions]",
     [RR + '::test_only_the_last_window_of_reviews_counts_and_another_project_never']),
    ('R71', 'another project\'s reviews counted', OUT,
     "               if r.entity.mission_id in missions][-RECUR_WINDOW:]",
     "               ][-RECUR_WINDOW:]",
     [RR + '::test_only_the_last_window_of_reviews_counts_and_another_project_never']),
    ('R72', 'one mission repeating a finding counted as many', OUT,
     "for k, g in seen.items() if len(g['missions']) >= RECUR_MISSIONS]",
     "for k, g in seen.items() if len(g['missions']) >= RECUR_MISSIONS - 1]",
     [RR + '::test_a_finding_in_three_missions_recurs_after_normalising_and_two_do_not']),
    # the CLI wait/top/status guards (fx19 findings 6, 7, 8)
    ('R160', 'a mission id or state printed raw by wait and status', CLI,
     "print('%s: %s (%s)' % (clean(m['id']), clean(m['state']), clean(m['title'])))",
     "print('%s: %s (%s)' % (m['id'], clean(m['state']), clean(m['title'])))",
     [CLIT + '::test_no_string_of_a_mission_or_a_usage_row_can_drive_the_terminal']),
    ('R161', 'a usage account printed raw by top', CLI,
     "clean(r[by]) or '(none)', *fig",
     "r[by] or '(none)', *fig",
     [CLIT + '::test_no_string_of_a_mission_or_a_usage_row_can_drive_the_terminal']),
    ('R162', 'a Core health string printed raw by status', CLI,
     "clean(c['version'])))",
     "c['version']))",
     [CLIT + '::test_status_prints_core_health_without_its_escapes']),
    ('R163', 'a truncated body ends the wait instead of being asked again', CLI,
     "except (http.client.HTTPException, ValueError, OSError) as e:",
     "except (ValueError, OSError) as e:",
     [CLIT + '::test_a_body_cut_short_on_the_wire_is_asked_again']),
    ('R164', 'an answer that is not a mission is accepted', CLI,
     "if m is not None and not _is_mission(m):",
     "if m is not None and not True:",
     [CLIT + '::test_a_truncated_or_malformed_answer_is_asked_again']),
    ('R165', 'a poll is not bounded by what is left of the wait', CLI,
     "within=remaining, deadline=deadline, clock=clock)",
     "within=None, deadline=deadline, clock=clock)",
     [CLIT + '::test_the_deadline_bounds_each_request_and_a_late_answer_is_not_success']),
    ('R166', 'a terminal answer after the deadline is still success', CLI,
     "and m['state'] in stop and clock() <= deadline:",
     "and m['state'] in stop:",
     [CLIT + '::test_the_deadline_bounds_each_request_and_a_late_answer_is_not_success']),
    ('R167', 'a GET uses the transport timeout whatever the wait has left', CLI,
     "return core.get(path, min(client.TIMEOUT_S, within), deadline=deadline, clock=clock)[0]",
     "return core.get(path)[0]",
     [CLIT + '::test_a_request_gives_up_when_the_wait_does_or_at_the_transport_limit']),
    ('R168', 'a poll starts after the wait deadline', CLI,
     '            if remaining > 0:', '            if True:',
     [CLIT + '::test_a_subsecond_wait_makes_no_request_after_its_last_sleep',
      CLIT + '::test_a_wait_expired_before_its_first_poll_makes_no_request']),
    ('R169', 'a subsecond poll receives a full second', CLI,
     'within=remaining, deadline=deadline, clock=clock)',
     'within=max(1, remaining), deadline=deadline, clock=clock)',
     [CLIT + '::test_a_subsecond_wait_makes_no_request_after_its_last_sleep']),
    ('R170', 'a zero remaining budget reaches Core.get', CLI,
     "    if method == 'GET' and within is not None and within <= 0:", '    if False:',
     [CLIT + '::test_get_with_no_remaining_time_never_opens_transport']),
    ('R171', 'token lookup grants a fresh request deadline', CLI,
     '        deadline = clock() + within', '        deadline = None',
     [CLIT + '::test_get_keeps_original_deadline_across_token_read']),
    ('R172', 'an expired GET opens transport', CLIENT,
     "            if clock() >= deadline:\n                raise CoreError(0, 'network', {'why': 'TimeoutError'})",
     "            if False:\n                raise CoreError(0, 'network', {'why': 'TimeoutError'})",
     [CLIENTT + '::test_get_preserves_supplied_absolute_deadline']),
    ('R173', 'a supplied deadline is replaced by a fresh timeout', CLIENT,
     '            deadline = min(deadline, clock() + timeout)',
     '            deadline = clock() + timeout',
     [CLIENTT + '::test_get_preserves_supplied_absolute_deadline']),
    ('R174', 'a raw read starts after its deadline', CLIENT,
     "        if left <= 0:\n            raise TimeoutError('Core request deadline')\n        self.sock.settimeout(left)\n        size =",
     '        self.sock.settimeout(left)\n        size =',
     [CLIENTT + '::test_expired_raw_read_never_touches_socket']),
    ('R175', 'a late raw read is accepted', CLIENT,
     '        if self.clock() >= self.deadline:', '        if False:',
     [CLIENTT + '::test_a_raw_read_completing_after_deadline_is_rejected']),
    ('R176', 'each receive gets a fresh socket timeout', CLIENT,
     '        self.sock.settimeout(left)\n        size = self.raw.readinto(buffer)',
     '        self.sock.settimeout(1)\n        size = self.raw.readinto(buffer)',
     [CLIENTT + '::test_get_deadline_bounds_dripping_headers_body_and_error_body']),
    ('R177', 'an expired connection still opens a socket', CLIENT,
     "        if self.timeout <= 0:\n            raise TimeoutError('Core request deadline')\n",
     '', [CLIENTT + '::test_expired_connection_never_opens_socket']),
    ('R178', 'an expired socket still sends the request', CLIENT,
     "        if left <= 0:\n            raise TimeoutError('Core request deadline')\n        self.sock.settimeout(left)\n        self.sock.sendall(data)",
     '        self.sock.settimeout(left)\n        self.sock.sendall(data)',
     [CLIENTT + '::test_expired_socket_never_sends_request']),
    ('R179', 'a complete late body is accepted', CLIENT,
     "            if deadline is not None and clock() >= deadline:\n                raise TimeoutError('Core request deadline')\n",
     '', [CLIENTT + '::test_a_complete_body_received_at_deadline_is_rejected']),
    ('R180', 'GET body and headers use inactivity timeouts only', CLIENT,
     '            opener = _OPENER if deadline is None else _DEADLINE_OPENER',
     '            opener = _OPENER',
     [CLIENTT + '::test_get_deadline_bounds_dripping_headers_body_and_error_body']),
    ('R181', 'a complete late error body is accepted', CLIENT,
     '    if deadline is not None and (clock or time.monotonic)() >= deadline:',
     '    if False:',
     [CLIENTT + '::test_a_complete_error_body_received_at_deadline_is_rejected']),
    ('R182', 'Core discovery restarts the wait budget', CLI,
     '    deadline = clock() + seconds\n    info = _running()',
     '    info = _running()\n    deadline = clock() + seconds',
     [CLIT + '::test_core_discovery_cannot_restart_the_wait_budget']),
    ('R183', 'a stored payload that is not an object read as a retry', OUT,
     "if isinstance(value, dict) and value.get('trigger') == 'retry':",
     "if value.get('trigger') == 'retry':",
     [OR + '::test_a_stored_payload_that_is_not_an_object_is_no_retry']),
]


#: Mutant runs write no bytecode, and a restored file's cached bytecode is
#: dropped: a mutant the same size as the original line, restored within the
#: same second, otherwise leaves its compiled code live (a .pyc is checked by
#: source size and whole-second mtime) and every later test runs the mutant.
_ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')


def _drop_pyc(path):
    import importlib.util
    try:
        os.remove(importlib.util.cache_from_source(path))
    except OSError:
        pass


def _baseline(tests):
    """A mutant "killed" by a test that already fails proves nothing: every
    guarding test must pass on the unmutated tree first."""
    r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                        *sorted(set(tests))], cwd=ROOT, capture_output=True, text=True,
                       env=_ENV)
    if r.returncode != 0:
        raise SystemExit('the guarding tests fail on the unmutated tree; fix them first:\n%s'
                         % r.stdout[-3000:])


def run(selected=()):
    _baseline([t for m in MUTATIONS if not selected or m[0] in selected
               for t in m[-1]])
    survived, killed = [], []
    for mid, what, rel, old, new, tests in MUTATIONS:
        if selected and mid not in selected:
            continue
        path = os.path.join(ROOT, rel)
        with open(path, encoding='utf-8', newline='') as f:
            src = f.read()
        old, new = as_file(src, old), as_file(src, new)
        if src.count(old) != 1:
            raise SystemExit('%s: the snippet occurs %d times in %s' % (mid, src.count(old), rel))
        try:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(src.replace(old, new))
            r = subprocess.run([sys.executable, '-m', 'pytest', '-q', '-x', '-p',
                                'no:cacheprovider', *tests], cwd=ROOT, capture_output=True,
                               text=True, env=_ENV)
        finally:
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(src)
            _drop_pyc(path)
        (killed if r.returncode != 0 else survived).append(mid)
        print('%-5s %-8s %s' % (mid, 'killed' if r.returncode else 'SURVIVED', what))
    print('\n%d/%d killed' % (len(killed), len(killed) + len(survived)))
    return 1 if survived else 0


if __name__ == '__main__':
    sys.exit(run(sys.argv[1:]))
