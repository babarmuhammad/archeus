# Archeus V1 — Resource Router

Status: **DECIDED** (ADR-0005). Entities: Harness, Account, Model, ModelOffer, Session,
ResourcePolicy, UsageSnapshot, UsageLedger, RouteDecision in [domain-model.md §8](domain-model.md).

## 1. What the router is for

Given *something that needs to run* — a task, a brain call, a review, a verification that needs
a model — the router picks exactly one **(harness, account, model)** triple, or explains why none
is eligible, and records the decision so anyone can later ask *"why did Archeus use Account B?"*
and get an answer generated from evidence.

It is not a load balancer. It is a deterministic, explainable function of:
capability · policy · availability · priority · allocation · limits · affinity ·
project/mission restrictions · model requirements · cost/latency preference.

**Harness, Account, Model and Session are four different things** (spec §14, prompt §12):

| Object | Example | Owned by | Changes when |
|---|---|---|---|
| Harness | `claude_code` 2.4.x | node discovery | CLI installed/upgraded |
| Account | "Personal Max" = `~/.claude`; "Work" = `~/.claude-work`; "OpenAI key #1" | user registration | login, logout, key rotation |
| Model | `claude-opus-5-5`, `claude-sonnet-5`, `gpt-5.x-codex` | catalogue (`models.roster`) | provider release |
| Session | a Claude session UUID under one account | execution | every execution/hand-off |

A Session is bound to (harness, account). Moving work to another account is therefore always a
**checkpoint hand-off into a new Session**, never "switch account mid-session".

## 2. Registration

| Step | Source | Result |
|---|---|---|
| Harness discovery | node probes executables (today's `harnesses.HARNESSES` descriptors + `exe_setting`) | Harness rows with `capabilities`, `enforcement`, `installed_version` (as built, the Harness entity has only `id`, `enforcement` and `state`, no table is written, and the values live in the routing snapshot) |
| Account registration | user in Control → Resources (import from legacy `settings['accounts']` / `settings['homes']` at migration) | Account rows (`node_id` = local), `auth_kind`, `home_ref` |
| Auth probe | adapter `authenticate()` (cheap, no inference) | health UNVERIFIED → AVAILABLE / UNAUTHENTICATED |
| Model offers | adapter `capabilities()` + `models.roster()` newest-per-family logic — **amended by ADR-0031:** offers come from the dated catalogue (`Model`/`ModelOffer` with provenance), a model is routable only in routing status APPROVED (EVALUATING for an evaluation subject), and a routed offer names an exact id where one is known; a newer model never becomes routable merely by existing | ModelOffer rows; stale offers marked unavailable after 24 h (not built: nothing writes a ModelOffer row; the ADR-0031 catalogue, provenance and routing status do not exist in the code, and a Claude offer is the family alias of the newest catalogue entry, `harnesses/calls.py` `claude_models`) |
| Resource policy | user sets priority, allocation, reserve, budgets, project rules, fallback | ResourcePolicy row; changes are events |

Defaults at first run: every account `priority` in registration order, `allocation_pct` 80,
`reserve_pct` 10, `fallback: ask`, `brain_reserve_pct` 10, no budgets.

## 3. Capabilities and enforcement

A **requirement** is computed from the subject:

```yaml
requirements:
  capabilities: [code_edit, shell]      # from task.kind + task.capabilities_required
  action_classes: [write_repo, exec]    # from task.action_classes
  min_model_tier: mid                   # blast radius: see §6
  min_context_window: 200000
  structured_output: false
  interactive: false
  project_id: prj_…
  preferred: {accounts: [], harnesses: []}   # mission.resource_preferences
  forbidden: {accounts: [], harnesses: []}
  max_cost_band: medium
  # as built (resources.py): no action_classes, interactive or max_cost_band key; min_context_window is always None; action classes arrive inside the policy items
```

**Archeus's own calls** (ADR-0022) are subject `archeus_call` with a `purpose`
(knowledge_extraction, lesson, generation, brain, planner; the review judge is the same call
class but keeps its own `review` subject and ceiling; *amended 2026-11-01 to match the code (owner
ruling; the docs follow the code): the review judge is an `archeus_call` with purpose `review`,
with no `review` subject and no ceiling of its own, so it is held to the brain ceiling, see §4*).
Their requirement is
`capabilities: [headless]` and, when a schema is asked, `structured_output: true`, which every
`headless` harness satisfies — natively or in the prompt — because Core validates the result;
it never eliminates a harness for lacking a schema flag. `preferred`/`forbidden` for this
subject come from the user's own-call choice (global or workspace scope; legacy
`headless_harness` / `headless_harness_model`), a preference unless the user marks it required,
in which case it is a constraint (**as built, P6:** the legacy setting has no "required" flag, so
before the router it is a preference only, and a provider-terms answer that is not `permitted`
eliminates a real harness at its own election step). A model is eligible only as an offer of the candidate account,
in that harness's vocabulary; an unknown tier or context window (a local model) counts as the
smallest, so a requirement's minimum excludes it rather than trusting it.

