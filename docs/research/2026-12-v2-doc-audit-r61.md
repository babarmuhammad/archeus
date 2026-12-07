# V2 document audit, round 61 (pv20-fyq562)

Citation check 2026-12-07 (fyq1126): MOVED: archeus/core/domain/entities.py:575-590 -> line 619 (quote: CONSTRAINT_SPECS). GONE: docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11 (quote 'propose native AppContainer with a named pipe. The': never in file history); docs/research/2026-12-pv23-state-vocabulary-design-note.md:233 (quote 'propose native AppContainer with a named pipe. The': never in file history); docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:499 (quote 'decided (ADR-0053)': removed by e177f847 V2 doc: fix PV range, PV-10/PV-13 status and stale cites); archeus/harnesses/claude_code/adapter.py:215 (quote 'tools.tool_argv(...)': removed by 17a4d100 P20 slice F: Claude Code executions get tool removal beneath the hook (PV-22, ADR-0052)); archeus/harnesses/claude_code/tools.py:1-8 (quote 'tools.tool_argv(...)': never in file history).

Status: research note, docs only. No product code, no tests run, no network. The V2 document
(`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`) and every other file were not edited.

Checked at base `00284808` (worktree `pv20-fyq562`). Line numbers are for that base.

## Scope and method

- Read first: `docs/research/2026-12-v2-doc-audit-r60.md`. Its gaps G1 to G9 and X1 were
  re-checked in the V2 document. All are applied (XR-14 register lines 440 to 468, row 10 line 75,
  row 17 line 82, row 24 line 89, PV-5 line 484, row 18 line 83, XR-4 option B line 373, section 12
  line 686, PV-20 lines 499 and 517, A3a and A3b security boundaries lines 187 and 197). Not repeated.
- Read against: ADR-0037 (Amended), ADR-0049, ADR-0050, ADR-0051, ADR-0052, ADR-0053 (headers and
  cited sections), ADR-0021 and ADR-0024; the 2026-12 notes (pv23, pv27, pv28, the ADR-0053
  amendment proposal, the parakeet licence check, the agent coordination research, the v2 seam audit,
  the v2 A0a survey and the owner decisions index); the plan and testing strategy cross-references;
  the code and commit history for the P20 slices.
- Counted by hand and by grep: section 1 has 24 rows, section 5 has 28 PV rows (PV-1 to PV-28),
  section 4 has 14 XR entries, section 12 has 10 rows, section 11 has 16 rows, section 0 has 6 rows.
  Section 7 covers F-1 to F-56 exactly once (range notation expanded by hand).
- No dependency cycle between phases was found (A0c to A3a, A1 to A3b, A2 to A3b, A4 and A5 to PV-20,
  PV-27 to PV-10, PV-24 and PV-28 to PV-23, PV-26 to PV-25).

## Findings

### R61-01 (wrong)
- Quote: `backlog (PV-1…PV-22)`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:12`.
- Evidence: section 5 defines PV-1 to PV-28 (lines 480 to 507, 28 rows). PV-23 to PV-28 were added on 2026-12-02.
- Fix: change to "PV-1…PV-28".

### R61-02 (blocks)
- Quote: `## 12. Decisions still waiting for the user`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:673`, and its table at lines 676 to 686.
- Evidence: the table has no row for the Windows boundary ruling. `docs/research/2026-12-v2-owner-decisions-index.md:14` ranks it second and says it blocks PV-20 cards A and B, which V2-A5 needs. `docs/architecture/decisions/ADR-0053.md:3` still names MXC as the backend, and `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11` and `:88` propose native AppContainer with a named pipe. The owner index also lists PV-23 Q1 (display or stored state, `docs/research/2026-12-pv23-state-vocabulary-design-note.md:233`), which PV-28 wording waits on. Neither is in section 12.
- Fix: add rows for the ADR-0053 backend amendment (blocks PV-20 cards, needed before V2-A5) and PV-23 Q1 (blocks PV-28 wording).

### R61-03 (wording)
- Quote: `decided (ADR-0053)`, PV-20 status cell, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:499`.
- Evidence: ADR-0053 is DECIDED for the architecture, but its backend is contested by the 2026-12 amendment proposal (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`, `:88`). The proposal is not yet applied to the ADR.
- Fix: "decided (ADR-0053 architecture); backend amendment proposed 2026-12, not applied".

