# PV-4 and PV-11: spoken output, sentence chunking, half-duplex and interruption (design note for V2-A2)

Status: DRAFT for owner decision. Owner answers of 2026-12-02 (OPEN-PV4-BARGEIN, OPEN-PV4-CRED, OPEN-PV4-WORD, Q-A2-1, Q-A2-5) are marked DECIDED; the rest is not decided. XR-8 (interruption scope), D5 (GPL engines in a shipped build) and the ADR-0050 §4 amendment are open. The A2 threat entry is a DRAFT (`2026-12-v2-speech-threat-model-draft.md`, T3, T8, T10, T13, T14) and is not accepted (`ARCHEUS_V2_ASSISTANT_LAYER.md` §2, rule 3). No code, no installs, no engine run, no web access were used for this note.

Base: branch `archeus-v1-rearchitecture`, the commit this note was written on. Line numbers are for that tree.

Tags used:

- **PINNED (file:line)**: read in the code at the stated line.
- **PINNED (doc)**: stated in a named document at the stated section or line. Not re-checked in code.
- **SURVEY**: taken from the A0b survey (`2026-12-v2-a0b-tts-survey.md`), with its own tag and source key kept.
- **PROPOSED**: a number or rule this note proposes. Not measured.
- **INFERRED**: reasoning from pinned facts. Not tested.
- **UNKNOWN**: no source checked. A gap to close.

---

## 1. Question and scope

Design the path from a finished V1 reply (or an Attention item, or a card) to audible speech, and the rules for stopping it: where TTS runs, which engines are candidates and what their licences mean, how text is cut into sentences, how queued audio is invalidated, how the microphone and interruption interact (half-duplex first), what text may be spoken, the latency budget and acceptance tests, failure modes, what V1 must provide first, the work order, and the owner questions.

Out of scope: speech input (PV-2, A1), the tray and spoken Attention rules (PV-5 and the tray note, A3a and A3b, except where they set a shared rule), capability tracks (A4, A5), and wake word (PV-21).

PV-11 (interrupting a streamed text reply) is covered here too, because it is the same playback path with one extra case: the producing call is still running. Section 7.4 explains why that case is not buildable in V1 today.

---

## 2. Facts that bind the design

