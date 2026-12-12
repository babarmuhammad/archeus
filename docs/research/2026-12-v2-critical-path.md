# V2 critical path: the shortest chain to a first usable slice

Status: research note, planning only. Q-P26 is DECIDED 2026-12-02 (yes; marked below); nothing else here is decided, and nothing here is a go-ahead.
Base: `origin/archeus-v1-rearchitecture` at `3314796f`, read 2026-12-02. No web access was used.
Refreshed at `d42384b2` against the owner decisions index as fixed at `cb36290f` (decide-first
ranking, section 2) and the seam checks at `4c146ffc` (lane L4, section 3).
No code, tests or dependencies were changed.

Tags: **[doc]** a fact stated in a named note or the V2 doc (section cited); **[plan]** a fact
from `ARCHEUS_V1_REARCHITECTURE_PLAN.md` (line cited); **[run]** a fact read in the code during
this run; **[INFERRED]** reasoning from cited facts, not checked on a machine.

Names: "V2-A1" and so on are V2 phases [doc §2]. "Probe B1" and "probe B2" are the two scratch
processes of the desktop shell probe [PV-16 §4]. "Step n" is a numbered step in section 1.

---

## 0. The answer

The graph reaches **tray attention (V2-A3a, tray only)** first. Voice capture (V2-A1) needs more
owner decisions, more V2 build and two research reports that have not been run. Both slices wait
for the same V1 gate, **P26**; the tray no longer does: the owner allowed it before P26 (Q-P26,
2026-12-02, owner-answers r59 line 43), so it saves V1 calendar time as well as owner decisions
and V2 build.

The chain in one line:
steps 3 to 11 (P20, P21, P22, P23, P24, P25, P25.5, P26, the V1 gate) run in sequence; steps 12 to
17 (probe scope, tray credential, probe run, A0c report, threat entry, toolkit) run in parallel
now, because research phases may run before P26 [doc §2, lines 99-102]; then steps 18 to 21 (owner
go-ahead, tray credential build, tray build, acceptance) give the first usable slice.

Why the tray comes before voice, in two lines:
- **Tray (V2-A3a):** needs the A0c report, the tray credential decision, a threat-model entry
  and the owner go-ahead [doc §2 A3a; doc §2 rules 1-4]. P26 is not needed first: Q-P26 DECIDED 2026-12-02 (yes; earlier text: needs P26).
- **Voice (V2-A1):** needs P26, the A0a report (its licence conflicts are open and no benchmark has
  run), XR-4, XR-7, XR-9, the voice device decisions (O2, O3, O8), the PV-3 Core work and the
  sidecar [doc §2 A1; doc §4; PV-2 §11 and §12; PV-3 §8].

---

## 1. The chain

Sizes are S, M or L. Where a note gives an effort, it is cited; otherwise the size is marked
**not sized** and an INFERRED size is given. No dates.

### Part A. V1 gate (wall-clock path, owned by V1 phases)

**1. P19.5: done.** Exited 2026-10-05 at the user's sign-off [plan line 1125]. P20 depends on it
explicitly [plan line 1144; doc §0 sequencing]. Nothing to do.

**2. ADR-0021 answered for one harness.**
- Needs: nothing else. The ADR text was not read in this run.
- Who: owner or the ADR owner [INFERRED].
- Size: not sized (INFERRED S to M).
- Unblocks: step 4. PV-19 is `blocked (ADR-0021)` [doc §5 PV-19 row; plan line 1188].

**3. P20 build: PV-10 and PV-22.**
- What: PV-10 builds the ADR-0049 rule (spawn flags, opt-in, inventory, exit-code-2 deny).
  PV-22 builds the ADR-0052 tool removal (`--tools` from action classes, `mcp__*` deny, never
  `--allowedTools`) [doc §5 PV-10, PV-22 rows; doc §1 items 1, 2, 5].
- Needs: step 1 (done). The decisions are already made: XR-1 (ADR-0049) and XR-14 (ADR-0052)
  [doc §0, §4].
- Who: builder cards (V1).
- Size: not sized (INFERRED L).
- Unblocks: steps 4 and 5.

