# V2 notes consistency audit, round 75 (card fyq1370, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are line-number changes and one STALE marker; no claim was reworded and no contradiction was resolved.

## 1. Base and scope

Base: `d92dc98e` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1370`, branch `pv20-fyq1370`. HEAD checked as `d92dc98e` before editing (not stale).

Notes in scope (17): every `docs/research/*.md` and `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` touched by `git log --name-only a61cc1f9..d92dc98e -- docs/research docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` that is a V2 note (`2026-12-pv*`, `2026-12-v2-*`, `ARCHEUS_V2_ASSISTANT_LAYER.md`). No `ARCHEUS_V2_ASSISTANT_LAYER.md` is in the log range.

- `2026-12-pv14-telemetry-off-verification-design-note.md`
- `2026-12-pv2-voice-capture-vad-stt-design-note.md`
- `2026-12-pv21-wake-word-design-note.md`
- `2026-12-pv23-state-vocabulary-design-note.md`
- `2026-12-pv24-claim-lock-board-design-note.md`
- `2026-12-pv28-task-fields-design-note.md`
- `2026-12-pv3-message-modality-design-note.md`
- `2026-12-pv4-spoken-output-design-note.md`
- `2026-12-pv5-tray-hotkey-design-note.md`
- `2026-12-pv6-desktop-control-adr-draft.md`
- `2026-12-pv9-truncation-sites-note.md`
- `2026-12-v2-chat-confirm-voice-note.md`
- `2026-12-v2-microphone-threat-entry-draft.md`
- `2026-12-v2-notes-weak-cites-r73.md`
- `2026-12-v2-owner-decisions-index.md`
- `2026-12-v2-owner-paste-pack.md`
- `2026-12-v2-pv14-telemetry-proof-procedure.md`

Method: `tools/v2_research/cite_check.py` (not edited) run as is with `--root <worktree>` over the 17 notes (rc 0, reads only). Each MOVED and GONE row was opened in the code at `d92dc98e`. Edits were applied by a line-scoped script that asserted each old string occurs exactly once on its line.

Changed since the r74 base (`edfc3c2d..d92dc98e`): `archeus/core/execution/manager.py` and `archeus/api/routes.py` (and tools/v2_research files). So r74 numbers for those two files are now drifted; see section 4.

## 2. Counts

| class | before edit (1886 rows) | after edit (1887 rows) |
|---|---|---|
| total rows | 1886 | 1887 |
| checked (not dated echo) | 1657 | 1658 |
| OK | 345 | 362 |
| REANCHORED (dated paragraph, new anchor OK) | 6 | 6 |
| MOVED | 63 | 46 |
| GONE | 5 | 5 (4 already STALE, 1 tool false positive now on the right code, see below) |
| WEAK | 1238 | 1239 (the new STALE marker's `auth.py:28` cite) |
| UNRESOLVED | 229 | 229 |

Of the 63 MOVED rows before the edit: 17 re-anchored (section 3), 36 are records of earlier checks or quoted old cites (left as written), 8 held by hand on reading (the claim is on the cited line or inside the cited function), 2 are contradictions (section 4).

Of the 5 GONE rows: 3 were already STALE from r72/r74 (`pv23-design:79`, `pv24-claim-lock:140`, `pv24-claim-lock:165`); 1 is a tool false positive that now resolves (`pv2-voice:80`, the identifier is a test name that is not in the cited file); 1 is new and now marked (`chat-confirm:80`).

## 3. Re-anchored, stale, held

Re-anchored (17 rows, 31 number changes; each opened in the code):

1. `2026-12-pv2-voice-capture-vad-stt-design-note.md:80`: `archeus/api/auth.py:41-42` to `:42-43` (CSP string at 42-43; line 41 is `PIN`).
2. `2026-12-pv24-claim-lock-board-design-note.md:106`: `manager.py:847` to `:863` (`def _collect`); `manager.py:652-655` to `:680` (by hand: the cite was WEAK-class; 652-655 is `_store_inputs`/`seed_base`, and `st = adapter.status(handle)` in `_watch` is at 680). The `(was ...)` annotations are kept.
3. `2026-12-pv3-message-modality-design-note.md:98`: `schemas.py:1132` to `:1159` (`POST_MESSAGE` def).
4. `2026-12-pv6-desktop-control-adr-draft.md:44`: `entities.py:1102-1104` to `:1163-1164` (`unknown = set(self.capabilities_required) - set(CAPABILITIES)` and its raise, in `Task._check`). The same line's dated `entities.py:1013` echo is not changed.
5. `2026-12-pv6-desktop-control-adr-draft.md:119`: `entities.py:1013` to `:1069` (`CAPABILITIES` tuple).
6. `2026-12-v2-pv14-telemetry-proof-procedure.md:63`: `a0a_bench.py:117-118` to `:255-256` (`def sherpa_onnx` and its `NotImplementedError` stub line).
7. `2026-12-v2-owner-decisions-index.md:296`: `domain/entities.py:829` to `:890` (`max_replans: int = 2`; line 829 is blank).
8. `2026-12-v2-chat-confirm-voice-note.md:32`: `conversation.py:317-318` to `:435-436` (verb check); `:321-324` to `:439-442` (carried stop card); `:331` to `:449` (version check skip for stop); `:343-345` to `:464-466` (pause and cancel of an EXECUTING mission); `:276-277` to `:483-484` ("does not come back"). The last three were WEAK-class siblings, checked by hand.
9. `chat-confirm:35`: `conversation.py:1006-1016` to `:1204-1213` (`_remember`).
10. `chat-confirm:36`: `conversation.py:140-141` to `:234-235` (verb parse); `:146` to `:241` (`decide(..., decision=p.verb)`); `authorization.py:1183-1184` to `:1188-1190` (`decide_by_message` wrapper); `conversation.py:243-253` to `:346-356` (bare-word refusal in `apply_control`; 243-253 is reply text in `decide_by_message`). The last two by hand.
11. `chat-confirm:37`: `conversation.py:268-273` to `:338-363` (`apply_control`, card branches); `route at :1272` to `:1342` (`/v1/estop` route table entry).
12. `chat-confirm:48` and `:71`: `entities.py:699-715` to `:746-764` (`class Message` fields).
13. `chat-confirm:51`: `conversation.py:133` to `:228` (`decide_by_message` def); verb check `:140` to `:235`; `authorization.py:1184` to `:1190` (the wrapper call).
14. `chat-confirm:52`: `conversation.py:309` to `:427` (`confirm_by_message` def); verb check `:317-318` to `:435-436`.
15. `chat-confirm:63`: `entities.py:685-687` to `:732-734` (`CARD_TYPES`); `conversation.py:309-352` to `:427-474`.
16. `chat-confirm:65`: `schemas.py:1117-1128` to `:1159-1176` (`POST_MESSAGE`).

Stale (GONE, marked inline, numbers kept):

1. `2026-12-pv23-state-vocabulary-design-note.md:79`: `entities.py:1181-1182`. Marker from r74, still present.
2. `2026-12-pv24-claim-lock-board-design-note.md:140`: `consumers.py:81-88`. Marker from r72, still present.
3. `2026-12-pv24-claim-lock-board-design-note.md:165`: `lifecycle.py:94-115`. Marker from r72, still present.
4. `2026-12-v2-chat-confirm-voice-note.md:80`: `routes.py:1296` (`LOCAL_SCOPES`). New marker added: `LOCAL_SCOPES` is now `archeus/api/auth.py:28` (= SCOPES), and `routes.py` has no `LOCAL_SCOPES`. The number is kept.

Held (MOVED flag, claim on the cited lines or inside the cited function; not edited):

- `pv24-claim-lock:61` `validate.py:235-237`: the cycle message is at 237, inside `problems` (def 178, next def after 237).
- `pv24-claim-lock:92` `consumers.py:83`: `result = handler(event)` at 83, inside `deliver` (def 51).
- `pv24-claim-lock:96` `attention.py:19`: `KINDS = (...)` at 19.
- `pv28-task-fields:108` `work.py:345-349`: `authorization.check_dispatch` call and refusal, inside `dispatch_task` (def 328).
- `pv28-task-fields:169` `engine.py:275`: `return self._start(...)` at 276, inside `_execute` (def 257). Consistent with the code (see section 4 item 2 for the claim that differs).
- `pv6-desktop-control:91` `authorization.py:376-386`: `_stale` (376-379) and `live_or_supersede` (382-390) hold the policy-version and step-up staleness check.
- `pv9-truncation-sites:51` `memory.py:2050-2051`: the `out.pop(-2)` loop of D1. Correct; the flag comes from the `build_digest_micro` identifier.
- `pv9-truncation-sites:54` `memory.py:1781`: `out[repo] = roll[:220]` of D4. Correct.

Records left as written (MOVED flag on a line that records an earlier check, a "was" phrase, a dated correction or a quoted error; re-anchoring would falsify the record). Current positions are given so the owner can decide:

- `pv24-claim-lock:12` (6 rows, the "MOVED:" record): `entities.py:1060`, `:1050`, `:1095`, `:1282`, `:520`, `:579`. Current code: `Task.depends_on` 1127 (note says 1124), `Task._FROZEN` 1112 (note says 1109), self-dependency refusal 1161-1162 (note says 1158-1159), `PROVENANCE_LEVELS` 1098 (note says `:1095` is it), `class Session` 1305 (note says 1302), `launch_claimed_seq` 1358 (note says 1355), `RELATIONS` 557 (note says 554). Drift in the "to" numbers, not edited.
- `pv24-claim-lock:14` (2 rows): `work.py:306-322` and `:53` (`ready_tasks`, `DONE`). Current `ready_tasks` 310, `dispatch_task` 328.
- `pv24-claim-lock:16` (3 rows): `writer.py:266`, `:495`, `:1-20`. Current `update` 220, `WriterBusy` 51.
- `pv24-claim-lock:17` (2 rows): `runtime.py:466`, `:274`. Current `engine.Engine(` at 467, `_start` 441.
- `pv24-claim-lock:20` (6 rows): `manager.py:606-609`, `:763`, `:1026`, `:982`, `:122`, `:227-230`. Current `_watch` 668, `_collect` 863, `_adopt_orphans` 1115, `_ceilings` 1029, `_step` 259. The record is from a base before `manager.py` changed.
- `pv24-claim-lock:28` (1 row): `conversation.py:642-653`. Current `follow_mission` 793 (note says :775 at fyq1126; `pv24:92` says 793-804, which matches the code).
- `pv14-telemetry:65` (1 row): dated correction, `a0a_bench.py:277-285`. Current `_stream_stub` 308.
- `pv6-desktop-control:18` (1 row): the "not traced" list, `routes.py:888-895`. Current `decide_approval` def 1006; the note's `:1009` is inside it.
- `r73` notes (14 rows: lines 40, 84, 87, 178 (2), 245, 311, 359, 447, 452, 453, 460, 500, 502): records of r73 checks. Current positions: `_watch` 668, `_step` 259, `approval_card` 212, `_facts` 961, `Message` 746 (`source_kind` 690), `route_wait` 690, `CONTEXT_OPT_INS` 1800, `ask_memory` 2114, `build_digest_micro` 1976, `_clip` 1950, `write_journal_block` 678, `_INVALID_CAP` 53, `tokens_estimate` 1946.

Already STALE and GONE (not re-counted): see the Stale list above.

## 4. Claims the code contradicts (listed, not edited)

1. `2026-12-v2-chat-confirm-voice-note.md:63`: "`confirm_by_message` now handles three verbs (`conversation.py:309-352`)". The current function (`conversation.py:427-474`, verb check at 435) handles four: `stop`, `cancel`, `pause`, `resume`.
2. `2026-12-pv24-claim-lock-board-design-note.md:242`: "`Engine._execute` admits and starts any READY task (`archeus/core/engine.py:275-276`)." The code (`engine.py:274-276`) loops over the tasks and returns after the first READY task that `_admit` accepts; one start per tick. `pv28-task-fields:169` states the same first-admitted behaviour, which matches the code. r74 section 4 item 1 (this claim, then at line 238); still open.
3. `2026-12-pv23-state-vocabulary-design-note.md:202`: "Rule reads `stop_reason` (`entities.py:1075-1088`)". Lines 1075-1088 are the `STOP_REASONS` tuple. `stop_reason` is a field of `Execution` at `entities.py:1240`. In `archeus/core` the only other readers are the schema and the TUI display, none of them a rule. r72 and r74 flagged the same pairing; still open.
4. `2026-12-pv3-message-modality-design-note.md:48`: dated re-anchor says "`POST_MESSAGE` at `archeus/api/schemas.py:1154`". Line 1154 is `IMPORT_MEETING`; `POST_MESSAGE` is at 1159. Drift in dated text (the checker passes it because it is within 15 lines). Not edited.
5. r74 section 4 items are now at different lines because the notes grew: item 1 is `pv24:242` (was 238); item 4 is `pv28-task-fields:169` (was 168). r74 item 3 (`boot` at `manager.py:1036`, current 1067): the current `boot` def is at `archeus/core/execution/manager.py:1083`, since `manager.py` changed after the r74 base. Dated text, not edited.

## 5. Not checked

- The 1239 WEAK rows were not verified individually (the tool checks only cites with a backticked identifier). By hand, only the rows named in section 3 were read. Not read: `pv6-desktop-control:91` `routes.py:1005-1011` and `auth.py:278`; `pv6:91` `rules.py:23`, `engine.py:129`; `chat-confirm:36` `routes.py:888-899` (the `post_message` decision branch; passed by the tool, not read line by line); `chat-confirm:32` `routes.py:880-882` (the `post_message` docstring, read: it describes the decision path); `chat-confirm:35` `routes.py:1222-1223`, `knowledge.py:88`; `chat-confirm:37` `grammar.py:27-30`, `:140-142`, and `routes.py:766-771` (`estop` def at 769); `chat-confirm:28` (REANCHORED, dated), `shapes.py:79-83`.
- The 229 UNRESOLVED rows (partial paths and bare basenames with several candidates, and files outside the repo such as `owner-answers-r59.md`) were not counted as checked.
- The 6 REANCHORED rows: the new anchor is OK by the tool's 15-line window; `pv3:48` is off by 5 lines (section 4 item 4).
- Dated paragraphs and bare `:N` mentions without a path are not checked (by design of the tool).
- Records (section 3) were not re-verified against the r73/r74 checks that wrote them.

## 6. Tool findings for the tool owner

1. A GONE row can come from a claim's test name, not from the cited code: `pv2-voice:80` has the identifier `test_csp_unchanged_under_option_a` (a planned test name, not in `auth.py`) while the cited line is the CSP string. The tool should read the identifier from the cited span, not from the whole clause.
2. A STALE marker's own `path:line` cite is counted as WEAK (the `auth.py:28` in `chat-confirm:80`). Expected; noted so the count is not read as a regression.
3. REANCHORED passes when the new anchor is within 15 lines of the identifier, so `pv3:48` (`POST_MESSAGE` at 1154 vs def 1159) passes. A tighter window for dated re-anchors would catch it.
4. Records of the form "MOVED: X to :N" are flagged on the old number. These are held here, but the tool cannot tell a record from a body cite.

Tool not changed (the card said no tool edit).

## 7. Denials

None.