| # | Fact | Tag | Source |
|---|---|---|---|
| F1 | A reply is written as one `Message` with its full text, after the brain's answer has been resolved. Nothing is streamed to the client token by token | PINNED (file:line) | `archeus/core/application/conversation.py:82` (`post_message`), `:190` (`_reply` writes one `Message` with `text`); header at `:4-5` ("None calls a model") |
| F2 | The SSE frame carries an event id, a type, and the subject identity and scope only. No text is in the frame. A client re-reads the subject to get content | PINNED (file:line) | `archeus/api/sse.py:73-77` (`frame`); tray note §2.2 (event stream carries identities) |
| F3 | Own calls run to completion. `run_headless` calls `communicate()` and returns the whole stdout at the end. Nothing is read incrementally | PINNED (file:line) | `claude_sessions/llmcall.py:97` (`run_headless`), `:138` (`p.communicate(input=..., timeout=...)`) |
| F4 | An own call can be cancelled while it runs: a `cancel` event is watched, and `kill_tree` ends the process tree. `on_spawn` hands the Popen out at start | PINNED (file:line) | `claude_sessions/llmcall.py:97-102` (signature and docstring), `on_spawn` at `:121-122`, `cancel.wait` / `kill_tree` [STALE: re-check, lines not re-pinned after the signature moved to :97] |
| F5 | Claude Code executions do use `stream-json`, read from a file by offset. This is the execution transcript, not a reply stream | PINNED (file:line) | `archeus/harnesses/claude_code/adapter.py:24` (stream-json, docstring), `:77-79` (offset read) |
| F6 | Speech out renders text Core already returned: messages, cards and Attention items. It never speaks anything the screen would not show | PINNED (doc) | ADR-0050 §3 (`docs/architecture/decisions/ADR-0050.md`); threat model T14 |
| F7 | Interrupting speech stops playback in the client. It is not a stop verb. A spoken "stop" is a user message and goes through the grammar like a typed one, and XR-8 decides what else, if anything, an interruption cancels | PINNED (doc) | ADR-0050 §4 (`ADR-0050.md:41-43`); plan XR-8 (`ARCHEUS_V2_ASSISTANT_LAYER.md:448-457`) |
| F8 | ADR-0050 §4 as written says a spoken "stop" goes through the grammar. The plan says the opposite. The amendment is open | PINNED (doc) | plan §13 row "ADR-0050 §4 says a spoken stop goes through the grammar" (`:764`); plan §2 A2 "Conflict to resolve first" |
| F9 | In a paused thread a bare `stop` maps to `cancel` (or `stop_running` for an executing mission) | PINNED (file:line) | `archeus/core/application/grammar.py:152-163` (`:159-162`) |
| F10 | Push-to-talk only. The microphone opens on an explicit act and closes when the act ends. Nothing is captured between acts. Speech engines are device components with no provider credential | PINNED (doc) | ADR-0050 §2, §8 |
| F11 | Option A of the voice-capture note puts capture, VAD, STT and the review step in a local sidecar process with its own paired device token. Nothing speech-related goes in Core | PINNED (doc) | `docs/research/2026-12-pv2-voice-capture-design-note.md` §3 (Option A), F18 |
| F12 | The page CSP is `connect-src 'self'`. A sidecar on another port cannot be reached from the page without a CSP change | PINNED (file:line) for the header; INFERRED for the consequence (voice-capture note F26) | `archeus/api/auth.py:41` |
| F13 | The tray note fixes the rule for shell text: a toast or spoken line is built only from a fixed table keyed by `kind` and `reason_code`. No free-text field is interpolated | PINNED (doc) | tray note §6 "Rule" (`2026-12-pv5-tray-attention-design-note.md:142`); `archeus/cli/gui.py:47-64` [STALE: re-check, `reason_code` is not referenced in cli/gui.py at pv20-int35 head; the cited lines are a generic `_object` helper] |
| F14 | A replayed event does not carry the item; the client re-queries and speaks only what is still present and unchanged | PINNED (doc) | tray note §4, §7 (`:172-174`) |
| F15 | The grammar matches whole sentences only, so a sentence that begins with "stop" is read, not obeyed | PINNED (doc) | threat model T4, citing `grammar.py:12-15` |
| F16 | XR-8 option (b) (cancel the producing own call as a recorded command, distinct from mission stop) is ADR-0042 §1 territory | PINNED (doc) | plan XR-8 (`:448-457`); ADR-0042 §1 |
| F17 | The A0b survey found no engine with measured latency, cancellation, or Italian quality on consumer Windows. Only KittenTTS states chunk-level streaming. Cancel behaviour is unconfirmed for every candidate | SURVEY | A0b survey, "Stale-or-true check" row for index row 23, and gaps 5-6 |

---

## 3. Where TTS runs

**DECIDED by the owner 2026-12-02 (OPEN-PV4-CRED): TTS runs in a credential-free worker, split from the authenticated capture client.** Follow-up: the split design (process count, IPC, what the capture sidecar keeps) is not written here; PV-2 §3.1 still describes one sidecar that holds a paired token, so the two notes need one wording. Earlier text (PROPOSED): TTS runs in the same local sidecar as capture (PV-2 Option A), in its own process, with no Core token.

Reasons (INFERRED from F10-F12 and the threat model):

- The page cannot reach a sidecar port (F12), so a browser-only SPA cannot drive it directly.
- Keeping speech code out of Core (ADR-0050 §10, threat T12) and out of the page (no `'wasm-unsafe-eval'`, F24 of the voice-capture note) is the same reason as for capture.
- The engine is a device component with no model call and no provider credential (ADR-0050 §8, threat T13).

**Text path (the part that needs a decision).** The sidecar does not fetch replies itself. The desktop shell (the tray or a desktop client) fetches the text from Core with its `observe`-only device token (tray note §2.4, §12) and hands the rendered text to the sidecar over local IPC. Reasons:

- The sidecar then holds no Core credential at all, which removes a second token from the threat surface (T5, D3).
- The shell already renders the same text, so "the screen would not show it" is checked where the screen is (ADR-0050 §3; T14).
- Opt-out (tray note §8) lives in the shell and needs no Core call.

Options for the owner (Q-A2-5):

| Option | How text gets to the speaker | Consequence |
|---|---|---|
| A (recommended) | shell fetches with `observe`, sends rendered text to the sidecar over local IPC | no Core token in the sidecar; needs a shell (A3a) to exist first |
| B | the sidecar pulls from Core with its own device token | second token in the speech process; sidecar must filter what it may speak |
| C | browser `speechSynthesis` in the SPA, for typed conversations only | no sidecar; uses whatever OS or browser voices exist; no engine choice; the page's CSP does not govern it (INFERRED); quality and Italian depend on the browser |

