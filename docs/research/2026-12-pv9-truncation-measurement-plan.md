# PV-9 truncation measurement plan (V2 code path)

Staging HEAD read: 012efa3fd. Date: 2026-12-12. Status: PLAN (read-only; no code changed, no tests run, no git write, no network, no pytest).
Row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:492` (PV-9). Acceptance: "a truncation measurement report per execution: bytes kept and dropped and answer quality, not bytes alone (reel check item 8)".
Dependents: PV-41 (`docs/research/2026-12-pv41-tool-output-design-note.md`, its TQ-1 waits on these numbers). Owner answers: Q175 (`D:/Archeus/.collab/runs/owner-answers-r60.md:105`): the context-size warning threshold comes from PV-9 measurements (size and answer quality per execution). Q60 (owner questions r55, `:1189`) still owns the thresholds.

Earlier note: `docs/research/2026-12-pv9-truncation-sites-note.md` inventories the legacy `claude_sessions/` cut sites (R1-R5, D1-D4, C1-C6, P1-P21, H1-H6, S1-S5). This note covers the V2 path (`archeus/core`, `archeus/harnesses`) that the row's measurement is about. Its cites were not re-verified here.

Every `file:line` below was opened at 012efa3fd. The PV-41 note cites cad9e48c3; line numbers may differ from that note.

---

## 0. Restated goal

Measure, per execution, how much context text Archeus cut before it reached the model, how much it kept, and whether the answer was good. The answer-quality part must not need a model. Bytes alone do not count. Only after these numbers exist is a summary (OpenViking-style, XR-5) or a context-size warning threshold (Q175) worth building. Nothing here changes behaviour.

## 1. What is cut today (V2 path)

| # | Place (file:line at 012efa3fd) | Limit (unit) | What is kept | Record it leaves |
|---|---|---|---|---|
| T1 | `archeus/core/context/assemble.py:388-446` `select`: each level cut to its quota | `limit_tokens` (default 12000, `archeus/core/context/levels.py:21`, max 1 000 000 `:24`), split by `SHARES` L0 0.40 / L1 0.30 / L2 0.15 / L3 0.10 / L4 0.05 (`levels.py:13`); unused quota carries to the next level | whole candidates in sort order while they fit | Stored in the package: `excluded` entries with reason `over the <level> budget: needs N tokens, M left` (`assemble.py:431-436`), and `budget.levels` used/limit. This is a durable record. |
| T2 | `archeus/core/context/assemble.py:518-556` `memory_text`: the rendered memory block trimmed to the package budget `limit` (taken from the package `budget.limit_tokens`) | tokens = `len // 4` (`claude_sessions/lexical.py:16-17`, imported at `assemble.py:33`); whole lines from the top | header and whole item lines while `max(1, size // 4) <= limit` (`:541-549`) | Only `log.info` at `assemble.py:553-555` with the dropped item ids (the commit that added it: 6de5da0ba). The log line is not stored on the execution. The kept text is in `prompt.txt` (section 1, store table). The dropped count and the bytes cut are NOT recorded. |
| T3 | `archeus/core/context/assemble.py:407-408` reason string: `matched[:8]` terms | 8 items | first 8 matched words | none (reason text only) |
| T4 | `archeus/core/execution/manager.py:420-425` where `memory_text` joins the prompt (`prompt += '\n%s\n' % memory`) | none beyond T2 | the full prompt | written whole to `<run>/exec/<id>/prompt.txt` (`archeus/infra/paths.py:366`, written at `archeus/harnesses/base.py:422`). The file keeps what was sent. |
| T5 | `archeus/harnesses/claude_code/adapter.py:127` hand-back summary: `text[:2000]` (chars, head) | 2000 chars | first 2000 chars of the final `result` text | none: no marker, no original length. The cut value is stored as `Execution.summary` via `manager.py:1126` (`summary=result.reported_summary`) and `record_end` (`archeus/core/application/executions.py:604-608`). The entity limit is 10 000 chars (`archeus/core/domain/entities.py:1199`). So the 2000 cut is silent and happens before storage. |
| T6 | `archeus/harnesses/claude_code/adapter.py:115-117` tool results: `tool_result` keeps only `is_error` and `tool_use_id` | output text is never read into the event | nothing of the output text | the raw line stays in `stream.jsonl` (section 1, store table) but the normalised event does not carry it |
| T7 | `archeus/harnesses/base.py:666` `MAX_LINE = 8 << 20`: a longer stream line becomes one stderr event naming its head (`base.py:792`) | 8 MiB per line | the head of the line, in an event text | a marker event `[line over N bytes dropped]` in the event stream (`base.py:792`) |
| T8 | `archeus/harnesses/base.py:670` `READ_BUDGET = 256 << 10`: bytes per tailing tick | 256 KiB per tick | the next window; it reads on (`executions`/`output.py` loop) | none; a tick is a read, not a cut |
| T9 | `archeus/core/execution/output.py:20-22` `MAX_EVENTS = 1000`, `MAX_BYTES = 4 MiB`; `truncated` flag in the answer | 1000 events, 4 MiB | newest events | `truncated: true` in the client answer only (`output.py:76`); nothing stored |
| T10 | `archeus/core/application/executions.py:65` `EVENT_LINES, EVENT_BYTES, LINE_CAP = 20, 2048, 200`; `record_progress` at `:457` keeps the newest 20 lines, 2048 bytes, each line cut to 200 chars with `cut_safe` (`:486-494`) | 20 lines, 2048 bytes, 200 chars per line | newest lines of the stream batch | stored in the `execution.progress` event payload as `last` (`:500-501`), with `events` (count) and `offset`. Lines beyond the cap are dropped without a count. |
| T11 | `archeus/core/domain/entities.py:1199` Execution `summary` `_MAX_LEN` 10 000 | 10 000 chars | the whole summary when it fits | write refused above the limit (`entities.py:177-180`); the 2000 cut at T5 comes first |

