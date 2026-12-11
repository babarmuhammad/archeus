# V2 speech track: threat-model entry (DRAFT, not accepted)

Status: DRAFT for owner review. Nothing here is DECIDED. A phase is "ready" only when its threat entry is accepted (ARCHEUS_V2_ASSISTANT_LAYER.md §2 intro, rule 3). This draft covers V2-A1 voice input, V2-A2 voice output and interruption, V2-A3a tray and hotkey, V2-A3b spoken Attention items. It does not cover the capability track (A4, A5); see §7.

Tags: **PINNED** = stated in a named file and section or line (cited). **INFERRED** = my reasoning from pinned facts. **UNKNOWN** = no source checked; a gap to close.

Code cites are to the `archeus-int34` worktree (read-only), docs cites to `docs/architecture/`.

---

## 0. Sources read

- ARCHEUS_V2_ASSISTANT_LAYER.md: §0, §1, §2 (A1 to A3b, lines ~129-195), §3.1-3.3, §4 XR-4/7/8/9/10 (lines 366-423), §5 PV rows (478-505), §6 map (507-527), §9 (588-602).
- ADR-0050 (§1-§13), ADR-0042 §1, §6, §7.
- Code (PINNED): `archeus/api/auth.py` lines 8-10, 26, 41, 59-65, 113-139; `archeus/api/routes.py` 851-880, 969-992, 1294; `archeus/core/domain/entities.py` 697-711 (`Message`); `archeus/core/application/conversation.py` 132-146, 290-299; `archeus/core/application/grammar.py` 12-15, 142, 152-163; `archeus/core/policy/engine.py` 149-175.
- Surveys: `.collab/runs/v2/v2-a0a-survey.md`, `v2-a0b-survey.md`, `v2-a0c-survey.md` (dated 2026-12-02).
- Codex: `.collab/reviews/CODEX-REVIEW-v2-assistant.md` (verdict CHANGES; its P1 is about A4/A5 gating, not speech: see §7). `.collab/reviews/CODEX-REVIEW-v2-voice.md` (verdict CHANGES; two findings folded in as T3 and T8).

---

## 1. Assets

| # | Asset | Where it lives (PINNED) |
|---|---|---|
| A-1 | Approval and confirmation decisions (`approve`, `reject`, stop confirm) | `routes.py:792-826`, `conversation.py:138-146`, `:280-307` |
| A-2 | Mission state (pause, cancel, reprioritise) | Core single writer, ADR-0050 §1; `grammar.py:142-153` |
| A-3 | Local token `run/local-token` (plaintext, all scopes) | `auth.py:8-10`, `:26`; `infra/discovery.py:45` |
| A-4 | Device tokens (hash at rest, `observe` only when launch-minted) | `auth.py:26-29` (LAUNCH_SCOPES), `:55-56` |
| A-5 | Raw microphone audio (transient) | ADR-0050 §2 "nothing captured between activations" |
| A-6 | Transcript text (user `Message`, max 10 000 chars) | `entities.py:746-762` (was :587-603) |
| A-7 | Engine provenance (engine name, version, modality) | absent in V1: `entities.py:587-603` has no such field (PINNED); ADR-0050 §9 requires it |
| A-8 | Spoken output (what the screen shows) | ADR-0050 §3 |
| A-9 | Licence and attribution state of shipped models | ARCHEUS_V2 §2 shared gates; §1 item 13 |

## 2. Actors

- **Owner / user**: the only principal who may approve or stop (ADR-0042 §7).
- **Bystander**: a person or media in the room, speaking or playing audio into the mic (INFERRED: push-to-talk does not stop ambient speech being captured during an act).
- **Local process**: any process running as the user that can read `run/local-token` (PINNED: plaintext file, `auth.py:10`). Treated as hostile for this model.
- **Malicious page or document**: text the user reads aloud or that is pasted (ADR-0042 §6: fetched text is never a command).
- **Third-party speech engine**: a model, runtime or wheel with its own licence and telemetry (XR-9 open).
- **Provider** (only if XR-4 option C): receives audio off device (ADR-0050 §8).

## 3. Trust boundaries

