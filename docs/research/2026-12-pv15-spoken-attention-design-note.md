# PV-15 spoken Attention items: design note

Citation check 2026-12-07 (fyq1126): GONE: archeus/infra/db/writer.py:237 (quote 'updated_at = self.now': never in file history); archeus/api/routes.py:683-687 (quote 'optins.py': never in file history).

Status: design note, docs only. Dated 2026-12-06. Base commit dd306a96 (branch pv20-fyq701).
No code, no tests, no install, no network, and no existing document changed. Repo facts are
cited as repo-relative path:line and were read in this worktree on the date above. Anything the
repo does not show is marked UNVERIFIED with what would verify it. Owner questions are listed
with one recommendation each and are not decided here.

Why PV-15: of the V2 phases with no design note, PV-15 has the larger documented prerequisite
chain: PV-4 (which itself needs PV-18, XR-8, XR-9), the A2 gate, the O-J presence concept and the
Attention read model. PV-12 is V1.x and waits on a stream path the code lacks (r64 audit, PV-12
row). r64 verdict for PV-15: BLOCKED-PREREQ (`docs/research/2026-12-v2-row-status-audit-r64.md:38`).

## 1. Scope

In scope (V2:192-198 and V2:494):
- an opt-in client rendering of Attention items as speech (V2:195);
- speech only for items the Attention read model already returns (V2:195-196, ADR-0050 §3);
- an opt-out or opt-in control in the client, applied before any speech starts (V2:197);
- one switch that silences all spoken Attention (V2:198).

Out of scope (owned by other rows):
- the TTS engine, sentence chunking and playback stop (PV-4, PV-18);
- what an interruption cancels in Core (XR-8, `docs/research/2026-12-xr8-design-note.md`);
- the tray and its status mark (PV-5, V2-A3a; the tray reads `/v1/status` only, V2:180);
- any new Core route or Core store for the setting (section 6, question 1).

Open, not decided: which process speaks Attention items, the V2 tray or a separate observe-only reader (R65F-04, section 6).

## 2. Sourced facts

| # | Fact | Source |
|---|---|---|
| F1 | PV-15 "Spoken Attention items", source O-J, phase V2-A3b, prerequisite PV-4, status parked | V2:494 |
| F2 | V2-A3b prerequisite is A2 ("speech output is required"); architecture boundary is "an opt-in client rendering of Attention items" | V2:192-195 |
| F3 | V2-A3b security boundary: the opt-out is applied in the client before any speech starts; nothing is spoken that Attention does not show | V2:197 |
| F4 | V2-A3b acceptance: one opt-out silences all of it; nothing is spoken that Attention does not show | V2:198 |
| F5 | The V1 plan lists V2-A3b as "Attention items spoken, opt-in", prerequisite PV-15, after A2 | `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:1573` |
| F6 | O-J: tray icon, global hotkey, "spoken Attention items when the user opts in"; "client only" | `docs/research/2026-10-external-research.md:473-490` (opt-in at :478) |
| F7 | ADR-0050 §3: speech out renders text Core already returned, including Attention items; never speaks what the screen would not show | `docs/architecture/decisions/ADR-0050.md:39-40` |
| F8 | ADR-0050 §5: proactive speech comes only from Attention items and decided automations (ADR-0020) | `ADR-0050.md:44-45` |
| F9 | ADR-0050 §2: the microphone opens only on an explicit user act. PV-15 is output only, so this clause does not gate it | `ADR-0050.md:31-37` |
| F10 | Attention is a read over rows, not a store: each item names its row (kind and ref), the row's state and reason; order is kind, then oldest first; nothing is scored | `archeus/core/application/attention.py:1-3`, `:114` |
| F11 | Seven kinds: approval, verification, mission, knowledge, drift, automation, account | `attention.py:19`; `docs/architecture/api-reference.md:221-236` |
| F12 | `AttentionItem` carries `reason` (free text or null), `reason_code`, `mission_id`, `project_id`, `since`, and an open `[field: string]: unknown` index | `api-reference.md:224-236` |
| F13 | Route: `GET /v1/attention`, scope `observe`, returns `Attention { items, count }` | `api-reference.md:123`, `:212-218`; `archeus/api/routes.py:683-687` |
| F14 | The tray reads `/v1/status` only; the seam audit found no Core seam for V2-A2 or V2-A3b opt-out and interruption (client-side) | V2:180; `docs/research/2026-12-v2-seam-audit.md:50` |
| F15 | The existing opt-in module records settings-source opt-ins for executions (ADR-0049 §2), not speech or notifications; not reusable as a speech setting | `archeus/core/application/optins.py:1-12` |
| F16 | Gates: XR-9 "every production phase" (V2:112). The explicit list at V2:421 names A1, A2, A4 and A5, not A3b | V2:112, V2:421 |
| F17 | The phase graph puts A2 ─► PV-15 and A3b after A2; PV-15's table prerequisite column says only PV-4 | V2:643; V2:494 |
| F18 | Code: no speech, TTS or spoken-output code in `archeus/` (grep `speech`, `tts`, `spoken` as whole words in `*.py`: no hits in `archeus/`; the three hits are prose in `tests/`) | repo grep, 2026-12-06 |
| F19 | PV-4 status: parked, blocked on XR-8 (open), XR-9 (open), PV-18 (survey written; shortlist blocked by LIC-G1 and LIC-G4) | r64 audit rows PV-4, PV-18; `docs/research/2026-12-v2-a0b-tts-survey.md:103-109` |
| F20 | An item's `since` is its row's `updated_at`, so it moves on any row update, not only on entry to the actionable condition. A priority-only change moves it: `reprioritise` calls `tx.update` with `{'priority': ...}` alone (`commands.py:487`), and `writer.update` sets `updated_at = self.now` for any change (`archeus/infra/db/writer.py:237`). Mission items take `since` from that row (`attention.py:87-88`, `:58`); the sort also uses it (`:114`) | code read in pv20-fyq708, 2026-12-06 |