Option C could serve as a fallback for typed conversations before a shell exists. It is not the A2 engine path and is not measured here (UNKNOWN).

**DECIDED by the owner 2026-12-02 (OPEN-PV4-CRED): split, credential-free TTS worker (matches the recommendation).** Earlier text (open, quoted): §3 (line 54, and "no Core token" at line 64) says the sidecar that runs TTS, the same process as capture, holds no Core token. PV-2 §3.1 Option A (`docs/research/2026-12-pv2-voice-capture-design-note.md:81`) and its §8 steps 1-2 say that same capture sidecar holds its own paired device token and posts to `POST /v1/conversations/{id}/messages`. Code: every API request needs a device bearer token (`archeus/api/auth.py:59-65`, `bearer()`). Owner or design question: does the capture process hold a Core token, which makes the "no Core token" line wrong for a shared process, or is TTS split into a credential-free worker apart from the authenticated capture client? Codex option (not chosen): separate a credential-free TTS worker from the authenticated capture client, or revise the A2 credential claim and threat model. Not verified: whether PV-2 intends TTS and capture in one process at all.

---

## 4. Engine candidates and licences

All facts are from the A0b survey unless tagged otherwise. This section does not choose an engine. The licence gate comes first (plan rule: licences decide candidates before benchmarks).

| Candidate | Licence (survey) | Italian (survey) | Streaming and cancel (survey) | Fit for A2 |
|---|---|---|---|---|
| Windows SAPI 5 | OS component; voice redistribution UNKNOWN | depends on installed voices; not checked | sentence-level `Speak` calls; purge flag named but UNVERIFIED | the lowest rung of the ladder: no new dependency, offline, no licence work. Quality and Italian unmeasured. Good baseline for measurements |
| Windows OneCore (`Windows.Media.SpeechSynthesis`) | OS-bundled; only Microsoft-signed voices | installed-language dependent | not stated | third-party use of natural voices is UNVERIFIED (a community adapter says it may stop working). Not recommended until checked |
| Piper (`piper-tts` 1.8.0, `win_amd64` abi3 wheel) | engine GPL-3.0-or-later (VENDOR-CLAIM + PyPI); voices tagged `mit` on Hugging Face; per-voice licences not shown | "35 languages" on the page; `it_IT` existence, licence and quality UNKNOWN | streaming API not read | blocked by D5. Upstream maintenance is UNVERIFIED (repo says "Looking for Maintainers") |
| Kokoro-82M | weights `apache-2.0`; espeak-ng required, card flags GPLv3 | **Italian not listed** | streaming not described | blocked by D5 for the espeak-ng dependency, and no Italian. Poor fit for an Italian-speaking user |
| sherpa-onnx TTS (runtime) | runtime Apache (PyPI, A0a) | not in the TTS docs | no callback API on the TTS page | a runtime, not a voice. Its licence is fine; each model's licence decides. Whether its Piper-section models avoid the GPL question is UNVERIFIED |
| KittenTTS (v0.8 and 2) | code Apache-2.0; KittenTTS 2 weights under a non-OSI community licence (the survey says AUP text not included) | main model lists Italian; which model is UNKNOWN | `generate_stream`, chunk-level, not token-level | blocked by the community licence for v2. v0.8 weights "licensed separately", UNKNOWN |
| Coqui XTTS-v2 | Coqui Public Model License (commercial terms not read) | yes (17 languages) | GPU examples only | licence not read for commercial use; GPU-oriented. Not for a consumer CPU target without a separate check |
| MeloTTS | code MIT; weights terms not shown | **not listed** | none measured | reference only |
| Parler-TTS Mini | Apache 2.0 on cards | UNKNOWN | streaming guide not read | no Italian known; size UNKNOWN |

### 4.1 What the two open licence questions mean for shipping

These are the points the owner has to decide. They are not legal advice; counsel should read the actual licence texts before a release.

**Piper engine (GPL-3.0-or-later).**

