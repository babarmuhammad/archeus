# PV-18 design note: Windows TTS survey (V2-A0b) plan

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no install, no download. Nothing here authorises a V2 production phase, a push, or a change to the backlog row. Owner questions PV18R-Q1 to PV18R-Q7 are open; each has one recommendation, and a recommendation is not a decision.

Base: branch `pv20-int36` at `d6c23553`, read in the card worktree `pv20-fyq652` (created from that SHA). Every file:line below was opened on this base. Where a line is taken from the r64 audit or the PV-28 addendum, that is said. Round 65 (pv20-fyq658) cites `r64:41` and `r64:89` were re-read on base `02218089`.

**What this note is and how it differs from the r64 reading.** It is the design note for PV-18 (V2-A0b, class R), the row the audit lists under STALE-STATUS. The r64 audit (`docs/research/2026-12-v2-row-status-audit-r64.md:41`, and section 3.2 item 4 at `:89`) says the status "ready-to-research" is stale because the A0b survey is written, and that the blocker is BLOCKED-DECISION on LIC-G1 and LIC-G4. This note agrees on the blocker. It disagrees on what the survey is. The row asks for a "dated report answering section 3.2" (`ARCHEUS_V2_ASSISTANT_LAYER.md:497`). The survey answers only the licence and provenance facts of section 3.2. It leaves latency, cancellation, streaming, resources and quality unmeasured, and its own recommendation is "None" (`docs/research/2026-12-v2-a0b-tts-survey.md:121-122`). So this note reads PV-18 as partly answered, not done, and recommends keeping it open.

**Row chosen: PV-18 (V2-A0b, Windows TTS survey).** Why: it is class R (`ARCHEUS_V2_ASSISTANT_LAYER.md:497`), and no PV-18 note existed in `docs/research/` on this base, so the row was not already covered. Its audit entry (r64 `:41`) names two open owner ids (LIC-G1, LIC-G4) that both gate its candidates, which makes it a clear case for a note.

## 1. What PV-18 asks

**Row text (`ARCHEUS_V2_ASSISTANT_LAYER.md:497`):** "Windows TTS survey (section 3.2)", research section 23, phase V2-A0b, prerequisites "-", ADR first "no", class R, acceptance "dated report answering section 3.2", status "ready-to-research".

**Section 3.2 (`ARCHEUS_V2_ASSISTANT_LAYER.md:294-313`)** names three candidate groups: Windows built-in speech synthesis; local neural engines found by the survey; MeloTTS as a reference only. It asks for eight dimensions: latency (time to first audio), quality (a listening test in English and Italian), interruption and cancellation, streaming, offline and online operation, resources, Windows APIs and Python 3.10 packaging, and licence and provenance. Output: "an engine shortlist for A2 and the cancellation facts XR-8 needs" (`:312-313`).

**Why it matters downstream.** Rows 22 and 23 of the do-not-forget index (`:87-88`, under `:59`) name PV-18 as the evidence for A2 and A3. The A0b gate is A2's engine choice and XR-8 (`:121-123`). XR-8 is open (`:405`), and the gate table puts it "before A2, after A0b" (`:682`).

## 2. What the repo already has

| Item | Where | Finding |
|---|---|---|
| The A0b survey | `docs/research/2026-12-v2-a0b-tts-survey.md`, 157 lines, "state at 2026-12-03" | Covers 5 candidates (Windows speech, Piper, Kokoro-82M with kokoro-onnx, MeloTTS, XTTS-v2). No candidate has a measured latency, cancel test, quality test or CPU and RAM figure. Windows latency is UNKNOWN (`:20`), WinRT cancel UNKNOWN (`:18`), WinRT streaming UNKNOWN (`:17`), CPU and RAM UNKNOWN (`:22`). XTTS-v2 carries only a vendor claim of "<200ms" with no method (`:85-87`). |
| Survey "what blocks a choice" | same file, `:103-109` | Names the licence conflicts (Piper `:104`, Kokoro runner `:105`, XTTS-v2 CPML `:106`, Windows voice terms `:107`). |
| Survey benchmark list | same file, `:111-119` | Eight items a later benchmark must measure. Item 1 is a Python 3.10 clean-venv install per candidate. Item 8 is the licence read before any bundling or download. |
| Survey recommendation | same file, `:121-122` | "None." The survey says the evidence does not single out one engine. |
| Licence register rows | `docs/research/2026-12-v2-licence-register.md:71` (row 24, Windows speech), `:72` (row 25, Piper), `:73` (row 26, Piper voices), `:81` (row 34, XTTS-v2 weights) | Each row is UNKNOWN or CONFLICT, and cites the survey. |
| Owner ids | `docs/research/2026-12-v2-owner-decisions-index.md:182` (LIC-G1), `:185` (LIC-G4) | LIC-G1 covers whether GPL code may run in process (Q2) and who rules on licences (Q0). LIC-G4 covers Windows voice terms (Q7) and XTTS-v2 CPML (Q10). |
| Architecture rules | `docs/architecture/decisions/ADR-0050.md:39-40` (speech out renders text Core returned, never hidden text), `:55-56` (speech engines are device components, not routed models), `:65-66` (nothing speech-related runs in Core) | Any TTS engine stays out of Core. The survey does not contradict this. |
| TTS code in the repo | searched `*.py`, `*.ts`, `*.tsx`, `*.js`, `*.json`, `*.toml`, `*.txt`, `*.cfg`, `*.cs`, `*.cpp` outside `docs/` | **not found**: no TTS engine, no speech output, no voice dependency. The only TTS hit is a comment at `claude_sessions/omniroute.py:246`, which excludes TTS models from routing. |
| Windows call precedent | `claude_sessions/notify.py:12-13`, `:53` | Windows toasts run through a PowerShell WinRT one-liner, stdlib only. This is a pattern for shelling out, not speech code. |
| PV-18 note on file | `docs/research/` listing on this base | **not found**: no `*pv18*` note existed before this one. |

