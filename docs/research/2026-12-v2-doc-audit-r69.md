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
