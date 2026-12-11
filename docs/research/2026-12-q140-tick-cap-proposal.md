# Q140 proposal: the per-tick read cap, the hook answer and the restart drain

Status: proposal, nothing applied. Written against base `c074452f`; every `file:line` below is at that commit.
Question: `runs/owner-questions-r55.md`, Q140 (parts a, b and c). Evidence: `runs/triage-qwen-r68-1413.md` F1 (T-2712 F1), `runs/triage-qwen-r70-1431.md` F1 to F3 (T-2715), `docs/architecture/p11-design-gate.md` section 19.

Recommendations taken, if the owner says yes:

- Part a: option (1). The cap is per read, and a tick stops after a full read. No byte limit on `inspect`.
- Part b: option (1). A tool request is answered after K = 4 backlogged ticks while it waits.
- Part c: both edges stated in section 19. The restart drain is the one place allowed past the cap. A read that reached end of file is not backlog.

## 1. `p11-design-gate.md` section 19: before and after

Two bullets change. Nothing else in section 19 moves.

**Before, lines 673-674 (Tailing):**

```
- **Tailing**: each tick reads at most 256 KiB past the execution's stored `stream_offset`,
  through the adapter's `inspect(handle, offset)` (normalisation is the adapter's).
```

**After, replaces lines 673-674:**

```
- **Tailing**: a read takes at most 256 KiB past the execution's stored `stream_offset`, through
  the adapter's `inspect(handle, offset)` (normalisation is the adapter's). A read stops after the
  first complete line that takes it past 256 KiB, so one read can pass the cap by one line (a line
  is at most 8 MiB, `MAX_LINE`). A tick makes at most three reads, one at each place it reads (the
  watch read, the read before a hook answer, the read before a collect). After a read that filled
  the budget, the tick reads no more: the rest waits for the next tick.
  - A read that reaches the end of the stream is not backlog, even when it filled the budget.
  - Restart drain (the one exception): an execution collected after a Core restart, with no live
    process, is read to the end of its stream in one tick. Nothing else reads that stream then,
    and a process that has exited has a finite stream.
  - Hook answer after K backlogged ticks (K = 4): a tool request still waiting on a backlog is
    answered on the K-th tick it waited, without the pre-answer read having drained the stream.
    The stream is read on the following ticks. The answer can miss a usage report written just
    before the request, so the hand-off that report would have caused (section 10.1) happens at a
    later call. A request is never answered before K backlogged ticks while the stream is backlogged.
```

**Before, lines 683-684 (Backpressure):**

```
- **Backpressure**: the per-tick cap bounds work; progress coalescing bounds events; the file is
  not truncated by P11 (retention is P21's).
```

**After, replaces lines 683-684:**

```
- **Backpressure**: the per-tick cap bounds work, and a tool request waits at most K backlogged
  ticks (Tailing above); progress coalescing bounds events; the file is not truncated by P11
  (retention is P21's).
```

The crossing rule (the read finishes the line that crosses the budget) is pinned by `test_budget_stops_after_the_line_that_crosses_it` (`tests/v1/unit/test_p24_fyq1332_read_budget.py:51`). Section 19 now states it, so the pin and the text agree.

## 2. The code change, in words

Code is not touched by this card. The change below is what the owner's yes would build. Nothing here is a commit.

### 2.1 Hook answer after K backlogged ticks

- Counter: a key `backlog_ticks` in the per-execution state dict `p` (`self._procs[e.id]`), next to `backlog`. It is in memory only, not on the `Execution` row, and it reads as 0 when absent (`p.get('backlog_ticks', 0)`). A Core restart drops it, which is correct: a restarted execution is collected, not answered.
- Constant: `HOOK_BACKLOG_TICKS = 4`, at module level in `archeus/core/execution/manager.py`, beside `PROGRESS_S` (line 62).
- Where it is counted: in `_hooks` (manager.py:784), in the `if pending:` branch. `_hooks` runs once per `_watch` call, which is once per tick, so the count is per tick. It is not counted in `_tail_budget`, which runs in several places per tick and in the restart loop.
- Where it is read: in `_hooks`, the gate at manager.py:793-794, which today returns on `p.get('backlog')`. The `backlog` test stays, but it returns only while the count is below K.
- Where it resets:
  - to 0 when `pending` is empty (no request waits);
  - to 0 when the pre-answer read or the watch read leaves no backlog;
  - to 0 on the forced answer itself, so each later request waits K ticks again and not zero.
- Cost: while a request waits on a backlog, the answer skips the drain and waits at most K ticks. Requests that arrive with the stream already drained are unchanged.

### 2.2 End-of-file check in `_tail_budget`

