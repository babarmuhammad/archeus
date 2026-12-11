# V2 PV-14 telemetry-off proof procedure, per STT engine

Card fyq1094. Phase A0, kind docs. Base 80673b5a (staging head).
Research and docs only. No code, no test run, no install, no download, no network access, no web reading.
Every repo fact cites a file (with line where known). Anything the repo does not record is marked UNKNOWN.
Vendor switches named here come from general knowledge and are marked UNVERIFIED: they are hypotheses for
the bench to test against the pinned source, not facts.

Scope: the engines in `tools/v2_research/requirements-a0a.txt` (faster-whisper 1.2.1 with ctranslate2 4.9.2,
whisper.cpp) and sherpa-onnx 2.0.3, which stays a candidate (`docs/research/2026-12-v2-a0a-survey.md:39-50`).
Silero VAD, webrtcvad, TTS, wake word and the Qt shell are PV-14 classes B to F of
`docs/research/2026-12-pv14-telemetry-off-verification-design-note.md` (section 3.3) and are not repeated here.

## 0. What the no-network guard already gives, and where it stops

Source: `tools/v2_research/a0a_bench.py` (`--no-network`, class `NoNetworkGuard` at :41-75, `OFFLINE_ENV` at :36),
tests in `tests/v2_research/test_a0a_netguard.py` (9 tests, fake adapters only; triage in
`D:\Archeus\.collab\runs\triage-fyq1092.md`).
  > Correction 2026-12-07 (fyq1100): the file now has 20 collected tests (9 original, 11 added by fyq1097: one per hook
  > parametrised over 10 hooks, plus restore-after-exception). Triage: `D:\Archeus\.collab\runs\triage-fyq1097.md`.

What it does:
- Sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` before any engine import (`a0a_bench.py:36`, `:591`).
  > Correction 2026-12-07 (fyq1100): the env is set in `main()` at `a0a_bench.py:601-602`, after the guard object is
  > created (`:600`) and before `_run` (`:605`). `:36` is still the constant. Engine imports are lazy (`:129`, `:163`),
  > so they run after the env is set; see G5 for the one path that could import earlier.
- Patches `socket.socket.connect`, `socket.socket.connect_ex`, `socket.create_connection` and `socket.getaddrinfo`
  (:52-70). Each call is refused and recorded in the attempts list.
  > Correction 2026-12-07 (fyq1100): the guard now hooks ten functions, a table in `_hooks` at `a0a_bench.py:52-66`
  > (class `NoNetworkGuard` at `:41-86`). Hooked calls: `socket.socket.connect`, `socket.socket.connect_ex`,
  > `socket.socket.sendto`, `socket.socket.sendmsg` (absent on Windows: added on enter, deleted on exit),
  > `socket.create_connection`, `socket.getaddrinfo`, `socket.gethostbyname`, `socket.gethostbyname_ex`,
  > `socket.gethostbyaddr`, `socket.getnameinfo`. Each is restored on exit, also on exception.
- Writes `{"no_network": {env, attempts, limits}}` as the last line of the results (`:602-605`). Any attempt fails
  the run with exit 1, even if the engine swallows the error (triage-fyq1092, row 4).
- Gives the whisper.cpp child the same env (`:199`, only when `no_network` is set).
  > Correction 2026-12-07 (fyq1100): now `a0a_bench.py:210`.
- Names two limits in the results (`:38-39`, `:603`): `subprocess not covered: use an OS firewall rule` (whisper.cpp)
  and `native code that calls the OS socket API directly is not covered`.
  > Correction 2026-12-07 (fyq1100): the subprocess limit text changed (fyq1097) to `subprocess not covered: use an OS
  > firewall rule; offline env passed to the child but not proven to switch off its network` (`a0a_bench.py:37`, results
  > written at `:613-615`). The native limit text is unchanged (`:38`).

Gaps found while reading the code for this card (not fixed here; they belong to a later bench card):

- G1. The child env is not a proven switch for whisper.cpp. `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are
  Hugging Face Python-library variables. The repo does not say that whisper.cpp reads either of them
  (UNKNOWN). So the env on the child is advisory only; the control for the binary is the firewall rule (section 3, layer L4).
  > Correction 2026-12-07 (fyq1100): still open and still UNKNOWN. The limit text now says so in the results
  > (`a0a_bench.py:37`), and the test that pins it is `tests/v2_research/test_a0a_netguard.py:170`. Behaviour unchanged:
  > the env is still set on the child (`:210`).
- G2. The guard hooks four functions. `socket.gethostbyname`, `gethostbyaddr`, `getnameinfo` and
  `socket.sendto` (UDP without connect, which is how a DNS query can leave) are not hooked. A DNS query made
  that way would not be in the attempts list. Adding these hooks is a bench card; until then the guard is not a pass.
  > Correction 2026-12-07 (fyq1100): CLOSED by fyq1097 (merged into staging head `8427c558`; the code commit is
  > `2712d507`). The hooks are listed in section 0 above: `sendto`, `sendmsg`, `gethostbyname`, `gethostbyname_ex`,
  > `gethostbyaddr`, `getnameinfo` are now refused and recorded as well. G3 still applies, so the guard stays
  > fast-check evidence and L5 remains the pass.
- G3. The guard is run-time evidence in one Python process. It is not a capture. It cannot see other
  processes, native code using the OS socket API directly, or traffic that opens and closes without going through
  these Python functions.
  > Correction 2026-12-07 (fyq1100): still true as stated, and it is the reason L5 stays mandatory.
- G4. `sherpa_onnx` is a stub (`a0a_bench.py:255-256`, owner run sheet `docs/research/2026-12-v2-a0a-owner-run-sheet.md:281`).
  No run path exists, so no sherpa network behaviour can be observed with the current bench.
  > Correction 2026-12-07 (fyq1100): stub still present at `a0a_bench.py:277-285` (`_stream_stub` and the
  > `sherpa_onnx` adapter at `:224`). Line refs in the run sheet are not re-checked here.
