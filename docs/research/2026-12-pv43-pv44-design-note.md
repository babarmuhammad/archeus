# PV-43 and PV-44 design note: intent restatement and goal restatement

Date: 2026-12-12. Status: DESIGN (read-only, no code changed). Staging commit read: 16d683be. Rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-43 (line 526, V2) and PV-44 (line 527, V1.x). Owner answers: `.collab/runs/owner-answers-r60.md` Q169 (line 99), Q170 (line 100), and Q180 to Q183 (lines 110 to 113) for the shared records. Sibling note: `docs/research/2026-12-pv47-pv48-design-note.md` (MissionQuestion, Execution plan fields, cards PQ-1 to PQ-8).

Restated goal (own words): two owner-approved rows. PV-43 (V2): before a mission is created, the assistant restates the owner's request and waits for a yes only when the reading is uncertain (low confidence) or the request is large; a small, clear request goes straight through. PV-44 (V1.x): every agent brief asks the agent to restate its card's goal first, the coordinator compares that restatement with the card before merging, and a hand-back that lacks the restatement is flagged. PV-44 also has to feed the coordinator review PQ-4 in the sibling note.

Estimate before work (given before reading): low 1.5 h / likely 2.5 h / high 4 h. Active time at the end (self-measured, approximate): about 1.0 h.

Every `file:line` below was opened in this session at 16d683be unless it is marked INFERRED. "PINNED by grep" means the line appeared in a grep result and was not opened in full.

---


## Owner decisions (2026-12-12, in session)

- Q184 (Q-PV43-a and b): ask for a yes when confidence is missing or below 0.6, or when requirements plus constraints are 6 or more; module constants, tuned later from data (Q-PV43-c taken as recommended).
- Q185 (Q-PV44-a): the restatement is required at plan submit, before any edit, and again in the hand-back.
- Q186 (Q-PV44-b): a hand-back without it is flagged on the execution; the coordinator decides, the merge is not blocked automatically.
- Q187 (Q-PV44-c): the brief also sends the task's own objective, not only its title.

## 1. What exists today

### 1a. PV-43: the path from a message to a mission

- The intent worker reads each owner message with the brain and then calls `apply_intent`: `archeus/core/missions/intent.py:140` (`_brain`) and `archeus/core/missions/intent.py:164` (PINNED).
- The brain's reading schema has `requirements` and `constraints` (arrays, max 20 items each, each item `{text, origin: explicit|inferred}`): `archeus/core/brain/intent.py:36` (`_ITEMS`), and the schema starts at `archeus/core/brain/intent.py:42`. It also has `confidence`, a number 0..1 or null: `archeus/core/brain/intent.py:68`, checked at `archeus/core/brain/intent.py:266`.
- `Conversation.apply_intent` (`archeus/core/application/conversation.py:573`) writes the `Intent` row with `confidence=p.get('confidence')` and `proposal=p` (conversation.py:587, PINNED). Then it routes:
  - `question` goes to `_answer`;
  - an unresolved mention or a material ambiguity goes to `_clarify` (conversation.py:599);
  - a conflict with a decision goes to `_challenge` (conversation.py:604);
  - otherwise `_commit` (conversation.py:605), then `_new_work` (conversation.py:667), then `_new_mission` (conversation.py:873) and `_mission` (conversation.py:854), which inserts a Mission and emits `mission.created`.
- `Intent` (`archeus/core/domain/entities.py:789`) holds `confidence` (entities.py:815), `proposal` (entities.py:818, the validated reading as a dict) and `resolution` (a free string). Its range check is at entities.py:826-829.
- **Confidence is written and never read by any routing branch.** `git grep confidence` in `archeus/core/application` finds only the write at conversation.py:587. `archeus/core/planning/planner.py:16` says "Confidence is recorded nowhere as a reason" (PINNED by grep).
- A restatement mechanism already exists in pieces:
  - `_challenge` (conversation.py:650) shows a card with `choices=['proceed', 'drop']` and sets `resolution='clarification_requested'`;
  - `choose` (conversation.py:761) answers that card. `proceed` re-applies the stored `it.proposal` through `_commit` "as it was validated (no second model call)" (conversation.py:763 docstring, PINNED); `drop` declines. The guard at conversation.py:768 accepts only intents that have `conflicts`;
  - `_pending_clarification` (conversation.py:953) maps a reply to its pending card, but only for card types `clarification` and `challenge` (conversation.py:956-959);
  - `_card` (conversation.py:271) builds a card dict; `_reply` (conversation.py:296) posts it.
