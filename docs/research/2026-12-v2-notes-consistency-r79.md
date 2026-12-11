# V2 notes consistency audit, round 79 (card fyq1426, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are number re-anchors only (41 cite numbers on 36 lines, 9 notes; each carries a `was :N` annotation) and one STALE marker (pv13 line 7, the GONE row). No claim was reworded. Contradictions are listed in section 4 and not edited.

## 1. Base and scope

Base: worktree `D:/archeus-worktrees/pv20-fyq1426`, branch `pv20-fyq1426`, from `6556d298` (staging head of the origin V2 import). HEAD checked as `6556d298` before editing (not stale).

Notes in scope (20): the docs that `git show --stat 6556d298` lists (all under `docs/research/`).

Several of these notes pin their line numbers to other commits in their own header: pv27 `21d791fc` (and `98d97520`), pv5 and pv2 `be16fcdb`, pv14 `ba10c79a`, pv16 `c01d6093`, pv12 `647e632c`, p6 `c1c08722` (pv20-int35), adr `f0fd3639`, external-research `0a2a3af`, pv13 section `21d791fc`, seam-checks two columns (cb36290f and int35 `8498994c`). The re-anchored numbers below are numbers at the worktree HEAD, as the checker reads them. The "was :N" annotation is the number the note carried before this round. Headers were not edited. See section 3 (deviations) and section 6 (item 2).

Method: `tools/v2_research/cite_check.py` run as is (`py -3`, rc 0, reads only), over the 20 files, before and after the edits. Each MOVED and GONE row was classified:
- re-anchored: identifier and sentence claim opened at HEAD; the new span holds the same claim;
- held: cite right where it is (the tool guessed a wrong identifier, or the span sits inside another def, or the cite is right at the commit the note labels, checked with `git show <commit>:<path>`);
- STALE: GONE with a marker.

The identifier was taken from the sentence, not from the tool's guess (r78 section 6 item 3).

## 2. Counts

Same 20 files, same tool, before and after the edits.

| class | before edit (632 rows) | after edit (634 rows) |
|---|---|---|
| total rows | 632 | 634 |
| checked (not dated echo) | 602 | 604 |
| OK | 156 | 189 |
| REANCHORED (dated paragraph, new anchor OK) | 0 | 0 |
| MOVED | 60 | 25 |
| GONE | 1 | 1 (STALE marker added, tool still reports the row) |
| WEAK | 385 | 389 |
| UNRESOLVED | 30 | 30 |

Of the 60 MOVED rows before: 41 were re-anchored (section 3) and 19 were not edited (seam-checks table 15, p6:25, pv16:46 and :144, pv2:139; all held, section 3). After the edit, 35 of the re-anchored rows are OK or WEAK, and 6 are still MOVED because the tool's identifier guess is wrong (cite verified). The 25 MOVED rows left = the 19 unedited held rows + those 6.

The row set changed by two in total: the STALE text and the "was" annotations add cites the tool picks up (broker_listener.py:33, mxc_heartbeat.py:23, launch.py:113, commands.py:207-211), and a few rows of the before list no longer appear. The cause was not traced.

## 3. Re-anchored, stale, held

Re-anchored (41 numbers; new number at HEAD, opened in the code):

external-research:330 (Message, no modality): `entities.py:587-603` to `:746-762`.

pv12:136 (ResourcePolicy): `entities.py:1638` to `:1755`. The existing `[STALE: re-check, was :1472 ...]` marker is kept.

pv14 (config.py, claude_sessions/config.py where the note says so):
- :30 `otel_env()` def `:1523` to `:1632`;
- :31 `OTEL_LOG_USER_PROMPTS=1` docstring `:1533` to `:1642`;
- :37 `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` inside provider_env `:1625` to `:1734`;
- :64 `account_env` def `:1092` to `:1164`;
- :66 `ANTHROPIC_AUTH_TOKEN` in provider_env `:1624` to `:1733`;
- :77 `otel_env()` return `{}` `:1542` to `:1651`;
- :115 `otel_env` `:1523` to `:1632`;
- :116 flag in provider_env `:1625` to `:1734`.

pv16:33 `view = QWebEngineView()` in gui_qt.py `:242` to `:290`.

