# V2-A0c Q2 results: Silero VAD under the test CSP (card fyq841)

Date 2026-12-06. Scope: diagnose the fyq830 hang (first `NonRealTimeVAD.run()` never returns under the `a0c://` scheme). Scratch build only, never the product, no microphone, no audio device.

## Verdict

**Q2: INCONCLUSIVE.** Arm (a) `'self' 'wasm-unsafe-eval'` and arm (b) `'self'` were not measured to a result: the VAD run hangs in all three diagnosis runs, so no speech start/end, first-frame time, CPU or RAM figure exists. Applied line: design doc, Q2, INCONCLUSIVE, but the case that applies is the card brief's step 3 ("if it still hangs, record the last message before the hang and stop: INCONCLUSIVE with that evidence"). The design doc's own INCONCLUSIVE clauses (arm b not blocked; bundle not obtainable) do not literally cover a hang; the verdict rests on the brief's step 3.

## Packages

| Package | Version | sha512 (hex, first 16) | Source | Status |
|---|---|---|---|---|
| `@ricky0123/vad-web` | 0.0.31 | 78f56af13bc1db5b... | fyq830 lock | checked by fyq830 (registry dist.integrity) |
| `onnxruntime-web` | 1.31.1 | e46787f9b590f87c... | fyq830 lock | checked by fyq830 |
| `onnxruntime-web` | 1.22.0 | 51dffe101a3a9a1b... | fetched this card (`q2_fetch.py <dir> 1.22.0`) | sha512 matched registry dist.integrity; lock entry added |

The vad-web bundle comments name ONNX Runtime Web 1.22.0; step 2 tested that version. Downloads are in `D:\archeus-worktrees\_scratch\a0c-vad\` (lock.json there). Nothing is committed from it.

## Diagnosis runs (60 s hard limit each, `Q2_HARD_MS=60000`)

Load gate before each run: 5 CPU samples 2 s apart, median under 60 %, free RAM over 4 GB.

| Run | ORT | Change | Load median CPU / free RAM | Last console stage | Result |
|---|---|---|---|---|---|
| diag1a | 1.31.1 | step 1: `ort.env.wasm.numThreads = 1`, `proxy = false` before `NonRealTimeVAD.new` | 56 % (waited 180 s) / 5.22 GB | "vad is initialized" (stage not logged yet) | hard limit at 60.96 s, no phase1 |
| diag1b | 1.31.1 | same as 1a, plus a logged stage per step | 42 % / 6.61 GB | `Q2 stage: running` after `decoding clip` | hard limit at 60.57 s, no phase1 |
| diag2 | 1.22.0 | step 2: version 1.22.0, step 1 kept | 44 % / 6.67 GB | `Q2 stage: running` after `decoding clip` | hard limit at 60.61 s, no phase1 |

What the logs show:
- Under the `a0c://` scheme with arm (a) CSP: model load completes ("vad is initialized"), the clip decodes and resamples in the page (`decoding clip` then `running` reached, so `OfflineAudioContext` decode and resample work), then the first `v.run()` never yields.
- Console noise, same in every run: WebGPU "experimental" and "Failed to create WebGPU Context Provider" (not used by the Silero legacy model). No CSP violation message was logged.
- Step 1 (numThreads=1, proxy=false) did not change the hang. `crossOriginIsolated` / `SharedArrayBuffer` were not captured because the page result object is lost on the hard limit; the env log is not yet in the console.
- Step 2 (ORT 1.22.0) did not change the hang.

Step 3 (stop): last message before the hang in every run is `Q2 stage: running`, with the `VAD | debug > vad is initialized` line before it. Nothing after it.

## Not measured

- Arm (b) control: not run (brief step 3 stops the card).
- Speech start and end, segment times vs the padded clip: none (no result).
- Time from page load to first VAD result, and time to first frame: none. Note for later: `NonRealTimeVAD.run()` is not frame-driven; it yields per speech segment after the whole input is processed (`v.run(audio, 16000)` returns an async generator; the first yield is the first completed speech segment). So "time to first frame" maps onto time to first yielded segment, not onto a per-frame callback. The probe records `first_yield_ms` and `page_to_first_result_ms` for that.
- Process CPU and RAM over 60 s: not measured.
- Extra directives named by the console: none named; no CSP violation in the three runs.
- Clip: `2300-131720-0000.flac` (LibriSpeech test-clean, 96 342 bytes), chosen as the smallest of the ten so it is near the 2-15 s range. Its decoded duration was not kept (the page result object is lost on the hard limit), so the 2-15 s check is unverified in these runs; the page rejects out-of-range clips.

## Code changes in this card

- `tools/v2_research/a0c_run/q2_run.py`: reads the clip as FLAC bytes (no WAV/silence path); the page decodes it with `OfflineAudioContext.decodeAudioData`, pads 2 s each side and resamples to 16 kHz; `Q2_FIX=threads` sets the ORT threading flags before session creation; a `flags.js` file carries the flag (an inline script would be blocked by `'self'`); per-stage `console.log` lines; `page_to_first_result_ms` recorded; scheme and off-screen window unchanged.
- `tools/v2_research/a0c_run/q2_fetch.py`: `q2_fetch.py <dir> <version>` adds one pinned ORT version to an existing lock.json (same sha512, traversal and User-Agent rules).

