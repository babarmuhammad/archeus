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