Every harness declares `enforcement`:

| Value | Meaning | V1 harnesses |
|---|---|---|
| `hook` | Archeus can intercept each tool call and deny/halt (PreToolUse-style) | claude_code |
| `sandbox` | Harness enforces filesystem/network boundaries itself; Archeus sets them at start | codex (`workspace-write`, network off unless `web` is allowed) |
| `none` | No interception possible | pi, generic_cli (tool-using execution DEFERRED; `archeus_call` is read-only by construction, so enforcement does not apply to it — ADR-0022) |

**Eligibility rule:** a harness with `enforcement: none` is eligible only if *every* action class
in the requirement evaluates to ALLOW (not ASK, not ALLOW_WITHIN_BOUNDARY) under the task's
policy scope. A `sandbox` harness is eligible for ALLOW_WITHIN_BOUNDARY only when the boundary
is expressible in its sandbox (paths yes; per-command globs no).

*Consequence recorded 2026-10-07 (PV-20, [ADR-0053](decisions/ADR-0053.md) §7 A4; not admitted to production dispatch (PV-20 status 2026-11-01)):* under PV-20 a further condition precedes every rule above, whatever the enforcement
class — a harness is eligible for production dispatch only if its executions launch inside the
PV-20 execution identity and Core-held Job. A harness sandbox is an inner layer, never a substitute,
and no harness has an exception. Fake and test harnesses are not production-dispatchable.
*Amended 2026-11-01 to match the code (owner ruling; the docs follow the code): the router and the
registry do not enforce that sentence, they exempt the fake harness.* What the code does: the
fake harness is recognised by class identity (`type(adapter) is FakeHarness`, scripted callers by
`is_fake_caller`), and that one class skips the P9 stub-policy gate in `harnesses/registry.py`,
the `provider_terms` router step (the `exempt` flag set in `core/application/resources.py`) and
`terms_permit`. The router has no production-dispatch condition of its own. The only enforcement
of "fake and test harnesses are not production-dispatchable" is on the PV-20 isolation side, in
`node/isolation.py`: `Isolation.requested()` never isolates a real harness while
`PRODUCTION_DISPATCH_ENABLED` is False, and a harness whose id starts `fake` or `test`, or that sets
`test_harness`, is the only kind it isolates. `a4_eligibility()` lists such a harness as unmet on
`production_dispatch`, but it is built and not enforced (`A4_ENFORCED` is False), and nothing on
the dispatch path calls it.
`archeus_call` is not an execution; it stays outside dispatch only while it takes
execution-influenced content as prompt data alone (ADR-0053 §7 A3, deputy rule).

## 4. Priority and allocation

**Priority** = order of preference among eligible accounts. Nothing more.

**Allocation** = how much of an account Archeus may consume. Providers expose *utilisation of a
window* (Anthropic OAuth usage: 5-hour and 7-day percentages; Codex: rate limits from rollout
files), and that percentage includes the user's own manual use. Archeus cannot attribute the
provider's number to itself, and the number lags. So allocation is defined as a **ceiling on the
observed window**, not a share of a pie:

```text
effective_ceiling(account)    = allocation_pct − reserve_pct
ceiling(account, kind)        = effective_ceiling(account)                       if kind = archeus_call (brain and every other own call)
                              = effective_ceiling(account) − brain_reserve_pct   if kind = task
                              (Amended 2026-11-01 to match the code (owner ruling): there is no `review` kind; a review is an archeus_call
                               with purpose `review` and takes the first line. Was: kind ∈ {task, review})
worst(account)                = max over windows of utilisation_pct, from the latest UsageSnapshot
                                (unknown ≠ 0: see allocation_known below)
can_start(account, kind, s)   = worst(account) + projected(s) < ceiling(account, kind)
must_halt(execution)          = worst(account) ≥ allocation_pct        (checked on each usage refresh)
```

