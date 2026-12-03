# V2 owner decisions index

Status: research index, docs only. Dated 2026-12-03. Updated in pv20-fyq582 (base c6523cd1) to cite the 2026-12 design notes. No source document was changed. Every row points at the source it comes from, so the owner can open the source before answering.

Scope: every open owner question about V2, and the V1 seams V2 depends on, found in the sources listed in section 3. Each question has exactly one recommendation. A recommendation is not a decision. Where a question is already answered by an existing ADR or ruling, the row says so and does not ask again. The Note column links the design note for the question, where one exists. Where the note's recommendation differs from the index text, both are kept and the row says why.

All paths are relative to the repository root. The file `.collab/runs/owner-answers-r52.md` is cited by one source; it is not tracked in this worktree.

## 1. Answer these first

Ranked by the number of V2 items each answer unblocks directly: V2 phases A1 to A5, and V2 PV rows that wait on the answer. Ties go to the answer that unblocks more A phases, then to the order listed. Maximum eight.

1. **XR-9, telemetry-off gate** (V2 doc line 414). Count 7: A1, A2, A4, A5, PV-2, PV-4, PV-14. Recommendation: option (a), a uniform gate.
2. **Windows boundary: native AppContainer with a named pipe, MXC dropped** (ADR-0053 amendment §6 Q1 and Q2; seam audit S20, SEAM-Q2). Count 3: A4, A5, PV-20 (cards A and B). The 2026-12-02 ruling already says this; ADR-0053 still says MXC. Confirm it and amend the ADR.
3. **XR-8, interruption scope** (V2 doc line 405). Count 3: A2, PV-4, PV-11. Recommendation: option (a), recorded in ADR-0050 §4. A second question on spoken stop is row XR8-Q2.
4. **XR-2, what declaring `browser` requires** (V2 doc line 349). Count 3: A4, PV-7, PV-14. Recommendation: option (a). Its build waits for item 6.
5. **ADR-0037 approval, as amended by XR-12** (V2 doc line 685). Count 2: A4, A5 (through P22). Recommendation: approve as amended, with `browser` withdrawn.
6. **PV-20 identity conflict, ADR-0051 §5 against ADR-0053 A4** (row PV20-ID). Count 2: A4, A5. Recommendation: owner rules before any browser or desktop build.
7. **XR-7, when `Message.modality` lands** (V2 doc line 397). Count 2: A1, PV-3. Recommendation: option (b).
8. **XR-6, desktop capability word** (V2 doc line 386). Count 2: A5, PV-6. Recommendation: option (b), narrow typed integrations only.

Not in the eight:
- ADR-0021 (provider terms, V2 doc line 686) is the largest V1 blocker. It blocks the observed runs PV-19 and PV-22 and P20 acceptance. Those rows are class V1, so the count above does not include them.
- XR-4 (speech placement, line 369) has a count of 2 (A1, PV-2). Its answer is to wait for the A0a and A0c reports, so no decision is due now.
- PAR-1 (Parakeet licence) blocks shipping only. A local benchmark may run.

## 2. Tables by source

### 2.1 V2 document, decision register and section 12 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`): 10 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| V2-XR2 | What does declaring the `browser` word require? Options a to c. | Option (a): an action class, an isolated profile, a request-level domain filter and telemetry off. The note keeps this option but adds that build waits for the PV-20 ruling (PV20-ID), a filter mechanism and the XR-9 rows. Both kept: the index states the decision only. | V2-A4; PV-7, PV-14 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:349` | Note: `docs/research/2026-12-xr2-browser-boundary-design-note.md` §5 |
| V2-XR3 | Trust model for third-party skill content that runs scripts. | No third-party script execution. Keep the rule in §9. Revisit when O5 is scheduled. | V1.x-O5; PV-8 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:361` | — |
| V2-XR4 | Where speech becomes text, and the privacy rule. | Leave open. Decide after the A0a and A0c reports. No CSP change before then. | V2-A1; PV-2 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:369` | — |
| V2-XR5 | Derived summaries in context assembly. | Leave open. No summaries until P21 measures truncation. | PV-9 only, after P21 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:381` | — |
| V2-XR6 | Desktop-control capability word and action class. Options a to c. | Option (b): narrow typed integrations only. A broad word waits. The note keeps this option and adds a retention rule for screenshots and trees, one ADR-0052 row and threat entry per integration, and no build before PV-20 and the UI policy are ruled. Both kept: the index does not state these. | V2-A5; PV-6 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:386` | Note: `docs/research/2026-12-xr6-desktop-capability-design-note.md` §5 |
| V2-XR7 | When `Message.modality` lands, with its provenance. | Option (b): with A1, in one small migration. This matches the register's own recommendation. The note keeps option (b) but finds no migration is needed while the field sits in the message body (a column only if queried). Both kept: the note corrects the register's "one small migration" (C9). | V2-A1; PV-3 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:397` | Note: `docs/research/2026-12-xr7-message-modality-design-note.md` §5 |
| V2-XR8 | What "interrupt" means for spoken or streamed output. | Option (a): stop playback on the client only. A mission stop stays a separate verb. The note agrees and asks for the choice to be recorded in ADR-0050 §4. The second question is row XR8-Q2. | V2-A2; PV-11 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:405` | Note: `docs/research/2026-12-xr8-design-note.md` §5 |
| V2-XR9 | Telemetry-off-and-verified as a precondition for adopting any component. | Option (a): a uniform gate. A component with telemetry on is not adopted. The note agrees. | V2-A1, A2, A4, A5; PV-2, PV-4, PV-14 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:414` | Note: `docs/research/2026-12-xr9-telemetry-gate-design-note.md` §5 |
| V2-ADR37 | Approval of ADR-0037 (status PROPOSED, "Amended" by XR-12). | Approve it as amended by XR-12, with `browser` withdrawn. | P22 (V1); V2-A4, A5 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:685` | — |
| V2-ADR21 | Provider-terms answer for one harness before the first real headless call. | Record `headless` as permitted for the one harness the observed run needs, after the owner reads that provider's terms. Keep `rotation` refused. | P20 acceptance; PV-19, PV-22; G6 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:686`; `docs/architecture/decisions/ADR-0021.md` (status OPEN) | Note: `docs/research/2026-12-v2-doc-audit-r61.md` R61-09 (whether PV-19 runs before the record count) |

