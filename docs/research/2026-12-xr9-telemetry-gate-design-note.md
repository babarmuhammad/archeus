# XR-9 telemetry-off gate: design note

Status: design note, docs only. Dated 2026-12-03. Base fadc5cc4 (branch pv20-int36).
No code, no tests and no existing document changed. Every fact is cited as
repo-relative path:line and was checked in this worktree on the date above. Anything the
repo does not document is marked UNKNOWN. Nothing here states what a vendor's software
does on the network unless the repo says so.

## 1. What XR-9 asks

The V2 register states the question at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:414`:

> **XR-9 — "telemetry off and verified" as a precondition for adopting any third-party
> component or harness** — OPEN (plan §33 Q19)

Its options there are (a) a uniform gate, under which some components become unadoptable,
and (b) a case-by-case decision, which the register calls inconsistent. The same entry says
the scope is the component-trust gate only (skills trust is XR-3, execution context is XR-1),
and that the phase is "before the first adoption (A1, A2, A4, A5)".

The owner index repeats it at `docs/research/2026-12-v2-owner-decisions-index.md:13` (item 1
of section 1) and `:40` (row V2-XR9), with the recommendation option (a).

Other places that depend on the answer:
- `docs/architecture/decisions/ADR-0050.md:61`: "Any third-party component runs with
  telemetry off and verified (XR-9, open)." This is a rule for speech engines, read with
  `ADR-0050.md:58`: an engine that sends audio off the device is a provider.
- `docs/architecture/decisions/ADR-0037.md:62`: the `browser` boundary (XR-2) includes
  "telemetry off and verified". ADR-0037 "Amended" withdraws `browser` from P22 until XR-2 is decided.
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:112`: a shared gate for every production
  phase, "telemetry off and verified (XR-9's answer, once decided)".
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:602`: "any component with telemetry on" is
  on the exclusion list.
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:83` (inventory row 18): telemetry on by
  default in four projects, "off and verified, or not adopted".

The repo never defines "telemetry". Section 2 lists the outbound channels that the gate has to cover.
ADR-0049 and ADR-0052 contain no telemetry text, and ADR-0051 and ADR-0053 mention only network
egress (`ADR-0051.md:20`, `ADR-0053.md:101`).

## 2. What the gate must cover

Channels V2 would add. "Known" means the repo states it. "UNKNOWN" means it does not.

| Channel | Where V2 uses it | What the repo says | Status |
|---|---|---|---|
| Speech-to-text (STT) engine | V2-A1, `ARCHEUS_V2_ASSISTANT_LAYER.md:130-153` | Candidates in `docs/research/2026-12-v2-a0a-survey.md:7-110`. The survey covers version, licence and wheels. Its gap 10 (`:137`) asks for a network capture during load and run for each candidate, which means no candidate's network behaviour is recorded yet. A local STT makes no model call (`ADR-0050.md:56`). | Rule known. Per-candidate network behaviour UNKNOWN. |
| Text-to-speech (TTS) engine | V2-A2, `ARCHEUS_V2_ASSISTANT_LAYER.md:155-176` | The A0b TTS survey is `docs/research/2026-12-v2-a0b-tts-survey.md`. Windows speech (WinRT `SpeechSynthesizer`, SAPI) is recorded as an OS component, offline (`docs/research/T-1082-voice-shell-licences.md:179`). Redistribution of "natural" voices is UNKNOWN in that file. | OS voices: offline per the note, not measured. Third-party TTS: UNKNOWN. |
| Wake word | PV-21, parked (`ARCHEUS_V2_ASSISTANT_LAYER.md:500`); XR-10 decided push-to-talk (`ADR-0050.md:3` and `:33`) | Licence notes only (a0a survey `:110-122`). | UNKNOWN. A wake word listens all the time, so its check needs a longer window. The window length is not decided here. |
| Model calls | Router and broker, `archeus/node/broker.py` | Known. The broker sends upstream only over https (`broker.py:233`), only to public addresses (`broker.py:259-263`), and only with an `sk-ant-api` key (`broker.py:31-33`, `:97`). The provider's own logging is not in the repo. | Archeus side known. Vendor-side logging UNKNOWN. |
| Update checks | none in V1 | Grep of `archeus/` for update checks, version checks and release URLs found none. Third-party: research note X1 says "telemetry + version check on by default" (`docs/research/2026-10-external-research.md:140`). That is a research claim tagged [S], not re-checked. | V1 known: none. Third-party UNKNOWN per component. |
| Crash reports | none in V1 | Grep of `archeus/` for crash report, sentry and traceback upload found none. Third-party: the research note does not say whether crash data is sent (`:266-267`). | V1 known: none. Third-party UNKNOWN. |
| Usage telemetry | none in V1 | Grep for telemetry, analytics, sentry, posthog, segment, mixpanel, amplitude, opentelemetry, datadog, honeycomb and statsig found no client. The "usage report" hits are context pressure, not outbound (`archeus/core/execution/pressure.py:25`, `manager.py:643`). Third-party: X2 "telemetry sends scripts and stdout" (`2026-10-external-research.md:141`), X3 "telemetry opt-out" (`:142`). Research claims, not verified. | V1 known: none. Third-party claims UNKNOWN until captured. |

