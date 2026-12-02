# V2 owner decisions index

Status: INDEX for the owner. Rows marked ANSWERED record the owner's answers of 2026-12-02; PARKED rows wait until V1.x. Every other row is not decided. It lists every numbered owner question in the V2 design notes, the recommendation each note gives, the later phases each one holds up, and where the notes disagree with each other. It adds no design. Every row is read from the question text in its note (section cited in the Note column).

Code citations last checked at pv20-int35 = `21d791fc`; docs head `dc5cda88` (2026-12-02). The verdict section states its own SHA (`b60f2b8b`, pv20-int35). Earlier base label: `origin/archeus-v1-rearchitecture` at `a2c20ee3`. Phase names and gates come from `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (the phase table in §2, backlog rows in §5, dependency graph in §10, pending decisions in §12).

How to read the table:

- **Group**: `DECIDE FIRST` = the answer holds up the most phases (see the ranking below). `CHEAP` = a yes/no or a default the note already sets; the owner can accept it in one line. `WAIT` = the question is needed only for a V1.x item or a later phase; no action now.
- **Blocks**: the phase or item that the note says cannot start until the question is answered. Phase names follow the layer doc.
- **Rec.**: the recommendation written in the note. `none stated` means the note asks the question without a recommendation.

Counts: 129 numbered questions across 15 items (PV-2 14, PV-3 8, PV-4 11, PV-5 13, PV-12 7, PV-13 6, PV-14 7, PV-16 9, PV-21 9, PV-25 7, PV-26 9, PV-27 8, PV-28 10, ADR amendment §1.6 5, ADR amendment §2.7 6). PV-2 also reuses three register items (XR-4, XR-7, XR-9); they are listed as rows marked `register` and are not counted in the 120.

Answered 2026-12-02: 110 of the 129 numbered rows. Round 1 (13): PV-3 O1, O2, O3; PV-4 Q-A2-1, Q-A2-5; ADR amend. §1.6 Q5; PV-5 Q11; PV-14 Q1, Q5; PV-16 Q1, Q2, Q4, Q9. Round 2 (48): PV-2 Q-A1-1 to Q-A1-4 and Q-A1-7 to Q-A1-14; PV-3 O4 to O8; PV-5 Q1 to Q10, Q12, Q13; PV-14 Q2, Q3, Q4, Q6, Q7; PV-16 Q3, Q5 to Q8; PV-28 Q4, Q5, Q7, Q9; ADR amend. §1.6 Q1 to Q4; ADR amend. §2.7 Q6. Round 3 (49): PV-4 Q-A2-2 to Q-A2-4 and Q-A2-6 to Q-A2-11; PV-12 Q1 to Q7; PV-13 Q5; PV-21 Q1 to Q4 and Q6 to Q9; PV-25 Q1 to Q7; PV-26 Q1 to Q9; PV-27 Q1 to Q8. PARKED until V1.x, not answered: 6 (PV-28 Q1, Q2, Q3, Q6, Q8, Q10). Still open: 13 numbered rows: PV-2 Q-A1-5 and Q-A1-6 (until the A0a report); PV-13 Q1 to Q4 and Q6 (Q-MXC-1; the owner list keeps Q1 to Q3 open although the study header says settled by ruling, to be reconciled); PV-21 Q5 (detector licence); ADR amend. §2.7 Q1 to Q5 (after probe P6). Outside the numbered set: 22 rows, 21 ANSWERED, 1 OPEN (OPEN-PV5-STARTCORE, no decision). 3 register rows (XR-4, XR-7, XR-9; the tray part of XR-9 is answered). 1 reconciliation row (Q-MXC-1, deferred). The ADR amend. §1.6 Q1 row is answered and counted (C12 closed by the O3 and O8 answers).

## Decide first (blocks the most)

Ranked by how many phases each answer holds up. XR-4 and XR-9 gate the most.

1. **XR-9 telemetry gate form** (PV-14 Q1, Q5). Holds up every component adoption: V2-A1, A2, A4, A5, and V2-A3a through the shared gate (layer doc §2 "Every production phase also carries the shared gates", line 111, lists "telemetry off and verified (XR-9's answer, once decided)", line 114; V2-A3a is a production phase, line 187). The XR-9 phase line (layer doc §4) lists A1, A2, A4, A5 only. Owner confirms whether the tray toolkit (PV-5 §3, pystray) is a component adoption. Note recommends a uniform gate and Archeus-launched sessions as a component.
2. **XR-4 speech placement and raw-audio retention** (PV-2 register, PV-4 Q-A2-5). Holds up V2-A1 and, through the sidecar, V2-A2 and V2-A3b. V2-A3a only for the push-to-talk hotkey, which needs A1 (layer doc V2-A3a, line 191); the tray needs A0c only (line 190). The two notes use the word "Option A" for different designs; see Conflicts C1.
3. **PV-20 Windows boundary** (ADR amendment §2.7 Q1-Q4, PV-13 §6 Q4-Q5). Holds up V2-A4, V2-A5 and PV-6, PV-7. [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: the 2026-12-02 ruling in §2.2 is the base. MXC model: ADR-0053 at 21d791fc is the base and this item changes; the open points are the pipe DACL, mailbox transport and the CLI transport fallback.
4. **XR-8 interruption scope** (PV-4 Q-A2-1, Q-A2-8; amendment §1.6 Q5). Holds up V2-A2 and PV-11 (own-call streaming).
5. **XR-7 modality timing** (PV-2 register, PV-3 O1). Holds up V2-A1 and the PV-3 Core work. Under option (b) nothing lands in V1.
6. **ADR-0050 §4 playback-only amendment and voice mission verbs** (PV-3 O3, PV-4 Q-A2-11, amendment §1.6 Q1-Q4). Holds up V2-A2 and bounds V2-A1 (no voice mission verb until XR-7).
7. **Voice device registration and token** (PV-2 Q-A1-7, Q-A1-8; PV-3 O2). Holds up V2-A1 (PV-2 §3.4, W5).
8. **Tray credential** (PV-5 Q11). Holds up V2-A3a: an observe-only tray token and the pairing flow that mints it (PV-5 §14 Q11).
9. **Desktop shell probe vehicle, machine and target server** (PV-16 Q1, Q2, Q9). Holds up the V2-A0c report and the shell choice that V2-A3a relies on. Not ranked, because CHEAP in the table: PV-14 Q4 (PV-14 §9 Q4: "Recommendation: yes, after the owner is at the machine, and the report names the tool and its version") and PV-16 Q8 (network capture on scratch builds: "yes").

## Decision table

| Note | ID | Question (one line) | Rec. | Blocks | Group |
|---|---|---|---|---|---|
| PV-2 §13 | XR-4 (register) | Placement A, B or C, and raw-audio retention | A; no retention | V2-A1 | ANSWERED 2026-12-02: placement A, no raw-audio retention (matches rec) |
| PV-2 §13 | XR-7 (register) | Modality timing: nullable field in V1 (a) or with V2-A1 (b) | (b) | V2-A1 | ANSWERED 2026-12-02: (b), with V2-A1 (matches rec) |
| PV-2 §13 | XR-9 (register) | Component gate before the first engine adoption | none stated here; PV-14 Q5 gives uniform gate (a) | V2-A1, A2, A4, A5 | ANSWERED 2026-12-02: uniform gate (a), harness counts (matches rec); tray coverage still OPEN (OPEN-TEL-STEP18) |
| PV-2 §13 | Q-A1-1 | Activation source: key-state probe in the sidecar, or other | key-state probe (pulls minimal hotkey from A3a/PV-5 into A1) | V2-A1 | ANSWERED 2026-12-02: key-state probe in the sidecar (matches rec) |
| PV-2 §13 | Q-A1-2 | Review before send: required or auto-send | required | V2-A1 | ANSWERED 2026-12-02: review required (matches rec) |
| PV-2 §13 | Q-A1-3 | Act cap value and bound for hot-mic test T-a3 | 30 s proposed | V2-A1 | ANSWERED 2026-12-02: act cap 30 s (matches proposal) |
| PV-2 §13 | Q-A1-4 | Capture indicator in A1: minimal window or wait for tray | minimal window | V2-A1 | ANSWERED 2026-12-02: minimal window in A1 (matches rec) |
| PV-2 §13 | Q-A1-5 | Thresholds for T-a2, T-a10, T-a11 | none (set from A0a report) | V2-A1 acceptance | WAIT |
| PV-2 §13 | Q-A1-6 | Idle thresholds, keep-warm yes or no, unload delay | none stated (owner sets numbers) | V2-A1 acceptance | WAIT |
| PV-2 §13 | Q-A1-7 | Voice device registration: pairing `input` parameter (a) or local owner action (b) | none stated | V2-A1 W5 | ANSWERED 2026-12-02: (b) local owner action on the machine (Claude's suggestion); flow not designed |
| PV-2 §13 | Q-A1-8 | Sidecar token storage (plaintext rejected; OS-protected store option) | none stated | V2-A1 W6 | ANSWERED 2026-12-02: OS-protected store, DPAPI or Credential Manager (Claude's suggestion); repo check pending |
| PV-2 §13 | Q-A1-9 | Sidecar packaging: own Python and environment, or Core's | none stated | V2-A1 W6 | ANSWERED 2026-12-02: own Python environment for the sidecar (Claude's suggestion) |
| PV-2 §13 | Q-A1-10 | Transcript retention: as typed text or shorter | as typed text | V2-A1 | ANSWERED 2026-12-02: as typed text (matches rec) |
| PV-2 §13 | Q-A1-11 | Sidecar log content and location | no text, no audio | V2-A1 | ANSWERED 2026-12-02: times, durations, engine id, error codes only (matches §5 row) |
| PV-2 §13 | Q-A1-12 | Italian required in the A1 engine | assumed yes | V2-A1 engine choice | ANSWERED 2026-12-02: Italian required (matches assumption) |
| PV-2 §13 | Q-A1-13 | Windows built-in speech recognition as baseline: include or skip | none stated | V2-A1 benchmark (A0a) | ANSWERED 2026-12-02: Windows built-in speech included as baseline (Claude's suggestion) |
| PV-2 §13 | Q-A1-14 | VAD in A1: none, or Silero only if A0a shows need | none (no VAD in A1) | V2-A1 | ANSWERED 2026-12-02: no VAD in A1 (matches rec) |
| PV-3 §7 | O1 | XR-7 timing: nullable field now (a) or with V2-A1 (b) | (b) | V2-A1 | ANSWERED 2026-12-02: (b), with V2-A1 (matches rec) |
| PV-3 §7 | O2 | Trust anchor: `Device.input` plus separate voice-only device rule | `Device.input` plus separate-device rule | V2-A1 steps 2-4 | ANSWERED 2026-12-02: `Device.input` plus separate voice-only device rule (matches rec) |
| PV-3 §7 | O3 | Voice mission verbs: option A (none) or B (card form from A1) | A | V2-A1; amendment §1.6 | ANSWERED 2026-12-02: option B, card form from A1 (differs from rec A; see C12) |
| PV-3 §7 | O4 | `stt_model`: keep optional or drop | none stated | V2-A1 schema | ANSWERED 2026-12-02: keep stt_model, optional (no rec given) |
| PV-3 §7 | O5 | Refusal wording: 403 `voice_origin_refused` for decisions and confirms; reply text for refused verbs | none stated beyond the reason code | V2-A1 step 3 | ANSWERED 2026-12-02: 403 voice_origin_refused for decisions and confirms (no rec given; reply text not answered) |
| PV-3 §7 | O6 | Add `modality` to `message.created` or keep events unchanged | add (voice badge) | V2-A1 clients | ANSWERED 2026-12-02: add modality to message.created (matches rec) |
| PV-3 §7 | O7 | Storage: M1 body JSON or M2 promoted columns (migration 0019) | M1 | V2-A1 step 5 | ANSWERED 2026-12-02: M1 body JSON, no migration 0019 (matches rec) |
| PV-3 §7 | O8 | ADR-0042 §7 and ADR-0050 §2 text: "by voice alone" to "never by voice" | amend, with amendment proposal 1 | V2-A1 step 1 (A1 gate) | ANSWERED 2026-12-02: amend to "never by voice alone"; confirm card needs a tap (matches option B) |
| PV-4 §14 | Q-A2-1 | XR-8 option (a) playback stop only for A2 | (a) | V2-A2; PV-11 | ANSWERED 2026-12-02: (a), playback stop only, via OPEN-PV4-BARGEIN (key or button only); same question, so INFERRED; matches rec |
| PV-4 §14 | Q-A2-2 | Piper (GPL-3.0): exclude, separate install with licence shown, or counsel first | none stated | V2-A2 engine | ANSWERED 2026-12-02: exclude Piper from A2 (Claude's suggestion) |
| PV-4 §14 | Q-A2-3 | Drop Kokoro for A2 (no Italian, espeak-ng GPLv3) | drop | V2-A2 engine | ANSWERED 2026-12-02: drop Kokoro (matches rec) |
| PV-4 §14 | Q-A2-4 | Italian voice quality a hard acceptance item for A2 | none stated (no listening test yet) | V2-A2 acceptance | ANSWERED 2026-12-02: hard acceptance item with owner listening test (Claude's suggestion) |
| PV-4 §14 | Q-A2-5 | Placement: A (shell sends text to sidecar, no Core token), B (sidecar pulls), C (browser speech) | A | V2-A2 | ANSWERED 2026-12-02: A (matches rec); same answer as XR-4 |
| PV-4 §14 | Q-A2-6 | Spoken reply length cap | set after measurement; 1 200 chars until then | V2-A2 | ANSWERED 2026-12-02: 1,200 characters until measured |
| PV-4 §14 | Q-A2-7 | Redaction: best-effort filter (§8) or fixed-table text only | none stated | V2-A2 | ANSWERED 2026-12-02: best-effort filter plus fixed text for sensitive kinds (Claude's suggestion) |
| PV-4 §14 | Q-A2-8 | Interrupting press starts capture, or only stops playback | stop only | V2-A2 | ANSWERED 2026-12-02: interrupting press stops playback only (matches rec) |
| PV-4 §14 | Q-A2-9 | Typed-conversation replies also spoken in A2 | confirm yes (plan says so) | V2-A2 | ANSWERED 2026-12-02: typed replies also spoken (matches rec) |
| PV-4 §14 | Q-A2-10 | Start TTS measurements with SAPI (no licence work) | yes | V2-A2 engine decision | ANSWERED 2026-12-02: start with SAPI (matches rec) |
| PV-4 §14 | Q-A2-11 | Approve ADR-0050 §4 amendment text (playback-only, §4a) | adopt now (amendment Part 3 item 1) | V2-A2 | ANSWERED 2026-12-02: adopt ADR-0050 §4 amendment now, key or button wording (matches rec) |
| PV-5 §14 | Q1 | Tray as separate process with no WebEngine, or in window process | separate process | V2-A3a | ANSWERED 2026-12-02: separate process (matches rec) |
| PV-5 §14 | Q2 | Tray starts at sign-in; may it start Core | no; no | V2-A3a | ANSWERED 2026-12-02: tray starts at sign-in and may start Core (differs from default no/no); OPEN-PV5-STARTCORE |
| PV-5 §14 | Q3 | Poll only in A3a, or add a stream | poll only | V2-A3a | ANSWERED 2026-12-02: poll only (matches default) |
| PV-5 §14 | Q4 | Poll interval: 30 s or existing 10 s | 30 s | V2-A3a | ANSWERED 2026-12-02: 30 s (matches default) |
| PV-5 §14 | Q5 | Hotkey default: hold or toggle; which combination | hold | V2-A3a (hotkey also needs A1) | ANSWERED 2026-12-02: hold (matches default); key combination not answered |
| PV-5 §14 | Q6 | Toasts while session locked | none | V2-A3a | ANSWERED 2026-12-02: no toasts while locked (matches default) |
| PV-5 §14 | Q7 | Quiet hours at all; cover speech too | yes, off by default; covers speech | V2-A3a, A3b | ANSWERED 2026-12-02: off by default, one window, covers speech (matches default) |
| PV-5 §14 | Q8 | Opt-out switch and per-kind toggles | one switch plus optional per-kind; approvals and e-stop on | V2-A3a | ANSWERED 2026-12-02: one switch plus per-kind toggles, approvals and e-stop on (matches default) |
| PV-5 §14 | Q9 | D7: keep composite identity or add Attention `id` and `version` in V1 | keep composite | V2-A3b (D7) | ANSWERED 2026-12-02: keep composite identity (matches default) |
| PV-5 §14 | Q10 | Core emits an event when an approval expires | no change in V1 | V1 Attention | ANSWERED 2026-12-02: no expiry event in V1 (matches default) |
| PV-5 §14 | Q11 | New pairing for an `observe`-only tray credential | yes; owner confirms flow | V2-A3a (tray credential) | ANSWERED 2026-12-02: yes, new observe-only pairing; owner confirms the flow (matches rec) |
| PV-5 §14 | Q12 | §11 budgets as the probe target, or other numbers | assumes §11 budgets | V2-A0c probe, A3a | ANSWERED 2026-12-02: §11 budgets accepted (matches default) |
| PV-5 §14 | Q13 | Approval toast also spoken in A3b, or only non-approval kinds | approvals spoken only as "a plan waits for your decision" | V2-A3b | ANSWERED 2026-12-02: approvals spoken only as "a plan waits for your decision" (matches default) |
| PV-12 §9 | Q1 | Build PV-12 now, or keep parked until own calls stream | keep parked (A) | V2-A2 chain (PV-11) | ANSWERED 2026-12-02: keep parked (matches rec) |
| PV-12 §9 | Q2 | Which errors may be retried | none until measured 429 envelope; then `rate_limited` once | PV-11 (R-stream) | ANSWERED 2026-12-02: rate_limited retried once in Core calls.py (matches rec) |
| PV-12 §9 | Q3 | Where a retry lives | one loop in Core `calls.py`, adapters classify | PV-11 | ANSWERED 2026-12-02: one loop in Core calls.py (matches rec) |
| PV-12 §9 | Q4 | Timeouts | terminal, never retried | PV-11 | ANSWERED 2026-12-02: timeouts terminal (matches rec) |
| PV-12 §9 | Q5 | Own-call streaming: separate decision with PV-11 and XR-8 | separate decision | PV-11 (V2-A2) | ANSWERED 2026-12-02: separate decision with PV-11 and XR-8 (matches rec) |
| PV-12 §9 | Q6 | Failure text in retry prompt (R-invalid) | yes, as separate V1.x change | V1.x (not V2) | ANSWERED 2026-12-02: yes, separate V1.x change (matches rec) |
| PV-12 §9 | Q7 | Add PV-12 prerequisite to PV-11 row (layer doc line 536) | yes; PV-12 stays parked | doc only | ANSWERED 2026-12-02: PV-11 row gets PV-12 prerequisite; PV-12 parked (matches rec) |
| PV-13 §6 | Q1 | Windows boundary: WSL2 or native AppContainer | [OPEN: Q-MXC-1, see PV-13 reconciliation] PINNED: current ruling is native AppContainer with a named-pipe broker (WSL2 rejected), owner ruling 2026-12-02 (`.collab/runs/owner-answers-r52.md:413`). ADR-0053 still records MXC and is not amended. MXC is a conflicting proposal parked as Q-MXC-1, not a supersession: no change until the owner amends. WSL2 rejection holds either way | PV-20 | CHEAP (settled) |
| PV-13 §6 | Q2 | No admin step; no loopback exemption | [OPEN: Q-MXC-1, see PV-13 reconciliation] settled 2026-12-02. AppContainer plan: holds. MXC model: loopback is the listener and proxy path, so this does not hold | PV-20 | CHEAP (settled) |
| PV-13 §6 | Q3 | Core broker transport | [OPEN: Q-MXC-1, see PV-13 reconciliation] settled 2026-12-02: named pipe. AppContainer plan: holds. MXC model: the transport is a loopback listener (`broker_listener.py` docstring, 21d791fc); feasibility checks open (§4 items 3, 6) | PV-20 | CHEAP (settled) |
| PV-13 §6 | Q4 | Is the MXC backend a real option; does it exist on any machine | none stated (tools path missing) | PV-20 study only | OPEN 2026-12-02: stays with Q-MXC-1; not decided |
| PV-13 §6 | Q5 | Accept that Node built-in file tools run outside any sandbox | none stated | PV-20 (V2-A4, A5) | ANSWERED 2026-12-02: accepted as a known gap for now (Claude's suggestion) |
| PV-13 §6 | Q6 | Target edition: Home only, or Pro and Enterprise too | none stated | PV-20 acceptance | WAIT |
| PV-13 reconciliation (top of study) | MXC vs AppContainer | Keep the 2026-12-02 AppContainer + named-pipe ruling (needs the loopback broker and MXC proxy redesigned), or adopt the MXC host-user-token process security environment that ADR-0053 and the code build | Not decided. Lean: settle it in writing before PV-20 P2, and ask whether the 12-02 ruling was made without the MXC evidence; the code and ADR-0053 are built on MXC | PV-20 P2, P6; V2-A4, A5 | ANSWERED 2026-12-02: defer; run probe P6 first; ADR-0053 and the 2026-12-02 AppContainer ruling both stay parked (matches rec) |
| PV-14 §9 | Q1 | Is an Archeus-launched session a component for the gate | yes; harness is first component | XR-9; V2-A1, A2, A4, A5 | ANSWERED 2026-12-02: yes, the harness counts as a component (matches rec) |
| PV-14 §9 | Q2 | Interactive launch sets `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` | keep as is; record choice | PV-14 proof runs | ANSWERED 2026-12-02: keep interactive path, record choice in each report (matches rec) |
| PV-14 §9 | Q3 | May an `otel_enabled` session be a proof run | no; proof runs use it off | PV-14 proof runs | ANSWERED 2026-12-02: no otel_enabled proof runs (matches rec) |
| PV-14 §9 | Q4 | Probe runs network capture on owner's machine, one session at a time | yes, after owner is at the machine | PV-14 proof runs | ANSWERED 2026-12-02: yes, owner present, one session at a time (matches rec) |
| PV-14 §9 | Q5 | Gate form: uniform (a) or case by case (b) | uniform (a) | XR-9 | ANSWERED 2026-12-02: uniform gate (a) (matches rec) |
| PV-14 §9 | Q6 | Re-run proof on each pin change | yes | PV-14 per adoption | ANSWERED 2026-12-02: re-run on each pin change (matches rec) |
| PV-14 §9 | Q7 | Report location and content (machine class, no user-profile path) | `docs/research/`, dated | PV-14 report | ANSWERED 2026-12-02: docs/research, dated, machine class only (matches rec) |
| PV-16 §10 | Q1 | Probe vehicle: option B (scratch processes) or A (shipped shell) | B | V2-A0c report; A3a | ANSWERED 2026-12-02: B (matches rec) |
| PV-16 §10 | Q2 | Probe machine and time: owner's consumer Windows machine | yes for B1; B2 only with owner present | V2-A0c | ANSWERED 2026-12-02: yes for B1; B2 only with the owner at the machine (matches rec) |
| PV-16 §10 | Q3 | Binding: PyQt6 (shipped) or PySide6 (survey) | PyQt6 for probe; licence read before product choice | V2-A0c; A3a | ANSWERED 2026-12-02: PyQt6 for the probe; licence read before product choice (matches rec) |
| PV-16 §10 | Q4 | Hotkey collision: fail closed or silent (threat model D8) | fail closed, visible error | V2-A3a; PV-2 D8 | ANSWERED 2026-12-02: fail closed, visible error (matches rec) |
| PV-16 §10 | Q5 | Pass thresholds: keep PV-5 §11 budgets or change | keep; may tighten only | V2-A0c pass line | ANSWERED 2026-12-02: keep §11 budgets, probe may tighten only (matches rec) |
| PV-16 §10 | Q6 | Shell origin: loopback with existing Host allowlist, or custom scheme | loopback only | V2-A0c; A3a | ANSWERED 2026-12-02: loopback origin only (matches rec) |
| PV-16 §10 | Q7 | Vendor Silero runtime and model once, hashed, probe-only | yes, licence recorded, no redistribution | V2-A0c probe build | ANSWERED 2026-12-02: Silero vendored once, probe-only, licence recorded (matches rec) |
| PV-16 §10 | Q8 | Network capture on scratch builds; report non-loopback destinations | yes | V2-A0c | ANSWERED 2026-12-02: yes, network capture on scratch builds (matches rec) |
| PV-16 §10 | Q9 | Probe target server: `claude_sessions/gui.py` or `archeus/api` | `archeus/api` with observe-only device token | V2-A0c; A3a | ANSWERED 2026-12-02: `archeus/api` with observe-only device token (matches rec) |
| PV-25 §9 | Q1 | Hand-back check scope: coordinator report or Core verification and review | Core now (V1.x); coordinator is separate | PV-26 gate; PV-25 V1.x | ANSWERED 2026-12-02: Core now, V1.x (matches rec) |
| PV-25 §9 | Q2 | Silent exit-0 command with no output: PASSED with no artifact | yes (today's behaviour) | V1.x verification | ANSWERED 2026-12-02: yes, PASSED with no artifact (matches rec) |
| PV-25 §9 | Q3 | Accept with withheld diff: allowed? | no; route to user | V1.x review; PV-26 | ANSWERED 2026-12-02: no, route to user (matches rec) |
| PV-25 §9 | Q4 | Keep agent CLAIM in reviewer prompt, quoted and capped | keep, with delimiter and 500-char cap | V1.x review | ANSWERED 2026-12-02: keep, quoted and capped (matches rec) |
| PV-25 §9 | Q5 | Strict hand-back schema: refuse unknown keys and free text | yes | V1.x (PV-25 Q1 scope) | ANSWERED 2026-12-02: yes, refuse unknown keys (matches rec) |
| PV-25 §9 | Q6 | Caller-verdict path in `work.py`: keep test-only or remove | keep test-only | V1.x verification | ANSWERED 2026-12-02: keep test-only (matches rec) |
| PV-25 §9 | Q7 | Add PV-25 and PV-26 rows to §13 and graph entries | yes, doc only | doc only | ANSWERED 2026-12-02: yes, doc-only rows (matches rec) |
| PV-26 §9 | Q1 | Rubric source: requirements, constraints, human success criteria | yes to all three; automatic excluded | PV-26 build | ANSWERED 2026-12-02: all three sources, automatic excluded (matches rec) |
| PV-26 §9 | Q2 | Empty rubric: may accept complete mission on summary | no; route to user | PV-26 build | ANSWERED 2026-12-02: no, route to user (matches rec) |
| PV-26 §9 | Q3 | `unclear` counts as not met | yes | PV-26 build | ANSWERED 2026-12-02: unclear counts as not met (matches rec) |
| PV-26 §9 | Q4 | Where the rubric rule lives (call check, both record paths) | helper in all three | PV-26 build | ANSWERED 2026-12-02: helper in all three (matches rec) |
| PV-26 §9 | Q5 | Add `rubric_version` and `rubric_items` to `Review` | yes, with defaults and migration test | PV-26 build; PV-28 gate | ANSWERED 2026-12-02: yes, with defaults and migration test (matches rec) |
| PV-26 §9 | Q6 | Scope: product mission accept only, or coordinator merge gate | product only now | PV-26 scope; PV-28 | ANSWERED 2026-12-02: product only now (matches rec) |
| PV-26 §9 | Q7 | Item cap: keep 20, raise, or route over-cap to person | raise to 40, route above 40 | PV-26 build | ANSWERED 2026-12-02: raise to 40, route above 40 (matches rec) |
| PV-26 §9 | Q8 | Add PV-26 §13 row and graph entries | yes, doc only | doc only | ANSWERED 2026-12-02: yes, doc-only rows (matches rec) |
| PV-26 §9 | Q9 | Independence: keep reviewer routing or add second model call | keep routing | PV-26 Option C (later) | ANSWERED 2026-12-02: keep reviewer routing (matches rec) |
| PV-27 §9 | Q1 | Decision lives in Core `serve_hook` (B) or in `hook.py` (A) | Core (B) | PV-27 build | ANSWERED 2026-12-02: Core serve_hook, Option B (matches rec) |
| PV-27 §9 | Q2 | Ceiling on account `ResourcePolicy` or one machine-level setting | one machine-level setting | PV-27 build | ANSWERED 2026-12-02: one machine-level setting (matches rec) |
| PV-27 §9 | Q3 | Readings: CPU percent and free RAM only, or more | CPU and free RAM only | PV-27 build | ANSWERED 2026-12-02: CPU and free RAM only (matches rec) |
| PV-27 §9 | Q4 | Heavy commands: fixed class table or every command with ceiling | class table in Core canonical module | PV-27 build | ANSWERED 2026-12-02: class table in Core canonical module (matches rec) |
| PV-27 §9 | Q5 | Reader fails with ceiling set: deny or allow | deny (fail closed) | PV-27 build | ANSWERED 2026-12-02: deny, fail closed (matches rec) |
| PV-27 §9 | Q6 | Host sample cache: 5 s or per request | cache 5 s | PV-27 build | ANSWERED 2026-12-02: cache 5 s (matches rec) |
| PV-27 §9 | Q7 | Gate order: after P20 (PV-10) or V1.x with no P20 | after P20 | V1.x schedule | ANSWERED 2026-12-02: after P20 (matches rec) |
| PV-27 §9 | Q8 | Add PV-27 §13 and §10 rows | yes, doc only | doc only | ANSWERED 2026-12-02: yes, doc-only rows (matches rec) |
| PV-28 §11 | Q1 | BLOCKED and PAUSED: INPUT_REQUIRED, or split BLOCKED | none stated | V1.x mission cards | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| PV-28 §11 | Q2 | REJECTED: add a task state, or keep route to BLOCKED | none stated | V1.x mission cards | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| PV-28 §11 | Q3 | SKIPPED: own terminal state or CANCELED with reason | none stated | V1.x mission cards | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| PV-28 §11 | Q4 | Base revision: silent rebase, or always refuse STALE | none stated | V1.x mission cards | ANSWERED 2026-12-02: always refuse STALE and re-plan (no rec given) |
| PV-28 §11 | Q5 | Verify command: free text (fixed allowlist) or acceptance criteria only | none stated | V1.x mission cards | ANSWERED 2026-12-02: acceptance checks only (no rec given) |
| PV-28 §11 | Q6 | Review gate values `none`, `evaluator`, `human`: enough, or per-task reviewers | none stated (see Conflicts C3) | V1.x; PV-26 | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| PV-28 §11 | Q7 | Empty `touches` on write-class task: refuse | refuse (recommended) | V1.x plan validation | ANSWERED 2026-12-02: "serialisation edge" (owner words, unclear; owner to confirm the empty-touches refusal) |
| PV-28 §11 | Q8 | Lease length before a claim returns to READY | none stated | V1.x mission cards | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| PV-28 §11 | Q9 | Attention kind: reuse `mission` with reason codes, or add `task` | reuse `mission` | V1.x attention | ANSWERED 2026-12-02: reuse mission kind (matches rec) |
| PV-28 §11 | Q10 | Free-text notes field on the card | none stated | V1.x mission cards | PARKED 2026-12-02 until V1.x (Claude's suggestion, owner chose it) |
| ADR amend. §1.6 | Q1 | Voice mission verbs: option A now, B only with XR-7 | A now; B with XR-7 | ADR-0050 §4 (V2-A2) | ANSWERED 2026-12-02: option B, card form from A1 (matches O3); wording "never by voice alone"; C12 closed |
| ADR amend. §1.6 | Q2 | Consumed spoken stop leaves a record or not | none stated (confirm no audit trail) | V2-A2 | ANSWERED 2026-12-02: no audit record (Claude's suggestion; moot after OPEN-PV4-BARGEIN) |
| ADR amend. §1.6 | Q3 | Is `resume` in the voice form (reversible) | none stated | V2-A2 | ANSWERED 2026-12-02: resume allowed in the voice confirm-card form (Claude's suggestion) |
| ADR amend. §1.6 | Q4 | Card press is the only confirm, or typed confirm allowed | none stated | V2-A2 | ANSWERED 2026-12-02: typed confirm allowed in thread, own wording (Claude's suggestion) |
| ADR amend. §1.6 | Q5 | XR-8 option (a) or (b) for playback interruption cancelling own call | none stated (PV-4 recommends (a)) | V2-A2; PV-11 | ANSWERED 2026-12-02: (a), via OPEN-PV4-BARGEIN; duplicate of PV-4 Q-A2-1 (matches rec) |
| ADR amend. §2.7 | Q1 | R3-A as fallback if P6 fails; needs own decision | none stated | PV-20 P6 chain | DECIDE FIRST |
| ADR amend. §2.7 | Q2 | Mailbox stays on files, or moves to the pipe | none stated (files, current design) | PV-20 P2 | WAIT |
| ADR amend. §2.7 | Q3 | Pipe DACL: created by Core per execution or once per start | none stated | PV-20 P2; R7 | DECIDE FIRST |
| ADR amend. §2.7 | Q4 | Claude CLI transport: patched or wrapped client, or R3-A | none stated (needs new decision) | PV-20 P6; V2-A4, A5 | DECIDE FIRST |
| ADR amend. §2.7 | Q5 | PV-13 open question 1 (WSL2) still owner's | none stated (see Conflicts C6) | PV-20 | WAIT |
| ADR amend. §2.7 | Q6 | Edition: Home only, or also Pro | none stated; addendum does not depend on it | PV-20 acceptance | ANSWERED 2026-12-02: Home only to start (Claude's suggestion); PV-13 §6 Q6 not changed |
| PV-21 §9 | Q1 | Schedule PV-21 at all, or keep parked until V2-A1 is accepted and a measurement runs | keep parked, no date | PV-21 (any work) | ANSWERED 2026-12-02: keep parked, no date (matches rec) |
| PV-21 §9 | Q2 | Amend ADR-0050 §2 to allow a wake window, in a separate ADR | not now; if reopened, separate ADR naming the one window | PV-21; layer doc §5 row | ANSWERED 2026-12-02: not now; separate ADR if reopened (matches rec) |
| PV-21 §9 | Q3 | Pre-speech buffer (D9): allow a rolling buffer discarded unless activated, or forbid | forbid (Option B) | PV-21 design | ANSWERED 2026-12-02: forbid (matches rec) |
| PV-21 §9 | Q4 | Always-listening indicator: tray state (needs A3a) or minimal window until then | minimal window until A3a | PV-21 acceptance | ANSWERED 2026-12-02: minimal window until A3a (matches rec) |
| PV-21 §9 | Q5 | Detector licence: which candidate, if any, after reading the model terms | none chosen; openWakeWord models excluded (CC BY-NC-SA 4.0, vendor claim); Porcupine terms unread | PV-21 choice | OPEN 2026-12-02: stays open; no candidate chosen |
| PV-21 §9 | Q6 | Phrase action: starts a push-to-talk capture, or only raises a prompt | starts a capture under push-to-talk rules; never a command | PV-21 design | ANSWERED 2026-12-02: push-to-talk rules, never a command (matches rec) |
| PV-21 §9 | Q7 | Opt-in and default: off by default, enable and disable recorded as Core events | yes | PV-21 design | ANSWERED 2026-12-02: yes, off by default (matches rec) |
| PV-21 §9 | Q8 | Where the detector runs: voice sidecar (PV-2 Q-A1-9), never Core or the local-token shell | sidecar | PV-21 design | ANSWERED 2026-12-02: the voice sidecar (matches rec) |
| PV-21 §9 | Q9 | False-accept and false-reject targets, and the no-retention proof method | set after measurement; no number now | PV-21 acceptance | ANSWERED 2026-12-02: set after measurement, no number now (matches rec) |

Register items (PV-2 §13) are the XR entries in `ARCHEUS_V2_ASSISTANT_LAYER.md` §4 and §12; their status is `○` (open) in that doc.

## Questions raised outside the numbered set

Marked rows: owner questions found in a chain note that have no index number. They are not among the 129
numbered questions above, and the count is unchanged. Each row names its source note.

| Note | ID | Question (one line) | Rec. | Blocks | Group |
|---|---|---|---|---|---|
| Critical path R4 (`2026-12-v2-critical-path.md`) | **Q-P26** (outside the numbered set; no index number) | May the tray (V2-A3a) be built before the V1 gate P26? | none stated; the note calls it "an owner call" | Critical-path step 18 (owner go-ahead for A3a), then steps 19 to 21 | ANSWERED 2026-12-02: yes, the tray may be built before P26 (Claude's suggestion; the notes gave none) |
| Critical path step 14 and section 4 (`2026-12-v2-critical-path.md`) | **Q-A0c-1** (outside the numbered set; no index number) | Does a B1-only A0c report count as "A0c reported" for the tray? | none stated (INFERRED: not in any note) | Critical-path step 15 and step 18 (A0c prerequisite) | ANSWERED 2026-12-02: yes, B1 alone counts for the tray (Claude's suggestion; the notes gave none) |
| Critical path step 18, telemetry prerequisite (`2026-12-v2-critical-path.md`, Part C) | **OPEN-TEL-STEP18** (same question as Q-XR9-tray, critical path line 343; not a new question) | Does the telemetry decision (XR-9's answer as applied to the tray) and its PV-14 telemetry-off verification gate the tray? | none stated; the note says "Not decided here" | Critical-path step 18 (owner go-ahead for A3a) | ANSWERED 2026-12-02: yes, the tray is covered by the same telemetry gate (Claude's suggestion, owner chose it) |
| PV-2 voice capture §4.2, Open paragraph (`2026-12-pv2-voice-capture-design-note.md`) | **OPEN-PV2-MISSIONGATE** | When the brain reads a voice message as `new_work` or `continue_work`, refuse it with a typed reply (as PV-3 §3.3 does for directives), or turn it into a card (the PV-3 O3 option B form)? | refuse with a typed reply, card only after a card path is designed (PV-2 §4.2 Open paragraph) | The PV-3 §3.3 brain-intent gate and PV-3 §9 tests 19 and 20. No other block stated | ANSWERED 2026-12-02: card to confirm (option b); differs from rec (a); mission write only after the owner taps the card |
| PV-4 spoken output §3, Open paragraph, line 78 (`2026-12-pv4-spoken-output-design-note.md`) | **OPEN-PV4-CRED** | Does the sidecar that runs TTS (same process as capture) hold a Core token, as §3 says it does not, or is TTS split into a credential-free worker apart from the authenticated capture client? | none stated; Codex option (not chosen): "separate a credential-free TTS worker from the authenticated capture client, or revise the A2 credential claim and threat model" | The A2 threat entry, which is a DRAFT and not accepted (note status line, line 3). No other block stated | ANSWERED 2026-12-02: split, credential-free TTS worker (matches rec) |
| PV-4 spoken output §7.2, Open paragraph (`2026-12-pv4-spoken-output-design-note.md`) | **OPEN-PV4-BARGEIN** | Does A2 allow a spoken "stop" during playback, which needs the microphone open during playback against §7.1, or is interruption key or button only? | key or button only, matching XR-8 option (a) and Q-A2-1 (PV-4 §7.2 Open paragraph) | The §10 S3 test and the spoken-stop acceptance at `ARCHEUS_V2_ASSISTANT_LAYER.md:180`. No other block stated | ANSWERED 2026-12-02: key or button only (matches rec); a spoken stop during playback is dropped |
| PV-4 spoken output §5, Open paragraph, line 134 (`2026-12-pv4-spoken-output-design-note.md`) | **OPEN-PV4-WORD** | An oversized word (over 300 characters, or a URL or path that long) has no legal split under rules 3 and 5: speak it whole and exceed the cap, skip it, or say a fixed phrase? Should the reconstruction property carve out that case? | none stated; Codex option (not chosen): "define oversized-word handling and align the reconstruction property with that exception" | The §5 reconstruction property test, which the note says cannot hold with rules 3 and 5 as written. No other block stated | ANSWERED 2026-12-02: say a fixed phrase for an oversized word (matches rec) |
| PV-5 tray §6, Open paragraph, line 157 (`2026-12-pv5-tray-attention-design-note.md`) | **OPEN-PV5-ESTOPNOTE** | Should A3a also read `core.estopped` events (with a cursor and dedup rule) so an e-stop from elsewhere gives a toast, or is the e-stop toast out of A3a scope? | none stated; Codex option (not chosen): "keep event polling for e-stop notifications next to the Attention poll, with an explicit cursor and dedup rule" | The e-stop toast promised in §6 (the note says the Attention poll has no e-stop item). No other block stated | ANSWERED 2026-12-02: yes, poll core.estopped events beside Attention, with cursor and dedup (matches rec) |
| PV-5 tray §7, Open point, line 179 (`2026-12-pv5-tray-attention-design-note.md`) | **OPEN-PV5-SINCE** | `since` is a timestamp, so two updates with the same timestamp share an identity. Is that acceptable, given the fingerprint catches content changes? | none stated ("Recorded, not solved here") | The §7 item identity for same-timestamp updates. No other block stated | ANSWERED 2026-12-02: accept same-timestamp identity (matches rec) |
| PV-5 tray §10, Open paragraph, line 222 (`2026-12-pv5-tray-attention-design-note.md`) | **OPEN-PV5-RESUME** | Which items stay silent after resume: approvals created during sleep, or only those already pending before sleep? | none stated; Codex option (not chosen): the first successful snapshot after resume sets a silent dedup baseline, with an acceptance case added to §11. The note says this would also silence approvals created during sleep; "The owner decides" | The §11 acceptance case (the note says §11 has no sleep or resume test). No other block stated | ANSWERED 2026-12-02: only items pending before sleep stay silent (matches rec) |
| PV-5 tray §12, Open paragraph, line 260 (`2026-12-pv5-tray-attention-design-note.md`) | **OPEN-PV5-ESTOP** | Should the tray's "Emergency stop" (§3) use the observe-only credential the note names as a V1 need (§12 item 1), when the stop route needs scope `control` and the existing action uses the local token? | none stated; Codex option (not chosen): "the confirmed stop is delegated to a separately authorised process, and the tray is barred from reading the local token". The note says "The owner decides" | The tray e-stop entry (§3) and the observe-only credential (§12 item 1). No phase block stated | ANSWERED 2026-12-02: delegate the confirmed stop to a separately authorised process; tray barred from reading the local token (matches rec) |
| PV-5 tray §14 Q2 (`2026-12-pv5-tray-attention-design-note.md`) | **OPEN-PV5-STARTCORE** (new 2026-12-02; outside the numbered set) | The owner chose: the tray starts at sign-in and may start Core. How may Core be started without handing the tray a control token, given the observe-only tray credential (Q11) and "tray barred from reading the local token" (OPEN-PV5-ESTOP)? | none; owner answered yes to both starts, no path chosen | Critical-path step 20 (tray start behaviour); PV-5 §3 and §10 "does not start Core" text | OPEN, no decision. A Core start needs a launcher path that does not hand the tray a control token (INFERRED from the scope rules in PV-5 §2) |
| PV-4 spoken output, Q-A0a test set (`2026-12-v2-a0a-test-set-design.md`, "New IDs" table, line 252 on) | **Q-A0a-1** | Production audio: owner-recorded only, or also generated speech (which TTS, since A0b has not run)? | "None in the notes. This note proposes owner-recorded for every accuracy category" (INFERRED) | Generated-speech accuracy categories (line 117 cites it). No other block stated | ANSWERED 2026-12-02: owner-recorded only |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-2** | Accept the counts in §3, and the four extra categories (long speech, pauses, onset, silence)? | "None. Proposed" (INFERRED) | The four extra categories (line 94: adding them "is a proposal that Q-A0a-2 must accept") | ANSWERED 2026-12-02: accept the counts and the four extra categories |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-3** | Accented category: the owner alone, or other consenting speakers? | "None. Consent not covered by the notes" (NOT SET) | The accented category (line 76: "Depends on Q-A0a-3") | ANSWERED 2026-12-02: owner alone |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-4** | Punctuation and casing: how to score, and does it count in the WER pass? | "None" (NOT SET) | The punctuation and casing scoring method (line 171: "scoring method NOT SET") | ANSWERED 2026-12-02: punctuation and casing as a separate score, not in WER |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-5** | WER/CER normalisation rule, and the spelling of developer terms | "None" (NOT SET) | `text_norm` (line 145) and the developer-term spelling (line 153) | ANSWERED 2026-12-02: lowercase, strip punctuation, fixed developer-term list |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-6** | Any server use for accuracy-only runs? The notes assign none | "None. INFERRED: a server cannot host latency, RAM or VRAM runs" (INFERRED) | Any server accuracy run (line 212: "No run is assigned to a server") | ANSWERED 2026-12-02: no server runs for now |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-7** | Corpus retention: may the owner's test audio persist on disk, and where? | "None. Product raw-audio rule is 'none' (D6)" (NOT SET) | The test corpus retention (line 229: "corpus retention NOT SET") | ANSWERED 2026-12-02: corpus kept in a local untracked folder |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-8** | Licence gate: close Parakeet v3, Silero, TEN and Moonshine (non-English) before any run? | "The survey and V2 doc say 'close before any benchmark gate'" (PINNED, gate) | Any benchmark or run (line 57, P10: "Licence gate before the benchmark") | ANSWERED 2026-12-02: close the licence gate before any run |
| Q-A0a test set, "New IDs" table (line 252 on) | **Q-A0a-9** | Hardware: which of the P6 classes can the owner supply, and which are missing? | "None" (NOT SET) | None stated | ANSWERED 2026-12-02: this PC only to start |
| Owner ruling 2026-12-02 (`.collab/runs/owner-answers-r52.md:413`), runbook §5 | **OPEN-P6-ADMIN** | Does the 'no admin step' in the 2026-12-02 ruling also bind the one-time owner creation of the P6 scratch account (runbook §5)? | none stated; options if yes: a clean Windows VM with a standard user, or another no-admin route | P6 probe run (Q-MXC-1 chain) | ANSWERED 2026-12-02: one-time owner admin step allowed; no-admin ruling binds the product boundary only; runbook §5 unchanged (Claude's suggestion) |

## Conflicts between notes

Same decision asked twice with different answers, or two notes that cannot both be true. Each entry cites both sides.

- **C1. Two different things called "Option A" for the sidecar (hard conflict).** PV-2 §3.1 Option A: the sidecar "holds its own paired device token with `input: voice`" and posts to Core (`pv2-voice-capture-design-note.md` §3.1, and §6 step 1 "authenticates with its paired device token"). PV-4 §14 Q-A2-5 Option A: "sidecar has no Core token" (`pv4-spoken-output-design-note.md` Q-A2-5 and its recommendation at line 54, "TTS runs in the same local sidecar as capture (PV-2 Option A)"). The same sidecar is described with and without a Core token. Owner must pick one and fix the other note. Partly resolved 2026-12-02 (OPEN-PV4-CRED): the TTS worker holds no credential; the capture sidecar of PV-2 Option A still holds its paired token, so the PV-2 and PV-4 wording is not yet aligned.
- **C2. PV-26 gate depends on PV-25 Q5 too (cross-note contradiction).** PV-25 §4 "Gate form" (`pv25-reports-as-data-design-note.md` line 120) says PV-26 may start after Q1 to Q3 pass. PV-25 §9 Q1 and §10 item 1 (same note, lines 183 and 195) list Q5 with Q1 to Q3 as gaps. PV-26 §10 item 4 (`pv26-evaluator-rubric-design-note.md` line 204) says the gate must name Q5 too.
- **C3. "Evaluator" review gate means different things (cross-note).** PV-28 §11 Q6 keeps `review_gate: evaluator` tied to PV-26 (`pv28-mission-cards-design-note.md` §11 and the card value at line 75/346). PV-26 §10 item 5 (`pv26-evaluator-rubric-design-note.md`) says under PV-26 option B the value means "every rubric item met", which is stricter than PV-28's card wording. Owner must confirm the meaning.
- **C4. Retry trigger: row versus recommendation (cross-note).** Layer doc row PV-12 (`ARCHEUS_V2_ASSISTANT_LAYER.md` line 537) says "retry only before the first byte; mid-stream errors raised". PV-12 §9 Q2 (`pv12-own-call-retry-design-note.md`) recommends no retry until a measured 429 envelope, then a `rate_limited` class once. These are different retry criteria. PV-12 §10 item 3 also says "first byte" is INFERRED for a non-streamed call.
- **C5. Resource ceiling scope: row versus recommendation (cross-note).** Layer doc row PV-27 (`ARCHEUS_V2_ASSISTANT_LAYER.md` line 552) says the gate checks "against the account's resource policy". PV-27 §9 Q2 (`pv27-resource-gate-design-note.md`) recommends one machine-level setting, not the account `ResourcePolicy`.
- **C6. PV-20 WSL2 question: settled versus still open (cross-note).** [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: the WSL2 settlement stands as stated. MXC model: the mechanism is MXC on the host user token and the WSL2 question stays the owner's. PV-13 §6 Q1 (`pv13-windows-sandbox-study.md`) says "Settled by owner ruling (2026-12-02): native AppContainer, not WSL2". ADR amendment §2.7 Q5 (`2026-12-v2-adr-amendment-proposals.md`) says "PV-13 open question 1 (WSL2 as the Windows boundary) is still the owner's". One of the two is stale.
- **C7. Unsandboxed Node tools versus strict allow-list (tension).** PV-13 §6 Q5 asks whether the owner accepts Node's built-in file tools running outside any sandbox. ADR amendment §2.2 item 2 (the 2026-12-02 ruling wording) [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: holds. MXC model: the filesystem grant is an MXC policy, not item 2. The ruling wording makes the filesystem grant strict allow-list with no broad principals. The two are not the same thing, but the owner should say whether built-in tools fall under item 2.
- **C8. Voice-only refusal codes (naming, to settle).** PV-3 §7 O5 proposes 403 `voice_origin_refused` for decisions and confirms. PV-3 §9 test 14 and PV-2 §10 T-a8 use 403 `voice_route_refused` for routes. Both are needed by the design, but the notes do not say which code covers a refused decision on a route that is also a control route.
- **C9. Hotkey: hold versus toggle (tension).** PV-2 §3.3 and F15 (`pv2-voice-capture-design-note.md`) need key-up as the act end, so a key probe is required, and PV-2 explains why `RegisterHotKey` alone is not enough. PV-5 §14 Q5 (`pv5-tray-attention-design-note.md`) offers "toggle" as a valid hotkey default. A toggle breaks the push-to-talk act model in PV-2. Defaults agree (both hold).
- **C10. Silero licence: probe accepts it versus product gate needs it closed (tension).** PV-16 §10 Q7 (`pv16-desktop-shell-probe-design-note.md`) says accept Silero licence for a probe-only build. PV-2 §2.1 (`pv2-voice-capture-design-note.md` line 68) says MIT vs CC BY-NC 4.0 is "a conflict to close", and W1 (§12) gates benchmarks on it. Probe use is not product use, but the notes do not say so.

Duplicates (same decision asked in two notes, recommendations agree; keep one owner answer, cite both):

- XR-7 timing: PV-2 §13 and PV-3 O1 (both (b)).
- Voice mission verbs: PV-3 O3 and ADR amendment §1.6 Q1 (both option A).
- XR-8 interruption: PV-4 Q-A2-1 (recommends (a)) and ADR amendment §1.6 Q5 (open).
- ADR-0050 §4 amendment: PV-4 Q-A2-11, ADR amendment Part 3 item 1, PV-2 §11 item 9.
- Piper or GPL engines in shipped build: PV-4 Q-A2-2 and threat model D5 (not a note in this index).
- Hotkey collision: PV-16 Q4 and PV-2 §13 "D8" (threat model D8, which asks the same).
- Probe machine and network capture: PV-14 Q4 and PV-16 Q2 and Q8.
- Hand-back and review scope (product versus coordinator): PV-25 Q1 and PV-26 Q6 (PV-26 says "same split as PV-25 Q1"; both say product now).
- Reviewer "route to user" on empty or withheld accept: PV-25 Q3 and PV-26 Q2 (consistent).
- Doc-row requests: PV-12 Q7, PV-25 Q7, PV-26 Q8, PV-27 Q8 (all ask for doc-only row additions; consistent).
- Windows edition: PV-13 §6 Q6 and ADR amendment §2.7 Q6 (no recommendation in either).
- Italian quality: PV-2 Q-A1-12 and PV-4 Q-A2-4 (different phases, same theme).
- Windows built-in speech as baseline: PV-2 Q-A1-13 (STT) and PV-4 Q-A2-10 (TTS, SAPI). Different direction; listed so the owner does not answer one as the other.
- Device registration: PV-2 Q-A1-7 and PV-3 O2 (PV-3 recommends `Device.input`; PV-2 gives option (a) as the same mechanism). Consistent but not yet one decision.

- **C11. PV-21 row against ADR-0050 §2 (hard conflict).** Layer doc row PV-21 (`ARCHEUS_V2_ASSISTANT_LAYER.md:546`) keeps a rolling pre-speech buffer and an always-listening indicator; ADR-0050 §2 (`ADR-0050.md:30-38`) says the microphone opens only on an explicit act and nothing is captured between activations. Resolved only by the §2 amendment (PV-21 Q2). The PV-21 note also finds that the external research line `docs/research/2026-10-external-research.md:336` attributes the no-wake-word rule to ADR-0042 §7, which does not say it (`ADR-0042.md:55-58`), and that the row's "PV-1's candidates" has no wake-word candidate list behind it in the A0a survey (PV-21 §10 C-PV21-2 and C-PV21-4).

- **C12. Voice mission verbs: owner answer B against ADR amendment §1.6 Q1 (hard conflict, 2026-12-02).** PV-3 O3 was answered option B (card form from A1), which differs from its recommendation A. ADR amendment §1.6 Q1 (`docs/research/2026-12-v2-adr-amendment-proposals.md`) still says option A now and B only with XR-7. This round does not change the ADR text. The ADR-0050 §4 amendment (PV-4 Q-A2-11) and the ADR-0042 §7 and ADR-0050 §2 text (PV-3 O8) must be checked against the answer before they are adopted.

## V1 defect claims recorded in the notes

Verdicts are at SHA `b60f2b8b` (pv20-int35). Two triage files set them: `.collab/runs/triage-r56-fyq475.md` (PV-25 D1, D2, D3, D5) and `.collab/runs/triage-r56-v2claims.md` (the other 18). A later pass re-read the cited code at `b60f2b8b` (`git show`) for PV-12 D1-D6, PV-25 D4, PV-26 D1-D7 and PV-27 D1-D4, and corrected one triage verdict: PV-26 D5 is NOT REAL, because unit tests do pin the `reviewer.check` refusal text. No tests were run. The file:line values in the table are the ones read at `b60f2b8b`; the note text was rewritten to match.

Verdict key: VERIFIED = claim true and the fix is clear. NOT REAL = checked, not a defect (reason in the note's §11). OWNER = claim true, the fix is a policy choice; the owner question is linked.

| Note | ID | file:line at `b60f2b8b` | Claim | Verdict | Owner question / evidence |
|---|---|---|---|---|---|
| PV-25 §11 | D1 | `archeus/core/application/verification.py:256-258`; `archeus/core/verification/evidence.py:111-114` | Store check skipped when a pass has no hash | NOT REAL | Not a defect (triage fyq475; note says DROPPED) |
| PV-25 §11 | D2 | `archeus/core/application/work.py:426-464` | Caller verdicts accepted with no evidence and no revision check | OWNER | Owner answer 214 (round 53); PV-25 Q6 (triage fyq475, not re-read here) |
| PV-25 §11 | D3 | `archeus/core/ports.py:114-118` | `AutoPassVerifier` returns PASSED for any subject | NOT REAL | Test-only, not reachable in production (triage fyq475) |
| PV-25 §11 | D4 | `archeus/core/verification/reviewer.py:105-107` | Agent CLAIM reaches the reviewer prompt, "scrubbed only for home paths" | NOT REAL | Re-read here: redacted, scrubbed, 500-char capped, JSON-quoted. PV-25 Q4 annotated |
| PV-25 §11 | D5 | `archeus/core/application/verification.py:576-605` | `record_review` takes no diff; accept never checked against a diff | OWNER | PV-25 Q2 (triage fyq475) |
| PV-12 §11 | D1 | `archeus/harnesses/calls.py:61-70` | Every non-timeout failure maps to `failed`; a rate limit cannot be told apart | NOT REAL | No code reads the class today. PV-12 Q2 annotated |
| PV-12 §11 | D2 | `archeus/core/calls.py:135-145` | Spec and prompt reused on R-invalid attempt | OWNER | PV-12 Q6 |
| PV-12 §11 | D3 | `archeus/core/calls.py:146-152` | Transport error on attempt 1 ends the call | OWNER | PV-12 Q2 |
| PV-12 §11 | D4 | `claude_sessions/llmcall.py:138`; bound `archeus/core/calls.py:40` | `communicate(timeout=...)` buffers the run; no progress signal | NOT REAL | Buffered by design; 600 s bound. Progress belongs with PV-11 / PV-12 Q5 |
| PV-12 §11 | D5 | `claude_sessions/llmcall.py:115`; fallback `archeus/harnesses/calls.py:131-136` | stderr merged; a warning line can break JSON parse | NOT REAL | Schema calls fall back to `parse_json`, which skips the warning line. Residual: no-schema calls only |
| PV-12 §11 | D6 | `docs/architecture/decisions/ADR-0006.md`; `ADR-0022.md:19` | No written retry rule in ADR-0006 | VERIFIED | Doc-only fix: write the R-invalid retry rule into ADR-0006 |
| PV-26 §11 | D1 | `archeus/core/verification/reviewer.py:66-70` | `check` refuses accept only when `requirements_missing` is non-empty | VERIFIED | Claim true; the fix is an owner call (PV-26 Q2). Unit tests pin the current behaviour (`tests/v1/unit/test_gaps_core_verification_reviewer.py:224-226`) |
| PV-26 §11 | D2 | `archeus/core/verification/reviewer.py:20-25` | `SCHEMA` has no per-item answer | OWNER | PV-26 Q1, Q4, Q5 (Option B) |
| PV-26 §11 | D3 | `archeus/core/application/work.py:466-485` | `record_review` accepts `accept` with no lists, summary or check | OWNER | Owner answer 214 (round 53); PV-25 Q6 (same writer as PV-25 D2) |
| PV-26 §11 | D4 | `archeus/core/application/verification.py:576-605` | Worker path's `record_review` has no rubric input | OWNER | PV-26 Q4 |
| PV-26 §11 | D5 | tests `tests/v1/unit/test_gaps_core_verification_reviewer.py:210-214`, `test_r52_core_planning_1.py:151-152`, `test_gaps27_verification_harnesses_b.py:55-57` | No test asserts the `reviewer.check` refusal text | NOT REAL | Refusal text is pinned by three unit tests. The triage verdict (REAL) was wrong: its grep missed them |
| PV-26 §11 | D6 | `archeus/core/ports.py:121-125`, `:186-190` | `AutoAcceptReview` and `ScriptedReview` are test-only | NOT REAL | No production effect: `Ports.reviewer` defaults to None (`runtime.py:115`) |
| PV-26 §11 | D7 | `archeus/core/verification/worker.py:589-623` | Withheld diff; the reviewer's accept still completes the mission | OWNER | PV-25 Q3 |
| PV-27 §11 | D1 | `archeus/core/application/executions.py:1037-1041` | Command with no cap halts "command form needs review" | NOT REAL | Designed fail-closed command cap, not a resource defect |
| PV-27 §11 | D2 | `archeus/core/execution/manager.py:707-716` | `serve_hook` inside `_do`; any exception becomes a halt | NOT REAL | Fail closed is intended (`:714-716`). The pre-`_do` host read in §4 B stays a design choice |
| PV-27 §11 | D3 | `archeus/harnesses/claude_code/adapter.py:193-194` | Hook matcher `'*'` runs for every tool | NOT REAL | Cost, not a defect |
| PV-27 §11 | D4 | `archeus/harnesses/hook.py:42-55` | Hook deadline read from `ARCHEUS_HOOK_WAIT` | NOT REAL | Clamped to 100 s (below the 120 s hook timeout); the variable can change the wait, never allow |

Counts (22 defect claims): VERIFIED 2 (PV-12 D6, PV-26 D1). OWNER 8 (PV-12 D2, D3; PV-25 D2, D5; PV-26 D2, D3, D4, D7). NOT REAL 12 (PV-12 D1, D4, D5; PV-25 D1, D3, D4; PV-26 D5, D6; PV-27 D1-D4).

Owner questions that rest on a claim now found NOT REAL, with the change made in the note: PV-12 Q2 (D1), PV-25 Q4 (D4). Their recommendations are unchanged. PV-27 Q1 cites the same reason as D2 in §4, but its recommendation rests on `hook.py` and is unchanged.

## Not checked

- No tests were run. The code was read with `git show b60f2b8b:<path>` and `git grep` at that SHA; PV-25 D2 and D5 are taken from triage fyq475 and were not re-read in this pass.
- Cross-note conflicts come from the notes' own citations; they were not re-derived.
- Threat model draft (`2026-12-v2-speech-threat-model-draft.md`) and `.collab` triage files were read only where a note cites them (threat model D5, D6, D8; triage fyq475, triage r56-v2claims).
- No web access. No personal data: repo paths only.