pv2:
- :40 `class Message` `entities.py:698` to `:746`;
- :41 `post_message` in conversation.py `:82` to `:134`, and the route `routes.py:855` to `:879`;
- :173 Message max 10 000 chars (`_MAX_LEN`) `entities.py:698` to `:750`.

pv27:
- :23 `branch_now` ... `serve_hook` call `manager.py:697-711` to `:806-820`;
- :41 `tick` `manager.py:155` to `:187`;
- :43 `serve_hook` def `executions.py:984` to `:1285`;
- :48 `observe` `resources.py:204` to `:303`;
- :49 `set_resource_policy` `resources.py:143` to `:200`;
- :56 `tick` (the sentence's cite is the tick line; the tool guessed `_hooks`) `manager.py:155` to `:187`;
- :78 event write in `_hook_answer` `executions.py:1117-1118` to `:1421-1422`;
- :94 `git_branch` read `manager.py:697-699` to `:806-808`, and `serve_hook` `executions.py:984` to `:1285`;
- :95 `_hook_answer(..., 'deny', ...)` `executions.py:1032` to `:1336`;
- :120 ResourcePolicy header `entities.py:1644-1647` to `:1755-1758`;
- :177 ResourcePolicy `entities.py:1644` to `:1755`;
- :192 allocation check in `_check` `entities.py:1667-1668` to `:1781-1782`.

pv5:
- :32 `attention_items()` `routes.py:669` to `:686`, and the route row `routes.py:1317` to `:1406`;
- :77 `Page(profile, view)` `gui_qt.py:242` to `:291`;
- :260 `estop` confirm `gui_qt.py:275-282` to `:326-333`.

adr:
- :28 pause/resume/cancel dispatch `conversation.py:232-233` to `:357-358`;
- :30 `confirm_by_message` `conversation.py:280-287` to `:427-435`;
- :31 `decide_by_message` `conversation.py:125-138` to `:228-241`, and `Message` `entities.py:697-711` to `:746-760`;
- :72 `decide_by_message` `conversation.py:125` to `:228`.

speech-threat-model:
- :30 Message `entities.py:587-603` to `:746-762`;
- :60 decision read from text `conversation.py:138-146` to `:241-249`, and Message `entities.py:587-603` to `:746-762`;
- :62 verb check in `confirm_by_message` `conversation.py:286-287` to `:434-435`.

Stale (GONE, one marker):
- pv13 line 7, `broker.py:18-21` (sentence: `HOST = '127.0.0.1'`). `HOST` is not in `archeus/node/broker.py`. Lines 18-21 are now the module docstring on the MXC transport (one loopback listener per grant, each connection attested at accept), so the sentence's claim holds. `HOST = '127.0.0.1'` is at `archeus/node/broker_listener.py:33`. Marker added in the r78 format; the number was not kept as a claim.

Held (MOVED by the tool, cite right, not re-anchored):
- Edited but still flagged, cite verified at the new line (the tool's identifier guess is wrong): pv14:37 and :116 (span inside `provider_env` def 1699), pv14:77 (inside `otel_env` def 1632), pv27:56 (tick line; tool guessed `_hooks`), pv27:192 (inside `ResourcePolicy._check`, the tool guessed the class), speech:60 entities (Message; tool guessed `decision`).
- p6:25 `broker_listener.py:6-12`: the attestation text ("each accepted connection is attested ... closed unread") is at lines 6-12. The tool guessed `HOST`.
- pv16:46 and :144 and seam-checks:45 `auth.py:8-10`: the docstring "the one plaintext copy at rest is `run/local-token`" is at lines 8-10. The tool guessed `LOCAL_SCOPES`.
- pv2:139 `conversation.py:381` (`apply_intent`): the note says "code on branch pv20-int35". At `8498994c` line 381 is `def apply_intent`. Held at that branch; HEAD has it at 556.
- seam-checks 2026-12-v2-seam-checks.md, 15 MOVED rows (lines 29, 30, 34 x3, 41 x3, 44 x4, 45, 46, 78). The table has two commit-labelled columns: cb36290f and int35 (`8498994c`). Each cite was checked at its labelled commit with `git show`: `routes.py:669` (int35 `attention_items`), `routes.py:1179` (int35 status route), `gui_qt.py:242` (int35 `page = Page(profile, view)`), `sse.py:6` and `_page` at 149 (int35), `schemas.py:806/1090/1116` and CLARIFY, `auth.py:8-10` (both columns), `conversation.py:227-265` (cb36290f), `entities.py:587-603` (cb36290f `class Message`). All hold at their labelled commit. Not re-anchored to HEAD: that would overwrite the column meaning. Owner decision (section 6 item 2).

## 4. Claims the code contradicts (listed, not edited)

1. adr:30 and speech:62: "requires `p.verb == 'stop'` to confirm a stop card". At HEAD `conversation.py:435` accepts four verbs (`stop`, `cancel`, `pause`, `resume`); cards are matched by type at `:439`; the version test for non-stop verbs is at `:449`; the stop-only branch is `:464`. The claim is narrower than the code. Not reworded.
2. adr:30: "Its pause and cancel calls are at `:296-299`". At HEAD `:296-299` is the `_reply` helper (def at 296). Not flagged by the tool; not edited.
3. adr:72: "`confirm_by_message` (`:280`)". HEAD def is at 427. Not flagged; not edited.
4. adr:31: "(`decision=p.verb`, `:138`)". HEAD `decision=p.verb` is at 241. Not flagged; not edited.
5. pv27:41: "`:604` `_watch` calls `self._hooks(e, p, disarmed)`". HEAD `_watch` def is 668, the call is at 678. Not flagged; not edited.
6. pv27:120: "`:1638` `BUDGET_KEYS`". HEAD `BUDGET_KEYS` is at 1749. Not flagged; not edited.
7. pv27:94: "passes it into `X.serve_hook` as `host=`". Neither `serve_hook` (1285-1286) nor the call in `manager.py` (816-820) has a `host` parameter. The sentence describes the proposed host reading, so this is not a contradiction of current code; recorded for the owner.
8. pv14:37 existing marker: "the old cite `:1418-1423` is now `launch_presets` at :1417". HEAD `launch_presets` is at 1526. Record drift; marker text kept.
9. pv16:46: "`auth.py:25-27` (`LOCAL_SCOPES = SCOPES`)". HEAD `LOCAL_SCOPES` is at 29 (`auth.py:27-29` span). Not flagged; not edited.
10. pv13:7: the claim "one attested loopback listener per grant" holds at `broker.py:18-20` (docstring). Only the `HOST` identifier is gone from `broker.py`; see the STALE marker.

## 5. Not checked

- The 389 WEAK and 30 UNRESOLVED rows of the 20 notes, except the cites named in sections 3 and 4.
- Unflagged cites on the edited lines, for example pv14:30 `:1365`, pv14:115 `:284` and `launch.py:57`, pv14:116 `launch.py:113` and `plan_execute.py:465`, pv27:43 `:997-1000`, `:1002`, `:1006-1009`, pv2:139 `_new_work` (:475) and `_continue` (:510). Not re-opened.
- The seam-checks table at its own commits beyond the cites named in section 3 (row content not re-audited).
- The code at each note's own header base (other than the seam-checks columns and pv2:139's branch).
- Licence and external-research rows (no code cite changed beyond line 330).

## 6. Tool findings and decisions for the owner

1. Wrong identifier from the sentence's guess in the checker: 6 re-anchored rows are still reported MOVED with a wrong identifier (pv14:37, :77, :116; pv27:56, :192; speech:60). A span inside another def is reported as moved to that def. Same class as r78 section 6 items 2 and 3.
2. Base-labelled notes. The checker compares every cite to the worktree HEAD. For notes that pin another commit in their header, a MOVED flag is a base difference, not staleness. This round re-anchored numbers in those notes to HEAD (the header bases were not edited), so those notes now mix bases. The seam-checks table was not re-anchored because its columns name two commits. Owner decision (Q145): keep the HEAD re-anchors with the "was :N" trail, or re-pin each note to one base. Until decided, read the notes' own header base before trusting a number.
3. The checker reports auth.py:8-10 and broker_listener.py:6-12 as MOVED because the guessed identifier is not in the cited span. Held.
4. The r78 note has no false-MOVED list in section 5 (section 5 is "Not checked"); the list is in section 6 items 1-4. Used section 6.

## 7. Denials

None. No tool call was denied or blocked by a hook.
