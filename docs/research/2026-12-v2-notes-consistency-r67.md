# V2 notes consistency audit, round 67 (card fyq752, phase A1)

Status: research note, docs only. No product code, no tests, no network, no heavy run. The architecture document (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and the ADRs were read and not edited. Nothing here authorises a V2 production phase or a push. Owner items are marked OWNER.

Base: branch `pv20-int36` at `5f52bb6d` (the card base; `pv20-fyq752` is a worktree from it, HEAD checked equal to `5f52bb6d` at start). The three notes were written on other bases (pv28 mission cards on `d8f88e65`, PV-6 draft on `b8d5d860`, the Parakeet recheck on the card's own base). Every cite below was re-read on `5f52bb6d`.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `pv28:n` = `docs/research/2026-12-pv28-mission-cards-design-note.md`. `pv6:n` = `docs/research/2026-12-pv6-desktop-control-adr-draft.md`. `PARA:n` = `docs/research/2026-12-parakeet-licence-check.md`. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md`. `ADR-0053:n`, `ADR-0054:n`, `ADR-0050:n`, `ADR-0051:n` = the files under `docs/architecture/decisions/`.

## 1. Cites checked

| note | cites checked | method |
|---|---|---|
| pv28 mission cards | about 63 (every line number in sections 2 to 4 and 7, across `entities.py`, `queries.py`, `routes.py`, `events.py`, `evidence.py`, `planner.py`, `verification.py`, `conversation.py`, `schemas.py`, `Mission.tsx`, `Now.tsx`, `generated.ts`, V2:507, the coordination research rows 62 and 63, V1 orchestration :374 and :608) | each cite opened and read on `5f52bb6d`; the claim compared with the content |
| pv6 desktop ADR draft | about 85 (V2 rows and sections, ADR-0037, ADR-0050, ADR-0051, ADR-0052:97-98, ADR-0053, ADR-0054, ADR-0035 (existence), external research rows, index rows, and code in `archeus/node/mxc.py`, `isolation.py`, `entities.py`, `actions.py`, `policy/rules.py`, `policy/engine.py`, `core/application/authorization.py`, `api/routes.py`, `api/auth.py`, `core/execution/canonical.py`) | as above |
| PARA Parakeet recheck (rewrite) | every repo cite in the note (V2:78 and the "PARA" line numbers used by the six re-pointed notes: about 30 cites in `pv1-benchmark-gate-plan`, `pv2-voice-capture-vad-stt-design-note`, `v2-doc-audit-r62`, `v2-licence-register-primary-sources`, `v2-licence-register`, `v2-owner-decisions-index`) | each cite opened on `5f52bb6d`; the line it names checked against the rewritten content |

Sum: about 180 cites checked. The web sources of the Parakeet note (S1 to S5) are not repo cites and were not re-fetched (no network in this card). Its quoted text is therefore UNVERIFIED in this round; the note's own dates say when it was read.

## 2. Cite fixes made

| id | file:line | was | now | why |
|---|---|---|---|---|
| R67-C1 | `pv6:` Context 12 | `ADR-0053.md:221-222` | `ADR-0053.md:234-236` | 221-222 is the section 6 header. The A4 text (section 7, item 1) is at 234-236. |
| R67-C2 | `index:` C8 | `ADR-0053.md:221-222` | `ADR-0053.md:234-236` | Same wrong cite, in the index. Changed because the index is the only place the C8 cite is held. |
| R67-C3 | `pv6:` Context 10 | "Items 1 to 4 of its open points (`:86-88`)... the owner's own UI default (`:92`)" | open points 1 to 3 (`:86-88`), 6 and 7 (`:91-92`) named by their content | `ADR-0054:89` is open point 4 (stale MXC wording); the UI default is open point 7 at `:92`. See WRONG-CLAIM W1. |

No other line number was wrong in the three notes. All other cites resolve to the content the note states. Sampled cite cases that resolved exactly: `entities.py:684-686, 711, 717-723, 778, 859-860, 1040-1082, 1339-1360, 1412`; `queries.py:53-56, 456-495`; `routes.py:144-146`; `events.py:37-38, 86-87`; `evidence.py:29-50`; `planner.py:49, 66, 350`; `verification.py:560-566`; `conversation.py:116-132, 175-176, 250, 527, 540`; `Mission.tsx:348, 355, 400-414, 472-482`; `Now.tsx:317, 454-488, 638`; `generated.ts:738-743, 1266-1276`; V2:485, :507, :223-241, :386-395, :414-421, :593-596, :81, :540; ADR-0054:3, :29-34, :33, :80-81, :86-92; ADR-0050:32, :46-53, :67-73; ADR-0051:62-63, :73-76; mxc.py:24, :25-27, :170, :261-263; isolation.py:56, :456; rules.py:23, :25, :37-39, :46-55, :104-114; engine.py:15, :129; authorization.py:376-409; routes.py:886-896, :1005-1012; auth.py:278; canonical.py:131, :287, :424, :585-586; entities.py:1007, :1096-1098; actions.py:15-22.

## 3. Text fixes made in the research notes

| id | file | change | why |
|---|---|---|---|
| R67-T1 | `pv28:3` | header now says the cites were re-read on `5f52bb6d` | the note's base line described only `d8f88e65` |
| R67-T2 | `pv28:` Q2 | adds that the V2 row title is "Mission cards" (V2:507), so the rename is an owner call | the note's Q2 renames the view without noting the row title |
| R67-T3 | `pv28:` Q9 | adds that PV28-Q7 says the card waits for the Core fields, while Q3 shows the existing fields first; the owner picks the order | the old text said "as PV28-Q7 already says" and so hid the sequencing difference (WRONG-CLAIM W3) |
| R67-T4 | `pv6:` header | re-read line on `5f52bb6d` | base statement |
| R67-T5 | `pv6:` Context 10 | open-point numbering corrected (see R67-C3) | WRONG-CLAIM W1 |
| R67-T6 | `pv6:` Defaults bullet (Context 13) | the three profiles override some other classes (`rules.py:46-55`); `desktop` is not overridden | the old text said every class is ASK in every profile except read and web, which the profile table does not show (WRONG-CLAIM W2) |
| R67-T7 | `PARA:124` | adds: V2:78 asks for "a person with authority"; the owner names that person (PV1-Q14 in the PV-1 plan) | the note named counsel only, which conflicted with V2:78 (contradiction K1) |

## 4. WRONG-CLAIM (substance; each fixed in the note as listed)

- W1. `pv6` Context 10: "Items 1 to 4 of its open points (`:86-88`) are still open... and the owner's own UI default (`:92`)." `ADR-0054:86-92` has seven open points. Item 4 is stale MXC wording, and the UI default is item 7 (`ADR-0054:92`). Fixed as R67-C3 and R67-T5.
- W2. `pv6` Context 13, Defaults: "every class is ASK in every profile except read and web". `rules.py:46-55` overrides `write_repo`, `exec`, `git_commit`, `git_push` and `mission.start` in `standard` and `autonomous`. The statement holds for `desktop` only. Fixed as R67-T6.
- W3. `pv28` Q9: "as PV28-Q7 already says" implied agreement, but PV28-Q7 (`index:70`) says the card view waits for the Core fields and Q3 of the same note does not. Fixed as R67-T3.
- W4. `PARA:124` named counsel as the only party to settle the licence, against V2:78 ("a person with authority") and the PV-1 plan PV1-Q14 (owner names the person). Fixed as R67-T7.
- W5. `index:` section 2.7 said "The note lists no numbered questions". The rewritten note has seven open points (`PARA:114-120`). Fixed in the index (section 2.7 header and intro, and PAR-1 now says the owner names the person).

## 5. Contradictions (both sides cited)

- K1. V2:78 "a person with authority to settle it" (`ARCHEUS_V2_ASSISTANT_LAYER.md:78`) against PARA:124 "ask counsel" (before r67). Research side fixed (R67-T7). The owner still picks the person (PV1-Q14).
- K2. V2:78 says the build card's "Licensing row" names CC-BY-4.0 (`ARCHEUS_V2_ASSISTANT_LAYER.md:78`). The PARA rewrite records that this row now names the NVIDIA API Trial Terms (`PARA:41`), and only "Use Case Restrictions" names CC-BY-4.0 (`PARA:44`). OWNER (see section 6). Research side already states the change.
- K3. pv28 Q2 names the new view "task card"; V2:507 titles the row "Mission cards" (`ARCHEUS_V2_ASSISTANT_LAYER.md:507`). OWNER (section 6). Not changed in the V2 doc.
- K4. PV28-Q7 (`index:70`: card view "after the Core fields land") against pv28 Q3 (`pv28:73`: show the seven existing fields now). Research side states both (R67-T3). Owner picks the order (index PV28C-Q3).
- K5. ADR-0051 section 5 says PV-20 is "considered for V2-A4" (`ADR-0051.md:75-76`); ADR-0053 section 7 item 1 (A4) says every production-dispatched execution runs under the PV-20 identity (`ADR-0053.md:234-236`). Already the owner question PV20-ID (`index:156`) and AUD-D1 (`index:56`). OWNER, no new wording.
- K6. ADR-0054 open point 7 cites "ADR-0053 line 103" for the UI block (`ADR-0054.md:92`). The UI block is at `ADR-0053.md:105`. Also cited by the PV-6 draft (`pv6:` Q6). OWNER, minor.

## 6. OWNER (suggested wording only; the owner decides; no owner file edited)

- OWNER-1 (K2): `ARCHEUS_V2_ASSISTANT_LAYER.md:78`, row 13. Suggested: "Parakeet TDT v3 weights: HF metadata CC-BY-4.0 vs NVIDIA Open Model License (build page top block, read 2026-12-06); build page Use Case Restrictions row CC-BY-4.0; build page Licensing row now names NVIDIA API Trial Terms (hosted API, trial only); NGC container terms not readable anonymously. Unresolved, needs counsel. Blocks gate, engine choice, NOTICE and bundling per V2:78." (Same text as `PARA:130`.)
- OWNER-2 (K3): `ARCHEUS_V2_ASSISTANT_LAYER.md:507`, PV-28 row title. Suggested: keep "Mission cards" for the row, and say that the client view is called "task card" (pv28 Q2), or rename the row to "Task cards". Owner choice.
- OWNER-3 (K4): the order of the client card view and the Core fields. PV28-Q7 (`index:70`) and pv28 Q3. Owner picks (index PV28C-Q3).
- OWNER-4 (K5): ADR-0051 section 5 against ADR-0053 section 7 item 1 (PV20-ID). Suggested: no new wording; the owner rules, then one of the two ADRs changes.
- OWNER-5 (K6): `ADR-0054.md:92`. Suggested: "ADR-0053 line 105" in place of "line 103".

## 7. Owner questions and index entries

Questions in the three notes (section 3 of each note; the Parakeet note's open points):

- pv28 Q1 to Q8: no index row existed. Added as PV28C-Q1 to PV28C-Q8 (index section 2.29).
- pv28 Q9: is PV28-Q7 (`index:70`). Not repeated; cited in the section 2.29 introduction.
- pv6 Q1 to Q8: no index row for the same question existed. Added as PV6R-Q1 to PV6R-Q8. Q1 and Q5 extend V2-XR6 (`index:39`); the rows say so. The note's own cited questions (XR-6 `index:39`, PV20-ID `index:156`, AUD-D1 `index:56`, C8 `index:471`) are cited, not copied.
- Parakeet: recommendation = PAR-1 (already in the index; wording updated in this round). Open points 2, 3, 4 and 6 added as PAR-2 to PAR-5 (index section 2.7). Open points 5 (CC-BY legalcode not fetched) and 7 (later changes to the pages) are research tasks and were not made rows.

Index entries added: 8 (PV28C-Q1 to Q8) + 8 (PV6R-Q1 to Q8) + 4 (PAR-2 to PAR-5) = 20. Entries changed: PAR-1 (owner names the person), section 2.7 header and intro, index C8 cite.

## 8. Not checked and limits

- Parakeet web sources (S1 to S5) were not re-fetched (no network). Quoted licence text is unverified in this round.
- pv6 cites to the XR-6 design note, the PV-7 draft and ADR-0035 were checked for existence only; their content was not re-read.
- The `archeus/` code was read at the cited lines only. No Windows behaviour was tested (the pv6 note marks those points UNVERIFIED and this round keeps them so).
- No tool call was denied. No push, no stash, no process killed, no edit to `the main checkout` or `archeus-int36`. No edit to the architecture document or any ADR.
Status after card fyq884: 1 fixed, 10 stale, 5 owner (see triage-fyq884.md)
