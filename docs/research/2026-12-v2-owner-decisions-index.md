# V2 owner decisions index

Status: research index, docs only. Dated 2026-12-03. No source document was changed. Every row points at the source it comes from, so the owner can open the source before answering.

Scope: every open owner question about V2, and the V1 seams V2 depends on, found in the sources listed in section 3. Each question has exactly one recommendation. A recommendation is not a decision. Where a question is already answered by an existing ADR or ruling, the row says so and does not ask again.

All paths are relative to the repository root. The file `.collab/runs/owner-answers-r52.md` is cited by one source; it is not tracked in this worktree.

## 1. Answer these first

Ordered by how much V2 work each answer unblocks. Maximum eight.

1. **ADR-0021, provider terms for one harness** (V2 doc §12, line 686). Blocks the observed runs PV-19 and PV-22, which are the P20 acceptance evidence. This is a V1 blocker and the largest one.
2. **Windows boundary: native AppContainer with a named pipe, MXC dropped** (ADR-0053 amendment §6 Q1 and Q2; seam audit Q2). Blocks PV-20 cards A and B, which V2-A5 needs and V2-A4 considers. The 2026-12-02 ruling already says this; ADR-0053 still says MXC. Confirm it and amend the ADR.
3. **ADR-0037 approval, as amended by XR-12** (V2 doc §12, line 685). Blocks P22, which blocks V2-A4 and V2-A5.
4. **XR-9, telemetry-off gate** (V2 doc line 414). Blocks V2-A1, A2, A4 and A5.
5. **XR-7, when `Message.modality` lands** (V2 doc line 397). Blocks V2-A1 and PV-3.
6. **PV-23 Q1, display value or stored state** (`2026-12-pv23-state-vocabulary-design-note.md:233`). PV-28 field work depends on PV-23; the state wording must be fixed before the client view.
7. **XR-2, what declaring `browser` requires** (V2 doc line 349). Blocks V2-A4.
8. **XR-6, desktop capability word** (V2 doc line 386). Blocks V2-A5.

Not in the eight, on purpose:
- XR-4 (speech placement, line 369) needs no answer yet. The recommendation is to wait for the A0a and A0c reports.
- XR-8 (interruption, line 405) blocks A2, which is later than the eight above.

## 2. Tables by source

### 2.1 V2 document, decision register and section 12 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`): 10 questions

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| V2-XR2 | What does declaring the `browser` word require? Options a to c. | Option (a): an action class, an isolated profile, a request-level domain filter and telemetry off. | V2-A4; PV-7, PV-14 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:349` |
| V2-XR3 | Trust model for third-party skill content that runs scripts. | No third-party script execution. Keep the rule in §9. Revisit when O5 is scheduled. | V1.x-O5; PV-8 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:361` |
| V2-XR4 | Where speech becomes text, and the privacy rule. | Leave open. Decide after the A0a and A0c reports. No CSP change before then. | V2-A1; PV-2 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:369` |
| V2-XR5 | Derived summaries in context assembly. | Leave open. No summaries until P21 measures truncation. | PV-9 only, after P21 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:381` |
| V2-XR6 | Desktop-control capability word and action class. Options a to c. | Option (b): narrow typed integrations only. A broad word waits. | V2-A5; PV-6 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:386` |
| V2-XR7 | When `Message.modality` lands, with its provenance. | Option (b): with A1, in one small migration. This matches the register's own recommendation. | V2-A1; PV-3 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:397` |
| V2-XR8 | What "interrupt" means for spoken or streamed output. | Option (a): stop playback on the client only. A mission stop stays a separate verb. | V2-A2; PV-11 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:405` |
| V2-XR9 | Telemetry-off-and-verified as a precondition for adopting any component. | Option (a): a uniform gate. A component with telemetry on is not adopted. | V2-A1, A2, A4, A5; PV-14 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:414` |
| V2-ADR37 | Approval of ADR-0037 (status PROPOSED, "Amended" by XR-12). | Approve it as amended by XR-12, with `browser` withdrawn. | P22 (V1); V2-A4, A5 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:685` |
| V2-ADR21 | Provider-terms answer for one harness before the first real headless call. | Record `headless` as permitted for the one harness the observed run needs, after the owner reads that provider's terms. Keep `rotation` refused. | P20 acceptance; PV-19, PV-22; G6 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:686`; `docs/architecture/decisions/ADR-0021.md` (status OPEN) |