## Rules and environment

- Network: User-Agent `archeus-research/0.1`, no personal data in headers, URLs or query strings; only the npm registry for the two packages. No cookies, no tokens.
- Windows: every window off-screen at (-3000,-3000), `WA_ShowWithoutActivating`, `WindowDoesNotAcceptFocus`; no focus taken; each run had a hard limit; the wrapper kills the run's process tree with `taskkill /T` on timeout. No owner windows were touched.
- Load gate: met before each run (above). The wrapper's `Start-Process -PriorityClass` was not valid in Windows PowerShell 5.1; the first attempt failed before the probe started, and the priority is now set after start.
- Denials: none.
- Process exit code is not captured by the wrapper (`exit_code: null`); the run JSON is written before `os._exit`, so the result file is the record.

## Q2 hang diagnosis, card fyq845 (2026-12-06)

Scope: find out whether the fyq841 hang is Chromium timer throttling of the off-screen page (brief steps 1 to 4). Scratch build only, arm (a) only, no microphone, no audio device, ORT 1.22.0 vendored in the scratch folder.

### Verdict

**Q2: INCONCLUSIVE.** Applied line, design doc Q2, as written: "**INCONCLUSIVE:** arm (b) is not blocked (...); or the vendored bundle cannot be obtained without a network call the owner did not approve." Neither clause covers this case: the bundle was obtained and arm (b) was not run. The verdict rests on brief step 4 ("Then stop: INCONCLUSIVE with the evidence"). Arm (a): INCONCLUSIVE (no result). Arm (b): not run.

### Runs (all arm a, 60 s hard limit, off-screen window)

| Run | Change | Heartbeat | Segments | Result |
|---|---|---|---|---|
| 1 | step 1: logging, base flags | 1 tick at 769 ms (gap 764), then none | 2112-8064 | hard limit at 60.98 s, no phase1 |
| 2 | step 2: full flag string | 1 tick at 852 ms, then none | 2112-8064 | hard limit at 60.64 s |
| 3 | step 3: full flags + lifecycle Active + setVisible(True) | 1 tick at 897 ms, then none | 2112-8064 | hard limit at 60.63 s |
| 4 | step 4: whole clip through `vad.NonRealTimeVAD.frameProcessor`, one frame at a time, no timers in the feed (`Q2_FRAMES=1`), full flags | 1 tick at 962 ms, then none | 2112-8064 (frame 0 logged) | hard limit at 61.17 s |

Env line (all runs): `vis=visible hidden=false coi=false sab=undefined`. No CSP violation and no WebAssembly refusal logged. "VAD | debug > vad is initialized" logged in runs 1 and 4.

### What the runs show

- The fix candidates tried (step 2 flags, step 3 lifecycle, step 4 frame path) did not change the hang. The timer-throttling hypothesis is not confirmed by these runs.
- The page's `setInterval` heartbeat (500 ms) fired once after the stage "running" and then not again in any run. Either the page's event loop stalls after the first segment or the renderer is frozen. The runs do not tell which.
- The first segment (2112-8064 ms) is emitted in every run, then no further progress. `NonRealTimeVAD.run()` in vad-web 0.0.31 has no timers: it awaits `frameProcessor.process()` per 1536-sample frame, which awaits the ORT session call. So the stall is in or below the ORT promise, or in the renderer, not in a timer between frames.
- Not measured: arm (b), speech start and end against the padded clip, time to first frame, process CPU and RAM over 60 s. The runs never reached the measure window, and brief step 4 stops the card.

### Load and tests

- Load gate before each run (5 CPU samples, 2 s apart, median under 60 %, free RAM over 4 GB): run 1 median 58 %, 5.74 GB; run 2 median 42 %, 5.74 GB; run 3 median 58 %, 5.63 GB; run 4 median 51 %, 5.03 GB. Runs 2 to 4 waited for the gate (other test jobs on the machine, up to about 20 min).
- `py -m pytest tests/v2_research -q -p no:cacheprovider`: 27 passed in 1.37 s (log: scratchpad `fyq845/pytest.log`). OMP_NUM_THREADS=2, scratch ARCHEUS_HOME and CLAUDE_CONFIG_DIR.
- Denials: none. Owner's QtWebEngineProcess (pythonw claude-sessions, created 12/04) left untouched; no process of ours left behind.

### Deviations from the brief

- Run 1 used the `base` flag string (the three switches already in the script), not the full string; the full string is run 2.
- Frame path (run 4) zero-pads the last partial frame to a whole 1536-sample frame so the tail is fed; the probe's own resampler path is not used.
- The progress log per 100 frames fired only at frame 0 (clip is 95 frames), so no per-frame progress was logged.
- CPU/RAM over 60 s, arm (b) and first-frame timing were not measured (stop after step 4).
