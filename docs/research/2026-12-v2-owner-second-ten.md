# V2: the second ten owner decisions

Status: SHEET for the owner. Items 1 to 10 were ANSWERED by the owner on 2026-12-02 (the line under each item); the rest is not decided. The first ten (`2026-12-v2-owner-first-ten.md`) were answered on 2026-12-02 and are not repeated here. Each recommendation is quoted from the note named beside it. No recommendation is made in this sheet. Where a note gives none, the sheet says "none stated".

Base: worktree `v2note-am` at `c7638159`, written 2026-12-02. No code, tests or web access were used.

Sources: `2026-12-v2-critical-path.md` (steps 12 to 21, section 1 voice slice, section 4 owner questions), `2026-12-v2-owner-decisions-index.md` (decision table, ranking, C12 conflict), `2026-12-pv2-voice-capture-design-note.md` (section 13 and the O-list at its end), `2026-12-pv3-message-modality-design-note.md` (sections 7 and 8), `2026-12-pv5-tray-attention-design-note.md` (section 14), `2026-12-pv16-desktop-shell-probe-design-note.md` (section 10), `2026-12-p6-broker-reach-probe-runbook.md` (sections 1 and 5), `2026-12-v2-adr-amendment-proposals.md` (section 1.6), `2026-12-v2-owner-first-ten.md` (format). Owner answers read from `D:\Archeus\.collab\runs\owner-answers-r59.md`.

Cost labels: the index's three labels, `DECIDE FIRST`, `CHEAP` and `WAIT`. Where an item is not in the index's groups, the label is marked INFERRED.

Labels: PINNED = the sentence is quoted from a named note or the critical path. INFERRED = reasoning from those quotes, not checked on a machine.

Selection rule: open items (not answered on 2026-12-02) that gate the most steps of the critical path, counting the tray steps 12 to 21 and the voice slice's A1 gate, device and sidecar steps first. Q-P26 is answered (yes) and the tray may start before P26, so it is not on the list. Voice mission verbs are option B. OPEN-P6-ADMIN and the ADR §1.6 Q1 vs PV-3 O3 conflict are included: the second is folded into item 2 because the O8 answer is the text that has to match O3.

---

## Tray chain (critical path steps 12 to 21)

**1. Q-XR9-tray (OPEN-TEL-STEP18): does the shared telemetry gate cover the tray?**

