# PV-19 design note: the observed run of ADR-0049 through Core

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no real CLI or model call. Nothing here authorises a P20 slice, a V2 production phase, a push, or a change to the backlog row. Owner questions PV19R-Q1 to PV19R-Q5 are open; each has one recommendation, and the owner decides. Blockers R63-01, R63-02 and R63-05 were not read for content and not touched.

This note covers PV-19 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line 498), the one row picked for card pv20-fyq655. The card's GOAL text says "class R row", but none of the four candidate rows (PV-2, PV-8, PV-19, PV-21) is class R: PV-2 is V2, PV-8 is V1.x, PV-19 is V1 and PV-21 is V2. The card's list was used. All five class R rows (PV-1, PV-13, PV-16, PV-18, PV-23) already have notes, so the card's STOP rule does not apply to them; none of the four named rows has a note by file name or title, so the card proceeds. PV-19 was chosen over PV-8 because both have one written prerequisite, but PV-8 also has an unmet scheduling fact: the audit finds no scheduling of O5 (`docs/research/2026-12-v2-row-status-audit-r64.md` line 31 and line 82), while PV-19 is in P20, which starts only after P19.5 is finished (V2 lines 56-57), and its one open item is the owner answer to ADR-0021 (audit line 42 and line 80). PV-2 has four or more open prerequisites (PV-1 report not written, XR-4, XR-9, A0c if XR-4 = B), and PV-21 has an ADR amendment, an index gap and licence items. The note is the design for the observed run, not for the 2026-10-07 closeout evidence, which it reads as input.

Base: branch `pv20-int36` at `131cf2b5` (read only). Round 65 (pv20-fyq658) cites `V2:56-57` was re-read on base `02218089`; `V2:56-57` is the P20 sequencing rule (P20 does not start until P19.5 is finished). Card worktree `D:/archeus-worktrees/pv20-fyq655` was created from that SHA on branch `pv20-fyq655`. Every file:line below was opened on this base. Repo-relative paths only.

Abbreviations: `gate:n` = `docs/architecture/p20-design-gate.md` line n; `item N` = that gate's numbered section 12 item; `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n; `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n; `r64:n` = `docs/research/2026-12-v2-row-status-audit-r64.md` line n.

## 1. What PV-19 asks

**Row text (V2:498):** "Observe one real execution per ADR-0049 source rule". Owner: harnesses/execution. Phase: P20. Prerequisite: "ADR-0021 answered for one harness". ADR first: no. Class: V1. Acceptance: "recorded inventory matches the flags; the login survives or the fallback is shown; exit-2 and halt behaviour observed". Status: "blocked (ADR-0021)".

The acceptance has three clauses, and the gate's verification labels map onto them:

| Clause (V2:498) | Gate labels (item 70 table, gate:1385 onward) |
|---|---|
| recorded inventory matches the flags | V3f (inventory matches what loads), with V3a-V3e |
| the login survives, or the fallback is shown | V2 (login survives) and the fallback list in `RECORDED_ONLY` |
| exit-2 and halt behaviour observed | V5b (deny), V5c (halt), V5d (crash), V5e (Core silent) |

**Requirement sources:** ADR-0049 Decision (`docs/architecture/decisions/ADR-0049.md` lines 96-131): all three settings sources in scope; exclude by default; explicit recorded opt-in; always-on inventory; fallback to recorded-only "stated rather than hidden" if narrowing breaks the login; deny by exit code 2; halt keeps `continue: false` form, "must be observed, not assumed" (ADR-0049 lines 122-131). Plan (`docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md` lines 1154-1161): "P20 builds it (PV-10) and observes it on one real execution per source rule (PV-19, which needs ADR-0021)". Gate D15 (gate:356): "No observed-run evidence is claimed before it is performed ... ready except for the observed run until ADR-0021 is resolved and the real run is done".

## 2. What the repo already has (base 131cf2b5)

### 2a. Built and recorded