Notes on this table:
- XR-1, XR-10, XR-11, XR-12, XR-13 and XR-14 are decided (ADR-0049, ADR-0050 §2, ADR-0050, ADR-0037 "Amended", ADR-0051, ADR-0052). They are not asked again.
- XR-4 and XR-5 need no answer now (see section 1).

### 2.2 Doc audit round 60 (`docs/research/2026-12-v2-doc-audit-r60.md`): 3 questions

The audit's gap items G1 to G9 and X1 are not questions. This worktree's V2 document already contains each of their replacement texts (checked: XR-14 register at lines 440 to 468, row 10 at line 75, row 17 at line 82, row 24 at line 89, PV-5 source at line 484, row 18 at line 83, XR-4 option B at line 373, section 12 at line 686, PV-20 phase cell at line 499, A3a and A3b security boundaries at lines 187 and 197). The audit was written against head `9fcd9906`, which is older than this worktree. Round 61 (`docs/research/2026-12-v2-doc-audit-r61.md`) re-checked these and found them applied.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| AUD-D1 | Must PV-20 be built before V2-A4 (browser)? | ANSWERED by ADR-0051 §5: PV-20 is required before V2-A5 and considered for V2-A4. Write the same decision into the browser capability ADR. | V2-A4 capability ADR | `docs/research/2026-12-v2-doc-audit-r60.md:72`; `docs/architecture/decisions/ADR-0051.md:75-76` | Note: contested, see PV20-ID. `docs/research/2026-12-xr2-browser-boundary-design-note.md` §4 item 1; `docs/research/2026-12-xr6-desktop-capability-design-note.md` §4 item 1 |
| AUD-D2 | Accept a CSP change for XR-4 option B at all? | Same as V2-XR4: keep open. Do not widen the CSP before A0c measures the directives. | V2-A1 | `docs/research/2026-12-v2-doc-audit-r60.md:77` (duplicate of V2-XR4) | — |
| AUD-D3 | Should the session reopen edge (CLOSED to OPEN) stay? | Keep it. Record in the state comment that reopen is intended. This is V1 only, not a V2 dependency. | none in V2 | `docs/research/2026-12-v2-doc-audit-r60.md:82`; `states.py:213` (cited by the audit) | — |

### 2.3 PV-28 task fields design note (`docs/research/2026-12-pv28-task-fields-design-note.md`, section 9): 8 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PV28-Q1 | Who writes `base_revision`? | The planner, from the card's base SHA. Core checks it and never invents one. | PV-28 field work (V1.x) | `docs/research/2026-12-pv28-task-fields-design-note.md:138` | Note: same as Source, §9. Field name: C6 |
| PV28-Q2 | Keep `verify_commands` as a pin? | Yes. A non-empty list must equal the inspected defaults and cannot narrow. Fail closed on drift. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:139` | Note: same as Source, §9. Field name: C7 |
| PV28-Q3 | Commands outside the inspection in V1.x? | Refuse them at plan time. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:140` | Note: same as Source, §9 |
| PV28-Q4 | Which `review_gate` values in V1.x? | `none` and `human` only. `independent_code` waits for a full read of `reviewer.py`. | PV-28 field work | `docs/research/2026-12-pv28-task-fields-design-note.md:141` | Note: same as Source, §9. Same question as S16 |
| PV28-Q5 | Stale spawn refusal with the existing `binding` stop reason? | Yes, so the stop-reason list does not change for this case. See conflict C3. | PV-28 spawn check | `docs/research/2026-12-pv28-task-fields-design-note.md:142` | Note: same as Source, §9 |
| PV28-Q6 | Rollout rule: tolerant reader first, plans write the names one release later. | Accept it. | PV-28 release plan | `docs/research/2026-12-pv28-task-fields-design-note.md:143` | Note: same as Source, §9 |
| PV28-Q7 | Client card view. | A separate V2 card, after the Core fields land. | V2 card view | `docs/research/2026-12-pv28-task-fields-design-note.md:144` | Note: same as Source, §9 |
| PV28-Q8 | Does PV-23 come before PV-28 field work? | Yes, so the stale and refusal wording matches the chosen state names. | PV-28 wording | `docs/research/2026-12-pv28-task-fields-design-note.md:145` | Note: same as Source, §9 |

### 2.4 PV-23 state vocabulary design note (`docs/research/2026-12-pv23-state-vocabulary-design-note.md`, section 10): 10 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PV23-Q1 | Display and API only, or a stored state? | Display and API only. No new stored state, no edge change. | PV-23 tests; PV-28 wording; client status | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:233` | Note: same as Source, §10 |
| PV23-Q2 | Does AUTH_REQUIRED belong in the task vocabulary? | No. Keep account sign-in as attention reason `reauth`. | PV-23 vocabulary | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:234` | Note: same as Source, §10 |
| PV23-Q3 | Mission BLOCKED: input-required or working? | Input-required only when Attention lists the mission or its verification is AWAITING_HUMAN. Otherwise working, reason blocked. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:235` | Note: same as Source, §10 |
| PV23-Q4 | Mission FAILED shown as what? | Working, reason "replan pending". Never terminal. Making Core FAILED terminal is a separate card. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:236` | Note: same as Source, §10 |
| PV23-Q5 | Paused, lost, skipped and handed_off have no A2A name. | Archeus labels beside the seven. Paused never maps to input-required. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:237` | Note: same as Source, §10 |
| PV23-Q6 | Mission reject ends CANCELLED: canceled or rejected? | Canceled, with reason rejected, read from the approval row. | PV-23 display rule | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:238` | Note: same as Source, §10 |
| PV23-Q7 | Confirm the ENDED_KILLED stop-reason table. | Confirm it as written. The `disarmed`, `pause_timeout` and `binding` rows keep their stated values. The `breaker` setter must be found in code before its test is written (a code check, not an owner call). | PV-23 tests 7 to 9 | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:239` | Note: same as Source, §10. Also a conditional `resource` row if PV-27 is accepted (§3) |
| PV23-Q8 | Should the writer refuse edits to terminal rows in `update()`? | No change in PV-23. File a separate card with a red test. | a separate card | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:240` | Note: same as Source, §10 |
| PV23-Q9 | Where does the display value appear? | An additive `display_state` field on API responses and Attention items only. Never in events or digests. | PV-23 API | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:241` | Note: same as Source, §10 |
| PV23-Q10 | Does the owner want an external A2A endpoint? | No, not in V2. If yes, it is an adapter with its own table and decision. | V2 scope | `docs/research/2026-12-pv23-state-vocabulary-design-note.md:242` | Note: same as Source, §10 |

