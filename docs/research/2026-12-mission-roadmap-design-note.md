# Mission roadmap: a living roadmap for every mission, design note

Date: 2026-12-12. Status: DESIGN, owner-placed (Q157-Q159). Source: a Codex design pass over the repository at staging 2893b637, spot-checked by the coordinator (Mission at entities.py:855, Task.estimate an int at :1152, the V2 boundary at ARCHEUS_V2_ASSISTANT_LAYER.md:22-29, no Codex execution adapter under archeus/harnesses/). Claims are marked PINNED (file:line) or INFERRED.

## Why

The owner (2026-12-12): every mission must carry the same living roadmap we use to build Archeus itself (estimates written before work, time records after it, a percentage and an end date computed by a formula, estimates that get more accurate as history accumulates), visible at any time in the Archeus UI and backend, as the standard way of working with agents, with every agent contributing.

## Owner decisions (2026-12-12, in session)

- **Q157, placement:** V1.x, built first after V1 ships; the V1 end date does not move. Cards MR-1 to MR-12 below are V1.x; MR-13 and MR-14 go to the V2 plan.
- **Q158, unit:** Core-measured active hours are canonical; days are shown through a stated, configurable conversion; the weekly-quota view is an optional extra.
- **Q159, who follows the contract:** every task Archeus dispatches is hard-gated (no dispatch without a persisted estimate; the hand-back is parsed). Sessions the user opens get the contract injected and are never blocked.

## Screen design (owner Q160, 2026-12-12)

