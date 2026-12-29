# PV-8 design note: skill trust, CI scanning and review metadata

Re-anchored 2026-12-08 (fyq1181), on base `a4fa52bb`. Old text kept below.
- MOVED: `claude_sessions/provision.py:353` is now the "already exists" `step(...)` line. The `install_skill` call is at `claude_sessions/provision.py:355`. The gui_api install calls are at `claude_sessions/gui_api.py:2447` (`install_personal`), `:2452` (`install_project`) and `:2521` (`install_personal`); `:2399`, `:2404` and `:2472` are not install calls. Neither file calls `review_gate`, so that claim holds (grep).

Status: **DRAFT, not accepted.** Design note only. No code, no tests, no build, no CI run, no scanner run. Nothing here authorises a V1.x-O5 slice, a V2 production phase, a push, or a change to the backlog row. Owner questions PV8R-Q1 to PV8R-Q5 are open; each has one recommendation, and the owner decides. Blockers R63-01, R63-02 and R63-05 were not read for content and not touched.

This note covers PV-8 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line 487), the one row picked for card pv20-fyq663. The card named PV-2, PV-8 and PV-21 as candidates, and none of the three had a note in `docs/research/`. PV-8 has the fewest unmet prerequisites: one, XR-3 (`docs/research/2026-12-v2-owner-decisions-index.md` line 36), an open owner question. PV-2 waits on PV-1 (no report written), XR-4, XR-9 and A0c if XR-4 = B. PV-21 waits on an ADR-0050 section 2 amendment that has no index row, a licence-clean detector, and V2-A1. The status cell "owned (O5)" hides that XR-3 is open (`docs/research/2026-12-v2-row-status-audit-r64.md`, section 3.2, last paragraph), so this note starts from the prerequisite, not the status.

Base: branch `pv20-fyq663` created from `pv20-int36` at `39e9139b` (read only; integration worktree not edited). Every file:line below was opened on that SHA. Repo-relative paths only.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n. `r64:n` = `docs/research/2026-12-v2-row-status-audit-r64.md`. `research:n` = `docs/research/2026-10-external-research.md` line n. `scan:n` = `claude_sessions/skillscan.py` line n.

Isolation note: any control on what a third-party skill script can reach at run time belongs to the execution isolation track (PV-20, V2:499), not to PV-8. The 2026-12-02 answer, quoted in the tracked file `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`, is native AppContainer with a named-pipe broker. ADR-0053 is unchanged and still names Microsoft MXC (`docs/architecture/decisions/ADR-0053.md:3`); ADR53-Q1 (`index:115`) is open on whether that replaces MXC. This note does not assume MXC as the working backend.

## 1. What PV-8 asks

**Row text (V2:487):** "Skill trust + CI scanning + review metadata". Sources F-9 to F-11 and F-56. Owner: skills. Phase: V1.x-O5. Prerequisite: XR-3. ADR first: no (orchestration reconciliation section 25). Class: V1.x. Acceptance: "scanner in CI; no unreviewed script runs". Status: "owned (O5)".

The row has two parts that the single prerequisite covers together:

1. **Trust model (XR-3, OPEN).** V2:361 lists the options: a review gate, pinning by hash, a CI scan, allowed-tools declarations, and no script execution. Combinations are possible. The owner index records the recommendation for V2-XR3: "No third-party script execution. Keep the rule in section 9. Revisit when O5 is scheduled" (index:36). V2:85 (row 20) says the same: no third-party skill execution before XR-3. V2:683 is the XR-3 decision row ("before V1.x-O5"); it does not state the rule.
2. **CI scanning and review metadata.** The research note records the source: a skill collection with weekly CI scanning, and per-skill version, compatibility and `last-reviewed` metadata (research:226-233). The research note says "the 28 CRITICAL scanner findings are false positives on credential and network use" (research:228). The real residual risks were a parent-folder `.env` walk, screen-text OCR fed into a generated `SKILL.md`, and a skill telling the agent to cite a vendor's paper (research:227-230, F-56).

The acceptance test in the row is mechanical: the scanner must run in CI, and no unreviewed script may run. Nothing in V2 says what counts as "reviewed" or where that record lives.

The section 9 rule (V2, "What must never enter V1") already forbids "any third-party skill execution" in V1. That rule stays in force for this note.

## 2. What the repo already has (base 39e9139b)

### 2a. A static scanner with a human review gate, on two install paths