- G5. A module that binds a socket function before the guard starts keeps the real function. The guard replaces
  module attributes (`setattr(socket, name, ...)`, `a0a_bench.py:74-76`). A `from socket import gethostbyname` (or
  `getaddrinfo`, `gethostbyaddr`, `getnameinfo`, `gethostbyname_ex`) executed before `NoNetworkGuard.__enter__`
  holds the original function, and calls to it are not recorded. Found in triage-fyq1097; not fixed here.
  Reach, from the code (fyq1100, read only):
  - The guard is entered in `main()` at `a0a_bench.py:600-604` (`guard = NoNetworkGuard()`, `with guard:`), after the
    module-level imports at `:7-19`, which are stdlib only (`socket` at `:12`). `ENGINES` (`:228`) holds functions, not modules.
  - Engine packages are imported lazily, inside the guard: `from faster_whisper import WhisperModel` at `:129`
    (in `_fw_model`), `import psutil` at `:163` (in `_watch`). Both run from `_run` at `:623`, inside the `with` block.
    A module imported there gets the hooked attributes, so `from socket import gethostbyname` inside it is covered.
  - So for the bench CLI (`__main__` at `:665-666` calls `main()`), no engine module is imported before the guard starts.
    The bypass cannot apply to an engine module imported by the bench. It can apply to any module imported before `main()`
    runs in the same process: a caller or test that imports `faster_whisper`, `ctranslate2` or another helper first, then calls `main()`.
  - Which names the bypass really reaches: `create_connection` pre-bound is still refused, because the real
    `create_connection` looks up `getaddrinfo` in the `socket` module at call time and gets the hook. The uncovered names
    are the ones that do not go through a hooked Python call: `getaddrinfo` if pre-bound, `gethostbyname`,
    `gethostbyname_ex`, `gethostbyaddr`, `getnameinfo`. The same class of gap applies to `_socket` used directly (not
    hooked, not tested).
  - Whether faster-whisper, ctranslate2 or huggingface_hub bind any of these at import time: UNKNOWN (packages not
    installed here, no network, no read of the pinned source). This is the check for the owner bench step (section 8, step 4).
  - Not a pass-blocker by itself: L5 (the packet log for the whole tree) does not depend on Python bindings.
  > Correction 2026-12-07 (fyq1167): G5 CLOSED by the commit with the subject `A0a bench: rebind pre-bound socket functions in NoNetworkGuard` (branch pv20-fyq1167, not yet merged). On enter the guard also swaps every module attribute in `sys.modules` whose value IS one of the six original socket functions (`create_connection`, `getaddrinfo`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr`, `getnameinfo`) and puts each back on exit, also on exception (`a0a_bench.py`, `_rebind_modules`). A module whose attribute cannot be set is skipped and named in the limits text (`UNHOOKED_LIMIT`). Still open: a reference held in a closure, a class attribute or a local variable is not caught. G3 and the L5 capture stay the pass. Whether faster-whisper, ctranslate2 or huggingface_hub bind any of these names at import is still UNKNOWN (checklist step 4).

## 1. Known network paths per engine

Facts cite the repo. UNKNOWN means no repo file records the path.

| Engine (pin) | Path | Status | Source |
|---|---|---|---|
| faster-whisper 1.2.1 (pure Python, `py3-none-any`) | Loads Whisper weights by name and fetches CTranslate2 weights from the Hugging Face Hub | KNOWN (vendor claim) | `docs/research/2026-12-v2-a0a-survey.md:13` (S27, S40) |
| faster-whisper 1.2.1 | Hub metadata or revision checks at load, even with a local folder | UNKNOWN | none in repo |
| faster-whisper 1.2.1 | Update check, crash report, usage telemetry | UNKNOWN (none recorded) | none in repo; the XR-9 channel list is the rule (`docs/research/2026-12-xr9-telemetry-gate-design-note.md:41-59`) |
| ctranslate2 4.9.2 (native, cp310 win_amd64 wheel) | Any runtime or install-time network call | UNKNOWN | `tools/v2_research/requirements-a0a.txt:3`; wheel `docs/research/2026-12-v2-py310-wheels-check.md` |
| whisper.cpp (binary from GitHub release b5907, ggml model file) | Binary is a local executable; the bench never downloads a model and never searches PATH | KNOWN (bench rule) | `tools/v2_research/a0a_bench.py:221-226`, `:178-187`; run sheet `:104-106` |
| whisper.cpp | Runtime network call (none expected for a local ggml file) | UNKNOWN | none in repo |
| whisper.cpp | Release download of the Windows zip (owner step, inbound only) | KNOWN | `docs/research/2026-12-v2-a0a-owner-run-sheet.md:156-167`; survey `:22` |
| sherpa-onnx 2.0.3 (cp310 win_amd64 wheel) | Pretrained model download (Parakeet ONNX files from a model host) | UNKNOWN for the download host; Parakeet model card is on Hugging Face | `docs/research/2026-12-v2-a0a-survey.md:39-50`; `docs/research/2026-12-parakeet-licence-check.md:17-18` (that is the licence reader, not the engine) |
| sherpa-onnx 2.0.3 | Runtime call, update check, telemetry | UNKNOWN | none in repo; adapter is a stub (`a0a_bench.py:255-256`) |
| onnxruntime | Pulled in by sherpa-onnx or not; any network call | UNKNOWN (not pinned; `requirements-a0a.txt:5` says it is not pinned for Python 3.10) | `tools/v2_research/requirements-a0a.txt:5` |
| pip install of any of the above (step 2 and 3 of the run sheet) | Reaches PyPI and GitHub (inbound, sends nothing about the user) | KNOWN | `docs/research/2026-12-v2-a0a-owner-run-sheet.md:107` |

Install-time traffic is not runtime traffic. The proof below is for the runtime. The install is a declared download
step, listed by URL before the capture starts (PV-14 note section 2, `docs/research/2026-12-pv14-telemetry-off-verification-design-note.md:40-54`).

## 2. Switches per engine

Each switch needs a file:line in the pinned source (PV-14 note 3.1 step 3). None is read yet.

| Engine | Switch | Status |
|---|---|---|
| faster-whisper, huggingface_hub | `HF_HUB_OFFLINE=1` (set by the bench) | UNVERIFIED that the pinned hub client reads it. Set in `a0a_bench.py:36`. The bench comment says it is set before import; that is all the repo records. |
| faster-whisper, huggingface_hub | `HF_HUB_DISABLE_TELEMETRY=1` | UNVERIFIED (PV-14 note 3.3 names it as a likely candidate, `pv14 note:103-110`). Not set by the bench today. |
| faster-whisper | Local model folder only (`--model` folder); bench refuses a model name that would download | KNOWN for the bench (`docs/research/2026-12-v2-a0a-owner-run-sheet.md:104`, `a0a_bench.py:165-166`) |
| faster-whisper | Options that disable any update check | UNKNOWN |
| ctranslate2 | Any switch | UNKNOWN |
| whisper.cpp | Child env `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` | Set by the bench; no effect proven (G1). Advisory only. |
| whisper.cpp | CLI flags `-m -f -t -l -np -otxt -of` | Upstream CLI flags, UNVERIFIED offline (`a0a_bench.py:221-222`). No network switch among them. |
| whisper.cpp | Local-only model and explicit binary path (no PATH search, no download) | KNOWN for the bench (`a0a_bench.py:221-226`) |
| sherpa-onnx | Any switch | UNKNOWN; no adapter to test |
| All Python engines | Python-level guard (section 0) | KNOWN, run-time only (G2, G3) |
| Correction 2026-12-07 (fyq1100) | G2 closed by fyq1097 (section 0); G5 added (module bound before the guard) | Guard still fast check only (G3, G5) |
| Correction 2026-12-07 (fyq1167) | G5 closed: module attributes that hold an original socket function are swapped on enter and restored on exit (commit subject `A0a bench: rebind pre-bound socket functions in NoNetworkGuard`) | Still open: closures, class attributes and locals are not caught; a module attribute that cannot be set is named in the limits text. G3 and L5 stay the pass |
| All engines | OS firewall rule per program path (layer L4) | Not a switch in the engine; it is the control that does not depend on the engine |

## 3. How each is proven on the owner's machine

Layers, applied in this order. A pass needs layers L1, L2, L3 and L5, plus L4 for any child process (whisper.cpp).
The pass rule is the PV-14 note rule: zero non-loopback connections and zero DNS queries from the component's
process tree, outside the declared install and model-download steps (PV-14 note section 2 and 4.5).

- **L1. Pin and static scan.** Record the wheel SHA-256 (ctranslate2, faster-whisper), the whisper.cpp
  binary SHA-256 from the release zip and the ggml model SHA-256 (already pinned in the run sheet at `:187`,
  checked locally, not against the hub, `:190`). Scan the installed package and the model folder for URLs and
  telemetry, update and crash terms (PV-14 note 3.1 step 2, XR-9 grep list). Evidence, not proof.
- **L2. Configuration proof.** The launcher writes the effective environment to the evidence file before the
  engine starts, and reads it back (PV-14 note 3.2, `archeus/node/local.py:459-493` pattern). The record holds
  the env the process had, not the env the launcher meant to set.
- **L3. In-process guard.** `a0a_bench.py --no-network` with the attempts list. Pass needs `attempts: []` and
  exit 0. Known limits: G2, G3. A non-empty list is a fail for this version and config.
  > Correction 2026-12-07 (fyq1100): G2 closed (fyq1097); G5 added. Known limits now G3 and G5. The guard is still not a pass by itself (L5).
- **L4. Child process (whisper.cpp; any sherpa child).** OS firewall rule for the exact program path, outbound,
  block, added before the run and removed after it. Owner runs it in an elevated PowerShell, one session, owner present
  (owner-answers `:45` item 9 accepts a one-time owner admin step; r59:53 fixes one session at a time).
  Commands (placeholders, the owner fills the path on the owner machine; nothing here is run):
  - add: `New-NetFirewallRule -DisplayName "pv14-block-<engine>" -Direction Outbound -Program "<full path to the engine .exe>" -Action Block -Profile Any`
  - remove: `Remove-NetFirewallRule -DisplayName "pv14-block-<engine>"`
  - log: `Set-NetFirewallProfile -Profile Domain,Public,Private -LogBlocked True` before the run, and back to the value read before (`Get-NetFirewallProfile` read first). Blocked attempts go to the firewall log file (default path under the Windows Firewall log folder; UNVERIFIED on this build).
  - Pass for L4: the engine finishes the transcription with the rule in place (proves the local path works offline), and the firewall log holds zero blocked lines for the program path. Any blocked line is a fail: the child tried to leave.
  - Fallback if the log is off or unreadable: L5 is the only proof for the child.
- **L5. Packet or connection log for the whole tree.** `pktmon start --capture` and `pktmon stop`, converted with
  `pktmon etl2txt`, elevated, owner present (PV-14 note 4.2, `pv14 note:174-185`). Captures UDP and DNS, which
  polling does not. Raw output holds machine identifiers and stays outside the repo (PV-14 note 5). `netsh trace` only if pktmon is missing.
  Non-admin `Get-NetTCPConnection` polling (250 ms) is triage only: it can prove a fail, never a pass.
- **L6. Idle and load timing.** The PV-14 note 4.4 run plan: load under 5 minutes, use (3 utterances for STT), idle 10 minutes,
  stop with 30 s wait. About 20 minutes per speech component. Each part is timed in the evidence file.
- **L7. Offline run (optional second run, Q4).** Same script with the L4 rule in place for every engine program path,
  plus the bench `--no-network` run. The component must still produce the transcript. It is an offline proof, not a telemetry proof (PV-14 note 4.5).

Machine and sequence rules (from the repo):
- One capture session at a time, owner present (owner-answers `:53`).
- Re-run on each pin change (owner-answers `:53`); a version or config change reopens the check (PV-14 note 4.5).
- Heavy runs: CPU and RAM check first, testlock, one engine at a time (CLAUDE.md heavy-process rule; run sheet section 2.2).
- Model fetch only through `tools/v2_research/a0a_fetch.py --models` with approval `A-A0A-1206b` (run sheet `:195-199`). The fetch itself is outside the capture window; its URLs are the declared download list.

Per engine, what the proof looks like:

- **faster-whisper + ctranslate2.** L1 (wheel hashes, model folder hashes), L2 (HF offline env read-back, and the switch
  list once read from the pinned hub client: UNVERIFIED), L3 (bench `--no-network`, faster-whisper batch and stream), L5 (the Python process tree, which is the only child-free path), L6, L7.
  No L4 unless the engine starts a child. Guard G2 is the gap: L5 must cover UDP and DNS.
  > Correction 2026-12-07 (fyq1100): G2 is closed in the guard (UDP sends and name lookups are now hooked). L5 still
  > must cover UDP and DNS, because the guard only sees this Python process.
- **whisper.cpp.** L1 (binary and ggml hashes, release zip hash checked by the owner, `run sheet :156-167`), L2 (the child env is advisory, G1; record it anyway),
  L3 (the parent Python process only, with the child not seen), L4 (firewall rule on the whisper.cpp .exe, mandatory), L5 (whole tree), L6, L7.
  whisper.cpp is the only engine that needs L4, and it is the one with a named limit in the bench.
- **sherpa-onnx (candidate, not runnable).** No proof can be run: the adapter is a stub. Its procedure is the same
  layers (L1 to L7), with L1 covering the model files and the download host (UNKNOWN today). Do not spend capture time on it
  until an adapter exists and the candidate survives PV-1 ranking.

## 4. What the evidence file must contain

One JSON per engine, version and config, at `docs/research/pv14-evidence/<engine>-<version>-<yyyy-mm-dd>.json`
(PV-14 note section 5). Fields, with the engine-specific additions:

- `component`, `version`, `wheel_sha256` (or binary sha256), `model_sha256` list.
- `download_urls`: every URL declared before the run (model fetch, pip, GitHub zip), with the approval id.
- `config`: each switch, its pinned source file:line (or "UNVERIFIED"), the env read back at start (L2).
- `guard`: `a0a_bench` `no_network` block copied from the results file: `env`, `attempts`, `limits`, exit code (L3).
- `firewall`: rule display name, program path hash (not the path), added and removed times, `LogBlocked` value before and after, count of blocked lines for the program (L4). Empty for faster-whisper.
- `static_scan`: hit counts per term with the package file paths (L1).
- `capture`: tool, tool version, admin yes or no, start and end, part durations (load, use, idle, stop, L6), counts of connections and DNS names per destination class, no addresses.
- `offline_run`: yes or no, exit code, transcript produced yes or no (L7).
- `machine_class`: Windows build and CPU class only, no host name, no user name (owner-answers `:53`, "machine class only").
- `raw_capture_sha256`: hash of the raw pktmon file, which the owner keeps outside the repo (PV-14 note 5, Q7).
- `owner_present`: yes or no. `verdict`: pass, fail or not measured, with declared exceptions listed.

The record is dated and tracked. Raw captures and anything with machine identifiers are not committed.

## 5. Which of Q1 to Q7 each step answers, and what is still open

Matched by content, not by number (the r59 mapping draft `D:\Archeus\.collab\runs\pv14-r59-mapping-draft.md` says the r59
numbers do not match the note numbers; this section uses the note's questions at `pv14 note:248-276`).

| Q (PV-14 note 6) | Steps that answer it or depend on it | Status after this procedure |
|---|---|---|
| Q1 elevated capture required | L4 and L5 need admin (firewall rule, pktmon). The procedure assumes the owner runs them. | Procedure is written for "yes". Owner ruling still needed. r59:53 does not say it. |
| Q2 any non-loopback DNS or connection counts | L3 (partial, G2), L5 covers DNS, L4 covers blocked attempts. The rule in section 3 counts every attempt as a fail. | Procedure follows "yes". Owner ruling still needed. |
| Correction 2026-12-07 (fyq1100) | Row above: G2 is closed by fyq1097; G3 and G5 still open for L3 | Owner ruling still needed. |
| Q3 Windows online speech setting on for TTS | Not an STT step. Out of this card's engine list. | Still open. Procedure does not cover TTS. |
| Q4 offline run on top of the telemetry proof | L7. One run for the first engine only, per the note recommendation. | Procedure has the step. Owner decision still needed. |
| Q5 idle window for an always-on component | L6 idle step is 10 minutes. The 60-minute wake-word window is not used here (no wake word engine in scope). | Still open for PV-21. |
| Q6 Porcupine AccessKey call | Not in scope (PV-21 deferred). | Still open. |
| Q7 raw capture location | Evidence section 4: raw outside the repo, owner keeps it, hash in the JSON. | Matches the note recommendation. Owner ruling still needed (r59:53 is silent on the raw file). |

Owner answers r59:53 ("capture on owner machine one session at a time with owner present; re-run on each pin change;
report in docs/research/ with machine class only") are used as the sequence and report rules above. They do not answer Q1 to Q7.

## 6. Owner questions, one recommendation each

- **O1. Admin for L4 and L5.** Allow a one-time owner-run elevated step (firewall rule, `LogBlocked` setting, pktmon) per capture session?
  Recommendation: yes, the owner runs it, one session, the rule and logging are restored after the run (matches `owner-answers-r59.md:45` item 9).
- **O2. Does a pass need L4 for the child process (whisper.cpp)?** Recommendation: yes, the firewall rule is the only control that does not depend on G1 (unproven env).
- **O3. Is the in-process guard evidence for the pass, or only a fast check?** Recommendation: fast check only; the pass is L5 (plus L4 for children). Adding the missing hooks (G2) is a bench card, not a precondition for this procedure.
  > Correction 2026-12-07 (fyq1100): G2 hooks were added by fyq1097, so the "bench card" part is moot. The answer is
  > unchanged: the guard is fast check only, and the pass is L5 (plus L4 for children).
- **O4. Which engine goes first?** Recommendation: faster-whisper with ctranslate2 4.9.2 (pinned in `requirements-a0a.txt:3`), because it has no child process and the bench guard already runs it. whisper.cpp second, with L4.
- **O5. sherpa-onnx: keep it in the proof plan now?** Recommendation: no capture time until the adapter exists and it survives the PV-1 ranking; the procedure above stays as the template.
- **O6. Pinned version for the proof.** The ctranslate2 pin is 4.9.2 in the requirements file and 4.9.1 in the licence register (`requirements-a0a.txt:3`, `docs/research/2026-12-v2-a0a-survey.md`). Recommendation: prove only the version the owner adopts (the requirements file says the owner picks one). Re-run on any change.
- **O7. Where the JSON lives.** Recommendation: `docs/research/pv14-evidence/` as PV-14 note section 5 says, one file per engine and version, with machine class only and no raw captures.
- **O8. Firewall logging change.** Recommendation: the owner turns `LogBlocked` on only for the capture window and restores the previous value; record both values in the evidence file.

## 7. What was not done

- No vendor source read, no web read, no install, no download, no engine run, no capture, no test run (docs-only card).
- No code change. The guard gaps G1 to G4 are recorded, not fixed.
  > Correction 2026-12-07 (fyq1100): G2 was fixed by fyq1097 (section 0). G1, G3, G4 stay open; G5 is recorded.
  > Still no code change in this card.
- Every switch in section 2 is UNVERIFIED until read from the pinned source.
- The firewall commands in section 3 are a procedure to be checked on the owner machine, not run here.

## 8. Owner-run checklist (one engine per session)

Added 2026-12-07 (fyq1100). Read it end to end before you start. Nothing in this section runs by itself: every block is
a command the owner types, in order, on his machine. Every command is PowerShell. Placeholders in `<angle brackets>`
are filled by the owner; no path or host name goes into the repo. Raw captures and anything with machine identifiers
stay in `<RAW_DIR>`, outside the repo.

Which engine: O4 recommends faster-whisper first. Its steps are the same list; the steps marked **[child only]** are
for whisper.cpp (the only engine with a child process) and are skipped for faster-whisper. Only one engine per session
(owner-answers r59:53).

Placeholders used below:
- `<PY>`: Python with the engine installed (the venv from run sheet section 2, for example under `_scratch\a0a-venv`).
- `<BENCH>`: full path to `tools\v2_research\a0a_bench.py` in the owner checkout.
- `<MANIFEST>`: the manifest file the run sheet names (`a0a_bench_manifest.jsonl`), in the same folder as its clips.
- `<MODEL>`: faster-whisper model folder, or whisper.cpp ggml file (already fetched under A-A0A-1206b).
- `<ENGINE_EXE>`: whisper.cpp CLI `.exe` full path (child only).
- `<THREADS>`: half the cores (the bench default).
- `<RAW_DIR>`: a folder outside the repo, for the raw capture and the firewall log copy.
- `<EVID>`: the evidence JSON path, `docs/research/pv14-evidence/<engine>-<version>-<yyyy-mm-dd>.json`.
- `<RULE>`: `pv14-block-<engine>`, for example `pv14-block-whisper-cpp`.

### 0. Preconditions: stop before step 1 if any is false

1. Owner is at the machine, and no other capture or bench run is going (`Get-Process pktmon, python -ErrorAction SilentlyContinue`).
2. The pin is fixed for the session (the version the owner adopts, O6). Any pin change means a new session.
3. The model fetch and pip installs are done before the capture window, and their URLs are in the evidence file (`download_urls`).
4. An elevated PowerShell is open for steps 6 to 9 (L4 and L5 need admin; O1). Steps 1 to 5 run in a normal window.

### 1. Hashes and pin (L1)

```powershell
Get-FileHash -Algorithm SHA256 "<wheel or binary path>"
Get-ChildItem "<MODEL>" -Recurse -File | Get-FileHash -Algorithm SHA256 | Format-Table Hash, Path
```

Look at: the hashes match the pin notes (`tools\v2_research\requirements-a0a.txt`, the run sheet model hash at `:187`).
Keep: the hash lines in the evidence file (`wheel_sha256` or `binary sha256`, `model_sha256`).
Stop if: a hash differs from the pin. Do not run the engine.

### 2. Static scan of the installed package (L1, evidence only)

```powershell
Select-String -Path "<PY folder>\Lib\site-packages\faster_whisper\*.py", "<PY folder>\Lib\site-packages\huggingface_hub\*.py" -Pattern "https?://|telemetry|update_check|crash" | Measure-Object | Select-Object Count
```

For whisper.cpp, scan the folder of `<ENGINE_EXE>` instead (`Select-String` on the release folder, binary files, count only).
Look at: hit counts per term and the package file paths. Hits are not a fail by themselves; they are reviewed against
section 2 switches.
Keep: `static_scan` counts in the evidence file. No file contents copied.

### 3. Machine check before any heavy run (CLAUDE.md rule)

```powershell
1..5 | ForEach-Object { (Get-CimInstance Win32_Processor).LoadPercentage; Start-Sleep -Seconds 2 }
Get-CimInstance Win32_OperatingSystem | Select-Object FreePhysicalMemory
Get-Process | Sort-Object CPU -Descending | Select-Object -First 8 Name, Id
```

Look at: the median of the five CPU samples under 60 %, free RAM above 4 GB (`FreePhysicalMemory` is in KB), and no
heavy process of ours still running.
Keep: the median and the RAM value, as `cpu_load_pct` for the endpoint run record.
Stop if: CPU median 60 % or more, RAM under 4 GB, or another run of ours is still up.

### 4. Import-binding check for Python engines (G5, static only)

```powershell
Select-String -Path "<PY folder>\Lib\site-packages\faster_whisper\*.py", "<PY folder>\Lib\site-packages\huggingface_hub\*.py" -Pattern "^\s*from socket import" | Select-Object Path, LineNumber, Line
```

Look at: any hit that binds `gethostbyname`, `getaddrinfo`, `gethostbyaddr`, `getnameinfo` or `gethostbyname_ex` at import
time. Any hit is recorded as a G5 note in the evidence file; it does not stop the run by itself, because L5 covers the
process. A hit inside a function body (not at module level) is not an import-time binding.
Skip for whisper.cpp (binary, no Python import).

### 5. Bench, in-process guard, no network (L3)

```powershell
$env:OMP_NUM_THREADS = "<THREADS>"
& "<PY>" "<BENCH>" --manifest "<MANIFEST>" --engine faster-whisper --model "<MODEL>" --threads <THREADS> --limit 10 --no-network --out "<RAW_DIR>\guard-fw-sample10.jsonl"
$LASTEXITCODE
Get-Content "<RAW_DIR>\guard-fw-sample10.jsonl" -Tail 1
```

For whisper.cpp, use `--engine whisper-cpp --model "<MODEL>" --whisper-cpp "<ENGINE_EXE>"` instead (the child env is set
by the bench, which is advisory only, G1).
Look at: exit code 0, and the last line `"no_network"` with `"attempts": []`. The `limits` list names the native limit
and, for whisper.cpp, the subprocess limit.
Keep: the last line (copy it into `guard` in the evidence file), and the exit code.
Stop if: exit code 1 or any attempt in the list. Record it, do not retry, go to step 10.
Note: 10 clips is the first sample (time it). The full set comes only after the owner says so.

### 6. [child only] Firewall: read the state, then set logging, then add the rule (L4)

```powershell
$prev = Get-NetFirewallProfile -Profile Domain, Public, Private | Select-Object Name, LogBlocked, LogFileName
$prev | Format-Table -AutoSize
$prev | Out-File -Encoding utf8 "<RAW_DIR>\firewall-before.txt"
Set-NetFirewallProfile -Profile Domain, Public, Private -LogBlocked True
New-NetFirewallRule -DisplayName "<RULE>" -Direction Outbound -Program "<ENGINE_EXE>" -Action Block -Profile Any
Get-NetFirewallRule -DisplayName "<RULE>" | Select-Object DisplayName, Enabled, Action
```

Look at: the saved `LogBlocked` value and `LogFileName` (the log path is UNVERIFIED on this build, so read it here, do
not assume it). The rule shows `Enabled True` and `Action Block`.
Keep: `firewall-before.txt` (outside the repo), and the rule name and program path hash (not the path) in the evidence file.
Stop if: `Get-NetFirewallProfile` fails, or the rule does not appear. Do not start the engine.

### 7. Start the connection capture (L5)

```powershell
pktmon filter remove
pktmon start --capture --pkt-size 0 --file-name "<RAW_DIR>\capture-<engine>-<yyyy-mm-dd>.etl"
Get-Date -Format o
```

The pktmon flags above are UNVERIFIED on this build: run `pktmon start --help` first and use the flags it prints.
Look at: `pktmon` reports the capture as started. Note the start time (`capture.start` in the evidence file).
Stop if: pktmon is missing or not elevated. Then the L5 proof is not available: record `capture: not measured` and stop
(the run is not a pass without L5, except as declared by the owner).

### 8. Run the engine, timed (L6) and, for whisper.cpp, with the rule in place (L4 pass test)

```powershell
$t0 = Get-Date
& "<PY>" "<BENCH>" --manifest "<MANIFEST>" --engine faster-whisper --model "<MODEL>" --threads <THREADS> --limit 3 --out "<RAW_DIR>\capture-run-fw.jsonl"
"load+use: $((Get-Date) - $t0)"
```

Use the same command for whisper.cpp with `--engine whisper-cpp ... --whisper-cpp "<ENGINE_EXE>"`. This is the run
without `--no-network`, with the configuration as shipped (the env the launcher sets), so the capture measures the normal
config. (see Open design gaps r70-3) Note: `--limit 3` is the L6 use step (3 utterances, PV-14 note 4.4).
Then idle for 10 minutes (`Start-Sleep -Seconds 600` is fine here; it is a wait, not a job), and stop the engine with
its 30 s wait by letting the bench process exit. (see Open design gaps r70-1)
Look at: the transcript written to `capture-run-fw.jsonl` has text (the component still works); `exit 0`; the timer in
seconds for load, use, idle and stop (L6, each part timed in the evidence file).
For whisper.cpp: the run must finish with the rule in place. A finished transcript with the rule in place proves the
local path works offline. Any firewall log line for `<ENGINE_EXE>` is a fail (step 9).
Stop if: the run hangs past the bench cap (900 s, `WHISPER_CPP_TIMEOUT_S`) or the CPU goes above 60 %. Kill only the PIDs
you started (`Get-Process python, <engine exe name>`), then go to step 9.

### 9. Stop the capture, read the child log, remove the rule, restore logging (L4, L5)

```powershell
pktmon stop
pktmon etl2txt "<RAW_DIR>\capture-<engine>-<yyyy-mm-dd>.etl" --out "<RAW_DIR>\capture-<engine>-<yyyy-mm-dd>.txt"
Get-FileHash -Algorithm SHA256 "<RAW_DIR>\capture-<engine>-<yyyy-mm-dd>.etl"
```

Then, [child only]:

```powershell
Select-String -Path "<LogFileName from step 6>" -Pattern "<ENGINE_EXE full path>" -SimpleMatch | Measure-Object | Select-Object Count
Remove-NetFirewallRule -DisplayName "<RULE>"
$prev | ForEach-Object { Set-NetFirewallProfile -Profile $_.Name -LogBlocked $_.LogBlocked }
Get-NetFirewallProfile -Profile Domain, Public, Private | Select-Object Name, LogBlocked
```

The `Select-String` count is the blocked lines for the program path (L4). The log path must be the one read in step 6;
if the log is off or unreadable, L4 is not measured and L5 is the only proof for the child. (see Open design gaps r70-2)
The last command shows the restored values: they must equal the `$prev` values from step 6.
Look at: `pktmon` text in `<RAW_DIR>`: count DNS queries and count traffic to non-loopback destinations (loopback is
127.0.0.0/8 and ::1). Record only counts per class: DNS names count, destinations by class (loopback, LAN, other).
No addresses or names go into the evidence file.
Keep: the `.etl` and `.txt` (outside the repo), the raw hash, the firewall log copy (outside the repo),
`firewall-before.txt`.
Pass rule: zero non-loopback connections, zero DNS queries from the component, zero blocked lines for the program
path (child only). Anything else is a fail, recorded as `verdict: fail` with the count.

### 10. Fill the evidence file (section 4) and stop

Write `<EVID>` with the fields of section 4: component, version, hashes, download_urls with the approval id, config
(switch, source line or UNVERIFIED, env read back), guard (the step 5 last line), firewall (step 6 and 9, child only),
static_scan, capture (step 7 to 9 times and counts), offline_run (`no` unless step 11), machine_class (Windows build and
CPU class only), raw_capture_sha256, owner_present, verdict (pass, fail or not measured, with exceptions).
Commit the JSON only (no raw files, no host or user names, no paths): a separate card or round commits it, not this checklist.

Stop rules for the whole session (the run ends here, whatever step it is on):
- Any non-loopback connection, DNS query or blocked line from the component: record it as fail, do not retry in the same
  session, the owner decides the next step.
- Any bench `attempts` entry: fail for this version and config (section 3, L3).
- The pin changes, the machine changes, or a second engine is about to start: end the session. Re-run on the new pin
  (owner-answers r59:53).
- The owner leaves the machine, or a process of ours is still running after step 9: stop, kill only our PIDs, report.
- Any firewall or logging setting differs from the `$prev` values after step 9: restore it first, then record it.

### 11. Optional offline run (L7, only if Q4 is answered yes)

Repeat steps 5 and 8 with the rule in place for every engine program path (child only), with `--no-network`. The
component must still produce the transcript. Record `offline_run: yes`, the exit code and `transcript: yes or no`.
It is an offline proof, not a telemetry proof (PV-14 note 4.5).

## G5 reach, read 2026-12-07 (fyq1105)

Question: does any engine dependency bind one of the ten hooked names (`connect`, `connect_ex`, `sendto`, `sendmsg`,
`create_connection`, `getaddrinfo`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr`, `getnameinfo`) at import time,
so that a later call bypasses `NoNetworkGuard`?

