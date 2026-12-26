# PV-17: Archeus MCP server tool design (design note, research only)

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `ROUTES` at `archeus/api/routes.py:1216` (was :1146); `requested_by` on the approval entity at `archeus/core/domain/entities.py:2159` (was :2022; the checker's :2161 is the `step_up` line).

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- MOVED: `claude_sessions/mcp.py:289` (`mcp_cli`): now `claude_sessions/mcp.py:335`. `get_mcp_status` is at `:31` (the `:30` cite in the same bullet is one line off; not in this row).

Re-anchored 2026-12-07 (fyq1157), on base `508373ea`. Old text kept below.
- `claude_sessions/gui_api.py:5172`, `:5174`, `:5255` (GONE row, note line 26): MOVED to `:5220` (`'/api/mcp': api_mcp_get`), `:5222` (`/api/mcp/detail`) and `:5303` (`/api/mcp/add`). `_list_servers` is `claude_sessions/mcp.py:371` (the note's `mcp.py:325` is stale; `mcp_cli` is `:335`). Claim holds: Archeus still reads the `mcp list` output of other harnesses.
- `archeus/api/auth.py:94-97` (GONE row, note line 113): MOVED to `archeus/api/auth.py:99-102`; `attest_user` still returns USER for every peer. `ORIGIN_ENFORCEMENT_ENABLED` is not in auth.py: it is `archeus/api/origin.py:17` (`= False`, unchanged). Claim holds: origin enforcement is off, so any local token holder is the user.

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/api/routes.py:1146` -> line 1216 (`ROUTES` defined there, moved from line 1146); `archeus/core/domain/entities.py:2022` -> line 2153 (`requested_by` defined there, moved from line 2022). GONE: `claude_sessions/gui_api.py:5172` (`_list_servers` not in the file; no removing commit); `archeus/api/auth.py:94-97` (`ORIGIN_ENFORCEMENT_ENABLED` not in the file; no removing commit).

**Status:** research note for the owner, no decision. **Card:** fyq757 (phase A1). **Base:** `602c8d81` when first written; every cite re-read on `a5854dfa` in the r68 consistency pass (card fyq760, see `docs/research/2026-12-v2-notes-consistency-r68.md`).
**Scope:** what an Archeus MCP server would expose, mapped onto the Core API that exists today, and what it must never expose. No code, no tests, no change to architecture documents or ADRs.
**Citations:** every `file:line` below was opened in this worktree. Items marked UNVERIFIED were not opened or not run.

## 1. Requirement

The row, quoted:

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:496`: `| PV-17 | Archeus MCP server tool design | F-24 | API | post-V1 (plan §33 Q13) | Q13 | **yes**, when scheduled | V2 | — | parked |`
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:89` (row 24): "Archeus as an MCP server for other harnesses (F-24, PV-17) | a second public surface for other harnesses | PV-17 | post-V1 | Q13 (plan §33) | an ADR when scheduled; no MCP surface before V1 closes".
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:548` (F-24): "tool design for an MCP server | V2 | PV-17 | none | yes | Q13".
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:628`: "Q13 (plan, deferred) ─► PV-17 ─► ADR when scheduled".
- `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:1617` (§33 open questions, section header at `:1601`): "| Q13 | Archeus as an MCP server for other harnesses | DEFERRED | engineering | after V1 |".
- `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:1474`: "Deferred past V1: ... Archeus-as-MCP-server, multi-user workspaces, ...".
- `docs/architecture/decisions/ADR-0006.md:7`: "Exposing Archeus as an MCP server to a harness is deferred."
- `docs/architecture/decisions/ADR-0006.md:11`: "An MCP-server brain would ... hold tools broad enough to approve its own proposals."

Reading: the surface is deferred until after V1. When it is scheduled, an ADR is needed first. PV-17 has no owner question in the owner index. Only the MCP-opt-in question CON-C02 exists (`docs/research/2026-12-v2-owner-decisions-index.md:235`). That question is about inbound MCP config, not about Archeus as a server, so it is cited here and not repeated.

## 2. Two different things named "MCP"

- **Archeus reads MCP config today.** `claude_sessions/mcp.py:30` (`get_mcp_status`) runs `<cli> mcp list` (`claude_sessions/mcp.py:390` `mcp_cli`, `:325` `_list_servers`). The legacy GUI routes are `claude_sessions/gui_api.py:5172`, `:5174`, `:5255` (`/api/mcp`, `/api/mcp/detail`, `/api/mcp/add`). This is a client of other harnesses' MCP configuration. It is not a server.
- **Archeus is an MCP server.** Does not exist. No `archeus/` module serves MCP. Core's MCP mentions are all inbound config: the opt-in kind `mcp` (`archeus/core/domain/entities.py:1683`, `archeus/core/application/optins.py:43-53`), the MCP config sweep (`archeus/core/execution/manager.py:1017`), the `.mcp.json` denylist entry (`archeus/core/execution/origin.py:16`) and the opt-in comment (`archeus/api/routes.py:636`). None of them serves MCP. The execution rule is in ADR-0049 and ADR-0053 (section 2, below).

PV-17 is the second. Any work on the first must not be counted as progress on PV-17.

Inbound MCP opt-ins for executions are closed: no MCP opt-in is admitted to an isolated execution (`docs/architecture/decisions/ADR-0053.md:320`, `docs/architecture/decisions/ADR-0049.md:173`). That rule is about servers Archeus's executions load. It does not block an outbound Archeus MCP server, but the owner should confirm that (see Q6).

## 3. The Core API an MCP server would wrap

The route table is `archeus/api/routes.py:1216` (`ROUTES`). Each row has a scope: `observe`, `control`, `approve` or `admin` (`archeus/api/auth.py:25`, `SCOPES`). [STALE at ad700e46, 2026-12-11 (fyq1433): not every row has a scope. Public rows have scope None: `/`, `/assets/*`, `/sw.js`, `/manifest.webmanifest` (`routes.py:1217-1221`), `launch/redeem` (`routes.py:1254`) and `pair/redeem` (`routes.py:1262`). The `ROUTES` docstring (`routes.py:3-5`) says the same.] The class map is `routes.py:1358` (`_NAMED`), `:1390` (`CLASS`) and `:1392` (`PRIVILEGED`). Every observe route is class `observe`. A route whose class is unclear counts as privileged (`routes.py:1355-1357`).

Scope enforcement happens in one place: `archeus/api/server.py:529-530` (`route.scope not in self.principal['scopes']` gives `403 scope_required`). A handler checks the scope again for its own sub-operation: `routes.py:226-227` (grant scopes), `routes.py:284` (pair scopes), `routes.py:889-890` (approve scope on a chat-borne decision).

Pipeline order and credential check: `archeus/api/server.py:4-16` (the documented order), `:285-296` (`authenticate`: bearer token, hashed, looked up with `queries.credential`, `archeus/core/application/queries.py:159-172`). A token in the query string is refused (`server.py:8`, enforced at `server.py:496`).

### 3.1 Proposed tools and resources

Legend: **existing** means a route exists today with the file:line and scope given. **NEW** means no route exists and one would need to be added or the MCP adapter would have to compose several routes.

Read tools (scope `observe`, class `observe`; no state change):

| MCP tool | Route | file:line | scope | Status |
|---|---|---|---|---|
| `archeus_status` | `GET /v1/status` | `routes.py:1267` | observe | existing |
| `list_projects`, `get_project` | `GET /v1/projects`, `GET /v1/projects/{id}` | `routes.py:1268`, `:1199` | observe | existing |
| `list_missions`, `get_mission` | `GET /v1/missions`, `GET /v1/missions/{id}` | `routes.py:1226`, `:1157` | observe | existing |
| `get_mission_plan` | `GET /v1/missions/{id}/plan` | `routes.py:1228` | observe | existing |
| `get_mission_trace`, `get_mission_replay` | `GET /v1/missions/{id}/trace`, `.../replay` | `routes.py:1410`, `:1411` | observe | existing |
| `list_attention` | `GET /v1/attention` | `routes.py:1406` | observe | existing |
| `get_digest` | `GET /v1/digest` | `routes.py:1280` | observe | existing |
| `list_approvals`, `get_approval` | `GET /v1/approvals`, `GET /v1/approvals/{id}` | `routes.py:1386`, `:1316` | observe | existing (read only, see section 4) |
| `list_events` | `GET /v1/events?after=&limit=` | `routes.py:1250` | observe | existing (cursor only; `routes.py:1250`) |
| `get_execution` | `GET /v1/executions/{id}` | `routes.py:1332` | observe | existing |
| `search_knowledge`, `get_knowledge` | `GET /v1/search?q=`, `GET /v1/knowledge/{id}` | `routes.py:1289`, `:1220` | observe | existing |
| `preview_context` | `POST /v1/context/preview` | `routes.py:1285` | observe | existing (writes nothing, no idempotency key) |

Control tools (scope `control`, idempotency key required, class privileged):

| MCP tool | Route | file:line | scope | Status |
|---|---|---|---|---|
| `create_mission` | `POST /v1/missions` | `routes.py:1234` | control | existing (privileged, class list `routes.py:1365`) |
| `pause_mission`, `resume_mission`, `start_mission` | `POST /v1/missions/{id}/pause|resume|start` | `routes.py:1236`, `:1168`, `:1171` | control | existing |
| `stop_mission`, `stop_execution` | `POST /v1/missions/{id}/stop`, `POST /v1/executions/{id}/stop` | `routes.py:1340`, `:1268` | control | existing |
| `post_message` | `POST /v1/conversations/{id}/messages` (text turn only; a turn with `decision` is refused, see section 4) | `routes.py:1296`, `:889-890` | control | existing (privileged) |
| `record_feedback` | `POST /v1/feedback` | `routes.py:1304` | control | existing |

Resources (MCP resources are read-only URIs; none exist in Core today):

| MCP resource | Backed by | file:line | Status |
|---|---|---|---|
| `archeus://missions/{id}` | `GET /v1/missions/{id}` | `routes.py:1157` | NEW URI scheme, existing data |
| `archeus://executions/{id}` | `GET /v1/executions/{id}` | `routes.py:1262` | NEW URI scheme, existing data |
| `archeus://approvals/{id}` | `GET /v1/approvals/{id}` | `routes.py:1316` | NEW URI scheme, existing data |
| `archeus://events` | `GET /v1/events` | `routes.py:1180` | NEW URI scheme; the stream (`routes.py:1181`) would need an MCP subscription, NEW |

NEW items, all of them: the MCP transport adapter itself, the resource URI scheme, a result envelope that marks every tool result as data (section 6), and a client grant kind (section 4). No new Core route is needed for the read-only set.

### 3.2 Excluded from the first design

| Route | file:line | Reason |
|---|---|---|
| `POST /v1/approvals/{id}/decide` | `routes.py:1317` | approve scope; an outside agent must not approve (section 4) |
| `POST /v1/plans/{id}/edit`, `POST /v1/verifications/{id}/decide`, `POST /v1/missions/{id}/review` | `routes.py:1162`, `:1324`, `:1328` | approve scope |
| `POST /v1/devices/launch/code`, `.../pair/start`, `.../pair/redeem`, `.../revoke` | `routes.py:1182`, `:1190`, `:1192`, `:1186` | authority: create or extend a credential (`routes.py:1361`) [STALE at ad700e46, 2026-12-11 (fyq1433): revoke is not in the authority class. `POST /v1/devices/{id}/revoke` is in the privileged class (`routes.py:1450`); `_NAMED['authority']` (`routes.py:1431-1433`) lists only the launch and pair routes.] |
| `POST /v1/accounts`, `POST /v1/accounts/{id}/state` | `routes.py:1249`, `:1251` | admin; account homes |
| `POST /v1/policies/*`, `POST /v1/opt-ins`, `POST /v1/automations*`, `POST /v1/provider-terms/{id}` | `routes.py:1303-1307`, `:1259`, `:1347-1349`, `:1244` | admin |
| `POST /v1/estop`, `POST /v1/rearm` | `routes.py:1272`, `:1273` | control, but safety state; owner may add later (Q5) |
| `POST /v1/meetings/import`, `POST /v1/projects`, `POST /v1/knowledge/forget` | `routes.py:1236`, `:1200`, `:1230` | `:1236` and `:1200` admin scope; `:1230` control scope with the privileged class (`routes.py:1365`). Not needed for a first slice |

## 4. What must never be exposed, and the code that enforces it today

Each row says what must not reach an outside agent, the code that stops it now, and what the MCP layer must add.

1. **Approval by the agent itself.** Only a user device may decide. `archeus/core/application/authorization.py:613-618` (`_principal`) requires `kind == 'user_device'` and the `approve` scope. `decide` calls it at `authorization.py:743`. The decide route needs the approve scope (`routes.py:1317`). **Gap:** `decide` never compares the approval's `requested_by` (`authorization.py:408`, field `archeus/core/domain/entities.py:2166`) with the deciding actor. A device holding both `control` and `approve` can start a mission (gate_start records the ask with the starting actor, `authorization.py:936-970` and `request` at `:393-408`) and then approve its own start request. Traced in code; a run was not made (UNVERIFIED runtime). The MCP layer must never hold `approve`, and Core should also refuse self-approval (Q3).
2. **Step-up bypass.** Step-up is the PIN of a paired device. `authorization.py:652-660` (`_step_up_valid`): with no proof, it passes only when no paired device exists. `pin_verdict` at `authorization.py:640-650` is the only way a proof counts. `routes.py:1005-1030` (`_with_step_up`) says the guard is access control only and the decision is taken in the application layer. An MCP client must never satisfy step-up (Q4).
3. **Secrets and token hashes.** `queries.devices` returns no PIN record and no token hash (`archeus/core/application/queries.py:176-180`, docstring). The token itself is returned once at mint (`routes.py:259`, `:330`) and is stored only as `token_hash` (`routes.py:249`, `auth.py:55`). `GET /v1/devices` (`routes.py:1194`, `:334-337`) is safe to expose but adds nothing an agent needs. Rule for the MCP layer: no route that returns a token, PIN hash or `token_hash` is wrapped.
4. **Account homes.** `GET /v1/accounts` (`routes.py:1318`, `:590-592`) reads `resources.homes` (`archeus/core/application/resources.py:1023-1041`). Whether the response carries home paths: UNVERIFIED (`resources.accounts` was not opened). The MCP layer must not wrap accounts at all in the first slice.
5. **Execution output that is not redacted.** `execution_stream` says it returns "the output tail ... redacted" (`routes.py:669-677`). The MCP layer may wrap `GET /v1/executions/{id}` only. Wrapping the raw output stream needs its own check (UNVERIFIED: redaction rules in `archeus/core/execution/output.py` not opened).
6. **Account homes and config dirs in tool results.** Same rule as 4: no tool result may carry a path under an account home. Enforcement today: none at the MCP layer, since none exists.

## 5. Authentication: how an MCP client would authenticate

Proposal: reuse the pairing model. Do not invent a new credential.

- **Credential:** a device token, minted by the existing pairing flow (`routes.py:272-295` `pair_start`, `:299-330` `pair_redeem`). The grant is scoped by `auth.PAIR_SCOPES` (`archeus/api/auth.py:36`, `observe`, `control`, `approve`). Proposal: a new grant kind `mcp` whose scopes are capped to `observe` and `control`, never `approve` or `admin`. This is a NEW check in `pair_start` (`routes.py:278-286` already rejects scopes outside `PAIR_SCOPES`, so the cap is one more constant). Q2.
- **Expiry:** `auth.PAIRED_TOKEN_DAYS = 180` (`auth.py:37`). An MCP grant should be shorter. Decided (owner Q278, 2026-12-12; confirmed in the Q295 batch): 30 days (the Q2 recommendation).
- **Transport:** `Authorization: Bearer` header only (`auth.py:59` `bearer`, `server.py:8` and `:496` token-in-query refused). `auth.live` checks expiry and revocation (`auth.py:76-87`).
- **Host and origin:** a non-paired credential is honoured only on the loopback Host (`server.py:530-537`). A paired one uses its remote host, and privileged routes need that host (`server.py:539-544`). An MCP client on the same machine would be a loopback client. **Gap:** origin enforcement is off: `archeus/api/origin.py:17` (`ORIGIN_ENFORCEMENT_ENABLED = False`), and the default attestor treats every peer as the user (`archeus/api/auth.py:94-97`, `attest_user` returns `USER`). So today any local process that holds a token is the user. An MCP server must not ship before R1-A origin enforcement is on (Q5).
- **Revocation:** `POST /v1/devices/{id}/revoke` (`routes.py:1186`, admin). A device may revoke itself (`server.py:350` `_own_revoke`, used at `server.py:529`).
- **Where the token lives on disk:** UNVERIFIED (not designed here). Any file holding the token is plaintext on the user's machine; the note on DPAPI (`docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:381`) shows this is already the accepted posture for Archeus's own token.

Pipeline position: the MCP adapter is a client. It sends HTTP calls to the local Core API using the same bearer token and the same pipeline (`server.py:2-16`). It does not open a second path into Core. This keeps the `_loopback` and `PRIVILEGED` checks (`routes.py:106-111`) in force.

## 6. Threat surface and controls

| Threat | How it arises here | Control |
|---|---|---|
| **Prompt injection through tool results** | Mission text, knowledge items and execution output (`routes.py:1262`, `:1218`, `:1316`) are written by agents or by the web. An outside agent reads them and may act on instructions inside. | Every tool result is wrapped as data with a fixed envelope (NEW). No free text is returned as an instruction. Output is redacted (section 4.5). The MCP layer exposes no route that turns a result into an approval (section 4.1). |
| **Confused deputy** | The MCP client acts with the user's device authority. A request meant for one mission can be sent to another, or a read can be replayed as a write. | Each tool maps to one route with one scope (section 3). Control calls keep the idempotency key (`routes.py:1164` `required`). Every command records its actor: `authorization.py:283-295` (`record`, `actor=`). Attribution to the MCP client needs its own device id (Q2). |
| **Agent driving step-up** | A client asks for a PIN flow or retries the PIN to guess it. | `_with_step_up` counts PIN attempts and locks out (`routes.py:1005-1020`, `api.step_up.begin`). An MCP client never supplies a PIN, so this path is closed for it (section 4.2). |
| **Self-approval** | Covered in section 4.1. | No `approve` for MCP. Core guard for `requested_by != actor` (Q3). |
| **Scope creep** | A later release adds `approve` to the MCP grant. | Constant in `pair_start` (Q2). Test: an MCP grant with `approve` is refused. |
| **Local process impersonation** | Origin is not enforced (section 5). | Enable R1-A before shipping (Q5). |
| **Replay of a queued command** | `X-Archeus-Queued` commands are refused unless replayable (`server.py:555`; `routes.py:1416` REPLAYABLE set). | Keep MCP control calls out of the queue. Only `POST /v1/digest/ack` is replayable. |
| **Flooding** | A client loops on a read. | Existing `busy` 503 slot (`server.py:506-507`, `api.requests`). Owner may ask for a per-client rate (not designed). |

## 7. Owner questions

Each question has one recommendation. None is in the owner index yet. Add them in an index pass; this note does not edit the index.

- **PV17-Q1. Read only first?** Ship the observe tools and resources only, with no control tools, in the first slice. **Recommend: yes.** Reason: section 3.1 read set needs no new Core route, and the risk stays low.
- **PV17-Q2. Grant kind and scopes for MCP clients.** A new `mcp` grant with scopes capped at `observe` and `control`, expiry shorter than 180 days, and its own device record for attribution. **Decided (owner Q295, 2026-12-12): `mcp` grant, `observe` only in the first slice, 30-day expiry.** Reason: a smaller grant is easier to revoke and audit.
- **PV17-Q3. Self-approval guard.** Core refuses a decision where the deciding actor is the `requested_by` of the approval. **Recommend: add the guard in `decide` (`authorization.py:733-770`) now, independent of PV-17.** Reason: the gap exists for every approve-scope device, not only for MCP.
- **PV17-Q4. Step-up for MCP.** An MCP client never satisfies step-up, so any approval that needs step-up is refused to it. **Recommend: yes, enforce by grant kind, not by PIN checks.** Reason: `authorization.py:652-660` passes step-up without a proof when no paired device exists, which is the case an MCP client would reach on a single-user machine.
- **PV17-Q5. Origin gate first.** No MCP server ships before R1-A origin enforcement is on (`origin.py:17` is `False` today). **Recommend: yes, make it a precondition in the ADR.** Reason: without it a local process is attested as the user (`auth.py:94-97`).
- **PV17-Q6. MCP opt-in and the outbound server.** Confirm that an outbound Archeus MCP server is not an "MCP opt-in" under ADR-0053 and CON-C02. **Recommend: state it in the ADR that the outbound server is not an execution opt-in and does not change the isolated-execution rule.** Reason: the two rules share the word "MCP" and the owner should close the question once.

## 8. Out of scope

- Any code, test or route change. Nothing in this note is authorised for production phases (card rule).
- Any change to ADR-0006, ADR-0049, ADR-0052, ADR-0053, the V1 plan or the V2 document.
- The legacy MCP config pages (`claude_sessions/mcp.py`, `claude_sessions/gui_api.py`). They read other harnesses' config. They are not PV-17.
- Remote access over the tunnel (`server.py` paired path). PV-17 is loopback first.
- Generated docs and the TypeScript client (`routes.py` docstring: generated from this table by `tools/gen_api_docs.py`). A new MCP surface would need its own generation check. Not designed here.
- Voice and desktop clients.

## 9. Sizing

Estimates from reading the code. Not measured. Hours of one engineer.

| Slice | Low | Likely | High |
|---|---|---|---|
| Read-only adapter: observe tools and resources, envelope, tests for scope refusal | 16 | 24 | 40 |
| Read plus control tools, idempotency and attribution, `mcp` grant | 40 | 60 | 100 |
| Approve tools (not recommended, Q1, Q3, Q4) | 80 | 120 | 200 |
| Prerequisite: origin gate R1-A and self-approval guard (Q3, Q5) | 24 | 40 | 80 |

These estimates exclude the ADR (one sitting, not sized), the index rows and the owner's review.

## 10. UNVERIFIED items

- Runtime proof of the self-approval path (section 4.1). Traced in code only.
- Whether `resources.accounts` (`archeus/core/application/resources.py:1085` (was `:981` at 810c7d2b)) returns home paths (section 4.4). `resources.py:1023-1041` opened; `accounts()` not opened.
- Redaction rules behind `execution_stream` (section 4.5). `archeus/core/execution/output.py` not opened.
- Where a client stores its token on disk (section 5).
- Resolved in the final pass: loopback Host check `server.py:530-537`, `_own_revoke` `server.py:350`, REPLAYABLE `routes.py:1416`. Not run, only read.
- Whether the MCP client's device id would be recorded in the policy-decision actor (section 6): `record` at `authorization.py:283-295` opened, not run.

## 11. Denials

None. No tool call was refused during this research.