| ID | Boundary | Crossing |
|---|---|---|
| B1 | Microphone to client (capture, VAD) | OS audio device; push-to-talk act opens it (ADR-0050 §2) |
| B2 | Client or desktop shell to speech device component (STT, TTS) | local IPC or in-process; audio and text cross |
| B3 | Desktop shell or WebView to Core loopback API | HTTP with bearer token (`auth.py:59-65`) |
| B4 | Core: policy, approvals, mission state | single writer (ADR-0002); no speech code here (ADR-0050 §10) |
| B5 | Speech component to network | none allowed unless XR-4 C (ADR-0050 §8) |

## 4. Threat table

Columns: threat | boundary | mitigation (ADR-0050 / V1 gate) | residual risk | test that proves it | phase.

| ID | Threat | Boundary | Mitigation: ADR-0050 / existing V1 gate | Residual risk | Test that proves it | Phase |
|---|---|---|---|---|---|---|
| T1 | A spoken utterance becomes an approval or a destructive confirm | B1, B3 | ADR-0050 §2 and ADR-0042 §7: "approval never by voice alone". V1 gate: `decide_by_message` needs `approve` scope (`routes.py:867-868`) and a card `action_hash` (`:872`), but the decision verb is read from the **text** (`conversation.py:241-249` (was :138-146), `decision=p.verb`). Core has no modality (`entities.py:746-762` (was :587-603)), so a voice-posted "approve" is indistinguishable from typed. | **HIGH.** The rule is in docs only; no code enforces "not voice". | Core test: a user `Message` with `modality=voice` and text "approve" plus a valid card hash is refused with 4xx and no decision written. Needs PV-3. | V2-A1 (blocked on XR-7 and PV-3) |
| T2 | Replayed or injected audio, or a captured transcript, re-sent later, becomes a decision | B1, B3 | Push-to-talk act bounds capture (ADR-0050 §2). `action_hash` binds the card (`routes.py:872`). `expected_version` exists (`routes.py:873`, `:982`). | **MEDIUM.** UNKNOWN whether `action_hash` or the card has a TTL, or whether `expected_version` is required for a chat decision. A stale but still-pending card can be decided by a replayed transcript. | Replay a captured "approve" transcript after the card is superseded or the approval is decided: must refuse. Replay within validity: must still need a live act (A1). | V2-A1 |
| T3 | Barge-in (spoken "stop") becomes a second stop verb or changes mission state | B2, B3 | ADR-0050 §4: interruption stops playback client-side only; a spoken "stop" is an ordinary user message. V2-A2 acceptance: no mission change without XR-8. | **HIGH** (Codex VOICE finding 1). ADR-0050 §4 routes spoken "stop" through grammar. In a PAUSED thread, bare "stop" maps to cancel (`grammar.py:142-153`), and `confirm_by_message` parses the text and requires verb `stop` (`conversation.py:434-435` (was :286-287)). So an interruption can reach mission cancel. | Spoken-stop test: during playback in a paused mission thread, no mission command is posted and playback alone stops. Blocked until XR-8 decides; ADR-0050 §4 text must be made consistent with A2. | V2-A2 |
| T4 | Transcript text injected into a prompt as instructions | B2, B4 | ADR-0042 §6: model or fetched text is never a command. Grammar matches whole sentences only (`grammar.py:12-15`), so a sentence beginning with "stop" is read, not obeyed. A transcript is a user message, same as typed. | **MEDIUM.** INFERRED: push-to-talk captures ambient speech and TTS-echo of a web page the user reads aloud; STT errors can turn speech into a valid verb word. The user's own voice is trusted as user input; third-party audio is not. | Injection corpus of spoken payloads through STT-stub: no approval, no mission verb executed without the card path; grammar refuses partial matches. | V2-A1 |
| T5 | Local token or a device token exposed to the shell or a WebView | B3 | `run/local-token` holds every scope (`auth.py:26`) and is plaintext on disk (`auth.py:10`). Launch-minted browser devices get `observe` only (`auth.py:28-29`). CSP `script-src 'self'` (`auth.py:41`). ADR-0050 §8: components never hold provider credentials. | **HIGH if a shell reads `local-token`.** A WebView or shell holding the local token can approve and admin. UNKNOWN: whether any candidate shell (Tauri, pywebview, Qt) reads the local token. A0c did not check CSP or token handling per shell (S7 is a CSP page only, not read). | Shell process test: shell cannot read `run/local-token`; a shell device token has no `approve` or `admin` scope; `POST .../decide` and chat `decision` refused for it. | V2-A3a (shell), V2-A1 |
| T6 | Hotkey hijack, or a hotkey that opens the mic without a held key | B1 | ADR-0050 §2 push-to-talk; A3a acceptance "hotkey never opens the mic without the key held". | **MEDIUM.** A0c §3.3 Q4 (hotkey collision) is UNANSWERED. Tauri global-shortcut wording is UNVERIFIED (a0c S4). Key-hold semantics (`RegisterHotKey` gives key-down only) UNKNOWN. | Scratch build: second app claims the key, observe what the shell does (fail-closed or silent). Mic state trace: open only between key-down and key-up. | V2-A0c, V2-A3a |
| T7 | Always-on microphone, or capture between acts (incl. pre-speech buffer) | B1 | ADR-0050 §2 "nothing captured between activations"; PV-21 wake word deferred (XR-10). | **LOW** for the decision; **MEDIUM** for design: Blazing-style pre-speech audio (ARCHEUS_V2 §1 item 9) keeps audio before the act. INFERRED: that buffer breaks §2 unless bounded to the act. | Capture-session log: zero capture before key-down; pre-roll discarded on key-up unless inside the act. Indicator check while open. | V2-A1 |
| T8 | Stale audio played after a state change, or on reconnect replay | B2, B3 | ADR-0050 §3: speaks only Core-returned text. V1 replays backlog on reconnect (`api-and-realtime.md:205-209`; `archeus/api/sse.py:214-226`). A3b: one opt-out silences all. | **MEDIUM** (Codex VOICE finding 2). Speech of an Attention item resolved during a delayed synthesis, or interrupted speech restarted after reconnect. Plan A3b now carries a proposed freshness and dedup rule (generation invalidation, revalidation before play, one speech per item id and version across reconnects); owner to confirm (D7). | Playback-generation test: a new state or an interruption invalidates queued audio. Reconnect test: replayed Attention item is not spoken; resolved item is revalidated before play. | V2-A2, V2-A3b |
| T9 | Voice `Message` without modality or engine provenance (PV-3) | B4 | ADR-0050 §9 and ADR-0042 §7 require modality plus engine and version together. V1 has neither (`entities.py:587-603`). | **HIGH until XR-7 decides.** Without provenance, a transcript cannot be traced to an engine, licence or version, and its errors cannot be audited. | Migration test: voice `Message` has non-null modality and engine+version; typed `Message` keeps them null. | V2-A1 (XR-7) |
| T10 | Speech-engine licence conflicts and telemetry | B2, B5 | XR-9 (open) telemetry gate; ARCHEUS_V2 §2 shared gate (NOTICE files, licence attribution, telemetry off and verified). | **HIGH.** PINNED licence facts: Parakeet v3 licence conflict, CC-BY-4.0 on HF metadata vs NVIDIA Open Model License on build.nvidia.com (a0a §Stale-or-true row 13; S12, S13; still unresolved). Piper engine GPL-3.0-or-later (a0b §3, S3). Kokoro with espeak-ng GPLv3 (a0b §4). KittenTTS 2 under a community licence (a0b §6). XTTS-v2 CPML (a0b §7). openWakeWord non-commercial (a0a §11). UNKNOWN: telemetry of any speech engine (not surveyed; XR-9 open). | Licence check and telemetry capture as the production gate for each engine; no shipping of GPL code without the owner's decision (D5). | Licence table in the gate; network capture during A1 and A2 runs; PV-14 config proof per engine. | every speech phase; A0a and A0b reports |
| T11 | Audio leaves the device | B5 | ADR-0050 §8 (cloud STT is a provider, ADR-0035); XR-4 option C. Without C, B5 is closed by design. | **MEDIUM.** Depends on XR-4 and on the engine's own telemetry (T10). | Network capture: zero audio egress when XR-4 is not C; provider rule and data class recorded when C. | V2-A1 |
| T12 | Speech code enters Core | B4 | ADR-0050 §10 and ADR-0003: nothing speech-related in Core. | **LOW** if held. INFERRED risk: a convenient `voice` module inside `archeus/` Python package. Note: a0a row 11 says stdlib cannot capture audio on Windows (PV-1 note) and onnxruntime 1.32 requires Python >=3.11 (a0a §11, S25), which is a packaging pressure toward Core. | Import-boundary test: nothing under `archeus/core/` imports an audio, VAD, STT or TTS module; their deps not in core extras. | V2-A1 gate |
| T13 | A speech component calls a model or holds a provider credential | B2 | ADR-0050 §8: a local VAD, STT or TTS makes no LLM call and holds no provider credential; ADR-0042 §6 model calls only via router. | **MEDIUM.** No component boundary test exists in the V1 tree for this (UNKNOWN). | Dependency and credential test: speech component's env has no provider key; no outbound call to model hosts in the capture. | V2-A1, V2-A2 |
| T14 | Spoken text the screen would not show | B4, B2 | ADR-0050 §3 and P16 §18.1 r8: speak only text Core returned (messages, cards, Attention). | **MEDIUM.** Speech input may include model reasoning if a client passes raw stream text; UNKNOWN whether the client TTS input is restricted to rendered text. | TTS input is a subset of rendered text: test that the TTS source is the message or card text field, never a hidden field. | V2-A2 |
| T15 | New voice route widens the loopback API surface, or bypasses grammar | B3 | ARCHEUS_V2 §2 A1: no new route bypassing the grammar. V1 loopback guard: `auth.py:113-139` host and fetch-metadata checks. | **LOW.** Risk is a new audio route, or voice text sent to a non-message route. | Route-table diff test: no route accepts audio; voice text arrives only through `POST /v1/conversations/{id}/messages`. | V2-A1 |
| T16 | Proactive speech from a source other than Attention or a decided automation | B4, B2 | ADR-0050 §5; A3b acceptance (one opt-out silences all). | **LOW** if held. | Test: TTS trigger set equals Attention items plus decided automations; opt-out silences all paths. | V2-A3b |