- **Scanner module:** `claude_sessions/skillscan.py`. `_MAX_BYTES = 400_000` (scan:53); the rule tables `_RULES` (scan:77) and `_LINE_RULES` (scan:162); `lint(text)` (scan:439); `scan_bundle(root, plan)` (scan:547); `report` (scan:603); `review_gate(root, plan, source)` (scan:661), which calls `diffview.confirm` (`claude_sessions/diffview.py:100`). So the gate is an approval screen shown before install, not a stored approval.
- **Git bundle install:** `install_from_git` in `claude_sessions/skills.py:493`. It clones with `--depth 1` (skills.py:522), so no commit is recorded. It calls `skillscan.review_gate` at skills.py:588, and a refusal returns "Cancelled — nothing was installed" (skills.py:589).
- **Marketplace plugin install:** `review_plugin` in `claude_sessions/plugins.py:474`. It reuses the same gate (plugins.py:512), per its docstring: "one review screen, not two that drift".
- **Agent markdown write:** `claude_sessions/agents.py:301-314`. Lint findings are advisory and "never stop the write".

### 2b. Local skill installs do not reach the scanner

`grep skillscan claude_sessions/skills.py` returns calls only at lines 532 to 588, all inside `install_from_git`. The local-copy installers `install_skill` (skills.py:408), `install_personal` (skills.py:623) and `install_project` (skills.py:679) have no scanner call. `save_to_library` (skills.py:694) is the same. Some of these accept a source folder that a user chose, so any skill content from them skips the review screen. The callers are `claude_sessions/gui_api.py:2399`, `:2404` and `:2472`, and `claude_sessions/provision.py:353`; neither file calls `review_gate`. [STALE at bfff19d9, 2026-12-11 (fyq1435): the calls are `claude_sessions/gui_api.py:2464` (install_personal), `:2469` (install_project), `:2538` (install_personal) and `claude_sessions/provision.py:355` (install_skill); `gui_api.py:2399` (memory_budget) and `:2404` (project_defaults read) are not callers.]

### 2c. CI does not scan skills

- `.github/workflows/ci.yml`: the `plugin` job (lines 244 to 260) runs `claude plugin validate` on the repo and `./plugin`, `tools/gen_plugin.py --check` (bundled skills match the package templates) and `tools/gen_api_docs.py --check`. It does not run `skillscan`. A grep for `skillscan` in `.github/` returns nothing. So the row's "scanner in CI" is not met today.
- The `test` job runs `pytest tests/`, so the scanner's own tests run in CI. They test the scanner, not the bundled skills.

### 2d. Tests and fixtures already exist

- `tests/test_gaps14_skillscan_a.py`, `tests/test_fyq554_skillscan_stat.py`, `tests/test_fyq564_skillscan_partial.py`, `tests/test_fyq641_skillscan_symlink.py`, and fixtures under `tests/fixtures/skillscan/`.
- `tests/fixtures/skillscan/CORPUS-NOTES.md` says nothing in that directory is executed (its line 3 still calls the lint "the future lint (T-1079)", which is stale: the module exists). Its rule ids are listed in a table and can be reused in tests.

### 2e. Runtime inventory and tool gate

- `archeus/harnesses/sources.py:158-162` `_skills(root)` reads `<name>/SKILL.md` names only. Lines 396-401 inventory user and project skills, and lines 308-336 plugin skills. The inventory records names and status, not script content.
- `archeus/harnesses/claude_code/tools.py:42` `SKILL = 'Skill'`, offered only when an opted-in source or plugin brings a skill (tools.py:83-88). The comment at tools.py:40-41 says the hook judges every call to it as an unclassified `exec`.

### 2f. Precedent for hash pinning (reuse, do not invent)

- `archeus/harnesses/sources.py:140-145` `_pinned_json` checks a sha256 pinned at opt-in and reads the bytes once, "so the bytes hashed are the bytes used".
- `archeus/harnesses/sources.py:376-384` marks a project MCP server `excluded` with reason `mcp_changed` or `mcp_not_pinned` when its hash does not match the pin.
So the repo already has pin-by-hash with a changed-bytes reason, for MCP servers. A skill review record can copy that pattern.

### 2g. Not found

