# V2 row status audit (r64)

Status: DRAFT. Card pv20-fyq647. Docs only: one audit note, no edit to `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` and no other document changed. No code, test or build run. Suggestions are wording only; the owner decides.

Base: branch `pv20-int36` at `dc810369` (read only). Every cite below was re-read on that base. Repo-relative paths only.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n (section numbers where the row sits in a table). `reg:n` = `docs/research/2026-12-v2-licence-register.md`. `prim:n` = `docs/research/2026-12-v2-licence-register-primary-sources.md`. `gate:n` = `docs/architecture/p20-design-gate.md`. `plan:n` = `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md`. `addendum` = `docs/research/2026-12-pv28-code-evidence-addendum.md`. `r63` = `docs/research/2026-12-v2-notes-consistency-r63.md`.

## 1. Verdict rules

- **READY**: the status is correct and the row's own work can start. No open owner question and no open prerequisite row.
- **BLOCKED-DECISION (owner)**: an open owner decision sits on the row's own chain. It is either an owner-index id, or a decision the V2 text itself says the owner must make and which has no index row (flagged "index gap").
- **BLOCKED-PREREQ**: the only blocker is another row, a missing deliverable or a scheduling fact, with no owner decision of its own.
- **STALE-STATUS**: the status text says something the repo no longer supports. The verdict cell also gives the blocker class the row really has. The count uses the STALE verdict.

Where the status cell is correct, the suggested wording is "no change".

## 2. Row table

Prerequisites are shown as written in V2 column 6. "Flag" marks a mismatch with another document.

