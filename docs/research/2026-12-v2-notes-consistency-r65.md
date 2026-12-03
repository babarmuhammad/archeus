# V2 notes consistency audit, round 65 (pv20-fyq657)

Status: DRAFT. Research note, docs only. No product code, no tests, no build, no network. No existing file edited.
Nothing here authorises a V2 production phase or a push. The owner decides every item marked with an owner id.

Base: branch `pv20-int36` at `dacab66d` (read only; HEAD checked equal to `dacab66d`, which is an ancestor of the branch). Card worktree `pv20-fyq657` (branch of the same name), created from that SHA.
The four notes were written on four other bases (`6076c5d7`, `174a73e3`, `d6c23553`, `131cf2b5`). Every cite below was re-read on `dacab66d`.
Between those bases and `dacab66d`, the only changed file among the cited ones is `archeus/core/execution/manager.py` (inserts after line 607 and after line 1249). The cited lines 261, 364-372 and 476 did not move.

## Scope and method

- Read in full: the four new notes (PV-13 readiness checklist, PV-16 probe, PV-18 TTS survey, PV-19 observed-run design), the r63 consistency note (style reference), and the r64 row-status audit (sections 1, 2 and 3).
- Check 1 (ids): grep for each new id across `docs/`, and against the owner index.
- Check 2 (contradictions): new notes against each other, against existing notes, against the V2 backlog rows (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, section 5), and against the r64 verdicts.
- Check 3 (cites): about 120 `file:line` cites re-read on `dacab66d` (list in section 3).
- Check 4 (PV-13 backend): grep for MXC across `docs/research/`, then a read of each hit that is not a bare list entry.

Severity key:
- blocker: a card or gate cannot be built or decided, because two sources give different rules for the same thing.
- major: a reader would take a wrong status, scope, owner or prerequisite.
- minor: a cite, wording or process point; no decision changes.

## 1. Findings