### R61-04 (wrong)
- Quote: `a pre-execution hook checks CPU and free memory` and `ADR-0049 hook rule (PV-10) | no`, PV-27 row, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:506`.
- Evidence: the draft chooses a Core-side start gate in `manager._spawn`, not a hook (`docs/research/2026-12-pv27-resource-gate-adr-draft.md:34`). It rejects the per-tool PreToolUse hook as alternative C (`:73`). It says a new record is needed ("a new record would be ADR-0054", `:6`), so "ADR first? no" is wrong. It says the prerequisite "ADR-0049 hook rule (PV-10)" should change (`:83`).
- Fix: PV-27 row: "a Core start gate in the spawn path (`manager._spawn`) refuses with the measured numbers", prerequisite "the ADR-0054 record", ADR first "yes".

### R61-05 (wrong)
- Quote: `PV-13 … | ready-to-research`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:492`; the graph still shows the study as pending at line 636 (`PV-13 ─► Windows sandbox study ─► PV-20's ADR`).
- Evidence: `docs/architecture/pv13-windows-os-confinement-study.md:3` says "Status: DELIVERED" (2026-10-07). `docs/architecture/decisions/ADR-0051.md:110` says "PV-13 is the prerequisite study and is now delivered".
- Fix: status "delivered 2026-10-07 (pv13 study)"; graph line 636 to "delivered".

### R61-06 (wrong)
- Quote: `decided; waiting for P20` (PV-22, line 501); `The tool allowlists specified in execution-architecture §2 were never built` (line 70); `adapter.py:117-126 passes no tool allowlist` (line 451); `DECIDED; built in P20 (after P19.5)` (line 518).
- Evidence: commit `17a4d100` "P20 slice F: Claude Code executions get tool removal beneath the hook (PV-22, ADR-0052)". `archeus/harnesses/claude_code/adapter.py:215` calls `tools.tool_argv(...)`. `archeus/harnesses/claude_code/tools.py:1-8` implements the `--tools` allow-form and never passes `--allowedTools`.
- Fix: PV-22 status "slice F built (17a4d100); acceptance pending ADR-0021 observed run"; line 70 to "built in slice F (17a4d100); not yet observed".

### R61-07 (wrong)
- Quote: `adapter.py:117-126 passes no tool allowlist and no --add-dir` (line 451) and `archeus/harnesses/calls.py:52` (line 452).
- Evidence: there is no `archeus/harnesses/adapter.py`; the file is `archeus/harnesses/claude_code/adapter.py`, and lines 117 to 126 there are the usage and result parser. In `archeus/harnesses/calls.py` line 52 is a usage-figures docstring; the write-tool disallow is at line 74.
- Fix: cite `archeus/harnesses/claude_code/adapter.py:215` and `archeus/harnesses/calls.py:74`, or mark the line 451 to 452 evidence as the 2026-10-03 state.

### R61-08 (wrong)
- Quote: `Message has no modality field (entities.py:575-590)`, row 12, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:77`.
- Evidence: `archeus/core/domain/entities.py:575-590` is `CONSTRAINT_SPECS`. `class Message` is at `archeus/core/domain/entities.py:698`.
- Fix: replace the cite with `entities.py:698`.

### R61-09 (blocks)
- Quote: `blocked (ADR-0021)`, PV-19 status, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:498`.
- Evidence: commit `a7346230` "PV-19 verified against the real CLI" says 25 runs with "no ADR-0021 record". Commit `a55855aa` reports a PV-19 rerun of 27 runs that passes. `docs/architecture/decisions/ADR-0021.md:3` still says "Status: OPEN". Either the runs count as PV-19 evidence (then the status is stale) or they do not (then the record must say so). This affects P20 acceptance.
- Fix: owner rules whether the runs without an ADR-0021 record count; the row then says "blocked (ADR-0021); runs before the record do not count" or "verified".

### R61-10 (wrong)
- Quote: `decided; waiting for P20` (PV-10, line 489).
- Evidence: P20 slice E closeout is committed (`a7346230`, `a55855aa`), and its body records the exclusion, inventory, narrowing and exit-code-2 deny checks as passing.
- Fix: status "slice E closeout committed (a7346230); acceptance pending PV-19".

### R61-11 (wrong)
- Quote: PV-23 `ready-to-research` (line 502) and PV-28 `ready-to-research` (line 507).
- Evidence: `docs/research/2026-12-pv23-state-vocabulary-design-note.md:1` is "revision 2". `docs/research/2026-12-pv28-task-fields-design-note.md` exists (153 lines, with an owner-questions section).
- Fix: status "design note drafted; owner questions open" for both.

### R61-12 (wrong)
- Quote: `execution-architecture §5 (HTTP /v1/hook/evaluate, 5 s) and §1 (policy_hook.py path)`, row 16 of section 11, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:671`.
- Evidence: `docs/architecture/execution-architecture.md` contains neither `/v1/hook/evaluate` nor `policy_hook.py`. Its section 5 (from line 202) names `policy_hook (PreToolUse)` at line 207 and records the as-built wait "default 60 s" at line 231. The HTTP text is in `docs/architecture/p11-design-gate.md:92`, which says HTTP is the wrong channel.
- Fix: cite "execution-architecture §5 line 231 (as built, 60 s) and p11-design-gate.md:92 (HTTP channel)".

### R61-13 (wrong)
- Quote: `the idle invariant (R1);`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:113`.
- Evidence: R1 in `docs/architecture/testing-strategy.md:122` is "A session resumes on its own harness's configuration". The idle invariant is `docs/architecture/decisions/ADR-0024.md:13` (item 2).
- Fix: "the idle invariant (ADR-0024, item 2)".

