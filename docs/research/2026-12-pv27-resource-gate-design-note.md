# PV-27: harness-level resource gate, a pre-execution hook that denies heavy commands with the numbers (design note, 2026-12-02)

Status: design only. Nothing here is decided and nothing is measured. No code, no tests, no schema change, no migration. The owner questions in §9 are open. This note does not start V1.x work and does not authorise any V2 production phase.

Scope: PV-27 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row at `:552`): a pre-execution hook checks CPU and free memory against the account's resource policy and denies a heavy command with the measured numbers; a start below the ceiling passes. Research change 3 (`docs/research/2026-12-agent-coordination-research.md:61`, SURVEY) asks for the same thing as a `PreToolUse` hook with an `if: "Bash(*test*)"` filter. The row's gate is PV-10 (`:535`), the ADR-0049 hook rule, which is blocked until P20 (`:535`, "waiting for P20").

Code citations last checked at pv20-int35 = `21d791fc`; docs head `dc5cda88`. Earlier base: branch `archeus-v1-rearchitecture` at commit `98d97520` (worktree `v2note-j`); the line numbers below were first read at that commit.

Tags used:
- **PINNED path:line**: read in this run at the base commit.
- **PINNED by grep**: a search over `archeus/` or `tests/` returned the stated result; the file bodies were not all read.
- **SURVEY**: taken from `docs/research/2026-12-agent-coordination-research.md` or the V2 backlog, not re-read in code.
- **INFERRED**: a reasoned reading not checked by running code, or a claim about code not read in full.
- **PROPOSED**: a rule or change this note recommends. The owner confirms it (§9).

---

## 1. Summary

- The hook path already exists and already fails closed. Claude Code calls `archeus/harnesses/hook.py` before each tool call (`archeus/harnesses/claude_code/adapter.py:193-196`, PINNED). The hook writes a request to the execution's mailbox and waits for Core's answer. Core answers `allow`, `deny` or `halt` (`archeus/core/execution/manager.py:678-718`, `archeus/core/application/executions.py:984`, PINNED). PV-27 adds one more decision inside that answer path. It does not need a second hook.
- No host CPU or memory reader exists in `archeus/`. A grep for `psutil`, `getloadavg`, `GlobalMemoryStatus`, `meminfo`, `cpu_percent` and `LoadPercentage` finds nothing (PINNED by grep). So PV-27 needs a new reader, and the Windows path needs ctypes, like the existing Windows code in `archeus/node/isolation.py:2078-2079` (PINNED, the import only).
- The account `ResourcePolicy` is not the right home for a machine limit. It is a per-account ceiling on the provider's usage window (`archeus/core/domain/entities.py:1644-1647`, PINNED), with `budgets` keys `tokens_per_day`, `cost_per_day`, `concurrency` (`entities.py:1638`, PINNED). A host CPU or RAM ceiling is a machine fact, not an account fact. Owner Q2.
- The manager already gathers facts outside the transaction and passes them into the hook decision (`manager.py:806-820` (was :697-711): `branch_now`, `git_remotes`, `command_context` into `X.serve_hook`, PINNED). [STALE: re-check, the three facts go into the `ctx` dict and `canonicalise_hook`; `serve_hook` gets `branch_ok` and `command_eligibility`, not these names] Host readings fit the same place.
- The research's `if: "Bash(*test*)"` filter is not used. The adapter installs `matcher: '*'` (`adapter.py:193-194`, PINNED). The filter, if Claude Code supports it, would have to be a Core-side classification (`archeus/core/execution/canonical.py:289-297` `needs_command_cap`, PINNED) or a new hook matcher. Whether Claude Code 2.1.x accepts an `if` clause on a hook is SURVEY only, not verified.

Recommendation (PROPOSED): option B in §4. Core samples host load once per decision window, outside the transaction, passes the numbers into `serve_hook`, and denies a heavy command with the numbers when a ceiling is set and exceeded. The ceiling lives in one machine-level setting, not in `ResourcePolicy`. The gate is built only after P20, because its gate PV-10 is P20 (`:535`), so the V1.x label in the row is wrong (§10 conflict 1).

---

## 2. Facts the design rests on

### 2.1 The hook is a relay; Core decides

