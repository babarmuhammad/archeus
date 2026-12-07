# Archeus V1 — Rearchitecture Plan

Status: planning complete, implementation not started. Branch `archeus-v1-rearchitecture`,
written 2026-09-23 against `main` @ `b778226`.

This is the entry point. It states decisions and links the topic documents instead of
restating them; where a topic has no document of its own (policy, planning, security,
observability, phases) the detail is here.

| Topic | Document |
|---|---|
| Design research, IA, flows, wireframes | [../design/ARCHEUS_V1_DESIGN_RESEARCH.md](../design/ARCHEUS_V1_DESIGN_RESEARCH.md) |
| Design system | [../design/ARCHEUS_V1_DESIGN_SYSTEM.md](../design/ARCHEUS_V1_DESIGN_SYSTEM.md) |
| Target architecture | [target-architecture.md](target-architecture.md) |
| Domain model | [domain-model.md](domain-model.md) |
| State machines | [state-machines.md](state-machines.md) |
| Resource router | [resource-router.md](resource-router.md) |
| Execution | [execution-architecture.md](execution-architecture.md) |
| Context and knowledge | [context-and-knowledge.md](context-and-knowledge.md) |
| API and realtime | [api-and-realtime.md](api-and-realtime.md) |
| UI architecture | [ui-architecture.md](ui-architecture.md) |
| Migration and gap analysis | [migration-plan.md](migration-plan.md) |
| Testing | [testing-strategy.md](testing-strategy.md) |
| Decisions | [decisions/](decisions/) |
| External research | [../research/external-references.md](../research/external-references.md) |

Source documents (local, gitignored — summarised faithfully here, not committed):
`docs/architecture/reference/Archeus_v1_System_Specification.md`, `Archeus_v1_Implementation_Plan.md`,
`Archeus_v1_Architecture_Design_and_Plan_FIXED.pdf`, `Archeus_v1_Architecture_Designs.pptx`.

---

## 1. Executive summary

Archeus today is a memory and workspace layer around Claude Code / Codex / pi sessions that the
user drives. Archeus V1 becomes a **persistent AI colleague that drives the work**: the user
states outcomes; Archeus turns them into missions, assembles context, plans, asks when policy
says so, routes work across harnesses/accounts/models by the user's priority and allocation,
executes on the user's machine, verifies and reviews, updates a trustworthy picture of the
world, and learns — controllable from desktop, phone and terminal.

The build is a **stdlib-only Python modular monolith ("Archeus Core")** with SQLite as the
source of truth and a transactional event log, a local execution node running harness CLIs
under capability-removal policy, an SSE event stream, and **one TypeScript/React SPA** for
desktop, web and a PWA on phones. It grows beside the current package (strangler); working
capabilities are reused through narrow seams; the legacy app retires only when a capability
checklist passes.

The minimal V1 slice that passes all acceptance scenarios is in §31.2; the release gate in §34.

## 2. Product definition

> **Tell Archeus what you want. It figures out what needs to happen.**

Archeus is a persistent AI operating layer for a person's digital and project world. It
understands current state, history and durable knowledge; turns intent into missions; gathers
relevant context; plans and executes work; coordinates agents and resources; verifies results;
updates state; learns from meaningful feedback; and remains controllable across devices.

The operating loop: **observe → understand → reason → suggest → plan → ask/approve → act →
verify → update state → learn → continue**. Stage-to-module mapping:
[target-architecture.md §6](target-architecture.md).

Principles: the prompt's 22 principles are condensed into eight checkable design rules in
[design research §15](../design/ARCHEUS_V1_DESIGN_RESEARCH.md).

## 3. Current-state findings

Detailed archaeology: [design research §2–8](../design/ARCHEUS_V1_DESIGN_RESEARCH.md) and
[migration-plan.md §2](migration-plan.md). Key facts:

- 91 Python modules (~43k lines), ~16k lines of vanilla web, zero runtime dependencies, Windows
  first, ~1,300 tests with many mutation-verified gates.
- No database: JSON/JSONL files across `~/.claude`, each account's config dir and each project's
  `.archeus/`. No domain event log (the event file is diagnostics).
- ~150 UI-shaped HTTP routes, polling only; jobs are in-process threads; approvals are job gates.
- The strongest coupling: `gui_api._install_bridge` monkeypatches TUI prompt functions so domain
  flows written for the terminal can run inside GUI jobs; the headless model runner and quota
  preflight branch on which UI is active; cancellation reads a thread-local.
- Real, reusable capabilities: multi-account rotation and quota latching, usage polling,
  newest-model following, memory graph + BM25 recall with relation expansion, lessons,
  repository discovery (submodules/worktrees), import-graph extraction, worktree board, provider
  failover proxies, notifications, a platform seam for terminal input, a hex-first palette system
  with contrast tests.
- Gaps against V1: no mission/plan/task objects, no policy engine, no router, no verification,
  no automation beyond scheduled memory refresh and loops, no remote/mobile surface, hook guard
  fails open, pi has no interception point.

## 4. Why the current architecture is insufficient

| V1 requirement | Why today's architecture cannot meet it by extension |
|---|---|
| Missions survive restarts and session rotation | work state lives in thread memory and a markdown file; there is nothing to resume |
| Trustworthy, auditable current state | no transactions, no event log, state reconstructed by polling many files |
| Policy-controlled autonomy | permissions are Claude Code settings the user edits; no per-action evaluation, no approvals bound to actions |
| Explainable routing across accounts | rotation is a sticky threshold with no record of why |
| Multi-device control | loopback-only server, per-run token, no device identity, polling |
| Clients without business logic | domain flows are written against TUI prompts |
| Knowledge that evolves | memory graph has implicit schema, no supersession links, written to two places |

## 5. Target product model

- Mental model and IA: [design research §16–17](../design/ARCHEUS_V1_DESIGN_RESEARCH.md) —
  **Now · Work · World · Control** plus the **Attention** layer and **command bar** (ADR-0014).
- Conversation model: one primary conversation + mission threads, live cards, deterministic
  control verbs (ADR-0006, ADR-0015).
- Presence comes from continuity: since-you-left digest, specific progress, the thread.

## 6. Target domain model

[domain-model.md](domain-model.md). Key choices: current state / history / knowledge kept in
different stores; Principal model (only user devices approve; executions cannot create
missions); Session bound to (harness, account); model is a per-execution attribute; Approvals
bound to action hashes; RouteDecision and PolicyDecision persisted.

## 7. Target technical architecture

[target-architecture.md](target-architecture.md): modular monolith Core (ADR-0001), stdlib only
(ADR-0003), single writer + transactional outbox (ADR-0002), outbox consumers for every side
effect, local in-process execution node with a remote-node contract (ADR-0008), SSE
wake-and-requery (ADR-0009), one SPA (ADR-0011). Core lifecycle: single-instance lock,
discovery file, runs with the GUI closed, optional autostart, sleep → GRACE → reconcile.

## 8. Target data architecture

[target-architecture.md §5](target-architecture.md): `<ARCHEUS_HOME>/archeus.db` (SQLite WAL,
`user_version` migrations, daily + pre-migration backups), content-addressed artifacts,
`run/` for liveness and e-stop. Harness homes and legacy stores are read, not owned (ADR-0019).

## 9. Context architecture

[context-and-knowledge.md §2](context-and-knowledge.md): levels L0–L4 with budget shares,
deterministic retrieval (BM25 reuse + anchors + relation expansion + temporal + explicit pins),
deterministic scoring, stored context packages with reasons, conflicts, gaps and exclusions.

## 10. Knowledge architecture

[context-and-knowledge.md §3–5](context-and-knowledge.md): typed items with provenance, scope,
confidence, validity windows and supersession; EXTRACTED/INFERRED/AMBIGUOUS relations;
promotion pipeline with corroboration; forget with dry-run; SQLite graph via recursive CTEs;
no vector store in V1 (ADR-0012, ADR-0013).

## 11. Mission architecture

- Lifecycle: [state-machines.md §2](state-machines.md). Learning is not a state (`learned_at`).
- **Intent pipeline** (`core/missions/intent.py`):
  1. Deterministic grammar (`application/grammar.py`) recognises control verbs and object
     references (`pause <mission>`, `approve`, `why <x>`, `status`, `stop all`, `remember …`).
     Matched → executed/answered with no model call.
  2. Otherwise a brain call (structured output, schema `intent.v1`) classifies: question /
     new_work / continue_work / feedback / preference / idea, with target refs, ambiguities and
     a confidence. *Decided 2026-09-30 (ADR-0042):* the reading may carry a `resource_directive`;
     Core resolves every name (an unresolved one is a clarification), applies mission-scoped
     narrowing and preference, and turns widening or standing changes into a change card a user
     device confirms. The brain writes nothing.
  3. Ambiguity above threshold or a **conflict with CONFIRMED knowledge** → a Challenge block
     (the user chooses) instead of a mission. Archeus is expected to disagree when evidence
     disagrees (spec principle 15). *As built (P7, p7-design-gate D1, D11):* "above threshold"
     is an ambiguity the reading marks **material** (confidence is recorded, never decides), and
     the challenge also rests on a DECISION **candidate** imported from meeting notes — labelled
     not confirmed, and never confirmed by being challenged on.
  4. new_work → Mission in CREATED with explicit/inferred requirements separated; the mission
     card asks for confirmation unless the autonomy profile allows auto-start for this scope.
- **The brain** (ADR-0006): Core-side structured-output calls through the router (brain is a
  routed consumer with `brain_reserve_pct`), stable prompt prefixes for cache hits, outputs
  validated against JSON schemas in `core/brain/schemas/`, then applied as commands by Core.
  The brain's principal can *propose*; it can never approve. Brain calls are **tool-less
  structured calls** (§31.4): they need the ADR-0021 gate but not P9; until P10 the account is
  chosen by legacy `rotate.elect()` + `quota.reason()`.
- Progress is computed from the task DAG weighted by estimates — never reported by an agent.

## 12. Planning architecture

- Planner (`core/planning/planner.py`) = brain call on a `large` tier model (blast radius: a
  plan error replicates into every task), schema `plan.v1`: tasks with the four-part dispatch
  contract (objective, expected output, allowed action classes/tools, boundaries),
  `depends_on`, `touches[]` globs, `kind`, `capabilities_required`, `min_model_tier`,
  `estimate`, verification per task, approval points, risks, rollback, cost band.
- Validation (deterministic, `dag.py`): acyclic; every `touches` overlap between parallel tasks
  serialised; every task has a verifier or is `human`; action classes known; cost band computed
  from task count × tier × size (bands only).
- Policy pre-evaluation of the whole plan decides `plan_auto_approved` vs `APPROVAL_REQUIRED`
  (state-machines §2) and marks approval points on tasks that will ASK at action time.
- Editing a plan creates a new version; approvals of old versions are SUPERSEDED.
- Replanning receives: previous plan, failing evidence, checkpoints, review verdict; budget 2.
- *As built (P8, p8-design-gate):* the planner is `archeus_call(purpose planner, plan.v1)` run
  by the `archeus-plan` outbox worker; Core's validator is the call's own check, so a plan that
  breaks the contract never leaves the call. The decision on a recorded plan stays the P3 gate's
  over the Policy port, in the same transaction (D4); policy pre-evaluation, approval points and
  the supersession of approvals are P9's (D14); the planner's `large` tier is recorded, enforced
  in P10. Checkpoints join the replan inputs in P12.

## 13. Policy architecture

Status **DECIDED** (ADR-0007).

**Question answered:** *May Archeus perform this exact action, in this exact context, right now?*

**Inputs:** canonical action `{class, target, argv?, diff_hash?, environment?, cost?}`, actor
principal, mission/task/execution, project/workspace, resource, current state (e.g. mission
paused, e-stop armed).

**Action classes** (closed list in `core/domain/actions.py`): `read`, `web`, `write_repo`,
`exec`, `git_commit`, `git_push`, `deploy`, `external_comm`, `destructive`, `spend`,
`personal_data`, `install`, `credential`.

**Evaluation** (`core/policy/engine.py`), pure and deterministic:

```python
def evaluate(action, ctx) -> PolicyDecision:
    if estop_armed():                       return deny("emergency stop armed")
    rules = matching_rules(action, ctx)     # all scopes GLOBAL→USER→WORKSPACE→PROJECT→MISSION→TASK→ACTION
    for r in rules_by_scope_desc(rules):    # most specific first...
        if locked_above(r, rules):          #   ...but a locked rule at a broader scope cannot be loosened
            continue
    decision = strictest(                   # combine: DENY > ASK > ALLOW_WITHIN_BOUNDARY > ALLOW
        effective(rules))                   # effective = most specific non-shadowed rule per class,
                                            # locked broader rules always included
    if decision is ASK and one_shot_allow_matches(action):  return allow(consume=approval)
    if decision is ALLOW_WITHIN_BOUNDARY and not inside(action, boundary): return ask_or_deny(...)
    return record(decision, rules, reason=render(rules))
```

- DENY is always locked. A broader locked ASK cannot be turned into ALLOW by a project rule.
- `unclassified` exec actions (shell pipelines, eval, decoding into a shell) are evaluated as the
  strictest class active for the task.
- **Profiles** are named rule bundles applied at a scope: *Careful* (everything but read/web =
  ASK), *Standard* (read/web ALLOW; write_repo/exec ALLOW_WITHIN_BOUNDARY of the project worktree;
  git_commit on task branches ALLOW; merge to main, push, install, spend > band ASK; deploy,
  external_comm ASK; destructive on prod DENY), *Autonomous* (Standard + merge/push to non-default
  branches ALLOW). Default profile at first run: **Standard**.
- Spec examples as rules: web research ALLOW (GLOBAL); modify project repository
  ALLOW_WITHIN_BOUNDARY (PROJECT, paths = project roots, branches = `archeus/*`); production
  deployment ASK (GLOBAL, `environment: prod`, locked); external communication ASK (GLOBAL);
  destructive production operation DENY (GLOBAL, locked).
- **Enforcement points:** (1) Core before its own actions (merge, push, deploy, notifications to
  third parties); (2) the execution environment (capability removal —
  [execution-architecture.md §2](execution-architecture.md)); (3) the per-tool hook (Claude Code)
  or sandbox (Codex). Harnesses with `enforcement: none` only receive all-ALLOW tasks.
- **Audit:** every ASK/DENY and every mission-scoped ALLOW produces a PolicyDecision; policies
  are versioned and every change is an event; `POST /v1/policies/simulate` answers "what would
  happen if…" without acting.
- *As built (P9, p9-design-gate.md):* `core/policy/` (the pure engine and its rules, profiles
  and predicates) and `core/application/authorization.py` (records, approvals, checks). Rules
  are GLOBAL…TASK; the ACTION level is approvals only. `action_hash` is the identity of the exact
  thing authorised — kind, mission, plan id, version and digest, task, execution, canonical
  items — and never contains the policy version, which every decision and approval records and
  every use re-evaluates (D7). Unknown attributes match only restrictive rules; boundaries are a
  closed predicate vocabulary, deferred at the plan and dispatch stages for what a plan-level
  item cannot carry and strict at the action stage. The hook evaluate route and its caller are
  P11's; the action stage's command exists and is tested.

## 14. Resource Router

[resource-router.md](resource-router.md) (ADR-0005): capability → enforcement → policy →
restrictions → health → allocation (ceiling semantics, stale-usage penalty, budgets when the
window is unknown, brain reserve) → ordering (affinity, preference, priority, tier fit, health,
cost, latency) → persisted, replayable, explainable decision → fallback only as policy allows.
- *As built (P10, p10-design-gate.md):* `core/routing/router.py` is a pure function of
  (requirements, snapshot) over every (harness, account) candidate, eliminating by installed,
  headless, capability, model, enforcement, provider terms, restriction, health and allocation,
  and ordering by affinity, preference, priority, tier fit, closeness to the ceiling and id; cost
  and latency are not keys until an adapter reports them. `core/application/resources.py` builds
  the snapshot, records the decision and routes a task only on a current `covered` P9 dispatch
  decision; an `ask` fallback becomes a `route` approval decided through P9. Own calls route
  through the same function (the P6 election is gone). Usage is read from feeds in memory,
  recorded as UsageSnapshots, and every UsageLedger row names its RouteDecision.

## 15. Execution architecture

[execution-architecture.md](execution-architecture.md): INTENT-before-spawn, process registry
with pid + create_time, boot reconciliation, cooperative pause, stop by verified pid, ASK
mid-execution via hook halt + resume with a one-shot allow, Core-derived checkpoints, worktrees
at node-computed paths, Core-only merge/push, e-stop with and without Core.

## 16. Verification

[execution-architecture.md §8](execution-architecture.md) and
[state-machines.md §6–7](state-machines.md): verifier per artifact kind, GenericVerifier = human
acceptance, verification ERROR ≠ FAILED, review on an independent resource when possible
(`independent=false` recorded otherwise). Only verified + reviewed missions become COMPLETED.

## 17. Automation

Status **DECIDED** (ADR-0020). Model in [domain-model.md §9.4](domain-model.md), lifecycle in
[state-machines.md §8](state-machines.md).

- Triggers: `event` (type + subject pattern + payload predicate, e.g.
  `repository.model_added where project=Payments and path !~ tests/`), `schedule` (cron subset:
  minute hour dom month dow, evaluated in Core's scheduler), `condition` (a query evaluated on a
  schedule, e.g. "any mission blocked > 24 h"), `state` (entity enters a state).