- `_stale_target` (conversation.py:926) re-checks the target before a stored reading is applied.
- **Size before a plan exists:** there is none. Planning runs after intake, so task count, touches and estimates are unknown at intake. Task has `objective` (`archeus/core/domain/entities.py:1137`), `touches` (entities.py:1144), `acceptance` (entities.py:1151) and `estimate` 1 to 5 (entities.py:1152, range check at 1171-1172). The planner prompt asks for estimates (`archeus/core/planning/planner.py:96`). `work.py:195` records `'tasks': len(tasks)` on `plan.created`.
- Existing tunable pattern: `auto_approve_ceiling` (`archeus/core/application/commands.py:225`) returns a per-mission override from `resource_preferences` or a module constant `AUTO_APPROVE_CEILING`. A plan-size gate exists after planning: `plan_needs_approval` (`archeus/core/domain/guards.py:153`) asks the owner when the cost band is above the ceiling or a policy says ASK.

### 1b. PV-44: the worker brief and the hand-back

- **The brief today is two strings.** The first execution prompt is built at `archeus/core/execution/manager.py:422`: `'%s\n\n%s\n' % (m.objective, t.title)`. It adds opt-in memory (manager.py:420-421) and, for a continuation, the checkpoint suffix from `_continuation` (manager.py:611-624). The Task's `objective`, `touches`, `acceptance` and `expected_output` are not in the prompt. The worker is told the mission objective and the task title only (PINNED: the only prompt assembly in the execution path is manager.py:417-427).
- No restatement line exists in code: `git grep -i restat -- archeus` finds nothing (PINNED by grep). The PV-44 row says the line is already in the manual brief template; that template is outside `archeus/` and was not opened (see Not checked).
- **The hand-back is free text.** The Claude Code adapter takes the last `result` event's text and caps it at 2000 characters (`archeus/harnesses/claude_code/adapter.py:127`, `text[:2000]`), then sets `reported_summary=last.get('summary', '')` (adapter.py:326). `ExecutionResult` (`archeus/harnesses/base.py:257`) carries `reported_summary` (base.py:261), and its docstring says the reported summary is never the completion signal (base.py:258).
- `_collect` (`archeus/core/execution/manager.py:1015`) calls `adapter.collect_result(handle)` and writes `summary=result.reported_summary` (manager.py:1086, PINNED by grep for the write). Execution summaries are also set at `archeus/core/application/executions.py:407` and `:608` (PINNED by grep).
- No structured hand-back parser exists. MR-4 in `docs/research/2026-12-mission-roadmap-design-note.md:157` proposes a "new shared report parser"; it is not built.
- Coordinator decisions: `approve` (`archeus/core/domain/guards.py:306`) accepts only a `user_device` actor. The coordinator principal that PQ-4 needs does not exist yet (sibling note, section 3).
- Merging: `git grep` for a merge command in `archeus/core` finds nothing (PINNED by empty result). The "before merging" step of PV-44 is outside Core today (INFERRED: it runs in the coordinator's own workflow).

### 1c. The sibling note's records (reused here, not re-invented)

- `MissionQuestion` (PQ-1), the Execution plan fields `plan_state`, `plan_digest`, `plan_text` (PQ-3), `archeus plan submit` (PQ-7), and the coordinator review (PQ-4) with its dependency on PV-44 (sibling section 3).
- Q180 and Q181 put intake Q&A on MissionQuestion. That record is for missions, and PV-43 runs before a mission exists, so PV-43 does not use MissionQuestion. See section 2.

## 2. The gap

- PV-43: no routing branch reads `confidence` or any size measure before `_new_mission`. The owner's yes/no has no step: the only card with proceed or drop is for conflicts. A large or uncertain request creates a mission at once.
- PV-44: the worker prompt has no goal line and no card objective. The hand-back has no restatement field, and nothing flags its absence. The coordinator has no restated goal to compare with the card.

## 3. Smallest design that fits the existing boundaries

Principle: reuse the `choose` path and the `Intent.proposal` store for PV-43, the manager prompt and `_collect` for PV-44, and the sibling's Execution record for the restatement. Add no new record type.

### 3a. PV-43: the intake rule (owner-tunable)

**Rule.** After `apply_intent` has validated the reading and before `_commit`, a request needs the owner's yes when it is *uncertain or large*:

- uncertain: `confidence` is null or below `INTENT_CONFIRM_BELOW` (proposed default 0.6). A null confidence counts as uncertain, because the model gave no number;
- large: `len(requirements) + len(constraints)` is at least `INTENT_CONFIRM_ITEMS` (proposed default 6). Both lists are in the validated reading (brain/intent.py:36, :52), so this measure needs no plan.

Other routes are unchanged: `question`, material ambiguity (`_clarify`), conflicts (`_challenge`), and directives. A request that meets none of these goes straight to `_commit`, as it does today.

Constants sit beside `_commit` in `conversation.py`, in the pattern of `AUTO_APPROVE_CEILING` (commands.py:222). Owner tuning is a change to two numbers. A per-project override is a later question (Q-PV43-c).

**Restatement and where it is stored.**

- No new record. The restatement text is rendered from `it.proposal`: title, objective, desired outcome, requirements and constraints. It is the same dict that `choose` already re-applies, so the restatement and the applied plan cannot drift.
- Resolution `restatement_requested` (a new value of the free `Intent.resolution` string; INFERRED that nothing enumerates it, because `Intent.resolution` is typed `str` with no choices at entities.py:816 and no check was opened).
- The reply carries a card `_card('restatement', 'intent', it.id, text=restatement, choices=['proceed', 'drop'])` in the existing `Message.cards`. The card dict is the stored record of the restatement.
- `_pending_clarification` (conversation.py:953) also recognises card type `restatement`.
- `choose` (conversation.py:761) accepts resolution `restatement_requested` as well as the conflict case. `proceed` calls `_commit(it.proposal)` with no extra constraints. `drop` declines. Both reuse `_stale_target` (conversation.py:926).
- A free-text reply that is not a button choice is read again by the brain, as a clarification is today (INFERRED from the existing `_pending_clarification` flow).

### 3b. PV-44: the restated goal

- **Brief (manager.py:422).** The prompt sends the card's `objective` (Task, entities.py:1137) as well as the mission objective and title, and adds one fixed instruction: write a first line `Goal: <the card's goal in your own words>` before any work, and repeat it as the first line of the final report. The instruction is a constant next to the prompt builder. No model is called.
- **Store (Execution).** One new field `goal_restatement` on the sibling's Execution record (the same migration as PQ-3). It is written by the first of: the `archeus plan submit` goal field (sibling PQ-7, before any edit), or the hand-back's `Goal:` line. A later value that differs is flagged, not overwritten.
- **Hand-back check (`_collect`, manager.py:1015).** Parse the first line that starts with `Goal:` from `reported_summary` (base.py:261). The line sits at the start of the text, so the 2000-character cap (adapter.py:127) does not cut it. If the line is missing, record an event `execution.restatement_missing` with the execution id. The hand-back is still recorded. The flag is the only effect (see Q-PV44-b).
- **Feed into PQ-4 (coordinator review).** PQ-4 approves or refuses a worker plan before the first edit. It reads `Execution.goal_restatement` next to `Task.objective` and `Task.touches`. The restatement is the worker's claim; the card is the reference. The `touches` check stays deterministic, and the goal comparison is the coordinator's judgement (sibling Q183). A goal mismatch refuses the plan with a reason that quotes both texts. A missing restatement is refused with the flag, not silently passed.
- **Merge (outside Core).** Before a merge, the coordinator reads the same field and the hand-back flag. Core does not merge, so this step is a coordinator workflow step, not a Core card (INFERRED).

## 4. Proposed cards

Versions: RQ-1 and RQ-2 are V2 (PV-43). RQ-3 to RQ-5 are V1.x (PV-44). Each card is a thin end-to-end slice with one check that runs the whole path.

| # | Card | Version/size | Files touched | Red test | Depends |
|---|---|---|---|---|---|
| RQ-1 | Intake gate: `apply_intent` asks for a yes on an uncertain or large reading; `choose` applies the stored proposal on proceed | V2 / M | `archeus/core/application/conversation.py` (apply_intent 556, choose 744, _pending_clarification 936), tests for the intent path | Whole path, fake brain: a reading with confidence 0.4 creates no Mission and posts a `restatement` card; `choose proceed` then creates one Mission in CREATED with the reading's title. A high-confidence, small reading creates the Mission in the same turn with no card | none |
| RQ-2 | Rule constants and restatement text: `INTENT_CONFIRM_BELOW`, `INTENT_CONFIRM_ITEMS`, text rendered from `Intent.proposal` | V2 / S | `archeus/core/application/conversation.py` (constants beside _commit), test | Boundary table: confidence 0.6 passes, 0.59 and null ask; 5 items pass, 6 ask; a restatement lists title, objective and every requirement | RQ-1 |
| RQ-3 | Brief builder: send the card's objective and the `Goal:` instruction | V1.x / S | `archeus/core/execution/manager.py` (prompt at 419), test with `archeus/harnesses/fake.py` (start at 90) | Whole path: dispatch a task through the manager with the fake harness; the prompt the harness receives contains `Task.objective` and the `Goal:` instruction. Fails on the current prompt | none |
| RQ-4 | Restated goal on Execution: field `goal_restatement`, written at plan submit or hand-back, missing hand-back flagged | V1.x / M | `archeus/core/domain/entities.py` (Execution, shared with sibling PQ-3), persistence registration and migration, `archeus/core/execution/manager.py` (`_collect` 1012), `archeus/core/application/executions.py` (summary write 364, 565) | Whole path with the fake harness: a hand-back whose first line is `Goal: ...` stores the field; one without it writes `execution.restatement_missing` and leaves the field None; a second, different value is flagged; a summary longer than 2000 characters keeps its first line | RQ-3; sibling PQ-3 |
| RQ-5 | Coordinator review input: PQ-4 compares `goal_restatement` with `Task.objective` and title; refuses with a reason on mismatch or absence | V1.x / S | `archeus/core/application/work.py` (sibling PQ-4 review), `archeus/core/domain/guards.py` (coordinator principal, sibling PQ-4) | Whole path: dispatch, plan submit with a matching goal is approved; a goal about another task is refused with both texts quoted; a plan with no goal is refused with the flag, not approved | RQ-4; sibling PQ-4 |

Order: RQ-3 and RQ-1 (parallel, different versions), RQ-2, RQ-4, RQ-5. RQ-4 and RQ-5 wait for the sibling's PQ-3 and PQ-4 because they share the Execution record and the review.

## 5. Owner questions (with recommendations)

- **Q-PV43-a (what "large" counts, before a plan exists).** Answered by the owner 2026-12-12 (Q184): ask for a yes when requirements plus constraints are 6 or more, or when confidence is missing or below 0.6.
  1. Requirements plus constraints in the reading, at least 6 (Recommended): available at intake, from the validated reading.
  2. Plan size (task count or estimate sum), checked after PLANNING: exists only after planning, so it adds a second stop after the plan, not before a mission.
  3. Message length: simple, but it does not track how much work the request holds.
- **Q-PV43-b (what counts as low confidence).** Answered by the owner 2026-12-12 (Q184): confidence is low when it is missing or below 0.6.
  1. Below 0.6, and a null confidence counts as low (Recommended): balanced; null means the model gave no number.
  2. Below 0.8: stricter, more questions for the owner.
  3. Ignore confidence and ask only on material ambiguity (today's behaviour): fewest questions, but PV-43's "low-confidence" wording is not met.
- **Q-PV43-c (where the owner tunes the two numbers).** Answered by the owner 2026-12-12 (Q184): module constants, tuned later from data.
  1. Module constants in `conversation.py` now, a per-project override later (Recommended): the same shape as `AUTO_APPROVE_CEILING`, no new record.
  2. A per-project field now: needs a Project column and a migration (INFERRED: no such field exists today).
  3. A workspace setting: broadest, needs a settings store that this read did not find.
- **Q-PV44-a (where the restatement is required).** Answered by the owner 2026-12-12 (Q185): at plan submit, before any edit, and again in the hand-back.
  1. At plan submit, before any edit, and checked again on the hand-back (Recommended): PQ-4 can compare the goal before the first edit, which is what PV-48 wants.
  2. Hand-back only, as Q170 literally says: the comparison happens after the edits, too late to stop a wrong goal from being acted on.
- **Q-PV44-b (a hand-back without the `Goal:` line).** Answered by the owner 2026-12-12 (Q186): the hand-back is flagged; the coordinator decides; no automatic block.
  1. Flag it on the record and show it to the coordinator; the hand-back is still recorded and the coordinator decides (Recommended): matches PV-44's word "flagged".
  2. Block the merge until a new hand-back carries the line: stricter, one extra round trip per miss.
  3. Re-run the worker automatically: costs a full execution for a formatting miss.
- **Q-PV44-c (the card's objective in the brief).** Answered by the owner 2026-12-12 (Q187): the brief sends the task's objective as well as its title. Today the worker gets only the mission objective and the task title (manager.py:422).
  1. Send `Task.objective` too (Recommended): without it the worker cannot restate the card's goal.
  2. Send the title only and ask for a restatement of the title: weak, the title is short.

## 6. Not checked

- No tests were run and no code was changed; this is a design read only.
- Not opened in full: `archeus/core/application/work.py` beyond the function list and lines 136-200 and 328; the claude_code adapter's prompt delivery (adapter.py:250 onward); `archeus/core/execution/manager.py` beyond lines 395-432, 611-624, 1015-1033 and 1086; `archeus/harnesses/fake.py` beyond its `start` signature; the persistence registration and migration pattern; the GUI and TUI files that render cards (`choose` callers); the manual brief template (PV-44 says the restatement line is already there; it is outside `archeus/`, so not read).
- `Intent.resolution` values: INFERRED that the free string has no enumeration elsewhere; not confirmed by a grep of all readers.
- The "merge" step: not found in `archeus/core`. Its real location (the coordinator's workflow) was not read.
- Whether staging 16d683be matches `main`: not verified. The sibling note cited 194112f9 for its own reads; this note reads 16d683be.
- PV-47 and PV-48 are used only as dependencies (sibling note); their designs were not re-checked here.
- The thresholds 0.6 and 6 are proposals, not measured. No reading sample was run to see how often the brain returns null or low confidence.