- `archeus/harnesses/hook.py:1-24` (module docstring): the hook checks the STOP sentinel, the execution's STOP, PAUSE and HANDOFF flags, then writes `req/<seq>.req.json` and waits for `res/<seq>.res.json`. "No answer in time, an unreadable answer, a missing identity, a crash: deny and halt (fail closed, D13)." PINNED.
- `hook.py:217-292` `run`: the wait loop with `WAIT_S = 60` (`:55`, PINNED); an unrecognised answer breaks out to halt (`:285-292`, PINNED). The hook has no resource logic (grep: no `load`, `cpu` or `memory` in `hook.py`, PINNED by grep).
- `hook.py:86-111` `decision` and `answer`: `deny` is exit 2 with the reason on stderr; `halt` is exit 0 with `continue: false` and a PreToolUse deny; "never any other exit code" (`:1-24`, PINNED). `DENY_EXIT = 2` (`:75`, PINNED).
- `archeus/harnesses/claude_code/adapter.py:45-48` `HOOK_TIMEOUT_S = 120` and `:193-196`: the settings install a `PreToolUse` command hook with `matcher: '*'` and timeout 120 s, and a `PreCompact` hook with timeout 30 s (PINNED).

### 2.2 Core answers the request inside the manager tick

- `archeus/core/execution/manager.py:187` (was :155) `tick` (one bounded pass); `:604` `_watch` calls `self._hooks(e, p, disarmed)` (PINNED).
- `manager.py:678-718` `_hooks`: reads pending requests (`self.node.pending_requests`, `:680`, PINNED), reads the git branch and remotes outside any transaction (`:697-699`, PINNED), computes `canonicalise_hook` and `command_context` outside any transaction (`:703-706`, PINNED), then calls `self._do(X.serve_hook, ...)` (`:707-711`, PINNED). On any exception: `halt` with "Archeus could not judge the request" (`:714-716`, PINNED).
- `archeus/core/application/executions.py:1285` (was :984) `serve_hook(tx, *, actor, policy, execution_id, seq, request, canon, cwd_ok, branch_ok, disarmed, command_eligibility)`: checks the token (`:997-1000`, PINNED), disarmed (`:1002`), binding (`:1006-1009`), cwd and branch, then the action evaluation loop (`:1018-1030`, PINNED), and `command cap` (`:1037-1041`, PINNED). The last `allow` is `:1042` (PINNED). Denials go through `_hook_answer` (`:1108-1119`, PINNED), which writes an `execution.hook` event (`:1117-1118`, PINNED).
- `archeus/core/execution/canonical.py:289-297` `needs_command_cap`: a shell or executor tool, or a tool with a command field, needs a command review (PINNED). This is the existing filter a heavy-command class can reuse.

### 2.3 What exists for resources today

- `archeus/core/application/resources.py:303` (was :204) `observe(tx, *, actor, readings)`: records what the provider feed said about registered accounts (PINNED). It is the pattern for "a reading comes in from outside, Core stores it". It holds provider windows, not host load.
- `resources.py:200` (was :143) `set_resource_policy`: a policy is a ceiling on the account, validated in `entities.py:1666-1674` `ResourcePolicy._check` (PINNED). `allocation_pct` is a share of the provider window (`entities.py:1667-1668`, PINNED).
- `archeus/core/application/commands.py:207-211` `AUTO_APPROVE_CEILING` and `auto_approve_ceiling`: a per-mission cost ceiling, with `max_cost_band` in `resource_preferences` (PINNED). That is the other existing "ceiling" concept, and it is about cost bands, not load.
- No host metric reader in `archeus/` (PINNED by grep, §1).

### 2.4 Scheduling and cost

- The sample cost is not measured. `GetSystemTimes` needs two samples a short interval apart for CPU percentage; `GlobalMemoryStatusEx` is a single call (SURVEY of Win32 behaviour, not checked in code or run; INFERRED).
- `tick` runs in a loop, and `_hooks` runs for each live execution (`manager.py:187` (was :155), `:604`, PINNED). A blocking sample of about a second inside `_hooks` would stall every execution's tick. So the sample must be cached (§4 B, F4).

### 2.5 What the V2 plan and research say

- PV-27 row `ARCHEUS_V2_ASSISTANT_LAYER.md:552`: "Harness-level resource gate ... gate ADR-0049 hook rule (PV-10); V1.x; tests: a start above the ceiling is denied with the measured numbers; below it passes; parked." PINNED.
- PV-10 row `:535`: "Build the ADR-0049 rule ... **P20** ... waiting for P20." PINNED.
- The P20 sequencing rule (`:56-57`, PINNED): "P20 does not start until P19.5 is explicitly finished."
- Research F3 (`docs/research/2026-12-agent-coordination-research.md:23`, SURVEY): "Hooks enforce rules in the harness, not in prompts." Research change 3 (`:61`, SURVEY): the `if: "Bash(*test*)"` filter and the deny with the numbers.
- ADR-0049 §3 (`docs/architecture/decisions/ADR-0049.md`, exit code 2 deny; the file is cited by the V2 doc, not re-read here) (INFERRED from `hook.py:1-24` which cites it).

