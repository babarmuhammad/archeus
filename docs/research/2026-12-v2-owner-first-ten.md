# V2: the first ten owner decisions

Status: SHEET for the owner. Items 1 to 10 were ANSWERED by the owner on 2026-12-02 (the line under each item); the rest is not decided. Each recommendation is quoted from the note named beside it. No recommendation is made in this sheet. Where a note gives none, the sheet says "none stated".

Base: worktree `v2note-z` on `origin/archeus-v1-rearchitecture` at `b4d9572c`, written 2026-12-02. No code, tests or web access were used.

Sources: `2026-12-v2-owner-decisions-index.md` (decide-first ranking and decision table), `2026-12-v2-critical-path.md` (steps 12 to 21, section 2 table, R1 to R6, owner questions), `2026-12-q-mxc-1-decision-brief.md` (sections 2 and 3), `2026-12-p6-broker-reach-probe-runbook.md` (sections 2, 5 and 7), `2026-12-pv16-desktop-shell-probe-design-note.md` (section 10), `2026-12-pv5-tray-attention-design-note.md` (section 14), `2026-12-pv14-telemetry-verification-design-note.md` (section 9), `2026-12-pv2-voice-capture-design-note.md` (section 13), `2026-12-pv3-message-modality-design-note.md` (section 7).

Cost labels: the sheet uses only the index's three labels, `DECIDE FIRST`, `CHEAP` and `WAIT`. Each entry then says in plain words whether a probe is needed and whether the owner must be at the machine, quoting the note where it says so.

Selection rule: tray chain first (critical path step order), then voice items from the index's decide-first ranking that carry a note recommendation, then one item outside both chains. Left-out items are listed at the end.

---

## Tray chain (critical path steps 12 to 21)

**1. Q-P26: may the tray (V2-A3a) be built before the V1 gate P26?**

Answered 2026-12-02: yes, the tray may be built before P26. The notes gave no recommendation; "yes" was Claude's suggestion, and the owner chose it.
- Note: critical path R4 (owner question Q-P26). Quote: "Whether the tray ... may be built before P26 is an owner call. Until it is made, step 18 waits for step 11."
- Index row: `Q-P26` in "Questions raised outside the numbered set" (owner decisions index). It has no index number and no group.
- Recommendation: none stated.
- Unblocks: step 18 (owner go-ahead for A3a), so steps 19 to 21 (tray build and first usable slice).
- Cost: owner decision. Probe: none named in the critical-path note. Owner at the machine: none stated; it is a go-ahead, not a run.

**2. PV-16 Q1, Q2, Q9: probe scope (vehicle, machine and time, target server).** One decision in index rank 9 and critical path step 12.

Answered 2026-12-02: Q1 B (matches rec); Q2 yes for B1, and B2 only with the owner at the machine (matches rec); Q9 `archeus/api` with an observe-only device token (matches rec).
- Note: PV-16 §10 items 1, 2 and 9.
  - Q1 vehicle. Quote: "Recommendation: B. Reason: A cannot answer Q3 (§4)."
  - Q2 machine and time. Quote: "Recommendation: yes for B1 (low load), and for B2 only after the owner is at the machine."
  - Q9 target server. Quote: "Recommendation: `archeus/api`, with an `observe`-only device token."
- Unblocks: step 14 (probe B1) and step 15 (A0c report), and the A3a shell choice (index rank 9).
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: a probe is needed (B1 and B2 runs). B2 needs the owner at the machine; PV-16 §10 item 2: "for B2 only after the owner is at the machine". B1 is not said to need the owner present.

**3. PV-16 Q4: hotkey collision, fail closed or silent.**

Answered 2026-12-02: fail closed, with a visible error (matches rec).
- Note: PV-16 §10 item 4. Quote: "Recommendation: fail closed with a visible error, because a silent failure looks like a working hotkey." Its reason cites "F4, T6".
- Unblocks: the step 14 pass line (critical path, section 2). PV-16 also cites T6 (threat draft) as the reason. The link to the step 16 threat entry is INFERRED from that citation.
- Cost: CHEAP (index).
- Probe or owner at the machine: a probe is needed. The collision test in probe step 14 is what the answer sets (critical path step 14; PV-16 §10 item 4). Owner at the machine: not stated for this question.

**4. PV-5 Q11: new pairing for an `observe`-only tray credential.**

Answered 2026-12-02: yes, a new observe-only pairing; the owner confirms the flow (matches rec).
- Note: PV-5 §14 Q11. Quote: "(default: yes, and the owner confirms the flow)".
- Unblocks: steps 16 (threat entry for the tray token), 19 (credential build) and 20 (tray build).
- Cost: DECIDE FIRST (index, rank 8). Whether a new pairing flow is needed is unchecked (PV-5 §2.4; critical path step 13).
- Probe or owner at the machine: neither stated. The note asks the owner to confirm the flow; it does not say the owner must be at the machine.