V1 outbound code, as found by grep: the broker's https path (`archeus/node/broker.py:267-290`)
and loopback clients to the Core API (`archeus/cli/tui/client.py:20`,
`LOOPBACK = '127.0.0.1'`). The `http.client` use at `archeus/cli/main.py:593-622` was matched
but not read in full. Its target is UNKNOWN.

## 3. The gate

### 3.1 V1 mechanisms that exist today

- **M1, broker check and audit.** `check_destination` (`archeus/node/broker.py:214-265`) is an
  address check, not a host allow-list: https only, resolved once, every address must be
  global. It runs on issue and on forward (`broker.py:401`, `:603`). Each request writes one
  audit row with execution, model, endpoint and status (`broker.py:520`, `:592`; deque at
  `:346`). It covers provider calls that go through the broker. It is off:
  `BROKER_DISPATCH_ENABLED = False` (`broker.py:69`), and `NativeTransport` refuses every
  native operation (`broker.py:292`).
- **M2, MXC policy fields.** The policy sets `network.egress.default = deny`, ingress deny,
  and `telemetry.enabled = false` (`archeus/node/mxc.py:168`, `:171`). The compiler refuses any
  egress value other than deny (`mxc.py:148-149`). The validator rejects anything else
  (`mxc.py:243-244`, `:264-266`). Test: `tests/v1/unit/test_node_mxc_policy.py:240-244`.
  This applies only to execution processes. PV-20 is not admitted to production dispatch
  (`ARCHEUS_V2_ASSISTANT_LAYER.md:499`).
- **M3, nothing else.** No egress allow-list exists for Core, for a device sidecar, or for
  client-side TTS. Claude Code's Bash network reach is not OS-confined
  (`ARCHEUS_V2_ASSISTANT_LAYER.md:69`).

So M1 can observe model calls, and M2 can observe execution processes. Neither can observe STT,
TTS, a wake word, an update check or a crash report. For those channels the only observer is
a capture on the host.

### 3.2 The check per channel

The design adds no subsystem. It uses the capture the repo already asks for (a0a survey gap 10,
`ARCHEUS_V2_ASSISTANT_LAYER.md:151` "a network capture") plus a configuration proof. A check is
run by hand or inside the A0a benchmark, on the target Windows machine, once per component
version and config. The result is a dated file under `docs/research/`. The A0a benchmark
harness is not in the repo. This design does not create it.

| Channel | Pass | Fail | Observed by | Evidence left |
|---|---|---|---|---|
| Model calls | Every request has an M1 audit row with a public address, and the component opens no other connection. | Any request outside M1, or any connection to a host not in the pinned list. | M1 audit plus host capture. | Audit rows; capture summary per process. Blocked until M1 is enabled (PV-20, P20). |
| STT | Zero non-loopback connections during model load and a bounded run (for example 3 utterances, length to fix). Model files pinned by hash and loaded from disk. Any download is a separate install step, recorded. A telemetry or update switch, if the component has one, is set in the pinned config. | Any non-loopback connection during load or run, or a switch missing or not set. | Host capture per process, taken on the target machine. | Dated report: component, version, hash, config values, connection counts. |
| TTS | Same rule as STT, for the OS voice or the chosen engine. | Same as STT. | Host capture. | Same as STT. |
| Wake word | Zero non-loopback connections over a bounded listen window, with no audio leaving the device. | Any non-loopback connection. | Host capture. | Same as STT. |
| Update checks | The config key that disables checks is set, and the capture shows zero connections on launch and one run. | Any connection, or no key exists. A component with no key fails the gate. | Config proof plus host capture. | Same as STT. |
| Crash reports | Zero uploads in the launch and run window. Where the component allows it, the error path is exercised in its own test run. | Any upload, or no switch. | Host capture. | Same as STT. |
| Usage telemetry | Config switch off and zero connections, as above. | Any connection, or no switch. | Config proof plus host capture. | Same as STT. |

