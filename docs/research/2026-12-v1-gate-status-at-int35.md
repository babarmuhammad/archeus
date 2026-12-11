# V1 gate status at pv20-int35: phases P20 to P26

Status: research note, read-only. It records state and cites sources. It decides nothing, changes no code, runs no tests and makes no date estimate.
Date of reading: 2026-12-02.
Plan base: `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md` and the design gates, read in this worktree (`v2note-ab`, based on `origin/archeus-v1-rearchitecture` at `95540cda`).
Code base: `D:/archeus-worktrees/archeus-int35`, branch `pv20-int35`, HEAD `37519a24` (2026-12-02). Read only.
Records base: `D:/Archeus/.collab/roadmap/`, `D:/Archeus/.collab/ROADMAP.md`, `D:/Archeus/.collab/runs/`. Read only.
No web access was used. No test was run, so no test result is claimed here.

Tags:
- **PINNED**: a file, line or record quoted in this note, checked in this run.
- **INFERRED**: reasoning from pinned facts, not checked on a machine.
- **UNVERIFIED**: could not be checked (named where it applies).

Path note: the brief named `D:/Archeus/roadmap/`. That folder does not exist. The roadmap is at `D:/Archeus/.collab/roadmap/` and the summary at `D:/Archeus/.collab/ROADMAP.md` [PINNED: directory listing].

---

## 1. Freshness of the sources

- The phase records under `D:/Archeus/.collab/roadmap/old/phases-2026-11-10/` are a snapshot whose notes are dated up to 9 November 2026 (`v1-P20.json` pctNote) and whose last sub-item entries are dated 23 to 25 October [PINNED: the JSON `note` and `pctNote` fields].
- `D:/Archeus/.collab/ROADMAP.md` is dated 2026-10-22 ("updated 2026-10-22 02:00") [PINNED: ROADMAP.md line 1].
- `D:/Archeus/.collab/roadmap/build/overrides.js` has `META_DATE = '2026-12-02'` [PINNED: overrides.js:69], but its phase states are the same October and November notes.
- Code at `pv20-int35` is dated 2026-12-02 and is newer than every roadmap note [PINNED: `git log` at int35].
- So a phase state below can be older than the code. Where the code and a record disagree, both are quoted.

## 2. Per-phase table

Plan line numbers are for the current plan file (1851 lines). Each Depends and acceptance line was re-found in this run.

| Phase | Depends (plan) | Acceptance gate (plan) | State today | Basis |
|---|---|---|---|---|
| P20 Security and trust hardening | P19.5, "explicitly finished" [PINNED plan:1144] | G6 fully passes; no High findings open [PINNED plan:1190]. Also the observed run D15 (see P20 notes) | **IN PROGRESS** | Gate header "APPROVED IN PART" [PINNED p20-design-gate.md:3]; D11, D12, D13, D14 "not yet decided" [PINNED p20-design-gate.md:5-6]; slice G paused [PINNED p21-design-gate.md:7]; roadmap status "doing", pct 79 [PINNED v1-P20.json] |
| P21 Observability views | P20 [PINNED plan:1193]; amended 2026-10-19 so named safe slices may be built earlier, but "P21 cannot be declared complete before P20 is" [PINNED plan:1225-1226] | every question in §28 answerable from the UI [PINNED plan:1224] | **IN PROGRESS** | Roadmap status "doing", pct 94; slice K "todo" [PINNED v1-P21.json]; code has the views and metrics (see section 3) |
| P22 Legacy capabilities into Core and migration tooling | P21 [PINNED plan:1232] | G8 passes; retirement checklist evaluated [PINNED plan:1267] | **NOT STARTED** | Roadmap status "todo" [PINNED v1-P22.json]; G8 test is xfail with `phase:P22` [PINNED tests/v1/judge/test_g08_legacy_import.py:6]; no `import_legacy` in `archeus/` or `claude_sessions/` [PINNED grep at int35]; `legacy/importers.py` absent [PINNED] |
| P23 Acceptance program | P22 [PINNED plan:1270] | all traceability rows green [PINNED plan:1280] | **NOT STARTED** | Roadmap "todo" [PINNED v1-P23.json]; Codex adapter contract test xfail `phase:P23` [PINNED tests/v1/contract/test_adapter_contract.py:306] |
| P24 Whole-application security audit | P23 [PINNED plan:1290] | every category classified with evidence; every cross-phase question answered [PINNED plan:1348] | **NOT STARTED** | Roadmap "todo" [PINNED v1-P24.json]; design gate for P24 not found in `docs/architecture/` [PINNED: no `p24-design-gate.md`] |
| P25 Documentation, website and discoverability | P24 [PINNED plan:1352] | consistency check passes across README, website, architecture docs, API [PINNED plan:1402] | **NOT STARTED** | Roadmap "todo" [PINNED v1-P25.json]; no design gate [PINNED] |
| P25.5 Legacy context and memory migration | P22, P23, P24, P25 [PINNED plan:1411] | gates pass on fixture legacy homes, including a four-project coexistence case [PINNED plan:1429] | **NOT STARTED** | Roadmap "todo" [PINNED v1-P25.5.json]; ADR-0045 and ADR-0046 DECIDED 2026-10-01 [PINNED plan:1407-1408] |
| P26 V1 release gate | Plan:1434 says it "verifies the whole V1 state after P24 and P25". Release evidence in §34 requires "P0–P25.5 each closed at its gate" [PINNED plan:1663] | §34 checklist: capability criteria, release evidence, owner-side push and merge | **NOT STARTED** | Roadmap "todo" [PINNED v1-P26.json]; owner action "Unione su main e rilascio (azione tua)" [PINNED overrides.js:56] |

