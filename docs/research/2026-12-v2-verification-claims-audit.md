# V2 notes: claim audit of what verification and review do

Card fyq1436, phase A1, kind docs. Checked at `cc0e1c11` (worktree `D:/archeus-worktrees/pv20-fyq1436`, branch `pv20-fyq1436`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted. Cite drift (a right behaviour at a wrong or moved line) is recorded as "HOLDS (cite drift)"; a cite that points at the wrong code while the behaviour is described correctly elsewhere is "HOLDS (cite wrong)".

Short note names: pv9 = `2026-12-pv9-truncation-sites-note.md`; pv15 = `2026-12-pv15-spoken-attention-design-note.md`; pv23-adr = `2026-12-pv23-state-vocabulary-adr-draft.md`; pv23-design = `2026-12-pv23-state-vocabulary-design-note.md`; pv24-claim = `2026-12-pv24-claim-lock-board-design-note.md`; pv24-pv26 = `2026-12-pv24-pv26-placement-note.md`; pv25 = `2026-12-pv25-reports-as-data-design-note.md`; pv26 = `2026-12-pv26-evaluator-rubric-design-note.md`; pv27-adr = `2026-12-pv27-resource-gate-adr-draft.md`; pv28-add = `2026-12-pv28-code-evidence-addendum.md`; pv28-cards = `2026-12-pv28-mission-cards-design-note.md`; pv28-fields = `2026-12-pv28-task-fields-design-note.md`; seams = `2026-12-v2-missing-seams-design-note.md`.

## Method

1. Scope: the V2 design notes under `docs/research/` that match `2026-12-pv*`, `2026-12-xr*` or `2026-12-v2-*` with `-note`, `-draft` or `-entry*`, found by `git grep` for `verification.py`, `verification/`, `worker.py`, `reviewer`, `Review`, `rubric`, `integration_state`, `acceptance`, `review call` and `report`. The bare words `acceptance` and `report` also match probe rows and dated-report acceptance text (pv16, pv18, pv19, pv2, pv21) that do not describe verification or review code; those sentences were not audited. Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) were skipped as history, and `docs/architecture` was not read.
2. Skipped because already verdicted in the earlier tables: pv23-adr:58, :109; pv23-design:37, :87, :88, :89; pv24-claim:83, :84, :101, :102; pv25:148; pv26:33, :34, :37, :54, :114, :119, :164, :169, :178; pv17:58-69 and :96-97 (API-auth audit). The GUI client audit table was checked for the same sentences: no row covers them.
3. Files named in the brief all exist (`git ls-files`): `archeus/core/verification/__init__.py`, `evidence.py`, `reviewer.py`, `worker.py`; `archeus/core/application/verification.py`; `archeus/core/domain/entities.py` (Verification class 1419, Task 1102, Review 1505). Read in full: `worker.py` (663 lines), `reviewer.py` (153), `evidence.py` (411), `application/verification.py` (613). Read by range: entities.py 1412-1415, 1419-1430, 1446, 1500-1550, 1577, 1800; commands.py 262-280, 544-560; guards.py 190-226, 256-260; states.py 94-111, 146, 228-242; calls.py 40-50, 139-198; knowledge.py 27, 397-429; knowledge/passes.py 85-87, 336-366; context/assemble.py 100-104; node/local.py 88, 1442-1460, 1529-1536, 1606. Git history used once: `git show 51da536e:archeus/core/domain/entities.py` (the seams note base).
4. Verdict rule: HOLDS (the behaviour the sentence states is what the code does); CONTRADICTED (the stated behaviour is not what the code does; the code line is given); UNCLEAR (the code read does not settle it; reason given).
5. Out of scope: proposals ("would", "should", "proposed", "recommend", options, owner questions, risk lists framed as future work, "must not change" lists); the notes' own statements about what they did or did not trace; and dated re-anchor records judged on current code (their "was" line numbers were not verdicted).
6. Each CONTRADICTED row got a dated STALE marker after its sentence, in the `[STALE at cc0e1c11, 2026-12-11 (fyq1436): ...]` form.

## Table

Columns: note:line | claim (short) | verdict | code line at `cc0e1c11`

