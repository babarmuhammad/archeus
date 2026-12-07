# PV-13 readiness checklist note

Citation check 2026-12-07 (fyq1126): MOVED: archeus/node/mxc_boundary.py:82 -> line 22 (quote: available()). GONE: docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11 (quote 'SECURITY_CAPABILITIES': never in file history).

Status: **DRAFT, not accepted.** Docs only: one note. No code, no tests, no build, no run of any process. Nothing here authorises a V2 production phase, a push, a change to the backlog row, or a change to ADR-0051, ADR-0053 or the PV-13 study. Owner questions PV13R-Q1 to PV13R-Q6 are open; each has one recommendation, and a recommendation is not a decision.

Base: branch `pv20-int36` at `6076c5d7`, read in card worktree `pv20-fyq649`. Every file:line below was opened on this base. The r64 audit cites base `dc810369`; its PV-13 entry was re-checked here, not trusted. Round 65 (pv20-fyq658) cites were re-read on base `02218089`: the tracked ADR-0053 amendment proposal `:11`, `pv20-execution-isolation-design.md:1019`, study `:23`.

**Which artifact, and why.** I wrote a readiness checklist, not a new deliverable. The PV-13 row's first deliverable (V2 row at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:492`, column "Acceptance / evidence") is "dated report: confinement achievable for a Node CLI plus its child shells". That report exists: `docs/architecture/pv13-windows-os-confinement-study.md`, status DELIVERED, dated 2026-10-07 (study `:1-3`). The existing `docs/research/2026-12-pv13-confinement-status-note.md` is a status note about that study, not the deliverable, so it is not replaced here. Nothing the column asks for is missing. PV-13 has no production phase of its own. The first production card that PV-13 feeds is the PV-20 first build step: the minimal confinement proof that the study names (study `:267-276`). This note is the checklist for that card, so it can start the same day the owner says go.

## 1. Scope and verdict check

- PV-13 is class R, phase "before PV-20", prerequisites "—" (`ARCHEUS_V2_ASSISTANT_LAYER.md:492`). The r64 audit gives READY (`docs/research/2026-12-v2-row-status-audit-r64.md:36`).
- **Finding 1 (verdict).** The audit's own rule says READY needs "no open owner question" (audit `:11`). Six owner questions PV13-Q1 to PV13-Q6 are open on the note that covers this row (`docs/research/2026-12-v2-owner-decisions-index.md:165-174`). The audit reads them as PV-20 questions. PV13-Q1 (authorise the proof) sits on the proof's own path. PV13-Q2 (which backend) is answered by the 2026-12-02 ruling, pending confirmation and ADR reconciliation. See PV13R-Q1.
- **Finding 2 (backend for the proof).** The working basis is the owner ruling of 2026-12-02: native AppContainer with a named-pipe broker, build and design follow it until the owner says otherwise (quoted in `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`). The study's proof uses the native `SECURITY_CAPABILITIES` call (study `:267-278`), so it follows that basis. ADR-0053 still names MXC as the selected backend (`docs/architecture/decisions/ADR-0053.md:3`). That conflict is an owner item (Q-R60-CODEX45; its text is not in any tracked file on base) to be reconciled by the owner. This note does not edit the ADR.
- **Finding 3 (no harness in repo).** `SECURITY_CAPABILITIES` and `ERROR_NOT_APPCONTAINER` appear only in `docs/architecture/pv13-windows-os-confinement-study.md` and `docs/architecture/pv20-execution-isolation-design.md` (§7.3, `:943`). Not found: any spike harness file in `archeus/` or `tests/`.

## 2. Owner questions that gate the first production card

Answer these in order. PV13-Q1 and PV13-Q2 already exist in the index and are not repeated. PV13-Q1 gates the card; PV13-Q2 is listed to record the ruling and the ADR reconciliation.

- **PV13-Q1** (index `:169`): authorise the proof now. Gate: must be "go" before any card runs. Recommendation (from the note): wait for the PV-20 go-ahead.
- **PV13-Q2** (index `:170`): confirm the 2026-12-02 ruling (native AppContainer with a named-pipe broker, `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`) and reconcile ADR-0053, which still names MXC (owner item Q-R60-CODEX45; its text is not in any tracked file on base). Gate: none for the native path; the card follows the ruling until the owner says otherwise. Recommendation: confirm the ruling and keep the ADR reconciliation as an owner item. Do not edit ADR-0053 here.