### 2.5 PV-27 resource gate draft (`docs/research/2026-12-pv27-resource-gate-adr-draft.md`, open questions): 10 questions

PV-27 is a V1.x item in the V2 backlog (V2 doc line 506). Its questions affect the P21 order as well.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PV27-Q1 | Scope: agent starts only, or verification checks too? | Both, with one policy and one reader. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:108` | Note: same as Source, open question 1 |
| PV27-Q2 | Gate point. | Option A: a start gate in `_spawn`. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:109` | Note: same as Source, open question 2 |
| PV27-Q3 | Stop reason name. | A new `resource` reason. Reusing `spawn` opens the breaker. See conflict C3. | PV-27; PV-23 table | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:110` | Note: same as Source, open question 3 |
| PV27-Q4 | User-requested starts: refused or not? | Not refused. Record and show the numbers. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:111` | Note: same as Source, open question 4 |
| PV27-Q5 | Thresholds and sampling. | 60 % CPU and 4096 MB free RAM as revision 1. CPU from the last sample pair. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:112` | Note: same as Source, open question 5 |
| PV27-Q6 | Unreadable signal. | Fail closed on Windows. Fail open elsewhere, recorded as "unmeasured" and shown in Attention. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:113` | Note: same as Source, open question 6 |
| PV27-Q7 | Retry cap. | Wait 30 s doubling to 5 min. Cap 30 min from the first refusal, then the mission goes BLOCKED. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:114` | Note: same as Source, open question 7 |
| PV27-Q8 | Move the resource-blocked Attention item (D-11) out of P21? | Yes. | P21 order | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:115` | Note: same as Source, open question 8 |
| PV27-Q9 | Platforms. | Windows and Linux in V1.x. macOS reports "unmeasured" until needed. | PV-27 | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:116` | Note: same as Source, open question 9 |
| PV27-Q10 | Backlog placement of the builder gate. | The product gate stays in V2 (PV-27). The coordinator's builder gate moves to the coordinator backlog. | backlog only | `docs/research/2026-12-pv27-resource-gate-adr-draft.md:117` | Note: same as Source, open question 10 |

### 2.6 ADR-0053 native AppContainer amendment proposal (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, section 6): 7 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| ADR53-Q1 | Does the 2026-12-02 ruling replace MXC as the backend? | Yes. Say so in one sentence in ADR-0053. Until then no code is removed. | PV-20 cards A and C; ADR-0053 status | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:104`. Ruling: `.collab/runs/owner-answers-r52.md:413` (not tracked here); ADR-0053 line 3 still says MXC | Note: `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md` §6 Q1 |
| ADR53-Q2 | Does "no loopback exemption" also cover the B10 listener and the MXC proxy reach? | Yes. Move the broker to the named pipe. No loopback fallback. | PV-20 card B | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:105`. See conflict C1 | Note: §6 Q2 of the same file |
| ADR53-Q3 | How does the Claude CLI reach a pipe when it takes a URL? | Run probe P6 before card B is finished. If it fails, bring R3-A back to the owner. | PV-20 card B; R3 | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:106`. See conflict C5 | Note: §6 Q3 of the same file; `docs/research/2026-12-pv20-probe-p6-plan.md` |
| ADR53-Q4 | What is the MXC code to do? | Keep it closed in the tree and mark it superseded. Delete it in card C after a native probe passes. | PV-20 card C | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:107` | Note: §6 Q4 of the same file |
| ADR53-Q5 | Does the hardlink gate (ADR-0053 §1) stay? | Yes. Its residual stays open until probed. | PV-20 | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:108` | Note: §6 Q5 of the same file |
| ADR53-Q6 | What does "no admin step" cover? | No elevation at install, activation or run. Any step that needs it returns to the owner. | PV-20 install and run | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:109` | Note: §6 Q6 of the same file |
| ADR53-Q7 | Does the verifier identity (A6, ADR-0053 §7) move to native AppContainer too? | Yes, one fresh AppContainer profile per verification, on the same backend as executions. | PV-20; verification | `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:110` | Note: §6 Q7 of the same file |

### 2.7 Parakeet licence check (`docs/research/2026-12-parakeet-licence-check.md`): 1 question, derived

The note lists no numbered questions. Its open point is which NVIDIA licence governs Parakeet TDT v3. Recommendation: treat it as unresolved for shipping. Name a person with authority to settle it before any NOTICE text or shipping. The note now says a local benchmark that ships nothing may run, but no gate or shipping use until the licence is settled (see conflict C2).

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PAR-1 | Which licence governs Parakeet TDT v3: CC-BY-4.0 or the NVIDIA Open Model License? | Treat as unresolved for shipping. A named person with authority settles it before NOTICE text or a shipped model. | PV-1 Parakeet candidate in shipping; PV-2 engine choice; NOTICE text | `docs/research/2026-12-parakeet-licence-check.md:43-46`, `:62`; V2 doc row 13 at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:78` | — |