---

## 3. What PV-27 must answer

Per heavy command, one decision each. A denial is a `deny` answer with the measured numbers in the reason; it is not a `halt`, so the execution stays alive and the agent can retry later.

| Q | Question | Where it is decided today | Pass line (PROPOSED) |
|---|---|---|---|
| G1 | Which commands are heavy? | nowhere; `needs_command_cap` (`canonical.py:292`) marks every command | a named class (test, build, encode, ML run) set in one table, matched on the canonical command |
| G2 | What is the host's load when the command is asked? | nowhere; no reader (§2.3) | a sample taken outside the transaction, at most N seconds old |
| G3 | Is the load above the machine ceiling? | nowhere | deny with `CPU <x> % / free RAM <y> GB` in the reason, when a ceiling is set |
| G4 | Does a failed reading deny or allow? | the hook fails closed for its own failures (`hook.py:1-24`) | a heavy command with no reading is denied with the reason "cannot read host load" (fail closed, §9 Q5) |
| G5 | Is the decision recorded? | `_hook_answer` writes `execution.hook` (`executions.py:1421-1422` (was :1117-1118), PINNED) | the event carries the sample and the ceiling |

---

## 4. Options, with a recommendation

### Option A: a new hook script that reads the host (cheapest on paper)

- The hook (`hook.py`) reads CPU and memory itself before it writes the request, and answers exit 2 with the numbers.
- Pros: no Core change; the deny is immediate.
- Cons: `hook.py` is stdlib-only and runs in the agent's process tree (`hook.py:3-8`, PINNED); Win32 ctypes calls in a hook add a second Windows code path that Core does not see; the decision is not in the event log; a second decision site breaks the "Core decides" rule of `hook.py:1-24`.
- Verdict: rejected.

### Option B: Core samples host load outside the transaction and serve_hook decides (recommended, PROPOSED)

- A host reader in `archeus/node/` (for example `host_load()`, Windows via ctypes, POSIX via `os.getloadavg` and `/proc/meminfo`). It returns `{cpu_pct, free_ram_gb, at}`, cached for at most 5 s (§9 Q6).
- `manager._hooks` reads it once per pending batch beside `git_branch` (`manager.py:806-808` (was :697-699)), and passes it into `X.serve_hook` as `host=` (`executions.py:1285` (was :984)).
- `serve_hook` runs after the binding and cwd checks and before the action loop: a command in a heavy class with a ceiling set and the reading over it returns `_hook_answer(..., 'deny', reason, ...)` (`executions.py:1336` (was :1032), PINNED); a missing reading with a ceiling set also denies (G4).
- The ceiling is one machine-level row (owner Q2 decides the place) with `max_cpu_pct` and `min_free_ram_gb`; default none (no gate) so existing installs change nothing.
- Pros: one decision site; the same event log; the readings come from outside the transaction like the git facts; a unit test can pass `host=` directly.
- Cons: a new node reader for both OSes; a cache; the heavy-class table is new.
- Verdict: recommended.

### Option C: Claude Code's own `if` filter and a deny reason from the hook