| note:line | claim | verdict | code line |
|---|---|---|---|
| pv25:35 | check record fields listed on the Verification.checks comment | HOLDS (cite drift) | `archeus/core/domain/entities.py:1453` |
| pv25:36 | CHECK_KINDS command, git, state; CHECK_RESULTS pass, fail, error, skip | HOLDS | `entities.py:1412-1413` |
| pv25:37 | Verification._check: a check needs a name, a known kind and result; an output is a sha256 artifact id | HOLDS (cite drift) | `entities.py:1481-1483` (name, kind, result); `application/verification.py:256-266` (sha256 artifact, `store.get`) |
| pv25:38 | check name is `kind: command`, format at :109, key at :117 | HOLDS | `evidence.py:109`, `:117` |
| pv25:39 | check_of: exit 0 is pass, other exit fail, no run is error; output kept as artifact | HOLDS | `evidence.py:116-129` |
| pv25:40 | commands(): test and build commands of the latest COMPLETED inspection; the agent does not choose them | HOLDS | `evidence.py:29-48` |
| pv25:41 | run_commands runs one check per command in the workspace; output tail kept up to 256 KiB | HOLDS | `evidence.py:133-156`; `archeus/node/local.py:88` (`CHECK_OUTPUT_KEEP = 256 * 1024`); `local.py:1529-1534` (last *keep* bytes) |
| pv25:42 | git_numstat gives added, deleted, path of base..rev; binary files show `-`; None when git cannot tell | HOLDS | `archeus/node/local.py:1442-1452` |
| pv25:43 | changes_check: pass when numstat non-empty, fail when empty, error with no base; first 50 files in `files` | HOLDS | `evidence.py:183-197` (`[:50]` at 197) |
| pv25:44 | weakening_check is always pass (lines 346, 366); informs the review, never moves a verdict | HOLDS | `evidence.py:346`, `:366` |
| pv25:45 | reported_model is corroborating evidence, never trusted (docstring 380-381) | HOLDS | `evidence.py:380-381` |
| pv25:46 | Review schema: verdict enum, summary max 2000, five lists of at most 20 strings of 500 | HOLDS | `reviewer.py:18-25` (`_LIST` at 19) |
| pv25:47 | Review entity: verdict choices 1510, summary max 10 000 (1509), lists and summary 1522-1527, lists must be strings 1536-1539 | HOLDS | `entities.py:1505-1539` |
| pv25:48 | reviewer.check: an accept may not list missing requirements; the only rule beyond the schema | HOLDS | `reviewer.py:66-70` |
| pv25:49 | calls._problems: schema first, then the caller check; an exception in the check makes the call invalid | HOLDS | `archeus/core/calls.py:185-196` |
| pv25:55 | record_end takes summary=''; stored as `summary or e.summary`; cap 10 000; comment "never the completion signal" | HOLDS | `archeus/core/application/executions.py:521`, `:561`; `entities.py:1191`, `:1220` |
| pv25:56 | record_exit passes the summary to record_end; ENDED_OK moves the task to VERIFYING, not to success | HOLDS | `archeus/core/application/work.py:396-409` (pass-through); `executions.py:703-704` (`execution_succeeded`, unless `no_import`); `archeus/core/domain/states.py:146` |
| pv25:57 | spawn_breaker: the failing summary becomes the breaker's error field | HOLDS | `archeus/core/application/executions.py:195-199` |
| pv25:58 | the prompt quotes the execution summary as CLAIM, cut to 500 characters, scrubbed | HOLDS | `reviewer.py:103-107` |
| pv25:59 | advisory findings are quoted and labelled in the prompt | HOLDS | `reviewer.py:100-102` |
| pv25:60 | record_review: verdict taken from the model answer; nothing compares it with checks or numstat | HOLDS | `application/verification.py:574-613`; `worker.py:630` (`verdict=c.parsed['verdict']`) |
| pv25:61 | accepted guard reads only review ACCEPTED (the latest review); commands.accept at 551-560 | HOLDS | `archeus/core/domain/guards.py:256-259`; `archeus/core/application/commands.py:267`, `:551-560` |
| pv25:62 | review findings are read into the lesson pass; reviewed=bool(found) | HOLDS | `archeus/core/knowledge/passes.py:347-349`, `:366` |
| pv25:63 | record_lessons; CORROBORATION = 2 at line 27; review rules in reviewer.py 47-63 with lessons 52-54; opt-in review_rules at reviewer.py:40; assemble keeps review lessons out of worker context | HOLDS | `archeus/core/application/knowledge.py:27`, `:397`, `:409`; `reviewer.py:40`, `:47-63`, `:52-54`; `worker.py:594-601`; `archeus/core/context/assemble.py:102-104` |
| pv25:64 | the plan summary is read into the knowledge pass | HOLDS | `entities.py:1022`; `passes.py:352` |
| pv25:65 | ARTIFACT_KINDS includes report and test_result; no reader of these kinds outside tests | HOLDS | `entities.py:1577`; `git grep -n` for test_result and report readers in `archeus/` (no filter): only `entities.py:1577` and `archeus/core/domain/values.py:41` (an execution channel name) |
| pv25:66 | the hand-off checkpoint content was not traced; not found whether a hand-off carries a structured report | UNCLEAR | `archeus/core/application/executions.py:891` not opened in this audit |
| pv25:67 | `git grep` for report.json and builder report found nothing; the report files are outside the repository | UNCLEAR | whole-repo `git grep` finds research notes (`docs/research/2026-12-agent-coordination-research.md:60` and V2 notes), so the literal claim depends on scope; in `archeus/` no hit; the note does not state its scope |
| pv25:71 | _verify_task reads commands from the inspection; change check in _run_and_record (366-367); commands run at 371; workspace re-check 374-385 | HOLDS | `worker.py:212`, `:214-258`, `:366-367`, `:371`, `:374-385` |
| pv25:72 | isolated execution: revision and base None, no commands, path to a human (243-249) | HOLDS | `worker.py:221-224`, `:243-251` |
| pv25:73 | guarded mission: cmds = [] at 244, path goes to a human | HOLDS | `worker.py:244` |
| pv25:74 | _verify_mission (522-584) runs the commands at 568 and the tree check at 567 and 575; it does not call changes_check | HOLDS | `worker.py:522-584`; no `changes_check` call in it |
| pv25:75 | _review (588-635): diff at 596; schema and check at 617; answer scrubbed 627-631; _record_review at 638, called 629-634 | HOLDS | `worker.py:588-635`, `:596`, `:617`, `:627-631`, `:629-634`, `:638` |
| pv25:77 | review prompt: check name and result only (96-98); advisory 100-102; CLAIM 104-107; mission checks 108-114; diff cut to 80 (115-117) | HOLDS | `reviewer.py:96-98`, `:100-102`, `:103-107`, `:108-114`, `:115-117` |
| pv25:79 | test output text is not in the prompt; files list and detail are not in the prompt | HOLDS | `reviewer.py:73-118` (no output, files or detail read) |
| pv25:81 | no code compares a review verdict or a claim with the numstat or the checks | HOLDS | `application/verification.py:574-613`; `worker.py:588-635`; `reviewer.py:66-70` is the only rule |
| pv25:139 | base_revision is set when the verification starts (task 249, 254; mission 564); Task has no base field | HOLDS | `worker.py:249`, `:254`, `:564`; `entities.py:1102-1187` has no base field on Task |
| pv25:144 | lists capped at 80 (reviewer.py:117) and 50 (evidence.py:197) | HOLDS | `reviewer.py:117`; `evidence.py:197` |
| pv25:146 | risk 4 chain: passes.py 340-349, knowledge.py:27, reviewer.py 52-54 and 40, worker.py 591-602, under the opt-in | HOLDS | `passes.py:347-349`; `knowledge.py:27`; `reviewer.py:40`, `:52-54`; `worker.py:594-604` |
| pv25:147 | the CLAIM label is a label, not a barrier | HOLDS | `reviewer.py:104-107` |
| pv25:150 | output kept is the last 256 KiB | HOLDS | `archeus/node/local.py:88`; `local.py:1529-1534` |
| pv25:165 | PV25-N1: the summary is scrubbed (reviewer.py:105, worker.py:627-631) and labelled CLAIM | HOLDS | `reviewer.py:105`; `worker.py:627-631` |
| pv25:167 | PV25-N3: _verify_mission runs commands and no changes_check | HOLDS | `worker.py:522-584` |
| pv25:172 | the reviewer verdict is not compared with the diff; diff goes into the prompt only; reviewer.py:66-70 is the only rule | HOLDS | `reviewer.py:66-70`, `:115-117`; `worker.py:596` |
| pv25:173 | cites at this base: evidence 133 and 189; worker 596 and 601-629; reviewer 66-70 and 139 | HOLDS (cite drift) | `evidence.py:133`, `:189`; `worker.py:596`, `:600-629`; `reviewer.py:66-70`, `:139` |
| pv26:35 | record_review at verification.py:574-613; accept 608-609; changes 610-611; reject recorded as a Review row and moves nothing | HOLDS | `application/verification.py:574-613` (reject: `out` stays None) |
| pv26:36 | accept at commands.py:551-560; guard accepted at guards.py:256-259; commands.py:267 builds review = reviews[-1].state | HOLDS | `commands.py:267`, `:551-560`; `guards.py:256-259` |
| pv26:38 | replan budget: used = plan_version - 1 against Mission.max_replans; default 2 at entities.py:890; decision list at commands.py:277 | HOLDS | `guards.py:220-225`; `entities.py:890`; `commands.py:277` |
| pv26:40 | the accepted guard reads only the latest review state; no guard or command names `independent` | HOLDS | `guards.py:256-259`; `grep independent` in guards.py and commands.py: no hit |
| pv26:46 | reviewer SCHEMA: verdict enum, summary 2000, five lists of 20 x 500; PREFIX 27-35 says accept only when nothing required is missing | HOLDS | `reviewer.py:18-25`, `:27-35` |
| pv26:47 | reviewer.check is the one rule beyond the schema; calls.py:185-196 runs the schema, then the rule | HOLDS | `reviewer.py:66-70`; `calls.py:185-196` |
| pv26:48 | calls ATTEMPTS = 2 at calls.py:44; the loop 141-162 asks again once after a problem, then invalid | HOLDS | `calls.py:44`, `:141-162` |
| pv26:49 | REVIEW.md read at the base via worker 600-601 and git_file at node/local.py:1455; opt-in review_rules at reviewer.py:40 and CONTEXT_OPT_INS at entities.py:1800; rules 47-63; lessons 52-54; header 42-44 | HOLDS | `reviewer.py:38-44`, `:40`, `:47-63`, `:52-54`; `worker.py:600-601`; `archeus/node/local.py:1455`; `entities.py:1800` |
| pv26:50 | Decisions.review at verification.py:411-416 with user=True; actor must be a user device (586-587); a user review is always independent (593) | HOLDS | `application/verification.py:411-416`, `:586-587`, `:593` |
| pv26:50b | request_changes (commands.py:544) is the user's override of a model changes_requested path | UNCLEAR | `commands.py:544-549` docstring says user override; but `application/verification.py:610-611` calls missions.request_changes for every changes_requested verdict, the model's included |
| pv26:52 | _review: purpose review, no_tools (615-618); forbidden accounts (reviewer.py:134-136); runs anyway when no independent resource is free (620-622); independent at 139-147 | HOLDS | `worker.py:615-622`; `reviewer.py:134-136`, `:139-147` |
| pv26:58 | prompt parts: objective and criteria 78-87; task checks 93-98; advisory 99-102 (20 max, JSON-quoted); CLAIM 103-107; mission checks 108-114; diff 115-117 | HOLDS | `reviewer.py:78-117` |
| pv26:60 | mission diff from git_numstat (worker.py:596, node/local.py:1442); withheld for a guarded mission (593, 596-597); withheld text 611-612 | HOLDS | `worker.py:593`, `:596-597`, `:611-612`; `archeus/node/local.py:1442` |
| pv26:64 | _verify_mission (522-584) runs commands at 568, _tree_check at 512-520, records per criterion; no changes_check; task path calls it at 366-367 | HOLDS | `worker.py:512-520`, `:522-584`, `:568`, `:366-367` |
| pv26:65 | verdict_of: FAILED if any check failed; ERROR if any errored or no command check ran; else PASSED | HOLDS | `application/verification.py:56-68` |
| pv26:67 | a mission result reaches the reviewer only after its automatic criteria passed | HOLDS | `domain/states.py:107`; `domain/guards.py:196-207`; `worker.py:138` |
| pv26:71 | lessons pass: passes.py:336, findings 347-349, FINDINGS_MAX and FINDING_CHARS at 85, FINDING_LISTS 87, reviewed at 366; record_lessons 397-429, review-sourced at 409, CORROBORATION at 27; assemble excludes review lessons; reviewer.py 52-54 | HOLDS | `passes.py:85`, `:87`, `:336`, `:347-349`, `:366`; `knowledge.py:27`, `:397`, `:409`; `assemble.py:102-104`; `reviewer.py:52-54` |
| pv26:75 | no rubric document, schema or test; the word rubric is only in prose and the PV-26 row | HOLDS | `git ls-files` has no rubric file; `git grep -i rubric -- archeus` no hit |
| pv26:76 | no code compares a review verdict with the numstat, the command checks or the weakening advisory | HOLDS | `application/verification.py:574-613`; `worker.py:588-635` |
| pv26:77 | Review.independent is used in no guard | HOLDS | `grep independent` in guards.py and commands.py: no hit |
| pv26:78 | no cost figure for a review call in code or in the notes read | UNCLEAR | absence claim; the usage fields of `calls.py` for purpose review were not searched exhaustively |
| pv24-pv26:14 | reviewer.py:66-70 moved to line 139 (independent defined there) | HOLDS | `reviewer.py:139` |
| pv24-pv26:43 | evidence.py:133 run_commands; evidence.py:183 calls node.git_numstat; local.py:1442; worker.py:596 integration diff via git_numstat | HOLDS (cite drift) | `evidence.py:133`; `evidence.py:189` (the numstat call; 183 is the def); `archeus/node/local.py:1442`; `worker.py:596` |
| pv24-pv26:44 | worker.py:601-629 calls reviewer.prompt, reviewer.check and reviewer.independent; reviewer.check refuses an accept listing missing requirements | HOLDS (cite drift) | `worker.py:604` (prompt), `:617` (check), `:632` (independent, just outside the range); `reviewer.py:66-70` |
| pv24-pv26:46 | the product part of PV-25 mostly exists in V1 | HOLDS | `archeus/core/verification/` (evidence, worker, reviewer) exists and runs checks |
| pv24-pv26:54 | reviewer step exists in Core: worker 601-629; rules at reviewer.py:47, prompt at :73, independence at :139 | HOLDS (cite drift) | `worker.py:588-635`; `reviewer.py:47`, `:73`, `:139` |
| pv24-pv26:55 | the acceptance path that reads a generic_human verifier is at application/verification.py:212 and :227 | HOLDS | `application/verification.py:212`, `:227` |
| pv24-pv26:56 | no separate rubric document exists for the coordinator's lane review | UNCLEAR | the coordinator files are outside git; the repo has no rubric file (pv26:75) |
| pv24-pv26:84 | PV-25 row: the verification path is in V1; the claim check (PV-25 section 3c) is not built | HOLDS | read in full: `archeus/core/verification/evidence.py`, `worker.py`, `reviewer.py`; no report-claim field is read or compared |
| pv24-pv26:99 | Core runs the verification path (worker 588-634, _review, unconfined check at 593; 601-629; reviewer.py:66); the claim check and rubric do not exist | HOLDS (cite drift) | `worker.py:593`, `:588-635`; `reviewer.py:66-70`; no claim-check or rubric code |
| pv24-claim:18 | verification.py:474 is a writer command (sweep) | HOLDS | `archeus/core/application/verification.py:474` |
| pv24-claim:19 | automation worker sweep returns [] (MOVED to :74-75) | HOLDS | `archeus/core/automation/worker.py:74-75` (`def sweep` returns `[]`) |
| pv24-claim:91 | verification.sweep at verification.py:474 is a writer command | HOLDS | `worker.py:74`, `:90` (`self._do` goes through `db.writer.execute`); `application/verification.py:474` |
| pv24-claim:171 | the writer sweeps (verification.py:474) serialise with dispatch through the single writer | HOLDS | `archeus/core/verification/worker.py:74` (`db.writer.execute`) |
| pv23-adr:46 | Verification has 6 states, edges at 232-242 | HOLDS | `archeus/core/domain/states.py:232-242` |
| pv23-adr:48 | Verification state field at entities.py:1379 | HOLDS (cite wrong) | `entities.py:1419` (class), `:1421` (`_STATE`) |
| pv23-adr:119 | BLOCKED is input-required when its verification is AWAITING_HUMAN (attention.py:71-80) | HOLDS (cite drift) | `archeus/core/application/attention.py:83-92` |
| pv23-adr:142 | an ERROR verification that holds the mission counts as input-required (attention.py:74-75) | HOLDS (cite drift) | `attention.py:85-87` (ERROR item only when holds_mission) |
| pv23-design:82 | Verification has initial PENDING at :232 | HOLDS | `states.py:232` |
| pv23-design:183 | Verification has frozen fields at :1346-1347 | HOLDS (cite wrong) | `entities.py:1426-1427` (`_FROZEN`) |
| pv15:44 | attention kinds include verification (attention.py:19) | HOLDS | `archeus/core/application/attention.py:19` (`KINDS`) |
| pv9:81 | P11: passes.py:348-349 findings cut at FINDING_CHARS 300 and FINDINGS_MAX 20 (:85) | HOLDS | `passes.py:85`, `:347-349` |
| pv9:82 | P12: reviewer.py:58-60 REVIEW.md cut at RULES_BYTES 4096 (:41), marked truncated | HOLDS | `reviewer.py:41`, `:58-60` |
| pv9:83 | P13: reviewer.py:61-62 RULE_CHARS 300 and RULES_LESSONS 10 (:41), silent | HOLDS | `reviewer.py:41`, `:61-62` |
| pv9:84 | P14: reviewer.py:102 findings [:20] per check, silent | HOLDS | `reviewer.py:102` |
| pv9:85 | P15: reviewer.py:105 CLAIM summary [:500], silent | HOLDS | `reviewer.py:105` |
| pv9:86 | P16: reviewer.py:117 mission diff rows [:80], silent | HOLDS | `reviewer.py:117` |
| pv9:87 | P17: evidence.py:352 4 MiB cut (_DIFF_BYTES at :225), marked | HOLDS (cite drift) | `evidence.py:225`, `:352-353`, `:359-363` |
| pv9:88 | P18: evidence.py:368 findings [:50] (:221), 16 KiB report (:224), marked | HOLDS | `evidence.py:221`, `:224`, `:368`, `:375` |
| pv9:89 | P19: evidence.py:265 lines over 2000 skipped (_LINE_MAX at :222), counted in skipped | HOLDS (cite drift) | `evidence.py:222`, `:265-268` |
| pv27-adr:62 | check commands run through worker.py 354, 371, 428, 568 into evidence.py:133 run_commands and evidence.py:149 node.run_check (local.py:1529) | HOLDS (cite drift) | `worker.py:354`, `:371`, `:428`, `:568`; `evidence.py:133`, `:149`; `archeus/node/local.py:1529` |
| pv27-adr:72 | evidence.py:126-129 sets only pass, fail or error; the held return is _hold at application/verification.py:394 | HOLDS | `evidence.py:124-129`; `application/verification.py:394` |
| pv27-adr:140 | tests the user runs go through evidence.py:133 run_commands | HOLDS | `evidence.py:133` |
| pv27-adr:158 | the verifier counts every ERROR as an attempt (errors + 1) at verification.py:284 | HOLDS | `application/verification.py:284` |
| pv27-adr:158 | CHECK_RESULTS has no held state | HOLDS (cite drift) | `entities.py:1413` |
| pv27-adr:158 | the worker only skips RUNNING rows (worker.py:165) | HOLDS | `worker.py:165-166` (skips RUNNING and AWAITING_HUMAN) |
| pv27-adr:158 | ERROR retries are bounded | HOLDS | `application/verification.py:39` (`ERROR_ATTEMPTS = 2`), `:364-366` |
| pv27-adr:161 | confined checks are called directly through run_confined_check (worker.py:320) | HOLDS | `worker.py:320` |
| pv27-adr:161 | the CONFINED_VERIFIER guard keeps confined rows out of run_commands (evidence.py:136-137) | HOLDS (cite drift) | `evidence.py:136-137` |
| pv28-add:94 | evidence.commands at 29-50 (repository choice 36-39); project_root 51 | HOLDS (cite drift) | `evidence.py:29-48`, `:36-39`, `:51` |
| pv28-add:95 | changes_check at evidence.py:177 | HOLDS (cite drift) | `evidence.py:183` |
| pv28-add:96 | worker _HUMAN at 47; _workspace_of 192-210; _verify_task at 212 | HOLDS (cite drift) | `worker.py:47`; `_workspace_of` `:194-212`; `_verify_task` `:214` |
| pv28-add:99 | reviewer.py:93 is the acceptance loop (for c in t.acceptance) | HOLDS | `reviewer.py:93` |
| pv28-add:100 | application/verification.py generic_human at 212 and 227 | HOLDS | `application/verification.py:212`, `:227` |
| pv28-add:156 | review gate: reviewer.py:93 is the acceptance loop; _HUMAN = generic_human at worker.py:47 | HOLDS | `reviewer.py:93`; `worker.py:47` |
| pv28-add:157 | Verification accepts generic_human (entities.py:1419) | HOLDS (cite drift) | `entities.py:1422-1423` (the choices) |
| pv28-add:240 | evidence.commands read at the pin check the run uses (worker.py:227) | HOLDS (cite drift) | `worker.py:227` (`_workspace_of` at `:212` calls `evidence.commands`) |
| pv28-fields:19 | no per-task verification command; every task runs the latest inspected test and build commands | HOLDS | `evidence.py:29-48`; `worker.py:212`, `:416`, `:424` |
| pv28-fields:20 | acceptance check is automatic or human; no way for a task to name its gate or reviewer | HOLDS (cite drift) | `entities.py:832` (`CRITERION_CHECKS`); no gate or reviewer field on Task (`entities.py:1102-1187`) |
| pv28-fields:18 | no base on the task | HOLDS | `entities.py:1102-1187` has no base field |
| pv28-fields:18 | Verification.base_revision is a result written after the run | HOLDS | "the run" is the task's execution: the verification starts only after an ENDED_OK execution (`worker.py:144-148`, `archeus/core/application/verification.py:151-160`); `start` writes `base_revision` (`verification.py:217-221`); frozen at `entities.py:1427` |
| pv28-fields:22 | _run_and_record records the diff stat and test output (worker.py:362) | HOLDS (cite drift) | `worker.py:364-386`, `:366-367` (changes_check), `:371` (commands) |
| pv28-fields:24 | no per-task verification command and no review gate today | HOLDS | `evidence.py:29-48`; no per-task command or gate field in `entities.py` |
| pv28-fields:34 | _workspace_of returns the commands for a task check (worker.py:194) | HOLDS (cite drift) | `worker.py:194-212` (commands returned at `:212`) |
| pv28-fields:35 | the confined route is tried only on a guarded mission (worker.py:235) | HOLDS | `worker.py:235` |
| pv28-fields:36 | cmds = [] if guarded (worker.py:244) | HOLDS | `worker.py:244` |
| pv28-fields:37 | no check, revision, non-code task or command gives a human verdict (generic_human) | HOLDS (cite drift) | `worker.py:245-251` |
| pv28-fields:38 | _retry reads the commands again at retry time (worker.py:416, :424) | HOLDS | `worker.py:416`, `:424` |
| pv28-fields:39 | _confined_route declines when there is not exactly one command (worker.py:289) | HOLDS (cite drift) | `worker.py:291-292` |
| pv28-fields:42 | for a task-branch execution the base is the merge-base of the result head and the mission branch (or HEAD); otherwise None | HOLDS (cite drift) | `worker.py:208-211`, `:212` (base None unless `e.branch == V.task_branch(t)`) |
| pv28-fields:43 | merge-base call at worker.py:210-211; lines 208-209 are the mission-branch selection | HOLDS | `worker.py:208-209`, `:210-211` |
| pv28-fields:60 | _verify_task picks the verifier (worker.py:246); _HUMAN at worker.py:47 | HOLDS (cite drift) | `worker.py:47`; verifier chosen at `:247-252` |
| pv28-fields:90 | the confined route is tried only on a guarded mission (worker.py:235) and declines unless one command (_confined_route :289) | HOLDS (cite drift) | `worker.py:235`; `:291-292` |
| pv28-fields:90 | then the commands are withheld and a human verdict is given | HOLDS (cite drift) | `worker.py:244` (cmds = []), `:247-250` (generic_human start) |
| pv28-fields:90 | unguarded tasks never try the confined route and run every default command unconfined | HOLDS | `worker.py:235` (`if guarded else None`), `:244` |
| pv28-cards:53 | Verification holds base_revision and revision | HOLDS | `entities.py:1446` (`base_revision`); `revision` on the same class |
| pv28-cards:53 | Verification (base_revision included) is written after a run | HOLDS | "a run" is the task's execution: the row is inserted by `start` after the ENDED_OK execution (`archeus/core/application/verification.py:217-221`; `worker.py:144-148`) |
| pv28-cards:54 | evidence.commands returns the test and build commands of the latest completed inspection (evidence.py:29-50) | HOLDS (cite drift) | `evidence.py:29-48`; `entities.py:455` (`test_commands`) |
| pv28-cards:55 | Review is per mission, not per task (entities.py:1505) | HOLDS | `entities.py:1505`, `:1517` (mission_id); no task field on Review |
| pv28-cards:57 | note_integration_head records the mission branch head; a verification of another head is stale from then on | HOLDS | `application/verification.py:556-569`; `worker.py:542` (at_head filter) |
| seams:5 | entities.py:1343 is now Task.handoff_request | CONTRADICTED | `entities.py:1343` is `Session.handoff_request` (class `Session` 1305-1374; the same line at 51da536e); `Task` is 1102-1187 and has no such field; marker added |
| seams:5 | entities.py holds no verifier list at this base | CONTRADICTED | `archeus/core/domain/entities.py:1422-1423` (`Verification._CHOICES` verifier list); the same two lines at 51da536e; marker added |
| seams:5 | _HUMAN at worker.py:47, used at :246; _verify_task at worker.py:212 | HOLDS (cite drift) | `worker.py:47`; uses at `:247`, `:249`, `:251`; `_verify_task` at `:214` |
| seams:27 | the only base fields are on Verification (base_revision) | HOLDS (cite drift) | `entities.py:1446`; no base field on Task (`entities.py:1102-1187`) |
| seams:27 | base_revision is a result written after the run | HOLDS | "the run" is the task's execution: a VERIFYING task needs an ENDED_OK execution (`worker.py:144-148`, `application/verification.py:151-160`); `start` then writes base_revision (`verification.py:217-221`); frozen at `entities.py:1427` |
| seams:37 | Verification.base_revision stays the post-run record | HOLDS | same reading of "post-run" as seams:27: written at start, after the execution ends (`application/verification.py:217-221`); `record` (`verification.py:241-294`) writes checks and state only |
| seams:52 | the verifier is chosen in worker.py: _HUMAN at :47, _verify_task at :212 | HOLDS (cite drift) | `worker.py:47`, `:214` |
| seams:52 | the verifier choices are at entities.py:1343 | HOLDS (cite wrong) | the choices are at `entities.py:1422-1423`; `:1343` is `Task.handoff_request` |
| seams:96 | S16: verify_commands and review_gate are missing on Task | HOLDS | `git grep` for `review_gate` and `verify_commands` in archeus/: no hit |