### 2.8 V2 seam audit (`docs/research/2026-12-v2-seam-audit.md`, section 4): 8 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| SEAM-Q1 | Which branch owns section 13 of the V2 document? | Cherry-pick commit `77c84b83` onto the integration branch, then apply sections 3a and 3b. Section 13 is not in this worktree. | the seam table's acceptance | `docs/research/2026-12-v2-seam-audit.md:90` | — |
| SEAM-Q2 | Provider transport: named pipe or MXC loopback listener? (S20) | Named pipe, per the 2026-12-02 ruling. The seam audit's loopback recommendation is rejected. See conflict C1. | PV-20 card B; S20 | `docs/research/2026-12-v2-seam-audit.md:91` | Note: `docs/research/2026-12-v2-missing-seams-design-note.md` §4 (S20). Same recommendation |
| SEAM-Q3 | Is R3-B approved or conditional? (S21) | ANSWERED by ADR-0053 (line 439): R3 stays conditional on the CLI probe, and R3-B is the target. Fix the wording in the design doc. The note differs: keep R3 conditional, R3-B as target only, and run P6 before card B sign-off. The note treats the conflict as open until the doc owners reconcile (see C5). Both kept. | PV-20 | `docs/research/2026-12-v2-seam-audit.md:92`; `docs/architecture/decisions/ADR-0053.md:439`; `docs/architecture/pv20-execution-isolation-design.md:921` | Note: `docs/research/2026-12-v2-missing-seams-design-note.md` §5 (S21); `docs/research/2026-12-pv20-probe-p6-plan.md` §6 |
| SEAM-Q4 | Should paired voice devices be refused `approve` and `admin`? | Yes. Core refuses both for any device whose input is voice, at pairing time. Link to S4. | V2-A1 pairing | `docs/research/2026-12-v2-seam-audit.md:93`; `archeus/api/auth.py:36`; `archeus/api/routes.py:278` | — |
| SEAM-Q5 | When are the browser and desktop action classes added? | When the A4 and A5 capability ADRs are accepted, not now. | V2-A4, A5 | `docs/research/2026-12-v2-seam-audit.md:94` | — |
| SEAM-Q6 | Attention on reconnect: replayed or not? | Not replayed. Clients re-query on reconnect. No Core change. | none | `docs/research/2026-12-v2-seam-audit.md:95` | — |
| SEAM-Q7 | Probes P1 (read-only ACL dump) and P6 (CLI through the broker): when do they run? | P1 before PV-20 design sign-off. P6 before card B is finished (see conflict C4). Each needs the owner's go-ahead and the load check first. | PV-20 | `docs/research/2026-12-v2-seam-audit.md:96` | Note: `docs/research/2026-12-pv20-probe-p6-plan.md` §4 to §5 (owner go-ahead, load check, one request only). Same recommendation |
| SEAM-Q8 | Five research notes cited by section 13 are missing from the branch. | Bring them onto the branch, or point the rows at the branch that holds them, before the table is accepted. | seam table | `docs/research/2026-12-v2-seam-audit.md:97` | — |

### 2.9 Other notes checked

- No note exists for PV-2 or PV-3 (no `docs/research` file named `*pv2-*` or `*pv3-*`). Their questions are covered by XR-4 and XR-7 above. The PV-20 P6 plan, and the PV-23, PV-27 and PV-28 notes, now exist and are cited in 2.3 to 2.6.
- The seam audit's U2 row says V2-A1 forbids voice devices from holding `approve`. That text is not in this worktree's V2 document (the A1 section, lines 130 to 153, has no such line). It could not be checked. SEAM-Q4 is kept on the seam audit's word and should be checked against section 13 when it is restored.

### 2.10 Questions from the 2026-12 notes (added in pv20-fyq582): 9 questions