- Pipeline: event → matcher (outbox consumer) → claim run (single transaction) → conditions →
  policy (template action classes under the automation's overlay) → mission from template →
  normal mission loop → verify → update → notify.
- Guards: cause-chain depth cap (escalate), rate limit, suspension after repeated escalation,
  simulation against the last 30 days before enabling.
- First templates (from the implementation plan): document a new model file; update project
  state after a mission completes (built-in, not user-visible); notify on blocked; reroute on
  account limit (built-in router behaviour); refresh architecture on repository change; scheduled
  research briefing; plus migrated legacy loops and auto-memory refresh.

## 18. Event system

[api-and-realtime.md §3](api-and-realtime.md) and [state-machines.md §14](state-machines.md):
events written in the same transaction as state; integer `seq` cursor; typed registry in one
file; consumers with cursors and idempotent effects; retention with 410 resync; events describe
facts, consumers decide meaning.

## 19. Repository understanding

[context-and-knowledge.md §6](context-and-knowledge.md): registration via `repos.find_git_repos`,
cheap HEAD check, deterministic pass (languages, manifests, docs, agent config, import graph via
`connections.build_hierarchy`, commands) with content-hash caches, optional model pass,
inspection diffs, architecture constraints with drift detection and a three-way resolution.

## 20. External source understanding

REFERENCE knowledge items with URL, inspected_at, revision, observations, design area,
confidence, adopted/adapted/rejected/deferred — the format used for this plan's own research in
[../research/external-references.md](../research/external-references.md).

## 21. GUI architecture

[ui-architecture.md](ui-architecture.md): one SPA, one navigation table, surfaces Now / Work /
World / Control + Attention + command bar, canonical inspector with a Why tab, approval contract,
2D graph view, repo UI gates carried over.

## 22. Mobile architecture

PWA of the same SPA over a user-operated HTTPS tunnel (Tailscale Serve recommended), device
pairing with one-time codes, scoped revocable tokens, ntfy push with deep links, step-up PIN for
destructive approvals, bottom-tab adaptation. Status **PROPOSED** (ADR-0010); decided parts:
no native app in V1, no Mac or Apple developer account required.

## 23. TUI architecture

[ui-architecture.md §6](ui-architecture.md): thin CLI in the slice (status, approve, pause,
route why, estop, pair); full TUI on the API later in V1 reusing `term.py` and `render.py`;
glyphs from the design system; legacy TUI until retirement.

## 24. Spatial visualization

[design research §26](../design/ARCHEUS_V1_DESIGN_RESEARCH.md) and
[ui-architecture.md §5](ui-architecture.md): 2D fine-line graph, every visual variable mapped to
a domain fact, energy only for live executions, list equivalent, 3D optional later (ADR-0016).

## 25. Design system

[../design/ARCHEUS_V1_DESIGN_SYSTEM.md](../design/ARCHEUS_V1_DESIGN_SYSTEM.md): quiet
instrument, fixed state colours with glyphs, one signature element (the thread), tokens from one
table for CSS/TS/ANSI, accessibility floors gated (ADR-0017).

## 26. API / realtime

[api-and-realtime.md](api-and-realtime.md): commands/queries, one route table generating docs
and the TS client, idempotency keys, typed errors, SSE ids-only with replay, separate stream
pool, leader-tab stream sharing.

## 27. Security

| Concern | Design |
|---|---|
| Authentication | device tokens (typed `dev_`/`node_`/`hook_`; token prefixes never reuse an entity-id prefix; 256-bit, hashed at rest, `hmac.compare_digest` on bytes); local token in `run/local-token` (POSIX `0600`, Core refuses looser modes; on Windows the
default home inherits the user-profile ACL and a home outside it gets a warning — DPAPI is the
upgrade path); pairing with 2-minute single-use rate-limited codes shown only in a local session |
| Authorization | Principal scopes (observe/control/approve/admin; propose for brain; report/checkpoint/request_approval for executions); route table declares the required scope per route |
| Transport | loopback by default; remote only via HTTPS tunnel; Host/Origin allowlist includes paired hostnames only; fetch-metadata allowlist for browsers; never trust source address; tokens never in query strings |
| Web | strict CSP `script-src 'self'`, no inline handlers; agent output rendered as text or sanitised markdown; approval cards show canonical actions, never model prose alone |
| Policy enforcement | capability removal first (no push credentials in executions, sandbox flags, tool allowlists), fail-closed hook for Archeus executions, Core-only merge/push/deploy/external_comm |
| Credential isolation | accounts are node-bound; Core stores metadata and usage only; API keys at rest via DPAPI (`ctypes`) on Windows, 0600 files on POSIX; env scrubbed per execution (`config.account_env`) |
| Destructive actions | `destructive` class; DENY on prod by default (locked); ASK elsewhere with step-up |
| Approvals | bound to hash(action + policy version + plan version); single-use; expiring; superseded on replan; idempotent decisions |
| Remote access | opt-in; documented threat model: whoever holds an `approve` device can approve anything policy lets be asked; revoke closes streams immediately |
| Event security | events carry scope; SSE filters by device scope; payloads small and secret-free; artifacts referenced by hash, served only with a scoped token |
| E-stop | Core-side (all executions stop, automations disabled, routing refused) and Core-less (STOP sentinel + `archeus estop`) |
| Supply chain | Core stdlib-only; SPA dependencies pinned with lockfile, built in CI, audited (`npm audit` gate); `git clone` of anything uses `proc.remote_url_ok` + `--` (existing rule) |
| Prompt injection | fetched content, meeting notes and agent output are data: never parsed as commands; control verbs only from user principals; brain outputs validated against schemas before any command |

*Amendment 2026-10-15 (P20 slice I, D7; p20-design-gate §12 items 109-111):* the secrets review found that Core stores no API key. `Account` holds a home path and no secret; no credential Archeus issues is an API key; and an account's login, whether an API key or OAuth, stays in the harness's own home, which Archeus does not write. The "API keys at rest via DPAPI" clause of the Credential isolation row and the "DPAPI is the upgrade path" note of the Authentication row therefore describe no stored key. DPAPI is not built. The local token stays under the profile ACL (p3.5b D5), and DPAPI remains an option for it. The plaintext credentials Archeus does keep at rest are `run/local-token` and, under the Qt shell, the page's device token in the persistent QtWebEngine profile (finding I-F2). Their protection and the open findings are in p20-design-gate §12 items 109-111.

*Correction 2026-10-15 (P20 slice I, T-093 review; p20-design-gate §12 item 120) to the amendment above:* Core does keep third-party API keys at rest, transiently. For an execution with an opted-in MCP server, the server's full definition, `env` and `headers` included, is copied into `run/exec/<id>/res/mcp.json` in plaintext; since T-099 it exists only while the execution's process runs and a boot sweep removes what a crash left (the owner's decision of 2026-10-15). DPAPI still does not apply: the CLI reads that file in plaintext. The local token and the Qt page's device token remain the plaintext credentials Archeus itself issues and keeps; "an account's login stays in the harness's own home, which Archeus does not write" holds for Core, while the legacy engine read-modify-writes `settings.json` there, with no credential in it.

*Correction 2026-10-15 (P20 slice I, T-103 review; p20-design-gate §12 item 125) to the correction above:* "since T-099 it exists only while the execution's process runs" holds once T-099 is integrated. In the tree that carries this correction, nothing deletes `res/mcp.json`. The plaintext credentials Archeus itself issues and keeps also include a third: the hook token. It sits in `run/exec/<id>/req/<seq>.req.json`, beside the raw tool input. It is live while its execution runs (its hash is cleared on every end path), and the file is never deleted (finding I-F3).

## 28. Observability

Everything is reconstructable from the event log plus decision records:

| Question | Answered by |
|---|---|
| What happened / what changed | events filtered by subject/time; mission Timeline |
| Why did it happen | PolicyDecision, RouteDecision, context package reasons, plan version, cause_chain |
| What resource was selected | RouteDecision (+ input snapshot for replay) |
| What failed / what was retried | execution exit reasons, attempts, three-strikes records, verification outputs |
| Model usage and cost | UsageLedger (per execution/mission/account/model), UsageSnapshots |
| Context size | context package token totals per level |
| Hand-offs | checkpoints with triggers |
| Automations | AutomationRun rows with skip/escalate reasons |
| What the user needs to do | Attention query |
| What is running now, and waiting on what | `live_work`: live executions and in-flight own calls (ADR-0043) |
| What is consuming each account | account consumption: live consumers, ledger totals, windows with unknown kept unknown (ADR-0043) |

Metrics derived nightly into a `metrics_daily` table (missions completed/failed, median time to
complete, approvals per mission, fallback rate, verification failure rate, cost per mission
band, context tokens per task kind) and shown in Control → About → Health. Diagnostics (Core
crashes, consumer errors) go to `<ARCHEUS_HOME>/logs/core.log` with rotation; the `archeus doctor`
command checks DB integrity, consumer lag, stuck executions, hook installation.

## 29. Migration

[migration-plan.md](migration-plan.md): strangler, subsystem-by-subsystem classification, P0.5
seams, data importers, ownership table, retirement checklist, rollback.

## 30. Testing

[testing-strategy.md](testing-strategy.md): judge-first acceptance suite with a traceability
table over all four acceptance sources, contract tests for adapters, property tests for router
and policy, design gates, mutation verification and floors.

## 31. Implementation phases

Sequencing changes from the source plan (0–24), each justified:

| Change | Why |
|---|---|
| **P0.5 Seams** inserted, deliberately narrow | the reused modules are already UI-free *at import*; the coupling is at call time (the headless runner reaches `gui_api`, whose import runs `_install_bridge()`), plus two process-control gaps and legacy hooks that would fire inside V1 executions. Restructuring retiring code has no V1 value |
| Judge + fake harness + frozen adapter contract **in P1** | migration-kit rule: no judge, no exit condition; everything after P1 is measured against it |
| Security basics (principals, tokens, audit) **in P2** instead of P20 | identity and audit are properties of every row; retrofitting them is a rewrite |
| **P3.5 API + SSE + walking skeleton** added | a disposable end-to-end run (the migration kit's substitute for a bakeoff in redesigns) that makes every later phase visible; skeleton uses the fake harness only |
| **Policy (P9) gates real tool-using execution** | no real agent with tools may run before the policy engine and capability removal exist; enforced in code (the adapter registry refuses real adapters while policy is the P1 stub). Tool-less structured calls are a separate class (§31.4) |
| Brain as structured-output calls (P7), not an MCP server | P7 would otherwise depend on the execution stack (P11); until P10 the account comes from legacy `rotate.elect()` + `quota.reason()` (§31.4) |
| **Provider-terms gate (ADR-0021) moved** from P0 to *immediately before the first real headless model call* | P0.5–P3.5 make no real model call; the architecture supports API-key accounts regardless of the answer |
| P20 = hardening, P21 = observability *views* | the mechanisms exist from P2 (events, decisions); these phases add breaker drills, secrets review, trace UI and metrics |
| **P24 audit and P25 documentation inserted before the release gate, which moves from P24 to P26** (2026-09-28) | P20 hardens each control as it is built; only a system that has substantially landed can be attacked *across* phase boundaries, and only the final architecture can be documented without describing a historical one. See the renumbering note under §31.1 |
| **P25.5 Legacy Context and Memory Migration** inserted before the release gate; the ownership cutover moves there from P22 (2026-09-30, ADR-0045) | the migration must run into a finished, accepted and audited V1 with tooling the P24 audit has attacked; cutover needs a verified migration and the user's approval; V1 cannot be declared complete while it is unverified |

### 31.1 Phase table

Every phase ends at a gate: evidence produced, acceptance met, sign-off = starting the next
phase. Legacy tests stay green in every phase. "Sx passes" in a phase means the judge functions
tagged with that phase pass; "part" means some of the scenario's functions do, per the
per-function tagging rule in [testing-strategy.md §1.1](testing-strategy.md).

**P0 — Archaeology, feasibility and research** · *done*
- Objective: understand the current product and references; decide whether V1 proceeds.
- Deliverables: this document set; ADRs; external references; the readiness review and its
  corrections (Appendix D).
- Gate: user sign-off on this plan (given). The provider-terms question (ADR-0021) is **not** a
  P0 gate any more: it gates the first real headless model call (§31.4).
- Risk: using subscription accounts headlessly in a way the provider does not permit → nothing
  assumes it is permitted; if it is not, the same architecture runs on API-key/provider accounts.

**P0.5 — Seams (legacy edits only; `archeus/` does not exist yet)**
- Depends: P0. Seams (detail and exact contracts in [migration-plan.md §3](migration-plan.md)):
  1. **Headless runner** — new UI-free module `claude_sessions/llmcall.py` holding the process
     core of `gui_api._run_cancellable` (spawn with the prompt on stdin, cancel via an `Event`,
     `proc.kill_tree` on cancel/timeout, capture, on non-zero exit `quota.note_failure` +
     `events.record` + the error text) and the argument builder from `memory._claude_stdin`
     (`HEADLESS_MARK`, `--max-turns`, disallowed write tools, budget args, provider env).
     `_run_cancellable` and `_claude_stdin` become thin wrappers with unchanged behaviour
     (preflight, `_JOBCTX` cancel, foreground progress UI, `last_call_error`, `why_failed`).
  2. **Process control** — additive functions in `proc`: `process_create_time(pid)`,
     `kill_pid_tree(pid, create_time)` (refuses when the create time does not match), and a
     `stdin_path=` parameter on `spawn_detached` (today it forces `stdin=DEVNULL`, and headless
     `claude -p` takes its prompt on stdin).
  3. **Hook environment guard** — `recall_hook`, `worklog_hook`, `memdirty_hook` return
     immediately when `ARCHEUS_EXECUTION_ID` is set; `limit_hook` still calls
     `quota.note_limit` (the shared latch is wanted) but skips `rotate.offer` (which could open a
     successor session for a V1 execution). All other behaviour unchanged when the variable is
     absent.
- Not in P0.5 (moved): usage-snapshot seam → P10 preparation; `build_launch_command`
  extraction → P11 preparation; `cli.py` dispatch → P3.5. **Dropped:** splitting `connections`
  (it is already importable without UI; a split risks the import-by-value bug class) and
  `quota.assess` (`worst_window` reports unknown usage as 0, which is the wrong primitive for
  the router).
- Tests: existing suite green; unit tests per seam; mutation checks (legacy wrappers must route
  through `llmcall`; each hook must skip under the variable and only then).
- Acceptance: importing `claude_sessions.llmcall` and `claude_sessions.proc` in a fresh
  interpreter loads none of `claude_sessions.ui`, `.gui_api`, `.main`, `.gui` (an import-graph
  test asserts it); all four hook scripts behave identically when `ARCHEUS_EXECUTION_ID` is
  absent.

**P1 — Domain model, contracts and the judge**
- Depends: P0.5. New:
  - packaging: `archeus/__init__.py`; `pyproject.toml` `packages` gains `archeus` (and its
    subpackages); `tests/test_packaging.py` updated accordingly.
  - `archeus/core/domain/*` (ids, states table, entities, action classes, events registry).
  - `archeus/infra/paths.py` — the **`ARCHEUS_HOME` resolver**
    ([target-architecture.md §5.1](target-architecture.md)), a function, never an import-time
    constant.
  - `archeus/core/ports.py` — interfaces for Policy, Router, Brain, Verifier, Review and Node,
    plus **stubs**: allow-all policy (`is_stub = True`), fixed-candidate router, scripted brain,
    auto-pass verifier, auto-accept review. The adapter registry **refuses any non-fake adapter
    while the policy implementation is a stub** — the P9 gate as code, not convention.
  - `archeus/harnesses/base.py` — the adapter contract, frozen, including the process I/O
    contract ([execution-architecture.md §3.1](execution-architecture.md)): stdin file, JSONL
    stream file, spawning marker. `archeus/harnesses/fake.py` — the fake harness is a **real
    subprocess** (a Python script driven by a scenario file) so registry, stream-tailing and
    reconciliation paths are exercised from the start.
  - `tests/v1/judge/` — the `CoreClient` contract and every scenario written against it, each
    marked `xfail` with the phase that will make it pass
    ([testing-strategy.md §1.1](testing-strategy.md)); `test_traceability.py`;
    `test_skeleton_vertical_slice.py` (xfail until P3.5); `tests/v1/unit/test_state_tables.py`.
- Tests: invariants, serialisation, state-table ↔ diagram parity, fake-harness subprocess
  scripts, stub guard (registering a real adapter with the stub policy raises).
- Acceptance: every entity of domain-model.md exists as a dataclass with validation and the
  **minimal fields the judge scenarios need** (other fields arrive with the phase that uses
  them); the judge runs and reports every scenario as xfail with a phase tag; the fake harness
  runs as a subprocess against the frozen contract.

**P2 — Persistence, event log, identity basics**
- Depends: P1. New: `infra/db` (connection, writer thread with futures + idempotency, migrations
  `0001_init.sql`, backup), `infra/eventlog` (outbox, consumer cursors/effects, retention),
  `infra/artifacts`, Principal/Device/token tables, audit fields, and the **transactional
  transition primitive** (`Tx.transition`): check `expected_version`, check the edge against the
  P1 state table, assign the state, bump `version`, append `<machine>.state_changed` with a
  required reason — one transaction. It refuses a guarded edge without a matching P3 transition
  proof; it is persistence, not the lifecycle layer.
- Tests: crash-safety (kill between write and consumer), idempotent re-delivery, optimistic
  concurrency conflicts, migration + backup, writer throughput (≥ 500 commands/s on the dev box),
  startup refuses SQLite older than 3.31 and the schema uses neither `RETURNING` nor `STRICT`
  (the dev box has 3.37.2; older Linux builds exist).
- Acceptance: G1 and G4 judge tests pass at the persistence level.
- Risks: SQLite contention → single writer by design; readers `query_only`.

**P3 — State machines**
- Depends: P2. New: the application-level `transition()` built on P2's primitive — guarded
  transition semantics, action semantics, policy interaction and lifecycle orchestration — plus
  guards and all machines of state-machines.md. The P2 primitive stays the only writer of
  `state` and never grows guards, policy or orchestration of its own. Guards that
  consult policy, router or verification (e.g. `plan_auto_approved`) call the P1 ports, so they
  run against the stubs until P9/P10/P13 replace them.
- Tests: every edge allowed, every non-edge rejected (generated), guards pure.
- Acceptance: illegal transitions return 422 with machine/from/to.
- As built: guards in `core/domain/guards.py`, the transition in `core/application/lifecycle.py`,
  mission actions (`advance`, `pause`, `resume`, `cancel`, `request_changes`, `accept`, `fire`)
  in `commands.Missions` (state-machines §2 "Orchestration").
- **P3 proves the lifecycle semantics, not a production lifecycle.** No new tables: the guard
  snapshot is a `facts(tx, row)` seam, and in production it has no active plan, so every guard
  that needs one refuses (fail closed) and a mission cannot pass `all_tasks_done`; tests script
  the snapshot. **Deferred, deliberately open:** which phase persists Plan, Task, Verification
  and success criteria (P3.5's skeleton needs Task at the latest) — until then no real facts.
  *Resolved in P3.5:* the walking skeleton persists all four and `persisted_facts` reads them.
- P2 stays generic: `Tx.transition` gained `proof=` (a generic `states.TransitionProof`,
  checked against the P1 table) and `fields=` (other entity fields in the same row write).
  P2 owns no guard definition and no mission behaviour (state-machines §0, tested by a scan of
  `archeus/infra/`). Mission gained `max_replans` and `held_from`.
- P3 acceptance is carried by the in-process contract tests (`422 invalid_transition` naming
  machine/from/to, `422 guard_failed`); no judge scenario is tagged P3, and none was invented.
- Still deferred: who may fire which trigger (P9; P3 decides legality only), the persisted
  Approval machine (P9), `KnowledgeItem.body` vs the row's `body` (the phase that persists
  knowledge; the collision test stays).

**P3.5 — API, SSE, walking skeleton**
- Depends: P3. New: `api/server.py` (separate request and stream pools), `api/routes.py`,
  `api/sse.py`, `api/auth.py` (Host/Origin allowlist, CSP, **local launch-code bootstrap** —
  [api-and-realtime.md §5.1](api-and-realtime.md)), `cli/main.py` (`core`, `status`), Core
  lifecycle (single-instance lock and discovery file under `ARCHEUS_HOME`), the HTTP binding of
  `CoreClient`, generated API doc + TS client, a minimal **local node** — the Core-hosted
  engine thread, the existing adapter registry and process I/O files, and a boot reconciliation
  sweep over the database (p3.5b-design-gate.md §18.1; the process registry, live stream
  tailing and adoption are P11's, the execution stream route P16's; real adapters, worktrees
  and `archeus estop` arrive in P11), and the minimal SPA (Now + Work lists) with its Node build
  and CI job ([ui-architecture.md §2](ui-architecture.md)).
- Legacy edit: `claude_sessions/cli.py` dispatches the reserved V1 verbs (`core`, `status`,
  `approve`, `pause`, `route`, `estop`, `pair`) to `archeus.cli.main` with a lazy import placed
  **after** the statusline fast path; every existing verb keeps its current route.
- Flow: `CoreClient.create_mission` (a command; no intent parsing, no brain) → stub brain plan →
  stub policy auto-approves → task → fake execution subprocess (JSONL stream) → stub verification
  and review → COMPLETED; every transition observed over SSE and rendered by the SPA.
- Tests: SSE replay with Last-Event-ID, 410 resync, pool isolation (streams cannot starve
  commands), CSP headers, launch-code single use and expiry, generated artefacts fresh, Core
  killed mid-execution → restart → the fake execution is adopted or reconciled.
- Acceptance: **`tests/v1/judge/test_skeleton_vertical_slice.py` passes** (it is *not* S1: S1
  needs the real brain, policy, router, verification and review and stays xfail until P13);
  skeleton demo recorded.
- **As built — P3.5a (the in-process walking skeleton) and P3.5b (the service).** P3.5 was
  split: the vertical slice first, in process; then P3.5b, designed and decided in
  [p3.5b-design-gate.md](p3.5b-design-gate.md), made it reachable from outside the Core
  process (the P3.5b bullet at the end of this entry). The notes below are P3.5a's.
  - Durable work: migration `0002_work.sql` persists **Plan, Task, Execution, Verification,
    Review** (the P1 entities, with minimal fields added: `Mission.success_criteria`,
    `Plan.summary`/`estimated_cost`, `Task.failure_class`, the Execution's harness, pid,
    creation time and end, `Verification.plan_id`/`criterion`, `Review.plan_id`). No new
    entity, no new machine.
  - Commands: `core/application/work.py` (`Work`) — propose a plan and decide it, ready and
    dispatch tasks, record a spawn, an exit, a reconciliation, a task's checks, a mission's
    criteria and a review. Each is one writer transaction; mission moves go through
    `commands.Missions`, every other move through `lifecycle.fire`. `commands.persisted_facts`
    now reads the guard snapshot from these rows (a verification counts only for the plan it
    ran under).
  - Engine: `core/engine.py` runs one mission step by step (stub steps to REASONING → brain
    plan → plan gate → dispatch → fake execution → task checks → mission criteria → review);
    side effects happen between commands, never inside one. It will split into
    `planning.planner`, `execution.manager` and `verification` when those phases arrive.
  - Stubs (`core/ports.py`): `FixedPolicy` (ALLOW/ASK/DENY), `FixedPlanBrain`,
    `ScriptedVerifier`, `ScriptedReview`; the resource seam is the P1 `FixedCandidateRouter`
    through `AdapterRegistry` (a task never names a harness).
  - Policy is consulted through the port, never by actor kind. ASK → APPROVAL_REQUIRED (a
    human `approve`). DENY → `propose_plan` / `dispatch_task` refuse with `PolicyDenied` before
    writing anything: no plan, task, execution or approval, mission state unchanged; `advance`
    never answers a DENY with `plan_needs_approval`. In EXECUTING the existing `unrecoverable`
    edge ends a mission whose policy turned to DENY.
  - `max_replans` = replans allowed after the initial plan; the budget is judged on the plan
    being replaced, before the brain is asked for a new one.
  - Restart: an execution nobody is watching is reconciled — its process killed by pid +
    creation time, the attempt ended ABANDONED (never spawned) or LOST → ENDED_KILLED, and
    the task retried with a new execution. Adoption of a live process is P11's.
  - The judge's `InProcessClient` pumps the engine from `_idle()`; `test_skeleton_vertical_
    slice.py` passes in process. Tests: `tests/v1/integration/test_skeleton.py` (real child
    processes killed at exact points for the restart cases).
  - **Checkpoint decisions** (no state machine was changed for any of them):
    (1) *accepted* — Plan has no declared edges and stays DRAFT: the versioned strategy
    attached to the mission, which owns lifecycle progression; (2) *accepted* — Review
    REJECTED is a review result, not a mission move; the mission stays in REVIEWING until an
    explicit `request_changes` or a human's own accepting review (`work.record_review`, which
    `accept` requires since the third checkpoint), and never completes from a rejection; (3) *fixed* —
    the replan budget was judged on the newly proposed plan (one replan too few); it is now
    judged on the plan in force, so `max_replans` counts replans after the initial plan;
    (4) *fixed* — DENY no longer becomes APPROVAL_REQUIRED (see above); (5) *deferred to P9* —
    a decision taken at automatic plan approval is not bound to an action hash or policy
    version, so a policy that turns to ASK before dispatch is not asked again, and a denial
    leaves no durable PolicyDecision row (only the typed error) — so driving a denied mission
    again repeats its reasoning (the brain is asked again) until P9 persists decisions;
    (6) *deferred to P10* — the
    auto-approve ceiling is the fixed P3.5 fixture `AUTO_APPROVE_CEILING = 'medium'`, not the
    mission's resource preferences.
  - **Lifecycle integrity (second checkpoint), P3 changes made explicit:** `plan_needs_approval`
    is now a guarded edge of the P1 table (`states._GUARDED`, guard in `guards.py`): a newer
    plan, no DENY, something to ask. Both plan-decision guards refuse the plan recorded in the
    new `Mission.decided_plan_version`, so neither `advance` nor a trigger fired by name can
    re-decide the plan a REPLANNING mission is replacing (the same holds for PLANNING after
    `request_changes`). `Missions._fire` is the single path for mission moves; `advance` lost
    its P3.5 DENY special case because the guard now carries that rule.
  - **Adversarial lifecycle review (third checkpoint)** found four direct-call bypasses the
    engine never takes, each proven by a probe and now refused: (1) REVIEWING → COMPLETED by
    `accepted` with no review → `accepted` is a guarded edge (an accepting review of the plan
    in force); (2) `unblock` + `redispatch` from a hold before any plan → EXECUTING with no
    plan → `redispatch` is guarded by `held_from`; (3) `verification_failed` with nothing
    failed → guarded (and `advance` lost the private copy of that condition, so every exit
    it takes is a table guard); (4) `dispatch_task` of a READY task from a superseded plan →
    refused. The three new guards are P3 table changes (`states._GUARDED`, `guards.py`,
    `MissionFacts.review`). Remaining unguarded mission edges are legal by name and lead
    nowhere a guard protects (`approve` only from APPROVAL_REQUIRED, which only a decided plan
    reaches); who may fire them is P9.
  - **P3.5b (the service), as built.** `archeus/api/` (one route table with request and
    response schemas, the `ThreadingHTTPServer` with separate request and stream pools, SSE,
    device-token authentication with coarse route scopes, the Host / fetch-metadata allowlists
    and security headers, in-memory launch codes), `archeus/core/runtime.py` (lock → database →
    local token → engine thread → HTTP → `core.json`, stopped in reverse; one engine, parked per
    mission version, lost races skipped, any other failure exits 3), `archeus/infra/discovery.py`
    (`core.lock`, `core.json`, `local-token`), `archeus/cli/main.py` (`core`, `status`, five
    deferred verbs), `Engine.reconcile_orphans()` (the boot sweep, over the one `_reconcile`),
    the writer's commit notification, `device.state_changed`, the `register_device` /
    `revoke_device` commands, the HTTP judge binding (`tests/v1/judge/http.py`, every scenario
    on both bindings), the SPA in `clients/app/` built into the wheel, and the generated
    `api-reference.md` and `generated.ts` (`tools/gen_api_docs.py`). No real model call; the
    registry, adoption, live tailing, e-stop, pairing, approvals and routing stay in P9–P16.

**P4 — World model and repository inspection**
- Depends: P3.5. New: `world/projects.py`, `world/inspection.py` (reusing `repos`,
  `connections`), `world/drift.py`, `world/digest.py`; architecture constraints.
- Tests: fixture repos (Python, TS, submodule, worktree), drift positive/negative per
  constraint kind, cheap HEAD check.
- The optional model pass of inspection is a tool-less structured call (§31.4): disabled until
  the ADR-0021 gate is passed; the deterministic pass alone must satisfy the acceptance.
- Acceptance: S7, S13 (deterministic part), S14 pass.
  - **P4, as built** (p4-design-gate.md). `archeus/core/world/` (`inspection.py` — HEAD from
    `.git` alone, discovery, the deterministic pass over the reused `connections` graph;
    `drift.py`; `status.py`; `digest.py`; `worker.py`), `archeus/core/application/world.py` (the
    world commands), migration `0003_world.sql` (users, projects, repositories, inspections,
    knowledge items), the four guarded `architecture` edges, seven event types, eight routes, the
    `archeus-world` thread (after the engine; exit 3 on its own failure) and `health.world`, whose
    `pending` also wakes the worker so the judge's idle signal never reports a commit the worker has
    not seen. `CoreClient` gained `create_project` and `declare_constraint` (D1). No model call
    (D2); the model pass moves to P6.

**P5 — Context engine**
- Depends: P4. New: `context/*`, `infra/search/bm25.py` (reusing `recall`).
- Tests: budgeting per level, reasons present for every item, superseded excluded, stale
  labelled, conflicts detected, deterministic ordering.
- Acceptance: G2 passes; context preview endpoint.
  - **P5, as built** (p5-design-gate.md). `archeus/core/context/` (`levels.py` — the levels,
    budget shares, the §2.2 weight table and authority; `assemble.py` — `gather()` from one read
    snapshot, pure `select()`: freshness, relevance, checkable-constraint conflicts, per-level
    budgets), `archeus/infra/search/bm25.py` over the new model-free legacy seam
    `claude_sessions/lexical.py` (moved out of `recall`, which imports it back), migration
    `0004_context.sql` and the immutable `ContextPackage`, recorded with
    `context_package.created` by `Missions.context_ready` — which replaces the engine's
    CONTEXT_GATHERING stub and sets `Mission.context_package_id` — and `GET /v1/context/{id}`,
    `POST /v1/context/preview` (observe, writes nothing). G2 passes on both bindings. Decisions
    (D1–D4 accepted): the formula with lex 1.0, auth 1.0, rec 0.5, stale 0.5 and the other
    terms at 0 until their inputs exist; a row and no rendered artifact until P7; conflicts
    only between checkable constraints, the newer preferred and nothing moved state. No model,
    harness, router or execution is reachable from the context path (import-closure test).

**P6 — Knowledge and learning**
- Depends: P5. New: `knowledge/*` (items, relations, promote, forget, ingest), learning pass
  consumer; meeting import. Decision-candidate extraction from notes is a tool-less structured
  call (§31.4); tests use the scripted brain.
- The inspection model pass (legacy memory building) and lesson extraction are the first real
  tool-less calls, so they are harness-generic from their first line (ADR-0022): the adapter
  `call()`, the pre-router election, native or prompted structured output, Core validation.
  A project's first COMPLETED inspection queues its initial knowledge pass; the project is
  usable from its deterministic assessment (P4) and the pass's failure, or its being gated by
  ADR-0021, never fails the project (the legacy setup job crashed after building memory).
- Tests: supersession chains, corroboration gating, forget dry-run, idempotent import.
- Acceptance: S8, S9 pass; K1–K3 (testing-strategy §6).
  - **P6, as built** (p6-design-gate.md). `archeus/core/calls.py` (`archeus_call`: the
    pre-router election over installed `headless` adapters, the RouteDecision committed before
    the call, the provider-terms gate re-checked immediately before the spawn, Core validation
    with one retry), `core/application/{calls,knowledge}.py`, `core/knowledge/{passes,worker,
    ingest}.py` (three passes — the knowledge pass on a project's first COMPLETED inspection,
    decisions from imported notes, lessons when a mission ends — consumed from the outbox),
    `harnesses/calls.py` (claude_code and pi `call()` on `llmcall.run_headless`, gated),
    `FakeCaller`, migration `0005_knowledge.sql` (relations, meetings, feedback, route decisions,
    usage ledger, provider terms), 13 routes, `archeus terms`. Everything a call produces is
    CANDIDATE with provenance (source, RouteDecision, ContextPackage); a lesson confirms itself
    only when two distinct missions corroborate it. **ADR-0021 stays OPEN**: its mechanism is a
    per-harness ProviderTerms answer only the user gives, `unknown` by default, so P6 ships making
    no real call. S8, K1–K3 pass (K1's router function stays P10); **S9 moved to P7** (D1: its
    judge is driven by intent). Deviations: p6-design-gate §12.

**P7 — Intent, brain, mission engine**
- Depends: P6. New: `application/grammar.py`, `missions/intent.py`, `brain/calls.py` (on the
  P0.5 `llmcall` runner; account from legacy `rotate.elect()` + `quota.reason()` until P10),
  schemas, challenge logic, mission service. **The ADR-0021 gate must be passed before the first
  real brain call**; until then P7 runs on the scripted brain and recorded fixtures.
- Tests: grammar table tests (every control verb, no model call), schema validation failures
  handled (retry once, then ask the user), challenge on conflicting knowledge.
- Acceptance: S15, SP3 pass (scripted brain); S1's intent-to-plan function passes on recorded
  brain responses (S1 as a whole stays xfail until P13).
  - **P7, as built** (p7-design-gate.md). `core/application/grammar.py` (control verbs, no
    model), `core/brain/intent.py` (`intent.v1`, handles, Core's checks and resolution),
    `core/missions/intent.py` (the `archeus-intent` outbox consumer), `core/application/
    conversation.py` (every decision, deterministic, one command), `Missions.understand` (the
    engine's UNDERSTANDING stub replaced), the P5 subject `message`, migration
    `0006_conversation.sql` (conversations, messages, intents with a UNIQUE `message_id`,
    ideas), `idea.created`, `idea.state_changed`, `mission.updated`, five routes and
    `health.intent`. The brain call is P6's `archeus_call` (purpose `brain`), unchanged: any
    `headless` harness, the ADR-0021 gate re-checked before the spawn — so with the real adapters
    P7 makes no real call until the user answers. S1 (first two functions), S9, S13, S15 and SP3
    pass on both bindings on the judge's recorded FakeCaller (D8); S1's stub-satisfied P13
    function lost its marker and a new strict `phase:P13` function keeps the row pending (D3).
    No plan, task, execution, policy or routing decision is made. Deviations:
    p7-design-gate §13.

**P8 — Plan engine**
- Depends: P7. New: `planning/*`.
- Tests: DAG validation, serialisation of overlapping `touches`, versioning, supersession of
  approvals, cost bands.
- Acceptance: plans for all judge scenarios validate; S6 replan path passes with the fake harness.
  - **P8, as built** (p8-design-gate.md). `core/planning/{validate,planner,worker}.py` (Core's
    validator, `plan.v1` with handles and resolution, the `archeus-plan` outbox worker),
    `core/application/planning.py` (`apply`/`hold`/`note`, each one command with the call's end),
    `Work.propose_plan` on the validator and the plan machine, `Missions.challenge`
    (REASONING → BLOCKED), the plan machine's edges (state-machines §2.1), `Entity._FROZEN`
    enforced by the writer, migration `0007_planning.sql` (`round_seq` UNIQUE per mission,
    `supersedes_plan_id`, the state backfill), `plan.state_changed`, two GET routes,
    `health.plan`, the mission view's `plan_id`/`plan_version`/`planning_blocked`, the judge's
    `planner` recordings and `rig.script_harness`. The engine plans only with an injected stub
    brain; the runtime and the judge plan through `archeus_call`, so with the real adapters and
    ADR-0021 unanswered a mission waits in REASONING, `gated`. No plan reaches APPROVED; no task
    moves; no execution starts. S6's P8 function passes (D13); "supersession of approvals"
    moved to P9 (D14). Deviations: p8-design-gate §25.

**P9 — Policy and autonomy**
- Depends: P8. New: `policy/*` (engine, rules, profiles, approvals, simulate), hook evaluate
  endpoint, step-up.
- Tests: precedence/lock property tests, approval replay/expiry/supersede/idempotency,
  unclassified exec, e-stop deny.
- Acceptance: S5, G6 (policy part) pass. **Gate:** real adapters may be enabled after this.
  - **P9, as built** (p9-design-gate.md, D1–D26). `core/policy/{rules,engine,worker}.py`,
    `core/application/authorization.py`, migration `0008_policy.sql` (policy_rules,
    policy_decisions, approvals; at most one live approval per identity), the mission's
    guarded `approve` and the new guarded `REASONING → BLOCKED: plan_denied`, the plan's
    `approved`/`rejected` first fired, five event types, ten routes, the `archeus-policy`
    worker and `health.policy`. The plan gate records what its guard judged and approves the
    plan within policy or asks; a DENY writes no plan, task or approval and the denial itself
    is recorded; approvals end with their version in the same transaction; dispatch
    re-evaluates and asks for the task when nothing covers an ASK. The runtime's policy is the
    real engine (`is_stub = False`) and only the fake harness is registered until P11. S5 (three
    functions and a new one), G6's brain function and a new plan-gate function pass on both
    bindings; S5's single-use and G6's mid-execution deny are P11's (D21). Nothing routes,
    spawns, executes, verifies or reviews. Deviations: p9-design-gate §29.

**P10 — Resource Router**
- Depends: P9. Preparation seam (legacy, additive): a public `usage` helper returning
  `(windows, observed_at, status)` per account from the existing poller state and
  `_extract_windows`, so "unknown" is distinguishable from 0%. New: `routing/*`; UsageSnapshot
  consumer (reusing `usage.fetch_usage`), ledger.
- Tests: property tests (never exceed ceiling at start, DENY never selected, replay equality),
  fake usage feed scenarios.
- The router replaces ADR-0022's pre-router election for subject `archeus_call`: the user's
  harness/model choice becomes a preference (or a constraint when marked required), model
  offers come from each adapter in its own vocabulary, and a call's usage is ledgered against
  its RouteDecision.
- Acceptance: S3, S4 (routing part), S12 pass; K1 re-run through the router.
  - **P10, as built** (p10-design-gate.md, D1–D15). `core/routing/{router,usage}.py`,
    `core/application/resources.py`, migration `0009_resources.sql` (accounts,
    resource_policies, usage_snapshots; decisions gain mission and task, the ledger gains the
    account), the `usage.windows_snapshot` seam, four event types, six routes and the
    `archeus route why` verb. The router is
    pure and every decision replays from its own record; a task reaches it only with a current
    `covered` P9 dispatch decision, checked again inside the routing command; `ask` is a `route`
    approval requested by the dispatch command and decided by a user device through P9; a
    blocked task blocks its mission and a resume routes it again. Own calls replace the P6
    election; provider terms are checked at election and again before the adapter, for both
    subjects. `max_cost_band` in the mission's resources is the plan gate's ceiling (the P9
    deferral). S3, S4's routing functions, S12 and K1 pass on both bindings; S4's mid-run
    crossing is P12's. Nothing spawns beyond the fake harness. Deviations: p10-design-gate §21.

**P11 — Execution orchestrator**
- Depends: P10. Preparation seam (legacy): move `main.build_launch_command` and its helpers
  into a UI-free module re-exported from `main` (today `main` imports the TUI), used by the
  interactive-attach path. New: `execution/manager.py`, `node/*` completed (worktrees, estop,
  real-adapter supervision), `harnesses/claude_code` (headless + policy hook + pressure),
  `harnesses/codex`; the real policy implementation replaces the stub, which unlocks real
  adapters in the registry.
- Tests: contract tests on recorded streams; reconciliation with real child processes (a Python
  stub CLI); PID-reuse safety; cooperative pause; stop; e-stop without Core.
- User sessions (modes `interactive_attached`, `manual`) launch and resume through their own
  harness's adapter from what their Session recorded (ADR-0023); a pi adapter covers `call()`
  and user sessions (its tool-using execution stays deferred, `enforcement: none`).
- Acceptance: S1 and S5 pass against the **real** Claude Code adapter in the opt-in contract
  suite; G5, G7 pass; R1 (testing-strategy §6).
- Risks: CLI flag drift → adapters pin tested versions and report `MISCONFIGURED` on mismatch.
  - **P11, as built** (p11-design-gate.md, D1–D31). An `ExecutionManager` on its own thread owns
    every process from spawn to end; the engine only dispatches and admits. `node/local.py` is
    the node contract (process registry, kill by pid plus creation time, control flags, the
    e-stop sentinel, the per-execution hook mailbox, worktrees); `harnesses/hook.py` is the
    PreToolUse hook the fake agent and Claude Code both run, failing closed; every tool call is
    canonicalised (`core/execution/canonical.py`) and judged by P9's action stage, with branch,
    host and workdir checked at every request. An execution is bound to its exact plan, digest,
    task and dispatch decision at every spawn, resume and hook request; a resume asks P9 and
    P10 again. Restart adopts a live process by identity or reconciles it; a vanished process is
    never success. Six routes, `archeus pause` and `archeus estop`. G1, G5, G6, S5 and G7's
    Claude Code function pass on both bindings; the real-adapter S1/S5 run is opt-in. **Moved:**
    R1 and user sessions to P12 (D29); the Codex adapter to P20 (D30); the pi adapter and the
    `build_launch_command` seam with them, since both serve user sessions. No migration.
    Deviations: p11-design-gate §28. Defect correction (2026-09-29, §28 note 11): an existing
    task branch no longer makes every attempt fail, and a workspace that cannot be made is a
    charged `stop_reason='workspace'` (a D9 change), so it can no longer retry forever.

**P12 — Session and context continuity**
- Depends: P11. New: `execution/checkpoint.py`, `execution/handoff.py`.
- Session hand-off (ADR-0023) beside checkpoint hand-off: a user's session to any installed
  `interactive` harness, the source Session unchanged, a new Session with
  `handoff_from_session_id`, a `session.handed_off` event; the artifact is the checkpoint
  inside a mission and transcript-derived outside one.
- Tests: pressure from recorded usage, PreCompact backstop, account-change hand-off creates a new
  session, mission state unchanged.
- Acceptance: S2, S4 (hand-off part) pass; H1 (testing-strategy §6).
  - **P12, as built** (p12-design-gate.md, D1–D21). A Session is a durable provider conversation
    (headless, interactive_attached, manual; OPEN / CLOSED / LOST), bound to one harness and
    account, with a fixed workspace and project and a mission link; hand-off and interruption are
    not states. Every end of an execution that ran derives one Checkpoint in the transaction of
    the end; pressure (the PreCompact hook as backstop), a provider limit, a ceiling crossing or
    the user hands a running execution off, and the continuation is created through P9 and P10 in
    the same transaction, the task never leaving RUNNING. A user's session resumes on its own
    harness's recorded model and effort (R1) and is handed off as a new linked session carrying a
    Core-rendered artifact — current mission state, or the source's text turns when it continues
    no mission — never the source's provider state (H1). Resume reads current durable state: a
    brief of what changed since the session's own cursor (P4's digest, scoped) and a P5 package
    rebuilt when stale. Duplicate requests are idempotent by request id; a restarted Core opens no
    terminal. Ten routes, `archeus sessions / resume / handoff`, `build_launch_command` in a
    UI-free module. S2, S4's hand-off, C1–C14, H1 and R1 pass on both bindings; `retry` is not
    built (D17). `.archeus/injected-context.md` is legacy. Closing P12 fixed a P11 race (a
    process's stream offset read after its spawn skipped its first output) and moved the Windows
    CI test databases to D:, where the P2 floor holds unchanged. Deviations: p12-design-gate §31.

**P13 — Verification and review**
- Depends: P12. New: `verification/*`, integration (merge-back) machine.
- Tests: verifier ERROR vs FAILED, human acceptance path, independent flag, merge conflict →
  BLOCKED + follow-up task.
- Acceptance: S6 passes end-to-end; S1 completes only after verification + review.
  - **P13, as built** (p13-design-gate.md, D1–D22). A process that exits 0 is evidence, never
    success: the verification worker (`archeus-verify`) runs the commands P4's inspection found
    in the task's workspace, stores their output as artifacts, and records a Verification bound
    to the task, the plan in force, the execution whose end moved the task to VERIFYING and the
    revision it checked; every command re-derives that lineage and refuses a mismatch, and no
    route writes evidence. FAILED retries or fails the task, ERROR is retried once and then the
    mission waits for you with the reason, and nothing deterministic to run waits for your
    acceptance. A worktree task's result is committed, and exactly the verified SHA is merged
    into the mission branch `archeus/<mission>` (a conflict blocks the mission; you abandon or
    resolve it); later tasks fork from that branch, and the mission's criteria are verified
    there, counted only at the head Core recorded. An independent review (an own call routed
    away from the executing accounts, or your own) completes the mission. Six routes,
    `archeus verify` and `archeus decide`. S6, S1, V01–V15 and M01–M06 pass; 16/16 mutations
    killed. The mission branch is not merged into your working branch and nothing is pushed
    (D14). Deviations: p13-design-gate §33.

**P14 — Event bus and automation**
- Depends: P13. New: `automation/*`, templates, simulation.
- Tests: loop guard, claim-and-advance under concurrent ticks, schedule parsing, suspension.
- Acceptance: S10, S10b pass.
  - **P14, as built** (p14-design-gate.md, D1–D17). State plus same-transaction events, never
    event-sourced: an event is a fact, the tables stay the authority. The `automation` outbox
    consumer (`archeus-automation`) delivers at least once, in commit order, and runs ONE writer
    command per matching event that claims a run per automation (`UNIQUE (automation, event)`),
    decides it (stale, depth, rate limit, e-stop, an execution-caused event) and, only when every
    guard passes, inserts a Mission in CREATED with `origin: automation` — whose plan, dispatch,
    route, execution, verification and review are P8–P13's, unchanged. Causal depth follows the
    mission lineage and escalates at 3; three escalations or rate-limited runs in an hour suspend
    the automation; a failing reaction is held, retried and quarantined after 3 attempts. The
    world worker now emits `repository.model_added`. Six routes and `archeus automation`; an
    explanation of every run from rows. E01–E25, S10, S10b pass; 21/21 mutations killed.
    Deferred: schedule and condition triggers, `run-now`, built-in templates (D14). Deviations:
    p14-design-gate §22.

**P15 — Presence, pairing, remote, mobile**
- Depends: P14 (and P3.5). New: pairing routes, scope enforcement for *paired* devices (local
  credentials' route scopes, revocation and token-in-query rejection are P3.5b's), remote host
  allowlist, ntfy notifier, PWA manifest + service worker (offline shell only), mobile layouts.
- Tests: pairing expiry/rate limits, a paired device's revoked stream closes, PWA install on
  Android/iOS (manual checklist), ntfy payload contains no secrets.
- Acceptance: S11, S14 (cross-device) pass.
  - **P15, as built** (p15-design-gate.md, D1–D21). P15 controls access to the service and
    delivers notice of change; it decides, routes, executes, verifies and reacts to nothing. The
    `Device` entity is the **client registration** (one credentialed installation), with Core's
    own `origin` (`local`/`paired`), `client_type`, a user `host_label` and a step-up `pin_hash`;
    physical devices are not entities. **Pairing**: local admin start (`archeus pair`) → 128-bit,
    120 s, single-use code in the URL fragment → public redemption that mints the token on the
    HTTP thread (only its hash, and only the PIN's pbkdf2 record, enter the command); scopes fixed
    at the start; a failure breaker burns every live code; paired credentials expire in 180 days.
    **Remote**: `--remote-host` (exact DNS names, `https` origin); local-only routes check Host as
    well as peer, because a tunnel forwards from loopback; local credentials are honoured on the
    loopback Host only. **Step-up**: P9's guard reads `origin`, not the declared platform, and a
    paired client's proof is its PIN; 5 wrong in a row revoke it. **Presence** is in-memory
    (`connected`/`recent`/`absent`/`revoked`), traced only as `device.stream_opened/closed` on
    0↔1 transitions, and read by nothing in `archeus/core`. **Realtime/resync**: SSE only, with
    `?project=`/`?type=` narrowing, `X-Archeus-Seq` on every authenticated GET and the
    `GET /v1/sync` anchor; delivery to clients is best-effort, correctness is re-query. **Offline**:
    only the digest ack is replayable; a queued live-only command is `409 queued_intent_refused`.
    Pause/resume expose P7's `expected_version`. Four routes, `archeus pair` / `devices`. P01–P32
    and R1–R5 pass, S11/S14/G6 green; 23/23 mutations killed. Deferred to P16: pairing and device
    screens, QR, PWA manifest and service worker, mobile layouts; ntfy to P20 or Q3 (D20).
    Deviations: p15-design-gate §22.

**P16 — GUI information architecture**
- Depends: P15. New: full SPA surfaces, tokens pipeline, design gates, Qt shell attach.
- Tests: E2E per surface, contrast, keyframes, dead-space/overflow audit, accessibility checks
  (axe-core in Playwright), floors.
- Acceptance: G3 (GUI part); Apple-skill five-lens review passes with no Critical findings.
- Design gate (before implementation) must carry an **External Reference Evaluation** with an
  ADOPT/ADAPT/REJECT table (Ship Notes included) and a **Motion & Interaction System** section:
  [../research/external-references.md R7](../research/external-references.md).
- Design gate must also carry a **Graph Capability & Graph Interaction System** section
  (inventory of existing graph modules with ADOPT/ADAPT/PRESERVE-BEHIND-UI/DEFER/REJECT
  dispositions, ontology mapping, provenance/event/selection chains, a11y, mobile, performance):
  [ui-architecture.md §5.1](ui-architecture.md). Implementation is not approved until it names
  which existing graph work is preserved and in what role.
  - **P16, as built** (p16-design-gate.md, D1–D20). The IA is ADR-0014's, re-derived from the
    P4–P15 ontology: Now · Work · World · Control, Attention and the command bar as layers, one
    inspector per object kind (the mission's: Outcome · Plan · Now · Evidence · Why · Timeline ·
    Relations), sessions and clients under Control. One token table and one presentation table
    (every state of every machine in `states.py`, with its glyph, label and the triggers a button
    may be offered for) generate the CSS and TypeScript (`tools/gen_ui.py`). The client holds no
    logic: one cache keyed by read path, invalidated by stream frames (ids only), one connection
    machine with per-view freshness (current · stale · reconnecting · unavailable), no optimistic
    state, no offline queue, commands keyed per user action. Backend seams, all reads or
    transport: `/v1/attention`, `/v1/missions/{id}/timeline`, `/v1/executions/{id}/stream`
    (redacted, through `adapter.inspect`), `/sw.js` and `/manifest.webmanifest` (the offline
    shell never caches `/v1/`), and a launch code whose grant its minter chooses within its own
    scopes (D2, the user's decision; `archeus core --open` asks for every scope). The graph is a
    capability: 35 existing capabilities inventoried with dispositions, the Relations tab and the
    automation causal chain render authoritative edges only, the spatial view stays P18's. Ship
    Notes Components (c1b70d0, MIT) was inspected as a motion reference; patterns only, no code.
    Motion is transform/opacity, once, never while reduced, no loop. Pairing screen with a local
    QR, device list with presence, revocation, the redeem flow, PWA manifest and service worker,
    phone/tablet/desktop layouts. G3's GUI function passes; 29/29 P16 mutations killed. Deferred
    (seams S1–S10): per-mission threads, plan edit, chat `approve`/`reject`, confirming a mission
    under `careful`, `/v1/now`, an offline snapshot, the Qt shell attach and the legacy "Open V1"
    link (P19), `/v1/world/graph` (P18). Deviations: p16-design-gate §30.

**P17 — TUI**
- Depends: P16 (shares nav table and presentation table). New: `cli/tui/*`.
- Tests: scripted keys per screen; monochrome rendering; parity with nav table.
- Acceptance: G3 (TUI part).
  - **P17, as built** (p17-design-gate.md, A1–A9, R1–R7). `archeus tui [--open KIND/ID] [--once]
    [--light]`: a client of a running Core on the local token only; it never starts Core, and
    bare `archeus` stays the legacy TUI until P22. Every P16 destination, Control section,
    inspector tab and command, by keyboard, minus the QR (a text code) and motion. One
    navigation authority: the nav, presentation, trigger and invalidation tables are JSON beside
    `tokens.json`, generated by `tools/gen_ui.py` into the TypeScript the SPA already imported
    and into `archeus/cli/tui/_tables.py` (A1); the SPA's pure presentation logic has a thin
    Python twin held to it by one shared case file run by `node --test` and pytest (A2); a
    stdlib HTTP + SSE transport keeps Core's refusals whole (A3). One sanitiser for every Core
    string (terminal output is an injection boundary); monochrome and ASCII forms of every
    state; widths 60–200 and resize. Commands are disabled with Core's own scope reason (R2);
    decisions are confirmed in prose (R5). No route, schema, migration or event type. G3's TUI
    function passes (`TuiDriver` reads the rendered frame); 28/28 P17 mutations killed. A8 fixed
    a P11 defect in its own commit (a task whose workspace could not be made retried forever):
    `stop_reason='workspace'` is charged, and a leftover task branch is recreated at its base
    only when that loses nothing. Deviations: p17-design-gate §19–§20.

**P18 — Spatial visualization**
- Depends: P16. New: `clients/app/src/graph/*`, `/v1/world/graph`.
- Tests: encoding table ↔ renderer parity test; keyboard traversal; 1,000-node budget; reduced
  motion.
- Acceptance: drill world → project → mission → execution; list equivalent.
  - **P18, as built** (p18-design-gate.md, A1–A17, I1–I13). Two `observe` GET routes, read-only
    and bounded: `/v1/world/graph?focus=<kind>:<id>&depth=1|2&limit=` (a neighbourhood of the
    columns and `Relation` rows Core records, each edge held by the row that holds its field;
    the world level is every project collapsed with counts, never a child row) and
    `/v1/repositories/{id}/graph` (the stored inspection payload, focused, with stale / not
    inspected / payload missing said). No migration, state or event type; the graph writes
    nothing, infers nothing and routes nothing — a route decision shows its recorded selection
    facts only. The SPA view (`clients/app/src/graph/`) is a mode of World and of every
    Relations tab: Canvas 2D, no dependency, the legacy renderer's mechanisms ported (lifting,
    expand/collapse, focus + context, search that expands ancestors, 250-node dot LOD), a seeded
    layout run once per focus with positions kept, the client's one `requestAnimationFrame`
    loop that parks, keyboard traversal with Enter to the canonical inspector, an accessible
    mirror from the same read, and the Relations list below 600 px. One edge vocabulary
    (`EDGE_WORDS` in `relations.ts`) for the list and the graph. After the pre-push audit: pin,
    frame-time degrade, a cached static layer under the pulses, focus back to the canvas, grey
    superseded plans, a tested pulse rule (gate §22.1); then the approved behaviours a final
    consistency pass found missing — world counts, route facts on focus, hover and focus labels,
    search centring, "no path", Esc, touch pinch/double-tap/44 px targets (§22.2.1). 65/65 P18
    mutations killed. Manual evidence owed: 60 fps (A10), Windows Terminal/conhost (P17), a
    physical touch device (A12).
    Deviations: p18-design-gate §22.

**P19 — Client unification**
- Depends: P16–P18. Work: remove any logic that crept into clients; generated client everywhere.
- Carried from P18 (p18-design-gate A1, V2): until P19 there are three edge implementations —
  Core's `graph.py` (the graph routes), the SPA's `relations.ts` and the TUI's `present.py`,
  held equal by `parity.json` and a route test. P19 moves the Relations tab and the TUI onto
  `/v1/world/graph?focus=<object>&depth=1`, deletes the two client edge mappers and carries
  their cases to the route's tests; `EDGE_WORDS` stays the client's vocabulary.
- Inherited from P16 (p16-design-gate §3.3, seams recorded there with P19 as owner; named here
  2026-09-30, ownership unchanged): **S1** per-mission conversation threads, **S2** plan edit,
  **S3** the chat verbs `approve`/`reject` bound to a displayed card's `action_hash`, **S4**
  mission confirmation before `start` under `careful`, **S6** offline snapshot, **S7** the Qt
  shell attach (the desktop deployment mode) with the legacy "Open V1" link.
- *Carried from P19.5 (rulebook §46.2, 2026-10-03):* the mission Now tab (it is S1's surface;
  A-05 thread travel extends to it), T2's changed rule on the Relations list and the TUI once
  they read `/v1/world/graph`, and Pause all in the tray with S7. *Decided 2026-10-03 (the
  user; rulebook §46.3):* R13, P19.5's exit review, runs after P19 has built and integrated
  these three, never against a surface missing them.
- *Decided 2026-09-30 (ADR-0042, ADR-0044;
  [ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md](ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md) Part H):*
  conversational resource directives for accounts and harnesses (grammar `use`/`don't use` and
  `intent.v1.resource_directive`; mission-scoped narrowing and preference applied, widening and
  standing changes confirmed from a user device); the `route_explanation` card on `why`; the
  application theme and contrast preference in Control → Appearance (System by default, per client;
  the Qt shell attach keeps a persistent QtWebEngine profile for it).
- Test: the implementation plan's unification scenario (create on desktop → observe on mobile →
  approve on mobile → execute on PC → review on desktop → inspect on TUI).
- Acceptance: G3 fully passes.
  - **P19, as built** (p19-design-gate.md, B1–B13; §13). What was built:
    - one edge implementation on `/v1/world/graph`;
    - a generated client per language (`generated.ts`, `archeus/cli/_api.py`);
    - S1–S4, S6 and S7, the ADR-0042 verbs, directives and explanation card, and
      Control → Appearance;
    - the three carried P19.5 behaviours: the mission Now tab, T2 on the Relations list and
      the TUI, and Pause all in the tray.

    The unification scenario runs in a real browser and the TUI over one Core
    (`tests/v1/e2e/test_unification.py`), and G3 passes. 137/137 P19 mutations were killed.
    Two manual checks are still owed: the Qt shell on a real Windows display, and the offline
    cold start on a real phone. R13 has not run. Deviations: p19-design-gate §12.

**P19.5 — Visual language and operational presence** — *APPROVED by the user 2026-09-30
(ADR-0030); in progress.* Slices that need nothing from P19 (tokens, primitives, the motion
registry, the graph's visual language) land in order now; the forms that P19 moves onto
`/v1/world/graph` (the Relations list and the TUI) wait for P19. Rulebook:
[../design/ARCHEUS_V1_VISUAL_ARCHITECTURE_RECONCILIATION.md](../design/ARCHEUS_V1_VISUAL_ARCHITECTURE_RECONCILIATION.md);
decisions ADR-0024…0029.
- Depends: P19 (unified clients; Relations/TUI on `/v1/world/graph`).
- Core slice first (ADR-0006 verbs through P9): Pause all and a readable emergency-stop state
  (P11 rules); set mission priority, read by routing/scheduling (P10 rules). Nothing else in Core.
  *Decided 2026-09-30 (ADR-0042):* the grammar verbs for these same commands —
  `pause all`, `resume all`, `reprioritise` — land with them; no other Core work.
  *Built (Core slice, the user's decisions of 2026-10-01):* Pause all pauses only EXECUTING
  missions, by their own `pause` edge, as one recorded PauseBatch (no new state or edge; the
  e-stop stays what guarantees nothing starts); Resume all resumes exactly the newest batch's
  missions still paused by it; `POST /v1/missions/pause-all` / `resume-all` /
  `{id}/reprioritize` take the per-mission pause's `control` scope, no P9 stage; priority
  (default 0, higher first) orders only the engine pass, never routing; `armed` is on Health and
  `/v1/status`; the three grammar verbs answer without a model call. The client slices wait for
  their own ordering decision. *Ordered 2026-10-02:* R10 → R9 → R11 → R12 → R13. *Built (R10a,
  client Pause all / Resume all):* on the strip and Work, with the minimal contract support it
  needed and nothing more — `/v1/status` `resumable`, the mission ids Resume all would resume now,
  from the one helper (`commands.resumable`) the command itself runs, and `priority` /
  `pause_batch_id` declared on the Mission schema as Core already returned them; no route, state,
  event or semantics changed. *Decided 2026-10-03 (the user; rulebook §46.1):* D-14 — reprioritise
  is an absolute "Priority N" over the existing command, drag and Alt+↑/↓ a recorded deviation
  waiting for a later Core reorder verb, no ordering-scope question resolved; D-8 — a toast only
  for work that ran ≥ 10 s and finished off screen; D-9 — pins are a Pinned group at the top of
  Work, at every width; D-7 — the §43 Resources form is P19.5's, over the existing route (P22 keeps
  the rest of ADR-0041's fields); D-11 — the Ideas stepper is read-only (no idea-transition
  command is added); D-12 — the palette is upgraded with search cache-only, server search owned by
  P21. No new Core verb or route comes with any of them. Order unchanged: R10b → R9 → R11 → R12 →
  R13, with the P18 `origin_ref` graph defect fixed before R13.
  *Disposed 2026-10-03 (rulebook §46.2):* A-08 attention arrival is built in P19.5; the
  activity chip waits for a Core record of an execution's current action (P21); thread tints
  go to P22 with the tint migration; the mission Now tab goes to P19 (S1); row insert/remove is
  an exception, not built in V1; Q-A5's replacement shortcuts stay the user's decision, due
  before P26; design system §13's Pause all wording now states what was built. Whether R13
  runs before or after P19 is the user's call.
  *Decided 2026-10-03 (the user; rulebook §46.3):* R13 does not run yet. The order is P19 →
  the mission Now tab, the changed-row marker on the Relations list and the TUI, and Pause all
  in the tray, implemented and integrated → R13; P19.5 is not exited until R13 has run, and
  those three are not P19.5 implementation failures. Q-A5 is resolved for P19.5: Archeus
  replaces the browser-owned Ctrl+1, Ctrl+2, Ctrl+3 and Ctrl+J bindings with Alt+1, Alt+2,
  Alt+3 and Alt+J respectively (application shortcuts that must not interfere with
  browser-reserved combinations; no Ctrl+Shift substitutes), verified against the supported
  browser/OS matrix before P26.
  *R13 follow-up, 2026-10-04 (p19-design-gate §12 items 105–110):* S-1, S-2 and S-3 (rulebook
  §46.4) and Q-A5's Alt keys are built (no Alt+digit on Linux, Alt+J everywhere; Alt alone, by
  the physical key, never in a text field: the user, 2026-10-04); R13-15's document amendments
  and R13-16's acceptances are recorded. Still due before P26: R13-03 to R13-13, the Q-A5 check
  on a real Mac and on Linux, and the supported browser/OS matrix, which no document defines.
  P19.5 is not exited: the manual checks and the user's sign-off are outstanding.
  *P19.5 closure, 2026-10-04 (p19-design-gate §12 items 111–113; subject to the user's
  sign-off):* the ADR-0029 §3 frozen-clock captures, testing-strategy §7's "text equivalents"
  row and the framebuffer focus/edge probes move from this phase's "Tests" line to **P23**. The
  live-map keys are kept, Ctrl/⌘+K is kept, ⌘+, is no longer bound, and the browser/OS matrix
  is testing-strategy §7.1.
  *The user's checks, 2026-10-05 (p19-design-gate §12 item 114):* M1 and M2 pass on real
  hardware, M2 after `4604b74` (behind a tunnel, Core down is a 502 and is now offline); M3
  moves to P23; the move of D and E to P23 is approved; the §34 design sign-off is given. Every
  exit condition is met, and P19.5 is exited when the user records the exit sign-off.
  *Exited 2026-10-05 (the user's exit sign-off, recorded at `59281ac`).* P20 opens with
  [p20-design-gate.md](p20-design-gate.md).
- Client work: tokens (focus ≠ attention, red reserved, depth/transparency tokens); primitives;
  graph edge semantics, legend, impact view, hull/depth/cored nodes, static project cage; the
  thread (T1 from `Message.links`, T2 on every list, T3 spatial) and tints; activity halo,
  execution pulse on rows, travelling marker, activity chips; the mark, orbit and favicon; the
  operations strip; Now as the operational surface (≤ 7 blocks, state sentence, live map);
  Work (pins, context menus, reprioritise, Pause all), inspector (resizable, noun title,
  Details disclosure), Knowledge (context preview, forget with dry run), Ideas stepper,
  Resources form (existing route), command palette; the surface state matrix; plain-language
  and id hygiene.
- Amends P18 A8 (ADR-0030, recorded in p18-design-gate §23).
- Tests: testing-strategy §7 (idle invariant, motion registry, caps, no replay, reduced motion,
  text equivalents, confidence styles, focus ≠ attention, framebuffer probes, frozen-clock
  captures), every gate mutation-verified; existing V1 suite green.
- Acceptance: rulebook §34 manual visual acceptance on the real app via the developer launcher,
  before/after captures, and an independent adversarial design review against the rulebook.

**P20 — Security and trust hardening**
- Depends: **P19.5, explicitly finished** (§31.3 chain; the user's sequencing of 2026-10-03: no P20
  implementation, scaffolding, contracts or tests before then). Work: breaker drills, e-stop drills, secrets review (DPAPI path), threat-model
  review of remote access, dependency audit, fuzzing of the command API and hook canonicaliser.
- *Carried from P19.5 (p19-design-gate §12 items 112 and 114; the user, 2026-10-05):* item 83's
  e-stop without Core, with **F7** (the window's Pause all and Control → About's Emergency stop
  show no confirmation) and **F8** (Control → About offers Emergency stop and Re-arm whatever
  Core's state, without naming it); **F4** with item 86 (a double reload hits the per-device
  stream cap for about 20 s); **F6** (the command bar has no touch exit).
- *Added 2026-10-02, decided 2026-10-03 (external research; register and backlog in
  [ARCHEUS_V2_ASSISTANT_LAYER.md](ARCHEUS_V2_ASSISTANT_LAYER.md) §4–§5):*
  - **What an execution loads from its settings sources** (ADR-0049, DECIDED; XR-1).
    - The user, project and local sources are excluded by default, with an explicit, recorded
      opt-in, and an inventory of what loaded is always recorded.
    - If narrowing a source breaks the login, that source falls back to recorded-only, and the
      fallback is shown.
    - The deny path uses exit code 2.
    - P20 builds it (PV-10) and observes it on one real execution per source rule (PV-19, which
      needs ADR-0021). Archeus's legacy hooks already stand down (P0.5 guard).
  - **Execution isolation** (ADR-0051, DECIDED; XR-13). P20 builds **no** Archeus-owned OS
    sandbox. It specifies and tests the application-level and harness-provided boundary:
    - credential removal;
    - the worktree as workdir;
    - the fail-closed hook on Core down, timeout, an unreadable answer and a crash;
    - ADR-0049's flags and inventory;
    - network-denied tasks routed only to `sandbox` harnesses;
    - the sentinel and the registry kill.

    It keeps that boundary named apart from an OS sandbox. An Archeus-owned sandbox is PV-20,
    required before V2-A5.
  - **Tool removal** (ADR-0052, DECIDED; XR-14, §33 Q22). The Claude Code adapter derives
    `--tools` in allow-form from the task's action classes, and passes `--disallowedTools
    "mcp__*"` except for MCP servers opted in under ADR-0049. It never passes `--allowedTools`,
    which pre-approves. Unmapped built-in tools are excluded by default. This closes the
    execution-architecture §2 / ADR-0007 tool layer that p11 §18 never built (PV-22).
  - **Threat model** (ADR-0051 §3). It names the OS-level confinement Claude Code executions lack
    on Windows, plus the future microphone, screen capture and desktop input injection (ADR-0050
    §11). Nothing is built for those in V1.
  - **Acceptance additions to G6:** the exclusion, inventory, fallback and exit-code-2 deny tests
    (ADR-0049); the boundary tests above (ADR-0051 §2); and ADR-0052's argv, mapping-completeness,
    CLI-drift and mutation tests, plus the observed run (gated by ADR-0021).
- *Decided 2026-10-05 (p20-design-gate §4.1):* notifications (rulebook Q-B5, R15) move out of
  P20 to **P21** (D8); the Codex adapter and G7's Codex row move to **P23** (D9; no Codex
  installation or real stream exists, and no artificial evidence is made); no PIN before the
  e-stop, re-arm from a paired device takes the PIN step-up (D10); the observed run (PV-19,
  ADR-0052 §7) stays owed until ADR-0021 is resolved, and P20 is "ready except for the observed
  run" until then (D15).
- Acceptance: G6 fully passes; no High findings open.

**P21 — Observability views**
- Depends: P20. New: trace view per mission, metrics_daily, Health page, `archeus doctor`.
- Orchestration foundations (ADR-0031, ADR-0033, ADR-0034; added 2026-09-30): `Execution`
  records `model_revision` and `served_model` with its level (REQUESTED / ROUTED / SERVED /
  BILLED); a decision's `input_snapshot` records the harness version and catalogue row versions,
  and its record carries `task_family` and a (so far empty) `capability_snapshot`; the Artifact
  producer record and `artifact.recorded` (already assigned by ADR-0030 §4). No routing behaviour
  changes.
- *Decided 2026-09-30 (ADR-0043, ADR-0041 §5 —
  [ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md](ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md)):*
  `live_work` (executions in live states and own calls in flight) as a `live` section of
  `/v1/status`; account consumption (live consumers, ledger totals, windows with unknown shown as
  unknown) and the effective resource policy in `/v1/accounts`; the `status` verb answering from
  them. No Agent entity.
- *Decided 2026-10-01 (ADR-0047, decision D-26 — DECIDED; built in the P21 D-26 slice, see
  ADR-0047 "As built"):* context capacity as a governed
  execution resource on P12's existing pressure hand-off — every `pressure` recorded with its
  basis (window and its source, the usage offset) and a derived quality (reported / estimated /
  unavailable / stale; unknown is never 0); `live_work` items carry `context`; the hand-off reason
  names its basis; a PreCompact reading is *signalled*, never a usage report; a pressure
  continuation whose recorded end state shows no progress over its chain ends `ENDED_HANDOFF`
  charged and takes the ordinary retry and replan path as `context_insufficient`, instead of
  handing off again; a chain that keeps progressing has no count cap and is bounded by its
  resources. No threshold changes (p12 D20), no compaction by Archeus, no routing behaviour
  changes. Gates CX-1…CX-18 (testing-strategy §10).
- *Carried from P19.5 (rulebook §46.2, 2026-10-03):* the activity chip (rulebook A-17). It
  first needs a Core record of an execution's current action, which neither `Execution` nor
  ADR-0043's `live_work` holds. Server-side search for the command bar (D-12) is also P21's.
- *Moved from P20, 2026-10-05 (p20-design-gate D8):* notifications — the OS notification for
  approval required and e-stop while the window is hidden, and the mobile push record and
  transport (rulebook Q-B5, R15; p15 D20). P21's design gate decides the push transport or
  records its deferral.
- Acceptance: every question in §28 answerable from the UI.
- *Amended 2026-10-19 (the owner; p21-design-gate D0 DECIDED):* asked "P21 overlap (D0): the plan says P21 "Depends: P20". Amend it so named P21 slices can be BUILT while P20's G/K are still open?", the owner
  answered "Allow named safe slices (Recommended)", choosing, verbatim, "Amendment: P21 slices that touch no isolation, boundary, credential or auth code (notifications, metrics_daily, trace view, search, doctor, provenance records) may be built now; every P20 security gate (G6, no High open, slice G) stays required; P21 cannot be declared complete before P20 is. Each slice still needs its own approved decisions." "Depends: P20" above stands for P21's
  completion; the named slices (notifications, `metrics_daily`, the trace view, search, `archeus
  doctor`, provenance records) may be built before it.

**P22 — Legacy capabilities into Core and the migration tooling** *(the migration itself is
P25.5; renamed 2026-10-01 from "Legacy migration", ownership unchanged)*
- Depends: P21. New: `legacy/importers.py`, onboarding import flow, ownership cutover *(moved
  to P25.5 on 2026-09-30: cutover follows a verified migration and the user's approval)*.
- *Added 2026-09-30 (the user's directive; design ADR-0045, DECIDED 2026-10-01 —
  [legacy-context-migration.md](legacy-context-migration.md)):* the migration tooling, built
  here with the importer and audited in P24 — `archeus migrate inventory | snapshot | dry-run |
  diff | import | verify | report | rollback | export-legacy`; read-only extraction into an
  immutable content-addressed snapshot; verbatim source records under every derived row;
  provenance, conflict relations, run records and reports; and the **legacy marker seam** (legacy
  writers and account hooks stand down only for a project carrying `.archeus/v1-cutover.json`,
  ADR-0045 §12, ADR-0046). Runs here only against fixture legacy homes and copies; the real
  migration is P25.5's. *Decided 2026-10-01 (ADR-0045, ADR-0046).*
- Orchestration foundations (ADR-0031; added 2026-09-30): the model catalogue moves into Core —
  the legacy `models.py` / pi / provider-proxy catalogue reads become a Core command writing
  `Model`/`ModelOffer` with provenance and TTL, the routing-status machine (CATALOGUED /
  EVALUATING / APPROVED / RETIRED) in `states.py` and state-machines.md, the `catalog.*` and
  `model.state_changed` events, and the read route `/v1/models`; the models offered today are
  imported APPROVED (`source_kind: import`) so no current route changes silently, and routed
  offers name exact ids where known. Legacy `MODEL_PROFILES` is never migrated as evidence (at
  most REFERENCE history, excluded from every evidence query).
- *Decided 2026-09-30 (ADR-0041, ADR-0042 —
  [ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md](ARCHEUS_V1_CONVERSATIONAL_ORCHESTRATION.md) H3):*
  `limits` by subject and tier, project default resource preferences, and the Resources UI for
  every ADR-0041 field (the consumption classes and budgets themselves land earlier, in AP-1 —
  §31.2); a route preview per plan task shown on the plan approval card; model and
  location directive kinds (ADR-0042) once the catalogue exists.
- *Decided 2026-10-03 (XR-12; ADR-0037 "Amended"):* the descriptor work does **not** add the
  `browser` capability word. It adds `fs_read` and the other ADR-0037 §2 facts. `browser`, its
  policy action class and its boundary are designed together in the browser capability ADR before
  V2-A4. Policy has no `browser` action class, and `web` is ALLOW by default
  (`archeus/core/policy/rules.py:22,36`).
- *Carried from P19.5 (rulebook §46.2, 2026-10-03):* thread tints. The curated list of legacy
  palette accents passing 3:1 and ΔE ≥ 30 from every state colour comes with R17's tint
  migration, along with its contrast + ΔE gate; choosing a tint sits in Control → Appearance
  (ADR-0044).
- Tests: fixture legacy homes (multi-account, codex, pi), idempotency, counts.
- Acceptance: G8 passes; retirement checklist (migration-plan §6) evaluated.

**P23 — Acceptance program**
- Depends: P22. Run the whole judge + E2E + contract (real harness) + manual mobile checklist on
  Windows (primary), macOS, Linux.
- Carried from P19.5's closure (p19-design-gate §12 item 111): the ADR-0029 §3 frozen-clock
  capture matrix; the text-equivalent gate over every registry animation; framebuffer focus
  and edge-style probes; the browser/OS matrix rows not verified in V1 (testing-strategy §7.1),
  including Q-A5 and ⌘/Ctrl shortcuts on real macOS and Linux (M3, moved here by the user on
  2026-10-05), and Android.
- *Moved from P20, 2026-10-05 (p20-design-gate D9; p11 D30):* the Codex adapter and its recorded
  stream (G7's Codex row), built only against a real Codex installation; it returns to an
  earlier phase only if one becomes available and the user reconsiders ownership.
- Acceptance: all traceability rows green.

> **Renumbering note (2026-09-28).** Until this date **P24 meant "V1 release gate"**. The
> release gate is now **P26**; P24 and P25 are new phases inserted before it. P0–P23 keep their
> numbers and meaning. A reference to "P24" or "release gate" written before 2026-09-28 (commit
> messages, design gates, handoff notes) means today's **P26**. The source implementation plan's
> "Phase 24" (the G rows' origin in [testing-strategy.md §2](testing-strategy.md)) is also the
> release gate, i.e. P26 here.

**P24 — Whole-application security audit and hardening**
- Depends: P23. Not a rerun of P20. P20 builds and hardens each security control; P24 runs
  after the rest of V1 has landed and attacks the resulting system on the assumption that
  **individual phase boundaries may contain mistakes, and tries to cross them**.
- Design gate (before any audit work) inspects the actual application and classifies every
  category below as **applicable / not applicable / already covered / requires new testing /
  requires remediation**, with the evidence for each classification. Nothing is assumed to
  apply or not to apply.
  - Identity and access: authentication; authorization; privilege escalation; project and user
    isolation; stale authorization; session security; session handoff; credential revocation.
  - Boundaries of work: repository access; filesystem access; command/process execution;
    worktree boundaries; tool execution; model/harness boundaries; account/resource boundaries;
    plugin boundaries; verification/review boundaries.
  - Control bypass: policy bypass; approval bypass; execution-control bypass.
  - Remote and clients: remote access; client/device security; pairing; mobile/remote-client
    security; deployment and security-header configuration where applicable.
  - Interfaces: API security; realtime/WebSocket/SSE security; event security; event
    forgery/replay; automation security; automation escalation; graph/API data leakage.
  - Data: secrets; credentials; logs; configuration; cross-project data leakage; cross-user
    data leakage.
  - Supply chain: package/build integrity; dependency vulnerabilities; supply-chain risks.
  - Vulnerability classes: injection; XSS/CSRF where applicable; SSRF where applicable; path
    traversal; command injection; replay attacks; race conditions; TOCTOU where applicable.
- **Cross-phase security is the centre of P24.** The audit attacks the seams between P4 world,
  P5 context, P6 knowledge, P7 intent/mission, P8 plans, P9 policy/authorization, P10 routing,
  P11 execution, P12 sessions/continuity, P13 verification/review, P14 events/automation, P15
  presence/pairing/remote/mobile, P16 UI/client architecture and every later phase, looking
  for vulnerabilities created by interactions between subsystems that are each correct alone.
  Questions it must answer with evidence, at minimum: can a remote client bypass P9; can an
  automation create privileged work; can stale session state bypass current authorization;
  can an event cause work outside its project; can a graph/API endpoint expose data outside
  the caller's scope; can model/harness selection bypass policy; can execution controls be
  invoked without the right authorization; can a forged event create an automation run; can a
  stale approval authorize a changed action; can verification be forged or bypassed; can a
  client reconnect with revoked credentials; can a legacy compatibility path bypass the new
  controls.
- Carried from P18 (p18-design-gate A15, §4.1 item 4, §22.1 D4): an `observe` credential
  reads every project's graph (no project isolation in V1's model), and a graph response's
  cost is bounded by the size of the neighbourhoods it reads — one query per node inside one
  read snapshot — not by the 1,000-node cap. Audit both: information leakage and aggregation
  (does a neighbourhood reveal more than the lists together), and the cost of a large
  neighbourhood as a denial-of-service vector.
- Test strategy, where each is justified by the design gate's classification: static
  analysis; dependency audit; secret scanning; configuration audit; API security testing;
  authentication, authorization and privilege-boundary testing; replay testing;
  race/concurrency testing; fuzzing; malformed-input testing; adversarial event and
  automation testing; client/pairing and remote-access testing; package/supply-chain
  inspection; **manual architectural review**. A vulnerability scanner is one input, not the
  audit.
- Findings: every finding carries **ID, affected component, affected phase boundary,
  severity, exploitability, impact, evidence, remediation, regression test, status**.
  Severity uses the scale this plan already uses (Critical / High / Medium / Low, as in §34
  and Appendix A); no new scoring system. Every remediated finding lands with a regression
  test that fails when the fix is reverted (mutation-verified, testing-strategy's rule).
- Exceptions: a Critical or High finding may stay open only as a **documented accepted-risk
  exception** in the report — reason, compensating control, owner, expiry — signed off by the
  user. There is no other route past P26 for one.
- Deliverable: the **final security audit report** (category classification, cross-phase
  results, findings register, exceptions).
- Acceptance: every category classified with evidence; every cross-phase question answered;
  no Critical or High finding open outside a signed exception; report committed.

**P25 — Documentation, website and discoverability**
- Depends: P24 (the documentation must describe the audited system, including its security
  model and any accepted exceptions). Runs after the architecture and implementation are
  substantially complete.
- Rule: document the **actual final V1 architecture**, not the historical one because older
  documents exist. Every capability is labelled **implemented / experimental / deferred /
  planned / deprecated / legacy**.
- Scope: README; architecture documentation; developer documentation; user documentation;
  API documentation; CLI documentation; website (`www/`); SEO; GEO; AEO; structured
  metadata; documentation and terminology consistency; links; accessibility; website
  performance.
- README: orients and routes, it is not the specification. It explains what Archeus is, the
  problem it solves, the core concepts (missions, tasks, plans, world, knowledge, context),
  architecture, model × harness selection, policy/authorization, resource/account routing,
  execution, sessions/continuity, verification/review, events/automation,
  presence/pairing/remote/mobile, graph capabilities, security, installation, quick start,
  development, testing, documentation, project status and roadmap, each at orientation depth
  with a link to the detailed document.
- Documentation audit over the whole set for: obsolete architecture; stale terminology;
  contradictory descriptions; stale diagrams; stale API examples; missing architecture
  boundaries; missing onboarding, troubleshooting, deployment or security information; broken
  links; stale generated documentation; incorrect CLI examples; inconsistent naming;
  undocumented limitations; incorrect implementation/status claims. Target: Archeus is
  understandable without reading the repository.
- Website: a product explanation, not a prettier README. Evaluate whether it communicates
  what Archeus is and why it exists, how it works, the major concepts, missions/tasks/plans,
  model × harness intelligence, policy and authorization, execution, verification,
  continuity, automation, graph capabilities, remote/mobile, security, developer experience,
  documentation and repository access. It uses the P16 design language, not a separate visual
  system, and represents the graph accurately: **not every Archeus operation is graph-based**.
- SEO (technical and semantic, where applicable): titles; meta descriptions; canonical URLs;
  robots.txt; sitemap; structured data; headings; semantic HTML; crawlability; indexability;
  internal linking; URL structure; duplicate content; image metadata; Open Graph and social
  metadata; page performance; accessibility; documentation discoverability. No keyword
  stuffing.
- AEO: authoritative, explicitly worded pages or sections answering — what Archeus is; how it
  works; what a mission is; mission vs task vs plan; how models and harnesses are selected;
  how authorization works; how work is executed; how verification works; how session
  continuity works; what the graph is; how automation works; how remote access works; how
  Archeus differs from a conventional coding agent. Factual definitions, no FAQ padding.
- GEO: one canonical information hierarchy — website → documentation → README →
  architecture documentation → repository/source — with no contradictory descriptions of
  Archeus. Audit canonical terminology, project identity, authoritative architecture pages,
  consistent descriptions, version/status information, structured metadata, documentation
  relationships, citations where appropriate, machine-readable information where useful. The
  goal is accurate machine understanding, not manipulation.
- Discoverability: SEO/GEO/AEO are one concern with distinct technical requirements. The
  design gate records what is optimized, the evidence behind each change, what stays
  intentionally unchanged, and which items are technical SEO, documentation structure,
  semantic/entity clarity, answer-oriented content and generative discoverability. No claims
  about ranking or guaranteed search performance.
- Acceptance: the consistency check passes across README, website, architecture docs, API
  docs, CLI docs, developer docs, generated docs, examples and release notes — one concept,
  one meaning, everywhere; documentation and website builds, link checks and the existing
  site gates are green.

**P25.5 — Legacy Context and Memory Migration** — *added 2026-09-30 at the user's direction (a
hard requirement for declaring V1 migrated); design ADR-0045 and ADR-0046, DECIDED 2026-10-01;
[legacy-context-migration.md](legacy-context-migration.md).* A controlled migration and
verification phase, not a feature phase.
- Depends: P22 (tooling), P23 (acceptance of the target), P24 (audit of the tooling), P25
  (the runbook). Identifier: the plan's convention for an inserted phase (P0.5, P3.5, P19.5).
- Invariants: **existing project safety** — V1 development ≠ migration ≠ project cutover; no
  project ever has to migrate to keep working, and each stays on the legacy system until its own
  approved cutover (target-architecture §2 principle 9); the legacy source is read only; no
  project-owned file is written, moved, renamed, reformatted or annotated outside ADR-0046's named
  capabilities; cutover is **per project**, with no global mode; nothing runs as a side effect of
  an update, restart or schedule.
- Work, in order (the per-project sequence of legacy-context-migration.md §25.1): preservation inventory; project baseline manifests; dry run on a scratch
  database and its report; the real import (source records, then derived rows); dual-read
  verification against the legacy app; rollback drill; the project compatibility gate; the user's
  review of every unresolved item; then, for the projects the user chooses and only when the
  user approves each, the per-project cutover with its opt-ins and a rollback window of at least
  90 days that only the user closes.
- Gates (testing-strategy §9, MG-1…MG-19): 100% of source records accounted for and classified;
  0 silent losses; 0 unexplained conflicts; 100% provenance; deterministic re-run; rollback
  demonstrated; migrated memory readable by V1; legacy source recoverable; every project-file
  difference attributed.
- Acceptance: the gates pass on the fixture legacy homes (including a four-project coexistence
  fixture); a full dry run of the user's environment passes; the sequence up to cutover passes on
  at least one real project the user chooses. **No cutover is required**, and the legacy app does
  not retire here (legacy-context-migration.md §24.6, §24.10).

**P26 — V1 release gate** — §34. Release authorization, not an implementation phase: it
verifies the whole V1 state after P24 and P25 against an evidence checklist and a list of
blockers, and reviews architecture consistency. (Was P24 before 2026-09-28.)

### 31.2 Minimal V1 slice (what "V1 exists" requires)

Core + SQLite/outbox/SSE · structured-output brain · mission/plan/task · policy + approvals +
fail-closed hook · router with ≥ 2 Claude accounts (ceiling, affinity, fallback modes) · Claude
Code + fake adapters · checkpoint hand-off · CodeVerifier + human acceptance · bounded replan ·
repository re-inspection with drift · file-import knowledge (meetings) · lessons with
supersession · event + schedule automations with loop guard · since-you-left digest · SPA with
Now/Work/World/Control/Attention as lists · PWA over Tailscale Serve · ntfy · thin CLI.
**V1 release additionally requires** the Codex adapter (provider neutrality proven with a second
real harness) and the full TUI.

**Evidence-driven orchestration (ADR-0031…0035) is V1.x-O**, after V1: capability evidence and
the `CAPABILITY` knowledge type (O1), evidence annotation/ordering/exclusion rules and bounded
escalation (O2), declared step outputs, artifact inputs and critic reviews (O3), provider-proxy
adapters and the data-class provider rule (O4), skills as routable capabilities (O5). V1 builds
only the provenance and catalogue foundations in P21/P22.

**Account protection before multi-account routing (ADR-0041, decided 2026-09-30).** Slice
**AP-1** — consumption classes (`normal` / `last_resort` / `explicit_only`, partitioned before any
ordering key) and budgets enforced whenever set — is a standalone Core slice that must land before
any harness's ADR-0021 `rotation` answer is `permitted`: until then the router uses only the
priority-1 subscription of a harness (`archeus/core/routing/router.py:198-206`), so no second
account can be consumed. Invariant: no router consumes a user-protected account merely because it
is eligible. Recommended right after the C-22 defect slice; it neither needs nor changes P19.5.
*Finding 2026-10-01:* "no second account can be consumed" holds for subscriptions only — API-key
and proxy accounts are outside the rotation rule, and Claude Code's unregistered own-call account
uses legacy `rotate.elect()` when rotation is permitted; the proposed extension of the edge and of
AP-1's scope is decision D-25 (ADR-0041, "Why AP-1 first"). *Resolved 2026-10-01 (ADR-0048):*
AP-1 removes every election outside the router, gives each real account one key, declares usage
measures in the adapter capabilities with budgets failing closed on unknown usage, counts own
calls in flight toward `concurrency`, and governs V1 Core only — the legacy app keeps its own
rotation and own calls until each project's P25.5 cutover and, account-wide, until retirement.
Its exact scope and gates are ADR-0048 §5 and §8. *Built* in the AP-1 slice (ADR-0048 "As
built"); `rotation` stays unpermitted until the user's ADR-0021 answer.

**Deferred past V1:** remote execution nodes, pi/generic-CLI adapters, 3D spatial mode, Web
Push, FTS5, vector search, EMA reinforcement and contradiction edges, Archeus-as-MCP-server,
multi-user workspaces, WebAuthn step-up, the **voice** modality (it will feed the same
conversation, intent and command pipeline — ADR-0042 §7 — never a second one). Voice, desktop
presence and browser/desktop capabilities are sequenced as the post-V1 assistant layer **V2-A0…A5**
(§31.5).

### 31.3 Dependency graph

```mermaid
flowchart LR
    P0 --> P05[P0.5] --> P1 --> P2 --> P3 --> P35[P3.5]
    P35 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9 --> P10 --> P11 --> P12 --> P13 --> P14
    P14 --> P15 --> P16 --> P17
    P16 --> P18
    P17 --> P19
    P18 --> P19 --> P195[P19.5] --> P20 --> P21 --> P22 --> P23 --> P24 --> P25 --> P255[P25.5] --> P26
```

P19.5 was approved on 2026-09-30 (ADR-0030). Outside the chain: the C-22 defect slice and
**AP-1 → ADR-0021 `rotation: permitted`** (ADR-0041; rotation stays unpermitted until AP-1 lands).

P4–P6 and P16's static parts can overlap once P3.5 is in; the table above is the dependency
order, not a staffing plan.

After P26: V1.x-O1…O5 (orchestration reconciliation §29) and the assistant layer V2-A0…A5
(§31.5). V2-A0 is a benchmark with no product code and can run at any time.

### 31.4 Model-call classes and the provider-terms gate

| Class | What it is | Allowed from | Gate | Account before P10 | Controls |
|---|---|---|---|---|---|
| **Fake / scripted** | fake harness subprocess, scripted brain, stub verifier/review | P1 | none — unrestricted for architecture and acceptance testing | n/a | never spawns a real CLI (the test guard in `conftest.py` still blocks real `claude`) |
| **Tool-less structured call** | one headless call on **any harness declaring `headless`** (ADR-0022), with a JSON schema: brain, planner, inspection model pass, knowledge and lesson extraction, generation, decision extraction, review judge | the phase that needs it (P6, P7) | **ADR-0021 must be passed first** | ADR-0022's pre-router election (the user's choice if installed and `headless`, else Claude Code if installed, else the first installed `headless` harness; for Claude Code the account is legacy `rotate.elect()` + `quota.reason()`); recorded as a pre-router RouteDecision | only through the adapter's `call()` on the P0.5 `llmcall` runner: read-only in the harness's own flags (Claude Code: `--disallowedTools Write,Edit,NotebookEdit,Bash`; pi: `--tools read,grep,find,ls`), ephemeral (no user-visible session: `HEADLESS_MARK` / `--no-session`), `--max-turns` and budget args where the harness has them, quota latch on failure, and Core-side schema validation whether the schema was asked natively or in the prompt |
| **Tool-using agent execution** | a harness running a task with tools in a workdir | **P11, after P9** | ADR-0021 **and** the real policy engine (the adapter registry refuses real adapters while policy is the stub) | router (P10) | capability removal, policy hook/sandbox, approvals |

Rules:
- P0.5–P3.5 make no real model call and proceed without the provider-terms gate.
- Nothing assumes subscription-account automation is permitted. If ADR-0021 concludes the
  intended subscription workflow is not allowed, the architecture stays as it is and the
  accounts used for both real classes are API-key/provider accounts; subscription accounts
  remain available for the user's own interactive and manual sessions.
- The adapter-registry check ("refuses real adapters while policy is the stub") is a
  **lifecycle safety gate, not a security or trust boundary**. It fails closed: only the
  `FakeHarness` class itself is admitted, a policy counts as real only when it declares
  `is_stub = False` exactly, and the check runs at registration and on every lookup. But
  `is_stub` is a declaration by code in this repository, so the gate stops a phase from wiring
  up a real adapter early by mistake; it cannot stop code that lies. Whether an action is
  allowed is decided by the P9 Policy engine, with capability removal
  ([execution-architecture.md §2](execution-architecture.md)) as the primary enforcement.
- That gate is about **tool-using execution**: it refuses a real adapter's `start()` while
  policy is the stub. A real adapter's `call()` (ADR-0022) is admitted once ADR-0021 is
  passed, because a tool-less structured call is read-only and ephemeral by construction and
  is the class P6 and P7 need before P9.
- The user's harness and model for Archeus's own calls (legacy `headless_harness`,
  `headless_harness_model`) is a preference for subject `archeus_call`, imported at migration
  (migration-plan §4) and read by the pre-router election until P10 and by the router after.

### 31.5 Post-V1 assistant layer (V2-A) — *added 2026-10-02, decided architecture 2026-10-03; phases unscheduled*

**The governing principle** is **ADR-0050 (DECIDED 2026-10-03).** A future Jarvis-style
assistant is clients and device components over the existing conversations, missions, routing,
knowledge, approvals, policy, resources and execution model. It never adds a second router,
memory, approval path, agent loop or mission system. Speech engines are device components, not
routed models, and voice activation is push-to-talk only.

**Where the detail lives:** [ARCHEUS_V2_ASSISTANT_LAYER.md](ARCHEUS_V2_ASSISTANT_LAYER.md),
the authoritative home of:
- the register (XR-1…XR-14);
- the backlog (PV-1…PV-22);
- each phase's prerequisites, decisions, security boundary, acceptance and evidence (§2);
- the research designs (§3);
- the reconciliation and the external lessons;
- the do-not-forget index.

If this table and that document's §2 differ, that document wins. The evidence is
[../research/2026-10-external-research.md](../research/2026-10-external-research.md).

**Nothing here is V1, and nothing here is authorised to start.**
- **A0** is research only: dated reports, no product code. It may run at any time.
- **A production phase is ready only when four things hold:**
  1. its decisions are DECIDED;
  2. its prerequisites have reported;
  3. its threat-model entry exists;
  4. the user has given an explicit go-ahead.

  That code could be written is not readiness.

**Two independent tracks.**
- The speech track: A0 → A1, A2 → A3.
- The capability track: A4, A5. It depends on ADR-0037 and ADR-0051, not on voice.

| Phase | Kind | Contents | Backlog | Decisions first | Depends on |
|---|---|---|---|---|---|
| **V2-A0a** STT/VAD benchmark | research | engines, latency, accuracy, resources, offline/online, streaming and partials, punctuation, interruption, licences, Windows integration | PV-1 | — | — |
| **V2-A0b** TTS survey | research | latency, quality, interruption and cancellation, streaming, offline/online, resources, Windows engines, licences | PV-18 | — | — |
| **V2-A0c** shell probe | research | QtWebEngine microphone permission, WASM VAD under a test CSP, tray, global hotkey, packaging; does not commit to Qt | PV-16 | — | — |
| **V2-A1** voice input | production | push-to-talk, VAD, endpointing, local STT; transcript as a user `Message` with modality and engine provenance | PV-2, PV-3 | XR-4, XR-7, XR-9 | P26; A0a (A0c for option B) |
| **V2-A2** voice output, interruption | production | client TTS of what Core returned; sentence chunking; interruption that is not a stop verb | PV-4, PV-11 | XR-8, XR-9 | A0b (A1 only for a spoken barge-in) |
| **V2-A3a** tray and hotkey | production | the mark's state in the tray; push-to-talk hotkey | PV-5 | — | A0c (A1 for the hotkey) |
| **V2-A3b** spoken Attention | production | Attention items spoken, opt-in | PV-15 | — | A2 |
| **V2-A4** browser capability | production | the browser capability ADR (word + action class + boundary); CDP primitives, isolated profile, request-level filter | PV-7, PV-14 | XR-2, XR-9 | ADR-0037 implemented (P22) |
| **V2-A5** desktop capability | production | the desktop capability ADR; UI Automation reads before SendInput writes; PowerShell only under policy | PV-6, PV-14 | XR-6, XR-9 | ADR-0037; PV-20 (ADR-0051 §5) |

**Deferred beyond these phases:** a wake word (PV-21; needs an amendment of ADR-0050 §2).

**What this research adds to V1 is only:**
- ADR-0049, ADR-0051 and ADR-0052 in P20, after P19.5;
- `browser` omitted from P22.

Everything else is excluded from V1 by
[ARCHEUS_V2_ASSISTANT_LAYER.md](ARCHEUS_V2_ASSISTANT_LAYER.md) §9.

## 32. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Provider terms do not allow headless automated use / multi-subscription rotation | unknown | high | gate before the first real headless model call (ADR-0021, §31.4); nothing assumes permission; API-key/provider accounts supported unchanged; router is provider-neutral |
| Harness CLI flags or stream formats change | high | medium | adapter contract tests on recorded streams; version pinning; `MISCONFIGURED` state |
| Hook bypass inside agent shells | medium | high | capability removal is primary; Core-only push/deploy; unclassified exec = strictest |
| stdlib HTTP server limits (HTTP/1.1, threads) | medium | medium | separate SSE pool, leader-tab stream, single user by design; revisit only if measured |
| Brain cost and latency | medium | medium | deterministic grammar for control, brain reserve, small/mid tiers for classification, prompt-cache-friendly prefixes |
| Scope size (27 phases, P0–P26) | high | high | minimal slice first; each phase gated; walking skeleton early |
| Two apps during the strangler period confuse users | medium | medium | V1 opened from the legacy app as a preview; one owner per artifact |
| Remote access misconfiguration exposes Core | low | high | HTTPS tunnel only, tokens required even on loopback, host allowlist, pairing only from a local session |
| Knowledge rot / stale context | medium | medium | validity windows, supersession, drift, staleness labels, forget |
| Windows specifics (no SIGSTOP, PID reuse, console windows) | high | medium | cooperative pause, create_time checks, `CREATE_NO_WINDOW` for headless runs |

## 33. Open questions

| # | Question | Status | Owner | Needed by |
|---|---|---|---|---|
| Q1 | Provider terms for automated headless use of subscription accounts and rotation across several subscriptions | OPEN (ADR-0021) | user | before the first real headless model call (P4 optional model pass, P6 extraction or P7 brain, whichever comes first) |
| Q2 | Remote access via Tailscale Serve as the documented default | PROPOSED (ADR-0010) | user | P15 |
| Q3 | ntfy as the default push channel (vs a native wrapper later) | PROPOSED | user | P15 |
| Q4 | SPA libraries (TanStack Query, React Router) | DECIDED: neither (p16-design-gate D8) | engineering | P16 |
| Q5 | Exact hex values of the design tokens | DECIDED (p16-design-gate §15.1, D11; contrast-gated) | design review | P16 |
| Q6 | Voice channel in V1? | DEFERRED (p16-design-gate D14) | user | after V1 |
| Q7 | Legacy worlds as a "Classic" appearance? | DECIDED: no (p16-design-gate D12, ADR-0017) | user | P16 |
| Q8 | UI languages at launch | DECIDED: English (p16-design-gate D13, reversible) | user | P16 |
| Q9 | Import-all vs choose-projects onboarding | OPEN (research D5) | user | P22 |
| Q10 | Remote execution nodes timing | DEFERRED | user | after V1 |
| Q11 | Web Push via optional extra | DEFERRED | engineering | after V1 |
| Q12 | Vector search / FTS5 | DEFERRED | engineering | when retrieval quality is measured insufficient |
| Q13 | Archeus as an MCP server for other harnesses | DEFERRED | engineering | after V1 |
| Q14 | Multi-user workspaces | DEFERRED | user | after V1 |
| Q15 | Must an execution exclude, record or accept what the settings sources it runs under (account home, project, local) load: hooks, plugins, skills, MCP servers, permissions, CLAUDE.md? With which deny form? (XR-1) | DECIDED 2026-10-03 (ADR-0049: exclude by default, opt-in, always record; exit code 2) | user | built in P20 |
| Q16 | Approve the assistant-layer principle: voice and desktop presence as clients and modalities, never a second loop (XR-11) | DECIDED 2026-10-03 (ADR-0050, amendments folded in; push-to-talk) | user | — |
| Q17 | Where speech becomes text, and its privacy rule; in-browser VAD needs `'wasm-unsafe-eval'` in the CSP (XR-4) | DEFERRED | user | after V1, after the STT benchmark (PV-1) |
| Q18 | A desktop-control capability word and policy action class (XR-6); what declaring `browser` requires (XR-2) | DEFERRED | user | with ADR-0037 (P22) for XR-2; after V1 for XR-6 |
| Q19 | Telemetry off and verified as a precondition for adopting any third-party component (XR-9) | OPEN (answered: uniform gate (a), r59:43 item 5) | user | before any adoption |
| Q20 | Does ADR-0037's `browser` word ship in P22 before XR-2 defines its policy: inert, with an action class, or deferred to V2-A4? (XR-12) | DECIDED 2026-10-03: deferred to V2-A4 (ADR-0037 "Amended") | user | — |
| Q21 | Does P20 include an OS-level filesystem and network sandbox for executions? (XR-13) | DECIDED 2026-10-03: no; P20 tests the application and harness boundary (ADR-0051); OS sandbox is PV-20 | user | — |
| Q22 | Does P20 build the Claude Code tool allowlists execution-architecture §2 specifies (unbuilt per p11 §18), record the hook as the sole tool gate, or leave it to P24? (XR-14; brief: [XR-14_TOOL_ALLOWLIST_BRIEF.md](XR-14_TOOL_ALLOWLIST_BRIEF.md)) | DECIDED 2026-10-03: build removal (`--tools` allow-form, `mcp__*` deny, never `--allowedTools`; unmapped excluded) — ADR-0052 | user | built in P20, after P19.5 |

Research-origin questions (Q15–Q22) are registered in full, with options, trade-offs and evidence, as
XR-1…XR-14 in [ARCHEUS_V2_ASSISTANT_LAYER.md](ARCHEUS_V2_ASSISTANT_LAYER.md) §4.

## 34. Definition of done

**Architecture phase (this deliverable) is done when** (implementation plan's list): domain
objects, relationships, state machines, event contracts, mission/plan/task/execution contracts,
context contract, policy contract, routing contract, harness adapter contract, persistence
boundaries, presence/realtime contract, UI IA derived from the above, external research
recorded, decisions documented with reasons — each is linked from the table at the top.

**V1 release gate (P26; P24 before 2026-09-28):**

*Capability criteria* (unchanged):
- [ ] Mission state durable and independent of any session (G1)
- [ ] Mission lifecycle reliable across restarts, pauses, hand-offs (S2, G1)
- [ ] Context selection works, explainable and provenance-aware (G2)
- [ ] Policies enforced deterministically; approvals single-use and bound to actions (S5, G6)
- [ ] Routing deterministic and explainable; priority and allocation respected (S3, S4, S12)
- [ ] Harness adapters normalised and replaceable; Claude Code + Codex real (G7)
- [ ] Execution resumes after hand-off (S2)
- [ ] Verification and review prevent false completion (S6)
- [ ] Event-driven automation with loop guard (S10)
- [ ] Remote control works from a paired phone (S11)
- [ ] GUI, TUI, web and mobile expose the same world model (G3)
- [ ] Audit trail exists (G4)
- [ ] Emergency stop works with and without Core (G5)
- [ ] Repository re-inspection and drift work (S7)
- [ ] Legacy data migration tested (G8)
- [ ] Legacy context and memory migrated and verified; existing projects unchanged unless opted
      in (P25.5, MG-1…MG-19)
- [ ] Every traceability row green; no Critical design-review findings; no High security findings

*Release evidence* — each item is a recorded artifact (command output, CI run, report), not a
statement that tests pass:
- [ ] P0–P25.5 each closed at its gate, with its design gate and as-built record
- [ ] Clean working tree on the intended release branch; intended commits pushed; `main`
      changed only by the intended merge
- [ ] CI green on the release commit; complete test suite run; mutation suites at or above
      their floors
- [ ] Package validation (built wheel installed into a clean environment and exercised)
- [ ] Documentation build, website build and API-reference validation green; links checked
- [ ] P24 audit report committed; every finding resolved or under a signed exception; no
      unreviewed exception
- [ ] Architecture documentation, README and website synchronized with the shipped system
      (P25 consistency check); no stale documentation claims
- [ ] Release metadata, version and changelog/release notes; known limitations stated
- [ ] Migration status reconciled (P25.5 migration report and cutover, retirement checklist);
      no unintended legacy path remains

*Release blockers* — any one stops the release; this list extends, and does not relax, the
criteria above: failing CI; a failing required test; a mutation regression; an unresolved
Critical security finding; an unresolved High security finding without a signed P24
exception; a broken package; a broken documentation or website build; stale architecture
documentation; unreconciled migration state (a known project without an explicit, recorded
migration state); P25.5 not verified; an unattributed change to a project file; accidental changes to `main`; a missing required release artifact.

*Architecture consistency review* — verify the ownership chain still holds in the shipped code:
P4 World · P5 Context · P6 Knowledge/Learning · P7 Intent/Mission · P8 Plans · P9
Policy/Authorization · P10 Resource/Model/Harness Routing · P11 Execution · P12
Sessions/Continuity · P13 Verification/Review · P14 Events/Automation · P15
Presence/Pairing/Remote/Mobile · P16 UI/Experience, with P17–P25.5 adding clients, views,
migration (P22 tooling, P25.5 run), audit and documentation but no new owner. Verify that no later implementation
created a second policy engine, routing engine, execution engine, verification engine or
session system; a hidden model/harness selection engine; an event-sourced shadow state
system; a UI-specific source of truth; or an automation-specific authorization path.

---

## Appendix A — Adversarial review record

Following the migration kit's substitute for a bakeoff in redesigns, the draft plan was
red-teamed before these documents were written. 25 findings; outcomes:

| # | Finding (severity) | Outcome |
|---|---|---|
| 1 | Hook-based policy enforcement doesn't hold: pi has no hooks, Codex hooks gated, `guard_hook` fails open, regex classification bypassable (critical) | Fixed: capability removal first; Core-only push/deploy; fail-closed hook for Archeus executions; `enforcement` capability in routing; unclassified exec = strictest (ADR-0007) |
| 2 | ASK during a running headless execution undefined (critical) | Fixed: hook deny + halt → AWAITING_APPROVAL → resume with one-shot allow (execution §5) |
| 3 | Pause/stop not implementable on Windows as written (critical) | Fixed: cooperative pause, stop by pid+create_time, INTENT before spawn, boot reconciliation (state-machines §4) |
| 4 | Brain-as-MCP phase dependency, cost, self-approval (critical) | Fixed: structured-output brain; MCP deferred; brain cannot approve; deterministic control verbs (ADR-0006) |
| 5 | Allocation undefined for utilisation % (critical) | Fixed: ceiling semantics, halt on crossing, stale penalty, budgets when unknown (router §4) |
| 6 | SSE + single writer under stdlib server underspecified (critical) | Fixed: separate pools, heartbeats, ids-only events, leader tab, reader discipline (API §4) |
| 7 | No e-stop when Core is down (critical) | Fixed: STOP sentinel + `archeus estop` (execution §10) |
| 8 | Remote PWA needs HTTPS; guards loopback-hardcoded (critical) | Fixed: Tailscale Serve, paired-host allowlist, tokens always (API §5) |
| 9 | Subscription-terms feasibility unverified (high) | Recorded as OPEN gate (ADR-0021, Q1) |
| 10 | Context-pressure signal source missing (high) | Fixed: usage/window + PreCompact + compact_boundary; Core-derived checkpoints |
| 11 | Approval replay, non-idempotent commands (high) | Fixed: action-hash binding, single use, idempotency keys, step-up |
| 12 | No principal/actor model (high) | Fixed: Principal entity and scopes (domain §3.3) |
| 13 | Missing state machines (high) | Fixed: 14 machines in state-machines.md |
| 14 | Legacy/V1 data ownership undefined (high) | Fixed: ownership table (ADR-0019, migration §5) |
| 15 | Core lifecycle unspecified (high) | Fixed: target-architecture §4 |
| 16 | Phase dependency errors (high) | Fixed: P3.5, P9 gates adapters, narrowed P0.5, adapter contract frozen in P1 |
| 17 | Minimal slice not stated; meeting-note ingest missing (high) | Fixed: §31.2; context-and-knowledge §8 |
| 18 | Acceptance sources conflated (high) | Fixed: one traceability table (testing §2) |
| 19 | Verification with no verifier undefined (high) | Fixed: GenericVerifier = human acceptance; replan budget; independent flag |
| 20 | IA gaps: manual sessions, activity timeline, conversation model, settings placement (medium) | Fixed: Work manual sessions, Now activity, ADR-0015, Control sub-sections |
| 21 | Agent output as injection vector (medium) | Fixed: strict CSP, sanitised rendering, canonical approval cards |
| 22 | Secrets handling (medium) | Fixed: node-bound accounts, DPAPI, typed hashed tokens, pairing limits |
| 23 | Event retention and schema migrations (medium) | Fixed: API §3.4, target-architecture §5 |
| 24 | Router determinism and affinity (medium) | Fixed: input snapshot + affinity step (router §5) |
| 25 | Weak deliverable verification; gitignored sources; SPA build pipeline (medium) | Fixed: doc-lint gates; sources summarised and cited (kept gitignored by user decision); build pipeline in ui-architecture §2 |

The design review is Appendix B; the 30 self-review questions are Appendix C.

## Appendix B — Design review (Apple Design Skill, five lenses)

Run with the Apple Design Skill (`dickwu/apple-design-skill`) over the design system, the
wireframes (research Appendix A) and the UI architecture. Platforms: Windows desktop (SPA in the
Qt shell), web, PWA on iOS/Android, terminal. Contrast was **computed from the token hex values**
(WCAG relative luminance), colour distance as CIE76 ΔE; wireframes are low-fidelity, so spacing
and hit regions are specified rather than measured. HIG files opened: `accessibility.md`,
`layout.md`, `typography.md`, `color.md`, `dark-mode.md`, `tab-bars.md`, `sidebars.md`,
`sheets.md`, `feedback.md`, `loading.md`, `generative-ai.md`, plus `cross-platform.md`.

**Summary.** Rating after fixes: **Good**. Thesis: *a colleague whose work you glance at, verify
and direct*; remembered by the thread and by state being the only colour on screen. Before the
fixes the rating was *Needs work* (two High findings on colour meaning and sidebar placement).

| # | Severity | What | Why | Fix (applied) |
|---|---|---|---|---|
| B.1 | High | Hue accent `#7CC4FF` was ΔE 18 from `state.active` `#5AA9FF` on dark (1.31:1 between them) — below the design system's own ΔE ≥ 20 rule — and in Light the accent **was** the active colour (`#0B63CE` both). Blocked `#F07178` vs Failed `#FF8A65` ΔE 22 (dark) and 11 (light) | `color.md`: colours must stay distinguishable and mean one thing consistently | Removed the hue accent: primary = neutral inverted fill, links = underlined text, thread = near-white ink (`#F4F1EA`) / black ink on light; Failed shares the Blocked red with a different glyph and label; thread tints must be ΔE ≥ 30 from every state |
| B.2 | High | *Pause all* and *Devices* sat at the bottom of the sidebar (wireframe A.1) | `sidebars.md`: "Avoid putting critical information or actions at the bottom of a sidebar. People often relocate a window in a way that hides its bottom edge." | *Pause all* moved to the Now header, the tray and the command bar; Devices lives in Control |
| B.3 | Medium | App-level Dark/Light/High Contrast theme choice | `dark-mode.md`: "Avoid offering an app-specific appearance setting." | Appearance follows `prefers-color-scheme`, `prefers-contrast`, `forced-colors`, `prefers-reduced-transparency`; user choices reduced to thread tint, density, motion. **Superseded 2026-09-30 by the user's decision D-21 (ADR-0044):** a per-client theme and contrast preference with System as the default; `forced-colors` always wins; palettes stay thread tints |
| B.4 | Medium | Swiping an approval sheet away had no defined meaning | `sheets.md`: "Support swiping to dismiss a sheet" and "Provide an alternative to the Done button" | Swipe = decide later (item stays in Attention); Approve/Reject are explicit |
| B.5 | Medium (judgment) | The active glyph "breathed" continuously while output flowed — an ambient loop on the most-watched element | Design rule 7 (research §15); `generative-ai.md`: specific progress text carries the meaning | One 240 ms pulse per batch of real output, at most every 2 s |
| B.6 | Medium (judgment) | TUI glyphs (◌ ‖ ◆) may be missing from Windows console fonts | information must not depend on glyphs the device cannot render | ASCII fallback set chosen by a startup probe |
| B.7 | Low | No menu bar in the Qt shell | `cross-platform.md`: desktop commands reachable from menus | Every command reachable from the command bar, row context menus and the tray; platform note, no change |

Measured after fixes: text 14.6:1 (dark) / 18.3:1 (light); `text-2` 8.3:1 / 7.7:1; state glyph
colours 6.2–9.6:1 on dark `surface-1`, 5.0–6.5:1 on white; focus ring 12.2:1 on dark — all above
4.5:1, so state colours may also carry state *labels*.

**What works (keep).** Glyph + label + colour for every state; the Why tab; approvals rendering
canonical actions; one-level sidebar with a two-level Control; container-query layout; specific
progress language; a four-tab mobile bar where every tab navigates (`tab-bars.md`: "Use a tab bar
to support navigation, not to provide actions").

**Removal test.** Removed the hue accent (B.1) and the breathing loop (B.5). The thread survives:
without it the link between what Archeus said and what it did disappears.

## Appendix C — Self-review (the prompt's 30 questions)

| # | Question | Answer | Where |
|---|---|---|---|
| 1 | Persistent AI colleague? | Missions owned by Archeus, presence from continuity, conversation acting on the world | §2, research §1 |
| 2 | Redesigned the old dashboard by accident? | No: home is Now (presence + attention + conversation); metrics moved to Control → Resources | research §17 |
| 3 | Conversation integrated with the operating model? | Messages create intents; cards are live domain objects; control verbs act directly | ADR-0015, §11 |
| 4 | Missions first-class? | Own entity, machine, inspector, API | domain §7.1 |
| 5 | Current state trustworthy? | Single writer, same-transaction events, Core-decided liveness, computed progress | target-architecture §7 |
| 6 | History distinct from knowledge? | Separate stores; promotion required | context-and-knowledge §1 |
| 7 | Context dynamically assembled? | Levels, retrieval, scoring, packages with reasons | context-and-knowledge §2 |
| 8 | Knowledge allowed to evolve? | Lifecycle, supersession, decay, forget, corroboration | context-and-knowledge §3 |
| 9 | Autonomy policy-controlled? | Policy engine, profiles, capability removal, approvals | §13, ADR-0007 |
| 10 | Harness, Account, Model, Session distinct? | Separate entities; session bound to account | router §1, domain §8 |
| 11 | Resource routing first-class? | Router module; decisions persisted and explained | resource-router.md |
| 12 | Missions survive session rotation? | Checkpoint hand-off; mission state unchanged | execution §6 |
| 13 | Verify rather than trust agent output? | Verification + review gate COMPLETED; progress not agent-reported | state-machines §2, §6 |
| 14 | Can Archeus replan? | REPLANNING with a budget; approvals superseded | §12 |
| 15 | Continuous repository understanding? | Re-inspection on change, schedule and merge | context-and-knowledge §6 |
| 16 | Architecture drift detected? | Checkable constraints, DRIFTED state, three-way resolution | state-machines §10 |
| 17 | Automations event-driven and policy-controlled? | Yes, with loop guard and simulation | §17 |
| 18 | Works across multiple devices? | Device pairing, SSE, per-user digest cursor | api-and-realtime §5 |
| 19 | Mobile as control surface? | PWA with Attention, pause/resume/stop, approvals with step-up | research §28 |
| 20 | GUI and TUI share the conceptual model? | One API, one nav table, one presentation table | ui-architecture §3 |
| 21 | Spatial visualisation meaningful? | Every visual variable mapped to a fact; list equivalent | research §26 |
| 22 | Design system uniquely Archeus? | State-only colour + thread + Why; passes the template check after B.1 | design system §1–2 |
| 23 | Accessibility built in? | Floors gated; OS appearance; reduced motion/transparency; keyboard; screen readers | design system §12 |
| 24 | Anthropic redesign research influenced the process? | Judge-first, red-team instead of bakeoff, walking skeleton, subsystem phases, three-strikes, feasibility gate | research §9, §31 |
| 25 | Apple Design Skill influenced quality? | Floors, template check, Appendix B fixes | Appendix B |
| 26 | External projects inspected? | Four repos at pinned SHAs + migration kit + skill | external-references.md |
| 27 | Verified vs interpretation distinguished? | [V]/[D]/[S]/[I] labels | research, references |
| 28 | Avoided copying blindly? | Adopted and rejected lists per reference; AGPL code not reused | research §11–14 |
| 29 | Implementable without guessing major decisions? | 21 ADRs; open items listed with owners; remaining PROPOSED items are library/hex choices and remote access | §33 |
| 30 | Acceptance scenarios supported? | Traceability table maps every scenario to phases and tests | testing-strategy §2 |

Known limitations: exact harness CLI flags are verified in P11 contract tests (execution §3);
provider terms (Q1) are unresolved; the source documents are gitignored, so readers on other
clones rely on the summaries here.

## Appendix D — Implementation-readiness corrections (2026-09-23)

A readiness review before P0.5 checked this plan against the code (import probes of every
reused module; reads of `memory`, `gui_api`, `quota`, `proc`, `connections`, the hook scripts,
`cli.py`, `pyproject.toml` and the home directory). Findings and the corrections applied:

| # | Sev. | Finding | Correction (where) |
|---|---|---|---|
| B1 | BLOCKER | P0 gated all work on the open provider-terms question | gate moved to before the first real headless model call; call classes defined (§31.1 P0, §31.4, ADR-0021) — approved by the user |
| H1 | HIGH | P3.5 acceptance "S1 passes" needed P7–P13 subsystems | P3.5 acceptance is `test_skeleton_vertical_slice.py`; S1 stays xfail until P13 (§31.1, testing-strategy §2) |
| H2 | HIGH | judge written in P1 against an API that exists only in P3.5 | `CoreClient` contract + phase-tagged xfail in P1; in-process then HTTP binding (testing-strategy §1.1) |
| H3 | HIGH | "P9 before real harness" was convention; real model calls earlier had no rules | call classes (§31.4); registry refuses real adapters while policy is the stub (P1 ports) |
| H4 | HIGH | legacy account hooks fire inside V1 executions; `limit_hook` could open a duplicate successor session | hook environment guard in P0.5 (migration-plan §3, ADR-0019) |
| H5 | HIGH | `~/.archeus/` is already a legacy per-project workdir (home-directory project) and deletable by legacy code | `ARCHEUS_HOME` resolved per platform (target-architecture §5.1); rollback text fixed (migration-plan §7) |
| H6 | HIGH | a browser SPA could not obtain the local token | local launch-code bootstrap in the URL fragment (api-and-realtime §5.1) |
| H7 | HIGH | crash between spawn and registry write could orphan and duplicate an agent; no stream to re-adopt; `spawn_detached` forces empty stdin | spawning marker, JSONL stream file, stdin file (execution-architecture §3.1, §4); `stdin_path` in the P0.5 proc seam |
| H8 | HIGH | P0.5 seams targeted modules already UI-free at import; missed `gui_api` import side effect, `build_launch_command` in `main`, CLI dispatch | P0.5 rewritten; `connections` split and `quota.assess` dropped; usage seam → P10, launch builder → P11, CLI → P3.5 |
| M1 | MEDIUM | router ceiling formulas disagreed | one formula per subject kind (resource-router §4, state-machines §9) |
| M2 | MEDIUM | `worst_window` reports unknown usage as 0 | public usage snapshot helper in P10 preparation |
| M3 | MEDIUM | checkpoint "decisions" had no source | `DECISION:` lines parsed from the stream (execution-architecture §6) |
| M4 | MEDIUM | e-stop semantics incomplete | sentinel persistence, re-arm, hook home discovery, Codex path (execution-architecture §10) |
| M5 | MEDIUM | packaging and SPA toolchain unplanned | P1 packaging; Node build/CI (ui-architecture §2) |
| M6 | MEDIUM | V1 legitimately writes two legacy files the ownership table said it never writes | shared ownership of `connections-cache.json` and `archeus-limits.json` (migration-plan §5, ADR-0019) |
| L1 | LOW | judge floor 23 vs table rows | floor = number of traceability rows, derived (testing-strategy §4) |
| L2 | LOW | SQLite features vary by build | min 3.31, no `RETURNING`/`STRICT` (P2) |
| L3 | LOW | context window unknown when catalogue unreachable | fallback table (execution-architecture §6) |
| L4 | LOW | claim that V1 "ends" the shared-import-package hazard | reworded (target-architecture §3, ADR-0001) |
| L5 | LOW | "replies stream in" vs ids-only events | replies arrive as whole messages in V1 (ui-architecture §4.1) |
| L6 | LOW | rotation threshold mapped to allocation 98 vs default 80 | import sets allocation 80 and records the old threshold for review (migration-plan §4) |
| L7 | LOW | "every entity" vs "defer fields" in P1 | every entity with minimal fields (§31.1 P1) |
| C1 | LOW | P1 checkpoint: the correction patch inserted four passages three times (§11 brain paragraph, P3 guard sentence, P6 extraction sentence, §31.4) | duplicates removed; text unchanged |
| C2 | MEDIUM | P1 checkpoint: `exe_` named both the Execution id and the execution token | execution tokens are `hook_…` (the existing `ARCHEUS_HOOK_TOKEN`); token prefixes are a namespace disjoint from id prefixes (domain-model §1, api-and-realtime §5.3, `ids.TOKEN_PREFIXES`) |
| C3 | MEDIUM | P1 checkpoint: the legacy Qt shell's cache already lives in `%LOCALAPPDATA%\Archeus`; "delete `ARCHEUS_HOME`" would have deleted it | per-entry ownership table (target-architecture §5.1); reset removes V1 entries by name (migration-plan §7) |
| C4 | LOW | P1 checkpoint: the stub-policy adapter gate could be read as a security boundary | stated as a lifecycle safety gate; authority is the P9 engine plus capability removal (§31.4) |
| C5 | LOW | P1 checkpoint: the Integration machine had no host entity | it is `Task.integration_state`, not an entity (domain-model §7.3, state-machines §13) |
| C6 | MEDIUM | P2 checkpoint: the pre-migration backup reused the daily name and could replace that day's daily backup | its own name, `migration-archeus-vA-to-vB-YYYYMMDD-HHMMSS[-N].db`, created without ever overwriting (hard link from the finished temp copy); daily retention never matches it (target-architecture §5) |
| C7 | MEDIUM | P2 checkpoint: `transition()` was placed in P3 by this plan and in P2 by the P2 requirements | split by layer: P2 owns the transactional primitive (version check, table edge, state, version bump, event, reason, one transaction); P3 owns guards, action semantics, policy and lifecycle orchestration on top of it (§31.1 P2/P3) |
| C8 | MEDIUM | P2 checkpoint: the event actor could be read as a principal id (domain-model) or an execution id (the api-and-realtime example showed `exe_…`) | the actor is always the causing principal: `actor.id` is a `prn_…` id, validated by `Event` and by the writer for `created_by`; execution provenance goes in `subject`, `cause_chain` or the payload. Stored as `actor_kind` + `actor_id` (domain-model §9.5 `actor_principal_id`) |
| C9 | LOW | P2 checkpoint: `Plan.version` collided with the row's optimistic-concurrency `version` | the domain field is `plan_version`; `version` means the row's concurrency version everywhere. A test walks every entity for clashes with the row metadata; the one remaining clash (`KnowledgeItem.body` vs the `body` column) is refused by the codec and belongs to the phase that persists knowledge |
| C10 | LOW | P2 checkpoint: the cursor contract named only the stale case | malformed → `400`; behind retention or ahead of the highest assigned seq → `410 cursor_expired` (api-and-realtime §3.4) |
| C11 | LOW | P2 checkpoint: the in-process client registers its own principal | a P2 **bootstrap** only, so persistence can run; who may register a principal is decided by the auth/policy layer (P3.5 local bootstrap, P9 policy) |
| C12 | LOW | P2 checkpoint: the 500 commands/s floor was asserted on whatever machine ran CI | 500/s stays the architectural target, asserted on a developer machine; on CI (`CI` set) the test asserts a 200/s regression floor, best of three batches, because hosted runners' fsync cost is not ours to set |

No phase, technology or feature was added; P3.5 gained the minimal local node it always
implicitly needed to run the fake harness, taken from P11's scope.
