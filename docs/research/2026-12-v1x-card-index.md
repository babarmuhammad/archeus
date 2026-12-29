# V1.x and V2 card index for the 2026-12-12 design notes

Date: 2026-12-12. Status: INDEX (read-only, no code changed, no commit, no network, no tests). Scope: the cards proposed in fourteen design notes of 2026-12-12: the six original notes (PV-47/48, PV-43/44, PV-45, PV-28, PV-33/37, PV-39) plus the eight notes added in this update (PV-38 fan-out, PV-36 peer message, PV-30/31 roadmap assistant, PV-32 pet, PV-26 rubric add-on, PV-34/35 checker gate, PV-40 eval set, PV-41 tool output), plus the MR cards from the mission roadmap note that the cards depend on.

Restated goal (own words): one ordered list of every card in those notes, so the next phase can be scheduled without builders colliding. For each card: version, size, what it depends on, which files it touches and which owner answer or parked question it rests on. Then the dependency order, the cards blocked on a parked question, the places where two cards touch the same file or record, the dependencies that no card builds, and the size totals per version. No card is invented; where a note gives no size or file, the cell says "not stated". Section "Checks (2026-12-12)" at the end lists file conflicts, dangling dependencies and duplicate work across all cards.

Estimate before start (visible, active hours): original index low 1.5 / likely 2.5 / high 4. This update (2026-12-12, eight notes added): low 0.4 / likely 0.8 / high 1.5.