- `_tail_budget` (manager.py:703-709) sets `backlog` today from one number: the offset moved by READ_BUDGET or more. The change adds a second test: the stream must not be at its end.
- Size source: the stream file the adapters read, `os.path.join(p['handle'].exec_dir, 'stream.jsonl')` (`archeus/harnesses/claude_code/adapter.py:292`, `archeus/harnesses/fake.py:149`). Do not use `ExecPaths(e.id).stream`: test handles point at temp directories, and a fresh `ExecPaths` would stat a file that does not exist there. A missing file counts as size 0, the same as `output._size` (defined at output.py:22, used at :63).
- When to stat: only after a read that filled the budget, so an ordinary tick costs no extra `stat`. Stat after the read, not before. A writer that appended between the read and the stat makes the check say "not at end" for one more tick: harmless. The reverse (saying "at end" when bytes remain) cannot happen, because the size is taken after the offset.
- The rule: `backlog = did and (offset - before >= READ_BUDGET) and (offset < size)`.
- Partial last line: `read_stream` stops at the last complete line, so a stream whose tail is a partial line can end with `offset < size` and no complete line left. The next tick reads nothing, `_tail` returns False, and `backlog` clears. Cost: one tick. No code is needed for this, and it is not an owner question.
- The `Snapshot` dataclass (base.py:245) is not changed, so no adapter changes.
- Comments to rewrite: the comment in `_tail_budget` (manager.py:704-705, "p11 §19 caps a tick at 256 KiB, so after a full batch the tick reads no more") and the `READ_BUDGET` comment (base.py:668-669, "bytes one tailing tick reads past the stored offset"). Both state the old rule. Replace them with the read rule of section 1.

### 2.3 Restart drain

- No code change. `_collect` (manager.py:872) keeps the loop at 880-882 (`while p['backlog']: self._tail_budget(e, p)`). Section 19 now names it as the exception.
- Consequence to state for the owner: a dead process with a very large stream (gigabytes) is read in one `exec` tick, so the single execution loop stalls for that tick. Bounding it would need the process kept in `_procs` for the next ticks, which is a larger change. Not proposed here.

## 3. Tests

### 3.1 New pins (names and intent)

All in `tests/test_fyq1375_manager_reads.py` unless noted. Each uses a real temp stream file, the FakeHarness reads, and a fake node and clock, as the file does now.

- `test_a_full_read_that_reaches_end_of_file_is_not_backlog`: a stream of exactly one budget; after one `_tail_budget`, `backlog` is False.
- `test_a_full_read_short_of_the_end_is_backlog`: a stream of two budgets; after one `_tail_budget`, `backlog` is True.
- `test_a_pending_request_is_answered_on_the_kth_backlogged_tick`: endless stream, one request pending; the answer comes on tick K (4), and events read so far are fewer than the stream's total.
- `test_a_pending_request_waits_for_k_ticks_and_no_more`: ticks 1 to K-1 return False with no response written; tick K writes one response.
- `test_backlog_ticks_reset_when_the_stream_drains`: after a drained tick, `backlog_ticks` is 0.
- `test_backlog_ticks_reset_after_a_forced_answer`: a second request raised right after a forced answer waits K ticks again.
- `test_backlog_ticks_reset_when_no_request_is_pending`: with no pending request, the count is 0.
- Keep `test_budget_stops_after_the_line_that_crosses_it` as it is (section 1, crossing rule).

### 3.2 The xfail that this answer resolves

- `tests/test_fyq1383_harness_rows.py:87-95`, `test_one_budgeted_read_returns_at_most_one_budget_of_a_normal_line`, is a strict xfail. Its reason says the owner must choose between keeping the crossing rule and bounding the line. Under option (1) it keeps the crossing rule, so the assertion must change: the read returns the whole crossing line, and `offset == path.stat().st_size`. Drop the `xfail` marker and cite section 19 in a comment. Same test, new assertion.

### 3.3 Existing pins that change or must be checked