- If the Piper engine is packaged inside the Archeus installer, the distributed package carries a GPL-covered program. The distributor must give the licence text and the corresponding source, and the GPL may be argued to reach code that is combined with it (INFERRED).
- Running it as a separate program in a separately installed sidecar lowers the risk. Whether that split is enough is a legal reading, not a technical one (INFERRED).
- The voices are a second layer. The repo tag is `mit`, but per-voice licences may carry dataset terms (SURVEY §3, "per-voice UNKNOWN").
- Options for the owner: (i) exclude Piper; (ii) a separately downloaded component the user installs, with the licence and source link shown, nothing bundled; (iii) counsel reads the licence before any of this is shipped.

**Kokoro with espeak-ng (GPLv3).**

- The Kokoro weights are Apache-2.0 (VENDOR-CLAIM). The problem is the phonemiser: espeak-ng is GPLv3 and is required at runtime.
- Bundling espeak-ng means shipping a GPLv3 binary and its data with the same notice and source duties. Calling it as an external program is a different case from linking it (INFERRED).
- Kokoro also lists no Italian (SURVEY §4). For an Italian-speaking user this removes it from A2 regardless of the licence.

Recommendation (PROPOSED): for A2, do not spend licence effort on Kokoro. Keep Piper only as a separately installed option until the owner answers D5. Start measurements with SAPI, which needs no licence work, and let the Italian listening test decide between SAPI and any engine that clears the gate.

---

## 5. Sentence chunking rule

**Rule (PROPOSED):**

1. Input is a complete text that Core already returned (F1). A2 does not stream text into speech, so chunking works on whole strings.
2. Split at sentence terminators: `.`, `!`, `?`, `;`, and a newline that ends a paragraph. A terminator followed by a closing quote or bracket belongs to the sentence before it.
3. Never split inside: a code span or fenced block (these are not spoken, see §8), a URL, a path, a number with a decimal point or thousands separator, an abbreviation list (`e.g.`, `ecc.`, `Dr.`, `vs.`, `p.es.`), or a single word.
4. Merge a sentence shorter than 20 characters into its neighbour, so the engine does not speak fragments.
5. Cap a chunk at 300 characters. If a sentence is longer, split at the last comma or space before the cap, never mid-word.
6. Cap the whole reply at a spoken length (Q-A2-6). Past the cap the speaker says a fixed phrase, for example "the rest is on screen", and stops.

**Streaming case (INFERRED, not for A2):** when own calls stream (PV-12, V1.x), the chunker must hold the open tail of the text until a terminator or a time limit, so a sentence is not spoken half-written. That rule belongs to PV-11, not A2.

**Test of the rule:** the chunker is a pure function. It is the first piece of code to write (section 13), with a property test: concatenating chunks gives the input back modulo whitespace, no chunk exceeds 300 characters, and no split falls inside a protected span.

**DECIDED by the owner 2026-12-02 (OPEN-PV4-WORD): an oversized word is said as a fixed phrase (matches the recommendation).** Follow-up: the phrase wording and the carve-out in the §5 reconstruction property are not written; rules 3 and 5 are unchanged in this round. Earlier text (open, quoted): rule 3 forbids splitting inside a single word (line 123), and rule 5 caps a chunk at 300 characters and says never mid-word (line 125). A single word over 300 characters (or a URL or path that long) has no legal split, so rules 3 and 5 and the property test above cannot all hold. Code: `POST_MESSAGE.text` has no `maxLength` (`archeus/api/schemas.py:1116-1118`), so message text is not capped at 300 characters at the request schema. `archeus/core/application/attention.py:61` (`attention()`) lists attention rows and does not govern message content, so it is not the cap the reviewer named. Note that the test says "modulo whitespace", not the "lossless" wording the review used. Owner or design question: for an oversized word, speak it whole and exceed the cap, skip it, or say a fixed phrase; and should the reconstruction property carve out that case. Codex option (not chosen): define oversized-word handling and align the reconstruction property with that exception. Not verified: whether the reply writer (`archeus/core/application/conversation.py:190`, `_reply`) length-checks reply text, which was not traced.

---

## 6. Playback generation and invalidation

Playback runs as a queue of chunks. Each chunk carries the message id (or card id), the revision it was read at, and a **playback generation** number.

**Rules (PROPOSED):**

