# PV-3 / XR-7: `Message.modality` and engine provenance (design note)

Status: DRAFT for owner decision. Owner answers of 2026-12-02 (O1 to O8 in §7) are marked DECIDED; the rest is not decided. It answers the design questions behind XR-7 (timing) and PV-3 (the field), and it gives the code facts that the threat model's decisions D1 and D2 depend on.

Tags: **PINNED (file:line)** = read in the code or docs at the stated line in this tree (branch `archeus-v1-rearchitecture`, commit `5a0433f1`, read 2026-12-02). **INFERRED** = reasoning from pinned facts. **UNKNOWN** = not checked.

Related: `ARCHEUS_V2_ASSISTANT_LAYER.md` (A1, XR-7, PV-3 rows); `2026-12-v2-speech-threat-model-draft.md` (T1, T3, T9, D1, D2); `2026-12-v2-adr-amendment-proposals.md` (Part 1, §4a); ADR-0042 §7; ADR-0050 §2, §4, §9.

---

## 1. Question

Core must be able to refuse a voice-origin message for:

- approvals (`approve` / `reject` with a card's `decision` object),
- stop confirmations (`stop` with a `confirm` object),
- and, per proposal 1 §4a, any mission-changing voice verb.

ADR-0042 §7 and ADR-0050 §2 say an approval or a destructive confirmation is "never accepted by voice alone". ADR-0050 §9 says a voice message records its modality with the engine and version. Today Core has neither field (PINNED: `archeus/core/domain/entities.py:698`, `Message` has no modality or engine field).

## 2. Facts that change the scope

### 2.1 The message path is one path for every author

- `archeus/core/application/conversation.py:66-76` (`_message`) writes every `Message` row and its `message.created` event. Payload: author, conversation_id, in_reply_to, cards (no text) (PINNED, :73-75).
- `conversation.py:82` (`post_message`) is the user-turn command. Its signature takes `actor, text, conversation_id, in_reply_to` only (PINNED).
- `archeus/api/routes.py:855-883` (the route) dispatches on the body: `confirm` → `confirm_by_message` (:863-867); no `decision` → plain `post_message` (:868-871); `decision` → `decide_by_message` after the `approve` scope check (:872-878).
- A second user-turn writer is the clarification route: `archeus/api/routes.py:891` (`clarify_intent`, route at :1281, scope `control`) calls `post_message` at :903 with the text of the answer. Its body schema `CLARIFY` (`archeus/api/schemas.py:1129`) is closed and has no voice field. The `choice` form instead calls `conversations.choose` (`conversation.py:593`), which applies a challenge's recorded reading as new work and writes no message (PINNED). So user rows have three writers: the message route, the clarify text form, and the internal calls in `decide_by_message` (:134 [STALE: re-check, not re-pinned after the def moved to :132]) and `confirm_by_message` (:294).

### 2.2 Grammar verbs from a voice message act at once, not only through cards

- Every user message is read by the intent worker: `archeus/core/missions/intent.py:111-129` (`read`). It calls `grammar.resolve` (:123) and, on a hit, `apply_control` (:129). No modality check is on this path (PINNED).
- `conversation.py:227` (`apply_control`): `pause`, `resume`, `cancel` call the mission machine directly (`_mission_verb`, :246-247). `use` / `dont_use` write directives (:249-255). `pause_all` / `resume_all` (:267-268) and `reprioritise` (:272-273) also write directly. Only `estop` and `stop_running` ask for a card (:256-262) (PINNED).
- So a spoken "cancel <mission>" would change mission state with no card. Threat model T3 covers only the spoken "stop"; the same gap applies to every mission verb. **Enforcement cannot sit only in `decide_by_message` and `confirm_by_message`.** (INFERRED from the above; the threat model does not name it.)

### 2.3 A bare voice "approve" is already inert

- `apply_control` binds no card to a bare `approve` / `reject` and answers "use the card" (`conversation.py:235-245`, PINNED). The risk is the `decision` object (`routes.py:872-883`), which needs the card's `action_hash` (`:874-878` route args) and the `approve` scope (`:872-873`).
- So the voice-origin check that matters for approvals sits on the `decision` and `confirm` objects, in Core.

### 2.4 Storage: body JSON, no migration needed for new fields

- `archeus/infra/db/rows.py:1-7` and `:88-105`: an entity table holds `id`, the promoted columns (those named in `PRAGMA table_info`), row metadata, and `body` (all other fields as JSON). A new field goes into `body` with no SQL change; it is read back with its dataclass default when a row predates it (PINNED).
- The `messages` table (`archeus/infra/db/migrations/0006_conversation.sql:22-33`) promotes `id, conversation_id, author, in_reply_to`; `text` and `cards` are in `body`. So `modality` and the engine fields need no migration unless we want SQL filtering or an index.
- ALTER-based migrations have precedent: `0007_planning.sql:16-17`, `0009_resources.sql:54-57`, `0012_account_protection.sql:13`. Migrations are forward-only, one transaction each (`archeus/infra/db/migrate.py:1-14`).
- `Device.origin` (Core's record of the registration path) is body-stored too (`entities.py:221`, no column in `0001_init.sql:21-31`). A new `Device` field needs no migration either.

### 2.5 The request body is closed; the response is open

- `archeus/core/domain/shapes.py:72`: a request object rejects unknown keys ("is not a known field") unless the schema says `open`. `POST_MESSAGE` (`archeus/api/schemas.py:1116`) is closed. So a client cannot send `modality` or an engine block until the schema names it. Old clients are not affected by adding optional fields.
- `Message` in the response schema is `open: True` (`schemas.py:806-816`), so the new fields show up in reads once they exist on the entity. `queries.view` (`archeus/core/application/queries.py:52`) returns `entity.to_dict()`, so reads need no change.

### 2.6 Who the request is: the trust anchor

- The request principal comes from the bearer token: `archeus/api/server.py:282-292` (`authenticate`) returns `principal_id`, `device_id`, `scopes` and `origin` (`cred['device_origin']`). `queries.py:158-170` (`credential`) reads the device row and returns `entities.Device.origin` (PINNED). The scope check is the one dispatch point for authenticated routes: `server.py:520-527` (`route.scope not in self.principal['scopes']` → 403 `scope_required`), before any handler runs (PINNED).
- Scopes: `archeus/api/auth.py:25` `SCOPES = observe, control, approve, admin`; `:27` `LOCAL_SCOPES = SCOPES`; `:30` launch devices get `observe` only; `:36` paired devices may get `observe, control, approve`.
- The local token is registered with every scope as a `tui` device (`archeus/core/runtime.py:603-605`, PINNED). Its holder can post anything. A client cannot prove "typed" through the local token; any process that reads `run/local-token` (a plaintext file, `auth.py:10`) is the same principal.
- `Device.platform` is client-declared and "for display only" (`entities.py:298-302` docstring, D5). `Device.origin` is Core-recorded and the only registration fact a security decision reads (same docstring). This is the pattern to follow.
- `auth.py:89-90` defines the request origin classes `user / execution / verifier / undetermined`, attested from the peer (`server.py:219`, `attest` at :272). Modality is a second, separate axis; it does not replace this.

**Conclusion (INFERRED):** the client body cannot be the trust anchor for "typed". A client can always send "typed". The anchor has to be a Core-recorded fact about the device principal (a new `Device.input`), with the local token and any token a speech component could hold treated as typed-capable and kept away from voice code (threat model D3, T5, T13).

## 3. Proposed design

### 3.1 Fields and allowed values

| Field | Where | Allowed values | Set by | Rule |
|---|---|---|---|---|
| `Message.modality` | `Message` (body JSON) | `null`, `"typed"`, `"voice"` | Core, from §3.2 | `null` for `archeus` and `system` authors and for rows written before this change. Set for every new `user` row. |
| `Message.stt_engine` | `Message` | `null` or non-empty string, max 64 chars | Core, from the claim | `null` unless `modality == "voice"`. Required when voice. |
| `Message.stt_version` | `Message` | `null` or non-empty string, max 64 chars | as above | Required when voice (ADR-0050 §9: engine and version). |
| `Message.stt_model` | `Message` | `null` or non-empty string, max 128 chars | as above | Optional when voice (owner question O4). |
| `Device.input` | `Device` (body JSON) | `"typed"` (default), `"voice"` | Core, at registration only | Never read from a request. A `voice` device may not hold `approve` or `admin` (Core refuses at mint/pair). Its `control` scope still reaches the mission routes, so §3.3 adds a route allowlist at the dispatch point. |

Invariants (checked in `Message._check`, `entities.py:716`, and by a migration test):

- `modality == "voice"` ⇔ `stt_engine` and `stt_version` are both set.
- `modality == "typed"` ⇒ all three `stt_*` are null.
- `modality` is non-null only when `author == "user"` or the row predates the change (null).

Strings are free text (the engine name is not an enum), so the `stt_*` values are a label, not a proof. Core records what the voice device claims; it cannot prove the engine ran. This is INFERRED from the trust model in §2.6 and matches ADR-0050 §9's "provenance".

### 3.2 Who sets modality (the rule that makes "typed" unforgeable from a voice device)

Effective modality, computed by one helper that both user-turn routes call (the message route `routes.py:855` and the clarify text form `routes.py:891`, §2.1), from the authenticated device and the body, then passed to `post_message`:

1. If the device's `input` is `voice`, the message is `voice`. Its body must carry a `voice` block (engine, version, optional model), else 400.
2. Else if the body carries a `voice` block, the message is `voice` (a typed-kind device may claim voice; that is the safe direction).
3. Else the message is `typed`.

The body may not claim `"typed"`. A typed-kind device can therefore only be wrong in one direction: a speech path running inside a typed-kind device that sends no `voice` block is recorded as typed. That residual case is the risk in §6; the mitigation is that speech code never runs with a typed-kind credential (a testable rule, threat model T13 and D3).

The clarify route applies the same rule to its text form. Its `choice` form is refused for a `voice` device with 403 `voice_origin_refused`, because `choose` (`conversation.py:593`) applies a challenge's recorded reading as new work: a spoken "proceed" would be a mission-changing voice verb (§3.3).

### 3.3 Where refusals are enforced (Core, not the route or the client)

All refusals happen in `archeus/core/application/conversation.py`, before any write, on the stamped value:

- `decide_by_message` (`conversation.py:132-151`): refuse when the new message is `voice` (before `post_message` at :134 [STALE: re-check, the def is now :132; the post_message call line is not re-pinned]). Error: a refusal that the route maps to 403 with a new reason, e.g. `voice_origin_refused` (name is a proposal).
- `confirm_by_message` (`:294`): refuse when `voice`. Insert the check before the `parse` / verb test at :300-302, or right after `post_message` at :308. Choose one; the point is that no row is written.
- `apply_control` (`:227`) and the intent path (`intent.py:123-129`): for a `voice` message, the mission-changing verbs (`pause`, `resume`, `cancel`, `stop_running`, `pause_all`, `resume_all`, `reprioritise`, `use`, `dont_use`) are not applied. O3 is DECIDED as option B (§7): the mission-changing verbs take the card form from A1. Earlier text: Option A in §7 answered them with a card-or-typed reply; option B allowed the proposal §4a form. Read-only verbs (`status`, `why`) and questions to the brain are unaffected. `estop` already only asks.
- The grammar itself (`grammar.py:53`, `parse`) stays pure. Proposal 1 §4a says it is not changed (PINNED in the proposal, §1.4).
- **Voice devices and routes (closes a gap in the scope rule).** A voice device keeps the `control` scope, because the message route needs it (§3.1 refuses only `approve` and `admin`). `control` also covers direct mission routes that call the mission commands with no message involved: `POST /v1/missions` (`routes.py:1146`, route table; handler `create_mission` at :162-166), `pause` (:1056), `resume` (:1058), `start` (:1061), `pause-all` and `resume-all` (:1064, :1066), `reprioritize` (:1068), `stop` (:1158) [STALE: re-check, only the mission-create route is re-pinned; the other route lines are old and not re-verified]. The handlers call the commands directly (e.g. `pause_mission`). So a voice-input device gets a route allowlist, checked once at the dispatch point after the scope check (`server.py:520-527`), not in each handler. The allowlist is: observe-scope routes (reads); `POST /v1/conversations/{id}/messages` with a `voice` block; `POST /v1/intents/{id}/clarify` with `text` only. Every other route returns 403 `voice_route_refused` before the handler runs. It is default-deny: a new route is closed to voice until a reviewed change adds it. `Device.input` reaches the dispatch point through `queries.credential` (§3.4).
- **Resource directives (closes a gap in the brain path).** `use` and `dont_use` from the grammar (`apply_control`, `conversation.py:249-255`) and the resource directive from the brain (resolved at `:391` and `:405`, applied through `_commit` and `_directive_alone` [STALE: re-check, `_commit` call now :413, `_directive_alone` call now :410; :391 and :405 not re-pinned]) all end in one function, `directive()` (`conversation.py:776`), which writes `resource_preferences` and emits `mission.updated` (line not re-pinned). The check goes at the top of `directive()`: when `msg.modality != "typed"`, write nothing and reply that the directive must be typed (on a card or in typed text). `resolve_directive` (`:744`) only resolves and writes nothing, so it needs no check. The tests in §9 must show that a grammar phrasing and an equivalent brain phrasing are refused the same way (INFERRED that one check at `directive()` covers both; the tests prove it).
- **Brain mission intents (closes a gap in the brain path; Codex review of v2 voice, finding 1).** PINNED (code on branch `pv20-int35`): `apply_intent` (`conversation.py:381`) sends `new_work` to `_new_work` (`:475`) and `continue_work` to `_continue` (`:510`, requirements update at :513). `intent.py:158` calls `apply_intent` for every user message, with no modality check (§2.2). The check goes at the top of `apply_intent`, before `_commit` (`:415`): when `msg.modality != "typed"` and the kind is `new_work` or `continue_work`, write nothing until the owner taps a confirm card that Core proposes (DECIDED 2026-12-02, OPEN-PV2-MISSIONGATE, PV-2 §4.2). Earlier text: write nothing and reply that the request must be typed. The reply form (refuse or card) is OPEN-PV2-MISSIONGATE in PV-2 §4.2. Question kinds keep their path through `_answer`.

### 3.4 Where values are written

- `_message` (`conversation.py:66-76`): gains `modality` and the `stt_*` fields; passes them to `entities.Message`.
- `post_message` (`:82`): gains `modality` and `stt` parameters as keywords. `modality` is required, with no default: a `None` default would let an unstamped user row be written (§2.1 names three writers, and each must pass a stamp). `_message` refuses an `author == "user"` row whose `modality` is `None`. V1 test callers are updated in the same commit: `tests/v1/integration/test_directives.py:34, :163` and `tests/v1/integration/test_intent.py:39, :76, :342, :343` pass `modality="typed"`.
- `clarify_intent` (`routes.py:891`) and the route allowlist (§3.3): the route passes the stamp computed by the §3.2 helper into `post_message` at :903; the `choice` form is refused for voice before `choose` runs.
- `message.created` payload (`:73-75`): add `modality` (no engine text needed). Optional (O6).
- `queries.credential` (`queries.py:158-170`): add `device_input` next to `device_origin`, so the route gets the device kind without a second read. INFERRED one-line change.

## 4. Migration

Recommended: **M1, no SQL migration.** The fields live in `body` (§2.4). Old rows read as null. The schema version stays 18 [STALE: re-check, migration 0019_route_decision_source.sql now exists at pv20-int35 head, so the version is past 18], and `tests/v1/integration/test_db_schema.py:136` (`== 18`) keeps passing.

Alternative **M2**: migration `0019_message_provenance.sql` [STALE: re-check, number 0019 is now taken by `0019_route_decision_source.sql`] with `ALTER TABLE messages ADD COLUMN modality TEXT CHECK (modality IN ('typed','voice'))` plus three `stt_*` columns, following `0007_planning.sql:16-17`. That promotes the fields (queryable, CHECK at the database). Cost: `test_db_schema.py:136` moves to 19 and the migration test must cover rows that predate it. Choose M2 only if we need SQL filtering of voice rows; the threat-model test can read `json_extract(body, '$.modality')` under M1.

`Device.input` is body-stored under either option (M1-style), so it needs no migration.

Existing devices: V1 has no voice input (INFERRED: no `voice`/`stt`/`modality` code under `archeus/`, grep 2026-12-02), so a missing `Device.input` reads as `typed`, which is true for every V1 device.

## 5. API, schema and client regeneration

- `schemas.py:1129` (`CLARIFY`, closed like `POST_MESSAGE`): add the same optional nullable `voice` object for the `text` form. The `choice` form takes no `voice` block and is refused for a voice device (§3.3).
- `archeus/api/schemas.py:806-816` (`Message` response): add `modality`, `stt_engine`, `stt_version`, `stt_model` as nullable. Keep `required` unchanged (old rows lack them).
- `schemas.py:1116` (`POST_MESSAGE`): add an optional nullable `voice` object `{engine, version, model?}`. Because the body is closed (`shapes.py:72`), this is required before any client sends it.
- `schemas.py:817` (`MessagePosted`): no change.
- Generated outputs, all from `tools/gen_api_docs.py` (PINNED :27-29, :326): `docs/api.md`, `docs/architecture/api-reference.md`, `clients/app/src/api/generated.ts` (its `Message` interface at :673-683 is open, `[field: string]: unknown`). Regenerate and commit all three. Checked by `tests/test_parity_gate.py:249-257`, `tests/v1/contract/test_api_generated.py` and `tests/v1/design/test_design_gates.py:31`.
- CLI (`archeus/cli/_api.py:341`) and the SPA send typed text; no code change for them.
- Attention: `archeus/core/application/attention.py` builds items from approvals, missions and so on, and does not read `Message` rows (INFERRED; grep found no message reference). Approval cards are written by `approval_card` (`conversation.py:116`) as `archeus` messages, so their modality is null.

## 6. Risks

1. **Residual forgery.** A speech path inside a typed-kind device, sending no `voice` block, is recorded as typed. Mitigation: §3.2 rule plus a test that the speech component's credential is `input: voice` (or has no credential at all). Not fully enforceable if the SPA captures voice in-page (A1 option B, XR-4). Owner decision O2.
2. **Local token.** Any process reading `run/local-token` is typed. Keep speech code out of its reach (threat model D3, `auth.py:10`).
3. **Grammar gap.** §2.2: voice mission verbs act at once today. Missing this blocks more than stop.
4. **Legacy nulls.** Old user rows have null modality. The decision path never reads old rows (it posts a new message), so null cannot authorise anything. Keep the check "modality must be `typed`" (fail closed), not "modality must not be `voice`".
5. **`stt_*` spoofing.** Free-text provenance from a claim. Label only; do not use it in any authority decision.
6. **Scope creep.** `Device.input` and the grammar gate are not in XR-7's wording ("the field plus provenance, nothing else"). Both are needed for D1. Record them as part of PV-3.
7. **ADR wording.** ADR-0042 §7 and ADR-0050 §2 say "by voice alone". That reads as "voice plus typed" would be allowed. Threat model D1 proposes "never". The ADR text must match (O1).
8. **Test pin churn.** Regenerated docs and the schema version test move with every schema edit (§5, §4).

## 7. Owner decisions

- **O1. XR-7 timing:** DECIDED 2026-12-02: (b), with V2-A1 (matches rec). Earlier text: (a) nullable field now in V1, or (b) with V2-A1. Recommendation: (b). Under (b) nothing lands in V1.
- **O2. Trust anchor:** DECIDED 2026-12-02: `Device.input` plus the separate voice-only device rule (matches rec). Follow-up: how a voice-only device is registered is open (PV-2 Q-A1-7, Q-A1-8). Earlier text: accept `Device.input` (Core-recorded device kind, §3.2) as the anchor, with the local token counted as typed and kept out of speech code. Or require a separate voice-only device for every voice path (including any browser capture). Recommendation: `Device.input` plus the separate-device rule.
- **O3. Voice mission verbs:** DECIDED 2026-12-02: option B, the card form from A1 (differs from rec A). Follow-up: the ADR-0050 §4 text (PV-4 Q-A2-11) and ADR amendment §1.6 Q1 still say option A; they must be checked against this answer (index, C12). Earlier text: Option A: no mission-changing verb from voice until a later decision (recommended now, per proposal 1 §1.6). Option B: the `command <verb> mission <ref>` card form of proposal 1 §4a, from A1 onward.
- **O4. `stt_model`:** DECIDED by the owner 2026-12-02: keep stt_model, optional (the note gave no recommendation). Earlier text: keep it optional, or drop it (ADR-0050 §9 names engine and version only).
- **O5. Refusal wording:** DECIDED by the owner 2026-12-02: a 403 with reason voice_origin_refused for decisions and confirms (the note gave no recommendation). Follow-up: the reply text for refused mission verbs is not answered (INFERRED: only the reason code was answered). Earlier text: a 403 with reason `voice_origin_refused` for decisions and confirms; what the card/typed reply says for refused mission verbs.
- **O6. Event payload:** DECIDED by the owner 2026-12-02: add modality to the message.created payload, for a voice badge (matches rec). Earlier text: add `modality` to `message.created` (recommended, for a voice badge), or keep events unchanged.
- **O7. Storage:** DECIDED by the owner 2026-12-02: M1, body JSON; no migration 0019 (matches rec). Earlier text: M1 (body JSON, recommended) or M2 (promoted columns, migration 0019).
- **O8. ADR text:** DECIDED by the owner 2026-12-02: amend ADR-0042 §7 and ADR-0050 §2 to "never by voice alone" (owner wording), together with proposal 1; a confirm card needs a tap (matches option B of O3). Follow-up: the owner wording differs from the "never by voice" in this line (INFERRED); the ADR text and proposal 1 must use the owner wording. Layer doc line 772 still says "never by voice" and is not edited here. Earlier text: amend ADR-0042 §7 and ADR-0050 §2 from "by voice alone" to "never by voice" (threat model D1), together with proposal 1.

## 8. Order of work

0. Owner answers O1-O8. The threat model's D1/D2 status follows from O2 and O3.
1. ADR text (O8) and proposal 1 §4a accepted or changed. Docs only.
2. Core: entity fields and `_check` invariants (`entities.py:698-722`), `Device.input` with its scope rule (`entities.py:297`, class `Device`), `queries.credential` (`queries.py:158-170`). Unit tests only; no route.
3. Core: `_message` / `post_message` parameters (`conversation.py:66-82`); refusals in `decide_by_message`, `confirm_by_message`, `apply_control`, `apply_intent` (brain `new_work` / `continue_work`), and the check at the top of `directive()` (`conversation.py:776`) (§3.3). Integration tests, no speech code.
4. Route: effective-modality helper (§3.2) used by the message route and the clarify text form; `voice` block in `POST_MESSAGE` and `CLARIFY`; the clarify `choice` refusal for voice; the voice route allowlist at the dispatch point (`server.py:520-527`, §3.3); `Message` response schema (§5). Regenerate the three generated outputs in one commit with the schema change.
5. Migration only if M2 is chosen (§4).
6. Speech device component (PV-2) posts voice messages with the `voice` block. Only after steps 2-4 are merged and tested.
7. Acceptance run (§9), then the A1 gate in `ARCHEUS_V2_ASSISTANT_LAYER.md`.

Nothing in V1 is required first, under option (b). Under option (a), step 2 and step 4's schema half can land in V1 with no writer; the refusals still wait for voice.

## 9. Acceptance tests

1. Core: a `Message` with `modality="voice"` and `stt_engine` null is refused by the entity (invariant).
2. Core: a `typed` message carries all `stt_*` null; a `voice` message without `stt_version` is refused.
3. Route: a `voice` device posting text with no `voice` block gets 400.
4. Route: a body `modality: "typed"` is refused (not a known field, or explicit 400 per O5).
5. Route: a `voice` device token cannot be minted or paired with `approve` or `admin` scope.
6. Decision: a `decision` object from a `voice` message (text "approve", valid card hash) is refused with the reason, and no approval row or `message.created` for a decision is written. (Extends `tests/v1/integration/test_chat_approve.py`.)
7. Confirm: a `confirm` object from a `voice` message ("stop", stop card) is refused; mission state unchanged.
8. Grammar: a `voice` message reading "cancel <mission>" or "pause all" changes no mission row and writes no directive (option A). Typed "cancel <mission>" unchanged (regression for proposal 1 §1.5, test 2).
9. Read: a typed message from a typed device returns `modality: "typed"`, engine fields null; a pre-change row returns `modality: null`.
10. Migration (M1): reading a pre-change `messages` row with no `modality` key succeeds and returns null. Under M2, the schema version test reads 19 and the migration runs on a copy of a version-18 database.
11. Generated files: `tools/gen_api_docs.py` output equals the committed `docs/api.md`, `api-reference.md`, `generated.ts`.
12. Threat model T1 and T9 tests (`2026-12-v2-speech-threat-model-draft.md` §4) pass as written.
13. Negative: nothing under `archeus/core/` imports a speech module (threat model T12).
14. Route, direct request: a voice device's token sent straight to each control route (`POST /v1/missions`, `pause`, `resume`, `start`, `pause-all`, `resume-all`, `reprioritize`, `stop`, no message posted) gets 403 `voice_route_refused`; mission rows and events are unchanged. The same requests from a typed device with `control` still succeed (regression).
15. Route, clarify: a voice device's `POST /v1/intents/{id}/clarify` with `choice: "proceed"` gets 403 and `conversations.choose` writes no work; with `text` and a `voice` block it writes a `voice` user row with its stt fields; with `text` and no `voice` block it gets 400. A body with a `modality` key is refused by the closed `CLARIFY` schema.
16. Writers: after each user-turn route (message, clarify text, decide, confirm), no `author == "user"` row has `modality` null (the `_message` check, §3.4).
17. Directive, grammar path: a voice message "use <resource> for <mission>" (and "don't use") writes no `resource_preferences` change and no `mission.updated` event. The same text typed applies (regression for the existing directive tests in `test_directives.py`).
18. Directive, brain path: a voice message whose brain answer carries a `resource_directive` (mission scope, and standing scope through `_directive_alone`) writes nothing; the equivalent typed message applies. Same for a voice clarification answer that would become a directive.
19. Brain mission intent, voice: a voice message the brain reads as `new_work` writes no mission row and no `mission.updated` event until the owner taps the confirm card (PV-2 §4.2, O3 option B); the same text typed creates the mission (regression).
20. Brain mission intent, voice: a voice message the brain reads as `continue_work` (requirements or constraints) leaves the target mission's requirements and constraints unchanged until the owner taps the confirm card; the same text typed updates them.

## 10. V1 tests that pin the current shape

- `tests/v1/unit/test_domain.py:114-115` (`Message` fixture) and `:192` (name list): new optional fields with defaults keep these passing.
- `tests/v1/integration/test_db_schema.py:136`: pins schema version 18. Changes only under M2.
- `tests/v1/unit/test_api_structure.py:81-85`: names `req.api.authorization.decide_by_message` in an allow list. A signature change does not break it (it pins names); re-check if the function moves.
- `tests/v1/integration/test_directives.py:34, :163` and `tests/v1/integration/test_intent.py:39, :76, :342, :343`: direct `post_message` callers; they gain `modality="typed"` (§3.4).
- `tests/v1/integration/test_chat_approve.py:51-120`: the typed decision flow, wrong-hash and missing-scope cases. The voice refusal test goes here.
- `tests/v1/integration/test_intent.py` (control verbs, i18) and `tests/v1/integration/test_chat_verbs.py`: grammar paths that option A changes for voice only.
- `tests/v1/integration/test_cwrite.py:123-124, 205-222`: reads `message.created` events; adding a payload key is safe.
- `tests/v1/unit/test_t144_event_surfaces.py:93`: builds a `message_id` payload; not checked in full (UNKNOWN whether it compares the whole payload).
- Generated-file checks: `tests/test_parity_gate.py:249-257`, `tests/v1/contract/test_api_generated.py`, `tests/v1/design/test_design_gates.py:31`.

## 11. Citation corrections found while writing

The threat model (`2026-12-v2-speech-threat-model-draft.md`) cites line numbers from an older tree (its header says `archeus-int34`). Against this tree:

| Threat model cite | Actual in this tree | Note |
|---|---|---|
| `conversation.py:296-299` (T3) | `:286-287` (parse and stop-verb check) | Fixed in this commit. `:296-297` is the intent write; `:298-299` is the cancel reason. |
| `entities.py:697-711` (`Message`, A-7, T9) | `:587-613` | Stale. |
| `routes.py:851-880` (A-1, T1, T5) | `:792-826` (`post_message` route) | Stale. |
| `grammar.py:152-163` (T3) | `:142-153` (bare `stop` in a paused thread: `cancel`) | Stale. |
| `conversation.py:290-299` (A-1) | `:280-307` (`confirm_by_message`) | Stale range. |
| `conversation.py:132-146` (A-1, sources) and `:138-146` (T1) | `:125-151` (`decide_by_message`) | Stale range. |

Only the `:296-299` cite is changed by this commit, as requested. The other rows are left for the owner to approve, since they are in a threat-model draft under review.
