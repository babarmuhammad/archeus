# V2 chat confirmations under voice: which words would confirm, and the V1 seam first

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- MOVED: `archeus/core/domain/entities.py:699-715` (`Message`, no modality field): now class `Message` at `archeus/core/domain/entities.py:746`; no `modality` hit in that file.
- MOVED: `archeus/api/schemas.py:1117-1128` (`POST_MESSAGE`, closed): now `archeus/api/schemas.py:1154`; no `open` key and no voice block in it.

Re-anchored 2026-12-08 (fyq1174), on base `51da536e`. Old text kept below. Each GONE cite was opened on that base and its identifier grepped (`git log -S` / `-G` for removals). Lines marked MOVED, CHANGED or REMOVED give the new anchor; a cite whose identifier was not in the file is a tool match error and is not listed here:
- MOVED: `archeus/core/domain/shapes.py:79-83` (the unknown-key refusal): now `:82-85`. `if name not in props:` is `:82`, `if schema.get('open'): continue` is `:83-84`, `raise Invalid(sub, 'is not a known field')` is `:85`. `:79-81` now holds the required-field check and the `sub` name, not the refusal.
- MOVED: `POST_MESSAGE` is `archeus/api/schemas.py:1144`. The cite `:1117-1128` now holds `FORGET`, `CONSOLIDATE` and `FEEDBACK`. `POST_MESSAGE` is not defined in `shapes.py`.

