# V2 design notes consistency audit, round 63 (pv20-fyq632)

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- CHANGED: `archeus/core/domain/entities.py:1339-1379` (cited as the Verification fields with no `stop_reason`): that span is now inside `Execution`. Verification is `class Verification` at `archeus/core/domain/entities.py:1419` (next class at `:2006`); it has no `stop_reason`. The `stop_reason` field is on Execution at `archeus/core/domain/entities.py:1240`.

Status: DRAFT. Research note, docs only. No product code, no tests, no build, no network. No existing file edited.
Nothing here authorises a V2 production phase or a push.

Base: branch `pv20-int36` at `37e7bf6b`. Worktree `pv20-fyq632` (branch of the same name), created from that SHA.
Every quote and `file:line` below was opened on this base. The notes were written against other bases
(`aea88f21`, `21f3494c`, `a4475671`, `cc16ede6`, `982e2bfa`, `85252c83`, `50425073`); for the Core files cited here
`git diff --numstat` against those bases is empty, so their line numbers hold. The V2 document differs at
`aea88f21`, `21f3494c` and `50425073`, so its cites were checked on `37e7bf6b` only.

## Scope and method

- Read in full: the PV-23 ADR draft and design note, the PV-24 design note, the PV-25 design note, the PV-26 design
  note, the PV-24/PV-26 placement note, the PV-27 ADR draft, the PV-28 design note, the PV-7 ADR draft, the owner index
  (`docs/research/2026-12-v2-owner-decisions-index.md`), and the r62 contradictions note.
- Read in part: the V2 document, rows PV-7 and PV-23 to PV-28 (lines 478 to 508), section 5 header (470 to 476), XR-2
  (349 to 359), XR-13/XR-14 (46, 51), V2-A4 (200 to 218), section 12 (673 to 686). ADR-0037, ADR-0050, ADR-0051,
  ADR-0052 and ADR-0053 at the cited lines only.
- Not read in full: the agent coordination research, the missing-seams note, the XR-2 note, the doc audits r60 to
  r62 (grepped for PV-23 to PV-28 and for the cited line numbers only).
- Items already in r61, r62 or the owner digest (C-01 to C-07, R61-*, R62-*, PV20-ID, C3 of the index) are not repeated.
  Where a new finding touches one of them it says so.

Severity key (same as r62):
- blocks work: a phase, acceptance test or gate cannot be built as written, or two notes give two different rules for
  the same case.
- misleads: a reader would take a wrong status, scope, prerequisite or owner.
- cosmetic: naming or wording only.

## 1. Findings

