# V2 Work Ledger: a work-tracking service that agents and people both use

Date: 2026-12-14. Status: RESEARCH and DESIGN, nothing decided, nothing built. Owner request (2026-12-14, in session): "something like Jira or Azure Boards for managing work with parallel agents and projects: timings, progress, created for agents; a detailed function and service that agents can manage themselves to keep updated on the work being done on missions by various agents and harnesses, and that we can interrogate or see to check what the agents are doing or have done"; and: "it has to be optimised both for agents, to coordinate and keep track better, and for the users, in case they want to see what the agents are doing". Base: staging candidate `aa617c23d` (V1 code as read; line numbers are for that tree).

Evidence tags used below: **CODE** = read in this repository at the base above; **DOC** = a repository document; **PRIMARY** = vendor or specification page (found by web search on 2026-12-14; most were read as search excerpts, not as whole pages, and are marked); **SECONDARY** = blog, forum or third-party summary. A claim with no tag is my inference.

## 0. The answer in one page

**Build one ledger with two read models, not a second tracker.** Archeus V1 already is most of a tracker: missions, plans, tasks with dependencies, one execution per attempt, an append-only event log, verification, reviews, usage and cost per call, a live event stream, user sessions linked to missions (section 2). What is missing is (a) a surface the running agents can use to read and update the shared picture themselves, (b) cross-mission and cross-agent views and queries, (c) measured timing as a first-class, trusted number, and (d) a clean split between what Core measured and what an agent only claimed. Those four things are the Work Ledger.

**Core stays the only writer.** The ledger is a projection over Core rows and events plus a small set of agent-written records (claims, progress, blockers, proposed work, hand-back). An agent proposes; Core validates and writes; a human or a gate decides anything that changes scope. This keeps ADR-0050 section 1 (the assistant layer owns no task state) and the single-writer design intact (CODE: one writer thread, `archeus/infra/db/writer.py`).

**Two read models over the same rows:**

- the **agent brief**: small, structured, cursor-based ("what changed since sequence N"), bounded in tokens, free of prose it does not need, with the ready list, its own claim, the neighbours that touch the same files, and the blockers it can clear;
- the **human board**: the Board (columns by state), the Timeline, the Agent view (what each agent is doing now and did), the Mission roadmap (MR-9), the Attention lane, flow charts and a forecast, each drillable down to the event and the transcript.

**Agents self-manage inside fences.** Six verbs are enough for them: read the brief, claim, report progress, block or ask, propose new work, hand back (section 6.4). A claim carries a lease and a fencing number so a dead or slow agent cannot corrupt state (section 6.5). Completion is never an agent's word: verification decides (PV-25, PV-34).

**Do not copy Jira.** Take its few good ideas (typed links, saved queries, estimate / remaining / spent, workflow with conditions, an audit trail) and skip its weight (custom fields, custom workflows, permission schemes). The closest living models are the agent-native ones: Linear's delegate-not-assignee rule, GitHub's mission control, Claude Code's shared task list, Beads' ready-work graph (section 3).

**Placement.** Most of the Core parts are already in the V1.x backlog (PV-23, PV-24, PV-28, PV-29, PV-30, PV-39). The new work is the agent surface, the two read models and the query layer. Proposed as one umbrella row, PV-49, with 9 slices (section 7). Eight owner questions are parked (section 8), each with a recommendation; none blocks reading.

## 1. What was asked, as requirements

| # | Requirement (from the owner's words) | Meaning here |
|---|---|---|
| R1 | A Jira / Azure-like service for parallel agents and projects | Work items with types, states, links, ownership, history, saved queries, boards |
| R2 | Timings and progress | Measured time per state and per attempt, estimates, remaining, percent, a forecast; trusted numbers only |
| R3 | "Created for agents" | Compact, structured, cheap in tokens, cursor-based; works from any harness, even one with no tool support |
| R4 | Agents manage themselves and keep up to date | Self-service reads and bounded writes: claim, progress, block, propose, hand back |
| R5 | Many agents, many harnesses, many missions | One picture across Claude Code, Codex, pi, Qwen, user sessions; per agent, per account, per model attribution |
| R6 | We can interrogate it | Queries, a live feed, per-agent history, "what did X do", "why is Y stuck", "what changed since I looked" |
| R7 | Optimised for people too | A human view that needs no query language, shows now / next / stuck / done, and drills to evidence |
| R8 | Safe | Agents are untrusted writers; reports are data; no way to approve their own work or someone else's (CLAUDE and ADR rules already in force) |

## 2. What Archeus already has (CODE and DOC)

| Tracker concept (Jira / Azure term) | Archeus today | Gap | Existing backlog item |
|---|---|---|---|
| Project | `Project` entity (`entities.py:394`), `/v1/projects` | none for this | - |
| Epic / Feature | `Mission` (`entities.py:876`): objective, success criteria, state machine, `held_from`, integration branch | no phases or estimates yet | PV-29 (MR-1) |
| Story / Task | `Task` (`entities.py:1131`): key, title, kind, `depends_on`, objective, expected output, boundaries, `touches`, acceptance criteria, `estimate` 1 to 5, state | estimate is a 1 to 5 score, not hours; no card view | PV-28, PV-29 |
| Sprint / plan | `Plan` (`entities.py:1025`), frozen task contract per plan version, `POST /v1/plans/{id}/edit` | none | - |
| Sub-task spawned by a worker | not possible: the plan is frozen after validation (PV-24 note 2a, `work.py:169`) | agents cannot propose work | new (S5) |
| Issue link: blocks / is blocked by | `Task.depends_on` (plan-local keys, acyclic at proposal, `validate.py:50-93`); `Work.ready_tasks` auto-releases dependents (`work.py:306-322`, polled by the engine) | no cross-mission links, no "discovered from" link | PV-24 |
| Assignee | the `Execution` row is the holder; one writer creates executions (PV-24 note 2c) | no claim by a second kind of holder (agent pull, human) | PV-24 option B |
| Workflow states | per-entity state machines (`states.py`); PV-23 maps them to seven A2A-style names for display | display vocabulary not adopted | PV-23 (note delivered) |
| Attempt / worklog | `Execution` (`entities.py:1217`): harness, account, model, `started_at`, `ended_at`, `usage`, `summary`, `report_status`, `current_action`, `handoff_from` | active intervals (excludes pauses) not stored | PV-29 (MR-3) |
| Time tracking: original, remaining, spent | none as hours; owner decided Core-measured active hours are canonical (Q158) | all of it | PV-29 (MR-1 to MR-6) |
| Audit log / history | `events` table (`0001_init.sql:75`: seq, id, type, at, actor, cause chain, subject, project, visibility), `/v1/events`, `/v1/events/stream` | no per-agent or per-task activity query | new (S6) |
| Notifications / inbox | `Attention` (`attention.py:19`: approval, verification, mission, knowledge, drift, automation, account); a read over rows, never a store | no "agent asks a question" item | PV-39 (needs-input lane) |
| Reviews / done gate | `Verification`, `Review`, the hand-back gate (Q321, `guards.accepted`) | hand-back text format not yet in worker prompts (fix in flight, card fyq1606) | PV-25, PV-26, PV-34 |
| Cost / usage | `UsageLedger`, `RouteDecision` (own calls), `/v1/usage`, `/v1/route-decisions` | no per-task rollup in the views | PV-39 |
| Dashboards | `/v1/now`, `/v1/status`, `/v1/digest`; TUI and web Mission screens | no board, no flow metrics, no cross-mission view | PV-28, PV-39 |
| Saved queries (JQL / WIQL) | `/v1/search` over knowledge, list routes with fixed filters | no work query | new (S6) |
| Bots / agents as users | `Principal`, `Device`, execution capability token (`ARCHEUS_HOOK_TOKEN`, broker token) | tokens gate tools, not a work API | new (S2) |
| External sessions | `Session` (`entities.py:1341`), `/v1/sessions`, `/v1/sessions/{id}/link`, `/v1/sessions/{id}/brief` | sessions the user opens are visible but not part of the board | MR-8 (contract injected, never blocked, Q159) |