| id | notes involved | what disagrees (side A file:line / side B file:line) | what to change | severity | owner decision |
|---|---|---|---|---|---|
| R65-01 | PV-13 readiness note; r64 audit | r64 gives PV-13 READY (`r64:36`; READY rule at `r64:11`: no open owner question). The PV-13 note says the verdict should be BLOCKED-DECISION on PV13R-Q1 (`pv13-note:27`; its own reading of the rule at `pv13-note:11-12`). Index `:169` lists PV13-Q1 as open. | Owner rules whether PV13-Q1 is a PV-20 question. Then set r64 row PV-13 to READY or BLOCKED-DECISION. | major | PV13R-Q1, PV13-Q1 |
| R65-02 | PV-13 readiness note; owner index; ADR-0053 | PV-13 note: the 2026-12-02 ruling "answers" PV13-Q2 and build and design "follow it" (`pv13-note:13`, `:21`, `:27`). Index `:170` says keep ADR-0053 as the record until the owner rules. Index `:16` states "MXC dropped" as settled. ADR-0053 still names MXC as the selected backend (`ADR-0053.md:3`). Three sources, two rules. | Give the backend one status. Index `:16` and `:170` and the PV-13 note must say the same. ADR-0053 is amended, or stays as the record with a dated owner ruling. Do not start the PV-13 proof on the native basis until this matches. | blocker | PV13-Q2, ADR53-Q1, PV13R-Q3 (only if MXC is reinstated) |
| R65-03 | PV-13 readiness note; owner index `:16`, `:341` | The PV-13 note cites `.collab/runs/owner-answers-r52.md:413`, `.collab/runs/owner-questions-r55.md` and "owner item Q-R60-CODEX45" (`pv13-note:13`, `:21`, `:87`). `.collab` is not in the card worktree (checked). Q-R60-CODEX45 appears in no tracked file under `docs/` (grep). Tracked text of the ruling: `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`, which r64 also uses (`r64:43`). The `.collab` cites: not found on base. | Cite the tracked proposal at `:11`. Add Q-R60-CODEX45 to the index with its text, or write "not found on base". | major | PV13-Q2 (confirm the ruling text is the record) |
| R65-04 | PV-16 probe note; r64 audit; A0c survey | r64 row PV-16 is BLOCKED-DECISION on LIC-G2 (`r64:39`; `r64:71`, route A item 1). The A0c survey says the licence question must be settled by the owner first (`a0c-survey:123-124`, `:149`). The PV-16 note reads the probe as unblocked and the licence as a production gate (`pv16-note:95`, `:102`, PV16R-Q2), and records the split at `pv16-note:109-110`. | Owner picks the reading. If unblocked, the r64 row PV-16 and survey section 8 change. If blocked, PV-16 note section 4 and PV16R-Q2 change. | major | PV16R-Q2 (LIC-G2, index `:183`) |
| R65-05 | PV-18 TTS note; r64 audit; A0b survey | r64 row PV-18 is BLOCKED-DECISION on LIC-G1 and LIC-G4 (`r64:41`; `r64:89`). The PV-18 note recommends measuring the installed Windows voices before LIC-G4 Q7 closes (`pv18-note:42`, `:46`, PV18R-Q2), and a backlog split (PV18R-Q5). The survey gates "before any bundling or download" (`a0b:119`). Measuring without a download does not hit that text, but r64 holds the whole row. | Owner decides whether the row is split before any measurement. Until then the r64 row stands and the PV-18 note's option C waits. | major | PV18R-Q2, PV18R-Q5 |
| R65-06 | PV-16 probe note | The PV-13 note (`pv13-note:68`) and the PV-18 note (`pv18-note:42`) state the user CLAUDE.md load check before any heavy run. The PV-16 note plans a scratch build with five measured probes (`pv16-note:78-88`, Option A) and does not state the check. | Add one line: CPU load, free RAM and heavy processes checked before the scratch build. | minor | none |
| R65-07 | PV-18 TTS note | `pv18-note:7` says r64 calls the status stale "because the A0b survey is written". r64 `:41` and `:89` give LIC-G1, LIC-G4 and the addendum as the reason. Survey existence appears only in r64's suggested wording. | Reword `pv18-note:7`. | minor | none |
| R65-08 | PV-18 TTS note | `pv18-note:7` and `:34` cite "section 2 item 4 at `:89`". `r64:89` is in section 3.2 item 4. Section 2 of r64 is a table with no items. | Fix to "section 3.2 item 4". | minor | none |
| R65-09 | PV-19 design note | `pv19-note:5` says P20 "is scheduled (V2 line 66)". `V2:66` is do-not-forget item 1 (settings sources), not a schedule. The sequencing text is at `V2:56-57` (P20 does not start until P19.5 is finished); the phase label is at `V2:347`. | Fix the cite to `V2:56-57`. | minor | none |
| R65-10 | PV-13 readiness note | `pv13-note:86` says "the study and PV-20 §7.1 both say it is neither proven nor disproven". `pv20-execution-isolation-design.md:858` (§7.1) says UNVERIFIED. The phrase is at `pv20-execution-isolation-design.md:1019` (§7.3), `ADR-0051.md:144` and `pv13-windows-os-confinement-study.md:23`. | Cite `pv20 :1019` (§7.3) and the study `:23`. | minor | none |
| R65-11 | Other notes that still write MXC as the design (answer to check 4, section 4) | XR-2 note `xr2-note:51` (MXC denies egress); XR-6 note `xr6-note:52` (clipboard closed by MXC posture, `mxc.py:25-26`); XR-9 note `xr9-note:71`, `:150` (MXC policy fields); PV-7 draft `pv7-draft:22` (`mxc.py:168`); P6 probe plan `pv20-probe-p6-plan:18`, `:21` (MXC loopback, `tools/pv20_mxc/`); missing-seams note `missing-seams:65` (ADR-0053 Decision 1); T-1061 `T-1061:19`. The seam audit recommends the MXC loopback listener (`seam-audit:91`, and `:56`). Index `:136` and C1 at `index:341` say named pipe, per the 2026-12-02 ruling. | Owner rules SEAM-Q2 and ADR53-Q1. Each note above gets a line "backend pending ADR53-Q1", or is updated after the ruling. | major | ADR53-Q1, SEAM-Q2 (SEAM-Q2 blocks PV-20 card B) |
| R65-12 | Owner index | The 23 new ids in section 2 are not in the index (index `:169-174` holds PV13-Q1 to Q6 only). Not a contradiction; the list is for the later index extension. | Extend the index later. This note does not edit it. | minor | none (index extension) |
| R65-13 | All four new notes | Each note names its own base (`6076c5d7`, `174a73e3`, `d6c23553`, `131cf2b5`); none names `dacab66d`. Cites re-read on `dacab66d` resolve except those in R65-03, R65-08, R65-09 and R65-10. | Each note keeps its base line. This audit uses `dacab66d`. | minor | none |
| R65-14 | PV-19 design note | `pv19-note:5` says the card GOAL named PV-19 as class R. `V2:498` says class V1, and the note discloses this. Checked: `V2:481` PV-2 is V2, `V2:487` PV-8 is V1.x, `V2:500` PV-21 is V2. | No doc change. Record the class from the row. | minor | none |