Not cut (for completeness): the context package items (references, not copies, `entities.py:1627-1628`); the stream file itself (`stream.jsonl` holds the raw stdout/stderr lines, `archeus/infra/paths.py:367`; no removal of it was found by grep in `archeus/infra/paths.py` and `archeus/harnesses/base.py`, but the boot sweep and retention were NOT-PROVEN, see section 8).

### What is stored per execution today (what a measurement can read afterwards)

| Store | Where | What it holds for a measurement | Gap |
|---|---|---|---|
| Execution row | `entities.py:1196-1230` (`attempt` `:1215`, `exit_reason` `:1226`, `summary` `:1228`, `usage`, `pressure`, `context` basis via `record_progress` `executions.py:457-502`) | attempts, exit reason, final summary (cut at T5), usage, context basis (`context` with `used_tokens`, `window`) | no field says what the prompt cut was |
| Event log | `_event` (`executions.py:76-79`): `execution.started`, `.progress` (with `events`, `last`, `usage`), `.ended`, `.halted`, `.hook` | per-tick progress with the newest 20 lines (T10), usage, and the end | the progress `last` lines are capped (T10); no per-tool event |
| Context package | `ContextPackage` row, `entities.py:1624` (immutable) | items with `tokens`, `budget.levels`, `excluded` with reasons (T1) | the package does not say which items memory_text dropped (T2) |
| Prompt file | `<run>/exec/<id>/prompt.txt` (`paths.py:366`) | the exact prompt, so the memory block and what was cut from it can be compared with the package | only on disk while the execution directory exists (retention NOT-PROVEN) |
| Stream file | `<run>/exec/<id>/stream.jsonl` (`paths.py:367`) | every raw stdout/stderr line, including tool results with full output (T6 drops them only in the normalised event) | same retention question; the file can be large (no byte cap on the file itself, only on reads) |
| Verification | `Verification` rows, `entities.py:1429` (state, `errors`, `criteria`, `execution_id`) | the answer-quality signal (verified or not), per execution | a verification may not exist for every task (NOT-PROVEN for the share of tasks with one) |
| Task | `Task` row `entities.py:1110` (state, `failure_class`) | replans, end state | none read yet |

## 2. What a measurement needs that is not recorded today

The gap is T2 and T5/T6: the tool results and the memory trim leave no per-execution count of bytes cut.

Smallest addition: one field in the `execution.started` payload (written in the same transaction as the start), named `context_cut`:

```
{"package_id": "...", "limit_tokens": N, "bytes_in": B0, "bytes_kept": B1,
 "dropped_items": ["knowledge_item:...", ...], "summary_bytes": S0, "summary_kept": S1}
```