| Test (file:line) | Why it is affected | Change |
|---|---|---|
| `test_fyq1375_manager_reads.py:112` `test_hooks_read_the_whole_backlog_before_answering_a_request` | Asserts the answer waits until `events == lines`. With K = 4 the answer comes on tick K, before the stream is drained (the stream is about four budgets). | Assert the answer on tick K, `responses == [(1, 'halt')]`, events below the total at that point, and the rest read on later ticks. |
| `test_fyq1375_manager_reads.py:158` `test_a_read_that_never_ends_takes_one_budget_per_call` | No stream file is written, so the size is 0 and the new EOF rule clears `backlog`. The assertion `backlog is True` fails. | Write a stream of at least two budgets into `exec`; keep the endless fake. |
| `test_fyq1375_manager_reads.py:230` `test_tail_full_reports_whether_more_is_waiting` | The fake `p` has no `handle`; the EOF stat raises `KeyError` on a full read. | For the `full` case, give `p` a `handle` with an `exec_dir` and a stream of two budgets. The `short` case is unchanged: a short read never stats. |
| `test_fyq1375_manager_reads.py:101` `test_collect_reads_a_backlog_past_one_budget_before_the_process_is_dropped` | Restart drain (section 2.3). | Unchanged. It already pins the exception. |
| `test_fyq1375_manager_reads.py:131` `test_collect_waits_for_the_next_tick_while_a_live_backlog_remains` | Live collect path, not changed. | Unchanged. |
| `test_fyq1375_manager_reads.py:142` `test_one_small_batch_is_one_inspect_call` | Short read, `backlog` False. | Unchanged. |
| `tests/test_fyq1417_r68_rows.py:50-60` | Tests `output.read` (the browser output window), not the manager. | Unchanged. |
| Tests that drive `_watch` with a fake handle: `test_fyq656_f2_missing_process.py`, `test_fyq684_gone_grace.py`, `test_fyq695_manager_lost_progress.py`, `test_fyq717_halted_process_restart.py`, `test_fyq831_watchdog_channel.py`, `test_fyq863_manager_owner.py`, `tests/v1/unit/test_fix_manager.py` and others | They reach `_tail_budget`. The new stat runs only after a full read (256 KiB or more), so most are unaffected. Any with a handle that has no `exec_dir` (for example the `handle: None` fake in `tests/test_fyq366_rows.py`) would fail on a full read. | Not run here (no tests run on this card). Owner or worker to run the manager tests once the change lands and check these by name. |

Not pinned now: the `_hooks` pre-read gate (`if not p.get('backlog')`, manager.py:791-792) is covered only through `test_hooks_read_the_whole_backlog...`. The new pins above cover it.

## 4. Open points for the owner

1. **K (ticks, or time).** Recommendation: K = 4, counted in ticks, counted only while a request waits. The cap is in ticks too, so the unit matches. Caveat that the owner should see: ticks are not a fixed time. The execution loop sleeps `EXEC_S` (50 ms) only on a pass that did nothing (`archeus/core/runtime.py:309-311`). A pass that read output did work, so backlogged ticks run back to back, and K = 4 can be a few milliseconds of wall time. The alternative is a time bound from the request (for example one second). Recommend ticks now and a time bound if measurements show a stall. Owner decides.
2. **Restart drain: no ceiling.** Triage `runs/triage-qwen-r68-1413.md` F4 said this is acceptable (NOT-REAL). Triage `runs/triage-qwen-r70-1431.md` F1 said the loop has no bound and marked it REAL, S3. Q140 c recommends allowing it. Recommendation: allow it, because the stream is finite and the commit that set it (bd2c5ba3) meant it. The owner accepts one tick that can stall the loop for a very large dead stream (section 2.3). The bound alternative is larger work, so it is not proposed.
3. **Strict xfail flip.** Owner confirms that `test_one_budgeted_read_returns_at_most_one_budget_of_a_normal_line` becomes a pin of the crossing rule (section 3.2).
4. **Triage `r70-1431` F2 (collect deferral skips the end path).** Not part of Q140. Listed here so it is not lost: while `backlog` is set, `_collect` returns before `node.ended`, `_progress`, `_procs.pop` and `_release_isolation` (manager.py:875-878). It needs its own card. Not folded into this proposal.
5. **Option (2) of part a (byte limit on `inspect`).** Not chosen. It would change every adapter's `inspect`. No action unless the owner picks it.

## 5. Checks made on this document

- Brief files, all present: the four code and doc sources (`docs/architecture/p11-design-gate.md`, `archeus/core/execution/manager.py`, `archeus/harnesses/base.py`, `archeus/core/execution/output.py`) are tracked at `c074452f` (`git ls-files`). The three `runs/` files (`owner-questions-r55.md`, `triage-qwen-r68-1413.md`, `triage-qwen-r70-1431.md`) exist under `D:\Archeus\.collab\runs` but are not tracked by the `D:\Archeus` git repo (`git ls-files` returns nothing for them), so they were read from disk.
- Cites were read from the worktree at `c074452f`. The triage files cite other commits (`236c4251`, `4e2e450a`); their line numbers are not used here.
- Doc sweep: `docs/` has no other "256 KiB per tick" statement that contradicts section 19 (`grep -rn "256 KiB" docs`). The other hits are about output retention and check output, not the tick.
- Not run: tests, the browser, and any network call.