Counts: blocker 1 (R65-02); major 5 (R65-01, 03, 04, 05, 11); minor 8 (R65-06, 07, 08, 09, 10, 12, 13, 14).

Verdicts from the new notes that agree with r64 (no finding): PV-19 (BLOCKED-DECISION on V2-ADR21, `r64:42`), PV-10 stale status (`r64:33`), PV-16 prerequisite reading "P26 does not bind the probe" (`V2:98-100`, `V2:125-128`; r64 `:80` is consistent), PV-8 scheduling not found (`r64:31`, `:82`).

## 2. Owner ids: uniqueness and index gap

Ids in the four notes (23 in total):
- PV13R-Q1 to PV13R-Q6 (6), PV16R-Q1 to PV16R-Q5 (5), PV18R-Q1 to PV18R-Q7 (7), PV19R-Q1 to PV19R-Q5 (5).

Uniqueness:
- Each id appears only in its own note across `docs/` (grep). Each id is defined once in its note. No collision with another id in `docs/research/`.

Absent from the owner index (`docs/research/2026-12-v2-owner-decisions-index.md`), all 23:
- PV13R-Q1, PV13R-Q2, PV13R-Q3, PV13R-Q4, PV13R-Q5, PV13R-Q6
- PV16R-Q1, PV16R-Q2, PV16R-Q3, PV16R-Q4, PV16R-Q5
- PV18R-Q1, PV18R-Q2, PV18R-Q3, PV18R-Q4, PV18R-Q5, PV18R-Q6, PV18R-Q7
- PV19R-Q1, PV19R-Q2, PV19R-Q3, PV19R-Q4, PV19R-Q5

The index has no PV16, PV18 or PV19 owner id at all. For PV13 it has PV13-Q1 to Q6 (`:169-174`), which the PV-13 note cites as its own questions. PV13R ids are new and do not replace them.

Owner ids that the new notes use from elsewhere (all in the index unless marked):
- PV13-Q1, PV13-Q2 (`:169`, `:170`); ADR53-Q1 (`:115`); SEAM-Q2 (`:136`); LIC-G1 (`:182`); LIC-G2 (`:183`); LIC-G4 (`:185`); V2-ADR21 (`:44`); R61-09 (`:160`).
- Owner item 97 (`docs/research/T-1082-voice-shell-licences.md:313`): not an index row.
- Q-R60-CODEX45: not in the index and not in any tracked file (R65-03).

## 3. Cites re-read on `dacab66d`

