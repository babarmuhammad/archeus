# V2 notes: claim audit of conversation.py and the chat confirm/decide path

Card fyq1427, phase A1, kind docs. Checked at `c6ceb1bf` (worktree `D:/archeus-worktrees/pv20-fyq1427`, branch `pv20-fyq1427`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted.

## Method

1. Read `archeus/core/application/conversation.py` in full at `c6ceb1bf` (1213 lines): `post_message`, `decide_by_message`, `confirm_by_message`, `apply_control` (every verb branch), `_mission_verb`, `_start_verb`, `apply_intent`, `directive`, `_standing_card`, `follow_mission`, `_card`, `_intent`, `_message`.
2. Scope: the 12 notes under `docs/research/` that match the glob `2026-12-pv*`, `2026-12-xr*`, `2026-12-v2-*-note`, `-draft`, `-entry*` and that mention `conversation.py`, `confirm_by_message`, `decide_by_message` or the chat confirmation flow (`git grep -l`): pv2 voice capture, pv3 message modality, pv9 truncation sites, pv23 ADR draft and design note, pv24 claim-lock board, pv28 mission cards, xr7 message modality, xr8 design, v2 chat-confirm voice note, v2 A1 microphone threat entry, v2 microphone threat entry draft. Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) and `docs/architecture` were skipped as the card says.
3. For each note, every sentence in the present tense that states what conversation.py, or the chat path into it, does today was extracted (`git grep` for the code names, then the full text of each candidate). Historical records ("Re-anchored", "Citation check", "Checked ... against <sha>") are not current claims and are not verdicted.
4. Each claim was checked against the code at `c6ceb1bf`: the cited lines were opened (`sed -n`, `Read`), and the behaviour was traced through the branch that decides it. Where a claim gates the chat path and sits in another module, that module's lines were read too (routes, authorization, narrowing, grammar, auth, missions/intent, knowledge/states). Cross-module claims with no bearing on the chat path are listed under "Not checked".
5. Verdict rule. HOLDS: the behaviour the sentence states is what the code does. CONTRADICTED: the stated behaviour is not what the code does; the code line that shows it is given. UNCLEAR: the code read does not settle it. A wrong line number with a right behaviour is recorded as "cite drift" in the Claim column and is not CONTRADICTED. Proposals ("would", "should", "proposed", "recommend") are out of scope and not in the table.
6. Each CONTRADICTED row got a dated STALE marker after its sentence, in the `[STALE at <sha>, <date> (<card>): ...]` form the other notes use (the r78 note records re-anchors only and has no STALE line of its own). Nothing else was edited.

## Table

Columns: note:line | claim (short) | verdict | code line at c6ceb1bf.

