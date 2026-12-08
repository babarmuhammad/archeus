# V2 doc audit r69 (card fyq917)

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- MOVED: `archeus/core/domain/entities.py:1007` (`CAPABILITIES`, the "before" line of the row at :64): now `archeus/core/domain/entities.py:1069` (`CAPABILITIES = (...)`).
- MOVED: `archeus/node/local.py:1499` (`run_check`): now `archeus/node/local.py:1526` (`def run_check`).
- MOVED: `archeus/node/local.py:1394` (`git_numstat`, cited at :772 twice and at :836): now `archeus/node/local.py:1439` (`def git_numstat`).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:1007` -> line 1066 (`CAPABILITIES` defined there, moved from line 1007); `archeus/node/local.py:1394` -> line 1421 (`git_numstat` defined there, moved from line 1394). 

Date: 2026-12-06. Base for this audit: `2facc2e5`, the commit audited by r62 (newest `2026-12-v2-doc-audit-r*.md`).
Worktree: `pv20-fyq917` on staging head `029d9130`.
Scope: every `docs/research` file and `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` changed since `2facc2e5`
(about 60 docs, 114 commits). Checked line by line in this pass: `2026-12-v2-a0a-results.md` (fyq900),
`2026-12-v2-a0c-probe-results.md` Q5 rows and the Q5 section of `2026-12-v2-a0c-q4-q5-next-steps.md`,
`2026-12-v2-owner-decisions-index.md` rows A0C-QA to QG and Q5S, the owner answer ids, the A0a adapters in
`tools/v2_research/a0a_bench.py` (read only). The other changed docs are UNVERIFIED in this pass (see the last rows).

Verdict key: OK, WRONG (fixed in place where marked FIXED), WRONG (owner question, not changed), UNVERIFIED.
Source paths: owner answers `D:\Archeus\.collab\runs\owner-answers-r52.md`; raw logs in the fyq900 and fyq853
scratch folders of the session.

## Findings

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 1 | `2026-12-v2-a0a-results.md:7-8` | Owner answer A-A0A-1206b at `owner-answers-r52.md` line 431 | Line 437 holds A-A0A-1206b. Line 431 holds A-A0A-1206 (clips only) | WRONG, FIXED | Before `line 431`, after `line 437` |
| 2 | `2026-12-v2-a0a-results.md:15` | faster-whisper "adapter is also a stub", `faster_whisper()` raises NotImplementedError | Current `a0a_bench.py:28-37` (aba5301f, fyq909) is real and raises only when the package or `--model` folder is missing. The stub log text (`fw_stub_2clips.jsonl` error field) is from the pre-fyq909 adapter | WRONG (stale), FIXED | Reason now says the stub run was on the pre-fyq909 adapter and states the current behaviour |
| 3 | `2026-12-v2-a0a-results.md:16` | whisper.cpp `whisper_cpp()` "is also a stub" | `a0a_bench.py:86-94`: real, needs `--whisper-cpp` binary and `--model`, no PATH search | WRONG, FIXED | Now: needs explicit binary and model, else NotImplementedError |
| 4 | `2026-12-v2-a0a-results.md:17` | sherpa-onnx adapter is a stub | `a0a_bench.py:117-118` raises NotImplementedError | OK | none |
| 5 | `2026-12-v2-a0a-results.md:37-45` | Byte counts and SHA-256 of 7 model files | Recomputed with sha256sum on `D:/archeus-worktrees/_scratch/a0a-models`: all 7 rows match (sizes and hashes) | OK | none |
| 6 | `2026-12-v2-a0a-results.md:37-45` | Pinned revisions 536b0662, ebe41f70, 5359861c | `api_*.json` in fyq900 scratch: same SHAs | OK | none |
| 7 | `2026-12-v2-a0a-results.md:23-24` | CPU median 44 %, free RAM 7.41 GB; earlier median 31 % | Median of 2,28,44,46,53 = 44 and of 19,24,31,37,48 = 31 (arithmetic). RAM figure not re-read | OK (median); RAM UNVERIFIED | none |
| 8 | `2026-12-v2-a0a-results.md:46-51` | 23 clip lines in manifest | `D:/archeus-worktrees/_scratch/a0a-clips/a0a_bench_manifest.jsonl` has 23 lines | OK | none |
| 9 | `2026-12-v2-a0a-results.md:52-53` | 2-clip stub run exit code 1 | Log has no exit code. Only the jsonl error lines are checked | UNVERIFIED | none |
| 10 | `tools/v2_research/a0a_clips.json` | Clip set status "10 LibriSpeech, 10 FLEURS, 3 DEMAND" | File has 7 entries, not 23. Not reconciled with the manifest in this pass | UNVERIFIED | Owner or A0a card to say whether the 7 entries are groups |
| 11 | `2026-12-v2-a0a-results.md` verdict "NO ENGINE MEASURED" vs `2026-12-v2-owner-decisions-index.md` and `ARCHEUS_V2_ASSISTANT_LAYER.md:134,152` ("A0a reported" as a prerequisite) | A0a is a prerequisite for A1 and XR-4 | The A0a report has no measurement, so the prerequisite is met only on paper | Owner question (see Q2 below) | Owner decides |
| 12 | `2026-12-v2-a0c-probe-results.md:19` | Q5 PASS at 649.4 MB under 700 MB; owner answer line 441 | `owner-answers-r52.md:441` has A-A0C-1206b with 700 MB and 649.4 MB. `q5_rerun.json`: total 649.4, PySide6 646.4 | OK | none |
| 13 | `2026-12-v2-a0c-probe-results.md:19` | Warm median 1.147 s, cold 1.163 s, peak WS 190.8 MB, loaded modules 255.9 MB | `q5_rerun.json`: warm_median_load_finished_s 1.147, cold 1.163, peak_ws_mb_median 190.8, loaded_venv_sum_MB 255.9 | OK | none |
| 14 | `2026-12-v2-a0c-probe-results.md:19` | "verdict 230-233" and "rerun line 230" for the Q5 rerun | Q5 rerun section starts at line 233; its rule quotes and verdict are at 263-266 | WRONG, FIXED | `rerun line 263`, `verdict 263-266` |
| 15 | `2026-12-v2-a0c-probe-results.md:21` | "verdict 230-233" in the history note | Same as 14 | WRONG, FIXED | `verdict 263-266` |
| 16 | `2026-12-v2-a0c-probe-results.md:29` (open point 3) | Keep the 300 MB and 3 s PROPOSED limits as the first gate | Owner answer A-A0C-1206b (line 441) raised the footprint limit to 700 MB. The 3 s limit has no answer | WRONG (stale), FIXED | Text now says the footprint is superseded, the 3 s limit is open |
| 17 | `2026-12-v2-a0c-probe-results.md:142` (open points) | "Q5 footprint FAIL: the 300 MB PROPOSED limit (owner to confirm)" | Same as 16 | WRONG (stale), FIXED | "FAIL at 300 MB; PASS at 700 MB (A-A0C-1206b)" |
| 18 | `2026-12-v2-a0c-probe-results.md:165` | onnxruntime-web 1.31.1 used in the fyq883 pass; "the latest in range was used, per the brief" | `2026-12-v2-a0c-q2-results.md:16-17` lists 1.31.1 (fyq830) and 1.22.0 (fyq857). Consistent | OK | none |
| 19 | `2026-12-v2-a0c-q2-results.md` ~213 (PASS loaded 1.22.0) | Cited by probe-results line 166 | Not opened in this pass | UNVERIFIED | none |
| 20 | `2026-12-v2-a0c-probe-design.md:169` | Pins `onnxruntime-web@1.22.0` | Design recommendation (not a run). Consistent with the QB row | OK | none |
| 21 | Single contradiction check: onnxruntime-web version across docs | Versions named: 1.22.0 (design, PASS run), 1.31.1 (fyq883 run). Both are explained in place | No contradiction once the per-pass note is read | OK | none |
| 22 | Q5 limit 700 MB across docs | `probe-results` 19 and 21, `next-steps` line 3, index Q5S row (524): 700 MB. `probe-design` 147, 178, 206: 300 MB as the PROPOSED limit then | Design-era records, not current claims | OK (historical) | none |
| 23 | `2026-12-v2-owner-decisions-index.md:510` (A0C-QF) | Status OPEN, "answerable by the owner now", ref 257-260 | Footprint limit answered by A-A0C-1206b. Verdict lines are 263-266 | WRONG (stale status and ref), FIXED | Status: footprint ANSWERED (700 MB), 3 s limit still OPEN; ref 263-266 |
| 24 | `2026-12-v2-owner-decisions-index.md:511` (A0C-QG) | Probe-results 230-233; licence metadata 114-118 | Verdict at 263-266; licence lines 118-119 | WRONG, FIXED | refs corrected; "FAIL on footprint" now says FAIL at 300 MB, PASS at 700 MB |
| 25 | `2026-12-v2-owner-decisions-index.md:524` (A0C-Q5S) | Probe-results 230-233 | Same as 14 | WRONG, FIXED | `263-266`. Status ANSWERED kept (correct) |
| 26 | `2026-12-v2-owner-decisions-index.md:505, 523` | A-A0C-1206 at owner-answers line 430; A-A0C-1206b at line 441 | Lines 430 and 441 match | OK | none |
| 27 | `2026-12-v2-owner-decisions-index.md:113-116` | ADR53-Q1/Q2 cite owner-answers line 413 | Line 413 is the 2026-12-02 ruling | OK | none |
| 28 | `2026-12-v2-a0c-q4-q5-next-steps.md:86` header "FAIL" | Q5 section heading | Line 3 of the same file gives the current status (PASS at 700 MB). Header is the verdict at the time | OK (record) | not changed |
| 29 | `2026-12-v2-a0c-q4-q5-next-steps.md:117` "Keep the 300 MB limit as the first gate" | Recommendation to the owner | Superseded by A-A0C-1206b. The file says "proposal, not applied" | WRONG (stale), owner question | Q3 below |
| 30 | `ARCHEUS_V2_ASSISTANT_LAYER.md:372` | Native sidecar option text, cited as the A0c shell option in the index | Line 372 is the sidecar option text | OK | none |
| 31 | `decisions/ADR-0024.md:13-14` (cited by index A0C-QD) | Idle invariant: zero frames, zero animations | Lines 13-14 hold the idle invariant | OK | none |
| 32 | `2026-12-v2-a0c-probe-results.md` 208-220 (cited by index QD and arch PV-5 line 484) | Q3 rerun counts | Q3 rerun section starts at 214 and its verdict at 224. Range is near, not exact | UNVERIFIED (minor) | owner or next audit to tighten the cite to 214-225 |
| 33 | Other changed docs (about 50): pv1 to pv28 notes and ADR drafts, a0b survey and harness, licence register and primary sources, cite-sweep, notes-consistency r63-r69, contradictions-r62, seam audit, T-1082 notes, xr8 and xr9 notes, a0c survey and design | Numbers and cross references in these docs | Not checked line by line in this pass (time budget). Spot checks above passed | UNVERIFIED | next audit pass should cover these |
| 34 | `tools/v2_research/*.py` (read only) | Adapter status for A0a and A0b | a0a: faster_whisper, whisper_cpp real; sherpa stub. a0b: all stubs raising NotImplementedError | OK | none |

## Fixes applied in place (7 items, 9 edits; limit was 8 items)

1. `2026-12-v2-a0a-results.md` line 8: `line 431` to `line 437` (owner answer A-A0A-1206b).
2. `2026-12-v2-a0a-results.md` line 15 (faster-whisper row): "Adapter is also a stub: ... raises NotImplementedError in faster_whisper(). ... the stub may not be edited by this card" to "The stub run was on the pre-fyq909 adapter. Current faster_whisper() (aba5301f) is real and raises NotImplementedError only when the package or a --model folder is missing." The "may not be edited" clause was dropped (it referred to this card's rules).
3. `2026-12-v2-a0a-results.md` line 16 (whisper.cpp row): "adapter whisper_cpp() is also a stub" to "adapter whisper_cpp() (aba5301f) needs an explicit --whisper-cpp binary and --model file, else NotImplementedError".
4. `2026-12-v2-a0c-probe-results.md` lines 19 and 21: "rerun line 230" to "rerun line 263"; "verdict 230-233" to "verdict 263-266" (two places).
5. `2026-12-v2-a0c-probe-results.md` line 29 (open point 3): stale 300 MB keep recommendation to "footprint limit now 700 MB by owner answer A-A0C-1206b ... The 3 s warm limit has no owner answer yet."
6. `2026-12-v2-a0c-probe-results.md` line 142 (open points): "Q5 footprint FAIL: the 300 MB PROPOSED limit (owner to confirm...)" to "Q5 footprint: FAIL at the 300 MB PROPOSED limit; PASS at the 700 MB limit set by A-A0C-1206b".
7. `2026-12-v2-owner-decisions-index.md`: row A0C-QF status OPEN to footprint ANSWERED (700 MB), 3 s still OPEN, ref 257-260 to 263-266; row A0C-QG refs 230-233 to 263-266 and 114-118 to 118-119 with the FAIL/PASS wording; row A0C-Q5S ref 230-233 to 263-266.

Not changed: the Q5 recommendation text in the index QF row ("Keep them.") and in `2026-12-v2-a0c-q4-q5-next-steps.md:117`. Both are superseded and moved to owner questions below, because the next step (shell path, 3 s gate) is the owner's.

## Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq917 (V2 audit r69)")

- Q1. The 3 s warm limit (A0C-QF). Recommendation: keep 3 s as the gate, and accept spawn-to-load-finished only if you say so. Otherwise approve one supervised window run of about 1 minute (same class as A-A0C-1206b Q4) to measure first paint.
- Q2. "A0a reported" as a prerequisite (`ARCHEUS_V2_ASSISTANT_LAYER.md:134, 152`). The A0a report measured nothing. Recommendation: do not count it as reported. Approve installing `faster-whisper` (with ctranslate2) and one whisper.cpp binary, scratch only, so the A0a bench can run; A-A0A-1206b covers the model files only.
- Q3. Q5 shell path (`2026-12-v2-a0c-q4-q5-next-steps.md` section 3, lines 113-120, still says "keep the 300 MB gate"). Recommendation: mark section 3 superseded and choose the shell path (Qt at 649.4 MB is allowed under 700 MB) at the A3a decision, not by another Qt measure.

## Checks run

- Worktree: `git worktree add ... pv20-fyq917 029d9130`, base confirmed `029d9130`.
- File claims: `git status` and `git diff --name-only 029d9130...HEAD` of pv20-fyq892, 907, 913, 915, 916: none touch docs/research or the architecture doc. No overlap.
- Recomputed hashes and sizes (7 model files), manifest count (23), CPU medians, Q5 rerun JSON values, stub jsonl error text.

## Not done

- No code change. No runs except the test below.
- No neighbour sweep. No contract or design tests needed (docs only).

## Part 2 (fyq923)

Base for this part: staging `66ea9590` (worktree `pv20-fyq923`). Scope: the ~50 UNVERIFIED documents of part 1, taken in order of risk: owner-decision index rows first, then design notes that cite code, then the rest. Checks: every owner answer id against `D:\Archeus\.collab\runs\owner-answers-r52.md` and `owner-answers-r59.md`; every `file:line` cite against the file at this base; a mechanical pass over all changed docs in `docs/research` and `docs/architecture` (every cite that resolves to a repo file is range-checked, every run-file cite is printed with its line text); contradictions with `ARCHEUS_V2_ASSISTANT_LAYER.md`. Numbers were not re-derived in this part (part 1 did the model and clip hashes).

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 35 | `tools/v2_research/a0a_clips.json` vs `a0a_bench_manifest.jsonl` (part 1 open point) | "7 entries vs 23 manifest lines" | The JSON has 7 **source** entries (LibriSpeech archive, FLEURS it TSV, FLEURS it archive, 3 DEMAND zips, owner silence), not 23 clips. The manifest has 23 clip rows: 10 en clean, 10 it, 3 noise (counted by corpus). The JSON status line "10 LibriSpeech, 10 FLEURS, 3 DEMAND" matches the manifest. Both are current; no document is wrong. Gap: the owner-silence entry asks for 2 clips (`clips_wanted`) and the manifest has none | OK (both current); silence gap = owner question | owner Q1 in `owner-questions-r55.md` under "fyq923" |
| 37 | `2026-12-v2-a0a-results.md:8` | owner answer A-A0A-1206b line 437 | `owner-answers-r52.md:437` holds A-A0A-1206b (fixed in part 1) | OK | none |
| 38 | `2026-12-v2-owner-decisions-index.md:505-507, 509` | A-A0C-1206 at owner-answers line 430 | Line 430 is A-A0C-1206 (QA, QB, QC, QE scope) | OK | none |
| 39 | `2026-12-v2-owner-decisions-index.md:506` (A0C-QB) | "Yes, pinned to @ricky0123/vad-web@0.0.31 and onnxruntime-web@1.22.0" | The approval text (line 430) names no version. The row's own note says the pin comes from the probe design. vad-web 0.0.31 sha512 at `a0c-probe-results.md:161-164` (verified). The only Q2 PASS ran 1.22.0 (`a0c-q2-results.md:213`, verified); fyq830 ran 1.31.1 (`a0c-probe-results.md:164`, verified) | OK as written (note is explicit); version choice open | owner Q2 in `owner-questions-r55.md` under "fyq923" |
| 40 | `2026-12-v2-owner-decisions-index.md:506, 510` cites `a0c-probe-design.md:167-169, 178-179` | design Q-B and Q-F | Q-B at 167-169 (pins 1.22.0), Q-F at 178-179 (keep limits): both match | OK | none |
| 41 | `2026-12-v2-owner-decisions-index.md:505-524` (A0C-QA..QG, Q5S) | status and refs | Re-checked after part 1: verdict and rerun refs 263-266 match the FAIL record under 300 MB (`a0c-probe-results.md:263-266`); the 700 MB PASS is the header at line 19 and the answer at owner-answers line 441 | OK | none |
| 42 | `2026-12-v2-owner-decisions-index.md:115-116, 140, 174, 538, 558` | ADR53-Q1/Q2, SEAM-Q2, PV13-Q2 cite owner-answers line 413 | Line 413 sits in the "2026-12-02 (asked in session)" block; it quotes the native AppContainer, named-pipe, no loopback ruling | OK | none |
| 43 | `2026-12-v2-owner-decisions-index.md:165-167, 543-544` (S14, S15, C6, C7) | `ARCHEUS_V2_ASSISTANT_LAYER.md:764, 765, 766` | The V2 doc has 686 lines at this base. `2026-12-pv24-claim-lock-board-design-note.md` section 7 item 1 already says these lines are from commit `77c84b83` and not in this base. The index was not updated | WRONG (stale cite), not fixed: no line exists at base to put in its place | Cite commit `77c84b83` (the revision the missing-seams note quotes) instead of `:764-766`; keep the row text. Next audit or the index owner to apply |
| 44 | `2026-12-pv24-claim-lock-board-design-note.md:157` | `ARCHEUS_V2_ASSISTANT_LAYER.md:764` | Same as row 43 | WRONG (stale), not fixed | Same as row 43 |
| 45 | `2026-12-pv26-evaluator-rubric-design-note.md:34` | `verification.py:576-614` (`record_review`), accept `:610-611`, changes `:612-613` | `def record_review` at 574; file ends at 613. The accept branch (`if verdict == 'accept'`) is 608-609; the changes branch is 610-611 | WRONG, FIXED | Before: `576-614`, `610-611`, `612-613`. After: `574-613`, `608-609`, `610-611` |
| 46 | `2026-12-pv26-evaluator-rubric-design-note.md:35` | `commands.py:536-545` (`accept`) | `def accept` at 547; body 547-555 | WRONG, FIXED | Before: `536-545`. After: `547-555` |
| 47 | `2026-12-pv26-evaluator-rubric-design-note.md:35` | `commands.py:252` builds `reviews[-1].entity.state` | The line is 263 (`review=reviews[-1].entity.state if reviews else None`) | WRONG, FIXED | Before: `252`. After: `263` |
| 48 | `2026-12-pv26-evaluator-rubric-design-note.md:35` | `guards.py:256-259` (`accepted`) | `def accepted` at 256; return at 258-259 | OK | none |
| 49 | `2026-12-pv26-evaluator-rubric-design-note.md:36` | `commands.py:529-534` (`request_changes`) | `def request_changes` at 540; body 540-545 | WRONG, FIXED | Before: `529-534`. After: `540-545` |
| 50 | `2026-12-pv26-evaluator-rubric-design-note.md:34, 36` | `domain/states.py:107, 108, 111` | 107 `VERIFYING->REVIEWING verified`, 108 `VERIFYING->REPLANNING verification_failed`, 111 `REVIEWING->REPLANNING changes_requested` | OK | none |
| 51 | `2026-12-pv26-evaluator-rubric-design-note.md:64` | `verification.py:56-68` (`verdict_of`) | `def verdict_of` at 56; end of the body not read | OK (start line); end UNVERIFIED | none |
| 52 | `2026-12-pv26-evaluator-rubric-design-note.md:34` | `domain/guards.py:196-207` (`verified`) | `def verified` at 196 | OK (start line) | none |
| 53 | `2026-12-adr0054-native-probe-rules.md:5, 483` | A-ADR54-1206 at owner-answers line 424 | Line 424 is A-ADR54-1206; the text quoted matches | OK | none |
| 54 | `2026-12-adr0054-native-probe-rules.md:54, 302` | owner ruling "no loopback exemption" at owner-answers line 413 | Line 413 matches | OK | none |
| 55 | `2026-12-adr0054-native-probe-rules.md:457` | `owner-questions-r55.md:144` (WSL2 vs AppContainer question) | Line 144 holds that question text | OK | none |
| 56 | `2026-12-adr0054-native-probe-rules.md:14, 43, 62, 79, 119, 216, 457` | `.collab/BOARD.md:836, 842, 905` | Lines 836 and 842 are T-064 entries (`D:\Archeus\.collab\BOARD.md`); the claims that cite them were not compared. Line 905 not read | UNVERIFIED | next pass |
| 57 | `2026-12-adr0054-native-probe-rules.md:468` | `ADR-0054-build-plan.md:14` | File not in the repo (not resolved) | UNVERIFIED | next pass |
| 58 | `ADR-0054.md:93` and `pv20-execution-isolation-design.md:116` | A-Q1-1206 at owner-answers line 435 | Line 435 is A-Q1-1206 (relay in the AppContainer) | OK | none |
| 59 | `2026-12-v2-chat-confirm-voice-note.md:28, 64` | A-T151-Q1 at owner-answers line 425 | Line 425 holds A-T151-Q1 (G3 narrowing) | OK | none |
| 60 | `2026-12-v2-notes-consistency-r65.md:29` | owner-answers line 413 | Line 413 matches | OK | none |
| 61 | `2026-12-pv27-resource-gate-adr-draft.md:5`, `2026-12-v2-contradictions-r62.md:137` | `review-v2-pv23-28.md:27`, `owner-digest-r60.md:104` | Run files not resolved by the checker; not opened | UNVERIFIED | next pass |
| 62 | `2026-12-v2-notes-consistency-r63.md:219`, `2026-12-pv6-desktop-control-adr-draft.md`, `2026-12-pv7-browser-capability-adr-draft.md`, `2026-12-v2-a0c-survey.md:43, 52, 53` | `ORCHESTRATION_PLAN.md:531`, `external-research.md:*`, `doc.qt.io ...:2026` | `ORCHESTRATION_PLAN.md` and `external-research.md` are outside the repo; the `:2026` and `README.md:2026-12` hits are dates or URLs, not line cites | UNVERIFIED (outside repo) / false positive | none |
| 63 | Mechanical pass, all changed docs in `docs/research` and `docs/architecture` (64 files) | `file:line` cites into repo files | Ranges checked for every cite that resolves to one repo file. Out of range: the 4 rows above (43, 44, 45) and `licence-register-primary-sources` and `row-status-audit-r64` only hit false positives. 129 cites to bare code basenames (`worker.py`, `engine.py`, `calls.py`, `events.py`, `sessions.py`) are ambiguous across the tree and were not resolved in this part | UNVERIFIED (ambiguous cites) | next pass: resolve each to a path, then compare the line text |

### Fixes applied in place (part 2, 4 edits, all in `2026-12-pv26-evaluator-rubric-design-note.md`)

1. Line 34 `verification.py:576-614` to `574-613`; accept branch `610-611` to `608-609`; changes branch `612-613` to `610-611` (row 45).
2. Line 35 `commands.py:536-545` to `547-555` (row 46).
3. Line 35 `commands.py:252` to `263` (row 47).
4. Line 36 `commands.py:529-534` to `540-545` (row 49).

Not changed (WRONG, needs a decision or the old revision): the index rows S14, S15, C6, C7 and `pv24:157` (row 43 and 44).

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq923 (V2 audit r69 part 2)")

- Q1. Silence clips of `a0a_clips.json` (2 clips, not in the 23-line manifest). Recommendation: keep silence out of the bench and say so in the a0a results.
- Q2. A0C-QB version pin (1.22.0 from the probe design; PASS on 1.22.0). Recommendation: pin 1.22.0 for the Q2 record; re-run on 1.31.1 only if you want the latest proven.

### Documents checked in part 2

Line-by-line on cited claims (13): `2026-12-pv26-evaluator-rubric-design-note.md`, `2026-12-v2-owner-decisions-index.md` (rows QA to QG, Q5S, ADR53-Q1/Q2, SEAM-Q2, PV13-Q2, S14, S15, C6, C7), `2026-12-pv24-claim-lock-board-design-note.md` (line 157), `2026-12-adr0054-native-probe-rules.md`, `ADR-0054.md` (line 93), `pv20-execution-isolation-design.md` (line 116), `2026-12-v2-chat-confirm-voice-note.md`, `2026-12-v2-notes-consistency-r65.md` (line 29), `2026-12-v2-a0c-probe-design.md` (lines 167-169, 178-179), `2026-12-v2-a0c-q2-results.md` (lines 27-29, 213), `2026-12-v2-a0c-probe-results.md` (lines 161-165, 263-266), `tools/v2_research/a0a_clips.json` against the manifest.

UNVERIFIED after part 2: the other ~45 changed documents (pv1 to pv28 notes and ADR drafts except pv24, pv26, pv27 cites; a0b survey and harness; licence register and primary sources; cite-sweep; notes-consistency r63, r66 to r69; contradictions-r62; seam audit; xr8 and xr9 notes; a0c survey; T-1082 notes), plus the unresolved cites in rows 56, 57, 61, 62 and 63.

## Part 3 (fyq929)

Base: staging `ffc67173` (worktree `pv20-fyq929`). Scope: the ADR drafts first (pv6, pv7, pv23, pv27), then the owner-index and pv24 cites that part 2 left open. Checks: every `file:line` cite resolved with `git ls-files` and range-checked, the line text read at each cite that carries a claim, owner answer ids (none in these four drafts), and the V2 doc rows. Design notes and surveys after the ADR drafts were not reached in this part.

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 64 | `2026-12-pv6-desktop-control-adr-draft.md:25, 99` | `CAPABILITIES` tuple at `archeus/core/domain/entities.py:1007` | `CAPABILITIES = (...)` is at line 1013 at this base; line 1007 is a loop | WRONG, FIXED | Before `entities.py:1007`. After `entities.py:1013` |
| 65 | `2026-12-pv6-desktop-control-adr-draft.md:25` | unknown capability word refused at `entities.py:1096-1097` | Refusal is `unknown = set(...)` 1102, `raise ValueError('unknown capabilities')` 1104; line 1096-1097 is `state: str = None` | WRONG, FIXED | Before `1096-1097`. After `1102-1104` |
| 66 | `2026-12-pv6-desktop-control-adr-draft.md:13, 21-22, 27-35, 58, 64-75` | `actions.py:15-18`, `rules.py:23, 25, 37-39, 46-55, 104-114`, `engine.py:129`, `authorization.py:376-408`, `routes.py:1005-1011`, `auth.py:278`, `canonical.py:131, 424, 585-586`, `mxc.py:24, 25-26, 170`, `isolation.py:56, 456`, `ADR-0051/0053/0054` ranges | Each resolved and in range; line text read at each claim: all match (`_stale` 376, `_unclassified` 585, `_with_step_up` def 1011, `mxc.py:170` policy block, `isolation.py:56/456` flags) | OK | none |
| 67 | `2026-12-pv6-desktop-control-adr-draft.md:43-50, 46` (`external-research.md:216-217`) | research X3 surface, SendInput takes foreground | Shorthand for `docs/research/2026-10-external-research.md:215-217`: the range holds the X3 Windows Harness list. Line 216 text on foreground not re-read | OK (215-217); the foreground claim UNVERIFIED (research claim, [S]) | none |
| 68 | `2026-12-pv6-desktop-control-adr-draft.md:16` (`external-research.md:504, 571`) | F-51 used for "narrow integrations" and "plaintext token files" | Not opened in this part. The shorthand path resolves to `docs/research/2026-10-external-research.md` | UNVERIFIED | Owner question Q2 (fyq929) |
| 69 | `2026-12-pv6-desktop-control-adr-draft.md:19-20` (ADR-0050 section 11, ADR-0051 sections 3, 5) | cited ranges | Ranges resolve; the ADR-0051 section 5 text matches (`ADR-0051.md:73-76`) | OK | none |
| 70 | `2026-12-pv7-browser-capability-adr-draft.md:2, 14` | `CAPABILITIES` at `entities.py:1007` | Same as row 64 | WRONG, FIXED | `entities.py:1007` to `entities.py:1013` (2 occurrences) |
| 71 | `2026-12-pv7-browser-capability-adr-draft.md:14-24` | `rules.py:25, 37-39, 234-235`; `adapter.py:113-117, 193-196`; `canonical.py:413-420, 922`; `broker.py:69, 214-215`; `mxc.py:168`; `origin.py:17`; `server.py:511-514`; `broker_bridge.py:45`; `ADR-0049.md:163-166`; `ADR-0042.md:47-48` | Ranges resolve. Read at claim: `broker_bridge.py:45` NEVER tuple, `broker.py:69` dispatch flag, `origin.py:17` enforcement flag, `canonical.py:922` url pick. Others not read in this part | OK (checked 6); the rest UNVERIFIED (range only) | none |
| 72 | `2026-12-pv23-state-vocabulary-adr-draft.md` (about 150 cites) | code, test and doc cites | Mechanical pass only: every cite resolves and is in range; cites into `entities.py`, `states.py`, `executions.py`, `manager.py`, `attention.py` and `authorization.py` are not compared with the claims. Two bare cites are unresolved in the checker (`engine.py`) | UNVERIFIED (claims) | next pass |
| 73 | `2026-12-pv27-resource-gate-adr-draft.md` | cites into `work.py`, `engine.py`, `manager.py`, `executions.py`, `hook.py`, `local.py` | Mechanical pass: all resolve and are in range. `review-v2-pv23-28.md:27` is a run file in `D:\Archeus\.collab\runs\` (exists; line not read) | UNVERIFIED (claims) | next pass |
| 74 | `2026-12-v2-owner-decisions-index.md:165, 166, 543, 544` (rows S14, S15, C6, C7) | `ARCHEUS_V2_ASSISTANT_LAYER.md:764`, `:765`, `:764`, `:766` | Lines not at this base (686 lines). At commit `77c84b83` lines 764-766 hold the Task base, claim and verify rows (`git show 77c84b83:...`). Cites rewritten with "at 77c84b83" | WRONG (stale), FIXED | Before `:764` (and `:765`, `:766`). After `:764` at 77c84b83 (and the same for `:765` and `:766`). Row text kept |
| 75 | `2026-12-v2-owner-decisions-index.md:167` (row S16) | `ARCHEUS_V2_ASSISTANT_LAYER.md:766` | Same stale cite; not in the brief's list | WRONG (stale), owner question | Q3 (fyq929). Not changed |
| 76 | `2026-12-pv24-claim-lock-board-design-note.md:157` | index rows S14, S15 at `:153-154`; V2 `:764`, `:765` | Index rows are at 165-166 at this base (153-154 are other rows). The V2 cites lack the commit | WRONG, FIXED | `index.md:153-154` to `:165-166`; `:764` and `:765` now "at 77c84b83" |

### Fixes applied in place (part 3, 8 items, 9 edits)

1. `2026-12-pv6-desktop-control-adr-draft.md` lines 25 and 99: `entities.py:1007` to `entities.py:1013` (rows 64).
2. `2026-12-pv6-desktop-control-adr-draft.md` line 25: `entities.py:1096-1097` to `entities.py:1102-1104` (row 65).
3. `2026-12-pv7-browser-capability-adr-draft.md` lines 2 and 14: `entities.py:1007` to `entities.py:1013` (row 70).
4. `2026-12-v2-owner-decisions-index.md` row S14 (line 165): `ARCHEUS_V2_ASSISTANT_LAYER.md:764` to `...:764` at 77c84b83 (row 74).
5. Same row S15 (line 166): `:765` to `:765` at 77c84b83 (row 74).
6. Same row C6 (line 543): `:764` to `:764` at 77c84b83 (row 74).
7. Same row C7 (line 544): `:766` to `:766` at 77c84b83 (row 74).
8. `2026-12-pv24-claim-lock-board-design-note.md` line 157: index rows `:153-154` to `:165-166`; V2 `:764`, `:765` now "at 77c84b83" (row 76).

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq929 (V2 audit r69 part 3)")

- Q1. PV-6 desktop-control direction: option 2 (narrow allow-listed integrations, ASK, step-up, read-only first) as the direction; no build before the PV20-ID ruling, ADR-0037 and ADR-0054 open points 1, 2, 6.
- Q2. F-51 meaning (desktop integrations versus plaintext token files) in the research file.
- Q3. Index row S16 stale cite at `:766` (same fix as S14, S15, C6, C7).

### Documents checked in part 3

Cite-checked (resolution, range, and line text at the claims listed above): `2026-12-pv6-desktop-control-adr-draft.md` (most cites), `2026-12-pv7-browser-capability-adr-draft.md` (most cites), `2026-12-pv23-state-vocabulary-adr-draft.md` and `2026-12-pv27-resource-gate-adr-draft.md` (mechanical only), `2026-12-v2-owner-decisions-index.md` (rows S14, S15, S16, C6, C7), `2026-12-pv24-claim-lock-board-design-note.md` (line 157). Owner answer ids: none cited in the four ADR drafts.

UNVERIFIED after part 3: the claims in the pv23 and pv27 ADR drafts; the other ~40 changed documents (pv1 to pv28 design notes, a0b survey and harness, licence register, cite-sweep, notes-consistency r63 and r66 to r69, contradictions-r62, seam audit, xr8 and xr9 notes, a0c survey, T-1082 notes); the rows 56, 57, 61, 62 and 63 of part 1 still open; and the pv6 F-51 cites (row 68).

## Part 4 (fyq938)

Base for this part: staging `46590891` (worktree `pv20-fyq938`). Scope: (1) the claims of the pv23 and pv27 ADR drafts; (2) the design notes with repo `file:line` cites (listed by grep, most recent first; only the pv23 and pv27 drafts, the index rows they use, and `2026-12-adr0054-native-probe-rules.md` lines 14 to 62 were reached in this part); (3) part 1 rows 56, 57, 61 to 63.

Base finding (applies to every row below): the two ADR drafts state their own checkout bases (pv23 at `85252c83`, pv27 at `aea88f21`). Every code cite in the pv23 draft holds at `85252c83`, and every code cite in the pv27 draft holds at `aea88f21` (checked with `git show <base>:<file>`). At this base (`46590891`) the same cites are stale: `manager.py` (107 lines changed since `85252c83`, 120 since `aea88f21`), `entities.py` (62), `executions.py` (16), `resources.py` (41), `attention.py` (15), `writer.py` (22). The index rows moved too (PV27-Q3 94 to 102, R61-02 149 to 161). The drafts are not wrong for their stated base, but a reader at this base gets off-by-6 to off-by-9 cites. Recommendation in owner question Q1 (fyq938).

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 77 | `2026-12-pv27-resource-gate-adr-draft.md` Context 6 | `node.run_check`, defined at `archeus/node/local.py:1499` | At `aea88f21` `def run_check` is at 1476; 1499 is `start_new_session=` inside its body. At this base it is 1508 | WRONG, FIXED | `1499` to `1476` (draft base) |
| 78 | `2026-12-pv27-resource-gate-adr-draft.md` Context 1-6, Decision 1-6 (about 50 cites) | Start path, refusal machinery, resume, ceiling, precedents, signals, verification cites | All resolve at `aea88f21` and read the claimed text (`_resume` 895, `_paused` 870, `_awaiting` 880, `_ceilings` 928, `STOP_REASONS` 1013-1026, `UNCHARGED` 46-48, `BLOCKING` 51, `refuse` 345, `spawn_wait` 205/211, `ResourcePolicy` 1644, `PolicyRule` 1898, `WINDOWS` proc.py:23, `/proc` opens 391 and 419, `run_commands` evidence.py:133, `disarmed` local.py:1059-1060) | OK at `aea88f21`; STALE at this base | Owner Q1 (re-base) |
| 79 | `2026-12-pv27-resource-gate-adr-draft.md` Context 5 | psutil "imported only in a test" | At `aea88f21`: `psutil` appears in `tests/v1/unit/test_r53_fyq308_mutate.py` (import) and in `archeus/node/isolation.py` (comment only). Now also in `tools/v2_research` and `tests/v2_research` (added later) | OK at `aea88f21`; the wording is stale at this base | Owner Q1 (re-base) |
| 80 | `2026-12-pv27-resource-gate-adr-draft.md` Context 5 | No CPU or RAM reader exists; `os.getloadavg` unused | `git grep` for `GetSystemTimes|GlobalMemoryStatusEx|MemAvailable` in `archeus/` and `claude_sessions/` is empty; `getloadavg` unused at this base | OK | none |
| 81 | `2026-12-pv27-resource-gate-adr-draft.md` Relates to | ARCHEUS_V2 `:506`, coordination research `:61`, review `review-v2-pv23-28.md:27,39`, ADR-0049 `:122-128` | V2 row PV-27 at 506; research row 3 at 61; review finding 9 at 27, Q3 at 39; ADR-0049 section 3 at 122-128 | OK | none |
| 82 | `2026-12-pv27-resource-gate-adr-draft.md` Open Q 4 and Decision 1 | Resumes held, not refused | Consistent with `_resume` (`manager.py` 918 at this base, 895 at `aea88f21`) calling `_spawn` (908 at `aea88f21`) | OK | none |
| 83 | `2026-12-pv23-state-vocabulary-adr-draft.md` header | Checkout `85252c83`, read only | Every cite in the draft re-run at `85252c83`: `states.py` (unchanged since), `entities.py` state fields 861/986/1088/1210/1379/2041, `holds_mission` 1375, `_STATE` 801/945/1042/1123/1341/2007, `STOP_REASONS` 1013-1026, `choices` 1131, `resources.py:548`, `attention.py` 19/22/61/64/71-75/85-96, `writer.py` 217-247, `manager.py` 268/274/422/442/902 | OK at `85252c83`; STALE at this base (see base finding) | Owner Q1 (re-base) |
| 84 | `2026-12-pv23-state-vocabulary-adr-draft.md` Context 6, `:66` | `STOP_REASONS` count is 15 | Tuple at `85252c83` lists 15 values (user, estop, ceiling, limit, breaker, pause_timeout, cancel, binding, disarmed, workspace, pressure, handoff_user, path_too_long, spawn, policy_missing) | OK | none |
| 85 | `2026-12-pv23-state-vocabulary-adr-draft.md` line 24, and `2026-12-v2-owner-decisions-index.md:71` (row PV28-Q8) | PV28-Q8 at `pv28-task-fields-design-note.md:145` | Line 145 is item 6 (rollout rule). PV28-Q8 ("PV-23 before PV-28 field work?") is item 8 at line 147 | WRONG, FIXED | `:145` to `:147` in both places |
| 86 | `2026-12-pv23-state-vocabulary-adr-draft.md` line 24, Context 4 | PV23-Q1 to Q10 at design note `:233-242` (index rows) | Design note lines 233-242 are items 1 to 10 in order | OK | none |
| 87 | `2026-12-pv23-state-vocabulary-adr-draft.md` line 16 | Index rows `:94` (PV27-Q3), `:149` (R61-02) | At `85252c83` those rows were at 94 and 149. At this base they are at 102 and 161 (`:94` is now a heading, `:149` now blank) | OK at `85252c83`; STALE at this base | Owner Q1 (re-base) |
| 88 | `2026-12-pv23-state-vocabulary-adr-draft.md` line 7 | ARCHEUS_V2 `:502`, `:503`, `:507`; research `:65`, F10 `:44-45`, `:75` | V2 rows 502, 503, 507 (PV-23, PV-24, PV-28); research 44-45 (F10), 65 (change 7), 75 (no A2A transport) | OK | none |
| 89 | `2026-12-pv23-state-vocabulary-adr-draft.md` Context 10 | ADR-0050 `:24-29`, `:46-52`, `:112-113` | Lines hold section 1, section 6, consequences as quoted | OK | none |
| 90 | `2026-12-pv23-state-vocabulary-adr-draft.md` Context 5 and 7 | Writer `transition()` at `writer.py:266` | `def transition` is at 266 at `85252c83`; at this base it is at 269 | OK at `85252c83`; STALE at this base | Owner Q1 (re-base) |
| 91 | `2026-12-pv23-state-vocabulary-adr-draft.md` Context 5 | Callers `commands.py:481`, `conversation.py:716`, `events.py:24` | Lines hold `reprioritise`, the SCHEDULED map entry, and the `mission.state_changed` event type | OK | none |
| 92 | `2026-12-adr0054-native-probe-rules.md:14, 43` | `.collab/BOARD.md:836-842` (T-064 pipe record, run 2026-10-14 on `9fdb897`) | `BOARD.md:836` is the T-064 heading; `:842` says "RAN 2026-10-14 on 9fdb897" | OK | none |
| 93 | `2026-12-adr0054-native-probe-rules.md:14, 43, 62, 79, 119, 216, 457` | `.collab/BOARD.md:905` (cited in the same group) | `BOARD.md:905` is a CORRECTION note (cc46cb2, finding 1, AppContainer test). The claim that cites it was not compared line by line | UNVERIFIED (905 claim) | next pass |
| 94 | `2026-12-adr0054-native-probe-rules.md:468` | `ADR-0054-build-plan.md:14` | No `build-plan` file is tracked in this repo | UNVERIFIED (outside repo) | none |
| 95 | `2026-12-v2-contradictions-r62.md:137` | Owner digest `owner-digest-r60.md:104` (Q-R60-XR2) quoted as "ADR-0053 (lines ~221...)" | `owner-digest-r60.md:104` is the XR-2 row; it does not mention ADR-0053. ADR-0053 appears at digest lines 20, 26, 29 | WRONG (cite target), not fixed: the right line is not certain | Next pass to find the quoted line, or drop the cite |
| 96 | `2026-12-pv27-resource-gate-adr-draft.md` (part 1 row 61) | `review-v2-pv23-28.md:27` | Line 27 is finding 9 (PV-27 prerequisite). Line 39 is Q3 | OK | none |
| 97 | `2026-12-v2-notes-consistency-r63.md:219` (part 1 row 62) | `ORCHESTRATION_PLAN.md:531`, `:650` | Read as `ARCHEUS_V1_ORCHESTRATION_PLAN.md`: 531 is the Attention gap row, 650 is D-11 | OK | none |
| 98 | `2026-12-v2-a0c-survey.md:43, 52, 53` (part 1 row 62) | Qt licence and permission claims | Cites into a web page; the page is not in the repo | UNVERIFIED (outside repo) | none |
| 99 | Part 1 row 63: 129 bare basename cites (`worker.py`, `engine.py`, `calls.py`, `events.py`, `sessions.py`) | Code cites | Not resolved in this part | UNVERIFIED | next pass |
| 100 | Design notes pv1 to pv28 with repo cites (about 60 files, list by `grep -l '\.py:[0-9]\|\.ts:[0-9]'`) | Cites and claims | Not reached in this part, apart from the pv28 line noted in row 85 | UNVERIFIED | next pass |

### Fixes applied in place (part 4, 2 items, 3 edits)

1. `2026-12-pv27-resource-gate-adr-draft.md` Context 6: `archeus/node/local.py:1499` to `archeus/node/local.py:1476` (row 77).
2. `2026-12-pv23-state-vocabulary-adr-draft.md` line 24 and `2026-12-v2-owner-decisions-index.md` line 71 (row PV28-Q8): `pv28-task-fields-design-note.md:145` to `:147` (row 85).

Not changed: the stale base cites (rows 78, 79, 83, 87, 90). Re-basing is an owner choice (owner question Q1 under "fyq938"), not a plain error.

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq938 (V2 audit r69 part 4)")

- Q1. Re-base the pv23 and pv27 ADR drafts (and the index rows that cite them) to `46590891`. Recommendation: yes, in one mechanical pass after the current V2 batch merges, and rewrite each draft's "checkout read" line to name the new base. Without it, a reader at this base gets off-by-6 to off-by-9 cites.

### Documents checked in part 4

Line-by-line on cited claims: `2026-12-pv27-resource-gate-adr-draft.md` (all cites and claims, at `aea88f21`), `2026-12-pv23-state-vocabulary-adr-draft.md` (all cites, at `85252c83`; claims read in full), `2026-12-v2-owner-decisions-index.md` (rows PV28-Q8, PV27-Q3, R61-02 positions), `2026-12-pv28-task-fields-design-note.md:145-147`, `2026-12-adr0054-native-probe-rules.md` (cites at 14, 43, 62, 468), `2026-12-v2-contradictions-r62.md:137`, `2026-12-v2-notes-consistency-r63.md:219`. Owner answer ids: none cited in the two ADR drafts (no `A-...` ids), so none to compare against `owner-answers-r52.md` or `owner-answers-r59.md`.

UNVERIFIED after part 4: the owner-digest :104 claim (row 95, wrong target), BOARD.md:905 (row 93), `ADR-0054-build-plan.md` (outside repo), the Qt web cites (row 98), part 1 row 63 (129 bare basename cites), and the design notes pv1 to pv28 with repo cites (row 100), plus the other ~40 changed docs from parts 1 to 3.

### Checks run

- Worktree `pv20-fyq938` at `46590891`. File claims: `git status` and `git diff --name-only 46590891...HEAD` of pv20-fyq930 to 937: no card touches the pv23 draft, the pv27 draft, or the index. The only overlap is pv20-fyq930 on `2026-12-adr0054-native-probe-rules.md`, which this card did not edit.
- Load gate: CPU samples 18, 23, 29, 23, 7 (median 23 %), free RAM 6.22 GB.
- `py D:/Archeus/.collab/testlock.py -- py -m pytest tests/v2_research -q -p no:cacheprovider`: 77 passed in 3.32 s.

### Not done

- No code change. No neighbour sweep. No contract or design tests (docs only).
## Part 5 (fyq943)

Base for this part: staging `0b00ec30` (worktree `pv20-fyq943`). Scope: (1) the pv1 to pv28 design notes with repo `file:line` cites, cite by cite at each note's declared base (the note header); (2) the bare-basename cites of part 1 row 63; (3) `2026-12-v2-contradictions-r62.md:137`. Rule for this part: a cite in a note with a declared base is checked at that base with `git show <base>:<file>`; a note with no declared base is checked at `0b00ec30`. No ADR draft was re-based. Method: every `file:line` cite resolved with `git ls-files` (ambiguous names not resolved), the line text read at each cite, and an identifier check (backticked names in the claim against the cited range and four lines either side). Identifier-check misses were read by hand.

Correction to part 4: row 95 (contradictions-r62:137) is retracted. `owner-digest-r60.md:104` does contain the quoted text verbatim ("ADR-0053 (lines ~221-222) requires PV-20"). The cite was right.

Checker note: cites must be numbered with `split('\n')`, not `splitlines()`: `archeus/core/domain/entities.py` holds a literal U+2028, so `splitlines` shifts every later line by one. Part 1 to 4 spot checks used sed or grep and are not affected.

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 101 | `2026-12-pv26-evaluator-rubric-design-note.md:34-36` (edits of part 2, rows 45 to 49) | `verification.py:574-613` (`record_review`), accept `:608-609`, changes `:610-611`; `commands.py:547-555` (`accept`); `commands.py:263`; `commands.py:540-545` (`request_changes`) | Declared base `982e2bfa` (line 5). At that base `record_review` is 576, accept branch `if verdict == 'accept'` is 610-611, changes branch 612-613; `def accept` 536; `reviews[-1].entity.state` 252; `def request_changes` 529. Part 2 wrote head values (0b00ec30) into a note whose base is 982e2bfa | WRONG (part 2 edit), FIXED: reverted to base values | before: `574-613`, `608-609`, `610-611`, `547-555`, `263`, `540-545`. after: `576-614`, `610-611`, `612-613`, `536-545`, `252`, `529-534` |
| 102 | `2026-12-pv26-evaluator-rubric-design-note.md:48, 93` | `node/local.py:1425` is `git_file` | At `982e2bfa` `def git_file` is 1407-1410; line 1425 is `return None` of `git_diff` | WRONG, FIXED | `node/local.py:1425` to `node/local.py:1407` (2 places) |
| 103 | `2026-12-pv26-evaluator-rubric-design-note.md:59` | `node/local.py:1412` is `git_numstat` | At `982e2bfa` `def git_numstat` is 1394-1404; 1412 is the `@staticmethod` of `git_diff` | WRONG, FIXED | `node/local.py:1412` to `node/local.py:1394` |
| 104 | `2026-12-pv25-reports-as-data-design-note.md:37, 112` | `evidence.py:109` (`check_name`): the check name `kind: command` | At `cc16ede6` line 109 is a docstring line of `check_of` (def 107). The name is built at 112 (`'name': '%s: %s' % (kind, command)`). No function `check_name` exists | WRONG, FIXED | `evidence.py:109` to `evidence.py:112`; label `check_name` to "`name` key of `check_of`" (2 places) |
| 105 | `2026-12-pv25-reports-as-data-design-note.md:41` | `node/local.py:1417-1427` is `git_numstat` | At `cc16ede6` `git_numstat` is 1393-1404 (decorator to `return rows`); 1417-1427 is inside `git_diff` | WRONG, FIXED | `node/local.py:1417-1427` to `node/local.py:1393-1404` |
| 106 | `2026-12-pv25-reports-as-data-design-note.md:111` | `node/local.py:1417` (`git_numstat`); caps at 50 at `evidence.py:197` | 1417 is inside `git_diff`'s docstring. The 50-file cap is `evidence.py:191` (`'files': [...][:50]` in `changes_check`); 197 is a comment in `_SHAPES` | WRONG, FIXED | `node/local.py:1417` to `node/local.py:1394`; `evidence.py:197` to `evidence.py:191` |
| 107 | `2026-12-pv25-reports-as-data-design-note.md:111` | `evidence.py:189` (range of `changes_check`), `reviewer.py:117` (cap 80), `evidence.py:183` (numstat call) | 189 is in `changes_check` (177-192); `reviewer.py:117` is `diff[:80]`; 183 is `stat = node.git_numstat(...)` | OK | none |
| 108 | `2026-12-pv25-reports-as-data-design-note.md:36, 54, 40` | `entities.py:1393-1400` (`Verification._check`); `executions.py:520` (`record_end`), `:559-560` (summary); `node/local.py:87` (`CHECK_OUTPUT_KEEP`) | `cc16ede6`: check validation 1393-1400; `def record_end` 520; summary fields 559-560; constant 87 | OK | none |
| 109 | `2026-12-pv25-reports-as-data-design-note.md:61, 139, 166` | `knowledge/passes.py:340-349`, `passes.py:366`, `knowledge.py:27` (`CORROBORATION = 2`), `reviewer.py:52-54` (lessons, `source_kind == 'review'`), `evidence.py:127` (`run_commands`) | `cc16ede6`: 27 is `CORROBORATION = 2`; 52-54 the review-lesson filter; 340-349 and 366 match; `run_commands` at 127 | OK | none |
| 110 | `2026-12-pv24-claim-lock-board-design-note.md:27, 28` | `entities.py:1060` (`Task.depends_on`), `_FROZEN` `:1050`, self-dependency refusal `:1095` | `a4475671`: 1060 `depends_on: tuple = ()`; 1050 `_FROZEN = (...)`; 1095 `'a task cannot depend on itself'` | OK | none |
| 111 | `2026-12-pv24-claim-lock-board-design-note.md:29, 35, 107, 111` | `work.py:282` (key rewrite), `work.py:306-322` (`ready_tasks`), `work.py:169` (`validate.problems`), `work.py:53` (`DONE` includes SKIPPED) | `a4475671`: 282 specs key rewrite; 306 `def ready_tasks`; 169 `validate.problems(...)`; 53 `DONE = ('SUCCEEDED', 'SKIPPED')` | OK | none |
| 112 | `2026-12-pv24-claim-lock-board-design-note.md:47, 107, 122` | `planning/validate.py:111` (`overlap`), `:50` (`find_cycle`), `:263` (`digest`) | `a4475671`: 111 `def overlap`; 50 `def find_cycle`; 263 `def digest` | OK | none |
| 113 | `2026-12-pv24-claim-lock-board-design-note.md:57` | `writer.py:1-20`, queue `:362`, `BEGIN IMMEDIATE` `:495` | `a4475671`: docstring 1-20; 362 `self._q = queue.Queue(...)`; 495 `conn.execute('BEGIN IMMEDIATE')` | OK | none |
| 114 | `2026-12-pv24-claim-lock-board-design-note.md:61, 130` | `consumers.py:51, 81, 86, 88`; `automations.py:269-275` (`settles`) | `a4475671`: 81 `result = handler(event)`; 86 `_record_effect`; 88 `_advance`; 269-271 `settles` | OK | none |
| 115 | `2026-12-pv24-claim-lock-board-design-note.md:65, 113, 126` | `attention.py:61-115` (`attention()`), `KINDS` 19, `attention.py:1-7` docstring | `a4475671`: `def attention` 61; `KINDS` 19; docstring 1-7 | OK | none |
| 116 | `2026-12-pv24-claim-lock-board-design-note.md:70, 75, 103` | `states.py:136` (`PENDING -> SKIPPED`, `skip`), `:150` (`checks_passed`), `:198` (`heartbeat_missing`), `:347-348` (GRACE); `executions.py:684`; `manager.py:607-608` | `a4475671`: 136 skip; 150 `VERIFYING -> SUCCEEDED checks_passed`; 198 `RUNNING -> LOST heartbeat_missing`; 347-348 GRACE; `executions.py:684` mapping; `manager.py:607-608` status check and collect | OK | none |
| 117 | `2026-12-pv24-claim-lock-board-design-note.md:126` | `executions.py:705-708` (`_respond`); `guards.py:263-271` (`unrecoverable`) | Not opened at `a4475671` | UNVERIFIED | none |
| 118 | `2026-12-pv24-claim-lock-board-design-note.md:157` | index rows S14 and S15 at `2026-12-v2-owner-decisions-index.md:165-166` | At `0b00ec30` (head) the rows are at 165-166. At the note's declared base `a4475671` they are at 153-154 (`grep -n "^| S1[45] "`). The index has no declared base; the part 3 change (153-154 to 165-166) fits head, not the note's base | OK at head; conflicts with the declared-base rule | not changed. Owner question Q1 (fyq943) |
| 119 | `2026-12-pv28-task-fields-design-note.md`, 21f3494c (39 cites ok, 12 identifier misses, 22 ambiguous bare `worker.py` cites) | `entities.py` 46, 1040, 1072, 1079, 1197, 1221-1223, 1339, 1343, 1360; `executions.py` 270-272, 286-289, 323-342; `manager.py` 384-387, 566, 582; `work.py` 169, 198-199, 270, 324, 341-348, 377; `validate.py` 178, 263; `evidence.py` 29-46, 51; `STOP_REASONS` 1013 | Read at `21f3494c`: each named symbol at the cited line or inside the range (the misses are the identifier check, not the line). `worker.py` names resolve to 6 files; by content the note means `archeus/core/verification/worker.py` (`_workspace_of` 192, `_confined_route` 274, `_retry` 401) | OK (spot, all named symbols). `worker.py` cites UNRESOLVED by the name rule | none. Owner question Q3 |
| 120 | `2026-12-pv28-mission-cards-design-note.md` at `d8f88e65` and `5f52bb6d` (2 and 3 identifier misses) | `Mission.tsx:348` (`SPEC`), `:355` (`PlanEditor`), `:400-413` (acceptance); `verification.py:560-566` (integration head) | `Mission.tsx` 348 `const SPEC = [...]`; 355 `function PlanEditor`; 400 `<legend>Acceptance`; `verification.py:560-566` integration head write | OK (spot) | none |
| 121 | `2026-12-pv28-code-evidence-addendum.md` at `d463035b` (3 identifier misses) | `work.py:110-111` (ctor), `entities.py:1343` (verifier choices), `authorization.py:596-600` (approval write); `LocalNode.git_is_ancestor` `local.py:1388-1389` | 110-111 `__init__`; 1343 `'generic_human'` choices; 596-600 `request(...)`; the `git_is_ancestor` line not re-read | OK (3 spot); `local.py:1388-1389` UNVERIFIED | none |
| 122 | `2026-12-pv23-state-vocabulary-design-note.md` at `aea88f21` (7 identifier misses) | `commands.py:481` (terminal check), `events.py:24` (`mission.state_changed`), `entities.py:1013-1026` (`STOP_REASONS`), `states.py:288` (UNAUTHENTICATED) | 481 `if m.state in states.terminal('mission')`; 24 mission event; 1015 tuple; 288 `UNAUTHENTICATED` row | OK (spot); rest of the claims UNVERIFIED | none |
| 123 | `2026-12-pv17-mcp-server-tool-design-note.md` at `a5854dfa` (20 identifier misses) | routes `:1180, 1186, 1197, 1210, 1335, 1339`; `server.py:496` (token-in-query refusal), `:530-537`, `:539-544`; `origin.py:17` (enforcement off); `auth.py:94-97` | Read: routes at the cited lines are the named routes; 496 `Refused(401, 'token_in_url')`; 530-544 host and origin rules; `origin.py:17 ORIGIN_ENFORCEMENT_ENABLED = False` | OK (spot) | none |
| 124 | `2026-12-pv15-spoken-attention-design-note.md` (`dd306a96`), `pv2-voice-capture` (`f2c0ab08`), `pv5-tray-hotkey` (`f16e48fd`), `pv8-skill-trust` (`39e9139b`), `pv20-probe-p6-plan` (`99ff336b`), `pv13-readiness-checklist` (`6076c5d7`), `pv14-telemetry-off` (`2df78c0d`) | `routes.py:683-687` (`attention_items`), `attention.py:87-88`; `auth.py:41-42` (CSP); `V2:180` (tray reads `/v1/status`); `skills.py:493` (`install_from_git`), `:522` (`git clone --depth 1`); `tools.py:83-88` (`allowed`); `isolation.py:983`; `local.py:459-461` | Read at each base: each named function or string at the cited line or range | OK (sample of the identifier misses) | none |
| 125 | `2026-12-pv1-benchmark-gate-plan.md`, `pv4-spoken-output`, `pv13-confinement-status`, `pv16-desktop-shell-probe`, `pv18-windows-tts-survey`, `pv19-adr0049-observed-run`, `pv21-wake-word` | cites resolve and are in range at their bases; few cites carry claims | Resolution and range only; no identifier misses that needed reading | UNVERIFIED (claim level) | none |
| 126 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows cited by the pv notes (`V2:480, 481, 489, 492, 494, 495, 498, 500, 502, 503, 507`) | Each cite is the PV row it names (PV-1, PV-2, PV-10, PV-13, PV-15, PV-16, PV-19, PV-21, PV-23, PV-24, PV-28) | Read at `0b00ec30`: each line is the named row. `V2:78` (licence row 13) and `V2:134` (prerequisites, "A0a reported") read; no contradiction with the notes | OK | none (Q2 of part 1 still open) |
| 127 | Bare-basename code cites (part 1 row 63) in the 64 changed docs | 1125 bare cites; 992 resolve to one repo file and are all in range at `0b00ec30`; 133 resolve to two or more files | Ambiguous names: `worker.py` (6 files), `engine.py`, `events.py`, `calls.py`, `sessions.py`, `gui.py`, `intent.py`, `origin.py`. Part 1 counted 129; the count differs by the regex (ranges, `origin.py`, `gui.py`, `intent.py`) | UNVERIFIED (133 UNRESOLVED) | owner Q2 (fyq943) |
| 128 | `2026-12-v2-contradictions-r62.md:137` (owner digest `:104`) | quote "ADR-0053 (lines ~221-222) requires PV-20" | `owner-digest-r60.md:104` holds that text verbatim (Q-R60-XR2). `docs/architecture/decisions/ADR-0053.md:221-222` is section 6 (A4, every production execution under the PV-20 identity) | OK. Part 4 row 95 retracted | none |
| 129 | Owner answer ids in the changed docs and pv notes: `A-A0C-1206b` (441), `A-Q1-1206` (435), `A-ACE-1206` (436), `A-ADR54-1206` (424), `A-A0C-1206` (430), `A-A0A-1206b` (437), `A-ND0-1206` (434), `A-A0A-1206` (431) | Each id at the cited line of `owner-answers-r52.md` (grep). Not in `owner-answers-r59.md`. Owner lines 413 (no loopback exemption) and 425 (`A-T151-Q1`) also read | All eight match their cited line | OK | none |

### Fixes applied in place (part 5, 6 items, 12 edits)

1. `2026-12-pv26-evaluator-rubric-design-note.md` lines 34 to 36 (row 101): reverted the part 2 edits to the declared base `982e2bfa`. `574-613` to `576-614`; `608-609` to `610-611`; `610-611` to `612-613`; `547-555` to `536-545`; `commands.py:263` to `commands.py:252`; `540-545` to `529-534`.
2. `2026-12-pv26-evaluator-rubric-design-note.md` lines 48, 93 (row 102): `node/local.py:1425` to `node/local.py:1407` (`git_file`).
3. `2026-12-pv26-evaluator-rubric-design-note.md` line 59 (row 103): `node/local.py:1412` to `node/local.py:1394` (`git_numstat`).
4. `2026-12-pv25-reports-as-data-design-note.md` lines 37, 112 (row 104): `evidence.py:109` to `evidence.py:112`; label `check_name` to the `name` key of `check_of`.
5. `2026-12-pv25-reports-as-data-design-note.md` line 41 (row 105): `node/local.py:1417-1427` to `node/local.py:1393-1404`.
6. `2026-12-pv25-reports-as-data-design-note.md` line 111 (row 106): `node/local.py:1417` to `node/local.py:1394`; `evidence.py:197` to `evidence.py:191`.

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq943 (V2 audit r69 part 5)")

- Q1. Index rows S14 and S15 (`pv24-claim-lock-board-design-note.md:157`). The rows are at 165-166 at head and at 153-154 at the note's declared base `a4475671`. Recommendation: keep 165-166 and write "at head 0b00ec30" in the pv24 line, because the index has no declared base.
- Q2. Bare-basename cites: 133 of 1125 in the changed docs name two or more files (`worker.py` names six). Recommendation: rewrite them to repo-relative paths in one dedicated pass, not with a bulk regex now.
- Q3. Declared-base rule. Part 2 wrote head lines into pv26, whose base is `982e2bfa`; reverted here (row 101). Recommendation: confirm the rule "a cite in a note with a declared base is checked at that base, always", and re-base a note only in its own pass.

### Documents checked in part 5

23 design notes with repo cites: pv28 (three notes, two bases for mission cards), pv26, pv25, pv24, pv24-pv26 placement, pv23 design note, pv17, pv15, pv14, pv13 (readiness and confinement), pv8, pv5, pv4, pv2, pv1, pv16, pv18, pv19, pv20 probe plan, pv21. Line-level read: pv26 and pv25 (every cite), pv24 (every cite, 30 identifier misses read), pv28 task fields (every named symbol), pv17, pv23 design note, pv8, pv14, pv15, pv2, pv5, pv13 and the other sampled cites above. The four ADR drafts (pv6, pv7, pv23 and pv27 ADR drafts) were covered in parts 3 and 4 and not repeated.

UNVERIFIED after part 5: the claim text of pv1, pv4, pv13 (both), pv16, pv18, pv19, pv21 (cite resolution only); the claim text of the pv23 design note and the pv28 mission-cards and code-evidence notes beyond the cites listed; pv24 lines 117 and `local.py:1388-1389` in pv28 code-evidence (row 121); the 133 ambiguous bare cites (row 127); the outside-repo cites: `.collab/BOARD.md:905`, `ADR-0054-build-plan.md`, the Qt web pages. Part 1 row 63 is closed only for the 992 unique names.

### Checks run

- Worktree `pv20-fyq943` at `0b00ec30`. Scratch scripts (`cites.py`, `cites2.py`, `mm2.py`) in the fyq943 scratch folder.
- Load gate: CPU samples 42, 27, 36, 23, 28 (median 28 %), free RAM 6.04 GB.
- `py D:/Archeus/.collab/testlock.py -- py -m pytest tests/v2_research -q -p no:cacheprovider`: 77 passed in 3.35 s (log in the fyq943 scratch folder).

### Not done

- No code change. No neighbour sweep. No contract or design tests (docs only).

## Part 6 (fyq952)

Base for this part: staging `1c37917e` (worktree `pv20-fyq952`). Scope: the claim text (not only the cites) of the notes left UNVERIFIED by part 5: pv1, pv4, pv13 (status note and readiness checklist), pv16, pv18, pv19, pv21, the pv23 design note, the pv28 mission-cards note and code-evidence addendum (`pv28-code-evidence-addendum.md:101, 142`), and pv24 line 126. Each claim was checked at the note's declared base with `git show <base>:<file>` (pv1 `efd8a81a`, pv4 `3d7b8a74`, pv13 status `bf266bb8`, pv13 readiness `6076c5d7`, pv16 `174a73e3`, pv18 `d6c23553`, pv19 `131cf2b5`, pv21 `a17297dd`, pv23 design `aea88f21`, pv28 mission `d8f88e65`, pv28 code-evidence `d463035b`, pv24 `a4475671`). V2 cites in a note were read at the note's base. Owner-answer ids: none cited in these notes except the owner index rows, which were read at the cited lines.

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 130 | `2026-12-pv4-spoken-output-design-note.md:34` (F2) | PV-11 and PV-15 are "parked behind PV-4" | V2:490 lists XR-8 as PV-11's dependency; V2:494 lists PV-4 for PV-15 (`3d7b8a74`) | WRONG, FIXED | F2: PV-15 behind PV-4; PV-11 depends on XR-8 and cross-refs PV-4 |
| 131 | `2026-12-pv4-spoken-output-design-note.md:9` | PV-4 "gates PV-11 (:490)" | Same as 130 | WRONG, FIXED | "gates PV-15 (:494); PV-11 (:490) depends on XR-8 and cross-refs PV-4" |
| 132 | `2026-12-pv4-spoken-output-design-note.md` section 3 diagram | "PV-4 ─► V2-A2 acceptance ─► PV-11, PV-15" | Same as 130 | WRONG (minor), not changed | Next pass: draw PV-11 from XR-8 |
| 133 | `2026-12-pv4-spoken-output-design-note.md:45, 96, 105` (F13, section 6, Q2) | "V2:112 says every production phase" | V2:109 is "Every production phase also carries the shared gates"; V2:112 is the XR-9 bullet | WRONG (cite), FIXED | V2:109 (F13: V2:109-112) |
| 134 | pv4 F1-F8, F11, F12, F17 cites (V2:157-174, 405-421, 483, 490, 494, 584-585) | Cited V2 lines and content | Read at `3d7b8a74`: match | OK | none |
| 135 | pv4 F9, F10 (`ADR-0050.md:38-40, 41-43`) | Speech out section 3, interrupt section 4 | §3 at 39-40, §4 at 41-43 | OK | none |
| 136 | pv4 F18, section 4 (repo grep) | No TTS, sentence or barge code in `archeus/**/*.py`; prose matches at present.py:95, screens.py:275, grammar.py:14, passes.py:93 | Grep at `3d7b8a74`: same hits | OK | none |
| 137 | pv4:75 | No TTS entry in `pv20-threat-model.md` or ADR-0051 | Threat-model file absent at base; ADR-0051 has 0 "speech" hits | OK | none |
| 138 | pv4 section 7 Q2, U5 (index :182, :185) | LIC-G1 at :182, LIC-G4 at :185 | Read at `3d7b8a74` | OK | none |
| 139 | pv4 F14, F15, U1, U2 (A0b survey content) | Survey table and shortlist | Not re-read in full (survey 157 lines, not opened) | UNVERIFIED | Next pass |
| 140 | `2026-12-pv13-confinement-status-note.md:24-48` | Study DELIVERED 2026-10-07; AppContainer plus Job; ADR-0051 DECIDED, records PV-13 delivered; ADR-0053 DECIDED, MXC, prerequisite PV-13; `NATIVE_RUN_ENABLED = False` (mxc.py:24); mxc_pins UNSET; available() at mxc_boundary.py:82; V2:492 and :636 | Read at `bf266bb8`: each matches (study :3, :5-8; ADR-0051 :3, :110-114, :133-137, :142-144; ADR-0053 :3, :53, :489-492) | OK | none |
| 141 | pv13 status section 3A | "ADR-0051's 2026-10-07 note says no native run is authorised" | ADR-0051:141 is the "Amended 2026-11-01" note; no 2026-10-07 "no run" line checked | UNVERIFIED | Next pass |
| 142 | `2026-12-pv13-readiness-checklist-note.md:36` | `mxc.py:321` and `:344` raise MxcUnavailable | Raise lines are 322 and 345; 321 and 344 are the condition lines (`6076c5d7`) | WRONG (cite), FIXED | :322 and :345 |
| 143 | pv13 readiness PV13R-Q4 | 2026-10-07 launch "discarded for lacking an SID, study :267-276" | Evidence is study :276-282 (the discard sentence) | WRONG (cite), FIXED | :276-282 |
| 144 | pv13 readiness section 3 (mxc.py 298-313, mxc_boundary:82, isolation 983 and 2433, test gate 27-44 and 41-42, tests 141, 244, 722, mxc_pins UNSET) | Code state | Read at `6076c5d7`: match | OK | none |
| 145 | pv13 readiness section 1 and 3 ("SECURITY_CAPABILITIES appears only in study and pv20 design; no spike harness") | Repo search | `git grep` at `6076c5d7`: only the study and `pv20-execution-isolation-design.md` | OK | none |
| 146 | pv13 readiness section 1 (r64 READY; READY rule at r64:11; index :169, :170 for PV13-Q1, Q2) | Audit rule and index rows | r64:11 and r64:36 read; index rows 169 and 170 match | OK | none |
| 147 | pv13 readiness section 1 (ADR-0053 names MXC; 2026-12-02 ruling in amendment proposal :11) | Owner ruling and ADR | ADR-0053:3 matches; proposal :11 not opened at `6076c5d7` | OK (ADR); ruling text UNVERIFIED | Next pass |
| 148 | pv13 readiness, Q-R60-CODEX45 "not in any tracked file" | Repo search | `git grep` at `6076c5d7`: no hit | OK | none |
| 149 | `2026-12-pv16-desktop-shell-probe-note.md:31-40, 45, 51, 56` | pyproject:81 gui extra; gui_qt.py imports, tray at :197 and :294; no permission handler or hotkey code; CSP at auth.py:41-42 without wasm-unsafe-eval; ADR-0024:13-14 | Read at `174a73e3`: match; `git grep` for RegisterHotKey and permissionRequested in archeus and claude_sessions: no hit | OK | none |
| 150 | pv16:35, 36 (archeus/cli/gui.py:230-233; config.py:106-109; gui.py:756) | Import check and optional-import comments | Read at `174a73e3`: match | OK | none |
| 151 | pv16:23, 73, 96, 101-104 (V2:98-100, :125-128, :134, :180, :369, :373-374, :495; A0c survey :17, :46, :52-55, :90-95, :102-103, :119, :124, :126, :145) | Row text, research may run before P26, survey content | Read at `174a73e3`: match | OK | none |
| 152 | pv16:65-68 (register row 35, T1082:105, :149, :313; index :183) | Licence rows and owner item 97 | Read at `174a73e3`: match | OK | none |
| 153 | pv16:7 (r64 STALE-STATUS with BLOCKED-DECISION on LIC-G2) | Audit verdict | STALE-STATUS list includes PV-16 (r64 line 60); section 2 not opened | OK (list); section 2 UNVERIFIED | none |
| 154 | `2026-12-pv18-windows-tts-survey-note.md:7, 15, 17` (V2:294-313, :312-313, :121-123, :405, :682; rows 22, 23 at index-of-V2 :87-88 under :59; V2:497) | Section 3.2, output, XR-8 open, gate table, do-not-forget rows | Read at `d6c23553`: match | OK | none |
| 155 | pv18:23, 25, 38-40 (survey :9-24, :17-22, :85-87, :103-109, :111-119, :121-122, :19, :81) | Survey facts (UNKNOWN latency, CPU and RAM; XTTS "<200ms"; what blocks a choice; benchmark list; recommendation None) | Read at `d6c23553`: match | OK | none |
| 156 | pv18:27-31, 34 (register rows 24-26 at :71-73, row 34 at :81; index :182, :185; ADR-0050:39-40, :55-56, :65-66; omniroute.py:246; notify.py:12-13, :53; pv28 addendum :249-253; r64:41) | Register, index, ADR, code and audit cites | Read at `d6c23553`: match | OK | none |
| 157 | `2026-12-pv19-adr0049-observed-run-design-note.md:5, 7` ("P20 ... is scheduled (V2 line 66)"; "V2:66 is the P20 status row") | P20 scheduled status at V2:66 | V2:66 is row 1 of the findings table. The P20 sequencing rule is V2:56-57 (P20 does not start until P19.5 is finished); no "P20 scheduled" text in V2 at `131cf2b5` | WRONG (cite and wording), FIXED | V2:56-57, "starts only after P19.5 is finished" |
| 158 | pv19 section 2a code cites (sources.py 21-23, 64, 268, 461, 464; adapter 48, 173, 227; manager 261, 364-372, 476; entities 1189-1190; optins 1, 37; hook 75, 86, 90-98; fake_agent 21-26; resources 731; calls 66; test E10 205 and 210; test_claude_code_live 4, 21, 39, 50) | Code cites and content | Read at `131cf2b5`: match. `guarded()` at hook.py:324 matches | OK | none |
| 159 | pv19 section 2b (gate:1141-1146, 1150 (25 runs), 1389 (27 runs), 1404 (V3f 7/7), 1409 (V5c 4/4), 1453 (item 74)) | Gate records | Read at `131cf2b5`: match | OK | none |
| 160 | pv19 section 1 (gate:356 D15 quote; plan 1154-1161; ADR-0049 122-131 "must be observed, not assumed") | Quoted text | Read at `131cf2b5`: match | OK | none |
| 161 | pv19:44 (V2:489 "PV-19 run partly failing (O4, O5 open)") | PV-10 status text | Matches V2:489 at `131cf2b5` | OK | none |
| 162 | pv19:48, 49, 53 (index :44 V2-ADR21, :160 R61-09; ADR-0021:3 OPEN; no PV-19 name in tests/v1/integration) | Owner rows, ADR status, test search | Read at `131cf2b5`: match; `git grep` for PV-19 in tests/v1/integration: no hit | OK | none |
| 163 | pv19:43-44 (r64 :31, :33, :42, :80, :82) | Audit lines | Read at `131cf2b5`: match | OK | none |
| 164 | `2026-12-pv21-wake-word-design-note.md:19-21, 45, 46` (V2:424-426, :118-119, :291, :500; index:47; ADR-0050:37-38; pv1 plan :60, :202) | Row text, XR-10 push-to-talk, amendment needed, detector candidates | Read at `a17297dd`: match | OK | none |
| 165 | pv21:29-31 (repo grep, excluding docs: 3 hits in `tests/v1/unit/test_v2_seams_pin.py` at 46, 76, 80; no audio or ONNX dependency in pyproject) | No wake-word or audio code | `git grep` at `a17297dd`: exactly those 3 hits; pyproject has no onnx, audio or sound term | OK | none |
| 166 | pv21:33-35 (`entities.py:698-716` Message has no modality field; V2:77; index:40) | Message fields | Read at `a17297dd`: no "modality" in 698-716 | OK | none |
| 167 | pv21:39-41 (ADR-0050:30, 32, 33-38; reg:55, reg:63-65; a0a:113-115, :120-121; index :184, :232; pv2 note :85) | Owner clauses, register rows, survey lines | Read at `a17297dd`: match | OK | none |
| 168 | pv21 section 1 row text (V2:500 acceptance and rules) | Prerequisites and acceptance | Read at `a17297dd`: match in substance | OK | none |
| 169 | `2026-12-pv23-state-vocabulary-design-note.md:15` (conversation.py:718) | Callers check the terminal state at `commands.py:481` and `conversation.py:718` | At `aea88f21` the terminal check is conversation.py:716 (`if m.state in states.terminal('mission')`); 718 is a kind test | WRONG (cite), FIXED | conversation.py:716 |
| 170 | pv23:15 (commands.py:481; writer.py:218-246) | Terminal check and update path | commands.py:481 matches; writer.py:218-222 docstring says state moves go through `transition`; body only partly read | OK (partial) | none |
| 171 | pv23:13, 20-21 (states.py:52-366, :426-428, :78-79; entities.py:861) | Edge table, terminal(), initial CREATED, Mission state field | Read at `aea88f21`: match | OK | none |
| 172 | pv23 code cites spot-checked (attention 61-115; executions 46-48, 345-380, 733, 830; actions 120-127; manager 311, 664, 723, 958; writer 302-303; events 24; entities 1013, 1050-1053, 1210, 1375, 2041) | Named code at those lines | 25 cites read at `aea88f21`: match | OK | none |
| 173 | pv23 design note, remaining code cites (about 75) and claims in sections 3 onward | Behaviour claims | Not reached in this part | UNVERIFIED | Next pass |
| 174 | `2026-12-pv28-mission-cards-design-note.md:21-53` (entities 684, 711, 717-723, 859-860, 1042, 1065-1079, 1339, 1360, 1412; queries 53, 56, 464, 466-472, 486-495; events 37-38, 86-87; conversation 116, 175, 250, 527, 540; verification 560-566; evidence 29; planner 49, 66, 350; routes 144-146) | Cited lines and what they hold | Read at `d8f88e65`: match | OK | none |
| 175 | pv28 mission:24, :29-30, :38 (`generated.ts:1266-1276`; Mission.tsx 348, 355, 400, 413, 472-481; Now.tsx 317, 454-487, 638) | Client types and components | Cited lines read at `d8f88e65`: match. TaskRow body and CardRef body beyond the first line not read | OK (cites); body UNVERIFIED | Next pass |
| 176 | `2026-12-pv28-code-evidence-addendum.md:101, 142` (`LocalNode.git_is_ancestor` at local.py:1388-1389, staticmethod) | Cite and claim | Read at `d463035b`: 1388 `@staticmethod`, 1389 `def git_is_ancestor` | OK | none |
| 177 | pv28 code-evidence:87, 123 (executions 270-272 seed check; 286-289 seed compare when `process_seq >= 1`) | Seed refusal on resume | Read at `d463035b`: 270-272 and 287-289 match | OK | none |
| 178 | pv28 code-evidence:77, 217 (validate.py order 79-93, serialise 137, problems 178-252; entities 218-221 unknown keys refused) | Validators and entity load | Read at `d463035b`: match | OK | none |
| 179 | pv28 code-evidence:131 (no code reads `Task.base_revision` at dispatch) | Negative claim | Not searched in this part | UNVERIFIED | Next pass (git grep base_revision) |
| 180 | pv28 code-evidence, remaining claims and cites | Behaviour and cites | About 6 cites spot-checked (rows 176-178) | UNVERIFIED | Next pass |
| 181 | `2026-12-pv24-claim-lock-board-design-note.md:126` (ready_tasks releases on done dependencies, work.py:312-313) | Release rule | `archeus/core/application/work.py:306-313` at `a4475671`: ready when `depends_on` is within the DONE set | OK | none. Note: the file is `archeus/core/application/work.py`, not `planning/`. Cite text unchanged |
| 182 | pv24:126 (`_respond` executions.py:705-708 ENDED_REJECTED to `failure_class` human) | Failure class mapping | `archeus/core/application/executions.py:705-708` at `a4475671`: match | OK | none |
| 183 | pv24:126 (`unrecoverable` guards.py:263-271; `task_failed_retryable` outside NOT_RETRYABLE) | Guard rules | `guards.py:263-271` and `:231` match; NOT_RETRYABLE at :23 | OK | none |
| 184 | `2026-12-pv1-benchmark-gate-plan.md:4, 62, 78, 79` (V2:101-107, :107 "approval of this plan is not a go-ahead", :78 Parakeet rule, pyproject:14) | Production gate, Parakeet rule, Python floor | Read at `efd8a81a`: match | OK | none |
| 185 | pv1 sections 1 and 2 (V2:111-112, :118-119, :150, :245, :249, :254-257, :262-285, :287-292, :480-481) | Report outputs, decisions fed, A1 target, PV-2 blocked-decision, candidate list | Read at `efd8a81a`: match | OK | none |
| 186 | pv1 sections 3 and 4 repo claims (no audio file tracked; tools/probe_hotkey.py docstring lines 1-3 "stdlib only, no audio, no network"; tests/v1/unit/test_memory_eval.py and its cases file exist; no tracked benchmark, WER or eval file under tools, archeus, tests, docs) | Repo search | `git ls-tree` and `git grep` at `efd8a81a`: match (grep hits are architecture docs and ADR prose only) | OK | none |
| 187 | pv1 licence and vendor figures (REG rows, PRIM, A0a and EXT cites, T1082) | Licence statuses and vendor numbers | Not re-read in this part | UNVERIFIED | Next pass |

### Fixes applied in place (part 6, 7 items, 10 edits)

1. `2026-12-pv4-spoken-output-design-note.md` F2 row (line 34): "PV-11 (interrupting a streamed reply) and PV-15 (spoken Attention items) are parked behind PV-4" to "PV-15 (spoken Attention items) is parked behind PV-4; PV-11 (interrupting a streamed reply) depends on XR-8 and cross-refs PV-4" (row 130).
2. `2026-12-pv4-spoken-output-design-note.md` line 9: "gates PV-11 (`:490`) and PV-15 (`:494`)" to "gates PV-15 (`:494`); PV-11 (`:490`) depends on XR-8 and cross-refs PV-4" (row 131).
3. `2026-12-pv4-spoken-output-design-note.md` F13 row, section 6 row and section 7 Q2: "V2:112 says every production phase" to "V2:109 ... Every production phase also carries the shared gates" (3 edits, row 133).
4. `2026-12-pv13-readiness-checklist-note.md` PV13R-Q4: "study `:267-276`" to "study `:276-282`" (row 143).
5. `2026-12-pv13-readiness-checklist-note.md` section 3: "`archeus/node/mxc.py:321` and `:344`" to "`:322` and `:345`" (row 142).
6. `2026-12-pv19-adr0049-observed-run-design-note.md` lines 5 and 7: "P20 ... is scheduled (V2 line 66)" and "V2:66 is the P20 status row" to the P20 sequencing rule at V2:56-57 (2 edits, row 157).
7. `2026-12-pv23-state-vocabulary-design-note.md` line 15: "conversation.py:718" to "conversation.py:716" (row 169).

(Limit was 12 items; 7 used.)

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq952 (V2 audit r69 part 6)")

- Q1. PV-11 prerequisite (V2:490, "Interrupting a streamed text reply"). V2 names XR-8 only; the PV-4 note treats PV-11 as behind PV-4. Recommendation: keep V2:490 as XR-8 only, and keep PV-4 as a cross-reference (the fix in rows 130 and 131).
- Q2. P20 gate. V2:56-57 says P20 does not start until P19.5 is explicitly finished; the r64 audit and the PV-19 note use "P20 scheduled". Recommendation: the owner states whether P19.5 is finished, so the PV-19 status can be written from that fact (row 157).

### Documents and claims checked in part 6

12 documents (pv1, pv4, pv13 status, pv13 readiness, pv16, pv18, pv19, pv21, pv23 design note, pv28 mission-cards, pv28 code-evidence (part), pv24 line 126), 58 rows (130-187). Rows marked OK are claims checked against the code or document at the note's base; the others are listed as UNVERIFIED.

UNVERIFIED after part 6: pv4 A0b survey content (F14, F15, U1, U2; row 139); pv13 status "2026-10-07 no native run" wording (row 141); pv13 readiness ruling text in the amendment proposal (row 147); pv16 r64 section 2 (row 153); pv23 design note remaining ~75 code cites and claims beyond section 2 (rows 173); pv28 mission TaskRow and CardRef bodies (row 175); pv28 code-evidence remaining claims and the `Task.base_revision` negative claim (rows 179-180); the pv1 claims that rest on A0a, EXT, REG and PRIM cites (not reopened); the pv18 survey sources S1 to S24; the pv21 licence rows beyond reg:55 and reg:63-65. The 133 ambiguous bare cites (part 5, row 127) are unchanged.

### Checks run

- Worktree `pv20-fyq952` at `1c37917e`. File claims: `git status` and `git diff --name-only 1c37917e...HEAD` of pv20-fyq945 to fyq951: none touch the six edited files (fyq947 touches `conversation.py` and `slash.py` code, not the pv23 note).
- Per-document base reads with `git show <base>:<file>` (list above). Grep checks: pv19 PV-19 in tests (none), pv21 wake-word terms outside docs (3 hits), pv13 SECURITY_CAPABILITIES (2 docs), pv18 TTS terms (1 comment).
- Load gate and tests: see the TIME-RECORD and the triage file.

### Not done

- No code change. No neighbour sweep. Docs only; no re-base of any document (owner rule, part 5 Q3).

## Part 7 (fyq959)

Base for this part: staging `4f054df7` (worktree `pv20-fyq959`). Declared bases, used as the rule says: pv23 design note at `aea88f21`, pv28 mission-cards note at `d8f88e65`, pv28 code-evidence addendum at `d463035b`. The ADR-0053 amendment proposal declares no base, so it is checked at `4f054df7`. The brief named `docs/research/2026-12-v2-adr-amendment-proposals.md`; that file does not exist. The pv13 readiness ruling text is in `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, and that file is what this part checked.