## 3. Dependency chain

```
PV-18 (A0b engine shortlist, LIC-G1, LIC-G4) ──┐
XR-8 (interrupt scope, OPEN) ──────────────────┼─► PV-4 (A2) ─► PV-15 (A3b) ─► V2-A3b acceptance
XR-9 (telemetry off and verified) ─────────────┘        ▲
Attention read model (/v1/attention, exists) ───────────┤
O-J presence concept (opt-in, proactive only from Attention) ─┘
A1 (PV-2): NOT needed for spoken output; only for spoken barge-in (PV-4 optional part)
```

PV-15 can be designed now, but nothing ships until PV-4 does. The Attention read model and its
route already exist (F10, F13), so the Core side is not a blocker.

## 4. Threat-model text (proposed, not filed)

Spoken Attention moves on-screen text into the room. Residual risks to record in
`docs/architecture/pv20-threat-model.md` once this design is accepted:
- speech reaches bystanders: mission titles, project names or `reason` text can be heard that
  the user did not expect aloud (section 6, question 2);
- the feed may carry secret-like text in `reason` or in the open index (F12). The speaking path
  must read only fields the client has whitelisted;
- speech on by default would break the opt-in rule (F2, F5, F6). The default must be off;
- an item spoken twice is a nuisance; the "new item" rule (section 5) limits it.

## 5. Acceptance tests (red names, no code)

- `test_spoken_attention_is_off_until_user_opts_in`
- `test_one_switch_silences_all_spoken_attention` (V2:198)
- `test_opt_out_applied_before_first_speech_byte` (V2:197)
- `test_only_items_from_attention_read_model_are_spoken` (F7, F10)
- `test_spoken_text_matches_the_on_screen_item` (V2:198, ADR-0050 §3)
- `test_each_item_is_spoken_once_per_ref_and_entry`
- `test_reprioritising_an_announced_item_does_not_reannounce_it` (F20; `reprioritise` changes priority only)
- `test_row_update_without_state_or_reason_change_does_not_reannounce` (F20)
- `test_no_speech_source_other_than_attention_or_decided_automation` (F8)
- `test_spoken_attention_writes_no_core_row` (F14, read-only)
- `test_spoken_attention_respects_xr8_interruption_rule` (depends on XR-8, F19)

## 6. Owner questions (one recommendation each; not decided here)

1. **Where is the opt-in stored?** V2:197 applies the opt-out "in the client", and F14 found no
   Core seam. Recommendation: a client-local setting, default off, no new Core route. Do not
   reuse the settings-source opt-in module (F15).
2. **Which text may be spoken?** `reason` and mission titles can carry user content (F12).
   Recommendation: speak only the kind and a fixed phrase per `reason_code`, never the free
   `reason` text, until a later decision widens it.
3. **Is the opt-in word right?** V2:195, O-J (F6) and the V1 plan (F5) say opt-in; V2:197 says
   "opt-out". Recommendation: opt-in, default off, and reword V2:197 to match. A doc conflict the
   owner must confirm.