- `bytes_in` and `bytes_kept` are the memory block before and after T2 (both `len(text.encode())`).
- `dropped_items` is the list T2 already computes (`assemble.py:552`), moved from the log into the record.
- `summary_bytes` and `summary_kept` come from T5 (`adapter.py:127`): the original length and 2000 (or less). This is the one line in the adapter that needs a second value.

No new store, no new table. One payload field plus the adapter's length value. Behaviour unchanged. Without it, the measurement can rebuild `bytes_in` and `bytes_kept` offline from the package and `prompt.txt` (NOT-PROVEN that the package items match what memory_text rendered at run time; the package is immutable, so it should, but this was not tested). It cannot rebuild the dropped T5 length, because that text was never stored.

Tool output (T6): not recorded at all in the normalised event. The stream file has it, so a measurement can read it offline (raw JSON lines, `tool_result` blocks), but only while the file exists. No change is needed for the first measurement; PV-41's TQ-1 is the card that decides whether to store tool output sizes.

## 3. Measurement plan

Data: a copy of the database file (not the live one), and the execution directories under the run folder, read by a read-only script.

Script (proposed path, not created here): `tools/pv9_truncation_report.py`. Reads: `Execution`, `execution.started` and `execution.progress` events, `ContextPackage` rows (by `package_id`), `prompt.txt`, and `stream.jsonl` for tool-result sizes. Writes one JSON line per execution to a file the user names (outside the repo). Opens the database read-only (a copy).

Per-execution report fields:

| Field | Source |
|---|---|
| `execution_id`, `task_id`, `attempt`, `harness_id`, `model` | Execution row |
| `memory_bytes_in`, `memory_bytes_kept`, `memory_items_dropped` | `context_cut` (section 2) or offline rebuild |
| `summary_bytes`, `summary_kept` | `context_cut` or stream `result` line |
| `tool_result_bytes_total`, `tool_results_over_1k` | stream file, `tool_result` blocks (offline only) |
| `package_excluded_over_budget` | package `excluded` with reason `over the ... budget` |
| `quality.verification_state`, `quality.verification_errors` | Verification rows for the execution |
| `quality.task_end_state`, `quality.replans`, `quality.retries` | Task row (`max_replans` `entities.py:892`), `attempt` count |
| `quality.exit_reason`, `quality.handoff` | Execution row |

Answer-quality signal without a model: `quality_pass` = verification state is the passing state (name read from the Verification state machine, not yet checked) AND the task did not end in a failure class. Secondary: replans and retries. No LLM judge.

Analysis: per execution, `cut = memory_items_dropped > 0 or summary_bytes > summary_kept`. Report: share of executions with a cut; bytes dropped (median and high percentile); pass rate with cut vs without; replans and retries with cut vs without. Report the counts, never only a rate.

Thresholds: none set here. Q60 owns them; Q175 says the warning threshold comes from these numbers.

## 4. How many executions before the numbers mean anything

- Descriptive (share of cut, median bytes dropped): 30 executions with a verification row, to see that the fields fill. Below that, report counts only.
- Comparison (pass rate with cut vs without): formula estimate, not run. For a pass rate of 20 % without a cut and 35 % with a cut (a 15-point gap), a two-proportion test at 5 % two-sided, 80 % power gives about 140 executions per arm (about 280 total). A smaller gap needs more. The formula is the standard one; the numbers are an estimate, not measured.
- The cut arm must exist: if fewer than about 30 executions in a window had a cut, the comparison is NOT-PROVEN for that window and the report says so.
- Fill of verification rows is unknown (NOT-PROVEN); if only a fraction of executions have one, the sample is that fraction.

## 5. Cards (thin end-to-end slices, prefix KQ)

Each card has one whole-path red test. Nothing starts before owner answers Q-KQ-a and Q-KQ-b (section 6), except KQ-4 which is read-only research.

