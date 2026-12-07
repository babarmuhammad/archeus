Applied in fyq716: R65F-07, R65F-08, R65F-10 to R65F-27; open: R65F-01 to R65F-06 (index sections 2.25 and 2.26), R65F-09 (carried, left), R65F-28 (R63-10 is now indexed in section 2.28; R63-11 to R63-16 are applied to notes, not indexed rows).

# V2 notes consistency audit, round 65 (pv20-fyq711)

Citation check 2026-12-07 (fyq1126): GONE: archeus/node/local.py:1570 (quote 'node.run_confined_check': never in file history); archeus/cli/tui/present.py:95 (quote 'hit. The no-TTS claim holds: the only prose hits a': never in file history); archeus/cli/tui/screens.py:275 (quote 'hit. The no-TTS claim holds: the only prose hits a': never in file history); archeus/core/application/grammar.py:14 (quote 'hit. The no-TTS claim holds: the only prose hits a': never in file history); archeus/core/verification/evidence.py:183 (quote 'evidence.changes_check': never in file history).

Status: DRAFT. Research note, docs only. No product code, no tests, no build, no network. No existing file edited.
Nothing here authorises a V2 production phase or a push.

File name: the plain name `2026-12-v2-notes-consistency-r65.md` already exists on base `aa725635` (round 65 of card pv20-fyq657, 102 lines), so this audit takes the suffix `-fyq711`. Finding ids use `R65F-` for the same reason (`R65-` ids are already used there).

Base: branch `pv20-fyq711` at `aa725635`, equal to the card base (not stale). Worktree `D:/archeus-worktrees/pv20-fyq711`. Cites were opened on this base. The notes were written on other bases (`3d7b8a74`, `dd306a96`, `982e2bfa`, `21f3494c`, `f16e48fd`); a cite that no longer holds here is STALE.

## Scope and method

