# PV-25 design note: reports as data

Status: **DRAFT.** Not accepted as a whole; PV25-Q1 to PV25-Q6 are accepted as recommended (owner, 2026-12-02, r59). Design note only. No code, no tests, no build. Nothing here authorises a V2 production phase, a push or a row change. Owner questions PV25-Q1 to PV25-Q6 are answered (see section 6); PV25-N1 to PV25-N3 are open, each with one recommendation that is not yet a decision.
Owner status (fyq974): owner-answers-r59.md:63 accepts PV-25 Q1-Q6 and owner-answers-r59.md:66 adds the Q7 rows to the layer doc (2026-12-02). PV25-N1 to N3 are not in the answers and stay open. The DRAFT status above is unchanged by this line.

Base: branch `pv20-int36` at `cc16ede6`, read in the card worktree `pv20-fyq625` (created from that SHA). Every file:line below was opened on this base; no line number was copied from another note. Short paths are under `archeus/core/` unless a full path is given. Where a cite comes from another note and was re-checked, the section says so.

Source rows and notes: the PV-25 row of `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (line 504) and its neighbours PV-24 (503), PV-26 (505), PV-27 (506), PV-28 (507); research change 8 and its sources F9 and F11 in `docs/research/2026-12-agent-coordination-research.md` (section 3, row 8; section 2, F9 and F11); `docs/research/2026-12-pv24-pv26-placement-note.md`. The owner decisions index (`docs/research/2026-12-v2-owner-decisions-index.md`) has no PV25 row; the PV25-Q and PV25-N numbers are new.

## 1. What PV-25 is and is not

**Row text (line 504):** "Reports as data: a verification or hand-back result is parsed from fixed fields and checked against the real diff and test output, never against prose." Acceptance cell: "a claim not backed by the diff stat or the test output file is refused; free text never reaches a prompt unscrubbed." Phase V1.x, prerequisites none, ADR first no, class V1.x, status parked.

**PV-25 is:**
- a rule that a claim made by a builder or harness about its own work (changed files, commands run, their outcome) is accepted only as fixed fields;
- a check of each such claim against facts Core observed itself (the git numstat of the change, the exit code of each command Core ran);
- a refusal of any claim the facts do not back, recorded as a failed check with the field named.

**PV-25 is not:**
- the reviewer rubric or evaluator step (PV-26, which depends on PV-25);
- the coordinator's claim board (PV-24);
- the state names (PV-23) or the Task fields for base revision and verify commands (PV-28);
- a test of whether the agent is honest. Core does not need the agent to be honest: it runs the commands and reads the diff itself. The claim check only stops a claim from standing in for those facts.

**Placement.** `docs/research/2026-12-pv24-pv26-placement-note.md` section 3, Option 2, would move PV-25 to the coordinator backlog. That is not decided. This note keeps the Core part in scope because the row is in the V2 product backlog. The coordinator part (research change 8: a builder writes `runs/<card>/report.json`, which the coordinator reads) is process and lives outside git; it is covered only as an option in section 3.

**Class.** The row's class cell is V1.x (line 504, column 8). The card brief said R. The legend (lines 472 to 476) defines R as research only. This note follows the row, see section 7.

## 2. What exists today (base cc16ede6)

### 2a. Fixed fields that already exist

| Item | Where | Fields and rule |
|---|---|---|
| Check record | `domain/entities.py:1453-1455` (was :1365-1367 at cc16ede6) (comment on `Verification.checks`) | `{name, kind: command\|git\|state, argv?, result: pass\|fail\|error\|skip, exit_code?, duration_ms?, output_sha256?, output_bytes?, truncated?, detail, findings?, baseline?}` |
| Check kinds and results | `domain/entities.py:1412-1414` (was :1332-1334 at cc16ede6) | `CHECK_KINDS = ('command','git','state')`; `CHECK_RESULTS = ('pass','fail','error','skip')` |
| Check validation | `domain/entities.py:1467` (was :1393-1400 at cc16ede6) (`Verification._check`) | a check needs a name, a known kind and result; an output is a sha256 artifact id |
| Check name | `evidence.py:117` (was :112 at cc16ede6) (`name` key of `check_of`; format string at `:109`) | `'%s: %s' % (kind, command)`, kind `test` or `build`; this string is the only key that ties a command to its result |
| Command result | `evidence.py:107-124` (`check_of`) | exit 0 is pass, other exit is fail, no run is error; output kept as an artifact (`store.put`, line 116; was line 111 at cc16ede6), and only its sha256 goes in the row |
| Command list | `evidence.py:29-48` (`commands`) | test and build commands of the latest COMPLETED repository inspection; the agent does not choose them |
| Command run | `evidence.py:133-150` (was :127-150 at cc16ede6) (`run_commands`) | one run per command, in the workspace; output tail kept up to `CHECK_OUTPUT_KEEP = 256 * 1024` (`node/local.py:88`; was :87 at cc16ede6) |
| Diff facts | `node/local.py:1442-1453` (was :1393-1404 at cc16ede6) (`git_numstat`) | `[(added, deleted, path)]` of `base..rev`; binary files give `-` in the count columns; None when git cannot tell |
| Change check | `evidence.py:183-197` (`changes_check`) | pass when the numstat is non-empty, fail when empty ("the task changed nothing"), error when there is no base; the file list (first 50) goes in the check's `files` |
| Advisory test check | `evidence.py:340-376` (was :333-369 at cc16ede6) (`weakening_check`) | findings about the test files of the diff; always `pass` (lines 346 and 366; were 339 and 359 at cc16ede6): it informs the review and never moves a verdict |
| Reported model | `evidence.py:379-404` (was :372-397 at cc16ede6) (`reported_model`) | the model named in the agent's stream, "corroborating evidence ... never trusted" (docstring 380-381; was 373-374 at cc16ede6) |
| Review schema | `reviewer.py:20-25` (`SCHEMA`) | `verdict` enum `accept\|changes_requested\|reject`; `summary` max 2000 characters; five lists of at most 20 strings of 500 characters (`_LIST`, line 19) |
| Review entity | `domain/entities.py:1505` (was :1412-1443 at cc16ede6) | verdict choices 1510; lists and summary 1522-1527; `_MAX_LEN` summary 10 000 (1509); lists must be strings (1536-1539) (was 1417, 1427-1432, 1416, 1441-1443 at cc16ede6) |
| Review check beyond schema | `reviewer.py:66-70` (`check`) | one rule only: an accept may not list missing requirements |
| Caller check order | `calls.py:185-196` (`_problems`) | schema validation first, then the caller's `check`; an exception in `check` makes the call invalid |

### 2b. Where a report is still prose

| Place | Where | What is trusted |
|---|---|---|
| Execution end summary | `application/executions.py:521` (was :520 at cc16ede6) (`record_end`, `summary=''` parameter), stored at `executions.py:561` (was :559-560 at cc16ede6) as `summary or e.summary` | free text from the harness; capped at 10 000 characters (`entities.py:1191` (was :1124 at cc16ede6)); the entity comment says "reported by the harness; never the completion signal" (`entities.py:1220` (was :1153 at cc16ede6)) |
| Record exit | `application/work.py:396-409` (was :398-416 at cc16ede6) (`record_exit`) | passes the summary to `record_end`; ENDED_OK moves the task to VERIFYING, not to success (docstring 399; was 401 at cc16ede6) |
| Breaker reason | `application/executions.py:195-199` (was :194-198 at cc16ede6) (`spawn_breaker`) | the failing summary text becomes the breaker's `error` field |
| Prompt quote of the claim | `reviewer.py:103-107` | the execution summary, cut to 500 characters, goes into the review prompt as `CLAIM by the agent` (labelled, scrubbed, JSON-quoted) |
| Prompt quote of findings | `reviewer.py:100-102` | advisory findings from the weakening check, quoted and labelled |
| Review verdict | `application/verification.py:574-609` (was :576-611 at cc16ede6) (`record_review`) | the verdict is taken from the model's answer (`worker.py:630` (was :627 at cc16ede6)); nothing compares it with the checks or the numstat |
| Mission accept | `domain/guards.py:256-260` (`accepted`) and `application/commands.py:551-560` (was :536-545 at cc16ede6) | reads `f.review == 'ACCEPTED'` only, that is the latest review's verdict |
| Review prose into lessons | `knowledge/passes.py:340-349` (review findings from `requirements_missing`, `regressions`, `risks`, up to 20 lines of 300 characters) and `passes.py:366` (`reviewed=bool(found)`) | model prose becomes input of the lesson pass |
| Review-sourced lessons back to reviewer | `application/knowledge.py:397-429` (was :393-425 at cc16ede6) (`record_lessons`; `CORROBORATION = 2` at line 27), `reviewer.py:47-63` (`rules`, lessons with `source_kind == 'review'` and state CONFIRMED, lines 52-54) | lessons from review prose, after two missions and only under the `review_rules` opt-in (`reviewer.py:40`, `worker.py:591-602`), are added to the next review prompt; `context/assemble.py:102-103` (was :98-101 at cc16ede6) keeps them out of worker context |
| Plan summary | `domain/entities.py:1022` (was :960 at cc16ede6) and `knowledge/passes.py:352` | plan summary text read into the knowledge pass; not traced further |
| Artifact kinds | `domain/entities.py:1577` (was :1478 at cc16ede6) (`ARTIFACT_KINDS` includes `report` and `test_result`) | no reader of these kinds found in `archeus/` outside tests |
| Hand-off | `application/executions.py:891` (was :890 at cc16ede6) (`record_handoff`, checkpoint) | the checkpoint content was not traced; not found whether a hand-off carries a structured report |
| Coordinator builder report | not in git | `git grep` for `report.json` and `builder report` found nothing; the card format and report files are outside the repository (`.collab/`) |

### 2c. Where the verification path reads facts, not prose

- Task, code kinds: `worker.py:214-258` (was :212-256 at cc16ede6) (`_verify_task`). The commands are read from the inspection (`evidence.commands`); the change is checked when the kind is `code_change` and a base exists (`_run_and_record`, `worker.py:364-386` (was :362-384 at cc16ede6), lines 366-367; were 364-365 at cc16ede6); the commands run (line 371; was 369 at cc16ede6); the workspace is re-checked after the run (lines 374-385; were 372-383 at cc16ede6).
- Isolated execution: `worker.py:221-224` (was :219-222 at cc16ede6) sets revision and base to None and runs no commands; the path goes to a human (`243-249`). (see Open design gaps r66-1)
- Guarded mission: `worker.py:244` (was :241-242 at cc16ede6) runs no commands (`cmds = []`), and the path goes to a human.
- Mission criteria: `worker.py:522-584` (was :519-581 at cc16ede6) (`_verify_mission`) runs the commands (line 568; was 565 at cc16ede6) and the tree check (lines 567 and 575; were 564 and 572 at cc16ede6). It does **not** call `changes_check`; the mission-level path has no diff-stat check of its own.
- Review: `worker.py:588-635` (was :585-632 at cc16ede6) (`_review`). The mission diff is read (line 596; was 593 at cc16ede6) and goes into the prompt only; the call takes `schema` and `check` (line 617; was 612-615 at cc16ede6); the answer is scrubbed (lines 627-631; were 624-628 at cc16ede6) and recorded (`_record_review`, def at line 638, call at lines 629-634; was 635-657 at cc16ede6).

### 2d. What the reviewer sees (checked against `reviewer.py:73-118`)

The review prompt has the objective, requirements, constraints and criteria; each task with its acceptance, its verification states, and each check as **name and result only** (lines 96-98); advisory findings (100-102); the execution summary as CLAIM (104-107); the mission's own checks (108-114); and the mission diff as rows, **cut to 80** (115-117). The test output text is not in the prompt; only the artifact id is stored. The `files` list of the change check and its `detail` are not in the prompt either (the prompt prints advisory findings only).

**Not found:** any code that compares the review verdict, or any claim in the review, with the numstat or the check results. The placement note's "not shown" item for this comparison is now answered: no such comparison exists at this base (section 7).

## 3. Design options and recommendation

### 3a. Options

**A. Keep prose and do nothing.** The hand-back summary stays free text; the reviewer sees it as CLAIM. Cost: none. Risk: a claim can stand in for a fact the reviewer does not check (section 5).

**B. Fixed-field claim object on the existing end channel, checked in Core at verification time.** The harness may send one optional `report` object with `record_end` (`executions.py:521` (was :520 at cc16ede6)). It holds only fields that Core can check, and one free-text `summary` that is labelled CLAIM and never read by a verdict. Core checks it in `_run_and_record` (`worker.py:364` (was :362 at cc16ede6)) against facts it has just observed. A mismatch is a failed check.

**C. Coordinator-side parse of builder report files (research change 8).** The coordinator reads `runs/<card>/report.json` and compares it with `git diff --stat` and the test output file. This is process, runs outside Core and outside git, and waits for the PV-24 to PV-26 placement decision.

**D. Free-text reviewer rubric (PV-26).** Out of scope for PV-25; it depends on B (PV-26 row, prerequisite PV-25).

### 3b. Recommended schema for option B

```
report: {                       # optional; absent = no claim (PV25-Q5)
  "commands": [                 # at most 50; each a command Core ran or would run
     {"command": str <= 500,    # must equal a full check name (`kind: command`), e.g. "test: <command>"
      "exit_code": int | null}],
  "diff_stat": [                # at most 50; the shown part of the change as the agent describes it
     {"path": str <= 384, "added": int | "-", "deleted": int | "-"}],
  "diff_stat_count": int,       # the full number of changed paths (the agent's count)
  "diff_stat_digest": str,      # sha256 of the canonical JSON of the full stat (all paths, sorted by path)
  "summary": str <= 2000        # CLAIM only; never read by a verdict
}
```

Unknown keys are refused. Fields are typed; a non-matching object is refused as a whole, and only the claim is lost, never the verification. No verdict field from the agent is accepted: the agent cannot say `pass`.

### 3c. How a claim is checked

1. **Diff.** Compare `diff_stat` with the numstat Core reads for the same range (`git_numstat(root, base, revision)`, `node/local.py:1442` (was :1394 at cc16ede6); the range is the one `changes_check` uses, `evidence.py:189`). The check is on the full list, before the caps at 50 (`evidence.py:197`, which caps only the `files` shown in the check result) and 80 (`reviewer.py:117`), so a cap cannot make a true claim look false. Paths must match as sets; counts must match, except that a `-` (binary, from `git_numstat`) is compared as `-` on both sides.

Oversized change (more than 50 paths). The report still lists at most 50 entries in `diff_stat`, but it also carries `diff_stat_count` (the full number of paths) and `diff_stat_digest` (sha256 of the canonical JSON of the full stat, sorted by path). Core computes the same two values from the full numstat. The comparison runs on the full stat: `diff_stat_count` must equal Core's count, `diff_stat_digest` must equal Core's digest, and each shown entry must match Core's entry for that path. Only the shown list is capped; an omitted entry is never read as a false claim, because the digest covers it. A report with more than 50 shown entries is refused as a whole (§3b, typed-field rule), so the claim is dropped, never the verification.

Correction (corrected 2026-12-10, Codex design-v2-r64 #3): §3b capped `diff_stat` at 50 while §3c required equality with the full diff, so a legitimate 51-path change could never submit a valid report. The oversized case above resolves it. Cite for the cap is `evidence.py:197` (was :191 at cc16ede6).
2. **Commands.** Each claimed command must match the full check name of one of Core's checks (`evidence.py:117` (was :112 at cc16ede6), the `name` key of `check_of`: `kind: command`). The claimed exit code must equal the check's `exit_code`. A claimed command that Core did not run is refused. A command Core ran that the claim omits is not an error; a missing claim adds no check.
3. **Output.** The test output text is not compared (PV25-Q6). Core keeps the artifact id only.

### 3d. What happens on mismatch

The claim is dropped; Core's own facts stand. A check is added to the verification: `{name: 'report: diff' or 'report: command: <command>', kind: 'git' or 'command', result: 'fail', detail: '<field names that did not match>'}`. A failed check, not an advisory one, so a mismatch cannot be ignored by the reviewer (PV25-Q2). Its effect on the task state goes through the existing fail path; the fail path itself was not traced here.

### 3e. Where the check runs

In `_run_and_record` (`worker.py:364-386` (was :362-384 at cc16ede6)), after the change check and the commands, and before `V.record` (line 386; was 384 at cc16ede6). (see Open design gaps r66-1) The claim is read from the execution row, never from the workspace: the workspace is written by the agent. The reviewer receives the checks (names and results, as now) and does not check the claim itself.

### 3f. Recommendation

Option B for the Core part, with the schema in 3b, the checks in 3c, the mismatch in 3d and the placement in 3e. Option C waits for the placement decision; if that decision moves PV-25 out of V2, option B is kept as a V1.x design note only. Option A stays the state until B is accepted.

## 4. Interaction with PV-23, PV-24, PV-26, PV-28

- **PV-23 (state vocabulary).** A mismatch is a `fail` check, not an `error`, and must not be shown as ERROR. The check name (`report: ...`) is a display string; PV-23's display mapping should treat it like any failed check once the names are settled. PV23-Q1 (display or stored state) decides whether the mismatch is stored.
- **PV-24 (claim-by-lock board).** No overlap in Core: a claim in this note is a claim about facts, not a lock on work. The coordinator's claim files, if any, are process.
- **PV-26 (evaluator with a fixed rubric).** PV-26's depends-on is PV-25 (row line 505). A rubric must read the checks table and the fixed claim fields, never the summary or the review prose. Today the reviewer prompt quotes prose (section 2d); PV-26 should not add to that.
- **PV-28 (Task fields).** The diff check needs a base; `Verification.base_revision` is set when the verification starts (`worker.py:249` and `:254` for a task, `:564` for a mission; was `worker.py:250-252` and `:561` at cc16ede6), and `Task` has no base field (PV-28 note, section 2). The command comparison needs the command list the card names; PV28-Q2 (keep `verify_commands` as a pin) makes the claimed commands comparable with the card's list. If PV28-Q2 is not accepted, the claim is compared with Core's inspected list only.

## 5. Risks and failure modes

1. **False mismatch from a stale range.** A claim made against an older base, or a rename shown in brace form by `git diff --numstat`, looks like a mismatch. Rename detection in the numstat was not tested here.
2. **False mismatch from caps.** Lists are capped at 80 (`reviewer.py:117`) and 50 (`evidence.py:197`); compare before any cap (section 3c).
3. **Claim hides a fact.** Option A lets a summary say "tests pass" with no command behind it; option B only refuses what Core can see, so an unrun command the claim omits is not caught. The reviewer sees the check results, not the claim, as the test of truth.
4. **Prose persists into prompts.** Review prose feeds lessons (`knowledge/passes.py:340-349`), which after two missions (`knowledge.py:27`) feed the reviewer's rules (`reviewer.py:52-54`) only under the `review_rules` opt-in (`reviewer.py:40`, `worker.py:591-602`). A bad lesson from one review can shape later reviews. This is the largest risk in the current code and it is not in the row.
5. **Quoted claims still steer the reviewer.** The CLAIM label (`reviewer.py:104-107`) is a label, not a barrier. Scrubbing (`scrub_text`, `redact`) cuts secrets, not instructions.
6. **Verdict not checked against checks.** The review verdict is taken from the model (`worker.py:630` (was :627 at cc16ede6)). A review can accept with a failed check in its prompt. `verified` blocks a failed automatic criterion before REVIEWING: REVIEWING is reachable only through `verified` (`domain/states.py:107`, `domain/guards.py:196-207`; `application/commands.py:555-557` (was :540-541 at cc16ede6)). The verdict itself is not compared with the checks.
7. **Coordinator reports are outside git.** A parse rule for `report.json` cannot be tested in this repository and cannot be enforced by Core.
8. **Output size.** The output kept for a check is the last 256 KiB (`node/local.py:88`; was :87 at cc16ede6); a failing test whose reason is earlier in the output is not visible in the stored text. The artifact id is enough for the check, not for the reviewer.

## 6. Owner questions

Each question below has one recommendation. PV25-Q1 to PV25-Q6 were accepted as recommended by the owner on 2026-12-02 (r59); PV25-N1 to PV25-N3 are open.

1. **PV25-Q1. Where does the claim check run: in Core at verification time, or in the coordinator on report files?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: Core at verification time (section 3e) for the product row; the coordinator's report parse follows the PV-24 to PV-26 placement decision and is not built under PV-25.
2. **PV25-Q2. Does a mismatch fail the verification or only annotate it?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: fail, as a `report: ...` check with result `fail` and the field names in `detail`, with the claim dropped and Core's facts kept.
3. **PV25-Q3. Which report fields exist in V1.x?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: `commands` and `diff_stat` as in section 3b, plus `summary` as CLAIM text; no agent verdict field and no other free-text field a verdict reads.
4. **PV25-Q4. Which channel carries the report?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: one optional object on the existing `record_end` call (`executions.py:521` (was :520 at cc16ede6)); never a file the agent writes in the workspace.
5. **PV25-Q5. What does a missing or malformed report mean?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: missing means no claim and no check; malformed means the claim is refused with an error `detail`, and the verification is not failed for the absence of a claim.
6. **PV25-Q6. How far does the test-output comparison go?** Answered by the owner 2026-12-02 (r59): accepted as recommended. Recommendation: exact command string and exit code only; the output text is never compared, and Core keeps only the artifact id as it does now.

**New findings (PV25-N), each with one recommendation:**

- **PV25-N1 (NEW). Row acceptance wording.** "free text never reaches a prompt unscrubbed" is already met in the code: the summary is scrubbed (`reviewer.py:105`, `worker.py:627-631`; was :624-628 at cc16ede6) and labelled CLAIM. The sentence, as written, suggests free text never reaches a prompt at all, which the code does not do (section 2b). Recommendation: reword the cell to "free text reaches a prompt only scrubbed and labelled as a claim" when the row is next edited; the row is not edited by this note.
- **PV25-N2 (NEW). Review prose into lessons and back to the reviewer (section 5, risk 4).** Not in the row, not in the placement note. Recommendation: exclude review findings from the lesson pass input (`knowledge/passes.py:340-349`) until PV-26 is accepted and built, as a separate card with a red test.
- **PV25-N3 (NEW). Mission-level path has no diff check.** `_verify_mission` (`worker.py:522-584` (was :519-581 at cc16ede6)) runs commands but no `changes_check`. Recommendation: no change under PV-25; the mission-level diff check is owned by PV26-Q8 (PV-26 note, section 6). If the mission-level claim is ever added, check it against `git_numstat` of the mission range (`worker.py:596` (was :593 at cc16ede6) already reads it), as in section 3c.

## 7. Corrections to other V2 docs

1. **PV-25 class cell.** The V2 document row (line 504) has class V1.x; the card brief said R. The legend (lines 472 to 476) makes R research only. Recommendation: keep V1.x in the row; do not change it on the brief's word.
2. **Placement note, open item.** `docs/research/2026-12-pv24-pv26-placement-note.md` section 5 lists as not verified "the reviewer's verdict against the diff stat". At this base the answer is no: no such comparison exists (`reviewer.py:66-70` is the only rule; the diff goes into the prompt only, `worker.py:596` (was :593 at cc16ede6) and `reviewer.py:115-117`). Recommendation: the placement note can drop that item or state the answer.
3. **Placement note base.** That note cites base `50425073`. Its cites re-checked on `cc16ede6`: `evidence.py:133` (was :127 at cc16ede6) (`run_commands`), `evidence.py:189` (was :183 at cc16ede6) (`git_numstat` call), `worker.py:596` (was :593 at cc16ede6), `worker.py:601-629`, `reviewer.py:66-70`, `reviewer.py:139` all hold at this base. Recommendation: no correction needed, only the base line.
4. **PV-25 acceptance cell.** See PV25-N1: the sentence overstates the rule the code already follows.

No other V2 document was found with a PV-25 statement that disagrees with the code at this base.

## 8. Test plan outline (names only, not written here)

Red tests for V1.x, to be written after acceptance, with a card of their own:
- `test_report_diff_mismatch_adds_failed_check` (PV25-Q2)
- `test_report_command_not_run_by_core_refused` (section 3c, item 2)
- `test_report_missing_adds_no_check` (PV25-Q5)
- `test_report_with_agent_verdict_field_refused` (section 3b)
- `test_report_diff_compared_before_caps` (section 5, risk 2)
- `test_report_never_read_from_workspace` (section 3e)
- `test_review_summary_not_read_by_verdict` (section 2b)

## 9. Sources

Code (base `cc16ede6`): `archeus/core/verification/evidence.py`, `archeus/core/verification/worker.py`, `archeus/core/verification/reviewer.py`, `archeus/core/domain/entities.py`, `archeus/core/domain/guards.py`, `archeus/core/application/verification.py`, `archeus/core/application/commands.py`, `archeus/core/application/executions.py`, `archeus/core/application/work.py`, `archeus/core/application/knowledge.py`, `archeus/core/knowledge/passes.py`, `archeus/core/context/assemble.py`, `archeus/core/calls.py`, `archeus/node/local.py`, `archeus/core/domain/values.py`.

Docs: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (lines 472 to 476, 503 to 507); `docs/research/2026-12-agent-coordination-research.md` (F9, F11, change 8); `docs/research/2026-12-pv24-pv26-placement-note.md`; `docs/research/2026-12-pv28-task-fields-design-note.md` (section 2, PV28-Q2); `docs/research/2026-12-pv23-state-vocabulary-adr-draft.md` (PV23-Q1, PV23-Q2); `docs/research/2026-12-v2-owner-decisions-index.md` (no PV25 row found).

Not done: no test run, no network access, no runtime trace of the fail path after a `fail` check, no trace of `verified` before REVIEWING, no check of the hand-off checkpoint content, no rename test of `git diff --numstat`.

## Open design gaps (Codex r66, 2026-12-10)

1. **r66-1 (P1). Confined verification skips report validation.** Section 3e puts the claim check only in `_run_and_record`. A task of a guarded mission with one command takes `_confined_route` and `_run_confined` instead: `_run_confined` records `evidence.check_of` results straight into `V.record` and runs no changes check (`archeus/core/verification/worker.py:236-242`, `:306-309`). A confined execution's contradictory report would therefore escape validation. P13 §8.1 (agent-claimed content never read by a verifier) and PV-20 §3.9 (no facts recovered from agent-written workspaces) both forbid that recovery (`docs/architecture/p13-design-gate.md` §8.1; `docs/architecture/pv20-execution-isolation-design.md` §3.9).
   PROPOSED: run the claim check on both routes, confined included. For confined diffs, compare against revision facts Core holds itself (the import revision `e.import_revision` and Core-computed numstat), never the workspace, and record the verdict only after that comparison. Owner to decide.