| Card | Files | Whole-path red test | Size | Depends on |
|---|---|---|---|---|
| KQ-1 Record memory trim facts on `execution.started` | `archeus/core/context/assemble.py` (`memory_text` `:518-556`), `archeus/core/execution/manager.py` (`:420-425`, start payload), `archeus/core/application/executions.py` (`execution.started` payload) | Create a package whose memory block is over its limit with three confirmed items; start an execution with a fake harness; read its `execution.started` event; assert `dropped_items` has the expected ids and `bytes_kept < bytes_in`. Fails today (the event has no field). | S | Q-KQ-a answer |
| KQ-2 Record the hand-back summary length | `archeus/harnesses/claude_code/adapter.py:127` (`text[:2000]`), `archeus/core/execution/manager.py:1126` | Feed a fake `result` line with a 5000-char text through the adapter and manager; the stored `context_cut.summary_bytes` is 5000 and `summary_kept` is 2000. Fails today. | S | KQ-1 |
| KQ-3 Read-only report script over a database copy | `tools/pv9_truncation_report.py` (new), test under `tests/v1/unit/` | Copy a fixture database with two executions (one cut, one not) and their `prompt.txt`; run the script; the output has two lines with the section-3 fields; the database file's checksum is unchanged. | M | KQ-1, KQ-2 |
| KQ-4 Probe: stream file retention and verification fill | read-only: `archeus/infra/paths.py`, the boot sweep, `archeus/core/execution/manager.py`; a count over the run folder if the owner allows | A grep-and-count note: which code deletes `exec/<id>/` and when; how many executions in the run folder have a `stream.jsonl` and a `Verification` row. Recorded as PINNED or NOT-PROVEN. No test. | S (research) | none |
| KQ-5 Analysis of the report (counts, pass rate with and without a cut) | `tools/pv9_truncation_report.py` (add a `--summary` mode) or a separate small script | Given a fixture report with known counts, the summary prints the same counts and a `NOT-PROVEN` line when a cut arm has fewer than 30 executions. | S | KQ-3, enough data (section 4) |

Order: KQ-4 first (no code, answers two NOT-PROVEN points). Then KQ-1 and KQ-2 after Q-KQ-a. KQ-3 after both. KQ-5 only when the data exists.

## 6. Owner questions (parked, options and recommendation first; owner is away)

- **Q-KQ-a (where the cut facts are recorded).**
  1. Add the `context_cut` field to the `execution.started` event (Recommended): one payload field, no new store, makes the measurement exact from the first run.
  2. Offline only: rebuild cut facts from `prompt.txt` and the package; no code change, but T5 lengths cannot be rebuilt and the rebuild is NOT-PROVEN.
  3. Wait for PV-9 data first (Q175 order): nothing now, and the numbers start later.
- **Q-KQ-b (the answer-quality signal).**
  1. Verification state plus task end state plus replans and retries (Recommended): no model, uses stored rows; it covers only executions that have a verification row (fill unknown, see KQ-4).
  2. A human rating per execution: best signal, costs owner time on every run.
  3. A model judge: rejected by the owner's "no model" wording in the row's acceptance, unless you change that.
- **Q-KQ-c (sample before a number is quoted).**
  1. Descriptive counts from 30 executions, comparison only from about 140 per arm (Recommended): matches the formula estimate in section 4.
  2. Quote comparisons from 30 per arm: smaller sample, wider uncertainty; not recommended.

## 7. Estimate (before starting)

Low 2 h / likely 3.5 h / high 6 h, for this note (the read and the write). Build of KQ-1 to KQ-5: not estimated here (no code written).

## 8. Not checked

- No tests, no pytest, no database read, no script run, no network, no git write. This is a read of code and docs.
- The stream file retention (whether anything deletes `exec/<id>/` or `stream.jsonl`, and when): NOT-PROVEN; grep only in `archeus/infra/paths.py` and `archeus/harnesses/base.py`.
- Whether a `Verification` row exists for every task, and the name of its passing state: NOT-PROVEN (the state machine was not read).
- Whether memory_text's rendered items match the package items at run time: NOT-PROVEN (package is immutable; not tested).
- The legacy `claude_sessions/` cut sites: listed in the earlier note, not re-checked here.
- The formula estimate in section 4 was not run; it is a standard two-proportion sample-size calculation done by hand.
- The 2000-char cut's effect on answer quality: not measured.
- `archeus/core/context/levels.py` and `claude_sessions/lexical.py` were read only at the lines cited; the rest of the modules were not read.
- The PV-41 note cites cad9e48c3; this note uses 012efa3fd. Whether the cited line numbers in PV-41 moved was not compared.

## KQ-4 findings (2026-12-12)