- No review metadata (`last-reviewed`, skill version, reviewed commit or hash) in `claude_sessions/skills.py` or `claude_sessions/skillscan.py`. A grep for `last-reviewed`, `last_reviewed` and `reviewed_sha` returned nothing. `allowed-tools` exists (skills.py:52, 141, 856) but is a restriction on the skill, not a review record.
- No CI step that runs `skillscan` over bundled skill templates.
- No check that a skill folder with scripts is blocked from running under an execution. The hook judges `Skill` as `exec`, and nothing in the inventory marks a skill that ships scripts.

## 3. Design options

**A. Keep the status quo.** The git and marketplace paths keep the approval screen, and nothing else changes. Pro: no code, no owner decision beyond XR-3. Con: the row's acceptance ("scanner in CI") is not met, local installs still bypass review, and "reviewed" means only "the person clicked yes once", with no record of what was reviewed.

**B. Scan in CI, gate every install path, record what was reviewed.** A CI step runs `scan_bundle` over the bundled skill templates and any skill folder the repo vendors, and fails on a high finding. Every install path (`install_skill`, `install_personal`, `install_project`, `save_to_library`, besides the two already gated) calls `review_gate`. A declined or changed bundle writes nothing. A review record is written next to the installed skill: source, the reviewed bundle hash, the review date, and the scanner version. Third-party script execution stays off, as V2-XR3 says. Pro: meets the acceptance on both halves; reuses the existing gate and scanner. Con: touches four install paths and needs a CI step; the gate needs a non-GUI answer for headless runs (decline by default).

**C. B plus pin-by-hash and allowed-tools as a runtime rule.** Option B, and in addition the hook refuses a skill's scripts when its bundle hash differs from the recorded review, using the `_pinned_json` pattern (sources.py:140-145). Pro: "no unreviewed script runs" becomes checked at run time, not only at install. Con: the hook must know skill paths; that is new runtime surface, and it cannot stop a script from doing harm once run, which is PV-20's job.

**Recommendation: option B. Take the design decision now; the start is gated by PV8R-Q1 or by scheduling O5 (index:36). Option C only after the owner answers PV8R-Q2.** B meets the acceptance without running anything new. C adds a runtime rule, which the owner should approve separately because it changes how the hook judges `Skill` calls. Option A leaves the row's acceptance unmet.

## 4. Recommendation: option B

1. CI: one step in the `plugin` job (or a new job) runs `scan_bundle` over the bundled skill templates and any vendored skill folder, and fails on a `high` finding. Medium and note findings print in the job log.
2. Install: every install path calls `skillscan.review_gate` before any file is written. A `False` answer writes nothing (the existing `install_from_git` behaviour, applied everywhere).
3. Record: on a confirmed install, write a small review record (source, bundle hash, date, scanner version) beside the skill. A later bundle with a different hash needs a new review. Where the record lives is PV8R-Q5.
4. Execution: no change in this note. Third-party skill scripts stay blocked as V2-XR3 and V2:85 say. Any run-time pin is option C, after PV8R-Q2.
5. Sequencing: this is V1.x-O5 work. It starts only when the owner schedules O5 (index:36), unless PV8R-Q1 allows the non-execution part earlier.

## 5. First tests (names and what each asserts; no code)

Proposed location: new test modules beside the existing `tests/test_*skillscan*.py` files. Names only; none is written here.

1. `test_bundled_skill_templates_have_no_high_finding`: `scan_bundle` over the bundled templates returns no `high` finding. Fails the build when a template gains a fetch-and-execute line.
2. `test_ci_scan_step_fails_on_high_fixture`: the CI scan command, run on a fixture from `tests/fixtures/skillscan/` with a known `high` rule, exits non-zero; with a `med`-only fixture it exits zero.
3. `test_every_install_path_calls_review_gate`: `install_skill`, `install_personal`, `install_project` and `save_to_library` each call `review_gate` once before writing (a stub records the call).
4. `test_declined_review_writes_nothing`: with the gate returning `False`, the destination folder does not exist afterwards, on every install path.
5. `test_review_record_holds_bundle_hash`: after a confirmed install, the record's hash equals the hash of the bundle bytes, and the record names the source and scanner version.
6. `test_changed_bundle_needs_new_review`: a bundle whose hash differs from its record is refused by the install path with a reason saying it changed (the wording follows `mcp_changed`, sources.py:384).
7. `test_third_party_skill_scripts_not_run_by_default`: with no opt-in, a skill folder's scripts are not offered to an execution (the Skill tool is not in the `--tools` list, tools.py:83-88).
8. `test_scanner_fixtures_are_never_executed`: nothing under `tests/fixtures/skillscan/` is imported or run by the test suite (the CORPUS-NOTES property, made a test).