These questions are raised by the design notes and are not in sections 2.1 to 2.8. Each has one recommendation copied from its note.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| XR8-Q2 | May a spoken "stop" reach the grammar's `cancel` on a mission that is not running, cancelling it at once? | A confirmation card, so a voice cancel gets the same confirmation as a typed one. The note says this is a recommendation on a related question, not an existing rule. | V2-A1 spoken barge-in (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:159-161`) | `archeus/core/application/grammar.py:160-162`; `archeus/core/application/conversation.py:246-248` | Note: `docs/research/2026-12-xr8-design-note.md` §4 item 2, §5 question 2 |
| PV20-ID | Does every production-dispatched execution, including a browser or desktop harness, run under the PV-20 identity? ADR-0051 §5 says PV-20 is only "considered for V2-A4". | Owner rules on the conflict. No browser or desktop build before that ruling. | V2-A4 and V2-A5 builds; XR-2 and XR-6 answers | `docs/architecture/decisions/ADR-0051.md:75-76`; `docs/architecture/decisions/ADR-0053.md:221-222` | Note: `docs/research/2026-12-xr2-browser-boundary-design-note.md` §4 item 1; `docs/research/2026-12-xr6-desktop-capability-design-note.md` §4 item 1 |
| R61-02 | Should V2 §12 list the Windows boundary ruling (ADR-0053 backend amendment) and PV-23 Q1 as open items? | Yes. Add both rows to section 12 of the V2 document. The decisions themselves are ADR53-Q1 and PV23-Q1. | PV-20 cards A and B (V2-A5); PV-28 wording | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:673-686` | Note: `docs/research/2026-12-v2-doc-audit-r61.md` R61-02 |
| R61-04 | Should the PV-27 row name the Core start gate in `manager._spawn` and the ADR-0054 record, not the ADR-0049 hook rule? | Yes. PV-27 row: a Core start gate in the spawn path refuses with the measured numbers; prerequisite the ADR-0054 record; ADR first: yes. | PV-27 (V1.x); P21 order | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506` | Note: `docs/research/2026-12-v2-doc-audit-r61.md` R61-04; `docs/research/2026-12-pv27-resource-gate-adr-draft.md` Decision 1 |
| R61-06 | Should PV-22 and the §4 line on tool allowlists say the slice is built but not yet observed? | Yes. PV-22 status: "slice F built (17a4d100); acceptance pending ADR-0021 observed run". Line 70: "built in slice F (17a4d100); not yet observed". | P20 acceptance (G6); V2-A4 and V2-A5 mapping rows | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:501`, `:70` | Note: `docs/research/2026-12-v2-doc-audit-r61.md` R61-06 |
| R61-09 | Do the PV-19 runs made before an ADR-0021 record count as PV-19 evidence? | Owner rules first. The note gives no default. Until ruled, the PV-19 row stays "blocked (ADR-0021)". | P20 acceptance (G6); PV-19 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:498`; `docs/architecture/decisions/ADR-0021.md:3` | Note: `docs/research/2026-12-v2-doc-audit-r61.md` R61-09 |
| S14 | Refuse or silently move a task whose base is stale at dispatch? | Refuse, using the existing `binding` stop reason (PV28-Q5). | PV-28 (V1.x); PV-24 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:764`, `:507` | Note: `docs/research/2026-12-v2-missing-seams-design-note.md` §1 and §6. Field name: C6 |
| S15 | Add claim fields (`claimed_by`, `claimed_at`, lease) to Task now, and at what lease length? | Add no claim fields until the PV-24 design note is accepted. | PV-24 (V2 external lane) | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:765`, `:503` | Note: `docs/research/2026-12-v2-missing-seams-design-note.md` §2 and §6 |
| S16 | Which `review_gate` values does V1.x accept? (Same question as PV28-Q4.) | `none` and `human` only. `independent_code` waits for a full read of `reviewer.py`. | PV-28 (V1.x) | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:766`, `:507` | Note: `docs/research/2026-12-v2-missing-seams-design-note.md` §3 and §6 |

### 2.11 PV-13 confinement status note (`docs/research/2026-12-pv13-confinement-status-note.md`, section 4): 6 questions

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PV13-Q1 | Authorise the minimal confinement proof (study option A-a) now? | No. Wait for the PV-20 go-ahead (option A-b). | PV-13 proof; PV-20 first step | `docs/research/2026-12-pv13-confinement-status-note.md:105` | Note: same as Source, section 3A |
| PV13-Q2 | Which backend stands: MXC (ADR-0053) or native AppContainer (the 2026-12 proposal)? | Keep ADR-0053 as the record until the owner rules, and mark the proposal as a proposal. | PV-20 cards A to C; ADR-0053 status | `docs/research/2026-12-pv13-confinement-status-note.md:107` | Note: same as Source, section 3B. Differs from ADR53-Q1 (section 2.6), which recommends native AppContainer. Both kept; the owner rules |
| PV13-Q3 | Keep Windows Sandbox as an optional maximum-isolation tier? | Keep it optional. Settle its V2-A5 role in the desktop capability ADR. | V2-A5; PV-6 | `docs/research/2026-12-pv13-confinement-status-note.md:109` | Note: same as Source, section 3C |
| PV13-Q4 | Where is the separate standard user (B2) trigger defined? | In the PV-20 ADR, starting from the two conditions at study lines 242-243. | PV-20 ADR | `docs/research/2026-12-pv13-confinement-status-note.md:111` | Note: same as Source, section 3D |
| PV13-Q5 | Which disposition for the post-scan hardlink residual? | A post-launch re-scan with a kill trigger, the cheapest bounded option. The owner decides. | PV-20; ADR-0053 hardlink residual (`docs/architecture/decisions/ADR-0053.md:489-492`) | `docs/research/2026-12-pv13-confinement-status-note.md:113` | Note: same as Source, section 3E. Related: ADR53-Q5 (section 2.6) |
| PV13-Q6 | Keep network egress in P23, with the AppContainer internetClient overlap recorded? | Yes. | P23; PV-20 ADR | `docs/research/2026-12-pv13-confinement-status-note.md:115` | Note: same as Source, section 3F |

### 2.12 Licence register open questions (`docs/research/2026-12-v2-licence-register.md`, section 4): 12 questions in 5 pointer rows

Register question 1 (Parakeet) is PAR-1 in section 2.7 and is not repeated here. Each row points at the register; the register's wording is not copied.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| LIC-G1 | Who rules on licences (Q0); may a GPL component run inside the Archeus process, or only out of process (Q2); does kokoro-onnx run in process, given its GPL loader (Q3); may the repo be GPL-free end to end, with an optional user-installed GPL toolkit (Q5)? | Q2: sidecar shape, GPL parts downloaded and not bundled (T-1082 section 4(c)). Q3: sidecar, an inference in T-1082:185, not verified. Q0 and Q5: none in sources. | A2 TTS shortlist (V2:312); PV-18; packaging | `docs/research/2026-12-v2-licence-register.md:163`, `:165`, `:166`, `:168` | Note: authority for Q2 to Q5 is "the owner" (T-1082 section 7). No source names who rules on Q0 |
| LIC-G2 | Which Qt binding ships: PyQt6 (GPL-3.0-only per registry) or PySide6 (LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only per registry)? (Q4) | Adopt PySide6 with an LGPL notice and a relink path. This is the researcher verdict F1 (T-1082:262), not verified. | Owner item 97; PV-16 (V2:495); A3a prerequisite (V2:179) | `docs/research/2026-12-v2-licence-register.md:167` | Note: owner item 97 is T-1082:313 and A0c:123. The PyQt6 licence text conflicts (register section 2, C8) |
| LIC-G3 | Licence labels for STT and VAD models: Silero, MIT or CC BY-NC 4.0 (Q6); Moonshine non-English models, licence and revenue term (Q8); TEN VAD, Apache with conditions or Apache only (Q9) | Q6: close against the repo's release file. Q8: read the primary licence file and confirm the revenue term. Q9: read the LICENSE file before use. | PV-1 candidates (V2:249); PV-21 "licence-clean model" (V2:500) | `docs/research/2026-12-v2-licence-register.md:169`, `:171`, `:172` | Note: the open items are Gaps 4, 5 and 6 of `docs/research/2026-12-v2-a0a-survey.md` (lines 131 to 133) |
| LIC-G4 | TTS voices: Windows natural voices, usable on what terms (Q7); XTTS-v2 weights under CPML, non-commercial or not (Q10) | Q7: read the licence files for every voice used before any bundling or download is gated (A0b:119, item 8). Q10: none in sources; the CPML text was not readable (A0b:81). | A2 TTS shortlist (V2:312); PV-18 (V2:497) | `docs/research/2026-12-v2-licence-register.md:170`, `:173` | Note: the terms conflict between A0b:14 and T-1082:179 (register C4) |
| LIC-G5 | Packaging and attribution: is the desktop shell a frozen single-file build (Q11), and is the attribution text fixed before or after the T-1082 engine benchmark (Q12)? | Q11: none in sources. If yes, the LGPL relink package and the packaging-tool licence are settled first (T-1082 section 7). Q12: none in sources. | Frozen build (T-1082:266-268); NOTICE text | `docs/research/2026-12-v2-licence-register.md:174`, `:175` | Note: both are "the owner" questions (T-1082:319-325) |

### 2.13 Licence register primary-source follow-up (`docs/research/2026-12-v2-licence-register-primary-sources.md`, section 7): 6 questions

Questions raised by the primary-source check of the register's UNKNOWN rows. Each row points at that file; its wording is not copied.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| LIC-PS-Q13 | Which Whisper weights file is in scope: original OpenAI weights, CTranslate2 conversion, or whisper.cpp ggml? | Record both cards and read the whisper.cpp ggml card before any PV-1 gate. | PV-1 gate (V2:480); register row 2 | `docs/research/2026-12-v2-licence-register-primary-sources.md:179` | Note: conflict C1 in that file (`apache-2.0` for openai/whisper-large-v3, `mit` for Systran/faster-whisper-small). Register row 2 is not changed by this row |
| LIC-PS-Q14 | Which repository is the upstream of the PyPI `espeakng-loader` package (register row 28)? | Confirm the maintainer's repository before using the MIT statement from C5 of that file. | Register row 28; kokoro-onnx in-process question (register Q3) | `docs/research/2026-12-v2-licence-register-primary-sources.md:180` | Note: conflict C5 in that file. PyPI names no licence and no repository; the MIT repository was found by name only |
| LIC-PS-Q15 | Are Moonshine non-English models in scope (register row 18)? | Keep them out of any gate until the owner has read Section 2 of the Moonshine LICENSE file, including the US$1,000,000 revenue term. | Register row 18 (none named in V2) | `docs/research/2026-12-v2-licence-register-primary-sources.md:181` | Note: primary-sources file section 1, row 18 |
| LIC-PS-Q16 | Which Microsoft document governs the Windows speech components (register rows 20, 24)? | Name the speech-specific licence page or the installed voice package to read. | PV-1 baseline (V2:257); A2 shortlist (V2:312) | `docs/research/2026-12-v2-licence-register-primary-sources.md:182` | Note: conflict C4 in that file. The terms page read there has no speech content |
| LIC-PS-Q17 | Which repository is the VoiceStudio reference (register row 45), and the Blazing endpointing project (register row 19)? | Give the URL for each; both are reference-only in V2 text. | Register rows 19 and 45 (reference only) | `docs/research/2026-12-v2-licence-register-primary-sources.md:183` | Note: primary-sources file section 1, rows 19 and 45. No repository found for row 19 |
| LIC-PS-Q18 | Does the TEN VAD additional-conditions text (register row 16, conflict C2 in that file) block use? | None in sources; the owner reads the conditions in the LICENSE file (#39) and decides. | Register row 16 (not named in V2 section 3.1) | `docs/research/2026-12-v2-licence-register-primary-sources.md:184` | Note: primary-sources file section 3, C2. `#39` is its fetch number (section 6) |