Method: the state edge table (`archeus/core/domain/states.py`) was parsed by script at `aea88f21` and every in and out edge list of design note sections 2a to 2f compared with it. Other cites were printed with `git show <base>:<file> | sed -n`. Negative claims were checked with `git grep` at the base (quoted in the rows).

| # | Document:line | Claim | Evidence | Verdict | Proposed fix / action |
|---|---|---|---|---|---|
| 188 | `2026-12-pv23-state-vocabulary-design-note.md:13` | No Core state carries an A2A name; a search of `archeus/` and `tests/` for input-required, INPUT_REQUIRED, AUTH_REQUIRED and a2a finds nothing | `git grep -n -i -E "input.required\|auth.required\|a2a" aea88f21 -- archeus tests`: no hit in `archeus/`; one hit, `tests/v1/unit/test_v2_seams_pin.py:158` (a docstring "the task states V2 maps to A2A names"). No Core state name is affected | WRONG (literal), FIXED | "finds no such state name; the one a2a hit in tests/ is a docstring at test_v2_seams_pin.py:158" |
| 189 | pv23 sections 2a to 2f, about 61 state rows | In and out edge lines, initial and terminal lines | Script on `states.py` at `aea88f21`: every in and out list matches (mission 17 states, task 12, execution 15, verification 6, approval 6, plan 5) | OK | none |
| 190 | pv23 sections 2a to 2f, state fields | `entities.py` 861, 986, 1088, 1210, 1379, 2041 | Each line holds `state: str = None` at `aea88f21` | OK | none |
| 191 | pv23 sections 2a to 2e, derived rows | `entities.py:1375`, `:2016`, `:2017`; `attention.py:64`, `:71-80`, `:85-96` | `holds_mission`; Approval `mission_id`, `task_id`, `execution_id` in `_FROZEN`; `PENDING` read; AWAITING_HUMAN and ERROR loop; planning item 85-88; no_resource 89-96 | OK | none |
| 192 | pv23 section 3, about 45 `stop_reason` set-at cites | `manager.py` 246 to 1240, `executions.py` 285, 345-380, 733, 793, 830, 857, 870, 1008 | Each read at `aea88f21`: the line holds the stated reason or the named call | OK | none |
| 193 | pv23 section 3, `entities.py:1013-1026` (STOP_REASONS, 15 values) | Tuple holds 15 values | user, estop, ceiling, limit, breaker, pause_timeout, cancel, binding, disarmed, workspace, pressure, handoff_user, path_too_long, spawn, policy_missing | OK | none |
| 194 | pv23 section 3, breaker "no literal setter" | No stop reason set to breaker | `git grep -n "'breaker'" aea88f21 -- archeus`: only `executions.py:46` (UNCHARGED), `resources.py:546, 598, 614` (reads), `executions.py:227` (payload `'breaker': 'open'`). No `stop_reason='breaker'` | OK | none |
| 195 | pv23 section 3, four routes into ENDED_KILLED | `states.py` 193, 194, 195, 200 | Edges match. `discarded` fires inside `refuse()` (`executions.py:365`, `refuse` at 345) | OK | none |
| 196 | pv23 section 3, `reconciled_kill` "may carry no stop reason" (`executions.py:680-689`) | `lost()` fires with exit_reason, charged and token hashes, no stop_reason | Lines 680-691 at `aea88f21` | OK | none |
| 197 | pv23 section 4 gaps, `states.py:92, 103, 115, 143, 288, 300` | Mission reject, FAILED edges, approval reject to BLOCKED, UNAUTHENTICATED | Lines hold `reject`, `replan`, `cancel`, `rejected`, `auth_failed`, `relogin` as stated | OK | none |
| 198 | pv23 sections 1, 5, 6: `states.py:3-8, 10-14, 52-366, 426-428`; `entities.py:154-162, 970, 989-990, 1050-1053, 1160, 1188, 1346-1347`; `writer.py:103-107, 266-269, 302-303, 317-320`; `actions.py:120-127`; `events.py:24`; `commands.py:481`; `conversation.py:716` | Code cites | Read at `aea88f21`: all match | OK | none |
| 199 | pv23 section 1 and gap table: `Writer.update()` "does not read the state" (`writer.py:218-246`) | Body reads the row with `self.get`, refuses state fields in `fields`, never compares state | `writer.py` 218-246 | OK | none |
| 200 | pv23 section 5 and 7 doc cites: ADR-0050 `:1, :24-29, :112-113`; research `:44-45, :65, :75`; V2 `:502, :507`; `test_state_tables.py:1-5`; `state-machines.md` | Quoted text and cross references | Read at `aea88f21`: match. AUTH_REQUIRED is in research F10 (`:44`) and absent from change 7 (`:65`) | OK | none |
| 201 | pv23 section 3 "Decision 5 adds `resource`" (cites pv27 draft `:51`) | Text of the cited line | Line 51 holds "New stop reason `resource`, in `STOP_REASONS` and `UNCHARGED`". Decision number not checked | OK (line); Decision label UNVERIFIED | none |
| 202 | pv23 sections 5, 8, 9, 10 | Design recommendations and test names | Proposals, not code claims. Not verified | UNVERIFIED (not a code claim) | none |
| 203 | `2026-12-pv28-mission-cards-design-note.md:29` | `TaskRow` (`Mission.tsx:472-481`) shows state badge, key, title, kind, "after" hint from `depends_on`, merge state; not objective, output, boundaries, touches, acceptance | Read at `d8f88e65`: match | OK | none |
| 204 | pv28 mission `:38` | `CardRef` "turns a card into a link to the live object, labelled by type" (`Now.tsx:454-487`) | At `d8f88e65` `CardRef` spans 454-489. Challenge, clarification, approval, estop, stop, route_explanation and change cards return inline action panels (456-482). Only the generic return (484-487) is a link | WRONG (incomplete; range end), FIXED | Added the inline cards `:456-482`; range `454-489` |
| 205 | pv28 mission `:38` | Label at `:484-485`, `LiveMission` at `Now.tsx:638`, refs never copies at `:317` | Lines 484-485 (`card-type`, `LiveMission`), 638 (`function LiveMission`), 317 ("never a copy") at `d8f88e65` | OK | none |
| 206 | pv28 mission `:62` | `PlanEditor` at `Mission.tsx:355` | Line 355 is `function PlanEditor` at `d8f88e65` | OK | none |
| 207 | pv28 mission `:147` | A grep of `clients/app/test` and `clients/app/src` for TaskRow, data-task, PlanEditor, MissionPlan found none | `git grep -n -E "TaskRow\|data-task\|PlanEditor\|MissionPlan" d8f88e65 -- clients/app/test clients/app/src`: 16 hits, all in `clients/app/src` (`Mission.tsx`, `api/generated.ts`). None in `clients/app/test` | WRONG (for src), FIXED | Reworded: none in test; names occur only in src, 16 lines |
| 208 | pv28 mission `:147` | "the 112 test files" | Not counted | UNVERIFIED | none |
| 209 | `2026-12-pv28-code-evidence-addendum.md:131` (negative claim: no code reads `Task.base_revision`) | `Task` has no `base_revision` field | `git show d463035b:archeus/core/domain/entities.py \| sed -n '1040,1082p' \| grep -c base_revision` gives 0. `git grep -n base_revision d463035b -- archeus` gives 12 lines, all Verification (`entities.py:1347, :1360`), verification, replay and worker code. No reader of a Task base | OK | none |
| 210 | pv28 code-evidence `:119-131` (spawn side) | `executions.py:286-289` (seed compare only when `process_seq >= 1`, stop_reason binding); `manager.py:551-552, 554-564, 566-584, 580, 582`; `work.py:343-345` | Read at `d463035b`: match | OK | none |
| 211 | pv28 code-evidence `:112-118`, `:115-117` | `work.py:48` `_TASK_CONTRACT`; `entities.py:1050` `key` in `_FROZEN`; `validate.problems` 178-252, `order` 79-93, `_TASK_SKIP` 256 | File is `archeus/core/planning/validate.py` (named in the note's line 63 as `validate.py`). Lines match. No unknown-key rule: "unknown" in 178-252 is only kind, action class, capability, model tier, effort | OK | none |
| 212 | pv28 code-evidence `:180` and remaining claims | Behaviour and cites beyond those above | Not checked in this part | UNVERIFIED | next pass |
| 213 | `2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11` | Ruling text | Equal to `owner-answers-r52.md:413` ("PV-13/PV-20 Windows boundary: native AppContainer with a named-pipe broker (no admin step, no loopback exemption). Build and design follow this until the owner says otherwise."). No A- id | OK | none |
| 214 | same file `:17` | Ruling "does not mention MXC, ADR-0053, or 'Sì, adotta MXC' (ADR-0053 line 3)" | Ruling line has no MXC; `ADR-0053.md` line 3 holds "Sì, adotta MXC" | OK | none |
| 215 | same file `:19` | "ADR-0053 line 101 only forbids a *silent* loopback exemption" | Line 101: host-loopback denied; a broker transport exception must be explicit, narrow and tested | OK | none |
| 216 | same file `:21` | Seam audit "last committed 2026-12-03 11:43 +0100" recommends accepting the loopback listener "(line 91)" | Commit `7ede114c` is dated 2026-12-03 11:40 +0100. At `7ede114c` the recommendation is at line 87. At this base line 91 is row U2 (routes.py). The audit now marks the recommendation withdrawn (line 105; row S20 at line 65) | WRONG (cite, date, present tense), FIXED | "(commit `7ede114c`, 2026-12-03 11:40 +0100) recommended ... (line 87 at `7ede114c`). The audit now marks that recommendation withdrawn (line 105)." |
| 217 | same file `:30` | ADR-0053 lines 53-56: AppContainer "neither proven nor disproven" | Lines 53-56 match | OK | none |
| 218 | same file `:39` | pv13 study section 5 (line 238) recommends AppContainer wrapped in a Job; "no text on named pipes or loopback" | Line 238 is `## 5. Recommendation`; `grep -n -i "pipe\|loopback"` on the study gives nothing | OK | none |
| 219 | same file `:40` | "No file in docs/research covers the named-pipe or no-loopback reasoning ... not written down anywhere in the tree" | `docs/architecture/decisions/ADR-0054.md` (DECIDED, accepted by the 2026-12-02 ruling) gives the reasoning: no admin step, no loopback exemption (no local TCP port reachable from an execution), named-pipe broker. `docs/research/2026-12-adr0054-native-probe-rules.md` cites that basis at lines 55 and 159 | WRONG (overstated), FIXED | Names ADR-0054.md as the reasoning source and the probe-rules note as the citing file |
| 220 | same file `:60` | Code state: "no native AppContainer code at all, only MXC scaffolding"; "a loopback listener, built behind fakes" | Not checked in this part | UNVERIFIED | next pass |
| 221 | V2 doc contradictions (`ARCHEUS_V2_ASSISTANT_LAYER.md` rows 69, 485-499, 517, 547, 636) and the amendment | Boundary wording | No V2 row names a loopback or pipe. PV-13 (`:492`, delivered 2026-10-07) and PV-20 (`:499`, not admitted to production dispatch) agree with the amendment. No contradiction found | OK | none |

### Fixes applied in place (part 7, 5 items, 5 edits)

1. `2026-12-pv23-state-vocabulary-design-note.md` line 13 (row 188): "finds nothing." to "finds no such state name; the one `a2a` hit in `tests/` is a docstring at `tests/v1/unit/test_v2_seams_pin.py:158`."
2. `2026-12-pv28-mission-cards-design-note.md` line 38 (row 204): "`CardRef` (`...Now.tsx:454-487`) turns a card into a link to the live object" to "`...Now.tsx:454-489`) turns a generic card into a link ... Challenge, clarification, approval, estop, stop, route_explanation and change cards render inline action panels instead (`:456-482`)."
3. `2026-12-pv28-mission-cards-design-note.md` line 147 (row 207): "A grep of `clients/app/test` and `clients/app/src` ... found none." to "A grep of `clients/app/test` for those names found none; the names occur only in `clients/app/src` (`Mission.tsx`, `generated.ts`), 16 lines at `d8f88e65`."
4. `2026-12-adr-0053-native-appcontainer-amendment-proposal.md` line 21 (row 216): "(last committed 2026-12-03 11:43 +0100) recommends accepting the loopback listener (line 91)" to "(commit `7ede114c`, 2026-12-03 11:40 +0100) recommended accepting the loopback listener (line 87 at `7ede114c`). The audit now marks that recommendation withdrawn (line 105)."
5. Same file line 40 (row 219): "No file in `docs/research` covers ... not written down anywhere in the tree." to a pointer to `docs/architecture/decisions/ADR-0054.md` (the reasoning) and `docs/research/2026-12-adr0054-native-probe-rules.md` (lines 55 and 159 cite the basis).

Not changed: the Part 7 rows 202, 208, 212, 220 (UNVERIFIED), and row 201 (Decision label).

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq959 (V2 audit r69 part 7)")

- Q1. The seam audit (`ea7ea5b6`) marks the loopback-listener recommendation of `7ede114c` withdrawn (line 105), in line with the 2026-12-02 ruling and ADR-0054. Recommendation: keep it withdrawn; the amendment proposal now says so (row 216).
- Q2. PV-28 mission cards: challenge, clarification, approval, estop, stop, route_explanation and change cards render inline actions, not links (`Now.tsx:456-482`). Recommendation: keep them inline on the mission card and show the live-object link beside them, so every card has one way to its object.

### Documents and claims checked in part 7

About 200 cites and claims: 61 state-table rows by script (all in and out edges), about 140 code cites read, about 45 stop-reason set sites, 6 negative checks (`git grep` for A2A names, breaker setter, Task `base_revision`, client names, pipe and loopback in research and the V2 doc). Owner ids: the ruling at `owner-answers-r52.md:413` (matches). No owner id in the pv23, pv28 or code-evidence notes.

UNVERIFIED after part 7: pv23 sections 5, 8, 9, 10 (design, not code); pv28 mission "112 test files" (row 208); pv28 code-evidence `:180` and the remaining claims (row 212); amendment `:60` code state (row 220).

### Checks run

- Worktree `pv20-fyq959` at `4f054df7`. File claims: `git status` and `git diff --name-only 4f054df7...HEAD` of pv20-fyq947, 954, 955, 956, 957, 958: none touches the three edited files (fyq956 touches `docs/architecture/p22-feature-port-inventory.md`).
- Load gate before the test run: CPU samples 12, 29, 28, 39, 25 (median 28 %), free RAM 5.5 GB.
- Test run: see triage-fyq959 (scratch log).

### Not done

- No code change. No neighbour sweep. No re-base of any document. The brief's amendment file name is wrong (see top of this part).

## Part 8 (fyq964)

Base for this part: staging `f7f109f3` (worktree `pv20-fyq964`). Each document that declares a base is checked at that base with `git show <base>:<file>` or `git grep <pattern> <base> -- <path>`; a document with no declared base is checked at `f7f109f3`. Doc-to-doc cites are checked against the cited file at the citing note's base. Owner-answer ids: `owner-answers-r52.md:413` (outside the repo, read at `D:\Archeus\.collab\runs`). Cite-checker run: `C:\windows\TEMP\claude\5e57ddcea4c1c25c\6c343f6d-e3cb-4b8a-b479-f055457484bc\scratchpad\fyq964\cites.py <doc> <base> <max>`.

### Step 1: leftovers from part 7

| document:line | claim | evidence (command at base) | verdict | fix |
|---|---|---|---|---|
| `2026-12-pv28-mission-cards-design-note.md:147` (base `d8f88e65`) | "Not a full read of the 112 test files." | `git ls-tree -r --name-only d8f88e65 -- clients/app/test \| wc -l` = 113 (110 named `*.test.*`, 3 fixtures and harness files). No command gives 112 | WRONG, FIXED | "112 test files" to "113 files in `clients/app/test`" |
| same, :147 | "16 lines" of `TaskRow`, `data-task`, `PlanEditor`, `MissionPlan` in `clients/app/src` | `git grep -n -E 'TaskRow\|data-task\|PlanEditor\|MissionPlan' d8f88e65 -- clients/app/src \| wc -l` = 16 | OK | none |
| same, :147 | no hit in `clients/app/test` | same grep on `clients/app/test` = 0 | OK | none |
| `2026-12-pv28-code-evidence-addendum.md:131` (base `d463035b`) | no spawn or dispatch code reads `Task.base_revision` | `git grep base_revision d463035b -- archeus`: 12 hits, all on `Verification` or `Execution` (`entities.py:1347, 1360`, `worker.py:247-561`, `replay.py:188`, `verification.py:189-220`); `Task` has no such field (part 7 row 209) | OK | none |
| same, :111-117 | a spec key outside `_TASK_CONTRACT` is dropped; `key` is frozen; `validate.problems` has no unknown-key rule; `order` reads only `depends_on` and `key`; `id` is in `_TASK_SKIP` | `work.py:48`, `work.py:176-178`, `entities.py:1050`, `validate.py:79-93` (`order`), `validate.py:178` (`problems`), `validate.py:256` (`_TASK_SKIP`) at `d463035b` | OK | none |
| same, :120-130 | spawn reads the seed only on resume; first spawn takes base from `seed_base` or the mission branch; worktree mode uses mission branch or `HEAD` | Part 7 rows checked `executions.py:286-289`, `manager.py:551-584`; not re-read here | OK (part 7) | none |
| same, :134-139 (C4) | `check_dispatch` writes an approval and blocks the mission before returning | `work.py:341-345` at `d463035b`; `authorization.py:540` `def check_dispatch`; `authorization.py:596-600` `request(...)` and `missions._fire(... 'block' ...)`; `work.py:343-345` return on non-covered | OK | none |
| same, :141-143 | `dispatch_task` at `work.py:324`; `Work` holds no node (`work.py:110-111`); `git_is_ancestor` is a staticmethod at `local.py:1388-1389` | `work.py:324`, `work.py:106` (`class Work`), `work.py:110-111`, `local.py:1388-1389` at `d463035b` | OK | none |
| same, :101 | `class LocalNode` at 792 | `local.py` `class LocalNode:` at 792 | OK | none |
| same, :124-125 | `binding` is in `UNCHARGED` (`executions.py:46-48`) | `archeus/core/application/executions.py:46-48` at `d463035b` | OK | none |
| same, :145-148 and :169-170 (C2) | `evidence.commands` picks the repo at `root`, else the only repository (`evidence.py:36-39`) | `archeus/core/verification/evidence.py:29-50` at `d463035b` | OK | none |
| same, :152 | generic unknown-key guard in `Entity.from_dict` (`entities.py:218-221`) | `entities.py:218-221` at `d463035b` | OK | none |
| same, :150 | `Task.from_dict` maps a legacy text `failure_class` to `'human'` (`entities.py:1110-1117`) | same lines at `d463035b` | OK | none |
| same, :155-156 | `_HUMAN = 'generic_human'` at `worker.py:47`; `reviewer.py:93` acceptance loop | `worker.py:47`; `reviewer.py:93` `for c in t.acceptance:` at `d463035b` | OK | none |
| same, :180-270 (section 6 and 7) | recommended options (A/B/C, "Recommended") | Design recommendations, not code claims. The code facts they rest on are the rows above | UNVERIFIED (design) | none |
| `2026-12-adr-0053-native-appcontainer-amendment-proposal.md:58` (declared base `c4a51aee`) | "170 test files mention `mxc`" | `git grep -l 'mxc' c4a51aee -- tests \| wc -l` = 170 (case-insensitive 181) | OK | none |
| same, :58 | "20 test files import `broker_listener`, `NativeTransport` or `loopback_broker`" | `git grep -l -E 'broker_listener\|NativeTransport\|loopback_broker' c4a51aee -- tests \| wc -l` = 20 | OK | none |
| same, :60 (declared base) | "no native AppContainer code at all, only MXC scaffolding with no native run" | at `c4a51aee`, `git ls-tree -r --name-only c4a51aee -- archeus \| grep -i appcontainer` is empty | OK at its base | none (see owner question Q1) |
| same, :60 (at `f7f109f3`) | same sentence | `archeus/node/win32_appcontainer.py`, `archeus/node/appcontainer_launch.py` (`AppContainerLauncher`), `archeus/node/appcontainer_spec.py` and `tests/v1/unit/test_appcontainer_launch.py` exist at `f7f109f3`. Native run still off (`mxc.py:24` `NATIVE_RUN_ENABLED = False`; `isolation.py:2221-2222` `available()` returns False) | OK at base, STALE at HEAD | owner question Q1 |
| same, :60 | "a loopback listener, built behind fakes" | `broker_listener.py:33` `HOST = '127.0.0.1'`, `:40-44` `bind_loopback`, `:252-253` loopback check, `broker.py:17-20` and `:292-297` `NativeTransport` refuses, all at `c4a51aee` | OK (listener and refusal); "behind fakes" UNVERIFIED (not read) | none |

Note: part 7 (`fyq959`) checked this proposal at `4f054df7`. The header declares base `c4a51aee`, so that check was at the wrong base. Part 8 rechecked at `c4a51aee`, which gives the same result for rows :58 and :60.

### Step 2: V2 notes not checked by any audit part

Mentions of each file name in this audit before part 8 (`grep -c`): 0 for pv14, pv2, pv20-probe-p6-plan, pv24-pv26-placement, pv5, pv8. 1 for pv13-confinement, pv15, pv17 (only in a table row). The other pv notes and ADR drafts have 2 or more mentions, and parts 2 to 7 checked their cites.

| document:line | claim | evidence (command at base) | verdict | fix |
|---|---|---|---|---|
| `2026-12-pv14-telemetry-off-verification-design-note.md:42` (base `2df78c0d`) | "The repo never defines telemetry." | `git grep -i -c telemetry 2df78c0d -- archeus tools clients tests` = 50 hits; `archeus/node/mxc.py:171` `'telemetry': {'enabled': False}`, `:264-266` raises "unsafe UI or telemetry" | WRONG (overstated), FIXED | to "The repo has no telemetry gate; its only telemetry text is the MXC policy switch (`archeus/node/mxc.py:171`, checked at `:264-266`)." |
| same, :111 | repo does not record `HF_HUB_OFFLINE` or `HF_HUB_DISABLE_TELEMETRY` | `git grep HF_HUB 2df78c0d -- archeus tools` = none | OK | none |
| same, :118 | register "rows say 'not read' and 'ISC License'" for the runtime | `2026-12-v2-licence-register.md:52` row 10 onnxruntime-web: "not read". "ISC" is at :56, row 14, the `ricky0123/vad` package, not the runtime | WRONG (part), FIXED | "its row 10 says "not read"; "ISC License" is row 14, the VAD package, not the runtime" |
| same, :253 | "(PV2R-Q2)" at `owner-decisions-index.md:376` | PV2R-Q2 row is at :372 (`grep -n '^\| PV2R-Q2'`); :376 is PV21R-Q1 | WRONG, FIXED | `:376` to `:372` |
| same, :254 | "(PV7-Q10)" at `owner-decisions-index.md:312` | PV7-Q10 row is at :308; :312 is blank | WRONG, FIXED | `:312` to `:308` |
| same, :255 | "(C10)" at `owner-decisions-index.md:500` | index is 497 lines; C10 is at :473 | WRONG, FIXED | `:500` to `:473` |
| same, :19, :114, :251 | owner index `:42` is V2-XR9 | index :42 `V2-XR9` row | OK | none |
| same, :12 and :493 | PV-14 row quoted from `ARCHEUS_V2_ASSISTANT_LAYER.md` | row 493 at `2df78c0d` matches the quote | OK | none |
| same, :290 | `broker.py:214` `check_destination` does not see speech or browser traffic | `broker.py:214` is `check_destination` | OK (cite); the reading is design | none |
| same, cites `mxc.py:168-171`, `:243-244`, `local.py:374` | network deny, telemetry false, unsafe network policy | read at `2df78c0d` | OK | none |
| `2026-12-pv2-voice-capture-vad-stt-design-note.md:31` (base `f2c0ab08`) | `Message` at `entities.py:698` | `class Message(Entity):` at 698 | OK | none |
| same, :33 | no `modality` field in `archeus/` or `claude_sessions/` | `git grep -i -c modality f2c0ab08 -- archeus claude_sessions` = 0 | OK | none |
| same, :29 | "whisper" in prose only, `stage.js:1756`, `test_stage.py:1188` | `stage.js:1756` is a comment ("Real drag, not a whisper"); `test_stage.py:1188` is an assert message. `stage.js:2636` not read | OK (1756, 1188) | none |
| same, :35 | CSP `script-src 'self'`, no `'wasm-unsafe-eval'` (`auth.py:41-42`) | `archeus/api/auth.py:41-42` at `f2c0ab08`; `git grep -c wasm-unsafe-eval f2c0ab08 -- archeus` = 0 | OK | none |
| `2026-12-pv20-probe-p6-plan.md:11` (base `99ff336b`) | harness builds `ANTHROPIC_BASE_URL` and a broker token (`harnesses/base.py:127-142`) | `base.py:128` `class BrokerLaunch`, `:138-139` token check, `:142` `ANTHROPIC_BASE_URL` | OK | none |
| same, :11 | named pipe between bridge and broker (`broker.py:4-6`) | `broker.py:4-6` docstring at `99ff336b` | OK | none |
| same, :11 | owner ruling quote at `owner-answers-r52.md:413` | `D:\Archeus\.collab\runs\owner-answers-r52.md:413` matches the quote (outside the repo) | OK | none |
| same, :17 | `NativeTransport` refuses `create` and `launch_bridge` with the quoted messages; `cancel` no-op (`broker.py:292-300`) | `broker.py:296-306` at `99ff336b` | OK | none |
| same, :18 | MXC loopback on `127.0.0.1` (`broker_listener.py:33`; `broker.py:17-20`) | read at `99ff336b` | OK | none |
| same, :19 | `check_destination` at `broker.py:214-220` | read at `99ff336b` | OK | none |
| same, :20 | `PRODUCTION_DISPATCH_ENABLED` at `isolation.py:56`; `available()` at `isolation.py:2221-2222`; `NATIVE_RUN_ENABLED` at `mxc.py:24` | read at `99ff336b` | OK | none |
| same, :22 | native-side tests are fake-backed (`tests/v1/unit/test_pv20_native_*.py`) | 6 files match the glob at `99ff336b`. "fake-backed" and "no test runs a real pipe" not read | OK (files); claim UNVERIFIED | none |
| `2026-12-pv24-pv26-placement-note.md:18` (base `50425073`) | no claim or lease on Core tasks; `Task` at `entities.py:1040` | `class Task(Entity):` at 1040; `git grep -n -i 'claimed_by\|claimed_at\|\blease\b' 50425073 -- archeus` shows only `canonical.py:697` text and `mxc_native.py` leases, none on tasks | OK | none |
| same, :18 | `depends_on` at `:1060` | `entities.py:1060` `depends_on: tuple = ()` | OK | none |
| same, :19 | `ready_tasks` at `work.py:306-313` | `work.py` `def ready_tasks` at 306 | OK | none |
| same, :63 | `Task` has no base field (`entities.py:1040-1088`); `Verification.base_revision` `:1360`; `Execution.seed_revision` `:1197`; dispatch `work.py:324` | 1360 `base_revision: str = None` (in `class Verification` at 1339); 1197 `seed_revision: str = None` (in `class Execution` at 1121); 324 `def dispatch_task` | OK | none |
| `2026-12-pv5-tray-hotkey-design-note.md:44` (pv16 note cite) | `RegisterHotKey` not in `claude_sessions/gui_qt.py` or `archeus/` | `git grep -l RegisterHotKey f16e48fd -- archeus claude_sessions tools clients/app/src` = `tools/probe_hotkey.py` only | OK | none |
| same, :39 | V2 spec: tray reads only the status mark via `GET /v1/status` (`ARCHEUS_V2_ASSISTANT_LAYER.md:180`); route at `routes.py:1197` | `:180` matches; `routes.py:1197` `Route('GET', '/v1/status', status, 'observe', ...)` at `f16e48fd` | OK | none |
| same, :119-120 | cites into `2026-12-pv4-spoken-output-design-note.md:16, :18` | that note is not in the tree at `f16e48fd`, so the cite cannot be checked at the citing base | UNVERIFIED (file absent at base) | owner question Q2 |
| `2026-12-pv8-skill-trust-design-note.md:33` (base `39e9139b`) | `agents.py:301-314`: lint findings "never stop the write" | `agents.py:301` returns lint findings; `:314` "never stop the write" | OK | none |
| same, :37 | `skillscan` called only at `skills.py:532-588`, inside `install_from_git` (`:493`); `install_skill` `:408`, `install_personal` `:623`, `install_project` `:679`, `save_to_library` `:694` have no scanner call | `grep -n skillscan` at `39e9139b` gives 532-588 only; defs at those lines | OK | none |
| same, :41 | CI `plugin` job lines 244-260; no skill scan in CI | `.github/workflows/ci.yml:244` `plugin:`; `:255-258` plugin validate and `gen_plugin --check`; no `skillscan` in `ci.yml` | OK | none |
| same, :62 | no review metadata (`last-reviewed`, `reviewed_sha`) | `git grep -c -i 'last-reviewed\|last_reviewed\|reviewed_sha' 39e9139b -- claude_sessions` = 0 | OK | none |
| same, :62 | `allowed-tools` at `skills.py:52, 141, 856` | `:52` comment, `:141` order list, `:856` meta | OK | none |
| same, :57 | `sources.py:376-384` marks MCP server `mcp_changed` / `mcp_not_pinned` | `sources.py:384` `reason='mcp_changed' if n in pinned else 'mcp_not_pinned'` | OK | none |
| `2026-12-pv13-confinement-status-note.md:42` (base `bf266bb8`) | `NATIVE_RUN_ENABLED = False` at `mxc.py:24` | line 24 at `bf266bb8` | OK | none |
| same, :11 | PV-13 row at `ARCHEUS_V2_ASSISTANT_LAYER.md:492` | row 492 | OK (row exists; text not compared) | none |
| `2026-12-pv15-spoken-attention-design-note.md:43-46` (base `dd306a96`) | cites `attention.py:1-3`, `routes.py:683-687` `attention_items` | both resolve at `dd306a96` | OK (cites); claims UNVERIFIED | none |
| same, :40 | ADR-0050 §3: speech renders text Core already returned, never speaks what the screen would not show (`ADR-0050.md:39-40`) | lines match | OK | none |
| `2026-12-pv17-mcp-server-tool-design-note.md:25` (base `602c8d81`) | "Archeus is an MCP server. Does not exist. No `archeus/` module serves MCP." | MCP server patterns (`FastMCP`, `from mcp`, `tools/list`, `JSON-RPC`) are absent under `archeus/`; hits are in `claude_sessions/` only | OK | none |
| same, :25 | `OPT_IN_KINDS` includes `mcp` (`entities.py:1683`) | line 1683 | OK | none |
| same, :29 | "No MCP opt-in is admitted to an isolated execution" (`ADR-0053.md:320`, `ADR-0049.md:173`) | both lines match | OK | none |
| same, :33-37 | `ROUTES` at `routes.py:1146`; `SCOPES` at `auth.py:25`; scope check `server.py:529-530`; pipeline `server.py:4-16` | lines match | OK | none |
| same, :108 | `PAIR_SCOPES` at `auth.py:36` | line 36 | OK | none |
| same, :111 | origin enforcement off (`origin.py:17`) | `archeus/api/origin.py:17` `ORIGIN_ENFORCEMENT_ENABLED = False` | OK | none |
| same, :97-99 | `_principal` at `authorization.py:613-618`; `devices` at `queries.py:176-180` | defs at those lines | OK | none |
| same, :137-138 (PV17-Q4, Q5) | recommendations | design, not code claims | UNVERIFIED (design) | none |

Contradictions with `ARCHEUS_V2_ASSISTANT_LAYER.md` rows PV-13, PV-14 and PV-17 (rows 492, 493, 496): the pv14 quoted row matches exactly; the pv13 and pv17 notes cite the rows and their wording agrees. No new contradiction found. PV-15 to PV-28 rows were not compared line by line in this part.

Observations outside this card's scope (not edited): `2026-12-v2-seam-audit.md:50` cites `archeus/api/routes.py:1196` for `/v1/status`; at `2df78c0d` the route is at 1197 (`archeus/api/routes.py:1197`). `docs/architecture/pv20-execution-isolation-design.md:67-70` cites `NATIVE_RUN_ENABLED` at `archeus/node/mxc.py:23`; the line is 24 at `f7f109f3`, `c4a51aee` and `bf266bb8`.

### Fixes applied in place (part 8, 6 items, 6 edits)

1. `2026-12-pv28-mission-cards-design-note.md:147`: "the 112 test files" to "the 113 files in `clients/app/test`" (count evidence in the Step 1 table).
2. `2026-12-pv14-telemetry-off-verification-design-note.md:42`: "The repo never defines telemetry." to "The repo has no telemetry gate; its only telemetry text is the MXC policy switch (`archeus/node/mxc.py:171`, checked at `:264-266`)."
3. Same note, :118: "its rows say 'not read' and 'ISC License'" to "its row 10 says 'not read'; 'ISC License' is row 14, the VAD package, not the runtime".
4. Same note, :253: `owner-decisions-index.md:376` to `:372` (PV2R-Q2).
5. Same note, :254: `owner-decisions-index.md:312` to `:308` (PV7-Q10).
6. Same note, :255: `owner-decisions-index.md:500` to `:473` (C10).

### Owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq964 (V2 audit r69 part 8)")

Q1. ADR-0053 amendment proposal :60 states "no native AppContainer code at all". That is true at its declared base `c4a51aee`. At `f7f109f3` there are `win32_appcontainer.py`, `appcontainer_launch.py` and `appcontainer_spec.py`, with fake-backed tests; native run is still off. Recommendation: add a dated "state at HEAD" line under section 2 and keep the base-dated sentence as it is.

Q2. Doc-to-doc cites where the cited note is not in the tree at the citing note's base (pv5 :119-120 into the pv4 note at `f16e48fd`). Recommendation: check such cites at the citing base when the file exists there, otherwise at `HEAD`, and say which in the row.

### Coverage

Claims checked in part 8: about 95 rows (Step 1: 17 rows; Step 2: 78 rows, including negative claims checked by `git grep`). Verdicts: 6 WRONG (all fixed), about 8 UNVERIFIED (design or file absent at base), the rest OK.

Fully audited after part 8: none of the six 0-mention files, and none of pv13-confinement, pv15, pv17 (cites and some negative claims only). pv28 code-evidence: all code claims and cites are checked; section 6 and 7 are design and stay UNVERIFIED as design text. pv28 mission: the test-count and client-grep claims are checked; TaskRow and CardRef bodies were already open from part 6.

Still open: pv2, pv5, pv8, pv13-confinement, pv14 (licence and survey rows at :128-160), pv15 (claims), pv17 (design recommendations), pv20-probe (sections 2-3 claims), pv24-pv26 (sections 3-4 claims), amendment proposal (sections 3-6), and the rows already open from parts 1 to 7.

### Checks run

- Load gate before the run: CPU samples 26, 55, 45, 2, 2 (median 26 %), free RAM 5.86 GB.
- Each cite row above quotes its command. Cite checker: `cites.py` in the scratch folder (split on `\n`).

## Part 9 (fyq967)

Base for this part: staging `9fe88d33` (worktree `pv20-fyq967`). A note that declares a base is checked at that base (`git show <base>:<file>`, `git grep <pattern> <base> -- <path>`): pv2 `f2c0ab08`, pv5 `f16e48fd`, pv8 `39e9139b`, pv13 confinement `bf266bb8`, pv14 `2df78c0d`, pv15 `dd306a96`, pv17 `a5854dfa` (the base its header names for the r68 re-read), pv20 probe `99ff336b`, pv24-26 placement `50425073`, ADR-0053 amendment `c4a51aee`. A note with no declared base, and the outside cites, are checked at `9fe88d33` and at the base of the note that cites them. Owner answers: `D:\Archeus\.collab\runs\owner-answers-r52.md` line 413 and `owner-answers-r59.md` (read in full for the items the open notes depend on).

### Outside cites (brief item)

| document:line | claim | evidence | verdict | action |
|---|---|---|---|---|
| `2026-12-v2-seam-audit.md:50` (`routes.py:1196` for `/v1/status`) | status route cited at `routes.py:1196` | At `9fe88d33` line 50 is the S26 row and holds no route cite; the status cite is at `:58` and reads `routes.py:1197`, the route is `Route('GET', '/v1/status', ...)` at `routes.py:1197`. At `f16e48fd` and `dd306a96` line 50 still reads `routes.py:1196`; the route is at `:1197` there too | OK at `9fe88d33` (moved and corrected by `ea7ea5b6`); WRONG at `f16e48fd` and `dd306a96` | none at this base; pv5 and pv15 cite `:50` at their own bases, where the row is at `:50` |
| `docs/architecture/pv20-execution-isolation-design.md:67-70` (`mxc.py:23`) | `NATIVE_RUN_ENABLED` at `mxc.py:23` | `git grep "mxc.py:23"` in that file at `9fe88d33`: no hit; lines 67-70 cite `mxc.py:24`, which holds `NATIVE_RUN_ENABLED = False` | OK at `9fe88d33` (already corrected) | none |
| `docs/architecture/pv20-threat-model.md:45` (outside the brief) | native MXC run guard at `archeus/node/mxc.py:23` | `:24` holds the flag at `9fe88d33` | WRONG (same error, other file, not in the brief) | not edited; change `:23` to `:24` in the next docs pass (owner question Q12) |

### Open list, in part 8 order

#### pv2 voice capture (`2026-12-pv2-voice-capture-vad-stt-design-note.md`, base `f2c0ab08`)

| document:line | claim | evidence (command at base) | verdict | fix |
|---|---|---|---|---|
| :21 and :108 | Parakeet licence conflict at `parakeet-licence-check.md` lines 81-85 | the file has 72 lines; the conflict is at `:41-66` (`## Agreement or conflict` at `:41`, "Conflict, inside NVIDIA's own page" at `:43`, open question at `:66`) | WRONG, FIXED | "81-85" to "41-66" (2 places) |
| :79 (section 6) | PV2R-Q ids "in index section 2.23 (`index:370-374`)" | `### 2.23` is at `index:364`; the PV2R-Q1..Q5 rows are at `index:375-379` at `9fe88d33`; `:370-374` are PV8R rows | WRONG, FIXED | "370-374" to "375-379" |
| :29 | "whisper" as prose at `stage.js:1756`, `:2636`, `test_stage.py:1188` | `:1756` "Real drag, not a whisper"; `:2636` "brutalism is not a whisper"; `test_stage.py:1188` assert message | OK | none |
| :30 | "voice" as prose at `plan_execute.py:337`, `versions.py:619`, `app.js:5509` | `:337` "council voice"; `:619` "worker's only voice"; `app.js:5509` line read, word not seen | OK for two; `app.js:5509` UNVERIFIED | none |
| :27-31 | no voice, VAD, STT or microphone code; no `modality` | `git grep -i -E "getUserMedia|silero|\bvad\b|microphone|\bstt\b|speech"` on `archeus claude_sessions tests`: no hit; `modality` count 0 (part 8) | OK | none |
| :31, :35 | `Message` at `entities.py:698`; CSP at `auth.py:41-42` | part 8 rows 530, 533 | OK | none |
| :35, :54 | CSP change needed for option B (V2:373, ext:332) | `V2:373` and `ext:332` read | OK | none |
| :52 | onnxruntime 1.32.0 needs Python >=3.11 (`a0a-survey:125`); 1.30 "not re-verified" (`:151`); `pv1 plan:209` | `:125`, `:151` and `pv1 plan:209` read | OK | none |
| :56 | option C needs an ADR-0035 rule and a terms check (V2:376) | the item spans `V2:375-376` | OK | none |
| :21, :90 | `index:37` (XR-4 "Leave open"), `:42` (XR-9 option a), `:129` (PAR-1), `:194` (LIC-PS-Q13), `:115` (ADR53-Q1) | rows read at base; quotes match | OK | none |
| :90 | whisper.cpp blocked by the Whisper weights row (register row 2 UNKNOWN, `:44`; `pv1 plan:44`); sherpa-onnx CLEAR (register row 7; `pv1 plan:45`) | `register:44` UNKNOWN; `pv1 plan:44` "Blocked by the Whisper weights row"; `pv1 plan:45` "each model needs its own row" | OK | none |
| :21, §2c | `ext:323`, `:332`, `:334`; `a0a-survey` Gaps item 5 (Silero licence) | read at base | OK | none |
| :11, :15, :23 | V2 `:481` (PV-2 row, blocked-decision), `:134` (P26), `:77-78` (rows 12-13), `:500` (PV-21), `:369-377`, `:414`, `:424-425` | read at base | OK | none |
| :19, §4 | ADR-0050 §2 (`:33-37`), `:30` speech in as `Message` | read at base | OK | none |
| §2d | no PV2R or PV-2 owner id in `docs/` before this note | `git grep "PV2R-Q"` at `f2c0ab08`: none | OK | none |
| §6 | PV2R-Q1 (option A) and PV2R-Q4 (no raw audio) are open | `owner-answers-r59.md` (second section): "XR-4 placement A, no raw-audio retention"; "Q-A1-14 no VAD in A1"; "Q-A1-10 transcript retention as typed text" | WRONG status: answered 2026-12-02; the note and `index:37` say open | owner question Q2 |
| §6 PV2R-Q2, Q3, Q5 | XR-9 gate, Parakeet exclusion, Silero licence | r59: "PV-16 Q7 Silero vendored once, probe-only, licence recorded" | Q5 partly answered (probe-only use); the note asks a different question | owner question Q2 (note) |

#### pv5 tray and hotkey (`2026-12-pv5-tray-hotkey-design-note.md`, base `f16e48fd`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| :90 (PV5-Q1) | "the shared gate text (V2:112) says 'every production phase'" | `V2:114` holds "every production phase starts after P26"; `V2:112` holds "telemetry off and verified" | WRONG, FIXED | "V2:112" to "V2:114" |
| §1, §2 | V2-A3a `V2:177`; readiness rule 3 `:104`; hotkey rules `:188-189`; A1 gate `:181`; tray reads status `:180`, `:187` | read at base | OK | none |
| §2 | ADR-0050 `:25` lists "a tray" as a client | read at base | OK | none |
| §3 | `gui.py:28` SHELL_SCOPES; `:188` pause-all POST; `:215` events read; `routes.py:1174` pause-all needs `control` | read at base | OK | none |
| §3 | status route `routes.py:1197` observe | read at base | OK | none |
| §3 | `a0c-survey:90-95` (RegisterHotKey thread form, failure detail) | read at base | OK | none |
| §3 | pynput LGPLv3 UNKNOWN `register:97`; PyQt6 CONFLICT `register:87`; `pyproject.toml:81` | read at base | OK | none |
| §3, §4 | `pv20-threat-model.md:234` future surfaces | read at base | OK | none |
| §3 | pv16 note `:56` (no RegisterHotKey in shell), `:103` (PV16R-Q3) | read at base | OK | none |
| §3 | r64 section 3.2 item 9: XR-9 list omits A3a | r64 `:72` "The index and V2:421 list only A1, A2, A4 and A5" | OK | none |
| §6 | `tools/probe_hotkey.py:68-69` (returns on release without closing); default toggle `:142` | read at base | OK | none |
| §6 | ADR-0050 §2 close on act end `:33-34`; §4 client stops playback `:41` | read at base | OK | none |
| §7, §8 | no `pynput` in `archeus`, `claude_sessions`, `tools`, `tests`, `pyproject.toml` | `git grep -i pynput` on those paths: no hit | OK | none |
| §5 | named tests do not exist | `git grep` for `tray_idle`, `hotkey_press_opens`, `tray_reads_only` in `tests`: no hit | OK | none |
| §6 PV5-Q1, Q2 | open | r59: "Q-XR9-tray: yes, tray covered by the same telemetry gate"; "PV-5 ... Q5 hold" | WRONG status: answered; the note's recommendations match | owner question Q4 |
| §6 PV5-Q5 | separate observe-only tray reader | r59 PV-5 Q2: "tray starts at sign-in AND may start Core"; flagged "OPEN-PV5-STARTCORE" | OPEN; the r59 answer conflicts with the note's separate-process assumption | owner question Q3 |
| §2, §6 | pv4 note `:16`, `:18` (r65 list) | pv4 absent at `f16e48fd` (part 8 row 548) | UNVERIFIED (absent at base) | none |

#### pv8 skill trust (`2026-12-pv8-skill-trust-design-note.md`, base `39e9139b`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| §6 | PV8R-Q ids "in index section 2.23 (`index:365-369`)" | `### 2.23` at `index:364`; PV8R-Q1..Q5 rows at `index:370-374` | WRONG, FIXED | "365-369" to "370-374" |
| §1, §3 | V2:361 XR-3 options; V2:85 (row 20); V2:683; V2:487; index:36 quote | read at base | OK | none |
| §1 | research:226-233, :228 quote, :227-230 residual risks | read at base | OK | none |
| §2a | skillscan lines 53, 77, 132, 162, 439, 547, 603, 661; `diffview.py:100` | read at base | OK | none |
| §2a | `skills.py:493` install_from_git, `:522` clone `--depth 1`, `:588-589` gate and refusal; `plugins.py:474`, `:512`; `agents.py:301-314` | read at base | OK | none |
| §2b | `install_skill` `:408`, `install_personal` `:623`, `install_project` `:679`, `save_to_library` `:694` have no scanner call | `grep skillscan` on `skills.py` at base: only 532-588 | OK | none |
| §2b | callers `gui_api.py:2399`, `:2404`, `:2472` | read at base | OK | none |
| §2b | caller `provision.py:355` | `provision.py:353` calls `skills_mod.install_skill`; line 355 is blank | WRONG, FIXED | "355" to "353" |
| §2b | "neither file calls `review_gate`" | not grepped | UNVERIFIED | none |
| §2c | ci.yml plugin job 244-260; no skillscan in CI | part 8 row 551 | OK | none |
| §2d, §2e, §2f, §2g | CORPUS-NOTES:3; `sources.py:140-145, 158-162, 308-336, 376-384, 396-401`; `tools.py:40-42, 83-88`; `skills.py:52, 141, 856` | read at base | OK | none |
| §6 | PV8R-Q1..Q5 open | r59 has no skills or XR-3 answer | OPEN | owner question Q8 |

#### pv13 confinement status (`2026-12-pv13-confinement-status-note.md`, base `bf266bb8`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| §1, §2 | `V2:492` row (delivered 2026-10-07); study `:3` DELIVERED; `:5-8`, `:11-12`, `:21-23`, `:31-39`, `:210-215`, `:232-234`, `:238-265`, `:242-243`, `:259-262`, `:267-276`, `:277-282`, `:288-290` | read at base; facts and quotes match | OK | none |
| §2 | ADR-0051 `:3`, `:110-114`, `:133-135`, `:136-137`, `:141`, `:142-144` | read at base | OK | none |
| §2 | ADR-0053 `:3`, `:53`, `:480-486`, `:489-492` | read at base | OK | none |
| §2 | `mxc.py:24`; `mxc_pins.json` UNSET; `mxc_boundary.py:82` `available`; PV-20 design `:67-70` | read at base | OK | none |
| §2 | amendment `:11` and `:88` | read at base | OK | none |
| §2 | R61-05 "already applied" | `V2:492` reads "delivered 2026-10-07 (pv13 study)" and `V2:636` reads "delivered" | OK | none |
| §2 | no index row names the study | `grep "pv13-windows"` in the index at `9fe88d33`: no hit; section 2.11 at `index:169` | OK | none |
| §3, §4 | PV13-Q1 (wait), Q2 (keep ADR-0053 until ruling) | r59 Q-MXC-1: "defer, run probe P6 first"; "ADR-0053 (MXC) and the 2026-12-02 AppContainer ruling stay both parked" | OK, consistent | none |
| §4 PV13-Q4, Q5 | B2 trigger; file tools outside sandbox | r59 PV-13: "Q4 stays with Q-MXC-1; Q5 accept built-in Claude Code file tools outside any sandbox as a known gap (sugg)" | Q5 answered (suggestion) | owner question Q7 |

#### pv14 telemetry off (`2026-12-pv14-telemetry-off-verification-design-note.md`, base `2df78c0d`)

Checked: section 3 classes A to F (spot cites). Sections 4 to 7 not read in this part.

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| :128 (class B) | register row 24 quoted at `register:74` | row 24 is at `:71`; `:74` is row 27 (espeak-ng) | WRONG, FIXED | "74" to "71" |
| :128 | a0b-survey `:14` "No separate licence text ... primary page" | read at base | OK | none |
| :128 | "Narrator natural voices" wording | a0b `:14` does not use "Narrator"; register row 24 has "natural voices: no official licence text found" | UNVERIFIED wording | none |
| class C, E | `gui_qt.py:72`; `probe_qt.py:443-446` | read at base | OK | none |
| class D | Porcupine AccessKey `a0a-survey:120-121`; rows 21-23 | read at base | OK | none |
| class E | rows 35-38 | read at base | OK | none |
| class B | espeakng-loader (row 28) "a GPL dependency" | register row 28 says CONFLICT (GPL against PyPI null) | wording gap, noted | none |
| §3 open items | r59 PV-14: "Q2 keep interactive launch as is; Q3 proof runs use otel_enabled false; Q4+Q6+Q7 accepted" | the pv14 question ids are not mapped in this part | answered; mapping open | owner question Q5 |

#### pv15 spoken Attention (`2026-12-pv15-spoken-attention-design-note.md`, base `dd306a96`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| F1, F4 | V2:494 row; V2:197-198 | read at base | OK | none |
| F2 | V2:192-195 | `V2:195` read; `:192-194` not read | OK (195); rest UNVERIFIED | none |
| F5 | V1 plan `:1573` | read at base | OK | none |
| F6 | external-research `:473-490`, `:478` opt-in | read at base | OK | none |
| F7-F9 | ADR-0050 `:39-40`, `:44-45`, `:31-37` | read at base | OK | none |
| F10, F11 | attention.py `:1-3`, `:19`, `:114`; api-reference `:221-236` | read at base | OK | none |
| F12, F13 | api-reference `:123`, `:212-218`, `:224-236`; `routes.py:683-687` | read at base | OK | none |
| F14 | seam audit `:50` (no Core seam) | `:50` holds that row at `dd306a96` | OK at its base | none |
| F15 | `optins.py:1-12` | read at base | OK | none |
| F16 | "V2:112 says every production phase" | "every production phase" is at `V2:114` | WRONG, not edited (same error as pv5) | proposed: "V2:112" to "V2:114" (owner question Q9 note) |
| F17 | V2:643 phase graph | read at base | OK | none |
| F18 | "no speech, TTS or spoken-output code in `archeus/` (grep ... no hits)" | `git grep -w -E "speech|tts|spoken"` at base: hits only in `tests/` prose; none in `archeus/` | WRONG as written ("no hits" overstated), FIXED | "no hits" to "no hits in `archeus/`; the three hits are prose in `tests/`" |
| F19 | a0b-survey `:103-109` | not read | UNVERIFIED | none |
| F20 | `commands.py:487`; `writer.py:237`; `attention.py:58`, `:87-88` | read at base | OK | none |
| §6 Q3 | opt-in (V2:195) vs opt-out (V2:197) wording | V2:195 "opt-in client rendering"; V2:197 "the opt-out is applied in the client" | conflict real | owner question Q9 |
| §6 R65F-01, 04, 06 | open | r59 has no PV-15 or Attention answer | OPEN | owner question Q9 |
| §8 | `gui.py:35-60`, `:200-215`, `:38` | `:38` "how often the tray reads Core's events while the window is hidden"; `:200`; `:215` | OK | none |

#### pv17 MCP server (`2026-12-pv17-mcp-server-tool-design-note.md`, base `a5854dfa`)

Sections 1 to 6 cites checked (about 75). Design text (sections 6 to 9) UNVERIFIED as design.

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| :11-14 | V2 rows 496, 89, 548, 628 | read at base | OK | none |
| :15-16 | V1 plan `:1617` Q13; `:1474` "Deferred past V1 ... Archeus-as-MCP-server" | `:1474` holds "Deferred past V1", the MCP item is on `:1475` | OK | none |
| :17 | ADR-0006 `:7` "Exposing Archeus as an MCP server to a harness is deferred." | the sentence is on line 7 | OK | none |
| :18 | ADR-0006 `:11` quote | line 11 holds it | OK | none |
| :20 | CON-C02 at `index:235` | row read | OK | none |
| :25 | `entities.py:1683` `OPT_IN_KINDS` with `mcp`; `optins.py:43-53`; `manager.py:1017`; `origin.py:16`; `routes.py:636` | read at base | OK | none |
| :24 | `mcp.py:30`, `:289`; `gui_api.py:5172` | read at base | OK; `gui_api.py:5174`, `:5255` UNVERIFIED | none |
| :29 | ADR-0053 `:320`, ADR-0049 `:173` | part 8 | OK | none |
| §3 | `routes.py:1146`; `auth.py:25`; `server.py:529-530`, `:4-16` | read at base | OK | none |
| §3.1, §3.2 | route lines 1156-1199, 1210, 1215, 1218-1220, 1234, 1262, 1268-1273, 1296, 1315-1317, 1324, 1328, 1335, 1339-1340, 1347, 1162, 1182-1192, 1194, 1200, 1236, 1244, 1248-1251, 1259, 1303-1307; classes `:1361`, `:1365`, `:1390`, `:1392` | read at base (the ROUTES table) | OK | none |
| §4 | `authorization.py:613-618`; `queries.py:176-180`; `routes.py:669-677`, `:1005-1030`; `resources.py:922-934` | read at base | OK | none |
| §4 | `resources.py:981` accounts | def exists; behaviour UNVERIFIED as the note says | OK | none |
| §5 | `routes.py:249`, `:259`, `:272`, `:299`, `:330`; `auth.py:36`, `:37` (180 days), `:59`, `:76-87`, `:94-97`; `server.py:8`, `:350`, `:496`, `:506-507`, `:530-544`, `:555`; `origin.py:17` | read at base | OK | none |
| §6 | `routes.py:106-111` `_loopback`; `:1416` REPLAYABLE | read at base | OK | none |
| §7 | PV17-Q1..Q6 | r59 has no MCP answer; index has only CON-C02 | OPEN | owner question Q10 |

#### pv20 probe P6 plan (`2026-12-pv20-probe-p6-plan.md`, base `99ff336b`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| §1 | `base.py:127-142` BrokerLaunch, env, port check `:135-137`; `broker.py:4-6` | read at base | OK | none |
| §1 | owner ruling `owner-answers-r52.md:413` | exact match | OK | none |
| §2 | `Broker` takes `transport=`, default at `broker.py:344` (init `:338`) | read at base | OK | none |
| §2 | `create` `:408`, `launch_bridge` `:418`, `close` `:415, :422, :435, :438, :447, :482`, `cancel` `:473` | each line is the `self.transport.<method>` call | OK | none |
| §2 | NativeTransport refusals `:292-300`; cancel `:302`, close `:305` | read at base | OK | none |
| §2 | "module docstring says there is no TCP fallback (`:12-14`)" | the words are on `:15-16` | WRONG, FIXED | "`:12-14`" to "`:15-16`" |
| §2 | MXC loopback `broker_listener.py:33`; `broker.py:17-20`; `check_destination` `:214-220` | read at base | OK | none |
| §2 | `isolation.py:56`, `:2221-2222`; `mxc.py:24` | read at base | OK | none |
| §2 | `tools/pv20_mxc/native/common.py` `safe_root` (`:260`); `n3_check.py` | `safe_root` read; `n3_check.py` not read | OK; n3_check UNVERIFIED | none |
| §3 | ADR-0053 `:159-170`; design `:748`; amendment `:81`; R3-A `ADR-0053.md:387`, `:407`; seam note `:78` | read at base | OK | none |
| §6 | ADR-0053 `:439` and design `:921` conflict on R3 | read at base | OK | none |
| §4, §6 | P6 needs the owner's go-ahead | r59 Q-MXC-1 "defer, run probe P6 first (rec)" | ambiguous: the answer may be the go-ahead | owner question Q6 |
| §7 | design doc has no P1-P6 probe list | not grepped | UNVERIFIED | none |

#### pv24 to pv26 placement (`2026-12-pv24-pv26-placement-note.md`, base `50425073`)

| document:line | claim | evidence | verdict | fix |
|---|---|---|---|---|
| §1 PV-25 evidence (:30) | `evidence.py:133` `run_commands`; `:189` `git_numstat` | `run_commands` at `evidence.py:127`; `:133` is a path line; `:189` is in the "changed nothing" text; `git_numstat` defined at `archeus/node/local.py:1394`, called at `evidence.py:183` | WRONG, FIXED | "`:133` ... `:189`" to "`:127` ... `:183` (calls `node.git_numstat`, defined at `archeus/node/local.py:1394`)" |
| §1 PV-25 (:31) | reviewer parsed by `verification/worker.py:601-629` (`reviewer.prompt`, `reviewer.check`) | `:601` `reviewer.prompt`; `:629` `reviewer.independent` | OK | none |
| §1 PV-26 (:41) | `reviewer.py:47` rules | read at base | OK | none |
| §4 | `work.py:306` `ready_tasks`, `:313` dependency release; `reviewer.py:66` `check`; `verification/worker.py:593`; `ADR-0050.md:28` | read at base | OK | none |
| §2 | V2 rows 503-505 | read at `9fe88d33` | OK | none |
| §2 | `engine.py:82-88` `_conflict` | not read | UNVERIFIED | none |
| §3 | "V2 backlog count drops from 28 to 25" | not counted | UNVERIFIED | none |
| §4 | Option 2 (move PV-24 to PV-26 to the coordinator backlog) | r59: "PV-25: Q1-Q6 all accepted"; "PV-25 Q7 and PV-26 Q8: add the rows to layer doc §13"; "PV-26 Q1-Q7, Q9: all accepted"; "PV-27 Q1-Q7 accepted" | WRONG as a live recommendation: the owner keeps PV-25 and PV-26 in the V2 document | owner question Q1 |

#### ADR-0053 amendment proposal (`2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, base `c4a51aee`)

Sections 3 to 6 checked. Sections 1 and 2 were checked in parts 7 and 8.

| document:line | claim | evidence (base `c4a51aee`) | verdict | fix |
|---|---|---|---|---|
| §3 | MXC seam, native run off (`mxc.py:24`); `WindowsBoundary.available()` False (`isolation.py:2221`) | read at base | OK | none |
| §3 | derive refuses as an AppContainer SID (`isolation.py:2241`) | `:2241` raise "PSEC identity cannot be derived as an AppContainer SID" | OK | none |
| §3 | AppContainer SID bindings only in history (`2664355c^`) | commit exists; `2664355c^:archeus/node/isolation.py:1928` holds `_CreateAppContainerProfile` | OK | none |
| §3 | pipe refused `broker.py:292-297`; loopback listener `broker_listener.py` | read at base | OK | none |
| §3 | ADR-0053 lines 3, 62, 101, 202 | read at base | OK | none |
| §4 | owner ruling quote | matches `owner-answers-r52.md:413` | OK | none |
| §5 Card A | restore from `2664355c^:...isolation.py:1928-1976` | `:1928` and `:1976` read | OK | none |
| §5 Card B | `NativeTransport` at `broker.py:292`; 20 broker test files (part 8) | read at base | OK | none |
| §5 Card C | MXC spawn `isolation.py:2586-2594`; 170 files (part 8) | `:2586` `mxc_policy_required`; `:2594` `mxc` | OK | none |
| §5 Card D | seam audit S20, S21 at `:41`, `:56`, `:57`, `:91` | `seam-audit.md` at `c4a51aee`: `:41` S20 row; `:56`, `:57` replacement text; `:91` loopback recommendation | OK | none |
| §5 Card E | probes P1, P6, N3; `test_pv20_isolation_windows.py` | the integration test file exists; P1 and N3 scripts not read | OK (file); scripts UNVERIFIED | none |
| §6 Q2 | `broker.py:17-20` | read at base | OK | none |
| §6 Q3 | `base.py:142` URL | read at base | OK | none |
| §6 Q5 | hardlink gate ADR-0053 lines 79-96 | `:79`, `:96` read | OK | none |
| §6 Q7 | A6 in ADR-0053 §7 | `:131` "Completed by A6 (§7)"; `:291` "A6 — verifier" | OK | none |
| §7 | no native AppContainer code at base | `git ls-tree -r --name-only c4a51aee -- archeus/node \| grep -c appcontainer` = 0 | OK at base | none |
| §6 Q1 | does the ruling replace MXC? | r59: both "parked" | OPEN | owner question Q7 |
| §6 Q3 | probe P6 before Card B | r59 Q-MXC-1 "run probe P6 first" | direction answered; go-ahead ambiguous | owner question Q6 |
| §4 Decisions 1-5 | amendment text | design text | UNVERIFIED (design) | none |

#### V2 rows PV-15 to PV-28 against their notes (brief item)

Compared: phase, prerequisite and status of `ARCHEUS_V2_ASSISTANT_LAYER.md:494-507` with the note headers. No contradiction in phase, prerequisite or status.

| row | note | row says | note says | verdict |
|---|---|---|---|---|
| PV-15 (:494) | pv15 | V2-A3b, prereq PV-4, parked | F1 same | OK |
| PV-17 (:496) | pv17 | post-V1, Q13, parked | §1 same | OK |
| PV-18 (:497) | pv18 | V2-A0b, prereq "-", ready-to-research | quotes "-"; r64 flag says blocked by LIC-G1 and LIC-G4 | OK (the note disputes the "-") |
| PV-19 (:498) | pv19 | P20, prereq "ADR-0021 answered for one harness", class V1 | same | OK |
| PV-21 (:500) | pv21 | after V2-A1 | row quoted | OK |
| PV-23 (:502) | pv23 | state vocabulary, AUTH_REQUIRED left out | research F10 and change 7 (part 7) | OK |
| PV-24 (:503) | pv24 | V1.x, prereq PV-23, parked | same | OK |
| PV-25 (:504) | pv25 | V1.x, prereq none | row quoted | OK |
| PV-26 (:505) | pv26 | V1.x, prereq PV-25 | same | OK |
| PV-27 (:506) | pv27 | V1.x, prereq ADR-0049 hook rule (PV-10) | draft says the prerequisite should change | OK, change pending in the draft |
| PV-28 (:507) | pv28 | row text | notes quote it | OK |
| status | pv21, pv25, pv26, pv27 notes | notes DRAFT or PROPOSED; rows parked | r59 accepted their questions on 2026-12-02 | STALE (owner question Q13) |

### Step 2: fixes applied in place (part 9: 9 items, 10 edits; limit 12)

1. pv2 :21 and :108: "lines 81-85" to "lines 41-66" (Parakeet conflict; the file has 72 lines).
2. pv2 :79: "`index:370-374`" to "`index:375-379`" (PV2R-Q1..Q5 rows).
3. pv5 :90: "V2:112" to "V2:114" (the "every production phase" text).
4. pv8 :101: "`index:365-369`" to "`index:370-374`" (PV8R-Q1..Q5 rows).
5. pv8 :37: "`provision.py:355`" to "`provision.py:353`" (the `install_skill` call).
6. pv14 :128: "`licence-register.md:74`" to "`licence-register.md:71`" (row 24).
7. pv15 :51 (F18): "no hits" to "no hits in `archeus/`; the three hits are prose in `tests/`".
8. pv20 probe :17: "`:12-14`" to "`:15-16`" (the no-TCP-fallback text in `broker.py`).
9. pv24-26 placement :30: "`evidence.py:133` (`run_commands`), `:189` (`git_numstat`)" to "`evidence.py:127` (`run_commands`), `:183` (calls `node.git_numstat`, defined at `archeus/node/local.py:1394`)".

Not edited (found, left): pv15 F16 "V2:112" (same error as pv5; one more docs edit, left to the pv15 owner); `docs/architecture/pv20-threat-model.md:45`; the seam audit `:50` at the two older bases; the placement note's Option 2 as a live recommendation (owner question Q1).

### Step 3: owner questions (appended to `D:\Archeus\.collab\runs\owner-questions-r55.md` under "fyq967 (V2 audit r69 part 9)")

- Q1. Placement note Option 2 (move PV-24 to PV-26 to the coordinator backlog) is superseded by the 2026-12-02 answers (PV-25 rows added to layer doc §13; PV-26 and PV-27 accepted). Recommendation: record the answers as the decision and keep PV-24 to PV-27 in the V2 document; the placement note then needs a status line only.
- Q2. XR-4 and raw audio: r59 says "XR-4 placement A, no raw-audio retention" and "Q-A1-14 no VAD in A1", but `index:37` (V2-XR4) still says "Leave open" and the PV-2 note says PV2R-Q1 and Q4 are open. Recommendation: record XR-4 = option A and no raw-audio retention in the index row and the PV-2 note.
- Q3. Tray may start Core at sign-in (r59, PV-5 Q2) against the PV-5 note's separate observe-only reader (PV5-Q5). Recommendation: a launcher path that starts Core without handing the tray a control token, plus an observe-only tray credential (the r59 flag, OPEN-PV5-STARTCORE).
- Q4. PV5-Q1 (XR-9 gate covers the tray) and PV5-Q2 (hold to talk) are answered in r59 (Q-XR9-tray yes; PV-5 Q5 hold). Recommendation: mark both decided in the PV-5 note; its recommendations already match.
- Q5. PV-14 answers in r59 (Q2, Q3, Q4, Q6, Q7) are not mapped to the PV-14 question list. Recommendation: map the ids and mark them decided (mapping not done in this part).
- Q6. Probe P6: r59 Q-MXC-1 says "defer, run probe P6 first"; the P6 plan says it needs the owner's go-ahead before it runs. Recommendation: the owner states whether Q-MXC-1 is the go-ahead. If yes, the plan records it; if not, P6 stays unrun.
- Q7. ADR-0053 amendment Q1 (does the 2026-12-02 ruling replace MXC?) is open; r59 keeps both parked. Recommendation: keep ADR-0053 as the record; add the one-sentence statement after probe P6, as the amendment recommends.
- Q8. Skills trust (PV8R-Q1 to Q5, XR-3): no answer in r59. Recommendation: option B (CI scan, install gate on every path, review record) with the "no third-party script execution" rule kept (PV8R-Q1 yes).
- Q9. Spoken Attention (PV-15): opt-in against opt-out wording (V2:195 vs V2:197), R65F-01, and which text may be spoken. No answer in r59. Recommendation: opt-in, default off; speak only the kind and a fixed phrase per `reason_code`. Also fix pv15 F16 (`V2:112` to `V2:114`).
- Q10. MCP server (PV-17 Q1 to Q6): no answer in r59. Recommendation: Q1 read-only first; Q2 `mcp` grant, `observe` only, 30-day expiry; Q5 origin gate before any MCP server ships.
- Q11. Seam audit `:50` (route `:1196`): moved and corrected at `9fe88d33` (`ea7ea5b6`); the pv5 and pv15 bases still show `:1196`. Recommendation: none for the notes; they cite the file at their own bases, where the row is at `:50`.
- Q12. `docs/architecture/pv20-threat-model.md:45` cites `mxc.py:23` (the flag is at `:24`). Recommendation: change the cite to `:24` in the next docs pass.
- Q13. Notes and rows lag the owner answers: the PV-21, PV-25, PV-26 and PV-27 notes say DRAFT or PROPOSED, and rows say parked, though r59 accepted their questions on 2026-12-02. Recommendation: a status line in each note citing `owner-answers-r59.md`; keep the open ones open (PV-21 Q5, PV-28 Q1, Q2, Q3, Q6, Q8, Q10).

### Step 4: coverage

About 230 claims in this part. WRONG and fixed: 9 cites (10 edits). WRONG not edited: pv15 F16, threat model `:45`, seam audit `:50` at two older bases, placement Option 2 as a live recommendation, and the owner-answer status rows (PV2R-Q1/Q4, PV5-Q1/Q2, PV-14, PV-21/25/26/27). UNVERIFIED: about 20 (design text, ranges and files not read).

### Step 5: state of every V2 note after part 9

| note | audit state |
|---|---|
| pv1 benchmark gate plan | open: rows 44, 45, 209 cited in parts 6 and 8 and checked; the rest not read |
| pv2 voice capture, VAD, STT | code claims and cites fully checked (part 9); design sections 3 to 5 UNVERIFIED (design); owner answers open (Q2) |
| pv4 spoken output | open (cites in parts 6 and 7 only) |
| pv5 tray and hotkey | code claims and cites fully checked (part 9); PV5-Q1, Q2 answered (Q4); PV5-Q5 open (Q3) |
| pv6 desktop control ADR draft | open (earlier parts only) |
| pv7 browser capability ADR draft | open (earlier parts only) |
| pv8 skill trust | code claims and cites checked (part 9); PV8R-Q1 to Q5 open (Q8); one UNVERIFIED caller claim |
| pv13 confinement status | cites and claims fully checked (part 9); questions consistent with r59 |
| pv13 readiness checklist | parts 6 and 7 cites; open for the rest |
| pv14 telemetry off | licence classes A to F spot-checked, one cite fixed (part 9); sections 4 to 7 open; owner answers to map (Q5) |
| pv15 spoken Attention | cites and code claims checked (part 9); F16 cite not fixed (Q9); owner questions open (Q9) |
| pv16 desktop shell probe | open (one mention in the audit) |
| pv17 MCP server | sections 1 to 6 cites checked (part 9); sections 6 to 9 design UNVERIFIED; owner questions open (Q10) |
| pv18 Windows TTS survey | open (row and prerequisite flag only; sources S1 to S24 UNVERIFIED) |
| pv19 ADR-0049 observed run | parts 6 and 7 cites; open for the rest |
| pv20 probe P6 plan | sections 1 to 3 checked (part 9); sections 4 to 7 design, UNVERIFIED; go-ahead open (Q6) |
| pv21 wake word | open (row quoted; DRAFT stale vs r59, Q13) |
| pv23 state vocabulary (design note and ADR draft) | state table and code cites fully checked (part 7); sections 5, 8, 9, 10 UNVERIFIED (design) |
| pv24 claim-lock board | open for sections 3 and 4 |
| pv24-26 placement | cites fully checked (part 9); recommendation superseded by r59 (Q1) |
| pv25 reports as data | open (cites in parts 6 and 8); owner answers accepted (Q13) |
| pv26 evaluator rubric | open (cites in part 8); owner answers accepted (Q13) |
| pv27 resource gate ADR draft | open (cites in part 8); owner answers accepted (Q13) |
| pv28 mission cards | test count and client grep checked (part 8); TaskRow and CardRef bodies (part 6); design UNVERIFIED |
| pv28 task fields | open (cites not reopened) |
| pv28 code-evidence addendum | code claims and cites checked (parts 7 and 8); sections 6 and 7 design, UNVERIFIED |
| ADR-0053 amendment proposal | sections 1 to 6 checked (parts 7, 8, 9); section 7 partly; owner questions Q1, Q6, Q7 open |
| ADR-0054 probe rules | excluded by the brief, not touched |
| V2 seam audit | line 50 cite moved at `9fe88d33` (OK there); S20, S21 checked for card D |
| licence register | rows read as cited by the notes; not audited as a whole |

### Checks run

- Worktree `pv20-fyq967` at `9fe88d33`. File claims: `git status` and `git diff --name-only 9fe88d33...HEAD` for the other cards: fyq958 (`ports.py`, integration tests), fyq961 (`slash.py`, `slash_read.py`, slash tests), fyq962 (`conversation.py`, `slash.py`, slash tests), fyq963 (`failover.py`, one new test). None touches the seven edited note files.
- Docs only: `docs/research/**` edited as the card brief names. `tools/v2_research/**` not touched.
- No neighbour sweep. No process started by this part.

## Part 10 (fyq974): owner answers recorded

Base 0d40d31d, worktree `pv20-fyq974`. Docs only: 15 edits, under the 20 limit. Each row: document:line, before, after, the owner line that answers it (`owner-answers-r59.md`). Nothing decided beyond those lines; no measured number changed.

| document:line | before | after | r59 line |
|---|---|---|---|
| 2026-12-pv24-pv26-placement-note.md:3 | "No owner decision is made here." | same sentence plus a status update: Option 2 superseded for PV-25 and PV-26; PV-24 has no r59 answer and stays open | r59:63 (PV-25 Q1-Q6 accepted), r59:66 (PV-26 Q1-Q7, Q9 accepted) |
| 2026-12-pv2-voice-capture-vad-stt-design-note.md:4 (new) | no line | "Owner answers" line: XR-4 placement A (read as option A of the note), no raw-audio retention, no VAD in A1 | r59:43 (XR-4 placement A, no raw-audio retention), r59:48 (Q-A1-14 no VAD in A1) |
| 2026-12-pv2-voice-capture-vad-stt-design-note.md:82 (PV2R-Q1) | question text, no owner answer | same text plus "Owner answer: placement A" | r59:43 |
| 2026-12-pv2-voice-capture-vad-stt-design-note.md:85 (PV2R-Q4) | question text, no owner answer | same text plus "Owner answer: no raw-audio retention" | r59:43 |
| 2026-12-v2-owner-decisions-index.md:37 (row V2-XR4) | "Leave open. Decide after the A0a and A0c reports. No CSP change before then." | "Decided by owner (owner-answers-r59.md:43, :48): placement A, no raw-audio retention, no VAD in A1. Recorded by fyq974." | r59:43, r59:48 |
| 2026-12-pv5-tray-hotkey-design-note.md:89 (PV5-Q1) | question text, no decision | same text plus "Decided: yes, the tray is covered by the same telemetry gate" | r59:45 item 1 (Q-XR9-tray yes, marked sugg in r59) |
| 2026-12-pv5-tray-hotkey-design-note.md:93 (PV5-Q2) | question text, no decision | same text plus "Decided: hold to talk" | r59:49 (PV-5 line, "Q5 hold"; r59 numbering, mapped by content) |
| pv20-threat-model.md:45 | `archeus/node/mxc.py:23` (guards | `archeus/node/mxc.py:24` (guards | no r59 line; code cite, flag is at mxc.py:24 (NATIVE_RUN_ENABLED = False) |
| 2026-12-pv21-wake-word-design-note.md:4 (new) | no line | "Owner status" line: PV-21 Q1-Q4, Q6-Q9 accepted, Q5 open; DRAFT status unchanged | r59:66 |
| 2026-12-pv25-reports-as-data-design-note.md:4 (new) | no line | "Owner status" line: PV-25 Q1-Q6 accepted, Q7 rows added; N1-N3 open; DRAFT status unchanged | r59:63, r59:66 |
| 2026-12-pv26-evaluator-rubric-design-note.md:4 (new) | no line | "Owner status" line: PV-26 Q1-Q7, Q9 accepted, Q8 rows added; N1-N4 open; DRAFT status unchanged | r59:66 |
| 2026-12-pv27-resource-gate-adr-draft.md:4 (new) | no line | "Owner status" line: PV-27 Q1-Q7 accepted, Q8 doc rows; PROPOSED status unchanged | r59:66 |
| ARCHEUS_V2_ASSISTANT_LAYER.md:504 (PV-25 row status) | parked | questions accepted | r59:63, r59:66 (plain acceptance; status word only) |
| ARCHEUS_V2_ASSISTANT_LAYER.md:505 (PV-26 row status) | parked | questions accepted | r59:66 (plain acceptance; status word only) |
| ARCHEUS_V2_ASSISTANT_LAYER.md:506 (PV-27 row status) | parked | questions accepted | r59:66 (plain acceptance; status word only) |

### Not taken (fyq974)

- Q3, Q6, Q7, Q8, Q9, Q10: open decisions, not touched (no r59 answer, or the answer is only a suggestion by Claude).
- Q5 (PV-14 ids): r59 Q2, Q3, Q4, Q6, Q7 use a numbering that does not match the PV-14 note's Q1 to Q7 (r59 Q3 is the otel_enabled proof run, which the note does not list), so no plain mapping; left open. Owner to map the ids.
- Q1, PV-24 part: r59 has no answer for PV-24; Option 2 stays open for PV-24.
- Q13, PV-21: r59:66 accepts Q1-Q4 and Q6-Q9 but Q5 stays open; PV-21 layer row kept as `parked`.
- Q2, PV-2 Q-A1-5 / Q-A1-6 thresholds: not in r59's answers as decided (open until the A0a report), not touched.
- Known out of brief: `ARCHEUS_V2_ASSISTANT_LAYER.md` PV-5 note PV5-Q5 conflicts with r59 PV-5 Q2 (tray may start Core at sign-in). Left open (OPEN-PV5-STARTCORE).

Estimate (written at the end, the brief asked for it first): low 0.5 / likely 1.0 / high 1.5 hours. Active: see TIME-RECORD in the triage file.