A component is adoptable only if every row that applies to it passes for its exact version and
config. A failing row means not adopted. A change of version or config reopens the check.

## 4. What blocks each phase

- **A1 (voice input).** Blocked by XR-9 for the STT and VAD engine (PV-2, `ARCHEUS_V2_ASSISTANT_LAYER.md:481`).
  The STT and VAD rows of section 3.2 must pass for the chosen engine before its first adoption.
  A1 acceptance also asks for "a network capture showing no audio egress" (`:151`). XR-4 is
  also open.
- **A2 (voice output and interruption).** XR-9 is listed in its decisions and phase
  (`:421`). The A2 acceptance list (`:155-176`) has no telemetry line, so the gate is
  not stated in the acceptance text. Blocked by the TTS row of section 3.2 for the chosen engine,
  and by the A0b survey, which is not in the repo.
- **A4 (browser capability).** Blocked by XR-9 together with XR-2 and ADR-0037 "Amended"
  (`ADR-0037.md:62`). Acceptance includes "a telemetry-off proof" (`ARCHEUS_V2_ASSISTANT_LAYER.md:216`).
  The browser components named in the register (Browser Use, Browser Harness) need their model-call,
  update and crash rows to pass. Their telemetry is on by default per the register (`:83`).
- **A5 (desktop control).** Blocked by XR-9, with acceptance "a telemetry-off proof"
  (`:240`). Windows Harness is named in the research as having an opt-out
  (`docs/research/2026-10-external-research.md:142`), not verified. PV-20 is also required.

Open point, not decided in the repo: the research phases A0a to A0c add no product code
(`ARCHEUS_V2_ASSISTANT_LAYER.md:98-100`, `ADR-0050.md`, section 12). Whether a bench install of a candidate, made only to measure it,
counts as "adoption" under XR-9 is not stated. If it does, the A0a capture itself waits for the owner's answer.

## 5. Options for the owner

- **(a) Uniform gate, as section 3 states.** No component is adopted until every row that applies
  to it passes for its exact version and config. Evidence is kept per adoption. Excludes any
  component whose telemetry cannot be switched off. Cost: M (one capture per candidate, no code).
- **(b) Case by case.** The owner decides each component at adoption, with the same capture but
  without fixed rows. Cost: S now, L later, since each decision reopens the rule and the register's
  objection to inconsistency stays.
- **(c) Defer.** No component is adopted until M1 is enabled and an egress allow-list covers
  non-execution processes (PV-20 and P23). Cost: L. A1 and A2 wait for an unknown period, because
  neither M1 nor M2 can observe speech engines.

**Recommendation: (a), cost M.** It uses the capture the repo already plans and does not wait for PV-20.

## 6. What could not be verified

- No network capture was run. No candidate was installed. No vendor document was read. Network
  behaviour of every STT, TTS and wake-word engine is UNKNOWN.
- The A0b TTS survey is `docs/research/2026-12-v2-a0b-tts-survey.md`. Only the licence note at `T-1082-voice-shell-licences.md` was read.
- Third-party telemetry and version-check claims come from `docs/research/2026-10-external-research.md`
  (rows X1 to X3, and the four projects at `:266-267`), tagged [S] or [I]. They were not re-checked
  against upstream code.
- Whether the MXC `telemetry.enabled` field reaches the launcher and its child, and what the launcher
  sends, is not in the repo. The evidence in ADR-0053 is not in this worktree.
- Whether the broker is ever enabled by a composition root was checked only through the default flag.
- The `http.client` call at `archeus/cli/main.py:593-622` was not read in full.
- Vendor-side logging of model calls is not in the repo.
- The `.collab/` runs and the owner-answers file cited by the index (`2026-12-v2-owner-decisions-index.md:7`) are not in this worktree.
- The index says XR-9 blocks A1, A2, A4 and A5. A2's acceptance text (section 4) does not mention telemetry, so that link is in the phase table only.
