# PV-5, PV-15, PV-16: tray, push-to-talk hotkey and spoken Attention items (design note, 2026-12-02)

Status: design only. Owner answers of 2026-12-02 are marked DECIDED where they apply; the rest is not decided. No code, no tests, no measurements. The owner questions in §14 are open. This note does not close PV-16: the scratch-build probe the survey lists (§3.3 Q1 to Q5) has not run.

Scope: V2-A3a (tray and push-to-talk hotkey, PV-5), V2-A3b (spoken Attention items, PV-15), and what the A0c shell probe (PV-16) must answer for them.

Tags used:
- **PINNED**: a file and line in the repo, read on 2026-12-02. Line numbers refer to `origin/archeus-v1-rearchitecture` at `be16fcdb`. The local checkout `the main checkout` is at `c8d61b02`, which is older, so its line numbers can differ.
- **INFERRED**: a reading of the pinned facts, or a result of grep that could miss a case.
- **PROPOSED**: a recommendation or a number this note sets. The owner confirms it (§14).

---

## 1. Summary

- The tray is a small client of two existing reads: `GET /v1/status` for the mark and `GET /v1/attention` for what waits on the user. It needs no Core change. It must run as its own small process, not inside the QtWebEngine window process, or its idle cost includes a browser engine.
- Start with polling, not a stream. Attention can change by time alone (an approval reaching `expires_at`), and that emits no event, so a stream cannot be the only source. A poll every 30 s (PROPOSED) is the floor; a stream is an optional nudge later.
- The hotkey is not registered at all until A1 (push-to-talk capture) exists. Then it only opens push-to-talk. It never opens the microphone on its own.
- Toast text is built from fixed words keyed by kind and reason code, the same way the existing Qt tray does it. No free text from an Attention item is ever shown, because several of its fields hold paths, account labels, error text or model output.
- A3b keeps the plan's rule: composite identity plus a content fingerprint, re-read before speaking, a playback generation number, and speak each revision once. Two facts change how the plan reads: Attention items never travel on the event stream (frames carry identities only), and the tray must not use the local token, which holds every scope.
- The idle budgets in §11 are PROPOSED. The survey measured nothing, so they are targets for the probe, not results.

---

## 2. Facts the design rests on

### 2.1 Attention (the read the tray shows)

