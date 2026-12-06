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