- Use an `if:` clause in the installed hook (research change 3) so only `Bash(*test*)` runs the hook, and let Core answer as today.
- Pros: fewer hook calls.
- Cons: the adapter writes `matcher: '*'` (`adapter.py:193-194`, PINNED); whether Claude Code accepts an `if` filter on a hook is SURVEY only; a filter moves the class table into settings that the execution could read (the adapter's spawn configuration is class 2, not writable by the execution, per the comment at `adapter.py:174-175`, PINNED). It also removes the PreToolUse call for every other command, which is the case Core needs to see for the other gates.
- Verdict: rejected until a Claude Code check confirms the `if` form. Not needed for Option B.

**Gate form (PROPOSED):** Option B starts only after P20 is finished (PV-10 gate, `:535`), because it adds a decision to the ADR-0049 hook answer. The host reader and the heavy-class table can be built and tested without P20 (they are plain functions), but nothing can use them until the hook is live.

---

## 5. V1 seams (what the code says)

| seam | V1 file:line | gated | work or decision needed | owner decision |
|---|---|---|---|---|
| Hook answer is the only decision site | `archeus/core/application/executions.py:984-1042`, `:1108-1119` | PV-27 G3, G5 | add the `host=` decision before the action loop | yes (Q1) |
| Manager passes facts from outside the transaction | `archeus/core/execution/manager.py:697-711` | PV-27 G2 | read `host` once per batch and pass it to `serve_hook` | no (code only) |
| No host reader | none (§2.3, PINNED by grep) | PV-27 G2 | new `host_load()` in `archeus/node/`, Windows and POSIX | yes (Q3) |
| Heavy-command class | `archeus/core/execution/canonical.py:289-297` (`needs_command_cap`, all commands) | PV-27 G1 | a class table matched on the canonical command | yes (Q4) |
| Ceiling has no place | `archeus/core/domain/entities.py:1755-1758` (was :1644-1647) (`ResourcePolicy`, per account); `:1638` `BUDGET_KEYS` | PV-27 G3 | a machine-level setting (not per account) | yes (Q2) |
| The hook fails closed on its own failures | `archeus/harnesses/hook.py:1-24`, `:217-292` | PV-27 G4 | none; the new deny is Core's | no |
| Tick cadence and the blocking risk | `archeus/core/execution/manager.py:155`, `:604` | PV-27 G2 | a cache of at most 5 s; no sample inside a transaction | yes (Q6) |
| Adapter hook filter | `archeus/harnesses/claude_code/adapter.py:193-196` (`matcher: '*'`) | PV-27 (Option C) | none under Option B | no |
| NEW: no §13 row or §10 graph entry for PV-27 | `ARCHEUS_V2_ASSISTANT_LAYER.md` §10 (`:658-700`), §13 (`:734-775`) | PV-27 | add the rows; doc-only | yes (Q8) |

---

## 6. Failure modes

| id | failure | effect | mitigation |
|---|---|---|---|
| F1 | A heavy command runs while the host is over the ceiling | the thing the gate exists to stop | the gate on every heavy class (G1); the hook is the only path a Bash call takes (`adapter.py:193-194`, PINNED) |
| F2 | The reader fails (no `GetSystemTimes`, no `/proc/meminfo`) | a heavy command passes silently | G4: deny with "cannot read host load" when a ceiling is set |
| F3 | A non-heavy command is misclassified as heavy | normal work is denied | a visible class table (G1); the reason names the class; a test per class |
| F4 | The sample blocks the manager tick | every execution stalls | sample outside the transaction, cached 5 s, never inside `tick`'s loop body without the cache (§4 B) |
| F5 | The numbers are stale (a test run started a minute ago) | a denial or a pass based on old load | the cache is at most 5 s; the event records `at`, so an operator sees the age |
| F6 | The agent retries the denied command in a loop | the hook is called again and again | the deny is not a halt, so the execution stays alive; the agent's own retry is bounded by the agent (INFERRED: Claude Code's retry behaviour not read) |
| F7 | A ceiling is set on a machine where the reader is unreliable | every heavy command denied | the ceiling is opt-in, default none (§9 Q2); the reason names the reader failure |
| F8 | The gate is built before P20, and the hook is not yet installed | a dead gate that looks live | the gate starts after P20 (§4 gate form); a test that the gate is off without the hook |

---

## 7. Test plan

Acceptance, once the owner answers §9. Each test names the behaviour. No test has been run and none is written by this note.

1. A heavy-class command with the host CPU over the ceiling is denied (exit 2 path) and the reason carries the measured CPU and free RAM (G3).
2. The same command with the host under the ceiling is allowed (G3, pass path).
3. A non-heavy command is allowed whatever the host load (G1, F3).
4. A heavy command with the reader failing is denied with "cannot read host load" when a ceiling is set (G4, F2).
5. With no ceiling set, nothing changes: every existing hook test passes unchanged (F7).
6. The sample is taken outside the transaction: a test passes `host=` into `serve_hook` directly and checks no reader is called inside it (F4).
7. The cache returns the same sample within 5 s and a new one after (F5).
8. Mutation: remove the `host` check from `serve_hook`; test 1 must fail. Restore; it must pass.
9. The `execution.hook` event carries the sample and the ceiling (G5).
10. Regression: the existing hook tests and the ADR-0049 exit-code tests (PV-10 scope) still pass; none is changed by this gate.