Summary: the "tracker" rows are about 70 percent present. The rows marked new are the product of this note.

Backlog items this note builds on, so nothing is designed twice (DOC `ARCHEUS_V2_ASSISTANT_LAYER.md` section 5):

- PV-23 task-state vocabulary (display, A2A names); PV-24 claim-by-lock board and dependency auto-unblock; PV-25 reports as data; PV-28 mission cards; PV-29 mission living roadmap (phases, low/likely/high estimates, active intervals, forecast; cards MR-1 to MR-12); PV-30 roadmap tools over the Archeus MCP surface; PV-31 the assistant explains a roadmap; PV-34 acceptance writable only by the checker; PV-36 peer-message rule; PV-39 token and time per phase plus the needs-input lane; PV-17 Archeus MCP server (parked).
- Owner decisions already in force: Q141/Q276 claim fields on Task, no separate claim record; Q157 roadmap is V1.x; Q158 Core-measured active hours are canonical; Q159 every dispatched task needs an estimate and a parsed hand-back, user-opened sessions get the contract and are never blocked; Q160 the Ledger / Forecast / Crew screen mix for the roadmap.

## 3. What others do (external research)

All pages below were found by web search on 2026-12-14. Unless a line says "page read", only search excerpts were read, so treat details as leads to confirm before relying on them.

### 3.1 Classic trackers

- **Jira.** Hierarchy Project, Epic, Story, Task, Subtask (SECONDARY via Linear's terminology page). Time tracking has three values: original estimate, remaining estimate and time spent from worklogs; the first logged work reduces the remaining estimate, later entries adjust it, and the log form lets you auto-adjust, keep, set or change the remaining value; conversion defaults 1 week = 5 days, 1 day = 8 hours (PRIMARY, Atlassian "Logging work on issues"). Issue links such as "blocks / is blocked by" exist, but native JQL cannot filter on the status of the linked issue; add-ons fill that (SECONDARY, community threads). Lesson: keep estimate, remaining and spent as three separate numbers with one rule for how they move (Archeus MR-1 and MR-5 already do this); make link queries ("ready = every blocker done") a built-in, not an add-on.
- **Azure Boards.** Work item types and states come from a process (New, Active, Resolved, Closed); Kanban columns map to states, WIP limits per column, a cumulative flow diagram, lead time from first Proposed state to Completed and cycle time from first In Progress to Completed (PRIMARY, Microsoft Learn Kanban pages). WIQL returns work item ids; link queries use `workItemLinks` with `tree` and `oneHop` modes (PRIMARY, Microsoft Learn WIQL reference). Analytics exposes Parent / Children and Links in OData (PRIMARY). Lesson: state categories (Proposed, In progress, Completed) let flow metrics work whatever the states are called, and a link-aware query is a first-class feature.
- **Linear.** Fewer layers than Jira (Initiative, Project, Milestone, Issue, Sub-issue); cycles estimate capacity from the last three cycles (SECONDARY). Lesson: opinionated and fast beats configurable; Archeus has fixed state machines and should keep them.

### 3.2 Agent-aware trackers and protocols

- **Linear agents.** An issue is only ever *delegated* to an agent, never assigned: a human stays the owner because an agent cannot be held accountable. Agent sessions have states (waiting for input, working, completed, errored); agents report through typed activities (thought, action, elicitation, response, error); an agent cannot create a "prompt" activity itself; an agent that finds no delegate should set itself as delegate so its role is explicit (PRIMARY, Linear developer docs, search excerpts). Lesson for Archeus: separate **owner** (a principal, accountable) from **performer** (an execution or session), and give agent writes a closed set of typed activities.
- **GitHub Copilot coding agent and mission control.** One place to assign tasks across repos, watch live session logs, steer (pause, refine, restart) and jump to the resulting pull requests; every agent commit carries an `Agent-Logs-Url` trailer that links back to the session log; steering is not available for third-party agents (PRIMARY, GitHub docs and changelog). Lesson: a human view that lists all running agents and opens a live log is the expected baseline; link every produced artifact to its session (Archeus has `execution_id` and branch on every execution; add the link to commits and reviews).
- **Claude Code tasks and agent teams.** The Task tools (TaskCreate, TaskUpdate, TaskList, TaskGet) replace TodoWrite; TaskUpdate takes status, subject, description, owner, metadata, and `addBlocks` / `addBlockedBy` for dependencies; TaskList returns only id, subject, status, blockedBy, and details need a TaskGet (PRIMARY for the tool names, SECONDARY for the DAG reading). Agent teams coordinate through a shared task list under the user's Claude config; claiming uses file locking and blocked tasks unblock when their dependencies complete; documented limits: experimental, interactive only, task status can lag, no nested teams (PRIMARY, the agent-teams page; file-lock detail is SECONDARY). Lesson: the list view is cheap (four fields) and the detail view is separate: exactly the agent brief shape (section 6.6). Lag is the known failure: derive status from facts Core sees, not only from the agent's own update.
- **Beads.** A git-backed graph issue tracker for coding agents: a task graph with blocker links, a "ready work" query (issues with no open blockers), dependency types blocks, related, parent-child and discovered-from; only some types affect readiness; storage moved from JSONL plus a SQLite cache to a version-controlled SQL database; one third-party review (Thoughtworks Radar, dated Nov 2026, search excerpt) puts it at "Trial" and warns that an HTTP API, leases and store sync make it heavier than its start (SECONDARY). Lesson: **discovered-from** is the link that makes agent-found work traceable, and "ready" must be a stored query result, not something every agent recomputes; keep the store small.
- **MCP tasks.** Long-running work as a task object with status working, input_required, completed, failed, cancelled; the requester polls `tasks/get` and respects a poll interval, ids stored durably; experimental in the 2025-11-25 spec and moving to an extension in later drafts; SDK names differ from the spec ("submitted" appears in one SDK) (PRIMARY, spec pages, excerpts). Lesson: poll with a server-given interval and a durable id; do not assume an SDK's state names.
- **A2A.** Task states submitted, working, input-required, auth-required, completed, failed, canceled, rejected; terminal tasks accept no new messages; results are artifacts; server-generated ids (PRIMARY via DOC `2026-12-agent-coordination-research.md` F10; SDK excerpts agree). PV-23 already maps Archeus states to these.
- **OpenHands.** An event-sourced state model with deterministic replay; the agent maps event history to an action and the runtime maps an action to an observation; delegation is a tool the parent uses to spawn and monitor sub-agents; asynchronous delegation not yet built in (PRIMARY, the SDK paper, excerpts). Lesson: Archeus's append-only event log is the right foundation; replay is a feature for later (PV-38).

### 3.3 Observability and flow

- **OpenTelemetry GenAI conventions.** Agent spans (`invoke_agent`, `execute_tool`, `create_agent`), still in Development status; the calling agent should emit the `invoke_agent` span, the called agent emits its own child spans (PRIMARY, spec page, excerpts). Langfuse and similar tools group a run as a trace with spans, sessions for multi-turn work, cost per trace; none of the spans roll up to a task-level cost without extra work, so a per-task rollup must be built (SECONDARY, CloudZero and Langfuse posts). One benchmark claims 12 to 15 percent overhead for two tracing tools (SECONDARY, one source). Lesson: export the ledger as OTel-shaped spans later for people who run Grafana or Honeycomb; do not depend on it; compute per-task cost inside Archeus.
- **Kanban flow metrics.** Little's law (average cycle time equals average work in progress divided by average throughput, valid only when arrivals and departures roughly balance), item age as an early warning, Monte Carlo forecasts from historical throughput or cycle time, the 85th percentile of lead time as a service-level expectation (SECONDARY, vendor and Scrum.org material). Lesson: forecast from measured history with percentiles, not from a mean; show the sample size. This matches MR-6 and MR-11.

### 3.4 Coordination machinery

- **Leases, heartbeats and fencing.** A claimed job carries a `lease_until` that the holder pushes forward while alive; others reclaim after expiry; a stale holder can still write after expiry, so the final write carries a fencing number (an attempt counter or lease id) that the store checks; SQLite queues do the claim in one `UPDATE ... RETURNING` inside one transaction (SECONDARY, several queue write-ups). Temporal's activity model has the same shape: heartbeat timeout, retry policy, start-to-close timeout as the lost-task detector (PRIMARY, Temporal docs, excerpts). Lesson: Archeus has the single writer that makes the claim trivial; the lease and fencing number are what is missing for any holder that is not a Core-spawned process.
- **Estimates by agents.** Agents estimate their own runtime poorly (DOC `2026-12-mission-roadmap-design-note.md`, citing arXiv 2610.09944, deviation 1.2x to 2.9x; not re-checked here). The roadmap design already makes the coordinator's baseline, not the agent's guess, the basis.

### 3.5 What the research changes in the plan

1. State vocabulary: use PV-23 display names, add Linear's owner / performer split.
2. Agent writes: a closed set of typed records, never free state changes (Linear activities; Claude Code TaskUpdate has too many free fields for a trust boundary).
3. Brief versus detail: a four-field list and a separate detail read (Claude Code) is the token-cheap shape.
4. Links: `blocks`, `parent`, and `discovered_from` (Beads); readiness is a stored result.
5. Claims: lease plus fencing number; derive liveness from what Core observes, not from the agent's heartbeat alone (Claude Code's "status can lag").
6. Human view: a live list of all agents with a log drill-down and links from every commit to its session (GitHub).
7. Flow metrics need state categories, not state names (Azure).