- `projected(task)` is a small conservative bump by task size band (S 1%, M 3%, L 8% of the 5 h
  window; tuned from the ledger over time), so a long task does not start at 79.9% and blow
  through an 80% ceiling.
- A running execution that crosses `allocation_pct` is **halted at its next tool boundary** and
  hands off via checkpoint (to another account if policy allows fallback, else the task goes
  BLOCKED with "allocation reached, resets at …").
- Usage freshness: before routing, if the account's newest snapshot is older than 120 s (5 h
  window) the router asks for a refresh (as built it does not: a read is an in-memory lookup and the legacy poller refreshes its cache on its own thread, `core/routing/usage.py`) (`usage.fetch_usage` / rate-limit read) with a 3 s
  timeout; on timeout it uses the stale value **plus** a staleness penalty of 5 points and
  records `usage_age_s` in the decision (the field is `age_s`).
- **Accounts with no readable window** (API keys without a usage endpoint, proxies):
  `allocation_known = false`. They are governed by **ledger budgets** (`tokens_per_day`,
  `cost_per_day`, `concurrency`). An account with `allocation_known = false` and no budgets is
  eligible **only as a fallback**, and only when its `fallback` is `allow`.
- **Amended by ADR-0041 (slice AP-1):** budgets are enforced **whenever set**, on accounts with a
  readable window too — the ceiling bounds the provider's window, the budget what Archeus spends;
  `concurrency` caps live executions on any account; a budget is accepted only on a measure the
  adapter reports, so it is never evaluated against a missing number.
- **Amended by ADR-0048 (D-25, slice AP-1):** the reported measures are the adapter's
  `Capabilities.usage_measures` (⊆ `tokens`, `cost`); every consumer that ran writes one ledger
  row whose figures are numbers or `None` with a `basis` (`reported_total` / `partial` / `none`);
  a budget whose period holds anything but `reported_total` is **unevaluable** and eliminates the
  account as a reached budget does, unless the known lower bound already reaches it.
  `concurrency` counts the account's live work — live executions **and own calls in flight**
  (ADR-0043 §1) — and at the cap refuses every subject.
- `brain_reserve_pct` is what the two `ceiling` cases express: the brain may use up to
  `effective_ceiling`, tasks up to `effective_ceiling − brain_reserve_pct`. *Amended 2026-11-01 to
  match the code (owner ruling): `router.ceiling()` deducts the reserve for every subject except
  `archeus_call`, and every review call is an `archeus_call`, so reviews are charged against the
  brain ceiling, not the task ceiling; the router's only subjects are `archeus_call` and `task`.
  Was: "tasks and reviews up to `effective_ceiling − brain_reserve_pct`".*
  Archeus can therefore always still *think* (and explain it is out of capacity) when task
  capacity is gone. `projected(s)` is 0 for a brain call.
