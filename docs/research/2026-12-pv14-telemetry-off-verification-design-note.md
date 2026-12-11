# PV-14 telemetry-off verification: design note

Status: design note, docs only. Dated 2026-12-06. First written on base 2df78c0d (branch pv20-int36); every cite re-read on `a5854dfa` in the r68 consistency pass (card fyq760, see `docs/research/2026-12-v2-notes-consistency-r68.md`).
No code, no tests, no edits to architecture documents. No network access was used.
Every repo claim cites a file:line that was opened in this worktree. Anything the repo does
not record is marked UNVERIFIED. Vendor switches named below come from general knowledge of
these projects and were not read from pinned source. They are hypotheses for the A0a bench to
test, not facts.

## 1. The requirement

PV-14 row, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:493`:

> PV-14 | Telemetry-off verification per adopted component | F-6 | security | each adoption | XR-9 | no | V2 | network capture + configuration proof | blocked-decision

The acceptance is "network capture + configuration proof". The row is gated on XR-9
(`ARCHEUS_V2_ASSISTANT_LAYER.md:414-420`), which asks for "telemetry off and verified" before any
third-party component or harness is adopted. XR-9 is still OPEN. STALE-LABEL (card fyq1033): ANSWERED, uniform gate (a) (owner-answers-r59.md:43 item 5). Its options are a uniform gate (a)
and a case-by-case decision (b). The owner index recommends (a) (`docs/research/2026-12-v2-owner-decisions-index.md:42`).

F-6 is "telemetry on by default" with status "requires decision" (`ARCHEUS_V2_ASSISTANT_LAYER.md:538`).
Inventory row 18 names four projects: Browser Use, Browser Harness, Windows Harness, and
Blazing's release builds (`ARCHEUS_V2_ASSISTANT_LAYER.md:83`).

Other places that name the gate:
- `ARCHEUS_V2_ASSISTANT_LAYER.md:112`: a shared gate for every production phase, "telemetry off and verified (XR-9's answer, once decided)".
- `ARCHEUS_V2_ASSISTANT_LAYER.md:602`: "any component with telemetry on" is on the exclusion list.
- `ARCHEUS_V2_ASSISTANT_LAYER.md:151`: A1 evidence asks for "a network capture showing no audio egress".
- `ARCHEUS_V2_ASSISTANT_LAYER.md:216`: A4 asks for "a telemetry-off proof".
- `ARCHEUS_V2_ASSISTANT_LAYER.md:240`: A5 asks for "a telemetry-off proof".
- `ARCHEUS_V2_ASSISTANT_LAYER.md:269`: the offline row asks for "any network call at load or run (a network capture)".
- `docs/architecture/decisions/ADR-0050.md:61`: "Any third-party component runs with telemetry off and verified (XR-9, open)."
- `docs/architecture/decisions/ADR-0037.md:62`: the `browser` boundary includes "telemetry off and verified".

The register lists each candidate's status (`docs/research/2026-12-v2-licence-register.md` §1,
rows 1 to 47). The rows this note covers are: STT (rows 1, 4, 5, 7, 8, 11), VAD (rows 13, 14, 15, 16),
TTS (rows 24 to 30), wake word (rows 21 to 23), desktop shell (rows 35 to 37) and browser
engine (row 36). The register has no row for Browser Use, Browser Harness or Windows Harness; they are named only in `ARCHEUS_V2_ASSISTANT_LAYER.md:83` and the 2026-10 research note. Register rows 17 and 18 are Moonshine STT models, not harnesses (WRONG-CLAIM W-PV14-1 in r68).

## 2. What "telemetry" means here (scope of the proof)

The repo has no telemetry gate; its only telemetry text is the MXC policy switch (`archeus/node/mxc.py:171`, checked at `:264-266`). The XR-9 note already lists the channels the gate must cover
(`docs/research/2026-12-xr9-telemetry-gate-design-note.md:41-59`): model calls, update checks,
crash reports, usage telemetry, and the speech and browser channels. This note does not repeat
that table. It adds one working rule so a pass or fail can be decided without judgment:

- A pass needs zero outbound connections and zero DNS queries from the component, except the
  model download step, which is listed by URL before the capture starts. Loopback (127.0.0.1)
  does not count.
- Any other outbound packet is a fail. The reviewer does not decide whether it "is really telemetry".

The same loopback rule is already used in V1. The TUI client is fixed to `LOOPBACK = '127.0.0.1'`
(`archeus/cli/tui/client.py:21`, as recorded in the XR-9 note §2, which cites `:20`).

## 3. Method per component class

Each class runs two proofs. The configuration proof says which switches exist and that they were
set. The network proof says what the process actually sent. Both must pass for the exact pinned
version and config. A pass on one does not replace the other.

### 3.1 Shared steps for every component

1. **Pin.** Record the package version, the wheel or repo commit, and the SHA-256 of every model
   file. The V1 pattern for a pinned build is the staging pin check (`archeus/node/local.py:362-364`,
   `staging.verify_mxc(sdk_root, pins=self.pins)`). PV-14 uses the same idea: a hash, not a name.
2. **Static pre-scan.** Scan the installed package and the model folder for telemetry, analytics,
   update and crash identifiers and for URLs. The term list is in the XR-9 note
   (`docs/research/2026-12-xr9-telemetry-gate-design-note.md:41-59`, the grep list used for the
   V1 check). A built artefact is what counts, not the source tree. `tools/check_wheel.py:1-12`
   states that rule for the V1 wheel, and the same rule applies here. The scan is evidence,
   not proof: a clean scan does not pass the component.
3. **Configuration proof.** Read the switches from the pinned source. For each switch, record the
   file:line in the pinned source, the environment variable or config key, and the value. Then
   set it in a launcher. The launcher writes the effective environment to the evidence file
   before it starts the component. See 3.2 for the launcher shape.
4. **Network proof.** Section 4 below.
5. **Verdict.** A record per component, version and config, in the format of section 5.

### 3.2 Configuration proof: the launcher shape

The repo already has the shape for this. `otel_env` in `claude_sessions/config.py:1570-1600` is a
pure mapping from settings to an environment dict, with no I/O, so tests can call it. The
PV-14 launcher uses the same shape: one pure function per component that returns the switch
dict. A test pins the exact keys and values. This is a small amount of code, and it is for a
later card. This note writes none.

A second repo pattern is the read-back check. The MXC policy compiler sets
`network.egress.default = deny` and `telemetry.enabled = false` (`archeus/node/mxc.py:168-171`).
The validator reads the raw policy back and refuses any other value (`mxc.py:243-244`,
`mxc.py:264-266`). These MXC schema fields are pattern from superseded code: ADR-0054
(`docs/architecture/decisions/ADR-0054.md`, Consequences, UI policy and launch-contract bullets)
retires the MXC schema. The network principle stays in force (ADR-0054.md:46: default egress
deny, no loopback exemption). The read-back idea survives in non-superseded code as the injected
`readback` hook of the launcher: `archeus/node/local.py:459-461` and `:492-493` resume only when
what is read back matches. PV-14 reuses that idea: the evidence file holds the environment the
process actually had, not the environment the launcher meant to set.

The MXC policy cannot prove PV-14 today. It is a native execution policy, and the native backend
is blocked (`tools/pv20_mxc/README.md`, "Native execution remains BLOCKED"). The V2 row for it is
`ARCHEUS_V2_ASSISTANT_LAYER.md:499`. It is also limited to execution processes, so it cannot see
speech or browser engines (`docs/research/2026-12-xr9-telemetry-gate-design-note.md` §3.1, M2).

### 3.3 Component classes

**Class A. Python STT and VAD engines (in process or sidecar).**
Components: faster-whisper (register row 1), whisper.cpp (row 4), sherpa-onnx (row 7), Silero
VAD (row 13), webrtcvad (row 15), CTranslate2 (row 3).

Configuration switches. UNVERIFIED for all of them: faster-whisper, CTranslate2, sherpa-onnx and
webrtcvad. The likely candidates are the Hugging Face hub offline flag (`HF_HUB_OFFLINE=1`) and
`HF_HUB_DISABLE_TELEMETRY=1`, which controls hub download metadata calls. The repo does not record
either. Pass gate: the pinned source must show a switch for every outbound call found in the
static pre-scan. A call with no switch is a fail. Under XR-9 option (a), which the owner index recommends but the owner has not decided
(`ARCHEUS_V2_ASSISTANT_LAYER.md:414`, `docs/research/2026-12-v2-owner-decisions-index.md:42`), the component is then not adopted.

**Class B. Browser-side VAD (SPA).**
Component: ricky0123/vad with onnxruntime-web (register rows 10 and 14; `docs/research/2026-12-v2-licence-register.md:52` and `:56`).
The register does not record where the runtime is loaded from (its row 10 says "not read"; "ISC License" is row 14, the VAD package, not the runtime). An earlier draft assumed a CDN load; that is UNVERIFIED (WRONG-CLAIM W-PV14-2 in r68). If a CDN load exists, it is an outbound call
from the browser. The configuration proof here is not a switch. It is a vendored copy: the runtime
and the model are served from the Archeus origin, so the browser makes no third-party request.
The CSP has to allow it: the policy at `archeus/api/auth.py:41-42` is the one V2 names for XR-4
option B (`ARCHEUS_V2_ASSISTANT_LAYER.md:373`). The CSP change itself is XR-4's question, not PV-14's.
Network proof: the capture is taken in the browser, not at the process level. Section 4.3 covers it.
UNVERIFIED: whether the vendored build makes any call of its own.

**Class C. TTS engines.**
Windows speech synthesis (OneCore and SAPI, register row 24) is an OS component. The A0b survey
says "No separate licence text for the voices was found on a primary page" (`docs/research/2026-12-v2-a0b-tts-survey.md:14`). The same line also says "Narrator natural voices: no official licence text found", which register row 24 quotes (`docs/research/2026-12-v2-licence-register.md:71`). UNVERIFIED: whether natural voices or online speech settings send
text or audio off the machine. The configuration candidate is the Windows speech privacy setting
for online speech. Its registry location is UNVERIFIED and must be read on the bench, not taken
from memory.
Piper (row 25) and kokoro-onnx (row 29) are Python. Their configuration switches are UNVERIFIED.
The register names a GPL dependency (`espeakng-loader`, row 28). That is a licence issue, not a
telemetry one, and it is out of scope here.

**Class D. Wake word (PV-21).**
openWakeWord (row 21, code; row 22, models) and Porcupine (row 23). Porcupine needs an AccessKey
from the Picovoice console (`docs/research/2026-12-v2-a0a-survey.md:120-121`, quoted in the register
as row 23). That key check is a network call by design, so it must be listed as a declared exception
in the evidence record, not passed silently. Whether the SDK sends anything else is UNVERIFIED.
A wake word listens all the time, so its network window is longer. Section 4.2 gives the figure.
Wake word stays deferred (PV-21 needs an ADR-0050 §2 amendment,
`ARCHEUS_V2_ASSISTANT_LAYER.md:500`), so this class is a design placeholder only.

**Class E. Desktop shell (Qt).**
PyQt6 (row 35), PyQt6-WebEngine (row 36) and the Qt libraries (row 37). PySide6 is the alternative
(row 38). UNVERIFIED for all: whether Qt itself sends any telemetry. Qt has no telemetry switch
that the repo records. The repo only sets `QTWEBENGINE_CHROMIUM_FLAGS` for GPU behaviour
(`claude_sessions/gui_qt.py:72`, `tools/probe_qt.py:443-446`). [STALE at bfff19d9, 2026-12-11 (fyq1435): `claude_sessions/gui_qt.py:72` is the origin check in `_origin` (`return url_origin[0] in ('http', 'https', 'data') ...`), not a setter; gui_qt.py mentions the variable only in a comment (`:101`). The only assignment in the repo is `tools/probe_qt.py:444`.] That variable is the place
where Chromium switches would go. The switches are UNVERIFIED for this Qt build.

**Class F. Browser engine and browser harnesses.**
Chromium inside Qt WebEngine (row 36), and the harnesses from the inventory: Browser Use,
Browser Harness, Windows Harness (`ARCHEUS_V2_ASSISTANT_LAYER.md:83`; no register row, see section 1).
Candidate Chromium switches, all UNVERIFIED on this build: `--disable-background-networking`,
`--disable-component-update`, `--metrics-recording-only`, `--no-pings`, `--disable-sync`. These
need to be read against the pinned Qt WebEngine build. Browser Use and Browser Harness are
named as telemetry-on in `ARCHEUS_V2_ASSISTANT_LAYER.md:83` and in the research note
`docs/research/2026-10-external-research.md:266` (tagged [S]). The switch names are not in the
repo and were not read. The network proof for this class is the same as section 4.

## 4. Network proof

### 4.1 Setup: a quiet machine

- Run on the owner's Windows machine, or the bench machine named in PV-1. Check load first, as
  the CLAUDE.md heavy-process rule requires: CPU load, free RAM, and what else is running.
- Record a baseline: 120 s with the component not running. Any background traffic seen in the
  baseline is noted, and the component's connections are read against it.
- Close other network users. A browser with open tabs is a source of noise.
- The component runs from a clean venv or a clean folder. Its model files are copied in from the
  pinned hashes (section 3.1 step 1).

### 4.2 Capture tools, and what each one can prove without admin

| Tool | Admin | What it sees | Limit |
|---|---|---|---|
| `Get-NetTCPConnection` in PowerShell, polled every 250 ms, filtered to the component's process tree | no | TCP connections with `OwningProcess`, remote address and port | Misses UDP, and any connection that opens and closes between two polls. Triage only. |
| `Get-DnsClientCache` read at the end of the run | no | Names the machine resolved | Cache only. Says that a name was looked up, not which process did it. |
| `pktmon start --capture` then `pktmon stop`, converted with `pktmon etl2txt` | yes | Every packet, including UDP and DNS, with process where available | Needs an elevated shell on the owner's machine. Raw output has machine identifiers and stays out of the repo. UNVERIFIED on this build. |
| `netsh trace start capture=yes` | yes | Packet capture, older tool | Same limits as pktmon. Use only if pktmon is missing. |

Non-admin polling cannot prove zero telemetry. It can only prove a fail (one connection is enough).
A pass needs the elevated capture. This is the reason for owner question Q1 in section 6.

### 4.3 Browser class

Capture the browser's own requests with the browser's network log, run in a background window
under the `--profile research` rule of `CLAUDE.md` (the browser tools section), and with no
account signed in. The process-level poll in 4.2 still runs alongside it, because Chromium
starts helper processes that the browser log does not show.

### 4.4 Run plan and duration

Per component, one run in four parts. Each part is timed and listed in the evidence file.

1. Load: start the component, wait until it reports ready. Duration: under 5 minutes for the
   STT, VAD and TTS classes. Models are already on disk.
2. Use: a fixed script. Three utterances for STT, three sentences for TTS, a short SPA session
   for the browser class. Each item is named by its hash, not its content.
3. Idle: 10 minutes with the component open and nothing sent. (see PV-14 proof procedure, Open design gaps r70-1)
4. Stop: close the component and wait 30 s for any exit-time call.

Total: about 20 minutes for one speech component, including setup. The idle window for the wake
word (class D) is longer. Q5 in section 6 asks for it.

Sample size rule: 10 to 20 items per test clip, as in the PV-1 plan (`docs/research/2026-12-pv1-benchmark-gate-plan.md`, §5 steps 9 and 10).
Time the first sample, then state the estimated full duration and the PIDs before the full run,
as that plan's step 10 requires.

### 4.5 Pass and fail

- Pass: zero non-loopback connections and zero DNS queries from the component's process tree,
  outside the declared download step, in all four parts.
- Fail: any other connection or query. The fail is recorded with the destination class (for
  example "public IPv4, port 443"), not with personal data. The component is not adopted for
  this version and config. A version or config change reopens the check.
- An offline run is a second, optional check: the same script with outbound traffic blocked by
  an elevated firewall rule. The component should still work. It is the offline proof that
  V2:269 asks for. It is not a telemetry proof on its own.

## 5. Evidence record

Where: `docs/research/pv14-evidence/` (new folder, one file per component, version and config).
Name pattern: `<component>-<version>-<yyyy-mm-dd>.json`.

Contents of the JSON:
- `component`, `version`, `source_commit` or wheel SHA-256, `model_sha256` list, and the
  `download_urls` declared before the run.
- `config`: the switches set, each with the pinned source file:line that defines it, and the
  environment the process had at start (read-back, section 3.2).
- `static_scan`: counts of hits per term, with file paths inside the package.
- `capture`: tool and version, admin yes or no, the start and end time, the four part durations,
  and per part the counts of connections and DNS names, grouped by destination class.
- `raw_capture_sha256`: the hash of the raw capture file. The raw file stays outside the repo,
  kept by the owner, because it holds machine identifiers.
- `verdict`: pass, fail or not measured, and the list of declared exceptions (for example the
  Porcupine key check).

The reviewer re-checks in two steps. First, the JSON is read and each verdict is checked against
its counts. Second, if the owner gives the raw file, its hash must match `raw_capture_sha256`.
No network access is needed for either step. A checker script would be a later card and is not
written here.

The record is a dated file, like the other research notes in `docs/research/`. It is not a
commit of captured data. Nothing from a capture goes into git.

## 6. Owner questions

Each question has one recommendation. Questions already open elsewhere are cited, not repeated:
- XR-9 option (a) or (b): `docs/research/2026-12-v2-owner-decisions-index.md:42`.
- Whether a bench install counts as adoption under XR-9: `docs/research/2026-12-xr9-telemetry-gate-design-note.md` §4, closing "Open point".
- Whether the XR-9 gate applies to each voice engine: `docs/research/2026-12-v2-owner-decisions-index.md:372` (PV2R-Q2).
- The telemetry rows for the exact browser version: `docs/research/2026-12-v2-owner-decisions-index.md:308` (PV7-Q10).
- A2 acceptance has no telemetry line: `docs/research/2026-12-v2-owner-decisions-index.md:473` (C10).

New questions:

- **Q1. Is an elevated capture required for a pass?** Recommendation: yes. Non-admin polling
  (section 4.2) can be used to find a fail, but a pass needs pktmon or netsh on the owner's machine,
  because polling misses UDP and short connections.
- **Q2. Does any non-loopback DNS query or connection count, whatever its purpose?** Recommendation:
  yes. The rule in section 2 stays mechanical. A reviewer does not judge intent.
- **Q3. Is the Windows online speech setting allowed on for a TTS component?** Recommendation: no.
  Use local voices only, and record the setting as off, unless the capture for that setting passes.
- **Q4. Is a one-time offline run (outbound blocked) required, on top of the telemetry proof?**
  Recommendation: yes, for the first component only. It is the V2:269 offline proof, and it costs
  one extra run.
- **Q5. What idle window applies to an always-on component?** Recommendation: 60 minutes of idle,
  for the wake word class only (PV-21). Other classes keep 10 minutes.
- **Q6. Is the Porcupine AccessKey call an allowed exception?** Recommendation: allow it as a
  declared exception in the record, only if PV-21 reopens. Do not allow it silently. Nothing is
  decided now, because PV-21 is deferred.
- **Q7. Where does the raw capture live?** Recommendation: outside the repo, kept by the owner,
  with only its SHA-256 in the JSON record. Raw captures hold machine identifiers.

## 7. Reuse in V1 (read only, nothing changed)

- `claude_sessions/config.py:1570-1600`: `otel_env`, a pure env mapping with a test-friendly
  contract. The launcher shape in 3.2 copies it.
- `archeus/node/mxc.py:168-171`: policy fields for egress deny and telemetry off. Pattern from
  superseded code (MXC schema, ADR-0054). Not reused as code.
- `archeus/node/mxc.py:243-244`, `:264-266`: read-back validator, refuses any other value. Pattern
  from superseded code (MXC schema, ADR-0054). The read-back idea in section 5 is taken from the
  live launcher hook at `archeus/node/local.py:459-493` instead.
- `archeus/node/local.py:374`: `egress='deny'` passed to the MXC policy compiler. MXC wiring, a
  superseded mechanism; the egress principle stays (ADR-0054.md:46). Not enforced for
  speech or browser processes (see 3.2).
- `archeus/node/broker.py:69`: `BROKER_DISPATCH_ENABLED = False`. The broker address check
  (`broker.py:214`) does not see speech or browser traffic, so it is not reused.
- `tools/probe_hotkey.py:1-3`: a stdlib-only Windows probe whose docstring states "no audio, no
  network". The shape (stdlib, one file, run by hand) is the model for a PV-14 capture script.
- `tools/check_wheel.py:1-12`: a built-artefact check. Its rule (check the wheel, not the source)
  is the static pre-scan rule in 3.1.
- `claude_sessions/gui_qt.py:72` and `tools/probe_qt.py:443-446`: the only place the repo sets
  `QTWEBENGINE_CHROMIUM_FLAGS`. Chromium switches would go here. [STALE at bfff19d9, 2026-12-11 (fyq1435): `claude_sessions/gui_qt.py:72` does not set the variable; the only assignment in the repo is `tools/probe_qt.py:444`, and `gui_qt.py:101` is a comment.]
- `claude_sessions/netsafe.py`: a redirect guard for HTTP clients. It refuses cross-origin redirects
  and does not see outbound telemetry from third-party processes. Not reused for the proof.

## 8. Out of scope

- Any product code, tests, or capture script. This note writes none.
- The STT quality benchmark, latency and the hardware matrix: PV-1 (`docs/research/2026-12-pv1-benchmark-gate-plan.md`).
- Licence questions for every component: the licence register (`docs/research/2026-12-v2-licence-register.md`).
  The Parakeet, Piper, espeak-ng and Silero conflicts are there, not here.
- Skill trust (XR-3), execution context (XR-1), the request-level browser boundary (XR-2), and the
  desktop capability word (XR-6). Each has its own note.
- The native MXC backend and PV-20 (blocked, `tools/pv20_mxc/README.md`).
- Claude Code's own OpenTelemetry export (`claude_sessions/config.py:1570-1600`). It is not a V2
  component, and it is turned on by the owner, not adopted.
- Updating the V2 document, the register or the owner index. Those are other cards.
- Whether Windows Defender or SmartScreen call home. Not a V2 component.

## 9. Sizing for the first component

"First component" means the STT engine and its VAD together. PV-2 needs both
(`ARCHEUS_V2_ASSISTANT_LAYER.md:481`). The engine is not chosen yet, because PV-1 is
in progress. The sizing assumes one Python engine (class A), one Windows machine, a clean venv,
and an elevated capture allowed (Q1).

| Scale | Hours | What it covers |
|---|---|---|
| low | 4 | Pin, static scan, one launcher with the switches, one 20-minute capture run, JSON record |
| likely | 8 | As low, plus an offline run (Q4), a second run to repeat the result, and a short note on what the pinned source showed |
| high | 16 | As likely, plus a browser-side check if the engine uses SPA VAD (class B), and a repeat after a version change |

Not included: the checker script (a later card), the licence check, and the PV-1 benchmark.

## 10. What could not be verified

- No vendor source was read. Every switch named in section 3 is UNVERIFIED.
- No capture was run. No component was installed.
- Whether pktmon is present and works on the owner's Windows 11 build is UNVERIFIED.
- Whether `Get-NetTCPConnection` runs without admin on this build is UNVERIFIED. It is expected to,
  and the bench must confirm it.
- Whether the Windows speech privacy setting exists under the path that memory suggests is UNVERIFIED.
- The Qt and Chromium switches in class E and F are UNVERIFIED for the Qt build the repo would ship.
- The raw research claim that these four projects are telemetry-on is quoted from
  `docs/research/2026-10-external-research.md:266` and the table row at `:304` (tag [S]). It was not re-checked.
- The A0a bench harness is not in the repo (XR-9 note §3.2).
  This note does not create it.