Notes on this table:
- XR-1, XR-10, XR-11, XR-12, XR-13 and XR-14 are decided (ADR-0049, ADR-0050 §2, ADR-0050, ADR-0037 "Amended", ADR-0051, ADR-0052). They are not asked again.
- XR-4 and XR-5 need no answer now (see section 1).

### 2.2 Doc audit round 60 (`docs/research/2026-12-v2-doc-audit-r60.md`): 3 questions

The audit's gap items G1 to G9 and X1 are not questions. This worktree's V2 document already contains each of their replacement texts (checked: XR-14 register at lines 440 to 468, row 10 at line 75, row 17 at line 82, row 24 at line 89, PV-5 source at line 484, row 18 at line 83, XR-4 option B at line 373, section 12 at line 686, PV-20 phase cell at line 499, A3a and A3b security boundaries at lines 187 and 197). The audit was written against head `9fcd9906`, which is older than this worktree.

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| AUD-D1 | Must PV-20 be built before V2-A4 (browser)? | ANSWERED by ADR-0051 §5: PV-20 is required before V2-A5 and considered for V2-A4. Write the same decision into the browser capability ADR. | V2-A4 capability ADR | `docs/research/2026-12-v2-doc-audit-r60.md:72`; `docs/architecture/decisions/ADR-0051.md:75-76` |
| AUD-D2 | Accept a CSP change for XR-4 option B at all? | Same as V2-XR4: keep open. Do not widen the CSP before A0c measures the directives. | V2-A1 | `docs/research/2026-12-v2-doc-audit-r60.md:77` (duplicate of V2-XR4) |
| AUD-D3 | Should the session reopen edge (CLOSED to OPEN) stay? | Keep it. Record in the state comment that reopen is intended. This is V1 only, not a V2 dependency. | none in V2 | `docs/research/2026-12-v2-doc-audit-r60.md:82`; `states.py:213` (cited by the audit) |