### 2.14 PV-1 benchmark gate plan (`docs/research/2026-12-pv1-benchmark-gate-plan.md`, section 6): 16 questions, 11 new rows and 5 "same as" rows

Owner questions PV1-Q1 to PV1-Q16 from section 6 of the plan. Each recommendation is copied from the plan. Where the plan gives no basis in the sources, the Note says "Basis: none in sources". Where a question is already an open row above, the row says "same as" that id and cites it; the question is not asked twice.

| ID | Question | Recommendation | Blocks | Source | Note |
|---|---|---|---|---|---|
| PV1-Q1 | A1 latency target: what is the p95 of end of speech to final text? | p95 at or under 1.0 s on the mainstream class, CPU only, measured under the thread cap. | A1 acceptance (V2:150); A1 latency target (V2:118-119, V2:292) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:175` | Note: Basis: none in sources for the number. The 350 ms silence endpoint (V2:74) is one part of the total |
| PV1-Q2 | WER and CER threshold | No absolute number until a baseline exists. Gate: a candidate is within 2 points absolute of the best candidate on clean and developer vocabulary. Italian gets its own line. | PV-1 accuracy dimension (V2:267) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:176` | Note: Basis: none in sources; A0a:135 says no number exists |
| PV1-Q3 | Peak RAM ceiling | At or under 2 GB peak on the low-end class (8 GB). | PV-1 resources dimension (V2:268); low-end class (V2:278) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:177` | Note: Class from V2:278. The 2 GB figure: none in sources. The 4 GB free-RAM stop rule is the user's rule |
| PV1-Q4 | Cold start, installed size, VAD rates | Report only, no threshold, until a first sample shows the spread. | PV-1 resources (V2:268) and VAD quality (V2:273) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:178` | Note: Basis: none in sources |
| PV1-Q5 | Hardware matrix: is a partial matrix a pass? | Pass on the classes supplied, the rest marked "not measured" and the gate marked partial. | PV-1 gate acceptance (V2:480) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:179` | Note: V2:480 says "every ... hardware matrix", so a strict reading fails until all six classes are supplied. The owner chooses |
| PV1-Q6 | Metric list: RTFx on 5 s, 30 s and 5 min clips | Add them to V2 §3.1, or drop them from EXT:672. | V2 §3.1 dimensions (V2:266-275) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:180` | Note: EXT:672 lists them; V2:266-275 does not |
| PV1-Q7 | Which machines are the test machines? | Owner PC as the mainstream class if its specs match V2:279; others marked not measured. | PV-1 hardware matrix (V2:277-283) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:181` | Note: No document names a machine (plan section 3, hardware row) |
| PV1-Q8 | Candidate set: Moonshine English, TEN VAD, Vosk | Keep out until the owner adds them. | PV-1 candidate set (V2:249-257) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:182` | Note: Not in V2:249-257; register rows 6, 16 and 17. Related open rows: LIC-PS-Q15 (Moonshine non-English), LIC-PS-Q18 (TEN VAD) |
| PV1-Q9 | Windows built-in speech recognition as baseline | Out. | PV-1 conditional baseline (V2:257) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:183` | Note: Register row 20 UNKNOWN; V2:257 makes it conditional. Related row: LIC-PS-Q16 |
| PV1-Q10 | Parakeet: may an internal result count toward any gate? | Same as PAR-1. Plan recommendation: No. Keep the default in PARA:62. | As PAR-1 | `docs/research/2026-12-pv1-benchmark-gate-plan.md:184` | Note: same as PAR-1 (section 2.7), cites `docs/research/2026-12-parakeet-licence-check.md:43-46`, `:62`. Plan basis: PARA:62; V2:78 |
| PV1-Q11 | Silero licence: which statement counts? | Same as LIC-G3 (Silero part, register Q6). Plan recommendation: Read the LICENSE at the release tag before any Silero number counts for the gate. | As LIC-G3 | `docs/research/2026-12-pv1-benchmark-gate-plan.md:185` | Note: same as LIC-G3 (section 2.12), cites `docs/research/2026-12-v2-licence-register.md:171`. Plan basis: A0a:85; A0a:132; REG Q6 |
| PV1-Q12 | Whisper weights file | Same as LIC-PS-Q13. Plan recommendation: Record the openai and Systran cards and read the whisper.cpp ggml card before the gate. | As LIC-PS-Q13 | `docs/research/2026-12-pv1-benchmark-gate-plan.md:186` | Note: same as LIC-PS-Q13 (section 2.13), cites `docs/research/2026-12-v2-licence-register-primary-sources.md:179`. Plan basis: PRIM C1 (PRIM:77-80) and PRIM Q13 (PRIM:179) |
| PV1-Q13 | Blazing source URL | Same as LIC-PS-Q17. Plan recommendation: Owner names it. Until then its values are settings only, with no code. | As LIC-PS-Q17 | `docs/research/2026-12-pv1-benchmark-gate-plan.md:187` | Note: same as LIC-PS-Q17 (section 2.13), cites `docs/research/2026-12-v2-licence-register-primary-sources.md:183`. Plan basis: register row 19; PRIM Q17 |
| PV1-Q14 | Who rules on licences? | Same as LIC-G1 (Q0). Plan recommendation: Owner names the person; the plan assumes the owner. | As LIC-G1 | `docs/research/2026-12-pv1-benchmark-gate-plan.md:188` | Note: same as LIC-G1 (section 2.12), cites `docs/research/2026-12-v2-licence-register.md:165`. Plan basis: none named in any source (REG Q0; PARA:62 says "a person with authority") |
| PV1-Q15 | Who records the audio, and where is it kept? | Owner records or consents each speaker; stored outside the repo. | PV-1 recorded set (V2:267); reference transcripts (plan section 4) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:189` | Note: Basis: the privacy rule in plan section 4 |
| PV1-Q16 | Thread cap, and whether one uncapped check is allowed | Capped runs only; one uncapped latency check only when the owner allows it on an idle machine. | PV-1 latency dimension (V2:266) and run protocol (plan section 5) | `docs/research/2026-12-pv1-benchmark-gate-plan.md:190` | Note: Basis: the user's heavy-process rule (plan section 5) |

