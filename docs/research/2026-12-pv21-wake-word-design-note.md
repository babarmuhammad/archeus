# PV-21: wake-word activation, what it would take and why it stays parked (design note, 2026-12-02)

Status: design only. Nothing here is decided and nothing is measured. No code, no tests, no schema change, no licence read beyond the A0a survey. The owner questions in §9 are open. This note does not schedule PV-21, does not reopen XR-10 and does not authorise any V2 production phase.

Scope: PV-21 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` backlog row at `:546`, §1 item 14 at `:79`, §4 XR-10 at `:50`): an always-listening activation phrase for the voice device. The row names a short rolling buffer, a visible always-listening indicator and an opt-in. XR-10 is DECIDED as push-to-talk only, so this note reopens nothing. It records what a wake word would need and where it collides with ADR-0050 §2 as written.

Base: docs at `origin/archeus-v1-rearchitecture` `55c03873`. Code citations are read at code SHA `pv20-int35` = `02ee3a12cc3882dfedbe43a479c4ff9aa64ce788` (worktree `archeus-int35`). The ADR files read here (ADR-0042, ADR-0050) are byte-identical at both SHAs; ADR-0051 is not (not cited for its text here). Line numbers in the layer doc and older notes were copied from earlier commits; §5 lists the ones that have drifted.

Tags used:
- **PINNED path:line**: read in this run at `02ee3a12` (code) or in the docs at `55c03873`.
- **PINNED by grep**: a search returned the stated result; the surrounding body was not read.
- **VENDOR-CLAIM**: a licence or product fact taken from the A0a survey (`docs/research/2026-12-v2-a0a-stt-vad-survey.md` §11-12), which itself records the vendor page. Not re-checked: no web access in this run.
- **INFERRED**: a reasoned reading not checked against code or a source read in full.
- **PROPOSED**: a rule this note recommends. The owner confirms it (§9).

---

## 1. Summary

PV-21 is the one assistant activation mode that ADR-0050 §2 rules out. The decision says activation is push-to-talk, the microphone opens only on an explicit user act, and nothing is captured between activations. The PV-21 row describes a detector that listens all the time, keeps a short rolling buffer that is thrown away unless the phrase fires, and shows an always-listening indicator. Those two descriptions cannot both be true. So PV-21 needs an explicit amendment of ADR-0050 §2 before any implementation, as ADR-0050 §2 and XR-10 already say.

Licences are the first blocker to any detector choice. The A0a survey records that openWakeWord's pre-trained models are CC BY-NC-SA 4.0 (non-commercial) and that Porcupine's SDK needs an AccessKey (VENDOR-CLAIM). Neither licence was re-read here.

Recommendation: keep PV-21 parked, with no schedule. Revisit only after V2-A1 acceptance and an A0a-style measurement on the owner's machine. If the owner later wants it, the amendment should be a separate ADR, and the design should be a second, explicit activation act with no buffer kept while idle (Option B, §4).

## 2. Facts the design rests on

### 2.1 What ADR-0050 §2 binds (PINNED, `docs/architecture/decisions/ADR-0050.md:30-38` at `02ee3a12`)

- Speech in is a user `Message` with its modality recorded, through the same grammar, intent, directive and command path.
- An approval or destructive confirmation is never accepted by voice alone.
- **Activation is push-to-talk.** The microphone opens only on an explicit user act (a hotkey or a button), is visibly active while open, and closes when the act ends.
- An automation or a model never opens the microphone.
- **Nothing is captured between activations.**
- A wake word is not part of this decision. It is PV-21 and needs an explicit amendment of this clause before any implementation (XR-10).

ADR-0050 §2 item 11 (PINNED, `ADR-0050.md:67-71`) names the microphone as a sensor that needs a threat-model entry before its phase starts. Layer doc §2 rule 3 (PINNED by reading the threat-model draft header, `2026-12-v2-speech-threat-model-draft.md:3`) says a phase is ready only when its threat entry is accepted.

### 2.2 What the layer doc and the PV-21 row say (PINNED, docs at `55c03873`)

- §4 XR-10 (`ARCHEUS_V2_ASSISTANT_LAYER.md:50`): push-to-talk only; ADR-0050 §2 stays unconditional; a wake word is PV-21 and needs an explicit amendment of §2.
- §1 item 14 (`:79`): an always-listening microphone is a different privacy posture; PV-21 prerequisites plus an ADR-0050 §2 amendment.
- §5 row PV-21 (`:546`): voice device component; after V2-A1; an ADR-0050 §2 amendment; an on-device detector with a licence-clean model (PV-1's candidates); **a short rolling buffer discarded unless activated**; nothing before activation becomes a `Message` or is stored; **a visible always-listening indicator**; opt-in only. Tests: false-accept and false-reject rates, a no-retention proof, an indicator check.
- §10 (`:689`): PV-21 needs an ADR-0050 §2 amendment.

### 2.3 What the threat model says (PINNED, `2026-12-v2-speech-threat-model-draft.md` at `55c03873`)

- T7 (`:66`): always-on microphone, or capture between acts including a pre-speech buffer. Low for the decision, medium for design. Cites ADR-0050 §2 and "PV-21 wake word deferred (XR-10)".
- D9 (`:91`): pre-speech buffer, allowed (bounded to the act, discarded on key-up) or forbidden. Open. The Blazing-style 0.5 s pre-speech idea needs a call.

### 2.4 Licence facts (VENDOR-CLAIM, from the A0a survey §11-12, `:110-121`; the survey's row 13 at `:153`)

- openWakeWord: code Apache-2.0; pre-trained models CC BY-NC-SA 4.0, non-commercial. Source cited by the survey: `github.com/dscripka/openWakeWord` (S23).
- Porcupine: SDK Apache-2.0; an AccessKey from the Picovoice Console is required (S24).
- Not read: the terms that govern a custom or trained wake-word model under either vendor, and whether a commercial product may ship one. INFERRED: these are separate from the SDK licence and must be read before any choice.
- The A0a survey marks both sections "licence note only; wake word out of scope". No wake-word latency, accuracy or idle CPU was measured. So the layer doc's "PV-1's candidates" (`:546`) has no wake-word candidate list behind it (see Conflicts C4).

### 2.5 Code facts at `pv20-int35` (`02ee3a12`)

- `archeus/core/domain/entities.py:297` `class Device(Entity)`; `:318` `origin: str = 'local'`. The Device block has no `input` field (PINNED by grep: the file has 8 lines matching `input`, none in lines 297-330; hits are at `:827`, `:973`, `:1053`, `:1074`, `:1208`). Layer doc §7 row "Device has no input kind" is therefore still true at this SHA.
- `archeus/core/domain/entities.py:698` `class Message(Entity)`.
- `archeus/core/application/conversation.py:66` `_message(...)` writes a user `Message` through `tx.insert`; `:73` appends `message.created` with a payload of author, conversation, reply and cards only (no modality, no source); `:82` `post_message(...)`.
- `archeus/api/routes.py:855` `post_message` route handler; `:891` `clarify_intent`; `:1278` route registration `Route('POST', '/v1/conversations/{id}/messages', post_message, 'control', 'required', ...)`.
- `archeus/api/server.py:520-527`: the route scope check (`route.scope not in self.principal['scopes']` raises `403 scope_required`).
- `archeus/api/schemas.py:1116` `POST_MESSAGE` (closed object schema).
- `archeus/api/auth.py:27` `LOCAL_SCOPES = SCOPES`; `:36` `PAIR_SCOPES = ('observe', 'control', 'approve')`.

What this means for PV-21: a wake-word hit that is allowed to become a `Message` goes through `_message` at `conversation.py:66`, and `message.created` (`:73`) would then carry no proof that the text came from a phrase. Nothing in the V1 code gates a message by its origin; that gate is V2-A1 work (PV-3). So PV-21 cannot be built on V1 alone, and it depends on the Device.input and modality rows.

### 2.6 Dependencies (PINNED, layer doc §2 and §5)

- V2-A1 (push-to-talk capture, VAD, STT, `Message` with modality): PV-2, PV-3. PV-21 is "after V2-A1" (`:546`).
- V2-A1 acceptance says "nothing is captured outside a push-to-talk act" (`:150`). PV-21 would make that false for one mode, so the acceptance text must change with the amendment.

## 3. What PV-21 must answer

1. Does the owner want a wake word at all, now or later (Q1)?
2. If yes, what does ADR-0050 §2 say instead (Q2), and is a pre-speech buffer allowed (Q3)?
3. What the always-listening indicator looks like and where it lives (Q4).
4. Which detector, if any, has a licence that allows the product to ship it (Q5).
5. What the phrase does once it fires (Q6), and whether capture starts by default (Q7).
6. Where the detector runs (Q8) and what numbers prove it works and keeps nothing (Q9).

## 4. Options, with a recommendation

### Option A: stay parked (recommended, PROPOSED)

No amendment, no detector, no schedule. Push-to-talk stays the only activation (XR-10). The row stays as written in the layer doc. Cost: none beyond the open question. Reason: the amendment costs an ADR, a threat-model entry and a new privacy posture, and the owner has not asked for hands-free activation.

### Option B: a second, explicit activation act (PROPOSED if reopened)

The amendment makes the phrase one more activation act, on par with the hotkey. The detector runs only while a per-device opt-in is on. No audio is kept before the phrase fires: the detector sees the audio stream and drops it on each frame. When the phrase fires, the same push-to-talk rules apply (visible indicator, closes at silence or the act cap of Q-A1-3, 30 s proposed in PV-2). The phrase never approves, decides or confirms anything (ADR-0042 §7, ADR-0050 §2).

Trade-off: it is still a microphone that listens between acts, so the privacy case is the owner's to make. It is the smaller change to ADR-0050 §2 because it names the one window in which listening happens.

### Option C: the layer-doc row as written (rolling buffer, discard unless activated)

A detector runs with a short rolling buffer. Audio is discarded unless the phrase fires. This is the row at `:546`. It conflicts with ADR-0050 §2 "nothing is captured between activations" even with discard, because audio is captured into the buffer. It also conflicts with D9 if D9 is decided "forbidden". Not recommended unless the owner explicitly accepts the capture-between-acts reading in an amendment.

## 5. V1 seams (what the code says today)

- There is no audio code in Core, and ADR-0050 §10 keeps it out (PINNED, `ADR-0050.md:65-67`). A detector would live in the voice sidecar (PV-2 Q-A1-9), not in Core and not in a shell that holds the local token.
- `LOCAL_SCOPES = SCOPES` (`auth.py:27`) gives the local token every scope, so any process that reads `run/local-token` is the typed principal. The sidecar must not hold it (PV-3 §2.6, layer doc §7 row).
- A wake-word hit is a user `Message` only through the same writer as typed text (`conversation.py:66`). No origin field exists on `Message` (`entities.py:698`).
- The layer doc's line numbers have drifted. At `02ee3a12` the code is at: `post_message` `routes.py:855` (doc says `:792-826`), `clarify_intent` `routes.py:891` (doc `:834-848`), `Message` `entities.py:698` (doc `:587-603`), `Device` `entities.py:297` (doc `:203`), `LOCAL_SCOPES` `auth.py:27` (doc `:26`), CSP `auth.py:41` (doc `:40`). The layer doc and PV-3 cite the older SHA. Any PV-21 work must re-cite before use.

## 6. Failure modes (if reopened)

- False accept: the phrase fires on TV or another speaker, and a capture starts. Mitigation: the same act cap and indicator as push-to-talk; the phrase never approves anything.
- False reject: the phrase is missed. Not a safety issue; a usability one. Measured only (Q9).
- Detector crash or hang with the microphone open. Mitigation: the capture closes when the detector process exits; the sidecar owns the handle, not Core.
- A buffer kept in memory or written to a log before the phrase fires. Mitigation: no buffer on disk; no text or audio in the sidecar log (PV-2 Q-A1-11 recommends no text, no audio).
- Licence: a shipped model whose terms forbid commercial use. Mitigation: no model ships until Q5 is answered from the vendor terms.
- Indicator missing or hidden. Mitigation: the indicator is part of the acceptance test (layer doc §5 row).

## 7. Test plan (only if the owner reopens PV-21)

1. Amendment check: ADR-0050 §2 text names the wake window; no other clause is changed by accident.
2. Activation-only capture: with the opt-in off, a process audio trace shows no open audio device.
3. No retention: over a 30-minute idle run with the opt-in on, no audio file, no transcript and no `message.created` before a phrase fires (grep of storage and logs).
4. Phrase path: a phrase starts a push-to-talk capture; no approval, decision or confirm is written from it (the PV-3 voice refusal tests cover this).
5. Indicator: visible while the detector runs, and hidden only when it is off.
6. False accept and reject rates on the owner's machine, with the numbers recorded (Q9).

## 8. Risks

- Scope creep: the phrase becomes a second command path. Mitigation: it enters through the same message writer as voice (`conversation.py:66`) and is subject to PV-3's rules.
- A licence read is skipped and a non-commercial model ships. Mitigation: Q5 gate.
- The amendment is written before PV-3 is built, so the rule has nothing to enforce it. Mitigation: PV-21 waits for V2-A1 acceptance (layer doc §5 row).

## 9. Owner questions

Each has a recommendation. Nothing starts before the owner answers.

1. **Schedule.** DECIDED by the owner 2026-12-02: keep parked, no date (matches rec). Earlier text: Schedule PV-21 at all, or keep it parked until V2-A1 is accepted and an A0a-style measurement runs? Recommendation: keep parked with no date. Reason: XR-10 is decided push-to-talk; the amendment and threat entry cost more than the feature is worth until hands-free use is asked for.
2. **ADR-0050 §2.** DECIDED by the owner 2026-12-02: not now; if reopened, a separate ADR naming the one window (matches rec). Earlier text: Amend §2 to allow a wake window, and in a separate ADR rather than in the A1 text? Recommendation: not now; if reopened, a separate ADR that names the one window and keeps "nothing captured between activations" for everything else. Reason: §2 is unconditional today (XR-10).
3. **Pre-speech buffer (D9).** DECIDED by the owner 2026-12-02: forbid, Option B (matches rec). Earlier text: Allow a rolling buffer discarded unless the phrase fires, or forbid it? Recommendation: forbid, Option B. Reason: a buffer kept while idle is capture between acts under ADR-0050 §2.
4. **Indicator.** DECIDED by the owner 2026-12-02: minimal window until A3a (matches rec). Earlier text: Which form of always-listening indicator: a tray state (needs V2-A3a) or a minimal window until then? Recommendation: minimal window until A3a, the same as Q-A1-4 in PV-2. Reason: no tray exists yet.
5. **Detector licence.** OPEN by the owner 2026-12-02: stays open; no candidate chosen. Earlier text: Which candidate, if any? Recommendation: none chosen now. Only a detector whose code and model terms allow commercial shipping is eligible. openWakeWord's pre-trained models are excluded by their CC BY-NC-SA 4.0 terms (VENDOR-CLAIM). Porcupine needs an AccessKey and its custom-model terms are unread. Reason: no candidate can be recommended without reading those terms.
6. **Phrase action.** DECIDED by the owner 2026-12-02: starts a capture under push-to-talk rules; never a command (matches rec). Earlier text: Does a phrase start a push-to-talk capture (ends at silence or the act cap), or only raise a prompt? Recommendation: starts a capture under push-to-talk rules, and the phrase is never a command. Reason: keeps the one-activation rule of Option B.
7. **Opt-in and default.** DECIDED by the owner 2026-12-02: yes, off by default, enable and disable recorded as Core events (matches rec). Earlier text: Off by default, enabled per device by the owner, with enable and disable recorded in Core as events without audio or text? Recommendation: yes. Reason: layer doc §5 row says opt-in only; an event is the cheapest audit trail.
8. **Where the detector runs.** DECIDED by the owner 2026-12-02: the voice sidecar (matches rec). Earlier text: In the voice sidecar (PV-2 Q-A1-9), never in Core or a shell that holds the local token? Recommendation: the sidecar. Reason: ADR-0050 §10 and the local-token row (`auth.py:27`).
9. **Targets and the no-retention proof.** DECIDED by the owner 2026-12-02: set after measurement on the owner machine; no number now (matches rec). Earlier text: Which false-accept and false-reject numbers, measured how? Recommendation: set after measurement on the owner's machine, no number now; the retention proof is the §7 test 3 method. Reason: no measurement exists (A0a survey §11-12 is licence-only).

## 10. Conflicts

- **C-PV21-1. The PV-21 row against ADR-0050 §2 (hard conflict).** The layer doc row (`ARCHEUS_V2_ASSISTANT_LAYER.md:546`) keeps a rolling buffer and an always-listening indicator. ADR-0050 §2 (`ADR-0050.md:30-38`) says the microphone opens only on an explicit act and nothing is captured between activations. Both cannot hold without the §2 amendment (Q2). Resolution is the owner's.
- **C-PV21-2. The external research claim about ADR-0042 §7 (factual conflict).** `docs/research/2026-10-external-research.md:336` says "ADR-0042 §7 requires no wake word". ADR-0042 §7 (PINNED, `ADR-0042.md:55-58` at `02ee3a12`, identical at `55c03873`) speaks of a future voice modality, the recorded input modality and "never accepted by voice alone". It says nothing about a wake word. The rule that a wake word needs an amendment comes from ADR-0050 §2, not ADR-0042 §7. The research line should be corrected; no decision changes.
- **C-PV21-3. Pre-speech buffer: D9 open versus the PV-21 row.** Threat-model D9 (`2026-12-v2-speech-threat-model-draft.md:91`) leaves a pre-speech buffer open, with a bounded-to-the-act option. The PV-21 row describes a buffer kept while idle. Resolved by Q3.
- **C-PV21-4. "PV-1's candidates" against the survey.** The layer doc row (`:546`) says the detector comes from "PV-1's candidates". The A0a survey (`2026-12-v2-a0a-stt-vad-survey.md:110-121`) covers wake words as a licence note only and lists no wake-word candidate. So the referenced candidate list does not exist. The owner must either accept a new licence and performance survey for wake words or drop the reference.

## 11. V1 defects and gaps found while reading

No V1 product defect found; this note is design only. Two gaps, both verified by reading:

- Stale citations in the layer doc and PV-3/PV-5 notes (§5 above): line numbers point to an older SHA. PINNED at `02ee3a12`, not a product defect. A re-cite pass is needed before V2-A1 starts.
- The external research line (C-PV21-2) misattributes the wake-word rule to ADR-0042 §7. Documentation error, not a V1 defect.

## 12. Sources

Docs at `origin/archeus-v1-rearchitecture` `55c03873`:
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`: §1 items 13-14 (`:78-79`), §2 V2-A1 (`:132-156`), §4 XR-10 (`:50`), §5 PV-2, PV-3, PV-21 rows (`:527-546`), §7 Device, local-token and route rows, §10 (`:689`), §12 (`:703`).
- `docs/architecture/decisions/ADR-0050.md`, `ADR-0042.md` (identical at `02ee3a12`).
- `docs/research/2026-12-v2-speech-threat-model-draft.md` (T7 `:66`, D9 `:91`).
- `docs/research/2026-12-v2-a0a-stt-vad-survey.md` (§11 `:110-115`, §12 `:117-122`, row 13 `:153`, sources S23-S24 `:178-179`).
- `docs/research/2026-10-external-research.md` (`:336`, `:601`, `:646`).
- `docs/research/2026-12-pv2-voice-capture-design-note.md` (Q-A1-3, Q-A1-4, Q-A1-9, Q-A1-11).
- `docs/research/2026-12-pv3-message-modality-design-note.md` (§2.6, §3.3).
- `docs/research/2026-12-pv5-tray-attention-design-note.md` (idle invariant).

Code at `pv20-int35` `02ee3a12cc3882dfedbe43a479c4ff9aa64ce788`: `archeus/api/auth.py:27,36`; `archeus/api/routes.py:855,891,1278`; `archeus/api/schemas.py:1116`; `archeus/api/server.py:520-527`; `archeus/core/application/conversation.py:66,73,82`; `archeus/core/domain/entities.py:297,318,698`.

Not checked: any licence text beyond the A0a survey; any web source; any running code.