### 2.3 PV-28 task fields design note (`docs/research/2026-12-pv28-task-fields-design-note.md`, section 9): 8 questions

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| PV28-Q1 | Who writes `base_revision`? | The planner, from the card's base SHA. Core checks it and never invents one. | PV-28 field work (V1.x) | `docs/research/2026-12-pv28-task-fields-design-note.md:138` |
| PV28-Q2 | Keep `verify_commands` as a pin? | Yes. A non-empty list must equal the inspected defaults and cannot narrow. Fail closed on drift. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:139` |
| PV28-Q3 | Commands outside the inspection in V1.x? | Refuse them at plan time. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:140` |
| PV28-Q4 | Which `review_gate` values in V1.x? | `none` and `human` only. `independent_code` waits for a full read of `reviewer.py`. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:141` |
| PV28-Q5 | Stale spawn refusal with the existing `binding` stop reason? | Yes, so the stop-reason list does not change for this case. See conflict C3. | PV-28 spawn check | `docs/research/2026-12-pv28-task-fields-design-note.md:142` |
| PV28-Q6 | Rollout rule: tolerant reader first, plans write the names one release later. | Accept it. | PV-28 release plan | `docs/research/2026-12-pv28-task-fields-design-note.md:143` |
| PV28-Q7 | Client card view. | A separate V2 card, after the Core fields land. | V2 card view | `docs/research/2026-12-pv28-task-fields-design-note.md:144` |
| PV28-Q8 | Does PV-23 come before PV-28 field work? | Yes, so the stale and refusal wording matches the chosen state names. | PV-28 wording | `docs/research/2026-12-pv28-task-fields-design-note.md:145` |

### 2.4 PV-23 state vocabulary design note (`docs/research/2026-12-pv23-state-vocabulary-design-note.md`, section 10): 10 questions

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| PV23-Q1 | Display and API only, or a stored state? | Display and API only. No new stored state, no edge change. | PV-23 tests; PV-28 wording; client status | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:233` |
| PV23-Q2 | Does AUTH_REQUIRED belong in the task vocabulary? | No. Keep account sign-in as attention reason `reauth`. | PV-23 vocabulary | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:234` |
| PV23-Q3 | Mission BLOCKED: input-required or working? | Input-required only when Attention lists the mission or its verification is AWAITING_HUMAN. Otherwise working, reason blocked. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:235` |
| PV23-Q4 | Mission FAILED shown as what? | Working, reason "replan pending". Never terminal. Making Core FAILED terminal is a separate card. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:236` |
| PV23-Q5 | Paused, lost, skipped and handed_off have no A2A name. | Archeus labels beside the seven. Paused never maps to input-required. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:237` |
| PV23-Q6 | Mission reject ends CANCELLED: canceled or rejected? | Canceled, with reason rejected, read from the approval row. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:238` |
| PV23-Q7 | Confirm the ENDED_KILLED stop-reason table. | Confirm it as written. The `disarmed`, `pause_timeout` and `binding` rows keep their stated values. The `breaker` setter must be found in code before its test is written (a code check, not an owner call). | PV-23 tests 7 to 9 | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:239` |
| PV23-Q8 | Should the writer refuse edits to terminal rows in `update()`? | No change in PV-23. File a separate card with a red test. | a separate card | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:240` |
| PV23-Q9 | Where does the display value appear? | An additive `display_state` field on API responses and Attention items only. Never in events or digests. | PV-23 API | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:241` |
| PV23-Q10 | Does the owner want an external A2A endpoint? | No, not in V2. If yes, it is an adapter with its own table and decision. | V2 scope | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:242` |

### 2.5 PV-27 resource gate draft (`docs/research/2026-12-pv27-resource-gate-adr-draft.md`, open questions): 10 questions

PV-27 is a V1.x item in the V2 backlog (V2 doc line 506). Its questions affect the P21 order as well.

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| PV27-Q1 | Scope: agent starts only, or verification checks too? | Both, with one policy and one reader. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:108` |
| PV27-Q2 | Gate point. | Option A: a start gate in `_spawn`. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:109` |
| PV27-Q3 | Stop reason name. | A new `resource` reason. Reusing `spawn` opens the breaker. See conflict C3. | PV-27; PV-23 table | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:110` |
| PV27-Q4 | User-requested starts: refused or not? | Not refused. Record and show the numbers. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:111` |
| PV27-Q5 | Thresholds and sampling. | 60 % CPU and 4096 MB free RAM as revision 1. CPU from the last sample pair. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:112` |
| PV27-Q6 | Unreadable signal. | Fail closed on Windows. Fail open elsewhere, recorded as "unmeasured" and shown in Attention. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:113` |
| PV27-Q7 | Retry cap. | Wait 30 s doubling to 5 min. Cap 30 min from the first refusal, then the mission goes BLOCKED. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:114` |
| PV27-Q8 | Move the resource-blocked Attention item (D-11) out of P21? | Yes. | P21 order | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:115` |
| PV27-Q9 | Platforms. | Windows and Linux in V1.x. macOS reports "unmeasured" until needed. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:116` |
| PV27-Q10 | Backlog placement of the builder gate. | The product gate stays in V2 (PV-27). The coordinator's builder gate moves to the coordinator backlog. | backlog only | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:117` |

