# V2 notes: claim audit of the API routes, scopes and authentication

Card fyq1433, phase A1, kind docs. Checked at `ad700e46` (worktree `D:/archeus-worktrees/pv20-fyq1433`, branch `pv20-fyq1433`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted. Cite drift (a right behaviour at a wrong line) is recorded in the verdict column as "HOLDS (cite drift)"; a cite that points at the wrong code while the claim itself holds is "HOLDS (cite wrong)".

## Method

1. Scope: the V2 design notes under `docs/research/` that match `2026-12-pv*`, `2026-12-xr*` or `2026-12-v2-*` with `-note`, `-draft` or `-entry*`, and that mention `routes.py`, `auth.py`, pairing, a token, a scope, a credential, `expires_at`, the PIN, `device_origin` or an `/api/` route (`git grep -l`, then the keyword lines of each hit). Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) and `docs/architecture` were skipped. Claims already verdicted in the conversation, execution and mission-attention audits (their tables, by note:line) were skipped.
2. Code read at `ad700e46`: `archeus/api/auth.py` in full (353 lines); the route table `ROUTES` (`archeus/api/routes.py:1216-1422`, every row listed) and its class map (`_NAMED`, `CLASS`, `PRIVILEGED`, `REPLAYABLE`); the handlers `launch_code`, `launch_redeem`, `pair_start`, `pair_redeem`, `post_message`, `decide_approval`, `_with_step_up`, `_step_up_failed`, `estop`; `archeus/api/server.py` (`authenticate`, the request pipeline lines 494-570, the origin gate, the queued-command check); `archeus/api/origin.py:17`; the pairing code (`grep -rn pair archeus/`: `commands.py` `hash_pin`, `pin_matches`, `register_device`); `archeus/core/application/queries.py` (`credential`, `view`, `devices`, `get_plan`, `mission_plan`); `archeus/core/application/authorization.py` (`_principal`, `pin_verdict`, `_step_up_valid`, `decide`, `request`); `archeus/cli/gui.py` (the V1 shell's scopes and calls); `archeus/api/schemas.py` (`POST_MESSAGE`); `archeus/core/domain/shapes.py:79-86`; `clients/app/src/api/generated.ts:691-701, 1291-1301`.
3. Files named in the brief: `archeus/api/routes.py`, `archeus/api/auth.py` and `clients/app/src/api/generated.ts` exist (`git ls-files`). Every other file read exists too.
4. For every sentence in scope that states what the code does today, the cited code was opened and the behaviour traced through the branch that decides it. A proposal ("would", "should", "proposed", "recommend", options, owner questions) is out of scope and is not in the table.
5. Verdict rule: HOLDS (the behaviour the sentence states is what the code does; a line-number error alone is cite drift); CONTRADICTED (the stated behaviour is not what the code does; the code line is given); UNCLEAR (the code read does not settle it, reason given).
6. Each CONTRADICTED row got a dated STALE marker after its sentence in the `[STALE at <sha>, <date> (<card>): ...]` form. No other edit was made.
7. The attestation question (pv7:27 and xr2:50, "an execution peer attested as inside an execution boundary is refused") was read in full. Today `attest_user` (`auth.py:104-107`) returns USER for every peer, so no peer reaches the refusal; but `server.py:529-531` refuses any attested origin other than USER, so the sentence holds for the case it describes. Marked HOLDS (qualified), not CONTRADICTED.

## Table

Columns: note:line | claim (short) | verdict | code line at `ad700e46`. Note short names: pv2 = `2026-12-pv2-voice-capture-vad-stt-design-note.md`; pv3 = `2026-12-pv3-message-modality-design-note.md`; pv5 = `2026-12-pv5-tray-hotkey-design-note.md`; pv6 = `2026-12-pv6-desktop-control-adr-draft.md`; pv7 = `2026-12-pv7-browser-capability-adr-draft.md`; pv14 = `2026-12-pv14-telemetry-off-verification-design-note.md`; pv15 = `2026-12-pv15-spoken-attention-design-note.md`; pv16 = `2026-12-pv16-desktop-shell-probe-note.md`; pv17 = `2026-12-pv17-mcp-server-tool-design-note.md`; pv28 = `2026-12-pv28-mission-cards-design-note.md`; v2-a1 = `2026-12-v2-a1-microphone-threat-entry.md`; v2-m11 = `2026-12-v2-m11-stt-model-pin-note.md`; xr2 = `2026-12-xr2-browser-boundary-design-note.md`; xr6 = `2026-12-xr6-desktop-capability-design-note.md`; xr7 = `2026-12-xr7-message-modality-design-note.md`.

| note:line | claim | verdict | code line |
|---|---|---|---|
| pv17:44 | every route row has a scope: observe, control, approve or admin | CONTRADICTED | public rows have scope None: `routes.py:1217-1221`, `:1254` (launch/redeem), `:1262` (pair/redeem); docstring `routes.py:3-5` says so. [STALE marker added] |
| pv17:44 | every observe route is class observe; an unclear class counts as privileged | HOLDS (cite drift) | `routes.py:1461` (CLASS from scope == observe), `:1424-1427` docstring, `server.py:521` default 'privileged' |
| pv17:46 | scope enforced in one place: 403 scope_required when route.scope not in principal scopes | HOLDS (cite drift) | `server.py:539-540` |
| pv17:46 | a handler re-checks scope for its sub-operations (grant scopes, pair scopes, approve on a chat decision) | HOLDS (cite drift) | `routes.py:226-228`, `:287`, `:899-900` (cited `:889-890` is the stop-card control branch) |
| pv17:48 | authenticate reads the bearer token, hashes it, looks it up with queries.credential; token in query refused | HOLDS (cite drift) | `server.py:294-301`; `queries.py:164`; `server.py:505-506` |
| pv17:58-69 | the read tools map to observe routes (status, projects, missions, plan, trace, attention, digest, approvals, events, executions, search, knowledge, context preview) | HOLDS (cite drift) | `routes.py:1267-1269`, `:1226-1228`, `:1410`, `:1406`, `:1280`, `:1386-1387`, `:1250`, `:1332`, `:1289-1290`, `:1285` (all scope observe) |
| pv17:75-79 | create, pause, resume, start, stop, post_message and feedback need control | HOLDS (cite drift) | `routes.py:1234-1241`, `:1338-1340`, `:1366`, `:1304` (all scope control) |
| pv17:96-97 | approval decide, plan edit, verification decide and mission review need approve | HOLDS (cite drift) | `routes.py:1388`, `:1232`, `:1395`, `:1399` (all scope approve) |
| pv17:98 | launch/code, pair/start, pair/redeem and revoke are class authority | CONTRADICTED | `_NAMED['authority']` `routes.py:1431-1433` lists launch/code, launch/redeem, pair/start, pair/redeem only; `POST /v1/devices/{id}/revoke` is in privileged (`routes.py:1450`). [STALE marker added] |
| pv17:99 | POST accounts and POST accounts/{id}/state need admin | HOLDS (cite drift) | `routes.py:1319`, `:1321` (scope admin) |
| pv17:100 | POST policies (rules, retire, profile), opt-ins, automations and provider-terms need admin | HOLDS (cite drift) | `routes.py:1374-1378`, `:1329`, `:1418`, `:1420`, `:1314` (scope admin) |
| pv17:101 | estop and rearm need control | HOLDS (cite drift) | `routes.py:1342-1343` (scope control) |
| pv17:102 | meetings import and POST projects need admin; knowledge forget is control in the privileged class | HOLDS (cite drift) | `routes.py:1306`, `:1270` (admin); `:1300` (control); privileged list `:1452-1459` includes knowledge/forget |
| pv17:108 | `_principal` requires a user_device principal and the approve scope; decide calls it | HOLDS (cite drift) | `authorization.py:613-617`; `:743` (`_principal(tx, actor, 'approve')`); route `routes.py:1388` |
| pv17:108 | decide never compares requested_by with the deciding actor | HOLDS | `authorization.py:408` is the only use of `requested_by` in the file (written, never read) |
| pv17:108 | a device with control and approve can start a mission and approve its own start request | UNCLEAR | `gate_start` and `request` (`authorization.py:393-408`, `:936-970`): the request write was read, the start path at `:936-970` was not traced to a runtime result (the note says the same) |
| pv17:109 | step-up with no proof passes only when no paired device exists | HOLDS | `authorization.py:656-657` |
| pv17:109 | pin_verdict is the only way a proof counts | HOLDS | `authorization.py:640-649`; the route's only caller `routes.py:1037` |
| pv17:109 | `_with_step_up` says the guard is access control only, the decision is in the application layer | HOLDS (cite drift) | `routes.py:1026` docstring; `:1020-1048` |
| pv17:110 | queries.devices returns no PIN record and no token hash | HOLDS (cite drift) | `queries.py:184-187` docstring; returned keys `:196-202` (no pin_hash, no token_hash) |
| pv17:110 | a token is returned once at mint and stored only as token_hash | HOLDS (cite drift) | `routes.py:250` (token_hash into command), `:260` and `:333` (token returned); `auth.py:58` token_hash |
| pv17:119 | a pairing grant is scoped by PAIR_SCOPES (observe, control, approve); pair_start rejects scopes outside it | HOLDS (cite drift) | `auth.py:38`; `routes.py:288-289` |
| pv17:120 | PAIRED_TOKEN_DAYS = 180 | HOLDS (cite drift) | `auth.py:39` |
| pv17:121 | transport is the Authorization Bearer header only; token in query refused; auth.live checks expiry and revocation | HOLDS (cite drift) | `auth.py:61-67`; `server.py:294-295`, `:505-506`; `auth.py:82-95` |
| pv17:122 | a non-paired credential is honoured only on the loopback Host; paired uses the remote host; privileged routes need it | HOLDS (cite drift) | `server.py:541-555` |
| pv17:122 | origin enforcement is off; the default attestor treats every peer as the user | HOLDS (cite drift) | `origin.py:17`; `auth.py:104-107` (attest_user returns USER) |
| pv17:123 | revoke is an admin route; a device may revoke itself | HOLDS (cite drift) | `routes.py:1256` (admin); `server.py:360-365` `_own_revoke`, used at `:539` |
| pv17:134 | `_with_step_up` counts PIN attempts and locks out | HOLDS (cite drift) | `routes.py:1020-1048`; `api.step_up.begin` `:1030` |
| pv17:138 | X-Archeus-Queued commands are refused unless replayable; only digest/ack is replayable | HOLDS (cite drift) | `server.py:565-569`; `routes.py:1487` (REPLAYABLE = digest/ack) |
| pv17:149 | origin.py:17 is False today | HOLDS | `origin.py:17` |
| pv3:48 | post_message reads decision and confirm; forwards text, conversation_id, in_reply_to and command; approve check for a decision; no other body key forwarded | HOLDS (cite drift) | `routes.py:879-900`: approve check `:899-900`; `homes` is set server-side `:897`, not a body key |
| pv3:49 | POST_MESSAGE keys are text, in_reply_to, command, decision, confirm, step_up, idempotency_key; closed, so an unlisted key is refused | HOLDS (cite drift) | `schemas.py:1159-1176` (exact key list); `shapes.py:82-85` refuses unknown names |
| pv3:100 | command is forwarded today | HOLDS | `routes.py:895-896` |
| pv3:53 | client Message type has an index signature | HOLDS | `generated.ts:691`, `:700` `[field: string]: unknown` |
| pv5:41, :57-59, :114-115 | the V1 shell requests observe and control, posts Pause all, reads event payloads; pause-all needs control | HOLDS (cite drift) | `gui.py:28`, `:188`, `:214-215`; `routes.py:1244` (pause-all, control); cited `:1174` is a blank line |
| pv5:42 | the V1 tray code does not read only GET /v1/status | HOLDS | `gui.py:188`, `:214-215`; `/v1/status` is observe at `routes.py:1267` |
| pv5:4 | routes.py:1174 is now a blank line | HOLDS | `routes.py:1174` blank |
| pv6:13 | `_with_step_up` at `routes.py:1020`, called from decide_approval; the approval decision route is decide_approval; `routes.py:888-895` is post_message | HOLDS (cite drift) | `routes.py:1006` (decide_approval), `:1010` (call), `:1020` (def); post_message `:879` |
| pv6:14 | LIMIT = 5 is the step-up lockout; FAIL_LIMIT = 10 is a different limit (redeem failures) | HOLDS (cite drift) | `auth.py:291` (LIMIT = 5), `:252` (FAIL_LIMIT = 10), `:273-278` (redeem breaker) |
| pv6:50 | `_with_step_up` counts a paired client's PIN proof; lockout after LIMIT = 5 wrong proofs | HOLDS | `routes.py:1029` (counted only when paired), `:1056`; `auth.py:291` |
| pv6:92 | five wrong proofs lock proof for 15 minutes, doubling on each repeat, with an audit row; the device stays paired | HOLDS (cite drift) | `auth.py:292` (WAIT_S 900), `:331` (doubling); `routes.py:1051-1066` (row owed; no revoke) |
| pv7:27 | an execution peer attested as inside an execution boundary receives no user-device authority and is refused every effect | HOLDS (qualified) | `server.py:529-531` refuses any attested origin other than USER; `attest_user` (`auth.py:104-107`) never returns another origin today, so the case is not reached |
| pv7:27 | origin enforcement is off (origin.py:17); the enforcement branch is server.py:511-514 | HOLDS (cite wrong) | `origin.py:17` (False). Enforcement branches are `server.py:524` and `:556`; `:511-514` is the stopping check |
| xr2:50 | Core listens on loopback and checks origin (auth.py:117-124, server.py:488) | HOLDS (cite drift) | `auth.py:110-146` (Origin); Host and fetch-metadata checks `server.py:497-502` |
| xr2:50 | origin enforcement is off by default; an execution peer attested inside a boundary is refused | HOLDS (qualified, cite wrong) | `origin.py:17`; `server.py:529-531`; enforcement branch is `:524`, not `:511-514` |
| xr2:65 | the origin gate is off and covers only Core's own API | HOLDS | `origin.py:17`; the gate is in the Core handler (`server.py:524`, `:556`) |
| xr6:71 | API scopes are observe, control, approve and admin (auth.py:25); coarse per route (routes.py:1354-1362) | HOLDS (cite drift) | `auth.py:27` (SCOPES); `routes.py:1354-1362` (control and observe rows) |
| xr6:72 | approving an ASK uses approve (routes.py:888-889) | HOLDS (cite wrong) | the approval route `routes.py:1388` requires approve; the chat path checks approve at `:899-900`; `:888-889` is the stop-card control comment |
| xr7:44-45 | the decision path checks approve, a displayed card and step-up; it does not check origin because origin is not stored | HOLDS | `routes.py:899-900` (approve only, no origin check); `entities.py` Message has no origin field (`Device.origin` at `:333` is the only origin field) |
| xr7:61 | POST_MESSAGE schema is closed (shapes.py:69-72) | HOLDS (cite drift) | `schemas.py:1159-1176` (no `open` key); `shapes.py:82-85` |
| pv15:47, :119 | the tray reads /v1/status only (V2:180) | UNCLEAR | the sentence restates the V2 spec for a reader that is not built; the V1 shell in code reads events and posts pause-all (`gui.py:188`, `:214-215`). Not settled whether "the tray" means the V2 reader |
| pv2:46 | auth.py:41-42 CSP: script-src 'self' with no 'wasm-unsafe-eval'; default-src, connect-src, img-src, frame-ancestors | HOLDS (cite drift) | `auth.py:43-44` |
| pv16:45 | CSP directives listed, no 'wasm-unsafe-eval' | HOLDS (cite drift) | `auth.py:43-44` |
| pv14:121 | the CSP policy at auth.py:41-42 is the one V2 names for XR-4 | HOLDS (cite drift) | `auth.py:43-44` |
| v2-a1:4 | routes.py:876 post_message moved to :879; :876 is the slash catalogue | HOLDS | `routes.py:876` (slash catalogue), `:879` (def post_message) |
| v2-a1:5 | CSP at auth.py:42 | HOLDS (cite drift) | `auth.py:43-44` |
| v2-a1:7 | ORIGIN_ENFORCEMENT_ENABLED = False at origin.py:17, pinned by a test | HOLDS | `origin.py:17`; `tests/v1/unit/test_api_origin.py:93-94` (test read, not run) |
| v2-m11:110 | the token hash (auth.py:57) and the PIN hash (commands.py:108) hash secrets | HOLDS (cite drift) | `auth.py:58` (token_hash), `commands.py:104-109` (hash_pin, pbkdf2) |
| pv28:27 | get_plan builds tasks from view(t); view returns the entity dict plus row metadata | HOLDS | `queries.py:478`; `queries.py:58-61` |
| pv28:27 | objective, expected_output, boundaries, touches and acceptance reach the client today | UNCLEAR | the Task entity has the fields (`entities.py:1113-1115`) and `view` sends them; the response schema filter was not read (the note marks the same as UNVERIFIED) |
| pv28:28 | the client Task type declares acceptance and an index signature; objective etc. are not typed | HOLDS (cite drift) | `generated.ts:1291-1301` (acceptance, `[field: string]: unknown`) |
| pv28:64 | the route at routes.py:145-147 returns queries.mission_plan | HOLDS (cite drift) | `routes.py:145-147`; `queries.py:500` |

## Counts

- Rows in the table: 62.
- HOLDS: 57 (of which 2 are "qualified" and 3 are "cite wrong", the claim itself holding in each case).
- CONTRADICTED: 2 (pv17:44 scope on every row; pv17:98 revoke in the authority class). Both got a STALE marker.
- UNCLEAR: 3 (pv17:108 self-approval chain; pv15:47 and :119 tray reader; pv28:27 field reaches client).

## Deviations from the brief

- The brief asks for every sentence in scope. Each in-scope note was read through its keyword lines and the sentences that state current behaviour were opened in full. Lines that only mention "scope" or "token" in a proposal or a design list were not all re-read one by one (see the not-checked list).
- chat-confirm (`2026-12-v2-chat-confirm-voice-note.md`) was not re-audited: every row of it is in the conversation audit's table (`2026-12-v2-conversation-claims-audit.md`), so it is skipped.
- Broker and harness token claims (`2026-12-pv20-probe-p6-plan.md` lines 19-50, `2026-12-v2-missing-seams-design-note.md` lines 77-87, the `sk-ant-api` allow-list in `2026-12-xr2-browser-boundary-design-note.md:64`, the credential lines in `2026-12-pv7-browser-capability-adr-draft.md`) concern the execution broker, not the Core API or its authentication; they were left out.
- The cite checker was not run in this round; line numbers are noted as drift from the code read.

## What was not checked

- Proposals, options, recommendations and owner questions in every in-scope note (pv17 sections 3-4 and Q1-Q5; pv3 items 2-5 of the proposed change list; pv2 options; pv6 and pv7 options; xr6 and xr7 proposed changes; pv28 proposed fields).
- Tests named or pinned in the notes: `tests/v1/unit/test_v2_seams_pin.py:58` (pv3:49), `tests/v1/unit/test_api_origin.py:93-94` (read, not run), `tests/v1/contract/test_api_generated.py` (xr7, pv3), the test names in pv6 and pv17. No test was run.
- Broker, harness and sandbox credential claims (listed above); execution machine and step-up for the execution side (pv6:10-12, `authorization.py:399-408`: approval step_up derivation, read only as far as `request`).
- The authorization.py start path beyond `request` (`gate_start`, `:936-970`), so pv17:108 is UNCLEAR.
- Keyword-only hits judged not to be API or auth claims, from the grep line and its neighbour, not opened in full: pv4, pv8, pv9, pv13 (readiness and confinement), pv19, pv21, pv23 (design, ADR), pv24 (claim-lock, placement), pv25, pv26, pv27 (host-load, resource-gate), pv28-code-evidence, pv28-task-fields, pv1, xr8, xr9, v2-microphone-threat-entry-draft, v2-missing-seams (except the broker lines above), v2-m11 (other lines).
- Earlier-audit rows, already verdicted and not repeated: pv15:43-46, :53, :127, :129; pv17:36, :63; pv19:31, :35; xr7:29, :32, :37, :41, :77; xr8:87-89; and the chat-confirm rows (all).
- The pv15 open-item sentences about the Attention route cursor (pv15:127, :140-142) and pv15:25 (the V2 tray reader, same as pv15:47).
- Cite checker: not run.
