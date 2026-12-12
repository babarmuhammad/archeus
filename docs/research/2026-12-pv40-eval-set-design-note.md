# PV-40 design note: orchestration eval set

Date: 2026-12-12. Status: DESIGN (read-only, no code changed, no tests run, no commit). Staging HEAD read: e52a4b2c6. Row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:523` (PV-40, class "process, tests", version V1.x, status parked). Source of the row: `docs/research/2026-12-agent-practice-scan-r1.md:104` (item 10, from the Anthropic "Demystifying evals" note, dated 9 Jan 2026, read via the scan, not re-fetched here).

Every `file:line` below was opened at e52a4b2c6 unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

Estimate before work (given before reading): low 1.5 h / likely 2.5 h / high 4 h. Active time at the end (self-estimate, not measured): about 0.5 h.

## Owner decisions

None recorded for PV-40. `grep -n "PV-40" D:/Archeus/.collab/runs/owner-answers-r60.md` returns nothing. `owner-questions-r55.md` has no eval question. The only related owner word is the row itself (scan item 10, "Why: Anthropic evals"). The questions in section 6 are therefore open.

## 0. Restated goal (own words)

Archeus has many checks, but no set of whole-run cases that asks "did the orchestrator end in the right state?" across a mission, a task, a verification and a hand-back. The goal of PV-40 is a small, fixed set of 20 to 50 orchestration cases, taken from real failures (a false "done", a stale triage, a duplicate report), each graded on the stored outcome (mission state, task state, verification verdict, rows in the database) and not on the agent's own claim. The set has to run when the harness or the model changes, and it has to fail on a known false-done case. The stability measure is pass^k (the case passes in all k trials), not pass@k.

## 1. What exists today

### 1a. A precedent: the memory eval (T-1070)

- `tests/v1/unit/test_memory_eval.py:1-43` is a fixed-case eval already in the tree. Its header states the metric in words ("retrieval recall@k ... NOT end-to-end QA"), forbids a headline number (`BANNED`, line 53, and the table in `format_table`, line 349), and prints a table with `-s` only.
- Cases live in a JSON fixture: `tests/v1/fixtures/memory_eval/cases.json` (read through `CASES_PATH`, line 45, and `CASES = DOC['cases']`, line 48). The fixture is checked for shape in `test_the_fixture_is_well_formed` (line 237), and one parametrised test per case runs the whole path (`test_memory_case`, line 260). `collect_results` (line 330) gathers the rows for the table.
- The harness seeds real application commands (`K.supersede`, `K.record_knowledge_pass`, line 1-43 header) and reads with the real context engine, so it is a whole-path check in the Core, with no model call.
- `tests/test_recall_eval.py` (176 lines) is a second eval in the repo, a retrieval check. Not read in full.

So the repo already has the three parts PV-40 needs: a JSON case file, a shape test, and a one-test-per-case runner that goes through Core. What it lacks is any case about missions, tasks, verification or hand-backs.

### 1b. The fake harness (the scripted agent)

- `archeus/harnesses/fake.py:42` `class FakeHarness`: a real subprocess adapter. `start` (line 90) reads the scenario from `task_contract['fake_scenario']` (line 92). `collect_result` (line 178) builds the result the manager stores.
- `archeus/harnesses/fake_agent.py:1-20` is the scenario runner, stdlib only. Step format: `{"emit": {...}}` writes one JSON line (tool calls, usage, assistant text with `DECISION:` lines, limit errors), `{"sleep": s}` waits, `{"exit": n}` exits. It also calls `ARCHEUS_HOOK_CMD` before tool calls, so a hook deny can be scripted.
- `archeus/core/execution/manager.py:443` puts `fake_scenario` into the spec, from `self.scenarios.get(t.key, _DEFAULT)`. So a case can pick a scenario per task key with no change to Core.
- `FakeCaller` (`archeus/harnesses/fake.py:212`, constructor at 224) answers Archeus's own model calls from a script per purpose. Its `replies` queue repeats the last reply.
- Existing whole-path use: `tests/v1/contract/test_adapter_contract.py:27` (scenario steps passed as `task_contract`), `:51` and `:59` (`FakeHarness()`). `tests/v1/e2e/test_spa_*.py` also construct `FakeHarness`.

Consequence for pass^k (see section 2): the fake harness and `FakeCaller` are scripted. The same case gives the same result on every run unless the case itself varies between trials. So pass^k is not informative on the fake tier (INFERRED from the scripted design; the docstrings at `fake.py:1-20` and `fake.py:212-222` say so). Stability needs a live model run, which costs money and is owner-run.

### 1c. What grades an outcome today

- `archeus/core/application/verification.py:56-68` `verdict_of(checks)`: FAILED if any check failed, ERROR if any errored or no command check ran, else PASSED. This is the rule a false-done case would break if it were mutated.
- `archeus/core/verification/evidence.py:133` `run_commands` runs the verification commands. `:293` `weakening(diff)` finds removed or skipped tests in the diff, as findings. `:340` `weakening_check` is advisory and always `pass` (its docstring says it never decides the verdict).
- `archeus/core/verification/reviewer.py:66` `check(parsed)` is the one reviewer rule. `reviewer.py:103-107` quotes the agent's summary as "CLAIM by the agent", so the reviewer sees the claim too.

So the grader for "outcome, not claim" is the verdict and the stored rows, which exist. Nothing combines them across a whole mission in one place.

### 1d. The mutation runner

- `tools/mutate_p11.py:44` `MUTATIONS = [...]` is the list of `(id, description, [(file, old, new)])` mutants. `tree_lock` (line 367) and `restore` (line 421) make the edit safe. `_drop_pyc` (line 312) removes stale bytecode.
- `tools/mutate_planted.py:1-25` is an example of a suite built on the same runner (it imports `mutate_p11`).
- `tests/v1/unit/test_mutation_suites_parse.py:1-12` checks that every mutant parses once applied. A new mutation suite must pass it (owner rule for product code changes).

So the way to prove "a known false-done case fails the set" is a mutant of `verdict_of` or of the hand-back path, run through the same runner. That is the row's own criterion turned into a test.

### 1e. Sample floors and tools

- `tools/v2_research/a0a_bench.py:29` `FLOOR_CLIP_RUNS` holds sample floors per percentile, a pattern to copy for "minimum cases before a number is shown". (Only the floor pattern is reused, not the benchmark.)
- `tools/v2_research/` and `tests/v2_research/` hold V2 research harnesses. They are not orchestration evals.

### 1f. Real failures to draw from

- `git log -i --grep` for "false done", "falsely", "claimed done", "marked done", "stale triage", "duplicate report" returned three commits, none of them a false-done case (`29eda1aaf` T-106, `eb0106405` P19.5 R11, `7964ee92a` Release 1.8.0). So there is no curated list of real false-done cases in the commit subjects.
- `.collab/runs/known-failures-base-r60.md` (88 lines) and the triage files `.collab/runs/*-triage-*.md` are the likelier source. Not read in full here; the grep for "done" in known-failures found no false-done wording.
- NOT-PROVEN: that 20 real cases exist in the repo's records. The row says "from real failures"; finding them is card EQ-1's first step, with an owner check.

## 2. Options with recommendation

| Option | What it is | For | Against |
|---|---|---|---|
| A. Fixture file plus runner in Core (recommended) | `tests/v1/fixtures/orchestration_eval/cases.json`, one parametrised test per case, graded from stored rows, deterministic fake tier in CI | Mirrors the memory eval (1a), reuses FakeHarness and FakeCaller, cheap and repeatable | Fake tier cannot show stability (pass^k) |
| B. Live-model runner in tools | Same cases, run against the claude_code adapter by the owner, pass^k over k trials, cost capped | The only tier where pass^k means something | Needs the owner's account and money; not in CI |
| C. Prose checklist | A doc listing the cases, graded by hand | Zero code | Not run, so it cannot fail; the row's criterion cannot be met |

Recommendation: A now, with B as a separate owner-run tier added later (EQ-6). Pass^k is reported on tier B only; tier A reports pass with k=1 and says so in its header, as the memory eval does with its metric line.

Ceiling of option A (ponytail): the fake tier proves the grader and the wiring, not model behaviour. Add the live tier when a harness or model change must be checked.

## 3. Thin end-to-end cards

Each card is one slice with one whole-path red test. Prefix EQ (no other note uses it). Versions: V1.x, as the row says. Sizes S, M or L.

| # | Card | Size | Files touched | Red test (whole path) | Depends on |
|---|---|---|---|---|---|
| EQ-1 | Case file and shape test: 5 seed cases (the first real false-done found by the EQ-1 search, plus one stale triage and one duplicate report, each from a record the owner confirms), fixture shape checked like `test_the_fixture_is_well_formed` | S | `tests/v1/fixtures/orchestration_eval/cases.json` (new), `tests/v1/unit/test_orchestration_eval.py` (new) | Fixture loads; a case with no outcome grader is refused by the shape test (red now: no fixture exists) | none (needs owner check of the seed cases) |
| EQ-2 | Runner: each case runs through Core with FakeHarness (`fake_scenario` per task key) and FakeCaller; grade reads the stored mission state, task state, verification verdict and rows, never the agent text | M | `tools/orchestration_eval.py` (new), `tests/v1/unit/test_orchestration_eval.py` | Seed false-done case: the fake agent emits `DECISION: done` while its verification command exits non-zero; the stored verdict is FAILED and the mission is not accepted. Red now: no runner exists | EQ-1 |
| EQ-3 | pass^k option: `--k n` runs each case k times, passes only if all k pass; output header says tier A is k=1 | S | `tools/orchestration_eval.py`, its test | A case whose scenario differs on trial 2 gives pass@3 = pass but pass^3 = fail; red now: no `--k` | EQ-2 |
| EQ-4 | Mutation gate: a mutant of `verdict_of` (FAILED turned into PASSED) and one of the hand-back path must make EQ-2 fail; the suite reuses `tools/mutate_p11.py` | S | `tools/mutate_orchestration_eval.py` (new), `tests/v1/unit/test_mutation_suites_parse.py` (add the suite) | Running the suite kills both mutants; with the set empty, it reports survivors. Red now: no suite | EQ-2 |
| EQ-5 | Set size and floor: the set must hold at least 20 cases before a pass count is printed as a rate; below that it prints the count only (floor pattern from `tools/v2_research/a0a_bench.py:29`) | S | `tools/orchestration_eval.py`, its test | A 12-case set prints counts and no rate; red now: no floor | EQ-2 |
| EQ-6 | Live tier (owner-run only): same cases against the claude_code adapter, pass^k, cost cap per run, not in CI; runs when the harness or model version changes | M | `tools/orchestration_eval.py` (live flag), `docs/research/` result note | Owner-run only; the test is a dry-run check that the live flag refuses to start without an owner-given cost cap. Red now: no flag. Not run without the owner | EQ-3, owner answer Q-EQ-b |
| EQ-7 | Grow the set to 20 cases from records the owner confirms (sources: known-failures, triage files, git history) | M | the cases file | The set reaches 20 entries and each one has a named source record; red now: 5 entries | EQ-1, owner answer Q-EQ-c |

Order: EQ-1, EQ-2, then EQ-3, EQ-4 and EQ-5 in parallel. EQ-7 can run any time after EQ-1. EQ-6 waits for the owner.

Estimate per card (hours, low / likely / high): EQ-1 1 / 1.5 / 2; EQ-2 3 / 4.5 / 7; EQ-3 0.5 / 1 / 1.5; EQ-4 1.5 / 2.5 / 4; EQ-5 0.5 / 0.75 / 1; EQ-6 2 / 3 / 5 (plus owner run time); EQ-7 2 / 3 / 5. Total without EQ-6 and EQ-7: 6.5 / 10.25 / 15.5 h.

Each card's whole-path test runs the real Core commands (as `test_memory_eval.py` does), so none of the cards stops at a unit check.

## 4. Failure modes this design has to avoid

- A case graded on the agent's text ("DECISION: done") would pass a false done. Every grader reads a stored row (EQ-2).
- A scripted fake tier that claims stability. Its output header says k=1 (EQ-3, EQ-5).
- A set that fails silently when the fixture is empty. EQ-4 requires survivors to be reported.
- Cost creep in the live tier. Owner-run only, with a cap (EQ-6).

## 5. What the row's criterion needs

"The set exists and runs; a known false-done case fails it." This note reads that as: EQ-2 plus EQ-4 together. EQ-2 shows the grader catches a false done in the current code path; EQ-4 shows a mutant that would produce one is killed. If the current code already catches the seed false done, EQ-2's red test passes at once. That is a finding to record, not a failure, and the mutant in EQ-4 then carries the proof. NOT-PROVEN: whether the current code catches the seed case; EQ-2 settles it by running.

## 6. Owner questions (with recommendations)

Parked, not asked this session (the owner is away). Each has options and the recommendation first.

- **Q-EQ-a: where the case file lives.** Options: (1) `tests/v1/fixtures/orchestration_eval/cases.json`, next to the memory eval (Recommended); (2) `.collab/runs/` as a list the owner edits. Recommendation: (1), so CI runs it.
- **Q-EQ-b: when the live tier runs.** Options: (1) owner-run only, on a harness or model version change, with a cost cap per run (Recommended); (2) scheduled nightly; (3) never. Recommendation: (1), because pass^k needs real model runs and each run costs money.
- **Q-EQ-c: which real failures seed the set.** Options: (1) the owner confirms the 5 seed cases from the records the card EQ-1 finds (Recommended); (2) Core-only synthetic cases. Recommendation: (1), because the row says "from real failures" and synthetic cases do not test the real gap.
- **Q-EQ-d: does a failing case block a merge.** Options: (1) only the known false-done case blocks; the others report (Recommended); (2) every failing case blocks; (3) nothing blocks, report only. Recommendation: (1), so the set can grow without freezing merges.

## 7. Not checked

- No test was run, no mutation run, no code changed. The fake harness, FakeCaller and `verdict_of` were read, not executed. Timing of a whole-path case on this PC was not measured (the heavy-process rule applies before any run).
- `tests/test_recall_eval.py` and `.collab/runs/known-failures-base-r60.md` were not read in full. The triage files were not read.
- The claim that pass^k is uninformative on the fake tier is read from the scripted design (`fake.py:1-20`, `fake.py:212-222`), not measured with two runs.
- The Anthropic eval guidance was taken from the scan note (`docs/research/2026-12-agent-practice-scan-r1.md:69` and `:104`), not re-fetched. No network request was made for this note.
- The live tier's cost per run is not estimated; it needs the owner's account and a measured run.
- The V2 doc was read only at rows PV-9, PV-25, PV-26, PV-34, PV-35, PV-40 and PV-41 (lines 492, 508, 509, 517, 518, 523, 524); the rest was not read.
- Whether 20 real failures exist in the records was not proven (section 1f).