Notes on the table:

- The critical-path note said P26 needs P25.5 by inference [doc, step 11]. §34 now states it [PINNED plan:1663], so P25.5 is part of the P26 gate by text. The plan text at 1434 names only P24 and P25. The two lines differ; §34 is the stricter one.
- The critical-path note's citation of plan line 1125 (P19.5 exit) was not re-checked in this run. UNVERIFIED. The record `v1-P19.5.json` says "done", "Approvata da te il 5 ottobre" [PINNED].

### 2.1 P20 detail

- **DONE** [PINNED v1-P20.json subs]: A (emergency stop with Core down), B (clearer stop controls), C (clean reconnect, single desktop access), D (phone command bar exit), E (agents get approved settings only), F (only needed tools), H (drills and stress tests), I (secrets and remote access review, "Nessun problema grave"), J (PIN to restart from phone), PV-13 (room study, delivered 7 October).
- **IN PROGRESS** [PINNED v1-P20.json]: PV-20 "Stanza protetta per gli agenti" (protected room); the note says the broker "ha fatto tre giri di correzioni", the native proof is postponed, and the subscription path is not built.
- **BLOCKED** [PINNED v1-P20.json]: G "Prova del confine di sicurezza" (boundary proof) "restano 8 punti gravi aperti"; K "Prova finale e firma" (final proof and sign-off); D15 "Esecuzione reale osservata" (observed run), which "Aspetta una domanda aperta sui termini d'uso del fornitore AI" (waits on the provider-terms question).
- **Code** [PINNED int35]: `archeus/harnesses/claude_code/tools.py:1-19` implements ADR-0052 (`--tools` in allow form, `--disallowedTools` with `mcp__*` when nothing is opted in, `--allowedTools` never passed). `archeus/core/pv20.py` exists and imports `origin`, `broker_listener`, `isolation`, `mxc_boundary`, `mxc_heartbeat`. Tests G6 exist: `tests/v1/judge/test_g06_security.py` and `tests/v1/integration/test_g06_os_isolation.py`, with no xfail marker [PINNED grep]. The G6 tests were not run (UNVERIFIED).
- **ADR-0021** is OPEN [PINNED docs/architecture/decisions/ADR-0021.md:3]. The p20 gate says P20 stays "ready except for the observed run" until ADR-0021 is resolved [PINNED p20-design-gate.md:336, 356].
- Result: whether P20 counts as complete depends on the owner (ADR-0021 and the D-items), not only on code. INFERRED from the gate text.