- The client keeps one integer, the current generation. Every chunk queued and every synthesis request carries it.
- A new generation starts when any of these happens: a new reply or card starts to be spoken; a state change on the subject being spoken arrives (a new event for that id); the user interrupts (section 7); the opt-out is switched on (tray note §8); the shell reconnects after an outage; the sidecar restarts.
- A new generation drops every queued chunk at once and asks the engine to cancel the in-flight synthesis, if the engine has a cancel call (UNKNOWN for each candidate, F17). If the engine has none, the result of the in-flight synthesis is discarded when it returns, because its generation no longer matches.
- Nothing of an old generation may start playing after the new generation has started. The check happens immediately before the audio device is written to, not only at queue time.
- For Attention items (A3b), the item is re-read from Core before it is spoken, and dropped if its identity is gone or its fingerprint changed (tray note §7; threat T8, D7). For a message, the text is the version that was read; a message is not edited after it is written (INFERRED from `_message` at `conversation.py:66-76`, which writes once).
- A replayed event never causes a second speech of the same id and revision (tray note §7, item 4).

Why this is needed: without it, a reply read aloud and then superseded by a new reply would keep talking over it, and a reconnect would repeat the last sentence. Both are the stale-audio threat T8.

---

## 7. Barge-in: half-duplex first

### 7.1 Rule

The microphone is closed while the speaker plays (PROPOSED). The capture path (A1) is not active during playback, so the speaker's output cannot be captured as the user's speech. Half-duplex is the simplest echo control (plan §8, Jarvis row at `ARCHEUS_V2_ASSISTANT_LAYER.md:630`; the ADR does not state it). Full-duplex echo cancellation is out of scope for A2.

The microphone stays closed until playback has stopped, including after an interruption. A new push-to-talk act is needed to speak again.

Before A1 exists (no capture yet), the half-duplex rule is tested with a capture stub that records whether it was asked to open (section 10, test S5).

### 7.2 Interruption

A push-to-talk press while speaking (PROPOSED):

- stops playback locally in the sidecar and the shell (the generation rule of section 6 applies);
- is consumed by the client. It posts no message and sends no request to Core;
- does not open the microphone. A second press is a new act and opens capture (Q-A2-8).

A typed "stop" in the SPA, or a stop button, follows the same rule for playback. The typed text that is posted is an ordinary message and goes through the grammar as before (ADR-0050 §4). Only the playback stops on the client, first.

A spoken "stop" that reaches Core as speech (for example, after an A1 review step posts a voice message) is refused as a mission verb by Core, on the stamped modality (PV-3 rows, threat T3). The client rule alone is not enough, because the review step posts text that Core then reads as a message. See section 12, item 4.

**DECIDED by the owner 2026-12-02 (OPEN-PV4-BARGEIN): key or button only, option (a) (matches the recommendation).** A spoken stop during playback is dropped, and the microphone stays closed while the speaker plays (§7.1). S3 below becomes a key-press test. Earlier text (open, quoted): §7.1 closes the microphone while playback runs (PROPOSED; quoted: "The microphone is closed while the speaker plays"). §10 S3 (table row; no line number, it goes stale) and the plan's A2 acceptance (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:180`: "a spoken "stop" during playback in a paused mission thread posts no mission command") both need a spoken stop to be heard during playback. INFERRED: with the microphone closed, that stop is never captured. S3 would then pass only by injecting a stop event into the capture stub, which does not test the speech path. The paragraph above covers a stop captured after playback (A1), not one during it. Owner decision (XR-8, Q-A2-1, still OPEN): (a) interruption is key or button only, which keeps §7.1 and §7.2; or (b) a spoken barge-in, which needs a capture design that works with half-duplex and echo control, not written in this note. Recommendation: (a). Under (a), S3 becomes a key-press test (press consumed, zero POST, playback stops), and `ARCHEUS_V2_ASSISTANT_LAYER.md:180` is amended in the same change. Under (b), §7.1 and test S5 are rewritten first.

### 7.3 What an interruption cancels

**Under XR-8 option (a)**, an interruption stops playback in the client and nothing else. **Under option (b)**, it also cancels the producing own call, as a recorded command distinct from mission `stop` (ADR-0042 §1; F16). Under either option, a spoken stop never cancels a mission.

Recommendation (PROPOSED): option (a) for A2. Replies are complete before speech starts (F1), so the producing call has already finished and there is nothing to cancel. Option (b) has no target in A2.

### 7.4 PV-11: interrupting a streamed reply

PV-11 needs a reply that is still being produced. That does not exist in V1 today:

- own calls run to completion (F3, `llmcall.py:138`);
- the client receives the reply as one `Message` (F1);
- the SSE frame carries no text (F2).

