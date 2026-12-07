# PV-1 benchmark gate: plan (nothing is run)

Date: 2026-12-03. Base: efd8a81a. Branch: pv20-fyq608.
Status: plan only. This note runs no benchmark, installs nothing, downloads nothing and does not change any licence status. Production phases stay unauthorised (V2 readiness rule, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:101-107`; line 107 says approval of the plan is not a go-ahead).

Short keys used below:

| Key | File |
|---|---|
| V2 | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` |
| A0a | `docs/research/2026-12-v2-a0a-survey.md` |
| PARA | `docs/research/2026-12-parakeet-licence-check.md` |
| REG | `docs/research/2026-12-v2-licence-register.md` (row numbers are its column 1) |
| PRIM | `docs/research/2026-12-v2-licence-register-primary-sources.md` |
| XR9 | `docs/research/2026-12-xr9-telemetry-gate-design-note.md` |
| EXT | `docs/research/2026-10-external-research.md` |
| T1082 | `docs/research/T-1082-voice-shell-licences.md` |
| T1070 | `docs/research/T-1070-memory-eval.md` |

## 1. What the PV-1 gate must decide

The gate as written in V2 is a report-completeness gate. It states no numeric pass or fail line.

| Where | What V2 says | What it means for the gate |
|---|---|---|
| V2:480 | PV-1 acceptance: "dated report covering every §3.1 dimension on the hardware matrix" | Passes when the report exists and covers every dimension on every hardware class. |
| V2:245 | Section title "what the STT/VAD benchmark evaluates (no winner chosen)" | The benchmark ranks nothing and chooses no engine. |
| V2:118-119 | Output "feeds XR-4, XR-7, A1's latency target, and PV-21's detector candidates" | The report is an input to four decisions. |
| V2:287-292 | "What the report must answer, by decision": XR-4 (native vs browser VAD cost, latency and egress facts for option C), XR-7 (stable engine and version string per engine), PV-21 (detector candidates and licences, recorded not chosen), A1 (the latency target) | Four questions the report must answer. |
| V2:150 | A1 acceptance: "latency p95 within A0a's target" | Refers to a target that no section of V2 defines. |
| V2:481 | PV-2 (engine path) is "blocked-decision", prerequisites PV-1, XR-4, XR-9, A0c if XR-4 = B | PV-2 cannot start on PV-1 alone. |
| V2:111-112 | Shared gates: licence attribution and NOTICE for every shipped model; telemetry off and verified | Apply to production phases, not to this research run. |

Summary: PV-1 passes when a complete, dated report exists. Whether a candidate is good enough is not decided by any number in V2. See section 6.

## 2. Candidate set and licence status

Licence status comes from REG (section 1 rows and section 5 counts) and PRIM (primary-source results). "Gate" means PV-1 acceptance and any PV-2 use.

| Candidate | In V2 §3.1 list? | Licence evidence | May be benchmarked now? | May pass the gate today? |
|---|---|---|---|---|
| faster-whisper (code) | Yes, V2:255 | REG row 1 CLEAR (MIT, PyPI). CTranslate2 REG row 3 RESOLVED-CLEAR (MIT, primary PRIM #6) | Yes | Blocked by weights, see the Whisper weights row |
| Whisper weights (used by faster-whisper and whisper.cpp) | Implied by V2:254-255 | REG row 2 RESOLVED-CONFLICT: openai card `apache-2.0` (PRIM #16) vs Systran card `mit` (PRIM #17); PRIM C1 at PRIM:77-80 | Yes, with the file recorded | No, until the weights file is named (PRIM Q13, PRIM:179) Correction 2026-12-07 (fyq1066): register row 2 status is CONFLICT (register:48, set 2026-12-06 by cb1f8e42). RESOLVED-CONFLICT is the primary-sources label (PRIM:13), not a register status.  Correction 2026-12-07 (fyq1113): by the register's own key, CONFLICT means 'two statements in the sources disagree' (register:34) and UNKNOWN means 'no primary statement in any source' (register:35). Row 2 has two primary statements (owner README MIT; large-v3 card apache-2.0; register:48), so CONFLICT is the status word. RESOLVED-CONFLICT is not a register word; UNKNOWN is wrong too. |
| whisper.cpp and pywhispercpp | Yes, V2:254 | REG row 4 CLEAR (MIT, A0a:20). REG row 5 CLEAR (MIT, A0a:23) | Yes | Blocked by the Whisper weights row |
| sherpa-onnx (runtime) | Yes, V2:256 | REG row 7 CLEAR (Apache, A0a:42) | Yes, with non-Parakeet models only | Runtime yes; each model needs its own row |
| onnx-asr (runtime) | Yes, V2:256 | REG row 8 RESOLVED-CLEAR (MIT, PRIM #8) | Yes, with non-Parakeet models only | Runtime yes; each model needs its own row |
| onnxruntime (Python) | Dependency of rows 7 and 8 | REG row 9 CLEAR (MIT, A0a:125) | Yes | Yes (Python 3.10 wheel issue is a packaging item, section 3) |
| Parakeet TDT 0.6B v3 (weights) | Yes, V2:256 | REG row 11 CONFLICT: HF `cc-by-4.0` (PARA:29, PARA:32) vs NVIDIA build page "governed by the NVIDIA open model licence agreement" (PARA:38) and "CC-BY-4.0" in its Use Case Restrictions row (PARA:44); its Licensing row now names the NVIDIA API Trial Terms of Service (PARA:41). Conflict recorded at PARA:81-85 | Internal run only: ships nothing, no weights in any build, no NOTICE text, result not an input to any gate or to PV-2 (PARA:91, PARA:124; V2:78) | No. Blocked by V2:78 until the owner rules (REG Q1) |
| Parakeet EOU 120M | No. Reference only, V2:78 and A0a:61 | REG row 12 CLEAR on HF metadata only. PARA:115: which page version applies is not confirmed | No | No (reference only) |
| Silero VAD (v6.x) | Yes, V2:249 | REG row 13 CONFLICT: MIT (A0c:65, A0a:85 GitHub LICENSE) vs "CC BY-NC 4.0" (A0a:85, PyPI 6.1.0 search snippet). Register C2 [STALE-LABEL fyq1037: REG row 13 is CLEAR now, MIT; LICENSE read at tag v6.0 on 2026-12-07 (2026-12-v2-licence-register.md:58). The CONFLICT above is superseded.] | Yes, VAD only, ships nothing | No, until the LICENSE at the release tag is read (REG Q6; A0a gap 5 at A0a:132). Note V2:249 states "(MIT) natively" as settled; REG D1 records that this is not settled |
| ricky0123/vad (browser VAD) | Yes, V2:251 | REG row 14 CLEAR (ISC). Its runtime onnxruntime-web REG row 10 RESOLVED-CLEAR (MIT, npm 1.22.0, PRIM #19) | Yes, only for the browser path (XR-4 option B) | Only with the Silero row cleared and a CSP check (A0c) |
| webrtcvad | Yes, V2:252 (baseline) | REG row 15 CLEAR (MIT, A0a:106) | Yes, as baseline | Yes as baseline (no Windows wheel, A0a:107) |
| TEN VAD | No. Surveyed at A0a:92-100, not in V2:249-257 | REG row 16 RESOLVED-CONFLICT: LICENSE "Apache License v2.0 with the following additional conditions" (PRIM #39, PRIM:29, PRIM C2) vs Gitee mirror "Apache-2.0 only" (A0a:95) | No, not in the set | No (REG Q9 / PRIM Q18: owner reads the conditions) Correction 2026-12-07 (fyq1066): register row 16 status is CONFLICT (register:62). RESOLVED-CONFLICT is the primary-sources label (PRIM:13), not a register status. |
| Moonshine small streaming (English) | No. Surveyed at A0a:69-79 | REG row 17 CLEAR on HF metadata. PRIM row 18: LICENSE at main says MIT by default (PRIM #24) | No, not in the set | No (owner must add it) |
| Moonshine non-English models | No | REG row 18 UNKNOWN before the primary read. PRIM row 18 RESOLVED-CLEAR: legacy non-streaming non-English models "remain under the Moonshine Community License, a non-commercial license" (PRIM #24) | No | No (PRIM Q15) |
| Vosk 0.3.45 | No. Surveyed at A0a:28-35 | REG row 6 RESOLVED-CLEAR for code (Apache, COPYING, PRIM #15). Model licence not stated. A0a:32 calls the release stale (2022) | No | No |
| Blazing endpointing parameters | Yes, V2:74 and V2:259 | REG row 19 UNKNOWN. No repository found (PRIM #21). PRIM Q17 asks the owner for the URL | Yes, as parameter values only (50-350 ms silence, 14 s forced split, quietest-point split, generation guard, warm-up, keep-warm). No code copied | No until the source and its licence are read |
| Windows built-in speech recognition | Conditional, V2:257 | REG row 20 UNKNOWN. The terms page read has no speech content (PRIM #25) | Only if the owner says it is on the test machines and its terms are read | No |

Out of PV-1 scope: openWakeWord and Porcupine (REG rows 21-23, PV-21, V2:500). Windows TTS and TTS candidates (V2:296-299, A0b).

Rule in force (V2:78): "The Parakeet conflict blocks Parakeet TDT v3 as a gate or shipping input only". It does not block the other PV-1 candidates.

## 3. What to measure, and what the repo says about each

The dimensions are the V2 §3.1 list (V2:262-275). Each row gives the repo fact with its cite, and the gap.

| Dimension | What V2 asks | What the repo or docs record | Gap |
|---|---|---|---|
| Latency | End of speech to final text, p50 / p95 / p99; time to first partial (V2:266) | EXT:670-671 repeats the same metrics and adds RTFx on 5 s, 30 s and 5 min clips (EXT:672), which V2 §3.1 does not list. Vendor figures only: EOU 80-160 ms, end-of-utterance p95 320 ms, measured on TTS audio (A0a:66); Moonshine v2 Tiny 50 ms on Apple M3 (A0a:75); faster-whisper Tiny 289 ms on Apple M3, from a third party table (A0a:14) | No Windows or consumer-hardware figure in any source (A0a:135) |
| Accuracy (WER, CER) | Fixed set: clean, noisy, accented, developer vocabulary, Italian (V2:267) | A0a:135: "No candidate here has a Windows or Italian number." No dataset in the repo (section 4) | Everything: set, reference text, metric code |
| Resources | Peak RAM and VRAM; CPU while listening and transcribing; installed size; cold and warm load (V2:268) | Whisper and whisper.cpp model sizes UNKNOWN (A0a:13, A0a:24); Silero size UNKNOWN (A0a:87); Parakeet RTFx 3,332.74 with hardware not stated (A0a:57). A0a gap 7 lists the measures (A0a:134) | All numbers |
| Offline / online | Fully offline; any network call at load or run, from a network capture (V2:269) | A0a gap 10 asks for a capture (A0a:137). XR9:87-91 uses the same capture as its channel check and says the A0a harness is "not in the repo" | Harness and capture method not written |
| Streaming | Partial results exist; revision rate of partials; forced-split behaviour on long speech (V2:270) | Parakeet v3 documented as offline; sherpa-onnx has no endpoint statement for it (A0a:45; A0a gap 2 at A0a:129). Moonshine streaming yes, vendor claim (A0a:78). Forced split 14 s is the Blazing parameter (V2:74) | Parakeet streaming behaviour unknown |
| Punctuation and casing | On the fixed set, native or post-processed (V2:271) | No source records a number. A0a gap list does not name it (A0a:127-142) | Not covered by any source |
| Interruption | Cost and correctness of aborting mid-utterance; recovery after device change (V2:272) | Generation guard named as a Blazing parameter (V2:74). A0a gap 11 covers device swap only (A0a:138) | Abort cost not measured by any source |
| VAD quality | False-start, false-stop, clipped-onset rates; cost per chunk (V2:273) | A0a gap 9 (A0a:136). TEN VAD near chance on babble at -5 dB SNR in one arXiv paper (A0a:99) | All VAD rates |
| Provenance and licensing | Licence of code and weights; attribution and NOTICE; whether the engine reports its version (V2:274) | REG section 1, PRIM section 1, REG section 2 conflicts. XR-7 asks for engine and version strings (V2:290) | Weights rows 2, 11, 13 open |
| Windows integration | Python 3.10 wheels; native binaries; WASAPI device swaps and Bluetooth; QtWebEngine with A0c (V2:275) | sherpa-onnx 2.0.3 cp310 win_amd64 wheel listed (A0a:41). pywhispercpp 1.5.1 cp310 win_amd64 listed (A0a:23). faster-whisper: only a py3-none-any wheel, CTranslate2 win wheel unverified (A0a:11). webrtcvad: sdist only, a C toolchain is needed (A0a:107). TEN VAD: no win_amd64 wheel (A0a:96). whisper.cpp Windows binary route: no release found (A0a:22; A0a gap 12 at A0a:139). onnxruntime 1.32.0 requires Python >=3.11 (A0a:125, A0a:151) | V2 row 11 (V2:76) says onnxruntime 1.30 has no Windows wheel for Python 3.10; A0a:151 says that 1.30 claim was not re-verified. The repo targets `requires-python = ">=3.10"` (`pyproject.toml:14`), so Python 3.10 is a real test target |
| Install friction | Python 3.10 wheel availability (V2:275); clean-venv install (A0a gap 1 at A0a:128) | Same wheel facts as above | Clean-venv install per candidate not done |
| Hardware matrix | Six classes: low-end laptop 4-core U-series 8 GB; mainstream 8-core H-series 16 GB; Snapdragon X; NVIDIA 6-8 GB; AMD or Intel GPU; NPU where a backend exists (V2:277-283). CPU-only and GPU measured separately (V2:262) | EXT:661-667 has the same six classes. No test machine is named in any document | Machines not assigned (section 6, PV1-Q7) |
| Endpointing parameters | Blazing values (V2:74) | Source not found (REG row 19; PRIM #21) | Provenance open (PRIM Q17) |

Reference point on the platform: "a macOS result predicts nothing on Windows" (V2:285).

### Existing tooling

- No speech benchmark exists in the repo. XR9:91: "The A0a benchmark harness is not in the repo. This design does not create it." EXT:446-447: "New harness: no. STT is not a harness and not an own call (ADR-0050 §8)." EXT:447 separates PV-1 from the LLM evaluation of ADR-0039.
- No file under `tools/` is named benchmark, eval or WER. A search of `tools/`, `archeus/`, `tests/` and `docs/` for benchmark, eval and WER finds only LLM memory eval (T1070) and unrelated mentions.
- Reusable pattern: the memory eval harness (`tests/v1/unit/test_memory_eval.py`, cases in `tests/v1/fixtures/memory_eval/cases.json`) names its metric in the printed output and uses fake data only (T1070:3-10). Reuse the shape (a cases file, a printed table, the metric stated in the output). Do not reuse its BM25 scorer, which is for retrieval.
- Reusable pattern for a probe: `tools/probe_hotkey.py` is a stdlib-only Windows probe that states "no audio, no network" in its docstring (lines 1-3). A stdlib probe is the model for the Windows integration checks (device list, wheel install) in this plan.

## 4. The data

What the repo has:

- No audio file is tracked. A search of tracked files for `wav`, `flac`, `mp3`, `ogg`, `m4a`, `opus`, `webm` and `aiff` returns none.
- No speech fixture exists. `tests/fixtures/` holds skillscan and secrets fixtures; `clients/app/test/fixtures/` holds parity JSON. None is audio.
- No Italian text set, noisy set, accented set or developer vocabulary list was found in the tracked files.

What is missing (all five sets in V2:267): clean, noisy, accented, developer vocabulary, Italian. Each needs a reference transcript, because WER and CER need one. The run needs the audio and the reference text stored together, outside the repo.

Privacy rule for this data:

1. No personal recording leaves the machine. No upload to any service, no hosted STT, no cloud transcription of reference text. The offline capture (section 5) is the only network observation, and it checks that no audio egresses.
2. Audio, transcripts and reference text live in a folder outside the repo that the owner names, excluded from git. No user voice data is committed (V2 row 13 and the user's privacy rule).
3. Reports cite aggregates only (percentages, milliseconds, MB). No transcript, no audio sample and no personal detail goes into a report, a commit or a log.
4. Reference transcripts are written by the owner by hand, or checked by hand, not generated by a cloud service.
5. Model weights are downloaded into a folder outside the repo. They are never committed and never bundled (V2:78; PARA:92).
6. Synthetic speech is a trap. The EOU vendor latency was measured on TTS audio (A0a:66). A synthetic set can measure latency but not accent or noise accuracy. Use recorded speech for WER.

## 5. Run protocol (heavy-process rule)

This note runs nothing. The protocol applies to the first real run and to every run after it.

Before anything starts (check and record the numbers):

1. CPU load: `Get-CimInstance Win32_Processor | Select LoadPercentage`
2. Free RAM: `Get-CimInstance Win32_OperatingSystem` (free memory field)
3. GPU, where present: `nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv`
4. Running heavy processes: `Get-Process | Sort CPU -desc | Select -First 8`

Do not start if any of these hold. Report the measured numbers to the owner and do not start the run "at low priority":

- CPU load above 60 percent
- free RAM under 4 GB
- GPU above 70 percent, or GPU memory nearly full
- another heavy job of ours is still running

Limits while the run is on:

5. One job at a time. Candidates run in sequence, never in parallel.
6. Below-normal priority and no console window.
7. Thread caps at most half the logical cores: `OMP_NUM_THREADS`, the onnxruntime intra-op thread count, `cv2.setNumThreads`. Record the cap in the report, because it changes latency and RAM.
8. A time limit for each run, enforced by the script, with the run in the background and its log written outside the repo.

Sample first, then full run:

9. Sample of 10 to 20 items per candidate and per clip type. Time it.
10. From the sample, state the estimated duration of the full run and the PIDs that will be started. The owner gives the go-ahead before the full run (V2:101-107 sets the same bar for production phases).

Offline proof:

11. Model downloads happen in a separate step before the capture starts. The download URLs are recorded.
12. The network capture runs during load and during the run (V2:269; A0a gap 10). Any connection not in the step plan is a stop condition.

Parakeet only:

13. Internal run only, ships nothing, no NOTICE text. Its result is labelled "internal, not a gate input" in the report (PARA:124).

Stop condition:

- Any limit in the "do not start" list is crossed during the run: kill exactly the PIDs this protocol started, then run `Get-Process` to confirm what still runs. Do not relaunch without asking the owner. This is the user's rule for a PC that lags or a request to stop.
- A run exceeds its time limit: same action.
- A network connection not in the plan: stop the run, record the destination class (not personal data), report to the owner.

One open point about the protocol: the thread cap (step 7) makes every latency number a capped number. An uncapped run would break the rule. The owner decides whether one uncapped check is allowed on an idle machine (PV1-Q16).

## 6. Pass or fail thresholds

V2 states no numeric pass or fail threshold. The table lists every number that appears in V2 and its status.

| Item | Where | Status |
|---|---|---|
| PV-1 acceptance (completeness of the report) | V2:480 | Stated. Pass means a complete report on every hardware class. |
| A1 latency "p95 within A0a's target" | V2:150 | Refers to a target. The target is not defined anywhere in V2. V2:118 and V2:292 make it an output of PV-1 |
| Endpoint silence 50-350 ms; forced split 14 s | V2:74 | Candidate parameters, not pass or fail lines |
| EOU vendor p95 320 ms, Moonshine Tiny 50 ms | A0a:66, A0a:75 | Vendor figures on other hardware. Not thresholds |
| XR-9 channel pass and fail table | XR9:93 onward | For telemetry, not for STT. Not used here |

Owner questions. Each has one recommendation and its basis. "Basis: none in repo" means the recommendation is this plan's suggestion and no source gives the number.

| ID | Question | Recommendation | Basis |
|---|---|---|---|
| PV1-Q1 | A1 latency target: what is the p95 of end of speech to final text? | p95 at or under 1.0 s on the mainstream class, CPU only, measured under the thread cap | Basis: none in repo for the number. The 350 ms silence endpoint (V2:74) is one part of the total |
| PV1-Q2 | WER and CER threshold | No absolute number until a baseline exists. Gate: a candidate is within 2 points absolute of the best candidate on clean and developer vocabulary. Italian gets its own line | Basis: none in repo; A0a:135 says no number exists |
| PV1-Q3 | Peak RAM ceiling | At or under 2 GB peak on the low-end class (8 GB) | Basis: V2:278 sets the 8 GB class. The 4 GB free-RAM stop rule is the user's |
| PV1-Q4 | Cold start, installed size, VAD rates | Report only, no threshold, until a first sample shows the spread | Basis: none in repo |
| PV1-Q5 | Hardware matrix: is a partial matrix a pass? | Pass on the classes supplied, the rest marked "not measured" and the gate marked partial | Basis: V2:480 says "every ... hardware matrix", so a strict reading fails until all six are supplied. The owner chooses |
| PV1-Q6 | Metric list: RTFx on 5 s, 30 s and 5 min clips | Add them to V2 §3.1, or drop them from EXT:672 | Basis: EXT:672 has them, V2:266-275 does not |
| PV1-Q7 | Which machines are the test machines? | Owner PC as the mainstream class if its specs match V2:279; others marked not measured | Basis: V2:277-283 lists six classes; no document names a machine |
| PV1-Q8 | Candidate set: Moonshine English, TEN VAD, Vosk | Keep out until the owner adds them | Basis: not in V2:249-257; REG rows 6, 16, 17 |
| PV1-Q9 | Windows built-in speech recognition as baseline | Out | Basis: REG row 20 UNKNOWN; V2:257 makes it conditional |
| PV1-Q10 | Parakeet: may an internal result count toward any gate? | No. Keep the default in PARA:124 | Basis: PARA:124; V2:78 |
| PV1-Q11 | Silero licence: which statement counts? | Read the LICENSE at the release tag before any Silero number counts for the gate | Basis: A0a:85; A0a gap 5 (A0a:132); REG Q6 |
| PV1-Q12 | Whisper weights file | Record the openai and Systran cards and read the whisper.cpp ggml card before the gate | Basis: PRIM C1 (PRIM:77-80) and PRIM Q13 (PRIM:179) |
| PV1-Q13 | Blazing source URL | Owner names it. Until then its values are settings only, with no code | Basis: REG row 19; PRIM Q17 |
| PV1-Q14 | Who rules on licences? | Owner names the person; the plan assumes the owner | Basis: none named in any source (REG Q0; PARA:124 asks counsel to read the texts and confirm which governs; no person is named) |
| PV1-Q15 | Who records the audio, and where is it kept? | Owner records or consents each speaker; stored outside the repo | Basis: the privacy rule in section 4 |
| PV1-Q16 | Thread cap, and whether one uncapped check is allowed | Capped runs only; one uncapped latency check only when the owner allows it on an idle machine | Basis: the user's heavy-process rule |

## 7. What is explicitly not decided

- The engine. PV-2 is "blocked-decision" (V2:481). No candidate is chosen by this plan.
- XR-4 (speech placement), XR-7 (modality timing) and XR-9 (telemetry gate), V2:677, V2:680, V2:681.
- The A1 latency target. V2:118 and V2:292 make it a PV-1 output.
- The endpointing values in V2:74. They are candidates to test, not chosen settings.
- Any licence status. The Parakeet conflict (REG row 11, PARA) and the Silero conflict (REG row 13) stay open. [STALE-LABEL fyq1037: REG row 13 CLEAR (MIT, tag v6.0 read 2026-12-07); the PyPI 6.3 build tag is still unread, see PV1-Q11.] The owner rules.
- Whether a Parakeet result may ever pass the gate.
- Whether the Windows built-in speech baseline is included.
- Whether PV-1 is run at all, and when. The run needs an explicit owner go-ahead (V2:101-107).
- The wake-word detector (PV-21, V2:500) and TTS (A0b, V2:296-299). Both are outside this plan.

## 8. Discrepancies found while writing this plan

These are recorded, not fixed here.

- V2:249 states "Silero VAD v6 (MIT) natively" as settled. REG row 13 and A0a:85 record a conflict. [STALE-LABEL fyq1037: REG row 13 CLEAR (MIT, tag v6.0 read 2026-12-07; 2026-12-v2-licence-register.md:58).] REG D1 records the same point.
- V2:76 states onnxruntime 1.30 has no Windows wheel for Python 3.10. A0a:125 gives 1.32.0 with Python >=3.11 and A0a:151 says the 1.30 claim was not re-verified. REG D8.
- T1082:164 and T1082:325 call the engine benchmark "T-1084". V2 calls it PV-1. This plan uses PV-1.
- EXT:672 lists RTFx on 5 s, 30 s and 5 min clips. V2 §3.1 does not. PV1-Q6.
- The Blazing source (V2:74, REG row 19) has no URL, so its MIT claim cannot be checked.
- PRIM is based on commit 8449940b, REG on b56a2756. This plan is on efd8a81a. The file contents cited here were read on efd8a81a.
