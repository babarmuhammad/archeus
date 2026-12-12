# PV-24 to PV-26 placement: product or coordinator process

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `Task` at `archeus/core/domain/entities.py:1102` (was :1040); `git_numstat` at `archeus/node/local.py:1439` (was :1394); `spawn_wait` at `archeus/core/application/executions.py:206` (was :345); `STOP_REASONS` at `archeus/core/domain/entities.py:1075` (was :1013; the checker's :1077 is a body line).

Re-anchored 2026-12-08 (fyq1181), on base `a4fa52bb`. Old text kept below.
- CHANGED: `archeus/node/local.py:1059` now returns the `precompacted` check. The e-stop read `disarmed` is at `archeus/node/local.py:1062` (`def disarmed`, body `:1063`).
- MOVED: `archeus/core/application/work.py:324` is now the end of the ready-count return. `dispatch_task` is at `archeus/core/application/work.py:326`.
- Same line, not a GONE row: `WINDOWS` is set at `claude_sessions/proc.py:26` (was `:23`); the `/proc/stat` read is at `claude_sessions/proc.py:427` (was `:419`).

Re-anchored 2026-12-07 (fyq1157), on base `508373ea`. Old text kept below.
- `archeus/node/local.py:1059` (GONE row, note line 56, the e-stop read `disarmed`): MOVED to `archeus/node/local.py:1061-1063` (`@staticmethod` `:1061`, `def disarmed` `:1062`, body `sentinel_present(stop_sentinel())` `:1063`). `record_process` is `archeus/core/application/executions.py:384`; its manager call sites are `archeus/core/execution/manager.py:444`, `:1167`, `:1173` and `:1184`. Claim holds: the e-stop read is still the sentinel check. The other cites on line 56 (`manager.py:256`, `:384`, `:391`, `:427`) were not re-checked in this pass.
Re-checked 2026-12-07 (fyq1162), `archeus/core/execution/manager.py` line 56 cites: `:256` CHANGED, `:384` CHANGED, `:391` CHANGED, `:427` MOVED. `:256` is now the mission-state refusal in `_first` (`stop_reason='cancel'`); `def _spawn` is `:262`. `:384` is a `try:` before the inventory step; the `prepare_process` call is `:397` (`out = self._do(X.prepare_process, ...)`), defined at `archeus/core/application/executions.py:255`. `:391` is now `except Exception as err:`; the pre-spawn disarm check is `:404` (`if self.node.disarmed():`), and a second check after the spawn is `:446`. `:427` is now `self._release_isolation(e)`; the `record_process` call is `:444` (`self._do(X.record_process, ...)`), defined at `executions.py:384`. Claim holds: the start path still checks the e-stop before spawn and records the process after it; the old line numbers are stale.

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:1040` -> line 1099 (`Task` defined there, moved from line 1040); `archeus/node/local.py:1394` -> line 1421 (`git_numstat` defined there, moved from line 1394); `archeus/core/verification/reviewer.py:66-70` -> line 139 (`independent` defined there, moved from line 66); `archeus/core/domain/entities.py:1013` -> line 1072 (`STOP_REASONS` defined there, moved from line 1013). GONE: `archeus/node/local.py:1059` (`record_process` not in the file; no removing commit).

Status: research note, docs only. No code, test or existing document changed. No owner decision is made here. Status update (fyq974): owner-answers-r59.md:63 and :66 (2026-12-02) accept the PV-25 and PV-26 questions, so Option 2 is superseded for those two rows (they stay in the V2 document). owner-answers-r59.md has no answer for PV-24, so Option 2 is still open for PV-24.
Base: commit `50425073` (branch `pv20-fyq583`, a worktree of `pv20-int36`). Every code cite below was opened at this base. Where a source note cites another checkout, its line numbers were not reused.

Owner question: are PV-24 to PV-27 development process (coordinator tooling: agent coordination, task claims, resource gates for builders) rather than V2 product, and so do they belong in the coordinator backlog? PV-28 is included as context because it sits next to PV-27 and depends on PV-23.

DECIDED by the owner Q290 2026-12-12: the product gate stays in V2 (PV-27); the coordinator's builder gate moves to the coordinator backlog. The process-or-product question above stays open (Q-R60-PV24).

Sources read: the five PV rows in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (lines 503 to 507), `docs/research/2026-12-agent-coordination-research.md`, `docs/research/2026-12-pv27-resource-gate-adr-draft.md`, `docs/research/2026-12-pv28-task-fields-design-note.md`, `docs/research/2026-12-v2-missing-seams-design-note.md`, `docs/research/2026-12-v2-doc-audit-r61.md`, `docs/research/2026-12-v2-owner-decisions-index.md`, and `docs/architecture/decisions/ADR-0050.md`.

## 1. Per row

### PV-24: claim-by-lock work board, dependency field, auto-unblock

- **What it is.** A board where a unit of work is claimed exclusively and released when the work it depends on is done.
- **User-visible effect.** None directly. A user sees a mission start or wait.
- **Consumers.** The research (change 9) asks for claim locks on the coordinator's own file board and says to keep that board, not the experimental agent-teams feature. The V2 row scopes PV-24 to Core missions. The missing-seams note (S15) reads that as three claim fields on `Task`.
- **Evidence.**
  - No claim or lease exists in Core. `grep` for `claimed_by`, `claimed_at` and `lease` in `archeus/` finds nothing on tasks. `Task` is at `archeus/core/domain/entities.py:1102` (was :1040 at 5a498a8c); `depends_on` at `:1060`.
  - Auto-unblock on dependency completion already exists: `archeus/core/application/work.py:306-313` (`ready_tasks`) moves a PENDING task to READY when every key in its `depends_on` is done.
  - Exclusion of overlapping tasks already exists: `archeus/core/engine.py:82-88` (`_conflict`, which uses `touches`).
  - The coordinator side is outside git. `.collab/` is listed in `.gitignore:94`; it is absent from this worktree. The main checkout holds the coordinator files (board, agent rules, `testlock.N.lock` files), none tracked. Only their names were checked, not their contents.
- **Gap.** The product part (exclusive claim across several executors) has no code and no present need: dispatch runs in one writer (`docs/architecture/decisions/ADR-0050.md:28`). The part that is new is the coordinator's board.

### PV-25: reports as data

- **What it is.** A hand-back or verification result is read from fixed fields and checked against the real diff and the test output, not against prose.
- **User-visible effect.** A mission result whose claims the diff does not back would be refused. Today the user sees only the verdict.
- **Consumers.** The V2 row names verification (evidence, reviewer), which is Core product. Research change 8 is about builder reports the coordinator reads, which is process.
- **Evidence.**
  - Core already records the diff and the test output: `archeus/core/verification/evidence.py:133` (was :127 at 5a498a8c) (`run_commands`), `:183` (calls `node.git_numstat`, defined at `archeus/node/local.py:1442` (was :1394 at 5a498a8c)); `archeus/core/verification/worker.py:596` (was :593 at 5a498a8c) (integration diff via `git_numstat`).
  - The reviewer output is parsed against a schema and a Core rule: `archeus/core/verification/worker.py:601-629` calls `reviewer.prompt`, `reviewer.check` and `reviewer.independent`; `archeus/core/verification/reviewer.py:66-70` (`check`) refuses an accept that lists missing requirements.
  - Not shown: that the reviewer compares its verdict with the diff stat. Only `check` was read.
- **Gap.** The product part mostly exists in V1. The new part is the builder-report check on the coordinator side.

### PV-26: evaluator step with a fixed rubric before a mission result is accepted

- **What it is.** A reviewer pass with a fixed rubric before a result is accepted (evaluator-optimizer).
- **User-visible effect.** A mission can be held or sent back. This is visible only if a reviewer step is added beyond today's.
- **Consumers.** The V2 row puts it in the verification reviewer (Core). Research change 11 is a Codex or Qwen read-only review before the coordinator merges a lane, which is process.
- **Evidence.**
  - The reviewer step already exists in Core: `archeus/core/verification/worker.py:601-629` (see PV-25); the rules section is built in `reviewer.py:47` (`rules`), the prompt in `:73` (`prompt`), and the independence check in `:139` (`independent`).
  - The acceptance path that reads a `generic_human` verifier is at `archeus/core/application/verification.py:212` and `:227`.
  - No separate rubric document exists for the coordinator's lane review; the research cites Anthropic's evaluator-optimizer pattern only.
- **Gap.** A rubric-driven gate in Core would duplicate `reviewer.py`. Its depends-on is PV-25.

### PV-27: pre-execution resource gate (CPU and free RAM)

- **What it is.** A check before a process starts: CPU busy share and free RAM against a policy; a start over the limit is refused with the numbers.
- **User-visible effect.** Yes. The user sees a waiting or refused start with the measured numbers and, per the draft, an Attention item.
- **Consumers.** Core execution (the start path), per the draft: a start gate in `manager._spawn`. The coordinator's builder gate (research change 3, a `PreToolUse` hook on builder test runs) is process and is separate.
- **Evidence.**
  - No host CPU or RAM reader exists in `archeus/`. `psutil` appears only in a comment (`archeus/node/isolation.py:2324`); `pyproject.toml` has no `psutil`. No host load reader is in `archeus/` or `claude_sessions/`: `claude_sessions/proc.py:431` reads `/proc/stat` only for process start time (`process_started_at`, was :419 at 5a498a8c) (reworded at 9ca1cd74, was: only host reader is /proc/stat at proc.py:431); `WINDOWS` is set at `claude_sessions/proc.py:26` (was `:23` at 7366d845); `ctypes` is used for Windows calls at `archeus/core/homes.py:85-86`.
  - `archeus/core/execution/pressure.py` is a name clash. It measures context-token pressure (ADR-0047), not host resources. `progressed` is at `:112`.
  - The start path: `archeus/core/execution/manager.py:278` (was :256 at 5a498a8c) (`_spawn`), `:384` (`prepare_process`), `:391` (disarm check), `:427` (`record_process`). The e-stop read is `archeus/node/local.py:1062` (was `:1059` at d1d5ece2) (`disarmed`).
  - Refusal machinery: `archeus/core/application/executions.py:206` (was :345 at 5a498a8c) (`refuse`), `:201-215` (`spawn_wait`). `STOP_REASONS` is at `archeus/core/domain/entities.py:1075` (was :1013 at 5a498a8c); it has no `resource` value yet.
- **Gap.** Nothing is built. The draft proposes a new record (ADR-0054) and the owner index (R61-04) asks the row to name it; the row still says "ADR: no" and names the ADR-0049 hook rule as prerequisite. Those two cells are stale.

### PV-28 (context): task card fields

- **What it is.** The card fields a mission Task needs (base revision, verification command, review gate) and the client card view.
- **User-visible effect.** Yes: the card view, and a stale base refused at dispatch.
- **Consumers.** Core (`Task`, dispatch, verification) and clients. The card format comes from the coordinator, which is outside git.
- **Evidence.** `Task` has no base field (`archeus/core/domain/entities.py:1102-1150` (was :1040-1088 at 5a498a8c)). The only base fields are `Verification.base_revision` (`:1360`) and `Execution.seed_revision` (`:1197`). Dispatch is `archeus/core/application/work.py:328` (was `:324` at a77d8402).
- **Read.** Product. Its Core part is V1.x work and the note already gives the field design.

## 2. Table

| Row | Product or process | V1 module touched | ADR needed | Depends on |
|---|---|---|---|---|
| PV-24 | Process for the coordinator board. Product only if Core claim fields are added (not needed today). | Coordinator: `.collab/` (outside git). Core, only if built: `archeus/core/application/work.py`, `archeus/core/engine.py` | No for the coordinator board. Core claim fields would need a design note first (the row says so); ADR not decided | PV-23 |
| PV-25 | Process. The verification path is already in V1; the claim check (PV-25 section 3c) is not built | `archeus/core/verification/evidence.py`, `worker.py`, `reviewer.py` | No (row says none) | none |
| PV-26 | Process for the coordinator lane review. A Core gate would repeat `reviewer.py` | `archeus/core/verification/reviewer.py`, `worker.py`, `archeus/core/application/verification.py` | No (rubric document) | PV-25 |
| PV-27 | Product (Core start gate; Attention item). Builder gate is process | `archeus/core/execution/manager.py`, `executions.py`, `entities.py`; new host sampler; `claude_sessions/proc.py` as the reader pattern | Yes: ADR-0054 per the draft. Row says no | ADR-0049 hook rule in the row (stale; ADR-0054 in the draft) |
| PV-28 | Product (Core fields and client card view) | `archeus/core/domain/entities.py`, `planning/validate.py`, `application/work.py` | Design note done; ADR not stated | PV-23 |

## 3. Options

**Option 1. Keep PV-24 to PV-28 in the V2 plan.** No change to the V2 document. The V2 product plan then carries coordinator process work. PV-25 and PV-26 would describe checks that Core already runs. The S15 claim fields keep a gate in V2. Roadmap unchanged.

**Option 2. Move PV-24, PV-25 and PV-26 to the coordinator backlog; PV-27 and PV-28 stay.** V2 document: rows 503 to 505 are replaced by one pointer line to this note; the V2 backlog count drops from 28 to 25 (the R61-01 fix to "PV-1…PV-28" then needs the new count). S15 has no gate: it either leaves V2 with PV-24 or gets its own row, which the owner decides. PV-26's depends-on (PV-25) goes with it. Roadmap: three items leave the V2 backlog; the coordinator backlog gains them. The coordinator backlog lives in `.collab/`, which is not tracked, so the V2 document can point only to this note, not to the backlog file.

**Option 3. Move all of PV-24 to PV-28 to the coordinator backlog.** V2 document: PV-27 loses its Core start-gate row and PV-28 loses its field work and card view. Consequence: the refusal-with-numbers behaviour and the stale-base check have no V2 row, although the draft and the design note already define them for Core. Roadmap: two product items leave V2. Not recommended.

## 4. Recommendation

Option 2. PV-24, PV-25 and PV-26 are process in their sources: the research changes 8, 9 and 11 are about the coordinator's board, builder reports and lane review, and Core already runs the verification path that PV-25 and PV-26 read (`archeus/core/verification/worker.py:588-634`, `_review`, with its unconfined check at `:593`) (reworded at 9ca1cd74, was: review check at worker.py:593), `:601-629`; `reviewer.py:66`), but the claim check (PV-25) and the rubric (PV-26) do not exist, and dependency release for PV-24 (`work.py:313`). PV-27 and PV-28 change Core behaviour a user sees (a refused start with numbers; a stale base refused at dispatch) and stay in the V2 product plan. Before the V2 document is edited, fix the PV-27 row's ADR and prerequisite cells (ADR-0054, per R61-04).

## 5. What I could not verify

- The reviewer's verdict against the diff stat (only `reviewer.check` was read; `worker.py:601-629` not traced end to end).
- The single-writer guarantee, taken from `ADR-0050.md:28` and the V2 document, not re-traced line by line in the dispatch path.
- Contents of the coordinator files in `.collab/`, including the card format (the card file is outside git). Only their existence was checked in the main checkout, not in this worktree.
- That the PV-27 draft's cites hold at this base. The draft cites another checkout (`aea88f21`). Its "guards fail closed" cite (`pressure.py:115-120`) is a docstring about continuation progress (`pressure.py:112-119`), not a sensor guard. Only this base was used.
- Whether ADR-0054 is required for PV-27 (the draft says yes; the owner has not decided).
- No test was run and no sampler was read at runtime; the Windows `ctypes` path is unverified on this machine.
- No network access was used.