## 4. Principles

1. **One writer.** Only Core writes ledger rows. Agents call commands; the command validates and the writer commits (CODE: `writer.py` single thread).
2. **Facts and claims never mix.** Every field is either MEASURED (Core saw it: timestamps, state, exit, usage, diff stat, test result) or CLAIMED (an agent said it: progress note, percent, "done", estimate). The data model carries the provenance of each record; views show it; roll-ups use measured facts only unless labelled.
3. **Reports are data.** Fixed fields, size caps, scrubbed, never obeyed (PV-25, PV-36).
4. **Agents propose, Core disposes, people decide scope.** New work, a new dependency or a changed estimate enters as a proposal; a plan edit still goes through the existing approval path.
5. **No second state machine.** The ledger uses the existing states and PV-23's display names (ADR-0050 section 1).
6. **Derived, not duplicated.** Boards, queues, forecasts and the brief are projections from rows and events; they can be rebuilt (CODE: Attention is already "a read over rows, never a store").
7. **Harness-agnostic by default.** The minimum a harness must do is end with the structured hand-back; everything else (tools, MCP, hooks) adds fidelity.
8. **Cheap to read for an agent, rich to read for a person.** Same rows, two shapes.

## 5. Concepts and data model

### 5.1 Work item kinds

| Kind | Backed by | New? | Written by |
|---|---|---|---|
| Project | `Project` | no | people |
| Mission (epic) | `Mission` | no (phases and estimates from PV-29) | people, planner |
| Task (story) | `Task` | no (card fields PV-28) | planner, plan edit |
| Attempt | `Execution` | no | Core |
| Session | `Session` | no | Core |
| Claim | fields on `Task` (`claimed_by`, `claimed_at`, `lease_until`, `fence`) | new fields (owner decision Q276) | Core, on an agent's request |
| Progress note | new record `WorkNote` (kind progress, blocker, finding, question) | new | agent, via command |
| Proposal | new record `WorkProposal` (add task, add dependency, split task, revise estimate) | new | agent, via command |
| Link | `Task.depends_on` plus new typed relation `discovered_from`, `related` (the existing `Relation` entity, `entities.py:692`, is the place to try first) | extend | planner, Core |
| Hand-back | the structured result already parsed (MR-4, `executions.py:627` labels) | exists in part | agent, parsed by Core |
| Estimate record | MR-1 low / likely / high | PV-29 | coordinator, Core |
| Time interval | MR-3 active intervals | PV-29 | Core |

### 5.2 A WorkNote (the only free-text an agent writes)

Closed shape: `kind` (progress, blocker, finding, question, decision), `task_id`, `execution_id` (from the token, not the body), `summary` (capped, plain text), `refs` (files, commits, other tasks: typed), `needs` (for blocker and question: who or what would clear it: a task key, a human decision, a resource), `percent_claimed` (optional, 0 to 100, labelled CLAIMED), `at`, `fence`. Size cap and scrub run before the write (same rules as the hand-back). A note is immutable; a correction is a new note that supersedes the first.

### 5.3 Provenance

Every record carries `source`: `core` (measured), `agent` (claimed), `user`, `verifier`. Views and APIs show it. A roll-up (percent, spent, remaining) uses `core` and `verifier` unless the viewer asks for claimed values, which are drawn dashed.

### 5.4 State categories

For flow metrics only: Proposed (PENDING, READY, BLOCKED before first start), In progress (RUNNING and related), Waiting (AWAITING_APPROVAL, input required), Done (SUCCEEDED, SKIPPED), Failed, Cancelled. Display names follow PV-23. Lead time is first Proposed to Done; cycle time is first In progress to Done; waiting time is the Waiting share. (Azure Boards uses the same split.)

## 6. Design

### 6.1 Shape

```
 agents (Claude Code, Codex, pi, Qwen, user sessions)
     |  six verbs, execution-scoped token         ^ brief (cursor, bounded)
     v                                            |
 Work API (HTTP; CLI shim; MCP later)  -----> Work Ledger (projection)
     |  validated commands                        ^ rows + events
     v                                            |
 Core writer (single) --- events --- queries --- views: Board, Timeline, Agents,
                                                 Roadmap, Attention, Flow, Forecast
                                                       |
                                                 people, assistant (PV-31)
```

### 6.2 The agent surface: six verbs

Transport order (recommended): HTTP with an execution-scoped capability token first, a thin CLI shim over it (`archeus work ...`) so every harness that can run a shell can use it, MCP later through PV-17 / PV-30 (same commands, same validation; MR-13 requires that). A harness with no tool or shell access still takes part through the structured hand-back and the stream (MR-4); the ledger marks its facts as observed rather than self-reported.

| Verb | Does | Writes | Notes |
|---|---|---|---|
| `brief` | read: my task card, my claim, ready list, blockers I can clear, neighbours touching my files, what changed since my cursor | nothing | bounded size (section 6.6) |
| `claim` | take a READY task (pull model, only where the project allows it) | claim fields via one writer command | succeeds only if READY and unclaimed or lease expired; returns the fence |
| `progress` | heartbeat plus an optional note and claimed percent | `WorkNote` kind progress; lease extended | rate limited; extends the lease only if the fence matches |
| `block` / `ask` | say what stops me and what would clear it | `WorkNote` kind blocker or question; Attention item for a question; task to BLOCKED or execution to input-required | a question is `input-required` in PV-23's names |
| `propose` | suggest new work: add a task, add a dependency, split, revise an estimate, record a `discovered_from` link | `WorkProposal`, state PROPOSED | never changes the plan by itself; goes to the coordinator or the plan-edit gate |
| `done` | the structured hand-back: goal, decisions taken, next steps (the three labels, `executions.py:627`), plus artifacts as refs | hand-back record; execution ends normally | Core measures the diff and runs the checks; the agent cannot mark acceptance (PV-34) |

An agent can read only its own mission's board by default (question W-Q8). It cannot edit another task's records, cannot approve anything, and cannot mark verification. Every write is idempotent by a client key (the existing `idempotency_key` pattern on message posts) so a retry after a timeout writes once.