### R61-14 (wording)
- Quote: `(G1–G5 extended)`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:146`.
- Evidence: `docs/architecture/testing-strategy.md:102-127` (section 2) defines G1 to G5 as persistence, context, one model, audit and estop. The grammar and conversation gates named G1 to G5 are at `docs/architecture/testing-strategy.md:271-275` (section 8).
- Fix: "(testing-strategy §8 G1–G5 extended)".

### R61-15 (wording)
- Quote: `PV-20 built (ADR-0051 §5)`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:227`.
- Evidence: `docs/architecture/decisions/ADR-0051.md:75` says PV-20 is "required before V2-A5 (desktop control) reaches production". ADR-0053 says parts are built and none is admitted to production dispatch.
- Fix: "PV-20 admitted to production dispatch (ADR-0051 §5)".

### R61-16 (wording)
- Quote: class cell `V1.x/V2`, PV-20 row, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:499`.
- Evidence: the class key at lines 472 to 476 defines V1, V1.x, V2 and R only.
- Fix: class "V1.x" (state V2-A5 gate in the phase cell).

### R61-17 (wording)
- Quote: class cell `R` with phase `V1.x (field gaps) / V2 (client view)`, PV-28 row, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507`.
- Evidence: class R means research only (line 476), but the PV-28 row includes tests per added field.
- Fix: class "V1.x".

### R61-18 (wording)
- Quote: PV-2 prerequisites `PV-1, XR-4, XR-9` (line 481); graph `XR-4 ○ + XR-7 ○ + XR-9 ○ + A0a ─► PV-2, PV-3 ─► V2-A1 ─► [A1 gate]` (line 641).
- Evidence: section 2 requires A0c for V2-A1 when XR-4 picks option B (line 134). Neither line shows it. "[A1 gate]" is not defined in the document.
- Fix: add "A0c if XR-4 = B" to both lines, and define "[A1 gate]" as the section 2 V2-A1 acceptance.

### R61-19 (wording)
- Quote: PV-1 `ready-to-research` (line 480).
- Evidence: `docs/research/2026-12-v2-a0a-survey.md` exists (state at 2026-12-02, candidates partly filled).
- Fix: status "survey in progress (2026-12-v2-a0a-survey.md)".

### R61-20 (wording)
- Quote: `.collab/QWEN-CARD-T-2249.md`, PV-28 row, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:507`.
- Evidence: `.collab` is not tracked in git and does not exist in this worktree, so the cited file cannot be read from the repo.
- Fix: describe the card format in the row and drop the path.

## Counts

| Severity | Count | IDs |
|---|---|---|
| blocks | 2 | R61-02, R61-09 |
| wrong | 10 | R61-01, R61-04, R61-05, R61-06, R61-07, R61-08, R61-10, R61-11, R61-12, R61-13 |
| wording | 8 | R61-03, R61-14, R61-15, R61-16, R61-17, R61-18, R61-19, R61-20 |
| Total | 20 | |

## Other notes found in passing (not counted: they are in other files)

- `docs/research/2026-12-v2-seam-audit.md` section 2, row U2, says V2-A1 forbids voice devices from holding `approve`. The V2 document's V2-A1 section (lines 130 to 153) has no such text.
- `docs/research/2026-12-v2-seam-audit.md` cites "section 13" of the V2 document. Section 13 is not in this worktree.
- `docs/research/2026-10-external-research.md` finding table, row 38, maps the wake word to PV-5. The V2 document maps it to PV-21.
- `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:826` cites "R1 (testing-strategy §6)" for the idle invariant. R1 is at testing-strategy line 122, section 2.

## Not checked

- The 2026-12-02 owner ruling in `.collab/runs/owner-answers-r52.md` is not tracked and is absent here. The ADR-0053 backend question (R61-02) rests on the proposal and the owner index.
- ADR-0053 (498 lines), ADR-0049, ADR-0050 and ADR-0052 were checked by their headers, status lines and the cited sections only, not read in full.
- Commit messages `a7346230` and `a55855aa` were read; the PV-19 runs were not re-run (R61-09).
- The code checks are reads of the worktree at `00284808`. No test was run.
- Plan §31.1 and §31.3 and testing-strategy §7 were cited by the V2 document only for existence and section number, not for content.
- The section 13 text of the seam audit and the five missing research notes could not be checked against the V2 document (not in this worktree).