Resolved (re-read; the quoted text or the named function is at the cited line):
- V2 document: `:56-57`, `:66` (content as stated in R65-09), `:98-100`, `:125-128`, `:134`, `:179-180`, `:314-327`, `:294-313`, `:369`, `:373-374`, `:405`, `:421`, `:489`, `:492`, `:495`, `:497`, `:498`, `:481`, `:487`, `:500`, `:682`.
- Code: `archeus/api/auth.py:41-42`; `claude_sessions/gui_qt.py:76`, `:79`, `:166`, `:169`, `:197`, `:294`; `archeus/cli/gui.py:230`, `:233`; `pyproject.toml:81`; `archeus/node/mxc.py:24`, `:298`, `:313`, `:321`, `:344`; `archeus/node/mxc_boundary.py:82`; `archeus/node/isolation.py:983`, `:2433`; `archeus/node/mxc_pins.json` (UNSET fields as stated).
- Tests: `tests/v1/integration/test_pv20_isolation_windows.py:27`, `:41-42`, `:141`, `:244`, `:722`; `tests/v1/unit/test_settings_sources_units.py:210`; `tests/v1/integration/test_claude_code_live.py:4`, `:39`, `:50`; test files `test_gaps_harnesses_hook.py`, `test_gaps_harnesses_fake_agent.py` exist.
- Harness and core: `archeus/harnesses/sources.py:64`, `:268`, `:461`, `:464`; `archeus/harnesses/claude_code/adapter.py:48`, `:173`, `:227`; `archeus/core/execution/manager.py:261`, `:364`, `:372`, `:476`; `archeus/core/domain/entities.py:1189-1190`; `archeus/harnesses/hook.py:75`, `:86`, `:90`, `:98`, `:324`; `archeus/harnesses/fake_agent.py:21`; `archeus/core/application/resources.py:731`; `archeus/core/application/calls.py:66`; `archeus/core/application/optins.py:1`, `:37`; `claude_sessions/omniroute.py:246`; `claude_sessions/notify.py:12`, `:53`.
- ADRs: `ADR-0053.md:3`, `:221-222`, `:318`; `ADR-0051.md:61`, `:75-76`, `:110-114`, `:141`, `:144`, `:152-153`; `ADR-0049.md:96`, `:122`, `:131` (quoted phrases "must be observed" at `:128`, "stated rather than hidden" at `:117`); `ADR-0024.md:13-14`; `ADR-0021.md:3` (status OPEN); `ADR-0050.md:39`, `:55`, `:65`.
- Gate and plan: `p20-design-gate.md:8-9`, `:12`, `:356`, `:1141-1146`, `:1291-1293`, `:1385`, `:1420`, `:1440`, `:1455`, `:1715`; `ARCHEUS_V1_REARCHITECTURE_PLAN.md:1125`, `:1154`, `:1160-1161`, `:1434`, `:1617`.
- Studies and surveys: `pv13-windows-os-confinement-study.md:1-3` (status), `:23`, `:267-282`; `pv20-execution-isolation-design.md:943` (§7.3), `:1012-1013` (SECURITY_CAPABILITIES, ERROR_NOT_APPCONTAINER), `:1019`; `2026-12-v2-a0c-survey.md:17`, `:46`, `:52-55`, `:90`, `:95`, `:102-103`, `:119`, `:123-126`, `:145`, `:149`; `2026-12-v2-a0b-tts-survey.md:9`, `:14`, `:17-20`, `:22`, `:81`, `:85-87`, `:103-107`, `:111-119`, `:121-122`; `2026-12-pv28-code-evidence-addendum.md:249-253`.
- Registers and index: `2026-12-v2-licence-register.md:44`, `:55`, `:64-65`, `:71-73`, `:81`, `:87`, `:167`; `T-1082-voice-shell-licences.md:105`, `:149`, `:313`; index `:16`, `:44`, `:115`, `:136`, `:160`, `:169-174`, `:182-185`, `:341`.
- r64 audit: `:11`, `:31`, `:33`, `:36`, `:39`, `:41`, `:42`, `:43`, `:71`, `:80`, `:82`, `:89`.

Do not resolve or do not say what the note says:
- `.collab/runs/...` (PV-13 note `:13`, `:21`): untracked, not in the worktree (R65-03).
- `r64:89` called "section 2 item 4" (PV-18 note `:7`, `:34`): it is section 3.2 item 4 (R65-08).
- `V2:66` called a schedule (PV-19 note `:5`): it is the do-not-forget table (R65-09).
- `pv20 :858` cited as "§7.1 says neither proven nor disproven": the phrase is at `:1019` (R65-10).

Not checked: the body of gate items 58 to 74 beyond the cited lines; the content of `archeus/harnesses/sources.py` lines 1-40 and 21-23; the B2 trigger at study `:242-243`; the licence primary sources (not re-fetched, as the notes say).

## 4. PV-13 checklist: does any note still assume MXC?

Answer, limited to the question asked:
- The PV-13 readiness note works on native AppContainer. It mentions MXC only as a conditional (PV13R-Q3, applies only if MXC is reinstated) and as code evidence (`mxc.py:24`, `:321`, `:344`; the flag must not change). It does not assume MXC.
- The PV-16, PV-18 and PV-19 notes do not mention MXC (grep: no hits).
- Yes, other notes still assume MXC as the working design: XR-2 note, XR-6 note, XR-9 note, PV-7 draft, P6 probe plan, missing-seams note, T-1061 (R65-11). The seam audit recommends the MXC loopback listener (R65-11).
- ADR-0053 still names MXC (`ADR-0053.md:3`). The PV-13 confinement status note holds MXC as option (a) (`pv13-confinement-status-note` section 3B, "(a) keep ADR-0053 as written").

## 5. Denials and limits

- No tool call was denied.
- No push (no dry run either), no stash, no process killed, no network access, no heavy run, no edit to the index or to any other document, and no access to the main checkout.
- The `.collab` directory was not read (it is not in the worktree and not tracked).
- Licence sources were not re-fetched. Gate and plan text was checked at the cited lines only.
- Counts are from the text read; no claim is made about the running code.
