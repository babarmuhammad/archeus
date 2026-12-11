# V1.x and V2 card index for the 2026-12-12 design notes

Date: 2026-12-12. Status: INDEX (read-only, no code changed, no commit, no network). Scope: the cards proposed in six design notes of 2026-12-12, plus the MR cards from the mission roadmap note that the new cards depend on.

Restated goal (own words): one ordered list of every card in the six notes, so the next phase can be scheduled. For each card: version, size, what it depends on, which files it touches and which owner answer or parked question it rests on. Then the dependency order, the cards blocked on a parked question, the places where two cards touch the same file or record, the dependencies that no card builds, and the size totals per version. No card is invented; where a note's claim could not be matched to a card, it is listed as a gap.

Estimate before start (visible, active hours): low 1.5 / likely 2.5 / high 4.

Sources: the six notes and the mission roadmap note in `docs/research/` (listed in section 7), `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (PV row status), and the owner files `.collab/runs/owner-answers-r60.md` (Q157-Q199 lines, grep) and `.collab/runs/owner-questions-r55.md` (Q206-Q215 lines, grep). No code file was opened for this index; every fact below comes from the notes and their cited lines.

Size convention: S = 0.5 d, M = 1.5 d, L = 3 d, unless the note gives hours. Where a note gives hours (SQ-1..SQ-5, BQ-1..BQ-8) those hours are used. Day totals use 8 active hours per day (stated assumption).

Question status: "Answered" = a line in `owner-answers-r60.md`. "BLOCKED Q-n" = the card rests on a parked question in `owner-questions-r55.md` (Q206-Q210, Q212-Q215, which the notes park while the owner is away). Q200-Q205 and Q211 are fyq triage items and do not touch any card here.

---

## 1. Card table (ordered by note, then id)

Dropped: SQ-6 (display-only TUI formatter) is dropped by Q190. It is not counted.

| id | title | version | size | depends on | files touched (repo-relative) | owner answer or parked Q |
|---|---|---|---|---|---|---|
| PQ-1 | MissionQuestion record: entity, persistence, ask and answer via work.py, read route | V1.x | M 1.5 d | none | archeus/core/domain/entities.py, persistence registration and migration, archeus/core/application/work.py, archeus/api/routes.py, archeus/api/schemas.py | Q180 (answered), Q173 |
| PQ-2 | Intake loop and settle gate (plan settle refused while an intake question is open) | V1.x | M 1.5 d | PQ-1 | archeus/core/domain/guards.py, archeus/core/application/planning.py, archeus/core/domain/states.py (trigger facts only) | Q181 (answered), Q180 |
| PQ-3 | Execution plan fields (plan_state, plan_digest, plan_text) and worker submit | V1.x | S 0.5 d | none | archeus/core/domain/entities.py (Execution), persistence and migration, archeus/core/application/work.py | Q183 (answered), Q182 |
| PQ-4 | Coordinator review: approve or refuse a worker plan against its card | V1.x | M 1.5 d | PQ-3; RQ-3 (cited as "PV-44 RS-2 brief line", see section 4 D4) | archeus/core/application/work.py, archeus/core/domain/guards.py (coordinator actor for worker_plan) | Q183, Q174 |
| PQ-5 | Hook gate: first write-class call denied until plan approved | V1.x | S 0.5 d | PQ-4 | archeus/core/application/executions.py (serve_hook), hook tests | Q182 (answered) |
| PQ-6 | Scope change raises an owner question (intake-kind row, kind scope) | V1.x | S 0.5 d | PQ-1, PQ-4 | archeus/core/application/work.py (review), archeus/core/application/executions.py | Q174, Q183 |
| PQ-7 | Brief line and `archeus plan submit` verb (worker round trip) | V1.x | S 0.5 d | PQ-5; RQ-3 (cited as "PV-44") | brief template (outside archeus/, not read), archeus/cli/main.py, archeus/cli/_api.py | Q183 (answered) |
| PQ-8 | Read-only display of intake Q&A and plan_state | V1.x | S 0.5 d | PQ-1, PQ-3 | archeus/cli/tui/screens.py, archeus/cli/tui/app.py, archeus/cli/gui.py | Q173 (V2 conversational UI is not a card here) |
| RQ-1 | Intake gate in apply_intent: ask for a yes on an uncertain or large reading; choose applies the stored proposal | V2 | M 1.5 d | none | archeus/core/application/conversation.py (apply_intent, choose, _pending_clarification) | Q169 (answered), Q184 (answered) |
| RQ-2 | Rule constants (INTENT_CONFIRM_BELOW 0.6, INTENT_CONFIRM_ITEMS 6) and restatement text | V2 | S 0.5 d | RQ-1 | archeus/core/application/conversation.py (constants beside _commit), test | Q184 (answered) |
| RQ-3 | Brief builder: send Task.objective and the `Goal:` instruction | V1.x | S 0.5 d | none | archeus/core/execution/manager.py (prompt about line 419), test with archeus/harnesses/fake.py | Q170, Q187 (answered) |
| RQ-4 | Restated goal on Execution: goal_restatement, missing line flagged | V1.x | M 1.5 d | RQ-3, PQ-3 | archeus/core/domain/entities.py (Execution, same migration as PQ-3), persistence, archeus/core/execution/manager.py (_collect), archeus/core/application/executions.py (summary write) | Q185, Q186 (answered) |
| RQ-5 | Coordinator review input: PQ-4 compares goal_restatement with Task.objective and title | V1.x | S 0.5 d | RQ-4, PQ-4 | archeus/core/application/work.py, archeus/core/domain/guards.py | Q185, Q186, Q183 (answered) |
| SQ-1 | Declare owner_summary_style (default off); status reply end to end | V2 | 3 h (note) | none | claude_sessions/config.py, archeus/core/ports.py, archeus/core/application/conversation.py (_status), new formatter module, one test file | Q188, Q191, Q171 (answered) |
| SQ-2 | Style on the answer reply: style paragraph in intent prompt, question path only | V2 | 3 h (note) | SQ-1 | archeus/core/brain/intent.py, archeus/core/application/conversation.py (_reply), test | Q189 (answers in a later card), Q171 |
| SQ-3 | Style on the job notification (next action, matter-of-fact failure text) | V2 | 1.5 h (note) | SQ-1 | claude_sessions/notify.py, test | Q189, Q171 |
| SQ-4 | Hard guard: planner, intent JSON, reviewer, executions summary never get the flag | V2 | 1.5 h (note) | SQ-1, SQ-2 | tests, formatter allowlist | Q171 (hand-backs keep fixed fields) |
| SQ-5 | Settings toggle end to end through the GUI API | V2 | 2 h (note) | SQ-1 | claude_sessions/gui.py, GUI settings handler (not opened), client settings component (not opened), test | Q188 (answered) |
| AQ-1 | Task.e2e_check and Task.away_safe stored and read back; old plans keep their digest | V1.x | S 0.5 d | none (PV-28 field table is a note section, not a card) | archeus/core/domain/entities.py (Task, _FROZEN, _TYPED), migration, archeus/api/schemas.py, archeus/api/routes.py | Q197 (answered), Q199 (answered) |
| AQ-2 | Planner refuses a code task with no e2e_check, or a check path outside touches | V1.x | S 0.5 d | AQ-1 | archeus/core/planning/validate.py (problems), archeus/core/application/work.py | Q199 (answered) |
| AQ-3 | Dispatch holds an unattended, non-away-safe task while the mission has an open question | V1.x | M 1.5 d | AQ-1, PQ-1 | archeus/core/application/work.py (dispatch_task), archeus/core/application/authorization.py (reads only) | Q197, Q198 (answered) |
| AQ-4 | Scheduled automation on a mission with an open question records `held` | V1.x | S 0.5 d | AQ-3 | archeus/core/application/automations.py (fire_due) | Q198 (answered) |
| AQ-5 | TUI and GUI show the away-safe chip and "held: owner question open" | V2 (as the note says, although V1.x in its order line) | S 0.5 d | AQ-3, PQ-8 | archeus/cli/tui/screens.py, archeus/cli/gui.py | Q197, Q198 (answered) |
| BQ-1 | User stop writes a SAVE flag, not STOP; kill at SAVE_CONFIRM_S with saved false if no commit | V1.x | M 4 h (note) | none | archeus/core/execution/manager.py (_control, constant), archeus/node/local.py (FLAGS), archeus/harnesses/hook.py (flag read), tests | BLOCKED Q206 (timeout, parked; note proposes 120 s) |
| BQ-2 | Hook denies with the save request, allows only git add and commit in the workdir; commit read by HEAD, saved true | V1.x | M 4 h (note) | BQ-1 | archeus/harnesses/hook.py (answer and allow list), archeus/core/execution/manager.py (HEAD check), tests | BLOCKED Q207 (what counts as saved, parked) |
| BQ-3 | Estop, limit and disarmed keep the immediate kill (no SAVE phase) | V1.x | S 2 h (note) | BQ-1 | archeus/core/execution/manager.py (_control) | Rides on Q206 through BQ-1 (BLOCKED transitively) |
| BQ-4 | Outage is its own failure class `harness`; a 429 stays `limit` | V1.x | S 2 h (note) | none | archeus/harnesses/claude_code/adapter.py (collect_result, markers), archeus/core/domain/entities.py (FAILURES) | none (not in a parked question) |
| BQ-5 | Breaker-tripping harness failure hands off to the named backup from the checkpoint | V1.x | L 8 h (note) | BQ-4 | archeus/core/application/executions.py (HANDOFF_CAUSES, request_handoff, record_handoff), archeus/core/domain/entities.py (STOP_REASONS), archeus/core/execution/manager.py (_collect, _maybe_handoff), tests | BLOCKED Q209 (when a harness counts as out, parked) |
| BQ-6 | Backup harness named in resource preferences; router takes the first installed backup | V1.x | M 4 h (note) | BQ-5 | archeus/core/domain/entities.py (RESOURCE_PREFERENCE_KEYS), archeus/core/application/resources.py, archeus/core/routing/router.py | BLOCKED Q208 (where the backup is named, parked) |
| BQ-7 | Backup refused when its account is not allowed for the project, or the hop loops | V1.x | S 2 h (note) | BQ-6 | archeus/core/application/executions.py (chain walk), archeus/core/application/resources.py (terms_permit) | BLOCKED Q210 (account on backup, parked) |
| BQ-8 | Quota wait-and-resume: red test for limit mid-run, reset, resume with no lost work | V1.x | M 4 h (note) | none | tests; archeus/core/application/resources.py (route_wait) and executions.py (account_limited) only if red | none (may already pass) |
| SQQ-1 | Shared report parser for Goal, Decisions taken, Next steps; values stored on Execution and read back | V1.x | M 1.5 d | RQ-3, RQ-4, PQ-3 (MR-4 not declared, see section 4 D5) | new shared parser module (name not fixed), archeus/harnesses/claude_code/adapter.py (before the 2000 cut), archeus/harnesses/base.py (ExecutionResult), archeus/core/domain/entities.py (Execution), archeus/core/execution/manager.py (_collect), archeus/api/routes.py | BLOCKED Q214 (parse full text before the cut, parked; Recommended option is what the note assumes) |
| SQQ-2 | Incomplete hand-back gate: status report_invalid or report_missing, accept refused, waiver with reason | V1.x | M 1.5 d | SQQ-1 | archeus/core/application/executions.py (status write), archeus/core/domain/guards.py (accepted, line 256), archeus/core/application/commands.py (accept, line 551), archeus/api/routes.py (waiver route) | BLOCKED Q213 (incomplete hand-back, parked; MR-4 text says "rejected", see section 3 C3) |
| SQQ-3 | Side question from the lane: ask route stores a MissionQuestion kind side with execution_id; run stays RUNNING | V1.x | M 1.5 d | PQ-1 | archeus/core/domain/entities.py (MissionQuestion, plus execution_id), migration, archeus/core/application/work.py, archeus/api/routes.py, archeus/api/schemas.py | Q212 (parked; the note's list of held cards does not include SQQ-3, see section 3 C4) |
| SQQ-4 | Deliver an open side question once, as a deny at the next tool boundary; run keeps going | V1.x | M 1.5 d | SQQ-3, PQ-5 (pattern) | archeus/core/application/executions.py (serve_hook, before the policy judge), archeus/core/domain/entities.py (delivered_at), hook tests | BLOCKED Q212 (how a side question reaches the agent, parked) |
| SQQ-5 | Owner answer delivered once at the next tool boundary; second answer refused | V1.x | S 0.5 d | SQQ-4 | archeus/core/application/work.py (answer), archeus/core/application/executions.py (serve_hook), archeus/api/routes.py | BLOCKED Q212 |
| SQQ-6 | Lane shows the side question as a question, with peek and reply box, not as an approval | V1.x | M 1.5 d | SQQ-3, PV-29 (no card builds it, see section 4 D1) | clients/app/src/surfaces/Attention.tsx, clients/app/src/state/presentation.ts, archeus/cli/tui/_tables.py, the read route of SQQ-3 | Q212 (parked; not held by the note's list) |
| SQQ-7 | Agent-side side question: CLI verb `archeus question ask` (a Bash call, not a write) | V1.x | S 0.5 d | SQQ-3, PQ-7 (verb pattern) | archeus/cli/main.py, archeus/cli/_api.py, archeus/core/application/work.py | BLOCKED Q215 (agents asking side questions, parked) |

Dependency-only rows (MR cards from the mission roadmap note; not in the six notes; sizes are the roadmap note's own, not counted in any total):

| id | title | version | size | relation to the new cards |
|---|---|---|---|---|
| MR-1 | Phase and estimate records | V1.x (Q157) | M | AQ-1 keeps "old plan digest unchanged" and MR-1 says the same; both touch the Task/plan digest (section 3 C15). PQ-1 cites MR-1 as the migration pattern. |
| MR-2 | Enforce baseline before work | V1.x | S | AQ-3 and MR-2 both add an early return to dispatch_task (archeus/core/application/work.py); not declared (section 3 C8). |
| MR-3 | Durable active intervals | V1.x | M | BQ-5 creates a continuation execution; interval accounting across the hand-off is not declared (section 4 D5). |
| MR-4 | Structured hand-back and time record | V1.x (Q157) | M | SQQ-1 is the "new shared report parser" that MR-4 names. MR-4 depends on MR-1 and MR-3. SQQ-1's Depends column does not list MR-4 (section 4 D5). |
| MR-8 | Claude task contract gate | V1.x | M | PQ-5 and BQ-2 both change hook gating (archeus/harnesses/hook.py and serve_hook); MR-8 changes hook.py too; not declared (section 3 C5). |

---

## 2. Dependency order (topological) and parallel groups

Each wave can start after the previous wave's dependencies are merged. Cards in the same wave with no shared file can run in parallel. BLOCKED cards are listed in their wave and cannot start until the named question is answered.

Wave 0 (no card dependencies):
- Parallel group A (V1.x, no shared file): PQ-1, PQ-3, RQ-3, AQ-1, BQ-4, BQ-8.
- Parallel group B (V2): RQ-1, SQ-1.
- BLOCKED: BQ-1 (Q206).

Wave 1:
- PQ-2 (after PQ-1); PQ-8 (after PQ-1, PQ-3); PQ-4 (after PQ-3, RQ-3); RQ-4 (after RQ-3, PQ-3); SQQ-3 (after PQ-1; see the Q212 note in section 3 C4).
- AQ-2 (after AQ-1); AQ-3 (after AQ-1, PQ-1).
- RQ-2 (after RQ-1); SQ-2, SQ-3, SQ-5 (after SQ-1).
- BQ-5 (after BQ-4; BLOCKED Q209); BQ-2 (after BQ-1; BLOCKED Q207); BQ-3 (after BQ-1; BLOCKED transitively by Q206).

Wave 2:
- PQ-5 (after PQ-4); PQ-6 (after PQ-1, PQ-4); RQ-5 (after RQ-4, PQ-4).
- SQ-4 (after SQ-1, SQ-2); AQ-4 (after AQ-3); AQ-5 (V2; after AQ-3, PQ-8).
- SQQ-1 (after RQ-3, RQ-4, PQ-3; BLOCKED Q214); SQQ-6 (after SQQ-3; PV-29 missing, section 4 D1).
- BQ-6 (after BQ-5; BLOCKED Q208).

Wave 3:
- PQ-7 (after PQ-5, RQ-3).
- SQQ-4 (after SQQ-3, PQ-5; BLOCKED Q212).
- SQQ-2 (after SQQ-1; BLOCKED Q213).
- BQ-7 (after BQ-6; BLOCKED Q210).

Wave 4:
- SQQ-5 (after SQQ-4; BLOCKED Q212).
- SQQ-7 (after SQQ-3, PQ-7; BLOCKED Q215).

Counts: wave 0 = 9 (8 open, 1 BLOCKED), wave 1 = 14, wave 2 = 9, wave 3 = 4, wave 4 = 2. Total 38.

Cards BLOCKED by a parked question (11, plus 2 at risk):
- BQ-1 (Q206), BQ-2 (Q207), BQ-3 (through BQ-1, Q206), BQ-5 (Q209), BQ-6 (Q208), BQ-7 (Q210).
- SQQ-1 (Q214), SQQ-2 (Q213), SQQ-4 (Q212), SQQ-5 (Q212), SQQ-7 (Q215).
- At risk, not listed as held by the note: SQQ-3 and SQQ-6 (Q212; if option 3 "defer PV-39" is chosen both go).
- The BQ questions are mapped to cards by topic here; the note does not map them itself.

Not blocked by any open question: 27 cards (all PQ, RQ, SQ, AQ cards, plus BQ-4, BQ-8).

Critical path (longest chain, 5 cards): PQ-3 → PQ-4 → PQ-5 → SQQ-4 → SQQ-5. Second longest (4): RQ-3 → RQ-4 → SQQ-1 → SQQ-2; BQ-4 → BQ-5 → BQ-6 → BQ-7.

---

## 3. Overlaps: cards on the same file or record

C1. Execution record fields (PQ-3, RQ-4, SQQ-1). PQ-3 adds plan_state, plan_digest, plan_text; RQ-4 adds goal_restatement; SQQ-1 adds decisions_taken and next_steps. The notes say RQ-4 and SQQ-1 share PQ-3's migration. Conflict if they land as separate migrations in parallel; resolve by one migration merged first, or serialize. Also: the note calls PQ-3's digest "sha256 of the plan text", while Plan already has a digest (entities.py:1030-1034, per the mission roadmap note); the two names collide and one should be renamed. Separately, MR-4 defines a `TaskHandback` record, while SQQ-1 stores the same fields on Execution: the record shape is not decided (owner decision needed; not parked).

C2. Goal parse (RQ-4 and SQQ-1). RQ-4 puts the Goal parse in `_collect`; SQQ-1 moves it into the shared parser so `_collect` only calls it. Not a conflict in logic, but SQQ-1 rewrites RQ-4's code, so RQ-4's red test must still pass after SQQ-1. Declared order is right (SQQ-1 depends on RQ-4).

C3. Hand-back rule text (MR-4, Q186, SQQ-2, Q213). MR-4's red test says a hand-back without the fields "is rejected". Q186 (answered) says "flagged, the coordinator decides, no automatic block". SQQ-2 implements "accept refused until a waiver", which is neither. Q213 (parked) is the open choice; the text of MR-4 must be aligned with whatever Q213 decides.

C4. MissionQuestion kind and the hold rule (PQ-1, PQ-2, PQ-6, SQQ-3, AQ-3, AQ-4). PQ-1 defines kind intake and scope; SQQ-3 adds kind side and execution_id; SQQ-4 adds delivered_at. PQ-2's settle gate reads intake only (correct). AQ-3's hold rule reads "the mission has an open question" with no kind filter. So an open side question would hold unattended automations and loop work (AQ-3), which the owner did not decide. Not in any parked question. Recommendation for the owner: state in AQ-3 which kinds hold, or accept that all kinds hold. Separately, SQQ-3 is not in the note's list of cards held by Q212, though Q212 option 3 would remove it.

C5. Hook gate ordering in executions.py serve_hook (PQ-5, SQQ-4, SQQ-5, and BQ-2 in hook.py). PQ-5 denies every write-class call until the plan is approved; SQQ-4 denies the next tool call (reads included) with the side question; SQQ-5 denies once with the answer; BQ-2 allows git add and commit under SAVE. No card states the order of these checks. Two effects: (a) under PQ-5, an unapproved worker's git commit is a write and would be denied during BQ-2's save window, so the save cannot succeed; (b) a side question's one-time delivery can be consumed by a call that PQ-5 denies anyway. Needs a precedence rule; not parked. MR-8 also changes hook gating (section 4 D5).

C6. Brief text (RQ-3 in manager.py, PQ-7 in the brief template). Both add lines to the worker brief; the PV-44 row says the manual brief template already has the restatement line. Order: RQ-3 first, then PQ-7 adds the submit line. Low risk, but two places hold the brief wording.

C7. Dispatch guards in work.py dispatch_task (AQ-3, plus MR-2 undeclared). Both add an early return in the same function. Order them and test the combined early-return shape.

C8. "harness" literal in two enums (BQ-4, BQ-5). BQ-4 adds failure class `harness` to FAILURES (entities.py:1095); BQ-5 adds `harness` to STOP_REASONS (entities.py:1077) and HANDOFF_CAUSES (executions.py:842). Same word, different meaning. Rename one before both are built.

C9. Stop path (BQ-1, BQ-3) and manager `_collect` (RQ-4, SQQ-1, BQ-5). BQ-1 and BQ-3 both change `_control`; RQ-4, SQQ-1 and BQ-5 all change `_collect` (BQ-5 adds `_maybe_handoff`). These are hot functions; serialize the merges.

C10. Task digest (AQ-1 and MR-1). Both add fields to the frozen Task contract and both assert "old plan digest unchanged". Only one should own that test.

C11. TUI and GUI task row (PQ-8, AQ-5, and SQQ-6 in Attention.tsx and _tables.py). PQ-8 and AQ-5 both edit the task row in archeus/cli/tui/screens.py and archeus/cli/gui.py; AQ-5 depends on PQ-8 (declared). SQQ-6 adds a lane item in _tables.py, which PQ-8 does not list. MR-10 (undeclared) also edits screens.py.

C12. Routes file (PQ-1, AQ-1, SQQ-1, SQQ-2, SQQ-3, SQQ-5 all edit archeus/api/routes.py and schemas.py). Not a logic conflict; serialize or rebase in order.

C13. conversation.py (RQ-1, RQ-2 in V2; SQ-1 in _status; SQ-2 in _reply and intent prompt). Different functions. SQ-1's design note says the formatter runs at _status and _reply, but SQ-1's card covers only _status; _reply is SQ-2's card. Consistent in practice, but the SQ-1 card text should say so.

C14. Hook file (hook.py): PQ-5 uses serve_hook (executions.py) and BQ-1/BQ-2 use hook.py flags. Same file group as C5.

C15. Plan digest and frozen fields (AQ-1, MR-1): see C10.

C16. Stale line citations across notes. serve_hook is cited at executions.py:1296 by the PV-47/48 note and at :1327 by the PV-39 note (which says 1296 is the destructive-command judge). Card files must be re-cited at implementation time.

---

## 4. Dependencies that no card builds

D1. PV-29 (the mission living roadmap, which is the MR-1..MR-12 design). SQQ-6 depends on "PV-29 (the lane's grouping)", and the PV-39 note says PV-39 "depends PV-29". PV-29's row describes the roadmap, not a lane grouping, so the SQQ-6 citation looks wrong. The roadmap cards MR-1..MR-12 build PV-29 and are not part of the six notes. Either SQQ-6 depends on MR-9/MR-10 (not stated), or the citation must be fixed.

D2. Server route for `archeus plan submit` and for the coordinator review. PQ-7 lists only the client (archeus/cli/_api.py) and the CLI (archeus/cli/main.py). PQ-3 and PQ-4 list work.py and guards.py only. No card creates the HTTP route the submit calls, nor the review route. Needed by PQ-3, PQ-7, RQ-4 (goal at submit, Q185), RQ-5.

D3. Coordinator actor and "unattended" actor kind. PQ-4 needs a "coordinator actor for worker_plan" in guards.py; no card creates the coordinator principal or how it authenticates. AQ-3 needs to tell an automation or engine loop from a user command (the AQ-3 note says the actor kind "may need a small addition"); no card creates that field. Both are needed before PQ-4 and AQ-3 can pass their red tests.

D4. "PV-44 (RS-2 brief line)" in PQ-4 and "PV-44" in PQ-7. "RS-2" is not an id in the PV-43/44 note, which uses RQ-1..RQ-5. The Q170 owner answer mentions card RS-2, which may be the brief line. Nearest card: RQ-3 (brief builder). Mapped to RQ-3 here by assumption; the coordinator should confirm.

D5. Undeclared links to MR cards (listed in section 1, dependency-only rows): SQQ-1 ↔ MR-4 (the shared parser; MR-4 depends on MR-1, MR-3); AQ-1 ↔ MR-1 (frozen digest); BQ-5 ↔ MR-3 (intervals across a hand-off); PQ-5 and BQ-2 ↔ MR-8 (hook gating); AQ-3 ↔ MR-2 (dispatch guard); PQ-1 cites MR-1 as the migration pattern but does not depend on it.

D6. Storage of "saved" (BQ-1, BQ-2). The note says "record saved true/false in the stop facts", but no entity or field is named for stop facts. No card creates it.

D7. Two-fake-harness fixture (BQ-4, BQ-5). The red tests need two fake harness instances; the fake harness (archeus/harnesses/fake.py, fake_agent.py) has one. No card builds the second instance.

D8. Answer route for intake questions (PQ-1). The note says answers "come through the existing user-turn route (routes.py:880 pattern, INFERRED)". No card lists that route for the answer; PQ-1 lists a read route only.

D9. Persistence migration pattern. PQ-1, PQ-3, RQ-4, SQQ-1 and SQQ-3 all say "registration and migration", and PQ-1 cites MR-1. The pattern was not read; if there is no existing pattern, the first migration card must build it.

D10. Brief template outside archeus/ (PQ-7 and RQ-3). Not read; its location and owner are unknown.

Notes that depend on a card that is itself a parked question: none beyond the BLOCKED list in section 2.

---

## 5. Totals per version

Card count: 38 (SQ-6 dropped). V1.x = 30 cards. V2 = 8 cards.

V1.x (30 cards):
- PQ-1..PQ-8: 3 M (PQ-1, PQ-2, PQ-4) and 5 S (PQ-3, PQ-5, PQ-6, PQ-7, PQ-8). 3 × 1.5 + 5 × 0.5 = 7.0 d.
- RQ-3, RQ-4, RQ-5: 1 M and 2 S. 1.5 + 2 × 0.5 = 2.5 d.
- AQ-1..AQ-4: 1 M (AQ-3) and 3 S. 1.5 + 3 × 0.5 = 3.0 d.
- BQ-1..BQ-8 (hours from note): 16 h M (BQ-1, BQ-2, BQ-6, BQ-8), 6 h S (BQ-3, BQ-4, BQ-7), 8 h L (BQ-5); total 30 h = 3.75 d.
- SQQ-1..SQQ-7: 5 M (SQQ-1, SQQ-2, SQQ-3, SQQ-4, SQQ-6) and 2 S (SQQ-5, SQQ-7). 5 × 1.5 + 2 × 0.5 = 8.5 d.
- V1.x total: 7.0 + 2.5 + 3.0 + 3.75 + 8.5 = 24.75 d (about 198 active hours at 8 h/day).

V2 (8 cards):
- RQ-1 (M 1.5 d) and RQ-2 (S 0.5 d): 2.0 d.
- SQ-1..SQ-5 (hours from note): 3 + 3 + 1.5 + 1.5 + 2 = 11 h = 1.375 d.
- AQ-5 (S 0.5 d): 0.5 d.
- V2 total: 2.0 + 1.375 + 0.5 = 3.875 d (about 31 h).

All cards: 28.625 d. The V1.x figure is the one that matters for the schedule: it is about 25 d of card work, before the 17 MR roadmap cards and before any BLOCKED card waits. The notes' own hour figures for SQ and BQ are used as given and are not re-estimated. Note 2026-12 PV-45: its own total for SQ-1..SQ-5 is "about 11 h", which matches.

Sizes are the notes' estimates for the card only. Owner waits are not included.

---

## 6. Owner decisions still open (parked, from owner-questions-r55.md)

- Q206 (BQ-1): save timeout, 60 / 120 / 300 s (note recommends 120 s).
- Q207 (BQ-2): what counts as saved (note recommends a new commit read by Core).
- Q208 (BQ-6): where the backup harness is named (note recommends an ordered list in project resource preferences).
- Q209 (BQ-5): when a harness counts as out (note recommends the spawn breaker, 3 in 600 s).
- Q210 (BQ-7): account on the backup harness (note recommends only accounts the project already allows).
- Q212 (SQQ-4, SQQ-5; SQQ-3 and SQQ-6 at risk): how a side question reaches a running agent (note recommends one-time deny at the next tool boundary).
- Q213 (SQQ-2): incomplete hand-back (note recommends report_invalid with a coordinator waiver).
- Q214 (SQQ-1): parse before the 2000-character cut (note recommends this).
- Q215 (SQQ-7): agents asking side questions through a CLI verb (note recommends yes).

Not asked in this index. Under the owner's standing rule, these are open questions for the coordinator to put to the owner while he is in session.

Gaps the owner has not answered and no parked question covers: the MissionQuestion kind filter for the AQ-3 hold (C4); the precedence of hook denies (C5); the Execution vs TaskHandback record shape (C1); the rename of `harness` (C8); the PQ-4 "RS-2" mapping (D4).

---

## 7. Not checked

- No code file was opened for this index. Every fact comes from the six notes and the mission roadmap note, and the cited lines are the notes' own claims. The notes were written at different staging commits (194112f9, 16d683be, 39f3dd01, 3d173584, 7e2eabe63, 4122005e, and 2893b637 for the roadmap note); none was checked against main or against the current worktree.
- The PV row versions in docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md were read only for the status column (PV-33, PV-37, PV-39 show "parked"; PV-43 to PV-48 show "open"). The version column was not parsed cleanly, so the versions in this index are the notes' stated versions. The BQ note says "nothing here is built before V2 admits PV-33 and PV-37" while its own table marks BQ cards V1.x; this is a conflict left for the owner.
- The owner files were read with grep for their Q-lines, not in full. Q157-Q159, Q160, Q177 (acceptance lines covering PV-28, PV-33, PV-37, PV-39, MR-4) and Q197-Q199 were taken from those lines.
- The MR card sizes come from the roadmap note's table; that table is INFERRED in the note itself, not confirmed.
- Hour figures for SQ and BQ were taken as given by their notes; none was measured.
- Day totals assume 8 active hours per day; that is a stated convention, not a project rule.
- Not run: no test, no build, no git command, no network, no Qwen or Codex review.
- The brief template (PQ-7, RQ-3 overlap) and the GUI settings handler (SQ-5) were not located or read.
- Q-number to card mapping for the BQ questions is by topic; the note does not map them.

---

## Sources (repo-relative)

- docs/research/2026-12-pv47-pv48-design-note.md (PQ-1..PQ-8)
- docs/research/2026-12-pv43-pv44-design-note.md (RQ-1..RQ-5)
- docs/research/2026-12-pv45-owner-summary-style-note.md (SQ-1..SQ-5; SQ-6 dropped by Q190)
- docs/research/2026-12-pv28-slices-away-note.md (AQ-1..AQ-5)
- docs/research/2026-12-pv33-pv37-stop-backup-note.md (BQ-1..BQ-8)
- docs/research/2026-12-pv39-mr4-side-questions-note.md (SQQ-1..SQQ-7)
- docs/research/2026-12-mission-roadmap-design-note.md (MR-1..MR-14; MR-1..MR-12 used as dependencies only)
- docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md (PV row status)
- .collab/runs/owner-answers-r60.md (Q157-Q199)
- .collab/runs/owner-questions-r55.md (Q206-Q215)


## Coordinator proposals for the conflicts (2026-12-12, owner away; to confirm as Q216)

1. One Execution migration carries every new field (plan_state, plan_digest renamed plan_text_digest to avoid the Plan digest name, plan_text, goal_restatement, decisions_taken, next_steps); MR-4's TaskHandback keeps the parsed copy, Execution keeps only what the gate reads.
2. AQ-3 holds unattended dispatch only on open MissionQuestions of kind intake or scope; a side question never holds work.
3. serve_hook order: e-stop and STOP first, then the BQ-2 SAVE allowance (git add and commit only), then the PQ-5 plan gate, then one pending side-question delivery (SQQ-4/5), then the existing policy judge. A worker without an approved plan can still save on stop.
4. MR-4 wording follows Q213 once answered; until then SQQ-2 is not started.
5. The failure class stays 'harness'; the hand-off cause becomes 'harness_out'.
6. BQ-1 to BQ-8 belong to V2 (PV-33 and PV-37 are V2 rows); they are listed V1.x in their note by mistake. AQ-5 stays V2.
7. SQQ-6 depends on the MR lane cards (MR-8), not on PV-29 as a whole.
