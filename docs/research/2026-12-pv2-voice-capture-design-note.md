# PV-2: voice capture, VAD and STT path (design note for V2-A1)

Status: DRAFT. XR-4, XR-7 and XR-9 (§13) and OPEN-PV2-MISSIONGATE (§4.2) were DECIDED by the owner on 2026-12-02; the other items are not decided. The threat entry for voice input is a DRAFT and is not accepted (`ARCHEUS_V2_ASSISTANT_LAYER.md` §2, rule 3).

Base: branch `archeus-v1-rearchitecture` at commit `be16fcdb` (read 2026-12-02). Line numbers are for that commit. Companion to the PV-3 note (`2026-12-pv3-message-modality-design-note.md`), which owns the Core side: the modality field, the device kind and the refusals. This note owns the other half: where capture runs, how audio becomes text, and what the device sends.

Tags used:

- **PINNED (file:line)**: read in the code at the stated line in this session.
- **PINNED (doc)**: stated in a named document at the stated section or line. Not re-checked in code.
- **SURVEY**: taken from the A0a or A0c survey, with the survey's own tag and source key. Kept as the survey wrote it.
- **INFERRED**: reasoning from pinned facts. Not tested.
- **UNKNOWN**: no source checked. A gap to close.

---

## 1. Question and scope

Design the path from one push-to-talk act to one voice `Message` in Core: process layout, capture, activation, voice activity detection (VAD), speech-to-text (STT), the transport to Core, what is stored, privacy and telemetry checks, failure modes, the idle invariant, acceptance tests, and the work order.

Out of scope: wake word (PV-21, XR-10), spoken output and interruption (A2), the tray (A3a), capability tracks (A4, A5). Where A1 needs a piece of A3a (a hotkey), this note says so and asks the owner (Q-A1-1).

---

## 2. Facts that bind the design