### 2.2 P21 detail

- **Code** [PINNED int35]: `archeus/core/metrics.py:1` ("`metrics_daily`, P21 slice D"); `archeus/api/routes.py:123` (`health`) and `:677` (metrics_daily Health route); `archeus/core/doctor.py:27` (`doctor()`); `archeus/core/application/trace.py` (trace); `tests/v1/integration/test_p21_live.py` exists. Code comments name slices C, D, F, G and H [PINNED grep].
- **Records** [PINNED v1-P21.json]: slices A, B, C, D, F, G, H, D-26 "done"; E "doing" (round 7); K "todo"; M "done" (union of parts) with the note that only T-106 is merged on the candidate branch and the rest waits for reviews.
- **ROADMAP.md** (dated 2026-10-22) lists open reviews: B CHANGES, H and E re-reviews stopped, T-130 merge candidate [PINNED ROADMAP.md Track 1].
- **P21 design gate** is `DRAFT` [PINNED p21-design-gate.md:5]. Its D0 decision is DECIDED by the owner, 2026-10-19 [PINNED p21-design-gate.md:105-114].
- Slice K needs the owner: "la prova K (tua, circa 3 ore)" [PINNED v1-P21.json pctNote].

### 2.3 P22 to P26

No design gate, code or record of work was found for P22 to P26 beyond the status and the xfail markers above (INFERRED from absence in `docs/architecture/`, `archeus/` and `.collab/runs/`).

## 3. Shortest remaining path to P26 (from the plan's Depends lines)

The plan's Depends lines make the V1 chain strictly serial:

P20 → P21 → P22 → P23 → P24 → P25 → P25.5 → P26 [PINNED plan:1144, 1193, 1232, 1270, 1290, 1352, 1411, 1434; §34 at 1663].

The only parallel allowance is the 2026-10-19 amendment, which lets named P21 slices that touch no isolation, boundary, credential or auth code be built before P20 closes. P21 itself still cannot be declared complete before P20 [PINNED plan:1225-1226].

The steps in order, each marked with what gates it:

1. **Close P20.** Needs: G made to pass (slice G is paused, `p21-design-gate.md:7`); slice K run by the owner; D11, D12, D13, D14 decided (`p20-design-gate.md:5-6`); D15 observed run after ADR-0021 is answered (`p20-design-gate.md:336, 356`). Owner-gated.
2. **Finish P21.** Needs P20 closed (plan:1226). Remaining items per the records: slice E re-review, slice K (owner, ~3 hours per the record), the T-130 merge candidate (ROADMAP.md Track 1), and the owner's OK to push [PINNED ROADMAP.md; v1-P21.json].
3. **P22.** Build `legacy/importers.py` and the G8 import path; un-xfail `test_g08_legacy_import.py`. Needs P21.
4. **P23.** Full acceptance program on Windows, macOS, Linux and phones; the Codex adapter contract test (`test_adapter_contract.py:306`). Needs P22.
5. **P24.** Whole-application audit; design gate first (plan:1290-1294). Needs P23.
6. **P25.** Docs and site. Needs P24 (plan:1352).
7. **P25.5.** Legacy context migration; "Ok per ogni progetto spostato" (owner OK for each moved project, `overrides.js:55`). Needs P22 to P25 (plan:1411).
8. **P26.** Release gate per §34 (plan:1639-1668): capability criteria, release evidence, clean branch, CI green on the release commit, package validation, and "`main` changed only by the intended merge" (plan:1665-1666). Owner action: "Unione su main e rilascio" [PINNED overrides.js:56].

Dates: none stated in the plan or records for these steps. The roadmap gives duration ranges in `overrides.js` for each phase (for example P20 `dur:[9.5,16.5,28]`, P26 `dur:[0.5,1,2]`) with no unit written in the file (UNVERIFIED unit; probably days). Not converted to dates here.

## 4. Conflicts between sources

