# V2 notes consistency audit, round 71 (card fyq1247, phase A0)

Status: research note, docs only. No product code, no test changed, no network, no heavy run. Nothing here decides a question or changes a row's claim, status or owner answer. Findings are for the owner and the next card.

## 1. Base and cites checked

Base: `318c94d1` (staging head, last two batches merged), worktree `D:/archeus-worktrees/pv20-fyq1247`, branch `pv20-fyq1247`. Base checked as ancestor of HEAD before editing (not stale).

Changed since round 70: round 70 (`docs/research/2026-12-v2-notes-consistency-r70.md`) was added in `1ffe6481`. From `1ffe6481` to `318c94d1`, 37 V2 files changed (`git diff --name-only 1ffe6481 318c94d1 -- docs/research/2026-12-v2-*.md docs/research/2026-12-pv*.md docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`). Findings below are limited to those files and the rows they touch. Note: `docs/research/2026-12-v2-notes-consistency-r70.md` itself was touched by `bd5ea075` (fyq1246), so it is in the list.

Other live cards (`git status --short`, `git diff --name-only 318c94d1...HEAD`): fyq1230 (`tests/v1/unit/test_r52_rows_decode_1.py`), fyq1237 (code and tests), fyq1240, fyq1241, fyq1242, fyq1245 (new or changed tests and code only). fyq1229 no change. None touched `docs/research/**`, `tools/v2_research/**` or the layer document. No overlap with this card.

