# V2 notes: WEAK code cites checked against base 4292ed1f (r73, card fyq1326)

Base: `4292ed1f` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1326`, branch `pv20-fyq1326`. HEAD checked as `4292ed1f` before editing (not stale).

Scope: the five PV-24 and PV-28 notes listed in the card. Only file:line cites into code in the body were checked. Cites that fyq1322 had already fixed (`(was :N` next to them, or an inline `[STALE at b07c4011` mark) were not counted again, except where listed below.

## Method

- Each `file:line` cite in a body section was matched against its named identifier (the backticked name in the same sentence) and read at 4292ed1f.
- Base for `(was :N at <base>)`: the latest anchor each note states, as fyq1322 did. Claim-lock, placement, mission-cards and task-fields: `5a498a8c`. Code-evidence: `d463035b`.
- Dated record blocks (everything above each note's first `##` heading: the "Re-anchored", "Dated check", "Checked" and "Base" paragraphs) were not edited and are not checked, as fyq1322 did. They hold 117 cites.
- Held by identifier (97 cites): the cite line or its +/-2 neighbours contains the identifier the sentence pairs with it. This is a mechanical check. These cites were not re-read one by one.
- Held by hand (34 cites): read against the sentence.
- Re-anchored (61 cites): the named code is at a new line. The cite was changed to the current line, with `(was :N at <base>)` after the closing backtick.
- Stale (4 cites): the code no longer says the claim. Marked `[STALE at 4292ed1f: <what the code says now, file:line>]`. The claim text was not reworded.
- Known stale examples from fyq1322 (regression): claim-lock `work.py:324` (lines 75, 158) moved to 328; `entities.py:1060` (line 54) moved to 1127; placement `entities.py:1040-1088` (line 76) moved to 1102-1150; code-evidence `work.py:341-342` (lines 137, 179, 236) moved to 345-346; code-evidence `work.py:324` (line 142) moved to 328. Not resolved: code-evidence `manager.py:566-584` (lines 166, 237) and `worker.py:225` (line 240), see Not checked. Code-evidence `entities.py:1110-1117` (line 244) held: the range covers `Task._FROZEN` at 1112.

## Counts

| Bucket | Cites |
|---|---|
| Body cites in scope (no `(was`, no fyq1322 mark, outside dated blocks) | 286 |
| Already marked by fyq1322 (`[STALE at b07c4011`), no action | 6 |
| Held by identifier, mechanical (not re-read one by one) | 97 |
| Held by hand | 34 |
| Re-anchored `(was :N at <base>)` | 61 |
| Stale, newly marked | 4 |
| Not checked | 84 |
| Dated record blocks (not in scope by design) | 117 |

Check: 6 + 97 + 34 + 61 + 4 + 84 = 286.

Difference from fyq1322's "446 WEAK": not reconciled exactly. This scan takes only `.py`, `.ts`, `.tsx`, `.js`, `.yml`, `.toml` and `.json` cites (no `.md` cites), skips `(was` cites, and counts dated blocks separately. fyq1322 counted by a different rule.

## Stale (new marks)

- `2026-12-pv24-claim-lock-board-design-note.md:58`: `entities.py:981` is the requirement/constraint origin error message; no `depend` on that line.
- `2026-12-pv24-claim-lock-board-design-note.md:129`: `manager.py:122`: the claim that `lost_after` and `start_timeout` are not read is stale; both are read in `manager.py:668-670` (`_watch`).
- `2026-12-pv24-claim-lock-board-design-note.md:130`: `manager.py:607-608` is the project-root check in `_workspace`; the exit collect is in `_watch` (`manager.py:682`).
- `2026-12-pv24-claim-lock-board-design-note.md:162`: `manager.py:606-608` is the project-root check in `_workspace`; the per-tick poll is `_watch` (`manager.py:652`, exit collect `:682`).

## Not checked

84 cites. The brief's "Not checked" bucket. Each one either has no anchor I could place with confidence, or the cited file/line was out of reach for this card. Nothing here is marked held.

- claim-lock (9): L88 `automations.py:269-275` (settle block not located; `_settle` is at `automations.py:283`); L98 `commands.py:542` (accept fire line); L102 `executions.py:684` (mapping in `lost()`); L102 `pv20.py:165` (path not read); L129 `manager.py:227-230`, `manager.py:1087-1088`; L136 `work.py:312-313` (PENDING filter line); L149 `planning/validate.py:263` (digest); L153 `guards.py:180-186`.
- placement (7): L43 `worker.py:593`; L54 and L103 `worker.py:601-629`; L65 `claude_sessions/proc.py:419`; L99 `worker.py:593`; L106 `pressure.py:115-120` and `:112-119` (cites another checkout).
- mission-cards (25): queries, generated.ts, Mission.tsx, Now.tsx, conversation.py, planner.py, routes.py, events.py and entities.py anchors (`queries.py:464`, `:53-56`, `:456-481`; `generated.ts:1266-1276`, `:738-742`; `Mission.tsx:400-413`, `:348`; `conversation.py:116-131`, `:250`; `planner.py:350`, `:66`, `:49`; `routes.py:144-146`; `entities.py:1042`, `:684-686`; `events.py:37-38`; `Now.tsx:454-487`, `:317`).
- task-fields (24): `engine.py:80-88` (overlap anchor ambiguous); `worker.py:233`, `:242`, `:243-247`, `:413`, `:484`, `:242-247`; `work.py:169`, `:270`, `:343-345`, `:110`; `planner.py:259`; `entities.py:1339`, `:1343`, `:218-221`; `reviewer.py:93`; `planning/validate.py:263-274`; `events.py:37`, `:39`; `executions.py:289`; `archeus/node/local.py:1303`; `manager.py:582`; `verification/worker.py:243-247`.
- code-evidence (19): `executions.py:286-289` (L122, L124), `:46-48`; `manager.py:554-563` (L130), `:566-584` (L166, L237; fyq1322 known stale, not re-read); `work.py:343-345` (L136 twice), `:110-111`, `:176-178`; `authorization.py:596-600` (L138, L178, L238); `entities.py:218-221` (L153, L218); `reviewer.py:93` (L156); `evidence.py:36-39` (L170); `worker.py:225` (L240, fyq1322 known stale, not re-read).

Four of these (task-fields L110 `work.py:169`, L112 `worker.py:242-247`, L112 `verification/worker.py:243-247`, code-evidence L156 `reviewer.py:93`) were not decided in this pass and are in the Not checked list above under their own lines.

## Not checked, outside this pass

- Dated record blocks (117 cites) are not checked by design, as fyq1322 did.
- Held-by-identifier cites (97) are not re-read one by one. The check is that the named identifier sits within +/-2 lines of the cite.
- Bare `:N` continuation cites (for example `:183`, `:860`) are not matched by the scanner and are not in any count above.
- Cites to `.md` files are not in scope for this card.

## r74 follow-up (fyq1333)

Base: `27f85cbf` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1333`, branch `pv20-fyq1333`. HEAD checked as `27f85cbf` before editing (not stale). Card fyq1333 took the cites fyq1326 left under "Not checked" and the four undecided ones. Edits are line-number and marker edits only; no prose claim was reworded. Re-anchored cites use `(was :N at <base>)`: 5a498a8c for claim-lock, placement, mission-cards and task-fields; d463035b for code-evidence (the bases each note states). Stale marks use `[STALE at 27f85cbf: ...]`.

Method: each cite was read at 27f85cbf together with the sentence that cites it. A moved line was found by its identifier (grep or the class or def name). Frontend cites (`clients/app/src/...`) were checked the same way. The count is per cite occurrence in the note (a cite that appears in the body and again in a sources list counts twice). The report's count of 25 for mission-cards did not reconcile with the note: the note holds more cites to the same files, so this pass checked all of them, in body lines 27-90 and in the sources list at lines 138-143 (64 occurrences). Section 8 (`Mission.tsx:348`, already stale-marked by fyq1322) and the `(was` cites re-anchored by fyq1322 were not re-counted.

### Counts (cite occurrences)

| Note | Checked | Held | Re-anchored | Stale |
|---|---|---|---|---|
| claim-lock (A) | 9 | 4 | 1 | 4 |
| placement (B) | 7 | 4 | 2 | 1 |
| mission-cards (C) | 64 | 15 | 40 | 9 |
| task-fields (D) | 35 | 8 | 27 | 0 |
| code-evidence (E) | 21 | 4 | 17 | 0 |
| Total | 136 | 35 | 87 | 14 |

Check: 35 + 87 + 14 = 136. The 4 undecided cites are in the task-fields and code-evidence rows (counted above).

### Stale list (what the code says now)

- claim-lock:88 `automations.py:269-275`: hold-reason check; `_settle` is at automations.py:283.
- claim-lock:98 `commands.py:542`: `accept` is at commands.py:551, its `accepted` fire at :557.
- claim-lock:129 `manager.py:227-230`: `_step` routes to `_watch` at manager.py:252 and :257.
- claim-lock:129 `manager.py:1087-1088`: `_reconcile_one` returns on `adapter is None` at manager.py:1182-1183.
- placement:99 `worker.py:593`: the unconfined check in `_review`; the review call is at verification/worker.py:588-634.
- mission-cards:40, :141 `conversation.py:116-131`: approval card is `approval_card` at conversation.py:212-223; :116-131 is `_idea`.
- mission-cards:41, :76, :141 `conversation.py:250`, and :41, :141 `:527`, `:540`: not `_card('mission', ...)` calls. Those calls are at conversation.py:363, :385, :404, :472, :691, :704.

### The four undecided cites

1. task-fields:110 `work.py:169` (`problems(commands=...)` call site): RE-ANCHORED to `work.py:170`, the `validate.problems` call. The claim stays a PV-28 proposal: `validate.problems` (validate.py:178) takes no `commands` argument yet.
2. task-fields:112 `worker.py:242-247`: HELD. The A6 block is still at verification/worker.py:243-247 and `cmds = [] if guarded` is at :244. The existing b07c4011 mark stays.
3. task-fields:112 `verification/worker.py:243-247`: HELD, same block.
4. code-evidence:156 `reviewer.py:93`: HELD. The acceptance loop is at :93 and `check` is printed at :94.

### Not checked

- Dated record blocks above each note's first `##` heading: out of scope, as in fyq1326.
- task-fields:85 "the base check at `:218-221`": `entities.py:218-221` is the empty `Entity._check` hook. The sentence does not say which base check it means, so the cite was left as it is.
- mission-cards:42 shorthand `:456-482` and `:484-485` (inside the Now.tsx paragraph, relative to the old CardRef range): not re-read.
- mission-cards section 9 UNVERIFIED items (`archeus/api/schemas.py`, the `generated.ts` generator, `clients/app/test`): not read, by design.
- `.md` cites (for example `ARCHEUS_V2_ASSISTANT_LAYER.md:502-507`): not in scope, as in fyq1326.
- Held cites were read at 27f85cbf against their sentence; the held count is what the code still says at this base.

### Notes for the owner

- placement:65 `claude_sessions/proc.py:419` was re-anchored to :431. Line 431 reads `/proc/stat` in `process_started_at` (boot time for process start), not a CPU or RAM load reader. The claim text was kept as written.
- claim-lock:129 `lost_after` and `start_timeout` are read in `_watch` at manager.py:668-670, as the existing stale mark says; the new stale mark is about the cite at :122 only.

Denials: none. Network: none. Tests: none run.

## r75 stale rewrites (fyq1334)

Base: `9ca1cd74` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1334`, branch `pv20-fyq1334`. HEAD checked as `9ca1cd74` before editing. The 14 cites marked `[STALE at 27f85cbf]` were each read at 9ca1cd74 together with their sentence. All 14 are REWORD: the design point holds and only the cite and its claim changed. Each marker is replaced by `(reworded at 9ca1cd74, was: ...)`. Markers at other bases (4292ed1f, b07c4011) were not in this card and are unchanged.

Placement:65 (the `proc.py:431` evidence bullet): grep at 9ca1cd74 over `archeus`, `claude_sessions`, `node` and `tools` for loadavg, LoadPercentage, psutil, cpu_percent, virtual_memory, GlobalMemoryStatus, /proc/meminfo, Win32_ and typeperf finds no host CPU or RAM reader. `proc.py:431` reads `/proc/stat` only for boot time in `process_started_at`. The claim was reworded, not marked DESIGN-IMPACT, because the note already lists the reader as a gap (not built); the start-gate design still needs that reader.

| note:line | decision | new cite |
|---|---|---|
| claim-lock:88 (`automations.py:269-275`) | REWORD | `archeus/core/application/automations.py:283` (`_settle`), called from `react` at `:216` |
| claim-lock:98 (`commands.py:542`) | REWORD | `archeus/core/application/commands.py:557` (`accept` fire; def at `:551`) |
| claim-lock:129 (`manager.py:227-230`) | REWORD | `archeus/core/execution/manager.py:252` (`_step` to `_watch`) |
| claim-lock:129 (`manager.py:1087-1088`) | REWORD | `archeus/core/execution/manager.py:1182-1183` (`_reconcile_one`, `adapter is None`) |
| placement:65 (`proc.py:431`, host load) | REWORD | no host load reader; `claude_sessions/proc.py:431` (`process_started_at`, boot time only) |
| placement:99 (`worker.py:593`) | REWORD | `archeus/core/verification/worker.py:588-634` (`_review`), unconfined check at `:593` |
| mission-cards:40 (`conversation.py:116-131`) | REWORD | `archeus/core/application/conversation.py:212-223` (`approval_card`) |
| mission-cards:41 (`conversation.py:250`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:41 (`conversation.py:527`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:41 (`conversation.py:540`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:76 (`conversation.py:250`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:141 (`conversation.py:116-131`) | REWORD | `archeus/core/application/conversation.py:212-223` (`approval_card`) |
| mission-cards:141 (`conversation.py:250`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:141 (`conversation.py:527`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |
| mission-cards:141 (`conversation.py:540`) | REWORD | `conversation.py:363`, `:385`, `:404`, `:472`, `:691`, `:704` (`_card('mission', ...)` calls) |

Count: 14 STALE cites (claim-lock 4, placement 1, mission-cards 9) plus the placement:65 check = 15 rows. Decisions: 15 REWORD, 0 DESIGN-IMPACT.

Also checked for the design points (not only the cite): the mission machine in `archeus/core/domain/states.py` (lines 77-122) has one COMPLETED edge, `REVIEWING -> COMPLETED` `accepted` (line 110), so "completes only through" still holds. The automation worker reaches `_settle` through `react` (`automations.py:209`), so the consumer claim still holds.

Not checked: the claim-lock:58, :130, :161, :162 and mission-cards:128 markers (other bases); the `.md` cites; the dated record blocks.

## r76 PV-23, PV-25..27 weak cites (fyq1335)

Base: `fe64de55` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1335`, branch `pv20-fyq1335`. HEAD checked as `fe64de55` before editing (not stale).

Scope: the six notes in card fyq1335: `2026-12-pv23-state-vocabulary-adr-draft.md`, `2026-12-pv23-state-vocabulary-design-note.md`, `2026-12-v2-pv23-task-state-vocabulary.md`, `2026-12-pv25-reports-as-data-design-note.md`, `2026-12-pv26-evaluator-rubric-design-note.md`, `2026-12-pv27-resource-gate-adr-draft.md`. Only file:line cites into code in the body (after each note's first `##`) were examined. Cites with `(was :N` or `[STALE` next to them were not counted.

## Method

- Each unmarked `file:line` cite was examined: the cited lines and the note sentence were read at `fe64de55`. A moved statement was located by grepping its identifier.
- Held (339): the cited lines still say the claim, or the cited range contains the element the sentence names.
- Re-anchored (117): `(was :N at <base>)` placed after the cite. Base is the one each note states for its unmarked cites: ADR `5a498a8c`, design note `aea88f21`, task-state note `b6022071`, PV-25 `cc16ede6`, PV-26 `982e2bfa`, PV-27 `a4fa52bb` (its latest anchor).
- Stale (11): `[STALE at fe64de55: <what the code says now>]`. The claim text was not reworded.
- A multi-number cite (`worker.py:352,369,425,565` in PV-27) was re-anchored as one cite, each number grepped.
- The ADR draft line 251 names `executions.py:49-51` twice; both were examined and counted.

## Counts

| Note | Checked | Held | Re-anchored | Stale | Not checked |
|---|---|---|---|---|---|
| ADR draft | 86 | 51 | 30 | 2 | 3 |
| Design note | 69 | 42 | 24 | 2 | 1 |
| Task-state note | 96 | 89 | 1 | 6 | 0 |
| PV-25 note | 77 | 46 | 31 | 0 | 0 |
| PV-26 note | 102 | 86 | 16 | 0 | 0 |
| PV-27 ADR draft | 41 | 25 | 15 | 1 | 0 |
| Total | 471 | 339 | 117 | 11 | 4 |

Check: 339 + 117 + 11 + 4 = 471.

## Stale list

- ADR draft line 66, `archeus/core/application/conversation.py:716`: the line is a feedback title check, not a reply to the user.
- ADR draft line 139, `archeus/core/execution/manager.py:1240`: the line is code (`pid, create_time = getattr(...)`), not a comment.
- Design note line 15, `archeus/core/application/conversation.py:716`: same as the ADR draft line 66.
- Design note line 79, `archeus/core/domain/entities.py:1181-1182`: validates `failure_class`; there is no successor field in `entities.py`.
- Task-state note lines 156-161, the old (left) cells of the comparison tables: `entities.py:861` (autonomy_profile), `entities.py:1088` (policy_missing), `entities.py:1210` (comment), `entities.py:1013-1026` (`_TYPED`/`_MIN1`/`_FROZEN` of another entity), `manager.py:945` (`_facts`), `manager.py:57` (docstring). The right (current) cells held.
- PV-27 ADR draft line 72, `archeus/core/verification/evidence.py:127`: `check.update(result='pass', ...)`; `evidence.py` has no held-by-gate path.

## Not checked

- ADR draft line 72, `archeus/core/application/executions.py:733`: quotes a cite of R62 (`docs/research/2026-12-v2-doc-audit-r61.md`); the sentence reports another document's cite, so it is left as quoted.
- ADR draft line 90 and design note line 132, `archeus/core/execution/manager.py:246` (disarmed row): the first cite in a table row of several lines. The disarmed stop lines are `manager.py:959`, `:969` and `:1194`; the owner-check line the row names (Q7) was not located.
- ADR draft line 139, `archeus/core/execution/manager.py:1244`: the sentence says it is the call that sets binding and disarmed. Line 1244 is `if adapter is UNCONFIRMED:`; the set-at call was not located.
- Not checked, outside this pass: bare `:N` shorthand (a line number with no file name in the same cite, for example `:302-303` or `:1346-1347`). About 680 matches across the six notes by a rough count. Also the dated record blocks above each note's first `##` (not edited, as in r73).

## r77 stale rewrites (fyq1337)

Base: `1c57ebfc` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1337`, branch `pv20-fyq1337`. HEAD checked as `1c57ebfc` before editing. `git diff fe64de55 1c57ebfc` is empty for the code files cited here, so the STALE lines still hold at this base.

Scope: the 11 `[STALE at fe64de55]` markers in the PV-23 and PV-27 notes, and the three cites fyq1335 could not locate (ADR 90 and design 132 `manager.py:246`, the disarmed row; ADR 139 `manager.py:1244`, the set-at call). Decisions: REWORD (the design point holds, the sentence now says what the code does, marker replaced by "(reworded at 1c57ebfc, was: ...)"); RE-ANCHOR (same element, new line, "(re-anchored at 1c57ebfc, was: ...)"); DESIGN-IMPACT (none).

| note:line | decision | new cite |
|---|---|---|
| ADR draft:66 | REWORD | `archeus/core/application/conversation.py:1013` (`directive`, terminal test that replies and writes nothing) |
| ADR draft:139 | REWORD, set-at re-anchored | `archeus/core/execution/manager.py:1192-1194` (`_reconcile_one`, `stop_reason='disarmed' if disarmed else 'binding'`) |
| ADR draft:90 (disarmed row) | RE-ANCHOR (was not located) | `manager.py:266` (`_first` disarm refusal); `:1194` replaces `:1244` |
| design note:15 | REWORD | `archeus/core/application/conversation.py:1013` (`directive`) |
| design note:79 | REWORD | `archeus/core/application/executions.py:891-899` (`record_handoff`, continuation Execution) |
| design note:132 (disarmed row) | RE-ANCHOR (was not located) | `manager.py:266` (`_first`) |
| task-state:156 (left cell) | RE-ANCHOR | `entities.py:922` (Mission state field) |
| task-state:157 (left cell) | RE-ANCHOR | `entities.py:1155` (Task state field) |
| task-state:158 (left cell) | RE-ANCHOR | `entities.py:1277` (Execution state field) |
| task-state:159 (left cell) | RE-ANCHOR | `entities.py:1075-1086` (STOP_REASONS) |
| task-state:160 (left cell) | RE-ANCHOR | `manager.py:1030` (policy_missing stop) |
| task-state:161 (left cell) | RE-ANCHOR | `manager.py:61` (`_NOW`, breaker list) |
| PV-27 ADR draft:72 | REWORD (proposal, no held path in code) | `archeus/core/verification/evidence.py:126-129`; existing `held: True` return at `archeus/core/application/verification.py:394` (a mission hold, not a gate hold) |

Not changed, left for the owner or a later card:
- Design note:132 still lists `:1240` in the disarmed row. Per the ADR 139 marker it is code, not a comment. It was not one of the brief's three cites.
- The disarmed rows in ADR:90 and design:132 keep `:394, :431, :874, :884, :1099` unchecked.
- ADR draft:231 carries a `[STALE at b07c4011]` marker (test_s18 pin). It is outside the fe64de55 set and was left as is.

## r78 V2 plan cites (fyq1338)

Base: `a2dd9970` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1338`, branch `pv20-fyq1338`. HEAD checked as `a2dd9970` before editing (not stale).

Scope: the code cites into `archeus/`, `claude_sessions/` and `clients/` with a line number in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, read at a2dd9970 together with their sentence. Each moved identifier was grepped. Only line numbers and markers were edited.

Counts (cite occurrences):

| Section of the plan | Checked | Held | Re-anchored | Stale |
|---|---|---|---|---|
| Gap table, rows 70, 75, 77 | 3 | 1 | 0 | 2 |
| Section on SPA capture and CSP (line 377) | 1 | 1 | 0 | 0 |
| Harness and tool bullets (lines 455, 456) | 2 | 1 | 0 | 1 |
| Corrected row 723 | 1 | 1 | 0 | 0 |
| Task gap table, rows 727-729 | 7 | 2 | 5 | 0 |
| Total | 14 | 6 | 5 | 3 |

Check: 6 + 5 + 3 = 14. Stale count includes line 455, which was also re-anchored (`now line 215` to `now line 219`, marked `(was :215 at a2dd9970)`).

Rows 727-729 carry `(was :891-938 at ec218cb5)` from an earlier base. The Task cite `entities.py:1102-1149` was checked anyway, because the brief names it as the drift example: `Task` now spans 1102-1186 (its state field is at `:1155`, the next `@entity` is `Execution` at `:1187`). The sentence "no base field" still holds: `base_revision` exists only on another entity (`entities.py:1446`).

Re-anchored (`(was :N at a2dd9970)`):
- `entities.py:1102-1149` to `1102-1186`, rows 727, 728, 729.
- `Execution.seed_revision` `:1030` to `:1264` (row 727).
- `dispatch_task` `work.py:318` to `work.py:328` (row 727).
- Line 455, `adapter.py` `now line 215` to `now line 219` (also stale, below).

## Stale list (what the code says now)

- Row 70, `adapter.py:117-126`: the tool allowlist is built by `tool_argv` (`archeus/harnesses/claude_code/tools.py:110`), called at `archeus/harnesses/claude_code/adapter.py:219`. Lines 117-126 parse stream results. The sentence "were never built" no longer matches the code. Claim not reworded.
- Row 77, `entities.py:698`: line 698 is the `Relation.source_kind` check. `class Message` is at `archeus/core/domain/entities.py:746`. No `modality` field exists in `archeus/`. The claim (no modality field) holds; only the cite is wrong.
- Line 455, `adapter.py` bullet: `tools.tool_argv` (`tools.py:110`) passes the `--tools` allowlist, so "passes no tool allowlist" no longer matches. `--add-dir` is not found in `archeus/` (held).

Owner note: rows 70 and 455 now describe a state the code has already changed from. Reword is the owner's call; this card only marks them.

## Not checked

- `ARCHEUS_V2_ASSISTANT_LAYER.md:330` `gui_qt.py`, `:511` `entities.py`, `:670` `adapter.py`, `:675` `harnesses/hook.py`, `:455` (`adapter.py` bullet head): file name with no line number, nothing to check.
- `:99` `pyproject.toml`, `:3` `mkdocs.yml`: no line number, outside the archeus/claude_sessions/clients scope.
- `:484` and `:689` `tools/v2_research/a0a_bench.py:224-225`, `:125-126`: under `tools/`, outside the scope.
- `.md` cites (for example `2026-12-pv28-mission-cards-design-note.md` section numbers, `docs/research/...` paths): not in scope.
- Frontend cites (`clients/app`, `web/app.js`): the plan has none with a line number.
- The dated, owner-answer and decision text was not edited.

Denials: none. Network: none. Tests: none run.

## r79 r65 gaps and V2 plan rewrites (fyq1339)

- ADR draft `docs/research/2026-12-pv27-resource-gate-adr-draft.md`: new section "Open design gaps (Codex r65, 2026-12-10)" with three PROPOSED entries (r65-1 cap survives unblock; r65-2 verification hold uses the ERROR path; r65-3 gate misses the confined path). "(see Open design gaps r65-N)" added after the cap sentence of Decision 5 (r65-1) and after the held-check sentence of Decision 2 (r65-2, r65-3). No other existing decision text changed.
- Codex r65 cites, read on 08349058: commands.py:526, entities.py:1413, worker.py:165, worker.py:320, application/verification.py:284, p13-design-gate.md:174, pv20-execution-isolation-design.md:581 all hold. evidence.py:135 corrected to :136-137 (the CONFINED_VERIFIER guard; :135 is the docstring).
- V2 plan row 70: statement reworded. The tool allowlist is built by `tool_argv` (tools.py:110, called at adapter.py:219). Marker replaced (was: tool allowlists were never built). "(built: tools.py:110)" added to the implementation-boundary cell; row kept.
- V2 plan row 77: cite re-anchored to `archeus/core/domain/entities.py:746` (class Message), was :698 at a2dd9970. STALE marker removed. Claim (no modality field) unchanged.
- V2 plan line 455 (adapter.py bullet): "passes no tool allowlist" reworded to the `--tools` allowlist built by `tool_argv` (tools.py:110). Marker replaced (was: passes no tool allowlist). The `--add-dir` statement unchanged.
- Owner: rows 70 and 455 now describe a state the code has moved on from. Their phase and status stay the owner's call.

## r80 PV-27 ADR cites (fyq1344)

Base: `1de4cb65` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1344`, branch `pv20-fyq1344`. HEAD checked as `1de4cb65` before editing (not stale).

Scope: the code cites in the body of `docs/research/2026-12-pv27-resource-gate-adr-draft.md` (line 40 to the end: Context, Decision, Alternatives, Consequences, Test names, Open questions, Open design gaps). The dated header records (lines 1-38) were not checked; see Not checked.

## Method

- Each cite was read at `1de4cb65` together with the sentence that cites it. A moved line was found by grepping its identifier. The frontend cite (`clients/app/src/state/present.ts`) was checked the same way.
- A multi-number cite (`worker.py:354,371,428,568`) counts as one cite.
- Held: the cited lines still say the claim.
- Re-anchored: `(was :N ...)` placed after the new cite. Where the ADR text gave no base for the old line, the marker says `base not recorded`. The bases the ADR does state are kept (`a4fa52bb`, `5a498a8c`, `15136d82`, `34f2826c`).
- Stale: none. No claim was reworded and no decision or owner text was changed.
- Wrong anchor found: `executions.py:206` (the breaker cite in Context 3) is `spawn_wait`. The breaker's `'spawn'` test is at `:121` (`spawn_streak`, read by `breaker_state` at `:197-198`) and `:147`. Both re-anchored.

## Counts

| Bucket | Cites |
|---|---|
| Checked (body code cites) | 84 |
| Held | 55 |
| Re-anchored `(was :N ...)` | 29 |
| Stale | 0 |

Check: 55 + 29 + 0 = 84.

## Stale list

None at 1de4cb65.

## Re-anchored (main moves)

- `work.py`: `dispatch_task` `:328-381` held; `new_execution` `:381` (was :377); `unblock_at` `:357-360` (was :353-356).
- `engine.py`: `_admit` `:293-302` held; `spawn_wait` call `:301` (was :285).
- `manager.py`: `_spawn` `:278-472` (was :256-432); `_workspace` call `:330` (was :307-320); `prepare_process` `:413`; disarm check `:420`; `record_process` `:467`; second disarm `:469`; `_paused` `:955-963`; `_awaiting` `:965-978`; `_resume` `:980` (was :908 in Decision 1); `_ceilings`/`_ceiling_of` `:1013-1046` (stop at `:1043`).
- `executions.py`: `refuse` `:346-381`; abandoned branch `:362-364`; discarded `:365-366`; breaker `:121`, `:147`; `spawn_wait` filter `:212`.
- `entities.py`: field validator `_CHOICES` loop `:182-185`; `stop_reason` choices `:1198` (was :1131).
- `proc.py`: second `/proc` read `:431` (was :419; `/proc/stat`).

## Not checked

- Dated header records, lines 1-38 (about 40 code cites in the "MOVED", "OK", "REMOVED" and "Citation check" records): these are records of earlier re-anchors, not live cites. Left as written, as in r73. Live-looking claims in them not checked: `commands.py:239` and `executions.py:869` (fail-closed rule, line 22); `resources.py:673` (`route_wait`, line 29); `engine.py:297` (line 29).
- Doc cites, not code (out of scope for a code cite check): `docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md:531` and `:650`; `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506`; `docs/research/2026-12-pv28-task-fields-design-note.md:60`; `docs/architecture/decisions/ADR-0049.md:122-128`; `docs/research/2026-12-agent-coordination-research.md:61`; `docs/architecture/p13-design-gate.md:174`; `docs/architecture/pv20-execution-isolation-design.md:581`; `owner-questions-r55.md` and the review and triage files under `D:\Archeus\.collab`.
- `archeus/node/isolation.py:2324` is a docstring, not a comment as the ADR (Decision 5 Signals) says. Held on the line; the wording was not changed (owner text).

## r81 r66 gaps (fyq1345)

Date: 2026-12-10. Base 71f9a62b (staging head). Source: Codex design-v2-r66 (`D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r66-reports-as-data.md`), triage `D:\Archeus\.collab\runs\triage-codex-design-v2-r66.md`.

Cites checked at 71f9a62b, all held (no line moved): `verification/worker.py:236-242` (confined route), `:306-309` (confined record), `:540-565` (guarded mission verification), `domain/guards.py:196-207` (`verified`), `application/verification.py:202-203` (criterion index), `verification/reviewer.py:20-25` (schema), `:66-70` (`check`). P13 §8.1 and isolation §3.9 read; both support the r66-1 gap.

Changed:
- `docs/research/2026-12-pv25-reports-as-data-design-note.md`: "(see Open design gaps r66-1)" added after §2c isolated-execution bullet and after the §3e sentence; new section "Open design gaps (Codex r66, 2026-12-10)" with r66-1 at the end.
- `docs/research/2026-12-pv26-evaluator-rubric-design-note.md`: "(see Open design gaps r66-N)" added after §3b items 3 and 4, after the §3b model-judgement refusal sentence, after the §3b `changes_present` sentence, after §5 risk 2 and after PV26-Q8; new section "Open design gaps (Codex r66, 2026-12-10)" with r66-2, r66-3, r66-4 at the end.
- No other text edited. Both notes stay DRAFT.

Note bases: both notes cite older bases (`cc16ede6`, `982e2bfa`). Their `worker.py` line numbers differ from 71f9a62b; this card did not re-anchor them.

## r83 r67 gaps (fyq1347)

Date: 2026-12-10. Base `5d0bbdc1` (staging head, worktree `pv20-fyq1347`). Source: Codex design-v2-r67 (`D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r67-claim-board.md`), triage `D:\Archeus\.collab\runs\triage-codex-design-v2-r67.md`.

Cites checked at `5d0bbdc1`: `verification/worker.py:235-246` and `:407` (held; the command list is at `:244`, not `:242`), `engine.py:275` and `:319` (held; the return is at `:276`), `application/work.py:336` (held), `planning/validate.py:270` (held), `application/authorization.py:585` (held).

Changed:
- `docs/research/2026-12-pv24-claim-lock-board-design-note.md`: "(see Open design gaps r67-2)" added after the §3b "No state change" sentence; new section "Open design gaps (Codex r67, 2026-12-10)" with r67-2 at the end.
- `docs/research/2026-12-pv28-task-fields-design-note.md`: "(see Open design gaps r67-1)" added after the §3 command-list sentence and "(see Open design gaps r67-4)" added after the §5 rollback sentence; new section "Open design gaps (Codex r67, 2026-12-10)" with r67-1, r67-3 and r67-4 at the end.
- No other text edited. Both notes stay DRAFT. Nothing here is decided: each gap is a PROPOSED item for the owner.
## r82 PV-25 and PV-26 cites (fyq1346)

Base: `397f6b92` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1346`, branch `pv20-fyq1346`. HEAD checked as `397f6b92` before editing (not stale).

Scope: every code cite in the body of `docs/research/2026-12-pv25-reports-as-data-design-note.md` (base `cc16ede6`) and `docs/research/2026-12-pv26-evaluator-rubric-design-note.md` (base `982e2bfa`), including the cites already re-anchored by fyq1322 and fyq1335, the bare line numbers in the same sentences, and the r66 gap cites written by fyq1345 (`verification/worker.py:236-242`, `:306-309`, `:540-565`, `domain/guards.py:196-207`, `application/verification.py:202-203`, `verification/reviewer.py:20-25`, `:66-70`). Each cite was read at `397f6b92` with its sentence. A moved line was found by its identifier.

Method and marks: moved cites use `(was :N at <base>)` after the cite, where `<base>` is the base the note states for that cite (`cc16ede6` for PV-25, `982e2bfa` for PV-26). A wrong anchor (the cited line is not the element the sentence names) was re-anchored to the right element. Stale marks use `[STALE at 397f6b92: <what the code says now, file:line>]`. No claim was reworded. Decisions, proposals, gap entries and owner text were not changed.

Counts (cite occurrences; bare line numbers tied to a named cite counted separately):

| Note | Checked | Held | Re-anchored | Stale |
|---|---|---|---|---|
| PV-25 (base cc16ede6) | 106 (85 file:line, 21 bare) | 75 | 31 (10 file, 21 bare) | 0 |
| PV-26 (base 982e2bfa) | 136 (117 file:line, 19 bare) | 94 | 41 (26 file, 15 bare) | 1 |
| Total | 242 | 169 | 72 | 1 |

Check: 75 + 31 = 106; 94 + 41 + 1 = 136; 169 + 72 + 1 = 242.

Stale list:
- PV-26 section 3b, the sentence "The only exit in code is a user review": `application/verification.py:583` is the "a review needs REVIEWING" refusal in `record_review`; the user-device branch is at `application/verification.py:586-587`. Marked `[STALE at 397f6b92 ...]` in place; claim not reworded.

Wrong anchors corrected (re-anchored to the named element): PV-25 check name `evidence.py:112` (def line) to `:117` (the name key; format at `:109`); PV-26 advisory-finding quote `reviewer.py:27-30` (PREFIX lines) to `:100-102`; PV-26 `commands.py:89` (mission creation) and `:267` (review fact) to `:277` (the REPLANNING decision list); PV-26 `entities.py:1685-1686` (Harness.enforcement) to `:1800` (`CONTEXT_OPT_INS`, which holds `review_rules`).

Re-anchored, both notes (main moves): `worker.py` review path (`_review` body and call) +3 to +4 lines, `_run_and_record` +2, `_verify_mission` +3, `_tree_check` +3 (to `:512-520`), `record_review` -2 (accept/changes branches to `:608-611`); `evidence.py` `changes_check` to `:183-197`, `weakening_check` to `:340-376`, `reported_model` docstring to `:380-381`, `run_commands` to `:133`, `_clip` uses to `:318`, `:326`; `node/local.py` `CHECK_OUTPUT_KEEP` to `:88`; `work.py` `record_exit` to `:396-409`; `executions.py` `spawn_breaker` to `:195-199`; `context/assemble.py` review exclusion to `:102-103`; `knowledge.py` review sourcing to `:409`; `automations.py` `independent` read to `:493`; `Review` entity sub-lines (`_CHOICES` `:1510`, `_MAX_LEN` `:1509`, fields `:1522-1527`, `_check` `:1536-1539`).

Held without change (checked at 397f6b92): PV-25 and PV-26 `states.py:107-111`, `guards.py:196-207`, `guards.py:220-225`, `guards.py:256-259`, `commands.py:544-560`, `calls.py:44`, `calls.py:141-162`, `calls.py:185-196`, `reviewer.py` schema, `check`, `rules`, `prompt`, `independent`, `worker.py:138`, `181-188`, `verification.py:41`, `56-68`, `411-416`, `574-613`, `knowledge.py:27`, `397-429`, `passes.py:336`, `340-349`, `352`, `366`, `entities.py:890`, `1022`, `1191`, `1220`, `1453-1455`, `1467`, `1505`, `1577`, `local.py:1442`, `1455`, `executions.py:521`, `561`, `891`, `verification/worker.py:236-242`, `306-309` (r66-1), `540-565` (r66-2, r66-3), `application/verification.py:202-203` (r66-3).

Not checked:
- Doc cites, not code (out of scope, as in r73): `owner-answers-r59.md:63`, `:66` (PV-25, PV-26), `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows and legend lines, `docs/research/2026-12-agent-coordination-research.md` lines, `docs/research/2026-12-v2-notes-consistency-r63.md:39` (R63-05), `docs/research/2026-12-pv24-pv26-placement-note.md` sections, `docs/architecture/p13-design-gate.md` section 8.1, `docs/architecture/pv20-execution-isolation-design.md` section 3.9, `docs/research/2026-12-v2-owner-decisions-index.md`.
- Historical numbers in `(was :N at <base>)` marks: only the current anchor was read at `397f6b92`; the old-base numbers were not re-read at their bases.
- Negative and search claims in the notes ("no guard reads `independent`", "no code compares the verdict with the checks", "no rubric file found", "no PV-26 row"): the cited lines were read; the searches were not re-run at `397f6b92`. Known: `independent` is read at `automations.py:493`, `application/verification.py:600` and `:612`, `engine.py:267` and `:353`, `verification/worker.py:632`; none of these is a guard.
- Bare `:N` shorthand not tied to a named cite in the same sentence (as in r73): not checked.
- Sentences that describe behaviour past the cited lines (for example the fail path after a `fail` check, the replan-budget end state, the lesson prompt wording): not traced; the cited lines only were checked.
- Frontend cites (`clients/app`, `web/app.js`): none in either note.

DENIALS: none. TESTS: none run. NETWORK: none.

## r84 r68 gaps (fyq1348)

Card fyq1348 (base `0161ce69`). Codex r68 rows on the PV-23 state vocabulary, written as proposals only; nothing decided.

- `docs/research/2026-12-v2-pv23-task-state-vocabulary.md`: new section "Open design gaps (Codex r68, 2026-12-10)" at the end, with entries r68-1 (Mission FAILED not terminal), r68-2 (PLANNING and REPLANNING hold a planner question in place, shown as working) and r68-3 (ENDED_REJECTED also covers expired and superseded approvals). Existing text not edited.
- `docs/research/2026-12-pv23-state-vocabulary-design-note.md`: "(see Open design gaps r68-N)" tags only, after the PLANNING and REPLANNING rows and their summary cell (r68-2), the ENDED_REJECTED row and the rejected summary cell (r68-3). No text changed.
- ADR draft: no tag. It maps no PLANNING, REPLANNING or ENDED_REJECTED sentence that a gap contradicts. The r68-1 contradiction sits in the task-state note section 10 and in parked Q123, outside this card.
- Cites re-checked at `0161ce69`: states.py:103, :115; planning.py:100-110; attention.py:84-90; executions.py:706-709 and :943-954; state-machines.md:226-230; p11-design-gate.md:253; owner-questions-r55.md:1443. All held, no correction.

## r85 r69 gaps and r74 corrections (fyq1357)

Base `a61cc1f9`, worktree `D:/archeus-worktrees/pv20-fyq1357`, branch `pv20-fyq1357`. HEAD checked as `a61cc1f9` before editing (not stale). Every cite below was opened on that base. OK = the claim is on the cited line (or within the cited block); CORRECTION = the cite was wrong and a dated line was added under the sentence in the note.

- `docs/architecture/decisions/ADR-0050.md:34`: OK. "closes when the act ends".
- `archeus/core/application/conversation.py:186-195`: OK. Lines 186-187 store the supplied text as a user `Message`; lines 192-195 are the `create == 'mission'` branch.
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:276`: OK. Section 3.1 row "Interruption" (generation guard; recovery after a device change).
- `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:105` (cited by r69-1): CORRECTION. Line 105 is the "## 7. Risks and failure modes" heading. The act cap of 30 s (Q-A1-3) is at `:102`. The r69 gap entries cite `:102`.
- `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:82` (cited by r69-2): OK. Test row 4: the transcript carries the activation id.
- `docs/research/2026-12-v2-microphone-threat-entry-draft.md:64`: OK. Row "Capture without consent" (push-to-talk, indicator, 30 s cap). Tag added.
- `docs/research/2026-12-pv21-wake-word-design-note.md:86`: OK. Test row 4 "activation creates one user Message". Tag added.
- `archeus/core/engine.py:275-276` (cited by pv24-claim-lock:238 and pv28-task-fields:168): CORRECTION at pv24:238. The loop is 274-276: one start per tick. pv28:168 was not opened and not changed.
- `archeus/core/domain/entities.py:1075-1088` (pv23-design:202): CORRECTION. Lines 1075-1088 are the `STOP_REASONS` list. The `stop_reason` field is at `entities.py:1240`.
- `archeus/core/execution/manager.py` `boot` (pv24-claim-lock:3 and :7, cited as `:1036`): CORRECTION. `def boot` is at line 1067.
- `archeus/core/verification/worker.py:208-209` (pv28-task-fields:42): CORRECTION. Lines 208-209 are the mission-branch selection. The merge-base call is at `:210-211`. `_workspace_of` starts at `:194`.
- `archeus/core/verification/worker.py:210-211` (pv28-task-fields:109): OK.
- `D:\Archeus\.collab\runs\owner-questions-r55.md` Q131 (line 1472): OK. Q131 exists and asks for the three proposals.

Denials: none.

## r86 r70 gaps (fyq1359)

Base `b5a893a3`, worktree `D:/archeus-worktrees/pv20-fyq1359`, branch `pv20-fyq1359`. HEAD checked as `b5a893a3` before editing (not stale). Every cite below was opened on that base. OK = the claim is on the cited line (or within the cited block); CORRECTION = the cite was wrong and the new text uses the corrected line.

- `tools/v2_research/a0a_bench.py:35-38`: OK. :35 comment on `--no-network`, :36 `OFFLINE_ENV`, :37 `NET_LIMIT` (subprocess not covered), :38 `NATIVE_LIMIT`.
- `tools/v2_research/a0a_bench.py:630-669`: OK as a range. Sub-cites: :630-633 limit and `OPTS.update`, :634-635 plain path (returns `_run` with no env set), :637-656 guarded path, :660-669 `_run` (returns after the clip loop).
- `tools/v2_research/a0a_bench.py:660-673` (Codex r70-1): CORRECTION. `_run` ends at :669; nothing at :670-673. The new text cites :660-669.
- `tools/v2_research/a0a_bench.py:634-638` (Codex r70-3): CORRECTION. The bypass is the plain path at :634-635; `OFFLINE_ENV` is set at :637-638 only on the guarded path. The new text cites :634-635.
- `tools/v2_research/a0a_bench.py:643-647` (Codex r70-3, "restores environment"): CORRECTION. The restore loop is :642-646. The new text does not cite it.
- `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md:141`: OK. L2 "Configuration proof" (the launcher writes the effective environment).
- `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md:374-380`: OK. :376 "without `--no-network`, with the configuration as shipped", :377 "config. Note: `--limit 3`", :378-379 "Then idle for 10 minutes ... by letting the bench process exit", :380 "Look at:". Tags added: r70-3 at :377 (the sentence runs from :376), r70-1 at :379.
- `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md:405`: OK. "if the log is off or unreadable, L4 is not measured and L5 is the only proof for the child." Tag r70-2 added.
- `docs/research/2026-12-pv14-telemetry-off-verification-design-note.md:201`: OK. Step 3 "Idle: 10 minutes". Section 4.4 starts at :193; step 4 "Stop" (wait 30 s) is at :202. Tag r70-1 added.
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:418`: OK. XR-9 heading "telemetry off and verified".
- `D:\Archeus\.collab\runs\owner-questions-r55.md` Q133 (line 1484): OK. Q133 exists with the three proposals (a), (b), (c).

Denials: none.

## r87 r71 gaps (fyq1361)

Base `6262eb1b` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1361`, branch `pv20-fyq1361`. HEAD checked as `6262eb1b` before editing (not stale).

Every cite below was opened on that base. OK = the claim is on the cited line (or within the cited block). CORRECTION = the cite was wrong and the new text uses the corrected line.

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:169`: OK. "Security boundary: nothing spoken that the screen would not show."
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:184`: OK. A3a "The **tray** (the mark's state from `/v1/status`, ADR-0027)".
- `docs/research/2026-12-pv4-spoken-output-design-note.md:67`: OK. Section 4 threat-model blockquote starts here. The mitigation "speak only the payload the client renders" is at :71; the pointer is added at :72.
- `archeus/core/application/attention.py:64`: OK. `for r in rows.where(conn, entities.Approval, state PENDING)`: the approval list is read when the function is called.
- `docs/research/2026-12-pv5-tray-hotkey-design-note.md:74`: OK. "Tray (process level):" starts the tray acceptance list (:74 to :78); it has no Core-loss or restart case.
- `docs/architecture/decisions/ADR-0027.md:15`: CORRECTION. The word "hollow" (the disconnected mark) is at :14; "when disconnected" is at :15. The new text cites :14 to :15.
- `archeus/cli/gui.py:200-205`: OK as a range. `attention()` is defined at :198; `except (client.CoreError, TimeoutError)` at :204 and `return None` at :205.
- `claude_sessions/gui_qt.py:244-250`: OK as a range. `refresh()` at :246, `n = shell.attention()` at :247, `tray.setIcon(alert if n else plain)` at :248. The new text cites :247 to :248.
- Extra, for the r71-1 row (no note entry): `tools/v2_research/a0b_bench.py:188-189`: OK. The loop breaks on a TimeoutError record; the test is `tests/v2_research/test_a0b_harness.py:143`.

The earlier sections are unchanged: r84 (`## r84 r68 gaps (fyq1348)`) and r85 (`## r85 r69 gaps and r74 corrections (fyq1357)`). This r87 section sits after the r86 section.

Denials: none.

## r88 PV-9 truncation inventory (fyq1364)

Base `2eba6fbf` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1364`, branch `pv20-fyq1364`. HEAD checked as `2eba6fbf` before editing (not stale). Edited: the PV-9 note (dated lines, re-anchors, the new H5 row, the PROPOSED line) and this section only. Every row of the PV-9 note was opened at base. Verdicts: OK = the cite holds; RE-ANCHORED (old -> new); STALE; CORRECTED (a dated line was added in the PV-9 note). Old numbers are the ones the note gives.

Rows (PV-9 note section 2; 45 kept sites, the same count as owner question Q60):
- R1 `recall.py:309` -> :314 (budget test, `continue` at :318); `:331` -> :336; `:368` -> :374; `:553` OK; `:547` -> :544 (`retrieve` signature); `gui_api.py:2384` -> :2396 (clamp); `memory.py:2089` -> :2119 (`ask_memory`, 1800); `main.py:45` OK; `main.py:46` OK; `recall_hook.py:64-69` -> :65 (retrieve) and :80 (additionalContext).
- R2 `recall.py:553` OK; `:557` -> :559; `:561` -> :563; hop-2 cite `:567` added.
- R3 `recall.py:347` -> :352; `:351` -> :356.
- R4 `recall.py:300` -> :305.
- R5 `recall.py:643` -> :649; `:678` -> :684.
- D1 `memory.py:2020-2022` -> :2050-2051; `build_digest_micro` `:1946` -> :1976; `max_tokens=250` `:1946` -> :1976; `write_memory_block` call `:2070` -> :2100; `claude_md.py:192` OK.
- D2 `memory.py:1974` -> :2004; `:1995` -> :2025; `_clip` `:1920` -> :1950.
- D3 `memory.py:1976-1978` -> :2006-2009.
- D4 `memory.py:1760` -> :1781 (def :1763); `repo_summaries` `:1488` -> :1509.
- C1 `claude_md.py:1044-1045` OK; `sessions.py:335` OK.
- C2 `claude_md.py:1027` OK.
- C3 `claude_md.py:476` OK.
- C4 `claude_md.py:583` OK; `:1014` OK.
- C5 `loops.py:698` -> :699; `:71` OK; `write_journal_block` `:678` OK.
- C6 `loops.py:579`, `:580`, `:584`, `:585` OK; `:70` OK.
- P1 `loops.py:650` -> :647; CORRECTED: the code is `f.read(25000)`, not a slice of a string (same head cut, in characters).
- P2 `review.py:82` OK; `gather_guidance` caller `:202` OK.
- P3 `review.py:93` OK.
- P4 `review.py:25`, `:44`, `:195` OK.
- P5 `brief.py:276-278` OK; `scan_prompt` `:266` OK.
- P6 `brief.py:279-281` OK.
- P7 `brief.py:282` OK.
- P8 `lessons.py:85-90` OK; `:23`, `:24` OK; `:88` OK.
- P9 `passes.py:81`, `:187`, `:190`, `:191`, `:212`, `:222` OK.
- P10 `passes.py:226` OK; `:83` OK.
- P11 `passes.py:348-349` OK; `:85` OK.
- P12 `reviewer.py:58-60` OK; `:41` OK.
- P13 `reviewer.py:61-62` OK; `:41` OK.
- P14 `reviewer.py:102` OK.
- P15 `reviewer.py:105` OK.
- P16 `reviewer.py:117` OK.
- P17 `evidence.py:352`, `:225`, `:359-362` OK.
- P18 `evidence.py:368`, `:221`, `:224` OK.
- P19 `evidence.py:264` -> :265; `:222` OK.
- P20 `assemble.py:247`, `:40` OK; `:251-256` OK (the L0 candidates are at :251-254).
- P21 `assemble.py:407` OK.
- H1 `context_inject.py:102` -> :236. CORRECTED: "the transcript body is not cut (:107-111)" is contradicted by `context_inject.py:239` (`_hand_off_body`, cut since fyq1211); dated line added under H1, the H1 claim kept as written.
- H2 `memrules.py:121`, `:23` OK.
- H3 `outputstyles.py:117`, `:123-131`, `:130`, `:146`, `:332-334` OK.
- H4 `agents.py:1104`, `:1115` OK; `gui_api.py:3817` -> :3829 (the `parse_sharpened` write; :3817 is an unrelated RuntimeError).
- H5 NEW (row added, next free H number): `context_inject.py:239`, `:190-220`, `:26`, marker `:217-220`, hand-off write `:244`, `:246-249`.
- S1 `worklog.py:241-245` -> :260-263.
- S2 `worklog.py:240` -> :248 and :259.
- S3 `worklog.py:228` -> :236; `:231` -> :237-239; `:245` -> :264.
- S4 `worklog.py:51` -> :54; `:81` -> :84; `CAP` `:26` OK.
- S5 `lessons.py:152-156` OK.

Section 2.7 (dropped list and not-traced):
- `conversation.py:344`, `:822` STALE: `:344` is `if target:`, `:822` is `if project_id is None:`; not reply-text cuts. `:1116-1125` now `setResourcePolicy` directive and `_with` (reply tuple, :1122); the reply-text cut was not located.
- `trace.py:47` OK (`_TEXT` at :28); `graph.py:421`, `:441`, `:599` OK (`EDGE_MAX` at :29); `output.py:15`, `:55` OK (`MAX_BYTES` at :18); `canonical.py:285`, `:343` OK.
- `gui_api.py:3234` -> :3247 (preview: `api_recall_preview`, budget and `log=False`); `:3360` -> :3372 (`automode.summarise`).
- `automode.py:204`, `:220` OK; `calls.py:160-162` OK; `llmcall.py:145` OK; `claude_md.py:1518` OK; `transcript.py:218`, `:233` OK.
- `context_inject.py:160` -> :295 (picker label).
- Not traced: `agentnudge_hook.py:96-100` OK (`_NAME_MAX` :56, `_MAX_SUGGEST` :61); `memory.py:883-896` OK as a range (cap use :917); `memory.py:1627` -> :1648 (`_INVALID_CAP` at :53).

Section 1 `memory.py:1916` -> :1947 (`tokens_estimate`).
Section 3: `recall.py:579` -> :384-385; `memory.py:2020` -> :2050; `worklog.py:241-245` -> :260-263; `assemble.py:247` OK; `lessons.py:89-90` OK; `lessons.py:152` OK.
Section 4 and Scope (doc cites): `ARCHEUS_V2_ASSISTANT_LAYER.md:486` (Scope) CORRECTED, PV-9 row is :492 (:486 is PV-3); `:378-381` CORRECTED, XR-5 is :385-388; owner decisions index `:40` -> :45 (RE-ANCHORED), and "names PV-9 only in the XR-5 row" CORRECTED (also Q60 row :638).
Dated header records (note lines 3 and 5) not edited and not checked, as in r73. Their current anchors: `build_digest_micro` :1976 (record said :1952), `_clip` :1950.

Marker text: the code writes `[... N earlier messages left out ...]`. The brief quoted it with one extra `...`; the note uses the code text.

Denials: none. Network: none. Tests: none run.

## r89 r73 gaps (fyq1367)

Base `d372e080` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1367`, branch `pv20-fyq1367`. HEAD checked as `d372e080` before editing (not stale). Edited: the PV-3 note (a new "Open design gaps (Codex r73)" section and one pointer at :104), the chat-confirm voice note (one pointer at :48), the PV-6 ADR draft (one dated correction line under :91), the owner decisions index (section 2.48 and the Status line), the owner paste pack (entry 10, Counts addendum, Checks line) and this section. Every cite below was opened at base. Verdicts: OK = the cite holds; CORRECTED = a dated line was added in the note named; STALE = out of date, not edited here.

Rows:
- PV-3 note `:102` (item 5, voice refusal reads body `modality`) OK.
- PV-3 note `:104` (limit: the client declares modality, the server cannot prove speech) OK; pointer added.
- chat-confirm note `:32` (stop card accepts a spoken word) OK.
- chat-confirm note `:48` (Prerequisite P-1, value from channel or principal) OK; pointer added.
- `archeus/api/routes.py:884` (`d = b.get('decision')`, route dispatches on body key) OK.
- `archeus/api/routes.py:1051` (`def _step_up_failed`) OK; docstring `:1054` (device and tokens not revoked) OK.
- `archeus/api/auth.py:277` (`class StepUpFailures`) OK; `LIMIT = 5` at `:286`, `WAIT_S = 900.0` at `:287`, doubling at `:326` OK.
- `.collab/runs/owner-answers-r52.md:429` (A-PIN-1206e, 15 min, doubling, audit) OK.
- `.collab/runs/owner-questions-r55.md:1497` (Q136) OK.
- PV-6 draft `:91` ("Five wrong proofs revoke the client (`auth.py:278`)"): CORRECTED (dated line added after it; sentence not rewritten). Its cite `auth.py:278` is STALE (LIMIT is at `:286`); the correction cites `:286`.
- PV-6 draft `:91` cite `routes.py:1005-1011` (`_with_step_up`): STALE (`_with_step_up` is at `:1020`, `decide_approval` at `:1006`; the draft's own MOVED note at its `:13` says so). Not edited.
- PV-6 draft `:50` ("Lockout after LIMIT = 5 wrong proofs", cite `auth.py:278`): no revoke claim, so no correction; cite STALE (`:286`). Not edited.
- PV-6 draft `:119` (every ASK needs a step-up PIN proof, cite `routes.py:1005-1011`): no revoke claim, so no correction; cite STALE as above. Not edited.
- `archeus/api/routes.py:779-780` (docstring of `rearm`: a wrong PIN "counts toward the same revocation as an approval's"): code docstring with the same stale claim. STALE; outside docs-only scope, not edited.

Denials: none.

## r90 r75 gaps (fyq1371)

Base `130971f9` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1371`, branch `pv20-fyq1371`. HEAD checked as `130971f9` before editing (not stale). Edited: the A1 endpoint latency design (one dated "Open design gaps (Codex r75)" section at the end, and one pointer at :123), the A0b harness design (one pointer at :39), the owner decisions index (section 2.49), the owner paste pack (entry 11, Counts addendum, Checks line) and this section. Every cite below was opened at base. Verdicts: OK = the cite holds; CORRECTED = a dated line was added in the note named; STALE = out of date, not edited here.

Rows (the Codex r75 review's cites, as the new section 2.49 and the A1 note use them):
- `tools/v2_research/a0a_bench.py:275` `_window_stream`: OK (def at :275; docstring "Design 3.3 leaves the method open" at :279). Its callers `faster_whisper_stream` (:297) and `whisper_cpp_stream` (:305): OK.
- `a0a_bench.py` `run_endpoint` at :587: OK.
- `a0a_bench.py:596` (r75-3, whisper.cpp labelled warm): OK as a location. The call starts at :596 and the `start=` expression that holds the whisper-cpp check is :597. The fix is in base: `9e7c1e49` is an ancestor of `130971f9`. No correction needed.
- A1 endpoint design `:122-123` ("no streaming adapter", not measured by chunked batch calls): OK. Pointer "(see Open design gaps r75-1)" added at the end of :123.
- A1 endpoint design `:155-158` (cold and warm; whisper.cpp cold on every clip, warm not measurable): OK. Codex cite `:157` holds.
- Layer doc `:101` (production phase "ready" only with four conditions, go-ahead at :105): OK.
- Layer doc `:176-178` (Evidence: "A2 is not ready until that probe report exists"): OK. The quoted interruption text runs :176-177 and the A2 readiness sentence ends at :178.
- A0b harness design `:39` (interruption baseline, adapter has no cancel operation, section 4 "Engine adapter shape" at :98): OK. Pointer "(see the A1 endpoint design, Open design gaps r75-2)" added after "so the engine cannot supply either event."
- Not opened: `tests/v2_research/test_a0a_stream_adapters.py:260` (cited by Codex r75-1, not in this card's list). The file exists; the line was not checked.

Denials: none.

## r91 r76 hand-off (fyq1381)

Base `a8268018` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1381`, branch `pv20-fyq1381`. HEAD checked as `a8268018` before editing (not stale). Edited: the PV-9 note (`docs/research/2026-12-pv9-truncation-sites-note.md`: row H6 after H5; two dated lines after the H5 paragraph; one dated PROPOSED paragraph after the 2026-12-10 measurement proposal) and this section. Nothing in `docs/architecture/` was touched. Verdicts: OK = the cite holds at base; CORRECTED = wording or cite fixed in the note named; NOT WRITTEN = the Codex row is NOT-REAL in the triage, so it was not written.

Rows (Codex r76 hand-off review, Phase A1):
- `claude_sessions/context_inject.py:194-197` (r76-1, input held whole before the cut): OK. `msgs = list(msgs)` at :194, redacted `bodies` at :195, `pieces` at :196-197. Dated line added in PV-9 after the H5 paragraph (`:108`-area, r76-1 line).
- `claude_sessions/transcript.py:39-45` (r76-1, accumulation): OK. `out = []` at :39, loop :40-44, `out.append(m)` at :44, `return out` at :45.
- `claude_sessions/context_inject.py:198-204` (budget loop, added to r76-1 line): OK.
- `claude_sessions/context_inject.py:26` (`_BUDGET_CHARS = 60_000`): OK.
- `claude_sessions/context_inject.py:190-220` (`_hand_off_body`) and `:239` (call): OK.
- `docs/architecture/p12-design-gate.md:433-438` (r76-2, V1 never reads the legacy file): OK. The sentence is at :434 ("retirement gate; V1 never writes or reads it"); cited as :434 in the PV-9 "Legacy only" line.
- `docs/architecture/p12-design-gate.md:431-438` (12.3, V1 delivery path `.archeus/sessions/<target-session-id>.md`): OK. Used as the source of the H6 "ends up in" column.
- `archeus/core/sessions/render.py:138-143` (r76-2, V1 renderer cut): OK with wording. `TURNS = 40` at :17 and `ARTIFACT_CAP = 24000` at :16 (Codex values hold). Selection `turns[-TURNS:]` at :139; `_cap(..., ARTIFACT_CAP, keep='tail')` at :141. Wording point: the 40-turn selection is not fully silent, because the header at :138 states "the last 40"; only the count of dropped turns is unstated. Recorded in H6 as "partly marked", not as "silent".
- `archeus/core/sessions/render.py:122` (`def handoff`): OK. The mission branch (`state` set) cuts its head with `_cap(..., ARTIFACT_CAP)` at :137; the H6 row covers it (not in the Codex row).
- `archeus/core/sessions/render.py:23-29` (`_cap`, `keep='tail'` drops the oldest text, marker `[... N characters omitted ...]` at :28): OK.
- `docs/research/2026-12-pv9-truncation-sites-note.md:106` (H5 row): OK at base; H6 row inserted after it.
- `docs/research/2026-12-pv9-truncation-sites-note.md:162` (measurement proposal, PROPOSED 2026-12-10): OK at base; the new PV-9 PROPOSED (r76-2) paragraph follows it.
- `claude_sessions/context_inject.py:210` (r76-3, `cut = len(newest) - budget`): NOT WRITTEN. The triage marks r76-3 NOT-REAL; the omitted body count is `len(newest) - budget`, which matches the code, so the H5 text stays as written. (The line was seen in the same read, not re-analysed.)

r84 and r85 sections (`## r84 r68 gaps (fyq1348)`, `## r85 r69 gaps and r74 corrections (fyq1357)`): not edited.

Denials: none.

## r92 r78 approvals (fyq1386)

Source: `.collab/reviews/CODEX-REVIEW-design-v2-r78-approvals.md` (VERDICT CHANGES, 3 rows), triage `.collab/runs/triage-codex-design-v2-r78.md`. Base 9e035fa6. Every cite below was opened on that base in fyq1386. Docs only: no test, no probe, no network.

- `archeus/core/application/conversation.py:427` (`def confirm_by_message`): OK. Its docstring and the verb check at `:435` accept stop, cancel, pause and resume, so pause is accepted (r78-3).
- `archeus/core/application/conversation.py:435` (verb check, four verbs): OK. The `pause` acceptance quoted in the new chat-confirm line.
- `archeus/core/application/conversation.py:458` (`getattr(self.missions, p.verb)` for pause and resume): OK.
- `archeus/core/application/conversation.py:464-466` (stop pauses an EXECUTING mission, then cancels; `:465` pause, `:466` cancel): OK.
- `archeus/api/routes.py:884` (`d = b.get('decision')`, decision branch): OK (r78-1 cite; the decision branch is the card-plus-hash path, see Q136).
- `archeus/api/routes.py:885-889` (confirm branch, `control` scope comment, `confirm_by_message` call at `:889`, no `_with_step_up`): OK. `_with_step_up` is called only on other branches (`:901`, `:1010`).
- `docs/architecture/decisions/ADR-0042.md:47` (§6, destructive verbs keep confirmation and step-up): OK (read only).
- `docs/architecture/p19-design-gate.md:693-695` (item 32, `confirm: {message_id}`, scope `control`): OK (read only); the scope sentence is at `:695`.
- `docs/research/2026-12-pv3-message-modality-design-note.md:103` (item 5 of the implementation steps, refusal keyed on `modality`): OK for the refusal rule; the line is a step, not the §5 text the review names.
- `docs/research/2026-12-v2-chat-confirm-voice-note.md:48` (P-1, modality must come from the channel or principal, not a client-declared text value): OK.
- `docs/research/2026-12-v2-chat-confirm-voice-note.md:52` (Guard B): wording OK. CORRECTION, not edited: the call site cited as `routes.py:882` is now `routes.py:889` (confirm branch `:887-891`). The PROPOSED pause line (r78-3) was added after this line.
- `docs/research/2026-12-v2-chat-confirm-voice-note.md:57` (P-4, refusal tests for decision, stop, cancel, resume): OK; pause is missing, as the review says (r78-3).
- `docs/research/2026-12-v2-chat-confirm-voice-note.md:32` (stop row, `Route: routes.py:880-882`): CORRECTION, not edited (outside this card's scope): the route is now `routes.py:885-891`.

r78-1 is a cross-reference under Q136: no new line in this file. r84 and r85 sections not edited. Denials: none. Tests: none run. Network: none.

## r93 r76 corrections (fyq1390)

Base `9cb93e50` (worktree `pv20-fyq1390`). Every cite below was opened at the base; each is OK or the correction. The r76 note section 4 is marked item by item. The owner index and `docs/architecture/` were not edited.

- `archeus/api/schemas.py:1159` (`POST_MESSAGE`): OK. Definition has no `open` key, so it is closed.
- `archeus/api/schemas.py:1154`: CORRECTED. That is `IMPORT_MEETING`; `POST_MESSAGE` is at `:1159` (chat-confirm:28, pv3:4).
- `archeus/api/schemas.py:1117-1128`: CORRECTED. Other shapes, not `POST_MESSAGE` (chat-confirm:28).
- `archeus/core/domain/shapes.py:79-83`: CORRECTED. Refusal is at `:82-85`; `:79` is the required-key check (chat-confirm:28).
- `archeus/core/domain/shapes.py:82-85`: OK. `if name not in props:` at `:82`, `raise Invalid(sub, 'is not a known field')` at `:85`.
- `archeus/api/auth.py:277-287`: OK. `StepUpFailures`, `LIMIT = 5` at `:286`, `WAIT_S = 900.0` at `:287`; the device stays live (pv6:91, corrected at pv6:92).
- `archeus/api/auth.py:278`: CORRECTED. Docstring line; the limit is at `:286` (pv6:91).
- `archeus/core/application/executions.py:588`: CORRECTED. `if not output:`; the direct `lost()` call is at `:589` (pv24:106).
- `archeus/core/application/executions.py:589`: OK. `return lost(tx, actor=actor, execution_id=e.id,`.
- `archeus/core/application/executions.py:679-692`: OK. `def lost` at `:680`.
- `archeus/core/application/executions.py:685`: OK. `'RUNNING': 'heartbeat_missing'`.
- `archeus/core/execution/manager.py:682-697`: OK. Grace check and `self._do(X.lost, ...)` at `:695` for STARTING or RUNNING with no readable exit (pv24:106).
- `archeus/core/execution/manager.py:1235, 1266, 1310, 1340, 1439, 1448, 1532`: OK as `X.lost` callers (seen in grep). 1448 and 1532 were missing from the r76 list (pv24:106).
- `archeus/core/execution/manager.py:668-670`: CORRECTED. `:668` is `def _watch`; the reads are at `:685-686` (pv24:133 STALE text).
- `archeus/core/execution/manager.py:685-686`: OK. `gone_since` grace; `start_timeout` for STARTING, `lost_after` otherwise.
- `archeus/core/execution/manager.py:682`: CORRECTED. `if st.exit_code is None` check; the collect call is at `:698` (pv24:134 STALE text).
- `archeus/core/execution/manager.py:698`: OK. `self._collect(e, p, st, ...)`.
- `archeus/core/execution/manager.py:652`: CORRECTED. Inside `_seeded` (def `:640`), not `_workspace` (def `:610`); calls `_store_inputs` (pv24:166 STALE text).
- `archeus/core/execution/manager.py:680`: OK. `st = adapter.status(handle)` in `_watch`.
- `tools/v2_research/a0a_bench.py:416-426` (`_consume`): OK for the batch path. Keeps first yield and last text, no last time (a1:49).
- `tools/v2_research/a0a_bench.py:422-425`: OK. First-yield time.
- `tools/v2_research/a0a_bench.py:528, 534, 547-549, 587` (`run_endpoint`): OK. `stream_t0`, piece stamps, `final_text_s` (a1:49, a1:129).
- `archeus/core/application/conversation.py:435`: OK. Four verbs (chat-confirm:64, r76 item 1).

## r94 r79 PV-24 (fyq1391)

Source: `.collab/reviews/CODEX-REVIEW-design-v2-r79-pv24.md` (VERDICT CHANGES, 2 rows), triage `.collab/runs/triage-codex-design-v2-r79.md`. Base fcb02050 (worktree `pv20-fyq1391`). Every cite below was opened on that base in fyq1391. Docs only: no test, no network.

- `archeus/core/engine.py:275` (`if t.state == 'READY' and self._admit(m, t)`): OK. The first READY task that `_admit` accepts is started; no holder check (r79-1). The review's "near :275" holds.
- `archeus/core/engine.py:276` (`return self._start(m, t)`): OK.
- `archeus/core/engine.py:293` (`def _admit`): OK, read only; the path rule per pv24:78 is the only gate named there.
- `archeus/core/application/work.py:328` (`def dispatch_task`): OK, the def. Not in the review; added so the Task load cite is findable.
- `archeus/core/application/work.py:336` (`t = lifecycle.load(tx, entities.Task, task_id)`): OK. The Task load of dispatch_task (r79-1).
- `archeus/core/application/work.py:338-349` (mission EXECUTING check `:338-340`, plan version `:341-344`, `check_dispatch` authorisation `:345-349`): OK. No claim holder is checked in the range (r79-1).
- `archeus/core/execution/manager.py:682` (`if st.exit_code is None and e.state in ('STARTING', 'RUNNING')`): OK, the state test.
- `archeus/core/execution/manager.py:684-686` (grace: `start_timeout` for STARTING, `lost_after` otherwise): OK (r76 cite holds).
- `archeus/core/execution/manager.py:695` (`self._do(X.lost, execution_id=e.id, reason='the process is gone and left no readable exit')`): OK as a call, CORRECTED in wording. The review says "lost() for RUNNING processes"; the call covers STARTING or RUNNING (`:682`), so a STARTING process with no exit is included (r79-2). Matches the r76 correction at pv24:108.
- `archeus/core/application/executions.py:589` (`return lost(tx, actor=actor, execution_id=e.id, ...)`): OK, the one direct caller of `lost()`, for a STARTING execution with no output (pv24:106, pv24:107).
- `archeus/core/application/executions.py:680` (`def lost`): OK.
- `archeus/core/application/executions.py:684-685` (`to_lost` map: `STARTING` to `start_timeout`, `RUNNING` to `heartbeat_missing`): OK. The map opens at `:684`, the RUNNING entry is `:685` (pv24:106, pv24:108).
- `archeus/core/application/executions.py:690` (`reconciled_kill` fire, `charged: True`): OK.
- `archeus/core/application/executions.py:720` (`def charged_failure`): OK, the def. The retry and final fires are at `:725-726` and `:727-729` (the review's ":720 retries or fails" names the function, not a line that fires).
- `docs/research/2026-12-pv24-claim-lock-board-design-note.md:106` (§2h: "No caller fires `heartbeat_missing` for a RUNNING execution"): CONTRADICTED by the r76 correction at `:108` and by `manager.py:682-695`; not edited here (fyq1391 adds entries only). Covered by gap r79-2.
- `docs/research/2026-12-pv24-claim-lock-board-design-note.md:133` and `:137` (section 3b sentences "a claimed READY task stays READY" and "a process that is gone and left no exit ends through `lost()` ... the Task retries as today"): OK. Dated pointers "(see Open design gaps r79-1)" and "(see r79-2)" added after them.
- `docs/research/2026-12-pv24-claim-lock-board-design-note.md:243-249` (the r67-2 proposal): OK. Its `engine.py:275-276` and `work.py:336` cites agree with the lines above; the r79-1 entry notes that it does not cover the late-request fence.

r79-1 and r79-2 are design gaps, not runtime checks: no test run, no behaviour probed. Denials: none. Network: none.

## r95 r77 corrections (fyq1406)

Base `fcaca772`, worktree `D:/archeus-worktrees/pv20-fyq1406`. Cites opened at the base for r77 items 1 to 6 (section 4 of `2026-12-v2-notes-consistency-r77.md`). Verdict per cite: OK, or the correction.

- `owner-decisions-index:153` `archeus/api/auth.py:38` (`PAIR_SCOPES`): OK as the span; the voice-device claim is the correction (no voice concept in `auth.py` or `routes.py`).
- `owner-decisions-index:153` `archeus/api/routes.py:278`: OK as a location, inside the `pair_start` docstring (def `:275`). Correction: refusal of `admin` and acceptance of `approve` are at `routes.py:281` (default scopes) and `:288-289`.
- `pv24:136` `archeus/core/application/sessions.py:222-234` (`claim_launch`): OK for the span and the one-writer-command pattern. Correction: the conditions are `launch_seq` checks (`:230`), not task READY, `claimed_by` or `lease_until`.
- `pv24:171` `archeus/core/engine.py:293` (`Engine._admit`, called `:275`): correction of the marker text "no _admit in the repo".
- `a1-endpoint-latency-design:50` and `:131` `tools/v2_research/a0a_bench.py:501` (`endpoint_row`, def): correction; the stream timestamps are in `endpoint_row`, not `run_endpoint`. Rows checked: `:528` (`stream_t0`) OK, `:534` (per-piece stamp) OK, `:547-549` (`pieces[-1]`, `final_text_s`) OK, `:551` (`return rec`) OK, `:587` (`run_endpoint` def) OK, `:596` (`endpoint_row` call inside `run_endpoint`) OK.
- `pv24:137` `archeus/core/execution/manager.py:668` (`_watch` def) OK; `:686` (read of `lost_after` and `start_timeout`) OK; `:162-163` (stores) OK. Correction: the marker's `:668-670` is not the read site.
- `pv24:251` `archeus/core/engine.py:274-276`: OK, already corrected at `2026-12-pv24-claim-lock-board-design-note.md:252` (r74). Not re-marked here.