- `archeus/core/application/attention.py:19` `KINDS = ('approval', 'verification', 'mission', 'knowledge', 'drift', 'automation', 'account')`. PINNED.
- `attention.py:53-58` `_item()` returns `kind`, `ref` (`{kind, id}`), `state`, `reason_code`, `reason`, `mission_id`, `project_id`, `since` (the row's `updated_at`), plus kind-specific extras. There is no item id and no version. PINNED.
- `attention.py:61-112` `attention()` is a read over rows. It writes nothing and keeps no store of its own. Approval items carry `eligible`, `expires_at`, `step_up` (`:66-70`). PINNED.
- `archeus/api/routes.py:686` (was :669) `attention_items()` answers `GET /v1/attention`. The route is `observe` scope (`routes.py:1406` (was :1317)). PINNED.
- `clients/app/src/api/generated.ts:66-76` `AttentionItem` mirrors the Python shape, with `[field: string]: unknown` for the extras. PINNED.

Free-text fields in an Attention item (none of them may reach a toast or spoken text):

| field | where | what it can hold |
|---|---|---|
| `reason` for an approval | `attention.py:66-68` (`eligible_why`) | policy wording for the decision |
| `reason` for a verifier error | `attention.py:79` (`system_value(v.error)`) | error text from a verifier |
| mission `reason` | `attention.py:86-88` (the planning questions) | model-written questions |
| `no_resource` `reason` | `attention.py:93` (route explanation) | route text |
| knowledge `reason` | `attention.py:97` (`title`) | a knowledge title |
| drift `reason` | `attention.py:101` (repository `path`) | a local file path |
| automation `reason` | `attention.py:107` (`name`) | a user-given name |
| account `reason` | `attention.py:110` (`label`) | an account label, which can be an email address |

### 2.2 The event stream (what wakes a client)

- `archeus/api/sse.py:4-5`: frames carry identities only, and a client re-queries what it shows (ADR-0009). PINNED.
- `sse.py:73-77` `frame()`: `id`, `event`, and `data` with `subject` and `scope` only. PINNED.
- `sse.py:31-32`: at most 8 streams in the pool and 2 per device. `sse.py:105-115`: a device at its own cap gets its new stream and loses its oldest. `sse.py:170`: a pool at its cap answers `429 too_many_streams`. PINNED.
- `sse.py:83` heartbeat default 15.0 s; `sse.py:231` writes `: hb` when the wait runs out. PINNED.
- `sse.py:234`: a stream waits on `writer.wait_commit`, which wakes on every commit in Core, whatever the event type. The type filter runs after the wake (`sse.py:221`). So a stream costs Core a wake per commit even when the tray wants two kinds. PINNED (code); cost INFERRED.
- `sse.py:207-208`: a revoked credential closes the stream within one wake (`_still_valid` at `sse.py:153`). PINNED.
- `archeus/api/routes.py:208` `events_stream()`: `Last-Event-ID` wins over `after`, and `type` and `project` query filters are accepted (the route row is `routes.py:1163`; the query list is at `routes.py:1379`). [STALE: re-check, the `:204-206` filter lines were not re-pinned after the def moved to :208]
- `docs/architecture/api-and-realtime.md` §3 (table): a cursor ahead of the head or pruned gets `410`, which the client answers with a snapshot re-query. §4: `Last-Event-ID` reconnects replay `seq > id`; no cursor means live from the head. PINNED.

Correction to the plan: §2 A3b says "V1 replays the backlog after reconnect" (citing `api-and-realtime.md:205-209` and `sse.py:214-226` [STALE: re-check, replay lines not re-pinned; the sse.py region moved]). The replay carries event frames, not Attention items. A replayed event makes the client re-query `GET /v1/attention`. The dedup rule in §7 still holds; the reconnect test must be written against that path.

### 2.3 No event on approval expiry

- `archeus/core/application/authorization.py:535` (was :489 in an older cite; `:101`, `:414`, `:421` also touch `expires_at`) and `:610` [STALE: re-check, `:610` not re-pinned] check `expires_at` at decision time. An approval item that becomes ineligible because time passed does not emit a `*.expired` event. A grep of `archeus/core` for an approval expiry event found none. INFERRED: time-only changes are invisible to a stream.

### 2.4 Auth (what the tray may hold)

- `archeus/api/auth.py:25-27`: `SCOPES = ('observe', 'control', 'approve', 'admin')`, and `LOCAL_SCOPES = SCOPES`. PINNED.
- `auth.py:8-10` (module docstring): the one plaintext copy of the token at rest is `run/local-token`. PINNED.
- `auth.py:36` `PAIR_SCOPES = ('observe', 'control', 'approve')`; `auth.py:30` `LAUNCH_SCOPES = ('observe',)`. `auth.py:215` `mint(..., scopes=...)` [STALE: re-check, was :182; line moved] lets a credential carry a chosen scope set. PINNED.
- `auth.py:77-84`: a credential is live only if it is not revoked, its device is `ACTIVE`, and it has not expired. PINNED.
- Plan §13 already says a shell must not use the local token and should use a paired device token with `observe` and `control` (D3). For the tray, `observe` alone is enough. The plan's A3a prerequisites do not list this. The tray therefore needs a credential decision (§12), which the plan's "needs nothing else" understates. PINNED (plan §13 row) and INFERRED (A3a gap).

### 2.5 The existing Qt tray (prior art in this repo)

- `claude_sessions/gui_qt.py:156-166` (run_v1 docstring; `NOTICE_EVERY_S` at :160): the tray count is read when the menu opens and when the window hides; while the window is hidden, the tray reads Core's events every `NOTICE_EVERY_S` seconds and says an approval request or an e-stop by kind only; showing the window stops the reads. PINNED.
- `claude_sessions/gui_qt.py:198-205`: `QSystemTrayIcon` with a dot overlay in the attention colour (`:192-199`) and a tooltip carrying the count. PINNED.
- `claude_sessions/gui_qt.py:291` (was :242): the page (`Page(profile, view)`) is created in the same process as the tray. PINNED.
- `claude_sessions/gui_qt.py:260` `tray.showMessage('Archeus', text)`; `:271` a `QTimer` (`watch = QTimer(win)`) that polls at `shell.NOTICE_EVERY_S * 1000` [STALE: re-check, the timer interval expression not re-pinned; was :265-274]. PINNED.
- `claude_sessions/gui_qt.py:276-281`: the e-stop asks first, with Cancel as the default button. PINNED.
- `archeus/cli/gui.py:36-44`: `ESTOP_CONFIRM` and `ESTOPPED` text; `NOTICE_EVERY_S = 10` at `:39`. PINNED.
- `archeus/cli/gui.py:51` `notice(event)` (was :47-64): approval request → "A <kind words> waits for your decision"; e-stop → fixed text; a harness breaker → the harness name. Never content. PINNED.
- `archeus/cli/gui.py:198` `attention()`: returns the count, or `None` when Core cannot be read. `:207` `notices()` tracks an event cursor; with no cursor it reads only the head, so nothing old is said. PINNED.

### 2.6 The SPA stream client (prior art for reconnect)

- `clients/app/src/api/stream.ts:118`: `Last-Event-ID` on reconnect. `:101-102`: the delay starts at 250 ms and doubles to a cap of 8000 ms, with no jitter. `:70-104` (`lead`): a 401 emits `UNAUTHENTICATED` and ends the loop; a 410 resets the cursor and resyncs. PINNED.

### 2.7 Governing rules and plan text

- `docs/architecture/decisions/ADR-0050.md:32-43` (§2): speech in is push-to-talk. The microphone opens only on an explicit act, is visibly active while open, closes when the act ends. An automation or a model never opens it. Nothing is captured between activations. An approval or destructive confirmation is never accepted by voice alone. PINNED.
- ADR-0050 §5 (`:44`): proactive speech comes only from Attention items and decided automations. PINNED.
- Plan §2 A0c (`:127-131`), A3a (`:187-199`), A3b (`:201-236`), §12 D7 (`:729`), §13 seam rows (`:734` on). PINNED.
- The idle invariant ("R1") is cited by the plan (`:115`) but its defining text is not in the plan file. INFERRED: it lives in a source outside this note. The budgets in §11 are PROPOSED for it.
- Survey `docs/research/2026-12-v2-a0c-desktop-shell-survey.md`: no idle CPU or RAM number exists for any candidate (its Gaps list); `QSystemTrayIcon` idle cost, `RegisterHotKey` collision and Qt microphone permission are open (§3 candidate 4 and its Gaps). PINNED.

---

## 3. Tray process: layout and lifecycle

**Layout (PROPOSED):**
- One small process, `archeus-tray`, separate from the window. It has no `QWebEngineView` and no window at start. The window is a separate process opened on demand, in the browser or in the existing Qt shell (§14 Q1).
- Why separate: today the tray lives in the window process (`gui_qt.py:198` and `:242` are in one function). Any idle number measured on that process includes the browser engine, so it cannot answer the idle invariant for the tray alone. INFERRED.
- Implementation choice is open: `QSystemTrayIcon` with PyQt6 and no WebEngine, or `pystray` (LGPLv3, last release 2023-09-17, per the survey) or a ctypes tray. PV-16's probe chooses. Qt is not chosen by this note.

**Lifecycle (PROPOSED):**
- Starts at sign-in (owner answer, §14 Q2, DECIDED 2026-12-02). One instance: a named mutex; a second start exits.
- Core start: the owner's answer (§14 Q2, DECIDED 2026-12-02) is that the tray starts at sign-in and may start Core. A Core start needs a launcher path that does not hand the tray a control token, and no such path is decided (OPEN-PV5-STARTCORE). Until that item is decided, this note has no Core-start design. If Core is down, the tray shows "Core unreachable" and waits (§10).
- "Open" starts or raises the window and does not poll while it is up, as the existing shell stops its timer when the window shows (`gui_qt.py:165`, `:248` [STALE: re-check, the QTimer import is now :165 and the timer stop was not re-pinned]).
- "Quit" exits; no background work remains.
- "Emergency stop" in the menu opens the same confirm as the window (`gui_qt.py:276-281`). It is not a toast action (§6).

**Idle invariant (definition used by §11):** with the window hidden and no Attention change, the tray process makes only its poll requests to loopback, opens no audio device, runs no timer faster than the poll interval, repaints nothing, and holds no network connection other than the poll.

---

## 4. How the tray learns of Attention items

| option | how | cost | fails when |
|---|---|---|---|
| A. poll (PROPOSED for A3a) | `GET /v1/attention` every 30 s while hidden, and on menu open (the existing shell reads on menu open, `cli/gui.py:198`) | one short request per interval; no stream slot; no reconnect logic | latency up to one interval; time-only changes are seen at the next poll, which is the point |
| B. SSE nudge (later, optional) | `GET /v1/events/stream?type=approval.&type=mission.&type=verification.` with `Last-Event-ID`; each frame triggers one `GET /v1/attention` | a stream slot (`sse.py:32`); a wake per Core commit (`sse.py:221`); a heartbeat every 15 s (`sse.py:231`) | pool cap (`429`, `sse.py:170`); reconnect storm (§10) |

**Decision (PROPOSED):** A3a ships option A only. The poll is the floor for everything, because expiry emits no event (§2.3). Option B may be added later as a latency nudge if the poll interval proves too slow, and it never replaces the poll. Poll interval 30 s, with ±10 % jitter so many clients do not align (§10). The existing events read uses 10 s (`cli/gui.py:39` [STALE: re-check, not re-pinned; `NOTICE_EVERY_S` is in the block at :36-44]); 30 s is a deliberate change, and §14 Q4 asks for it.

Event cursor and resync (for option B only): `410` or `cursor_expired` clears the cursor and triggers one full `GET /v1/attention`. A cursor of none means "live from the head", and the tray must not speak or toast anything older than that point (§7, `cli/gui.py:197-199` is the pattern).

---

## 5. Hotkey rule

- The hotkey is registered only when A1 is present. Without A1 the A3a hotkey is not registered and the tray has no hotkey (PROPOSED; plan A3a already says the hotkey needs A1).
- Registration calls the OS hotkey API (`RegisterHotKey` via ctypes, or the shell's own binding). Registration itself touches no audio API. Test: register, idle 30 min, zero audio capture sessions (§11).
- A key-down starts push-to-talk capture (A1's path). The capture stops on key-up in hold mode, or on the next key-down in toggle mode (PROPOSED default: hold; toggle offered for accessibility, §9).
- The hotkey sends no text, approves nothing, and never reaches the grammar directly. It only opens capture, as ADR-0050 §2 requires.
- A collision must be visible. `RegisterHotKey` returns a failure code; the tray checks it and shows a fixed message naming the combination. The survey found silent failure in some vendor docs (Electron `register` returns false; Tauri's docs are silent, the survey's blog source says silent). Do not rely on either; check the return value (INFERRED).
- A visible capture indicator is part of A1's security boundary (plan A1). The tray icon changes state while capture is open, and the indicator is not only colour (§9).

---

## 6. Notification content rules

**Rule:** a toast or a spoken line is built only from a fixed table keyed by `kind` and `reason_code` (and the fixed e-stop and breaker strings). No field listed in §2.1 is ever interpolated. This is the rule the existing shell already follows (`cli/gui.py:51`).

| Attention item | what the toast says (PROPOSED wording, the existing wording where it exists) |
|---|---|
| approval, kind `plan` / `task` / `action` / `route` / `start` | "A plan waits for your decision" (words from `cli/gui.py` `APPROVAL_WORDS`, `:41-42`) |
| verification `acceptance` | "A check waits for you to mark it passed or failed" |
| verification `verifier_error` | "A check could not run" (the error text is not shown) |
| mission (planning question or blocked) | "A mission waits for your answer" |
| mission `no_resource` | "A mission is blocked: no resource is available" |
| knowledge candidate | "A knowledge item waits for review" |
| drift | "A repository has drifted" (the path is not shown) |
| automation suspended | "An automation is suspended" (the name is not shown) |
| account `reauth` / `limited` / `degraded` / `open` | "An account needs attention" (the label is not shown) |
| e-stop | `ESTOPPED` text, "Emergency stop: every execution was stopped" (`cli/gui.py:43`) |

**DECIDED by the owner 2026-12-02 (OPEN-PV5-ESTOPNOTE): yes, A3a also polls `core.estopped` events beside the Attention poll, with an explicit cursor and dedup rule (matches the Codex option).** Follow-up: the cursor store and the dedup key are not designed here. The reader to copy is `archeus/cli/gui.py:56-57` and `:207`. Earlier text (open, quoted): §4 (line 123) ships Attention polling only and says the poll "is the floor for everything". §6 (the e-stop row above) promises an e-stop toast. Attention has no e-stop item: `archeus/core/application/attention.py:19` (`KINDS`) and `:61` (`attention()`) list approval, verification, mission, knowledge, drift, automation and account only. The existing notice reads `core.estopped` events: `archeus/cli/gui.py:56-57` (`notice()`), with the event cursor in `notices()` at `:207`. So an e-stop triggered elsewhere produces no toast through the proposed poll path. Owner or design question: should A3a also read events for `core.estopped`, or is the e-stop toast out of A3a scope? Codex option (not chosen): keep event polling for e-stop notifications next to the Attention poll, with an explicit cursor and dedup rule. Not verified: runtime behaviour of the event path. The review's `gui.py:193` cite is inside `pause_all`; the event consumer is at `:207`.

**Approvals:** the toast names the kind only. It has no approve or deny button and no content of the request. Clicking it opens the window at that item, where the decision is made. Approval by voice is never allowed (ADR-0050 §2).

**Stop-confirms:** the destructive e-stop is confirmed in the window or in the tray's own dialog with Cancel as the default (`gui_qt.py:276-281`). A toast never carries a confirm action and never asks a yes/no question. A toast reports a stop after it has happened.

**Locked session (PROPOSED):** no toasts while the Windows session is locked. Whether the OS shows them on the lock screen depends on the user's settings (INFERRED); the tray does not rely on that setting. §14 Q6.

**Dedup:** a toast fires once per revision key (identity plus fingerprint, §7), not once per poll. A repeat of an unchanged item is silent.

---

## 7. A3b: freshness and dedup (the plan's rule, restated with the facts)

Keep the plan's rule (§2 A3b). Restated here with what the code shows:

1. **Identity.** `(kind, ref.kind, ref.id, since)`. `since` is the row's `updated_at` (`attention.py:58`), so it moves when the row changes but not when eligibility changes by time alone. It is therefore not enough on its own.
2. **Revision (fingerprint).** A hash over the rendered text that would be spoken and the eligibility fields that exist on the item: `eligible`, `reason`, `expires_at`, `step_up`, `state` (`attention.py:66-70` for approvals; the other kinds carry `state` and `reason_code`). A changed fingerprint on the same identity is a new revision and is spoken again if still open.
3. **Re-read before speaking.** Before an item is spoken, the client calls `GET /v1/attention`. It speaks the item only if the identity is still present and the fingerprint is unchanged. A resolved or dismissed item is dropped.
4. **Dedup across reconnects.** Each revision key is spoken at most once per client. A replayed event causes a re-query, and the re-query finds nothing new to speak.
5. **Playback generation.** A counter in the client. It increments on a new utterance, a state change seen on a poll or an event, an interruption, and a reconnect. Queued and in-flight audio of an older generation is dropped (plan A2 and A3b acceptance).

**DECIDED 2026-12-02 (OPEN-PV5-SINCE): accept same-timestamp identity.** Earlier text (open point, INFERRED): `since` is a timestamp. Two updates in the same timestamp would share an identity. The fingerprint catches the content change, so the risk is small. Recorded, not solved here.

**V1 seam (plan §13 row; owner decision D7):**
- Option 1: keep the composite identity and fingerprint. No API change. This note recommends it for A3a and A3b (PROPOSED).
- Option 2: add an explicit `id` and `version` to `_item` (`attention.py:53-58`) and to `AttentionItem` (`generated.ts:66`). An API change, which needs its own decision and a regenerated client. It would make dedup exact, but it is not needed to ship A3b.

---

## 8. Opt-out and quiet hours

- **Opt-out (plan A3b acceptance: one opt-out silences all of it).** One switch per device, "speech and toasts off", kept in the client's own settings, not in Core, so turning it off needs no Core call (INFERRED). While it is off, the tray still shows the icon state and the count, which is a window read, not speech.
- **Quiet hours (new, PROPOSED):** a local time window, default off. It silences toasts and speech for its duration. The icon still shows the state. §14 Q7.
- **Per-kind toggles (PROPOSED, optional):** toast on or off per kind. Default on for approvals and e-stop, off for knowledge, drift and account. §14 Q8.
- Opt-outs are checked before any content is built, so a silenced item costs no read of the content.

---

## 9. Accessibility

- The tray state is not colour alone. The existing shell draws a dot in the attention colour (`gui_qt.py:192-199`) and sets a tooltip with the count (`:203-205`). Keep both, and give the icon an accessible name carrying the count, for Narrator (INFERRED that the tooltip is read by Narrator; to be checked by the probe).
- Toasts are a convenience. Everything a toast says is also visible in the window, so a user who does not hear or see a toast loses nothing.
- Push-to-talk offers a toggle mode next to hold mode (§5). A user who cannot hold a key can start and stop with one press.
- Hotkey and tray menu are fully keyboard-operable. The hotkey is user-configurable and shows a clear message on collision (§5).
- Spoken text follows A2's rule: only what the screen shows.
- No animation on the tray icon. Its state changes are instant.
- Contrast of the attention dot in light and dark is checked in the probe, not assumed (INFERRED that the existing colour pair is not yet measured).

---

## 10. Failure modes

| failure | what happens (PROPOSED unless marked) |
|---|---|
| **Core down** | The poll gets a connection error. The shell's own pattern is to return `None` for the count (`cli/gui.py:198`). The tray shows "Core unreachable", no count, no toasts, and backs off its poll from 30 s to a cap of 5 min. Whether the tray starts Core is the owner's answer (§14 Q2: may start Core, DECIDED 2026-12-02); no launcher path is decided (OPEN-PV5-STARTCORE), so this row covers the poll only. When Core returns, the next poll is a full read, and nothing from the outage is toasted as new. |
| **Token expired or revoked** | `auth.py:77-84` makes an expired or revoked credential not live. The poll gets `401`. The tray stops polling that credential, shows one fixed message "Sign in again", and makes no retry loop. A retry is allowed only after the user acts (for example, re-pairing). The SSE client does the same (`stream.ts` `lead`: a 401 emits `UNAUTHENTICATED` and ends). |
| **Local token used by mistake** | `auth.py:26` gives the local token every scope (comment; `LOCAL_SCOPES` at `auth.py:27`). The tray must hold a paired device credential with `observe` only (§12). A test asserts the tray's credential carries exactly `observe` (§11). |
| **Reconnect storm (option B only)** | `stream.ts:101-102` backs off 250 ms to 8 s with no jitter, so many clients retry in step after a Core restart. The tray, if it ever streams, uses jitter and a cap of 60 s. The server limits it: 8 streams, 2 per device, `429` beyond that (`sse.py:31-32`, `:164-165`). Option A (poll with ±10 % jitter) has no storm of this kind. |
| **Cursor expired** | `410` or `cursor_expired` (`api-and-realtime.md` §3-4): the client drops the cursor and does one full read. Nothing older than the head is spoken (§4). |
| **Windows sleep and resume** | The poll resumes. The first read after resume is a full read with no cursor, so the backlog from before sleep is not spoken (§4). |
| **Second instance** | The named mutex makes the second start exit (INFERRED: a standard Windows pattern). |
| **Hotkey collision** | A visible message naming the combination (§5). The hotkey stays off until the user picks another. |
| **Microphone denied or missing** | Push-to-talk shows a fixed message and does not retry. The tray keeps working without it. |

**DECIDED by the owner 2026-12-02 (OPEN-PV5-RESUME): only items pending before sleep stay silent.** Follow-up: no mechanism is written for this in the note; the Codex baseline option would also silence approvals created during sleep, so it is not the answer. §11 needs the sleep and resume acceptance case. Earlier text (open, quoted): Verdict: partly true. The sleep row above says the cursor-free first read after resume means the backlog is not spoken, citing §4. Its mechanism does not hold as written. §4's "no cursor means live from the head" rule is for option B only (§4 heading: "for option B only"). Option A keeps no cursor, and the Attention read returns every matching row with no `since` or cursor filter: `archeus/core/application/attention.py:64` (`rows.where(conn, entities.Approval, **{'state': 'PENDING'})`). §7 item 2 treats a changed fingerprint as a new revision, and items 3 and 4 speak every revision this client has not spoken. An approval created during sleep is therefore PENDING after resume, has no spoken record, and is announced. The only suppression that exists is in-memory dedup for revisions already spoken in this process; a restarted tray has none. §11 has no sleep or resume test. Open: which items should stay silent after resume (approvals created during sleep, or only those already pending before sleep). Codex option (not chosen): the first successful snapshot after resume, at startup or after an outage, sets a silent dedup baseline, with an acceptance case added to §11. That option would silence every item in that first snapshot, including approvals created during sleep (INFERRED from the proposal). The owner decides.

---

## 11. Acceptance tests and budgets

The survey measured nothing, so every number below is PROPOSED. The probe confirms or changes them on a consumer machine, not on the development machine. Each measure names its method.

| test | budget (PROPOSED) | method |
|---|---|---|
| idle CPU, tray only, window hidden, 30 min, no Attention change | total CPU time under 2 s over 30 min (under 0.1 % of one core) | process CPU time sampled at start and end |
| idle wake-ups | at most 2 per minute (one 30 s poll plus its request) | count of timer callbacks in the build, cross-checked with ETW context switches once |
| private working set, tray only | under 60 MB after 30 min idle | process counters sampled every minute |
| handles and threads | no growth beyond ±5 over 1 h idle | process counters |
| network | only loopback requests to `127.0.0.1` at the poll interval; no other destination | a netstat sample across 30 min, and a count of requests |
| microphone | zero audio capture sessions open during idle and after hotkey registration | audio session enumeration at intervals |
| hotkey without A1 | not registered; a press is a no-op | build test |
| hotkey press with A1 | opens push-to-talk and only that | a test with a fake capture device, counted |
| credential scope | the tray credential carries exactly `observe` | test on the credential |
| toast content | fixtures with a path, an email, an error text and a model question in every free-text field from §2.1: none of them appears in any toast text | unit test over the toast builder |
| toast dedup | the same revision across 10 polls gives one toast | test with a fake Core |
| approval wording | the approval toast has no approve control and no request content | test of the built toast |
| Core down | no toasts; poll backs off 30 s to 5 min; no crash | kill Core in a test run |
| token expiry | one message, then no request more often than once a minute | test with an expired credential |
| replay (A3b) | a replayed event causes a re-read; a revision already spoken is not spoken again | test with a recorded stream |
| generation (A3b) | a state change or interruption during synthesis drops the queued audio | test with a fake TTS |
| opt-out (A3b) | one switch silences all speech and toasts; no read of content happens while off | test |
| quiet hours | toasts and speech silent inside the window | test with a fake clock |

---

## 12. What V1 must provide first

1. **A device credential for the tray with `observe` only.** The local token holds every scope (`auth.py:26`) and is a plaintext file (`auth.py:8-10`). A paired or launch-style credential with `observe` (`auth.py:30`, `:36`, `mint` at `:215`) is needed. Whether a new pairing flow is needed is unchecked (§14 Q11).
2. **Nothing else is required for A3a option A.** `GET /v1/attention` and `GET /v1/status` exist (`routes.py:669`, `:1179`).
3. **For A3b, one of:** the composite identity and fingerprint with no change (recommended here, §7), or an explicit `id` and `version` on Attention (§7, D7).
4. **Optional:** an event on approval expiry (§2.3). Not needed for option A. It would help option B's latency. Owner decision.

**DECIDED by the owner 2026-12-02 (OPEN-PV5-ESTOP): the confirmed stop is delegated to a separately authorised process, and the tray is barred from reading the local token (matches the Codex option).** Follow-up: the delegate process and its credential are not designed; whether the tray may use the no-token local stop (`archeus/cli/main.py:520`) is not decided by this answer. The §3 wording must follow. Earlier text (open, quoted): Verdict: partly true. The two statements conflict as written: §3 (line 110) puts "Emergency stop" in the tray menu, opening the window's confirm (`claude_sessions/gui_qt.py:326-333` (was :275-282), which calls `shell.estop`); §12 item 1 (line 253) names an observe-only tray credential as the V1 need for the tray. The existing action does not use the tray's credential. `archeus/cli/gui.py:153-159` calls `main.estop`, and `archeus/cli/main.py:501` reads the local token (`discovery.read_local_token()`) and posts to Core. The API route needs `control`: `archeus/api/routes.py:1255` (`POST /v1/estop`, scope `control`, handler at `routes.py:752`). A credential without the scope gets `403 scope_required` (`archeus/api/server.py:527`; the `_own_revoke` exception was not checked). So with an observe-only token the stop is refused. With the local token (every scope, `archeus/api/auth.py:27`) it works, but the tray then holds the local token, which §10 forbids. The review's cites are off: the estop token read is at `main.py:501`, and `main.py:369` is inside the generic `_get` helper. One path the review does not name: `main.estop` also runs a local stop with no token (`archeus/cli/main.py:520`, `LocalNode.estop_without_core()`), which writes the STOP sentinel and kills registry processes. It runs whenever the Core call does not confirm the stop. Whether a tray may use that path, and what it shows, is not checked here. Codex option (not chosen): the confirmed stop is delegated to a separately authorised process, and the tray is barred from reading the local token. The owner decides.

---

## 13. Work order and effort (rough, INFERRED)

| step | what | effort (rough) | depends on |
|---|---|---|---|
| 1 | A0c probe in a scratch build: idle cost of `QSystemTrayIcon` and of a ctypes or pystray tray, `RegisterHotKey` return codes, Narrator on the tooltip, contrast | 3 to 5 days, plus a consumer machine | PV-16 |
| 2 | Owner decisions: §14 Q1 to Q8, and D7 | the owner's time | none |
| 3 | A3a tray only: poll client, icon states, menu, fixed-text toasts, single instance, sign-in start (if chosen) | 1 to 2 weeks | step 1, step 2, §12 item 1 |
| 4 | A3a hotkey: registration, collision message, hold and toggle modes | 3 to 5 days on top of A1 | A1 (not estimated here) |
| 5 | A3b: freshness engine, generation counter, re-read, dedup, opt-out, quiet hours | 2 to 3 weeks | A2 (not estimated here) |
| 6 | Optional V1 seam (`id` and `version`) with regenerated client | 2 to 4 days | D7 |

Each production step also needs the shared gates from plan §2 (threat-model entry, licence notes if a model ships, telemetry off) and the owner's go-ahead.

---

## 14. Owner questions

Each question has a default. The default is what this note assumes until the owner answers.

- **Q1.** DECIDED by the owner 2026-12-02: separate process, no WebEngine (matches rec). Earlier text: Tray as a separate process with no WebEngine (default), or the tray in the window process as today?
- **Q2.** DECIDED by the owner 2026-12-02: the tray starts at sign-in and may start Core (differs from the default, no to both; owner chose it). Follow-up: OPEN-PV5-STARTCORE, no decision. A Core start must be reconciled with the observe-only tray credential (Q11) and with the tray being barred from reading the local token (OPEN-PV5-ESTOP). A Core start needs a launcher path that does not hand the tray a control token (INFERRED from the scope rules in §2). §3 and §10 were rewritten in the 2026-12-02 round to quote this answer; they no longer say the tray does not start Core. Earlier text: Does the tray start at sign-in (default: no), and may it start Core (default: no)?
- **Q3.** DECIDED by the owner 2026-12-02: poll only (matches default). Earlier text: Poll only in A3a (default), or a stream as well?
- **Q4.** DECIDED by the owner 2026-12-02: 30 s (matches default). Earlier text: Poll interval: 30 s (default) or the existing 10 s?
- **Q5.** DECIDED by the owner 2026-12-02: hold (matches default); the key combination is not answered (open, no decision). Earlier text: Hotkey default: hold (default) or toggle; and which default combination?
- **Q6.** DECIDED by the owner 2026-12-02: no toasts while the session is locked (matches default). Earlier text: Toasts while the session is locked: none (default)?
- **Q7.** DECIDED by the owner 2026-12-02: quiet hours off by default, one window, covering speech as well as toasts (matches default). Earlier text: Quiet hours wanted at all (default: yes, off by default, one window)? Does it cover speech as well as toasts (default: yes)?
- **Q8.** DECIDED by the owner 2026-12-02: one switch plus per-kind toggles, approvals and e-stop on (matches default). Earlier text: Opt-out: one switch as the plan says (default), plus per-kind toggles (default: optional, approvals and e-stop on)?
- **Q9.** DECIDED by the owner 2026-12-02: keep the composite identity and fingerprint (matches default). Earlier text: D7: keep the composite identity and fingerprint (default), or add Attention `id` and `version` in V1?
- **Q10.** DECIDED by the owner 2026-12-02: no expiry event in V1 (matches default). Earlier text: Should Core emit an event when an approval expires (default: no change in V1)?
- **Q11.** DECIDED 2026-12-02: yes, a new pairing for an `observe`-only tray credential; the owner confirms the flow (matches the default). Earlier text: Is a new pairing for an `observe`-only tray credential acceptable (default: yes, and the owner confirms the flow)?
- **Q12.** DECIDED by the owner 2026-12-02: the §11 budgets are accepted as the probe target (matches default). Earlier text: Are the §11 budgets acceptable as the target for the probe, or does the owner want other numbers?
- **Q13.** DECIDED by the owner 2026-12-02: approvals spoken only as "a plan waits for your decision" (matches default). Earlier text: Should an approval toast also be spoken in A3b, or only the non-approval kinds (default: approvals spoken only as "a plan waits for your decision")?

---

## Changes this note asks for in the plan

- PV-5 and PV-15 rows link to this note.
- §2 A3b: the reconnect wording should say "re-query", not "replay of Attention items" (§2.2 correction).
- §2 A3a prerequisites: add the tray credential decision (§12 item 1).
- PV-16 stays "researched" with its probe still open. This note adds the probe questions that matter for the tray (§13 step 1).