`tools/v2_research/cite_check.py` over the same 78 notes as fyq1233, fyq1238 and fyq1246 (`docs/research/2026-12-v2-*.md`, `docs/research/2026-12-pv*.md`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`), before this card's edit:

| class | before (318c94d1) |
|---|---|
| total rows | 3925 |
| checked | 1518 |
| OK | 282 |
| REANCHORED | 45 |
| MOVED | 4 |
| GONE | 1 |
| WEAK | 1186 |
| UNRESOLVED | 2407 |

Matches the fyq1246 "after" figures (no V2 note changed class since). After-run: see section 4.

Read in full or by cited lines: `docs/research/2026-12-v2-owner-decisions-index.md` (all 580 lines), `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` sections 1 (`:59-89`), 2 (`:91-246`), 12 (`:697-717`) and 12b (`:719-727`), `.collab/runs/owner-answers-r60.md` (all), `.collab/runs/owner-answers-r59.md` (cited lines 8, 43, 48, 49, 53, 61, 66), `.collab/runs/triage-fyq1233.md`, `triage-fyq1238.md`, `triage-fyq1246.md`, and the current `docs/research/2026-12-pv12-own-call-retry-evidence-note.md` (lines 3, 21-23, 33-34), `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md` (lines 14, 31), `docs/research/2026-12-pv5-tray-hotkey-design-note.md` (lines 92, 96), `docs/research/2026-12-pv4-spoken-output-design-note.md` (lines 14-24) and `docs/research/2026-12-v2-licence-register.md` (rows 11, 13). Git: `git show 77c84b83:docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 764-766.

## 2. Findings

Each row: both sides, exact words, one recommendation. Nothing resolved in the notes.

| # | check | side A (file:line) | side B (file:line) | recommendation |
|---|---|---|---|---|
| F1 | 1 (owner answer) | `ARCHEUS_V2_ASSISTANT_LAYER.md:160-161`: "What A1 is needed for: only for a *spoken* barge-in ("stop" said aloud)." | `owner-answers-r59.md:8`: "OPEN-PV4-BARGEIN: key or button only (rec). Spoken stop during playback is dropped; S3 and layer doc line 180 get rewritten." Index `owner-decisions-index.md:540` ANSWERED. Still OPEN: index `:165` XR8-Q2 blocks "V2-A1 spoken barge-in (`ARCHEUS_V2_ASSISTANT_LAYER.md:159-161`)". | Rewrite `:160-161` to match r59:8 (owner-decided; plan edit, not this card). Close XR8-Q2 as moot. |
| F2 | 1, 4 (owner answer; backlog status vs delivered note) | `ARCHEUS_V2_ASSISTANT_LAYER.md:495`: "parked (deferrable indefinitely) (answered: Q1 to Q7 accepted, stays parked, r59:61)". | `owner-answers-r59.md:61`: "PV-12: Q1-Q7 all accepted (stays parked; ...; streaming separate decision; ...)". The note `pv12-own-call-retry-evidence-note.md:33-34` lists BREAKS: Path 2 "Owner question Q64"; Path 3 "recommend a code card, not a question". Index `:639-643` Q64 OPEN. | Status cell should say streaming is a separate, open decision (Q64, Q65). Owner rules on streaming. This is r70 item C1, still open. |
| F3 | 2 (note vs its own dated correction) | `pv12-own-call-retry-evidence-note.md:3` (dated correction fyq1195): "The Path 3 BREAKS entry narrows to these cases" (EOF after a chunk with finish_reason and no [DONE]; body with no data lines). | `pv12-own-call-retry-evidence-note.md:34` (body, not dated): "a clean EOF before `[DONE]` finishes as a normal reply. Rule says raised." | Narrow `:34` to the two cases of `:3`, or mark `:34` superseded. No owner choice needed (note says the fix is cheap). |
| F4 | 2, 3 (licence status of one item) | Register `2026-12-v2-licence-register.md:61`: row 13 Silero "CLEAR (was CONFLICT; A0a:87, A0a:134)". Layer `:78` (dated, fyq1110): "settled: MIT, licence register row 13 CLEAR". Layer `:78` cites register `:59` for row 13, but row 13 is at `:61` (`:59` is row 11). | Index `:242` CON-C05 (OPEN): "Replace the V2 `:249` text with the register status: 'Silero VAD v6 (model licence CONFLICT, register row 13)'", cites register `:55`. Also OPEN: index `:194` LIC-G3 Q6, `:227` PV1-Q11, `:385` PV2R-Q5. | Close CON-C05 and PV2R-Q5 as superseded by register row 13. Keep only the PyPI 6.3 build-tag part of PV1-Q11 open (layer `:78` says so). Owner confirms. |
| F5 | 2, 3 (open item treated as answered in one place) | Index `:570` (section 2.33, row 48, ANSWERED): "Q-A1-9 sidecar own Python environment (sugg)". Source `owner-answers-r59.md:48` says the same words. | Layer `:76` "Which onnxruntime the sidecar pins is owner Q-A1-9"; layer `:714` "Q-A1-9, onnxruntime version ... before A1" (section 12, OPEN); readiness `a1-readiness.md:51` and `:93` "Version to adopt is Q-A1-9 (owner)"; `v2-py310-wheels-check.md:40`. | Owner says whether "own Python environment" settles the onnxruntime version. If not, index `:570` must show the version part OPEN. |
| F6 | 3 (open in index, decided in note) | Index `:381` PV2R-Q1 "Status: OPEN" (XR-4 "after the A0a report"); index `:384` PV2R-Q4 "Status: OPEN" (raw audio kept?). | Index `:43` V2-XR4 "Decided by owner ... placement A, no raw-audio retention"; index `:555` item 6 ANSWERED; `pv2-voice-capture-vad-stt-design-note.md:14`: "PV2R-Q1 and PV2R-Q4 are decided by these answers." | Mark PV2R-Q1 and PV2R-Q4 answered by `owner-answers-r59.md:43` item 6. |
| F7 | 3 (open in index, decided in note; cite) | Index `:410` PV5-Q2 "Status: open. Release reporting is unverified." and `:416` R65F-05 "Status: open" (rec: "Hold only"). R65F-05 cites layer `:187`, `:189`. | `pv5-tray-hotkey-design-note.md:96`: "PV5-Q2. ... Decided: hold to talk (owner-answers-r59.md:49, the PV-5 line, 'Q5 hold')." Index `:599` F967-Q4 ANSWERED. Layer `:191`: "the hotkey opens push-to-talk capture only while the key is held or pressed" (the words are at `:191`, not `:187`/`:189`, which hold "a client of existing reads" and "no Core change"). | Owner confirms the r59:49 "Q5 hold" mapping to PV5-Q2. Then close PV5-Q2 and R65F-05; amend layer `:191` to "held" (ADR-0050 §2). Fix R65F-05 cite to `:191`. |
| F8 | 1, 3 (owner accepted; open question re-opened) | Index `:631` Q58 (OPEN): "Keep open question 6 as written ... and drop the reason unless the author can cite it." | Index `:582` row 66 (ANSWERED): "PV-27 Q1 to Q7 accepted"; layer `:510` PV-27 row: "questions accepted". Index `:596` F967-Q1 agrees PV-27 answered. | Owner confirms whether the accepted open question 6 (with its reason) stands. If yes, Q58 is a citation fix only (`commands.py:239`) and the reason-removal part is dropped. |
| F9 | 4 (backlog status vs delivered answer) | Layer section 12 `:704` XR-9 "before the first component adoption"; `:705` XR-4 "before A1, after A0a"; `:706` XR-8 "before A2, after A0b"; `:701` XR-7 "before A1 (or now, if V1)". Heading `:697` "Decisions still waiting for the user". | Layer `:77` (row 12) "XR-7 (ANSWERED (b), r59:43)"; `:80` (row 15) "XR-8 (ANSWERED, r59:60 Q-A2-8)"; `:83` (row 18) "answered: uniform gate (a), r59:43 item 5"; `:485` PV-2 row "XR-4 (answered), XR-9 (answered)"; index `:21-23` and `:554-556`. | Move the four rows out of "waiting", or annotate each with its answer (r59:43 items 5, 6, 7; r59:60). Next card or owner edit. |
| F10 | 4 (index internal) | Index `:573` (section 2.33, row 53, ANSWERED): "Mapping to the PV-14 question ids not done". Rows `:494`, `:496`, `:497` PV14R-Q4, Q6, Q7 "Status: OPEN". | Index `:600` F967-Q5: "ANSWERED in r59:53; mapping still to do ... so OPEN until the owner maps them". | Row 53 status: "text answered; mapping OPEN (F967-Q5)". |
| F11 | 1 (owner answer Q78 vs restored rows) | `owner-answers-r60.md` Q78: "the two V2 rows the owner-decisions index cites: re-add them (rec) ... C6 and S16 stay open." | Layer `:721` (12b intro) restores three rows, including `:726` "`Task` has no claim and no lease" (S15), "the third row added by fyq1216". Index `:4` lists only `:764` and `:766` as REMOVED. | Owner confirms S15 restoration (not in Q78's words). |
| F12 | 2 (index quote vs git) | Index `:4` and `:173` (S16): the removed `:766` row "says `independent_code` waits". | `git show 77c84b83:docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line 766: "`Task` has no `verify_command` or `review_gate`" (no `independent_code` text). Layer `:721` says the same. | Correct index `:4` and the S16 wording (index file, owner or next card). The S16 question itself is unchanged. |

Stale cites seen (not fixed here): layer `:78` cites register `:59` for row 13 (row 13 is `:61`; the cite sits in a dated paragraph, so not re-anchored); index `:242` cites register `:55` for row 13; index `:416` cites layer `:187`, `:189` for "held or pressed" (text is at `:191`).

## 3. Owner items (one recommendation each)

1. PV-12 streaming (Q64, Q65; F2, F3): recommendation: decide Q64 as option (b) (SSE error event on a mid-stream failure, as the gateway does), and make the plan cell say streaming is open until then.
2. Silero licence (F4): recommendation: close CON-C05 and PV2R-Q5 as CLEAR per register row 13; keep the PyPI 6.3 tag open only.
3. Q-A1-9 (F5): recommendation: state whether "own Python environment" picks the onnxruntime version; if not, reopen the version part in index row 48.
4. XR-4 follow-ups PV2R-Q1 and PV2R-Q4 (F6): recommendation: mark both answered by `owner-answers-r59.md:43` item 6.
5. Hold to talk (F7): recommendation: confirm the r59:49 "Q5 hold" mapping; then amend layer `:191` to "held" and close PV5-Q2 and R65F-05.
6. PV-27 open question 6 (F8): recommendation: keep the accepted wording with its reason; Q58 becomes a citation fix to `commands.py:239`.
7. Section 12 (F9): recommendation: move XR-4, XR-7, XR-8 and XR-9 to an answered list, each with its r59 line.
8. Q78 scope (F11, F12): recommendation: confirm the S15 restoration, and correct index `:4` and `:173` to the `verify_command` / `review_gate` text that `77c84b83:766` holds.
9. Spoken barge-in (F1): recommendation: rewrite layer `:160-161` per r59:8 and close XR8-Q2 as moot.

## 4. Gates

- `cite_check.py` after this card: see the line in section 5 (filled after the run). Expected: OK 282, REANCHORED 45, MOVED 4, GONE 1, unchanged, because no existing note was edited and the new note's cites are checked in the same run.
- Tests: `py D:/Archeus/.collab/testlock.py -- py -m pytest -q -p no:cacheprovider tests/v2_research`, `OMP_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`, new `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR` in the scratch folder: `206 passed in 9.85s`. Log: `C:\windows\TEMP\claude\5e57ddcea4c1c25c\6c343f6d-e3cb-4b8a-b479-f055457484bc\scratchpad\fyq1247\green-v2research.log`. No new failures against `D:\Archeus\.collab\runs\known-failures-base-r60.md`.
- Not run: `tests/v1/contract`, `tests/v1/design` (no entities, routes, schemas, card types or clients changed).

## 5. What was edited and not read

- Edited: this note only (new file). No existing note, index, layer document, register, code or test changed. No cite was re-anchored (the cites needing it sit in dated paragraphs or are owner rows, so they are listed in F-section stale cites instead).
- Not read: the rest of the 37 changed V2 notes, beyond the rows named in the findings. The `pv14-telemetry-off-verification-design-note.md` line 113 says XR-9 option (a) is one "the owner has not decided", while its line 18 says ANSWERED; that note did not change since round 70, so it is outside this round (observed only).
- Not checked: the owner-questions file `owner-questions-r55.md` (only the cited lines of the index rows).

## 6. Deviations and denials

- Deviation: this card's brief allows the one new file under `docs/research/**`, which the common rules otherwise forbid. Used for that file only.
- Denials: none. No network request. No push, no amend, no stash, no kill. No file deleted.