**The r64 prerequisite flag.** The r64 audit says PV-18's prerequisite column "-" is wrong against `docs/research/2026-12-pv28-code-evidence-addendum.md:249-253`. That text was re-read and matches: PV-18 is blocked by LIC-G1 and LIC-G4, and the addendum recommends status `blocked-decision` with the owner item named.

## 3. Options

**A. Accept the survey as the dated report and close the row.** Trade-off: fast, and the licence facts are recorded. But the acceptance ("answering section 3.2") is not met. The survey has no measured latency, no cancel test and no quality test. XR-8 would then be decided on UNKNOWN cancellation, and A2 would choose an engine on no measurements. Not recommended.

**B. Keep PV-18 open and block all measurement on LIC-G1 and LIC-G4.** Trade-off: strictly follows the survey's own rule (item 8, `:119`: read every voice licence before any download). But it also holds the Windows built-in voices, which need no download, behind the third-party licence questions. Nothing is measured until both owner ids close. Safe, slow.

**C. Split by source, keep the survey as input.** Measure only the Windows built-in voices (OneCore and SAPI, installed on the system, no download, `:9-24`) for latency, cancel and resources. Hold the third-party engines (Piper, Kokoro, MeloTTS, XTTS-v2) until LIC-G1 and the per-voice licence reads are done. Trade-off: gets the cancel facts XR-8 needs sooner. It needs an owner decision on the backlog row (a split, PV18R-Q5) and a licence reading (PV18R-Q2). Any measurement is CPU and RAM work, so it runs only after the load check in the user's rules (CPU below about 60 %, free RAM above about 4 GB, no other heavy job of ours running).

## 4. Recommendation

**Option C, executed in order: keep PV-18 open with status blocked-decision (LIC-G1, LIC-G4), record the A0b survey as partial input, and measure only the installed Windows voices once PV18R-Q2 and PV18R-Q5 are answered "yes".** Third-party engines stay unmeasured and undownloaded until LIC-G1 and LIC-G4 close (PV18R-Q3, PV18R-Q4). This is a recommendation for the owner. No backlog row is changed by this note.

## 5. Owner questions

Each id is new. None duplicates an id in `docs/research/2026-12-v2-owner-decisions-index.md` or in `docs/research/`.

- **PV18R-Q1.** Is the A0b survey the PV-18 "dated report", or a partial input? Recommendation: partial input; PV-18 stays open as blocked-decision with the survey named.
- **PV18R-Q2.** May the Windows built-in voices (OneCore and SAPI, installed, no download) be measured on the dev PC before LIC-G4 Q7 closes? Recommendation: yes, measure installed voices only and bundle nothing; bundling stays gated by LIC-G4 Q7.
- **PV18R-Q3.** May Piper, Kokoro or MeloTTS be downloaded for measurement before LIC-G1 Q2 and Q3 are answered? Recommendation: no; download only after LIC-G1 closes and the licence file of each voice is read (`docs/research/2026-12-v2-a0b-tts-survey.md:119`).
- **PV18R-Q4.** May XTTS-v2 weights be downloaded while the CPML text is unreadable (survey `:81`, LIC-G4 Q10)? Recommendation: no; drop XTTS-v2 from the measurement set until Q10 is answered.
- **PV18R-Q5.** Split PV-18 into a built-in-voices row and a third-party row in the next backlog round? Recommendation: yes, so the built-in half is not held by the third-party licence questions.
- **PV18R-Q6.** Does XR-8 wait for the cancel measurement, or for the A0b report as written (`ARCHEUS_V2_ASSISTANT_LAYER.md:682`)? Recommendation: wait for the measurement; the survey leaves cancellation UNKNOWN for every candidate except an archived SAPI purge flag (`:19`).
- **PV18R-Q7.** Which Python version runs the TTS measurement venv: 3.10 (survey benchmark item 1, `:112`) or 3.11 and later? Recommendation: decide together with PV-1 so both benchmarks share one venv; the survey does not settle it.

## 6. Limits of this note

- Nothing was installed, downloaded or run. All numbers here are from the survey or the cited sources; none are measured.
- The licence facts are the survey's (tags VENDOR-CLAIM, INDEPENDENT, UNVERIFIED, CONFLICT). This note does not re-read the primary licence pages; the survey records that the CPML text returned 404 (`:81`).
- The architecture text (`ARCHEUS_V2_ASSISTANT_LAYER.md`) and ADR-0050 were read as they stand on the base; no other ADR was checked.
- Not done: a re-read of the survey's cited sources (S1 to S24 and the others it lists), and any licence check of the Windows built-in voices beyond the survey's own finding (`:14`, `:107`).
