# PV-28 code evidence addendum: base, verify pin and review gate

Status: DRAFT, not accepted. Research note, docs only. No code, no tests, no build, no network.
Nothing here authorises a V2 production phase or a push.

Base: branch `pv20-int36` at `d463035b`. Card worktree `pv20-fyq638` (branch of the same name), created from that SHA.
Every `file:line` below was re-read on `d463035b`. Where a cite is not in the file it says so.
Checked 2026-12-08 against c74e7cd3 (fyq1256): no claim in sections 3 to 5 is false; the code still does what they say. Line moves only: `archeus/core/domain/entities.py:1102` (class Task, was 1040), `archeus/core/domain/entities.py:1419` (class Verification, was 1339), `archeus/core/application/work.py:328` (dispatch_task, was 324), `archeus/core/application/authorization.py:597` (approval request in check_dispatch, was 596), `archeus/core/execution/manager.py:412` (prepare_process call, was 384), `archeus/core/execution/manager.py:614` (_seeded, was 566), `archeus/node/local.py:1437` (git_is_ancestor, was 1388), `archeus/core/verification/worker.py:214` (_verify_task, was 212). C1 to C4 still hold: no code reads a Task base at spawn, and check_dispatch writes (`archeus/core/application/authorization.py:589` and `:597`) before its caller refuses.

## 1. Which row, and why this kind of note

No V2 row qualifies for a fresh design note under the card's rule. Two rows are `ready-to-research` with prerequisite
`—` and no note file: PV-16 and PV-18. Both are blocked by an unanswered owner question, so the card's rule excludes them:

