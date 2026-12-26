# XR-7 message modality: design note

Status: design note, docs only. Dated 2026-12-03. Base e2d869dc (integration branch pv20-int36).
No code, no tests and no existing document changed. Every repo fact is cited as repo-relative
path:line and was checked in this worktree on the date above. Behaviour the repo does not show
is marked UNKNOWN.

## 1. What XR-7 asks

The register entry, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:397-403`:

> **XR-7 — when `Message.modality` lands, with its provenance** — OPEN (STALE-LABEL, card fyq1033: ANSWERED, (b) with V2-A1, owner-answers-r59.md:43 item 7)
> - (a) a V1 nullable column now: no later migration; a field without a writer;
> - (b) with A1: one small migration then.
> - Recommendation (not a decision): (b). Phase: V1 or A1. Blocks: A1.

It blocks V2-A1 (`ARCHEUS_V2_ASSISTANT_LAYER.md:130-153`; decision at `:132`; "the modality
column waits for XR-7" at `:153`) and PV-3 (`:482`). The owner index repeats it at
`docs/research/2026-12-v2-owner-decisions-index.md:17` and `:37`.

The question: does the modality field go into V1 now, or into V2-A1 with the voice change?

The register assumes a column and a migration. Section 2 shows that a non-promoted field is
stored in the JSON `body` of the row, so no SQL migration is needed for it.

## 2. What modality would change

**Who writes it.** User messages are created in one function, `_message`
(`archeus/core/application/conversation.py:70-80`). The user path is `post_message` (`:134`, row
insert at `:100`). Archeus-authored messages also call `_message` (`:108`, `:126`, `:197`;
`archeus/core/application/planning.py:104`). The HTTP route `post_message`
(`archeus/api/routes.py:871-887`) forwards only `text`, `conversation_id` and `in_reply_to`, so
any other key is dropped there. [STALE at c6ceb1bf, 2026-12-11 (fyq1427): the plain-turn branch also forwards `command` (and the read `homes`): `routes.py:895-897`.] The clarify path also calls `post_message` (`routes.py:935`).

**Who reads it.** Nothing today. No `modality`, `voice` or `stt` name exists in `archeus/**/*.py`
(`docs/research/2026-12-v2-seam-audit.md:24`, row S3). Future readers are the approval path
(`routes.py:888-895`, then `conversation.py:228` `decide_by_message`) and the confirm path
(`conversation.py:427` `confirm_by_message`).

**What voice must not do.** ADR-0042 §7 (`docs/architecture/decisions/ADR-0042.md:55-58`) and
ADR-0050 §2 (`ADR-0050.md:30-32`) say an approval or destructive confirmation is never accepted
by voice alone. The V2 doc repeats it at `ARCHEUS_V2_ASSISTANT_LAYER.md:147`. ADR-0037 has no
voice or modality text, so it is not the source of this rule. Today the approval path checks the
`approve` scope, a displayed `decision` card and step-up (`routes.py:888-894`). It does not check
origin, because origin is not stored. A refusal needs `modality` read at `routes.py:888`, before
`decide_by_message` runs.

**Limit of the field.** The client declares modality; the server cannot tell a transcript from
typed text. The field records origin and lets the server refuse. The refusal holds only if a voice
client never sends a `decision` or `confirm` body. That rule is a client rule and needs a decision
(section 4).

**Places touched if added in V1 now (counted in the repo):**

1. `archeus/core/domain/entities.py:748-764`, class `Message`: one field, with a default. An
   optional `_CHOICES` entry at `:703`.
2. `archeus/core/application/conversation.py:66-79` (`_message`) and `:82` (`post_message`): new
   keyword and the constructor call.
3. `archeus/api/routes.py:885-887`: forward the key. `:888-895` (the refusal) is needed only once
   voice exists.
4. `archeus/api/schemas.py:1159-1170`, `POST_MESSAGE`: the schema is closed (`shapes.py:69-72`),
   so the key is refused until added. Adding an optional key is additive. The response schema
   `Message` at `schemas.py:806-816` is open, so it needs no change.
5. `clients/app/src/api/generated.ts:691` (`Message`, which has an index signature) and `:1670`
   (`PostMessageRequest`). Regenerate with `tools/gen_api_docs.py`. The check in
   `tests/v1/contract/test_api_generated.py` fails when the file is stale.
6. Migrations: none if the field stays in `body`. `archeus/infra/db/rows.py:104-114` (`encode`)
   writes every non-promoted field into the JSON body. `messages` (`rows.py:45`) is defined in
   `archeus/infra/db/migrations/0006_conversation.sql:22-33` with `body TEXT NOT NULL` and no
   modality column. A column would be a new migration after `0019`, and only if modality must be
   queried or indexed.
7. Read compatibility: `Entity.from_dict` (`archeus/core/domain/entities.py:218-226`) fills
   defaults and refuses unknown keys. An old row loads with the default. A row written with the new
   key does not load on a build without the field (a downgrade).
8. Pins in `tests/v1/unit/test_v2_seams_pin.py`: `:45-48` (s03, subset check, unaffected), `:58-67`
   (s05, refuses a `voice` key; a `modality` key does not change it), `:76-80` (s07, asserts
   `apply_control` has no `modality` parameter, so that signature must not gain one), `:136-139`
   (s12, wording). Refusal tests are new work for A1.

**Provenance rule.** ADR-0050 §9 (`ADR-0050.md:62-64`): "The modality field and its provenance
land together or not at all." Read literally, adding modality in V1 means adding the engine and
version fields too. Those would have no writer in V1.

## 3. Options

**(a) Add to V1 now as an optional field.** Add `Message.modality` (nullable; values `text` and
`voice`), an optional `POST_MESSAGE` key, forwarding in the route, and a parameter on `_message`.
V1 writes `text` only. Add the engine and version fields in V1 to meet ADR-0050 §9.
- Cost: S to M. About eight places (section 2) and one regeneration.
- Migration and compatibility: no SQL migration. Rows written in V1 carry the key, so a downgrade
  to a build without it cannot read them. Ships fields with no writer.
- ADR: §7 satisfied early. §9 strained: either two more dead fields, or the field alone, which
  breaks "land together".

**(b) Add in V2-A1 with the voice schema change.** The same fields, plus the voice path that writes
them, in one change: the refusal at `routes.py:888`, tests for it, and the regeneration.
- Cost: M, inside A1. The voice work is already M-sized.
- Migration and compatibility: none while the field lives in `body`. A column migration only if
  queried. The downgrade window is the A1 release only.
- ADR: §7 satisfied (modality is recorded when voice exists). §9 satisfied in one change. No field
  without a writer.

**(c) Carry origin outside `Message`, in an existing field.** Candidates: `Message.links`
(`{ref, ...}` world objects the turn touched, `entities.py:764`), and `Intent.via`
(`entities.py:745-746`, values `grammar` or `brain`). `via` says how a message was read, not where
it came from, and an `Intent` is made by the reading step, not at post time.
- Cost: S in code, but the meaning of an existing field changes.
- Migration and compatibility: no schema change. Old rows read as no origin.
- ADR: §7 and §9 both strained. Origin is on the message, not on a later record. Rejected.

## 4. What must be decided before any build

1. Who sets modality: the client declares it, the server validates the value. Which client may send
   `decision` or `confirm` bodies. The server cannot enforce this alone.
2. The value set (`text`, `voice`, or more) and the value for old rows (NULL, read as text, or a
   stored `text`).
3. The engine and version fields: names, nullability, and whether they land with modality
   (ADR-0050 §9).
4. Body or column. Body unless a query or index needs a column.
5. The refusal: which requests count as approvals (a `decision` body, a `confirm` body, and text
   `approve` without a card), and the check at `routes.py:888`.
6. The downgrade rule for rows that carry the key.
7. Whether XR-7 and PV-3 close together, since PV-3 is `blocked-decision` on XR-7 (`:482`).

## 5. Recommendation

**Option (b).** Add `Message.modality`, the engine and the version in V2-A1, with the voice schema
change, the refusal and its tests. V1 has no reader or writer for the field, and ADR-0050 §9 wants
the field and its provenance together. The change is code-only in the body form, so no migration
is needed unless a column is required for queries. The register's "one small migration" should be
corrected to "no migration unless queried".

Owner question: "Accept XR-7 option (b): add `Message.modality` with engine and version provenance
in V2-A1, stored in the message body, no V1 field, and no migration unless a query needs a column?"
Recommended answer: yes.

## 6. What could not be verified

- No test was run. The pins in section 2 were read, not executed.
- Whether the SPA or the TUI reads `Message` fields strictly (`clients/app/`,
  `archeus/cli/tui/screens.py:313`). Not read in full.
- Whether any consumer depends on the closed `POST_MESSAGE` shape outside `schemas.py`.
- Whether `body` JSON is queried anywhere. Only the promoted-column logic in `rows.py` was read.
- Whether a downgrade is a supported path. UNKNOWN; not in the repo.
- Whether the decision path can be reached with text `approve` and no card. The grammar entry
  point (`archeus/core/application/grammar.py:53`) was not traced end to end.
- The ADR-0042 research note cites `Message` at `archeus/core/domain/entities.py:575`. The class
  is at `:698`. Recorded here, not edited.
- The register's claim of "one small migration" (`ARCHEUS_V2_ASSISTANT_LAYER.md:401`) was not
  checked against an actual migration run.
- The owner-answers file cited by the index is not in this worktree.