## Counts

- Rows in the table: 144 (one row per checked claim; a sentence with two claims has two rows).
- HOLDS: 137 (of which 32 "cite drift" and 3 "cite wrong"; the behaviour holds in each).
- CONTRADICTED: 2, both in `seams` line 5. The stated behaviour is not what the code does:
  1. `seams:5`: "`entities.py` holds no verifier list at this base". The list is at `entities.py:1422-1423`, and it was there at the note's own base `51da536e`.
  2. `seams:5`: "`entities.py:1343` is now the `Task.handoff_request` field". Line 1343 is `Session.handoff_request` (class `Session`, 1305-1374), at cc0e1c11 and at 51da536e; `Task` is 1102-1187.
  STALE markers added: `seams` line 5 (2 markers, one per claim). Nothing else changed in the notes.
- UNCLEAR: 5. `pv25:66` (hand-off checkpoint not traced); `pv25:67` (the literal "git grep found nothing" depends on scope: whole-repo hits are in research notes); `pv26:50b` (request_changes called the user's override, but the model path also calls it); `pv26:78` (no exhaustive search for a review cost figure); `pv24-pv26:56` (coordinator rubric lives outside git).
- Four rows were first CONTRADICTED and then reversed: the sentences "base_revision is a result written after the run" (`seams:27`, `seams:37`, `pv28-fields:18`) and "is written after a run" (`pv28-cards:53`). Those notes use "the run" for the task's execution, and base_revision is written after that execution ends (`worker.py:144-148`, `application/verification.py:151-160`, `217-221`). The check-run reading was wrong; their markers were removed.

## Deviations from the brief

- The brief's term list (`report`, `acceptance`) matches many notes through prose that has nothing to do with verification (probe acceptance rows, dated reports). The scope was narrowed to sentences that describe verification or review code. The sentences dropped that way are listed under "not checked".
- The notes cite line numbers from older bases with "was" values; their cites are mostly drifted now. Cite drift is recorded as HOLDS (cite drift) or HOLDS (cite wrong) and is not a CONTRADICTED verdict unless the behaviour itself is wrong.
- The first draft marked base_revision timing as CONTRADICTED in four rows, reading "the run" as the verifier's check run. Reviewed and reversed (see Counts): the reversal removed those markers. Only the two `seams:5` claims remain marked.
- `pv24-claim:19` was first judged against `verification/worker.py`; the sweep it cites is `archeus/core/automation/worker.py:74-75`. Re-checked there; HOLDS.
- `pv25:65` and `pv25:67` were first judged with a grep that filtered out `test_result` lines; re-run without the filter (`pv25:65` HOLDS; `pv25:67` UNCLEAR).
- `pv24-pv26:84` first cited a grep that was not run. Re-cited to the full read of the verification files.
- Task's range was first given as 1102-1418 (Task runs 1102-1187; the Execution class starts at 1188). Corrected in every row.
- The cite checker was not run. Line numbers were checked by reading the code, not by the checker script.
- The worktree was created at `cc0e1c11` as asked; the check at HEAD returned `cc0e1c11`.

## What was not checked

- Proposals, options, recommendations, risk lists framed as future work, owner questions and "must not change" lists in every in-scope note (pv25 sections 3, 5 and 6 except the cited state facts; pv26 sections 3 and 4; pv28-fields and pv28-cards proposal sections; pv28-add sections 4 to 7; pv27-adr decisions; pv24-claim sections 2 to 4; pv24-pv26 section 3; seams sections 2 to 4 and the test sketch; pv14 telemetry-review design).
- Dispatch and base checks outside the verification path: `dispatch_task` (`work.py:328`), `check_dispatch`, the stale-base refusal, and `Task.from_dict` unknown-key filtering (pv28-fields:24 for the dispatch half, :86, :108; pv28-add sections 2-3 and 6). These are dispatch or Task-field claims, not verification or review code.
- Attention rows other than the ones named (pv23-adr:119, :142; pv15:44): `attention.py` was not read beyond lines 19 and 70-95.
- `claude_sessions/review.py` (pv9:72-74: P2-P4), the V1 review path outside `archeus/core/verification/`.
- Hand-off checkpoint content (`executions.py:891`) and `ExecutionManager` internals beyond the cited lines.
- `docs/architecture/p13-design-gate.md:174`, `docs/architecture/pv20-execution-isolation-design.md:581`, `docs/architecture/decisions/ADR-*.md` cites: doc lines not opened; claims that rely on them are judged on the code only.
- The pv28-add:8 dated check ("no claim in sections 3 to 5 is false", at c74e7cd3): not re-verified beyond the rows above.
- The cost-figure absence (pv26:78) was not searched exhaustively (UNCLEAR).
- The coordinator files outside git (`.collab/`, builder report files): not read.
- Tests: not read or run, per brief.
- Notes the earlier audits already verdicted (listed in Method item 2).
- The `pv24-claim:171` marker written by another card (STALE at b07c4011) was left as found.

## Denials

- One tool call was blocked by the built-in safety check (not by the user): a shell command that compared the `seams` note diffs using two temp files, with a `rm` of `/d/tmp_removed.txt` (the D: drive root). It did not run, and no temp files were created by it. It was not retried or rephrased. The same comparison was redone with read-only `git diff -U0` output, which showed only the intended single-line edits.