- The legacy `quota.worst_window` is **not** used: it returns 0 when usage is unknown ("not
  known is a pass"), which would read as an empty account. The P10 preparation seam exposes
  `(windows, observed_at, status)` instead.

Example: Account A P1 100%, B P2 80%, C P3 50% (the spec's example), reserve 10 each:

| Account | allocation | reserve | tasks may start while worst < | brain may run while worst < |
|---|---|---|---|---|
| A | 100 | 10 | 80 (100−10−10 brain) | 90 |
| B | 80 | 10 | 60 | 70 |
| C | 50 | 10 | 30 | 40 |

## 5. The algorithm

Deterministic. Same inputs (persisted in `input_snapshot`) → same decision.

```python
def route(subject, now) -> RouteDecision:
    req  = requirements_for(subject)                              # §3
    snap = snapshot(now)       # health, usage (refreshed if stale), ledger totals, policy version
    cands = all_offers()       # (harness, account, model) triples
    steps = [
      ("capability",   lambda c: c.harness.has(req.capabilities) and c.model.tier >= req.min_model_tier
                                  and c.model.context_window >= req.min_context_window),
      ("enforcement",  lambda c: enforcement_ok(c.harness, req, policy_for(subject))),     # §3
      ("policy",       lambda c: policy.allows_resource(subject, c) != DENY),             # e.g. project_deny, harness forbidden
      ("restriction",  lambda c: project_allowed(c.account, req.project_id) and not forbidden(c, req)),
      ("health",       lambda c: c.account.health in (AVAILABLE, CONSTRAINED)),
      ("allocation",   lambda c: can_start(c.account, subject, snap) and budgets_ok(c.account, snap)),
    ]
    rejected = []
    for name, ok in steps:
        keep = [c for c in cands if ok(c)]
        rejected += [(c, name, reason(name, c, snap)) for c in cands if c not in keep]
        cands = keep
    if not cands:
        return fallback_or_block(subject, rejected, snap)          # §7
    cands = order(cands, key=lambda c: (
        0 if affinity(subject, c) else 1,          # 1. stay where the mission already runs (cache + resume)
        0 if c.account in req.preferred.accounts else 1,
        c.account.policy.priority,                 # 2. user priority
        tier_fit(c.model, req),                    # 3. smallest model tier that satisfies the requirement
        c.account.health == CONSTRAINED,           # 4. prefer AVAILABLE over CONSTRAINED
        cost_rank(c, req),                         # 5. cheaper, then
        latency_rank(c),                           # 6. faster
        c.account.id))                             # 7. stable tie-break
    chosen = cands[0]
    return record(subject, chosen, rejected, snap, cands[1:])      # RouteDecision + event
```

**As built (`core/routing/router.py`):** candidates are (harness, account) pairs, and the model is filled in the `model` step. The elimination steps are `installed`, `headless`, `capability`, `model`, `enforcement`, `provider_terms`, `broker`, `restriction`, `breaker`, `health`, `allocation`, `partition`, `election`; there is no `policy` step (a P9 DENY is checked before routing, and project and consumption rules sit in `restriction`). The ordering keys are affinity, preference (accounts or harnesses), priority, tier rank, a near-ceiling flag (within 5 of the ceiling, not the CONSTRAINED health state), and the resource id; cost and latency are not keys because no V1 adapter reports them.

**Amended by ADR-0033 (V1.x-O2), ADR-0031 and ADR-0035 (not built: the columns exist and are written empty; no `task_family`, `exact_provenance`, `provenance` step, `evidence` step or `evidence_fit` key exists, and `capability_snapshot` is `{}`):** requirements gain `task_family` and
`exact_provenance`; elimination gains a `provenance` step (an offer that cannot guarantee a SERVED
record fails an exact-provenance subject), the data-class provider rule inside `restriction`, and an
`evidence` step that eliminates only under a user's `evidence_exclude` rule; ordering gains one
discrete `evidence_fit` key after priority and before tier fit only under a user's `evidence_order`
rule. By default evidence only annotates each candidate. No weighted score exists; every decision
freezes the evidence it consulted (`capability_snapshot`). Detail:
[ARCHEUS_V1_ORCHESTRATION_RECONCILIATION.md](ARCHEUS_V1_ORCHESTRATION_RECONCILIATION.md) §13.

**Amended by ADR-0041 (consumption classes; slice AP-1, before any ADR-0021 `rotation:
permitted`):** `explicit_only` accounts and accounts outside their `limits` are eliminated at
`restriction` with a reason; the survivors are then **partitioned before ordering** — a
`last_resort` candidate is considered only when no `normal` candidate survived, and electing it
is a fallback under its `fallback` mode (default `ask`). A user-device preference or pin naming a
protected account lifts its class for that scope. Invariant: no router consumes a user-protected
account merely because it is eligible; affinity cannot override the partition.

**Amended by ADR-0048 (D-25):** no account is ever chosen outside `route`: a harness with no
registered account offers exactly one candidate, its adapter's fixed `default_account()`, which is
never rotated and is not offered once the harness has a registered account. Every candidate is
named by its **account key** — a registered `Account.id`, or the adapter's
`<harness_id>:<canonical home>` for the default — in requirements, snapshots, decisions, the
ledger and the review's `forbidden`. *As built (AP-1):* the partition is the router step
`partition`, between `allocation` and `election`; ADR-0048 "As built" has the detail.

**As built (C-22, 2026-10-01):** an offer is the account's. Each account in the snapshot
carries its own `models`, from its adapter asked for that account (a pi home's own
`--list-models`). The model step reads them, falling back to the harness's list only for a
snapshot that predates the field. An account whose own list is empty is eliminated at `model`
with the adapter's reason: an unknown capability is never an available one.

**Affinity (step 1 of ordering)** keeps a mission on the account/harness its previous execution
used, as long as that account is still eligible. Without it a P1 account recovering from a limit
would steal a mission mid-flight, which throws away the prompt cache and forces a hand-off for
no benefit. Affinity is ignored when the user reprioritises accounts explicitly ("use account A
first") — that command clears affinity for the mission.

**Tier fit** implements "model tier by blast radius" (migration kit): plan authoring,
architecture decisions → `large`; a review of a mission's result asks for no tier (Q467): it runs
on the account's default model, or on another one that is not the smallest when that model did the
work; implementation of a well-specified task → `mid`; mechanical
edits, classification, summaries → `small`. The task's `min_model_tier` is set by the planner;
the router never goes *above* what is needed unless nothing smaller is eligible (and records it).

## 6. Effort and cost economics

- Effort is a per-execution parameter (today's `config.MODEL_EFFORT_FRONTIER` / Power slider).
  The planner sets it by task kind; the router never lowers it. A CONSTRAINED account lowers the model tier instead (owner 118; see the T-1075 addendum below).
  Rationale from the Claude Platform cost guidance: *a stronger model at low effort can be cheaper
  than a weaker model working hard* — so tier and effort are chosen together, not maximised.
- **Prompt-cache preservation:** brain calls and task prompts are assembled with a stable prefix
  (identity, standards, project summary) and a variable suffix (task, context package), so
  repeated calls on the same account hit the provider cache. Affinity exists partly for this.
- **Prompt hygiene on model upgrade:** when a new model family member becomes current
  (`models.roster`), an automation proposes a review of Archeus's own prompt templates (remove
  emphasis boosters / verification rituals that newer models do not need). Proposal only.

### Addendum: effort and tier per task, rules first (built)

Owner's choice: an effort and a tier per task, chosen by rules, no LLM judge, with the outcome of each model logged so a threshold can be tuned later.

Built:

- **Planner.** `validate.EFFORT_BY_KIND` maps task kind and size (estimate 1-3 or 4-5) to `low`, `medium` or `high`; `planner.resolve` writes it to `Task.effort` beside `min_model_tier`. The planner's own answer never sets it, and a human task gets none. `Task.effort` is part of the frozen contract: `validate.problems` refuses a value off `entities.EFFORTS`, the plan digest carries it when set (a stored digest without it still holds), and `PlanTaskSpec` and the plan editor carry it.
- **Router.** `resources.task_snapshot` reads `task.effort` into the requirement (source `plan_contract`). `_model` still picks the smallest tier that fits; the effort is kept only if the harness accepts it (as before), then clamped by `router.fit` to the levels the chosen model accepts. `ModelInfo.efforts` carries them (for Claude, from the model catalogue `roster`, an alias taking its family's); a model that states none takes its harness's. The result is `RouteDecision.effort` and, through `work.new_execution`, `Execution.effort`, next to the model. A required effort the model cannot take eliminates the candidate.
- **Adapter.** Unchanged: the Claude Code adapter already passes `Execution.effort` as `--effort <level>` and declares `low`, `medium`, `high`. Codex and pi take no effort, so a task effort is dropped for them.
- **Outcome log.** `outcomes.by_model(conn)` groups finished executions (ended OK, or by their own fault) by task kind, model and effort: how many passed or failed their latest verification (a PASSED on a run that ended in error counts as unverified), and the tokens and cost their ledger rows report, with `complete` false while any figure is a lower bound. Read-only, no new table. It is the data to tune `EFFORT_BY_KIND` and tier choice on, not a tuner.

### Addendum: tier lowering and one retry up (T-1075, built)

Owner 118: on a CONSTRAINED account (the health state) the router lowers the model tier one step below the requirement's `min_model_tier` and never the effort. The planner's effort is kept as asked. Owner 123: after a failed verification of a lowered attempt, the task's next route runs one tier up, once. Both are recorded in the RouteDecision.

- **Lowering.** `router._lowered` runs in the `model` step. It skips a `small` floor, a model the user named (`models` for that harness), a `model_required` requirement and an escalated retry. The lowered tier is written on the candidate as `lowered_to`, and the explanation says so. Allocation still applies: a lowered route does not pass the ceiling.
- **Escalation.** `resources._escalation` reads the task's latest RouteDecision. If its selected candidate has `lowered_to` and a verification of the task failed after that decision, the requirement becomes `min_model_tier` = one tier above `lowered_to` (never above the planner's floor) with `escalated_from` = `lowered_to`. An escalated attempt is not lowered again, so a second failure escalates nothing more.
- **Not built.** `router.fit(effort, allowed, lower=True)` stays unwired: it lowers effort, which owner 118 rules out. Lowering also reaches an own call's `min_model_tier` (the shared `model` step), but no test covers it. A fallback winner does not escalate.
- Choosing the tier by rule: `min_model_tier` is still the planner model's guess; a task that names none runs the CLI's default model.
- Any use of the outcome log by the router, and a route for an own call's effort (`call_snapshot` still sets `effort` to `None`).

## 7. Fallback, failure and retry

| Situation | Behaviour |
|---|---|
| No candidate survives | `fallback_or_block`: if any *rejected* candidate was rejected only by `allocation`/`health` and its account's `fallback` is `allow` → pick it (recorded as fallback). If `ask` → task AWAITING_APPROVAL with an Approval "Use Account C (P3) because A is limited until 14:30 and B is at its 80% ceiling?". If `deny`/none → task BLOCKED with the earliest `limited_until` as the unblock time. **Never silently violate policy to keep work moving** (spec §16). |
| Execution fails with a limit error (`quota.is_limit_error`) | account → LIMITED (`limited_until` from the error or snapshot); execution hands off via checkpoint; task re-routes (affinity dropped because the failure is resource-attributable). |
| Error storm (5 non-limit errors in 10 min; as built, 5 executions ending in `resource` or `auth` failure within 600 s, counted per registered account; the router's harness gate is the separate spawn breaker, 3 failed starts in 10 min) | breaker DEGRADED → OPEN (state-machines §9); tasks re-route. |
| Auth failure | UNAUTHENTICATED; Attention item "log in to Work account"; tasks re-route. |
| Retry | Task retry re-enters routing; same inputs → same answer unless state changed; the decision records `retry_of` (not built: RouteDecision has no `retry_of`). |

## 8. Explainability

`RouteDecision.explanation` is **generated from the structured record**, never written by a
model. Template (localisable):

> I used **Account A** (Claude Code, `claude-sonnet-5`) because it is your priority-1 account,
> it had 42% of its 5-hour window used against a 80% ceiling for tasks, and this mission was
> already running there.
> Not used: **Account B** — 7-day window at 83%, above its 80% allocation. **Account C** —
> excluded for project *Payments* by your resource rules. **pi** — cannot enforce the
> `write_repo` boundary this task needs.

The brain may paraphrase an explanation in conversation, but the card it attaches is the
structured decision, and the *Why* tab renders the raw record (candidates × elimination step ×
reason, input snapshot with ages).

## 9. Auditability

- Every call produces a RouteDecision row + `route.decided` event (including brain calls).
- `input_snapshot` stores usage values *with their observed_at*, health, ledger totals, policy
  version and the ResourcePolicy versions used (as built, the effective policy is stored but no version of it) → a decision can be **replayed** in tests and in
  support ("would the router choose differently now?").
- Policy interaction: the router asks the policy engine only *resource* questions (may this
  account/harness be used for this project/mission?). *Action* questions (may this task push?)
  are asked by the Execution Manager and the hooks at action time.

## 10. Worked scenarios

**A. Normal.** A P1 100%, B P2 80%, C P3 50%. A at 35% of 5 h. Task M-size code change.
→ A selected (priority, 35 + 3 < 80). B, C not eliminated; ordered after A.

**B. A reaches its limit mid-mission.** A's 5 h window hits 100% during task 3. Execution fails
with the limit message → A LIMITED until 16:05 → checkpoint derived → task re-routes: A rejected
(health), B at 20% → B selected. Policy on B is `fallback: allow` → no question asked; Now shows
"Continuing on Account B — Account A is limited until 16:05." (Scenario 4.)

**C. Fallback needs approval.** Same, but B is at 78% (ceiling 60 for tasks) → rejected
(allocation). C has `fallback: ask` → task AWAITING_APPROVAL; phone notification "Continue
*Dashboard* on Account C (P3)?". Approve → routes to C; reject → task BLOCKED until 16:05.

**D. "Use account A first, then account B if necessary."** Parsed by the brain into a
mission-scoped `resource_preferences = {preferred: [A], fallback_chain: [B]}` (as built the stored keys are `preferred_accounts`, `forbidden_accounts`, `preferred_harnesses`, `directives`, `max_cost_band`; there is no `fallback_chain`) and shown as a
card for confirmation; it overrides global priority *for this mission only*.

**E. "Why did you choose this model?"** Control-verb grammar recognises `route why` / "why …
model/account" → answers from the latest RouteDecision for the referenced mission/task with no
model call.

## 11. Tests (see testing-strategy.md)

Property tests over generated account sets: allocation is never exceeded at start; affinity never
selects an ineligible account; DENY never produces a selection; decisions are identical when
replayed from `input_snapshot`; fallback only happens when `fallback != deny`. Fake usage feed
drives Scenarios 3/4/12.