Read-only: grep and reads at the staging tree of this note (`D:\archeus-worktrees\_scratch\m850`), paths repo-relative. No tests, no database, no Archeus home opened, no git write, no network.

Estimate before start: low 1.0 h / likely 2.0 h / high 3.5 h. Active: about 0.8 h.

### 1. Stream retention

Answer: kept indefinitely by code. Nothing in `archeus/` deletes `exec/<id>/stream.jsonl` or the `exec/<id>/` directory. PINNED for `archeus/` and `claude_sessions/diskgc.py`; NOT-PROVEN for manual or out-of-repo deletion.

Evidence:
- Written: `archeus/infra/paths.py:367` defines `stream`; `archeus/harnesses/base.py:425` opens it with `'ab'` at spawn (append only). Read by `archeus/harnesses/claude_code/adapter.py:299` and `archeus/harnesses/fake.py:156`.
- Removals inside the exec area, and what they remove: `base.py:412-416` removes `ended` and `halted.json` at spawn; `base.py:627-643` `drop_mcp_config` removes the MCP config file; `base.py:646` `sweep_mcp_configs`, called at boot from `archeus/core/execution/manager.py:1302`, removes only MCP configs. None touches `stream.jsonl`.
- Directory removal: over `archeus/`, `rmtree`, `rmdir`, `removedirs` and `shutil` hits are: `archeus/core/pv20.py:96` (`_remove_empty`, no call site in the repo) and `archeus/core/application/executions.py:1118` (a text classifier for shell commands, not a deleter).
- Event pruning: `archeus/infra/eventlog/retention.py:23` `prune(tx, keep_days)` works on the database event log (def line read only); it does not touch run files.
- Legacy disk GC: `claude_sessions/diskgc.py:54` `run(days, apply, cfgdir)`, mtime cutoff at `:181` and `:214`, acts on the account config directory. Only caller: `claude_sessions/gui_api.py:2333-2344`. `docs/architecture/p22-feature-port-inventory.md:55` marks disk GC as missing in `archeus/`.

Consequence: each execution's stream grows with no cap and no age limit, so tool results can be read for any execution, not only a recent window.

Plan change: KQ-3 reads stream tool-result sizes with no time window. The retention NOT-PROVEN in sections 1 and 8 becomes: kept by code, removed only by hand. A stream size or age cap is an owner decision and a new card, not one of KQ-1..5.

### 2. Verification fill

Answer: no. Only tasks whose execution ended successfully get a Verification row. Failed and cancelled executions get none. Pass state name: `PASSED`. Other states: `PENDING`, `RUNNING`, `AWAITING_HUMAN`, `FAILED`, `ERROR`.

Evidence:
- State machine: `archeus/core/domain/states.py:228-240` (key `verification`); pass state at `:231` (`RUNNING` to `PASSED`, all_checks_pass) and `:235` (`AWAITING_HUMAN` to `PASSED`, user_accepts). Entity: `archeus/core/domain/entities.py:1429`.
- Trigger: a task enters VERIFYING only on `execution_succeeded` (`states.py:144`). `execution_failed_retry` and `execution_failed_final` (`:145-146`) lead to READY or FAILED with no verification row.
- Creation, by runtime wiring: `archeus/core/runtime.py:505-515` starts the VerifyWorker when `ports.verifier` or `ports.reviewer` is None, with `verify=ports.verifier is None`.
  - Worker path: `archeus/core/verification/worker.py:122-124` (task checks only when `self.verify`); `:143-169` `_task_due` (skipped when `verified_execution` is None, `:146-148`; ignores rows with no `verifier_version`, `:150-151`); `:243-258` picks the verifier. `_HUMAN` (`generic_human`, `:47`) when the mission is guarded (commands withheld, `:244`), there is no automatic criterion, no revision, the task kind is not in `CODE_KINDS` (`archeus/core/verification/evidence.py:24`), or there are no commands. Otherwise `_CODE` (`code`, `:46`). A confined route (`:235-242`) for guarded missions.
  - Engine path: `archeus/core/engine.py:264-268`, only when a verifier object is injected; skipped when `_judged(t)`.
  - Row creation: `archeus/core/application/work.py:424-440` `record_task_verification`.
