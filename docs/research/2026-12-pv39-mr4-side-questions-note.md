# PV-39 side questions and MR-4 hand-back fields: design note

Date: 2026-12-12. Status: DESIGN (read-only, no code changed). Base read: worktree HEAD 7e2eabe63. Rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-39 (line 522, V1.x, depends PV-29) and MR-4 (`docs/research/2026-12-mission-roadmap-design-note.md` line 157). Owner answer: `.collab/runs/owner-answers-r60.md` Q177 (line 107). Source of the lane idea: `docs/research/2026-12-agent-practice-scan-r1.md` item 11 (line 105, V1 UI), which cites Claude Code's agent view "Needs input" group with peek and reply. Reused records: `docs/research/2026-12-pv47-pv48-design-note.md` (MissionQuestion, PQ-1), `docs/research/2026-12-pv43-pv44-design-note.md` (Goal line, Q185, Q186), `docs/research/2026-12-pv33-pv37-stop-backup-note.md` (hook channel, send gap).

Restated goal (own words): on 2026-12-12 the owner added two acceptance lines. (a) PV-39: the needs-input lane should take a side question from the owner to a running agent, and the run should keep going while the question waits. (b) MR-4: a structured hand-back that lacks the "decisions taken" and "next steps" fields must be rejected. The job is to design both on the existing records (MissionQuestion, the Execution goal field, the hook deny path, the mission design's hand-back states) without inventing a channel the harness lacks, and to say plainly where the harness cannot do what (a) asks.

Direction, read as the scan reads it: the owner asks the running agent (peek and reply in the lane). The agent's own request for the owner is a different path: an approval halts the run today (section 1). A side question from the agent to the owner without stopping is a possible second direction, covered as card SQQ-7 and open question Q-D.


## Owner questions parked (2026-12-12, owner away)

Q-A to Q-D are parked as Q212 to Q215 with the recommendations below. The sibling PV-47/48 note cites serve_hook at executions.py:1296, which was right at its commit 194112f9; the function is at :1327 after fyq1511 (now :1339 at HEAD).

## 1. What exists (cites)

Harness and approvals:
- The hook is the only channel from a running agent to Core: `archeus/harnesses/hook.py:1-30` (header) and `:84-102` (answer shapes: allow, deny, halt; "only allow, halt and continue answer on stdout"). A deny is exit 2 with the reason on stderr; a halt is `continue: false` plus a PreToolUse deny (hook.py:1-30, PINNED).
- `serve_hook` is at `archeus/core/application/executions.py:1339` (PINNED). It halts unless the state is STARTING or RUNNING (`:1351-1352`, PINNED), halts on a repeated `seq` (`:1353-1354`, PINNED), checks the hook token, then judges the actions. The sibling PV-47/48 note cites 1296 for this function; that is stale (1296 is the destructive-command judge).
- An action needing approval (ASK) is recorded as `hook_asked` and the call is answered `halt` with "waiting for your approval (<id>)" (`executions.py:1392-1393`, PINNED from the 1325-1360 read). So an approval stops the run at the call.
- State machine: `RUNNING -> AWAITING_APPROVAL` on `hook_asked`, `AWAITING_APPROVAL -> STARTING` on `resume_approved` (`archeus/core/domain/states.py:167-168`, PINNED). `record_process` picks `resume_approved` at `executions.py:437-438` (PINNED) and refuses it if the approval is no longer granted (`:442-444`, PINNED from the read).
- `_hooks` (`archeus/core/execution/manager.py:920-969`, PINNED) reads pending requests, answers with `self.node.respond(...)`, and calls `_close_denied` on a deny or halt (`:969`, PINNED).
- `_close_denied` (`manager.py:786-797`, PINNED) closes the one open call the denied request named and restarts the idle clock. It does not end or fail the run. This is what makes a deny usable as a note without a stop.
- An exception in judging becomes a halt (`manager.py` `_hooks`, PINNED): the path fails closed.

Needs-input lane (client side):
- "Needs you" bucket: `archeus/cli/tui/_tables.py:126` (execution `AWAITING_APPROVAL` -> `needs_you`) and `:198` (task), `clients/app/src/state/presentation.ts:132` and `:226` (PINNED).
- Decision surface: `clients/app/src/surfaces/Attention.tsx:134` (approve through `api.decideApproval`) and `:151` (reject) (PINNED). Every item here is an approval; there is no question type.
- Negative search (PINNED): no peek, side-question, needs-input or reply feature in `archeus/` or `clients/app/src/`. The only "Peek" hit is `archeus/node/win32_mxc.py:295` (a Win32 pipe read, unrelated).

Reply to a running agent:
- Claude adapter `send()` raises `NotImplementedError` (`archeus/harnesses/claude_code/adapter.py:269-270`, PINNED). Fake harness `send()` raises too (`archeus/harnesses/fake.py:125-127`, PINNED). The protocol declares `send` at `archeus/harnesses/base.py:288` (PINNED); no headless path calls it.
- So the only mid-run text to the agent is a hook answer at a tool boundary. A text-only turn with no tool call never reaches the hook (stop note, Gap 4).

Hand-back and final report:
- The Claude adapter keeps `text[:2000]` of the `result` event as the summary (`adapter.py:127`, PINNED). The cap cuts a trailing field.
- `ExecutionResult` (`archeus/harnesses/base.py:255-272` and fields to 274, PINNED) carries `reported_summary`, `transcript_path`, `failure`, `halted`, `adapter_state`. Its docstring: "the reported summary is NEVER the completion signal".
- `_collect` (`manager.py:1015`, PINNED) calls `adapter.collect_result(handle)` at line 1026 (PINNED). The mission design already names this seam: "Adapter result reaches Core's end-recording path. Natural hand-back parser seam" (mission note line 43, citing `manager.py:1026`; `:968` is the deny check, not end-recording, so the cite was corrected 2026-12-12).
- The ended record stores `'summary': summary or e.summary` (`executions.py:607-608`, PINNED from the 585-600 read; line number from grep).
- No hand-back field exists today: no "decisions taken", "next steps" or "Goal:" anywhere in `archeus/` or `clients/app/src/` (PINNED, negative search).
- The mission design already defines the missing-report rule (mission note line 146): "Missing/malformed hand-back: preserve measured time/usage, mark `report_missing`/`report_invalid`, request bounded repair or coordinator reconciliation. Do not retry completed coding automatically merely to obtain paperwork. Existing verification decides acceptance; agent report never decides success." The schema is in mission note line 129: "schema-validated hand-back: completed/missing work, claimed outcome, evidence references, blockers and remaining estimate". MR-4 (line 157) names "new shared report parser". Neither exists in code (PINNED negative: no `report_missing` in `archeus/` except unrelated `isolation.py` names).
- Mission accept: `archeus/core/application/commands.py:551` `accept` moves REVIEWING -> COMPLETED guarded by `accepted` (PINNED from the 551-562 read), and the guard is `archeus/core/domain/guards.py:256` `accepted`: the latest review of the plan in force must accept (PINNED).

Records to reuse:
- MissionQuestion (PQ-1; PV-47/48 note lines 56 and 87): one row per question, `mission_id`, `seq`, `text`, `recommended`, `options`, `answer`, `state` in open, answered, superseded, `kind` in intake, scope. Mission-scoped. Q180 fixed the states.
- Goal line (PV-43/44 note line 91): the first line starting `Goal:` in `reported_summary` is stored as `Execution.goal_restatement`; a missing line writes `execution.restatement_missing`, the hand-back is still recorded, and Q186 says it is flagged and the coordinator decides. The PV-43/44 note puts the parse in `_collect` (RQ-4).
- Save and stop (stop note lines 24, 26, 27, 50, 53, 71-72): the hook can only allow, deny or halt; a deny reason is the one text the agent sees mid-run, and whether Claude Code shows it to the model is INFERRED (verify in BQ-2 with the real CLI).

## 2. Gap

- G1 (PV-39): no owner-to-agent path except a hook answer at a tool boundary. A side question has no record, no lane item and no delivery. The lane holds only approvals, and an approval halts the run.
- G2 (PV-39): no peek (read the running agent's state from the lane) and no reply.
- G3 (MR-4): no `decisions_taken` or `next_steps`; no shared report parser; the 2000-character cap (adapter.py:127) can cut them; `report_missing` and `report_invalid` are designed but not built.
- G4 (MR-4 vs Q186): MR-4 says "rejected"; Q186 says "flagged, the coordinator decides, no automatic block"; mission note line 146 says "bounded repair or coordinator reconciliation". Three phrasings of one event.

## 3. Smallest design per line

### PV-39: side questions without stopping the run

Feasibility, stated plainly: a side question answered in the middle of a running text turn is impossible with the current harness. Claude's headless adapter has no send channel (adapter.py:269-270), and the hook is the only path in, at tool boundaries. The smallest honest version is:

- Ask: the owner asks from the lane (a route, `POST` of a question on an execution). It is stored as a MissionQuestion row with `kind = 'side'` plus one new field `execution_id` (the extension of PQ-1: the record stays mission-scoped, and the execution is a reference). The state is open (Q180 states unchanged). No event that halts: the run stays RUNNING, and no `hook_asked` is written.
- Delivery: at the next tool boundary, `serve_hook` answers that one request `deny` with the reason "Owner question <id>: <text>. Reply in your next message, then go on." It goes through the existing `_hook_answer` and the existing deny close (`_close_denied`, manager.py:786-797), so the agent's call is closed and retried; the run is not failed. The row gets a new field `delivered_at` (set once). The state does not change to a new value: `delivered` is not a MissionQuestion state.
- Answer: the owner's answer is stored on the row (state answered). It is delivered the same way at the next tool boundary, once, as a deny reason with the answer text. A second answer is refused.
- Ceilings: (1) delivery needs a tool call; a text-only stretch gets nothing until its next call; (2) the deny costs one call; (3) whether the model acts on the reason is INFERRED (stop note line 72); (4) if the run ends first, the row is superseded and shown on the mission; (5) mid-sentence reply is impossible.

Fail-closed rule (hook.py header): a delivery bug denies calls, it never allows them. The card must test that one note is delivered once and never repeats.

### MR-4: hand-back fields and one rule for all three gaps

Fields: `decisions_taken` and `next_steps`, parsed with the same labelled-line parser as the Goal line. One shared report parser (MR-4's "new shared report parser"), in one module used by both the Goal line and the two new fields. This changes RQ-4 (PV-43/44 line 91 and card RQ-4 put the Goal parse in `_collect`): the parse moves into the shared parser, and `_collect` only calls it. The parse runs on the full `result` text before the 2000-character cut (adapter.py:127); the stored summary stays 2000 characters for display.

One rule (proposed, owner decides Q-B): a hand-back is validated by the shared parser against the required labelled fields: `Goal:`, `Decisions taken:`, `Next steps:`. Any missing field gives the execution status `report_invalid` (or `report_missing` when there is no hand-back at all), with event `execution.handback_incomplete` and the missing names. The hand-back and its measurements are always kept (MR-4 "malformed report preserves measurements"). Then the mission design's rule applies (mission note line 146): bounded repair (one retry, asked for the missing fields, no new coding run), then coordinator reconciliation. The coordinator's accept (`commands.py:551`, guard `accepted` at `guards.py:256`) is refused while the status is incomplete. The coordinator may waive it with a reason, recorded as an event. This is the Q186 step: "flagged, the coordinator decides", with no automatic block of the run or of the record.

So: "rejected" in MR-4 means "not accepted" (the accept gate); "flagged" in Q186 means "status shown to the coordinator"; "bounded repair" in mission note line 146 is the first step. All three hold. The same rule covers a missing `Goal:` line, so there is one rule, not two.

Adding the gate to `accepted` is a new guard condition: INFERRED that it fits there without change to other guards; SQQ-2 checks it.

## 4. Cards SQQ-1..

Estimate for this note's work (visible before start): low 2 h / likely 3 h / high 5 h. Active time for this revision: about 1.5 h (estimate, not measured).

Each card is an end-to-end slice with one whole-path check, observed through a route or event, not a layer.

| # | Card | Version/size | Files touched | Red test (whole path, fake harness) | Depends |
|---|---|---|---|---|---|
| SQQ-1 | Shared report parser for `Goal:`, `Decisions taken:`, `Next steps:`; values stored on Execution and read back by the execution read route | V1.x / M | new shared parser module under `archeus/harnesses/` (name INFERRED), `archeus/harnesses/claude_code/adapter.py` (call before the 2000 cut), `archeus/harnesses/base.py` (ExecutionResult), `archeus/core/domain/entities.py` (Execution fields, one migration with PQ-3), `archeus/core/execution/manager.py` (`_collect` 1023), `archeus/api/routes.py` (execution read) | fake hand-back whose last line is `Next steps: ...` after 5000 characters: the execution read route returns all three values; a hand-back without the `Next steps:` line returns it as null | RQ-3, RQ-4 (location changed to the shared parser), PQ-3 |
| SQQ-2 | Incomplete hand-back gate: status `report_invalid` / `report_missing`, event `execution.handback_incomplete`, accept refused, coordinator waiver with reason | V1.x / M | `archeus/core/application/executions.py` (status write), `archeus/core/domain/guards.py:256` (`accepted`), `archeus/core/application/commands.py:551` (accept), `archeus/api/routes.py` (waiver route) | whole path: fake run with no `Next steps:` line; read route shows `report_invalid` and the missing name; accept refused; waiver without reason refused; waiver with reason accepts and writes the event | SQQ-1 |
| SQQ-3 | Side question from the lane: ask route stores a MissionQuestion `kind='side'` with `execution_id`; run stays RUNNING | V1.x / M | `archeus/core/domain/entities.py` (MissionQuestion, shared with PQ-1, plus `execution_id`), migration, `archeus/core/application/work.py`, `archeus/api/routes.py`, `archeus/api/schemas.py` | ask on a RUNNING fake execution: the read route lists the row as open with its text; execution still RUNNING; no `hook_asked` event | PQ-1 |
| SQQ-4 | Deliver an open side question once, as a deny at the next tool boundary; run keeps going | V1.x / M | `archeus/core/application/executions.py` (`serve_hook` at 1327, before the policy judge), `archeus/core/domain/entities.py` (`delivered_at`), tests for the hook | whole path: fake hook requests: request 1 answered deny with the question text; the agent's call is closed (`_close_denied`); request 2 answered allow; the row shows `delivered_at` and stays open; the run stays RUNNING throughout | SQQ-3, PQ-5 (the hook gate pattern) |
| SQQ-5 | Owner answer delivered once at the next tool boundary; row answered; second answer refused | V1.x / S | `archeus/core/application/work.py` (answer), `archeus/core/application/executions.py` (`serve_hook`), `archeus/api/routes.py` | whole path: answer the delivered row; next request denied once with the answer text; the request after is allowed; read route shows state answered; a second answer is refused | SQQ-4 |
| SQQ-6 | Lane shows the side question as a question, with peek (state read) and the reply box; not as an approval | V1.x / M | `clients/app/src/surfaces/Attention.tsx`, `clients/app/src/state/presentation.ts`, `archeus/cli/tui/_tables.py`, the read route from SQQ-3 | whole path: a fake open side question on a RUNNING execution appears in the lane from the read route with its text and no approve or reject control | SQQ-3, PV-29 (the lane's grouping) |
| SQQ-7 | Agent-side side question: a CLI verb `archeus question ask` (a Bash call, not a write), run keeps going | V1.x / S | `archeus/cli/main.py`, `archeus/cli/_api.py`, `archeus/core/application/work.py` | whole path with fake harness: the agent calls the verb; the row reads open for the owner; execution still RUNNING; the verb is allowed by the hook (INFERRED, check in the test) | SQQ-3, PQ-7 (the verb pattern), PQ-7a (the hook admits the verb; Corrected 2026-12-12 after Codex review design-v2-index12 #3) |

Real-CLI confirmation that a deny reason reaches the model is not in these cards: it stays with stop-note BQ-2.

## 5. Owner questions

- Q-A (PV-39, holds SQQ-4 and SQQ-5): how an owner side question reaches a running agent.
  1. Deliver at the next tool boundary as a one-time deny reason (Recommended): the run keeps going; the cost is one denied call and no delivery while the agent writes text only.
  2. Show the question in the lane and deliver it at the next run start or resume only: no mid-run effect, no hook risk, no answer before the run ends.
  3. Defer PV-39 to V2 until the Claude CLI has a send channel (adapter.py:269-270 is unimplemented): no risk now, no feature now.
- Q-B (MR-4, holds SQQ-2): what an execution with an incomplete hand-back becomes. Decided (owner Q308, 2026-12-12): option 1, `report_invalid`.
  1. Status `report_invalid`, kept with measurements, bounded repair, accept refused until the coordinator waives with a reason (Recommended): matches MR-4's "rejected" (not accepted), mission note line 146, and Q186's "coordinator decides"; no automatic block of the run.
  2. Refuse the hand-back outright and store nothing: simplest reading of "rejected", but loses the measurements MR-4 says must survive a malformed report.
  3. Flag only, as Q186 says, with no accept gate: then MR-4's word "rejected" needs to be edited to "flagged" in the row.
  Built (fyq1606, 2026-12-14): an accept refused only by an open hand-back is held, not rolled back. The Review row and the paid call's end stay; the mission stays REVIEWING with no second review call; the verification worker makes the accept once the waiver is recorded. The answer of `record_review` lists the held executions under `held`.
- Q-C (the 2000-character cap, holds SQQ-1): where the labelled fields are read.
  1. Parse the shared parser on the full result text before the cut; the stored summary stays 2000 (Recommended): no new size limit, no prompt rule needed.
  2. Raise the stored summary cap to 16000 for every run: simpler, but more text kept on every end.
  3. Ask the worker to put the three fields in its first 2000 characters: no parser change, but it relies on the worker obeying the brief.
- Q-D (agent-side side questions, holds SQQ-7): may an agent ask the owner a side question without stopping?
  1. Yes, through the CLI verb (Recommended): the run continues; the owner answers from the lane; the answer is delivered at the next tool call.
  2. No, the agent asks only through an approval, which halts the run: smaller surface, and the scan's lane is then for approvals only.

## 6. Not checked

- No tests run (design only). Only this note was written; no commit, no remote, no network.
- Whether Claude Code shows a hook deny reason to the model mid-run: not verified; stop-note BQ-2 must check it with the real CLI. SQQ-4 depends on it.
- Whether a `deny` closed by `_close_denied` affects any retry budget or charge of the run: `_close_denied` was read (manager.py:786-797); the charge path was not traced.
- The policy judge inside `serve_hook` (after 1340) was not traced; SQQ-4 places delivery before it, and that placement is INFERRED to be safe.
- The Attention.tsx and TUI lane code was read at the lines cited, not as whole files.
- The full path from `result.reported_summary` to storage was read only at `executions.py:607-608`.
- The `accepted` guard's effect on other mission paths (guards.py:256) was not checked beyond its docstring-level body.
- The owner-answers file lives in the main repo; its line numbers are from grep.
- Effort numbers are estimates, not measured.
