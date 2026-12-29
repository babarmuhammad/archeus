# V2 notes consistency audit, round 66 (pv20-fyq667)

Re-anchored 2026-12-08 (fyq1174), on base `51da536e`. Old text kept below. Each GONE cite was opened on that base and its identifier grepped (`git log -S` / `-G` for removals). Lines marked MOVED, CHANGED or REMOVED give the new anchor; a cite whose identifier was not in the file is a tool match error and is not listed here:
- MOVED: `claude_sessions/gui_api.py:2412`, `:2417` and `:2486` are not install calls at this base. The install calls are `gui_api.py:2447` (`install_personal`), `:2452` (`install_project`) and `:2521` (`install_personal`). `claude_sessions/provision.py:355` (`install_skill`) is unchanged. Neither file calls `review_gate`, so the claim holds.
- MOVED in `claude_sessions/skillscan.py`: `lint` `:439` to `:447`, `scan_bundle` `:547` to `:555`, `report` `:603` to `:611`, `review_gate` `:661` to `:669`. Unchanged: `_MAX_BYTES` `:53`, `_RULES` `:77`, `_SEV_ORDER` `:132`, `_LINE_RULES` `:162`.
- MOVED in `claude_sessions/skills.py`: the `review_gate` call `:588` to `:595`; `install_personal` `:623` to `:630`; `install_project` `:679` to `:686`; `save_to_library` `:694` to `:701`; the `allowed-tools` assignment `:856` to `:863`. Unchanged: `install_skill` `:408`, `install_from_git` `:493`.
- MOVED: `archeus/api/auth.py:41-42` (CSP) to `:42-43`.
- MOVED: `archeus/core/domain/entities.py:698` (`class Message`) to `:746`; its `_check` `:716` to `:766`.
- Unchanged: `claude_sessions/diffview.py:100` (`confirm`), `claude_sessions/plugins.py:471` (`review_plugin`) and `:512` (`review_gate`), `claude_sessions/agents.py:301`.

Citation check 2026-12-07 (fyq1126): GONE: `claude_sessions/diffview.py:100` (`review_gate` not in the file; no removing commit); `claude_sessions/plugins.py:471` (`save_to_library` not in the file; no removing commit); `claude_sessions/agents.py:301` (`review_gate` not in the file; no removing commit); `archeus/api/auth.py:41-42` (`_check` not in the file; no removing commit).

Status: DRAFT. Research note, docs only. No product code, no tests, no build, no network, no heavy run. No existing file edited. Nothing here authorises a V2 production phase or a push. The owner decides every item marked with an owner id.

Base: branch `pv20-int36` at `c51c9cf4` (read only; HEAD checked equal to `c51c9cf4`, the branch tip). Card worktree `pv20-fyq667` (branch of the same name), created from that SHA.
The three notes were written on three other bases: PV-8 on `39e9139b`, PV-2 on `f2c0ab08`, PV-21 on `a17297dd`. Every cite below was re-read on `c51c9cf4`. `git diff --name-only` from each of those three bases to `c51c9cf4`, limited to every code, ADR, register, survey, V2, PV-1 plan, r64, PV-16 and PV-18 file cited, lists no change. The owner index changed only by the addition of section 2.23 at line 359 onward, so index cites above line 358 are unchanged on all three bases.

Blockers R63-01, R63-02 and R63-05 were not read for content and not touched. The R65-02 blocker (ADR-0053 backend) is not re-rated here; section 4 only checks whether the three notes depend on it.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n. `pv1plan:n` = `docs/research/2026-12-pv1-benchmark-gate-plan.md`. `pv2:n`, `pv8:n`, `pv21:n` = the three new notes (`2026-12-pv2-voice-capture-vad-stt-design-note.md`, `2026-12-pv8-skill-trust-design-note.md`, `2026-12-pv21-wake-word-design-note.md`), all in `docs/research/`. `pv16:n` = `docs/research/2026-12-pv16-desktop-shell-probe-note.md`. `reg:n` = `docs/research/2026-12-v2-licence-register.md` (row numbers in column 1). `prim:n` = `docs/research/2026-12-v2-licence-register-primary-sources.md`. `r64:n` = `docs/research/2026-12-v2-row-status-audit-r64.md`. `r65:n` = `docs/research/2026-12-v2-notes-consistency-r65.md`. `A0a:n` = `docs/research/2026-12-v2-a0a-survey.md`. `research:n` = `docs/research/2026-10-external-research.md`. `ADR-0050:n` = `docs/architecture/decisions/ADR-0050.md`. `ADR-0053:n` = `docs/architecture/decisions/ADR-0053.md`. `proposal:n` = `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`.

