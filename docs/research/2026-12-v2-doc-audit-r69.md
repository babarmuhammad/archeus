# V2 doc audit r69 (card fyq917)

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