### 2.6 ADR-0053 native AppContainer amendment proposal (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, section 6): 7 questions

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| ADR53-Q1 | Does the 2026-12-02 ruling replace MXC as the backend? | Yes. Say so in one sentence in ADR-0053. Until then no code is removed. | PV-20 cards A and C; ADR-0053 status | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:104`. Ruling: `.collab/runs/owner-answers-r52.md:413` (not tracked here); ADR-0053 line 3 still says MXC |
| ADR53-Q2 | Does "no loopback exemption" also cover the B10 listener and the MXC proxy reach? | Yes. Move the broker to the named pipe. No loopback fallback. | PV-20 card B | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:105`. See conflict C1 |
| ADR53-Q3 | How does the Claude CLI reach a pipe when it takes a URL? | Run probe P6 before card B is finished. If it fails, bring R3-A back to the owner. | PV-20 card B; R3 | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:106`. See conflict C5 |
| ADR53-Q4 | What is the MXC code to do? | Keep it closed in the tree and mark it superseded. Delete it in card C after a native probe passes. | PV-20 card C | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:107` |
| ADR53-Q5 | Does the hardlink gate (ADR-0053 §1) stay? | Yes. Its residual stays open until probed. | PV-20 | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:108` |
| ADR53-Q6 | What does "no admin step" cover? | No elevation at install, activation or run. Any step that needs it returns to the owner. | PV-20 install and run | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:109` |
| ADR53-Q7 | Does the verifier identity (A6, ADR-0053 §7) move to native AppContainer too? | Yes, one fresh AppContainer profile per verification, on the same backend as executions. | PV-20; verification | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:110` |

### 2.7 Parakeet licence check (`docs/research/2026-12-parakeet-licence-check.md`): 1 question, derived

The note lists no numbered questions. Its open point is which NVIDIA licence governs Parakeet TDT v3. Recommendation: treat it as unresolved for shipping. Name a person with authority to settle it before any NOTICE text or shipping. The note now says a local benchmark that ships nothing may run, but no gate or shipping use until the licence is settled (see conflict C2).

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| PAR-1 | Which licence governs Parakeet TDT v3: CC-BY-4.0 or the NVIDIA Open Model License? | Treat as unresolved for shipping. A named person with authority settles it before NOTICE text or a shipped model. | PV-1 Parakeet candidate in shipping; PV-2 engine choice; NOTICE text | `docs/research/2026-12-parakeet-licence-check.md:43-46`, `:62`; V2 doc row 13 at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:78` |

### 2.8 V2 seam audit (`docs/research/2026-12-v2-seam-audit.md`, section 4): 8 questions

| ID | Question | Recommendation | Blocks | Source |
|---|---|---|---|---|
| SEAM-Q1 | Which branch owns section 13 of the V2 document? | Cherry-pick commit `77c84b83` onto the integration branch, then apply sections 3a and 3b. Section 13 is not in this worktree. | the seam table's acceptance | `docs/research/2026-12-v2-seam-audit.md:90` |
| SEAM-Q2 | Provider transport: named pipe or MXC loopback listener? | Named pipe, per the 2026-12-02 ruling. The seam audit's loopback recommendation is rejected. See conflict C1. | PV-20 card B; S20 | `docs/research/2026-12-v2-seam-audit.md:91` |
| SEAM-Q3 | Is R3-B approved or conditional? | ANSWERED by ADR-0053 (line 439): R3 stays conditional on the CLI probe, and R3-B is the target. Fix the wording in the design doc. | PV-20 | `docs/research/2026-12-v2-seam-audit.md:92`; `docs/architecture/decisions/ADR-0053.md:439`; `docs/architecture/pv20-execution-isolation-design.md:921` |
| SEAM-Q4 | Should paired voice devices be refused `approve` and `admin`? | Yes. Core refuses both for any device whose input is voice, at pairing time. Link to S4. | V2-A1 pairing | `docs/research/2026-12-v2-seam-audit.md:93`; `archeus/api/auth.py:36`; `archeus/api/routes.py:278` |
| SEAM-Q5 | When are the browser and desktop action classes added? | When the A4 and A5 capability ADRs are accepted, not now. | V2-A4, A5 | `docs/research/2026-12-v2-seam-audit.md:94` |
| SEAM-Q6 | Attention on reconnect: replayed or not? | Not replayed. Clients re-query on reconnect. No Core change. | none | `docs/research/2026-12-v2-seam-audit.md:95` |
| SEAM-Q7 | Probes P1 (read-only ACL dump) and P6 (CLI through the broker): when do they run? | P1 before PV-20 design sign-off. P6 before card B is finished (see conflict C4). Each needs the owner's go-ahead and the load check first. | PV-20 | `docs/research/2026-12-v2-seam-audit.md:96` |
| SEAM-Q8 | Five research notes cited by section 13 are missing from the branch. | Bring them onto the branch, or point the rows at the branch that holds them, before the table is accepted. | seam table | `docs/research/2026-12-v2-seam-audit.md:97` |

### 2.9 Other notes checked

- No `docs/research` file matching `*pv2*`, `*pv3*` or `*pv5*` exists in this worktree. The PV-2 and PV-3 questions are covered by XR-4 and XR-7 above.
- The seam audit's U2 row says V2-A1 forbids voice devices from holding `approve`. That text is not in this worktree's V2 document (the A1 section, lines 130 to 153, has no such line). It could not be checked. SEAM-Q4 is kept on the seam audit's word and should be checked against section 13 when it is restored.

