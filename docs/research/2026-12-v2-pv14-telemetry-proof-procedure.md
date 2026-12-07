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

What it does:
- Sets `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` before any engine import (`a0a_bench.py:36`, `:591`).
- Patches `socket.socket.connect`, `socket.socket.connect_ex`, `socket.create_connection` and `socket.getaddrinfo`
  (:52-70). Each call is refused and recorded in the attempts list.
- Writes `{"no_network": {env, attempts, limits}}` as the last line of the results (`:602-605`). Any attempt fails
  the run with exit 1, even if the engine swallows the error (triage-fyq1092, row 4).
- Gives the whisper.cpp child the same env (`:199`, only when `no_network` is set).
- Names two limits in the results (`:38-39`, `:603`): `subprocess not covered: use an OS firewall rule` (whisper.cpp)
  and `native code that calls the OS socket API directly is not covered`.

Gaps found while reading the code for this card (not fixed here; they belong to a later bench card):

- G1. The child env is not a proven switch for whisper.cpp. `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE` are
  Hugging Face Python-library variables. The repo does not say that whisper.cpp reads either of them
  (UNKNOWN). So the env on the child is advisory only; the control for the binary is the firewall rule (section 3, layer L4).
- G2. The guard hooks four functions. `socket.gethostbyname`, `gethostbyaddr`, `getnameinfo` and
  `socket.sendto` (UDP without connect, which is how a DNS query can leave) are not hooked. A DNS query made
  that way would not be in the attempts list. Adding these hooks is a bench card; until then the guard is not a pass.
- G3. The guard is run-time evidence in one Python process. It is not a capture. It cannot see other
  processes, native code using the OS socket API directly, or traffic that opens and closes without going through
  these Python functions.
- G4. `sherpa_onnx` is a stub (`a0a_bench.py:117-118`, owner run sheet `docs/research/2026-12-v2-a0a-owner-run-sheet.md:281`).
  No run path exists, so no sherpa network behaviour can be observed with the current bench.

## 1. Known network paths per engine

Facts cite the repo. UNKNOWN means no repo file records the path.

| Engine (pin) | Path | Status | Source |
|---|---|---|---|
| faster-whisper 1.2.1 (pure Python, `py3-none-any`) | Loads Whisper weights by name and fetches CTranslate2 weights from the Hugging Face Hub | KNOWN (vendor claim) | `docs/research/2026-12-v2-a0a-survey.md:13` (S27, S40) |
| faster-whisper 1.2.1 | Hub metadata or revision checks at load, even with a local folder | UNKNOWN | none in repo |
| faster-whisper 1.2.1 | Update check, crash report, usage telemetry | UNKNOWN (none recorded) | none in repo; the XR-9 channel list is the rule (`docs/research/2026-12-xr9-telemetry-gate-design-note.md:41-59`) |
| ctranslate2 4.9.2 (native, cp310 win_amd64 wheel) | Any runtime or install-time network call | UNKNOWN | `tools/v2_research/requirements-a0a.txt:3`; wheel `docs/research/2026-12-v2-py310-wheels-check.md` |
| whisper.cpp (binary from GitHub release b5907, ggml model file) | Binary is a local executable; the bench never downloads a model and never searches PATH | KNOWN (bench rule) | `tools/v2_research/a0a_bench.py:86-94`, `:178-187`; run sheet `:104-106` |
| whisper.cpp | Runtime network call (none expected for a local ggml file) | UNKNOWN | none in repo |
| whisper.cpp | Release download of the Windows zip (owner step, inbound only) | KNOWN | `docs/research/2026-12-v2-a0a-owner-run-sheet.md:156-167`; survey `:22` |
| sherpa-onnx 2.0.3 (cp310 win_amd64 wheel) | Pretrained model download (Parakeet ONNX files from a model host) | UNKNOWN for the download host; Parakeet model card is on Hugging Face | `docs/research/2026-12-v2-a0a-survey.md:39-50`; `docs/research/2026-12-parakeet-licence-check.md:17-18` (that is the licence reader, not the engine) |
| sherpa-onnx 2.0.3 | Runtime call, update check, telemetry | UNKNOWN | none in repo; adapter is a stub (`a0a_bench.py:117-118`) |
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
| faster-whisper | Local model folder only (`--model` folder); bench refuses a model name that would download | KNOWN for the bench (`docs/research/2026-12-v2-a0a-owner-run-sheet.md:104`, `a0a_bench.py:36-37`) |
| faster-whisper | Options that disable any update check | UNKNOWN |
| ctranslate2 | Any switch | UNKNOWN |
| whisper.cpp | Child env `HF_HUB_OFFLINE` / `TRANSFORMERS_OFFLINE` | Set by the bench; no effect proven (G1). Advisory only. |
| whisper.cpp | CLI flags `-m -f -t -l -np -otxt -of` | Upstream CLI flags, UNVERIFIED offline (`a0a_bench.py:179-180`). No network switch among them. |
| whisper.cpp | Local-only model and explicit binary path (no PATH search, no download) | KNOWN for the bench (`a0a_bench.py:86-94`) |
| sherpa-onnx | Any switch | UNKNOWN; no adapter to test |
| All Python engines | Python-level guard (section 0) | KNOWN, run-time only (G2, G3) |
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
- **O4. Which engine goes first?** Recommendation: faster-whisper with ctranslate2 4.9.2 (pinned in `requirements-a0a.txt:3`), because it has no child process and the bench guard already runs it. whisper.cpp second, with L4.
- **O5. sherpa-onnx: keep it in the proof plan now?** Recommendation: no capture time until the adapter exists and it survives the PV-1 ranking; the procedure above stays as the template.
- **O6. Pinned version for the proof.** The ctranslate2 pin is 4.9.2 in the requirements file and 4.9.1 in the licence register (`requirements-a0a.txt:3`, `docs/research/2026-12-v2-a0a-survey.md`). Recommendation: prove only the version the owner adopts (the requirements file says the owner picks one). Re-run on any change.
- **O7. Where the JSON lives.** Recommendation: `docs/research/pv14-evidence/` as PV-14 note section 5 says, one file per engine and version, with machine class only and no raw captures.
- **O8. Firewall logging change.** Recommendation: the owner turns `LogBlocked` on only for the capture window and restores the previous value; record both values in the evidence file.

## 7. What was not done

- No vendor source read, no web read, no install, no download, no engine run, no capture, no test run (docs-only card).
- No code change. The guard gaps G1 to G4 are recorded, not fixed.
- Every switch in section 2 is UNVERIFIED until read from the pinned source.
- The firewall commands in section 3 are a procedure to be checked on the owner machine, not run here.