- **P22 Depends.** Plan:1232 says P21. `overrides.js:48` says `after:['P28']`. P28 is not in the plan's V1 phase table read here (a record `v1-P28.json` exists) (UNVERIFIED what P28 is). Plan wins for Depends in this note.
- **P23.** Plan:1270 says P22. `overrides.js:51` says `after:['P21','P22']`.
- **P24.** Plan:1290 says P23. `overrides.js:53` says `after:['P23']`. Matches.
- **P25.** Plan:1352 says P24. `overrides.js:54` says `after:['P21']`. Conflict. The plan text says P24 "must describe the audited system".
- **P25.5.** Plan:1411 says P22, P23, P24, P25. `overrides.js:55` says `after:['P23']`. Conflict.
- **P26.** Plan:1434 names P24 and P25. §34 names P0 to P25.5 (plan:1663). `overrides.js:56` names Pilota, P24, P25, P25.5. Matches §34 except the "Pilota" node, which is not in the plan's phase table (UNVERIFIED).
- **ROADMAP.md** (2026-10-22) and the phase records (up to 2026-11-10) give different P21 percentages and states at different dates. The records are newer; the summary is older.

These conflicts are listed for the owner or the plan owner to settle. This note does not choose.

## 5. Owner questions that bear on V1 gate state

Quoted ids and text as they appear in the sources. None is answered here.

- **ADR-0021** (provider terms before first real headless call) — `Status: OPEN` [PINNED decisions/ADR-0021.md:3]. Blocks D15 and so the P20 "observed run" [PINNED p20-design-gate.md:155, 336].
- **p20-design-gate D11, D12, D13 (breaker drills), D14, and the order of §5 after slice F** — "not yet decided and are not inferred" [PINNED p20-design-gate.md:5-6].
- **p20-design-gate O4, O5, O6, O7** — marked OPEN [PINNED p20-design-gate.md:1217, 1226, 1229, 1251]. These sit in a V3e/execution passage; their link to P20 closure was not traced (UNVERIFIED).
- **p20-design-gate D15** — approved as "ready except for the observed run" [PINNED p20-design-gate.md:356].
- **Owner action, P20 slice K** — "la prova finale (K) è ancora da fare" and "le sei prove a mano e la sessione da 3 ore sono ancora tue" [PINNED v1-P20.json].
- **Owner action, P21 slice K** — "la prova K (tua, circa 3 ore)" [PINNED v1-P21.json pctNote].
- **Owner action, P25.5** — "Ok per ogni progetto spostato" [PINNED overrides.js:55].
- **Owner action, P26** — "Unione su main e rilascio (azione tua)" [PINNED overrides.js:56].
- **Owner push OK** — ROADMAP.md Track 1: "then the owner's push OK" for the T-130 merge [PINNED ROADMAP.md].
- **Q-P26** (owner decisions index, "Questions raised outside the numbered set") — "May the tray (V2-A3a) be built before the V1 gate P26?" [PINNED docs/research/2026-12-v2-owner-decisions-index.md:176]. This is a V2 question; it is listed because it depends on P26.
- Plan §33 Q22 is DECIDED (build removal, ADR-0052) and is not open [PINNED plan:1626].

No question id was invented. The owner decisions index has no V1 P20 to P26 id beyond Q-P26 and PV-27 Q7 ("Gate order: after P20 (PV-10) or V1.x with no P20", index:134, WAIT) [PINNED].

## 6. Not verified

- Whether the G6 tests pass at `pv20-int35`. Not run (no tests allowed in this task).
- Whether any P21 slice is merged to `archeus-v1-rearchitecture` or `main`. Not checked with git on those refs (UNVERIFIED).
- The P19.5 exit line (plan:1125) cited by the critical-path note.
- What P28 is in the roadmap's `overrides.js:48`.
- The "Pilota" node in `overrides.js:52, 56`.
- The unit of the roadmap duration ranges.
- Whether any run record in `.collab/runs/` records an observed run for D15 (searched for PV-19 and ADR-0021; only unrelated T-cards and patch files matched) [PINNED grep].

## 7. Denials

None. No tool call was denied in this run.