**5. XR-9: telemetry gate form, and whether Archeus-launched sessions count (PV-14 Q1 and Q5).** Index rank 1.

Answered 2026-12-02: the harness counts as a component (PV-14 Q1, matches rec); uniform gate (a) (PV-14 Q5, matches rec).
- Note: PV-14 §9 Q1 and Q5.
  - Q1 component. Quote: "Recommendation: yes. The harness (Claude Code) is the first component to be proven, because Archeus launches it on the owner's machine."
  - Q5 gate form. Quote: "Recommendation: uniform (a). Reason: §4 gate form; four named projects would otherwise get four rules."
- Unblocks: V2-A1, A2, A4, A5 (layer doc §4 XR-9 line). For the tray it is open: the index says V2-A3a is covered "through the shared gate"; critical path calls this Q-XR9-tray, and no note answers it.
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: a probe is needed for the harness, the first component to be proven (PV-14 §9 Q1: "the first component to be proven, because Archeus launches it on the owner's machine"). The owner at the machine is needed for the network capture: PV-14 §9 Q4, "yes, after the owner is at the machine" (Q4 is CHEAP in the index; cited here as the proof-run step).

## Voice next

**6. XR-4: speech placement (A, B or C) and raw-audio retention.**

Answered 2026-12-02: placement A, no raw-audio retention (matches rec).
- Note: PV-2 §13. Quote: "**XR-4**: placement (A, B or C) and raw-audio retention. This note recommends A and no retention."
- Unblocks: V2-A1 (critical path voice slice). No tray step.
- Cost: DECIDE FIRST (index, rank 2). Index Conflict C1: PV-2 and PV-4 describe the sidecar's "Option A" differently.
- Probe or owner at the machine: none stated in the quoted line. The benchmark (A0a) is a separate step and was not checked here.

**7. XR-7: modality timing, nullable field in V1 (a) or with V2-A1 (b).**

Answered 2026-12-02: (b), with V2-A1 (matches rec).
- Note: PV-2 §13. Quote: "**XR-7**: timing. Recommendation (b), with A1."
- Unblocks: V2-A1 and the PV-3 Core work (index rank 5). Under (b) nothing voice lands in V1.
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated in the quoted line.

**8. PV-3 O2: voice trust anchor (`Device.input` plus a separate voice-only device rule).**

Answered 2026-12-02: `Device.input` plus the separate voice-only device rule (matches rec).
- Note: PV-3 §7 O2. Quote: "Recommendation: `Device.input` plus the separate-device rule."
- Unblocks: V2-A1 steps 2 to 4 (index rank 7). Covers the trust-anchor half only; PV-2 Q-A1-7 and Q-A1-8 (device registration, token storage) have no note recommendation and are left out.
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated in the quoted line.

**9. PV-3 O3: voice mission verbs (option A, none, or option B, card form from A1).**