## 3. Sources read

Read in full in this worktree: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (in part, by the cited lines), `docs/research/2026-12-v2-doc-audit-r60.md`, `docs/research/2026-12-v2-doc-audit-r61.md`, `docs/research/2026-12-pv28-task-fields-design-note.md`, `docs/research/2026-12-pv23-state-vocabulary-design-note.md`, `docs/research/2026-12-pv27-resource-gate-adr-draft.md`, `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, `docs/research/2026-12-parakeet-licence-check.md`, `docs/research/2026-12-v2-seam-audit.md`, `docs/research/2026-12-xr2-browser-boundary-design-note.md`, `docs/research/2026-12-xr6-desktop-capability-design-note.md`, `docs/research/2026-12-xr7-message-modality-design-note.md`, `docs/research/2026-12-xr8-design-note.md`, `docs/research/2026-12-xr9-telemetry-gate-design-note.md`, `docs/research/2026-12-v2-missing-seams-design-note.md`, `docs/research/2026-12-pv20-probe-p6-plan.md`. `docs/research/2026-12-pv13-confinement-status-note.md`, `docs/research/2026-12-v2-licence-register.md` (section 4), `docs/research/2026-12-v2-licence-register-primary-sources.md` (section 7). `docs/research/2026-12-pv1-benchmark-gate-plan.md` (read in full; section 2.14 cites its section 6).

Checked for the answered-or-conflicting status: `docs/architecture/decisions/ADR-0021.md`, `ADR-0037.md`, `ADR-0050.md`, `ADR-0051.md`, `ADR-0053.md`, `ADR-0052.md`, `docs/architecture/pv20-execution-isolation-design.md`.

Not present, so not used: the audit's Q1 to Q4 (the file has D1 to D3 only); the `pv2`, `pv3` and `pv5` research notes (the PV-2 and PV-3 notes); section 13 of the V2 document; `docs/research/2026-12-pv28-mission-cards-design-note.md` (cited by the missing-seams note as a section 13 source).

## 4. Contradictions and answered items

Contradictions. Status says whether the note or the index fixed it.

- **C1. Transport.** The seam audit (SEAM-Q2, `docs/research/2026-12-v2-seam-audit.md:91`) recommends the MXC loopback listener. The 2026-12-02 ruling (`.collab/runs/owner-answers-r52.md:413`, quoted in `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`) says named pipe with no loopback exemption. The seam audit was written after the ruling. The missing-seams note (`docs/research/2026-12-v2-missing-seams-design-note.md` §4, S20) also says the audit's replacement text must not be applied before the owner confirms. This index follows the ruling. Status: open until the owner confirms.
- **C2. Parakeet.** The licence note says benchmark runs can proceed (`docs/research/2026-12-parakeet-licence-check.md:56`, `:62`). V2 doc row 13 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:78`) says the conflict blocks the Parakeet PV-1 benchmark run. Status: fixed in fyq561. V2 doc row 13 and the licence note both say a local ship-nothing benchmark may run; gates and shipping wait for the licence.
- **C3. Stop reasons.** PV-28 Q5 and its section 4 keep `STOP_REASONS` unchanged (`docs/research/2026-12-pv28-task-fields-design-note.md:76`, `:142`). PV-27 Decision 5 adds `resource` to `STOP_REASONS` (`docs/research/2026-12-pv27-resource-gate-adr-draft.md:51`, `:78`). Status: fixed in fyq561. PV-23 section 3 has a conditional `resource` note (if PV-27 is accepted), not a decided row. Still open: whether PV-27 is accepted.
- **C4. P6 timing.** SEAM-Q7 says P6 runs after the native listener run (`docs/research/2026-12-v2-seam-audit.md:96`). ADR53-Q3 says P6 runs before card B is finished (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:106`). The P6 plan (§3, §6) agrees with ADR53-Q3. Status: resolved in this index. Use ADR53-Q3.
- **C5. R3 wording.** Seam SEAM-Q3 calls R3-B "approved" (`docs/architecture/pv20-execution-isolation-design.md:921`) and R3 "conditional" (`docs/architecture/decisions/ADR-0053.md:439`). They are consistent only if read as target versus condition. The P6 plan (§6) says the conflict stays open until the doc owners reconcile. Status: open. The ANSWERED label on SEAM-Q3 is therefore not final.
- **C6. Base revision field name.** The V2 row at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:764` says `Task.issued_base_revision`. The PV-28 note (§3) and the missing-seams note (S14, §1) say `base_revision`, to match `Verification.base_revision`. Status: open. The S14 note recommends `base_revision`; the V2 row needs the same name once the owner accepts it.
- **C7. Verify field name.** The V2 row at `ARCHEUS_V2_ASSISTANT_LAYER.md:766` says `verify_command` (singular). The PV-28 note says `verify_commands` (a list). Status: open. The S16 note uses the list, per the PV-28 note.
- **C8. PV-20 identity.** ADR-0051 §5 (`docs/architecture/decisions/ADR-0051.md:75-76`) says PV-20 is "considered for V2-A4". ADR-0053 A4 (`ADR-0053.md:221-222`) says every production-dispatched execution, whatever its harness, runs under the PV-20 identity. The XR-2 note (§4 item 1) and XR-6 note (§4 item 1) both say the two texts disagree. This makes AUD-D1 contested (row PV20-ID). Status: open.
- **C9. XR-7 migration.** The register says "one small migration" (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:401`). The XR-7 note (§2, §5) finds no migration is needed while the field sits in the message body. Status: open. The note asks for the register's wording to change.
- **C10. XR-9 and A2.** The register and this index list XR-9 as blocking V2-A2. The A2 acceptance text (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:155-176`) has no telemetry line (XR-9 note §4 and §6). Status: open. Either the A2 text gets a telemetry line or the link is dropped from the phase table.
- **C11. Undefined references.** XR-8 cites F-41, F-47 and F-48 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:555`). No document in this worktree defines them (XR-8 note §6). Status: open.
- **C12. Naming of the cancel call.** ADR-0037 says "cancel" for the harness contract (`docs/architecture/decisions/ADR-0037.md:33`); the code names it `stop` (`archeus/harnesses/base.py:291`). Status: open, naming only.

Already answered (do not ask again):

- **ADR-0051 header "post-V1".** The title and header still say post-V1. The ADR's own status line (2026-10-07, amended 2026-11-01) and its body (lines 169 to 174) say PV-20 is a V1.x remediation. The header is stale; no owner question is needed.
- **AUD-D1, PV-20 before A4.** ADR-0051 §5 (`docs/architecture/decisions/ADR-0051.md:75-76`) says "considered for V2-A4". This is answered as text only; the ADR-0053 A4 conflict is open (C8, row PV20-ID). Not answered for XR-2 or XR-6 builds.
- **SEAM-Q3, R3.** ADR-0053 §R3 (`docs/architecture/decisions/ADR-0053.md:439`). Not final until C5 is reconciled.
- **XR-1, XR-10 to XR-14.** Decided in ADR-0049, ADR-0050, ADR-0051, ADR-0052 and ADR-0037 "Amended".
- **Doc audit G1 to G9 and X1.** Already applied in this worktree's V2 document (see section 2.2).
- **Owner ruling on the Windows boundary.** It answers ADR53-Q1 and ADR53-Q2 in substance, but ADR-0053 has not been amended yet. Listed as a question for confirmation, not as answered.

## 5. Not done

- No source document was edited. Only this index changed.
- No code, test or network call was made.
- No question was invented. Rows were added only for questions a note states with a recommendation or an explicit owner question. Where a source had no question, the row says so.
- S20 and S21 are not separate rows. They are the same questions as SEAM-Q2 and SEAM-Q3, and are cited in those rows' Note cells.