Sources: the notes and the mission roadmap note in `docs/research/` (listed at the end), `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (PV row status and versions), and the owner files `.collab/runs/owner-answers-r60.md` (Q157-Q199 lines, grep) and `.collab/runs/owner-questions-r55.md` (Q206-Q215 lines, grep). No code file was opened for the original index; the new notes cite code at their own staging commits (section 7).

Size convention: S = 0.5 d, M = 1.5 d, L = 3 d, unless the note gives hours (SQ-1..SQ-5, BQ-1..BQ-8, WQ-1..WQ-7 at 8 h per day, DQ-1..DQ-10 and CQ-1..CQ-5 low/likely/high hours, EQ-1..EQ-7 likely hours). Where a note gives hours those hours are used. Day totals use 8 active hours per day (stated assumption). NQ sizes are the note's own hour bands (S under 2 h, M 2 to 4 h, L over 4 h), so they are not in the day convention.

Question status: "Answered" = a line in `owner-answers-r60.md`. "BLOCKED Q-n" = the card rests on a parked question in `owner-questions-r55.md` (Q206-Q210, Q212-Q215). Questions with a note-local id (Q-PV38-n, Q-1..Q-4 in the PV-36 note, Q-CQ-x, Q-UQ-x, Q-EQ-x, Q-TQ-x, WQ-Qn, DQ-Qn) are parked in their notes; none was checked against `owner-questions-r55.md` (section 7). Q200-Q205 and Q211 are fyq triage items and do not touch any card here.

---

## 1. Card table (ordered by note, then id)

Dropped: SQ-6 (display-only TUI formatter) is dropped by Q190. It is not counted.

Original six notes first (38 cards, unchanged rows), then the eight notes added on 2026-12-12 in the order FQ, NQ, WQ, DQ, UQ, CQ, EQ, TQ (new rows marked "new").

| id | title | version | size | depends on | files touched (repo-relative) | owner answer or parked Q |
|---|---|---|---|---|---|---|
| PQ-1 | MissionQuestion record: entity, persistence, ask and answer via work.py, read route | V1.x | M 1.5 d | none | archeus/core/domain/entities.py, persistence registration and migration, archeus/core/application/work.py, archeus/api/routes.py, archeus/api/schemas.py | Q180 (answered), Q173 |
| PQ-2 | Intake loop and settle gate (plan settle refused while an intake question is open) | V1.x | M 1.5 d | PQ-1 | archeus/core/domain/guards.py, archeus/core/application/planning.py, archeus/core/domain/states.py (trigger facts only) | Q181 (answered), Q180 |
| PQ-3 | Execution plan fields (plan_state, plan_digest, plan_text) and worker submit | V1.x | S 0.5 d | none | archeus/core/domain/entities.py (Execution), persistence and migration, archeus/core/application/work.py | Q183 (answered), Q182 |
| PQ-4 | Coordinator review: approve or refuse a worker plan against its card | V1.x | M 1.5 d | PQ-3; RQ-3 (cited as "PV-44 RS-2 brief line", see section 4 D4) | archeus/core/application/work.py, archeus/core/domain/guards.py (coordinator actor for worker_plan) | Q183, Q174 |
| PQ-5 | Hook gate: first write-class call denied until plan approved | V1.x | S 0.5 d | PQ-4 | archeus/core/application/executions.py (serve_hook), hook tests | Q182 (answered) |
| PQ-6 | Scope change raises an owner question (intake-kind row, kind scope) | V1.x | S 0.5 d | PQ-1, PQ-4 | archeus/core/application/work.py (review), archeus/core/application/executions.py | Q174, Q183 |
| PQ-7a (new) | Allowlisted `archeus plan submit` and `archeus question ask` (SQQ-7) with an execution-authenticated submission: the hook admits exactly these two verbs, each with its own narrow argv, when the execution's token is valid; any other archeus call stays unclassified and is judged as exec. Covers the SQQ-7 question verb too (Corrected 2026-12-12 after Codex review design-v2-index12 #3) | V1.x | S 0.5 d | PQ-3, PQ-5 | archeus/core/execution/command_allowlist.py (new rows beside A01-A09), archeus/core/execution/canonical.py (archeus verb class), archeus/core/application/executions.py (serve_hook, token path), tests | Q268 (how the worker's plan reaches Core; Recommended: one narrow row) |
| PQ-7 | Brief line and `archeus plan submit` verb (worker round trip) | V1.x | S 0.5 d | PQ-5, PQ-7a; RQ-3 (cited as "PV-44") | brief template (outside archeus/, not read), archeus/cli/main.py, archeus/cli/_api.py | Q183 (answered) |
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
| BQ-2a (new) | Core `serve_hook` under a save stop: when the execution is STOPPING with the user or cancel stop reason, the hook token is checked first, then only `git add` and `git commit` inside `e.workdir` are allowed; every other call halts; estop and disarmed keep refusing before auth (Corrected 2026-12-12 after Codex review design-v2-index12 #2) | V1.x | M 4 h (note's M rule) | BQ-1 | archeus/core/application/executions.py (serve_hook state check line 1351, token check 1355; stop 794), tests | Q267 (save window during STOPPING; Recommended: this card) |
| BQ-2 | Hook denies with the save request, allows only git add and commit in the workdir; commit read by HEAD, saved true | V1.x | M 4 h (note) | BQ-1, BQ-2a (Corrected 2026-12-12 after Codex review design-v2-index12 #2) | archeus/harnesses/hook.py (answer and allow list), archeus/core/execution/manager.py (HEAD check), tests | BLOCKED Q207 (what counts as saved, parked) |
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
| SQQ-7 | Agent-side side question: CLI verb `archeus question ask` (a Bash call, not a write) | V1.x | S 0.5 d | SQQ-3, PQ-7 (verb pattern), PQ-7a (hook admits the verb; Corrected 2026-12-12 after Codex review design-v2-index12 #3) | archeus/cli/main.py, archeus/cli/_api.py, archeus/core/application/work.py | BLOCKED Q215 (agents asking side questions, parked) |
| FQ-1 (new) | Count the mission's executions and pause over an agent-count cap, reusing the T-1101 spend-cap path | V1.x | S 0.5 d | none | archeus/core/domain/entities.py (SPEND_CAP_KEYS, RESOURCE_PREFERENCE_KEYS at about :844-846), archeus/core/application/resources.py (mission_spend :418, spend_over_cap :436), archeus/core/execution/manager.py (pause_over_cap :128, tick :1226), one new test file | Q-PV38-3 (count charged executions only), Q-PV38-4 (values 25 warn / 100 pause); note-local, not checked against owner-questions-r55 |
| FQ-2 (new) | Large-run warning at 25 executions, read-only, on the mission read | V1.x | S 0.5 d | FQ-1 | archeus/core/application/resources.py (threshold and text), archeus/core/application/queries.py (warning field), archeus/api/schemas.py, one test file | Q-PV38-4 |
| FQ-3 (new) | Per-execution token ceiling ends that execution UNCHARGED (stop reason `ceiling`) | V1.x | M 1.5 d | FQ-1 | archeus/core/execution/manager.py (_ceilings :1189, _ceiling_of :1201), archeus/core/application/executions.py (UNCHARGED :51), one test file | Q-PV38-2 (per mission or per execution) |
| FQ-4 (new) | Brief hash and stored result on each task execution | V1.x | M 1.5 d | RQ-3, PQ-3 (same migration as RQ-4, SQQ-1) | archeus/core/domain/entities.py (Execution fields), migration, archeus/core/execution/manager.py (_collect), archeus/core/application/executions.py (summary write) | Q-PV38-1 (what a fan-out is: plan tasks as executions) |
| FQ-5 (new) | Replay a plan: rerun from the first changed brief, exact suffix | V1.x | M 1.5 d | FQ-4 | archeus/core/application/work.py (command beside the plan flow), archeus/api/routes.py, archeus/api/schemas.py, one test file | Q-PV38-5 (what triggers a replay) |
| FQ-6 (new, optional) | Replay and cap cases added to the PV-40 eval set; skipped if PV-40 stays parked | V1.x | S 0.5 d | FQ-1, FQ-5, PV-40 (parked row; no EQ card named) | fixture case file used by the PV-40 design (file name not given), one shape test | PV-40 parked |
| NQ-1 (new) | Write the peer-message rule (plain text, never consent, commands inert, inbound held, size cap) into the coordinator brief and the V2 row status | V1.x | S (note: under 2 h) | none | coordinator brief (location not located, NOT-PROVEN), docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md (row 519) | none |
| NQ-2 (new) | Plain-text gate for run-to-Core text, checked on the full text before the display cut: the adapter keeps the raw length and the text up to the cap, and the end recording refuses above the cap with an event `execution.peer_text_refused`; the 2000-character cut stays for display only (Corrected 2026-12-12 after Codex review design-v2-index12 #4: adapter.py:127 cuts to 2000 before the end is recorded, so a 15000-character hand-back reached the gate as 2000) | V1.x | S (note: under 2 h) | Q-1 answered; Q264 (cut ordering with SQQ-1) | new small module under archeus/core/application/ (name INFERRED), archeus/harnesses/claude_code/adapter.py (summary cut, line 127: keep the raw length and the text up to the cap), archeus/core/application/executions.py (end record, line 596), archeus/core/domain/entities.py (cap value reused, read only) | BLOCKED Q-1 (note-local: refuse, cut, or raise the cap); Q264 |
| NQ-3 (new) | Regression lock: an approval claim in a summary changes no approval row and no execution state; a command in a summary is not run | V1.x | M (note: 2 to 4 h) | none | tests/v1/unit/ (file name INFERRED), archeus/core/application/executions.py (read only) | none |
| NQ-4 (new) | Inbound hold: owner text to a running execution stored and delivered once as a deny at the next tool boundary, held to expiry, then refused | V1.x | M (note: 2 to 4 h) | SQQ-4 (and SQQ-3 if the row is reused) | archeus/core/application/executions.py (serve_hook, line 1327), archeus/core/execution/manager.py (_hooks, lines 917-968), archeus/core/domain/entities.py (held row, if new) | BLOCKED Q-2 (note-local: hold, expiry 5 min, at most 100 held) |
| NQ-5 (new, not scheduled) | Agent-to-agent message channel (Option C of the PV-36 note) | V1.x | L (note: over 4 h) | Q-3 answered yes, NQ-4 | not stated | BLOCKED Q-3 (note-local; recommendation is no) |
| WQ-1 (new) | Read-only MCP adapter: tools/list and tools/call for get_mission_roadmap only, observe scope, loopback | V2 | M 12 h (note) | MR-7; PV-17 ADR accepted | archeus/api/mcp.py (new), archeus/api/server.py (mount, scope check reused), archeus/api/auth.py (mcp grant kind, observe only) | WQ-Q1, WQ-Q2, WQ-Q5; owner index PV17R-Q1, Q2, Q5 OPEN |
| WQ-2 (new) | Write tools for estimate and hand-back through the HTTP command, execution bound to its task by a dispatch token | V2 | M 12 h (note) | WQ-1, MR-4, MR-5, MR-7 | archeus/api/mcp.py, archeus/core/execution/manager.py (token at dispatch); archeus/core/application/roadmaps.py (MR-5, called only, not owned) | WQ-Q2, WQ-Q3 |
| WQ-3 (new) | Refuse approve, authority and admin routes in the MCP tool table | V2 | S 4 h (note) | WQ-1 | archeus/api/mcp.py (table) | none (PV17R-Q3 independent) |
| WQ-4 (new) | Assistant client reads the MR-7 snapshot and keeps as_of_seq; figure matches the snapshot | V2 | S 4 h (note) | MR-7, MR-9 (number format) | assistant client module (not located; NOT-PROVEN where it lives) | WQ-Q4 |
| WQ-5 (new) | Stale rule: a newer event for the mission forces a reread before the answer | V2 | S 4 h (note) | WQ-4 | assistant client module (as WQ-4), archeus/api/routes.py (read only) | WQ-Q5 |
| WQ-6 (new) | Deterministic figure check: every number in an answer must appear in the cited snapshot | V2 | S 4 h (note) | WQ-4 | assistant client module (as WQ-4) | none |
| WQ-7 (new) | Spoken path: WQ-4 to WQ-6 output through PV-4 spoken output, conditional finish date when the snapshot says so | V2 | S 4 h (note) | WQ-6, MR-6, PV-4 (V2-A2, not built) | spoken output path (PV-4, not built) | none |
| DQ-1 (new) | Pure read model: status and attention bodies turned into a Pet view (mission rows, waits, limit, counts, unreachable) | V2 | S 1 / 1.5 / 2 h (note) | none | archeus/cli/gui.py (next to notice, line 51), one new test file | none |
| DQ-2 (new) | Poll: status and attention read every 30 s with jitter, GET only, shared observe credential | V2 | S 1 / 1.5 / 2 h (note) | DQ-1 | archeus/cli/gui.py, one new test file | none |
| DQ-3 (new) | Pet window: frameless, always on top, no activation, PyQt6, no WebEngine | V2 | M 3 / 5 / 8 h (note) | PV-5 tray split (row; no card in index builds it), DQ-1, DQ-2 | claude_sessions/pet_qt.py (new), claude_sessions/gui_qt.py (tray entry) | DQ-Q2 (build order against PV-5) |
| DQ-4 (new) | Off by default, turned on from the tray menu, remembered; hide toggle hides everything | V2 | S 1 / 1.5 / 2 h (note) | DQ-3 | not stated (test file name given in note; settings store not named) | none (PET-1, PET-3 answered) |
| DQ-5 (new) | Hide in full-screen and presentation through SHQueryUserNotificationState | V2 | S 1 / 1.5 / 2 h (note) | DQ-3 | claude_sessions/pet_qt.py (helper) | none (PET-4 default); DQ-Q3 concerns screen share, not this card |
| DQ-6 (new) | Menu: show or hide Pet, Pet on or off, quit Pet; no approve, deny or stop item | V2 | S 1 / 1.5 / 2 h (note) | DQ-3 | claude_sessions/gui_qt.py (menu) | none |
| DQ-7 (new) | Free-text leak guard: titles only in the title slot; error text, paths, emails never rendered | V2 | S 1 / 1.5 / 2 h (note) | DQ-1 | rendering code (not named), one new test file | none |
| DQ-8 (new) | Core-down state: grey icon, no count, backoff, no crash | V2 | S 1 / 1.5 / 2 h (note) | DQ-3 | not stated (tray code), tests/v1/unit/test_pet_poll.py | none |
| DQ-9 (new) | Evidence run: idle CPU and wake-ups shown and hidden, DPI, multi-monitor, PyQt6 run; env-gated budget test | V2 | M 2 / 3 / 5 h (note) | DQ-3, DQ-5, DQ-8 | tests/v1/unit/test_pet_idle_budget.py (env-gated) | owner go-ahead for the measurement (heavy-process rule) |
| DQ-10 (new) | Percentage and finish date in the Pet (PET-7, after PV-29) | V2 | S 1 / 1.5 / 2 h (note) | PV-29 (V1.x roadmap; MR-1 to MR-12 build it, not index cards) | one new test file | blocked on PV-29, not a question |
| UQ-1 (new) | Load REVIEW_RUBRIC.json at the mission base; refuse a bad file with a review note; no file leaves the prompt byte-identical | V1.x | M 2 / 3 / 5 h (note) | none (PV26-Q1 accepted) | archeus/core/verification/reviewer.py (rubric() beside rules() at line 47), archeus/core/verification/worker.py (read beside line 600), tests/v1/unit/test_review_rubric.py (new) | none |
| UQ-2 (new) | Core mission rule `changes_present`: base and head equal fails the check | V1.x | S 1 / 1.5 / 2 h (note) | Q-UQ-b | archeus/core/verification/evidence.py (changes_check, line 183), archeus/core/verification/worker.py (_verify_mission, line 522) | Q-UQ-b (BLOCKED, note-local: mission-level Verification row) |
| UQ-3 (new) | Core item `command_passed` reads the stored verification; a failed command refuses the accept | V1.x | S 1 / 1.5 / 2 h (note) | UQ-1 | archeus/core/verification/reviewer.py, tests/v1/unit/test_review_rubric.py | none |
| UQ-4 (new) | Loader refuses unknown core names, bound keys and model items in a completion list (the CQ-4 loader; see Checks c2) | V1.x | M 2 / 3 / 4 h (note) | UQ-1, Q-UQ-a | archeus/core/verification/reviewer.py, tests/v1/unit/test_rubric_gate.py (new) | Q-UQ-a (BLOCKED, note-local: do model items gate only the accept) |
| UQ-5 (new) | Pin: the bound constants (calls.py:44, verification.py:41, entities.py:892) are unchanged by loading any rubric | V1.x | S 0.5 / 1 / 1.5 h (note) | UQ-1 | archeus/core/verification/reviewer.py, test file of UQ-4 (partly covered by UQ-4) | none |
| UQ-6 (new) | Quote mission diff paths in the review prompt (DRAFT PV26-N3) | V1.x | S 0.5 / 1 / 1.5 h (note) | none | archeus/core/verification/reviewer.py (prompt, line 73; diff rows about line 115) | none |
| UQ-7 (new) | End to end: a failing rubric never gets an accept (ends at REPLANNING, never reject) | V1.x | M 2 / 3 / 5 h (note) | UQ-1, UQ-3 | tests/v1/unit/test_review_rubric_e2e.py (new), scripted review call of test_review_rules.py | none |
| UQ-8 (new) | Review findings stay out of the lesson input (DRAFT PV26-Q7) | V1.x | S 1 / 1.5 / 2 h (note) | UQ-1 (check PV25-N2 first, NOT-PROVEN) | archeus/core/knowledge/passes.py (findings near 347-349, prompt near 355-356) | none |
| CQ-1 (new) | Policy rule: a write-class action on a test path is DENY for a worker while its verification is not recorded | V1.x | M 2 / 3 / 5 h (note) | PQ-5 (same serve_hook order), Q-CQ-a | archeus/core/policy/ (rule file), tests/v1/unit/test_checker_only.py (new) | Q-CQ-a (BLOCKED, note-local: which paths are tests) |
| CQ-2 (new) | Pin test: no route, CLI verb or hook action reaches verification.record, record_review, accept or the review writers | V1.x | S 0.5 / 1 / 1.5 h (note) | none | tests/v1/unit/test_checker_only.py (same file as CQ-1) | none (may already pass: the routes.py:32-39 pin was not read) |
| CQ-3 (new) | Checker runs the base revision's tests (only if Q-CQ-b = option 2) | V1.x | L 6 / 9 / 14 h (note) | Q-CQ-b | archeus/core/verification/worker.py (workspace assembly near line 371), archeus/core/verification/evidence.py | Q-CQ-b (BLOCKED, note-local; recommendation is worker's tree) |
| CQ-4 (new) | PV-26 rubric loader refuses a condition with no stored fact reference and any evaluator without a turn or time bound | V1.x | M 2 / 3 / 5 h (note) | PV-26 rubric note (written 2026-12-12; the CQ note said not written), Q-CQ-d | archeus/core/verification/reviewer.py (rubric check), tests/v1/unit/test_rubric_gate.py (new) | Q-CQ-d (bound = existing counters; recommendation yes); same card as UQ-4 (Checks c2) |
| CQ-5 (new) | Completion hook, advisory only (only if Q-CQ-c = option 2): on the completion event the adapter prints the stored verdict's reason into the turn and always exits 0; it never refuses exit. Reads the verdict, decides nothing (Corrected 2026-12-12 after Codex review design-v2-index12 #1: exit 2 while not PASSED deadlocks, because verification starts only after the execution ends) | V1.x | L 5 / 7 / 10 h (note) | CQ-4, MR-8, Q-CQ-e (Q266; advisory exit 0, Recommended) | archeus/harnesses/claude_code/adapter.py (lines 193-196), archeus/harnesses/hook.py, archeus/harnesses/fake_agent.py, tests/v1/unit/test_completion_hook.py (new) | Q-CQ-c (BLOCKED, note-local; recommendation no completion hook yet); Q266 = Q-CQ-e |
| EQ-1 (new) | Case file and shape test: 5 seed cases, each from a record the owner confirms | V1.x | S 1 / 1.5 / 2 h (note) | none (owner check of the seed cases) | tests/v1/fixtures/orchestration_eval/cases.json (new), tests/v1/unit/test_orchestration_eval.py (new) | Q-EQ-c (note-local: owner confirms the seeds; BLOCKED for the seed content) |
| EQ-2 (new) | Runner: each case runs through Core with FakeHarness and FakeCaller; grade reads stored rows, never agent text | V1.x | M 3 / 4.5 / 7 h (note) | EQ-1 | tools/orchestration_eval.py (new), tests/v1/unit/test_orchestration_eval.py | none (Q-EQ-a: file location recommended as written) |
| EQ-3 (new) | pass^k option (`--k n`); output header says the fake tier is k=1 | V1.x | S 0.5 / 1 / 1.5 h (note) | EQ-2 | tools/orchestration_eval.py, its test | none |
| EQ-4 (new) | Mutation gate: mutants of verdict_of and the hand-back path must make EQ-2 fail | V1.x | S 1.5 / 2.5 / 4 h (note) | EQ-2 | tools/mutate_orchestration_eval.py (new), tests/v1/unit/test_mutation_suites_parse.py (add the suite) | none |
| EQ-5 (new) | Set floor: below 20 cases the run prints counts, not a rate | V1.x | S 0.5 / 0.75 / 1 h (note) | EQ-2 | tools/orchestration_eval.py, its test | none |
| EQ-6 (new, optional) | Live tier, owner-run only: same cases against the claude_code adapter, pass^k, cost cap, not in CI | V1.x | M 2 / 3 / 5 h (note, plus owner run time) | EQ-3 | tools/orchestration_eval.py (live flag), a result note under docs/research/ | Q-EQ-b (BLOCKED, note-local: owner-run on a version change) |
| EQ-7 (new) | Grow the set to 20 cases from records the owner confirms | V1.x | M 2 / 3 / 5 h (note) | EQ-1 | tests/v1/fixtures/orchestration_eval/cases.json | Q-EQ-c (BLOCKED, note-local) |
| TQ-1 (new) | Record byte count and cut flag per tool result in the existing events; no content kept | V1.x | S 0.5 d | PV-9 numbers (row PV-9; not built) | archeus/harnesses/claude_code/adapter.py (line 116), archeus/core/execution/manager.py (events, lines 764-767) | Q-TQ-b (build after PV-9) |
| TQ-2 (new) | Archeus-owned local store of full tool output per execution, bounded slice, search | V1.x | M 1.5 d | TQ-1, PV-9 numbers, Q-TQ-a | new module under archeus/core/execution/ (not named) | Q-TQ-a (where the output lives), Q-TQ-b |
| TQ-3 (new) | Search route for the agent (CLI or API, not MCP) | V1.x | S 0.5 d | TQ-2 | archeus/api/ route (new), archeus/cli/ command (new) | Q-TQ-c (how the agent searches) |
| TQ-4 (new) | PostToolUse feasibility probe: does the hook receive output and can it replace it (scratch only) | V1.x | S 0.5 d (research) | none; needs a real Claude Code run under the heavy-process rule | scratch hook script only, no product code | Q-TQ-b |

Dependency-only rows (MR cards from the mission roadmap note; not in the six original notes; sizes are the roadmap note's own, not counted in any total). MR-5, MR-6, MR-7 and MR-9 have rows because WQ cards depend on them (Checks b1). MR-10 to MR-14 have no row: no index card depends on them (MR-13 and MR-14 duplicate WQ cards, Checks c1). The roadmap note's table is at `docs/research/2026-12-mission-roadmap-design-note.md` lines 154 to 167.

| id | title | version | size | relation to the new cards |
|---|---|---|---|---|
| MR-1 | Phase and estimate records | V1.x (Q157) | M | AQ-1 keeps "old plan digest unchanged" and MR-1 says the same; both touch the Task/plan digest (section 3 C15). PQ-1 cites MR-1 as the migration pattern. |
| MR-2 | Enforce baseline before work | V1.x | S | AQ-3 and MR-2 both add an early return to dispatch_task (archeus/core/application/work.py); not declared (section 3 C8). |
| MR-3 | Durable active intervals | V1.x | M | BQ-5 creates a continuation execution; interval accounting across the hand-off is not declared (section 4 D5). |
| MR-4 | Structured hand-back and time record | V1.x (Q157) | M | SQQ-1 is the "new shared report parser" that MR-4 names. MR-4 depends on MR-1 and MR-3. SQQ-1's Depends column does not list MR-4 (section 4 D5). WQ-2 depends on MR-4 (hand-back write). |
| MR-8 | Claude task contract gate | V1.x | M | PQ-5 and BQ-2 both change hook gating (archeus/harnesses/hook.py and serve_hook); MR-8 changes hook.py too; not declared (section 3 C5). CQ-5 depends on MR-8 (hook.py). |
| MR-5 | Remaining revisions and projection | V1.x (Q157) | M | WQ-2 depends on it (scope revision and projection feeding the MCP write path). |
| MR-6 | Conditional end-date forecast | V1.x (Q157) | M | WQ-7 depends on it (conditional finish date in the spoken path). |
| MR-7 | API and live updates | V1.x (Q157) | S | WQ-1, WQ-2 and WQ-4 depend on it (MCP read, MCP write, assistant snapshot). |
| MR-9 | GUI mission roadmap | V1.x (Q157) | M | WQ-4 depends on it (number format of the percentage and finish date). |

---

## 2. Dependency order (topological) and parallel groups

The waves below cover the original 38 cards. Placement of the 52 new cards is in 2b; it is taken from each note's own order and was not recomputed into waves.

Each wave can start after the previous wave's dependencies are merged. Cards in the same wave with no shared file can run in parallel. BLOCKED cards are listed in their wave and cannot start until the named question is answered.

Wave 0 (no card dependencies):
- Parallel group A (V1.x, no shared file): PQ-1, PQ-3, RQ-3, AQ-1, BQ-4, BQ-8.
- Parallel group B (V2): RQ-1, SQ-1.
- BLOCKED: BQ-1 (Q206).

Wave 1:
- PQ-2 (after PQ-1); PQ-8 (after PQ-1, PQ-3); PQ-4 (after PQ-3, RQ-3); RQ-4 (after RQ-3, PQ-3); SQQ-3 (after PQ-1; see the Q212 note in section 3 C4).
- AQ-2 (after AQ-1); AQ-3 (after AQ-1, PQ-1).
- RQ-2 (after RQ-1); SQ-2, SQ-3, SQ-5 (after SQ-1).
- BQ-5 (after BQ-4; BLOCKED Q209); BQ-2 (after BQ-1 and BQ-2a; BLOCKED Q207); BQ-2a (after BQ-1; Q267); BQ-3 (after BQ-1; BLOCKED transitively by Q206).

Wave 2:
- PQ-5 (after PQ-4); PQ-6 (after PQ-1, PQ-4); RQ-5 (after RQ-4, PQ-4).
- SQ-4 (after SQ-1, SQ-2); AQ-4 (after AQ-3); AQ-5 (V2; after AQ-3, PQ-8).
- SQQ-1 (after RQ-3, RQ-4, PQ-3; BLOCKED Q214); SQQ-6 (after SQQ-3; PV-29 missing, section 4 D1).
- BQ-6 (after BQ-5; BLOCKED Q208).

Wave 3:
- PQ-7a (after PQ-3, PQ-5; Q268); PQ-7 (after PQ-5, PQ-7a, RQ-3).
- SQQ-4 (after SQQ-3, PQ-5; BLOCKED Q212).
- SQQ-2 (after SQQ-1; BLOCKED Q213).
- BQ-7 (after BQ-6; BLOCKED Q210).

Wave 4:
- SQQ-5 (after SQQ-4; BLOCKED Q212).
- SQQ-7 (after SQQ-3, PQ-7, PQ-7a; BLOCKED Q215).

Counts for the original 38: wave 0 = 9 (8 open, 1 BLOCKED), wave 1 = 14, wave 2 = 9, wave 3 = 4, wave 4 = 2. Total 38.

Cards BLOCKED by a parked question in the original 38 (11, plus 2 at risk):
- BQ-1 (Q206), BQ-2 (Q207), BQ-3 (through BQ-1, Q206), BQ-5 (Q209), BQ-6 (Q208), BQ-7 (Q210).
- SQQ-1 (Q214), SQQ-2 (Q213), SQQ-4 (Q212), SQQ-5 (Q212), SQQ-7 (Q215).
- At risk, not listed as held by the note: SQQ-3 and SQQ-6 (Q212; if option 3 "defer PV-39" is chosen both go).
- The BQ questions are mapped to cards by topic here; the note does not map them itself.

Not blocked by any open question among the original 38: 27 cards (all PQ, RQ, SQ, AQ cards, plus BQ-4, BQ-8).

Critical path of the original 38 (longest chain, 5 cards): PQ-3 → PQ-4 → PQ-5 → SQQ-4 → SQQ-5. Second longest (4): RQ-3 → RQ-4 → SQQ-1 → SQQ-2; BQ-4 → BQ-5 → BQ-6 → BQ-7.

### 2b. New cards (52): order from their notes

The notes give their own order; these are not merged into the waves above. A new card's depends-on that names an original card (for example FQ-4 on RQ-3 and PQ-3, NQ-4 on SQQ-4, WQ-2 on MR-4) must not start before that card is merged.

- FQ (PV-38 note, section 3): FQ-1, FQ-2 first; then after the owner answers FQ-3 or FQ-4, then FQ-5, FQ-6 (optional).
- NQ (PV-36 note, section 4): NQ-1, then NQ-3 (red now or green as a lock), then NQ-2 after Q-1 and Q264, then NQ-4 after SQQ-4. NQ-5 not scheduled.
- WQ (PV-30/31 note, section 4): WQ-1 to WQ-3 wait for the PV-17 ADR (MCP); WQ-4, WQ-5, WQ-6 wait for MR-7 and the owner answers; WQ-7 waits for PV-4.
- DQ (PV-32 note, section 5): DQ-1, DQ-2 are pure code and can start first; DQ-3 needs the PV-5 tray split; DQ-4 to DQ-8 after DQ-3; DQ-9 after DQ-3, DQ-5, DQ-8; DQ-10 after PV-29.
- UQ (PV-26 rubric note, section 5): UQ-1 and UQ-6 first (no owner dependency); UQ-2 after Q-UQ-b; UQ-4 after Q-UQ-a; UQ-7 last.
- CQ (PV-34/35 note, section 4): CQ-2 and CQ-4 first (CQ-4 now has its PV-26 note); CQ-1 after PQ-5 lands; CQ-3 and CQ-5 wait for the owner answers.
- EQ (PV-40 note, section 3): EQ-1, EQ-2, then EQ-3, EQ-4, EQ-5 in parallel; EQ-7 any time after EQ-1; EQ-6 waits for the owner.
- TQ (PV-41 note, section 6): TQ-1 and TQ-4 first, then TQ-2, then TQ-3; nothing starts before the PV-9 numbers exist.

---

## 3. Overlaps: cards on the same file or record

C1. Execution record fields (PQ-3, RQ-4, SQQ-1, and now FQ-4). PQ-3 adds plan_state, plan_digest, plan_text; RQ-4 adds goal_restatement; SQQ-1 adds decisions_taken and next_steps; FQ-4 adds brief_hash and a stored result. The notes say RQ-4 and SQQ-1 share PQ-3's migration; FQ-4 must join that one migration too (Checks c5). Conflict if they land as separate migrations in parallel; resolve by one migration merged first, or serialize. Also: the note calls PQ-3's digest "sha256 of the plan text", while Plan already has a digest (entities.py:1030-1034, per the mission roadmap note); the two names collide and one should be renamed. Separately, MR-4 defines a `TaskHandback` record, while SQQ-1 stores the same fields on Execution: the record shape is not decided (owner decision needed; not parked).

C2. Goal parse (RQ-4 and SQQ-1). RQ-4 puts the Goal parse in `_collect`; SQQ-1 moves it into the shared parser so `_collect` only calls it. Not a conflict in logic, but SQQ-1 rewrites RQ-4's code, so RQ-4's red test must still pass after SQQ-1. Declared order is right (SQQ-1 depends on RQ-4).

C3. Hand-back rule text (MR-4, Q186, SQQ-2, Q213). MR-4's red test says a hand-back without the fields "is rejected". Q186 (answered) says "flagged, the coordinator decides, no automatic block". SQQ-2 implements "accept refused until a waiver", which is neither. Q213 (parked) is the open choice; the text of MR-4 must be aligned with whatever Q213 decides.

C4. MissionQuestion kind and the hold rule (PQ-1, PQ-2, PQ-6, SQQ-3, AQ-3, AQ-4). PQ-1 defines kind intake and scope; SQQ-3 adds kind side and execution_id; SQQ-4 adds delivered_at. PQ-2's settle gate reads intake only (correct). AQ-3's hold rule reads "the mission has an open question" with no kind filter. So an open side question would hold unattended automations and loop work (AQ-3), which the owner did not decide. Not in any parked question. Recommendation for the owner: state in AQ-3 which kinds hold, or accept that all kinds hold. Separately, SQQ-3 is not in the note's list of cards held by Q212, though Q212 option 3 would remove it.

C5. Hook gate ordering in executions.py serve_hook (PQ-5, SQQ-4, SQQ-5, and BQ-2 in hook.py; now also NQ-4 and FQ-related hook paths, BQ-2a (STOPPING branch) and PQ-7a (token path)). PQ-5 denies every write-class call until the plan is approved; SQQ-4 denies the next tool call (reads included) with the side question; SQQ-5 denies once with the answer; BQ-2 allows git add and commit under SAVE; NQ-4 delivers owner text the same way as SQQ-4; CQ-1 adds a policy deny for test-path writes (archeus/core/policy/, through evaluate_action). No card states the order of these checks. Two effects: (a) under PQ-5, an unapproved worker's git commit is a write and would be denied during BQ-2's save window, so the save cannot succeed; (b) a side question's one-time delivery can be consumed by a call that PQ-5 denies anyway. Needs a precedence rule; not parked. MR-8 also changes hook gating (section 4 D5). Proposed order is in the coordinator proposals (item 3).

C6. Brief text (RQ-3 in manager.py, PQ-7 in the brief template). Both add lines to the worker brief; the PV-44 row says the manual brief template already has the restatement line. Order: RQ-3 first, then PQ-7 adds the submit line. Low risk, but two places hold the brief wording. NQ-1 writes a peer-message rule into the coordinator brief as well: a third brief edit; the coordinator brief location is not located.

C7. Dispatch guards in work.py dispatch_task (AQ-3, plus MR-2 undeclared). Both add an early return in the same function. Order them and test the combined early-return shape.

C8. "harness" literal in two enums (BQ-4, BQ-5). BQ-4 adds failure class `harness` to FAILURES (entities.py:1095); BQ-5 adds `harness` to STOP_REASONS (entities.py:1077) and HANDOFF_CAUSES (executions.py:842). Same word, different meaning. Rename one before both are built.

C9. Stop path (BQ-1, BQ-3) and manager `_collect` (RQ-4, SQQ-1, BQ-5). BQ-1 and BQ-3 both change `_control`; RQ-4, SQQ-1 and BQ-5 all change `_collect` (BQ-5 adds `_maybe_handoff`). These are hot functions; serialize the merges. FQ-4 also writes the result in `_collect` (Checks a).

C10. Task digest (AQ-1 and MR-1). Both add fields to the frozen Task contract and both assert "old plan digest unchanged". Only one should own that test.

C11. TUI and GUI task row (PQ-8, AQ-5, and SQQ-6 in Attention.tsx and _tables.py). PQ-8 and AQ-5 both edit the task row in archeus/cli/tui/screens.py and archeus/cli/gui.py; AQ-5 depends on PQ-8 (declared). SQQ-6 adds a lane item in _tables.py, which PQ-8 does not list. MR-10 (undeclared) also edits screens.py. The DQ cards edit archeus/cli/gui.py too (Checks a).

C12. Routes file (PQ-1, AQ-1, SQQ-1, SQQ-2, SQQ-3, SQQ-5 all edit archeus/api/routes.py and schemas.py). Not a logic conflict; serialize or rebase in order. FQ-5 and TQ-3 add routes to the same files; WQ-1 adds a separate mcp module.

C13. conversation.py (RQ-1, RQ-2 in V2; SQ-1 in _status; SQ-2 in _reply and intent prompt). Different functions. SQ-1's design note says the formatter runs at _status and _reply, but SQ-1's card covers only _status; _reply is SQ-2's card. Consistent in practice, but the SQ-1 card text should say so.

C14. Hook file (hook.py): PQ-5 uses serve_hook (executions.py) and BQ-1/BQ-2 use hook.py flags. Same file group as C5. CQ-5 adds a completion event in adapter.py and hook.py (Checks a).

C15. Plan digest and frozen fields (AQ-1, MR-1): see C10.

C16. Stale line citations across notes. serve_hook is cited at executions.py:1296 by the PV-47/48 note and at :1327 by the PV-39 note (which says 1296 is the destructive-command judge). Card files must be re-cited at implementation time. The new notes cite line numbers at their own staging commits (section 7); the same rule applies.

---

## 4. Dependencies that no card builds

D1. PV-29 (the mission living roadmap, which is the MR-1..MR-12 design). SQQ-6 depends on "PV-29 (the lane's grouping)", and the PV-39 note says PV-39 "depends PV-29". PV-29's row describes the roadmap, not a lane grouping, so the SQQ-6 citation looks wrong. The roadmap cards MR-1..MR-12 build PV-29 and are not part of the original six notes. Either SQQ-6 depends on MR-9/MR-10 (not stated), or the citation must be fixed. DQ-10 (new) also waits on PV-29.

D2. Server route for `archeus plan submit` and for the coordinator review. PQ-7 lists only the client (archeus/cli/_api.py) and the CLI (archeus/cli/main.py). PQ-3 and PQ-4 list work.py and guards.py only. No card creates the HTTP route the submit calls, nor the review route. Needed by PQ-3, PQ-7, RQ-4 (goal at submit, Q185), RQ-5.

D3. Coordinator actor and "unattended" actor kind. PQ-4 needs a "coordinator actor for worker_plan" in guards.py; no card creates the coordinator principal or how it authenticates. AQ-3 needs to tell an automation or engine loop from a user command (the AQ-3 note says the actor kind "may need a small addition"); no card creates that field. Both are needed before PQ-4 and AQ-3 can pass their red tests.

D4. "PV-44 (RS-2 brief line)" in PQ-4 and "PV-44" in PQ-7. "RS-2" is not an id in the PV-43/44 note, which uses RQ-1..RQ-5. The Q170 owner answer mentions card RS-2, which may be the brief line. Nearest card: RQ-3 (brief builder). Mapped to RQ-3 here by assumption; the coordinator should confirm.

D5. Undeclared links to MR cards (listed in section 1, dependency-only rows): SQQ-1 ↔ MR-4 (the shared parser; MR-4 depends on MR-1, MR-3); AQ-1 ↔ MR-1 (frozen digest); BQ-5 ↔ MR-3 (intervals across a hand-off); PQ-5 and BQ-2 ↔ MR-8 (hook gating); AQ-3 ↔ MR-2 (dispatch guard); PQ-1 cites MR-1 as the migration pattern but does not depend on it. New: WQ-2 ↔ MR-4 and MR-5 (declared in WQ-2 now).

D6. Storage of "saved" (BQ-1, BQ-2). The note says "record saved true/false in the stop facts", but no entity or field is named for stop facts. No card creates it.

D7. Two-fake-harness fixture (BQ-4, BQ-5). The red tests need two fake harness instances; the fake harness (archeus/harnesses/fake.py, fake_agent.py) has one. No card builds the second instance.

D8. Answer route for intake questions (PQ-1). The note says answers "come through the existing user-turn route (routes.py:880 pattern, INFERRED)". No card lists that route for the answer; PQ-1 lists a read route only.

D9. Persistence migration pattern. PQ-1, PQ-3, RQ-4, SQQ-1 and SQQ-3 all say "registration and migration", and PQ-1 cites MR-1. The pattern was not read; if there is no existing pattern, the first migration card must build it. FQ-1 (no migration), FQ-4 and NQ-4 (held row, if new) add to the same pattern.

D10. Brief template outside archeus/ (PQ-7 and RQ-3). Not read; its location and owner are unknown.

D11. (new) PV-5 tray split (DQ-3 and every DQ card after it). The Pet note says "the archeus-tray process does not exist yet"; PV-5 is a row with its own note, and no card in this index builds the split. DQ-3 cannot start until it is built.

D12. (new) PV-4 spoken output (WQ-7; PV-31 spoken path) and PV-9 measurement (TQ-1, TQ-2). Both are rows with notes, not cards in this index; PV-9's numbers come from P21 data that does not exist yet.

D13. (new) PV-17 MCP server ADR (WQ-1 to WQ-3). The ADR is not written; PV17R-Q1 to Q6 are OPEN in the owner-decisions index. No card in this index builds it.

Notes that depend on a card that is itself a parked question: none beyond the BLOCKED lists in section 2 and in 2b.

---

## 5. Totals per version

Original 38 cards (unchanged figures):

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

All original cards: 28.625 d.

Added by pv20-v2index13 (2026-12-12): BQ-2a (M, 4 h = 0.5 d) and PQ-7a (S, 0.5 d) add 1.0 d to the V1.x figures above (BQ +0.5 d, PQ +0.5 d); the per-line sums above were not re-added.

Added on 2026-12-12 (52 cards, hours at 8 h per day; likely values where the note gives low/likely/high):

V1.x (35 cards):
- FQ-1..FQ-6 (index convention): S = FQ-1, FQ-2, FQ-6 (3 × 4 h = 12 h); M = FQ-3, FQ-4, FQ-5 (3 × 12 h = 36 h). 48 h = 6.0 d. FQ-6 is optional and parked on PV-40.
- NQ-1..NQ-4 (note's hour bands, midpoints: S 1 h, M 3 h): 1 + 1 + 3 + 3 = 8 h = 1.0 d. NQ-5 (L, not scheduled) is counted as a card but has no hours here.
- CQ-1..CQ-5 (likely hours from note): 3 + 1 + 9 + 3 + 7 = 23 h = 2.9 d. CQ-3 and CQ-5 are conditional on owner answers.
- UQ-1..UQ-8 (likely hours from note): 3 + 1.5 + 1.5 + 3 + 1 + 1 + 3 + 1.5 = 15.5 h = 1.9 d.
- EQ-1..EQ-7 (likely hours from note): 1.5 + 4.5 + 1 + 2.5 + 0.75 + 3 + 3 = 16.25 h = 2.0 d. EQ-6 and EQ-7 are owner-dependent.
- TQ-1..TQ-4 (index convention): S, M, S, S = 4 + 12 + 4 + 4 = 24 h = 3.0 d.
- Added V1.x: 48 + 8 + 23 + 15.5 + 16.25 + 24 = 134.75 h = 16.8 d.

V2 (17 cards):
- WQ-1..WQ-7 (hours from note): 12 + 12 + 4 + 4 + 4 + 4 + 4 = 44 h = 5.5 d.
- DQ-1..DQ-10 (likely hours from note): 1.5 + 1.5 + 5 + 1.5 + 1.5 + 1.5 + 1.5 + 1.5 + 3 + 1.5 = 20 h = 2.5 d. DQ-10 is blocked on PV-29 (V1.x) and is included.
- Added V2: 44 + 20 = 64 h = 8.0 d.

After the update (90 cards):
- V1.x: 30 + 35 = 65 cards; 198 + 134.75 = 332.75 h = 41.6 d.
- V2: 8 + 17 = 25 cards; 31 + 64 = 95 h = 11.9 d.
- All: 90 cards; 427.75 h = 53.5 d.

The added totals use the notes' likely values. Low and high are not summed here. The totals exclude the MR roadmap cards, the blocked owner waits, and NQ-5. The schedule impact of the blocked cards is not included.

---

## 6. Owner decisions still open

Parked in `owner-questions-r55.md` (Q206-Q215, original):
- Q206 (BQ-1): save timeout, 60 / 120 / 300 s (note recommends 120 s).
- Q207 (BQ-2): what counts as saved (note recommends a new commit read by Core).
- Q208 (Q-BQ3, card BQ-6): where the backup harness is named (note recommends an ordered list in project resource preferences).
- Q209 (Q-BQ4, card BQ-5): when a harness counts as out (note recommends the spawn breaker, 3 in 600 s).
- Q210 (Q-BQ5, card BQ-7): account on the backup harness (note recommends only accounts the project already allows).
- Q212 (SQQ-4, SQQ-5; SQQ-3 and SQQ-6 at risk): how a side question reaches a running agent (note recommends one-time deny at the next tool boundary).
- Q213 (SQQ-2): incomplete hand-back (note recommends report_invalid with a coordinator waiver).
- Q214 (SQQ-1): parse before the 2000-character cut (note recommends this).
- Q215 (SQQ-7): agents asking side questions through a CLI verb (note recommends yes).
- Q264 (NQ-2, SQQ-1): one owner of the hand-back summary cut (Recommended: SQQ-1 parses first, NQ-2 adds the refusal on top).
- Q266 (CQ-5, Q-CQ-e): completion hook advisory, exit 0, settle_task stays the gate (Recommended).
- Q267 (BQ-2a, Q-BQ6): save window during STOPPING allows only git add and git commit in the workdir, token checked first (Recommended).
- Q268 (PQ-7a, Q-PQ7a): one narrow allowlisted archeus plan submit row (Recommended).

Parked in the new notes (note-local ids; the notes say the owner is away; not checked against `owner-questions-r55.md`):
- PV-38 (FQ): Q-PV38-1 (what is a fan-out: plan tasks, recommended), Q-PV38-2 (per-run ceiling: per mission, recommended), Q-PV38-3 (count charged executions only, recommended), Q-PV38-4 (warn 25, pause 100, recommended; 100 is a guess), Q-PV38-5 (replay trigger: edited plan only, recommended).
- PV-36 (NQ): Q-1 (over-cap run-to-Core text: refuse, recommended), Q-2 (inbound hold: 5 min expiry, at most 100 held, recommended), Q-3 (agent-to-agent text in V2: no, recommended), Q-4 (cap value: 10 000 characters, recommended).
- PV-30/31 (WQ): WQ-Q1 (MCP timing: after PV-17 ADR, read-only first, recommended), WQ-Q2 (read only first, recommended), WQ-Q3 (per-execution token, recommended), WQ-Q4 (percentage with range and finish range, recommended), WQ-Q5 (silent reread, recommended), WQ-Q6 (PV-30 is the same work as MR-13, recommended).
- PV-32 (DQ): DQ-Q1 (Pet art, recommended: design pass after Q160), DQ-Q2 (build order against PV-5, recommended: after V2-A3a), DQ-Q3 (screen share, recommended: hide toggle only), DQ-Q4 (limit threshold, recommended: reuse pressure.view thresholds).
- PV-26 rubric (UQ): Q-UQ-a (model items gate only the accept, recommended), Q-UQ-b (changes_present as a mission-level row, recommended), Q-UQ-c (close index row R63-05 after reading it, recommended), Q-UQ-d (rubric names the exact command string, recommended), Q-UQ-e (link to Q-CQ-c).
- PV-34/35 (CQ): Q-CQ-a (test paths: project inspection plus tests/** and test_*.py, recommended), Q-CQ-b (checker tests from the worker's tree, recommended), Q-CQ-c (no completion hook yet, recommended), Q-CQ-d (bound = existing counters, recommended).
- PV-40 (EQ): Q-EQ-a (case file under tests/v1/fixtures, recommended), Q-EQ-b (live tier owner-run only, recommended), Q-EQ-c (owner confirms seed cases, recommended), Q-EQ-d (only the known false-done case blocks a merge, recommended).
- PV-41 (TQ): Q-TQ-a (Archeus-owned local store, recommended), Q-TQ-b (build the store after PV-9, recommended), Q-TQ-c (agent searches via a CLI or API route, recommended).

Gaps the owner has not answered and no parked question covers: the MissionQuestion kind filter for the AQ-3 hold (C4); the precedence of hook denies (C5); the Execution vs TaskHandback record shape (C1); the rename of `harness` (C8); the PQ-4 "RS-2" mapping (D4). New gaps from the eight notes: the cap on the NQ-2 summary cut (NQ-2 vs SQQ-1, Checks c4); the migration owner for FQ-4 (Checks c5); the CQ-1 vs PQ-5 precedence (C5 extended).

Not asked in this index. Under the owner's standing rule, these are open questions for the coordinator to put to the owner while he is in session.

---

## 7. Not checked

- The original index: no code file was opened. Every fact comes from the six original notes and the mission roadmap note, and the cited lines are the notes' own claims. The notes were written at different staging commits (194112f9, 16d683be, 39f3dd01, 3d173584, 7e2eabe63, 4122005e, and 2893b637 for the roadmap note); none was checked against main or against the current worktree.
- The new notes cite code at their own staging commits: PV-38 at 4fc498d58, PV-36 at a055beae4, PV-30/31 at fa874695f, PV-32 at 8baf2e5dc, PV-34/35 at fb55de32d, PV-26 rubric at a58fa4ccd, PV-40 at e52a4b2c6, PV-41 at cad9e48c3. Their line numbers were not re-checked against the staging worktree for this index.
- The PV row versions in docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md were read only for the status column (PV-33, PV-37, PV-39 show "parked"; PV-43 to PV-48 show "open"). The version column was not parsed cleanly, so the versions in this index are the notes' stated versions. PV-26 (row 509) and PV-34, PV-35 (rows 517, 518) read as V1.x in the row text. The BQ note says "nothing here is built before V2 admits PV-33 and PV-37" while its own table marks BQ cards V1.x; this is a conflict left for the owner.
- The owner files were read with grep for their Q-lines, not in full. Q157-Q159, Q160, Q177 (acceptance lines covering PV-28, PV-33, PV-37, PV-39, MR-4) and Q197-Q199 were taken from those lines. The note-local questions of the eight new notes were not checked against owner-questions-r55.md or owner-answers-r60.md.
- The MR card sizes come from the roadmap note's table; that table is INFERRED in the note itself, not confirmed. MR-10 to MR-14 have no rows in this index (Checks b1, c1).
- Hour figures for SQ, BQ, WQ, DQ, CQ, UQ, EQ were taken as given by their notes; none was measured. NQ sizes are the note's hour bands. FQ and TQ sizes are the notes' S/M tags, converted by the index convention.
- Day totals assume 8 active hours per day; that is a stated convention, not a project rule.
- The new cards' file lists are the notes' own; the notes say several files were not read (the coordinator brief for NQ-1, the assistant client module for WQ-4 to WQ-6, the PV-4 spoken path for WQ-7, the rendering code for DQ-7, the tray code for DQ-8, the fixture file name for FQ-6, the tests folder for NQ-3). Those cells say "not stated" or "not located".
- Not run: no test, no build, no git command, no network, no Qwen or Codex review. No mutation suite was run for EQ-4.
- The Checks section's dependency and ownership test uses the cards' stated files and depends-on lists only. A file a card reads but does not change is not counted as owned. Where a note names a file only by a pattern (for example a test folder), the card is not counted for that file.
- Q-number to card mapping for the BQ questions is by topic; the note does not map them.

---

## Sources (repo-relative)

Original six notes:
- docs/research/2026-12-pv47-pv48-design-note.md (PQ-1..PQ-8)
- docs/research/2026-12-pv43-pv44-design-note.md (RQ-1..RQ-5)
- docs/research/2026-12-pv45-owner-summary-style-note.md (SQ-1..SQ-5; SQ-6 dropped by Q190)
- docs/research/2026-12-pv28-slices-away-note.md (AQ-1..AQ-5)
- docs/research/2026-12-pv33-pv37-stop-backup-note.md (BQ-1..BQ-8)
- docs/research/2026-12-pv39-mr4-side-questions-note.md (SQQ-1..SQQ-7)

Added 2026-12-12:
- docs/research/2026-12-pv38-fanout-design-note.md (FQ-1..FQ-6)
- docs/research/2026-12-pv36-peer-message-design-note.md (NQ-1..NQ-5)
- docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md (WQ-1..WQ-7)
- docs/research/2026-12-pv32-pet-design-note.md (DQ-1..DQ-10)
- docs/research/2026-12-pv26-rubric-design-note.md (UQ-1..UQ-8; the DRAFT evaluator note docs/research/2026-12-pv26-evaluator-rubric-design-note.md has no card ids)
- docs/research/2026-12-pv34-pv35-checker-gate-design-note.md (CQ-1..CQ-5)
- docs/research/2026-12-pv40-eval-set-design-note.md (EQ-1..EQ-7)
- docs/research/2026-12-pv41-tool-output-design-note.md (TQ-1..TQ-4)

Dependency-only and reference:
- docs/research/2026-12-mission-roadmap-design-note.md (MR-1..MR-14; MR-1..MR-9 used as dependency rows)
- docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md (PV row status and versions)
- .collab/runs/owner-answers-r60.md (Q157-Q199)
- .collab/runs/owner-questions-r55.md (Q206-Q215)


## Coordinator proposals for the conflicts (2026-12-12, owner away; to confirm as Q216)

1. One Execution migration carries every new field (plan_state, plan_digest renamed plan_text_digest to avoid the Plan digest name, plan_text, goal_restatement, decisions_taken, next_steps, and now brief_hash and the stored result of FQ-4); MR-4's TaskHandback keeps the parsed copy, Execution keeps only what the gate reads.
2. AQ-3 holds unattended dispatch only on open MissionQuestions of kind intake or scope; a side question never holds work.
3. serve_hook order: e-stop and STOP first, then the BQ-2 SAVE allowance (git add and commit only), then the PQ-5 plan gate, then one pending side-question or inbound-text delivery (SQQ-4/5, NQ-4), then the existing policy judge (and the CQ-1 test-path deny as a policy rule inside it). A worker without an approved plan can still save on stop.
4. MR-4 wording follows Q213 once answered; until then SQQ-2 is not started.
5. The failure class stays 'harness'; the hand-off cause becomes 'harness_out'.
6. BQ-1 to BQ-8 belong to V2 (PV-33 and PV-37 are V2 rows); they are listed V1.x in their note by mistake. AQ-5 stays V2.
7. SQQ-6 depends on the MR lane cards (MR-8), not on PV-29 as a whole.
8. (new) One hand-back summary cut: NQ-2 (refuse over cap) and SQQ-1 (parse before the 2000-character cut) are one owner decision (Q-1 with Q214); merge them into one card or sequence them.
9. (new) One MCP/roadmap card set: WQ-1 to WQ-3 are MR-13 and WQ-4 to WQ-7 are MR-14 (Checks c1); keep one id per piece of work in the records.

---

## Checks (2026-12-12)

Method: the file ownership and depends-on lists of all 90 cards (the original 38 and the 52 added) were compared in a scripted pass over the card table above. A pair is a conflict (a) when both cards list the same file and neither depends on the other, directly or through a chain. Depends-on names that are not card ids are listed in (b). Duplicate work (c) is from reading the notes and the cited lines. Repo-relative paths only. Line numbers are the notes' own (section 7).

### (a) Same file, could run in parallel

Per file, the cards that list it and have no depends-on path between them. Serialize these or name one owner per file before the cards start. Pairs with a depends-on path are not listed.

- archeus/api/routes.py: PQ-1, AQ-1, SQQ-1, SQQ-2, SQQ-3, SQQ-5, FQ-5 (and TQ-3, which adds an api route, unordered with these). Original C12 plus FQ-5.
- archeus/api/schemas.py: PQ-1, AQ-1, SQQ-3, FQ-2, FQ-5. FQ-2 and FQ-5 are new.
- archeus/api/mcp.py (new file): WQ-2 x WQ-3, both after WQ-1. Create it in WQ-1 only.
- archeus/cli/gui.py: PQ-8 and DQ-1, DQ-2 (new, unordered); AQ-5 and DQ-1, DQ-2 (new, unordered). AQ-5 is ordered after PQ-8 only.
- archeus/core/application/conversation.py: RQ-1, RQ-2 x SQ-1, SQ-2 (original C13; the ordering is by function, not by depends-on).
- archeus/core/application/executions.py: PQ-5, PQ-6, RQ-4, BQ-5, BQ-7, BQ-8, SQQ-2, SQQ-4, SQQ-5, FQ-3, FQ-4, NQ-2, NQ-4, BQ-2a, PQ-7a. Original C5 extended: NQ-4 (serve_hook), FQ-3 (ceiling stop), FQ-4 (summary write), NQ-2 (end record, line 596).
- archeus/core/application/resources.py: BQ-6, BQ-7, BQ-8 x FQ-1, FQ-2 (new conflict: the mission spend and cap code of FQ-1 and FQ-2 is the code BQ-6/BQ-7 read and change for the backup route).
- archeus/core/application/work.py: PQ-1, PQ-3, PQ-4, PQ-6, RQ-5, AQ-2, AQ-3, SQQ-3, SQQ-5, SQQ-7, FQ-5 (original C7 and C12; FQ-5 is new).
- archeus/core/domain/entities.py: PQ-1, PQ-3, RQ-4, AQ-1, BQ-4, BQ-5, BQ-6, SQQ-1, SQQ-3, SQQ-4, FQ-1, FQ-4, NQ-4 (original C1, C10, C8; new: FQ-1 SPEND_CAP_KEYS at about line 846 sits beside BQ-6's RESOURCE_PREFERENCE_KEYS at line 844; FQ-4 and NQ-4 add fields).
- archeus/core/domain/guards.py: PQ-2, PQ-4, RQ-5, SQQ-2 (original, no new card).
- archeus/core/execution/manager.py: RQ-3, RQ-4, BQ-1, BQ-2, BQ-3, BQ-5, SQQ-1, FQ-1, FQ-3, FQ-4, NQ-4, TQ-1 (original C9 extended; FQ-1 touches the tick loop and pause path, TQ-1 the event lines 764-767).
- archeus/core/verification/reviewer.py: CQ-4, UQ-1, UQ-3, UQ-4, UQ-5, UQ-6 (all new; CQ-4 and UQ-4 are the same card, see c2).
- archeus/core/verification/worker.py: CQ-3, UQ-1, UQ-2 (all new).
- archeus/core/verification/evidence.py: CQ-3, UQ-2 (all new; CQ-3 is conditional).
- archeus/harnesses/claude_code/adapter.py: BQ-4, SQQ-1, NQ-2, CQ-5, TQ-1 (new conflicts: BQ-4 edits collect_result and the markers; SQQ-1 and NQ-2 the text cut at line 127 (c4); CQ-5 the hook events at lines 193-196; TQ-1 the output read at line 116).
- archeus/harnesses/hook.py: BQ-1, BQ-2, CQ-5 (CQ-5 is new; BQ-2 is ordered after BQ-1 only).
- assistant client module (not located): WQ-5, WQ-6 (both after WQ-4; WQ-5 and WQ-6 are unordered with each other).
- tests/v1/unit/test_rubric_gate.py: CQ-4, UQ-4, UQ-5 (same file; CQ-4 and UQ-4 are the same card).
- tests/v1/unit/test_checker_only.py: CQ-1, CQ-2.
- tests/v1/unit/test_orchestration_eval.py: EQ-1, EQ-2, EQ-3, EQ-5 (EQ-3 and EQ-5 are unordered with each other).
- tools/orchestration_eval.py: EQ-2, EQ-3, EQ-5, EQ-6 (EQ-3 x EQ-5 and EQ-5 x EQ-6 are unordered).
- Possible, file not named in the note: FQ-6 (fixture case file) against EQ-1 and EQ-7 (tests/v1/fixtures/orchestration_eval/cases.json). Name the file before FQ-6 starts.
- Possible, files not named: DQ-4 (turn on from the tray menu, settings store not named) against DQ-6 (claude_sessions/gui_qt.py menu).
- Possible, not on the list above: TQ-3 (api route) against FQ-5 and the routes file (c-list C12).

### (b) Depends-on that names no card in the index

b1. Resolved (v2stale12): MR-5, MR-6, MR-7 and MR-9 now have dependency-only rows (WQ-1 -> MR-7; WQ-2 -> MR-5, MR-7; WQ-4 -> MR-7, MR-9; WQ-7 -> MR-6). MR-13 and MR-14 are not named in any card's Depends column; they duplicate WQ-1..WQ-3 and WQ-4..WQ-6 (c1), and have no rows.

b2. Named by new cards, a row exists in the architecture doc, but no card builds it:
- FQ-6 -> PV-40 (parked). No EQ card is named. Fix: depend on EQ-1 and EQ-7, or drop FQ-6's dependency.
- WQ-1 -> PV-17 (MCP ADR, not written; PV17R-Q1..Q6 OPEN).
- WQ-7 -> PV-4 (spoken output, V2-A2, not built).
- DQ-3 -> PV-5 (tray split; the Pet note says the archeus-tray process does not exist yet).
- DQ-10 -> PV-29 (same as SQQ-6, original D1).
- TQ-1 -> PV-9 (numbers come from P21 data that does not exist yet).
- CQ-4 -> PV-26 rubric note: resolved. The note exists (`docs/research/2026-12-pv26-rubric-design-note.md`) and the CQ-4 row names it. The duplicate with UQ-4 stays open (c2).
- CQ-5 -> MR-8 (index row; ok).

b3. Carried from the original index and still dangling: "RS-2" (PQ-4 "PV-44 RS-2 brief line"; not an id in any note, section 4 D4); "PV-44" (PQ-7); "PV-29" (SQQ-6, section 4 D1).

b4. Questions named as dependencies (Q-1, Q-2, Q-3, Q-UQ-a, Q-CQ-a, Q-EQ-b, Q-TQ-a, ...) are parked questions, not cards. They are listed in section 6, not counted here.

### (c) Duplicate or overlapping work

c1. WQ-1..WQ-3 and MR-13; WQ-4..WQ-6 and MR-14 (and WQ-7 overlaps MR-14's spoken answer). The PV-30/31 note (section 2) says the MR-13 red test is PV-30 "word for word" and MR-14 is PV-31. Keep one id per piece of work. The index has no MR-13 or MR-14 row, so the duplicate is invisible to the index today (b1).

c2. CQ-4 and UQ-4 are the same loader. CQ-4 is defined in the PV-34/35 note (section 4) and restated as UQ-4 in the PV-26 rubric note (section 5, which calls it "the CQ-4 loader"). Both refuse a condition without a stored fact and a bound key. UQ-5 is partly covered by UQ-4 (its own note says so). Keep one card (CQ-4 is the one the PV-35 note names as the completion gate loader).

c3. NQ-4 and SQQ-4 are one mechanism: a held text delivered once as a deny at the next tool boundary through serve_hook. NQ-4 says so ("through SQQ-4"). NQ-4 adds only the source (owner text to a running execution, not a side question). Fold NQ-4 into SQQ-4 as a source flag, or keep NQ-4 as a thin card on top, decided once.

c4. NQ-2 and SQQ-1 change the same hand-back text cut. NQ-2 refuses text over the cap (PV-36 Q-1, recommended); SQQ-1 parses the full text before the 2000-character cut (Q214, recommended). They are on the same line (`archeus/harnesses/claude_code/adapter.py:127` and the end record at `archeus/core/application/executions.py:596`) and their recommended options differ in intent (refuse versus parse-first). One owner decision should settle both (coordinator proposal 8). Corrected 2026-12-12 after Codex review design-v2-index12 #4: the cut at adapter.py:127 runs before the end record, so NQ-2 as written would see at most 2000 characters. NQ-2 now keeps the raw length in the adapter; both cards need the raw text there, and Q264 orders them.

c5. FQ-4 and RQ-4 / SQQ-1 / PQ-3 add Execution fields. FQ-4's stored result overlaps the decisions and next-steps fields of SQQ-1 and the plan text of PQ-3. Add FQ-4 to the single migration (C1) and to the coordinator proposal 1; without it FQ-4 would be a second migration on Execution.

c6. FQ-6 and EQ-1 / EQ-7 both add cases to the PV-40 orchestration eval set. FQ-6 extends it with replay and cap cases; EQ-7 grows it to 20. Same set, two authors. Name one owner for the case file.

c7. CQ-2 (pin that no route reaches record, record_review, accept) may duplicate the existing "deliberately absent" pin in `archeus/api/routes.py:32-39`. The PV-34/35 note did not read that pin; it says CQ-2 may already pass. Check first; drop CQ-2 if covered.

c8. UQ-8 and PV-25 N2 (lesson exclusion): UQ-8 says check first that PV25-N2 is not implemented. Possible duplicate; not proven either way.

c9. CQ-1 (policy deny for test-path writes) and PQ-5 (plan gate denies write-class calls in serve_hook) both deny writes. They are not duplicates, but the precedence is undeclared (original C5). The CQ-1 note avoids a second branch by using evaluate_action; the rule order is still a hidden contract.

c10. TQ-1 records byte counts per tool result (`archeus/harnesses/claude_code/adapter.py:116`); PV-9 inventories the truncation sites and its numbers feed TQ-1 and TQ-2. Overlap in measurement, not in code. Keep PV-9 as the measurement owner.

c11. FQ-1 extends the existing per-mission token cap (T-1101: `archeus/core/application/resources.py:418-436`, `archeus/core/execution/manager.py:128`) with a count cap. Extension, not a duplicate; FQ-1 and FQ-2 share one reader, so they belong in one card or in order.

c12. DQ-1 and DQ-2 (new, `archeus/cli/gui.py`) and the existing SQ-5 (`claude_sessions/gui.py`) are different files with similar names. Not a conflict, but a reader may confuse them; the card text should give the full path.