So PV-11 is blocked on own-call streaming, which the PV-12 row already names as its prerequisite ("own calls streaming"). The cancel mechanism for a running own call exists (F4), so option (b) of XR-8 is buildable once there is a stream to interrupt. The plan's PV-11 row lists only XR-8 as its prerequisite. It should also list PV-12 and own-call streaming (section 12, item 3).

---

## 8. What text may be spoken

**Rules:**

1. **Only what the screen shows** (ADR-0050 §3; T14). The TTS input is the rendered text field of a message or card, never a hidden field, never model reasoning, never a raw stream chunk.
2. **Attention items: fixed table only.** Spoken lines come from the fixed table keyed by `kind` and `reason_code`, as the tray note sets (F13). No free-text field of an Attention item is ever spoken (`attention.py:79`, `:93`, `:101` hold error text, route text and a path).
3. **Messages and cards: redacted text.** A message or card may hold secrets, paths or URLs. Before synthesis, the text passes a filter (PROPOSED):
   - fenced code blocks and code spans are replaced by "code omitted";
   - URLs and email addresses are replaced by "a link" and "an address";
   - local paths (Windows drive paths, UNC paths, and `~`-style or `/home/`-style paths) are replaced by "a file";
   - token-like strings (long runs of hex or base64, and known key prefixes such as `sk-`, `ghp_`, `Bearer `) are replaced by "a credential, omitted";
   - if nothing is left after filtering, the speaker says the fixed phrase "details are on screen".
4. **No secrets, tokens or credential files, ever.** The filter is best-effort, not a guarantee. The real protection is that the Core and the shell never send a token-bearing field to the speech path (threat T5 and rule 1). The filter is the second line.
5. **No device names, machine names or file paths in the speech text** unless the owner allows it. This matches the voice-capture note's rule for the sidecar (§7 there).
6. **Language.** The engine reads the text in the language the message is in. Italian and English are the test languages (A0b, measurement gap 3).

Fixture test: a message containing a Windows path, an email address, a URL, a fenced code block, an `sk-` key and an Italian sentence must produce speech text with none of the first five, and the Italian sentence intact (section 10, S2).

---

## 9. Latency budget (PROPOSED, to measure)

No candidate has measured numbers (F17). These are targets, not facts. They are set on a consumer Windows machine with no GPU, warm engine, one sentence per chunk. Cold load is measured and reported separately.

| Measure | Target (PROPOSED) | How measured |
|---|---|---|
| Time to first audio, from the text being handed to the sidecar | p50 ≤ 500 ms, p95 ≤ 800 ms | timestamps in the sidecar, 50 sentences, Italian and English |
| Gap between chunks (underrun) | next chunk ready before the current one ends, p95 | queue depth log during a 60-second reply |
| Interruption, key-down to silence | ≤ 150 ms, p95 | audio device stream timestamps against the key event |
| Spoken stop path | no network call and no Core call; local only | network capture during the test |
| CPU while speaking | ≤ 1 logical core on average | process counters during a 60-second reply |
| CPU and wake-ups while idle | zero synthesis, zero timers beyond the idle budget of the tray note | idle invariant (tray note §11) |
| Resident memory of the speech process | measured and reported; no target yet | process counter |
| Installed size per voice | measured and reported | file sizes in the build manifest |
| Network during synthesis and load | zero outbound connections | network capture (A0b gap 8) |

---

## 10. Acceptance tests for V2-A2

Each test is runnable without a microphone and without a GPU, except the measurements in S8.

| ID | Test | Pass condition |
|---|---|---|
| S1 | Chunker property test, 200 fixed inputs (English, Italian, code, URLs, numbers, abbreviations) | no chunk over 300 characters; no split inside a protected span; chunks joined equal the input modulo whitespace |
| S2 | Redaction fixtures (section 8, rule 3) | none of the path, email, URL, code or key appears in the engine's input; the Italian sentence is intact |
| S3 | Key or button press during playback in a paused mission thread (OPEN-PV4-BARGEIN DECIDED 2026-12-02: key or button only) | the press is consumed; fake Core records zero `POST` calls and zero mission events; playback stops within the latency target |
| S4 | Generation: a new reply or state change during playback | no chunk of the old generation starts after the switch; an in-flight result is discarded |
| S5 | Half-duplex: capture stub during playback | zero capture-open intervals overlap any playback interval |
| S6 | Reconnect after an outage, with the last reply still in the replay | the last reply is not spoken again |
| S7 | Opt-out switched on during playback | playback stops; zero synthesis calls while it is on |
| S8 | Measurements (section 9) on a consumer machine | numbers recorded against the targets; results in a dated report |
| S9 | Import boundary: nothing under `archeus/core/` imports an audio, TTS or STT module | static import check, zero hits |
| S10 | Engine licence manifest: every shipped engine and voice has a licence entry, and the installer contains no component D5 has not approved | manifest check in the build |
| S11 | Text source: the TTS input equals the rendered text field for the same id | fixture comparing the speech input with the rendered text |
| S12 | Voice-origin stop refused by Core as a mission verb | a voice-stamped message "stop" in a paused thread: refused, no command posted (PV-3 test; threat T3) |