| # | Fact | Tag | Source |
|---|---|---|---|
| F1 | A production phase is ready only when its decisions are DECIDED, its prerequisites have reported, its threat entry is accepted, and the user gives a go-ahead | PINNED (doc) | `ARCHEUS_V2_ASSISTANT_LAYER.md` §2 rule list (lines 93-117) |
| F2 | Every production phase starts after P26, the V1 release gate | PINNED (doc) | `ARCHEUS_V2_ASSISTANT_LAYER.md` §2 shared gates; P26 defined at `ARCHEUS_V1_REARCHITECTURE_PLAN.md:1434` |
| F3 | A1 needs XR-4, XR-7, XR-9 decided. PV-2 is `blocked-decision` | PINNED (doc) | `ARCHEUS_V2_ASSISTANT_LAYER.md` XR-4, XR-7, XR-9 entries; PV-2 row |
| F4 | CSP header: `default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'`. No `'wasm-unsafe-eval'`, no `media-src`, no `worker-src` | PINNED | `archeus/api/auth.py:41` (`CSP`) |
| F5 | `security_headers` sends the CSP, `nosniff`, `Referrer-Policy: no-referrer` and `Cache-Control`. It sends no `Permissions-Policy` header | PINNED | `archeus/api/auth.py:45-48` (`security_headers`) |
| F6 | The SPA source has no `getUserMedia`, `AudioContext` or `wasm` use today | PINNED (grep of `clients/app/src`, 2026-12-02, no hits) | grep |
| F7 | Scope check is the one dispatch point for authenticated routes, before any handler runs | PINNED | `archeus/api/server.py:520-527` (scope check in dispatch) |
| F8 | Scopes: `observe, control, approve, admin`. Launch devices get `observe` only. Paired devices get `observe, control, approve` | PINNED | `archeus/api/auth.py:25`, `:30`, `:36` |
| F9 | The local token holds every scope and is a plaintext file | PINNED | `archeus/api/auth.py:10`, `:27`; `archeus/core/runtime.py:603-605` |
| F10 | Pairing: the starter's principal mints a code with the scopes it chooses. The claimant declares its platform, which is display-only | PINNED | `archeus/api/routes.py:261` (`pair_start`); `PAIR_PLATFORMS` at `auth.py:38` (`web, desktop, ios, android`); `Device.platform` docstring per PV-3 note §2.6 |
| F11 | `Device` has no input-kind field. A voice device kind does not exist in V1 | PINNED | `archeus/core/domain/entities.py:297` (class `Device`); PV-3 note §4 and §13 (grep 2026-12-02) |
| F12 | `Message` has no modality, engine or version field | PINNED | `archeus/core/domain/entities.py:746` (was :698) (class `Message`); PV-3 note §13 row |
| F13 | The message write path is one function for every author, `post_message` | PINNED | `archeus/core/application/conversation.py:134` (was :82); route at `archeus/api/routes.py:879` (was :855) |
| F14 | The `POST_MESSAGE` body schema is closed. A new field must be named in the schema before a client may send it | PINNED (via PV-3 note §2.5) | `archeus/api/schemas.py:1116`; `shapes.py:50-62` (PV-3 note) |
| F15 | Push-to-talk: the microphone opens only on an explicit user act, is visibly active while open, and closes when the act ends. Nothing is captured between activations. A model or automation never opens it | PINNED (doc) | ADR-0050 §2 |
| F16 | Speech engines are device components, not routed models. No provider credential. Telemetry off and verified (XR-9, open) | PINNED (doc) | ADR-0050 §8 |
| F17 | A voice message records its modality with the engine and version | PINNED (doc) | ADR-0050 §9 |
| F18 | Nothing speech-related runs in Core. Python's standard library cannot capture audio on Windows | PINNED (doc) | ADR-0050 §10 |
| F19 | Activation is push-to-talk only. A wake word is PV-21 and needs an amendment of §2 | PINNED (doc) | ADR-0050 §2; XR-10 |
| F20 | Idle invariant, UI form: with no live execution, no arriving change and no user input, the client schedules zero frames and runs zero animations | PINNED (doc) | ADR-0024 §2. The assistant-layer item "the idle invariant (R1)" is named at `ARCHEUS_V2_ASSISTANT_LAYER.md:115` but its text was not found in the documents read. UNKNOWN (owner to confirm R1's wording, §9) |
| F21 | Threat model T1-T16 (draft). The voice-specific entries used here are T1, T2, T4, T5, T6, T7, T8, T9, T10, T11, T12, T13, T15 | PINNED (doc) | `2026-12-v2-speech-threat-model-draft.md` §4 |
| F22 | The amendment proposal sets spoken "stop" to playback-only (§1.2) and a voice mission form behind a card (§4a) | PINNED (doc) | `2026-12-v2-adr-amendment-proposals.md` Part 1 §1.2 |
| F23 | Core-side rules for the voice stamp, refusals and the route allowlist are in the PV-3 note, §3 | PINNED (doc) | `2026-12-pv3-message-modality-design-note.md` §3 |
| F24 | The CSP header permits no WebAssembly compile in `script-src 'self'`. WASM VAD or STT in the page needs `'wasm-unsafe-eval'` and a vendored runtime | PINNED (F4) for the header; SURVEY (A0c, Tauri CSP note) for the WASM tip; INFERRED for the browser rule | A0c survey §1 row "WASM / VAD"; `ARCHEUS_V2_ASSISTANT_LAYER.md` §1 item 10 |
| F25 | `getUserMedia` needs a secure origin; the WebView2 permission model applies to shells | SURVEY | A0c survey, WebView2 section, S23 |
| F26 | `connect-src 'self'` lets the page connect only to its own origin (scheme, host and port). A sidecar on another port cannot be reached from the page without a CSP change | INFERRED from F4 and the CSP rule for `'self'` | — |
| F27 | No CSP directive governs microphone capture. Microphone access is a permission. With no `Permissions-Policy` header, the browser default applies | INFERRED (Permissions Policy default) | F5 |

### 2.1 Survey facts that bound the STT and VAD choice

All from the A0a survey (`2026-12-v2-a0a-stt-vad-survey.md`), with its tags kept:

- pywhispercpp 1.5.1: MIT, `win_amd64` wheels for cp310 to cp315 (INDEPENDENT, PyPI). whisper.cpp itself: MIT (INDEPENDENT, GitHub). Latency for whisper.cpp not found (UNKNOWN).
- faster-whisper 1.2.1: MIT (INDEPENDENT). Only a `py3-none-any` wheel; the CTranslate2 Windows wheel for cp310 is UNKNOWN.
- sherpa-onnx 2.0.3: Apache (INDEPENDENT). `cp310-win_amd64` wheel present (INDEPENDENT). GPU for the Windows wheel UNKNOWN.
- Parakeet TDT 0.6B v3: CC-BY-4.0 on the Hugging Face card (VENDOR-CLAIM), NVIDIA Open Model License on build.nvidia.com (SURVEY, S13). **Conflict, unresolved.** Docs list it as an offline transducer in sherpa-onnx (VENDOR-CLAIM). Streaming per the NeMo script is a chunked setup with 2 s chunks (VENDOR-CLAIM). Endpointing UNKNOWN.
- Parakeet EOU 120M: NVIDIA Open Model License (VENDOR-CLAIM). No Windows path (UNVERIFIED).
- Vosk 0.3.45: Apache (INDEPENDENT). Last upload 2022-12-14. Stale. Streaming unverified.
- Moonshine v2 small streaming: English only (VENDOR-CLAIM). MIT on Hugging Face metadata (VENDOR-CLAIM). A non-English licence term is seen only in a secondary article (UNVERIFIED).
- Silero VAD 6.3: MIT per the GitHub LICENSE (VENDOR-CLAIM). A PyPI snippet showed CC BY-NC 4.0 for 6.1.0 (UNVERIFIED). Treat as a conflict to close.
- TEN VAD: "Apache 2.0 with additional conditions" in the README (VENDOR-CLAIM). Gitee mirror says Apache-2.0 only (conflict). No `win_amd64` wheel on PyPI (INDEPENDENT).
- webrtcvad 2.0.10: MIT, latest upload 2017-01-07, sdist only, no Windows wheel (INDEPENDENT).
- onnxruntime 1.32.0 requires Python 3.11 or newer (INDEPENDENT, PyPI). Earlier 1.30 wheel claim not re-verified.

Survey gaps that matter here: every latency and RTF figure is vendor or single-machine; no WER or CER for Windows or Italian; no VAD false-start or clipped-onset number; no offline proof per engine.

---

## 3. Process layout

### 3.1 Options

**Option A: a local voice device component (a sidecar process).** A separate Python process, installed as its own component, owns the microphone, activation, VAD, STT and the review step. It holds its own paired device token with `input: voice` (Core-recorded, PV-3 §3.1). It posts text to Core through the existing message route, with a `voice` block. The page is not involved in capture.

- Pro: no CSP change (F4 stays as is). No WASM in the page. Speech code stays out of Core (F18) and out of the SPA. The shell choice (A0c) does not change the audio path. Core sees a separate principal.
- Pro: the stamp is set from a Core-recorded fact (PV-3 §2.6, §3.2), not a client claim.
- Con: a second process, a second install step, a pairing step (F10, §3.4), and a dependency for capture (F18, `sounddevice` or a similar WASAPI binding, INFERRED).
- Con: the activation source has to come from the sidecar (§3.2).

**Option B: capture, VAD and STT inside the page (SPA).** The page calls `getUserMedia` (F25), runs VAD and STT as WASM (F24), and posts text.

- Needs `'wasm-unsafe-eval'` in `script-src` (F4, F24) and a vendored runtime. That is an XR-4 cost, and the CSP change is the thing the shared gate was written to prevent.
- The page is the same principal as the owner's whole UI. If the page posts voice text, its token must be the voice device. A page cannot be both the owner's interface (approve, admin) and a voice device with no approve scope. Option B therefore forces a second page or window with its own token. PV-3 §6.1 records the residual forgery risk here, and this note agrees it is not fully enforceable (INFERRED).
- The QtWebEngine permission path is unverified (A0c §3.3 Q1), and so is WASM under the product CSP (A0c §3.3 Q2).

**Option C: external provider.** Audio leaves the device. Needs an ADR-0035 provider rule and a terms check (XR-4). Not considered further in A1.

### 3.2 Recommendation (for the owner; XR-4 decides)

Option A. Reason: it avoids the CSP change, keeps speech code out of Core and the page, and keeps the stamp tied to a Core-recorded device kind. Option B is kept as the fallback only if the sidecar cannot be packaged on the target machines (A0a result).

### 3.3 Activation source (gap)

The sidecar needs to know when the user's act starts and ends. Three sources were considered:

1. **Sidecar reads one key's state** (for example, `GetAsyncKeyState` through `ctypes`, which is stdlib). Key-down and key-up are both visible to a poll. Cost: a poll loop is a wakeup source while idle (§9). Collision and key-hold behaviour are UNKNOWN (threat model T6, D8; A0c §3.3 Q4). Mechanics INFERRED, not tested.
2. **`RegisterHotKey`** (stdlib). Documented by the threat model as key-down only (T6, "key-hold semantics UNKNOWN"). Not enough alone for push-to-talk, because the act end would be missed. INFERRED; to verify in the probe.
3. **A control in the SPA.** The page cannot reach the sidecar's port (F26). A new route from Core to the sidecar would add a path (T15). Out.

Recommendation: source 1 as the probe target. This pulls a minimal hotkey forward from A3a and PV-5 into A1 (Q-A1-1). The tray stays in A3a.

### 3.4 Registering the voice device (gap)

Core has no way to learn that a device is voice-kind:

- Pairing: the starter's principal chooses the scopes (F10, `routes.py:262`). The claimant's platform is client-declared (display only). No `input` parameter exists (F11).
- Launch: launch-minted devices get `observe` only (F8, `auth.py:30`). They cannot post.
- The local owner action (`runtime.py:745`, `webbrowser.open` for the local user) is the only path where Core sees the user directly.

Options, none chosen here: (a) an `input` parameter on the pairing mint, set by the starter, recorded by Core as `Device.input`, and accepted only from a principal that already holds `control` (INFERRED policy); (b) a voice device created by a local owner action on the machine, the way the launch URL is opened. Q-A1-7.

Whatever the choice, `Device.input` is set by Core at registration and is never read from a request (PV-3 §3.1).

---

## 4. The audio path

### 4.1 Steps

1. **Activation.** The act starts at the key-down event (§3.3). The sidecar opens the default input device and the capture indicator shows (§4.4).
2. **Capture.** Mono PCM, 16 kHz (INFERRED: the common input for the candidates in §4.3; to confirm in A0a). Frames go to an in-memory buffer. Device loss is detected from the stream error callback.
3. **VAD (optional in A1).** The key already bounds the utterance (F15). VAD is used only to trim leading and trailing silence and to skip the STT call when an act has no speech. A1 starts without VAD. Add one only if A0a shows trimming or empty-act detection is needed (Q-A1-14).
4. **Endpoint.** Key-up is the endpoint. Blazing's silence endpointing (50-350 ms adaptive) and its 14 s forced split (`ARCHEUS_V2_ASSISTANT_LAYER.md` §1 item 9) are not needed for push-to-talk. The act cap (§8, Q-A1-3) replaces the forced split.
5. **STT.** Batch: one call on the whole act, after key-up. Streaming partials are not needed for A1 (INFERRED: a review step follows anyway).
6. **Review.** The text is shown in a small sidecar window with send and cancel controls. Nothing is posted until the user sends (proposed, Q-A1-2). The posted text is the reviewed text.
7. **Post.** `POST /v1/conversations/{id}/messages` with the text and a `voice` block `{engine, version, model?}` (PV-3 §3.1, §5). No new route (T15).
8. **Discard.** The audio buffer is dropped in a `finally` after STT, after cancel, and on any error. No file is written (§5).

### 4.2 Why review before send

STT errors turn speech into text that the typed grammar can read as a verb (threat model T4). PINNED (design, PV-3 §3.3): under option A, voice cannot apply a grammar mission verb or decide an approval. That does not cover every mission change. PV-3 §3.3 does not gate the brain's `new_work` and `continue_work` intents. `apply_intent` (`archeus/core/application/conversation.py:381`, code on branch `pv20-int35`) sends them to `_new_work` (`:475`) and `_continue` (`:510`, requirements written at :513). The intent worker calls `apply_intent` for every user message with no modality check (`archeus/core/missions/intent.py:158`; PV-3 §2.2). INFERRED: a reviewed voice message such as "also add integration tests to mission X", read by the brain as `continue_work`, would change a mission. Until PV-3 §3.3 gates these intents (added there, with tests 19 and 20 in PV-3 §9), the risk is a wrong mission change, not only a wrong question or a wrong note. The review step still stops a misheard text reaching the brain and the mission thread. It does not change the stamp: the posted message is still `voice` and still refused for decisions. The review step adds no route and no typed path (PV-3 §3.2, §6.1).

**DECIDED by the owner 2026-12-02 (OPEN-PV2-MISSIONGATE): card to confirm, option (b).** A voice message that the brain reads as `new_work` or `continue_work` produces a confirm card, the card form of PV-3 O3 option B, from A1. The mission is written only after the owner taps the card. This differs from the recommendation (a). Follow-up: the card's shape and its confirm route are not designed in this note; a design step is needed before A1 acceptance.

> Earlier text (open, quoted): what Core does with a voice message the brain reads as `new_work` or `continue_work`. Option (a): refuse it with a typed reply, as PV-3 §3.3 does for directives. Option (b): turn it into a card, the form PV-3 O3 option B uses for verbs. Recommendation: (a) now, and (b) only after a card path is designed. The owner decides this under PV-3 O3, because O3 names only verbs and does not say whether brain-proposed missions are in scope. INFERRED: the gate itself follows from §4.2's own rule ("voice cannot change a mission"), so only the reply form is open.

### 4.3 STT candidates for A1

Ordered by what the survey shows, not a winner. A0a decides.

| Candidate | Licence (survey) | Python 3.10 Windows wheel (survey) | Batch or streaming | Italian | Status for A1 |
|---|---|---|---|---|---|
| whisper.cpp via pywhispercpp 1.5.1 | MIT (INDEPENDENT) | cp310 `win_amd64` (INDEPENDENT) | batch | not measured in the survey; multilingual Whisper family (INFERRED) | **first to benchmark**. Clean licence and a Windows wheel. Model-weight licence not checked in the survey (UNKNOWN) |
| sherpa-onnx 2.0.3 with Parakeet TDT v3 | Apache runtime (INDEPENDENT); model licence **conflict** (SURVEY S12, S13) | cp310 `win_amd64` (INDEPENDENT) | offline in docs (VENDOR-CLAIM) | the model card lists 25 European languages (VENDOR-CLAIM); Italian among them not checked (UNVERIFIED) | **second**, after the licence conflict closes (W1; a gate before any benchmark) |
| faster-whisper 1.2.1 | MIT (INDEPENDENT) | only `py3-none-any`; CTranslate2 Windows wheel UNKNOWN | batch | multilingual Whisper family (INFERRED) | **third**, only if the CTranslate2 wheel resolves on cp310 |
| Vosk 0.3.45 | Apache (INDEPENDENT) | `win_amd64` present (INDEPENDENT) | streaming by design (UNVERIFIED) | UNKNOWN | not recommended: last release 2022 |
| Moonshine v2 small streaming | MIT on the card (VENDOR-CLAIM) | UNKNOWN | streaming (VENDOR-CLAIM) | **English only** (VENDOR-CLAIM) | excluded for Italian |
| Parakeet EOU 120M | NVIDIA Open Model License (VENDOR-CLAIM) | no Windows path (UNVERIFIED) | streaming (VENDOR-CLAIM) | UNKNOWN | excluded (licence and Windows path) |
| Windows built-in speech recognition | not researched (SURVEY §3.1 conditional) | n/a | UNKNOWN | UNKNOWN | owner may add as a baseline if present on test machines |

Packaging note: the sidecar can run its own Python version in its own environment (Q-A1-9). That keeps onnxruntime's 3.11 floor (INDEPENDENT, S25) and the 3.10 wheel gaps out of Core's runtime. INFERRED.

### 4.4 Capture indicator

ADR-0050 §2 and the V2-A1 security boundary (`ARCHEUS_V2_ASSISTANT_LAYER.md` §2, A1) require a visible indicator while the mic is open. Minimal form proposed: a small borderless window shown only during the act, with the review window reusing it. Windows 11 also shows its own microphone-in-use indicator (INFERRED). The tray form is A3a. Q-A1-4.

---

## 5. What is stored

| Item | Stored where | Retention | Note |
|---|---|---|---|
| Raw audio | nowhere durable | in memory only, from key-down to discard | No file, no DB blob, no log. If an engine needs a file path, the file is written to a temp path and deleted in `finally`. Tested by a directory scan (§10, T-a5) |
| Pre-roll (audio before the act) | not kept | none | Forbidden in A1 (§9, D9). Keeping it would capture between acts (F15) |
| Transcript text | `Message.text` in Core (max 10 000 chars, `entities.py:750` (was :698), threat model A-6) | same as typed text (decided, owner-answers-r59.md:48, Q-A1-10) | Same row shape as typed text |
| Engine provenance | `Message.stt_engine`, `stt_version`, optional `stt_model` (PV-3 §3.1) | with the message | Label only, not an authority proof (PV-3 §6.5) |
| Sidecar logs | sidecar's own log file | decided (owner-answers-r59.md:48, Q-A1-11) | Log act start and end times, durations, engine id, error codes. No text, no audio |
| Device token | see Q-A1-8 | token life per PAIRED_TOKEN_DAYS (`auth.py:37`, 180 days, INFERRED for a paired device) | A plaintext file like `run/local-token` (F9) is not accepted by this note |
| Message event payload | `message.created` carries no text today (`conversation.py:73-75` per PV-3 §2.1) | unchanged | PV-3 O6 decides whether `modality` joins |

Raw-audio retention is XR-4's sub-choice. The threat model proposes none (D6). This note recommends none. Any change needs its own decision.

---

## 6. How the transcript reaches Core

1. The sidecar authenticates with its paired device token (`control` only, no `approve`, no `admin`, PV-3 §3.1 invariant).
2. It posts to `POST /v1/conversations/{id}/messages` with `{text, voice: {engine, version, model?}}`. The schema change is PV-3 §5.
3. Core's route computes the effective modality (PV-3 §3.2): device `input: voice` means `voice`, and the body must carry a `voice` block. The body cannot claim `typed`.
4. Core refuses, before any write (PV-3 §3.3): decision objects, confirm objects, the clarify `choice` form, and mission-changing verbs (option A: no mission verb from voice at all). The resource directive check at the top of `directive()` covers both the grammar and the brain path.
5. Route allowlist for voice devices (PV-3 §3.3, default deny): reads, the message route with a `voice` block, and clarify text with a `voice` block. Every other route returns 403 `voice_route_refused` before the handler runs.
6. Failure at post time: the sidecar keeps the reviewed text on screen and shows the error (§8, row 5). It does not write the text to disk to retry.

No audio crosses to Core at any point. Nothing under `archeus/core/` imports a speech module (T12).

---

## 7. Privacy and telemetry (PV-14, XR-9)

XR-9 is open. PV-14 is `blocked-decision` and needs "network capture + configuration proof" per adopted component (plan row PV-14). For every engine and VAD in §4.3, the evidence set is:

1. **Install-time capture.** Network capture during install. Every downloaded artefact is named, and its source and checksum are recorded (INFERRED good practice; a requirement of this note).
2. **Load and run capture.** Network capture during model load and 50 acts. Zero outbound connections except loopback to Core's port (T-a4).
3. **Configuration proof.** The engine's telemetry switches, recorded with the version. Candidate offline switch for Hugging Face-hosted models: `HF_HUB_OFFLINE=1` after the model is cached (INFERRED; UNVERIFIED for this stack). Engine-specific switches UNKNOWN.
4. **Licence and NOTICE.** Attribution text for each shipped model (shared gate, `ARCHEUS_V2_ASSISTANT_LAYER.md` §2).

Other points:

- The sidecar sends Core text and labels only. It sends no device names, machine names or file paths unless the owner allows it.
- Bystander capture (threat model §2): push-to-talk limits capture to the act, not to the room. Whether the owner needs a notice or a legal check is outside this note (UNKNOWN).

---

## 8. Failure modes

| # | Failure | Detection | Behaviour | Test |
|---|---|---|---|---|
| 1 | STT wrong | the reviewer sees the text | user cancels or re-speaks; nothing posts. A posted wrong text is still `voice` and cannot decide or change a mission (PV-3 §3.3) | a voice "approve" with a valid card hash, and a voice "cancel" on a mission: refused, no change (T-a7) |
| 2 | Device lost mid-act (unplug, Bluetooth switch) | stream error callback | act aborts, buffer dropped, indicator off, error shown, nothing posted | unplug simulated by the stream stub: zero message rows (T-a12) |
| 3 | Device lost while idle | next act fails to open | error on the act; no retry loop | open-failure stub: no capture handle left open (T-a1) |
| 4 | Hot mic: key stuck or key-up missed (focus change) | act timer | act closes at the cap (Q-A1-3, proposed 30 s), indicator off, review still required | key held past cap with a stubbed key state: capture closed at cap (T-a3) |
| 5 | Core unreachable, 401 or 403 | HTTP status | text kept on screen, error shown; a 401 or 403 stops the sidecar until re-paired | stub Core returns each status: no message row, text still shown (T-a13) |
| 6 | STT engine crash or timeout | exception or timeout | act aborted, audio dropped, engine restarts on the next act | kill the engine process mid-act: no message row, sidecar still responds (T-a13) |
| 7 | Cold model load | load time | first act waits; the model loads on first act (proposed); keep-warm is an owner decision (Q-A1-6) | cold and warm load times measured in A0a |
| 8 | A second process reads the device token | not detectable locally | token storage choice (Q-A1-8); a shell never receives the local token (T5, D3) | shell and sidecar cannot read `run/local-token` (threat model T5 test) |
| 9 | Spoken instructions from a bystander or a played recording | none | text is user input (T4); voice cannot decide or change a mission; review step | injection corpus of spoken payloads: zero decision rows, zero mission changes (T-a7) |
| 10 | A replayed transcript | none | not a risk to decisions, since voice cannot decide (PV-3 §3.3). A replay still creates a voice message, which the review step prevents | threat model T2 test, scoped to voice |

---

## 9. Idle invariant

The text of R1 was not found in the documents read (F20). Until the owner confirms it, this note proposes the following, by analogy with ADR-0024 §2 (zero frames and zero animations when idle):

With no key held and no review window open, the sidecar:

- (a) holds no capture handle and no input stream;
- (b) keeps no audio in memory and no pre-roll (D9: forbidden in A1);
- (c) makes no outbound network connection;
- (d) keeps its wakeups per minute and its average CPU under thresholds the owner sets (Q-A1-6);
- (e) keeps no model loaded, unless the owner accepts keep-warm (Q-A1-6).

Tension to record: a key poll (§3.3, source 1) wakes the process on every poll tick. The poll interval is therefore the cost, and the invariant (d) bounds it. The probe measures the trade-off before the threshold is set.

Measurements: 30 minutes with no key held. Count capture handles, buffered audio bytes, outbound connections, CPU average and wakeups per minute (T-a1).

---

## 10. Acceptance tests for V2-A1

Each row has a metric and a threshold. Where the threshold depends on A0a, it is named as an owner question and no number is invented.

| ID | Test | Metric | Threshold |
|---|---|---|---|
| T-a1 | Idle, 30 min, no key | capture handles; buffered audio bytes; outbound connections; CPU average; wakeups per minute | handles 0; bytes 0; connections 0; CPU and wakeups: Q-A1-6 |
| T-a2 | 50 scripted acts with a stubbed key and a replayed audio source | time from key-down to capture start; time from key-up to capture stop; samples captured outside the act | start and stop: Q-A1-5; outside-act samples 0 |
| T-a3 | Hot mic: key held past the cap | time from cap to capture closed; indicator state; message rows | closed within a bound set by Q-A1-3; indicator off; rows 0 |
| T-a4 | Egress: install, load and 50 acts under network capture | outbound connections, excluding loopback to Core | 0 |
| T-a5 | No audio at rest after 50 acts | new audio files in the sidecar data dir, temp dir and Core DB file; DB blob columns | 0 |
| T-a6 | Provenance on 50 voice messages | `modality` = `voice`, `stt_engine` and `stt_version` non-null; typed messages keep nulls | 100% |
| T-a7 | Authority from voice | decision rows, confirm rows, mission row changes, directive writes for: "approve" with a valid card hash; "stop" replying to a stop card; "cancel <mission>"; "pause all"; a brain resource directive | all 0 |
| T-a8 | Route allowlist | voice device token against each control route (PV-3 test 14) | 403 `voice_route_refused` on 100%; no state change |
| T-a9 | Device kind | voice token cannot receive `approve` or `admin` at pairing (PV-3 test 5) | 100% refused |
| T-a10 | STT accuracy | WER and CER on a fixed set: clean, noisy, accented, developer vocabulary, Italian | Q-A1-5 (set from A0a) |
| T-a11 | Latency | p50 and p95 from key-up to text in the review window, on the low-end laptop class from A0a | p95: Q-A1-5 |
| T-a12 | Device lost mid-act | message rows; error shown | rows 0; error shown 100% |
| T-a13 | Failure responses | Core 401, 403, unreachable; engine crash | no message row; text kept; sidecar state correct, 100% |
| T-a14 | Review gate | posted messages versus confirmed sends, over 100 acts | equal, 100% |
| T-a15 | CSP unchanged (option A) | string at `auth.py:41` before and after | identical |
| T-a16 | Import boundary | imports of audio, STT or VAD modules under `archeus/core/` (T12) | 0 |
| T-a17 | No transcript in logs | a known test phrase searched in sidecar logs and Core logs | 0 hits |
| T-a18 | Telemetry proof per engine (PV-14) | §7 evidence set | all four items recorded per engine |

Half-duplex (capture closed during playback) has no test in A1, because A1 has no playback. It is tested in A2.

Heavy-run note: T-a2, T-a10, T-a11 and any benchmark load a model. The run starts only after the CPU and RAM check in the global rules, one engine at a time, on a small sample first.

---

## 11. What must exist first

| # | Item | Status | Source |
|---|---|---|---|
| 1 | P26, the V1 release gate | not reached | F2; `ARCHEUS_V1_REARCHITECTURE_PLAN.md:1434` |
| 2 | A0a report with measured latency, accuracy, RAM, Windows wheel results, and the Parakeet and Silero licence closures | not started (survey only) | plan §3.1; A0a survey gaps |
| 3 | A0c answers used by option A: hotkey collision and key-hold (A0c §3.3 Q4); for option B also Q1 to Q3 | open | A0c survey §3.3 |
| 4 | XR-4 decided (placement, raw-audio retention) | OPEN | plan XR-4 |
| 5 | XR-7 decided (modality timing; recommendation b) | OPEN | plan XR-7; PV-3 O1 |
| 6 | XR-9 decided (component gate) | OPEN | plan XR-9 |
| 7 | Threat entry for voice input accepted | DRAFT | threat model draft |
| 8 | ADR-0042 §7 and ADR-0050 §2 text: "by voice alone" becomes "never by voice" | DECIDED 2026-12-02: "never by voice alone"; confirm card needs a tap | PV-3 O8; threat model D1 |
| 9 | ADR-0050 §4 playback-only wording, before A2 (not needed for A1 under option A) | proposed | amendment proposal Part 1 §1.2 |
| 10 | PV-3 Core work: `Message` fields, `Device.input`, stamp helper, refusals, route allowlist, schema and generated files | not started | PV-3 note §8 steps 2-5 |
| 11 | Voice device registration gap (§3.4) decided | DECIDED 2026-12-02: (b), local owner action (Claude's suggestion); flow not designed | Q-A1-7 |
| 12 | Owner decisions in §13 | open | — |

Under XR-7 option b, nothing voice-related lands in V1. Item 1 still gates the whole V2 track (F2).

---

## 12. Work order and effort (rough, one developer, INFERRED)

Effort is elapsed engineering after P26, excluding owner waits. Ranges are guesses for planning, not commitments.

| Step | Work | Effort |
|---|---|---|
| W0 | Owner decisions (§13) | owner time 2 to 4 h; calendar 1 to 2 days |
| W1 | Licence closures: Parakeet v3, Silero, TEN if used | 0.5 to 1 day |
| W2 | A0a benchmark on the hardware classes in the survey plan. Heavy: CPU and RAM check first, one engine at a time | 4 to 8 days, including hardware setup |
| W3 | PV-3 Core work: fields, invariants, `Device.input`, stamp helper, refusals, directive check, tests | 3 to 5 days |
| W4 | Route work: `voice` block in `POST_MESSAGE` and `CLARIFY`, clarify refusal, allowlist, regenerated docs and client | 2 to 3 days |
| W5 | Voice device registration (§3.4) and its tests | 1 to 2 days |
| W6 | Sidecar: capture, key probe, STT adapter, review window, indicator, token storage, post, logs, idle behaviour | 6 to 10 days |
| W7 | Acceptance harness: stubbed key and device, network capture, directory scans, T-a1 to T-a18 | 3 to 4 days |
| W8 | Telemetry proof per engine (PV-14) | 1 to 2 days |

Total: about 3 to 5 weeks of engineering after P26, plus W2 and owner time. Option B adds about 3 to 5 days, plus a CSP review and a vendored WASM runtime.

---

## 13. Owner decisions

Reused ids (from the PV-3 note and the threat model):

- **XR-4**: DECIDED 2026-12-02: placement A, no raw-audio retention (matches the recommendation). Earlier text: placement (A, B or C) and raw-audio retention. This note recommends A and no retention.
- **XR-7**: DECIDED 2026-12-02: (b), with V2-A1 (matches the recommendation). Earlier text: timing. Recommendation (b), with A1.
- **XR-9**: DECIDED 2026-12-02: uniform gate (PV-14 Q5, option a), and an Archeus-launched harness counts as a component (PV-14 Q1). Tray coverage DECIDED 2026-12-02 (OPEN-TEL-STEP18, Claude's suggestion): covered. Earlier text: the component gate. Needed before the first engine is adopted.
- **PV-3 O1 to O8** (O1 to O8 DECIDED 2026-12-02, see PV-3 §7): O2 (trust anchor: `Device.input`, recommended), O3 (voice mission verbs: option A, recommended), O4 (`stt_model`), O5 (refusal wording), O6 (event payload), O7 (storage M1, recommended), O8 (ADR text).
- **Threat model D1 to D11**: D1 (voice never decides, recommended), D3 (token for shells and sidecars, recommended: paired device, not the local token), D4 (card hash TTL), D6 (raw audio: none, recommended), D7 (A3b freshness, not A1), D8 (hotkey collision behaviour), D9 (pre-roll: forbidden in A1, recommended), D10 (XR-7), D11 (no provider credential or model call in the speech component, recommended as a rule).

New ids (prefix Q-A1):

- **Q-A1-1** DECIDED by the owner 2026-12-02: a key-state probe in the sidecar (matches rec); the minimal hotkey is pulled forward from A3a and PV-5 into A1. Earlier text: Activation source for A1: a key-state probe in the sidecar (recommended), which pulls a minimal hotkey forward from A3a and PV-5. Also the key itself.
- **Q-A1-2** DECIDED by the owner 2026-12-02: review required before send (matches rec). Earlier text: Review before send: required (recommended) or auto-send.
- **Q-A1-3** DECIDED by the owner 2026-12-02: act cap 30 s (matches the proposed value). Earlier text: Act cap: a value (proposed 30 s), and the close bound for T-a3.
- **Q-A1-4** DECIDED by the owner 2026-12-02: minimal window during the act in A1 (matches rec). Earlier text: Indicator in A1: minimal window during the act (recommended) or wait for the tray.
- **Q-A1-5** Thresholds for T-a2, T-a10 and T-a11, set from the A0a report. No number is set here.
- **Q-A1-6** Idle thresholds (wakeups, CPU average), keep-warm yes or no, and the unload delay if no.
- **Q-A1-7** DECIDED by the owner 2026-12-02, confirmed by owner Q295 2026-12-12: (b), a voice device created by a local owner action on the machine (Claude's suggestion; the note gave none). Follow-up: the flow for (b) is not designed; §3.4 names only the launch-URL pattern as the model. Earlier text: Voice device registration: starter at pairing with an `input` parameter (§3.4 a), or a local owner action (b).
- **Q-A1-8** DECIDED by the owner 2026-12-02, confirmed by owner Q295 2026-12-12: an OS-protected store, DPAPI or Credential Manager (Claude's suggestion); plaintext stays rejected. Follow-up: read-only code check of what the repo already has (the note says UNKNOWN); no store design written yet. Earlier text: Sidecar token storage. Plaintext is not accepted here. An OS-protected store is an option (UNKNOWN whether the repo has one).
- **Q-A1-9** DECIDED by the owner 2026-12-02, confirmed by owner Q295 2026-12-12: the sidecar runs its own Python version and environment (Claude's suggestion). Earlier text: Sidecar packaging: its own Python version and environment, or the Core runtime's.
- **Q-A1-10** DECIDED by the owner 2026-12-02: transcript kept as typed text (matches rec). Earlier text: Transcript retention: as typed text (recommended) or shorter.
- **Q-A1-11** DECIDED by the owner 2026-12-02: sidecar log holds times, durations, engine id and error codes only; no text, no audio (matches the §5 row). Earlier text: Sidecar log content and location (no text, no audio, recommended).
- **Q-A1-12** DECIDED by the owner 2026-12-02: Italian required in the A1 engine (matches the assumption). Earlier text: Italian required in the A1 engine (assumed yes).
- **Q-A1-13** DECIDED by the owner 2026-12-02, confirmed by owner Q295 2026-12-12: Windows built-in speech recognition is included as a baseline (Claude's suggestion). Follow-up: the baseline set-up is not designed here; thresholds stay open under Q-A1-5. Earlier text: Windows built-in speech as a baseline: include or skip.
- **Q-A1-14** DECIDED by the owner 2026-12-02: no VAD in A1 (matches rec). Earlier text: VAD in A1: none (recommended), or Silero only if A0a shows the need.

---

## 14. Corrections to earlier notes

- The threat model's CSP cite `auth.py:41` matches the CSP line at pv20-int35 head (F4). Earlier cites of `auth.py:40` in this note were drift, now fixed.
- The threat model's older `conversation.py` and `routes.py` cites are stale. The PV-3 note §11 table lists the current lines. This note uses the current lines.
- The A0a survey's do-not-forget row 13 should read as the survey's own correction: Parakeet v3 is CC-BY-4.0 on Hugging Face and NVIDIA Open Model License on build.nvidia.com (SURVEY S12, S13). This note uses that wording.

---

## 15. Not checked

No web access was used. Browser behaviour under the CSP and Permissions Policy, the Windows microphone indicator, `RegisterHotKey` and `GetAsyncKeyState` semantics, engine telemetry switches, model-weight licences, and the CTranslate2 Windows wheel are INFERRED or UNKNOWN as tagged above. No code was run, no dependency installed, no model downloaded.