The owner reviewed three prototypes (Ledger, Forecast, Crew) and chose a combination of all three. The design reference for MR-9 is `docs/design/mission-roadmap-reference.html` (self-contained, the app's tokens): a status line (percentage, spent and remaining range, likely finish, and the one approval that blocks work), a phase strip, a burn-up chart with the finish range, phase rows showing who works on each that open into the task ledger (first estimate, spent, remaining), and a side column with "why this date" and the hand-back and estimate-change feed. A task with no estimate is shown as not dispatchable (Q159). Checked at 1600 and 390 px, light and dark: no overflow, no console errors.

## Evidence on estimates (2026-12-12 scan, docs/research/2026-12-agent-practice-scan-r1.md)

Agents estimate their own runtime poorly (arXiv 2610.09944 "AgentTime": typical deviation 1.2x to 2.9x; a second study finds weak correlation). So the baseline estimate comes from the coordinator and from calibrated history (MR-11), and the worker only acknowledges or challenges it (MR-8); an agent's own guess is never the basis of the percentage. Any speedup or accuracy figure published from our records states its selection bias (which tasks were recorded, by whom), as METR does for its uplift studies (24 Feb 2026 update).

## Open points still to decide (recommendations from the design pass; not owner decisions)

Progress after failed work (keep the spent formula, show accepted scope beside it); who estimates first (coordinator baseline before dispatch, worker acknowledgement before tools); re-estimation authority (workers propose, coordinator records); missing hand-backs (keep measurements, bounded repair, then reconciliation; never re-run coding for paperwork); legacy missions (unknown, estimate required before the next dispatch); coordinator and reviewer overhead (separate, counted once). These are settled card by card; any that changes scope goes to the owner.

**1. Existing pieces and gaps**

| Status | Existing piece | Roadmap reuse / gap |
|---|---|---|
| **PINNED** | `archeus/core/domain/entities.py:855` — Mission; requirements at `:886`, success criteria at `:906` | Mission owns roadmap scope and acceptance context. |
| **PINNED** | `entities.py:1004` — Plan; frozen at `:1017`, version at `:1023`, predecessor/digest at `:1030`–`:1034` | Existing plan lineage anchors roadmap revisions. |
| **PINNED** | `entities.py:1107` — Task; dependencies at `:1132`, acceptance at `:1151` | Existing task graph supplies work breakdown and scheduling dependencies. |
| **PINNED** | `entities.py:1117`, `:1152`, `:1171` | `Task.estimate` already frozen, integer **1–5**. It is not low/likely/high time. Preserve its meaning. |
| **PINNED** | `entities.py:1193`, `:1243`, `:1249` | Execution has harness/account/model identity, cumulative usage, start/end timestamps and process generation. |
| **PINNED** | `entities.py:1077`, `:1201`, `:1247` | Stop reasons, exit reasons and attempt charging already separate several end conditions. |
| **PINNED** | `archeus/core/application/executions.py:431`, `:449`, `:524` | Core records process start and execution end. Suitable automatic measurement seams. |
| **PINNED** | `executions.py:632`, especially `:637` and `:647` | Usage ledger already distinguishes incomplete resumed-process accounting. Roadmap must retain that uncertainty. |
| **PINNED** | `entities.py:1874`, `:1905` | Account snapshots and attributable usage ledger are separate concepts; ledger supports `reported_total`, `partial`, `none`. |
| **PINNED** | `archeus/core/routing/usage.py:15`, `:53` | Weekly window maps to `7d`; legacy feed currently supplies Claude Code account readings, unknown for other harnesses. |
| **PINNED** | `archeus/core/engine.py:293`, `archeus/core/application/work.py:328` | Admission handles capacity/conflicts; transactional dispatch checks mission and active plan. Put mandatory estimate guard in dispatch, not only scheduler. |
| **PINNED** | `archeus/core/execution/manager.py:411`, `:422`, `archeus/harnesses/base.py:148` | Execution specification already carries prompt and task contract. |
| **PINNED** | `manager.py:1026` (`collect_result` call; `:968` is the deny check, not end-recording) | Adapter result reaches Core’s end-recording path. Natural hand-back parser seam. |
| **PINNED** | `archeus/api/routes.py:140`, `:145`, `:764` | Existing mission, mission-plan and task-execution reads. |
| **PINNED** | `routes.py:1259`, `:1260`; `clients/app/src/api/stream.ts:120` | Event polling/stream and client resynchronization already exist. |
| **PINNED** | `clients/app/src/surfaces/Mission.tsx:35`, `:292`, `:489`; `archeus/cli/tui/screens.py:247` | GUI already exposes mission plan/current work; TUI already renders missions. |

**INFERRED from inspected entities and paths:** Missing dedicated mission phases/milestones, three-point time estimates, remaining-effort revisions, durable active intervals, structured roadmap hand-back, calibration statistics and formula-based roadmap read model. Existing timestamps alone cannot establish active time across pauses/resumes.

**PINNED — architectural boundary:** `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:22`–`:29` explicitly forbids second router, memory, approval path, agent loop or mission system. Roadmap accounting belongs in existing Core, not new assistant subsystem.

**PINNED — planning caveat:** `docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:3` labels that document proposed; its historical implementation descriptions need current-source confirmation. Its `:642` places pi execution adapter recommendation in V1.x-O4. V2 plan `:89` places public MCP surface post-V1.

**2. Proposed design**

Everything in this section is **INFERRED — proposed**, unless otherwise marked.

**Data records**

| Record | Minimum contents |
|---|---|
| `MissionPhase` | Mission ID, stable phase key, title, order, milestone acceptance. Task membership scoped to plan version. |
| `TaskTimeEstimate` | Task/plan IDs, low/likely/high active seconds, worker kind, task kind, assumptions, author, recorded time, contract digest. Immutable initial baseline. |
| `RemainingEstimateRevision` | Target task/phase, low/likely/high **remaining** seconds, reason, author, prior revision, scope digest and measurement sequence. Append-only. |
| `ExecutionActivityInterval` | Execution ID, process generation, start/end, source and quality. Core writes; durable across restart and retention. |
| `TaskHandback` | Execution ID, claimed outcome, completed/missing work, blockers, artifacts/check references, remaining estimate, contract version. |
| `TimeRecord` | Execution identity, original estimate/revision reference, measured active seconds, usage reference/basis, worker/task kinds, Core outcome and agent-claimed outcome. Core finalizes idempotently. |

Keep existing `Task.estimate` untouched. Put temporal estimates beside frozen task contract; scope changes still require existing plan-version path. Forecast-only revision must not silently change approved scope.

Worker classification needs two dimensions: **role**—coordinator, worker, reviewer, LAN queue worker—and **runtime identity**—harness, requested/served model and revision. A LAN model’s location alone does not define its role.

**Measurement and attribution**

- Core opens/closes intervals on actual process lifecycle transitions. Queue, approval and suspended time remain separate elapsed-time categories.
- Process-running duration is measurable; model “thinking time” usually is not. Label measurement **active process time**, with quality. Silent output alone does not prove inactivity.
- Core collects usage automatically. Usage corroborates resource consumption; tokens do not become hours through universal conversion.
- Account weekly utilization remains account-level observation. Any conversion into “spent days” needs explicit, versioned conversion rule and attribution quality. Never assign whole shared-account delta to one mission.
- Include failed attempts and handoffs in spent effort. `charged=False` means attempt accounting, not necessarily zero consumed time.
- Attach coordinator/reviewer own calls to mission where provenance supports it; do not omit overhead or count it again under worker execution.

**Percentage and forecast**

For selected mission/phase and consistent effort unit:

```text
S = measured spent effort across all attributable attempts and overhead
R = latest remaining effort for current scope, including verification/integration

percentage_likely = 100 × S / (S + R_likely)
percentage_range = [100 × S / (S + R_high),
                    100 × S / (S + R_low)]
```

Unknown inputs produce **unknown/incomplete**, not zero. `S=0, R=0` needs explicit terminal-state handling; no division-by-zero fallback.

This is **spent-versus-remaining progress**, not accepted-scope completion: wasted effort increases numerator. Show accepted tasks/milestones alongside it. If acceptance is unresolved, remaining verification effort must stay present; do not erase it merely because process exited successfully.

Phase `dur` becomes `S + R` for each scenario; preserve original baseline separately. Derive “done” from accepted outcomes and “missing” from current scope/blockers, with agent prose clearly attributed.

Forecast calendar end dates using dependency graph, remaining scenario durations, available worker capacity, scheduler serialization, working calendar and known quota resets. Sum of worker hours is not calendar duration. Unknown approval/blocker duration makes end date conditional.

**Calibration**

Compute actual/baseline ratios and interval coverage by task kind × worker kind, with harness/model revision as available refinements. Publish sample count, exclusions and uncertainty. Sparse groups fall back to broader history. Keep interrupted/censored attempts distinct from completed task totals. Calibration proposes future estimates; it never rewrites historical baselines or guarantees steadily improving accuracy.

**Ownership and surfaces**

- Planner/coordinator submits initial estimates before dispatch; worker accepts or challenges estimate before substantive tools.
- Core measures, records and computes.
- Worker submits structured hand-back; coordinator revises remaining scope/effort with reasons.
- GUI mission Roadmap and TUI equivalent show phases, percentage inputs, spent/remaining ranges, forecast assumptions, blockers and freshness.
- Proposed API: `GET /v1/missions/{id}/roadmap`, task estimate submission, mission remaining-estimate revision, execution hand-back submission.
- Reuse existing event stream for estimate, measurement, hand-back and revision events. Snapshot includes `as_of_seq`; reconnect rereads authoritative projection.

**Honesty controls**

Reject writable percentage/end-date fields. Validate finite `0 ≤ low ≤ likely ≤ high`, units, ownership and revision references. Require persisted estimate before dispatch; check worker acknowledgement before substantive tools where adapter can enforce it.

Bind narrative to scope digest and event sequence. Changed plan, acceptance, measurements or remaining estimate marks old prose **stale**. This detects outdated provenance, not semantic truth; generated prose cannot override numeric projection.

**3. Contract for every agent**

**INFERRED — proposed common contract:**

1. Read mission/task ID, contract digest, phase and current estimate.
2. Before substantive work, accept estimate or submit revised low/likely/high with assumptions.
3. Report material scope/blocker changes; request coordinator revision.
4. Return schema-validated hand-back: completed/missing work, claimed outcome, evidence references, blockers and remaining estimate.
5. Core writes time record from measurements; agent cannot supply authoritative duration or verdict.

**PINNED:** Claude execution hook installation exists at `archeus/harnesses/claude_code/adapter.py:173`–`:197`; session adapters include Claude Code and pi at `archeus/harnesses/sessions.py:140` and `:200`. Inspected harness inventory contains no Codex execution adapter.

**INFERRED — enforcement design:**

| Harness/path | Enforcement |
|---|---|
| Claude Code execution | Inject common contract through execution prompt; extend existing hook to block substantive work until estimate acknowledged. Parse structured final hand-back at result collection. |
| Codex execution | Require same contract capability when adapter arrives: developer/system instruction injection, supported tool gate, structured result normalization. Cannot claim present enforcement. |
| pi execution | Same contract through execution adapter’s supported instruction/tool mechanisms. Existing interactive session support does not establish managed task enforcement. |
| Archeus-launched interactive sessions | Mission-bound contract injection plus scoped API helper; only claim hard gating where launch path actually supports it. |
| MCP | Optional post-V1 transport over same application commands, never separate accounting implementation. V1 can use scoped API helper. |

Prompt injection encourages compliance; Core guards enforce persisted invariants. Hook availability must be declared per adapter.

Missing estimate: refuse substantive dispatch. Missing/malformed hand-back: preserve measured time/usage, mark `report_missing`/`report_invalid`, request bounded repair or coordinator reconciliation. Do not retry completed coding automatically merely to obtain paperwork. Existing verification decides acceptance; agent report never decides success.

**4. Ordered cards**

All cards below are **INFERRED — proposed**. New filenames are proposed. “V1” means implementation fits existing boundaries; release admission still needs scope decision.

| # | Card | Version / size | Files touched | Red test | Depends |
|---|---|---|---|---|---|
| MR-1 | Phase and estimate records | V1 / M | `core/domain/entities.py`, existing persistence registration/migration, `core/application/work.py`, planning validation | Unordered triple rejected; legacy 1–5 estimate and old plan digest unchanged | — |
| MR-2 | Enforce baseline before work | V1 / S | `core/application/work.py`, `core/engine.py` | Direct dispatch without baseline refused; valid baseline dispatches | 1 |
| MR-3 | Durable active intervals | V1 / M | `core/application/executions.py`, `core/execution/manager.py`, domain/persistence | Pause/resume/restart does not count suspended gap or double-count interval | 1 |
| MR-4 | Structured hand-back and time record | V1 / M | `harnesses/base.py`, manager, executions, new shared report parser | Duplicate hand-back creates one record; malformed report preserves measurements; a hand-back without the "decisions taken" and "next steps" fields (Q177) is rejected | 1, 3 |
| MR-5 | Remaining revisions and projection | V1 / M | New `core/application/roadmaps.py`, domain event registration, read queries | Scope revision preserves history; percentage equals formula; unknown remains unknown | 1, 3, 4 |
| MR-6 | Conditional end-date forecast | V1 / M | New roadmap forecast module; existing scheduling/resource readers | Parallel tasks finish differently from serial tasks; unknown blocker yields conditional date | 5 |
| MR-7 | API and live updates | V1 / S | `api/routes.py`, `api/schemas.py`, query layer, shared endpoints | Unauthorized mutation refused; stale revision rejected; reconnect snapshot matches events | 4–6 |
| MR-8 | Claude task contract gate | V1 / M | `harnesses/claude_code/adapter.py`, `harnesses/hook.py`, manager prompt construction | Tool request before acknowledgement blocked; resumed execution retains contract | 2, 4, 7 |
| MR-9 | GUI mission roadmap | V1 / M | `clients/app/src/surfaces/Mission.tsx`, API types/cache invalidation | Live estimate revision changes inputs/percentage; stale narrative marked | 7 |
| MR-10 | TUI mission roadmap | V1 / S | `archeus/cli/tui/screens.py`, `present.py`, `client.py` | Same snapshot yields same numbers as GUI; unavailable values shown unknown | 7 |
| MR-11 | Calibration summary | V1 / M | New Core calibration query; planner estimate context; API schema | Sparse sample falls back; failed attempts retained; old baseline unchanged | 4, 5 |
| MR-12 | Codex/pi contract conformance | V1 / M each adapter | Adapter implementation, `harnesses/base.py`, session launch integration | Each adapter passes estimate/tool/report/restart contract suite | Adapter prerequisites, 7 |
| MR-13 | Public roadmap MCP tools | V2 / M | Future MCP transport, existing application commands | Tool and HTTP submit identical validated command; execution cannot alter another task | 7; post-V1 MCP admission |
| MR-14 | Assistant roadmap explanation | V2 / S | Assistant client/device layer only | Spoken/conversational answer cites snapshot sequence; stale data triggers reread | 7, V2 client prerequisites |

**INFERRED:** Deterministic measurement, calibration and forecasting need no assistant layer. Avoid moving these to V2 solely because estimates originate from models.

**5. Risks and owner questions**

All recommendations below are **INFERRED**.

| Question / risk | Options | Recommendation |
|---|---|---|
| Meaning of “day” | Active worker-hours; calendar day; quota-equivalent day | Active hours canonical; configurable day conversion displayed explicitly. |
| Progress rises after failed work | Required spent formula; accepted-scope measure | Keep requested formula, label meaning, show acceptance alongside it. |
| Who must estimate first? | Coordinator baseline; worker-only estimate | Coordinator baseline before dispatch, worker acknowledgement before tools. Avoid estimation bootstrap deadlock. |
| Re-estimation authority | Any worker; coordinator; owner only | Workers propose; coordinator records remaining revision. Scope changes retain existing approval rules. |
| Missing reports | Fail task; retry coding; flag/reconcile | Preserve results and measurements; bounded report repair, then coordinator reconciliation. |
| Legacy missions | Fabricate baseline; block all; mark unknown | Mark historical values unknown; require estimates before next substantive dispatch. |
| Reviewer/coordinator costs | Exclude; fold into task; separate overhead | Separate attributed overhead, included once in mission totals. |
| “All agents” scope | Managed executions; launched sessions; arbitrary external agents | Guarantee managed tasks. Externally attached work needs explicit identity/claim protocol. |
| Weekly meter conversion | Treat as exact time; explicit heuristic | Keep optional heuristic beside measured hours, with version/provenance. |
| Release placement | Expand frozen V1; V1.x; wait for assistant | Build within Core boundaries; recommend V1.x if current V1 scope frozen. MCP stays post-V1. |

## Not checked

The design pass could not read the coordinator's roadmap tool files (access denied outside the repository); it followed the workflow as described in the prompt. Not run: the GUI or TUI, real harness sessions, migrations, tests.