---

## 11. Failure modes

| # | Failure | Detection | Behaviour |
|---|---|---|---|
| 1 | No engine installed, or the engine fails to load | load error | text only; one notice in the shell; no retry loop |
| 2 | Synthesis of one chunk times out (PROPOSED limit 2 s) | timer | skip the chunk, log its id, continue; after two skips in a row, stop the reply and show a notice |
| 3 | Audio device lost or switched during playback (WASAPI) | device error | stop, keep the text on screen, one notice; no automatic device hunt in A2 |
| 4 | Sidecar crashes mid-reply | process exit | the shell restarts it once; the reply is not resumed; the text stays on screen |
| 5 | Core unreachable while a reply is being spoken | shell poll error | the playing chunk finishes; nothing new is queued (the text was already read) |
| 6 | Engine slower than real time | queue depth falls to zero | the reply plays with gaps; the gap count is logged; no silent skip of text |
| 7 | Redaction leaves nothing to say | empty result after filter | fixed phrase "details are on screen" |
| 8 | Opt-out or quiet hours switched on mid-reply | the shell's setting | generation bump (section 6); silence at once |
| 9 | Interrupt pressed while nothing plays | no playback | consumed and ignored; no capture opens |
| 10 | Hotkey probe unavailable (A1 not built) | A1 absent | no key interruption; typed stop and the playback button still work (section 3, option A) |

---

## 12. What V1 must provide first

1. **Complete reply text.** Already present: the reply is one `Message` with full text (`conversation.py:190`, F1). A2 needs nothing more for spoken output of complete replies.
2. **A message and card read path the shell can call with its `observe` token.** Already present: `GET` on the subject after an event (F2, tray note §2.4). The shell's own token is a credential decision (tray note §12 item 1, D3).
3. **Own-call streaming, for PV-11 only.** Not needed for A2. Needed before PV-11 can be built: `run_headless` runs to completion (`llmcall.py:138`). PV-12 (retry before the first byte) is the matching row. Add PV-12 and own-call streaming to PV-11's prerequisites in the plan.
4. **Core refusal of voice-origin mission verbs and decisions**, on the stamped modality, before A2 is accepted. This is the PV-3 work (rows in plan §13: `routes.py:1146` route table [STALE: re-check, no voice route allowlist at pv20-int35 head; the old `:1054-1068` mission routes moved], `conversation.py:227-262` apply_control, `conversation.py:776` directive, `:125-151` and `:280-307` decide and confirm). Without it, a spoken "stop" that reaches Core through the A1 review step posts a grammar verb (`grammar.py:152-163`). This is the T3 finding.
5. **ADR-0050 §4 amendment** (ADR-0050.md:41-43): a spoken "stop" is not a stop verb, and it never cancels a mission. The proposal text is in `2026-12-v2-adr-amendment-proposals.md` (Part 1, §1.2 and §3). This is an owner decision before A2.
6. **XR-8 decided** (option (a) recommended for A2).
7. **D5 decided** (the GPL question) before any engine is shipped. Measurements can run before it with an engine on a local test path that is not in the build.

---

## 13. Work order and effort (PROPOSED, INFERRED)

| Step | Work | Effort (days, one developer) | Depends on |
|---|---|---|---|
| W0 | Owner decisions: XR-8, D5, the text rules and the questions in section 14, ADR-0050 §4 amendment | 0 code | none |
| W1 | Pure functions: chunker and redaction filter, with S1 and S2 | 1-2 | W0 (text rules) |
| W2 | Sidecar speech adapter for SAPI, and the playback queue with generations (section 6) | 3-4 | W1 |
| W3 | Each further engine as an adapter behind the same interface, only if D5 and Italian results allow it | 1-2 each | W2, D5 |
| W4 | Shell controls: play, stop, opt-out, notices, fixed texts; half-duplex with the capture stub (S5) | 2-3 | W2, the shell (A3a) |
| W5 | Measurements (section 9, S8) on consumer Windows, Python 3.10 and 3.12 | 3-5 | W2 |
| W6 | Spoken stop from the hotkey probe, and real half-duplex | 1-2 | A1 (PV-2) |
| W7 | Core refusal of voice-origin verbs (S12), if not done by PV-3 | 1-2 | PV-3 |