Method (read only, nothing installed or run): sources fetched from PyPI (`https://pypi.org/pypi/<name>/json` and the
file URLs listed there), User-Agent `archeus-research/0.1`, extracted to the scratch folder and read with grep.
Searches per tree: (a) `from socket import` (all forms), (b) module-level alias `X = socket.<name>` and any
`socket.<name>` or `socket.socket.<name>` reference, (c) `import *` from socket, (d) for compiled parts, the Windows
Winsock import string `ws2_32` in the PE files, (e) for hf-xet, the Rust crates in Cargo.toml and the network calls.
Versions: faster-whisper 1.2.1 and ctranslate2 4.9.2 as in the wheels check; the rest are the newest release that
installs on Python 3.10 (the wheels check names none of them): huggingface_hub 2.6.0, httpx2 2.14.0, httpcore2 2.14.0,
anyio 4.16.0, tokenizers 0.23.3, av 17.1.0 (19.0.2 needs Python >=3.12), onnxruntime 1.23.2 (the cp310 wheel,
required by faster-whisper's `onnxruntime<2,>=1.14`), hf-xet 1.8.0.

| package | version | names bound at import | file:line | source URL |
|---|---|---|---|---|
| faster-whisper | 1.2.1 | none | none found (no socket reference in the package). Its `av.open(input_file)` at `faster_whisper/audio.py:46` is a native path, see av | https://files.pythonhosted.org/packages/05/99/49ee85903dee060d9f08297b4a342e5e0bcfca2f027a07b4ee0a38ab13f9/faster_whisper-1.2.1-py3-none-any.whl |
| ctranslate2 | 4.9.2 | none | none found in `ctranslate2/*.py` (`__init__`, `extensions`, `logging`, `converters`, `specs`). Compiled `_ext.cp310-win_amd64.pyd` and `ctranslate2.dll`: no `ws2_32` import | https://files.pythonhosted.org/packages/78/e7/09adf62892f72c072653131f65dd6ceed177805816afe681fb5e13bf0725/ctranslate2-4.9.2-cp310-cp310-win_amd64.whl |
| huggingface_hub | 2.6.0 | none | none found. Module-level imports of the HTTP stack: `hf_api.py:37` (`import httpcore2`), `hf_api.py:38` and `utils/_http.py:33` (`import httpx2`). Call-time socket use: `httpcore2/_backends/sync.py:204` (`socket.create_connection(`, hooked, see httpcore2) | https://files.pythonhosted.org/packages/9a/b4/9d87161553cb75dcb73febe30cea671184d19270fed18ed45508f4a0f8fe/huggingface_hub-2.6.0.tar.gz |
| httpx2 | 2.14.0 | none | none found (`websockets/` only mentions the word, ASGI, no socket call) | https://files.pythonhosted.org/packages/e8/67/58353f1848b4ba568e1ec22ea1e0d8e039f0bca5fde7e2d1f07739fd83e7/httpx2-2.14.0.tar.gz |
| httpcore2 | 2.14.0 | none | none found. `import socket` at `_backends/sync.py:4` (attribute lookup, call time); `socket.create_connection(` at `sync.py:204` | https://files.pythonhosted.org/packages/30/ff/b53af1b49bb2cb5fa97c92215614b173ca5c1a99ded80e2d52f15a94fa6d/httpcore2-2.14.0.tar.gz |
| anyio | 4.16.0 | none | none of the ten. `from socket import AddressFamily, SocketKind, socket` at `_eventloop.py:18`, `_sockets.py:10`, `_backends/_asyncio.py:47`, `_backends/_trio.py:27`, `_core/_sockets.py:13`. Instance calls `raw_socket.connect` (`_asyncio.py:2958`, `:3012`) and `sendto`/`sendmsg` (`:1933`, `:1656`) | https://files.pythonhosted.org/packages/a1/98/7e457a3b014976887a050561955c0b76e1e7e2d6e27b78ecef2ef80518f2/anyio-4.16.0.tar.gz |
| tokenizers | 0.23.3 | none | none found in `py_src/tokenizers` (Python layer). Rust core not read | https://files.pythonhosted.org/packages/e0/7c/2cabb2174e772636683008f2c5621949b645da7d303c596589e84516a184/tokenizers-0.23.3.tar.gz |
| av | 17.1.0 | none | none found in the `.pyx`/`.py` tree. Native: ffmpeg behind `av.open` (see verdict) | https://files.pythonhosted.org/packages/5e/e3/477fa20578c284abeda08d91b63ee9abaebc93445d8feeb989d3d444bae1/av-17.1.0.tar.gz |
| onnxruntime | 1.23.2 | none | none found in `onnxruntime/__init__.py` and `capi/*.py`. Native DLLs in `capi/`: no `ws2_32` import | https://files.pythonhosted.org/packages/cd/6d/738e50c47c2fd285b1e6c8083f15dac1a5f6199213378a5f14092497296d/onnxruntime-1.23.2-cp310-cp310-win_amd64.whl |
| hf-xet (native, Rust) | 1.8.0 | not a Python import | Rust only: `Cargo.toml:76` (hyper), `:89` (reqwest 0.13.1), `:111` (tokio); `xet_client/src/cas_client/remote_client.rs:10` (reqwest) | https://files.pythonhosted.org/packages/2f/18/d91c20f815df6cc496a5d0ad8db6d274dad5c0cfcd59babfa2440a9aba44/hf_xet-1.8.0.tar.gz |
| stdlib ssl (interpreter, Python 3.10 Lib) | 3.10 | `create_connection` | `ssl.py:256` (`from socket import ... create_connection`); used only at `ssl.py:1523` in `get_server_certificate` | local interpreter Lib, not a download |
| stdlib asyncio (interpreter) | 3.10 | none | `base_events.py:843`, `:858`, `:865` call `socket.getaddrinfo` / `socket.getnameinfo` at call time | local interpreter Lib |

Verdicts:
- faster-whisper 1.2.1: COVERED for import-time binding. No package-level binding found. Native exception: `av.open`
  (below).
- ctranslate2 4.9.2: COVERED (static evidence only; no socket code in Python, no Winsock import in the binaries read).
- huggingface_hub 2.6.0: COVERED for the Python path (httpcore2 uses `socket.create_connection` at call time, so the hook
  refuses it). BYPASS for the Xet branch: `file_download.py:2054-2056` (`if xet_file_data is not None and is_xet_available():`
  then `xet_get(...)`) hands the transfer to `hf_xet` (native Rust, reqwest/hyper/tokio). `is_xet_available()` is true
  when `hf_xet` is installed and `HF_HUB_DISABLE_XET` is not set (`utils/_runtime.py:157-162`). Call path:
  `faster_whisper.utils.download_model` (`utils.py:116`, `snapshot_download`) -> `file_download.py:2056` -> hf_xet ->
  reqwest. The hook sees nothing. The bench passes a local model folder (`a0a_bench.py:164`, `OPTS["model"]`), so this
  path is not reached by the bench as written. Not traced: whether `HF_HUB_OFFLINE` (env, `constants.py:194`, the bench
  sets it in `OFFLINE_ENV`) stops the Xet branch before `xet_get`. UNKNOWN for that gate.
- httpx2 2.14.0: COVERED (no binding, no socket call found).
- httpcore2 2.14.0: COVERED for sockets made by `socket.create_connection` and `socket.socket(...)`. Sockets made by
  `socket.socket(...)` then `.connect` hit the hooked class method `socket.socket.connect` (the guard patches it at
  `a0a_bench.py:52-66`, a class attribute, so instance lookups see it).
- anyio 4.16.0: COVERED on the sync path (not used by the bench). Async caveat, not on the bench path: the default Windows
  loop is Proactor (`asyncio/windows_events.py:913`), which connects with `ConnectEx` (`windows_events.py:601`), not with
  `socket.connect`. For an IP literal the name hooks may not be reached (not traced in base_events.py). BYPASS candidate for async
  code only. Not traced in `base_events.py` in detail.
- tokenizers 0.23.3: COVERED at the Python layer (no download code found). Rust core UNKNOWN (not read).
- av 17.1.0: no binding. BYPASS (native) if `input_file` is a URL: ffmpeg opens it with its own sockets, and
  `faster_whisper/audio.py:46` passes `input_file` straight to `av.open`. The bench passes clip paths from its manifest;
  that the manifest never holds a URL was not traced.
- onnxruntime 1.23.2: COVERED (static evidence only).
- hf-xet 1.8.0: BYPASS by design: native Rust network stack, cannot be seen by a Python-level hook whatever the names.
- stdlib ssl: BYPASS for `ssl.get_server_certificate` (the name `create_connection` is bound at `ssl.py:256`). Not used by
  any listed package (grep of the listed trees: none).
- stdlib asyncio: COVERED (call-time lookups).

Answer to G5 for the listed packages: no module-level binding of the ten names, so the import-time bypass does not occur.
What is left open is native code (hf-xet, ffmpeg through av, any native socket use in ctranslate2 or onnxruntime, which the
static check did not find) and the async Proactor path. These are outside what a Python hook can cover: NATIVE_LIMIT
(`a0a_bench.py:38`) applies. The Xet branch is the one a real download would use. Verdict per package above.
Not done: no install, no engine run, no HF access, Rust crates other than hf-xet not read, tokenizers Rust core not read.

## Open design gaps (Codex r70, 2026-12-10)

Source: `D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r70-telemetry.md` (VERDICT: CHANGES, three rows) and `D:\Archeus\.collab\runs\triage-codex-design-v2-r70.md` (r70-1 and r70-2 REAL; r70-3 PARTIAL, so the triage wording is used, not Codex's). Cite check at base `b5a893a3` (card fyq1359): `tools/v2_research/a0a_bench.py:35-38` and `:630-669`, this note `:141`, `:376`, `:378-379`, `:405`, the verification design note `:201` and the layer file `:418` held. Codex's ranges `a0a_bench.py:660-673`, `:634-638` and `:643-647` are corrected to `:660-669`, `:634-635` and `:642-646` (see the r86 section of `docs/research/2026-12-v2-notes-weak-cites-r73.md`). Each entry is a proposal for the owner (owner question Q133 in `D:\Archeus\.collab\runs\owner-questions-r55.md`). Nothing here is decided, and no step, pass rule or command in this procedure is changed. The verification design note carries the pointer tag r70-1 at `:201`.

1. **r70-1. The 10 minute idle watches no engine (HIGH; this note `:378-379`, `tools/v2_research/a0a_bench.py:660-669`).** Step 8 idles for 10 minutes after the bench command has exited. `_run` returns once the clips are written, so the engine is already gone when the idle starts. The verification design note section 4.4 (`:201`, `:202`) asks for a 10 minute idle with the component open and nothing sent, then a stop with a 30 s wait. Delayed idle telemetry is not checked.
   PROPOSED: a bench option that keeps the engine loaded for a timed idle after the clips, then unloads it and waits 30 s; capture spans the whole run.

2. **r70-2. Packet capture alone can pass while blocked attempts go unseen (HIGH; this note `:405`, `tools/v2_research/a0a_bench.py:37`, layer file `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:418`).** With whisper.cpp outbound blocked and no firewall log, step 9 accepts L5 as the only proof for the child. The in-process guard does not cover a subprocess (`NET_LIMIT`, `a0a_bench.py:37`), and a native connection that the OS blocks before it sends leaves no packet for the capture. XR-9 (layer `:418`) is the gate this result feeds, so the case needs a stated answer.
   PROPOSED: without firewall-log evidence of blocked attempts, the XR-9 result is "not measured", never "pass"; the unblocked capture run (telemetry) is kept apart from the offline functionality run.

3. **r70-3. The capture run records no effective environment (MEDIUM; this note `:376`, `:141`, `tools/v2_research/a0a_bench.py:634-635`).** Step 8 runs the capture without `--no-network` on purpose, with the configuration as shipped (`:376`). That is a valid choice. The gap is that the plain path returns before any environment is set and writes no `no_network` line (`a0a_bench.py:634-635`), so the capture does not record the configuration it tests. L2 (`:141`) asks for a record of the environment the process had.
   PROPOSED: the capture run writes the effective environment of the engine process (the launcher's switches) to its jsonl, so the shipped config is recorded, not assumed.