4. **Is XR-9 a gate for A3b?** V2:112 says every production phase; V2:421 omits A3b (F16).
   Recommendation: treat A3b as gated by XR-9, because its engine is the A2 engine.
5. **Which items speak, and when?** Recommendation: announce each item once per identity, the pair
   (`ref.id`, the moment the item entered its actionable condition), and only while the user has
   opted in. Core does not expose that moment (`since` is not it, F20), so the client takes it as
   the first poll that shows the item with its current `state` and `reason_code`. A change of
   `state` or `reason_code`, or an item that leaves the feed and returns, starts a new entry. Row
   updates that leave both unchanged (priority, title, any other field) do not re-announce.
6. **Is A2 a formal prerequisite in the PV table?** PV-15's row lists only PV-4 (F17).
   Recommendation: add A2 to the prerequisite column so the table matches V2:192.

Open questions from the r65 audit (`docs/research/2026-12-v2-notes-consistency-r65-fyq711.md`, section 1; index section 2.26, same ids as PV-4 section 7 and PV-5 section 6). Not decided here.

- **R65F-01**: is spoken Attention opt-in, default off, also for Attention text in the PV-4 scope (`docs/research/2026-12-pv4-spoken-output-design-note.md:16`)? V2:195 says opt-in; PV-4 lists Attention text with no opt-in.
- **R65F-04**: which process speaks Attention items? The tray reads `/v1/status` only (V2:180). A separate observe-only reader would list `GET /v1/attention` in its scope (PV-5 section 6, question 5).
- **R65F-06**: is an item cut off mid-phrase counted as announced, and does Attention wait behind the active utterance? No rule covers either. PV-4 keeps the partial on interrupt (`docs/research/2026-12-pv4-spoken-output-design-note.md:82`). Question 5 treats an item as announced once shown.

## 7. Risks without a mitigation yet

- The TTS engine may not meet A2's latency target for short Attention phrases: no target
  number is in the repo (UNVERIFIED, section 8).
- PV-4 is blocked by LIC-G1, LIC-G4 and XR-8; PV-15 inherits all of it.
- Polling `/v1/attention` for "new" items is not designed: the route has no cursor or change
  feed (F13). A poll loop may repeat or miss items.
- No test exists for the Attention read model's `reason` contents under real data.
- The entry moment is not in the feed (F20). The first-seen poll is a proxy: an item that enters
  and leaves between two polls is never announced, and a missed exit can merge two entries.
  Fix needs a Core-side entry timestamp, an owner decision not yet recorded. It sits outside ADR-0050 Consequences, which lists only the message field and capability words (`docs/architecture/decisions/ADR-0050.md:110-111`); Decision 10 bars speech runs in Core, not a timestamp (`:65`). The client-side first poll (question 5) stays the default.

## 8. UNVERIFIED items

- **Latency target for spoken Attention phrases.** Not in the repo; V2:169-174 gives the A2
  measures but no number. Verify: an owner-set target in the A2 acceptance text.
- **Whether `reason` ever holds user or secret text.** Not sampled. Verify: run
  `attention.attention(...)` on a fixture DB with each of the seven kinds and read the output.
- **Whether `/v1/attention` is reachable by a client without the full SPA session.** The scope is
  `observe` (F13); the auth path for a non-SPA client was not traced. Verify: read the auth check
  for the route in `archeus/api/routes.py` and `archeus/api/auth.py`.
- **How the tray's event polling (`archeus/cli/gui.py:38`) relates to a new-item feed.** Not
  read in detail. Verify: read `archeus/cli/gui.py:35-60` and `:200-215`.
- **Whether the Attention feed changes between polls in practice.** Verify: a timed run on a
  seeded DB with an approval created and resolved.
- **Whether a bystander-audible default is acceptable on target hardware.** Verify: owner decision
  (question 2) plus a Windows speech-output test, which needs PV-18.
- **Whether the TTS engine speaks without a network call.** Blocked by LIC-G1, LIC-G4 and XR-9
  (F19). Verify: PV-18 shortlist and the XR-9 answer.

## 9. Sources read

- V2 assistant layer (lines 36-40, 108-113, 169-198, 421, 494, 643); V1 plan line 1573
- ADR-0020, ADR-0050 (§2, §3, §5); `api-reference.md` (118-124, 212-236)
- `2026-10-external-research.md` (O-J); r64 audit; seam audit (line 50); PV-4 note (structure)
- `archeus/core/application/attention.py`, `optins.py` (docstrings); `archeus/api/routes.py:683-687`
</content>