- Verdict rule: `archeus/core/application/verification.py:56-68`: a code battery with no command check is ERROR, never PASSED.
- Missions get their own rows per criterion (`work.py:442-461`), not one per task.
- Other skips: the worker's mission loop skips settled missions (`worker.py:115`; the SETTLED set's module was not traced). ERROR rows are held or retried (`worker.py:155-164`), so a task can have ERROR rows and no PASSED or FAILED row.
- Harness: verification has no harness. The worker creates only `code` and `generic_human` rows (the `V.start` calls at `worker.py:237-262`, `:399`, `:559-563`). `entities.py:1432-1433` also lists research, document, presentation and automation, which the worker does not create. The confined code verifier is version `a6.1` (`verification.py:35`).

Consequence: the section 4 sample ("30 executions with a verification row") counts successful executions only. The quality signal needs a fifth outcome, "no verification (execution failed or cancelled)", which is neither pass nor fail. Section 3's `quality_pass` uses the name `PASSED`.

### 3. Package items against memory_text

Answer: they can diverge. The package row is immutable, but its items are references. `memory_text` re-reads each item's current state and text at dispatch. The stored item keeps the state and token count from assembly.

Evidence:
- Assembly snapshot: `archeus/core/context/assemble.py:99-117` builds each candidate with `state=k.state` (`:116`) and token count from the text at assembly time. `archeus/core/domain/entities.py:1624-1628`: "references, not copies".
- Dispatch read: `archeus/core/execution/manager.py:409-421`, inside `self.db.read()`, calls `assemble.memory_text(r, pkg, ...)`. The package is the plan's, else the mission's (`:416-418`).
- `memory_text` (`archeus/core/context/assemble.py:518-556`): loads each `knowledge_item` by id (`:526-527`); keeps it only if `k.entity.state == 'CONFIRMED'` now (`:528`); renders the live `title` and `text` (`:529-530`); trims by the live rendered length (`:537-556`), not by the stored tokens.
- No currency check on dispatch: `planner.currency` is called at `archeus/core/application/planning.py:42` and `archeus/core/application/queries.py:486`; the dispatch path (`manager.py:404-421`) does not call it.

Divergence cases:
- (a) An item leaves CONFIRMED after assembly: left out of the prompt, still listed as an item in the package.
- (b) An item's title or text is edited: the prompt has the new text, the package keeps the old token count and reason.
- (c) The trim point is decided with live text, so the package's `budget.levels` figures can disagree with what was rendered.
- (d) The plan's package and the mission's package can differ (`manager.py:416-418`).

Plan correction: section 2's "the package is immutable, so it should match" is wrong. Immutability freezes the references, not the rendered text. An offline rebuild of `memory_bytes_in` from the package and `prompt.txt` is not exact: `prompt.txt` has the bytes sent but not the dropped items, whose text is in neither file. The dispatch-time record (KQ-1) is the only exact source of dropped items.

Frequency of divergence in real runs: NOT-PROVEN (no database read).

### Card changes

- KQ-4: answered by this section. No further probe needed.
- KQ-1: size unchanged (S). The record must be written from the render at `manager.py:420`. Add a red case: an item un-confirmed between assemble and dispatch appears in `dropped_items`, while the package still lists it. Q-KQ-a option 2 (offline rebuild) cannot recover dropped items, so option 1 is the only exact choice; recommendation stands.
- KQ-3: size unchanged (M). Its test reads stream tool-result sizes for every execution, with no window. Add a verification state `none` for executions with no row.
- KQ-5: size unchanged (S). Section 4's sample targets count only executions with a verification row. The rows-to-executions ratio is still unmeasured, so expect the "30 with rows" target to need more executions.
- New dependency: none. Possible new owner question (not added to the owner file): `stream.jsonl` has no size or age cap.

### Not checked

- No database, no real home, no tests, no git write, no network.
- Deletion of run folders by hand or by scripts outside `archeus/` and `claude_sessions/`: NOT-PROVEN (`tools/`, installers and docs not searched for deletes).
- `archeus/infra/eventlog/retention.py` `prune` body and `read_stream` in `archeus/harnesses/base.py`: not read.
- The SETTLED set used at `worker.py:115`: module not traced.
- Share of executions and tasks that get a verification row: NOT-PROVEN (needs a count on a database copy; not run).
- Currency check on any other dispatch path: only `planning.py` and `queries.py` searched.
- Frequency of package and memory_text divergence in real runs: NOT-PROVEN.
