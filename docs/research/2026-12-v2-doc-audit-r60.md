# V2 document audit, round 60 (Qwen reviews T-2382 to T-2385)

Status: research note, docs only. No product code, no tests run, no commit. The V2 document
itself (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) was not edited.

## Scope and method

- Source of the claims: `D:\Archeus\.collab\runs\triage-qwen-r60-a.md`, the rows for T-2382 to
  T-2385 with verdict CONFIRMED. That is 16 rows: T-2382 (9), T-2383 (1), T-2384 (3), T-2385 (3).
- Checked against the V2 document at worktree head `9fcd9906` in `D:\archeus-worktrees\archeus-int35`.
  The document is byte-identical to the triage head `be780241` (`git diff` empty), so the line
  numbers in the triage still apply.
- Each row was re-read against the V2 section it names and against the cited code. Code line
  numbers were re-read in the worktree; several were off by one or pointed at a different state
  machine, and the corrected citations are given below.
- Rows that concern V1 code and have no section in the V2 document are listed separately. The V2
  document contains no state-machine or task-model text, so those rows cannot be fixed there.

## Counts

| Group | Rows | Meaning |
|---|---|---|
| Still valid gaps in the V2 document | 9 | G1 to G9 below, each with exact section and a proposed replacement |
| Additional gap found during the re-check | 1 | X1: stale PV-20 status (not a triage row) |
| No longer valid | 1 | T-2382 row 12 (Q18) |
| Valid as code facts, not a V2 document gap | 6 | T-2384 F6, F7, F8; T-2385 F-1, F-2, section 8 |
| Design questions for the owner | 3 | D1 to D3, each with a recommendation |

## 1. Still-valid gaps in the V2 document