Heavy-load rule: tests that sample the real host are run only through `testlock.py`, after the CPU and RAM check. Unit tests pass a fixed `host=` and need no load. Temp `ARCHEUS_HOME` for any test that opens a database (collab rule). No test in this note has been run.

---

## 8. Risks

- **The gate can deny the work it protects.** A tight ceiling on a busy machine denies test runs that would have been fine. Measure the load on a real run before setting a ceiling (INFERRED: no load data read).
- **Windows and POSIX readings differ.** CPU percent from `GetSystemTimes` needs two samples; `os.getloadavg` is POSIX only and is a different number. One name for two measures will mislead; name them separately.
- **Retry loops.** A denied agent may retry. The deny is not a halt, so the execution lives on; the cost is calls to the hook, not a stuck run.
- **Scope creep into scheduling.** A gate that queues commands until the load falls is a scheduler. Keep PV-27 to deny-with-numbers, as the row says.
- **Research's `if` filter.** If Claude Code's `if` form is confirmed later, the class table may move to settings. Keep the decision in Core either way (§4 C).

---

## 9. Owner questions

Each has a recommendation. Nothing starts before the owner answers.

1. **Where the decision lives.** DECIDED by the owner 2026-12-02: Core serve_hook, Option B (matches rec). Earlier text: Core's `serve_hook` (Option B), or a new check in `hook.py` (Option A)? Recommendation: Core (B). Reason: `hook.py:1-24` says Core decides; A adds a second decision site and a second Windows code path.
2. **Where the ceiling is set.** DECIDED by the owner 2026-12-02: one machine-level setting with max_cpu_pct and min_free_ram_gb, default none (matches rec). Earlier text: On the account `ResourcePolicy` (`entities.py:1755` (was :1644)), or one machine-level setting? Recommendation: one machine-level setting with `max_cpu_pct` and `min_free_ram_gb`, default none. Reason: §2.3; a host fact is not an account fact.
3. **Which readings.** DECIDED by the owner 2026-12-02: CPU percent and free RAM only (matches rec). Earlier text: CPU percent and free RAM only, or also load average and disk? Recommendation: CPU percent and free RAM only, as the row says (`:552`). Reason: fewer numbers to explain in a denial.
4. **Which commands are heavy.** DECIDED by the owner 2026-12-02: the class table in the Core canonical module (matches rec). Earlier text: A fixed class table (test, build, encode, ML run) matched on the canonical command, or every command with a ceiling? Recommendation: the class table, owned by the Core canonical module, with the reason naming the class. Reason: F3; `canonical.py:289-297` marks every command, which is too broad.
5. **A failed reading.** DECIDED by the owner 2026-12-02: deny, fail closed (matches rec). Earlier text: Deny a heavy command when the reader fails and a ceiling is set, or allow? Recommendation: deny. Reason: G4; the hook's own rule is fail closed (`hook.py:1-24`).
6. **Sample cache.** DECIDED by the owner 2026-12-02: cache the host sample for 5 s (matches rec). Earlier text: Cache the host sample for at most 5 s, or sample each request? Recommendation: cache 5 s. Reason: F4; `manager.py:155` runs the tick for every live execution.
7. **Gate order.** DECIDED by the owner 2026-12-02: after P20 (PV-10) (matches rec). Earlier text: Start PV-27 after P20 (the row's gate PV-10 is P20, `:535`), or treat it as a V1.x item that needs no P20? Recommendation: after P20. Reason: §4 gate form; the row says V1.x but its gate is P20 (§10 conflict 1).
8. **Doc rows.** DECIDED by the owner 2026-12-02: yes, doc-only: §13 and §10 rows for PV-27 (matches rec). Earlier text: Add §13 and §10 rows for PV-27 (missing today, `:552`, `:658-700`)? Recommendation: yes, doc-only, in the next V2 doc edit. Reason: §5 last row.

---

## 10. Conflicts

1. **The row says V1.x, its gate says P20.** PV-27 is "V1.x" (`ARCHEUS_V2_ASSISTANT_LAYER.md:552`) but depends on PV-10 (`:552`), which is P20 and blocked until P19.5 is finished (`:535`, `:56-57`). The row should say "after P20 (PV-10)". Owner Q7.
2. **Research says the `if` filter; the adapter says `matcher: '*'`.** Research change 3 (`2026-12-agent-coordination-research.md:61`) names an `if: "Bash(*test*)"` hook filter. The adapter installs `matcher: '*'` (`adapter.py:193-194`, PINNED). The research form is SURVEY and not checked against Claude Code's current hook schema. This note does not depend on it (§4 C).
3. **"Denies with the numbers" versus the hook's exit codes.** Research change 3 says `permissionDecision: deny`; the hook answers a deny with exit 2 and stderr (`hook.py:1-24`, `:86-111`, PINNED), per ADR-0049 §3. The two are the same decision in different forms. The reason text must go to stderr for exit 2; a note that says JSON would be wrong for this hook.
4. **Two "ceiling" concepts.** `ResourcePolicy` allocation (`entities.py:1781-1782` (was :1667-1668)) and the mission cost ceiling (`commands.py:207-211`) are already there. A host ceiling is a third kind. Owner Q2 decides the name and place so the three do not get mixed.
5. **PV-23 and PV-28 overlap; PV-27 was not picked from them.** Not a PV-27 issue; recorded because PV-25's note records the same overlap.

---

## 11. V1 defects and gaps found while reading (not fixed, per brief)

Re-checked 2026-12-02 at `b60f2b8b` (triage `.collab/runs/triage-r56-v2claims.md`). All four are NOT REAL: checked, not defects.

- **D1 checked, not a defect.** A command with no cap is halted with "command form needs review" unless `command_eligibility` or `approved` is set (`archeus/core/application/executions.py:1037-1041`). This is the designed fail-closed command cap, not a resource defect.
- **D2 checked, not a defect.** `serve_hook` runs inside `self._do` (`archeus/core/execution/manager.py:707-711`), and the catch-all turns any exception into a halt, with the comment "never allow on a failure: fail closed" (`:714-716`). That is intended. The write-transaction point holds only for a host sample taken inside `serve_hook`, which PV-27 Option B does not do: it reads the host before `_do`, which remains the design choice.
- **D3 checked, not a defect.** The hook matcher is `'*'` (`archeus/harnesses/claude_code/adapter.py:193-194`), so the gate sees every tool. That is the cost the gate absorbs (F1), not a defect.
- **D4 checked, not a defect.** The hook's wait is clamped: `MAX_WAIT_S = 100.0` (`archeus/harnesses/hook.py:42`), `wait_s()` returns `min(v, MAX_WAIT_S)` (`:52`), and `WAIT_S` reads `ARCHEUS_HOOK_WAIT` (`:55`). The value stays below Claude Code's 120 s hook timeout (`archeus/harnesses/claude_code/adapter.py:48`). Expiry halts and denies (fail closed). Setting the variable can change only the wait length, never allow. Core does not set it (grep: only `hook.py:55`, a comment at `adapter.py:46`, and tests).

---

## 12. Sources

- Read in this run at `98d97520` (worktree `v2note-j`): `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (`:52-56`, `:535`, `:552`, `:658-700`, `:734-775`); `docs/research/2026-12-agent-coordination-research.md` (`:23`, `:61`, `:75`); `archeus/harnesses/hook.py` (`:1-24`, `:38`, `:49-74`, `:130-182`); `archeus/harnesses/claude_code/adapter.py` (`:45-47`, `:117-124`, `:130-142`); `archeus/core/execution/manager.py` (`:121`, `:175-187`, `:454`, `:525-564`); `archeus/core/application/executions.py` (`:928-986`, `:1052-1063`); `archeus/core/execution/canonical.py` (`:289-297`); `archeus/core/application/resources.py` (`:111`, `:169`); `archeus/core/domain/entities.py` (`:1466`, `:1472-1500`); `archeus/core/application/commands.py` (`:184-188`); `archeus/node/isolation.py` (`:1784-1785`, import only).
- Grep only: `psutil|getloadavg|GlobalMemoryStatus|meminfo|cpu_percent|LoadPercentage` over `archeus/` (no host reader; `archeus/node/isolation.py:2319` is a comment); `serve_hook(` and `pending_requests` (one call site, `manager.py:707`, `:680`); `DENY_EXIT` and `matcher` across `archeus/`.
- Not read in full: `archeus/node/local.py` beyond `:380-410`; `archeus/core/execution/manager.py` `_watch` and `_step` beyond the lines cited; `executions.py:900-960` (the rest of the request reading); `docs/architecture/decisions/ADR-0049.md` (cited by the V2 doc, not opened here); Claude Code's hook schema for an `if` clause (SURVEY only).
- No web access. No personal data in this note: repo paths only, no profile path, no hostname.