- PV-16 (V2 row at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:495`): the probe needs the Qt binding licence, which
  is owner item 97 (index `docs/research/2026-12-v2-owner-decisions-index.md:183`, LIC-G2;
  `docs/research/2026-12-v2-a0c-survey.md` section 5 and section 8).
- PV-18 (V2 row at `:497`): the benchmark needs the licence questions LIC-G1 and LIC-G4 (index `:182` and `:185`;
  `docs/research/2026-12-v2-a0b-tts-survey.md`, "What blocks a choice").

PV-23 and PV-28 already have design notes. Every other row is parked, blocked-decision, owned, decided or
post-V1 in the V2 status column; none is `ready-to-research`.

So this is the fallback: a code evidence addendum for one existing note. The tally below was made by grep on the
open-question items of each note (a numbered or bold-id item in its open-question section; "no cite" means the item
line has no `.py`, `.md`, `.sql`, `.json`, `.ts` or `:digits`). It is a rough count, not a full reading.

| Note | Open-question items | Items with no file cite (by the rule) | Can code answer them? |
|---|---|---|---|
| PV-1 benchmark gate plan | 16 | 16 | mostly no: measurements, licences, owner choices |
| PV-23 ADR draft | 16 (10 Q, 6 N) | 8 | yes |
| PV-24 design note | 12 (9 Q, 3 N) | 8 | yes |
| PV-7 browser ADR draft | 11 | 6 | mostly no: policy and test design |
| PV-27 resource-gate ADR draft | 10 | 7 | partly |
| PV-28 design note | 8 | 7 | yes: Task fields, plan validation, stop reasons |
| PV-25 design note | 9 (6 Q, 3 N) | 5 | partly |
| PV-26 design note | 12 (8 Q, 4 N) | 2 | mostly cited already |

**Deviation, for the caller to accept or reject.** Read literally, the card's rule ranks PV-1 first (16 of 16 items
without a cite). I did not pick PV-1: its open items are measurements, licence rulings and owner choices that the
repo cannot answer. The PV-1 plan already records the repo facts it can give (its section 3, "Existing tooling").
Among the code-answerable notes, PV-23 and PV-24 have 8 uncited items each and PV-28 has 7. I picked PV-28 because its
uncited items all sit in one code area (Task fields and plan validation), which this round re-read in full, and the
PV-23 and PV-24 items are already covered by the r63 audit and the owner index. If the caller wants PV-23 or PV-24
instead, the method in section 2 applies unchanged.

This addendum is not a design note for PV-28. It adds the code evidence the PV-28 note lacks, corrects four statements
in it (section 5), and proposes four new owner questions (PV28-Q9 to PV28-Q12). The eight existing questions (PV28-Q1 to
PV28-Q8, index section 2.3) are referenced here, not restated. The index has no PV28-Q9, PV28-Q10, PV28-Q11, PV28-Q12
or PV28-N id (grep of `docs/` on this base).

## 2. What the row is and is not

PV-28 (`ARCHEUS_V2_ASSISTANT_LAYER.md` row PV-28, status `ready-to-research`) asks for three things in the Core `Task`
entity: a base revision, a per-task verification command, and a review gate, plus a check against the stale base. The
client card view is the V2 part and is out of scope, as the PV-28 note says.

This addendum does not decide the three fields. It checks what the code does today around them, and where the PV-28
note describes the code wrongly.

## 3. Cites re-read on d463035b

Diff check: `git diff --numstat 21f3494c d463035b` over the Core files and the two non-Core files the PV-28 note cites
(`archeus/core/domain/entities.py`, `archeus/core/planning/validate.py`, `archeus/core/application/work.py`,
`archeus/core/application/executions.py`, `archeus/core/execution/manager.py`, `archeus/core/verification/worker.py`,
`archeus/core/verification/evidence.py`, `archeus/core/verification/reviewer.py`,
`archeus/core/application/verification.py`, `archeus/node/local.py`, `archeus/core/planning/planner.py`,
`archeus/core/domain/events.py`, `archeus/infra/db/migrations/0002_work.sql`) gives one change: `manager.py`
(+10, -2). Its cited lines (384-387, 401) still match. The others are unchanged, so their line numbers hold.

Holding, read on `d463035b`:

- `archeus/core/domain/entities.py`: `SEED_REVISION` 46; `Entity.from_dict` 218-221 (unknown keys raise);
  `STOP_REASONS` 1013; `class Task` 1040; `_CHOICES` 1045-1046; `_FROZEN` 1050-1053 (includes `key`); `touches` 1072;
  `acceptance` 1079 (the check values are in `CRITERION_CHECKS`, 778); `Task._check` 1090; `Task.from_dict` 1110;
  `Execution.seed_revision` 1197 and its check 1221-1223; `class Verification` 1339; `generic_human` 1343;
  `Verification._FROZEN` 1346-1347 (includes `base_revision`); `Verification.base_revision` 1360.
- `archeus/core/planning/validate.py`: `order` 79-93; `serialise` 137; `problems` 178-252 (no unknown-key rule);
  `_PLAN_SKIP` 255; `_TASK_SKIP` 256; `_TASK_RUNTIME` 260; `digest` 263; task comprehension 270-271 (the `effort`
  filter at 271).
- `archeus/core/application/work.py`: `_TASK_CONTRACT` 48; `DONE` 53; `Work` class 106, `__init__` 110-111 (takes
  `missions` and `router`, no node); plan path: `validate.problems` 169, `order` and `serialise` 172, task
  construction 176-178 with the contract filter at 178; `execution.intent` 96; `new_execution` def 78 (insert at 95);
  `validate.problems` 270; `task.created` 198-199; `dispatch_task` 324; `check_dispatch` call 341-342; refusal
  return 343-345; route 348; `new_execution` call 377.
- `archeus/core/application/authorization.py`: `check_dispatch` 540; the pending-approval branch writes an approval
  request and blocks the mission, 596-600 (`request(...)`, `missions._fire(... 'block' ...)`).
- `archeus/core/application/executions.py`: `prepare_process` seed check 270-272; resume-only seed refusal 286-289
  (`process_seq >= 1`); `UNCHARGED` 46-48 (includes `binding`); `refuse` 345-372 (INTENT ends ABANDONED, otherwise
  ENDED_KILLED; the task returns to READY); `seed_base` 323.
- `archeus/core/execution/manager.py`: `_workspace` 536-564 (isolated branch at 551-552; worktree branch 554-563;
  root branch at 564); `_seeded` 566-584 (`X.seed_base` at 580, `resolve_base` at 582); `prepare_process` call 384-387;
  `node.spawn` 401.
- `archeus/core/verification/evidence.py`: `commands` 29-50 (repository choice 36-39); `project_root` 51;
  `changes_check` 177.
- `archeus/core/verification/worker.py`: `_HUMAN` 47; `_workspace_of` 192-210; `_verify_task` 212; `_workspace_of`
  call 225; confined route 233; command list 242; human verdict 243-247; `_confined_route` 274-289; `_run_and_record`
  362; `evidence.commands` in `_retry` 413 and 421.
- `archeus/core/verification/reviewer.py:93` (`for c in t.acceptance:`).
- `archeus/core/application/verification.py`: `generic_human` 212 and 227.
- `archeus/core/planning/planner.py`: `validate.problems` 259; `_as_tasks` 264.
- `archeus/node/local.py`: `class LocalNode` 792; `git_is_ancestor` 1388-1389 (a staticmethod).
- `archeus/core/domain/events.py`: `task.created` 37, `task.state_changed` 38, `execution.intent` 39.
- `archeus/infra/db/migrations/0002_work.sql`: `tasks.body` 23-36 (JSON text column).

Not read in full: `reviewer.py` beyond line 93 (the PV-28 note already defers `independent_code` until that read; this
addendum does not do it); `serialise` beyond its docstring and the lines at 137-151 (it adds dependencies; no key
removal was seen in what was read).

## 4. New code evidence for the open questions

**Who passes the base, and whether a planner's new key is kept.** A plan spec reaches a `Task` at `work.py:177-179` (was :176-178 at d463035b),
which keeps only the keys in `_TASK_CONTRACT` (`work.py:48`, from `Task.frozen_fields()`). `key` is in `_FROZEN`
(`entities.py:1112` (was :1050 at d463035b)), so it is in the contract. So a key added to `_FROZEN` is accepted automatically, as the PV-28 note
says. The part the note leaves out is the other side: a key outside the contract is dropped without an error. The
validators do not catch it. `validate.problems` (`validate.py:178-252`) has no unknown-key rule; `order` (`:79-93`)
reads only `depends_on` and `key`. So a planner that writes `base_revision` before the field exists gets no error and
no base. The same is true of every unknown key today, including `id`, which is a stored key (`_TASK_SKIP`, `:256`).

**The spawn side does not read the task's base.** The PV-28 note (section 3, "Read by" column for `base_revision`, and
section 7, "Seed moved between dispatch and spawn") says a spawn-time check compares the seed through
`executions.py:287-290` (was :286-289 at d463035b). The code does that only for a resume:

- `executions.py:287-290` (was :286-289 at d463035b) compares the seed only when `e.process_seq >= 1`, on a resume, against the seed the first
  process recorded. It ends the execution through `refuse` with `stop_reason='binding'`, which is in `UNCHARGED`
  (`executions.py:46-48`).
- On a first isolated spawn, `manager.py:624-625` (was :551-552 at d463035b) sends the work to `_seeded` (`:566-584`). It takes the base from
  `X.seed_base` (`:580`), or else from `self.node.resolve_base(root, mission_branch(m.id), ...)` (`:582`): the mission
  branch at spawn.
- On a first non-isolated spawn in worktree mode, `manager.py:618-621` (was :554-563 at d463035b) uses the mission branch if it exists, else `HEAD`.
  Otherwise the root's branch is used (`:564`).
- In none of these does `Task.base_revision` get read. So a dispatch-time ancestry check (the PV-28 design) is the only
  place the stated base would be used. Nothing at spawn would notice a base that has diverged from the mission branch.

**The dispatch refusal is not always write-free (new, C4).** The PV-28 note says a dispatch refusal "returns without a
write, like the authorization refusal at `work.py:345-349` (was :343-345 at d463035b)". That is true only for the refusal branch at `work.py:345-349` (was :343-345 at d463035b).
`check_dispatch` (`authorization.py:540`), called at `work.py:345-346` (was :341-342 at d463035b), can write: in the case where an approval is
needed, it calls `request(...)` and `missions._fire(... 'block' ...)` (`authorization.py:597-601` (was :596-600 at d463035b)) before returning. So
any new dispatch check (the stale-base check) placed after `check_dispatch` inherits that write. Placed before it, a
stale base writes nothing.

**Ancestry at dispatch.** `dispatch_task` (`work.py:328` (was :324 at d463035b)) runs inside a transaction and `Work` holds no node
(`work.py:108-111` (was :110-111 at d463035b)). `LocalNode.git_is_ancestor` (`local.py:1437-1438` (was :1388-1389 at d463035b)) is a staticmethod on the node, so the caller has
to read ancestry before the transaction and pass a flag in, as the PV-28 note proposes. This is confirmed.

**The pin's inspection.** `evidence.commands` (`evidence.py:29-50`) picks the project repository whose path matches
`root`, or the only repository of a project that has exactly one (`:36-39`). It returns the test and build commands of
the latest COMPLETED inspection of that repository, or empty tuples. The PV-28 note (section 2) describes only the first
rule.

**Tolerant reader precedent.** `Task.from_dict` (`entities.py:1177-1184` (was :1110-1117 at d463035b)) rewrites one stored value before calling
`super().from_dict`: a legacy `failure_class` text maps to `'human'`. So the repo already has an explicit read-side
mapping for an old value. The generic unknown-key guard in `Entity.from_dict` (`entities.py:228-231` (was :218-221 at d463035b)) still applies to
every other key. The PV-28 rollout rule (section 5) can use the same explicit mapping for the three new names.

**Review gate.** `reviewer.py:93` is the acceptance loop the PV-28 note cites. `_HUMAN = 'generic_human'` (`worker.py:47`)
and `Verification` accepts `'generic_human'` (`entities.py:1419` (was :1343 at d463035b)). The note's mapping of `'human'` to `'generic_human'`
is consistent with that. Nothing else is checked here.

## 5. Corrections to the PV-28 note

These should be fixed in the PV-28 note before it is accepted. This addendum does not edit that note.

- **C1, spawn check (section 3 table, row (b); section 7 row "Seed moved between dispatch and spawn"; test 6).** The
  seed comparison at `executions.py:287-290` (was :286-289 at d463035b) runs only on a resume (`process_seq >= 1`). The existing check the proposal
  reuses is therefore resume-only. A first isolated spawn takes its base from the mission branch (`manager.py:624-648` (was :566-584 at d463035b)),
  and a first non-isolated worktree spawn from the mission branch or `HEAD` (`:554-563`). Neither reads
  `base_revision`. Correct the table: the spawn side needs a new read, or the design is dispatch-only (PV28-Q10). Test 6
  tests a resume. This also changes the premise of PV28-Q5, which assumes the seed check fires on a first spawn.
- **C2, `evidence.commands` (section 2).** Add the single-repository fallback (`evidence.py:36-39`), which applies when
  `root` matches no repository row.
- **C3, unknown keys (section 4 and section 7).** Add that `work.py:177-179` (was :176-178 at d463035b) drops a spec key outside `_TASK_CONTRACT`
  silently, and that `validate.problems` (`validate.py:178-252`) does not catch it. The PV-28 note says "validate.problems
  must still reject bad values" and does not mention the drop. A new failure mode: a misspelt or pre-release field name
  gives no error. See PV28-Q9.
- **C4, dispatch refusal writes (section 4, "Single writer"; section 7, "Dispatch refused in `dispatch_task`").** The
  note says a dispatch refusal writes nothing. The approval branch of `check_dispatch` writes an approval request and
  blocks the mission (`authorization.py:597-601` (was :596-600 at d463035b)). Correct the claim, and place the stale-base check before
  `check_dispatch` (`work.py:345-346` (was :341-342 at d463035b)) if a stale base must write nothing. See PV28-Q10.

## 6. Options and one recommendation each

**Stated base at spawn (C1).**
- A. Dispatch-time ancestry only, before `check_dispatch`. Recommended.
- B. Spawn reads `Task.base_revision` and refuses when it is not an ancestor of the seed. More reads on the spawn path,
  and the spawn path has to see the task row.
- C. Spawn seeds from `Task.base_revision` when set. Changes what the workspace is built from; a larger change than the
  card asks for.

**Unknown spec keys (C3).**
- A. Keep the silent drop. Simple, but a planner's pre-release key is lost with no error.
- B. Refuse a spec that carries any of the three new names until they are in `_TASK_CONTRACT`; keep the drop for all
  other keys. Recommended.
- C. Refuse every key outside the contract. Would refuse any spec that carries a stored key such as `id`
  (`_TASK_SKIP`). Whether planners send such keys was not measured, so this is not recommended now.

## 7. Interactions with neighbouring rows

- PV-23: a stale-base refusal (PV28-Q5) needs a display value in PV-23's vocabulary. A refusal before `check_dispatch`
  writes nothing, so it has no execution and no stop reason; PV-23 would need a task-level refusal display, which the
  PV-23 note does not give (PV-23 display is read from the task state and the Attention kinds).
- PV-24: the claim fields are a separate question. The order PV-23, then PV-28, then PV-24 trigger B is implied, not
  stated, in R63-10; this addendum does not change it.
- PV-25 and PV-26: no code path here touches the report or the rubric.
- PV-27: no code path here.
- R63-01, R63-02 and R63-05 are open blockers in the r63 consistency note. They are not changed by this addendum and
  were not touched.

## 8. Risks and failure modes

- A stated base that stops being an ancestor between the dispatch check and the first spawn is not caught at spawn
  (C1). The window is short but real, because the ancestry read happens before the transaction.
- A dispatch refusal placed after `check_dispatch` writes an approval and blocks the mission (C4).
- A planner that writes the three names before the reader lands gets a silent drop (C3). The tolerant-reader rollout
  (PV28-Q12) limits this but does not close it.
- The pin (`verify_commands`) and the run can disagree on which inspection applies if they use different lookups
  (PV28-Q11).
- Entity loading refuses unknown keys (`entities.py:228-231` (was :218-221 at d463035b)). A reader that ignores the three names for a release must
  do so explicitly in `Task.from_dict`; a generic filter would change every other unknown key too.
- No measurement was made. No heavy run, no test run. Line numbers are for `d463035b` only.

## 9. Open owner questions

Each has one recommendation. The owner decides. Nothing here is accepted.

Existing questions, referenced not restated: PV28-Q1 (who writes `base_revision`), PV28-Q2 (`verify_commands` as a pin),
PV28-Q3 (commands outside the inspection), PV28-Q4 (`review_gate` values), PV28-Q5 (stale refusal with `binding`),
PV28-Q6 (rollout rule), PV28-Q7 (client card view), PV28-Q8 (PV-23 before PV-28). Index section 2.3.

New, from this addendum:

1. **PV28-Q9. Refuse a plan that names one of the three new fields before they exist?** Recommendation: yes, refuse the
   spec with a clear error while the names are not in `_TASK_CONTRACT`; keep the silent drop for every other key
   (option B, section 6). Basis: `work.py:176-178`; `validate.py:178-252` has no unknown-key rule.
2. **PV28-Q10. Where does the stale-base check run, and is there a spawn-side check?** Recommendation: a dispatch-time
   ancestry check placed before `check_dispatch` (`work.py:345-346` (was :341-342 at d463035b)), and no spawn check, unless the owner says the
   mission branch can be reset; a spawn check is needed only in that case. Basis: `manager.py:624-648` and `:618-621` (was :566-584 and :554-563 at d463035b)
   (no read of `base_revision`); `authorization.py:597-601` (was :596-600 at d463035b) (the approval write).
3. **PV28-Q11. Which inspection does the pin compare with?** Recommendation: call the same
   `evidence.commands(conn, project_id, root)` at the pin check that the run already uses (`worker.py:227` (was :225 at d463035b)), so the pin
   and the run share one lookup, including the single-repository fallback. Basis: `evidence.py:29-50`.
4. **PV28-Q12. How does the tolerant reader drop the new names?** Recommendation: an explicit mapping in `Task.from_dict`
   for the three names in the release before plans write them, in the style of the `failure_class` mapping, and not a
   generic unknown-key filter. Basis: `entities.py:1110-1117` and `:218-221`.

## 10. Corrections to other V2 docs

These are recorded, not fixed here. None of the documents below was edited.

- **V2 rows PV-16 and PV-18 (`ARCHEUS_V2_ASSISTANT_LAYER.md:495`, `:497`).** Both say `ready-to-research`, with
  prerequisite `—`. Both are blocked by unanswered owner questions: PV-16 by owner item 97 (the Qt binding licence;
  index `:183`, A0c survey sections 5 and 8), and PV-18 by LIC-G1 and LIC-G4 (index `:182` and `:185`; A0b survey,
  "What blocks a choice"). Recommendation: status `blocked-decision` for both, with the owner item named in the
  prerequisite column.
- **PV-28 design note (sections 3, 4, 7 and test 6)**: corrections C1 to C4 in section 5 of this addendum.
- **Owner index section 2.3 (PV28-Q1 to Q8, `:60` to `:71`)**: the line references (`pv28-task-fields-design-note.md`
  `:138` to `:145`) match the PV-28 note on this base. No change needed for those.
- **Owner index**: PV28-Q9 to PV28-Q12 are new in this addendum. They are not yet in the index.

## 11. Sources

Repo only. No web source, no network, no package registry.

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows PV-16, PV-18, PV-23, PV-28 (lines 495, 497, 502, 507).
- `docs/research/2026-12-pv28-task-fields-design-note.md` (cited for what the note says).
- `docs/research/2026-12-v2-owner-decisions-index.md` (lines 182, 183, 185; section 2.3; the highest existing id per row).
- `docs/research/2026-12-v2-notes-consistency-r63.md` (R63-01, R63-02, R63-05 scope read, not touched; R63-10 read for the
  PV-24 ordering).
- `docs/research/2026-12-v2-a0c-survey.md` (sections 5 and 8), `docs/research/2026-12-v2-a0b-tts-survey.md`
  ("What blocks a choice").
- Code on `d463035b`, the files listed in section 3.