Test 7 checks a property that already holds by configuration. It should fail if a later change adds a skill path to the tool list without an opt-in.

## 6. Owner questions

Each has one recommendation. The owner decides. The ids are in index section 2.23 (`index:370-374`).

- **PV8R-Q1:** May the CI-scan and review-record parts (option B, steps 1 to 3) start before XR-3 is answered, on the condition that no third-party script runs? **Recommendation: yes, with the V2-XR3 "no third-party script execution" rule kept as written.** The row lists XR-3 as a prerequisite, so this is an exception to the row, and the owner should grant it on purpose.
- **PV8R-Q2:** Should a confirmed bundle be pinned by hash, so that a changed bundle needs a new review at run time (option C)? **Recommendation: yes, later, reusing the `_pinned_json` pattern (sources.py:140-145); decide it with XR-3, not before.**
- **PV8R-Q3:** Does a `high` finding block the CI job, or only report? **Recommendation: block on `high`, report `med` and `note` in the job log.** A `high` finding is the rule the scanner already ranks first (scan:132), and the research note says "the 28 CRITICAL scanner findings are false positives on credential and network use" (research:228), so the owner may want a reviewed-exception list; if so, it needs its own owner id.
- **PV8R-Q4:** Must the install-time review gate cover local-copy installs (`install_skill`, `install_personal`, `install_project`, `save_to_library`) as well as git and marketplace installs? **Recommendation: yes, every path, since a local folder can hold the same scripts.**
- **PV8R-Q5:** Where does the review record live: a sidecar file beside the installed skill, or the skill's own `SKILL.md` frontmatter? **Recommendation: a sidecar file, so the skill's bytes stay as the author wrote them and the hash in the record is of exactly those bytes.**

## 7. Risks and failure modes

- **False positives.** The research note says "the 28 CRITICAL scanner findings are false positives on credential and network use" (research:228). A blocking CI step on `high` could stop a good change. PV8R-Q3 covers it.
- **Static scan is not a boundary.** The scanner reads text. It cannot see what a script does when run. Containment of a run is execution isolation: PV-20 (V2:499), native AppContainer with a named-pipe broker by the 2026-12-02 ruling (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`). ADR-0053 still names MXC (ADR-0053.md:3), an open owner item. This note does not depend on either backend.
- **Residual risks named by the research note (F-56):** a parent-folder `.env` walk; screen-text OCR fed into a generated `SKILL.md`; a skill telling the agent to cite a vendor's paper (research:228-230). The scanner rules should be checked against these three, not only against the false-positive list. This is a test-plan gap to close with the owner's sample, not a claim that the current rules miss them.
- **Headless runs.** The gate calls `diffview.confirm`. A run without a screen must decline by default, or the gate becomes a silent yes.
- **Stale wording.** `tests/fixtures/skillscan/CORPUS-NOTES.md:3` calls the lint "future". Fix in a docs pass; not part of this note.

## 8. Limits of this note

- Docs only. Nothing was run: no scanner, no CI, no test, no install.
- The count of skill folders in the repo, and the scanner's hit rate on any real collection, were not measured. No number here is measured.
- The CI job list was read from `.github/workflows/ci.yml` on the base SHA; no CI run was checked.
- The local-installer finding (2b) rests on the grep of `claude_sessions/skills.py` for `skillscan`; the function bodies were not read line by line.
- Owner ruling text is taken from the tracked proposal file, not from any untracked owner-answers file.

## 9. Sources

- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`: lines 85, 361, 487, 525, 541-542, 578-579, 590 onward (section 9), 683.
- `docs/research/2026-12-v2-owner-decisions-index.md`: line 36 (V2-XR3).
- `docs/research/2026-12-v2-row-status-audit-r64.md`: section 2 (PV-8 row) and section 3.2 (near miss).
- `docs/research/2026-10-external-research.md`: lines 226-233 (X6, X7), line 384 (section 10 row).
- `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`: line 11.
- `docs/architecture/decisions/ADR-0053.md`: line 3.
- `claude_sessions/skillscan.py`, `claude_sessions/skills.py`, `claude_sessions/plugins.py`, `claude_sessions/agents.py`, `claude_sessions/diffview.py`.
- `archeus/harnesses/sources.py`, `archeus/harnesses/claude_code/tools.py`.
- `.github/workflows/ci.yml`.
- `tests/fixtures/skillscan/CORPUS-NOTES.md`.