| ID | Triage row | Section (line) | What is wrong or missing | Proposed replacement |
|---|---|---|---|---|
| G1 | T-2382 #1 | Section 4, XR-14 (lines 437 to 466) | The header and the decision say DECIDED (ADR-0052), but the register still reads OPEN at line 466 ("Still OPEN."), and lines 458 and 460 still say "Owner: user · Phase: before P20 implementation" and "Safe to stay open: until P20 starts". | Replace line 466 "Still OPEN." with: "Decided 2026-10-03 (ADR-0052). The options and evidence above are kept for the record; the decision text governs." Replace the "Owner" and "Safe to stay open" lines with: "Owner: decided by the user, 2026-10-03. Phase: P20 (PV-22), after P19.5." |
| G2 | T-2382 #2 | Section 1 index (rows 1 to 23) and section 10 graph | PV-17 (the Archeus MCP server tool design, plan Q13) appears only in sections 5, 7 and 8. It has no index row and no graph node. | Add index row 24: "Archeus as an MCP server for other harnesses (F-24, PV-17). Earliest phase: post-V1. Prerequisite: plan §33 Q13. Boundary: an ADR when scheduled; no MCP surface before V1 closes." In section 10, under "V1.x", add: "Q13 (plan, deferred) ─► PV-17 ─► ADR when scheduled". |
| G3 | T-2382 #3 | Section 1, row 10 (line 75), against section 2 (V2-A0c, line 124) and section 3 intro (line 98) | Row 10 names XR-4 as its prerequisite with earliest phase V2-A0c. Section 2 says the research phases need no decision and "may run at any time". Row 10 and section 2 disagree. | In row 10, change the prerequisite cell from "XR-4" to: "XR-4 for production use only; the A0c research needs none (§2)". |
| G4 | T-2382 #4 | Section 1, row 17 (line 82); section 5, PV-7 (line 484); section 2, V2-A4 (line 204) | Section 2 says PV-20 is "considered (ADR-0051 §5)" for A4. Row 17 and PV-7 list XR-2, XR-9 and ADR-0037 and do not mention PV-20. ADR-0051 §5 also says "considered for V2-A4". The gap is the missing mention, not a missing prerequisite (see D1). | Row 17 prerequisite cell: append "; PV-20 considered (ADR-0051 §5)". PV-7 prerequisite cell: append "PV-20 considered (ADR-0051 §5)". |
| G5 | T-2382 #5 | Section 2, V2-A3a (lines 176 to 188) and V2-A3b (lines 190 to 195) | Neither phase has a "Security boundary" entry. Production readiness rule 3 (line 103) requires one. A3a's hotkey opens the microphone, so it is a security boundary. | V2-A3a, after "Architecture boundary", add: "- **Security boundary:** the hotkey opens push-to-talk capture only while the key is held or pressed (ADR-0050 §2); the tray reads only the existing status mark (ADR-0027), never audio or transcripts." V2-A3b, after "Architecture boundary", add: "- **Security boundary:** the opt-out is applied in the client before any speech starts, and spoken Attention text is subject to the same rule as on screen: nothing is spoken that Attention does not show." |
| G6 | T-2382 #6 | Section 12 (lines 664 to 676) | ADR-0021 is missing. It is OPEN (dated 2026-09-23) and is the stated blocker of the observed runs in PV-19 and PV-22, which are the P20 acceptance evidence. ADR-0021 is a decision the owner must answer, so it belongs in section 12. PV-20 is not a decision and should not be added. Q13 (PV-17) has owner "engineering" in the plan, so it is optional here. | Add row to section 12: "ADR-0021, one harness observed by the owner | before the PV-19 and PV-22 observed runs in P20 | yes (blocks the P20 observed-run evidence)". |
| G7 | T-2382 #9 | Section 5, PV-5 source cell (line 482) | PV-5 (tray and push-to-talk hotkey) cites F-29 and F-48. Section 7 maps F-29 to Blazing endpointing (line 541) and F-48 to half-duplex and interrupt (line 547). Section 1 item 22 says the tray and hotkey options "were not researched". The source is wrong. | PV-5 source cell: "none (tray and hotkey not researched; §1 item 22, PV-16 research)". |
| G8 | T-2382 #10 | Section 1, item 18 (line 83) | "Telemetry on by default in four projects" does not name the four. The research report names them at `docs/research/2026-10-external-research.md` lines 266 to 267: Browser Use, Browser Harness, Windows Harness and Blazing's release builds. | Row 18, cell "Telemetry on by default in four projects: Browser Use, Browser Harness, Windows Harness, and Blazing's release builds". |
| G9 | T-2383 F6 | Section 4, XR-4 option B (lines 370 to 371); section 1, row 10 (line 75) | Option B prices only the change to `script-src` ("'wasm-unsafe-eval'"). The live policy at `archeus/api/auth.py:41-42` also sets `default-src 'self'`, `connect-src 'self'`, `img-src 'self' data:` and `frame-ancestors 'none'`. Any widening of those is a cost of option B too. Row 10 also cites `auth.py:40`, which is a blank line; the CSP starts at line 41. | XR-4 option B, replace "a CSP `'wasm-unsafe-eval'` change" with: "a CSP change (`script-src` needs `'wasm-unsafe-eval'`; the policy at `archeus/api/auth.py:41-42` also sets `default-src`, `connect-src` and `img-src`, and any directive the runtime needs to widen is listed after A0c measures it)". Row 10: change the citation to `archeus/api/auth.py:41`. |

### Additional gap found during the re-check (X1, not a triage row)

