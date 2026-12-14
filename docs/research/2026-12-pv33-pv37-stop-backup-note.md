# PV-33 and PV-37 acceptance lines: graceful stop and backup harness (design note, 2026-12-12)

Status: design only, read-only. No code changed. Base: staging 3d173584. Owner answer Q177 (owner-answers-r60.md) added two acceptance lines to `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`:

- PV-33 (L516): "stopping an agent first asks it to save and confirm, and kills only after a timeout".
- PV-37 (L520): "when the harness itself is out, the execution can move to a named backup harness". PV-37 is otherwise quota wait-and-resume.

Restatement in my words: when the owner stops a running agent, it must first be asked to save its work and say so, and only be killed if it does not confirm within a set time, so committed work survives. Separately, when the harness binary or service is down (not the account's quota), a run must be able to continue on another harness that the project names, resuming from the last recorded point, with no reuse of the dead process and no mixing of accounts or secrets.

Legend: PINNED = file:line opened and read in this session. INFERRED = reasoned from a grep hit or from a neighbouring read, not opened in full.


## Owner questions parked (2026-12-12, owner away)

Q-BQ1 to Q-BQ5 are parked as Q206 to Q210 in the owner questions file with the recommendations below; nothing here is built before V2 admits PV-33 and PV-37.

## 1. What exists

### Stop today (PV-33)

- Stop is a two-step state change. `archeus/core/domain/states.py:182` (`RUNNING -> STOPPING, stop`), `:186-187` (STARTING and PAUSING to STOPPING). PINNED. `archeus/core/application/executions.py:781-797` `stop()` fires the `stop` trigger, refuses INTENT, PAUSED and AWAITING_APPROVAL. PINNED.
- The manager's `_control` writes the flag and waits. `archeus/core/execution/manager.py:972-1008`: in STOPPING it calls `node.set_flag(e.id, 'STOP')` (`:991-992`), then kills when `disarmed or e.stop_reason in _NOW or waited >= self.grace_s` (`:1005-1008`). PINNED.
- `_NOW = ('estop', 'limit', 'ceiling', 'disarmed')` at `manager.py:61` (no grace; 'ceiling' added in fyq1514). `grace_s=10.0` default at `manager.py:187`. `PAUSE_TIMEOUT_S = 120.0` at `manager.py:70`. PINNED.
- The flag is read only by the hook at a tool boundary. `archeus/harnesses/hook.py:10-11` ("this execution's STOP, PAUSE or HANDOFF flag ... -> halt") and `:242` (flags loop). `archeus/node/local.py:82` `FLAGS = ('PAUSE', 'STOP', 'HANDOFF')`, `:1040-1044` `set_flag` writes the file. PINNED.
- The kill is `archeus/node/local.py:916-934` `kill()`: cancels child processes, then `adapter.stop(handle, grace_s=0.0)`. `archeus/harnesses/claude_code/adapter.py:303-308` `stop()` kills the process tree by pid and create_time, and raises `StopRefused` on pid reuse. PINNED.
- The adapter cannot send a message to a running agent. `archeus/harnesses/claude_code/adapter.py:269-270` `send()` raises `NotImplementedError` ("a headless execution reads its prompt from stdin"). PINNED. The protocol in `archeus/harnesses/base.py:278-296` has `send` but it is unused for headless runs. PINNED.
- The hook's answer shapes are `allow`, `halt` and `continue` only (`archeus/harnesses/hook.py:86-101`, "only allow, halt and continue answer on stdout"). PINNED.
- No save request exists anywhere in the code. grep for "save" in the stop path: none (INFERRED from the reads above; not a repo-wide proof).
- Work survives a kill only if committed. The workspace record `archeus/core/execution/manager.py:647-677` `_workspace` holds `(workdir, branch, seed commit)`. PINNED. Git HEAD read: `archeus/node/local.py:1387-1395` ("the commit HEAD names"). PINNED. Core's own git identity for snapshot commits: `archeus/node/local.py:86`. PINNED.
- Execution fields: `archeus/core/domain/entities.py:1193-1260` `Execution` has `harness_id`, `account_id`, `workdir`, `branch`, `adapter_state`, `stop_reason`, `failure`, `session_id`, `handoff_from`, `pressure`, `context`. PINNED. `STOP_REASONS` at `entities.py:1077-1094`, `FAILURES = ('resource', 'task', 'auth', 'limit')` at `entities.py:1095`. PINNED. There is no harness field that records an outage.

### Harness outage and quota (PV-37)

- Limit detection: `claude_sessions/quota.py:71-76` `_LIMIT_MARKERS` (usage limit, rate limit, 429 phrases, "too many requests" and so on), `:110` the 429 status pattern, `:548` `is_limit_error`, `:553-` `is_window_limit`. PINNED (read at those lines).
- The Claude adapter maps a limit to `failure='limit'`: `archeus/harnesses/claude_code/adapter.py:124-125` (in `normalise`, `quota.is_limit_error(text)` on an error result) and `:317-318` (`collect_result`: `if limit: failure = 'limit'`). PINNED. Other errors: `:44` `_ERR = {'error_during_execution': 'resource', 'error_max_turns': 'task'}`, `:319-321` (any other error subtype becomes `'task'`). PINNED.
- So an outage of the harness service (an overloaded or 5xx answer, a missing binary) has no class of its own. It lands in `task` or `resource`. grep for `overloaded`, `529`, `unavailable` in `archeus` and `claude_sessions` finds no outage marker (only unrelated "unavailable" UI text). PINNED for the grep; the conclusion is INFERRED as "no outage class exists".
- At a RUNNING exit with a limit, Core marks the account limited and asks for a hand-off: `archeus/core/execution/manager.py:1044-1049`. PINNED. `archeus/core/application/executions.py:885` `HANDOFF_CAUSES = ('pressure', 'limit', 'ceiling')`, `:888-898` `request_handoff`. PINNED. `account_limited(... resets_at=...)` at `executions.py:1527`. PINNED for the signature.
- The continuation: `archeus/core/application/executions.py:938-` `record_handoff` writes the checkpoint, ends the run `ENDED_HANDOFF` (uncharged), and creates a continuation INTENT with `handoff_from`. PINNED from the docstring and the first lines. The router is passed in (`router=router`). The base protocol says a continuation is "an ordinary INTENT whose prompt carries the checkpoint's rendering" (`archeus/harnesses/base.py:294-295` comment, "no handoff()"). PINNED. So a continuation may already be routed to another harness, but nothing forces it. INFERRED from the signature and comment; the continuation branch was not opened in full.
- Quota wait: `archeus/core/application/resources.py:712` `route_wait(conn, task_id, now)`. PINNED for the name only; the wait-and-resume test was not read. INFERRED that the reset wait path exists.
- Spawn breaker: `archeus/core/application/executions.py:60` `SPAWN_TRIP, SPAWN_WINDOW_S, SPAWN_COOLDOWN_S = 3, 600, 300`; `:112` `_tripped`; `:119-` `spawn_streak`; `:227-` `spawn_breaker`; `:262-274` `_spawn_failed` emits `harness.state_changed` with `breaker: open`. PINNED. The router reads only installation, not the breaker: `archeus/core/routing/router.py:147-150` `_installed` checks `installed`. grep for `breaker` in `archeus/core/routing` and `archeus/core/application/resources.py` finds nothing. PINNED for the grep; INFERRED that a tripped harness can still be chosen by a new route.
- Only one execution harness exists in the staging tree: `archeus/harnesses/claude_code/adapter.py:140` and `archeus/harnesses/fake.py:49`. PINNED from `git ls-files archeus/harnesses`. Codex and pi adapters are not in `archeus/`; the videos doc's "pi session adapters" refers to `claude_sessions` (INFERRED).
- Backup-harness seams already in the schema: resource preferences `preferred_harnesses` and `forbidden_harnesses` (`archeus/core/domain/entities.py:842-843`, used at `archeus/core/application/resources.py:758-760` and `archeus/core/application/narrowing.py:15`). PINNED. Route decisions carry `fallback_from` (`entities.py:2003`). PINNED. `ResourcePolicy.fallback` allow/ask/deny (`entities.py:1767-1781`). PINNED.
- Cross-harness hand-off of a session exists, requested by a person: `archeus/core/application/sessions.py:301-` `handoff(... harness_id, account_id=None, ...)`, CLI `archeus handoff <session> --to <harness>` at `archeus/cli/main.py:100` and `:996-1006`, route `archeus/api/routes.py:847-849`. PINNED. It is a session, not an execution, and it is not triggered by an outage.
- Hook token and broker token fields are cleared at the end of a run: `executions.py` `record_handoff` sets `hook_token_hash` and `broker_token_hash` to None (PINNED from the read at `:895-` ). Good: a continuation must not reuse them.
- No-progress guard for pressure continuations: `archeus/core/application/executions.py` `no_progress` (PINNED from the read). It prevents an A to B to A loop only for `stop_reason == 'pressure'`.

## 2. Gap per line

PV-33 (save and confirm, then kill after timeout):
- Gap 1: no save request reaches the agent. The only channel is the hook at a tool boundary, and at STOP it halts (hook.py `:10-11`). The adapter has no message channel (adapter.py `:269-270`).
- Gap 2: no confirmation. Core never checks whether the worktree HEAD moved or whether the agent answered.
- Gap 3: the timeout is `grace_s = 10 s` (manager.py `:184`), too short for a save, and it is shared with every user stop.
- Gap 4: an agent in a long text answer with no tool call never reaches a boundary, so a save request sent through the hook waits. Timeout is the only bound there.
- What is already right: committed work survives a kill (NT11 in the videos doc); estop and limit must stay immediate (`_NOW`, manager.py `:61`).

PV-37 (harness out, move to a named backup):
- Gap 1: no outage class. Harness outage becomes `task` or `resource` (adapter.py `:44`, `:319-321`), so the policy cannot tell it from a bad task.
- Gap 2: the spawn breaker opens (executions.py `:262-274`) but the router ignores it (router.py `:147-150`, INFERRED from grep).
- Gap 3: nothing names a backup harness. The preferences can forbid or prefer, but no ordered backup exists and no hand-off is triggered by an outage.
- Gap 4: the continuation on another harness is not proven by a test (INFERRED).
- Gap 5: quota wait-and-resume is asserted by PV-37 L520 but its red test was not read (INFERRED that it is partly built).

## 3. Smallest design

### 3a. PV-33 stop sequence

Scope: user stop (`stop_reason == 'user'`) and mission cancel (`'cancel'`) only. Estop, limit, ceiling and disarmed keep their immediate kill (`_NOW`, manager.py `:61`).

Sequence, all inside the existing manager `_control` (manager.py `:969`):
1. `stop()` fires as today (executions.py `:794`; the earlier `:738` cite was stale, Corrected 2026-12-12). For a user stop, the manager sets the flag `SAVE` instead of `STOP` (node/local.py `:82` FLAGS gains `SAVE`; hook.py `:242` reads it).
2. At the next tool boundary the hook answers with a deny whose reason is the request: "Archeus is stopping this run. Commit your work in this worktree now (git add, git commit), then reply with one line 'saved <sha>' and stop." The deny is for the one call in flight; the hook allows exactly `git add` and `git commit` inside the execution workdir for the rest of the save window (command eligibility already exists: `manager.py` `_hooks` `canonical.canonicalise_hook(..., command_context)`, PINNED from the read of `_hooks`). Everything else stays denied. Corrected 2026-12-12 after Codex review design-v2-notes2b #2: `serve_hook` refuses any state other than STARTING or RUNNING before it reads the hook token (executions.py:1351-1352; token at :1355), so a STOPPING execution gets no answer at all. The narrow SAVE case needs Core work: card BQ-2a.
   - Wording: a deny reason is the only text the agent sees mid-run; this is the smallest channel. Whether Claude Code shows a deny reason to the model as feedback is INFERRED, not verified. Verify in BQ-2.
3. "Saved" means all three hold, read by Core and never by the agent's word: (a) HEAD in `e.workdir` names a commit different from the one recorded at start (`_workspace` seed, manager.py `:647`), read with `git_head` (`local.py:1387`); (b) that commit equals the sha in the agent's "saved <sha>" line; (c) `git_dirty(workdir)` (`local.py:1400`, untracked files included) returns exactly False. A dirty tree, a `None` from git (it cannot tell) or a sha mismatch records `saved: false`. (Corrected 2026-12-12 after Codex review design-v2-notes2b #4: a HEAD check alone declared the work saved after a first commit with later uncommitted edits.)
4. Confirm or time out. Constant `SAVE_CONFIRM_S` (proposal 120 s, reusing the scale of `PAUSE_TIMEOUT_S`, manager.py `:70`). On confirm: record `saved: true` in the stop facts and go to the existing kill (`manager.py:1005-1008`). On timeout: record `saved: false` and kill through the same path.
5. Executions with no branch or no workdir (INFERRED: non-isolated runs) cannot confirm a commit. They keep today's grace kill, and the record says `saved: not_measurable`. Do not invent a commit.

Constant and value: one new constant in manager.py next to `PAUSE_TIMEOUT_S`. No new stop reason; reuse `user` and put `saved` in the facts.

### 3b. PV-37 harness out, move to backup

"Harness out" is told apart like this (checked in this order in the adapter's `collect_result`, adapter.py `:316-321`):
- Quota or limit (quota.is_limit_error, quota.py `:541`) stays `failure='limit'`. A 429 is a limit, never an outage. Existing path.
- Harness outage: a new failure class `harness` (add to `FAILURES`, entities.py `:1095`). Set when the adapter cannot spawn (binary missing, spawn refused, SpawnFailed at base.py `:306`) or when the stream ends with a service-side error marker (overloaded, 5xx, unavailable). Marker list is a constant in the adapter, same style as `_LIMIT_MARKERS`.
- Task failure: today's `task` and `resource` (adapter.py `:44`) unchanged.
- Trigger: a `harness` failure that trips the spawn breaker (executions.py `:112`, 3 in 600 s), and nothing else (owner Q209, 2026-12-12: option A). A single blip, or a second failure in a row, does not move work. The breaker counts spawn failures only (`_spawn_failed`, executions.py `:262-274`), so a service-side error seen in the stream needs its own counting path before it can trip the breaker: open item, not decided.

What moves: a continuation INTENT on the backup harness from the recorded checkpoint (`record_handoff`, executions.py `:895`, `handoff_from` set, the checkpoint rendering in the prompt, base.py protocol comment). Never the same process: the dead harness's process is already gone (kill path, local.py `:916`). The old execution ends `ENDED_HANDOFF` uncharged, as a pressure hand-off does. Add `'harness'` to `HANDOFF_CAUSES` (executions.py `:842`) and `STOP_REASONS` (entities.py `:1077`).

Where the backup is named: a project setting, an ordered list `backup_harnesses` added to the resource preferences (entities.py `:842`, next to `preferred_harnesses`). The router uses it only when the primary harness's breaker is open or its outage was seen (router.py `:147` gets a second step next to `installed`). Forbidden harnesses stay forbidden.

Refused (checked on the backup path, each with a reason in the refusal):
- Secrets: the new execution gets fresh hook and broker tokens (hook_token_hash and broker_token_hash are cleared at end, record_handoff). No token, home path or provider session id crosses to another harness; the continuation carries the checkpoint text only, as base.py's protocol comment says.
- Accounts that must not mix: the backup account must be one the project already allows (the route's terms check, `terms_permit` in manager.py `_spawn`). A different person's or billing account is refused unless the owner allows it. Account is never switched silently.
- Loops: at most one backup hop per execution chain. Reuse the chain walk of `no_progress` (executions.py, PINNED from the read) so A to B to A is caught.
- Provider terms: `resources.terms_permit` (manager.py `_spawn`) still applies to the backup.

## 4. Cards (BQ-n)

Each card is a thin end-to-end slice. Its red test runs the whole path through the fake harness (`archeus/harnesses/fake.py:49`, scenarios via `fake_agent.py`), not a unit of it. Sizes: S about 2 h, M about 4 h, L about 8 h. Estimates are for the card only.

| # | Card | Version / size | Files touched | Red test (one check, whole path) | Depends |
|---|---|---|---|---|---|
| BQ-1 | User stop writes a SAVE flag, not STOP, and kills at SAVE_CONFIRM_S with `saved: false` when no commit appears | V1.x / M | archeus/core/execution/manager.py (`_control` 969, constant near 70), archeus/node/local.py (FLAGS 82), archeus/harnesses/hook.py (flag read 242), tests | fake scenario that writes no commit: user stop, wait past the timeout, execution ENDED_KILLED with `saved: false`, flag file SAVE present, STOP absent | none |
| BQ-2a | Core `serve_hook` under a save stop: when the execution is STOPPING with the user or cancel stop reason, the hook token is checked first, then only `git add` and `git commit` inside `e.workdir` are allowed and every other call halts; estop and disarmed keep refusing before auth | V1.x / M | archeus/core/application/executions.py (`serve_hook` state check 1351, token check 1355), archeus/core/application/executions.py (`stop` 794, stop reason), tests | fake STOPPING execution with the valid token: `git commit` answered allow, `rm` answered halt; same request with no token: halt "not this execution's"; estop armed on a STOPPING execution: halt before auth | BQ-1 |
| BQ-2 | At a tool boundary under SAVE the hook denies with the save request and allows only git add and commit in the workdir; a commit is read by HEAD, must equal the sha the agent named and must leave `git_dirty` exactly False, then recorded `saved: true`; a later uncommitted edit records `saved: false` (Corrected 2026-12-12, Codex #4) | V1.x / M | archeus/harnesses/hook.py (answer 87-101, allow list), archeus/core/execution/manager.py (HEAD check), tests | fake scenario that commits on request, then edits again without committing: `saved: false`; fake scenario that commits on request: user stop, commit appears, execution ends with `saved: true` and the commit still in the worktree; a fake that ignores the request is killed at the timeout with the earlier commit still present | BQ-1, BQ-2a |
| BQ-3 | Estop, limit and disarmed keep their immediate kill (no SAVE phase) | V1.x / S | archeus/core/execution/manager.py (`_control`) | estop on a RUNNING fake execution: STOP flag, no SAVE flag, killed within one pass | BQ-1 |
| BQ-4 | Outage is its own failure class: a spawn refusal or a service-error marker gives `failure='harness'`; a 429 stays `limit` | V1.x / S | archeus/harnesses/claude_code/adapter.py (`collect_result` 315-320, markers), archeus/core/domain/entities.py (FAILURES 1095), tests | fake scenario emitting an overloaded marker: failure `harness`; a 429 scenario: failure `limit`; an error_max_turns scenario: `task` | none |
| BQ-5 | A harness failure that trips the breaker requests a hand-off (cause `harness`), and the continuation starts on the named backup harness from the checkpoint; the old process is never reused | V1.x / L | archeus/core/application/executions.py (HANDOFF_CAUSES 842, request_handoff 845, record_handoff 895), archeus/core/domain/entities.py (STOP_REASONS 1077), archeus/core/execution/manager.py (`_collect`, `_maybe_handoff`), tests | two fake harnesses A and B; A fails three times in 600 s; the next execution ends on B with `handoff_from` set, B's new pid differs from A's, the checkpoint text is in B's prompt, no token hash carried | BQ-4 |
| BQ-6 | Backup harness named in resource preferences; router skips a harness with an open breaker and takes the first installed backup | V1.x / M | archeus/core/domain/entities.py (RESOURCE_PREFERENCE_KEYS 842), archeus/core/application/resources.py (743-745), archeus/core/routing/router.py (147-150, new step), tests | route with primary breaker open and backup list [B]: decision selects B; with B not installed: refused with reason "backup not installed" | BQ-5 |
| BQ-7 | Backup refused when its account is not allowed for the project, or the hop would loop | V1.x / S | archeus/core/application/executions.py (chain walk, `no_progress` pattern), archeus/core/application/resources.py (`terms_permit` reuse), tests | backup account not in project allow list: refused with reason; A to B to A: second hop refused | BQ-6 |
| BQ-8 | Quota wait-and-resume (PV-37 original line) has a red test: limit mid-run, fake reset, resume from checkpoint with no lost work | V1.x / M | tests only, then code if red (resources.py `route_wait` 697, executions.py `account_limited` 1484) | fake scenario hits limit at step 3 of 5, reset time advanced by the test, execution resumes and finishes with steps 1 to 5 each counted once | none (may already pass; if green, record it and close) |

BQ-3 design change (v2stale12): `ceiling` is in `_NOW` since fyq1514, so BQ-3's red test must cover estop, limit, ceiling and disarmed (each one kill, no SAVE flag), not only three of them.

Suggested order: BQ-1, BQ-2a, BQ-2, BQ-3 (PV-33); BQ-4, BQ-8 (independent); BQ-5, BQ-6, BQ-7 (PV-37 backup). PV-33 and PV-37 do not share files except manager.py and entities.py. Totals: 8 cards, mostly M.

## 5. Owner questions

Q-BQ1 (PV-33, timeout): how long the agent gets to save and confirm before the kill.
- A: 60 s (fast, may cut a long commit short).
- B: 120 s, the same scale as the existing pause timeout (Recommended: one number to explain, and a commit fits).
- C: 300 s (safe, but a stuck stop holds the tray for five minutes).

Q-BQ2 (PV-33, what counts as saved):
- A: a new commit in the execution worktree, read by Core (Recommended: matches "committed work survives"; uncommitted edits are lost, and the agent is told so).
- B: a commit or a hand-back line, whichever first (the hand-back line is not trusted, so this adds little).
- C: Core makes its own snapshot commit at the stop, no agent involved (no agent asked, so it does not meet the owner's wording).

Q-BQ3 (PV-37, where the backup harness is named):
- A: an ordered list in the project's resource preferences (Recommended: one place, uses the existing preference keys).
- B: a field on each task (finer, but every task then needs a value).
- C: one global backup list for all projects (simple, but a project's accounts may not be allowed elsewhere).

Q-BQ4 (PV-37, when a harness counts as out):
- A: the spawn breaker, three failures in 600 s (Recommended: no move on a single blip; reuses existing code).
- B: the first outage seen (fast, but moves work on noise).
- C: an operator switch only, no automatic move (safest, but then PV-37 is not automatic).

Q-BQ5 (PV-37, accounts): may the backup run on an account not yet allowed for the project?
- A: no, only accounts the project already allows (Recommended: no silent account change).
- B: yes, but only after a user answer per move (adds a wait during the outage).

- **Q-BQ6: scope of the save window (for BQ-2a; Corrected 2026-12-12, Codex #2).** Options: (1) during STOPPING with SAVE, Core allows only `git add` and `git commit` in `e.workdir`, no shell (Recommended: narrowest; a stopping run does not act); (2) allow the agent's full shell during the save window (rejected: a stopping run should not act). Recommendation: (1). Not yet in the owner questions file; parked here.

## 6. Not checked

- No tests run, no code run (as asked). Every "red test" above is a design, not a result.
- Claude Code's behaviour on a hook deny reason mid-run (does the model see the reason as feedback?) is not verified; it must be checked in BQ-2 with the real CLI, not assumed.
- Codex and pi adapters are not in `archeus/` at this commit; their outage behaviour is not checked.
- `archeus/core/application/executions.py` `record_handoff` continuation branch and `resources.py` `route_wait` were not read in full; the INFERRED points in section 1 depend on them.
- The router ignoring the breaker is from grep only (`archeus/core/routing`, `resources.py`), not from a full read of `router.py`.
- PV-28 and MR-4 (named in Q177 as the same acceptance family) were not read.
- The Herk and Saraev lines were read from the videos note (its caption-based record), not from the videos. The Herk 0:15-0:16 claim rests on the note's caption timing.
- `claude_sessions` handoff code was grepped, not read.
- Whether a SAVE request via the hook can run `git commit` under the execution's hook token and sandbox settings is not checked.

TIME-RECORD line for the coordinator (not written to the roadmap by this note): see hand-back.