Re-anchored 2026-12-07 (fyq1157), on base `508373ea`. Old text kept below.
- `archeus/core/domain/shapes.py:79-83` (GONE row, note line 16, `POST_MESSAGE`): MOVED, no shift for the refusal. It is `archeus/core/domain/shapes.py:79-81` (`if schema.get('open'): continue`, then `raise Invalid(sub, 'is not a known field')` at `:81`). `POST_MESSAGE` is defined at `archeus/api/schemas.py:1132` (the note's `:1117-1128` is stale); the route is `post_message` at `archeus/api/routes.py:879`. Claim holds: unknown keys are refused. The body-key dispatch at `routes.py:872-899` was not re-read in this pass.
Re-checked 2026-12-07 (fyq1162): `routes.py:872-899` body-key dispatch: MOVED. That range now holds `list_commands` (`:875`) and the top of `post_message` (`:879`). The dispatch is at `routes.py:884` (`d = b.get('decision')`), the confirm branch `:887-892`, the plain turn `:893-898` and the decision scope check `:899-900` (`if 'approve' not in req.principal['scopes']:`). The note's `:880-882` and `:888-899` are now `:887-892` and `:884-900`. Claim holds: the body keys still pick the path (decision, confirm, else plain turn).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:699-715` -> line 743 (`Message` defined there, moved from line 699). GONE: `archeus/core/domain/shapes.py:79-83` (`POST_MESSAGE` not in the file; no removing commit).

Card: fyq806. Docs only. Code is not changed; nothing here is built.

Basis: checkout at `823324c5` (branch `pv20-fyq806`). Every `file:line` below was read at that commit. The seam audit (`docs/research/2026-12-v2-seam-audit.md`) cites `7ede114c` (pv20-int36), so its line numbers drift from these; section 3 lists the rows that need re-citing.

Rule text relied on:
- ADR-0050 §2: "An approval or destructive confirmation is never accepted by voice alone" (`docs/architecture/decisions/ADR-0050.md:32`). §2 also makes speech in a user `Message` with its input modality recorded (`:30`), and §9 requires provenance (`:62`).
- ADR-0042 §7: a voice modality "produces a user `Message` ... an approval or a destructive confirmation is never accepted by voice alone" (`docs/architecture/decisions/ADR-0042.md:55-58`).
- V2 layer, V2-A1 acceptance: "no approval or destructive confirmation is accepted by voice" (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:147`). Register row: "Approvals and destructive confirmations never by voice" DECIDED (`:526`).

## 1. Which confirm-by-word paths would accept a spoken word

Premise: V2 sends the transcript as the `text` of an ordinary `POST /v1/conversations/{id}/messages`. Nothing in V1 marks it as voice. `Message` has no modality field (`archeus/core/domain/entities.py:746-785`, was :699-715), and `POST_MESSAGE` is closed (`archeus/api/schemas.py:1159-1176`, was :1117-1128; unknown keys refused by `archeus/core/domain/shapes.py:82-85`, was :79-83). The route dispatches on body keys, not on text origin (`archeus/api/routes.py:872-899`).
Corrected 2026-12-11 (r76): `POST_MESSAGE` is at `archeus/api/schemas.py:1159` (`:1154` is `IMPORT_MEETING`; `:1117-1128` holds other shapes, not `POST_MESSAGE`). Its definition has no `open` key, so the closed claim holds. Unknown keys are refused at `archeus/core/domain/shapes.py:82-85` (`if name not in props:` at `:82`, `raise Invalid(sub, 'is not a known field')` at `:85`), not `:79-83`; `:79` is the required-key check.

| Path | Accepts a spoken word today? | Why | Rule broken | Seam needed |
|---|---|---|---|---|
| **stop** card (confirm) | **yes** | `confirm_by_message` parses the text for `stop` (`conversation.py:435-436`), needs a carried stop card (`:439-442`), skips the version check for stop (`:449`), then pauses and cancels an EXECUTING mission (`:464-466`). Route: `routes.py:880-882`. [STALE at c6ceb1bf, 2026-12-11 (fyq1427): `conversation.py:439-442` accept a carried stop, cancel, pause or resume card, not only stop; `:443-446` then need a card of the typed verb.] | ADR-0050 §2 and ADR-0042 §7: a destructive confirmation by voice. Stop cancels the mission, which "does not come back" (`conversation.py:483-484`). | Refuse voice on confirm (section 2, guard B). |
| **cancel** card (confirm) | **yes** | Same function, verb `cancel`; `based_on` version check is applied (`:331`); `cancel` at `:345`. The card text says "a cancelled mission does not come back" (`:362-363`). | ADR-0050 §2 and ADR-0042 §7. | Guard B. |
| **resume** card (confirm) | **yes** | Verb `resume` (`:317`, `:339-341`) dispatches work again. The card text says so (`:364-365`). | ADR-0050 §2 only if resume counts as an "approval" (UNVERIFIED; owner Q1). It starts execution and sits in the plan-in-force gate (`:356`), so the risk is real. | Guard B if Q1 = yes. |
| **remember** (candidate) | **no** to confirm by word. The candidate is created from words. | `_remember` makes a CANDIDATE PREFERENCE with origin explicit (`conversation.py:1204-1213`), "Confirm on the card". Confirmation is `POST /v1/knowledge/{id}/confirm` (`routes.py:1292`, `knowledge.py:88`), not a word. | None. Creation by voice is allowed: it is not an approval and it stays CANDIDATE. | None for confirm. Keep CANDIDATE on any voice-origin remember. |
| **decision** (approve or reject with card) | **yes**, if the client sends the card's `decision` object | `post_message` routes on `decision` (`routes.py:884-900`, scope check `:899`). `decide_by_message` parses the verb (`conversation.py:234-235`) and calls `decide(..., decision=p.verb)` (`:241`). The authorization wrapper reaches the same function (`authorization.py:1188-1190`). A bare spoken `approve` with no card is refused (`conversation.py:346-356`), so the exposure is the card-plus-hash path only. | ADR-0050 §2 and ADR-0042 §7 directly. Most serious item. | Guard A (refuse voice in `decide_by_message`). |
| **estop** | **asks only** | Words `emergency stop` resolve to estop (`grammar.py:30-33`, `:143-145`). `apply_control` writes no action, only a card (`conversation.py:338-363`). Confirmation is `POST /v1/estop` (`routes.py:769-771`, route at `:1342`), not words. | None. Voice can only raise the card; a person or device confirms it. | None. Log modality for the audit trail. |
| **change** (widening card, standing card) | **no** to confirm by word. The card is confirmed by a client command. | `directive` makes the card with `command` (`conversation.py:898-899`, standing `:913-920`). The TUI runs `setMissionResources` (`archeus/cli/tui/screens.py:431`). The directive gate is "your own device" (`conversation.py:827`). | None for confirm. Note the gate: a voice turn posted by the device principal passes `:827`, so it is not told apart from typed input. | None for confirm. See owner Q3 for narrowing. |

Two side notes, not in the requested list, that a later audit must not miss:
- Non-plan `pause` and `resume` written in words act at once (`conversation.py:356-374`, `missions.pause`/`resume` at `:367`). [STALE at c6ceb1bf, 2026-12-11 (fyq1427): they ask first, with a card that says "Confirm it on the card" (`conversation.py:357-363`, `:485-490`); `missions.pause`/`resume` are called only from `confirm_by_message` (`:458`).] They are not destructive, so this does not break the rule, but it is the same entry point.
- Narrowing (`don't use X`) from the words is NOT always applied at once. Three cases, in `conversation.py:867-887`: a brain-proposed narrowing always asks (`:869`); a words-forbid that blocks work asks with a change card (`:870-881`; `blocks_work` at `narrowing.py:30-41` finds a live execution of the mission on the named account, or no eligible account left; fixed 2026-12-06, card fyq819, seam S27); any other words-forbid applies at once (`:882-887`, written at `:903`). Owner ruling A-T151-Q1 (`.collab/runs/owner-answers-r52.md:425`). ADR-0042 §3 allows narrowing without a card (cite the ADR section in the audit, not verified here); owner Q3.

Summary: four paths break the rule by accepting a spoken word for a destructive or approval action: **decision (approve/reject with hash)**, **stop**, **cancel**, and, if Q1 says so, **resume**. The rest do not accept a word for confirm.

## 2. Minimal V1 seam, stated as a prerequisite (not built)

Prerequisite P-1: the modality field from the XR-7 note and PV-3 (`docs/research/2026-12-xr7-message-modality-design-note.md` section 3; `ARCHEUS_V2_ASSISTANT_LAYER.md` PV-3 row, `:482`). Add `modality` (and `engine`, `engine_version`) to `Message` (`entities.py:746-764`), set by the server, not sent by the client. The XR-7 note already rejects a body-only field for provenance (its section 3 options). A client-declared `text` modality would let a voice client lie, so the value must come from the channel or the principal (owner Q4). (see PV-3 note, Open design gaps r73-1)

Prerequisite P-2, guard in one place per entry point (not per caller):
- **Guard A**: `decide_by_message` (`conversation.py:228`, verb check `:235`) refuses approve or reject when the posted message's modality is voice. It is the core, and `authorization.py:1190` calls it too, so the guard goes here, not only in the route.
- **Guard B**: `confirm_by_message` (`conversation.py:427`, verb check `:435-436`) refuses stop, cancel and resume when the message modality is voice, before any mission write. Only one caller (`routes.py:889`), but the guard stays in the core for the same reason.
  PROPOSED (r78-3, 2026-12-11): Guard B and the P-4 refusal tests also cover pause, which confirm_by_message accepts (conversation.py:435).
- Both guards need the modality to be decided before `_intent` (`:144`, `:335`) writes anything, so a refused voice turn leaves no intent. [STALE at c6ceb1bf, 2026-12-11 (fyq1427): no `_intent` call sits at `:144` or `:335`; `_intent` is called at `:239`, `:341` and `:453`, and `confirm_by_message` writes the user message (`:451`) before its `_intent` (`:453`).]

Prerequisite P-3: the voice device needs its own principal and scopes. Today the local token holds every scope (`archeus/api/auth.py:25-27`, S6 in the audit). Without a separate principal, Guard A and B only see text, not origin. Owner Q5.

Prerequisite P-4: tests. One pin per refused path (decision, stop, cancel, resume) with a voice-origin message, and one that a typed message still confirms. Tests are not written here.

Not needed for the seam: the estop, remember and change paths (section 1), since they accept no word for confirm. The ADR-0050 §4 "spoken stop" is an interruption-free user message through the grammar (`grammar.py:152-163`), so it reaches the mission-stop ask, not the confirm.

## 3. Do the cancel and resume cards change the seam audit

Yes. The new cards are in `CARD_TYPES` (`entities.py:732-734`) and `confirm_by_message` now handles three verbs (`conversation.py:427-474`). [STALE at c6ceb1bf, 2026-12-11 (fyq1427): it handles four verbs, stop, cancel, pause and resume (`conversation.py:435`).] The audit's rows, re-cited against `823324c5`, must be touched by a later audit. Nothing is updated here.
Corrected 2026-12-10 (r75): `confirm_by_message` handles four verbs: stop, cancel, pause and resume (`archeus/core/application/conversation.py:427`, the version check at `:449` covers all but stop).

- **S5** (`POST_MESSAGE` closed; no voice block): body keys unchanged (`schemas.py:1159-1176`), so the row still holds; re-cite and add the modality/guard prerequisite.
- **S7** (mission verbs act at once, no modality check): now false for `cancel` and resume-with-plan (`conversation.py:356-366`). They ask first. Re-state the row.
- **S8** (decide and confirm take the verb from text): the confirm verb set changed (`:317`, now stop/cancel/resume, not stop/cancel/pause) [STALE at c6ceb1bf, 2026-12-11 (fyq1427): `conversation.py:435` accepts stop, cancel, pause and resume, and `:457` handles pause]; the audit's cites (`:294-318`, `:301`, `:315`, `:316`) are stale. Re-cite.
- **S9** (route dispatch): `routes.py:878-882` confirm branch now covers cancel and resume too. Re-cite.
- **S10** (grammar bare `stop`): cite drifts; the stop/cancel split is unchanged in meaning (`grammar.py:162-163` region). Re-cite.
- **S11, S12** (ADR text): ADR-0050 `:30`, `:32` and ADR-0042 `:55-58` still say what the rows say. Re-cite only.
- **S3** (`Message` fields): unchanged by the cards; re-cite to `entities.py:746-764`.
- **New row needed**: the confirm path for resume and cancel by voice (section 1). No S-row covers `remember`, `change`, `estop` or `directive` narrowing.

## 4. Owner questions (one recommendation each)

1. Is resume-with-plan (card confirm) an "approval" or a "destructive confirmation" under ADR-0050 §2? **Recommend: yes**, refuse voice (Guard B). It dispatches work.
2. Confirm that stop and cancel are destructive for ADR-0050 §2. **Recommend: yes**, the card texts already say the mission "does not come back" (`conversation.py:276`, `:362`).
3. May voice narrow a mission (`don't use X`) at once without a card? **Recommend: yes, with two exceptions**, both ruled by the owner (A-T151-Q1, `.collab/runs/owner-answers-r52.md:425`) and coded at `conversation.py:867` and `narrowing.py:30-41`: (a) a forbid that hits an account used by a live execution of the mission, or leaves the mission with no eligible account, asks with a change card; (b) a brain-proposed narrowing always asks (`conversation.py:865`). Otherwise narrowing applies at once and the reply says so. Keep widening on a card (ADR-0042 §3). It is reversible.
4. Who stamps modality, and how does the server trust it? **Recommend: the server stamps it from the channel**: a separate voice device principal, never a client field.
5. Does the voice device get a token without the `approve` scope and without `control` for confirms? **Recommend: yes**, a voice principal with neither, since `LOCAL_SCOPES` is every scope today (S6) and confirm uses `control` (`routes.py:1296` [STALE at d92dc98e: LOCAL_SCOPES is now `archeus/api/auth.py:29` (was :28 at ddf39f54) (= SCOPES); routes.py has no LOCAL_SCOPES]).
6. May a voice "emergency stop" raise the card? **Recommend: yes**, ask only (section 1), the card is confirmed by a click or device call.

## 5. UNVERIFIED

- Whether ADR-0042 §7's "destructive" includes resume (Q1). Not stated in the text read.
- Whether the SPA or TUI posts the `confirm` and `decision` bodies with arbitrary text, or only the card's own words. Not read (`clients/` not inspected).
- Whether any consumer outside `schemas.py` depends on the closed `POST_MESSAGE` shape. Not checked.
- Whether a voice turn posted by the device principal is distinguishable at `conversation.py:827`. Read only; not traced through `authorization.py`.
- The ADR-0042 §3 narrowing rule (section 1 side note) was cited from the ADR text read at section 1 only, not re-read in full.
- No tests were run. Line numbers were read, not executed.
- The seam audit's source (section 13 at `77c84b83`) is not in this checkout; this note does not depend on it.

## 6. Denials and deviations

- None so far. The note writes no code, no tests, and changes no existing file.