Total for A2 without A1 and with SAPI only: about 2 to 3 weeks (INFERRED). Each further engine adds 1 to 2 days, plus its licence work. Estimates assume the shell from A3a exists; without it, add the shell work to W4.

---

## 14. Owner questions

- **Q-A2-1 (XR-8).** DECIDED 2026-12-02: option (a), via OPEN-PV4-BARGEIN (key or button only; the same question, so INFERRED). Earlier text: Option (a), playback stop only, for A2? Recommended. Option (b) has no target until PV-11 (section 7.3).
- **Q-A2-2 (D5, Piper).** DECIDED by the owner 2026-12-02: exclude Piper from A2 (Claude's suggestion, owner chose it). Earlier text: Exclude Piper; or allow it only as a separately installed component with the licence and source link shown; or read the licence with counsel first?
- **Q-A2-3 (Kokoro).** DECIDED by the owner 2026-12-02: drop Kokoro for A2 (matches rec). Earlier text: Drop Kokoro for A2, given no Italian listing and the espeak-ng GPLv3 dependency? Recommended.
- **Q-A2-4 (Italian).** DECIDED by the owner 2026-12-02: yes, Italian voice quality is a hard acceptance item for A2, with a listening test by the owner (Claude's suggestion, owner chose it). Follow-up: the owner listening test has no written pass criteria in the note yet. Earlier text: Is Italian voice quality a hard acceptance item for A2? No candidate has a listening-test result yet (A0b gap 3).
- **Q-A2-5 (placement).** DECIDED 2026-12-02: option A (matches the recommendation). Earlier text: Option A (the shell sends rendered text to the sidecar; sidecar has no Core token; recommended), option B (sidecar pulls from Core), or option C (browser speech for typed conversations only)?
- **Q-A2-6 (length).** DECIDED by the owner 2026-12-02: cap a spoken reply at 1,200 characters until measured, then set from measurement. Earlier text: Cap a spoken reply at how many characters or sentences? Proposed: the cap is set after the measurements. Until then, speak the whole reply up to 1 200 characters, then "the rest is on screen".
- **Q-A2-7 (redaction).** DECIDED by the owner 2026-12-02: best-effort filter plus fixed text for sensitive kinds (Claude's suggestion, owner chose it). Earlier text: Accept the best-effort filter of section 8, or speak only fixed-table text for everything, including messages?
- **Q-A2-8 (interrupt).** DECIDED by the owner 2026-12-02: an interrupting press stops playback only (matches rec). Earlier text: Does the interrupting press also start capture (one press), or only stop playback (two presses)? Recommended: stop only.
- **Q-A2-9 (typed conversations).** DECIDED by the owner 2026-12-02: yes, typed-conversation replies are spoken too (matches rec). Earlier text: Confirm that A2 speaks typed-conversation replies too (the plan says so, §2 A2).
- **Q-A2-10 (baseline).** DECIDED by the owner 2026-12-02: TTS measurements start with SAPI (matches rec). Earlier text: Start measurements with SAPI, so no licence work is needed before the engine decision? Recommended.
- **Q-A2-11 (ADR-0050 §4).** DECIDED by the owner 2026-12-02: adopt the ADR-0050 §4 amendment now, with key or button interruption wording (matches rec). Earlier text: Approve the amendment text in the adoption proposals (playback-only, §4a)?

---

## 15. Changes this note asks for in the plan

- The PV-4 and PV-11 rows link to this note (done with this commit).
- PV-11's prerequisites add PV-12 and own-call streaming (section 12, item 3). The PV-11 row shows only XR-8 today.
- The A2 acceptance numbers in plan §2 stay as they are until the owner accepts section 9. They are PROPOSED here.
- The A2 entry gains one line: a spoken stop during playback is handled by the client, and Core refuses voice-origin mission verbs (section 12, item 4).
- No status is changed by this note. PV-4 and PV-11 stay `parked`.