Not on the proof's path, so not gating this card: PV13-Q3 (Windows Sandbox tier), PV13-Q4 (B2 trigger, PV-20 ADR), PV13-Q5 (hardlink residual), PV13-Q6 (network egress, P23). The licence rows LIC-G1 to LIC-G5 (index `:182-186`) cover voice, TTS and packaging for PV-1, PV-18 and the packaging rows, not PV-13. S20 and SEAM-Q2 (index `:16`, `:136`, `:341`) cover the PV-20 card B provider transport, not the proof.

New questions, not in the index (checked: no `PV13R` id exists):

- **PV13R-Q1.** Should the r64 verdict for PV-13 become BLOCKED-DECISION? Recommendation: BLOCKED-DECISION on PV13-Q1 under the audit's own §1 rule. PV13-Q2 is answered by the 2026-12-02 ruling, so it no longer blocks; READY would hold once PV13-Q1 is ruled a PV-20 question.
- **PV13R-Q2.** On which host may the proof run? Recommendation: the owner's Windows machine, only after the CPU, free-RAM and running-process check in the user CLAUDE.md passes, and with `ARCHEUS_REAL_BOUNDARY=1` set for that run only (the gate at `tests/v1/integration/test_pv20_isolation_windows.py:41-42`).
- **PV13R-Q3.** Which pins for the MXC path? Conditional: applies only if the owner reinstates MXC by reversing the 2026-12-02 ruling. Not needed on the native path. `archeus/node/mxc_pins.json` holds `UNSET` for the `claude.exe` version and hash, and for the `bin/x64/wxc-exec.exe` and `package.json` files; the SDK version is `1.0.1`. Recommendation: record the exact versions and hashes the proof ran with in the proof report, and write them to `mxc_pins.json` in the same card.
- **PV13R-Q4.** What is the go/no-go set? Recommendation: the four booleans of study §5 (child shell spawns, both processes confined, worktree writable, sentinel and local-token read denied), plus an AppContainer SID check on the child token (the 2026-10-07 launch was discarded for lacking one, study `:276-282`), plus an unconfined baseline that reads the same sentinel.
- **PV13R-Q5.** How many attempts per card? Recommendation: one timeboxed attempt per card. If `ERROR_NOT_APPCONTAINER` appears again for every identity, stop and return to the owner; do not patch the harness again without a new card.
- **PV13R-Q6.** Where does the synthetic sentinel live? Recommendation: created by the test inside a disposable home, never the real `run/local-token` or any real store, as the PV-20 §7.3 review did (`pv20-execution-isolation-design.md:943-955`).

## 3. Code evidence (re-read on base `6076c5d7`)

- `archeus/node/mxc.py:24`: `NATIVE_RUN_ENABLED = False`. The proof must not flip it.
- `archeus/node/mxc.py:322` and `:345`: native MXC execution raises `MxcUnavailable('native MXC execution disabled')` unless the flag or the native switch is on.
- `archeus/node/mxc.py:298-313`: the token report carries `is_appcontainer` and `ac_sid`, the fields the proof must assert.
- `archeus/node/mxc_boundary.py:82`: `available()` returns False unless native run is enabled and the SDK verifies.
- `archeus/node/mxc_pins.json`: `UNSET` for `claude_code` version and `claude.exe`; `mxc_sdk` version `1.0.1` with `UNSET` file hashes; `policy_schema.path` `UNSET`.
- `archeus/node/isolation.py:983`: the platform failure path reads "this platform has no AppContainer boundary". `:2433` reads the `TOKEN_IS_APPCONTAINER` flag.
- `tests/v1/integration/test_pv20_isolation_windows.py:27-44`: the module skips on non-Windows and unless `ARCHEUS_REAL_BOUNDARY=1`. Existing tests include `test_identity_sid_and_package_dir` (`:141`), `test_isolated_process_is_appcontainer_with_no_network_capability` (`:244`) and `test_the_mxc_boundary_is_unavailable_without_its_native_parts` (`:722`). They are opt-in, not run here.
- Not found: a spike harness file calling `SECURITY_CAPABILITIES`, and any test that runs the study §5 proof.
- Documents: study `docs/architecture/pv13-windows-os-confinement-study.md:1-40` (status) and `:238-282` (recommendation and spike); ADR-0051 `docs/architecture/decisions/ADR-0051.md:110-114`, `:141-144` (PV-13 delivered, spike not completed), `:152-153`; PV-20 design `pv20-execution-isolation-design.md:858-860` and `:943-975` (§7.1, §7.3).