**4. PV-19 observed run.** One real execution per settings source. The inventory must match the
flags, the login must survive or the fallback must be shown, and exit 2 and halt must be observed
[doc §5 PV-19 row].
- Needs: steps 2 and 3.
- Who: a probe run. The note does not say which machine [INFERRED: the owner's machine].
- Size: M (INFERRED).
- Unblocks: step 5.

**5. P20 acceptance (G6).** ADR-0051 boundary tests and threat-model entries; PV-10 and PV-22
tests; no High finding open [doc §0 XR-13; doc §10 graph; plan line 1190].
- Needs: steps 3 and 4.
- Who: builder cards plus owner review.
- Size: M (INFERRED).
- Unblocks: step 6. P21 slices that touch no isolation, credential or auth code may be built
  earlier under the 2026-10-19 amendment, but P21 cannot be declared complete before P20 [plan
  lines 1225-1226].

**6. P21, observability views.** Depends: P20 [plan line 1193]. Size: not sized. Unblocks step 7.

**7. P22, legacy capabilities into Core.** Depends: P21 [plan line 1232]. Size: not sized.
Unblocks step 8.

**8. P23, acceptance program.** Depends: P22 [plan line 1270]. Size: not sized. Unblocks step 9.

**9. P24, whole-application security audit.** Depends: P23 [plan line 1290]. Size: not sized.
Unblocks step 10.

**10. P25 documentation, and P25.5 legacy context migration.** P25 depends on P24 [plan line
1352]. P25.5 depends on P22 to P25 [plan line 1411]. Whether P26 needs P25.5 is not stated in the
text read; INFERRED yes, because P26 verifies the whole V1 state [plan line 1434].
- Size: not sized. Unblocks step 11.

**11. P26, V1 release gate.** A release authorisation that verifies the whole V1 state after P24 and
P25 [plan line 1434]. Every V2 production phase starts after it [doc §2 shared gates; PV-2 F2].
Size: not sized (the plan §34 text was not read).

Note for the owner: the V1 side of this chain is the remaining V1 phases, not V2 work. No V2 probe
shortens it.

### Part B. Research and decisions (can start now; no production go-ahead needed)

Research phases may run at any time, including before P26 [doc §2, lines 99-102]. Production phases
need the four conditions in doc §2, and rule 4 is the owner's go-ahead.

**12. Decide the A0c probe scope.**
- What: vehicle (B, two scratch processes, or A, the shipped shell), machine and time, probe
  target server (`archeus/api` with an observe-only device token, or `claude_sessions/gui.py`),
  hotkey collision mode (fail closed or silent), pass lines, network capture [PV-16 §10 Q1, Q2,
  Q4, Q5, Q8, Q9; PV-14 §9 Q4].
- Needs: the PV-16 recommendations are PROPOSED; the owner answers.
- Who: owner.
- Size: S (owner time).
- Unblocks: steps 14 and 15.
- Note: Q9 is DECIDE FIRST in the index table and is rank 9 in the index ranking since
  `cb36290f` [index decision table, PV-16 Q9 row; index "Decide first" rank 9]. Q4 and Q8 are
  CHEAP in the index table and not ranked; they stay in this step's scope [index decision table,
  PV-16 Q4 and Q8 rows].

**13. Decide the tray credential.** An observe-only device token for the tray, and the pairing flow
that mints it [PV-5 §14 Q11; PV-5 §12 item 1; threat draft D3].
- Needs: nothing else. Whether a new pairing flow is needed is unchecked [PV-5 §2.4].
- Who: owner.
- Size: S for the decision. The build (step 19) is not sized.
- Unblocks: steps 16, 19 and 20.

**14. Run probe B1: tray only.** No window, no web engine.
- What: idle CPU and wake-ups over 30 min, working set, `RegisterHotKey` collision (a second
  process must fail), no microphone open [PV-16 §5 B1, §8 items 1-4, 7-9; PV-5 §11].
- Needs: step 12 answers; a probe token that holds `observe` only. PV-16 §5 says the test Core mints
  it, so this run does not wait for step 13 [doc/PV-16 §5]; the heavy-load check before each run
  [global rule; PV-16 §5].
- Who: probe run on the owner's consumer Windows machine, scratch build, one run at a time [PV-16
  §10 Q2; PV-5 §13 step 1].