Answered 2026-12-02: option B, the card form from A1 (differs from the note's recommendation, option A).
- Note: PV-3 §7 O3. Quote: "Option A: no mission-changing verb from voice until a later decision (recommended now, per proposal 1 §1.6)."
- Unblocks: V2-A1 (bounds it; PV-3 §8 step 3) and V2-A2 through the ADR-0050 §4 amendment (index rank 6).
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated in the quoted line.

## Outside both chains

**10. Q-MXC-1: MXC or AppContainer for the V2 sandbox.**

Answered 2026-12-02: defer; run probe P6 first (matches rec). ADR-0053 and the 2026-12-02 AppContainer ruling both stay parked.
- Note: MXC decision brief §3. Quote: "Recommend **C now, with P6 run first**."
- Option C, brief §2 column C: "Defer until native MXC execution is enabled. Keep the ruling as the target, keep PV-20 on hold, no new decision until native MXC runs."
- What accepting C does: it holds PV-20 and V2-A4 and A5. It releases nothing. The brief says rows 529 (V2-A2) and 530 (V2-A3a) "do not depend on PV-20 ... so they stay open under every option". Then "Decide A or B only after P6" (brief §3).
- The P6 run (runbook §7 maps outcomes to Q-MXC-1) needs the owner's pre-run step: a scratch account, which needs admin (runbook §5 intro). The MXC pins are UNSET (runbook §2, and `mxc_pins.json:4-17` as cited there).
- Cost: DECIDE FIRST (index, PV-13 reconciliation row).
- Probe or owner at the machine: a probe is needed, the P6 run ("Recommend **C now, with P6 run first**"). The owner must do a pre-run step: the runbook says "Pre-run, once, by the owner (not by the probe): create a standard local scratch account (creating an account needs admin...)" (runbook §5). Whether the owner must be at the machine for the run itself is not stated in the part read.

---

## Answer in one line each

Reply "accept all" to take every recommendation below, or name the ids you change.

- Q-P26: none stated in the critical path. Owner picks.
- PV-16 Q1: B
- PV-16 Q2: yes for B1; B2 only with the owner at the machine
- PV-16 Q9: `archeus/api` with an `observe`-only device token
- PV-16 Q4: fail closed, with a visible error
- PV-5 Q11: yes, and the owner confirms the flow
- XR-9 (PV-14 Q1): yes, the harness counts as a component
- XR-9 (PV-14 Q5): uniform gate (a)
- XR-4: A, and no raw-audio retention
- XR-7: (b), with V2-A1
- PV-3 O2: `Device.input` plus the separate-device rule
- PV-3 O3: option A, no mission verb from voice
- Q-MXC-1: C now, with P6 run first (C holds PV-20 and releases nothing)

---

## Left out

- Index rank 3, PV-20 Windows boundary (ADR amendment §2.7 Q1 to Q4): not on the tray or voice chain (critical path R1). Its live decision is Q-MXC-1, which is in the ten.
- Index rank 4, XR-8 interruption scope (PV-4 Q-A2-1): holds V2-A2 and PV-11 only. The critical path section 2 table gives 0 tray and 0 voice-A1 steps.
- Index rank 6 remainder, PV-4 Q-A2-11 (ADR-0050 §4 amendment text): V2-A2 only.
- Index rank 7 remainder, PV-2 Q-A1-7 and Q-A1-8 (device registration, sidecar token storage): "none stated" in PV-2 §13. Rank 7 blocks two voice steps, more than O3 (one); O3 is in the ten because it has a note recommendation and bounds A1.
- Index rank 9 members PV-14 Q4 and PV-16 Q8: CHEAP, dropped by the index.
- PV-16 Q3 (PyQt6 or PySide6; licence read first): WAIT, and the licence was not read (see Not verified). It is the next candidate after the ten.
- Q-A0c-1 (does a B1-only report count as "A0c reported"): no note recommendation.

---

## Raised since this sheet was written

Open items recorded after this sheet was written. Labels and full text are in `2026-12-v2-owner-decisions-index.md`, section "Questions raised outside the numbered set". The ten above are unchanged and in the same order. Nothing here is decided. "Touches" is a reading of the notes, not a checked dependency.

- **OPEN-TEL-STEP18** (critical path step 18, telemetry prerequisite): touches item 5 (XR-9 gate). Same question as Q-XR9-tray.
- **OPEN-PV5-ESTOP** (PV-5 §12, tray e-stop vs observe-only credential): touches item 4 (tray credential entry, observe-only scope).
- **OPEN-PV5-ESTOPNOTE** (PV-5 §6, e-stop toast from events): touches item 4 (a tray event read needs a credential; its scope was not checked) and item 1 (A3a go-ahead).
- **OPEN-PV4-CRED** (PV-4 §3, TTS sidecar credential boundary): touches item 6 (XR-4 placement, the sidecar Option A at issue) and item 8 (the paired device token the sidecar holds, per PV-2 §3.1 as the note quotes it).
- **OPEN-PV5-RESUME** (PV-5 §10, silent items after resume): none of the ten directly. It sits in the tray build (steps 19 to 21), which item 1 gates.
- **OPEN-PV5-SINCE** (PV-5 §7, same-timestamp identity): none of the ten.
- **OPEN-PV4-WORD** (PV-4 §5, oversized word): none of the ten.

---

## Not verified

- Index counts (129 questions) and the index ranking were taken as written; not re-counted.
- Critical-path step sizes and INFERRED durations are not repeated here.
- The step 16 link for PV-16 Q4 is INFERRED (see entry 3).
- Q-XR9-tray (does the shared gate cover the tray) is open in the notes; no note answers it.
- Whether the tray needs a new pairing flow (step 13) is unchecked (PV-5 §2.4).
- PyQt6 and pystray licences were not read (no web access). Relevant to PV-16 Q3, which is left out.
- Code line citations in the notes were not re-checked against the code.
- The "touches" readings in "Raised since this sheet was written" are read from the notes' text, not from code or the critical path's step table. The Codex options quoted there are the notes' own quotes and were not checked.
- The sheet's base line (`v2note-z` at `b4d9572c`) was not changed. The worktree this update was made in is at `58abff67`.
- Probe and owner-at-machine lines come from the quoted lines (PV-16 §10 items 2 and 4, PV-14 §9 Q1 and Q4, PV-5 §14 Q11, runbook §5, critical path step 14 and R4, PV-2 §13 and PV-3 §7 as quoted in the sheet). Quotes for PV-16, PV-14, PV-5, the runbook and critical path steps 14 and R4 were checked against their source lines. Quotes for PV-2 §13, PV-3 §7 and PV-4 §14 are as the sheet gives them and were not re-read. Where a line says "none stated", the rest of that note section was not read.

## Denied tool calls

None.
