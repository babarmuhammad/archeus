# V2 notes consistency audit, round 76 (card fyq1389, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are line-number changes only; no claim was reworded and no STALE marker was added. Contradictions are listed in section 4 and not edited.

## 1. Base and scope

Base: `ddf39f54` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1389`, branch `pv20-fyq1389`. HEAD checked as `ddf39f54` before editing (not stale).

Notes in scope (13): every `docs/research/*.md` touched by `git log --name-only d92dc98e..ddf39f54 -- docs/research docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` that is a V2 note. The range touched 13 files in total, all 13 are V2 notes. The scope rule is `2026-12-pv*` (the PV-series V2 notes) plus `2026-12-v2-*`, the same rule as r75. The brief's "pv2x" wording would drop `pv3`, `pv6` and `pv9`, which carry PV-3, PV-6 and PV-9 cites that the brief names (fyq1381), so they are in. `ARCHEUS_V2_ASSISTANT_LAYER.md` is not in the range.

- `2026-12-pv2-voice-capture-vad-stt-design-note.md`
- `2026-12-pv24-claim-lock-board-design-note.md`
- `2026-12-pv3-message-modality-design-note.md`
- `2026-12-pv6-desktop-control-adr-draft.md`
- `2026-12-pv9-truncation-sites-note.md`
- `2026-12-v2-pv14-telemetry-proof-procedure.md`
- `2026-12-v2-a0b-harness-design.md`
- `2026-12-v2-a1-endpoint-latency-design.md`
- `2026-12-v2-chat-confirm-voice-note.md`
- `2026-12-v2-notes-consistency-r75.md`
- `2026-12-v2-notes-weak-cites-r73.md`
- `2026-12-v2-owner-decisions-index.md`
- `2026-12-v2-owner-paste-pack.md`

Code that moved in the range (per `git diff --stat d92dc98e ddf39f54`): `archeus/core/application/executions.py`, `resources.py`, `archeus/core/execution/manager.py`, `output.py`, `archeus/core/redact.py`, `claude_sessions/diffview.py`, `gateway.py`, `gui.py`, `gui_api.py`, `gui_qt.py`, `health.py`, `jsonstore.py`, `mcp.py`, `ui.py`, `workspace.py`, `tools/v2_research/a0a_bench.py`, `a0b_bench.py`, `cite_check.py`. `entities.py`, `routes.py`, `conversation.py`, `schemas.py`, `auth.py` and `authorization.py` did not change in the range.

Method: `tools/v2_research/cite_check.py` run as is (rc 0, reads only) over the 13 notes before and after the edits. Each MOVED body cite was re-anchored only after its cited code was opened. Every cite added to a non-record note in the range (32 lines) was opened in the code. Every non-OK cite into a changed code file (73 rows, excluding the r73 and r75 records) was read against the code lines at that cite. The sweep was done with a script that prints the note line and the code lines side by side.

## 2. Counts

Same 13 files, same tool, before and after the edits.

| class | before edit (1749 rows) | after edit (1749 rows) |
|---|---|---|
| total rows | 1749 | 1749 |
| checked (not dated echo) | 1538 | 1538 |
| OK | 328 | 340 |
| REANCHORED (dated paragraph, new anchor OK) | 5 | 5 |
| MOVED | 71 | 62 |
| GONE | 5 | 5 |
| WEAK | 1129 | 1126 |
| UNRESOLVED | 211 | 211 |

The 9 MOVED rows that became OK are the re-anchors in section 3. Of the 62 MOVED rows left: 55 are records (a "MOVED:" line, a "was" phrase, a dated correction, or quoted old text: pv24 :12, :14, :16, :17, :20, :28, the "was :1087-1088" phrase at :133, pv6:18, pv14:65, the 16 r75 record rows and the 15 r73 record rows); 6 are cites where the cite is right and the tool flags the identifier (pv24:61, :92, :96, pv6:91, pv9:51, :54, checked by hand, see section 3); 1 is pv24:242, where the cite `engine.py:275-276` is right and the claim is contradicted (section 4).

GONE rows: none new. The five GONE rows are: `pv2-voice:80` (tool false positive, section 3), `pv24:140` and `pv24:165` (already STALE, see below), `chat-confirm:82` (already STALE at d92dc98e), and `r75:76` (the r75 note's quoted copy of the same marker).

## 3. Re-anchored, stale, held

Re-anchored (38 number edits on 30 lines; each new line opened in the code; the "was" annotations are kept):

1. `pv24-claim-lock:21` (CHANGED record): "Both are read at `manager.py:643-645`" to `:684-686` (the grace in `_watch` that reads `lost_after` and `start_timeout`). `643-645` is the docstring of `_workspace`.
2. `pv24:91`: `manager.py:1067` (boot) to `:1100` (`def boot`).
3. `pv24:106`: `manager.py:863` (`_collect`) to `:872` (`def _collect`). This is the r75 drift the r75 note recorded as `863`.
4. `pv24:133`: `(manager.py:252, _step)` to `:268` (the `_watch` route in `_step`).
5. `pv24:133`: `manager.py:652` (`adapter.status`) to `:680` (`st = adapter.status(handle)`; 652 is in `_workspace`).
6. `pv24:133`: `manager.py:847-848` (`collects on exit`) to `:698` (the `_collect` call in `_watch`), and `_collect` at `:763` to `:872`.
7. `pv24:133`: `manager.py:1099` (`_adopt_orphans` returns when there is no `unended`) to `:1142-1144`.
8. `pv24:133`: `manager.py:1182-1183` (`_reconcile_one` with a None adapter) to `:1214-1216`.
9. `pv24:134`: `manager.py:1067` (`ExecutionManager.boot`) to `:1100`.
10. `pv24:134`: `executions.py:679` (`lost()`) to `:680` (`def lost`).
11. `a1:15`: `a0a_bench.py:236-244` (the timing of a whole clip) to `:454-462` (`t0` to `elapsed` in `run_clip`).
12. `a1:29`: `a0a_bench.py:236` (`t0`) to `:454`.
13. `a1:30`: `a0a_bench.py:244` (`elapsed`) to `:462`, and `(:251)` (`processing_time_s`) to `:469`.
14. `a1:33` and `a1:129`: `a0a_bench.py:198-208` (`_consume`) to `:416-426`.
15. `a1:35`: `a0a_bench.py:40-42` (the faster-whisper load) to `:158-171` (`_fw_model`), and the side field `(:42, :232)` to `(:181, :474)` (the `load_s` return and its record in `run_clip`).
16. `a1:49`: `a0a_bench.py:204-207` (`_consume` first yield) to `:422-425`.
17. `a1:98`: `a0a_bench.py:87-88` (the 16 kHz assumption of the whisper.cpp path) to `:231`.
18. `a1:117`: `a0a_bench.py:121` (`ENGINES`) to `:259`.
19. `a1:151`: `a0a_bench.py:40-41` (the per-process model cache) to `:169-171`.
20. `a1:174`: `a0a_bench.py:25` (the thread default) to `:119` (`_threads`).
21. `chat-confirm:35`: `routes.py:1222-1223` (knowledge confirm) to `:1292`.
22. `chat-confirm:36`: `routes.py:888-899` (the decision branch) to `:884-900`, and its scope check `:889` to `:899`.
23. `chat-confirm:37`: `grammar.py:27-30` (the `emergency` word) to `:30-33`; `:140-142` (estop resolution) to `:143-145`; `routes.py:766-771` (`POST /v1/estop`) to `:769-771`.
24. `chat-confirm:52`: `routes.py:882` (the only caller of `confirm_by_message`) to `:889`.
25. `pv14:100`, `:124`: `a0a_bench.py:86-94` (explicit whisper.cpp binary, no PATH search) to `:221-226` (`whisper_cpp` docstring and binary check).
26. `pv14:104`: `a0a_bench.py:117-118` (sherpa-onnx stub) to `:255-256`.
27. `pv14:119`: `a0a_bench.py:36-37` (model folder refusal) to `:165-166`.
28. `pv14:123`: `a0a_bench.py:179-180` (whisper.cpp flags) to `:221-222`.
29. `pv14:478`: `a0a_bench.py:132` (`OPTS["model"]`) to `:164`.
30. `owner-decisions:644` and `owner-paste-pack:291`: `gateway.py:646-652` (checked: error event, then `message_stop`) to `:687-691`. Lines 646-652 are the `write()` helper.
31. `owner-decisions:717`: `a0b_bench.py:188-189` (the sweep ends after a timeout) to `:190-194` (the `break`).
32. `owner-decisions:748`: `chat-confirm:57` (a blank line) to `:58` (the P-4 refusal tests).

Stale (GONE, marker present, numbers kept):

1. `pv24:140`: `consumers.py:81-88` (`state_changed`). Marker `[STALE at b07c4011: ...]` present; not changed.
2. `pv24:165`: `lifecycle.py:94-115` (`dispatch_task`, `_admit`). Marker `[STALE at b07c4011: ...]` present; not changed.
3. `chat-confirm:82`: `routes.py:1296` (`LOCAL_SCOPES`). Marker `[STALE at d92dc98e: ...]` present; `LOCAL_SCOPES` is `archeus/api/auth.py:28`. Not changed.
4. `pv2-voice:80`: `archeus/api/auth.py:42-43` flagged GONE because the tool reads the planned test name `test_csp_unchanged_under_option_a` as the identifier. The cite is right: lines 42-43 hold the CSP string, and it has no `'wasm-unsafe-eval'`. No marker added (the cite is not gone). Same tool finding as r75 section 6, item 1.

No new STALE marker was needed in this round.

Held (MOVED flag, claim on the cited line or inside the cited function, not edited):

- `pv24:61` `validate.py:235-237`: the cycle message is at 237, inside `problems` (def 178).
- `pv24:92` `consumers.py:83`: `result = handler(event)` at 83, inside `deliver` (def 51).
- `pv24:96` `attention.py:19`: `KINDS = (...)` at 19.
- `pv24:242` `engine.py:275-276`: the lines are the READY admit and `return self._start(...)`, inside `_execute` (def 257). The cite is right; the claim is in section 4.
- `pv6:91` `authorization.py:376-386`: `_stale` (376) and `live_or_supersede` (382) hold the staleness check. `pv6:91` `routes.py:1005-1011`: `decide_approval` (1006) calls `_with_step_up` at 1010. `authorization.py:399-408` (`step_up=step_up` on the Approval, line 408) holds.
- `pv9:51` `memory.py:2050-2051`: the `out.pop(-2)` loop of D1. `pv9:54` `memory.py:1781`: `out[repo] = roll[:220]` of D4. `pv9:107`, `:111`, `:113`, `:169` (the H6 row, the `p12-design-gate.md:434` quote, `transcript.py:39-45`, `context_inject.py:194-197`, `render.py:16-17, 22-29, 122, 137-141`) checked by reading, all hold.

Records left as written (MOVED or stale-looking cites on lines that record an earlier check, a dated correction or a "was" phrase): `pv24:12`, `:14`, `:16`, `:17`, `:20`, `:28`, the `was :1087-1088` phrase at `:133`, `pv6:18`, `pv14:65`, the r75 and r73 record rows, and the STALE marker text at `pv24:134` and `pv24:166`. Current positions for the record rows (from the tool and the code opened for section 3) are: `_watch` 668, `_step` 259, `_collect` 872, `_adopt_orphans` 1132, `boot` 1100, `_reconcile_one` 1198, `lost` 680, `Engine._execute` 257, `work.ready_tasks` 310, `work.dispatch_task` 328, `attention.KINDS` 19.

## 4. Claims the code contradicts (listed, not edited)

1. `chat-confirm:64` (was `:63` at r75): "`confirm_by_message` now handles three verbs (`conversation.py:427-474`)". The code (`conversation.py:435`) accepts four: `stop`, `cancel`, `pause`, `resume`. The r75 correction at `:65` says four. The earlier sentence is still open. Corrected 2026-12-11 (fyq1390): already corrected at `chat-confirm:65` (commit 130971f9, r75 line); `conversation.py:435` re-opened, four verbs, agrees.
2. `pv24:242`: "`Engine._execute` admits and starts any READY task (`archeus/core/engine.py:275-276`)". The loop (`engine.py:274-276`) returns after the first READY task that `_admit` accepts, so one start per tick. Open since r74 (r74 item 1, r75 item 2).
3. `pv3:49` (dated re-anchor) and `chat-confirm:28` (dated re-anchor): "`POST_MESSAGE` at `archeus/api/schemas.py:1154`". `POST_MESSAGE` is at 1159; 1154 is `IMPORT_MEETING`. The tool passes these within its 15-line window. `pv3:4` already has the correction. Dated text, not edited, as r75 item 4. Corrected 2026-12-11 (fyq1390): PV-3 half already corrected at `pv3:4` (130971f9); `chat-confirm:28` corrected by a new dated line (POST_MESSAGE at `schemas.py:1159`, refusal at `shapes.py:82-85`).
4. `pv6:91`: "Five wrong proofs revoke the client (`auth.py:278`)". The code (`archeus/api/auth.py:277-280`, `StepUpFailures`, `LIMIT = 5` at `:286`, `WAIT_S = 900.0` at `:287`) locks the step-up PIN proofs of that client out for 900 s; its docstring says "the device itself stays live". Nothing revokes the client at this site. Corrected 2026-12-11 (fyq1390): already corrected at `pv6:92` (2026-12-10, Codex r73-3: 15 min lockout, device stays paired). `auth.py:277-287` re-opened (`LIMIT = 5` at `:286`, `WAIT_S = 900.0` at `:287`, docstring says the device stays live); agrees. No new line added at `pv6:91`, to avoid a duplicate.
5. `pv24:106`: "`lost()` (`executions.py:679-692`) has one caller, `executions.py:588`". The direct call is at `executions.py:589` (588 is `if not output:`). `manager.py` also calls `X.lost` at lines 695, 1235, 1266, 1310, 1340 and 1439. The "one caller" claim does not hold for the module. Corrected 2026-12-11 (fyq1390): new dated line at `pv24:106`. Direct call is `executions.py:589`; `manager.py` has eight `X.lost` calls (the list of six missed 1448 and 1532).
6. `pv24:106`: "No caller fires `heartbeat_missing` for a RUNNING execution". `manager.py:682-697` calls `X.lost` for an execution in STARTING or RUNNING that has no readable exit, and `executions.py:685` maps `RUNNING` to `heartbeat_missing`. So a RUNNING execution can fire it. Corrected 2026-12-11 (fyq1390): new dated line at `pv24:106`. `manager.py:682-695` and `executions.py:685` show a RUNNING execution can fire `heartbeat_missing`.
7. `pv24:133`: "`lost_after` (`manager.py:122`) and `start_timeout` are stored but not read in `manager.py` (not found: any read of them)". Both are read in `_watch`, in the grace before LOST (`manager.py:685-686`). The STALE marker text on the same line says the reads are at `668-670`; they are at `685-686`. The marker is not edited. Corrected 2026-12-11 (fyq1390): new dated line at `pv24:133`. Both are read at `manager.py:686`, for a process that is gone with no readable exit.
8. `pv24:134` and `pv24:166` STALE marker text: "the exit collect is in _watch (manager.py:682)" and "per-tick poll is _watch (manager.py:652, exit collect :682)". 652 is `_store_inputs` in `_workspace`; the poll is at 680 and the exit collect call at 698. Marker text, not edited. Corrected 2026-12-11 (fyq1390): new dated lines at `pv24:134` and `pv24:166`. Exit collect is `manager.py:698`; `manager.py:652` is in `_seeded`, not `_workspace`.
9. `a1:49`: "Current bench gap: `_consume` keeps only the first yield time ... The last yield time is not recorded." True for the batch path (`run_clip`, `_consume` at `:416-426`). Not true for the streaming path: `run_endpoint` (`a0a_bench.py:587`) records `final_text_s` from the last piece at `:547-549`, with `stream_t0` at `:528`. Corrected 2026-12-11 (fyq1390): new dated line at `a1:49`. True for the batch path only; `run_endpoint` records `final_text_s` (`a0a_bench.py:547-549`).
10. `a1:129`: "`final_text_s`: the time of the last yield (the change to `_consume`, ...)". The stream-relative timestamps (`stream_t0`, `first_partial_s`, `final_text_s`) already exist in `run_endpoint` (`a0a_bench.py:528-549`), not in `_consume`. The planned change is in the wrong function. Corrected 2026-12-11 (fyq1390): new dated line at `a1:129`. The stream timestamps are in `run_endpoint` (`a0a_bench.py:528-549`), not `_consume`.

## 5. Not checked

- The 1126 WEAK rows (the tool checks only cites with a backticked identifier). Only the rows named in sections 1 and 3 were read. Other pre-existing WEAK rows into unchanged code (`routes.py`, `conversation.py`, `entities.py`, `schemas.py`) were not re-opened.
- The 43 WEAK and MOVED rows in the r73 and r75 records were not re-verified; they are records (section 3).
- `owner-decisions:99` (`manager.py:919-922`, the "limit and ceiling become a handoff" claim): the cite is the `X.imports` call. The handoff code is `_maybe_handoff` (`manager.py:762-770`, pressure) and `_ceilings` (`:1046`). Not decided; not edited.
- `pv9:105` (H4, "agent definition written from `gui_api.py:3829` (was :3817)"): `gui_api.py:3829` is the sharpen batch slice; the write is at `:3845`. Not decided; not edited.
- `owner-decisions:644` and `owner-paste-pack:291`: the `failover.py:412-413` and `:414-416` cites in the same rows were not opened.
- `chat-confirm:32` (stop confirm "Route: `routes.py:880-882`"): the cite is the `post_message` docstring about the decision path; the confirm branch is at `:887-891`. Not edited (a judgement, the route is the same function).
- `pv24:28`, `pv24:36` (OK and checked-on-date lists): records, not opened.
- `pv14:484`, `:509`, `:512`, `:515`: the cites were read against their lines, not against the claim detail.

## 6. Tool findings for the tool owner

1. `pv2-voice:80` GONE from a test name (`test_csp_unchanged_under_option_a`), the same as r75 item 1; still open.
2. `engine.py:275-276` (`pv24:242`) is MOVED to `_execute` 257: the span is the body of the function, not its head. A span that is more than 15 lines from the def should not be MOVED when the span has its own content.
3. `a0a_bench.py:236` (`a1:29`) is MOVED to 168 because the quoted `t0 = time.perf_counter()` is read as the name `t0` and matched to an assignment of `t0` in `_fw_model`, another function. Names shorter than 3 characters are dropped for identifiers, but not for the `name = value` form.
4. The 15-line window passes wrong cites in a body claim: `pv24:133` `manager.py:652` (`adapter.status`) was WEAK, not OK, and `pv3:49` (`POST_MESSAGE` at 1154, def at 1159) passes as REANCHORED. A tighter window for dated re-anchors would catch the second.
5. Records of the form "MOVED: X to :N" and "was :N" are flagged on the old number (r75 item 4 again). The tool cannot tell a record from a body cite.

Tool not changed (the card said no tool edit).

## 7. Denials

None.