| ID | Section (line) | What is wrong | Proposed replacement |
|---|---|---|---|
| X1 | Section 1, row 4 (line 69); section 5, PV-20 (line 497); section 6 (line 509) | The V2 document still says PV-20 is "post-V1" and that V1 has no sandbox at all. ADR-0051 has a 2026-10-07 note and an amendment of 2026-11-01: PV-20 is now a V1.x security remediation, built in parts but not admitted to production dispatch (ADR-0053 holds PV-20's own decision). The V2 document does not reflect that. | PV-20 phase cell: "V1.x security remediation, built in parts and not admitted to production dispatch (ADR-0051 note 2026-10-07 and amendment 2026-11-01; ADR-0053); required before V2-A5". Section 6, sandbox row: "DECIDED for V1 (no OS sandbox in V1); PV-20 partly built, not admitted (ADR-0053)". |

## 2. No longer valid

| Triage row | Claim | Why it is no longer valid |
|---|---|---|
| T-2382 #12 | "Q18 used for both XR-2 and XR-6" | Plan §33 Q18 (`docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md` line 1622) is one question covering both: "a desktop-control capability word (XR-6); what declaring `browser` requires (XR-2)". The V2 document mirrors the plan correctly. Not a defect. |

## 3. Valid as code facts, but not a V2 document gap

These rows are real findings in V1 code. The V2 document has no section that describes them, so no
replacement sentence can be given for it. They belong in the V1 review or in the document that
specifies the behaviour.

| Triage row | Code fact (re-checked) | Note |
|---|---|---|
| T-2384 F6 | `archeus/core/domain/states.py` lines 345 to 355: the `execution_node` machine has `RETIRED` only as a target (lines 351 to 352), with no edge to END. `terminal()` (lines 426 to 428) keeps only edges to END, so RETIRED is not terminal. | Confirmed. Owner to decide whether RETIRED is terminal. |
| T-2384 F7 | `states.py` line 325: in the `architecture` machine, `('DRIFTED', 'DRIFTED', 'drift_rejected_mission_created')`. A self-loop labelled as creating a mission. | Confirmed as a label or behaviour mismatch. |
| T-2384 F8 | `states.py` line 213: `('CLOSED', 'OPEN', 'reopen')`. | Confirmed as an edge, but the comment at lines 209 to 211 (P12 D4) says "nothing here is terminal". The reopen looks deliberate. Reclassified as a design question (D3), not a defect. |
| T-2385 F-1 | `archeus/core/domain/entities.py` Task (lines 1050 to 1072) has no `base_revision`. The only `base_revision` is on Verification (line 1360). | Confirmed. No V2 section specifies a Task model. |
| T-2385 F-2 | No `verify_argv` exists in `docs/` or `archeus/`. | Confirmed. The proposed field is not in any file in the worktree. |
| T-2385 section 8 | `entities.py` line 1094 is the only `depends_on` check ("a task cannot depend on itself"). There is no overlap check on `touches` (line 1072). | Confirmed. |

## 4. Design questions for the owner (with recommendation)

**D1. Must PV-20 be built before V2-A4 (browser)?**
- Section 2 and ADR-0051 §5 say PV-20 is "considered" for A4 and "required" for A5. Section 2 also says that A5 requires PV-20 "built".
- Options: (a) PV-20 considered only, decided inside the browser capability ADR; (b) PV-20 required before A4 as well.
- Recommendation: (a), but require the browser capability ADR to state the PV-20 decision explicitly, and add G4 so the index says "considered". Reason: the browser is the path with the widest network reach, so the ADR must justify any missing isolation rather than leave it implicit.

**D2. Accept a CSP change for XR-4 option B at all?**
- Option B needs `'wasm-unsafe-eval'` and possibly other directives (G9). The CSP is a security boundary (§6).
- Options: keep XR-4 open until A0c measures the directives (current state); or decide now against option B.
- Recommendation: keep XR-4 open, and decide after A0c. Do not widen the CSP before the measurement, which is what §1 row 10 already says.

**D3. Should the session reopen edge stay?** (T-2384 F8, `states.py` line 213)
- Options: keep reopen (current P12 D4 rule); or make CLOSED terminal.
- Recommendation: keep it, and record in the state comment that reopen is intended. This is a V1 decision, not a V2 one.

## 5. Not done in this round

- No edit to the V2 document, to any ADR, or to the plan.
- No test run. The code checks are reads of the worktree at `9fcd9906`.
- The triage UNSURE rows (39) were not re-checked, as instructed.
- The Qwen review texts themselves were not in the worktree; the claims were taken from the triage file.