## Scope and method

What was read in full on `c51c9cf4`: the three new notes; r64 (all 120 lines); the PV-1 benchmark gate plan (all 214 lines); the PV-16 note (all 124 lines); the ADR-0053 amendment proposal (all 118 lines); r65 (style reference); index section 2.23 (`index:359-379`) and the index intro (`index:1-8`).

What was read in part: the V2 document at the cited lines (rows 480-500, `:85`, `:118-119`, `:134`, `:291`, `:361-377`, `:414`, `:424-426`, `:683`); ADR-0050 lines 28-39; ADR-0053 line 3; the register at rows 2, 4, 7, 13, 21-23 (`reg:44`, `:46`, `:49`, `:55`, `:63-65`); the A0a survey at `:110-122` and `:132`; the primary-sources file at `:75-81` (conflict C1 only); the external research at `:226-233`, `:323`, `:331-335`, `:384`.

What was grep only: the PV-18 note (cross-topic terms: PV-2, PV-8, PV-21, wake, skill, MXC, Silero, voice, AppContainer; no hit to the three notes). The rest of the register, the rest of the primary-sources file, the rest of the V2 document and the rest of the index were not read.

Check 1 (ids): grep for each id across `docs/`, then each index row against its note's text and recommendation.
Check 2 (contradictions): the three notes against each other, the PV-1 plan, the PV-16 and PV-18 notes, V2 section 5 (`V2:470-508`, rows PV-2, PV-8, PV-21 and the rows they cite), and the r64 verdicts.
Check 3 (cites): the `file:line` cites of the three notes, re-read on `c51c9cf4` (section 3). The two spot checks the card names are done: `skills.py:408/623/679` (plus `694`) and `.github/workflows/ci.yml`.
Check 4 (backend): grep for `MXC` in the three notes, then a read of each hit.

Severity key:
- blocker: a card or gate cannot be built or decided, because two sources give different rules for the same thing.
- major: a reader would take a wrong status, scope, owner or prerequisite, or a recommendation rests on a source that says something else.
- minor: a cite, quote, wording, index-maintenance or stale-statement point; no decision changes.

## 1. Findings

