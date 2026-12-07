# V2 notes consistency audit, round 68 (card fyq760, phase A1)

Citation check 2026-12-07 (fyq1126): GONE: tools/probe_qt.py:443-446 (quote 'broker.py': never in file history); tools/check_wheel.py:1-12 (quote 'broker.py': never in file history); archeus/cli/tui/client.py:20 (quote 'XR9:': never in file history).

Status: research note, docs only. No product code, no tests, no network, no heavy run. The architecture document (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and the ADRs were read and not edited. Nothing here authorises a V2 production phase or a push. Owner items are marked OWNER.

Base: branch `pv20-int36` at `a5854dfa` (the card base). Worktree `D:/archeus-worktrees/pv20-fyq760` on branch `pv20-fyq760`, HEAD equal to `a5854dfa` at start (not stale). The two notes were first written on other bases (PV-14 on `2df78c0d`, PV-17 on `602c8d81`). Every cite below was re-read on `a5854dfa`.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `pv14:n` = `docs/research/2026-12-pv14-telemetry-off-verification-design-note.md`. `pv17:n` = `docs/research/2026-12-pv17-mcp-server-tool-design-note.md`. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md`. `XR9:n` = `docs/research/2026-12-xr9-telemetry-gate-design-note.md`. `REG:n` = `docs/research/2026-12-v2-licence-register.md`. `ADR-0054:n` = `docs/architecture/decisions/ADR-0054.md` line n (the ADR-0054 bullets quote ADR-0053 line numbers; those are not cited here). Line numbers in `pv14:` and `pv17:` are the ones after this round's edits.

## 1. Cites checked

| note | cites checked | method |
|---|---|---|
| pv17 MCP server tool | about 110: every `authorization.py`, `auth.py`, `origin.py` and `routes.py` cite (all of them, incl. the route table rows of section 3, 3.2 and 4 to 6), `server.py`, `queries.py`, `resources.py`, `claude_sessions/mcp.py`, `gui_api.py`, `entities.py:2022`, V2 rows 89, 496, 548, 628, V1 plan 1474, 1601, 1617, ADR-0006 lines 7 and 11, ADR-0049:173, ADR-0053:320, index:235 | each cite opened with `sed -n` on `a5854dfa`; the claim compared with the content |
| pv14 telemetry-off verification | about 60: V2 rows 78, 83, 112, 151, 216, 240, 269, 373, 414-420, 481, 493, 499-500, 538, 602; ADR-0037:62, ADR-0050:61, ADR-0054:46; `archeus/cli/tui/client.py`, `claude_sessions/config.py:1570-1600`, `archeus/node/mxc.py` (168-171, 170, 243-244, 264-266), `local.py` (362-364, 374, 459-461, 492-493), `broker.py` (69, 214), `gui_qt.py:72`, `tools/probe_qt.py:443-446`, `tools/check_wheel.py:1-12`, `tools/probe_hotkey.py:1-3`, `claude_sessions/netsafe.py`, `archeus/api/auth.py:41-42`; XR9:41-59, :71, :89-90, :124; REG:52, :56, :71, :75, :127; `a0a-survey:120-121`, `a0b-tts-survey:14`, `external-research:266, :304`; PV-1 plan §5 steps 9 and 10; `tools/pv20_mxc/README.md`; index:42, :235, :312, :376, :500 |  as above |

Sum: about 170 cites checked by hand (`sed -n` and `grep -n` on the cited lines, not by script). Web sources of the research notes were not re-fetched (no network in this card).

## 2. Cite fixes made

| id | file:line | was | now | why |
|---|---|---|---|---|
| R68-C1 | `pv14:` section 2 | `archeus/cli/tui/client.py:20` | `:21` | `LOOPBACK = '127.0.0.1'` is at line 21. The XR-9 note (`XR9:` section 2) also cites `:20`; not edited here (see section 6, OWNER-2). |
| R68-C2 | `pv14:` section 6 | `index:308` (PV7-Q10) | `index:312` | PV7-Q10 is at index line 312; line 308 is PV7-Q6. |
| R68-C3 | `pv14:` section 6 | `index:372` (PV2R-Q2) | `index:376` | PV2R-Q2 is at index line 376; line 372 is PV8R-Q3. |
| R68-C4 | `pv14:` section 6 | `index:473` (C10) | `index:500` | C10 is at index line 500; line 473 is PV6R-Q4. |
| R68-C5 | `pv14:` class B | `docs/research/2026-12-v2-licence-register.md:75` | `:52` and `:56` | Register line 75 is row 28 (espeakng-loader). Rows 10 and 14 are at lines 52 and 56. |
| R68-C6 | `pv14:` class C | (quote not in the survey) | `docs/research/2026-12-v2-a0b-tts-survey.md:14` quoted verbatim; register C4 at `REG:127` | see W-PV14-3 |
| R68-C7 | `pv17:` section 4.1 | `entities.py:2022` | `archeus/core/domain/entities.py:2022` | the file is under `archeus/core/domain/`, not `archeus/core/`. `Approval.requested_by` is at that line. |
| R68-C8 | `pv14:` section 3.2, section 7 | (no ADR cite) | `docs/architecture/decisions/ADR-0054.md:46` and `archeus/node/local.py:459-493` added | the egress principle still in force (ADR-0054:46); the live read-back hook (local.py:459-461, :492-493) |

All other line numbers in both notes resolve to the content the note states. Sampled cases that resolved exactly: `authorization.py:283-295, 376-409, 613-618, 640-650, 652-660, 733-770, 743, 936-970, 408`; `auth.py:25, 36-37, 41-42, 55, 59, 76-87, 94-97`; `origin.py:17`; `server.py:4-16, 8, 285-296, 350, 496, 506-507, 529-530, 530-537, 539-544, 555`; `routes.py:106-111, 226-227, 272-295, 278-286, 299-330, 334-337, 669-677, 886-896, 889-890, 1005-1030, 1146, 1157-1158, 1164, 1166-1171, 1180-1181, 1186, 1190, 1192, 1194, 1197-1199, 1210, 1215, 1218-1220, 1230, 1234, 1236, 1244, 1248-1251, 1259, 1262, 1268, 1270, 1272-1273, 1296, 1303-1307, 1315-1317, 1324-1328, 1335, 1339-1340, 1347-1349, 1355-1357, 1358, 1361, 1365, 1390-1392, 1416`; `queries.py:159-172, 176-180`; `resources.py:922-934, 981`; `claude_sessions/mcp.py:30, 289, 325`; `gui_api.py:5172, 5174, 5255`; `archeus/node/mxc.py:168-171, 243-244, 264-266`; `local.py:362-364, 374`; `broker.py:69, 214`; `config.py:1570-1600`; `gui_qt.py:72`; `probe_qt.py:443-446`; `check_wheel.py:1-12`; `probe_hotkey.py:1-3`; `auth.py:41-42`; V2:78, 83, 89, 112, 151, 216, 240, 269, 373, 414-420, 481, 493, 496, 499-500, 507, 538, 548, 602, 628; ADR-0006:7, :11; ADR-0037:62; ADR-0049:173; ADR-0050:61; ADR-0053:320; ADR-0054:46; V1 plan 381, 1474, 1601, 1617; XR9:41-59, :71, :89-90, :124; REG:52, :56, :71, :75, :127; index:42, :235, :312, :376, :500.

## 3. Text fixes made in the research notes

| id | file | change | why |
|---|---|---|---|
| R68-T1 | `pv14:` header | base line says first written on `2df78c0d`, re-read on `a5854dfa` | base statement |
| R68-T2 | `pv17:` header | base line says first written on `602c8d81`, re-read on `a5854dfa` | base statement |
| R68-T3 | `pv14:` section 1 | harness rows removed; the three harnesses named as having no register row (V2:83 and the 2026-10 note only) | W-PV14-1 |
| R68-T4 | `pv14:` class B | the CDN claim is marked UNVERIFIED; rows 10 and 14 say "not read" and "ISC License" | W-PV14-2 |
| R68-T5 | `pv14:` class C | quote replaced by the survey text; the register's paraphrase is named | W-PV14-3 |
| R68-T6 | `pv14:` class A | "Per XR-9 ... not adopted" now says option (a) is recommended by the index and not decided | the note presented an open option as settled (contradicts `pv14:` section 1, which says XR-9 is OPEN) |
| R68-T7 | `pv14:` class F, section 1 | "register rows 17 and 18" removed for the harnesses | W-PV14-1 |
| R68-T8 | `pv14:` section 3.2 | MXC read-back fields marked "pattern from superseded code" (ADR-0054); the read-back idea re-pointed to the live hook `local.py:459-493`; egress principle cited at ADR-0054:46 | task item 3 |
| R68-T9 | `pv14:` section 7 | `mxc.py` lines marked "pattern from superseded code"; `local.py:374` marked MXC wiring, superseded mechanism | task item 3 |
| R68-T10 | `pv17:` section 2 | the "only Core-side MCP mentions" sentence replaced with the actual inbound-config mentions and their cites | W-PV17-1 |
| R68-T11 | `pv17:` section 3.2 | `POST /v1/knowledge/forget` row: control scope with privileged class; `:1236`, `:1200` admin | W-PV17-2 |

## 4. Pattern decision: MXC read-back (task item 3)

`pv14:` cites `archeus/node/mxc.py:168-171` (egress deny, telemetry off), `:243-244` and `:264-266` (read-back validator). ADR-0054 (accepted 2026-12-02) supersedes the MXC mechanism and the MXC schema: its Consequences bullets for launch contract, UI policy and dependency pinning say the MXC schema is superseded (`ADR-0054.md:45, :47, :48`).

- The MXC policy field cites are marked "pattern from superseded code" in `pv14:` section 3.2 and 7.
- The read-back idea still exists in non-superseded code: the injected `readback` hook of the launcher in `archeus/node/local.py:459-461` and `:492-493` (the launcher resumes only when the read-back matches). `pv14:` now cites that instead.
- The network principle (default egress deny, no loopback exemption) stays in force (`ADR-0054.md:46`). `pv14:` cites that for egress.
- Whether the telemetry-off field itself carries over to the native AppContainer contract is not stated by ADR-0054. OWNER-1.

## 5. WRONG-CLAIM (substance; each fixed in the note as listed)

- W-PV14-1. `pv14:` section 1 and class F: "the harness rows 17 and 18" for Browser Use, Browser Harness and Windows Harness. `REG:` rows 17 and 18 are Moonshine STT models (STT candidate and Moonshine non-English models). No register row names the three harnesses. Fixed as R68-T3 and R68-T7.
- W-PV14-2. `pv14:` class B: "The register records that the README loads the runtime from a CDN." The register (`REG:52`, `REG:56`) does not say this. Its rows say "not read" and "ISC License". The CDN load is an unverified assumption. Fixed as R68-T4 (marked UNVERIFIED; the bench must read the pinned package).
- W-PV14-3. `pv14:` class C: the A0b survey is quoted as saying "no official licence text found". The survey text at `docs/research/2026-12-v2-a0b-tts-survey.md:14` says "No separate licence text for the voices was found on a primary page." The phrase is the register's paraphrase (`REG:71`). Fixed as R68-C6 and R68-T5.
- W-PV17-1. `pv17:` section 2: "The only Core-side MCP mentions are in ADR-0049 and ADR-0053 ... (`archeus/api/routes.py` mentions in the opt-in comments only)." False. Core also has the opt-in kind `mcp` (`archeus/core/domain/entities.py:1683`, `archeus/core/application/optins.py:43-53`), the MCP config sweep (`archeus/core/execution/manager.py:1017`) and the `.mcp.json` denylist (`archeus/core/execution/origin.py:16`). None serves MCP, so the conclusion ("no MCP server exists") still holds. Fixed as R68-T10.
- W-PV17-2. `pv17:` section 3.2: `POST /v1/knowledge/forget` listed as "admin or privileged". Its route scope is `control` (`archeus/api/routes.py:1230`); it is in the privileged class list (`routes.py:1365`). Fixed as R68-T11.

Items checked and found correct (no WRONG-CLAIM): the self-approval gap (`pv17:` section 4.1). `grep requested_by archeus/core/application/authorization.py` finds only the write at `:408`; `decide` (`:733-770`) never compares it with the deciding actor. Also correct: `pv17:` section 4.2 step-up (`authorization.py:652-660`), section 5 origin (`origin.py:17` is `False`; `auth.py:94-97` attests every peer as the user), section 4.4 accounts (`routes.py:590-592` calls `_read_homes`, which calls `resources.homes`).

## 6. Contradictions (both sides cited)

- K1. `pv14:` class A said "Per XR-9, the component is then not adopted" (option a presented as the rule). XR9 and `V2:414` say XR-9 is OPEN. Research side fixed (R68-T6). The owner still picks option (a) or (b) (`index:42`).
- K2. `pv14:` section 1 said XR-9 is OPEN; section 3.3 said the component is then not adopted. Same item as K1; fixed together.
- K3. `pv17:` section 2 (MCP server does not exist, only inbound config) against section 2's "no Core-side MCP" framing. Research side fixed (W-PV17-1).
- K4. `pv17:` Q6 and `index:235` (CON-C02) ask the same question about outbound MCP and opt-ins. Not a contradiction, a duplicate in scope. The index row PV17R-Q6 cites CON-C02 and does not copy it.
- K5. `pv14:` section 3.2 and 7 used MXC policy fields as a live reuse; ADR-0054 supersedes the MXC schema. Research side fixed (R68-T8, R68-T9). ADR-0054 is silent on the telemetry field: OWNER-1.
- K6. `pv14:` section 1 and `V2:83` list Browser Use, Browser Harness and Windows Harness as telemetry-on; the register has no row for them. Research side fixed (R68-T3). Register coverage is a gap, OWNER-4.
- K7. `pv17:` Q5 (origin gate before any MCP server) agrees with `routes.py:1354-1357` (R1-A) and `origin.py:17`. No contradiction. Recorded for the ADR owner.

## 7. OWNER (suggested wording only; the owner decides; no owner or architecture file edited)

- OWNER-1 (K5): `ADR-0054.md` Consequences, launch-contract and network bullets (around `:45` and `:46`). ADR-0054 does not say whether the telemetry-off setting (`archeus/node/mxc.py:171`, MXC schema) carries over to the native AppContainer launch contract. Suggested: "The telemetry-off setting carries over to the native launch contract as a required field (or: is dropped; the pinned-source check of PV-14 decides); state which."
- OWNER-2 (XR-9 note, out of this card's scope): `XR9:` section 2 cites `archeus/cli/tui/client.py:20`; the constant is at line 21. Suggested: change `:20` to `:21` in the XR-9 note in its own card.
- OWNER-3 (register, out of this card's scope): `REG:71` row 24 quotes A0b:14 as "no official licence text found". The survey says "No separate licence text for the voices was found on a primary page." Suggested: quote A0b:14 verbatim in the register, or cite the paraphrase as the register's own.
- OWNER-4 (register coverage, V2:83): `V2:83` (inventory row 18) names Browser Use, Browser Harness and Windows Harness; no register row exists for them. Suggested: add register rows for the three harnesses (licence and telemetry status UNKNOWN), or state in the inventory row that they are not yet in the register.
- OWNER-5 (ADR-0053 `:320` and ADR-0049 `:173`, closing CON-C02): suggested wording for the owner's ADR when PV-17 is scheduled: "An outbound Archeus MCP server is not an MCP opt-in and does not change the isolated-execution rule." Same as PV17R-Q6. No ADR edited here.

## 8. Owner questions and index entries

Questions in the two notes (PV-14 Q1 to Q7 in section 6; PV-17 Q1 to Q6 in section 7). None was in the index before this round, except the cited ones.

- PV-14 Q1 to Q7: added as PV14R-Q1 to PV14R-Q7 (index section 2.30). Cited, not copied: XR-9 option (index:42, V2-XR9), the XR-9 gate for each voice engine (index:376, PV2R-Q2), the browser-version telemetry rows (index:312, PV7-Q10), the A2 telemetry line (index:500, C10).
- PV-17 Q1 to Q6: added as PV17R-Q1 to PV17R-Q6 (index section 2.30). Cited, not copied: CON-C02 (index:235) for PV17R-Q6.

Index entries added: 13 (PV14R-Q1 to Q7, PV17R-Q1 to Q6). Entries changed: none. Section 2.30 is new; the index header and section 3 are unchanged.

## 9. Not checked and limits

- Web sources of the research notes (licence pages, vendor docs) were not fetched (no network). Quoted licence text is unverified in this round.
- The XR-9 note's claims were checked only at the cited lines (`XR9:41-59`, `:71`, `:89-90`, `:124`).
- `pv14:` section 3 switches (faster-whisper, CTranslate2, sherpa-onnx, webrtcvad, Qt, Chromium, Windows speech) remain UNVERIFIED, as the note says. No vendor source was read.
- `pv17:` runtime claims (self-approval path, `resources.accounts()` home paths, `execution_stream` redaction in `archeus/core/execution/output.py`) remain UNVERIFIED, as the note says. Not run; only read.
- The ADR-0037:62 cite was checked for the words "telemetry off and verified"; the `browser` boundary wording above line 62 was not re-read.
- No tool call was denied. No push, no stash, no process killed. No edit to `D:\Archeus` or `archeus-int36`. No edit to the architecture document, any ADR, the licence register, the XR-9 note or the r67 report.
- No heavy process was started. No capture was run.
Status after card fyq884: 1 fixed, 20 stale, 3 owner (see triage-fyq884.md)