Not in the table (out of speech scope, recorded): capability track threats (screen capture, input injection, browser) are §7.

---

## 5. Decisions the owner needs to make

- **D1 (T1, T3)** Can voice-origin text ever drive `approve`, `reject` or a stop confirm? Proposed: never. Needs modality in Core (XR-7 / PV-3) and an enforced refusal, not a client rule.
- **D2 (T3)** Does a spoken "stop" during playback cancel a mission? Options: playback stop only (client-side, ADR-0050 §4 wording fixed to match A2), or a distinct recorded command. This is XR-8; Codex finding 1 requires it resolved before A2.
- **D3 (T5)** Which token does a desktop shell or WebView use? Proposed: a paired device token with `observe` plus `control` only, never `run/local-token`.
- **D4 (T2)** Time-to-live on a card's `action_hash` and whether `expected_version` is mandatory for chat-posted decisions.
- **D5 (T10)** Are GPL-licensed engines (Piper, Kokoro with espeak-ng) acceptable in a shipped build, or only in a separately installed component? And which Parakeet licence applies (conflict open)?
- **D6 (T10, T11)** XR-4 placement (A, B or C) and raw-audio retention (none, or time-boxed). Proposed: no retention of raw audio.
- **D7 (T8)** Freshness rule for spoken Attention: revalidate the item before play, drop queued playback on reconnect, and speak each item id and version once. Proposed in plan A3b; confirm.
- **D8 (T6)** Hotkey collision behaviour: fail-closed (no capture, visible error) or silent. Needs the A0c probe answer.
- **D9 (T7)** Pre-speech buffer: allowed (bounded to the act, discarded on key-up) or forbidden. Blazing's 0.5 s pre-speech idea needs a call.
- **D10 (T9)** XR-7 timing: V1 nullable column now (a), or with A1 (b). Recommendation in the doc is (b); this threat entry needs the answer.
- **D11 (T13)** Confirm no speech component may hold a provider credential or call a model, as a testable rule.

---

## 6. Open facts (UNKNOWN) that block acceptance

1. Telemetry of each speech engine (T10).
2. Hotkey collision and key-hold behaviour in the shell (T6; A0c Q4).
3. CSP and token handling in each shell candidate (T5; A0c S7 not read).
4. Whether `action_hash` expires (T2).
5. Parakeet v3 licence (T10).
6. Windows TTS quality, latency and Italian (a0b gaps; not measured).

## 7. Out of scope here (for the record)

- Codex `CODEX-REVIEW-v2-assistant.md` P1 (ARCHEUS_V2 A4 and A5 gates): addressed in the plan. A4 and A5 now require PV-20 built and admitted for production with confinement tests passing (ADR-0051 superseding timing). That is the capability track; it still needs its own threat entry before A4 and A5.
- Screen capture, desktop input injection, browser control: separate entries (ADR-0050 §11).