| note:line | claim | verdict | code line |
|---|---|---|---|
| chat-confirm:28 | route dispatches on body keys, not text origin | HOLDS | routes.py:884, 887, 892 (cite drift: note says 872-899) |
| chat-confirm:28 | `Message` has no modality field | HOLDS | no `modality` or `voice` text anywhere in `archeus/` (grep) |
| chat-confirm:33 | `confirm_by_message` parses the text for `stop` | HOLDS | conversation.py:435-436 |
| chat-confirm:33 | needs a carried stop card (`:439-442`) | CONTRADICTED | :439-442 accept a carried stop, cancel, pause or resume card; :443-446 then require a card of the typed verb |
| chat-confirm:33 | skips the version check for stop (`:449`) | HOLDS | conversation.py:449 |
| chat-confirm:33 | then pauses and cancels an EXECUTING mission (`:464-466`) | HOLDS | conversation.py:464-466 |
| chat-confirm:33 | route at `routes.py:880-882` | HOLDS | cite drift: confirm branch routes.py:887-892, call at :889 |
| chat-confirm:33 | stop cancels; "does not come back" (`:483-484`) | HOLDS | :483-484 (cancel card text); stop card text at :379-380 |
| chat-confirm:34 | cancel: version check applied (`:331`) | HOLDS | :449 (cite drift: :331 is `Conversations.__init__`) |
| chat-confirm:34 | cancel handled at `:345` | HOLDS | :435, :466 (cite drift: :345 is `links.append`) |
| chat-confirm:34 | cancel card text at `:362-363` | HOLDS | :483-484 (cite drift) |
| chat-confirm:35 | verb resume dispatches work again (`:317`, `:339-341`) | HOLDS | :488 (text), :458 (confirm resume); cite drift |
| chat-confirm:35 | resume sits in the plan-in-force gate (`:356`) | HOLDS | :487 (cite drift: :356 is an apply_control text) |
| chat-confirm:36 | `_remember` makes a CANDIDATE PREFERENCE, origin explicit (`:1204-1213`) | UNCLEAR | :1210-1211 set PREFERENCE and origin explicit; CANDIDATE comes from the initial edge in states.py:328; how `new_item` applies it was not traced |
| chat-confirm:37 | `post_message` routes on `decision` (`routes.py:884-900`) | HOLDS | routes.py:884, :899-900 |
| chat-confirm:37 | `decide_by_message` parses the verb (`:234-235`) | HOLDS | conversation.py:233-235 |
| chat-confirm:37 | calls `decide(..., decision=p.verb)` (`:241`) | HOLDS | conversation.py:241-242 |
| chat-confirm:37 | authorization wrapper reaches the same function (`authorization.py:1188-1190`) | HOLDS | authorization.py:1188-1190 |
| chat-confirm:37 | a bare spoken approve with no card is refused (`:346-356`) | HOLDS | :346-356 write a declined reply and call no decide |
| chat-confirm:38 | estop: `apply_control` writes no action, only a card (`:338-363`) | HOLDS | :371-376 (cite drift: the estop branch is past :363) |
| chat-confirm:39 | `directive` makes the card with `command` (`:898-899`, standing `:913-920`) | HOLDS | :1071-1073, :1096-1098 (command cards); :1002, :1103, :1111-1119 (standing); cite drift |
| chat-confirm:39 | the directive gate is "your own device" (`:827`) | HOLDS | conversation.py:994-997 (cite drift: :827 is `_items`) |
| chat-confirm:39 | a voice turn posted by the device principal passes the gate | HOLDS | conversation.py:995 (kind `user_device` only) |
| chat-confirm:42 | non-plan pause and resume written in words act at once (`:356-374`, `missions.pause`/`resume` at `:367`) | CONTRADICTED | :357-363 route to `_mission_verb`, which returns a card "Confirm it on the card" (:485-490); `missions.pause`/`resume` are called only in `confirm_by_message` (:458) |
| chat-confirm:43 | three narrowing cases (`:867-887`) | HOLDS | :1028-1041 (brain :1029, blocks_work :1030, apply-at-once :1036-1041); cite drift |
| chat-confirm:45 | four paths accept a spoken word for an approval or destructive action | HOLDS | :435-436, :449, :466 (stop, cancel, resume); :346-356 and :899-903 (decision); pause is not counted, per :42 |
| chat-confirm:52 | Guard A: `decide_by_message` (`:228`, verb check `:235`); `authorization.py:1190` calls it | HOLDS | conversation.py:228, :235; authorization.py:1190 |
| chat-confirm:53 | Guard B: `confirm_by_message` (`:427`, verb check `:435-436`); one caller `routes.py:889` | HOLDS | conversation.py:427, :435-436; grep: `confirm_by_message` is called only at routes.py:889 |
| chat-confirm:55 | guards come before `_intent` (`:144`, `:335`) | CONTRADICTED | `_intent` is called at :239, :341, :453; :144 and :335 are not `_intent` calls; :451 writes the user message before :453 |
| chat-confirm:57 | the local token holds every scope (`archeus/api/auth.py:25-27`) | HOLDS | archeus/api/auth.py:27-28 (cite drift) |
| chat-confirm:65 | `confirm_by_message` handles three verbs (`:427-474`) | CONTRADICTED | :435 accepts four verbs (stop, cancel, pause, resume); :457 handles pause |
| chat-confirm:66 | four verbs; version check at `:449` covers all but stop | HOLDS | :435, :449 |
| chat-confirm:69 | S7: mission verbs ask first for cancel and resume-with-plan (`:356-366`) | HOLDS | :357-366, :482-490 |
| chat-confirm:70 | S8: confirm verb set now stop/cancel/resume, not pause | CONTRADICTED | :435 includes pause; :457-458 handle it |
| chat-confirm:71 | S9: confirm branch covers cancel and resume | HOLDS | routes.py:887-892; conversation.py:435 (cite drift: :878-882) |
| chat-confirm:80 | card texts say the mission "does not come back" (`:276`, `:362`) | HOLDS | :379-380, :483-484 (cite drift) |
| chat-confirm:81 | narrowing coded at `:867` and `narrowing.py:30-41`; brain-proposed always asks (`:865`) | HOLDS | :1028-1030; narrowing.py:30-41; cite drift |
| xr7:29 | `_message` at `:66-79`; the user path is `post_message` (`:82`) | HOLDS | :70-80 and :134 (cite drift) |
| xr7:32 | plain-turn route forwards only `text`, `conversation_id`, `in_reply_to` | CONTRADICTED | routes.py:895-896 also forward `command`; :897 forwards `homes` |
| xr7:37 | decision path reaches `decide_by_message` (`:132`); confirm reaches `confirm_by_message` (`:294`) | HOLDS | routes.py:902, authorization.py:1190, conversation.py:228; routes.py:889, conversation.py:427 (cite drift) |
| xr7:41 | decision branch checks approve scope, displayed card and step-up (`routes.py:888-894`); no modality check | HOLDS | routes.py:899-903; no modality in `archeus/` (cite drift) |
| xr7:77 | `apply_control` has no modality parameter | HOLDS | conversation.py:338 |
| xr8:87 | grammar sends a `stop` on a non-EXECUTING mission to `cancel` (`grammar.py:160-162`) | HOLDS | archeus/core/application/grammar.py:165 (cite drift) |
| xr8:88 | `cancel` acts at once with no card (`conversation.py:246-248`, `:323-333`) | CONTRADICTED | :357-363 and :482-484 ask for a card; cancel acts only on confirm, :466; :246-248 is the denied-decision reply in `decide_by_message` |
| xr8:89 | a spoken stop on a paused or planned mission would cancel it | CONTRADICTED | follows from the row above: the cancel branch asks for a card (:357-363) |
| pv23-adr:66 | `directive` terminal test returns "has ended ... nothing was changed" and writes nothing (`conversation.py:1013`) | HOLDS | conversation.py:1013-1015 |
| pv23-design:15 | same claim, same cite | HOLDS | conversation.py:1013-1015 |
| pv24:149 | `Conversations.follow_mission` (`:793-804`) is driven by `missions/intent.py:89` on COMPLETED or CANCELLED | HOLDS | conversation.py:793-804; archeus/core/missions/intent.py:88-89 |
| pv28:40 | `_card` is defined at `conversation.py:271` | HOLDS | conversation.py:271 |
| pv28:40 | `approval_card` (`:212-223`) holds the ref only | HOLDS | conversation.py:212-225, card at :223 |
| pv28:41 | mission reply card built at `:363`, `:385`, `:404`, `:472`, `:691`, `:704` | HOLDS | each of those lines builds `_card('mission', 'mission', ...)` |
| pv2:147 | the existing command stores supplied text directly as a user Message (`:186-187`) | HOLDS | conversation.py:186-187 |
| pv2:150 | the existing message command can create a mission at once (`:192-195`) | HOLDS | conversation.py:196-197 (`/mission` path; cite drift) |
| pv3:47 | `_message` builds, inserts and appends `message.created` (`:69-79`); `post_message` at `:126` | HOLDS | :70-80; post_message at :134 (cite drift) |
| pv3:48 | route reads `decision` and `confirm`; plain branch forwards `text`, `conversation_id`, `in_reply_to`, `command`; calls `conversation.post_message`; approve scope check; no other key | HOLDS | routes.py:884, :887, :895-898, :898, :899-900 (cite drift) |
| pv3:101 | `conversation.py:69` `_message` takes keyword arguments and passes them to `Message` | HOLDS | :70-71, :72-75 (cite drift) |
| pv3:102 | `message.created` payload at `:76-78` | HOLDS | :77-79 (cite drift) |
| pv3:103 | current decision branch at `routes.py:888-897` | HOLDS | routes.py:898-903 (cite drift) |
| pv3:105 | the server refuses approvals by voice origin | CONTRADICTED | no `modality` or `voice` check in `archeus/`; the decision branch checks the approve scope only (routes.py:899-903) |
| pv3:156 | `apply_control` still has no modality parameter | HOLDS | conversation.py:338 |
| pv9:127 | `conversation.py:344`, `:822`, `:1116-1125` are not counted as reply-text cuts | HOLDS | :344 `if target:`, :822 `if project_id is None:`, :1111-1125 hold no slice of reply text |
| mt-draft:35 | transcript stored as typed text in the Message body (`conversation.py:126`, `post_message`) | HOLDS | post_message :134; _message :186-187 (cite drift) |