- Size: M (PV-5 §13 step 1: 3 to 5 days, plus the machine).
- Unblocks: step 15. Pass line for the tray: the B1 pass lines alone (DECIDED, Q-A0c-1 below).
- Probe B2 (window; Q1 microphone permission and Q2 Silero under a test CSP) is not part of this
  step. PV-16 §4 says to run B2 only if B1 passes, and Q1 and Q2 serve the window and voice option B
  [PV-16 §3, §4]. Whether an A0c report from B1 alone counts as "A0c reported" is not stated in any
  note [INFERRED; owner question Q-A0c-1 below]. DECIDED 2026-12-02 (Q-A0c-1, Claude's suggestion): a B1-only report counts for the tray; B2 is not a prerequisite for the tray.

**15. A0c report.** A dated report under `docs/research/` with numbers, PIDs, machine class and one
verdict per question [PV-16 §5, last paragraph].
- Needs: step 14.
- Who: docs.
- Size: S.
- Unblocks: step 18 (the A3a prerequisite "A0c reported", doc §2 A3a).

**16. Accept the threat-model entry for the tray and its token.** Threat entries T5 (shell token)
and T6 (hotkey); decisions D3 and D8 [threat draft §4, §5]. T6 says the A0c collision answer is
unknown, so step 14 must come first.
- Needs: steps 13 and 14.
- Who: owner.
- Size: S.
- Unblocks: step 18 (the threat-entry rule, doc §2 rule 3).

**17. Pick the tray toolkit and read its licence.** PyQt6 (the shipped binding), pystray (LGPLv3,
last release 2023-09-17, per PV-5 §3) or ctypes [PV-16 §10 Q3; PV-16 §9 item 1; PV-5 §3].
- Needs: the licence reads. The note says the PyQt6 licence was not read [PV-16 §9 item 1]. This
  run had no web access, so the read is not done here.
- Who: owner, with licence facts from a later run.
- Size: S.
- Unblocks: step 20 (product choice).

### Part C. Tray build (after P26)

**18. Owner go-ahead for A3a.** Needs: steps 15, 16, 17. Step 11 is dropped: Q-P26 DECIDED 2026-12-02 (yes). Earlier text: Needs: steps 11, 15, 16, 17. "Approval of this plan is not a
go-ahead" [doc §2, line 109]. Who: owner. Size: S. Unblocks step 19.
- **Telemetry prerequisite (DECIDED 2026-12-02: the gate covers the tray; Claude's suggestion, owner chose it; earlier heading "added; open, not decided here").** Needs also: the telemetry decision and
  its verification. The layer doc says, under "Every production phase also carries the shared
  gates": "telemetry off and verified (XR-9's answer, once decided)" [`ARCHEUS_V2_ASSISTANT_LAYER.md`
  §2, lines 111-114]. V2-A3a is a production phase [layer doc line 187]. The decision is XR-9's
  answer as applied to the tray; the verification is the PV-14 telemetry-off proof and network
  capture [`2026-12-pv14-telemetry-verification-design-note.md` line 17]. Neither is in the chain
  above, and the table row at line 225 makes tray coverage conditional. The XR-9 phase line
  (`ARCHEUS_V2_ASSISTANT_LAYER.md` line 466) lists A1, A2, A4 and A5 only, which is why the question
  is open. Whether the gate covers the tray is the open item Q-XR9-tray (line 343 of this note; rank
  1 in `2026-12-v2-owner-decisions-index.md`; first-ten sheet item 5). Not decided here.

**19. Tray credential built (only if step 13 says a new pairing flow).** Observe-only token; a test
that it carries exactly `observe` [PV-5 §11 credential-scope row]. Who: builder card. Size: S to M
(INFERRED; not sized in the notes). Unblocks step 20.
- This step exists because of a contradiction. The V2 doc says the tray "needs nothing else" [doc
  §2 A3a, line 190]. PV-5 says it needs the credential decision [PV-5 §2.4, §12 item 1, §14 Q11,
  and "Changes this note asks for in the plan"].

**20. A3a tray build.** A separate small process with no web engine (PV-5 §3, default Q1); poll
`GET /v1/attention` and `GET /v1/status` every 30 s with ±10 % jitter (PV-5 §4); fixed-word toasts
keyed by kind and reason code, never free text (PV-5 §6); single instance; sign-in start only if
the owner says so (PV-5 §14 Q2; DECIDED 2026-12-02: sign-in start yes; a Core start is also allowed by the owner, but no launcher path is designed: OPEN-PV5-STARTCORE). No Core change [doc §2 A3a; PV-5 §1]. The shipped shell puts the
tray in the window process (`claude_sessions/gui_qt.py:198` and `:242`), so the split is new work
[run; PV-16 §9 item 3].
- Needs: steps 18, 19, and step 17 for the toolkit.
- Who: builder cards with disjoint files.
- Size: M (PV-5 §13 step 3: 1 to 2 weeks, INFERRED).
- Unblocks: step 21.

**21. Tray acceptance and evidence: the first usable slice.** PV-5 §11 tests run on the owner's
consumer machine: idle CPU, wake-ups, working set, handles, network (loopback only), toast content
with fixtures, toast dedup, Core down, token expiry, credential scope [PV-5 §11; V2 §2 A3a
evidence].
- Needs: step 20.
- Who: test run on the owner's machine under the heavy-load check.
- Size: S.
- Unblocks: the first usable slice: the tray shows approval and mission state with fixed-word
  toasts, and no voice is involved.
- What the slice unblocks on the chain: nothing else. The tray hotkey needs A1 [PV-5 §13 step 4],
  and spoken Attention needs A2 [doc §2 A3b]. So the tray slice is an end point for this chain.

**Voice slice, for comparison (not on the chain).** After P26 it needs: the A0a report with the
Parakeet and Silero licence conflicts closed [doc §1 item 13; A0a survey §5, §3]; XR-4, XR-7, XR-9
decided; O2, O3 and O8 decided [PV-3 §7]; PV-3 Core work (about 3 to 5 days, plus route work of 2 to
3 days and device registration of 1 to 2 days, all INFERRED from PV-2 §12 W3 to W5); the sidecar
(6 to 10 days, PV-2 §12 W6); acceptance (3 to 4 days, W7) and the telemetry proof (1 to 2 days,
W8). PV-2 §12 puts the whole after P26 at about 3 to 5 weeks plus the A0a benchmark (4 to 8 days).

---

## 2. The nine decide-first decisions

The nine are the index's ranked "Decide first" entries, ranks 1 to 9, in the index's own order, as
fixed at `cb36290f` [index, "Decide first"]. Each is checked against the notes. The "tray steps"
column lists the chain steps in section 1 that wait for that decision; it does not count the
decision's own step. The voice column lists the voice steps the notes name. Zero is a valid answer.
Only two of the nine block tray steps (ranks 8 and 9), and rank 1 may block one (step 20). Ranks 2
to 7 block no tray step; they block voice, V2-A2, A4 or A5 only.
Decisions outside the nine that the tray chain needs are listed after the table.

| Rank | Decision (index) | Index says it blocks | What the notes say | Tray steps | Voice steps | Verdict |
|---|---|---|---|---|---|---|
| 1 | XR-9 telemetry gate form (PV-14 Q1, Q5) | V2-A1, A2, A4, A5; V2-A3a through the shared gate (fixed at `cb36290f`) | XR-9 says "before the first adoption (A1, A2, A4, A5)" [doc §4 XR-9]. The shared gate says telemetry off and verified for every production phase [doc §2 shared gates]. PV-14 §5 lists the gated phases as A4 and A5 only [PV-14 §5, Q3 row]. PV-14 Q1 counts an Archeus-launched session as a component; the tray launches no session. | 0 or 1 (step 20, if the shared gate covers the tray) | A1 and later | The index now lists V2-A3a through the shared gates that the index cites from the layer doc §2 (fixed at `cb36290f`); the XR-9 phase line in §4 lists A1, A2, A4, A5 only. The tray case rests on the shared-gate reading. **Owner confirms** (Q-XR9-tray). |
| 2 | XR-4 speech placement and raw-audio retention (PV-2 register; speech input only: TTS output placement is PV-4 Q-A2-5, parked as Q299) | V2-A1; "through the sidecar" also V2-A2 and V2-A3b; V2-A3a for the hotkey only | XR-4 blocks A1 [doc §4 XR-4]. The tray needs A0c only; the tray hotkey needs A1 [doc §2 A3a, line 191]. | 0 | A1 (PV-2 §3.2) | Fixed at `cb36290f`: the index now lists A3a for the hotkey only, which is outside the tray slice. |
| 3 | PV-20 Windows boundary (amendment §2.7 Q1 to Q4; PV-13 §6) | V2-A4, A5; PV-6, PV-7 | PV-20 is required before A4 and A5 [doc §5 PV-20]. The brief says the PV-4 and PV-5 rows do not depend on PV-20 [Q-MXC-1 brief §2]. | 0 | 0 | Not on this chain. Risk R1 (section 4) is the indirect path into V1 P20. |
| 4 | XR-8 interruption scope (PV-4 Q-A2-1, Q-A2-8; amendment §1.6 Q5) | V2-A2, PV-11 | XR-8 blocks A2 and PV-11 [doc §4 XR-8]. A1 has no playback; half-duplex is tested in A2 [PV-2 §10, last paragraph]. | 0 | 0 | Index correct. Not on the chain. |
| 5 | XR-7 modality timing (PV-2 register, PV-3 O1) | V2-A1 | XR-7 blocks A1 [doc §4 XR-7]. Under option (b) nothing lands in V1 [PV-3 §8, last paragraph]. The Core work is a V2-A1 step (PV-2 §12 W3). | 0 | 1 (PV-2 §12 W3, Core work) | Index correct. |
| 6 | ADR-0050 §4 playback-only amendment and voice mission verbs (PV-3 O3, PV-4 Q-A2-11; amendment §1.6 Q1 to Q4) | V2-A2; bounds V2-A1 | The §4 amendment is needed before A2 [doc §12]. Option A (no mission verb from voice) bounds A1 [PV-3 §7 O3]. | 0 | 1 (A1 refusal step, PV-3 §8 step 3) | Index correct on A2. The A1 bound is a voice step. |
| 7 | Voice device registration and token (PV-2 Q-A1-7, Q-A1-8; PV-3 O2) | V2-A1 | The voice part only (Q-A1-7, Q-A1-8, O2) [PV-2 §3.4; PV-3 §7 O2]. The tray credential is no longer in this row (rank 8). | 0 | 2 (PV-2 Q-A1-7, Q-A1-8) | Index is right. Split at `cb36290f`. |
| 8 | Tray credential (PV-5 Q11) | V2-A3a (tray credential) | The observe-only tray token and the pairing flow that mints it [PV-5 §14 Q11]. It blocks step 16 (the threat entry for the tray token) and step 19 (the build), and step 20 waits on it [PV-5 §12 item 1, §13 step 3]. | 3 (steps 16, 19, 20) | 0 | **Blocks tray steps.** Index is right. Split out of rank 7 at `cb36290f`. |
| 9 | Desktop shell probe vehicle, machine and target server (PV-16 Q1, Q2, Q9) | V2-A0c report; the shell choice V2-A3a relies on | Q1 vehicle and Q2 machine are DECIDE FIRST in the index table [PV-16 §10]. Q9 target server is DECIDE FIRST in the table; added to the ranking at `cb36290f`. PV-14 Q4 and PV-16 Q8 are CHEAP in the table and were dropped from the ranking. | 2 (steps 14, 15) | 0 (A1 uses A0c only for option B and the hotkey [PV-2 §11 item 3]) | **Blocks tray steps.** The index ranking is right on the blocks. |

**Decisions the tray chain needs that the nine do not include** (the index table or the threat
model has them, but the ranking does not):
- PV-16 Q4, hotkey collision fail-closed. CHEAP. Sets the step 14 pass line for the collision test
  [PV-16 §3 row Q4, §10 Q4].
- PV-16 Q3, binding and licence. WAIT. Blocks the toolkit choice in step 17 [PV-16 §10 Q3].
- PV-5 Q1 to Q4 (layout, sign-in start, poll only, 30 s). CHEAP or WAIT in the index table. They
  shape step 20 [PV-5 §14].
- Threat model D3 (shell token). Not in the index at all. Required by doc §2 rule 3 for A3a [threat
  draft §5 D3]. Step 16.
- The P26 scope question (owner Q-P26 below).

**Index mismatches (doc-only, no decision). All five are fixed at `cb36290f`; history in one line each:**
- Rank 2 said XR-4 holds up V2-A3a; fixed, A3a is now the hotkey only (doc §2 A3a, line 191).
- Rank 1 omitted A3a; fixed, A3a is now in rank 1 through the shared gate.
- PV-16 Q9 was DECIDE FIRST in the table and absent from the ranking; fixed, it is rank 9.
- PV-14 Q4 was ranked (rank 8) while CHEAP in the table; fixed, dropped, and PV-16 Q8 dropped too.
- Rank 7 mixed the tray credential (PV-5 Q11) with voice device decisions; fixed, the credential is rank 8.

---

## 3. Parallel lanes that run today without an owner answer

Research phases need no production go-ahead and may run at any time [doc §2, lines 99-102]. Each
lane below needs no owner answer. Where a lane leads to a probe run, the run itself waits for the
owner, as the notes say [PV-16 §10: "nothing starts before then"].

- **L1. Design the A0a fixed test set.** Clean, noisy, accented, developer-vocabulary and Italian
  recordings, with the dimensions in doc §3.1. Writing the design needs no answer. Running the
  benchmark waits for the licence gate [doc §1 item 13; A0a survey §gaps 3] and the heavy-load
  check. The A0a survey has no WER or CER for Windows or Italian yet [PV-2 §2.1, last paragraph].
  Off the tray chain; a voice lane.
- **L2. Write up the PV-23 state mapping (off the chain).** The V2 doc lists PV-23 as research with
  no prerequisites and "ready-to-research" [doc §5 PV-23 row]. It touches no tray or voice step; it
  is listed only because it needs no owner answer.
- **L3. Doc-only corrections the notes already ask for.** PV-5 "Changes this note asks for in the
  plan" (the PV-5 and PV-15 rows link to it; the A3a prerequisites; the A3b wording) [PV-5, last
  section]; PV-16 §9 item 4 (the backlog says "researched" while the probe has not run); the index
  mismatches in section 2 (all fixed at `cb36290f`). The owner accepts the wording; no choice is made here.
- **L4. Read the V1 seams the tray depends on, read-only.** `archeus/core/application/attention.py:53-58`
  (`_item`), `archeus/api/routes.py:669` (`GET /v1/attention`) and `:1179` (`GET /v1/status`),
  `archeus/api/auth.py:30` and `:36` (launch and pair scopes), `claude_sessions/gui_qt.py:198` and
  `:242` [PV-5 §12 item 2; PV-5 §2.4]. These are reads, so no answer is needed.
  Result: `docs/research/2026-12-v2-seam-checks.md` (`4c146ffc`). Every claim holds in both V1 trees.
  Against `int35` (`8498994c`, branch `pv20-int35`): 7 of the 8 rows are TRUE (the `GET /v1/attention`
  row is TRUE on its handler cite, its route-row cite is stale); one is STALE, `gui_qt.py:198` is at
  `:197`. Against `cb36290f`: 3 TRUE and 5 STALE, the five cites that moved; that tree lacks the broker
  and MXC files.
- **L5. Verify the P20 state at the head (read-only).** The plan says P21 slices may run before P20
  closes, but P21 cannot be declared complete before P20 [plan lines 1225-1226]. The branch history
  shows P21 integration merges (`73887b4f`, `49a8cfc5`, both on origin). Reading the P20 gate
  status is docs work and needs no answer.

**Not in this lane list because they need web access that this run did not have:** the PyQt6 and
pystray licences (step 17), the Silero and Parakeet licence closures (A0a survey), the threat-model
source S7 (the shell CSP page, threat draft §6 item 3) and the Tauri shortcut wording (threat draft
T6). Those are the next research run's work.

---

## 4. Risks that could invalidate the chain

**R1. Q-MXC-1 (MXC or AppContainer for the V2 sandbox).** It does not block a tray or voice step.
The brief says the voice and tray rows do not depend on PV-20, and it recommends option C, which
keeps them unblocked [Q-MXC-1 brief §2 "blocks" row, §3]. PV-20 is required only before V2-A4 and
A5 [doc §5 PV-20].
- The indirect path runs through V1. Answers A and B change the MXC route in ADR-0053 R3 and the P20
  execution design [brief §4]. P20 acceptance (G6, step 5) is the parent of P26 (step 11). A change
  there moves the whole chain. [INFERRED; the owner decides.]
- Status: the P6 probe is not run, the MXC pins are UNSET, and the owner's pre-run setup in the
  runbook's §5 intro is not done [P6 runbook §2, §5 intro; brief §1]. Nothing here sets a date.

**R2. Licence conflicts.** Only one is on the tray chain.
- **Tray:** PyQt6 is the shipped binding, and its licence was never read [PV-16 §9 item 1, §10 Q3].
  pystray is LGPLv3 [PV-5 §3]. This blocks step 17, the product choice, not the probe in step 14.
- **Voice (not on the tray chain):** Parakeet TDT v3 says CC-BY-4.0 on Hugging Face and NVIDIA Open
  Model License on build.nvidia.com; the note says to close it before any benchmark gate [doc §1
  item 13; A0a survey §5]. Silero VAD says MIT on GitHub and CC BY-NC 4.0 on one PyPI page; the
  notes call it a conflict to close before the benchmarks [PV-2 §2.1, W1]. PV-16 Q7 accepts Silero
  for a probe-only build; that does not cover product use [PV-16 §10 Q7].
- **V2-A2 (not on the chain):** Piper (GPL-3.0) and Kokoro with espeak-ng (GPLv3) [PV-4 Q-A2-2,
  Q-A2-3; threat draft D5]. TEN VAD's licence conflict (A0a survey, TEN section) matters only if TEN
  is used.

**R3. V1 gates.** The whole chain waits for V1.
- P19.5 is exited [plan line 1125]. P20 is not finished: its acceptance is G6, and the observed run
  is owed until ADR-0021 is resolved [plan line 1188, D15]. PV-10 is "decided; waiting for P20" and
  PV-19 is "blocked (ADR-0021)" [doc §5].
- P21, P22, P23, P24, P25 and P25.5 are sequential in their Depends lines [plan lines 1193, 1232,
  1270, 1290, 1352, 1411]. P26 is the release gate after them [plan line 1434].
- Current V1 status was not verified beyond the plan text and the branch commit subjects. The
  calendar cannot be set from this note.

**R4 (owner question Q-P26; DECIDED 2026-12-02: yes, the tray may be built before P26).** Claude's suggestion; the note gave none, and the owner chose it. V2 says a production phase starts only after P26, and "nothing of it
enters V1" [doc §2 shared gates; PV-2 F2]. Whether the tray, a separate client [PV-5 §3], may be
built before P26 is an owner call. Decided: step 18 no longer waits for step 11 for this reason; other step 18 prerequisites stay. Earlier text: until it is made, step 18 waits for step 11.

**R5. The tray idle invariant is not defined in the notes read.** PV-2 F20 says the idle invariant
text (R1) was not found; PV-5 §2.7 says it lives outside the note. The tray budgets are PROPOSED
[PV-5 §11]. Step 21 could pass against a standard that is not written.

**R6. The tray credential contradicts the V2 doc** (see step 19). Fix it in the doc, or step 19 stays
on the chain.

**Owner questions this chain needs (not in the index):**
- **Q-A0c-1.** DECIDED 2026-12-02: yes, a B1-only report counts for the tray (Claude's suggestion; the note gave none). Earlier text: Does a B1-only A0c report (tray idle, hotkey) count as "A0c reported" for A3a, or must
  probe B2 (window, microphone, Silero) run as well? [INFERRED: not stated; doc §2 A3a and PV-16 §3
  and §4 differ.]
- **Q-P26.** DECIDED 2026-12-02: yes, the tray may be built before P26 (Claude's suggestion; the note gave none). Earlier text: May A3a be built before P26, or does doc §2 keep it after? (R4)
- **Q-XR9-tray.** DECIDED 2026-12-02: yes, the tray is covered by the same telemetry gate (Claude's suggestion, owner chose it). Earlier text: Does the shared telemetry gate cover the tray? (rank 1)
- **Q-tray-toolkit.** PyQt6, pystray or ctypes for the tray (step 17).

---

## 5. Not checked

- Not read: the V1 plan's P26 section (§34), the P20 gate document (`p20-design-gate`), the current
  P20 state at the head, the ADR-0021 text, and the P26 evidence checklist. Plan text is cited by line
  from the copy at `3314796f`.
- Not read: ADR-0049, ADR-0051, ADR-0052 and ADR-0053 directly. Their content is taken from the V2 doc
  and the Q-MXC-1 brief, as cited.
- Not read in full: PV-12, PV-21, PV-25 to PV-28; PV-13 §1 to §5 (the header and §6 were read); PV-4
  §1 to §13 (the header and §14 were read); PV-2 §4 to §9 (§1 to §3 and §10 to §15 were read); PV-3
  §1 to §3 (only the header was read) and its §4 to §9 in part; the A0b survey; the amendment
  proposals (headings, plus the parts the index and brief cite); the threat model (grep for the
  entries and decisions only).
- Not read: the test suites and the MXC source files (`mxc_native.py`, `win32_mxc.py`).
- No web access: the PyQt6 and pystray licences, the Silero and Parakeet licences, the threat-model
  source S7 and the Tauri shortcut wording were not checked.
- No probe was run and no code or test was touched.
- Sizes marked INFERRED are not in the notes. The notes give sizes for PV-5 §13, PV-2 §12 and PV-16
  only, as cited.
- The idle invariant R1 text was not found in the documents read (R5).
