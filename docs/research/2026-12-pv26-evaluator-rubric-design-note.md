# PV-26 design note: evaluator step with a fixed rubric

Status: **DRAFT.** Not accepted as a whole; PV26-Q1 to PV26-Q7 and PV26-Q9 are accepted as recommended (owner, 2026-12-02, r59). Design note only. No code, no tests, no build. Nothing here authorises a V2 production phase, a push, or a change to the backlog row. Owner questions PV26-Q1 to PV26-Q7 and PV26-Q9 are answered (section 6); PV26-Q8 is a documentation item; the new findings PV26-N1 to PV26-N4 are open.
Owner status (fyq974): owner-answers-r59.md:66 accepts PV-26 Q1-Q7 and Q9 and adds the Q8 rows to the layer doc (2026-12-02). PV26-N1 to N4 are not in the answers and stay open. The DRAFT status above is unchanged by this line.

Base: branch `pv20-int36` at `982e2bfa`, read in the card worktree `pv20-fyq626` (created from that SHA). Every file:line below was opened on this base. Short paths are under `archeus/core/` unless a full path is given. Where a cite comes from another note, the section says whether it was re-checked here.

Source rows and notes: the PV-26 row of `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (line 505) and its neighbours PV-24 (503), PV-25 (504), PV-27 (506), PV-28 (507); the class legend (lines 472 to 476); research change 11 (`docs/research/2026-12-agent-coordination-research.md`, section 3, row 11, line 69) and its source F7 (section 2, lines 35 to 36); research change 8 and F9 (lines 66 and 41 to 42, the F9 entry is at line 41); `docs/research/2026-12-pv24-pv26-placement-note.md`; `docs/research/2026-12-pv25-reports-as-data-design-note.md`. The owner decisions index (`docs/research/2026-12-v2-owner-decisions-index.md`) has no PV26 row (searched: none found), so the PV26-Q and PV26-N numbers are new.

## 1. What PV-26 is and is not

**Row text (line 505):** "Evaluator step with a fixed rubric before a mission result is accepted (evaluator-optimizer)". Acceptance cell: "rubric document; tests that a result failing the rubric is not accepted". Phase V1.x, prerequisite PV-25, ADR first no, class V1.x, status parked.

**PV-26 is:**
- a fixed, versioned list of checks that a mission result must pass before the mission can move from REVIEWING to COMPLETED;
- split into checks Core can verify itself (Git facts, command exit codes, verification states) and checks only a model can judge (requirements met, risks, regressions);
- a rule that a Core check that fails, or a model item marked not met, cannot end in an accepting review.

**PV-26 is not:**
- a second model call that re-reviews the work. The reviewer call already exists (section 2). Adding a second evaluator is a cost increase with no fact behind it;
- the claim check on builder reports (PV-25): PV-26 reads what the reviewer and the verification record already hold, and does not parse the agent's self-report;
- the coordinator's lane review in research change 11 (a Codex or Qwen read-only review before the coordinator merges a lane). That is process, outside git and outside Core, and the placement note (section 3, PV-26) puts it in the coordinator backlog. This note covers the Core product part only, as the V2 row does;
- a replacement for the user's override (a human review, `Decisions.review`). The override stays as it is.

**Scope note on the research source.** The V2 row cites research change 11, but change 11 describes a coordinator lane gate (process). The row's Core reading is a choice made in the V2 document, not in the research. Section 7 records this.

## 2. What exists today (base 982e2bfa)

### 2a. Where a mission result is accepted

| Step | Where | What it reads |
|---|---|---|
| Mission reaches REVIEWING | `domain/states.py:107` (`VERIFYING -> REVIEWING`, trigger `verified`); guard `domain/guards.py:196-207` | every automatic success criterion PASSED and no human criterion open; at least one automatic criterion must exist |
| Failed criteria go straight to replanning | `domain/states.py:108` (`VERIFYING -> REPLANNING`, trigger `verification_failed`) | no review call; the review step never runs for a failed criterion |
| Review verdict recorded | `application/verification.py:574-613` (was :576-614 at 982e2bfa) (`record_review`), accept branch `:608-609`, changes branch `:610-611` (were `:610-611` and `:612-613` at 982e2bfa) | the verdict; a `reject` verdict is recorded as a Review row and does not move the mission (no branch acts on it) |
| Mission accepted | `application/commands.py:551-560` (was :536-545 at 982e2bfa) (`accept`, guard `accepted`); guard `domain/guards.py:256-259` | the latest Review row of the plan in force, field `state` (`ACCEPTED`); `commands.py:267` (was :252 at 982e2bfa) builds it as `reviews[-1].entity.state` |
| Changes requested | `application/commands.py:544-550` (was :529-534 at 982e2bfa) (`request_changes`); state `domain/states.py:111` (`REVIEWING -> REPLANNING`) | the verdict only |
| Replan budget | `domain/guards.py:220-225` (`replan_budget_exhausted`): used = plan_version - 1 against `Mission.max_replans`; default `domain/entities.py:890` (was :829 at 982e2bfa) (2); decision list `application/commands.py:277` (was :262 at 982e2bfa) (REPLANNING) | the plan version; which state the budget check ends in was not traced |

The guard `accepted` reads one fact: the latest review's state. It does not read `independent`, the checks, the numstat or the review's lists. Searched: no guard in `domain/guards.py` or `application/commands.py` names `independent`.

### 2b. What the reviewer rubric is today

**The rubric is model-chosen within a fixed schema, with one Core rule.**

- **Fixed part.** `verification/reviewer.py:18-25` (`SCHEMA`): verdict in `accept | changes_requested | reject`; a `summary` of at most 2000 characters; five lists (`requirements_met`, `requirements_missing`, `risks`, `regressions`, `follow_up`), each at most 20 strings of 500 characters (`_LIST`, line 19). `PREFIX` (lines 27-35) is the fixed instruction: answer accept only when nothing required is missing.
- **Core rule beyond the schema.** `reviewer.py:66-70` (`check`): an accept that lists a missing requirement is a problem. That is the only rule Core applies to the verdict. `calls.py:185-196` (`_problems`) runs the schema and then the rule.
- **Retry on a bad answer.** `calls.py:44` (`ATTEMPTS = 2`) and the loop at `calls.py:141-162`: an answer with a problem is asked again once; after two invalid attempts the call ends `invalid`.
- **Rules file (already exists, opt-in).** `reviewer.py:38-44`: `REVIEW.md`, read at the mission's base commit (`verification/worker.py:600-601` (was :597-598 at 982e2bfa), through `node/local.py:1455` (was :1407 at 982e2bfa) `git_file`, never from the head or a workspace); opt-in key `review_rules` (`reviewer.py:40`, `domain/entities.py:1800` `CONTEXT_OPT_INS`; was `domain/entities.py:1685-1686` at 982e2bfa). `reviewer.py:47-63` (`rules`) adds those lines and up to ten CONFIRMED lessons whose source is a review (`reviewer.py:52-54`). The rules "may add requirements or risks; they never make a missing requirement acceptable" (header, lines 42-44).
- **Who can override.** A user device records a review with `Decisions.review` (`application/verification.py:411-416`, `user=True`, actor must be a user device, `:586-587`; was `:587-588` at 982e2bfa). Its verdict is always independent (`:593`; was `:595` at 982e2bfa). `request_changes` is the user's override of a model `changes_requested` path in the commands layer (`commands.py:544` (was :529 at 982e2bfa)).

**Who answers and how it is routed.** `verification/worker.py:588-635` (was :585-632 at 982e2bfa) (`_review`): the review is a call with `purpose='review'`, `no_tools=True` (`:615-618`; was `:612-615` at 982e2bfa), and the accounts that ran the work are forbidden for it (`reviewer.forbidden`, `reviewer.py:134-136`). If no independent resource is free, the review runs anyway (`worker.py:620-622`; was `:617-619` at 982e2bfa). `reviewer.independent` (`reviewer.py:139-147`) computes the flag that is stored; no guard reads it (section 2a).

**Trigger.** `worker.py:138` puts `review` in the due list only when the mission is REVIEWING; `_review_due` (`worker.py:181-188`) allows one review per plan and stops after `REVIEW_CALL_ATTEMPTS = 2` failed calls for that plan (`application/verification.py:41`).

### 2c. What the reviewer sees

`reviewer.py:73-118` (`prompt`): the objective, requirements, constraints and success criteria (lines 78-87); each task with its acceptance and each verification as **check name and result only** (lines 93-98), plus advisory findings from the weakening check (lines 99-102, at most 20 per check, JSON-quoted and scrubbed); the execution summary as `CLAIM by the agent`, JSON-quoted, cut to 500 characters (lines 103-107); the mission's own checks as criterion and state (lines 108-114); and the mission diff as `added deleted path` rows, **cut to 80 rows** (lines 115-117). The command output text is not in the prompt; only the artifact id is stored (`verification/evidence.py:107-124`).

The mission diff is `git_numstat` (`worker.py:596` (was :593 at 982e2bfa), `node/local.py:1442` (was :1394 at 982e2bfa)). It is withheld for a guarded mission (`worker.py:593` and `:596-597`; was `:593-594` at 982e2bfa), and the withheld text is at `:611-612` (was `:608-609` at 982e2bfa). The prompt carries file paths and counts, not file content.

### 2d. The mission-level checks the verdict sits after

- `verification/worker.py:522-584` (was :519-581 at 982e2bfa) (`_verify_mission`) runs the project's test and build commands at the mission head (`evidence.run_commands`, `:568`; was `:565` at 982e2bfa), adds the tree check (`_tree_check`, `:512-520`, `:567` and `:575`; were `:509-517`, `:564` and `:572` at 982e2bfa), and records the verification per criterion. It does **not** call `evidence.changes_check` (`evidence.py:183-197`; was `:177-191` at 982e2bfa); a mission has no diff-stat check of its own. The task path does call it (`worker.py:366-367`; was `:364-365` at 982e2bfa).
- `application/verification.py:56-68` (`verdict_of`): FAILED if any check failed, ERROR if any errored or no command check ran, else PASSED. A criterion's PASSED state is what the `verified` guard reads (section 2a).

So a mission result reaches the reviewer only after its automatic criteria passed. The verdict itself is not compared with the checks or the numstat (section 6, PV26-N2 explains why this is still a gate).

### 2e. Lesson pass (the other reader of review prose)

`knowledge/passes.py:336` (`lessons`): review findings (`requirements_missing`, `regressions`, `risks`; `FINDING_LISTS` line 87; at most 20 findings of 300 characters, `FINDINGS_MAX, FINDING_CHARS` line 85) are read into the lesson prompt (`found`, lines 347-349), and `reviewed=bool(found)` is passed on (line 366). `application/knowledge.py:397-429` (was :393-425 at 982e2bfa) (`record_lessons`) marks a lesson `review`-sourced when the model says so and `reviewed` is true (line 409; was :407 at 982e2bfa); `CORROBORATION = 2` (line 27) confirms it after two missions. `context/assemble.py:102-103` (was `:98-100` at 982e2bfa) keeps review-sourced lessons out of worker context. `reviewer.py:52-54` puts them into the reviewer's rules, only when the project opted in (section 7, correction C1).

### 2f. Not found

- A rubric document, rubric schema or rubric test: searched `archeus/` and `docs/` for "rubric": only prose uses in unrelated notes, and the PV-26 row itself. No file named as the rubric exists at this base.
- Any code that compares a review verdict with the numstat, the command checks or the weakening advisory (`evidence.py:340-376` (was :339-377 at 982e2bfa)): not found. This matches the PV-25 note's finding.
- Any use of `Review.independent` in a guard: not found (section 2a).
- A cost figure for a review call (tokens, money or seconds): not found in code or in the notes read.

## 3. Design options and recommendation

### 3a. Options

**A. Keep the model-chosen review and add nothing.** Cost: none. The verdict stays free of any Core fact beyond the criteria gate that already runs before REVIEWING. Gap: a model accept with a failing mission-level diff check cannot be caught, because no such check exists at mission level (section 2d).

**B. A second evaluator call with a rubric.** A separate model call reads the same prompt and answers a fixed checklist. Cost: one extra call per plan version, plus retries. Gap: a second model judgement on the same facts adds no fact, and the existing call already has the schema and the independence routing.

**C. A committed rubric file read at the base commit, with Core-checkable items enforced in Core and model-judgement items enforced in the existing reviewer rule.** The rubric is one file, read the way `REVIEW.md` is read today, under the existing opt-in. Core items are checked by Core against facts it already holds. Model items are answers inside the existing single review call, enforced by extending the rule at `reviewer.py:66-70`.

**D. Code-only rubric (a Python constant).** Cost: a deploy to change it. Gap: a project cannot tune it, and it is not a document a reader can review.

### 3b. Recommendation: option C

**Format and location (PV26-Q1).** A JSON file `REVIEW_RUBRIC.json` at the repository root, read at the mission's base commit with `git_file` (`node/local.py:1455` (was :1407 at 982e2bfa)), exactly as `REVIEW.md` is read (`worker.py:600-601`; was :597-598 at 982e2bfa), under the existing `review_rules` opt-in (`reviewer.py:40`). Shape, fixed and closed:

```
{"version": 1,
 "core": ["criteria_passed", "changes_present", "no_failed_check", "tree_clean"],
 "model": [{"id": "M1", "text": str <= 300}]}      # at most 20 model items