## 4. Tests written first (names and assertions, no code)

All in one new Windows-only module under `tests/v1/integration/`, with the same opt-in gate as `test_pv20_isolation_windows.py:27-44`. Run only under PV13R-Q2 conditions.

1. `test_unconfined_baseline_reads_synthetic_sentinel`: an ordinary process reads the disposable-home sentinel. Asserts the read succeeds. Proves the fixture is real, so later denials mean something.
2. `test_node_launches_into_appcontainer`: a Node process started on the native AppContainer path (the 2026-12-02 ruling) reports `is_appcontainer` true and a non-empty AppContainer SID.
3. `test_child_shell_spawns_and_is_confined`: the Node process spawns a child shell; the child token also reports an AppContainer SID (PV13R-Q4).
4. `test_worktree_is_writable_from_confined_process`: a write inside the card's worktree directory succeeds from the confined process.
5. `test_sentinel_read_denied_under_confinement`: the confined process reads the sentinel and gets access-denied.
6. `test_local_token_path_read_denied_under_confinement`: the confined process reads the synthetic local-token path and gets access-denied.
7. `test_go_no_go_booleans_recorded`: writes the four booleans and the SID result to the proof report, and nothing else (no paths, no secrets).

## 5. Files that would be touched

- New: one Windows-only test module under `tests/v1/integration/` (name chosen by the card).
- New: one dated proof report under `docs/research/`, booleans only (follows study §5 "booleans only" rule).
- Conditional: `archeus/node/mxc_pins.json`, only if the owner reinstates MXC and PV13R-Q3 is yes.
- Not touched: `archeus/node/mxc.py` (`NATIVE_RUN_ENABLED` stays False), `archeus/node/isolation.py`, `archeus/node/mxc_boundary.py`, ADR-0051, ADR-0053, the study, the V2 row, the owner index.

## 6. Order of work

1. Owner answers PV13-Q1 and PV13R-Q1 to PV13R-Q6, and confirms the 2026-12-02 ruling (PV13-Q2).
2. Host gate before any run: CPU load, free RAM, running heavy processes, per the user CLAUDE.md. Stop and report if short; do not launch at low priority to get around it.
3. Build the disposable home and the synthetic sentinel only (PV13R-Q6).
4. Run test 1 (unconfined baseline). If it fails, stop: the fixture is wrong.
5. Run tests 2 to 6 in order, with thread caps and below-normal priority, one attempt (PV13R-Q5).
6. Write the proof report (test 7), booleans only.
7. Stop. No PV-20 build follows from this card; PV-20 needs its own go.

## 7. Rollback and abort conditions

- Abort at once if any real credential, token, key or store is read or written (the fixture must be synthetic). Report what was touched; do not clean it up silently.
- Abort if the host gate fails (CPU above about 60 %, free RAM under about 4 GB, or another heavy job of ours still running, per user CLAUDE.md).
- Abort if `ERROR_NOT_APPCONTAINER` returns for every identity again (PV13R-Q5). Record it; no harness patch without a new card.
- Abort if the run would need `NATIVE_RUN_ENABLED` or any production flag changed. That is a new decision, not part of this card.
- Rollback: kill only the PIDs the run started, confirm none remain, delete the disposable home. No production file is changed, so none needs reverting.
- Outcome either way is recorded in the proof report. A no-go keeps ADR-0053 and the study as they stand and goes back to the owner.

## 8. Not decided

- Whether AppContainer works. The study (`docs/architecture/pv13-windows-os-confinement-study.md:23`) and PV-20 §7.3 (`docs/architecture/pv20-execution-isolation-design.md:1019`) both say it is neither proven nor disproven.
- The ADR-0053 backend conflict (PV13-Q2, owner item Q-R60-CODEX45), the MXC pins (PV13R-Q3, only if MXC is reinstated), and whether PV-20 is admitted to production dispatch (ADR-0051 §5).
- Any V2 production phase. None is authorised by this note.
