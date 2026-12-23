# V2 seam checks: read-only V1 seams against two V1 code states

Scope: the "read-only V1 seam checks" in `2026-12-v2-critical-path.md` section 3 (lane L4), and the
V1 seams in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` section 13. No owner answer is needed
for any row. No decision is made here.

Two columns, two commits, both read-only:

- **cb36290f** = this worktree (`push-v2doc-w`, branch `v2note-w`, based on `origin/archeus-v1-rearchitecture`).
  It lacks `archeus/node/broker.py`, `broker_listener.py` and `mxc.py`.
- **int35** = `D:/archeus-worktrees/archeus-int35`, branch `pv20-int35`, head `8498994c`. This is the
  integration code the V2 documents sit on. It has the broker and MXC files.

Section 13 says its cites were checked at `7ce296cd`. Neither column is that commit, so cite drift
is expected. An int35 cite that matches exactly is strong evidence the note was written against that
state.

Verdict key: TRUE = the claim holds. STALE = the claim holds but the cite names another line (new line
given). WRONG = the claim does not hold, or the cite names another construct. UNVERIFIED = not read in
that column (reason given). CONFLICT = the code disagrees with another V2 claim; flagged, not decided.
Every line was read at the file:line given (PINNED).

## Section 3, lane L4 (critical-path note)

| seam | V2 claim (doc section) | cb36290f file:line | cb36290f | int35 file:line | int35 | evidence (int35) |
|---|---|---|---|---|---|---|
| Attention item shape | `_item` returns kind, ref, state, reason_code, reason, mission_id, project_id, since; no id, no version (PV-5 §2.1) | `archeus/core/application/attention.py:53-58` | TRUE | same | TRUE | `_item` at :53, dict :54-58; no id or version key |
| Attention kinds fixed | `KINDS` (PV-5 §2.1; section 13) | `attention.py:19` | TRUE | `attention.py:19` | TRUE | `KINDS = (...)` at :19 |
| GET /v1/attention | `routes.py:669` answers `GET /v1/attention` (PV-5 §2.1) | handler `:615`; row `:1223`; :669 blank | STALE | `routes.py:669` `attention_items`; row `:1317` | TRUE (route row cite STALE) | :669 is the handler |
| GET /v1/status | `routes.py:1179` is `GET /v1/status` (PV-5 §12 item 2) | handler `:317`; row `:1087`; :1179 is a handoff row | STALE | `routes.py:1179` `Route('GET', '/v1/status', status, ...)` | TRUE | exact |
| Launch scopes | `auth.py:30` `LAUNCH_SCOPES = ('observe',)` (PV-5 §2.4) | `auth.py:29` (`:30` is `LAUNCH_TTL_S`) | STALE | `auth.py:30` | TRUE | exact |
| Pair scopes | `auth.py:36` `PAIR_SCOPES` (PV-5 §2.4) | `auth.py:35` (`:36` is `PAIRED_TOKEN_DAYS`) | STALE | `auth.py:36` `PAIRED_TOKEN_DAYS`; `PAIR_SCOPES` at :36 | TRUE | `PAIR_SCOPES = ('observe', 'control', 'approve')` at :36 |
| Tray is a QSystemTrayIcon | `gui_qt.py:198` (PV-5 §2.5) | `gui_qt.py:198` | TRUE | `gui_qt.py:197` | STALE | `tray = QSystemTrayIcon(plain, app)` at :197 |
| Page in same process as tray | `gui_qt.py:242` `Page(profile, view)` (PV-5 §2.5) | `gui_qt.py:242-243` (`:242` is `QWebEngineView()`) | STALE | `gui_qt.py:242` `page = Page(profile, view)` | TRUE | same `run_v1` (def :137 int35, :138 cb) |

## Section 13 (ASSISTANT_LAYER), V1 seams

| seam | V2 claim (doc section) | cb36290f file:line | cb36290f | int35 file:line | int35 | evidence (int35) |
|---|---|---|---|---|---|---|
| Attention items: no id, no version | `_item` has no id or version; `AttentionItem` `generated.ts:66` (sec 13) | `attention.py:53-58`; `generated.ts:66` | TRUE | same | TRUE | `export interface AttentionItem` at generated.ts:66 |
| Reconnect replay `seq > cursor` | `api-and-realtime.md:199-200`; `sse.py:6`; `sse.py:149-151` `_page` (sec 13) | doc `:199-200` TRUE; `sse.py:6` TRUE; `_page` at `sse.py:144` | TRUE (`_page` STALE) | doc `:199-200` is a table row and heading; replay text is at doc `:207`; `sse.py:6` TRUE; `_page` at `sse.py:149` | STALE (doc cite); `sse.py` TRUE | `_page` cite holds in int35; the doc line moved |
| Message: no modality, no engine fields | `Message` at `entities.py:698-736`; `_check` `:716` (sec 13) | `Message` at `:587-603`; `_check` `:604`; :698-736 is `Mission` | TRUE (cite WRONG) | `Message` at `entities.py:698`, `_check` `:716` | TRUE | no modality or stt field in either tree; int35 cites hold exactly |
| Device: no input kind; credential returns only device_origin | `Device` `entities.py:297`, `origin` `:318`; `credential` `queries.py:158-172`, `device_origin` `:170` (sec 13) | `Device` `:203`, `origin` `:222`; `credential` `queries.py:135-147` | TRUE (cites WRONG/STALE) | `Device` `:297`, `origin` `:318`; `credential` `queries.py:158`, `device_origin` `:170` | TRUE | no `input` field on `Device` in either tree |
| POST_MESSAGE closed, no voice block; `schemas.py:806` open Message | `schemas.py:1116-1128`; closed via `shapes.py:69-72`; `schemas.py:806` (sec 13) | `POST_MESSAGE` `schemas.py:1090`; `validate` reads `open` at `shapes.py:57`; :806 UNVERIFIED | TRUE (cites STALE; :806 UNVERIFIED) | `POST_MESSAGE` `schemas.py:1116`; `CLARIFY` `:1129`; `shapes.py:69-72`; `'Message': {... 'open': True` at `schemas.py:806` | TRUE | no `voice` key in `archeus/api/schemas.py` |
| Local token: every scope; plaintext file | `auth.py:27` `LOCAL_SCOPES`; `auth.py:8-10`; `runtime.py:605` (sec 13) | `LOCAL_SCOPES` `auth.py:26`; docstring `:8-10` TRUE; `runtime.py:564` | TRUE (cites STALE/WRONG) | `auth.py:27`; docstring `:8-10`; `runtime.py:605` | TRUE | exact |
| Mission verbs from a message act with no modality check | `intent.py:107-125` (`grammar.resolve` `:123`); `apply_control` `conversation.py:227-265`; pause/resume/cancel `:246` (sec 13) | `intent.py` resolve call `:113`; `apply_control` `:213` | TRUE (cites STALE) | `intent.py:123`; `apply_control` `:227`; `:246` | TRUE | no `modality` or `voice` under `archeus/` in int35 (grep) |
| Voice devices keep control scope; direct mission routes open; `create_mission` `:164-166`; `server.py:369-370` (sec 13) | resume/start/pause-all/resume-all/reprioritise `routes.py:1150-1161`; `:1252` stop | rows `:1064-1068` (pause-all etc.), `:1156-1160` (stop); `create_mission` `:158` | WRONG (cites) | rows `:1150` resume, `:1156` pause-all, `:1160` reprioritise, `:1252` mission stop; `create_mission` `:162`; `server.py:527` is the scope check | TRUE (cites STALE for `create_mission` and `server.py`) | int35 route rows match `:1150-1161` and `:1252`; `server.py:369-370` does not (scope check at :527) |
| Clarify route: no provenance; CLARIFY closed; `choose` `:593` (sec 13) | `clarify_intent` `routes.py:891-900`; `post_message` `:855`; `CLARIFY` `:1129`; `choose` `:593` | `clarify_intent` `:834`; `post_message` `:792`; `CLARIFY` `:1103`; `choose` `:577` | WRONG/STALE | `clarify_intent` `:891`; `post_message` `:855`; `CLARIFY` `:1129`; `choose` `:593` | TRUE | exact |
| Resource directives write preferences with no modality check; `resolve_directive` `:744`, `directive()` `:776`, `mission.updated` `:798` (sec 13) | as cited | `resolve_directive` `:711`; `directive` `:743` | STALE | `resolve_directive` `:744`; `directive` `:776`; `:798` is `if cards:`; `mission.updated` emitted at `:530` | TRUE (`:798` cite STALE) | no modality check in int35 |
| Decisions and confirms take the verb from text | `decide_by_message` `:132-158`, `decision=p.verb` `:145`; `confirm_by_message` `:294-320`, verb check `:301` (sec 13) | `decide_by_message` `:125`; `:145` UNVERIFIED; `confirm_by_message` `:280`; `:301` UNVERIFIED | UNVERIFIED for :145 and :301 | `decide_by_message` `:132`; `decision=p.verb` `:145`; `confirm_by_message` `:294`; verb check `if p is None or p.verb != 'stop'` `:301` | TRUE | exact |
| Route dispatch decides the path a message takes; `post_message` `:855-900` (sec 13) | as cited | `post_message` `:792` | STALE | `post_message` `:855` | TRUE | exact |
| Grammar maps bare `stop`; `:152` mapping, `stop_running` `:162` (sec 13) | as cited | mapping `:149-152`; `stop_running` `:152` | STALE | `stop` mapping `:159`; `stop_running` `:162` | TRUE (`:152` STALE; `:152` is a different line) | `verb = 'stop_running' if m.state == 'EXECUTING' else 'cancel'` at :162 |
| ADR-0050 §4 spoken "stop" through grammar | `ADR-0050.md:41-43` (sec 13) | same | TRUE | same | TRUE | "A spoken 'stop' is a user message and goes through the grammar" at :41-43 |
| "by voice alone" (ADR-0050 §2, ADR-0042 §7) | `ADR-0050.md:32`; `ADR-0042.md:55-58` (sec 13) | `:32` and `:57-58` | TRUE | `ADR-0050.md:32`; `ADR-0042.md:58` | TRUE | quote present in both |
| CSP `script-src 'self'` | `auth.py:41` (sec 13) | script-src on `:40`, `:41` is `frame-ancestors` | STALE | `CSP = (...)` at `:41` holds `script-src 'self'` | TRUE | exact |
| Task has no issued base revision | `Task` `entities.py:1040-1120`; `Execution.seed_revision` `:1197`; `dispatch_task` `work.py:324` (sec 13) | `Task` `:891-960`; `seed_revision` `:1030`; `dispatch_task` `work.py:318` | WRONG/STALE | `Task` `:1040-1120`; `Execution.seed_revision` `:1197`; `dispatch_task` `work.py:324` | TRUE | no base field on `Task` in either tree |
| Task has no claim, no lease | `entities.py:1040-1120` (sec 13) | no `claimed_by`, `lease` on `Task` | TRUE | none on `Task` | TRUE | `launch_claimed_seq` is an Execution field, unrelated |
| Task has no `verify_command` or `review_gate` | `entities.py:1040-1120` (sec 13) | none | TRUE | none | TRUE | grep, both trees |
| Empty `touches` skipped by serialise, not checked by problems | `validate.py:151-152` (serialise), `:178` (problems) (sec 13) | `serialise` `:115` (`touches` read `:118-130`); `problems` `:156` | TRUE (cites STALE) | `serialise` `:137` (`touches` read `:151-152`); `problems` `:178` | TRUE | `touches` is read only in serialise |
| Task states: SKIPPED terminal, no REJECTED state | `states.py:133-160`; SKIPPED `:160` (sec 13) | same | TRUE | `SKIPPED` `:160` | TRUE | exact |
| No named-pipe broker; broker and MXC files | `isolation.py:39` `CAPABILITIES`, `:43` `NETWORK_CAPABILITY_SIDS`, `:55` `PRODUCTION_DISPATCH_ENABLED`, `:2254` kill-on-close; `broker.py`, `broker_listener.py`, `mxc.py` docstrings (sec 13) | `isolation.py:70`, `:74`, `:86`; kill-on-close `:338`, `:973`, `:1016`; broker/MXC files absent | TRUE for no pipe (cites STALE); broker/MXC UNVERIFIED (files absent) | `isolation.py:40` `CAPABILITIES`, `:44`, `:56`; kill-on-close flag set `:2259` (constant `:2195`); `broker_listener.py:1-3` loopback "in place of the named pipe" TRUE; `broker.py:18-20` MXC loopback listener TRUE; `broker.py:4-6, 13` still describe the pipe, and `NativeTransport` refuses it (`:13-16`); `mxc.py:7` host-user tokens, not AppContainer SIDs TRUE; zero `pipe` in `isolation.py` | TRUE for the cited docstrings and no-pipe part (cites STALE at `:2254`) | see evidence |
| ADR-0053 status: AppContainer plan holds, MXC host-user model does not | Part of the same row (sec 13), and the owner ruling 2026-12-02 cited there | not read (files absent) | UNVERIFIED | `ADR-0053.md:3` Status: MXC **base-container** tier selected, amended 2026-10-29/30; executions separated "not by an AppContainer identity and not by an AppContainer SID" (F1a) | CONFLICT | the V2 row says the MXC host-user model "does not" hold; int35 ADR-0053 says MXC is the selected backend. Owner to reconcile; not decided here |
| R3-B provider access target and its condition | `ADR-0053.md:120-126`; `providers.md:148` (sec 13) | not read in cb (cites as given) | UNVERIFIED (cb) | R3 at `ADR-0053.md:159-165`; `providers.md:153` `ANTHROPIC_BASE_URL` | TRUE (cites STALE) | substance: R3-B target, condition at :164-165 |
| Default ACLs on user and tool paths | `isolation.py:212` `BROAD_PRINCIPALS`; `:2061` `broad_writer` (sec 13) | `BROAD_PRINCIPALS` `:191`; `broad_writer` `:1767` | STALE | `BROAD_PRINCIPALS` `:213`; `broad_writer` `:2066` | TRUE (cites STALE) | both names exist; the ACL dump (probe P1) not run |

## Summary

- **L4 table, recounted from its 8 rows.** "Exact" = verdict TRUE in that column. "Hold" = verdict TRUE or
  STALE (claim true, cite drifted). Rows 27 and 28 give no line cite in the claim column; they are counted by verdict.
  - **cb36290f:** 3 of 8 exact (rows: attention item shape, attention kinds, tray `gui_qt.py:198`). 5 STALE
    (GET /v1/attention, GET /v1/status, launch scopes, pair scopes, page in same process). 8 of 8 hold.
  - **int35:** 7 of 8 exact. 1 STALE (tray `gui_qt.py:198` is at :197). 8 of 8 hold.
  - The earlier "2 of 7" and "5 of 7" did not match the table and are withdrawn.
- **Section 13:** the claims hold in substance in both trees. The cb36290f column is mostly stale cites
  and the int35 column is mostly exact cites, so the V2 notes were written against a state closer to int35.
- **One CONFLICT for the owner:** the ADR-0053 status in int35 selects MXC base-container with the host
  user's SID; section 13's "no named-pipe broker" row says the MXC host-user model does not hold.
- **Section 13 header note:** its statement that `Message` is at `entities.py:587-603` matches cb36290f
  but not int35, where `Message` is at `:698`. The header and rows disagree across trees. Recorded, not fixed.
- **Still UNVERIFIED:** `broker.py` and MXC in cb36290f (absent); `conversation.py:145` and `:301` in cb36290f;
  `ADR-0053` status in cb36290f.