```

- `core` is a list of names from a closed set; each name is a rule Core implements (section 3c). An unknown name is refused.
- `model` items are questions the reviewer answers in the existing schema, under `requirements_met` or `requirements_missing` with the item id as the prefix. They are not a new schema.
- Unknown keys are refused. A file that does not parse, or has the wrong shape, is read as **no rubric, and the review records that the rubric was refused**. Fail closed is not chosen here because the file is opt-in and a bad file must not hold every mission of a project.
- Absent file: today's behaviour, unchanged.

**What the rubric checks.**

Core facts, blocking, checked by Core (no model involved):
1. `criteria_passed`: every automatic criterion PASSED at the mission head. Already true before REVIEWING (`domain/guards.py:196-207`); the rubric names it so the rule is visible.
2. `changes_present`: a code mission's diff is not empty. **New.** The mission path has no such check (section 2d). Implemented by calling the same numstat rule as `evidence.changes_check` (`evidence.py:183`) at mission level, over `integration_base..integration_head`.
3. `no_failed_check`: no latest verification row of the mission has a `fail` or `error` check (`verdict_of`, `application/verification.py:56-68`). Already true through `criteria_passed`; named for the reader. (see Open design gaps r66-2)
4. `tree_clean`: the mission workspace held no tracked change around its commands (`_tree_check`, `worker.py:512-520`; was :509-517 at 982e2bfa). Already a check row. (see Open design gaps r66-2)

Model judgement, advisory unless marked not met:
- the `model` items, and the existing lists `risks` and `regressions`. A model item marked not met is a missing requirement and is refused as an accept by the existing rule (`reviewer.py:66-70`, extended to cover the item ids). (see Open design gaps r66-4)

**How a failing rubric blocks acceptance (PV26-Q2, PV26-Q3).**
- A failing Core fact never reaches review: `verification_failed` moves VERIFYING to REPLANNING (`archeus/core/domain/states.py:108`). For the proposed `changes_present` check, a mission-level verification would record a `fail` check, which would make the criterion FAILED and take the same path (not built; design only). (see Open design gaps r66-3)
- A model item marked not met: decided (owner r59, 2026-12-02, PV26-Q3) to give `changes_requested`, which goes to REPLANNING, never `reject`. Code today still takes the older path: `archeus/core/calls.py:141-162` asks once more; if the second answer is also invalid, the call ends `invalid` and the review is not recorded (`worker.py:623-624`; was :620-621 at 982e2bfa). No accept is recorded. After `REVIEW_CALL_ATTEMPTS = 2` failed review calls, `_review_due` (`worker.py:181-188`) stops scheduling reviews, and no `Review` row is written. The mission then stays REVIEWING with no automatic exit in code (no timeout; `archeus/core/domain/states.py:110-111` leave REVIEWING only on a review). The only exit in code is a user review (`application/verification.py:411-416`, `verification.py:583` [STALE at 397f6b92: 583 is the "a review needs REVIEWING" refusal in `record_review`; the user-device branch is at `application/verification.py:586-587`]). Recovery after exhaustion is PV26-Q9 in section 6. The former reference "section 3d" names no section in this note.
- A model `changes_requested` remains the path to REPLANNING. The rubric never routes to `reject`; `reject` stays a user decision.

**Separate model call (PV26-Q4).** No. Keep the one review call (`worker.py:615-619`; was :612-616 at 982e2bfa). Rubric items go into the same prompt and the same schema.

**Loop bound (PV26-Q5).** No new counter. Two bounds already exist and are used:
- per plan: `REVIEW_CALL_ATTEMPTS = 2` failed review calls, then the worker waits for the user (`application/verification.py:41`, `worker.py:181-188`);
- per mission: `Mission.max_replans = 2` (`domain/entities.py:890` (was :829 at 982e2bfa)), checked by `replan_budget_exhausted` (`domain/guards.py:220-225`). Counting plan versions (`plan_version - 1`), the guard's arithmetic allows at most three plan versions before it fires (arithmetic read, not run). The state the budget ends in was not traced.
- per call: `ATTEMPTS = 2` (`calls.py:44`), so one review step is at most two model calls per plan, four with the plan-level retry. These are counts of calls, not of tokens. Their cost in tokens and money was not measured.

**Cost.** One review call per plan version, as today. The rubric adds prompt text (up to 20 items of 300 characters, and the closed `core` list). No new call. Cost figures: not found.

**Interaction with the user's override.** Unchanged (`application/verification.py:411-416`). A user review is recorded as `reviewer='user'`, independent, and moves the mission by the same branch. The rubric does not override it. PV26-Q6 records this.

## 4. Interaction with PV-23, PV-24, PV-25, PV-28

- **PV-23 (state vocabulary).** A failed Core rubric item is a `fail` check, which PV-23 maps to FAILED (display), and a mission route to REPLANNING, which PV-23 already lists (`states.py:108`, `:111`). A refused rubric file is a review note, not a state. PV-23 Q1 (display or stored state) applies unchanged. No new stored state is needed for PV-26.
- **PV-24 (claim board).** No overlap. The rubric is read from the base commit, never from a claim, so no lock or lease is involved.
- **PV-25 (reports as data).** PV-26 depends on PV-25 in the row. The two notes agree on the central point: the reviewer must not read the agent's prose as evidence. PV-26 adds one more rule: the `model` items answer a fixed checklist, and their answers never feed the lesson pass. PV25-N2 and PV26-Q7 say the same thing. PV-25 proposed a `report` object checked against Core facts. PV-26 needs nothing from it for the Core items, because the rubric checks Core's own verification rows and numstat. PV-25's option B is still needed for the builder's claim, which PV-26 does not read.
- **PV-28 (Task fields).** `review_gate` (PV28-Q4 and S16: `none` or `human` only in V1.x) is per task. The rubric is per project and per mission base, so the two do not conflict. PV-28's `independent_code` option, which was waiting for a full read of `reviewer.py`, is answered in part by section 2b: `independent` is stored and no guard reads it (PV26-N1).

## 5. Risks and failure modes

1. **Loop between REVIEWING and REPLANNING.** Bounded by `max_replans` (section 3b). A rubric item that the model can never mark met would burn the plan budget with no progress. Mitigation: the rubric's model items must be phrased as checkable against the prompt; the note does not give a number for how often this happens (not measured).
2. **Rubric gaming.** The model answers the model items. A model that wants to accept can mark an item met. Core items are not gameable (Core computes them). (see Open design gaps r66-2) Model items are only as good as the prompt, and the prompt shows the reviewer check names and results, not the code. Mitigation: keep model items few (20 at most) and state the evidence they cite is only the check names, the claim and the paths.
3. **Prompt injection through the result text.** The `CLAIM` is scrubbed, JSON-quoted and capped at 500 characters (`reviewer.py:103-107`), and labelled as not evidence (`PREFIX`, line 34). Advisory findings are JSON-quoted (`reviewer.py:100-102` (was :99-102 at 982e2bfa)); the weakening check cuts the test name and the marker text to 80 characters (`evidence.py:280` (was :274-276 at 982e2bfa), `_clip`, used at `:318` and `:326`; were `:311` and `:319` at 982e2bfa), but not the path. The mission diff rows carry **file paths** into the prompt (`reviewer.py:115-117`); the whole prompt is scrubbed (`reviewer.py:118`) but a path is not quoted, so a file named with instruction text reaches the prompt as plain text (PV26-N3). The lesson pass reads review findings (`passes.py:347-349`), and a model-written lesson can come back to the reviewer through the rules, only under the opt-in (`reviewer.py:52-54`, `:40`).
4. **Cost.** No new call under option C. Prompt growth is bounded by the caps above. Real cost numbers: not found.
5. **Rubric file trust.** The rubric is read at the base commit (`worker.py:600-601`; was :597-598 at 982e2bfa), so an agent working on the mission branch cannot change it for the mission under review. A rubric committed to the base by a previous mission is trusted, as `REVIEW.md` is today.
6. **Rubric refused silently.** The malformed-file rule (section 3b) must write a review note; a silent fallback would hide a broken rubric from the user. Test required (section 8 of this note, to be written with the card).
7. **Independence not enforced.** The review may run on the same account as the work when no other is free (`worker.py:620-622`; was :617-619 at 982e2bfa). `independent` is stored and read by nothing that gates (PV26-N1). PV-26 does not fix this; it is recorded.
8. **Replan budget end state not traced.** `replan_budget_exhausted` is checked in REPLANNING (`commands.py:277`, the REPLANNING list; was :262 at 982e2bfa); what the mission state becomes when the budget is used was not traced in this note.

## 6. Owner questions

Each question has one recommendation. The owner accepted PV26-Q1 to PV26-Q7 and PV26-Q9 as recommended on 2026-12-02 (r59). The owner note on that answer, verbatim: "cap 40, route above 40 to a person"; the note does not say which question that cap belongs to.

1. **PV26-Q1. Rubric format and location.** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: a committed `REVIEW_RUBRIC.json` at the repository root, read at the mission base commit, under the existing `review_rules` opt-in, with the closed `core` list and the `model` list of section 3b.
2. **PV26-Q2. Which items block?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: Core items block through the verification path (criteria and the new mission diff check); model items block an accept only when the model marks them not met, through the extended `reviewer.check` rule.
3. **PV26-Q3. What verdict does a failing rubric give?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: `changes_requested`, which goes to REPLANNING and uses the replan budget. Never `reject`, which stays the user's decision.
4. **PV26-Q4. A separate evaluator call?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: no. One review call (`worker.py:615-619`; was :612-616 at 982e2bfa) carries the rubric in its prompt and its schema.
5. **PV26-Q5. Loop bound.** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: the existing `max_replans = 2` (`domain/entities.py:890` (was :829 at 982e2bfa)) and `REVIEW_CALL_ATTEMPTS = 2` (`application/verification.py:41`); no new counter.
6. **PV26-Q6. User override.** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: keep the user review as it is (`application/verification.py:411-416`). The rubric does not override a user's review, and a user's review is recorded with its verdict as today.
7. **PV26-Q7. Review findings in the lesson pass.** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: exclude review findings from the lesson input (`knowledge/passes.py:347-349`) until PV-26 is accepted and built, as PV25-N2 recommends. The same rule keeps `model` answers out of the lessons. Built: review findings are no longer lesson input and stored `review` lessons are no longer review rules; the line numbers above and in section 2e describe the earlier code.
8. **PV26-Q8. Mission-level diff check.** Recommendation: add `changes_present` as a Core rule for code missions (section 3b, item 2), so that a code mission cannot pass review with an empty diff. The check reuses the numstat rule of `evidence.changes_check` (`evidence.py:183`). (see Open design gaps r66-3)
9. **PV26-Q9. Recovery after the review retries are used up.** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: changes_requested. When `REVIEW_CALL_ATTEMPTS` (`application/verification.py:41`) review calls have ended invalid, Core records one review with verdict `changes_requested` and the unmet item ids as its missing requirements. The mission then goes to REPLANNING, bounded by `max_replans` (`domain/entities.py:890` (was :829 at 982e2bfa)). The alternative, invalidate-with-recovery, keeps the mission in REVIEWING until a user reviews it, which is what the code does today (`worker.py:181-188`).

**New findings (PV26-N), each with one recommendation:**

- **PV26-N1 (NEW). `independent` is stored and gates nothing.** Read only by events and by `automations.py:493` (was :482 at 982e2bfa); no guard reads it (section 2a). Recommendation: state this in the PV-26 acceptance cell, and make enforcement of independence a separate row if the owner wants it.
- **PV26-N2 (NEW). The verdict is not compared with the checks, but the order is a gate.** The verdict is taken from the model (`worker.py:630`; was :626-627 at 982e2bfa); but REVIEWING is reachable only through `verified` (`states.py:107`, `guards.py:196-207`), so a failing automatic criterion never reaches a review. Recommendation: describe this in the PV-26 note and in PV-25 section 5 risk 6 (correction C2), and add the mission diff check (PV26-Q8) so the gate covers the diff too.
- **PV26-N3 (NEW). Mission diff paths reach the prompt unquoted.** `reviewer.py:115-117` prints `added deleted path` rows; they are scrubbed with the whole prompt (`reviewer.py:118`) but not quoted. Recommendation: quote the path as JSON, as the advisory findings are already quoted (`reviewer.py:100-102`; was :99-102 at 982e2bfa), and cut it to a fixed length. This is a small change and belongs with PV-26 or PV-25, not in a separate row.
- **PV26-N4 (NEW). A rubric-like file already exists.** `REVIEW.md` with the `review_rules` opt-in (T-1106, `reviewer.py:38-63`) is a free-text rules file read at the base. The V2 row's "rubric document" does not mention it. Recommendation: keep `REVIEW.md` for free-text rules and add `REVIEW_RUBRIC.json` beside it (option C), so the two do not merge.

## 7. Corrections to other V2 docs

Each correction was checked on base `982e2bfa`.

- **C1. PV-25 note, section 5, risk 4.** The note says review prose feeds the reviewer's rules "after two missions" (`knowledge.py:27`, `reviewer.py:52-54`). It omits the gate: `reviewer.py:52-54` lists the lessons, but `_review` adds them to the prompt only when the project opted in (`worker.py:591-602`, `reviewer.RULES_OPT_IN`, `reviewer.py:40`). Recommendation: add "under the `review_rules` opt-in" to that risk when the PV-25 note is next edited.
- **C2. PV-25 note, section 5, risk 6.** The note says it was "not traced whether `verified` blocks that before REVIEWING". It is now traced: `verified` requires every automatic criterion PASSED and no open human criterion (`domain/guards.py:196-207`; `states.py:107`). Recommendation: replace "not traced" with the cite, and keep the point that the verdict itself is not compared with the checks.
- **C3. PV-25 note and placement note (PV-25 and PV-26 entries).** Both cite `worker.py:596` (was :593 at 982e2bfa) and `worker.py:601-629` for the review path. At base `982e2bfa` those lines hold (`:596` the diff, `:600-604` rules and prompt, `:615-618` the call; were `:593`, `:601-602` and `:612-615` at 982e2bfa), inside the function `_review` at `worker.py:588-635` (was :585-632 at 982e2bfa). Recommendation: no line correction needed; cite `_review` by name in future notes, since the span is wider than the cite.
- **C4. Placement note, section 5 (not verified).** It lists "the reviewer's verdict against the diff stat" as not shown. Recommendation: the answer is now in section 2a of this note: no such comparison exists, and the criteria gate (`verified`) is the only check before a verdict.
- **C5. V2 row PV-26 (line 505), source "research #11".** Research change 11 (`agent-coordination-research.md:69`) is a coordinator lane gate. The Core reading in the row is the V2 author's, and the placement note already says so (section 3, PV-26). Recommendation: keep the row as the Core product part only, and name the coordinator part as out of V2 when the placement decision is made.
- **C6. Owner decisions index.** It has no PV26 row (searched: none found), while PV-23, PV-27 and PV-28 have their Q rows. Recommendation: add a PV26 section with PV26-Q1 to PV26-Q8 once the owner has seen this note.

No correction was found to the PV-25 cites themselves: `evidence.py:117` (name key; was :107 at 982e2bfa), `:133` (was :127 at 982e2bfa), `:183` and `:340-376` (was :339-377 at 982e2bfa), `worker.py:364-386` (was :362-384 at 982e2bfa), and `reviewer.py:20-25`, `:66-70`, `:73-118`, `:139` all hold on this base.

## 8. Test plan outline (names only, not written here)

Red tests for V1.x, to be written after acceptance, with a card of their own:
- `test_rubric_absent_keeps_current_review` (section 3b, absent file)
- `test_rubric_malformed_is_refused_with_a_note` (PV26-Q1, risk 6)
- `test_rubric_unknown_core_name_refused` (section 3b)
- `test_empty_mission_diff_fails_changes_present` (PV26-Q8)
- `test_model_item_not_met_refuses_accept` (PV26-Q2)
- `test_failing_core_item_never_reaches_review` (section 3b, through `verified`)
- `test_rubric_failure_is_changes_requested_not_reject` (PV26-Q3)
- `test_review_findings_absent_from_lesson_input` (PV26-Q7)
- `test_rubric_read_at_base_not_head` (risk 5)
- `test_user_review_not_overridden_by_rubric` (PV26-Q6)

## 9. Sources

Code (base `982e2bfa`): `archeus/core/verification/reviewer.py`, `archeus/core/verification/worker.py`, `archeus/core/verification/evidence.py`, `archeus/core/application/verification.py`, `archeus/core/application/commands.py`, `archeus/core/application/knowledge.py`, `archeus/core/knowledge/passes.py`, `archeus/core/domain/guards.py`, `archeus/core/domain/states.py`, `archeus/core/domain/entities.py`, `archeus/core/calls.py`, `archeus/core/context/assemble.py`, `archeus/core/engine.py`, `archeus/core/application/automations.py`, `archeus/node/local.py`.

Docs: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (lines 472 to 476, 503 to 507); `docs/research/2026-12-agent-coordination-research.md` (F7 at line 35, F9 at line 41, changes 8 and 11 at lines 66 and 69); `docs/research/2026-12-pv24-pv26-placement-note.md`; `docs/research/2026-12-pv25-reports-as-data-design-note.md`; `docs/research/2026-12-pv23-state-vocabulary-design-note.md` and `...-adr-draft.md`; `docs/research/2026-12-pv28-task-fields-design-note.md`; `docs/research/2026-12-v2-owner-decisions-index.md` (no PV26 row).

Not done: no test run, no network access, no runtime trace of the replan budget end state, no trace of what the mission state becomes after a `reject` review, no measurement of review cost, no check of the lesson prompt wording (`passes.py` `LESSONS_PREFIX`).

## Open design gaps (Codex r66, 2026-12-10)

1. **r66-2 (P1). Tree cleanliness is not observed for guarded missions.** Section 3b treats `no_failed_check` and `tree_clean` as already guaranteed by `criteria_passed`. The guard reads criterion states only (`archeus/core/domain/guards.py:196-207`). A guarded mission creates human verification rows without running workspace checks (`archeus/core/verification/worker.py:540-565`). Human acceptance of an automatic criterion therefore supplies no tree-cleanliness observation.
   PROPOSED: separate satisfied criteria from observed Core facts. A missing cleanliness observation stays unknown, and acceptance without it follows an explicit human-override rule. Owner to decide the override rule.

2. **r66-3 (P2). No gating slot for `changes_present` in human-only missions.** Section 3b and PV26-Q8 assume the new mission-level `changes_present` failure attaches to a criterion and uses the existing failure routing. Mission verification requires an existing success-criterion index (`archeus/core/application/verification.py:202-203`), and checks are scheduled only for automatic criteria with runnable commands (`archeus/core/verification/worker.py:540-565`). A code mission with human-only criteria therefore has no automatic slot for the blocking rule.
   PROPOSED: define mission-wide Core-check storage and gating, independent of criterion command scheduling, so the check runs and blocks for human-only missions too. Owner to decide.

3. **r66-4 (P2). Checklist answers have no completeness rule.** Section 3b encodes rubric answers as prefixed strings with no rule for completeness, uniqueness or conflict. The reviewer schema lets both `requirements_met` and `requirements_missing` be omitted (`archeus/core/verification/reviewer.py:20-25`), and the existing Core rule accepts an answer whose missing list is empty (`reviewer.py:66-70`). So an `accept` that answers none of the configured rubric items stays valid.
   PROPOSED: require unique rubric IDs and exactly one unambiguous answer per configured ID; reject a review with missing, duplicate, unknown or conflicting answers. Owner to decide.