## Counts

- Rows in the table: 62 (notes: 12 files; claims: 62 present-tense conversation/chat-path claims).
- HOLDS: 52 (of which 26 carry a cite drift note; the drift is in the Claim or Code line column).
- CONTRADICTED: 9 (each with a STALE marker in its note):
  - chat-confirm:33, chat-confirm:42, chat-confirm:55, chat-confirm:65, chat-confirm:70
  - xr7:32
  - xr8:88, xr8:89
  - pv3:105
- UNCLEAR: 1 (chat-confirm:36, the CANDIDATE state of a `_remember` item).

## CONTRADICTED rows (detail)

1. chat-confirm:33, "needs a carried stop card". Code: conversation.py:439-442 accept any carried stop, cancel, pause or resume card; :443-446 then match the typed verb.
2. chat-confirm:42, "non-plan pause and resume written in words act at once". Code: conversation.py:357-363 send these to `_mission_verb`, which asks with a card (:485-490); `missions.pause`/`resume` run only in `confirm_by_message` (:458).
3. chat-confirm:55, "guards come before `_intent` (`:144`, `:335`)". Code: `_intent` calls are at :239, :341, :453; :451 writes the user message before the confirm-path `_intent`.
4. chat-confirm:65, "handles three verbs". Code: conversation.py:435 accepts four.
5. chat-confirm:70, "confirm verb set now stop/cancel/resume, not pause". Code: :435 includes pause; :457 handles it.
6. xr7:32, "forwards only text, conversation_id and in_reply_to". Code: routes.py:895-896 also forward `command`.
7. xr8:88, "cancel then acts at once with no card". Code: conversation.py:357-363 and :482-484 ask for a card; cancel runs only on confirm (:466).
8. xr8:89, "a spoken stop on a paused or planned mission would cancel it". Follows from 7; the grammar's `cancel` for a non-EXECUTING mission (grammar.py:165) asks for a card.
9. pv3:105, "the server refuses approvals by voice origin". No modality or voice check exists in `archeus/`.