| id | notes involved | what disagrees (side A file:line / side B file:line) | what to change | severity | owner decision |
|---|---|---|---|---|---|
| R66-01 | PV-2 note; owner index | PV2R-Q1 says its recommendation "follows the index entry at index:37" (`pv2:81`). `index:37` (V2-XR4) says "Decide after the A0a and A0c reports", with no condition. PV2R-Q1 makes A0c conditional on option B. The V2 text makes A0c conditional (`V2:134`, `V2:481`), so the note's reading has V2 support, but it is not the index's wording. The sequencing difference is real. | Change `pv2:81` to cite `V2:134` and `V2:481` as the source for the condition, and state that it differs from `index:37`. Either change index row V2-XR4 to match, or record the difference. This note does not edit the index. | minor | PV2R-Q1; V2-XR4 (index:37) |
| R66-02 | PV-2 note; PV-1 plan; register; owner index | `pv2:90` says "only whisper.cpp or sherpa-onnx with non-Parakeet models are clean on the licence side, and that also needs its own check". The hedge is there, but the named candidates are not clean as the plan reads them: `pv1plan:44` says whisper.cpp is "Blocked by the Whisper weights row"; `pv1plan:45` says sherpa-onnx runtime is clean but "each model needs its own row". The Whisper weights row is UNKNOWN (`reg:44`), and LIC-PS-Q13 is open (`index:194`). Register row 4 (whisper.cpp) is CLEAR as code (`reg` row 4). | Rewrite `pv2:90`: "whisper.cpp is blocked by the Whisper weights row (`reg:44`; `pv1plan:44`; LIC-PS-Q13). sherpa-onnx is CLEAR as a runtime (`reg` row 7); each model needs its own row (`pv1plan:45`)." | minor | LIC-PS-Q13 (index:194) |
| R66-03 | PV-1 plan; register; primary-sources file | The Whisper weights status word differs. `pv1plan:43` says "REG row 2 RESOLVED-CONFLICT", citing PRIM C1 (`prim:77-80`). The register row 2 says UNKNOWN (`reg:44`: "no source records a weights licence"). `prim:77-80` records a conflict between two model cards for different weights files and says "No source read here links one to the other". A conflict is not a resolution. | Choose one status word, and make `pv1plan:43` and `reg:44` use it. Until then, cite the conflict text, not the status word. | minor | LIC-PS-Q13 (status of register row 2) |
| R66-04 | PV-16 note; PV-2 note; owner index | PV-16 recommends running probe Q1 ("Does QtWebEngine grant `getUserMedia`...", `pv16:15`) and probe Q2 ("Does Silero WASM run under a test CSP that has `'wasm-unsafe-eval'`", `pv16:16`) now, on option A (`pv16:78-80`, `pv16:95`). Both questions answer only XR-4 option B: the CSP change (`pv2:54`; `V2:373-374`; `pv16:46` says so). PV2R-Q1 says A0c is called "only if option B is kept" (`pv2:81`). The PV-16 note never states that Q1 and Q2 wait for option B. PV-16 is separately gated by LIC-G2 in r64 (`r64:39`), which the PV-16 note reads as a production gate only (`pv16:102`, PV16R-Q2). | In the PV-16 note, mark probe Q1 and Q2 "only if XR-4 keeps option B (PV2R-Q1)", or move them to a later A0c scope with that condition. The PV-16 licence reading stays as recorded in `pv16:110`. <br>**Status (fyq873):** Q2 PASS (`docs/research/2026-12-v2-a0c-q2-results.md` 215) covers XR-4 option B only. Q3 tray, Q4 hotkey and Q5 Qt footprint test shell parts that do not depend on the XR-4 option (Q5 only if a Qt shell is chosen). Q1 is not run, and its only use is option B, so no verdict exists for it. Source: `docs/research/2026-12-v2-a0c-probe-results.md` 21. | major | PV2R-Q1; PV16R-Q2 (LIC-G2, index:183) |
| R66-05 | PV-8 note; research note | `pv8:20`, `pv8:111` and `pv8:105` say "most" CRITICAL scanner hits were false positives. The research note says "the 28 CRITICAL scanner findings are false positives on credential and network use" (`research:228`). That is all 28, not most. PV8R-Q3 recommends blocking CI on `high`, so the rate matters for it. | Quote `research:228` exactly in `pv8:20`, `:105`, `:111`: "all 28 CRITICAL findings were false positives (research:228)". Re-weigh PV8R-Q3 with that number. No new measurement is made here. | major | PV8R-Q3 (CI block on `high`) |
| R66-06 | PV-1 plan; V2 document; PV-21 note; owner index | V2 names PV-21's detector candidates as an output of the A0a report (`V2:118-119`, `V2:291`), and the PV-1 plan's own table repeats this (`pv1plan:28-29`). The same plan puts the wake-word detectors out of its scope (`pv1plan:60`, `pv1plan:202`). The PV-21 note records this in §2d (`pv21:43-47`) and asks PV21R-Q2 (`pv21:93`). No index row names a detector evaluation owner (`index:375-379`). | No new decision. Keep PV21R-Q2 open. When the owner answers, change `V2:118-119` and `V2:291`, or `pv1plan:60` and `:202`, so the sources agree. | major | PV21R-Q2 (index:376) |
| R66-07 | PV-8 note | `pv8:19` says V2:85 (row 20) and V2:683 "say the same: no third-party skill execution before XR-3". V2:85 does say it ("no third-party skill execution before XR-3"). V2:683 is the row "XR-3 skills trust | before V1.x-O5 | no", which does not state the rule. | Cite V2:85 for the rule. Cite V2:683 only as "decision needed before V1.x-O5". | minor | none |
| R66-08 | PV-8 note | `pv8:31` quotes the refusal as "Cancelled, nothing was installed" (comma). The code is `return False, 'Cancelled — nothing was installed'` (em dash) at `claude_sessions/skills.py:589`. Quotes must be exact. | Use the exact string with the em dash, or drop the quote marks and paraphrase. | minor | none |
| R66-09 | PV-8 note | `pv8:37` says some installers "accept a source folder that a user chose, so any skill content from them skips the review screen". This is true, and the evidence is stronger than the note says: the callers are `claude_sessions/gui_api.py:2412`, `:2417`, `:2486` and `claude_sessions/provision.py:355`. Neither file calls `review_gate`. | Add the four caller cites to `pv8:37`. This strengthens §2b; the recommendation is unchanged. | minor | none |
| R66-10 | PV-8 note | Option B is recommended "now" (`pv8:74`), but §4 step 5 says the work "starts only when the owner schedules O5 ... unless PV8R-Q1 allows" (`pv8:82`). A reader cannot tell whether B may start now. | Write `pv8:74` as "design decision now; start gated by PV8R-Q1 or O5 scheduling (index:36)". | minor | PV8R-Q1 (index:365) |
| R66-11 | PV-8 note; PV-2 note | PV-8 says the new ids "are not yet in `index:`" (`pv8:101`), and PV-2 says the same (`pv2:79`). On `c51c9cf4` the ids are in section 2.23: PV8R at `index:365-369`, PV2R at `index:370-374`. The statement is stale. | Replace with "in index section 2.23 (`index:365-369`)" and "(`index:370-374`)". | minor | none |
| R66-12 | PV-21 note; PV-2 note | `pv21:39` cites "ADR-0050:31" for "an approval is never accepted by voice alone". The line is ADR-0050:32. `pv2:19` cites "V2:426" for "push-to-talk only". The decision is at `V2:424-425` (`V2:425` reads "Decision: push-to-talk only."); V2:426 is the wake-word line. | Fix `pv21:39` to ADR-0050:32. Fix `pv2:19` to V2:424-425. | minor | none |
| R66-13 | PV-2 note | `pv2:30` says "No file under `archeus/` or `claude_sessions/` mentions audio or voice." Grep on the base finds prose uses of "voice" that are not audio code: `claude_sessions/plan_execute.py:337` ("council voice"), `claude_sessions/versions.py:619` ("worker's only voice"), `claude_sessions/web/app.js:5509`. The claim is false as written. | Change to "No voice or audio code. The word 'voice' appears in prose at ..." with the three cites. | minor | none |
| R66-14 | PV-8, PV-2, PV-21 notes; ADR-0053; amendment proposal; owner index | Each note says "The owner ruling of 2026-12-02 is native AppContainer with a named-pipe broker" as settled (`pv8:11`, `pv2:11`, `pv21:11`). The proposal says the MXC drop is an inference: "'Native AppContainer' reads as 'not MXC', but the ruling does not say so" (`proposal:17-18`). The proposal is "PROPOSAL for owner decision ... Nothing here is in force" (`proposal:3`). ADR53-Q1 is open (`index:115`), and ADR-0053 still names MXC (`ADR-0053:3`). This is the same question as R65-02, not a new one. | Say "the 2026-12-02 answer, quoted in the proposal (`proposal:11`); ADR-0053 unchanged; ADR53-Q1 open". None of the three notes depends on the backend (section 4). | minor | ADR53-Q1 (index:115); inherits R65-02 |
| R66-15 | PV-21 note; r64 audit; owner index | PV-21 §4 step 2 says the index "gets one row for the amendment, status OPEN" (`pv21:70`). The r64 index gap (`r64:44`, `r64:109`) is still open on the base: section 2.23 has PV21R-Q1 (`index:375`) but no row for the ADR-0050 §2 amendment itself. | No change now. Add the row when the owner takes PV21R-Q1 or when the amendment is drafted. Track it as the r64 index gap. | minor | PV21R-Q1 (index:375) |
| R66-16 | Owner index | The index intro names the sections added by earlier rounds: `index:3` names 2.15 and 2.21; `index:7` names 2.4, 2.16 to 2.20 and 2.21. Neither names 2.22 (r65 questions) or 2.23 (this round's source notes). | Add one sentence to `index:3` or `index:7` naming 2.22 and 2.23. Index maintenance only. | minor | none |
| R66-17 | PV-21 note | Two statements are stale on the base. `pv21:47` says "The index names PV-21 only at lines 184 and 232". On the base it also names PV-21 in the section 2.23 header (`index:359`) and in rows `index:375-379`. `pv21:51` says "no `PV21` or `PV21R` id in `docs/`". The PV21R ids are now in `index:375-379` and in the note itself. Both were true before this card; the text does not say so. | Change both to "before this card" or update them to the base state. | minor | none |
| R66-18 | PV-2 note; PV-1 plan | `pv2:52` and `pv2:89` treat the Python 3.10 wheel gap as a fact from `research:334` (`ext:334`). The PV-1 plan says the V2:76 claim (onnxruntime 1.30 has no Windows wheel for Python 3.10) "was not re-verified" (`A0a:151`), and that onnxruntime 1.32.0 needs Python >=3.11 (`A0a:125`; `pv1plan:79`, `:209`). The PV-2 note's own text says "must test it", so the recommendation is unchanged. | Add `pv1plan:79` and `:209` beside `research:334` in `pv2:52` and `:89`, and say the gap is unverified. | minor | none |
| R66-19 | r65 audit (correction, not a note change) | r65 R65-06 says the PV-16 note "does not state the user CLAUDE.md load check". On the PV-16 base (`174a73e3`) the note states it: `pv16:95` names CPU load, free RAM and running heavy processes before the scratch build. | Mark R65-06 as resolved on the PV-16 base (`pv16:95`). Correction to r65 only; this note does not edit r65. | minor | none |
| R66-20 | PV-1 plan | `pv1plan:31` lists PV-2's prerequisites as "PV-1, XR-4, XR-9". V2:481 adds "A0c if XR-4 = B". The plan drops the conditional. | Add "A0c if XR-4 = B" to `pv1plan:31`. | minor | none (XR-4 follows PV2R-Q1) |

Counts: blocker 0; major 3 (R66-04, R66-05, R66-06); minor 17 (R66-01, R66-02, R66-03, R66-07 to R66-20).

No blocker is found in these three notes. The three majors are PV-16 vs PV-2 sequencing (R66-04), the PV-8 false-positive quote that PV8R-Q3 rests on (R66-05), and the PV-1 plan vs V2 detector scope (R66-06, already open as PV21R-Q2).

Verdicts from the three notes compared with r64 (no finding):
- PV-2: BLOCKED-DECISION (`r64:25`). The PV-2 note has the same prerequisites as `V2:481` and `pv1plan:194`.
- PV-8: BLOCKED-DECISION on V2-XR3 (`r64:31`; near miss at `r64:96`). The PV-8 note says the same at `pv8:5`.
- PV-21: BLOCKED-DECISION (index gap) (`r64:44`). The PV-21 note says the same (`pv21:5`, `pv21:51`).
- PV-16 (not one of the three; checked because of R66-04): r64 reads it as blocked on LIC-G2 (`r64:39`); the PV-16 note reads the probe as unblocked (`pv16:102`) and records the split (`pv16:110`). Not re-decided here.

V2 section 5 against the notes: the PV-2 prerequisites (`V2:481`, "PV-1, XR-4, XR-9, A0c if XR-4 = B"), the PV-8 prerequisite (`V2:487`, "XR-3") and the PV-21 prerequisites (`V2:500`) match what the notes quote. No V2 row is contradicted. The XR-3 options at `V2:361` match `pv8:19`.

PV-1 plan against the notes: `pv1plan:194` (PV-2 blocked-decision) and `pv1plan:202` (PV-21 outside the plan) agree with the notes. The conflicts are R66-02, R66-03, R66-06, R66-18 and R66-20.

PV-16 and PV-18 notes against the three notes: the PV-18 note has no reference to PV-2, PV-8 or PV-21 (grep). The PV-16 note has the Silero WASM and getUserMedia probes (R66-04) and the CSP link to XR-4 option B (`pv16:46`).

## 2. Owner ids: uniqueness and index match

Ids in the three notes (15 in total):
- PV8R-Q1 to PV8R-Q5 (5), PV2R-Q1 to PV2R-Q5 (5), PV21R-Q1 to PV21R-Q5 (5).

Uniqueness:
- Each id is defined once, in its own note, and appears once in index section 2.23 (`index:365-379`). Grep over `docs/`: no other hit for any of the 15 ids. No collision with the PV13R, PV16R, PV18R or PV19R families of r65.

Index row against note (text and recommendation):
- PV8R-Q1 to Q5 (`index:365-369`): match the note's recommendation (`pv8:103-107`). Wording shortened only.
- PV2R-Q1 (`index:370`): recommendation matches `pv2:81`. The source sentence does not (R66-01): the index row's own V2-XR4 (`index:37`) reads differently.
- PV2R-Q2 to Q5 (`index:371-374`): match `pv2:82-85`.
- PV21R-Q1 to Q5 (`index:375-379`): match `pv21:92-96`.

Owner ids cited by the three notes (all in the index): V2-XR3 (`index:36`), V2-XR4 (`index:37`), V2-XR7 (`index:40`, cited by `pv21:102`), V2-XR9 (`index:42`), XR-10 (`index:47`), PAR-1 (`index:129`), LIC-G3 (`index:184`, cited by the PV-21 note), CON-C05 (`index:232`, cited by the PV-21 note). Ids the findings point to, also in the index: LIC-PS-Q13 (`index:194`), LIC-G2 (`index:183`), ADR53-Q1 (`index:115`). No id cited in the notes is missing from the index.

Index gap still open: the ADR-0050 §2 amendment (R66-15).

## 3. Cites re-read on `c51c9cf4`

Resolved, content as the note says:
- Code: `claude_sessions/skillscan.py:53` (`_MAX_BYTES`), `:77` (`_RULES`), `:132` (`_SEV_ORDER`, the "high first" rank), `:162` (`_LINE_RULES`), `:439` (`lint`), `:547` (`scan_bundle`), `:603` (`report`), `:661` (`review_gate`); `claude_sessions/diffview.py:100` (`confirm`); `claude_sessions/skills.py:52`, `:141`, `:856` (`allowed-tools`); `:493` (`install_from_git`), `:522` (`git clone --depth 1`), `:588` (`review_gate` call), `:589` (refusal text); `:408` (`install_skill`), `:623` (`install_personal`), `:679` (`install_project`), `:694` (`save_to_library`); `claude_sessions/plugins.py:471` (`def review_plugin`), `:474-476` (docstring, "one review screen, not two that drift"), `:512` (`review_gate`); `claude_sessions/agents.py:301`, `:314`.
- Harness: `archeus/harnesses/sources.py:140` (`_pinned_json`), `:145` (sha256 check), `:158` and `:162` (`_skills`), `:376`, `:384` (`mcp_changed` / `mcp_not_pinned`), `:308`, `:336`, `:396`, `:401`; `archeus/harnesses/claude_code/tools.py:40`, `:41`, `:42` (`SKILL = 'Skill'`), `:83`, `:88`.
- Entities and API: `archeus/core/domain/entities.py:698` (`class Message`), `:716` (`_check`; the listed fields sit between them); `archeus/api/auth.py:41-42` (CSP, no `'wasm-unsafe-eval'`).
- Tests: `tests/test_gaps14_skillscan_a.py`, `tests/test_fyq554_skillscan_stat.py`, `tests/test_fyq564_skillscan_partial.py`, `tests/test_fyq641_skillscan_symlink.py`, `tests/fixtures/skillscan/CORPUS-NOTES.md:3` all exist. `tests/v1/unit/test_v2_seams_pin.py:46`, `:76`, `:80` (the only `modality` hits outside `docs/`, checked by grep). `tests/test_stage.py:1188` and `claude_sessions/web/stage.js:1756`, `:2636` (prose "whisper").
- CI: `.github/workflows/ci.yml` plugin job at lines 244 to 260 runs `claude plugin validate`, `tools/gen_plugin.py --check` and `tools/gen_api_docs.py --check`. `grep -rn skillscan .github` returns nothing. The claim at `pv8:41` is confirmed.
- Installer bypass: `grep skillscan claude_sessions/skills.py` returns calls only at lines 532 to 588, all inside `install_from_git` (493 to 622). No `review_gate` call in `install_skill`, `install_personal`, `install_project` or `save_to_library`. The function bodies were not read line by line; the claim rests on the grep, plus a grep of the callers (`gui_api.py:2399`, `:2404`, `:2472`, `provision.py:353`; no `review_gate` in those files). The claim at `pv8:35-37` is confirmed at grep level.
- ADR: `ADR-0050:30` (speech in), `:32` (approval), `:33-34` (push-to-talk), `:35` (automation), `:36` (nothing captured), `:37-38` (wake word). `ADR-0053:3` (status, names MXC). `proposal:3` (PROPOSAL), `:11` (quoted ruling), `:17-18` (MXC drop is an inference).
- V2 doc: `:76` (row 11), `:77`, `:78`, `:79`, `:85`, `:118-119`, `:134`, `:291`, `:361`, `:369`, `:372` ("shell and tray friendly"), `:374`, `:376`, `:377`, `:414`, `:424-425`, `:426`, `:481`, `:487`, `:500`, `:683`.
- Index (all above line 358, so unchanged on all three bases): `index:3`, `:7`, `:36`, `:37`, `:40`, `:42`, `:47`, `:115`, `:129`, `:183`, `:184`, `:185`, `:194`, `:232`.
- Register, A0a, PRIM, PV-1 plan and external research: `reg:44` (row 2, UNKNOWN), `reg` row 4 (CLEAR), `reg` row 7 (sherpa-onnx, CLEAR), `reg:55` (Silero CONFLICT), `reg:63-65` (rows 21 to 23), `A0a:113-115` (openWakeWord code, models), `A0a:120-121` (Porcupine), `A0a:132` (gap 5, Silero), `A0a:151` (1.30 claim not re-verified, per the plan), `prim:77-80` (C1, conflict), `pv1plan:28-29`, `:31`, `:43-45`, `:50`, `:60`, `:79`, `:194`, `:202`, `:209`, `research:226-230` (weekly CI scanning; 28 CRITICAL false positives at `:228`), `research:323` (Silero as detector), `research:332-335` (X15, X16; the Python 3.10 wheel gap at `:334`), `research:384` (section 10 row).
- r64: `:25`, `:31`, `:39`, `:44`, `:96` (section 3.2 near miss), `:109` (section 3.4 index gap).

Mis-cites (resolve, but the content differs from the note; these are findings):
- `pv2:81` "follows index:37" (R66-01).
- `pv2:90` whisper.cpp "clean" (R66-02).
- `pv8:20`, `:105`, `:111` "most" CRITICAL (R66-05).
- `pv8:19` V2:683 as the no-execution rule (R66-07).
- `pv8:31` quote (R66-08).
- `pv21:39` ADR-0050:31 should be `:32` (R66-12); `pv2:19` V2:426 should be `V2:424-425` (R66-12).

Not found on base:
- No `last-reviewed`, `last_reviewed` or `reviewed_sha` in `claude_sessions/` or `archeus/` (grep re-run: no hit; `pv8` §2g confirmed).
- No CI step runs `skillscan` (see CI above).

Cites that do not resolve on `c51c9cf4`: none. No cited code, ADR, register, survey or V2 line has moved on any of the three bases (section header).

## 4. Does any note assume MXC as the working backend?

Answer: no. Grep for `MXC` (case-insensitive) in the three notes returns only:
- `pv8:11` and `pv8:112`: "This note does not assume MXC" and "does not depend on either backend"; the MXC mention is ADR-0053 line 3, an open owner item.
- `pv2:11`: same wording.
- `pv21:11`: same wording.

The three notes name the 2026-12-02 answer as native AppContainer with a named-pipe broker, as settled. That wording is R66-14, inherited from R65-02 and ADR53-Q1 (`index:115`). `proposal:17-18` says the MXC drop is an inference the owner should confirm. It changes no decision in these notes, because PV-2, PV-8 and PV-21 are isolated from the execution backend (`pv2:11`, `pv8:11`, `pv21:11`).

Other notes that still write MXC as the design (XR-2, XR-6, XR-9, PV-7 draft, P6 probe plan, missing-seams note, T-1061) are the R65-11 list. They are not part of this round and are not re-checked here.

## 5. Denials and limits

- No tool call was denied.
- No push (no dry run either), no stash, no process killed, no network access, no heavy run, no edit to the index, the V2 doc, the PV-1 plan, the PV-16 or PV-18 notes, the register, r65 or any other document. No access to the main checkout and no edit to the integration worktree.
- Only one new file: this note. One commit on branch `pv20-fyq667`.
- Licence primary sources were not re-fetched. Register and survey lines were checked as text only. The PRIM file was read at `:75-81` only, so the other PRIM rows are not covered.
- The PV-18 note was checked by grep for the cross-topic terms only. Its content was not read in full in this round.
- The V2 document, the index and the register were read at the cited lines only.
- The installer bypass claim rests on grep and on the callers' grep, not on a read of every function body.
- Counts are from text read on `c51c9cf4`; no claim is made about the running code or about CI behaviour beyond the workflow file.

## 6. Resolved (wording, cite and numbering fixes, card pv20-fyq669, base `e358ad7f`)

Cites were re-checked on `e358ad7f`. `claude_sessions/provision.py` moved by 2 lines since `c51c9cf4`, so the `install_skill` call is at `provision.py:355` (was 353). The notes change only where the fix needs no owner decision. Left open items are in the next section.

- R66-01 Resolved: `pv2` PV2R-Q1 cites V2:134 and V2:481 and states the difference from index:37. Index row V2-XR4 not changed (owner).
- R66-02 Resolved: `pv2` engine-licence risk names whisper.cpp as blocked by the Whisper weights row and sherpa-onnx as CLEAR runtime with per-model rows.
- R66-05 Resolved: `pv8` :20, :105, :111 quote research:228 exactly ("the 28 CRITICAL scanner findings are false positives on credential and network use"). The r66 suggested wording was not an exact quote and was not used. PV8R-Q3 not re-weighed (owner).
- R66-07 Resolved: `pv8` :19 cites V2:85 for the rule and V2:683 only as the "before V1.x-O5" decision row.
- R66-08 Resolved: `pv8` :31 quotes the refusal with the em dash, as in skills.py:589.
- R66-09 Resolved: `pv8` :37 adds the callers (gui_api.py:2399, :2404, :2472; provision.py:355).
- R66-10 Resolved: `pv8` recommendation says the design decision is now and the start is gated by PV8R-Q1 or O5 scheduling (index:36).
- R66-11 Resolved: `pv8` and `pv2` state the ids are in index section 2.23 (index:365-369, index:370-374).
- R66-12 Resolved: `pv21` :39 cites ADR-0050:32; `pv2` :19 cites V2:424-425.
- R66-13 Resolved: `pv2` :30 replaces "mentions audio or voice" with the grep result and the three prose cites.
- R66-14 Resolved: `pv2`, `pv8`, `pv21` line 11 call the 2026-12-02 item an answer quoted in the proposal; ADR-0053 unchanged; ADR53-Q1 (index:115) open.
- R66-16 Resolved: `index` intro paragraph (the one that names sections 2.4 and 2.16 to 2.21) now also names sections 2.22 and 2.23.
- R66-17 Resolved: `pv21` :47 and :51 are marked "before this card".
- R66-18 Resolved: `pv2` :52 and :89 mark the Python 3.10 wheel gap as unverified, citing A0a:125 and :151 and pv1plan:209. The r66 suggested pv1plan:79 was not used: it does not state the onnxruntime claim.

## 7. Left open (owner decision or outside this card's files)

- R66-03: Whisper weights status word (UNKNOWN vs RESOLVED-CONFLICT). Owner (LIC-PS-Q13). Not edited.
- R66-04: PV-16 probe Q1 and Q2 vs XR-4 option B and LIC-G2. Needs PV2R-Q1 and PV16R-Q2 answers; `pv16` note is not in this card's files.
- R66-06: detector scope conflict V2:118-119, V2:291 vs pv1plan:60, :202. Owner (PV21R-Q2).
- R66-15: ADR-0050 section 2 amendment row missing from the index. Add when PV21R-Q1 is taken. Owner.
- R66-19: correction to r65 (R65-06). r65 is not in this card's files.
- R66-20: `pv1plan:31` conditional missing ("A0c if XR-4 = B"). `pv1plan` is not in this card's files; XR-4 follows PV2R-Q1.
Status after card fyq884: 0 fixed, 16 stale, 4 owner (see triage-fyq884.md)
