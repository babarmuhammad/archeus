# PV-3 design note: Message.modality and engine provenance

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `POST_MESSAGE` at `archeus/api/schemas.py:1154` (was :1132).
Corrected 2026-12-10 (r75): `POST_MESSAGE` is at `archeus/api/schemas.py:1159`; `:1154` is `IMPORT_MEETING`.

Re-anchored 2026-12-08 (fyq1181), on base `a4fa52bb`. Old text kept below.
- MOVED: `archeus/core/domain/shapes.py:69-72` is the array `maxItems` check. The unlisted-key refusal that this note relies on is at `archeus/core/domain/shapes.py:82-85` (`if name not in props:` at `:82`, `raise Invalid(sub, 'is not a known field')` at `:85`). `POST_MESSAGE` is at `archeus/api/schemas.py:1144`; its `idempotency_key` is at `:1161`.

Status: **DRAFT, not accepted.** Design note and docs only. No code, no tests, no migration, no change to the layer document, the owner index or any ADR. Nothing here authorises V2-A1 or changes the PV-3 row. Base: `54a41197` (staging head), worktree `pv20-fyq1009`. Every repo fact is cited as path:line on that base. Line numbers in older notes (for example the XR-7 note) may differ by a few lines; the base is what counts here.

Abbreviations: `V2:n` = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` line n. `index:n` = `docs/research/2026-12-v2-owner-decisions-index.md` line n. `r59:n` = `.collab/runs/owner-answers-r59.md` line n (coordination folder, not in this worktree; the index cites it the same way).

## 1. What PV-3 asks

Row, `V2:486`:

> PV-3 | `Message.modality` + engine provenance | F-32 | Core domain, the messages command | V2-A1 (or V1 per XR-7) | XR-7 | no (ADR-0042 §7, ADR-0050 §9) | V2 | migration test; provenance on every voice message | blocked-decision

Register entry XR-7, `V2:401-408`: "when `Message.modality` lands, with its provenance", options (a) a V1 nullable column now, (b) with A1, recommendation (b), blocks A1.

ADR-0042 §7, `docs/architecture/decisions/ADR-0042.md:55-58`:

> A future voice modality produces a user `Message` in the same conversation (with its input modality recorded) and goes through the same grammar, intent, directive and command path; an approval or a destructive confirmation is never accepted by voice alone.

ADR-0050 §9, `docs/architecture/decisions/ADR-0050.md:62-64`:

> A voice message records its modality together with the engine and version that produced its text. The modality field and its provenance land together or not at all (XR-7 decides when).

ADR-0050 §2, `ADR-0050.md:30-32`: speech in is a user `Message` with its input modality recorded; an approval or destructive confirmation is never accepted by voice alone.

Owner answers that now bind PV-3 (the index records them; the source is r59):

- `r59:43` item 7: "XR-7 (b) with V2-A1". So XR-7 is answered, not open. The register at `V2:401` (was: OPEN) now says ANSWERED (per owner answer r59:43 item 7, applied 2026-12-11, fyq1464), and the index row at `index:550` says ANSWERED.
- `r59:43` items 8 and 9: "PV-3 O2 Device.input plus separate voice-device rule"; "PV-3 O3 option B: card to confirm from A1" (differs from the note's option A). **Decided (per owner answer r59:43, items 8 and 9, applied 2026-12-11, fyq1464):** O2 = Device.input plus separate voice-device rule; O3 = option B, card to confirm from A1. No option A text for O3 is in a tracked file on this base, so "the note's option A" is taken from the answer line only. O2 and O3 are about device scope and the confirm card, not the message field; they are recorded here for the refusal path only.
- `r59:45` item 2: "PV-3 O8 + ADR §1.6 Q1: amend to 'never by voice alone'; confirm card needs a tap." **Decided (per owner answer r59:45, item 2, applied 2026-12-11, fyq1464):** the wording is 'never by voice alone' and the confirm card needs a tap. The ADR quotes in this section (lines 23 and 29) are the current ADR text; the amendment is not made in the ADR file by this card.
- `r59:55`: "PV-3: O4 keep stt_model; O5 refusal reason voice_origin_refused 403; O6 modality in message.created payload; O7 body JSON, no migration 0019."

Gap: the option lists O2 to O8 are not in any tracked file on this base (index:150 says no PV-3 note exists). The answers above are taken as given. Where this note needs an option text it says UNKNOWN.

## 2. Current Message shape (base 54a41197)

- `archeus/core/domain/entities.py:738` class `Message(Entity)`, `_ID = 'message'` (`:741`), `_MAX_LEN` text 10 000 (`:742`), `_CHOICES` author in `('user', 'archeus', 'system')` (`:743`).
- `_REFS` (`:744-745`) and `_TYPED` (`:746-747`) cover `id`, `conversation_id`, `author`, `text`, `in_reply_to`, `intent_id`, `principal_id`.
- Fields (`:748-756`): `id`, `conversation_id`, `author`, `text=''`, `in_reply_to=None`, `cards=()`, `links=()`, `intent_id=None`, `principal_id=None`. No modality, no engine, no version.
- `Message._check` (`:758-768`) validates `cards` and `links` only.
- Base `Entity`: `_CHOICES` doc at `:79`, `_TYPED` doc at `:86`; `__post_init__` refuses wrong `_TYPED` kinds (`:139`) and checks `_CHOICES` (`:178`); `refuse_wrong_types` (`:200-209`); `from_dict` refuses unknown keys and missing required keys (`:220-230`). The `_KIND_OK` table is at `:62`.
- Writer: `archeus/core/application/conversation.py:69-79` `_message` builds the `Message` (`:70-72`), inserts it, and appends `message.created` with payload `author`, `conversation_id`, `in_reply_to`, `cards` (`:76-78`). The user path is `post_message` at `:126`.
- Route: `archeus/api/routes.py:876` `post_message`. It reads `decision` and `confirm` (`:880-888`). The plain-text branch builds `kw` from `text`, `conversation_id`, `in_reply_to`, plus `command` (`:890-894`) and calls `conversation.post_message` (`:895`). The `approve` scope check for a decision is at `:896-897`. No other key is forwarded.
- Schema: `archeus/api/schemas.py:1132` `POST_MESSAGE`. Keys: `text`, `in_reply_to`, `command`, `decision`, `confirm`, `step_up`, `idempotency_key` (`:1132-1146`). The shape validator checks listed properties (`archeus/core/domain/shapes.py:82-85` (was `:69-72` at bade086b)), so an unlisted key such as `voice` is refused. The pin `tests/v1/unit/test_v2_seams_pin.py:58` (s05) asserts exactly that.
- Storage: `archeus/infra/db/rows.py:105-114` `encode` writes every non-promoted field into the JSON `body`. `decode` (`:117`) merges body and promoted columns, then refuses wrong `_TYPED` kinds (`:130`). `messages` has `body TEXT NOT NULL` and no modality column (`archeus/infra/db/migrations/0006_conversation.sql:22-33`, as cited by the XR-7 note; not re-read here).
- Migrations: the latest file is `0019_route_decision_source.sql`. `archeus/infra/db/migrate.py:42` `PY_STEPS = {19: ...}`. Migrations must be numbered without gap (`migrate.py`, `migrations()`).
- Event: `archeus/core/domain/events.py:103` `message.created`, actor `user`, not a system event.
- Client types: `clients/app/src/api/generated.ts:691` `Message` (index signature), `:1695` `PostMessageRequest`. Regenerated by `tools/gen_api_docs.py`; `tests/v1/contract/test_api_generated.py` fails when stale.

Nothing in `archeus/` reads a modality, voice or stt name today (XR-7 note section 2, checked by grep).

## 3. Proposed fields

All on `Message`, in `archeus/core/domain/entities.py`, in the style of the existing typed entities (`_CHOICES`, `_TYPED`, `_check`).

| Field | Type | Default | Rule |
|---|---|---|---|
| `modality` | str | `'text'` | `_CHOICES` `('text', 'voice')`. Only `author == 'user'` may be `voice`. |
| `stt_model` | str or None | None | `_TYPED` str. The engine and model id that produced the text, for example a catalogue id. Never a file path (see section 5). Required when modality is voice. |
| `stt_version` | str or None | None | `_TYPED` str. The version string the engine reports. Required when modality is voice. |

Decisions taken from the answers:

- `stt_model` is the name, per `r59:55` (O4). The ADR asks for "engine and version" (ADR-0050 §9), so `stt_version` is the second field. The owner should confirm that the pair (`stt_model`, `stt_version`) meets O4 in full, because O4's text is not in a tracked file. [2026-12-07, fyq1080] Answer, r59:55: "O4 keep stt_model". The name is settled. Whether the pair meets O4 in full is not answered; still open (section 10).
- Field names and the `voice` value follow the PV-2 test names (`test_engine_provenance_recorded_on_message`, PV-2 note section 5 item 5).

Validation (`Message._check`, new lines, same style as `_check` at `:758`):

- modality `voice` needs `stt_model` and `stt_version`; modality `text` refuses both (provenance is on every voice message, and on no text message).
- modality other than `text` on a non-user author is refused.
- string length cap for the two provenance fields, short (a model id and a version string); exact number left to the implementer. Ponytail: no regex; the `_MAX_LEN` table is enough.

Not added, on purpose: a confidence score. No engine on the base reports one and the XR-7 note found no consumer. Add it when an engine reports it.

## 4. Migration

Under answer O7 ("body JSON, no migration 0019"), no SQL migration and no `PY_STEPS` entry. [2026-12-07, fyq1080] Answer, r59:55: "O7 body JSON, no migration 0019". Settled as written.

- Old rows: their `body` JSON has no `modality`, `stt_model` or `stt_version` key. `from_dict` fills the dataclass defaults, so old rows load as `modality='text'`, `stt_*=None`. No backfill job.
- Rows written after the change carry the keys in `body` (`rows.encode`, `:105-114`). A row rewritten by an update gets the keys too; harmless.
- A column is needed only if a query must filter by modality. No such query is in the plan. If it appears, it is a new migration `0020`, with a `PY_STEPS` backfill from body in the same transaction, as migration 0019 did (`migrate.py:28`, `:42`).
- Downgrade: a row carrying `modality` cannot be read by a build without the field, because `from_dict` refuses unknown keys (`entities.py:220-230`). This is the cost named in the XR-7 note; whether downgrade is supported at all is UNKNOWN (not in the repo).

Migration test, to be written with A1 (the acceptance row asks for "migration test"):

- `test_old_message_body_loads_as_text`: a body with no new keys decodes to `modality == 'text'`, `stt_model is None`, `stt_version is None`, and its text and cards are unchanged.
- `test_migration_count_unchanged_by_modality`: the migration list still ends at 0019 (no new file). This pins O7.
- Placed beside the existing DB migrate tests (for example `tests/v1/unit/test_gaps3_infra_db_migrate.py`; contents not read here).

## 5. Where provenance is written, shown, and never stored

Written (A1, messages command path):

1. `POST_MESSAGE` (`schemas.py:1159`) gains optional `modality` (enum), `stt_model`, `stt_version`. Optional keys keep the schema closed, so `voice` (the s05 pin) stays refused.
2. `routes.py:890-894`: forward the three keys into `kw`, as `command` is forwarded today.
3. `conversation.py:69` `_message` gets keyword arguments and passes them to the `Message` constructor. `post_message` (`:126`) passes them through.
4. `message.created` payload (`conversation.py:76-78`) gains `modality` (O6). The stt fields stay out of the event payload unless a client needs them; they stay in the row. [2026-12-07, fyq1080] Answer, r59:55: "O6 modality in message.created payload". Settled.
5. Voice refusal (O5, O8, `r59:45`): if `modality == 'voice'` and the request carries `decision` or `confirm` (or text approving a card), refuse with reason `voice_origin_refused`, HTTP 403. The check reads `modality` before `decide_by_message` runs. The current `decision` branch is `routes.py:888-897`; the refusal goes before the `approve` scope check at `:896`. [2026-12-07, fyq1080] Answers: r59:55 "O5 refusal reason voice_origin_refused 403" settles the reason and status; r59:45 item 2 "amend to 'never by voice alone'; confirm card needs a tap" settles the rule. r59:43 item 9 "option B: card to confirm from A1" is not expanded here: its option text is UNKNOWN in tracked files. **Decided (per owner answer r59:45, item 2, applied 2026-12-11, fyq1464):** an approval needs a tap on the confirm card; a voice message never approves it.

Limit (already in the XR-7 note, section 2): the client declares modality and provenance; the server cannot prove a transcript came from speech. The server validates shape and refuses approvals by voice origin. [STALE at c6ceb1bf, 2026-12-11 (fyq1427): no voice-origin check exists: a search of `archeus/` for `modality` and `voice` finds nothing; the decision branch (`routes.py:899-903`) checks the `approve` scope only.] A voice client must never send `decision` or `confirm` bodies; that is a client rule, enforced by the refusal only when the client says `voice`. (see PV-3 note, Open design gaps r73-1)

Shown (clients): the field appears on `Message` in `generated.ts:691` after regeneration. A "voice" label in the UI is not in any owner answer; leave the UI choice to the client card. No transcript-confidence display.

Never stored:

- Raw audio, in any form: buffers, files, frames, waveform, VAD output. Owner answer `r59:43` item 6: "XR-4 placement A, no raw-audio retention." The PV-2 note records the same as PV2R-Q4 (`docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:85`, answer) and its test `test_audio_not_retained_after_transcription` (section 5 item 3). Index: `index:378`.
- Local paths of models or audio devices. `stt_model` is an id, not a path (personal-path rule).
- Device or hostname data in provenance. Only the engine, model id and version.
- The transcript is stored as the message text, which is allowed: it is the user's turn.

## 6. What XR-7 decides, and the cost of each choice

XR-7 is answered: option (b), `r59:43` item 7. This note records that as the decision and does not reopen it. The status cell in the layer document (`V2:401`, was `blocked-decision` in `V2:486`) and the index still need an update by the coordinator; this card does not edit them. Checked 2026-12-11 (fyq1464): `V2:401` now says ANSWERED and `V2:486` no longer says blocked-decision.

Option (a), V1 nullable column now:

- Cost: S to M, about eight places (XR-7 note section 2).
- Problems: the ADR §9 rule "land together or not at all" forces the engine and version fields into V1 too, so two or three fields have no writer. The downgrade problem starts in V1 and not in A1.
- Migration: none in body form; a column is a new migration only if queried.

Option (b), with V2-A1 (chosen):

- Cost: M inside A1, sharing the voice schema change, the voice refusal (`voice_origin_refused`) and its tests.
- Problems: none in V1; the downgrade window is the A1 release only.
- Migration: none in body form.

Option (c), origin in an existing field (`Message.links` or `Intent.via`): rejected in the XR-7 note; origin would sit on the wrong record.

Recommendation: keep (b) as answered. Record PV-3 as unblocked for V2-A1 design (status from blocked-decision to ready-to-build, owner's call), and correct the register's "one small migration" to "no migration unless a query needs a column", as the XR-7 note section 5 says.

[2026-12-07, fyq1080] Correction: the owner did not accept this note. r59 has no acceptance line (readiness O-7 stays OPEN-OWNER), so line 3 stays DRAFT and the status move to ready-to-build is not made here. XR-7 (b) is answered (r59:43 item 7), so the first half of this recommendation is settled.

## 7. Tests that would accept it

Red first (A1), each fails today:

- `test_message_modality_defaults_to_text`: `Message(...)` with no modality has `modality == 'text'`.
- `test_message_modality_refuses_unknown_value`: `modality='video'` raises `ValueError` (via `_CHOICES`).
- `test_voice_message_requires_stt_provenance`: `modality='voice'` without `stt_model` or `stt_version` raises.
- `test_text_message_refuses_stt_provenance`: `modality='text'` with `stt_model` raises.
- `test_voice_modality_only_on_user_author`: `author='archeus'` with `voice` raises.
- `test_post_message_forwards_modality_and_provenance` (route): body with the keys reaches `post_message`; the event payload carries `modality`.
- `test_voice_origin_decision_refused_403`: `modality='voice'` plus `decision` returns 403 `voice_origin_refused` before any decision is recorded; the same for `confirm`.

Migration (section 4): `test_old_message_body_loads_as_text`, `test_migration_count_unchanged_by_modality`.

Pins that must keep passing, unchanged:

- `tests/v1/unit/test_v2_seams_pin.py:45` (s03): Message has the listed fields (subset check).
- `:58` (s05): a `voice` key is still refused by `POST_MESSAGE`. A `modality` key must not change it.
- `:76` (s07): `apply_control` still has no `modality` parameter. A1 must not add one.

Contract: after `tools/gen_api_docs.py`, `tests/v1/contract/test_api_generated.py` passes (generated types for `Message` and `PostMessageRequest`).

Run at implementation time: `tests/v1/unit` for entities and rows, `tests/v1/contract` and `tests/v1/design` because entities, routes and schemas change (the brief's rule).

## 8. Open points for the owner

1. O4 text: confirm that `stt_model` plus `stt_version` is the full provenance pair the owner meant. One recommendation: yes, these two fields, nothing else. [2026-12-07, fyq1080] Partly answered: r59:55 "O4 keep stt_model" (name only). The pair question stays open.
2. Downgrade: is a rollback to a build before A1 a supported path? UNKNOWN in the repo. One recommendation: no; state it in the A1 release note. [2026-12-07, fyq1080] Not answered by r59. Still open.
3. Old-row value: stored `text` or read-time default. One recommendation: read-time default (no rewrite). [2026-12-07, fyq1080] Not answered by r59. Still open.

## 9. What could not be verified

- No test was run; docs only.
- The O2 to O8 option texts are not in any tracked file on this base; only the answer lines were read (`r59:43`, `r59:45`, `r59:55`, index 2.33).
- The migration test file contents and the `messages` table DDL were not read in this card (cited from the XR-7 note).
- Client rendering of `Message` (`clients/app/src/**`) was not read.

## 10. Still open after r59 (2026-12-07, fyq1080)

- Section 8 item 1: the pair (`stt_model`, `stt_version`) as the full O4 provenance. r59:55 answers only the name.
- Section 8 item 2: downgrade support. Not in r59.
- Section 8 item 3: old-row value (stored text or read-time default). Not in r59.
- O2, O3 and O8 option texts (r59:43 items 8 and 9, r59:45 item 2): UNKNOWN in tracked files, so the card-to-confirm scope of O3 is not written here. Decided per the answers (applied 2026-12-11, fyq1464): O2 device rule, O3 option B, O8 "never by voice alone" with a tap on the confirm card (see section 1 and section 5 item 5).
- Status (line 3): DRAFT stays. r59 has no acceptance of this note (readiness O-7).

## Open design gaps (Codex r73, 2026-12-10)

Source: `D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r73-actions.md` (VERDICT: CHANGES, row 1) and `D:\Archeus\.collab\runs\triage-codex-design-v2-r73.md` (r73-1 REAL, design gap). Cite check at base `d372e080` (card fyq1367): this note `:102` and `:104`, `docs/research/2026-12-v2-chat-confirm-voice-note.md:48`, `archeus/api/routes.py:884`. Nothing here is decided. This entry is a proposal for the owner (owner question Q136 in `D:\Archeus\.collab\runs\owner-questions-r55.md`). No step, threat text or acceptance name in this note is changed.

1. **r73-1. The voice refusal trusts a client-declared field (P1 in Codex r73; this note `:102` and `:104`, `docs/research/2026-12-v2-chat-confirm-voice-note.md:48`, `archeus/api/routes.py:884`).** Item 5 (`:102`) refuses voice approvals only when the body says `modality: voice`, and `:104` admits the server cannot prove a transcript came from speech. The chat-confirm note (`:48`) requires the value to come from the channel or the principal, not from the client. `routes.py:884` dispatches on the body key `decision`. INFERRED trigger: a transcript of another speaker saying "approve", sent without `modality` and with the pending card and hash, bypasses the proposed refusal.
   PROPOSED: voice origin comes from the channel's authority (a restricted voice-capable paired device, or the capture sidecar's own channel), not from a body field; an approval always needs a separate tap bound to the exact approval and hash.
