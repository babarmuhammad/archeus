# V2 notes consistency audit, round 77 (card fyq1405, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are number re-anchors only (eight cite numbers on six lines, two notes); each carries a `was :N` annotation. No claim was reworded and no new STALE marker was needed. Contradictions are listed in section 4 and not edited.

## 1. Base and scope

Base: `72cc936e` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1405`, branch `pv20-fyq1405`. HEAD checked as `72cc936e` before editing (not stale). Round 76 ran at `ddf39f54`.

Notes in scope (10): every `docs/research/*.md` touched by `git log --name-only 9cb93e50..72cc936e -- docs/research docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. All 10 are V2 notes (`2026-12-pv*` or `2026-12-v2-*`). `ARCHEUS_V2_ASSISTANT_LAYER.md` is not touched in the range.

- `2026-12-pv24-claim-lock-board-design-note.md`
- `2026-12-v2-a0c-probe-results.md`
- `2026-12-v2-a0c-q2-results.md`
- `2026-12-v2-a1-endpoint-latency-design.md`
- `2026-12-v2-chat-confirm-voice-note.md`
- `2026-12-v2-hung-executor-stall-note.md` (fyq1404)
- `2026-12-v2-notes-consistency-r76.md`
- `2026-12-v2-notes-weak-cites-r73.md`
- `2026-12-v2-owner-decisions-index.md`
- `2026-12-v2-owner-paste-pack.md`

Code that moved in the range, checked against the cites in scope (`git diff --stat ddf39f54 72cc936e`):

- `archeus/api/auth.py`: moved. One line inserted at :25 and one line widened to five at :90, so lines after :90 move by five and lines :25 to :90 by one. Cites into it: chat-confirm:83 and four owner-index rows (section 3).
- `archeus/core/application/executions.py`: changed only at :1081-1085 and :1102-1104. No cite in scope points there. Every `lost` / `heartbeat_missing` / `reconciled_kill` cite was opened and holds.
- `claude_sessions/gui_api.py`, `claude_sessions/stats.py`: changed. Cites in scope only in the r73 record note (`gui_api.py:3817`, `:3234`). Records, not re-verified.
- `claude_sessions/sessions.py`, `claude_sessions/flowgraph.py`, `claude_sessions/status_hook.py`: changed. No cite in scope names them. The `sessions.py` cites in scope are `archeus/core/application/sessions.py` (not changed) and partial paths (section 5).

Method: `tools/v2_research/cite_check.py` run as is (`py -3`, rc 0, reads only), over the 10 notes, before and after the edits. Each MOVED, GONE and REANCHORED row was classified: record (a "MOVED:" or "was" phrase, a dated "Corrected" line, a STALE marker, or quoted old text), held (cite right; the tool flags a def that moved or an identifier picked from the line), re-anchored, or GONE with a marker. The code at each live body cite was opened with `sed`. Every cite into the seven moved files was listed from the tool output (section 1 and 3). Every code cite in the hung-executor note (fyq1404) was read in the code, and every MOVED or GONE body cite in the other notes was read. Cites the tool passes as OK or WEAK were not opened unless named in sections 3 and 4 (section 5).

## 2. Counts

Same 10 files, same tool, before and after the edits.

| class | before edit (1614 rows) | after edit (1614 rows) |
|---|---|---|
| total rows | 1614 | 1614 |
| checked (not dated echo) | 1380 | 1380 |
| OK | 316 | 318 |
| REANCHORED (dated paragraph, new anchor OK) | 2 | 0 |
| MOVED | 62 | 62 |
| GONE | 6 | 6 |
| WEAK | 994 | 994 |
| UNRESOLVED | 234 | 234 |

The 2 REANCHORED rows became OK: the chat-confirm:28 cites, now at the right spans. The 62 MOVED rows did not change: none of the edited cites was flagged MOVED (section 6, item 1). Of the 62 MOVED rows: 55 are records (pv24 23, r76 15, r73 17), 7 are held (pv24:61, :92, :96, :251, :262, hung:11, hung:12).

GONE rows: 6, none new. pv24:146 and :171 and chat-confirm:83 carry their STALE markers (kept). r76:87-89 are the r76 record of the same three.

## 3. Re-anchored, stale, held

Re-anchored (8 numbers on 6 lines; each new span opened in the code):

1. `chat-confirm:28` (Premise line): `archeus/core/domain/entities.py:699-715` to `:746-785` (`class Message` at 746; no `modality` in 746-785; `class Intent` at 787). The old span was not `Message`. The claim "Message has no modality field" holds at the new span.
2. `chat-confirm:28`: `archeus/api/schemas.py:1117-1128` to `:1159-1176` (`POST_MESSAGE` at 1159, next top-level `CLARIFY` at 1177). The old span holds other shapes (the r76 dated correction on line 29 says the same).
3. `chat-confirm:28`: `archeus/core/domain/shapes.py:79-83` to `:82-85` (`if name not in props:` at 82, `raise Invalid(sub, 'is not a known field')` at 85). Line 29's dated correction already gives 82-85.
4. `chat-confirm:83` (STALE marker text, d92dc98e): `archeus/api/auth.py:28` to `:29` (`LOCAL_SCOPES = SCOPES` at 29; `SCOPES` at 27). The marker's claim "(= SCOPES)" holds.
5. `owner-decisions-index:153` (SEAM-Q4): `archeus/api/auth.py:36` to `:38` (`PAIR_SCOPES` at 38; 36 was `PAIR_TTL_S`, now 37). Used as the pairing-scope referent; see section 4 item 2.
6. `owner-decisions-index:364` (PV16R-Q4): `archeus/api/auth.py:41-42` to `:43-44` (`CSP = (...)` at 43, continuation at 44). Shift +2 from the original cite.
7. `owner-decisions-index:516` (PV17R-Q2): `archeus/api/auth.py:36-37` to `:37-38` (`PAIR_TTL_S` at 37, `PAIR_SCOPES` at 38). Pure shift +1 from the original cite.
8. `owner-decisions-index:519` (PV17R-Q5): `archeus/api/auth.py:94-97` to `:104-107` (`def attest_user` at 104, `return USER` at 107). The old span was the tail of `live()`, not `attest_user`; the tool passed it as OK because its identifier was the Python keyword `False`.

Stale (GONE, marker present, numbers kept):

1. `pv24:146`: `consumers.py:81-88` (`state_changed`). Marker `[STALE at b07c4011: ...]` present and still right: `consumers.py:83` is the handler call, `:88` the effect record; no `state_changed` in the file.
2. `pv24:171`: `lifecycle.py:94-115` (`dispatch_task`, `_admit`). Marker `[STALE at b07c4011: ...]` present. `lifecycle.py:94` is `def fire` and `dispatch_task` is `work.py:328`, both right. The marker's "no _admit in the repo" is wrong (section 4 item 3). Not edited.
3. `chat-confirm:83`: `routes.py:1296` (`LOCAL_SCOPES`). Marker `[STALE at d92dc98e: ...]` present and right: `routes.py` has no `LOCAL_SCOPES`. The marker's `auth.py` number was re-anchored (item 4 above).

Held (flagged by the tool; cite right; not edited):

- `pv24:61` `validate.py:235-237`: line 237 holds the cycle message, inside `problems` (def 178).
- `pv24:92` `consumers.py:83`: `result = handler(event)` at 83, inside `deliver` (def 51).
- `pv24:96` `attention.py:19`: `KINDS = (...)` at 19.
- `pv24:262` `manager.py:695`: `self._do(X.lost, ...)` at 695, inside `_watch` (def 668); state test at 682, grace at 684-686. `executions.py:680` (`def lost`), `:684-685` (`to_lost` map, `RUNNING: heartbeat_missing`), `:690-691` (`reconciled_kill`, `charged: True` at 691) hold.
- `pv24:251` `engine.py:275-276`: the lines are the admit loop inside `_execute` (def 257, `:274-276`). Cite right; the claim is in section 4 item 1 (r76 item 2, still open).
- `hung:11` `manager.py:685-686`: line 686 is the `< (self.start_timeout ... self.lost_after)` read in the gone branch. The tool picked `ExecutionManager` from the same line (def 148). `manager.py:152`, `:162`, `:163` hold. `engine.py:110-115` builds the manager without the two arguments (checked).
- `hung:12` `entities.py:1188`: `class Execution` at 1188. `:1755` is `class ResourcePolicy`. The tool took `ResourcePolicy` from the cite's neighbour, not the cite (section 6, item 2).

Record cites, not edited: pv24:12, :14, :16, :17, :20, :28 (the "MOVED:" and OK-list lines), pv24:137 (the "was :1087-1088" phrase), pv24:173 (the dated "Corrected" line), r76 lines 52-116 and r76:87-89, r73 rows 40-618. The r76 record cites into `auth.py` (`:28`, `:277-287` on r76:89 and :110) and the r73 `auth.py:277` / `:277-287` rows are now shifted by one (before :90) or by five (after :90); they are records and were not re-anchored.

## 4. Claims the code contradicts (listed, not edited)

1. `pv24:251` (r76 item 2, still open): "`Engine._execute` admits and starts any READY task (`archeus/core/engine.py:275-276`)". The loop at `engine.py:274-276` returns after the first READY task that `_admit` accepts, so one start per tick. Re-read at 72cc936e, unchanged.
   Corrected 2026-12-11 (r77): already corrected by the r74 line at `2026-12-pv24-claim-lock-board-design-note.md:252`; checked at base (`engine.py:274-276` returns after the first admitted READY task). No new line added here.
2. `owner-decisions-index:153` (SEAM-Q4, answer "Yes"): "Core refuses both [`approve` and `admin`] for any device whose input is voice, at pairing time." The pairing scopes are `PAIR_SCOPES = ('observe', 'control', 'approve')` (`archeus/api/auth.py:38`); the pair route (`archeus/api/routes.py:281-288`) accepts `approve` and refuses `admin`. No voice-input concept exists in `archeus/api/auth.py` or `archeus/api/routes.py` (grep `voice`: no match). The answer's present-tense refusal is not in the code.
   Corrected 2026-12-11 (r77): dated line added in `2026-12-v2-owner-decisions-index.md:153` (cell, after "Link to S4."): `pair_start` (`archeus/api/routes.py:275`) refuses `admin` and accepts `approve` for every pairing (`routes.py:288-289`); no voice refusal exists. The row's recommendation rests on a voice-device refusal that is not built.
3. `pv24:171` STALE marker text, `lifecycle.py:94-115` (b07c4011): "no _admit in the repo". `Engine._admit` is defined at `archeus/core/engine.py:293`. Marker text, not edited.
   Corrected 2026-12-11 (r77): dated line added after the marker in `2026-12-pv24-claim-lock-board-design-note.md:171` (`Engine._admit` at `engine.py:293`, called at `:275`).
4. `pv24:136` ("Exclusive semantics"): "A claim succeeds only when the task is READY and `claimed_by` is empty or `lease_until` is past, checked and written in the same writer command (the `claim_launch` pattern, `sessions.py:222-234`)". `claim_launch` (`archeus/core/application/sessions.py:223-234`) checks and writes in one writer command (the pattern holds), but its conditions are session launch sequence numbers (`launch_seq`, `launched_seq`, `launch_claimed_seq`), not task READY, `claimed_by` or `lease_until`. Partial: the pattern holds, the conditions are not in that function.
   Corrected 2026-12-11 (r77): dated line added after the claim sentence in `2026-12-pv24-claim-lock-board-design-note.md:136`. `claim_launch` (`sessions.py:222-234`) tests `launch_seq` at `:230`; `sessions.py` has no `claimed_by` or `lease_until`. Not NOT-A-CONTRADICTION: the conditions differ.
5. `a1-endpoint-latency-design:50` and `:131` (dated fyq1390 "Corrected 2026-12-11 (r76)" lines): the stream timestamps (`stream_t0` at `tools/v2_research/a0a_bench.py:528`, per-piece stamp `:534`, `final_text_s` at `:547-549`) are said to be in `run_endpoint` (def `:587`). They are inside `endpoint_row` (def `:501`, body to `:553`). `run_endpoint` (`:587`) calls `endpoint_row` at `:596`. The correction names the wrong function; line 131's "a change for `final_text_s` belongs in `run_endpoint`" is therefore also wrong (the change site is `endpoint_row`). Not edited. This is the r76 item 9 and 10 claim, not a new one.
   Corrected 2026-12-11 (r77): dated lines added after `a1-endpoint-latency-design:50` and after `:131` (naming `endpoint_row`, def `a0a_bench.py:501`, instead of `run_endpoint`).
6. `pv24:137` STALE marker text (4292ed1f): "`lost_after` and `start_timeout` are read in manager.py:668-670 (_watch)". The reads are at `manager.py:686`. Marker text, not edited (r76 item 7, still open).
   Corrected 2026-12-11 (r77): dated line added after the marker sentence in `2026-12-pv24-claim-lock-board-design-note.md:137`; the reads are at `manager.py:686` (`_watch`, def `:668`).

## 5. Not checked

- The 994 WEAK and 234 UNRESOLVED rows, except those named in sections 3 and 4. UNRESOLVED rows are mostly `.collab/runs/*` cites (outside the repo) and partial paths (`sessions.py:...` ambiguous across three tracked files: pv24:28, :136, :166; r73:456).
- OK-by-tool cites with a line drift inside the 15-line window, not opened unless named. Example: `owner-decisions-index:285` `executions.py:520` (`def record_end` at 521; the cite is a call-site reference and `executions.py` is not changed before :1081).
- The 15 r76 record rows and the 17 r73 record rows (records). r73's `gui_api.py:3817` and `:3234` (gui_api changed in range) were not re-verified.
- Judgement cites (for example chat-confirm:32 "routes.py:880-882", owner-decisions:99, pv9:105) were not re-judged.
- `pv24:137` `manager.py:268` (`_step` route to `_watch`) and `manager.py:722` (`_tail` offset advance, cited in the hung note) were not opened line by line beyond the tool's OK. `manager.py:722` was checked (offset advance at :722).
- `owner-paste-pack` has no MOVED or GONE rows; its WEAK rows were not opened.

## 6. Tool findings for the tool owner

1. The dated-paragraph echo rule hid the chat-confirm:28 errors. The body cites on the Premise line (`entities.py:699-715`, `schemas.py:1117-1128`, `shapes.py:79-83`) were flagged REANCHORED to `1154` (IMPORT_MEETING, within the 15-line window of POST_MESSAGE at 1159) and not MOVED; `shapes.py:79-83` was not flagged at all. Same class as r76 section 6 item 4.
2. The identifier is taken from the whole line, not the cite. `hung:11` (`manager.py:685-686`) picks `ExecutionManager` and reports MOVED to 148. `hung:12` (`entities.py:1188`) picks `ResourcePolicy` from the neighbouring cite and reports MOVED to 1755. Both cites are right.
3. A Python keyword passes as an identifier. `owner-decisions-index:519` (`auth.py:94-97`) reports OK with identifier `False`. The cite was 10 lines off `attest_user`.
4. A cite with no identifier is WEAK even when its line is wrong. The owner-index `auth.py:36`, `:41-42`, `:36-37` rows are WEAK; each was one line off after the `auth.py` diff.

Tool not changed (the card said no tool edit).

## 7. Denials

None.