- Read in full: PV-4, PV-5, PV-15, PV-26 and PV-28 task-fields design notes; ADR-0050; ADR-0054.
- Read in part: V2 document lines 104, 155-198, 421, 483-507, 643; owner index sections 2.18, 2.21, 2.24 to 2.28; r63 sections 1 and 5 (layout).
- ADR-0054: none of the five notes cites it or names MXC, PSEC, loopback or `proxy_url` (grep, no hits). The one place a note leans on the Windows execution boundary is the confined route (R65F-08).
- Severity key (the card's): HIGH = a note would lead a builder to violate an ADR or an owner ruling. MEDIUM = two notes, or a note and the V2 spec, disagree. LOW = stale cite, wrong pointer or wording. No finding is HIGH.
- Code cites: population 179 code-cite tokens in the five notes (about 90 distinct). Section 4 lists 60 checked. Not an even sample: the 60 were chosen to cover every finding and each note's main claims, so the rest are mostly repeats or cites in the same functions. About 30 distinct code cites were not opened. Doc cites (V2, ADR, index, research notes) are checked in the findings where they are used and are not counted in section 4.

## 1. Findings

| id | notes involved | what contradicts | evidence (file:line) | suggested fix | severity |
|---|---|---|---|---|---|
| R65F-01 | PV-4 section 1 and V2-A2 boundary against PV-15 and V2-A3b | PV-4 brings Attention text into speech output (in scope), then lists spoken Attention as out of scope. Neither PV-4 nor V2-A2 has an opt-in or default-off rule. V2-A3b says opt-in. A PV-4 builder may speak Attention by default. The opt-in rule is V2 text, not an ADR or a recorded owner ruling, so MEDIUM. Becomes HIGH if the owner confirms the opt-in for all Attention speech. | `pv4:16`, `pv4:26`; V2 `:163`; V2 `:195`, `:197`; `pv15:19`, `:80` | PV-4 `:16`: drop "and Attention text", or write "Attention text speaks only under the PV-15 opt-in (V2:195), default off". Same change in V2 `:163`. | MEDIUM |
| R65F-02 | V2-A2 against PV-5 and PV-4 | The spec says a key or button interrupt does not need A1, so an input stops playback. PV-5 limits the hotkey to opening capture. No note says which input stops playback. | V2 `:160`; `pv5:57-58`, `:78`; `pv4:42` (F10); `pv4` section 1 silent | PV-4 section 1: name the interrupt trigger (key or button stops playback client-side, ADR-0050 section 4). PV-5 section 4: allow the hotkey to stop playback, or the owner amends V2 `:160`. | MEDIUM |
| R65F-03 | PV-5 against PV-4 half-duplex | A hold-to-talk press during playback opens capture, while PV-4 says the microphone is muted while speaking (A1 present). Neither note sets the rule. | `pv5:78`; `pv4:18`, `:72` | PV-5 section 5: add `hotkey_press_during_playback_keeps_microphone_closed`. PV-4 section 4: cross-cite it. | MEDIUM |
| R65F-04 | PV-15 against PV-5 and V2 `:180`, `:187` | PV-15 says the tray reads `/v1/status` only, then polls `/v1/attention` and treats the tray event poll as the new-item feed. It never says which process speaks Attention. | `pv15:25`, `:45`, `:119-120`, `:136`; `pv5:53-54`, `:113-115`; V2 `:180`, `:187` | PV-15 section 1: name the speaking process. If it is a separate observe-only reader (PV-5 Q5), list `GET /v1/attention` in that reader's scope. If it is the tray, the owner changes V2 `:180`. | MEDIUM |
| R65F-05 | PV-5 Q2 against the V2 spec | PV-5 says hold to talk only (ADR-0050 section 2). V2-A3a says "held or pressed", which allows toggle. | `pv5:93-94`; V2 `:187`, `:189`; `ADR-0050.md:33-34` | Owner amends V2 `:187`, `:189` to "held", or records that ADR-0050 section 2 governs. | MEDIUM |
| R65F-06 | PV-15 dedup against PV-4 interrupt and queue | No rule for an item cut off mid-phrase (announced or not). No queue order between a card read aloud and an Attention announcement. PV-4 keeps the partial on interrupt. | `pv15:85`, `:105-110`; `pv4:82`, `:16` | PV-15 Q5: a cut-off announcement counts as announced; Attention waits behind the active utterance. Owner to confirm. | MEDIUM |
| R65F-07 | PV-28 status against its own questions | Section 3 calls the `verify_commands` pin "Decided"; section 9 and the index list it as a recommendation, open. | `pv28:61`; `pv28:141`; index PV28-Q2 row (index line 65) | `pv28:61`: "Decided" becomes "Proposed (PV28-Q2)". | MEDIUM |
| R65F-08 | PV-28 against ADR-0054 | PV-28 builds the guarded-mission rule on the confined route. The route runs `Isolation.run_confined` through `node.run_confined_check` (`archeus/node/local.py:1570`). ADR-0054 replaces the Windows execution boundary (MXC to native AppContainer). PV-28 cites no ADR-0054. UNVERIFIED: whether `Isolation.run_confined` uses the MXC path today. | `pv28:86`, `:105-109`; `worker.py:233`, `:274-289`; `local.py:1570`; `ADR-0054.md:21-29` | PV-28 section 5: say the guarded rule lives in Core and does not depend on the boundary, and cite ADR-0054 as the owner of the boundary. | MEDIUM |
| R65F-09 | PV-26 against itself (carried) | An invalid model answer leaves the mission in REVIEWING (section 3b), while PV26-Q3 and PV26-Q9 send it to changes_requested. Same conflict as R63-05, still open. | `pv26:119-120`; `pv26:157`, `:163`; index line 437 | As R63-05 (owner choice). Not repeated here. | MEDIUM (carried) |
| R65F-10 | PV-15 against ADR-0050 Consequences | PV-15 proposes a Core-side entry timestamp for speech. ADR-0050 lists only the message field and capability words as Core additions. Section 10 forbids speech runs in Core, not a timestamp. | `pv15:124`; `ADR-0050.md:110-111`, `:65-66` | PV-15 section 7: mark the timestamp as an owner decision outside ADR-0050 Consequences. The client-side first-poll (PV-15 Q5) stays the default. | LOW |
| R65F-11 | PV-5 scope against V2 prerequisites | V2 says the push-to-talk hotkey needs A1. PV-5 never states that its hotkey build waits for A1. | V2 `:181`, `:643`; `pv5:28` | PV-5 section 1: add "the hotkey build waits for V2-A1 (V2:181)". | LOW |
| R65F-12 | PV-28 against PV-26 | PV-28 defers `independent_code` until `reviewer.py` is read in full. PV-26 read it: `independent` is stored and gated by nothing (PV26-N1). | `pv28:62`, `:143`; `pv26:41-51`, `:148` | PV-28 section 3: cite PV-26 section 2b and PV26-N1. The owner decides enforcement. | LOW |
| R65F-13 | PV-5 cite | Readiness rule 3 is V2 `:104`. Line 103 is rule 2. | `pv5:9` | Change to line 104. | LOW |
| R65F-14 | PV-5 and seam audit cite | `archeus/api/routes.py:1196` is a comment. The `/v1/status` route is at `:1197`. | `pv5:39`; `docs/research/2026-12-v2-seam-audit.md:50` | Change to `:1197` in both. | LOW |
| R65F-15 | PV-4 cite | "A0b reported" is V2 `:158`. Line 157 is Decisions. | `pv4:35` (F3) | Change to `:158`. | LOW |
| R65F-16 | PV-4 fact table | F16 is cited (section 7 Q1; index PV4-Q1 "Note basis F16") but not defined. Section 2 goes F15 to F17. | `pv4:101`; `pv4:47-48`; index line 388 | Add F16 (the owner-index recommendation) or drop the cite. | LOW |
| R65F-17 | PV-4 fact F18 | `archeus/core/redact.py:97` is a redaction regex. The file has no `sentence`, `tts` or `barge` hit. The no-TTS claim holds: the only prose hits are `archeus/cli/tui/present.py:95`, `archeus/cli/tui/screens.py:275`, `archeus/core/application/grammar.py:14`, `archeus/core/knowledge/passes.py:93`. | `pv4:49` | Replace the cite with the grep result. | LOW |
| R65F-18 | PV-15 fact F11 | The kinds tuple is `attention.py:19`. Line 18 is a comment. | `pv15:42` | Change to `:19`. | LOW |
| R65F-19 | PV-15 fact F20 | Path missing: the file is `archeus/infra/db/writer.py:237`. | `pv15:51` | Add the path. | LOW |
| R65F-20 | PV-26 cite | `evidence.changes_check` is defined at `archeus/core/verification/evidence.py:183`. Lines 177-191 are the tail of another function. | `pv26:110`, `:162` | Change to `:183`. | LOW |
| R65F-21 | PV-26 cite | `weakening_check` is `evidence.py:339-377`. The cited span starts six lines early. | `pv26:75`, `:183` | Change to `:339-377`. | LOW |
| R65F-22 | PV-26 cites into local.py | `git_numstat` is at `archeus/node/local.py:1412`, not `:1394-1404`. `git_file` is at `:1425`, not `:1407` (1407 is `git_is_ancestor`). | `pv26:59`, `:93` | Change to `:1412` and `:1425`. | LOW |
| R65F-23 | PV-28 cites into local.py | `git_is_ancestor` is defined at `archeus/node/local.py:1407`, not `:1389`. Its only call inside local.py is at `:1303`. `:1285` is `return h.hexdigest()`. | `pv28:54`, `:104` | Change to `:1407` and `:1303`. | LOW |
| R65F-24 | Index row R63-05 | `:191` and `:193` are the test names `test_empty_mission_diff_fails_changes_present` and `test_failing_core_item_never_reaches_review`. The outcome tests are at `:192` and `:194`. | index line 437; `pv26:191`, `:193` | Change to `pv26:192`, `:194`, or to `:119-120` and `:157`. | LOW |
| R65F-25 | Index rows PV5-Q3, Q4, Q5 | They cite PV-5 lines 111, 101, 105. Those sit inside the text of Q5, Q2 and Q3. The questions start at 102 (Q3), 106 (Q4) and 110 (Q5). | index lines 401-403 | Change to `pv5:102`, `:106`, `:110`. | LOW |
| R65F-26 | Index rows PV26-N1 to N4 | They cite PV-26 lines 166-169. The findings sit at 167-170 (166 is blank). | index lines 290-293 | Change to `pv26:167` to `:170`. | LOW |
| R65F-27 | Index line 277 | "Rows PV26-Q1 to Q8" but section 2.18 also holds PV26-Q9 (index line 289). | index line 277 | Change to "Q1 to Q9". | LOW |
| R65F-28 | Index 2.28 | r63 has three more findings (R63-07 to R63-09, `r63:41-43`) that the index does not list. Resolved: index section 2.28 (line 433) now lists R63-01 to R63-10. | index line 429; `r63:41-43` | Add the three rows, or state in the intro that R63-07 to R63-09 are not indexed and why. | LOW |

Checked and consistent: PV-4 and PV-15 on the microphone (both say output needs no A1; the mute applies only with A1); PV-4 Q2, PV-15 Q4 and PV-5 Q1 on XR-9 (all follow V2 `:112`); PV-5 hold-to-talk against ADR-0050 section 2 (close on release, `ADR-0050.md:33-34`); PV-5 "tray reads status only" against V2 `:180`, `:187`; PV-15 "nothing spoken that the screen would not show" against ADR-0050 section 3 (`:39-40`); PV-15 "proactive speech only from Attention" against ADR-0050 section 5 (`:44-45`); PV-28 and PV-26 on the review gate (`none` or `human`); PV-28 tolerant-reader rule against ADR-0050 Consequences.

## 2. Index check (sections 2.18, 2.21, 2.24 to 2.28)

- Header counts match rows: 2.18 "13 questions, 9 Q and 4 N" (PV26-Q1 to Q9, N1 to N4); 2.21 "4" (PV28-Q9 to Q12); 2.24 "4" (PV4-Q1 to Q4); 2.25 "5" (PV5-Q1 to Q5); 2.26 "6" (PV15-Q1 to Q6); 2.27 "2" (PV28T-Q9, Q10); 2.28 "6 findings" (R63-01 to R63-06, see R65F-28).
- Pointers that hold: PV4-Q1 to Q4 (`pv4:101`, `:104`, `:107`, `:110`); PV5-Q1, Q2 (`:89`, `:93`); PV15-Q1 to Q6 (`:94`, `:97`, `:100`, `:103`, `:105`, `:111`); PV26-Q1 to Q9 (`:155` to `:163`); PV28T-Q9, Q10 (`:148`, `:149`); R63-01 to R63-06 (`r63:35` to `:40`).
- Pointers that do not hold: PV5-Q3, Q4, Q5 (R65F-25); PV26-N1 to N4 (R65F-26); R63-05 (R65F-24).

## 3. What is consistent

Listed at the end of section 1. The checks cover the microphone rule, the XR-9 reading, the hold-to-talk rule against ADR-0050 section 2, the tray's read scope against V2 `:180` and `:187`, and the speech-content rule against ADR-0050 section 3.

## 4. Cite check (code cites, 60 checked)

OK = line holds and the claim matches. STALE = line moved or claim wrong (finding in brackets).

| note | cite | verdict |
|---|---|---|
| PV-4 | `archeus/core/redact.py:97` | STALE (R65F-17) |
| PV-5 | `archeus/cli/gui.py:28` (SHELL_SCOPES observe, control) | OK |
| PV-5 | `archeus/cli/gui.py:188` (POST pause-all) | OK |
| PV-5 | `archeus/cli/gui.py:215` (events read) | OK |
| PV-5 | `archeus/cli/gui.py:38` (tray event read interval) | OK |
| PV-5 | `archeus/api/routes.py:1174` (pause-all needs control) | OK |
| PV-5 | `archeus/api/routes.py:1196` (status route) | STALE, route at `:1197` (R65F-14) |
| PV-5 | `tools/probe_hotkey.py:68-69` (returns on release without closing) | OK |
| PV-5 | `tools/probe_hotkey.py:142` (toggle is the default) | OK |
| PV-5 | `pyproject.toml:81` (gui extra, PyQt6) | OK |
| PV-15 | `archeus/core/application/attention.py:1-3` (read over rows) | OK |
| PV-15 | `attention.py:18` (kinds) | STALE, `:19` (R65F-18) |
| PV-15 | `attention.py:58` (since is updated_at) | OK |
| PV-15 | `attention.py:87-88` (mission item since) | OK |
| PV-15 | `attention.py:114` (sort order) | OK |
| PV-15 | `archeus/core/application/optins.py:1-12` (ADR-0049 opt-ins, not speech) | OK |
| PV-15 | `archeus/api/routes.py:683-687` (attention route) | OK |
| PV-15 | `archeus/core/application/commands.py:487` (priority-only update) | OK |
| PV-15 | `writer.py:237` (updated_at = now) | OK, path missing (R65F-19) |
| PV-26 | `archeus/core/verification/reviewer.py:18-25` (SCHEMA) | OK |
| PV-26 | `reviewer.py:38-44` (REVIEW.md, opt-in) | OK |
| PV-26 | `reviewer.py:66-70` (check) | OK |
| PV-26 | `reviewer.py:139-147` (independent) | OK |
| PV-26 | `archeus/core/calls.py:141-162` (retry loop) | OK |
| PV-26 | `archeus/core/verification/worker.py:612-615` (review call, no_tools) | OK |
| PV-26 | `worker.py:181-188` (_review_due) | OK |
| PV-26 | `worker.py:585-632` (_review, by name) | OK |
| PV-26 | `worker.py:597-598` (git_file of REVIEW.md) | OK |
| PV-26 | `worker.py:565` (run_commands at head) | OK |
| PV-26 | `archeus/core/application/verification.py:41` (REVIEW_CALL_ATTEMPTS) | OK |
| PV-26 | `archeus/core/application/commands.py:536-545` (accept) | OK |
| PV-26 | `archeus/core/verification/evidence.py:177-191` (changes_check) | STALE, `:183` (R65F-20) |
| PV-26 | `evidence.py:333-369` (weakening advisory) | STALE, `:339-377` (R65F-21) |
| PV-26 | `archeus/core/knowledge/passes.py:347-349` (review findings into lessons) | OK |
| PV-26 | `archeus/node/local.py:1394-1404` (git_numstat) | STALE, `:1412` (R65F-22) |
| PV-26 | `archeus/node/local.py:1407` (git_file) | STALE, git_file at `:1425` (R65F-22) |
| PV-26 | `archeus/core/domain/guards.py:220-225` (replan_budget_exhausted) | OK |
| PV-26 | `archeus/core/domain/states.py:107-108` (verified, verification_failed) | OK |
| PV-28 | `archeus/core/domain/entities.py:1050-1053` (_FROZEN) | OK |
| PV-28 | `entities.py:1079` (Task.acceptance; the check field is on the criterion, `:778`) | OK |
| PV-28 | `entities.py:218-221` (unknown keys raise) | OK |
| PV-28 | `archeus/core/application/executions.py:270-272` (commit id check) | OK |
| PV-28 | `executions.py:286-289` (seed changed, binding) | OK |
| PV-28 | `executions.py:323-345` (seed_base and refuse) | OK |
| PV-28 | `archeus/core/application/work.py:324` (dispatch_task) | OK |
| PV-28 | `work.py:348` (router.route) | OK |
| PV-28 | `work.py:377` (new_execution) | OK |
| PV-28 | `work.py:95-96` (insert, execution.intent) | OK |
| PV-28 | `archeus/core/planning/validate.py:178` (problems) | OK |
| PV-28 | `validate.py:263-274` (digest and filters) | OK |
| PV-28 | `archeus/core/execution/manager.py:384-387` (prepare_process seed) | OK |
| PV-28 | `manager.py:566-582` (_seeded, resolve_base) | OK |
| PV-28 | `archeus/core/verification/worker.py:47` (_HUMAN) | OK |
| PV-28 | `worker.py:225` (commands read in _verify_task) | OK |
| PV-28 | `worker.py:233`, `:274-289` (confined route, guarded only) | OK (mechanism: R65F-08) |
| PV-28 | `worker.py:413`, `:421` (_retry reads commands) | OK |
| PV-28 | `worker.py:242`, `:246` (commands withheld; generic_human) | OK |
| PV-28 | `worker.py:484` (git_is_ancestor merge check, not a base check) | OK |
| PV-28 | `archeus/node/local.py:1389` (git_is_ancestor) | STALE, `:1407` (R65F-23) |
| PV-28 | `archeus/node/local.py:1285` (calls it) | STALE, call at `:1303` (R65F-23) |

Not opened in this pass: PV-28 `worker.py:210`; PV-26 section 2a table rows; PV-28 `events.py:37-39` and `0002_work.sql:23-36` (file and events exist); the V2 `:296-312` table in PV-4 F14.

## 5. Not done

- No note edited. No code, test or network call. No push.
- Index R63-07 to R63-09 are not checked beyond the absence noted in R65F-28.
- The grep claims in PV-4 F18 and PV-15 F18 were run as whole-word and case-insensitive searches over the archeus tree, not read module by module.