## Deviations and observations

- Scope reading: the card names "every sentence that states what the code does today" in the in-scope notes. I took the claims that concern conversation.py and the chat confirm/decide path, including the route and authorization lines that feed it. Claims about other modules that do not touch that path are listed under "Not checked", not verdicted.
- Cite drift is frequent (26 HOLDS rows). I did not mark it, because the brief allows markers only for CONTRADICTED claims. The drift is visible in the Claim column of each row.
- Observation (not a verdict): conversation.py has two text slices that pv9 does not list. `:840` (`title[:120]` in `_mission`) and `:1211` (`text[:200]` in `_remember`). pv9 cites `:344`, `:822` and `:1116-1125` only. The pv9 claim as written holds; the omission is for the owner.
- Observation: chat-confirm:55 says the guards should sit before `_intent`. On the confirm path the user message is already written (`:451`) before `_intent` (`:453`), so a guard at `_intent` would not stop the message row. This is for the proposal, not a verdict.
- The chat-confirm note's section 3 correction at line 66 (r75) already says "four verbs". The sentence at line 65 still said "three". The STALE marker sits after line 65 and does not replace the r75 line.
- The card and its verdicts are at `c6ceb1bf`. Line numbers were read from that commit; no test was run and nothing was executed.

## Not checked

- Historical records: every "Re-anchored", "Citation check", "Checked ... against <sha>", "Corrected" and "was :N" sentence refers to an old base. They are record, not current claims, and were not counted.
- Proposals and decisions: sentences with "would", "should", "proposed", "PROPOSED", "Recommend", "DECIDED", "PLANNED" as a status, owner-question text. The v2 A1 microphone threat entry's Mitigation column is decisions and proposals, not code claims, so it was not verdicted beyond the rows noted above.
- Other modules, unless on the chat path: entities field lists (`entities.py:746-785`, `:732-734`), schemas and shapes (`api/schemas.py`, `core/domain/shapes.py`), rows encode/decode (`infra/db/rows.py`), executions and the stop-reason table (`core/application/executions.py`, `core/execution/manager.py`), states and transitions (`core/domain/states.py` beyond :328), writer (`infra/db/writer.py`), calls (`core/calls.py`), knowledge routes (`routes.py:1292`, `knowledge.py:88`), attention, planning and validate, the client (`clients/`, `Now.tsx`), harness base (`harnesses/base.py:291`), the grammar's estop and remember lines beyond :165.
- Seam audit (`docs/research/2026-12-v2-seam-audit.md`): not in the glob, not in scope. Its rows S5 to S10 are cited in the chat-confirm note; the rows themselves were not read.
- The cite checker script was not run (not needed for claim verdicts).
- Skipped round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) and `docs/architecture`, per the card.
- The xr7 note's `routes.py:919` clarify-path claim was not checked.