Answered 2026-12-02: yes, the tray is covered by the same telemetry gate (Claude's suggestion, the notes gave none; the owner chose it).
- Note: critical path Part C, step 18, and section 4 "Owner questions" (Q-XR9-tray). Quote: "Whether the gate covers the tray is the open item Q-XR9-tray ... Not decided here." Same question as the index's OPEN-TEL-STEP18 row, which is outside the numbered set.
- Recommendation: none stated.
- Unblocks: step 18 (owner go-ahead for A3a), so steps 19 to 21 (tray credential, tray build, acceptance). [PINNED: step 18 "Needs also: the telemetry decision and its verification"; INFERRED: the chain waits on this answer only if the gate applies to the tray.]
- Cost: DECIDE FIRST (index, ranking rank 1).
- Probe or owner at the machine: if the gate applies, the verification needs a network capture on the owner's machine. Quote from the index (PV-14 §9 Q4): "yes, after owner is at the machine". [PINNED via index.]

**2. PV-3 O8: change ADR-0042 §7 and ADR-0050 §2 from "by voice alone" to "never by voice", with amendment proposal 1; this item also carries the conflict with ADR amendment §1.6 Q1.**

Answered 2026-12-02: amend ADR-0042 §7 and ADR-0050 §2 to "never by voice alone"; a confirm card needs a tap (matches option B). ADR amendment §1.6 Q1 says the same; index C12 is closed.
- Note: PV-3 §7 O8. Quote: "amend ADR-0042 §7 and ADR-0050 §2 from 'by voice alone' to 'never by voice' (threat model D1), together with proposal 1."
- Recommendation: "amend, with amendment proposal 1" (index row). The note's own wording above is the same change.
- Conflict (index C12, hard): PV-3 O3 was answered option B (card form from A1), against its recommendation A. ADR amendment §1.6 Q1 still reads: "Recommendation: A now, B only with XR-7." The O8 text has to match the O3 answer, so the owner decides both at this item.
- Unblocks: V2-A1 step 1, the A1 gate (PV-3 §8 item 0-1: "ADR text (O8) and proposal 1 §4a accepted or changed. Docs only."). The voice slice needs "O2, O3 and O8 decided" (critical path section 1). [PINNED.]
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated. The PV-3 §8 step is docs only. [PINNED.]

**3. Q-A1-7: voice device registration, pairing `input` parameter (a) or local owner action (b).**

Answered 2026-12-02: (b), a voice device created by a local owner action on the machine (Claude's suggestion).
- Note: PV-2 §13 Q-A1-7 (also the options text at PV-2 §3.4). Quote: "Options, none chosen here: (a) an `input` parameter on the pairing mint, ... (b) a voice device created by a local owner action on the machine, the way the launch URL is opened."
- Recommendation: none stated.
- Unblocks: W5 (voice device registration, 1 to 2 days), which the voice slice needs before the sidecar (W6). [PINNED: PV-2 §12 W5; INFERRED: the chain order from W5 to W6.]
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated for this choice.

**4. Q-A1-8: sidecar token storage (plaintext rejected; OS-protected store option).**

Answered 2026-12-02: OS-protected store, DPAPI or Credential Manager (Claude's suggestion). The read-only code check of the repo's existing store is still to do.
- Note: PV-2 §13 Q-A1-8. Quote: "Plaintext is not accepted here. An OS-protected store is an option (UNKNOWN whether the repo has one)."
- Recommendation: none stated.
- Unblocks: W6, the sidecar (6 to 10 days, PV-2 §12 W6), which sets the sidecar build. [PINNED.]
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: none stated. Whether the repo has an OS-protected store is not checked; that is a read-only code check, not a machine probe. [INFERRED from the UNKNOWN in the note.]

**5. Q-A1-1: activation source for A1, a key-state probe in the sidecar or other.**

Answered 2026-12-02: a key-state probe in the sidecar (matches rec).
- Note: PV-2 §13 Q-A1-1. Quote: "Recommendation: a key-state probe in the sidecar (recommended), which pulls a minimal hotkey forward from A3a and PV-5 into A1. Also the key itself."
- Recommendation: "a key-state probe in the sidecar (recommended)" (PV-2 §13). The index row reads "key-state probe".
- Unblocks: the A1 sidecar build (W6 includes "key probe"), and the hotkey that the tray's hotkey path needs (critical path section 1, step 21, says the tray hotkey needs A1). [PINNED: PV-2 §12 W6 and the critical path note on the tray hotkey; INFERRED: the link to the tray is the shared hotkey, which the note says it pulls forward.]
- Cost: DECIDE FIRST (index).
- Probe or owner at the machine: a key-state probe is part of A1 (PV-2 §3.3, quoted in the index conflict C9: "a key probe is required"). Owner at the machine: none stated.

**6. Q-A0c-1: does a B1-only report count as "A0c reported" for the tray, or must probe B2 run too?**

Answered 2026-12-02: yes, a B1-only report counts as "A0c reported" for the tray (Claude's suggestion).
- Note: critical path section 1, step 14, and section 4 (Q-A0c-1). Quote: "Whether an A0c report from B1 alone counts as 'A0c reported' is not stated in any note."
- Recommendation: none stated (critical path: "[INFERRED: not stated]").
- Unblocks: step 15 (A0c report scope) and step 18, whose prerequisite is "A0c reported" (critical path, doc §2 A3a). Also decides whether probe B2 is needed before the go-ahead. [PINNED for the step numbers; INFERRED for the B2 effect.]
- Cost: DECIDE FIRST (INFERRED; not in the index groups, because it is raised only in the critical path).
- Probe or owner at the machine: B2 is the window, microphone and Silero run. PV-16 §10 Q2 (as in the index): "yes for B1; B2 only with owner present". If B1 alone counts, B2 may not be needed for the tray. [PINNED for the quote; INFERRED for the consequence.]

**7. PV-16 Q5 and Q8: pass thresholds, and network capture on the scratch builds.**

Answered 2026-12-02: yes to both (matches rec).
- Note: PV-16 §10 item 5 and item 8. Quotes: Q5 "Recommendation: keep them; the probe may tighten them, not loosen them, without a new owner decision." Q8 "Recommendation: yes, it is cheap and the probe is the first place a shell's network shows."
- Recommendation: as quoted for each.
- Unblocks: step 12 (probe scope), which steps 14 (probe B1 pass lines) and 15 (A0c report) need. [PINNED: critical path step 12 lists Q5 and Q8.]
- Cost: CHEAP (index, both rows).
- Probe or owner at the machine: Q8 is a network capture run; the index quotes PV-14 §9 Q4: "yes, after owner is at the machine". [PINNED via index.]

**8. PV-16 Q3: binding and licence, PyQt6 (shipped) or PySide6 (survey).**

Answered 2026-12-02: PyQt6 for the probe; licence read before product choice (matches rec).
- Note: PV-16 §10 item 3. Quote: "Recommendation: PyQt6 for the probe, since the code uses it. Before any product choice, the owner or counsel reads the PyQt6 and QtWebEngine licences; this note does not state them."
- Recommendation: as quoted (PyQt6 for the probe; licence read before product choice).
- Unblocks: step 17 (tray toolkit and licence), which step 20 (tray build, product choice) needs. [PINNED: critical path step 17 "Unblocks: step 20 (product choice)".]
- Cost: WAIT (index).
- Probe or owner at the machine: none stated. The licence read is done by the owner or counsel, not by a probe. No web access was used here, so the licences are not read. [PINNED.]

**9. OPEN-P6-ADMIN: does the 2026-12-02 "no admin step" ruling bind the one-time owner creation of the P6 scratch account?**

Answered 2026-12-02: the one-time owner admin step is allowed; the no-admin ruling binds the product boundary only; runbook §5 unchanged (Claude's suggestion).
- Note: P6 runbook §5 (intro) and the owner ruling at `D:\Archeus\.collab\runs\owner-answers-r52.md` (2026-12-02 section, "native AppContainer ... no admin step"). Quote from the runbook: "Pre-run, once, by the owner (not by the probe): create a standard local scratch account (creating an account needs admin, so this is an owner step outside the probe) or use a clean Windows VM with a standard user."
- Recommendation: none stated. The index lists the options: "a clean Windows VM with a standard user, or another no-admin route".
- Unblocks: the P6 probe run. Q-MXC-1 was answered "defer, run probe P6 first", so P6 is the next step on that decision (the runbook: "P6 is the only probe that can move the choice"). The MXC route feeds V1 P20 (critical path R1, step 5). [PINNED: runbook line 15 and the Q-MXC-1 answer; INFERRED: the P20 effect.]
- Cost: DECIDE FIRST (INFERRED; the item is outside the numbered set and not labelled in the index).
- Probe or owner at the machine: the pre-run step is the owner's (quoted above). Whether the owner must be present for the run itself is not stated in the part of the runbook read. [PINNED for the pre-run; not stated for the run.]

**10. PV-5 Q1: tray as a separate process with no WebEngine, or the tray in the window process.**

Answered 2026-12-02: separate process (matches rec).
- Note: PV-5 §14 Q1. Quote: "Tray as a separate process with no WebEngine (default), or the tray in the window process as today?"
- Recommendation: "separate process" (default; index row). The PV-5 §3 text builds it as "One small process, `archeus-tray`, separate from the window."
- Unblocks: step 20 (tray build shape), which the critical path builds as a separate process. The shipped shell puts the tray in the window process (`claude_sessions/gui_qt.py:198` and `:242`), so the answer changes the build. [PINNED: critical path step 20; INFERRED: the size of the change if the answer is "as today".]
- Cost: WAIT (index).
- Probe or owner at the machine: none stated. Probe B1 already tests the tray-only layout (PV-16 §5 B1). [PINNED.]

---

## Answer in one line each

Reply "accept all" to take every quoted recommendation below, or name the ids you change. Items with "none stated" need the owner's own pick.

- Q-XR9-tray (OPEN-TEL-STEP18): none stated. Owner picks whether the gate covers the tray.
- PV-3 O8 (with the ADR §1.6 Q1 conflict): amend ADR-0042 §7 and ADR-0050 §2 to "never by voice", with proposal 1; the text must match the O3 option B answer.
- Q-A1-7: none stated. Owner picks (a) pairing `input` parameter or (b) local owner action.
- Q-A1-8: none stated. Owner picks the sidecar token store (plaintext rejected).
- Q-A1-1: a key-state probe in the sidecar (recommended).
- Q-A0c-1: none stated. Owner says whether a B1-only report counts as "A0c reported".
- PV-16 Q5: keep the PV-5 §11 budgets as pass lines; the probe may tighten, not loosen.
- PV-16 Q8: yes, network capture on scratch builds, non-loopback destinations reported.
- PV-16 Q3: PyQt6 for the probe; licence read before product choice.
- OPEN-P6-ADMIN: none stated. Owner picks a route for the scratch account (clean VM with a standard user, or another no-admin route).
- PV-5 Q1: separate process (default).

---

## Left out

- PV-5 Q2 to Q4 (CHEAP): tray at sign-in, poll only, 30 s. The critical path already builds the poll at 30 s and no sign-in start. Not a blocker.
- PV-5 Q5 (hotkey hold or toggle, CHEAP): tray hotkey needs A1 anyway. Note C9 records a hold-versus-toggle tension; not ranked.
- PV-5 Q6 to Q8, Q12, Q13: toasts while locked, quiet hours, opt-out and budget numbers. Step 21 acceptance and A3b, not a gate for step 18.
- PV-14 Q2, Q3, Q6, Q7 (CHEAP): proof-run details. Q3 (no `otel_enabled` proof run) sits next to item 1 and was left out as a detail of the same gate.
- PV-16 Q6 (shell origin, loopback only) and Q7 (Silero vendoring, probe-only): CHEAP. Q6 is a shell detail; Q7 is the B2 voice runtime.
- PV-2 Q-A1-2 to Q-A1-4, Q-A1-10 to Q-A1-12, Q-A1-14 (CHEAP): review, thresholds, retention, logs, Italian, VAD. Not on the chain's gating steps, or they are set later by A0a.
- PV-2 Q-A1-5, Q-A1-6, Q-A1-13 (WAIT): thresholds and the Windows speech baseline, set from the A0a report.
- PV-2 Q-A1-9 (sidecar packaging, WAIT): affects W6 shape only after items 3 and 4.
- ADR amendment §2.7 Q1 to Q4 (DECIDE FIRST for PV-20 P2 and P6): the runbook says "P6 comes first among the blockers" (quoted in the runbook at line 15, from amendment Part 2.6). They follow P6, so they wait for item 9.
- PV-13 Q5 (node built-in tools outside a sandbox, DECIDE FIRST): V2-A4 and A5, not on the chain.
- PV-4 Q-A2-1 (XR-8), Q-A2-2, Q-A2-11, OPEN-PV4-WORD and the rest of PV-4: V2-A2, not on the chain. The ADR-0050 §4 text (Q-A2-11) is noted under item 2.
- ADR amendment §1.6 Q2 to Q4: V2-A2 items.
- PV-21 Q1 to Q9 and PV-12, PV-25 to PV-28: V1.x or later phases, not on the chain.
- Index rank 3 and 4 items (PV-20 boundary, XR-8): covered under the MXC items and V2-A2.

---

## Not verified

- The index counts (129 numbered and the outside-set rows) were taken as written; not re-counted.
- The PV-3 O8 note line was read at `2026-12-pv3-message-modality-design-note.md` line 155; the "amend, with amendment proposal 1" recommendation is the index's wording, not re-read in PV-3 §7 beyond that line.
- The ADR amendment §1.6 Q1 text was read at `2026-12-v2-adr-amendment-proposals.md` line 90.
- The Q-A1-7 and Q-A1-8 quotes are PV-2 §13 lines 337 and 338. The note gives no recommendation on either; this is read from the text.
- The P6 runbook §5 quote was read at line 82. The run-time presence of the owner was not located beyond the pre-run step.
- Q-XR9-tray and Q-A0c-1 have no note recommendation. Their cost labels are INFERRED (Q-A0c-1 is not in the index; Q-XR9-tray is rank 1 in the index).
- The OPEN-P6-ADMIN cost label is INFERRED.
- The "PV-14 Q4 owner at the machine" quote comes from the index's ranking note, not from PV-14 §9 read in this run.
- PyQt6, QtWebEngine and Silero licences were not read (no web access).
- The repo's OS-protected token store (item 4) was not checked in code.
- Code line citations (`gui_qt.py:198` and `:242`) were taken from the critical path and not re-checked here.
- Critical-path step sizes and durations are as the notes give them; not repeated as dates.

## Denied tool calls

None.