### 6.3 Liveness: two signals, not one

1. **Observed by Core**: stream activity, process state, last tool event, the existing `current_action` on the execution (`schemas.py:766`) and the manager's grace logic (`manager.py` `_watch`).
2. **Reported by the agent**: `progress` calls.

The ledger shows both ("last seen by Core 12 s ago; last report 4 min ago"). A task is **stale** when the observed signal is old, not merely when the agent is quiet: a long-thinking agent with a live stream is not stale. This answers the "status can lag" limit of Claude Code's shared list.

### 6.4 Claims, dependencies and unblocking

PV-24's recommendation was option A (the execution row is the claim) until a second kind of holder exists. An agent that pulls work from a ready list is that second holder. So this design is the trigger for option B, **as decided in Q276 (claim fields on Task)**:

- Fields: `claimed_by` (an actor id Core knows), `claimed_at`, `lease_until`, `fence` (integer, incremented on every claim). Not in `_FROZEN`, not in the plan digest (PV-28 digest filter lands first, PV-24 note 3b).
- Claim, progress and finish are writer commands that check READY (or the holder's own claim), the lease and the fence in the same transaction (the `claim_launch` pattern, `sessions.py:222-234`).
- Lease length and the sweep that releases an expired claim: an owner choice (PV24-Q4); the sweep is a writer command like the existing sweeps (`verification.sweep`, `world.sweep_inspections`).
- Executors Core spawns keep option A semantics (they are dispatched, not pulled); the claim fields matter for pull-mode workers and for human or assistant takers.
- **Dependencies**: keep `Task.depends_on` and `ready_tasks`; add the `discovered_from` relation for proposals; failed dependencies skip dependents transitively (PV-24 recommendation, PV24-Q2). **Ready** is stored as a projection (`ready` flag recomputed in the same transaction as the completion), so the brief reads it instead of recomputing.
- **Conflicts**: the existing path-overlap rule (`engine.py:82-88` `_conflict`, `planning/validate.py:111`) is shown in the brief as "who else touches these files", and in the human view as a map.
- **WIP limits**: per project, per account and per harness, from the existing resource policy (`ResourcePolicy`, `resources.py`) and the concurrency count (the occupancy rule in `live_counts`); the Board shows the limit and the current count.

### 6.5 Timing and progress

Everything numeric the human sees is computed from measured facts:

- **Per task and per execution**: queue time (READY to first output), active time (MR-3 intervals, pauses excluded), waiting time (approval, input), verification time, review time; tokens and cost (usage ledger) with the per-task roll-up the tracing tools lack.
- **Per mission**: spent, remaining (low / likely / high from the estimate records), percent = spent / (spent + remaining) from the formula only (owner rule), forecast date with a range and the sample size, burn-up; calibration from history (MR-11).
- **Flow**: WIP, throughput, cycle time, lead time, item age, a cumulative flow chart, 85th percentile service expectation; forecast by Monte Carlo from history when the sample is large enough, otherwise "not enough history" (never a number made up).
- **Agent claims** (percent, "almost done") are shown beside, labelled CLAIMED, never fed into the percentage (section 3.4).
- **Time unit**: Core-measured active hours, with the configured conversion (Q158).

### 6.6 The two read models

**Agent brief** (design target: under about 1 500 tokens for a typical task; the size is measured per harness before it is promised):

- `cursor` (event sequence), `etag`;
- `me`: task key, title, objective, expected output, boundaries, acceptance (from the card), claim and lease, estimate and time spent;
- `ready`: up to N ready task keys with title and size, ordered by the planner, only if the project allows pull;
- `blockers`: tasks that block me and tasks I block, with state;
- `touching`: tasks in flight that touch my paths, with their holder and last-seen age;
- `changes`: events since my cursor that concern me (a dependency finished, my estimate was revised, a plan edit, a message from a person), each one line, each with a ref for a detail read;
- `rules`: the hand-back labels and the six verbs, once.

It is plain data (no prose except fields written by people or planner), so a harness can inject it into a prompt or a tool result. Detail is a second read by ref (the Claude Code list / get split). A re-read with the same cursor returns an empty `changes` (cheap poll; the interval is returned by the server, as MCP tasks do).

**Human views** (clients render from the same API; they never need the query language):

| View | Shows | Drill |
|---|---|---|
| Board | columns by display state, cards (PV-28), WIP limits, swimlanes by mission or agent | card to task to execution to stream |
| Agents | every running agent: harness, account, model, task, mission, current action, last seen, last report, active time, cost; "idle" and "waiting" listed too | agent to its history |
| Timeline | per mission or project, a Gantt-lite of attempts and waits, with the critical path and the forecast | bar to execution |
| Roadmap | MR-9 Ledger / Forecast / Crew | as designed |
| Attention | approvals, questions from agents, failures, stale claims, ready-for-review | act in place |
| Flow | cumulative flow, cycle time scatter, age of in-flight items, throughput | filter by project, harness, kind |
| History | what an agent did: tasks, attempts, notes, commits, results, cost, over a period | event |
| Why | "why is this task not running?": the first unmet condition (dependency, claim, approval, WIP, resource, conflict), from the same guards Core uses | rule |

The **Why** view is cheap because Core already evaluates guards (`guards.py`) and routing (`router.py`) with reasons; surfacing the first failing reason is a read of those.

### 6.7 Interrogation

1. **Structured filter**: one query endpoint, JSON filter over a fixed field list (`kind`, `state_category`, `project`, `mission`, `harness`, `account`, `model`, `claimed_by`, `age_gt`, `blocked_by`, `touches`, `since`, `has_note_kind`); returns ids, a count, and the snapshot sequence. Saved filters are Core rows owned by a principal. A text query language (JQL / WIQL style) is deferred: it would need a parser, a grammar test suite and a hostile-input review (see grammar fixes in this repo), and the JSON filter covers the stated use (question W-Q5).
2. **Feed**: the existing event stream filtered by agent, task, mission, kind; resumable by sequence (CODE: `/v1/events`, `/v1/events/stream`).
3. **Ask**: the assistant answers "what is agent X doing", "what changed overnight", "which missions are behind" from the filter API only, citing the snapshot sequence, never from free text (PV-31 rule). Out of scope for the first slices.
4. **Export**: webhook and JSON export of the feed; OTel-shaped spans later (section 3.3). Connections to Jira and Azure Boards are part of the plan (W-Q6, answered 2026-12-26); two-way sync waits for its own ADR and is not in the first slices.

### 6.8 Cross-harness and sessions

- **Dispatched executions**: the contract is injected in the prompt and enforced (MR-8, Q159); the capability env already carries a hook token and a broker token (`manager.py` `CAPABILITY_ENV`, `ARCHEUS_HOOK_TOKEN`), and the Work API token is the same kind of scoped credential tied to one execution and task.
- **Per-harness fidelity**: a table by harness (Claude Code, Codex, pi, Qwen via container cards) of which of the six verbs it can call, and which facts Core only observes. MR-12 owns the conformance suite; Linear's rule "an agent without a delegate sets itself" maps to "an agent without a claim gets the claim from the dispatch".
- **User-opened sessions**: appear on the Agents view through `Session` (linked to a mission by `/v1/sessions/{id}/link`), receive the injected contract, are never blocked (Q159). Their facts are observed; their notes are CLAIMED.
- **Owner and performer**: every task shows an accountable owner (a principal) and its performers (executions, sessions); agents never own (Linear).

### 6.9 Security and trust

- Token scope: one execution, one task, one mission; verbs limited to section 6.2; no verb changes another task or approves anything.
- Every free-text field is capped, scrubbed for secrets and account paths, rendered as data in clients (the escaping rules in `claude_sessions` already exist), and never executed or treated as consent (PV-36). A note that claims an approval changes nothing.
- A hostile or looping agent: per-token rate limits and note caps (for example one progress note per 10 s, 200 notes per execution; values are owner choices); over the cap the call is refused with the numbers, nothing is written.
- Visibility: agents see their mission only by default; a coordinator role may read across missions; the human views follow device scopes (observe versus control, as the Pet uses).
- Anti-gaming: acceptance and "done" are never agent-writable (PV-34); a claimed percent never moves the roadmap; a hand-back that contradicts the measured diff is flagged (PV-25).
- Retention: notes follow the execution's retention; transcripts stay where they are.

### 6.10 Failure modes

| Case | Behaviour |
|---|---|
| Agent dies | the manager's existing LOST rules end the attempt; claim expires by lease; task returns to READY (or retries per `max_attempts`) |
| Slow agent writes after expiry | refused: stale fence |
| Two agents claim the same task | one writer command; second gets "already claimed" |
| Replan while claimed | the claim is on the task row; a new plan version re-keys tasks (`work.py:282`), the claim is released with a reason and the brief says so |
| Duplicate hand-back | one record (idempotency key; MR-4 test) |
| Harness without tools | hand-back and stream only; facts marked observed |
| Core down | agents keep working; writes fail closed; the brief poll returns "unavailable"; no local state is trusted on return |
| Note spam | rate and size cap; refusal with numbers |
| Clock differences | Core stamps `at`; agent clocks are never used for ordering |
| Cycle introduced by a proposal | refused at proposal time by the same check as plan validation (`validate.find_cycle`) |
| Proposal flood | per-execution cap; the coordinator sees a count, not each one |

## 7. Slices (thin, end to end; each with its red test first)

Proposed umbrella row **PV-49 Work Ledger** (V2, with V1.x dependencies). Each slice delivers something both audiences can use; none requires an MCP server.

| Slice | Delivers | Depends on | Red test (name only) |
|---|---|---|---|
| W-1 State categories and the Why view | state category table, "why is this task not running" read in API and one client | PV-23 display decision | the first failing guard is named; a ready task says so |
| W-2 Agent brief (read) | the brief endpoint, cursor and etag, size cap, the CLI `archeus work brief` | W-1 | a re-read with the same cursor returns no changes; the brief stays under the cap on a 30-task mission |
| W-3 Notes and liveness | `progress`, `block`, `ask` verbs; `WorkNote`; two-signal liveness; Attention item for a question | W-2, PV-36, PV-39 | a note over the cap is refused; stale uses the observed signal |
| W-4 Agents view and History | the Agents and History views in TUI and web from existing rows plus notes | W-3 | every running execution appears once with task, harness, last seen |
| W-5 Proposals | `propose` verb, `WorkProposal`, `discovered_from` link, coordinator accept path through plan edit | W-3 | a proposal never changes the plan; a cycle is refused; an accepted one creates a plan edit |
| W-6 Claims and leases | claim fields, `claim` verb, lease sweep, fencing, pull mode per project | W-2, PV-28 digest filter, PV-24 note | exclusive claim; expired lease releases; a stale fence is refused |
| W-7 Query and saved filters | JSON filter endpoint, saved filters, event feed filters | W-4 | every filter field is covered by an index or a bounded scan; a hostile filter is refused |
| W-8 Timing views | per-state times, flow metrics, cumulative flow, forecast with sample size (MR-5, MR-6, MR-11 inputs) | PV-29 | numbers equal the formula; unknown stays unknown |
| W-9 MCP and export | the same commands as MCP tools (PV-30, MR-13); webhook and JSON export | PV-17 ADR, W-7 | the tool and HTTP submit the same validated command |

Order that keeps value early: W-1, W-2, W-3, W-4 give people a live picture and agents a brief with no change to dispatch. W-5 and W-6 change how work is created and taken and need owner answers (W-Q2, W-Q3). W-8 waits for PV-29.

A rough size: W-1 to W-4 are each one thin slice (the size of a PV-28 or MR-7 card); W-6 is the one with schema and migration risk. No estimate in hours is given here: the roadmap rule is estimate first, by the coordinator, when a slice is scheduled.

## 8. Owner questions (parked, with recommendations)

- **W-Q1 Placement.** One umbrella row PV-49 over PV-23, PV-24, PV-28, PV-29, PV-30, PV-39 (Recommended) / extend PV-29 only / a separate product.
- **W-Q2 Pull or push.** Core assigns and dispatches only, as today, with pull (agents take ready tasks) allowed per project when the owner turns it on (Recommended) / push only forever / pull by default.
- **W-Q3 Agent-proposed work.** Agents propose, a coordinator or a person accepts through plan edit (Recommended) / agents add tasks inside a budget with no approval / no proposals.
- **W-Q4 Transport.** HTTP with a CLI shim first, MCP after PV-17 (Recommended) / MCP first / HTTP only.
- **W-Q5 Query language.** JSON filter and saved filters first (Recommended) / a JQL-like text language from the start.
- **W-Q6 External trackers.** Export and webhook only in the first slices, two-way sync by its own ADR later (Recommended) / build a Jira or Azure bridge now. **Answered 2026-12-26:** Archeus keeps its own full tracker of projects, missions and tasks, and that tracker is the source; connections to other trackers such as Jira and Azure Boards belong to the plan, not only an export. Two-way sync gets its own ADR before it is built (what wins on a conflict, which fields cross, where credentials live).
- **W-Q7 Agent estimates.** Keep Q159: the coordinator's baseline decides the percentage; agent percent is shown labelled CLAIMED and never counted (Recommended) / let agents revise remaining time directly. **Decided 28 Dec 2026: shown as the agent's claim, never counted.**
- **W-Q8 Visibility.** An agent reads its own mission only; the coordinator role reads across missions (Recommended) / every agent reads everything. **Answered 2026-12-26:** agents are to profit from what was learned in other projects. That goes through memory, not through the board: a lesson seen in two or more projects that passes a fixed screen and a second check is shared by itself, with a list and an undo; a private project gives nothing and receives nothing; a new project starts open. An agent's view of the board stays its own mission.

## 9. Risks

1. Two truths: agent notes drift from measured facts. Mitigation: provenance on every record; roll-ups from measured facts.
2. Token cost of the brief. Mitigation: size cap measured per harness; cursor deltas; detail by ref.
3. Over-building a tracker. Mitigation: no custom fields, no custom workflows, no text query language in the first slices; one umbrella row with nine thin slices.
4. A claim field on Task touching the plan digest. Mitigation: PV-28's digest filter first.
5. Prompt injection through notes. Mitigation: data only, caps, scrub, PV-36.
6. Harness variety. Mitigation: hand-back-only floor; MR-12 conformance suite.
7. Overlap with the in-flight hand-back gate work (fyq1594 and fyq1606): the six verbs reuse its hand-back record; no second format.

## 9b. Corrections from the Codex design review (2026-12-15, answer in .collab/reviews/CODEX-REVIEW-ledger.md)

Verdict CHANGES, five findings. The coordinator checked each against the code and documents; the sections above are not rewritten, these corrections override them.

1. **Transport from an isolated execution (P1, CONFIRMED).** ADR-0054 forbids an execution from reaching any local TCP port Archeus opens, and `api/origin.py` accepts only user-origin evidence on that route. The HTTP-plus-shim path in section 6.2 therefore works for people, the coordinator and user-opened sessions, not for an isolated dispatched execution. For a dispatched execution the six verbs go through the approved relay (the pipe path the hook and broker use), into the same validated Core commands. W-2 and W-3 must name that relay; the HTTP shim stays for authorised external clients. Owner answer W-Q4 stands for those clients.
2. **Claim settlement at execution end (P1, CONFIRMED).** Owner answer Q152 (fyq1477): a claim is consumed into the execution it starts and settled at every end, success included; a dispatch that ends blocked or waiting for approval releases it in the same transaction. Section 6.10 ("claim expires by lease") is wrong for Core-spawned executions: the lease sweep is only the backstop for a holder that is not an execution. W-6 acceptance cases: end settles the claim atomically; a blocked or approval-waiting dispatch releases it; a retry is not held by a dead holder.
3. **Pre-claim identity (P2, INFERRED).** An execution token exists only after dispatch (`work.py` dispatch, then credential injection in `manager.py`), so a pull worker has nothing to claim with. W-6 must define a bounded pre-claim worker identity (claim authority for READY tasks of one project only) and mint the task and execution capability atomically at admission. Open design point, not decided.
4. **Blocker and question semantics (P2, INFERRED, partly checked).** The task and execution machines have no state that means "running, waiting for an answer"; the mission machine has EXECUTING to BLOCKED. `work.py` releases BLOCKED tasks while the mission executes. W-3 must define a durable need and its resolution, and a guarded resume, and must separate a question that leaves the execution running (a note plus an Attention item) from a blocker (an edge). Until defined, W-3 ships `ask` as a note plus Attention item only.
5. **Proposal acceptance path (P2, CONFIRMED).** `work.edit_plan` requires approve authority and a mission in APPROVAL_REQUIRED with a PROPOSED plan. A proposal found while a mission is EXECUTING has no path. W-5 must define the authorised transition into revision and approval, what happens to live executions and claims, and how completed work is kept in the replacement plan (the replan machinery of PV-24 and PV-28 is the starting point). W-Q3 (agents propose, a person or coordinator accepts) stands.

Effect on the slices: W-2 (brief) and W-3 (notes) are unaffected in value but W-3 narrows to progress, findings and `ask`; W-5 and W-6 need their design settled first (items 2, 3, 5) before they are scheduled.

## 9c. Open design points from the Codex review: proposals (2026-12-15, not decided)

Scope: the three open points of section 9b (items 3, 4 and 5), each turned into options with a recommendation. The decisions of 23 Dec 2026 are in the table at the end (W-Q11 is open); no V2 production phase starts. The owner decides the items in the table at the end (W-Q9 to W-Q14). Code anchors were read at commit 5c7aa5962; line numbers may move. "PINNED" means read in the code or a document; "INFERRED" means a reading that no test has run.

Two anchors in the review differ from the tree and are corrected here: the mission edge EXECUTING to BLOCKED is at `archeus/core/domain/states.py:94` (the review says :132), and the non-user origin refusal is in `authorize_transport`, `archeus/api/origin.py:225-235`.

### 9c.1 Pre-claim identity and atomic admission (9b item 3)

**Problem.** A pull worker takes READY work. Today the only path to an execution is dispatch, and the execution token comes after dispatch. So a worker that has not been dispatched has nothing to claim with, and a claim has to create the execution it is for.

**PINNED, code:**

- `new_execution` (`archeus/core/application/work.py:79-108`) creates the Execution in INTENT, with `plan_id` and `plan_digest`. It is called only from `dispatch_task` (`work.py:328-381`, the return at `:381`), after the mission is EXECUTING, the plan is in force and the policy and router have judged the task.
- The hook token is minted by the manager after INTENT: `archeus/core/execution/manager.py:407` (`token = 'hook_' + ...`), injected into the process environment at `:448` (`ARCHEUS_HOOK_TOKEN`), and its digest stored by `X.prepare_process` at `:479` (`hook_token_hash`, written at `executions.py:376`).
- The hook is checked by digest comparison: `archeus/core/application/executions.py:1444-1446` (`token_hash` at `:72`).
- The broker grant is issued in the manager (`manager.py:540-578`). An address that is not a loopback port is refused at `:570-575` with the note "a pipe name, until a CLI can reach one". So the named-pipe path for execution-side callers is not built.
- The hook reaches Core through a file mailbox under the execution's home directory (`archeus/harnesses/hook.py:114` `_mailbox`, `:219-236` `run`, reading `ARCHEUS_HOOK_TOKEN` at `:221`). This is the one execution-to-Core channel that exists today that works without TCP.
- `Task` has no claim field. `Task` is at `archeus/core/domain/entities.py:1131`, `_FROZEN` at `:1141-1144`. A search of the tree for `claimed_by`, `lease_until` and `fence` finds nothing outside the notes.
- Owner decisions: Q141 put claim fields on Task, each with a generation number (`.collab/runs/owner-questions-r55.md:1522`). Q276 records that Q141 wins (`owner-questions-r55.md:1745`, answered 2026-12-12). The brief pointed to `owner-answers-r60.md` for Q276; that file does not contain Q276, it holds Q152. Q152 (`owner-answers-r60.md:75`): a claim is consumed into the execution it starts and settled at every end; a dispatch that ends blocked or waiting for approval releases it in the same transaction.
- Precedent for a fenced claim in the writer: `claim_launch` at `archeus/core/application/sessions.py:222-234` (a compare on `launch_seq`; the first request wins, the rest get `won: False`).
- ADR-0054 `docs/architecture/decisions/ADR-0054.md:31` (section 3, broker transport): the execution reaches Core through a named pipe, with no TCP listener and no loopback exemption.
- Origin: `authorize_transport` (`archeus/api/origin.py:225-235`) accepts only user-origin evidence, so an execution cannot use the HTTP route (already in 9b item 1).

**INFERRED:**

- A claim cannot be a bare row update. It must create the execution and the token digest in the same transaction, or a claimed task can exist with no way for its holder to prove it. This is an inference from the order above (INTENT is created before the token; the token digest is written at prepare time).
- A pulled task run by a process Core does not spawn has no manager watch. The manager's LOST rules (`executions.py:813`, `to_lost` map) assume a Core-spawned process with a pid and create time. An external execution would need liveness from the two signals of 6.3 (observed and reported), which do not exist for it yet.

**Options:**

| Option | What it is | Pro | Con |
|---|---|---|---|
| A-1 (Recommended) | The pre-claim identity is the existing `Session` row (`entities.py:1341`), which already has an identity, is never blocked (Q159) and can be linked to a mission. A project grant on the session lets it claim READY tasks of that project. The claim is one writer command: check READY, check the grant, set `claimed_by`, `lease_until`, `fence` (incremented), create the INTENT execution through `new_execution`, write the hook and broker digests in the same transaction, and return the token once. | No new identity kind; the token exists from admission; the fence follows `claim_launch`. | Needs a new execution kind with no manager spawn (an external execution), and its liveness rule. |
| A-2 | A long-lived, project-scoped worker token whose only verb is `claim`. | Simple for an external agent with no session. | A bearer token that can claim work; needs revocation, rate limits and its own scope test. More surface than A-1. |
| A-3 | No external pull. Pull is Core-side only: the engine picks READY tasks for an enabled harness and the claim records the engine as holder. | Smallest; no new identity; no external execution. | Does not give what W-Q2 approved (pull per project for agents). Only a partial answer. |

**Failure modes:**

- Two claims race for one task: the writer serialises them; the second gets "already claimed" (as 6.10).
- Token given out but process never starts: the INTENT rules already have `spawn_unconfirmed` to LOST (`states.py:164`); the lease must end an INTENT claim through the same rule.
- Stolen session token: bounded by the project grant and the policy and route checks, which still apply to the claimed execution. A claim is not an approval.
- A stale holder writes after its lease: the fence on every later claim action refuses it (Q141 gap r79-2 in the PV-24 note, `docs/research/2026-12-pv24-claim-lock-board-design-note.md:259-265`).

**Smallest test (W-6):** a claim by a session with a project grant creates exactly one INTENT execution and writes its hook digest in the same transaction; a second claim of the same task is refused and the fence is unchanged; a claim with no grant writes nothing.

### 9c.2 Blocker and question semantics (9b item 4)

**Problem.** A running agent says it is stuck or asks something. The machines have no state for "running, waiting for an answer", and the one blocked state the mission has is cleared by the next engine step.

**PINNED, code:**

- Mission: EXECUTING to BLOCKED on `block` (`archeus/core/domain/states.py:94`); BLOCKED to RESUMED on `unblock` (`:98`); RESUMED to EXECUTING on `redispatch` (`:100`), guarded by `guards.redispatch` (`archeus/core/domain/guards.py:251-256`, which passes only when `held_from` is in `PLAN_IN_FORCE`, `guards.py:26`).
- Task: RUNNING has edges to PAUSED, VERIFYING, READY and FAILED only (`states.py:142-146`). There is no RUNNING to BLOCKED edge. BLOCKED is reached from ROUTING (`:138`) and AWAITING_APPROVAL (`:141`); BLOCKED to READY on `unblock` (`:150`).
- Execution: no input-required state. RUNNING to AWAITING_APPROVAL on `hook_asked` (`states.py:167`) is an action approval for one tool call; `approval_answered` (`archeus/core/application/executions.py:1075-1090`) ends it ENDED_REJECTED on a rejection, and the manager resumes it on approval.
- `ready_tasks` (`archeus/core/application/work.py:310-326`) fires `unblock` on every BLOCKED task of the plan in force, on every call, and runs only while the mission is EXECUTING (`work.py:313`). It is called once per engine step (`archeus/core/engine.py:272`). So a task BLOCKED while its mission is EXECUTING is released at the next step.
- A route that needs approval at dispatch blocks the mission, not the task: the `ask` branch of `dispatch_task` fires `missions._fire(... 'block' ...)` with "waiting for your approval" (`work.py`, inside `dispatch_task`, 328-381).
- `_respond` (`executions.py:829-850`): ENDED_OK goes to verifying; ENDED_REJECTED fails the task; an uncharged end (`charged` False) retries.
- Attention is a read over rows (`archeus/core/application/attention.py:1-12`), with kinds listed at `:19` (approval, verification, mission, knowledge, drift, automation, account). No "question" kind exists.
- Conversation has a "question" intent kind (`archeus/core/application/conversation.py:548`, `:563`). That is the user's question to Archeus, not an agent's.

**INFERRED:** a need recorded as a task BLOCKED while the mission runs would be released by the next `ready_tasks`, so as coded the need is never durable. This matches the Codex finding. Whether any code path puts a task into BLOCKED while its mission is EXECUTING was not found by search (the only task-level BLOCKED producers found are ROUTING and AWAITING_APPROVAL, and both fire with the mission blocked).

**Proposed split.** A question does not change any state. A blocker is a durable row with an edge.

- **Question:** a `WorkNote` of kind `question` and an Attention item of a new kind `question` (a read over the note, `attention.py:19`). Execution and task stay RUNNING. The answer reaches the agent only through its next brief or a later dispatch, because no harness the project runs reads an answer mid-process (INFERRED from the harness list; not checked for each harness).
- **Blocker:** a `Need` row (kind, `task_id`, `execution_id`, state OPEN or RESOLVED, `resolved_by`, resolution text). Opening a need ends the execution with a new uncharged stop reason, releases the claim in the same transaction (Q152), moves the task RUNNING to BLOCKED on a new edge, and moves the mission EXECUTING to BLOCKED on the existing `block` edge. Resume is guarded: `unblock` for the task and the mission passes only when no need of the mission is OPEN; `ready_tasks` skips a task with an OPEN need.

**Options:**

| Option | What it is | Pro | Con |
|---|---|---|---|
| B-1 (Recommended) | Question as note and Attention item (no edge). Blocker as Need row, ends the execution, new task edge RUNNING to BLOCKED, guarded resume. | Each meaning has its own record; no process held idle; reuses the uncharged-end path (`_respond` at `executions.py:843-846`). | Two new things (Need row, task edge); answers reach the agent only on its next run. |
| B-2 | Blocker keeps the process alive in a new execution state AWAITING_INPUT, a mirror of AWAITING_APPROVAL. | The agent keeps its context and answer arrives without a restart. | An idle live process per blocker; the manager, LOST rules and stop paths all need the new state; more edges than B-1. |
| B-3 | Reuse AWAITING_APPROVAL for blockers, with a kind `answer`. | No new execution state. | An approval expiry or rejection would then end the execution: the approval clock decides a question it should not decide (`approval_answered`, `executions.py:1075-1090`). Rejected. |

**Failure modes:**

- A blocker that re-opens on every run with no charge: bound the uncharged retries by the count of Need rows per task (value is an owner choice, see W-Q11 note).
- Resume with the need still OPEN: refused by the guard; must be tested, because the unconditional `unblock` at `work.py:322-326` is the current behaviour.
- Mission cancelled with an OPEN need: `BLOCKED` to CANCELLED exists (`states.py` mission table); the need closes as cancelled.
- A question nobody answers: the Attention item stays; no timeout is proposed.
- A need on a task of a superseded plan (after a replan): closed by the replan (see 9c.3).

**Smallest test:** W-3 pins the question path: a question adds a note and an Attention item and leaves the execution and the task RUNNING. The blocker path (Need row, edge, guarded resume) is W-3 only after W-Q11 is answered; until then W-3 ships the question path alone, as 9b item 4 says. The guarded resume test: `unblock` of a mission with an OPEN need is refused and the task stays BLOCKED.

### 9c.3 Proposal acceptance during EXECUTING (9b item 5)

**Problem.** A proposal (W-Q3: agents propose, a coordinator or a person accepts through a plan edit) can be found while a mission is EXECUTING with live executions. There is no path from there to a revised plan.

**PINNED, code:**

- `edit_plan` (`archeus/core/application/work.py:241`) requires the mission in APPROVAL_REQUIRED (`:257`) and the plan PROPOSED and in force (`:258`). It then calls `request_changes` (APPROVAL_REQUIRED to PLANNING) and proposes the next version.
- Mission edges into REPLANNING from a running mission: EXECUTING to REPLANNING only on `task_failed_retryable` (`states.py:97`), guarded by a FAILED task with attempts used up and a class not in `NOT_RETRYABLE` (`guards.py:23`, `:231-238`). VERIFYING to REPLANNING on `verification_failed` (`states.py:107`); REVIEWING to REPLANNING on `changes_requested` (`:110`); FAILED to REPLANNING on `replan` (`:102`). No edge carries an accepted proposal.
- Pause does not reach replanning. EXECUTING to PAUSED (`states.py:95`), then RESUMED, then EXECUTING by `redispatch` (`guards.py:251-256`). The `redispatch_before_plan` edge (`states.py:101`) is taken only when `held_from` is not EXECUTING or VERIFYING.
- Replan budget: `propose_plan` judges it first from REPLANNING (`work.py:136-163`, `:161-163`); the guard is `guards.replan_budget_exhausted` (`guards.py:223-228`); `max_replans` defaults to 2 (`archeus/core/application/commands.py:79`).
- Keys: `edit_plan` re-keys tasks t1 to tN per version (`work.py:282`). `ready_tasks` reads only the tasks of the plan in force (`work.py:310-316`). A SUCCEEDED task of the old plan is therefore invisible to the new plan, and would run again.
- A superseded plan's task cannot be dispatched (`dispatch_task`, "the task belongs to a superseded plan", `work.py:336-339`). Its live execution still ends through `_respond`, which acts only while the task is RUNNING (`executions.py:834`).
- Stop: `stop` (`executions.py:867-880`) takes a stop reason from `entities.STOP_REASONS`; a blocking reason is refused there. Stopping an ended execution is an invalid transition, so a stop may arrive after the end.
- Claims: a superseded plan's claim has no rule yet (9b item 2 covers ends; this covers replan).

**INFERRED:** the only way a running mission gets a revised plan today is failure, verification or review. An accepted proposal has no edge, so the honest answer for W-5 is a new edge, plus rules for live work.

**Options:**

| Option | What it is | Pro | Con |
|---|---|---|---|
| C-1 (Recommended) | A new guarded mission edge EXECUTING to REPLANNING on `proposal_accepted` (the guard: the proposal is ACCEPTED by a principal with approve authority). In one transaction: stop each live execution of the mission with a new uncharged stop reason `replan`; release its claim (Q152); carry each SUCCEEDED task into the new plan with a `carried_from` link, and make `ready_tasks` count a carried SUCCEEDED task as done; then `propose_plan` from REPLANNING, and the normal plan gate (`plan_needs_approval`) and `edit_plan` or `approve` follow as today. Old RUNNING tasks of the superseded plan go to a terminal state. | Keeps completed work; uses the existing replan and approval path; one edge. | Needs the carry link, the new stop reason and the superseded-task rule; all three are new code. |
| C-2 | Hold the proposal in PROPOSED with an Attention item until the mission reaches a safe point (VERIFYING, PAUSED or BLOCKED), then accept. | Less live-work handling at accept time. | Still needs a PAUSED to REPLANNING edge, which does not exist; a mission that never reaches a safe point holds the proposal forever. |
| C-3 | Cancel the mission and create a new one with the revised plan. | No new edge. | Loses mission history and the links of completed work; a new mission id. Only for an emergency. |

**Failure modes:**

- Stop races the execution's own end: the end wins, the stop is an invalid transition and must be treated as done, not as a failure.
- A hand-back that arrives after the replan: `_respond` changes nothing unless the task is RUNNING (`executions.py:834`), so a superseded RUNNING task must be closed in the replan transaction, or it stays RUNNING forever.
- Carry of a task whose output changed: the carried SUCCEEDED task keeps its verification; a task whose objective changed in the new plan must not carry (compare the frozen contract, `Task._FROZEN` at `entities.py:1141`).
- Replan budget spent by a proposal: see W-Q14.

**Smallest test (W-5):** a proposal accepted while EXECUTING stops the live execution with stop reason `replan`, the task of the superseded plan is not RUNNING afterwards, and the new plan's `ready_tasks` does not re-run a carried SUCCEEDED task. A proposal alone, not accepted, leaves the mission and the plan unchanged (the 9b rule). W-5 depends on W-6 for the claim release.

### 9c.4 Owner questions (only the owner can decide)

| Id | Question | Options (recommended first) | Blocks |
|---|---|---|---|
| W-Q9 | Which identity may pull READY work from outside Core's spawn? | A-1 a project-granted Session (Recommended) / A-2 a claim-only worker token / A-3 Core-side pull only **Decided 23 Dec 2026: A-1, a project-granted Session.** | W-6 |
| W-Q10 | May a pulled task run as a process Core does not spawn (an external execution with a Core-issued token)? | Yes, with a liveness rule from the two signals (Recommended, needed for W-Q2 pull) / no, Core always spawns; pull is Core-side only / no pull at all **Decided 23 Dec 2026: yes, with the liveness rule, and only in projects where the owner turned pull on; the task goes back when the session stops responding.** | W-6 |
| W-Q11 | Is a question a note with an Attention item (no state), and does a blocker end the execution? | Question as note and Attention; blocker ends the execution with a Need row (Recommended) / blocker keeps the process alive in an AWAITING_INPUT state / no blocker kind **Decided 28 Dec 2026: yes. A blocked agent ends its run, the need is a row in the attention list and the answer starts a new run; a question that does not block is a note and an attention item.** | W-3 (blocker part), W-6 |
| W-Q12 | Who resolves a Need and so releases a blocked task? | A person with approve authority (Recommended) / the coordinator role / any device with control scope **Decided 23 Dec 2026: a person with approve authority.** | W-3 blocker part |
| W-Q13 | When a proposal is accepted during EXECUTING, what happens to live work? | Stop live executions with an uncharged reason and carry completed work (Recommended) / hold acceptance until a safe point / cancel and restart the mission **Decided 23 Dec 2026: stop live executions uncharged and carry completed work.** | W-5 |
| W-Q14 | Does an accepted proposal count against `max_replans`? | Yes, it is a replan (Recommended: the budget stays honest) / no, a separate budget of proposals / no budget **Decided 23 Dec 2026: yes, it counts as a replan.** | W-5 |

With W-Q11 decided, both paths of W-3 are settled as a design. Building them still needs PV-49 to be authorised.


## 10. Not checked

- Web sources were read as search excerpts (not whole pages) on 2026-12-14; Beads' current storage model, MCP's exact task fields, OTel attribute lists, Azure WorkItemSnapshot and Jira workflow conditions were not read from the primary pages. Confirm before an ADR cites them.
- No code was written and no test was run for this note; code references were read in the tree at `aa617c23d` and may move.
- The size of the brief, the rate caps and the lease length are placeholders until measured.
- The 2026-12 agent-practice scan (`2026-12-agent-practice-scan-r1.md`) and the PV-39 note were used through their summaries in the backlog, not re-read in full.

## 11. Sources

- Linear, Jira terminology: https://linear.app/docs/jira-terminology-translated ; Linear agents: https://linear.app/developers/agents , https://linear.app/developers/agent-interaction , https://linear.app/docs/agents-api , https://linear.app/developers/agent-best-practices
- Atlassian, logging work: https://confluence.atlassian.com/jirasoftware/logging-work-on-issues-1688902964.html ; Jira link JQL threads: https://community.atlassian.com/forums/Jira-questions/JQL-for-Blocking-Issues/qaa-p/1366062
- Microsoft Learn, Kanban: https://learn.microsoft.com/en-us/azure/devops/boards/boards/kanban-overview?view=azure-devops ; WIQL: https://learn.microsoft.com/azure/devops/boards/queries/wiql-syntax ; Analytics links: https://learn.microsoft.com/en-us/azure/devops/report/extend-analytics/work-item-links
- GitHub, mission control: https://github.blog/changelog/2025-10-28-a-mission-control-to-assign-steer-and-track-copilot-coding-agent-tasks/ ; session tracking: https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/track-copilot-sessions ; commit trace: https://github.blog/changelog/2026-03-20-trace-any-copilot-coding-agent-commit-to-its-session-logs
- Claude Code, agent teams: https://code.claude.com/docs/en/agent-teams ; todo and task tracking: https://code.claude.com/docs/en/agent-sdk/todo-tracking
- Beads: https://github.com/steveyegge/beads ; Thoughtworks Radar entry: https://www.thoughtworks.com/en-ca/radar/tools/beads
- MCP tasks: https://modelcontextprotocol.io/specification/2025-11-25/basic/utilities/tasks ; https://modelcontextprotocol.io/seps/1686-tasks.md
- A2A task states (SDK and spec excerpts): https://owulveryck.github.io/agenthub/docs/howto/a2a_protocol/work_with_task_lifecycle ; specification as cited in `2026-12-agent-coordination-research.md` F10
- OpenHands: https://arxiv.org/pdf/2407.16741v3 ; https://arxiv.org/pdf/2511.03690
- OpenTelemetry GenAI agent spans: https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-agent-spans/ ; Honeycomb agents: https://docs.honeycomb.io/send-data/use-cases/agents.md ; Langfuse: https://langfuse.com/blog/2024-07-ai-agent-observability-with-langfuse
- Leases and queues: https://hackernoon.com/skip-locked-vs-redis-when-should-you-use-a-database-queue ; https://docs.rs/crate/ferro-queue/0.2.60/source/src/db.rs ; Temporal activity timeouts: https://docs.temporal.io/develop/python/activities/timeouts
- Flow metrics: https://www.atlassian.com/agile/project-management/kanban-metrics ; https://www.scrum.org/resources/blog/4-key-flow-metrics-and-how-use-them-scrums-events
- Repository: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (section 5, PV-17, PV-23 to PV-48), `docs/research/2026-12-pv24-claim-lock-board-design-note.md`, `docs/research/2026-12-mission-roadmap-design-note.md`, `docs/research/2026-12-pv23-state-vocabulary-design-note.md`, `docs/research/2026-12-agent-coordination-research.md`, `docs/research/2026-12-pv28-mission-cards-design-note.md`.