- **Inventory and argv:** `archeus/harnesses/sources.py`. The docstring at lines 1-40 says the inventory is a prediction taken before the spawn (`observed: false`), and that a PV compares it with what loaded (lines 21-23). `RECORDED_ONLY = ()` at line 64: no source falls back, "until PV-19 says so". `take()` at line 268; `flag_argv()` at line 461, which always passes `--setting-sources` (line 464).
- **Adapter:** `archeus/harnesses/claude_code/adapter.py`: `_settings()` at line 173 writes the hook into the execution's settings file; `inventory()` at line 227 calls `sources.take()`; `HOOK_TIMEOUT_S = 120` at line 48, with the comment that Archeus's own hook deadline (60 s) comes first.
- **Core takes the inventory before the spawn:** `archeus/core/execution/manager.py` lines 364-372. The execution records `inventory_sha256` (`archeus/core/domain/entities.py` lines 1189-1190).
- **Opt-ins:** `archeus/core/application/optins.py` (line 1: ADR-0049 section 2; `set_opt_in` at line 37).
- **Hook answers:** `archeus/harnesses/hook.py`. `DENY_EXIT = 2` at line 75. `decision()` at line 86: the halt form at lines 90-98 carries both `continue: false` and `permissionDecision: deny` (the O4 correction, gate item 68). `guarded()` at line 324 turns any escaping error into the deny.
- **Fake agent:** `archeus/harnesses/fake_agent.py` lines 21-26 model exit 2, the halt and the non-blocking codes as the O4 decision describes them.
- **Terms gate in Core (ADR-0021's second check):** `archeus/core/application/resources.py` `terms_permit()` at line 731 is a fresh read; scripted fakes are exempt; a real adapter needs `headless == 'permitted'`. It is called at `archeus/core/execution/manager.py` line 261 (before the adapter runs) and line 476 (for a resume binding). `decide_provider_terms` is at `archeus/core/application/calls.py` line 66.
- **Unit tests:** `tests/v1/unit/test_settings_sources_units.py` (E01-E25; E10 at line 210 asserts `RECORDED_ONLY == ()`); `tests/v1/unit/test_gaps_harnesses_hook.py` (E16 deny, E17 allow and halt JSON, E18 crash, E19 Core silent); `tests/v1/unit/test_gaps_harnesses_fake_agent.py` (E20, E23: both halt forms).
- **Live harness pattern:** `tests/v1/integration/test_claude_code_live.py` line 4: the real adapter runs only with `ARCHEUS_REAL_HARNESS=1`; "It spends real quota, so it never runs in CI or by default". Its tests are S1 (line 39) and S5 (line 50). They are not PV-19 tests.

### 2b. Evidence already recorded (from the gate, not re-run here)

- **Closeout, 2026-10-07 (gate item 58-60, gate:1141-1215):** 25 direct CLI runs with `--model haiku` on one account, Claude Code 2.1.291, not through Core. Results: V3f FAIL, V5c-V5e FAIL (the halt did not block a call the CLI would refuse), V2 PASS for this account. The gate says ADR-0021 was not answered and no Core run happened (gate:1144-1146).
- **After O4 and O5 (items 68-69, gate:1291-1340):** the halt form now carries the deny; inventory version 2 follows the observed rule. Item 70 (gate:1385-1420): 27 CLI runs, all exit 0. Recorded: V1 PASS; V2 PASS for this account, other accounts NOT RUN; V3a-V3f PASS (V3f 7/7); V3e observed rule; V3g NOT RUN (no managed settings file on the machine); V5a, V5b PASS; V5c PASS 4/4; V5d PASS 4/4; V5e PASS 4/4; V5f characterised; V5g NOT RUN (unit E22 only).
- **Status after item 74 (gate:1440-1455):** slice E closed for automated and CLI-level evidence. "Still owed": the observed execution through Core (gated by ADR-0021), V2 for other accounts, V3g and V5g, and the manual checks of gate section 10.
- **Audit view:** the PV-10 status in V2:489 ("PV-19 run partly failing (O4, O5 open)") is stale against item 70 (r64:33). The PV-19 row itself ("blocked (ADR-0021)", V2:498) matches the gate (r64:42). This note relies on the row and the gate, not on V2:489.

### 2c. Owner records that already exist (not re-asked here)

- **V2-ADR21** (index:44): record `headless` as permitted for the one harness the observed run needs, after the owner reads that provider's terms; keep `rotation` refused. ADR-0021 status is OPEN (`docs/architecture/decisions/ADR-0021.md` line 3).
- **R61-09** (index:160): do PV-19 runs made before an ADR-0021 record count as PV-19 evidence? Owner rules first; the row stays blocked until then. The 2026-10-07 runs in item 58 and item 70 are the case R61-09 asks about. This note does not re-ask it.

### 2d. Not found

- No tracked test in `tests/v1/integration` names PV-19 (grep for `PV-19`, `PV19` and `pv19` returned nothing there). The 2026-10-07 probe scripts and streams were kept outside the repository (gate:1143, item 58).
- No Core-run observed-run harness for PV-19 (no file or test that starts a Core execution with the real adapter, the inventory check and the evidence record).
- No PV-19 evidence record in the repository.
- No managed-settings file on the development machine (gate item 70, V3g). Not searched further.

## 3. Options

**A. Repeat the direct-CLI probes as a tracked script and record the result.** The 2026-10-07 probes become a repository script (not Core). Pro: cheap; no Core run needed; closes V3f, V5c-V5e with reproducible evidence. Con: it is not "through Core" as V2:498 and D15 require; it runs real model calls without the ADR-0021 record the gate says must come first; it does not test the Core terms gate or the Core mailbox path that the halt depends on.

**B. One observed run through Core after the owner answers V2-ADR21 for Claude Code.** Use the existing live pattern (`ARCHEUS_REAL_HARNESS=1`, the real adapter, the real hook answering through the mailbox), one run per source rule, with `terms_permit` checking the record before the spawn. Record the inventory, the outcomes and the NOT RUN items in one evidence record. Pro: matches V2:498 and D15 exactly; uses the ADR-0021 gate as designed; the Core path is the one the halt and the crash cases depend on. Con: needs the owner answer first; spends real quota; slower.

**C. Close PV-19 on the existing 2026-10-07 and item 70 evidence.** Set the row to done, citing the gate. Pro: no new work. Con: the row asks for a run through Core; the probes were direct CLI runs before ADR-0021 was answered (the R61-09 question, still open); V5g and V3g are NOT RUN; the one-account login proof is not the row's "login survives" for other accounts.

## 4. Recommendation: option B

Run the observed execution through Core, one run per ADR-0049 source rule, only after V2-ADR21 is answered for Claude Code. Keep the gate's own V-labels as the acceptance keys and carry the NOT RUN items (V2 for other accounts, V3g, V5g) into the evidence record unchanged, with their reasons, never as PASS by absence. The 2026-10-07 results stay as input: they show which tests are likely to pass, and they are not the row's evidence. Option A could be kept as a cheap regression probe later, but it does not close the row.

Why B over C: the row and D15 both say the observed run is through Core and that no evidence is claimed before it is performed (gate:356). The halt and crash results depend on the Core mailbox path, which the direct probes did not use (the probes used a stub Core, item 70).

## 5. First tests (names and what each asserts; no code)

Each test is marked **fake** (runs with the fake agent, no CLI, no quota) or **real** (needs the real CLI, an account and an ADR-0021 record; skipped unless `ARCHEUS_REAL_HARNESS=1` and the record is `permitted`).

1. `test_pv19_no_real_spawn_without_a_terms_record` (fake): with `headless` not `permitted` for the harness, a Core execution is not spawned and no model call is made. Asserts the `terms_permit` refusal at manager.py:261 and :476.
2. `test_pv19_inventory_is_stored_before_the_spawn` (fake): the inventory row and `inventory_sha256` exist before the process starts, and the argv equals `flag_argv()` of the stored record (E21 extended to a Core run).
3. `test_pv19_inventory_matches_the_init_event` (real): every predicted-loaded item equals the `init` event's list, for each opt-in combination run (V3f). Asserts equality, never a subset.
4. `test_pv19_login_survives_each_narrowing` (real): under `""`, `user`, `project`, `local`, `--plugin-dir` and `--mcp-config`, `apiKeySource` is `none` and the model turn completes (V2). Other accounts are recorded NOT RUN, not skipped silently.
5. `test_pv19_excluded_sources_do_not_run` (real): hook markers appear only for opted-in sources (V3a).
6. `test_pv19_deny_blocks_the_call_with_its_reason` (real): exit 2, the call does not run (no side-effect file), the reason reaches the model (V5b).
7. `test_pv19_halt_blocks_the_call_and_stops_the_session` (real): the built halt form blocks a call the CLI allows and one it would refuse, the call does not run, `terminal_reason` is `hook_stopped`, and `halted.json` is written (V5c, through Core).
8. `test_pv19_hook_crash_and_core_silence_fail_closed` (real): a hook crash and a Core that never answers both end blocked and stopped (V5d, V5e, through Core).
9. `test_pv19_evidence_record_lists_not_run_items_as_not_run` (fake): the evidence record marks V3g, V5g and other accounts NOT RUN with a reason, and never PASS by absence.
10. `test_pv19_evidence_record_holds_no_identity_or_environment` (fake): the record holds versions, flags, item results and counts; no environment block, no account identifier, no home path (the sources.py rule at lines 1-40, checked end to end).

Tests 1, 2, 9 and 10 can run in CI. Tests 3-8 are the observed run and run only once.

## 6. Owner questions

- **PV19R-Q1:** Does the V2-ADR21 answer for Claude Code cover one Core-run observed execution per source rule and nothing more (no other harness, `rotation` still refused)? **Recommendation: yes, exactly that scope, as index:44 already words it.**
- **PV19R-Q2:** Which accounts must show "the login survives" for the row to pass? **Recommendation: this one account is enough to pass the row; other accounts and API-key accounts stay NOT RUN on the row with their reason.**
- **PV19R-Q3:** Are V3g (managed settings) and V5g (`guarded()` exit-2 fallback against the real CLI) accepted as NOT RUN with a reason, or does the owner want a managed-settings setup on a test machine? **Recommendation: accept NOT RUN with reasons; do not create managed settings on a development machine.**
- **PV19R-Q4:** Must the observed run repeat the halt and crash cases (V5c-V5e) through Core, or is the CLI-level rerun in item 70 enough? **Recommendation: repeat them through Core in the same run, because the halt and crash answers depend on the Core mailbox path that item 70 replaced with a stub Core.**
- **PV19R-Q5:** Is one run per source rule (user, project, local, plugin, MCP server, skill) enough for the row's "one real execution per source rule", with the flag combinations covered by the CLI-level runs? **Recommendation: yes, one Core run per source rule, as V2:498 and plan lines 1160-1161 say; combinations stay at CLI level.**

Not new, and not re-asked: whether the 2026-10-07 runs count (R61-09, index:160); the ADR-0021 answer itself (V2-ADR21, index:44); the stale PV-10 status at V2:489 (r64:33).

## 7. Risks and failure modes

- **Real quota and account use:** the observed run makes real model calls on the owner's account. Run one at a time, with a time limit, and only after PV19R-Q1 is answered.
- **Halt form:** O4 changed the halt JSON after the probe (item 68). The observed run must test the built form, not the candidate probed on 2026-10-07.
- **Inventory over-report:** V3f was FAIL before O5 and PASS after (item 70, 7/7). Any later change to `sources.py` must keep test 3 green.
- **Stub Core:** item 70 used a stub Core on the mailbox. Test 7 and 8 depend on Core answering or not, so a stub result does not carry over.
- **Fallback never used:** `RECORDED_ONLY` stays empty while the login survives for the tested account (`sources.py:64`, test E10). A different account could need the fallback; it would then be recorded, not inferred.

## 8. Limits of this note

- No run, no code read beyond the cited lines, no CLI or model call, no network.
- Gate results are quoted from the gate's own records (items 58-74). They were not re-observed here.
- Line numbers are on base `131cf2b5`; the gate and the V2 document may change.

## 9. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 66, 489, 498 (PV-19 and PV-10 rows)
- `docs/architecture/decisions/ADR-0049.md` lines 96-131; `docs/architecture/decisions/ADR-0021.md` line 3 and the Mechanism section
- `docs/architecture/p20-design-gate.md` lines 351-356 (D6, D15), 1141-1215 (closeout, items 58-60), 1291-1340 (items 68-69), 1385-1420 (item 70), 1440-1455 (item 74)
- `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md` lines 1154-1190
- `docs/research/2026-12-v2-owner-decisions-index.md` lines 44 (V2-ADR21), 160 (R61-09)
- `docs/research/2026-12-v2-row-status-audit-r64.md` lines 31, 33, 42, 80, 82
- Code and tests as cited in section 2