| ID | Title | Status as written (V2 line) | Prerequisites as written | What blocks it in fact | Note or draft on file | Verdict | Suggested status wording |
|---|---|---|---|---|---|---|---|
| PV-1 | Windows STT/VAD benchmark | survey in progress (V2:480) | — | Owner: LIC-PS-Q13, Whisper weights (index:194; reg:44 row 2 "PV-1 gate"; prim:77 C1). PAR-1 for Parakeet only (reg:112 C1; index:129). Silero: CON-C05 and LIC-G3 (index:232, :184; reg:55). Gate: PV1-Q1, PV1-Q5, PV1-Q7 (index:207, :211, :213) | `2026-12-v2-a0a-survey.md`, `2026-12-pv1-benchmark-gate-plan.md`, `2026-12-parakeet-licence-check.md` | BLOCKED-DECISION | no change Correction 2026-12-07 (fyq1066): row 2 is register:48 (not reg:44) and its status is CONFLICT (not UNKNOWN). Silero is register row 13 at register:59 with status CLEAR (MIT, tag v6.0, card fyq1033), so 'reg:55' and CONFLICT are stale. Register C1 is now at register:141 (not reg:112). |
| PV-2 | Voice capture, VAD, STT path | blocked-decision (V2:481) | PV-1, XR-4, XR-9, A0c if XR-4 = B | V2-XR4 (index:37), V2-XR9 (index:42), PAR-1 (engine choice). PV-1 report not written | none (index §2.9) | BLOCKED-DECISION | no change |
| PV-3 | `Message.modality` and provenance | blocked-decision (V2:482) | XR-7 | V2-XR7 (index:40). Option (a) is a V1 nullable column (V2:400); the recommendation is (b). The XR-7 note finds no migration needed (index §4 C9) | `2026-12-xr7-message-modality-design-note.md` | BLOCKED-DECISION | no change |
| PV-4 | Spoken output, sentence chunking | parked (V2:483) | PV-18, XR-8, XR-9 | V2-XR8 (index:41), V2-XR9 (index:42), PV-18 (see PV-18) | `2026-12-xr8-design-note.md` | BLOCKED-DECISION | no change |
| PV-5 | Tray and push-to-talk hotkey | parked (V2:484) | PV-16; A1 for the hotkey | Tray: needs A0c reported (V2:179-180). A0c is blocked by LIC-G2 through PV-16 (see PV-16). Shared gate V2:112 (XR-9) applies to every production phase, see §4 item 9 | `2026-12-v2-a0c-survey.md` (A0c input) | BLOCKED-PREREQ | no change |
| PV-6 | Desktop-control capability | blocked-decision (V2:485) | XR-6, XR-9, PV-20, ADR-0037 | V2-XR6 (index:39), V2-XR9, PV20-ID (index:156), V2-ADR37 (index:43). Desktop capability ADR not drafted | `2026-12-xr6-desktop-capability-design-note.md` | BLOCKED-DECISION | no change |
| PV-7 | Browser capability | blocked-decision (V2:486) | XR-2, XR-9, ADR-0037; PV-20 considered | V2-XR2 (index:35), V2-XR9, V2-ADR37, PV20-ID. PV-7 ADR draft not accepted (index §2.19) | `2026-12-pv7-browser-capability-adr-draft.md`, `2026-12-xr2-browser-boundary-design-note.md` | BLOCKED-DECISION | no change |
| PV-8 | Skill trust, CI scanning, review metadata | owned (O5) (V2:487) | XR-3 | V2-XR3 (index:36). V2:361 says XR-3 OPEN. The word "owned" hides the open question but states no false fact. Scheduling of O5 not found | none | BLOCKED-DECISION | no change (optional: "owned (O5); blocked-decision: XR-3") |
| PV-9 | Measure context truncation | parked (deferrable indefinitely) (V2:488) | P21 data, XR-5 | P21 slices are in the git log. No truncation measurement report under `docs/research/` (checked). V2-XR5 (index:38): safe to stay open | none | BLOCKED-PREREQ | no change |
| PV-10 | ADR-0049 rule: spawn flags, opt-in, inventory, deny | slice E closeout committed (a7346230); PV-19 run partly failing (O4, O5 open) (V2:489) | ADR-0049 (DECIDED) | Build not blocked. The status is stale: O4 and O5 are approved and built, commit 6a09480 (`gate:1291-1293`); slice E is closed and PV-19's real-CLI cases pass (`gate:8-9`). The observed run is NOT RUN, gated by ADR-0021 (`gate:12`). Blocker class of the open part: BLOCKED-DECISION (V2-ADR21) | ADR-0049 (DECIDED); `p20-design-gate.md` | STALE-STATUS (blocker: BLOCKED-DECISION, V2-ADR21) | "slice E closed 2026-10-07 (a7346230; O4 and O5 approved and built, 6a09480, gate §12 items 68-74); PV-19 real-CLI cases pass; observed run not run (V2-ADR21)" |
| PV-11 | Interrupting a streamed reply | parked (cross-ref PV-4) (V2:490) | XR-8; PV-4 | V2-XR8 (index:41); PV-4 | `2026-12-xr8-design-note.md` | BLOCKED-DECISION | no change |
| PV-12 | Own-call retry rule for streams | parked (deferrable indefinitely) (V2:491) | own calls streaming | Not found: no stream code in `archeus/core/calls.py` or `archeus/harnesses/calls.py` (grep, no hits) | none | BLOCKED-PREREQ | no change |
| PV-13 | Windows OS-sandbox mechanisms study | delivered 2026-10-07 (pv13 study) (V2:492) | — | None. Study present: `docs/architecture/pv13-windows-os-confinement-study.md` | `2026-12-pv13-confinement-status-note.md` (its questions are for PV-20) | READY | no change |
| PV-14 | Telemetry-off per adopted component | blocked-decision (V2:493) | XR-9 | V2-XR9 (index:42) | `2026-12-xr9-telemetry-gate-design-note.md` | BLOCKED-DECISION | no change |
| PV-15 | Spoken Attention items | parked (V2:494) | PV-4 | PV-4 (V2-XR8, PV-18) | none | BLOCKED-PREREQ | no change |
| PV-16 | Desktop shell probe (A0c) | ready-to-research (V2:495) | — | LIC-G2, Qt binding licence, owner item 97 (index:183; reg:87 row 35, conflict). Owner item text: `T-1082:313` (keep PyQt6 or swap to PySide6). A0c survey §5 (`2026-12-v2-a0c-survey.md:123`) and §8 (`:149`): owner settles first. Probes Q1-Q5 need a scratch build after that | `2026-12-v2-a0c-survey.md` (no ADR) | STALE-STATUS (blocker: BLOCKED-DECISION, LIC-G2). Flag: prerequisite "—" against `addendum:249-253` | "blocked-decision: LIC-G2 (Qt binding licence, owner item 97); probes Q1-Q5 need a scratch build after it" Correction 2026-12-07 (fyq1066): row 35 (PyQt6) is at register:91 and its status is CLEAR (settled 2026-12-06, PRIM §9 #50), not conflict. |
| PV-17 | Archeus MCP server tool design | parked (V2:496) | Q13 (plan §33) | Plan Q13 is DEFERRED, owner "engineering", after V1 (`plan:1617`). Not an owner-user decision; no index row. V2:89: "no MCP surface before V1 closes"; ADR when scheduled | none; ADR when scheduled | BLOCKED-PREREQ | no change |
| PV-18 | Windows TTS survey (A0b) | ready-to-research (V2:497) | — | LIC-G1 (index:182: Piper, Kokoro sidecar; reg:72-75 rows 25-28). LIC-G4 (index:185: Windows voice terms, reg:71; XTTS weights, reg:81). A0b survey "What blocks a choice" (`2026-12-v2-a0b-tts-survey.md:103`). Flag: prerequisite "—" against `addendum:249-253` | `2026-12-v2-a0b-tts-survey.md` (survey written) | STALE-STATUS (blocker: BLOCKED-DECISION, LIC-G1 and LIC-G4) | "survey written (2026-12-v2-a0b-tts-survey.md); blocked-decision: LIC-G1, LIC-G4 for the shortlist" Correction 2026-12-07 (fyq1066): rows 25 to 28 are at register:76 to :79 (not :72 to :75). |
| PV-19 | Observe one real execution per ADR-0049 | blocked (ADR-0021) (V2:498) | ADR-0021 answered for one harness | V2-ADR21 (index:44). R61-09 (index:160): do earlier runs count. Real-CLI cases pass (`gate:9`); observed run through Core NOT RUN (`gate:12`) | `docs/architecture/decisions/ADR-0021.md` (status OPEN) | BLOCKED-DECISION | no change (V2:489 contradicts this; see §4) |
| PV-20 | Archeus-owned OS-level sandbox | decided (ADR-0053 ...) (V2:499) | PV-13 | PV20-ID (index:156), CON-C01 (index:230), ADR53-Q1 (index:115). The 2026-12-02 backend ruling is quoted in `2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11` (native AppContainer, named-pipe broker). ADR-0053 is not amended: `ADR-0053.md:3` still names MXC. Index:16 says the same | `2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, `2026-12-pv20-probe-p6-plan.md`, `pv20-execution-isolation-design.md`, `pv20-threat-model.md`, `2026-12-pv13-confinement-status-note.md` | STALE-STATUS (blocker: BLOCKED-DECISION, PV20-ID and ADR53-Q1) | "blocked-decision: PV20-ID and ADR53-Q1 (native AppContainer ruling not yet in ADR-0053); parts built, not admitted (ADR-0051 amendment 2026-11-01)" |
| PV-21 | Wake-word activation | parked (V2:500) | PV-1 candidates; ADR-0050 §2 amendment; V2-A1 | ADR-0050 §2 amendment (XR-10, V2:426; V2:500 "ADR first: yes"). No index row: index gap. Licences: openWakeWord models CC BY-NC-SA (reg:64), Porcupine key (reg:65) | none | BLOCKED-DECISION (index gap: the amendment has no index row) | no change Correction 2026-12-07 (fyq1066): rows 22 and 23 are at register:68 and :69 (not reg:64, :65). |
| PV-22 | Claude Code tool removal (ADR-0052) | decided; waiting for P20 (V2:501) | P19.5 finished; ADR-0052; ADR-0021 for the observed run | Not waiting: P19.5 exited 2026-10-05 (`plan:1125`). Slice F built and closed: commit 17a4d100; `gate:9`, `gate:1715`. Open for acceptance only: observed run (V2-ADR21, index:44); opted-in MCP case (CON-C02, index:231) | ADR-0052 (DECIDED) | STALE-STATUS (blocker: BLOCKED-DECISION, V2-ADR21 and CON-C02) | Adopt R61-06 (index:159), plus CON-C02: "slice F built (17a4d100); acceptance pending: ADR-0021 observed run and CON-C02 (opted-in MCP case)" |
| PV-23 | Task-state vocabulary | ready-to-research (V2:502) | none | Design note and ADR draft exist. Owner: PV23-Q1 to Q10 and PV23-N1 to N6 open (index §2.4). R63-01 open (conditional `resource` row) | `2026-12-pv23-state-vocabulary-design-note.md`, `2026-12-pv23-state-vocabulary-adr-draft.md` | STALE-STATUS (blocker: BLOCKED-DECISION, PV23-Q1 to Q10) | "design note and ADR draft written (2026-12-pv23-state-vocabulary-design-note.md, 2026-12-pv23-state-vocabulary-adr-draft.md); owner PV23-Q1 to Q10 and PV23-N1 to N6 open" |
| PV-24 | Claim-by-lock work board | parked (V2:503) | PV-23 | PLACE-1 (index:316); PV24-Q7 and PV24-Q9 (index §2.16); PV-23 display rules not decided. R63-03, R63-04. Flag: prerequisite lists PV-23 only, against R63-10 (`r63`:44; PV-28 digest filter and order not stated) | `2026-12-pv24-claim-lock-board-design-note.md`, `2026-12-pv24-pv26-placement-note.md` | BLOCKED-DECISION | no change for status (prerequisite cell should add "PV-28 digest filter for trigger B", R63-10) |
| PV-25 | Reports as data | parked (V2:504) | none | PLACE-1; PV25-Q1 to Q6 (index §2.17) | `2026-12-pv25-reports-as-data-design-note.md` | BLOCKED-DECISION | no change |
| PV-26 | Evaluator rubric | parked (V2:505) | PV-25 | PV26-Q1 to Q8 (index §2.18); R63-05 (open, owner choice); PV-25 not built | `2026-12-pv26-evaluator-rubric-design-note.md` | BLOCKED-DECISION | no change |
| PV-27 | Harness resource gate | parked (V2:506) | PV-10 (ADR-0049 hook rule) | PV27-Q1 to Q10 (index §2.5); R63-01 and R63-02 open. Flag: prerequisite names the ADR-0049 hook rule, against R61-04 (index:158: Core spawn gate and ADR-0054 record). Not applied | `2026-12-pv27-resource-gate-adr-draft.md` (not accepted; ADR-0054 not in `decisions/`, which ends at ADR-0053) | BLOCKED-DECISION | no change for status (prerequisite cell per R61-04) |
| PV-28 | Mission cards | ready-to-research (V2:507) | PV-23 | Design note and code addendum exist. Owner: PV28-Q1 to Q12 open (index §2.3, §2.21). R63-07 and R63-10 open. PV-23 open | `2026-12-pv28-task-fields-design-note.md`, `2026-12-pv28-code-evidence-addendum.md` | STALE-STATUS (blocker: BLOCKED-DECISION, PV28-Q1 to Q12) | "design note and code addendum written (2026-12-pv28-task-fields-design-note.md, 2026-12-pv28-code-evidence-addendum.md); owner PV28-Q1 to Q12 open; field work after PV-23" |

### Counts

| Verdict | Count | Rows |
|---|---|---|
| READY | 1 | PV-13 |
| BLOCKED-DECISION | 15 | PV-1, 2, 3, 4, 6, 7, 8, 11, 14, 19, 21, 24, 25, 26, 27 |
| BLOCKED-PREREQ | 5 | PV-5, 9, 12, 15, 17 |
| STALE-STATUS | 7 | PV-10, 16, 18, 20, 22, 23, 28 |
| Total | 28 | |

## 3. Summary

### 3.1 Shortest critical path

Three routes, with the gates each one carries. No production row is fully ready today.

**Route A, first V2 production row (tray, V2-A3a, PV-5).** Gates the owner must answer, and the gates that apply by the V2 text:

1. **LIC-G2** (index:183): which Qt binding ships. This gates the A0c report, PV-16 (V2:495; research, allowed before P26 by V2:98-100).
2. **V2-XR9** (index:42): telemetry-off gate. The index and V2:421 list only A1, A2, A4 and A5, but the shared gate at V2:112 applies "every production phase" including A3a. Owner to confirm which reading holds. If it does apply, the tray waits for this answer too.
3. **P26** (V2:114: "every production phase starts after P26"). P26 is the V1 release gate (`plan:1434`). It is not a question but it is a hard sequencing gate for any V2 production start. Its status was not recorded in the V2 doc and was not checked beyond the definition.
4. The user's explicit go-ahead (V2:104-105) and, for the tray, a threat-model entry. Not found: `pv20-threat-model.md` and ADR-0051 §3 have no tray or hotkey entry (grep: no hits; the listed future surfaces are microphone and screen capture, `pv20-threat-model.md:234`, `ADR-0051.md:61`).

Route A question ids: **LIC-G2**, plus **V2-XR9** if V2:112 applies to A3a. Fewest possible: 1 (LIC-G2) if the owner reads V2:421 as the full list.

**Route B, one question but not V2 production.** V2-XR7 (index:40) alone: PV-3 with option (a), a V1 nullable column (V2:400). This is one id, but it is not the recommended option (b), and under option (b) PV-3 waits for A1, which needs V2-XR4 and V2-XR9 and P26.

**Route C, V1 close-out, not new build.** V2-ADR21 (index:44) alone closes the PV-19 observed run and the PV-22 observed-run acceptance. CON-C02 (index:231) is also needed for the opted-in MCP acceptance case. Slice F and slice E are already built (17a4d100, 6a09480).

Other one-id options not on the V2 production path: V2-XR3 alone for PV-8 (V1.x-O5; scheduling not found).

### 3.2 Rows whose status text contradicts another document (re-read)

1. **PV-10**, V2:489 ("PV-19 run partly failing (O4, O5 open)") against `gate:8-9` ("O4 and O5 were approved and built") and `gate:1291-1293` (decisions dated 2026-10-07, implementation 6a09480).
2. **PV-19 against PV-10 inside the V2 doc:** V2:498 ("blocked (ADR-0021)") against V2:489 ("run partly failing"). The gate supports V2:498 for the observed run (`gate:12`).
3. **PV-16**, V2:495 ("ready-to-research") against `addendum:249-253` (blocked by owner item 97) and `2026-12-v2-a0c-survey.md:123`, `:149`.
4. **PV-18**, V2:497 ("ready-to-research") against `addendum:249-253` (blocked by LIC-G1 and LIC-G4) and `2026-12-v2-a0b-tts-survey.md:103-109`.
5. **PV-20**, V2:499 ("decided (ADR-0053 ...)") against `2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11` (the ruling: native AppContainer, named-pipe broker) and `ADR-0053.md:3` (MXC selected, amended 2026-10-29). The two V2 and ADR-0053 texts agree that the record is "decided"; the staleness is that the build direction moved and ADR-0053 was not amended (index:16). PV-20 is also "considered for V2-A4" in `ADR-0051.md:75-76`, against `ADR-0053.md:221-222` (PV20-ID, index:156).
6. **PV-22**, V2:501 ("decided; waiting for P20") against commit 17a4d100 (slice F, PV-22) and `gate:1715` ("slice F is closed"). P19.5 exited at `plan:1125`.
7. **PV-23**, V2:502 ("ready-to-research") against the design note and ADR draft present on base. Stale, not a direct contradiction.
8. **PV-28**, V2:507 ("ready-to-research") against the design note and code addendum present on base. Stale, not a direct contradiction.
9. **Shared gate, not a status cell:** V2:112 (XR-9 gate "every production phase") against V2:421 and index:42 (XR-9 blocks A1, A2, A4, A5). The phase list omits A3a.

Near miss, no change proposed: **PV-8**, V2:487 ("owned (O5)") does not show that XR-3 is open (V2:361).

Prerequisites-column flags (not status cells): PV-16 and PV-18 ("—" against `addendum:249-253`); PV-24 (PV-23 only, against R63-10); PV-27 (ADR-0049 hook rule, against R61-04 at index:158). ADR-first column flags: PV-23 and PV-24 "no" against the ADR drafts and PV24-N1 (R63-20, index §2.16).

### 3.3 R63 blockers referenced, not fixed

R63-01 (PV-23 and PV-27, conditional `resource` row), R63-02 (PV-27, verification hold has no field), R63-05 (PV-26, invalid answer or `changes_requested`). Each is cited in the row table.

### 3.4 Not found on base

- Truncation measurement report for PV-9 under `docs/research/`.
- Own-call streaming code for PV-12.
- An index row for plan Q13 (PV-17): not needed, Q13 is engineering-owned and deferred.
- An index row for the ADR-0050 §2 amendment (PV-21).
- ADR-0054 (named by the PV-7, PV-23 and PV-27 drafts; `docs/architecture/decisions/` ends at ADR-0053).
- A tray or hotkey threat-model entry (PV-5; see §3.1).
- The 2026-12-02 owner ruling file `.collab/runs/owner-answers-r52.md`. Cited by the index, not tracked on base. The ruling itself is quoted in `2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`, which is tracked and was re-read.

## 4. Denials and limits

- No tool call was denied.
- No push, no stash, no process killed, no network access, no heavy run.
- Licence rows were read from the register and the primary-sources file as written. No licence source was re-fetched. T-1082:313 was read on base.
- Verdicts follow §1. A reader who counts STALE rows by blocker class gets the figures in the verdict cells.