| id | notes involved | what contradicts | evidence (file:line) | suggested fix | severity |
|---|---|---|---|---|---|
| R63-01 | PV-23 ADR draft and design note; PV-27 draft | PV-23 files the conditional `resource` stop-reason row under ENDED_KILLED. PV-27 refuses the start from INTENT, which the code ends as ABANDONED, not ENDED_KILLED. PV-23 displays ABANDONED as "failed (spawn failed)", so a resource-held start would show failed. | PV-23 note `:114-116` (ENDED_KILLED heading), `:141` ("this table needs a `resource` row"), `:75` (ABANDONED, "failed (spawn failed)"); PV-27 draft `:53` ("INTENT abandoned"), `:51` (new reason); `archeus/core/application/executions.py:361-363` (INTENT fires `spawn_failed`) | Move the conditional row to ABANDONED with a display value chosen in PV-27. PV23-Q7 wording and draft tests 7 to 9 must say which end states carry `resource`. | blocks work (only if PV-27 is accepted) |
| R63-02 | PV-27 draft, Decision 2 vs Decision 5 | Decision 2 holds a verification check "under the same derived wait (Decision 5) keyed by verification id". Decision 5 derives the wait from rows of Execution (`resource_wait(conn, task_id, now)` counts trailing `resource` rows). A verification has no Execution row and no stop-reason field, so there is nothing to count. | PV-27 draft `:40`, `:54`; `archeus/core/domain/entities.py:1419-1459` (was `:1339-1379` at 15136d82) (Verification fields, no `stop_reason`); `:1173` (`stop_reason` is on Execution) | Name where the verification hold is stored and how its wait is derived (a Verification field, or a read over verification rows). Until then `test_verification_check_held_uncharged_and_retried_on_wait` cannot be written. | blocks work |
| R63-03 | PV-24 Q2 vs PV-23 SKIPPED mapping | PV-24 makes a skipped dependent mean "dependency failed". PV-23 maps SKIPPED to the label "skipped", says mapping it to canceled "would be wrong", and has no reason rule for SKIPPED. A user would see "skipped" branches under a working mission, with no failure signal. | PV-24 note `:111` ("take `skip` ... with reason \"dependency failed\", transitively"), `:140`; PV-23 design note `:59` (SKIPPED = `ext: skipped`), `:162` ("Mapping it to canceled would be wrong"); `archeus/core/application/work.py:53` (DONE includes SKIPPED); `archeus/core/domain/states.py:136` | Decide the display first. Either PV-23 gets a rule for a skipped task whose cause is a failed dependency, or PV-24 Q2 uses a different end state. Name it in PV-23 before PV24-Q2's red test. | misleads |
| R63-04 | PV-24 Q8 vs PV-23 mission rows | PV-24 Q8 adds a read-only Attention item for a mission that stays EXECUTING. PV-23 displays every EXECUTING mission as working, and reads Attention only for APPROVAL_REQUIRED and BLOCKED. The item would say "user must act" while the mission shows working. | PV-24 note `:146`; PV-23 design note `:34` (EXECUTING, working), `:37` (BLOCKED rule); `archeus/core/application/attention.py:19` (fixed kinds, no task kind) | Add a PV-23 rule for an EXECUTING mission with a mission-kind item, or limit Q8's item to a BLOCKED mission. | misleads |
| R63-05 | PV-26 section 3b vs PV26-Q3 and section 8 | For a model item marked not met, section 3b says the answer is invalid, no accept is recorded, and the mission stays REVIEWING. PV26-Q3 says a failing rubric gives `changes_requested`, which goes to REPLANNING. Both outcomes have a red test (section 8). The same case gets two outcomes. | PV-26 note `:119-120` ("the review answer is invalid under the extended rule"; "A model `changes_requested` remains the path to REPLANNING"), `:157` (PV26-Q3), `:191` and `:193` (tests); `archeus/core/verification/reviewer.py:66-70` (only an accept with missing requirements is refused); `archeus/core/calls.py:141-162` (retry loop, then `invalid`) | Choose one. Either Core rewrites an unmet model item to `changes_requested` (then 3b's bullet changes), or the answer stays invalid (then Q3 changes). Keep one of the two tests. | blocks work. RESOLVED: owner-answers-r59.md:66 (PV26-Q3, Q9); PV-26 note 3b fixed. |
| R63-06 | PV-7, PV-27, PV-23 drafts | All three drafts name ADR-0054. PV-7 and PV-27 do not mention the others, and PV-23 N5 proposes the owner assign numbers at acceptance. The index's R61-04 names ADR-0054 for PV-27 alone. | PV-7 draft `:7`; PV-27 draft `:6`; PV-23 draft `:8`, `:251` (PV23-N5); index `:158` (R61-04); `docs/architecture/decisions/` holds ADR-0053 as the highest number | Each draft says "next free number, assigned at acceptance (PV23-N5)". The index records one owner decision on the order. | misleads |
| R63-07 | PV-28 vs PV-27 and index (S14, C3, PV28-Q5) | PV-28 says STOP_REASONS is "Not extended" and that a stale-base refusal uses `binding`. PV-27 adds `resource` to STOP_REASONS. The index says C3 is "fixed", but PV-28 still reads unchanged. The index's S14 says the dispatch refusal uses `binding`, but PV-28 section 7 says a dispatch refusal writes no execution row, so there is no stop reason. PV-27 Q3 says `binding` "means something else". | PV-28 note `:76` ("Not extended"), `:102` (dispatch refusal writes no row), `:142` (Q5 is about the spawn-time seed); PV-27 draft `:51`, `:78`, `:110`; index `:161` (S14), `:466` (C3, "fixed in fyq561") | PV-28 section 4 row: "PV-28 adds none; PV-27 adds `resource`". S14: the dispatch refusal has no stop reason; `binding` is only the spawn-time seed case (PV28-Q5). Reword C3 to say PV-28 still needs the edit. | misleads |
| R63-08 | PV-27 Decisions 1 and 5 vs Attention kinds | PV-27 says Attention shows "resume waiting for resources" and "an Attention item with the numbers". The kinds are a fixed tuple with no kind for either, and PV-23 derives display from kinds. PV-27 does not name the kind. | PV-27 draft `:38`, `:55-56`; `archeus/core/application/attention.py:19` (`KINDS`); PV-23 design note section 4 | PV-27 names the kind (an existing one or a new one) and PV-23 gives its display value. The same gap exists for PV-24's "no task kind" item (PV-23 N4). | misleads |
| R63-09 | PV-27 Decision 5 vs Open question 6 | Decision 5 says a sensor that stays unreadable keeps producing refusal rows, so the cap still fires. Open question 6 says unreadable fails open on Linux and macOS, so there are no refusal rows and no cap. The test name is true only on Windows. | PV-27 draft `:98` (`test_unreadable_sensor_keeps_refusing_and_cap_still_fires`), `:113` (Q6) | Scope the test to Windows. Add a fail-open test with its "unmeasured" Attention item. | misleads |
| R63-10 | PV-24 trigger B vs PV-28 and V2 row PV-24 | PV-24 puts claim fields outside `_FROZEN` and the plan digest and says "PV-28 test 15 covers both". PV-28 is the change that adds that digest filter. The V2 row lists PV-23 as the only prerequisite of PV-24, and the index says no claim field before the PV-24 note is accepted. The order PV-23, then PV-28, then PV-24 trigger B is implied but not stated. | PV-24 note `:100`, `:122`; PV-28 note `:68-69` (`_FROZEN` and digest filter); V2 `:503` (prerequisite PV-23); index `:162` (S15) | State in PV-24 and in row PV-24 that trigger B waits for the PV-28 digest filter. Option A does not. | misleads |
| R63-11 | PV-25 section 2b and risk 4 vs PV-26 C1 | PV-25 says review lessons reach the reviewer's rules after two missions. It omits that this happens only under the `review_rules` opt-in. The PV-26 correction C1 is not applied to PV-25. | PV-25 note `:62`, `:139`; `archeus/core/verification/worker.py:591-602` (`ruled` gate; `reviewer.rules(...)` called only when `ruled`); `archeus/core/verification/reviewer.py:40` (`RULES_OPT_IN`) | Apply PV-26 C1 to PV-25 section 2b and risk 4. | misleads |
| R63-12 | PV-25 risk 6 vs PV-26 C2 | PV-25 says whether `verified` blocks review "was not traced". It is traced. | PV-25 note `:141`; `archeus/core/domain/guards.py:196-207` (`verified`); `archeus/core/domain/states.py:107` (only edge into REVIEWING); `archeus/core/application/commands.py:540-541` (docstring) | Apply PV-26 C2. | cosmetic |
| R63-13 | Mission diff check: PV-25 N3, PV-26 PV26-Q8, PV26-N3 | Two notes own the same mission-level check. PV-25 N3 says "no change under PV-25", PV-26 Q8 says add `changes_present` as a Core rule, and PV26-N3 puts the path quoting "with PV-26 or PV-25". | PV-25 note `:160`; PV-26 note `:162`, `:168`; `archeus/core/verification/worker.py:519-581` (`_verify_mission` has no `changes_check` call, confirmed) | Name PV-26 as the owner of the mission diff check; PV-25 N3 points to PV26-Q8. | misleads |
| R63-14 | Placement note section 4 vs PV-25 and PV-26 | The placement note says "Core already runs the product part of PV-25 and PV-26". PV-25 says the claim check does not exist (option A is the current state) and PV-26 says there is no verdict-vs-check comparison and no rubric. The placement table also calls PV-25 "Mostly product" while section 4 calls it process. | placement note `:86`, `:71`; PV-25 note section 2b and 3a; PV-26 note section 2f | Placement section 4: the verification path exists; the claim check and the rubric do not. Make the PV-25 row agree with section 4. | misleads |
| R63-15 | PV-25 section 3b vs 3c | Section 3b says a claimed command must equal "a check name's tail, e.g. `test: <command>`". Section 3c.2 says it must "match the `name`". The check name is the full string `kind: command` (with its prefix). | PV-25 note `:99`, `:112`; `archeus/core/verification/evidence.py:135` (`'%s: %s' % (kind, command)`) | Say "the full check name". | cosmetic |
| R63-16 | PV-25 N2 vs PV26-Q7 | Both exclude review findings from the lesson pass. PV-25 N2 holds the exclusion "until the PV-26 rubric exists"; PV26-Q7 holds it "until PV-26 is accepted and built". | PV-25 note `:159`; PV-26 note `:161` | One wording, in both notes. | cosmetic |
| R63-17 | Index S14, S15, S16, C6, C7 and PV-24 section 7.1 vs the V2 document | The index cites V2 `:764-766`. The V2 document has 686 lines on this base. Those rows are present at commit `77c84b83` (checked) and absent on this base; their code cites (`entities.py:891-938`) date from that older tree. On this base Task is at `entities.py:1040`. | index `:161-163`, `:249`, `:250`; `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (686 lines); `git show 77c84b83:docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 764 to 766; `docs/research/2026-12-v2-missing-seams-design-note.md:18`, `:36`, `:45`; `archeus/core/domain/entities.py:1040` | Cite the commit where the text lives, or bring the rows onto the branch before the index is accepted. PV-24 section 7.1 already asks for this. | misleads |
| R63-18 | Reason names across PV-23, PV-24, PV-27 and code | No single reason list. PV-23 uses "blocked", "replan pending", "expired", "superseded", "rejected". PV-24 adds "waiting_dependency", "claimed" and "dependency failed". PV-27 adds "resume waiting for resources" (attention) and `resource` (stop reason). Code has attention reason `no_resource` (`attention.py:96`). | PV-23 draft and note section 4; PV-24 note `:115`, `:140`; PV-27 draft `:38`, `:51`; `archeus/core/application/attention.py:96` | PV-23 section 5 holds one reason vocabulary for `display_state`, and PV-24 and PV-27 add to it. | misleads |
| R63-19 | Owner index PV23-Q3 vs PV-23 ADR draft | The index records the narrow Q3 answer. The draft says Q3 is "Widened by PV23-N1 and PV23-N3 if the owner accepts them". | index `:77`; PV-23 draft `:235`, `:246`, `:248` | Record N1 and N3 under Q3 in the index, or mark Q3 as "narrow, widened by N1 and N3". | misleads |
| R63-20 | PV-23 row "ADR first? no" vs PV-23 draft | The row says no ADR. The draft is titled as an ADR draft and gives an ADR number (ADR-0054). PV-24 N1 raises the same mismatch for its own row. | V2 `:502`; PV-23 draft title and `:8` | Row: "no (design note; ADR only if option (a) is chosen)". | cosmetic |

Count: blocks work 3 (R63-01 conditional, R63-02, R63-05); misleads 13 (R63-03, 04, 06, 07, 08, 09, 10, 11, 13, 14,
17, 18, 19); cosmetic 4 (R63-12, 15, 16, 20).

Note on R63-01: it applies only if PV-27 is accepted, so it is counted as blocks work, not as a stop-reason
dispute today.

## 2. Checks the task asked for (state names, field names, ADR numbers, prerequisite order)

- State names. PV-23 states are the same in the draft, the design note and the index. PV-24 uses "submitted" for a
  PENDING task, which matches PV-23 row 2b (PENDING, submitted). No conflict beyond R63-03, R63-04 and R63-18.
- Field names. `base_revision` (Task, PV-28; Verification `entities.py:1360`) is used the same way in PV-25 and
  PV-28. `verify_commands` (PV-28) and `verify_command` (V2 row, `:766` of the 77c84b83 version) differ: index C7
  covers it, not repeated. `claimed_by`, `claimed_at` and the lease appear in PV-24 and the index S15 with the same
  names.
- ADR numbers. Covered by R63-06. ADR-0053 is the highest number in `docs/architecture/decisions/` on this base.
- Prerequisite order. Rows: PV-24 needs PV-23 (`:503`); PV-26 needs PV-25 (`:505`); PV-28 needs PV-23 (`:507`);
  PV-25 has none (`:504`); PV-7 needs XR-2, XR-9, ADR-0037 and considers PV-20 (`:486`). PV-23 then PV-28 is
  confirmed by PV28-Q8. PV-24 trigger B needs PV-28 (R63-10). PV-25 then PV-26 is consistent.

## 3. Owner questions missing from the owner-decisions index

The index has PV23-Q1 to Q10, PV27-Q1 to Q10 and PV28-Q1 to Q8 (sections 2.3 to 2.5). Nothing else in this list is
there. Each recommendation is copied from its note, shortened. "none in sources" means the note gives no answer.

PV-23 draft, new questions (section "NEW questions"):
- PV23-N1: a pending Approval makes a BLOCKED mission input-required? Read "attention lists the mission" as any item
  carrying its id.
- PV23-N2: a mission BLOCKED after `path_too_long` is input-required? Yes; name it in D-11.
- PV23-N3: an ERROR verification that holds the mission counts in Q3? Yes.
- PV23-N4: a task BLOCKED reads mission-level attention? Accept and record the imprecision.
- PV23-N5: ADR number? The owner assigns at acceptance, in acceptance order (R63-06).
- PV23-N6: key the display on the end state before the stop reason? Yes, ENDED_HANDOFF first.
- PV23-Q3 is widened by N1 and N3 if accepted (R63-19).

PV-24 note, questions Q1 to Q9 and N1 to N3 (Q4 overlaps index S15 on lease length):
- PV24-Q1: persist a claim record in Core for V2? No; the Execution row is the claim.
- PV24-Q2: a FAILED dependency skips its dependents transitively? Yes, with a red test first (R63-03).
- PV24-Q3: claim Attention items? No.
- PV24-Q4: lease length and heartbeat cadence? No number; executor heartbeat before any executor lease.
- PV24-Q5: cross-mission dependencies? No, until a mission needs another's output.
- PV24-Q6: keep the engine poll in `ready_tasks`? Yes.
- PV24-Q7: placement? Option 2 for the coordinator board; narrow Core scope to Q2 and Q8.
- PV24-Q8: a final FAILED task of a non-retryable class leaves the mission EXECUTING? A read-only mission Attention item,
  separate Core card with a red test (R63-04).
- PV24-Q9: is the "V2 external lane" in scope? Confirm before any claim field is designed.
- PV24-N1: "ADR first" for PV-24? Yes if Core claim fields or a second lifecycle are added.
- PV24-N2: reword "claim for Attention items" to "claim the underlying rows".
- PV24-N3: say the create-exclusive lock applies to the coordinator board only.

PV-25 note, questions Q1 to Q6 and N1 to N3:
- PV25-Q1: claim check in Core at verification time? Yes.
- PV25-Q2: a mismatch fails the verification? Yes, as a `report:` check with `fail`.
- PV25-Q3: which report fields? `commands`, `diff_stat` and `summary` (claim text only); no agent verdict field.
- PV25-Q4: channel? One optional object on `record_end`, never a workspace file.
- PV25-Q5: missing report means no claim and no check; malformed means claim refused.
- PV25-Q6: compare command string and exit code only; output text never compared.
- PV25-N1: reword the acceptance cell ("free text never reaches a prompt unscrubbed") to match the code.
- PV25-N2: exclude review findings from the lesson pass until PV-26 exists, with a red test (R63-16).
- PV25-N3: no change to the mission path under PV-25 (R63-13).

PV-26 note, questions Q1 to Q8 and N1 to N4:
- PV26-Q1: `REVIEW_RUBRIC.json` at the repository root, read at the base commit, under the `review_rules` opt-in.
- PV26-Q2: Core items block through verification; model items block accept only when marked not met.
- PV26-Q3: a failing rubric gives `changes_requested`, never `reject` (R63-05).
- PV26-Q4: no separate evaluator call.
- PV26-Q5: use the existing `max_replans = 2` and `REVIEW_CALL_ATTEMPTS = 2`; no new counter.
- PV26-Q6: the user review is not overridden by the rubric.
- PV26-Q7: exclude review findings from the lesson pass (R63-16).
- PV26-Q8: add `changes_present` as a Core rule for code missions (R63-13).
- PV26-N1: state in the acceptance cell that `independent` gates nothing.
- PV26-N2: describe that REVIEWING is reachable only through `verified` (confirmed, see section 4).
- PV26-N3: quote mission diff paths in the review prompt, as advisory findings already are.
- PV26-N4: keep `REVIEW.md` for free text and add `REVIEW_RUBRIC.json` beside it.

PV-7 draft, questions copied from the XR-2 note and not in the index (only V2-XR2 is):
- Q3 action class: name, default ASK, in every profile? none in sources.
- Q4 request-level filter: which process sees each request; P23 egress or a local proxy? none in sources.
- Q5 profile: location, creation, deletion; never the user's Chrome profile? none in sources.
- Q6 credentials: how a placeholder reaches a page without the model seeing it? none in sources.
- Q7 downloads and uploads: allowed, target path, may a download later run? none in sources.
- Q8 loopback and `file://`: the note says the browser must not reach Core loopback (ADR-0053 `:146-147`).
- Q9 form submits and logins: allowed at all, each ASK? none in sources.
- Q10 telemetry rows: partly V2-XR9; the draft says none in this draft (see XR-9 section 3.2).
- Q11 verification tests: domain-filter escape and profile isolation; none in sources.

Placement (not an index row):
- Option 1, 2 or 3 for PV-24 to PV-28 (placement note section 3): recommendation Option 2 (PV-24, PV-25, PV-26 to the
  coordinator backlog; PV-27 and PV-28 stay). Other notes (PV24-Q7, PV25-Q1, PV26 C5) depend on it.

Count: 6 PV-23 (plus the Q3 widening), 12 PV-24, 9 PV-25, 12 PV-26, 9 PV-7 (Q10 partial), 1 placement. Total 49.

## 4. What is consistent

- PV-23 and PV-24 agree that PV-24 adds no Core state. PV-24 uses PV-23 display names (submitted, waiting reasons).
- PV-23 and PV-27 agree `resource` is not a spawn reason and must not open the spawn breaker (`executions.py:120`,
  `:146`). PV-28 agrees that the spawn breaker is not involved in its dispatch refusal.
- PV-25 and PV-26 agree the reviewer must not read agent prose as evidence, and that the review summary is labelled
  CLAIM (`reviewer.py:103-107`).
- PV-25 N2 and PV26-Q7 agree on the same exclusion (wording differs, R63-16).
- PV-26 N2 (REVIEWING only through `verified`) is correct: `states.py:107` is the only edge into REVIEWING, and
  `commands.py:540-541` says so.
- PV-28 and PV-25 agree that Task has no base field and that `Verification.base_revision` (`entities.py:1360`) is the
  only base record.
- PV-7 and the index agree on XR-2 option (a) as text with no build before the PV-20 ruling, the filter and the XR-9 rows.
- PV-23 and the index agree on STOP_REASONS being 15 values on this base (`entities.py:1013-1026`, 15 names counted).
- PV-27 and the index agree on the PV-27 open questions, one to one (PV27-Q1 to Q10).
- Prerequisite order (section 2): PV-23 before PV-24 (option A), PV-23 before PV-28, PV-25 before PV-26.
- Every Core cite checked in section 5 holds on this base, except the V2 `:764-766` cites (R63-17).

## 5. File:line cites re-read on this base

Read on `37e7bf6b`. "ok" means the quoted line or function is at the cited place.

| cite (as written in the notes) | note | result |
|---|---|---|
| `ARCHEUS_V2_ASSISTANT_LAYER.md:486` (PV-7 row) | PV-7 draft, PV-23 draft | ok |
| `:502`, `:503`, `:504`, `:505`, `:506`, `:507` (PV-23..PV-28 rows) | all | ok |
| `:46`, `:51`, `:69`, `:78`, `:249` | r62, PV-7 | ok |
| `:200-218` (V2-A4 block) | PV-7 | ok |
| `:764-766` (missing-seams rows, cited by index S14, S15, S16) | index, PV-24 | WRONG on this base: file has 686 lines (R63-17) |
| `states.py:107`, `:108`, `:111` | PV-26, PV-23 | ok (VERIFYING to REVIEWING; to REPLANNING; REVIEWING to REPLANNING) |
| `states.py:136`, `:160` (SKIPPED edge, terminal) | PV-24, PV-23 | ok |
| `states.py:193-195` (ENDED_KILLED edges) | PV-23 | ok |
| `states.py:269-274` (automation claim) | PV-24 | ok |
| `entities.py:1013-1026` (STOP_REASONS, 15) | PV-23, PV-27 | ok |
| `entities.py:1040`, `:1050-1053`, `:1060` (Task, `_FROZEN`, `depends_on`) | PV-24, PV-28 | ok |
| `entities.py:1339-1379` (Verification; no `stop_reason`) | PV-27 | ok (no stop_reason field) |
| `entities.py:1360` (`base_revision`) | PV-25, PV-28 | ok |
| `entities.py:1416-1417` (Review `_MAX_LEN`, verdict choices) | PV-25 | ok |
| `entities.py:2016-2017` (Approval `_FROZEN`) | PV-23 | ok |
| `work.py:53` (DONE), `:306-322` (`ready_tasks`), `:313`, `:315`, `:320` | PV-24 | ok |
| `work.py:324`, `:348`, `:377` (dispatch, route, new_execution) | PV-28 | ok |
| `executions.py:46-51` (UNCHARGED, BLOCKING), `:120`, `:146`, `:211` | PV-23, PV-27 | ok |
| `executions.py:286-289` (seed refused, binding) | PV-28 | ok |
| `executions.py:345-349`, `:361-365` (refuse; INTENT to spawn_failed; other to discarded) | PV-23, PV-27 | ok |
| `executions.py:705-708` (`human` failure class) | PV-24 | ok |
| `executions.py:774-777`, `:837` (`_block`, HANDOFF_CAUSES) | PV-23, PV-27 | ok |
| `manager.py:256`, `:384-387`, `:391`, `:427-429`, `:895-908`, `:919-924`, `:958`, `:982` | PV-27, PV-28, PV-24 | ok |
| `manager.py:243-254` (`_first`), `:252-253` | PV-27 | ok |
| `engine.py:82` (`_conflict`), `:268-270`, `:285`, `:298` | PV-24, PV-27 | ok |
| `attention.py:19`, `:22`, `:64`, `:71-75`, `:85-96` | PV-23, PV-24 | ok |
| `writer.py:121` (`_refuse_frozen`), `:217-232` (`update`), `:266`, `:292`, `:302-303`, `:317-320` | PV-23, PV-24 | ok |
| `verification.py:41`, `:56-68` (`verdict_of`), `:411-416`, `:576`, `:588`, `:610-613` | PV-25, PV-26 | ok |
| `commands.py:481`, `:529-534`, `:536-545`, `:540-541` (docstring), `:252`, `:262` | PV-23, PV-26 | ok |
| `guards.py:196-207` (verified), `:220-225`, `:256-260`, `:263-271`, `:23`, `:228-235`, `:180-186` | PV-24, PV-25, PV-26 | ok |
| `worker.py:138`, `:181`, `:242-247`, `:250-252`, `:362-369`, `:384`, `:519-581`, `:561`, `:585-632`, `:591-602` | PV-25, PV-26, PV-28 | ok |
| `worker.py:593` (diff), `:597-598` (REVIEW.md), `:612-615`, `:617-619`, `:624-628` | PV-25, PV-26 | ok |
| `worker.py:509` (`_tree_check`) | PV-26 | ok |
| `reviewer.py:19-25` (schema), `:40` (opt-in), `:47-63` (rules), `:52-54` (lessons), `:66-70` (check), `:99-107`, `:115-118`, `:134-136`, `:139` | PV-25, PV-26 | ok |
| `calls.py:44` (ATTEMPTS), `:141-162` (retry loop) | PV-26 | ok |
| `evidence.py:107`, `:127`, `:135`, `:143`, `:177-191`, `:183`, `:274-276`, `:333`, `:339`, `:359` | PV-25, PV-26, PV-27 | ok |
| `passes.py:85`, `:87`, `:336`, `:340-349`, `:366` | PV-25, PV-26 | ok |
| `knowledge.py:27`, `:393` | PV-25, PV-26 | ok |
| `entities.py:1153`, `:1173`, `:1124`, `:1332-1334`, `:1365-1367`, `:1478`, `:1282` | PV-24, PV-25 | ok |
| `sessions.py:222-227`, `automations.py:290`, `hook.py:175`, `discovery.py:3` | PV-24 | ok |
| `local.py:87`, `:1059-1060`, `:1389`, `:1394`, `:1407`, `:1476` | PV-25, PV-27, PV-26 | ok |
| `claude_sessions/proc.py:23`, `:391`, `:419`; `pressure.py:112-115`; `routing/usage.py:4-9`; `pyproject.toml:79-81` | PV-27 | ok |
| `isolation.py:56` (`PRODUCTION_DISPATCH_ENABLED`) | PV-7, r62 | ok |
| `ADR-0050.md:24-29`, `:46-52`, `:112-113` | PV-23, PV-28, PV-7 | ok |
| `ADR-0051.md:75-76`, `:141` | PV-7, r62 | ok |
| `ADR-0052.md:50`, `:67-68`, `:97-98` | PV-7, r62 | ok |
| `ADR-0053.md:3`, `:221-222`, `:232-233`, `:318` | PV-7, index | ok |
| `ADR-0037.md:75-82` | PV-7 | ok |
| `ORCHESTRATION_PLAN.md:531`, `:650` (D-11) | PV-23 draft, PV-27 | ok |
| `agent-coordination-research.md:44-45`, `:65`, `:66`, `:69`, `:75` | PV-23, PV-25, PV-26 | ok |
| index `:16`, `:18`, `:33`, `:54`, `:71-84`, `:77`, `:148`, `:158`, `:161-163`, `:466`, `:249-250` | PV-23, PV-7 | ok, except `:161-163`, `:249-250` cite `:764-766` (R63-17) |

Not checked (cited by the notes but not opened here): `manager.py:243-254` beyond the cited lines, `engine.py:256-275`
(`_execute` range), `consumers.py:51-88`, `lifecycle.py:94-115`, `validate.py:263-274` (PV-28 digest filter),
`evidence.py:29-48` body, `executions.py:588` (`lost` caller), `worker.py:620-621`, the PV-27 `isolation.py:2324`
comment. None of the findings depend on them.

## 6. Not done

- No product code, test or build was touched. No network was used. No other document was edited.
- The owner digest (`D:` side, outside this repository) was not read; findings that cite it (PV20-ID, C-05) are the
  r62 ones.
- The coordinator files under `.collab/` were not read.
- Whether the PV-23 and PV-27 numbers for the same stop reasons agree in the running code was not run; only the text
  and the cited lines were compared.