## 3. Sources read

Read in full in this worktree: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, `docs/research/2026-12-v2-doc-audit-r60.md`, `docs/research/2026-12-pv28-task-fields-design-note.md`, `docs/research/2026-12-pv23-state-vocabulary-design-note.md`, `docs/research/2026-12-pv27-resource-gate-adr-draft.md`, `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, `docs/research/2026-12-parakeet-licence-check.md`, `docs/research/2026-12-v2-seam-audit.md`.

Checked for the answered-or-conflicting status: `docs/architecture/decisions/ADR-0021.md`, `ADR-0037.md`, `ADR-0050.md`, `ADR-0051.md`, `ADR-0053.md`, `ADR-0052.md`, `docs/architecture/pv20-execution-isolation-design.md`.

Not present, so not used: the audit's Q1 to Q4 (the file has D1 to D3 only); the `pv2`, `pv3` and `pv5` research notes; section 13 of the V2 document.

## 4. Contradictions and answered items

Contradictions:

- **C1. Transport.** The seam audit (SEAM-Q2, `docs/research/2026-12-v2-seam-audit.md:91`) recommends the MXC loopback listener. The 2026-12-02 ruling (`.collab/runs/owner-answers-r52.md:413`, quoted in `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`) says named pipe with no loopback exemption. The seam audit was written after the ruling. This index follows the ruling. The owner must confirm it.
- **C2. Parakeet.** The licence note says benchmark runs can proceed (`docs/research/2026-12-parakeet-licence-check.md:56`, `:62`). V2 doc row 13 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:78`) says the conflict blocks the Parakeet PV-1 benchmark run. The two cannot both hold. Shipping is blocked in both readings. Fixed in fyq561: V2 doc row 13 and the licence note now both say a local ship-nothing benchmark may run; gates and shipping wait for the licence.
- **C3. Stop reasons.** PV-28 Q5 and its section 4 keep `STOP_REASONS` unchanged (`docs/research/2026-12-pv28-task-fields-design-note.md:76`, `:142`). PV-27 Decision 5 adds `resource` to `STOP_REASONS` (`docs/research/2026-12-pv27-resource-gate-adr-draft.md:51`, `:78`). The two drafts can both hold, but PV-23's ENDED_KILLED table (section 3) will need a `resource` row if PV-27 is accepted. PV-23 Q7 should be answered with that in mind. Fixed in fyq561: PV-23 section 3 now has a conditional `resource` note (if PV-27 is accepted), not decided.
- **C4. P6 timing.** SEAM-Q7 says P6 runs after the native listener run (`docs/research/2026-12-v2-seam-audit.md:96`). ADR53-Q3 says P6 runs before card B is finished (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:106`). Under the ruling the loopback listener is no longer the transport, so the seam timing is moot. Use ADR53-Q3.
- **C5. R3 wording.** Seam SEAM-Q3 calls R3-B "approved" (`docs/architecture/pv20-execution-isolation-design.md:921`) and R3 "conditional" (`docs/architecture/decisions/ADR-0053.md:439`). They are consistent only if read as target versus condition. The design doc wording should say so.

Already answered (do not ask again):

- **ADR-0051 header "post-V1".** The title and header still say post-V1. The ADR's own status line (2026-10-07, amended 2026-11-01) and its body (lines 169 to 174) say PV-20 is a V1.x remediation. The header is stale; no owner question is needed.
- **AUD-D1, PV-20 before A4.** ADR-0051 §5 (`docs/architecture/decisions/ADR-0051.md:75-76`) already says "considered for V2-A4".
- **SEAM-Q3, R3.** ADR-0053 §R3 (`docs/architecture/decisions/ADR-0053.md:439`).
- **XR-1, XR-10 to XR-14.** Decided in ADR-0049, ADR-0050, ADR-0051, ADR-0052 and ADR-0037 "Amended".
- **Doc audit G1 to G9 and X1.** Already applied in this worktree's V2 document (see section 2.2).
- **Owner ruling on the Windows boundary.** It answers ADR53-Q1 and ADR53-Q2 in substance, but ADR-0053 has not been amended yet. Listed as a question for confirmation, not as answered.

## 5. Not done

- No source document was edited.
- No code, test or network call was made.
- No new question was invented. Where a source had no question, the row says so.
