# V2-A0c Q2 results: Silero VAD under the test CSP (card fyq841)

Current answer: Q2 PASS, section "Q2 by the rule, card fyq857" below (line 207); the answer table is at the top of `docs/research/2026-12-v2-a0c-probe-results.md` (card fyq870). The INCONCLUSIVE verdicts in the earlier sections are superseded and kept for the record.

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

## Q2 busy or frozen, card fyq848 (2026-12-06)

Scope: decide whether the stalled renderer in the Q2 VAD probe is BUSY (one core burning) or FROZEN (no CPU), and whether the hang is Qt-specific (Chrome control). Scratch build only, arm (a) only in Qt, no microphone, no audio device, no downloads. Scripts and samples stay in the card's scratch folder (fyq848): `sample-qt.ps1`, `chrome_control.js`, `serve.py`; not committed.

### Verdict

**Q2: INCONCLUSIVE** (unchanged: no Qt run completed the VAD call under the rule). Reading of the hang: **BUSY** in the QtWebEngine renderer (CPU-bound, one core). The Chrome control hangs the same way, so the hang is not Qt-specific; it sits in the bundle or the page code path. The Chrome result is a control and is not a PASS/FAIL line for Q2.

### Step 1: CPU of the Qt renderer (arm a, base flags, 60 s hard limit)

Run tag `qt-arm-a-base`. Process tree of this run's Python (interpreter child, then the `QtWebEngineProcess` renderer). Sampled every 2 s with `Get-CimInstance Win32_Process` and `Get-Process` (cumulative `TotalProcessorTime`). Sampler tree contained 4 PIDs: the Python interpreter, the renderer, conhost, the launcher. No GPU or utility `QtWebEngineProcess` child was seen.

| Process (`--type=`) | Cumulative CPU s at t=9.81 s | at t=59.85 s | CPU-s per wall-s over that window |
|---|---|---|---|
| renderer (`QtWebEngineProcess.exe`) | 15.359 | 65.406 | 1.00 |
| Python interpreter (child) | about 0.47 (first sample) | 1.406 | about 0.02 |

Renderer over the whole sampled span: 6.594 s at t=2.49 s, 65.406 s at t=59.85 s (1.03 CPU-s per wall-s, including start-up).

- Heartbeat (500 ms `setInterval`): one tick at 680 ms (gap 674 ms), then none.
- Segments: one, 2112-8064 ms. Then nothing.
- Hard limit at 60.88 s, no phase1, no CPU measure in the page (the probe's own CPU block is only written after phase1, so the external sampler is the only CPU record).
- Load gate before the run: 5 samples 51, 18, 27, 3, 1 %, median 18 %, free RAM 5.58 GB. Gate met.
- Env line: `vis=visible hidden=false coi=false sab=undefined`. ORT web runs single-threaded without `SharedArrayBuffer` (ORT web behaviour, not measured here), so the busy thread is most likely the renderer main thread. The sampler reads per process, not per thread, so this is an inference, not a measurement.
- Owner's own `QtWebEngineProcess` (not ours, not sampled, not touched) was still running afterwards; our renderer was gone after the run.

Reading: **BUSY**. Renderer CPU is 1.00 core for 50 s after the heartbeat stops. The stall is a loop that does not yield, not a process with no CPU.

### Step 2: Chrome control (same page, same bundles, no Qt)

Headless Chrome (`channel: 'chrome'`, Playwright from the browser-tools install), loopback only (`127.0.0.1:8765`), no persistent profile, no login, 90 s script limit, 60 s run window. Same page as the Qt run, same CSP meta (arm a: `script-src 'self' 'wasm-unsafe-eval'`), same heartbeat code.

- Heartbeat: one tick at 662 ms (gap 649 ms), then none (`chrome-arm-a.json`, `chrome-arm-a.log`).
- Segments: one, 2112-8064 ms.
- `run()` did not return in 60 s (no phase1).
- Main-thread responsiveness: 33 `page.evaluate` polls got no reply within 1.5 s (about 50 s). The page main thread was not servicing tasks, the same signature as the Qt run.
- Console errors: one `Failed to load resource: 404` at page start (not identified, likely a favicon request); no CSP violation logged; no WebAssembly refusal.
- Chrome CPU was not sampled (not asked in step 2).
- Step 3 (arm b in Chrome): not run, because step 2 did not complete.

Setup note: the first Chrome attempt used `py -m http.server`, which served `.mjs` as `text/plain` on this PC and blocked the module script (no backend). The rerun used `serve.py`, the same loopback server with `.mjs`, `.js`, `.wasm` and `.onnx` MIME types added. Only the MIME map differs.

### Reading

- Qt renderer: BUSY, 1.00 CPU-s per wall-s after the heartbeat stops (step 1).
- Chrome: the same stop after one segment, and the main thread stops answering (step 2). Chrome shows the hang is not specific to QtWebEngine.
- So the hang is most likely a non-yielding loop in the bundle or in the page code path after the first segment (the VAD frame loop or the ORT wasm call), not a Qt timer or throttling issue. Not proven: which function spins. The next probe would split the renderer CPU per thread and sample Chrome's renderer CPU too.

### Tests

`py -m pytest tests/v2_research -q -p no:cacheprovider` with `OMP_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`, scratch `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR`: `27 passed in 1.61 s` (log: scratch fyq848 `pytest.log`).

### Files

Scratch fyq848 (not committed): `samples-qt-arm-a-base.json` (per-PID CPU samples), `qt-arm-a-base.json` and `.err` (probe result and log), `load-qt-arm-a-base.json`, `chrome-arm-a.json` and `chrome-arm-a.log`, `pytest.log`. Page and clip copies are in the same folder.

## Q2 spinning loop, card fyq851 (2026-12-06)

Base `5ef7f81f`, worktree `pv20-fyq851`. Headless Chrome, loopback only, `Debugger.pause` (answered on all three pauses, so the profiler was not needed).

### Where it spins

The spin is the page's soak loop after phase one, not the VAD frame loop and not an ORT call that never returns. `tools/v2_research/a0c_run/q2_run.py` PAGE_JS, before the fix (lines 124-127):

```js
while (!window.__stop) {
  for await (const s of v.run(audio, 16000)) {}
  window.__loopRuns++;
}
```

Reads taken while paused (`Runtime.evaluate` on the paused page): `phase1_set: true`, `phase1_segments: [2112-8064]`, `loopRuns` 3, 6, 8 at 10.1, 12.1, 14.1 s, `stop: false`. So phase one returned and the loop is running. The call frames at each pause are `ort.min.js` `InferenceSession.run` (the `_OrtRun` await, line 2819) with ORT wasm frames below it (`ort-wasm-simd-threaded.wasm`, `$funcN`, no name section).

Why it never yields: `v.run` awaits only promises that resolve as microtasks (ORT's wasm run resolves without a macrotask). A `while` whose awaits are all microtasks never returns to the event loop. The heartbeat timer, the CDP `page.evaluate` and the `window.__stop = true` call are all macrotasks, so they never run. That matches every symptom: heartbeat stops after the first segment, evaluate gets no reply, `__stop` is never set. In the earlier harness `phase1` read as null only because the read could not get in after the loop started, not because phase one did not return.

### Change

One line in the page code, after `window.__loopRuns++;` (now line 127):

```js
await new Promise((r) => setTimeout(r, 0));
```

No vendored bundle touched.

### Results

- Chrome, after the fix (one run, `chrome_control` harness): `phase1` yes, segment 2112-8064, model load 2008 ms, first yield 577 ms, page to first result 2637 ms, `run_ms` 591 ms, heartbeat 3 ticks, 0 unresponsive polls, stop reason `phase1 complete`, wall 7.1 s. Only console error: the same 404 at page start.
- Qt, arm (a), one run (60 s listening window, off-screen, `BelowNormal`, load gate median 10 %, free RAM 6.26 GB): stop reason `hard time limit` (the 60 s window, by design). Phase one: segment 2112-8064, model load 767 ms, first yield 194 ms, page to first result 969 ms, `run_ms` 204 ms. No CSP violation in the console; `wasm: allowed`.
- Process CPU while listening (2 s sampler over the run's own process tree): renderer 49.9 CPU-s over about 57 s, which is 85 % of one core. The whole tree is 51.2 CPU-s over 60 s, 3.05 % of the 28 logical cores.

### Q2 rule applied

`### Q2`, PASS line for arm (a), quoted: "arm (a) loads the model with no CSP violation, emits speech start and end on the fixed WAV, time to first frame under 1 s (PROPOSED), and mean process CPU under 10 % of total while listening (PROPOSED)."

- Model loads, no CSP violation: met.
- Speech start and end on the fixed WAV: met (2112-8064).
- Time to first frame under 1 s: met (194 ms from run start, 969 ms from page start).
- Mean process CPU under 10 % of total: met if "total" is machine capacity (3.05 %); not met if per core (85 %). The rule does not say which. The 85 % is the probe's own back-to-back re-runs of the clip in the listening loop, so it measures the probe, not a real listening cost. A real-time listening design is needed for that number.
- PASS also needs arm (b) blocked with a named `script-src` violation. Arm (b) was not run on this card (brief: one Qt run of arm a), so no PASS. Q2 verdict stays INCONCLUSIVE until the arm (b) control runs.

### Tests

`py -m pytest tests/v2_research -q -p no:cacheprovider` with `OMP_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`, scratch `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR`: `27 passed in 1.60 s` (log: scratch fyq851 `pytest.log`).

### Files

Scratch fyq851 (not committed): `pause.json`, `pause2.json`, `probe3.json`, `probe4.json` (CDP pauses, with and without the state probe), `fixed.json` and `fixed.log` (Chrome after the fix), `qt-arm-a-fixed.json`, `.err`, `.out`, `samples-qt-arm-a-fixed.json`, `load-qt-arm-a-fixed.json` (Qt run), `pytest.log`. Page copies and the clip are in the same folder.

## Q2 by the rule, card fyq857 (2026-12-06)

Scope: the Q2 rule (design doc, Q2) with listening at real-time pace: the padded clip is fed one 1536-sample frame (96 ms) per slot for 60 s. Scratch build only, PySide6 scratch venv, Qt off-screen and never focused, no microphone, no audio device, no network, no downloads. Scratch files are in the card's scratch folder (fyq857), not committed.

ONNX Runtime Web version used: 1.22.0, read at run time from `ort.env.versions.web` (`"ort_version": "1.22.0"` in `qt-arm-a-paced.json` and `qt-arm-b-paced.json`, scratch fyq857); the vendored `ort/ort.min.js` in the scratch page folder also has `version = "1.22.0"`. This conflicts with 1.31.1 named in `docs/research/2026-12-v2-a0c-probe-results.md` (line 163) and in owner-questions-r55 (line 708); not decided here.

### Verdict

**Q2: PASS**, on both CPU readings. Applied line, design doc Q2, quoted:

> **PASS:** arm (a) loads the model with no CSP violation, emits speech start and end on the fixed WAV, time to first frame under 1 s (PROPOSED), and mean process CPU under 10 % of total while listening (PROPOSED); arm (b) is blocked with a named `script-src` violation (the control confirms the blocker).

- Reading (i), percent of one core: mean CPU 2.03 %, under 10 %: PASS.
- Reading (ii), percent of the whole machine (28 logical cores): mean CPU 0.07 %, under 10 %: PASS.

Not applied:
- **FAIL** ("arm (a) still blocked, or a directive other than `script-src` must widen ... or CPU or first-frame time above the PROPOSED limits"): none of the clauses holds.
- **INCONCLUSIVE** ("arm (b) is not blocked ... or the vendored bundle cannot be obtained ..."): arm (b) is blocked and the bundle was already vendored.

Qualified 2026-12-11 (r81-1): the arms did not carry the product's default-src and connect-src; PASS holds for script execution only until re-measured.

Caveats: one run per arm (the card asked for one arm (a) run and one arm (b) run). The clip is 5.08 s, padded to 9.08 s (the design doc says a 10 s WAV). The PASS is applied to the clip the probe already uses; this is recorded as a deviation.

### Arm (a), paced, 60 s window

- Load gate before the run: 5 CPU samples 45, 35, 36, 32, 30 %; median 35 %; free RAM 5.42 GB (`load-qt-arm-a-paced.json`).
- Result: stop reason `measured`; `wasm: allowed`; no CSP violation (none in the console or the `securitypolicyviolation` events).
- Model load 591 ms. First frame result 57 ms after feed start, 666 ms after page start.
- Speech: 2.112-8.064 s, identical in all 7 passes (1 phase-one pass plus 6 loop passes, stopped at the measure).
- Pacing: 95 frames per pass, pass wall 9027-9040 ms (95 frames at 96 ms = 9024 ms to the last slot). Max lateness 0 ms in every pass, so the feed stayed real-time.
- CPU, python tree, exact 60.03 s window: 1.22 CPU-s total = python child 0.17 s + `QtWebEngineProcess` renderer 1.05 s. No GPU or utility child. That is 2.03 % of one core and 0.07 % of 28 cores.
- CPU, external sampler (2 s, 31 samples, 4 PIDs, 71.2 s span): python child 1.45 s; renderer 2.30 s from first sight at 4.8 s. The window figure is a subset of the sampler figures, so the two agree.
- Peak RAM (`PeakWorkingSet64`): renderer 371.6 MB; python child 230.2 MB; conhost 9.9 MB; launcher 4.2 MB. Sum of peaks about 616 MB (an upper bound, the peaks do not coincide in time).
- Earlier fyq851 soak reading of 85 % of one core was the probe re-running the clip back to back. It is not comparable with these paced numbers.

### Arm (b), `script-src 'self'`, one run

- Load gate: 5 samples 53, 36, 27, 37, 54 %; median 37 %; free RAM 4.59 GB (`load-qt-arm-b-paced.json`).
- `wasm: refused: CompileError: WebAssembly.compile(): Refused to compile or instantiate WebAssembly module because 'unsafe-eval' is not an allowed source of script in the following Content Security Policy directive: "script-src 'self'"`.
- Console (exact, first error line): `wasm streaming compile failed: CompileError: WebAssembly.instantiateStreaming(): Refused to compile or instantiate WebAssembly module because 'unsafe-eval' is not an allowed source of script in the following Content Security Policy directive: "script-src 'self'"`.
- Three `securitypolicyviolation` events: `violatedDirective` `script-src`, `blockedURI` `wasm-eval`.
- Model load fails with `no available backend found`; stop reason `model or run error`; wall 0.94 s.

### Extra directives

Named by the console and by the violation events: `script-src` only. `connect-src`, `worker-src` and `img-src` were not named: none.

### Code changes in this card

- `tools/v2_research/a0c_run/q2_run.py`: `Q2_PACED=1` switch (flag in `flags.js`, page `index-<arm>-<fix>-paced.html`). `pacedPass` feeds the clip frame by frame on `performance.now` slots with `setTimeout`, records start and end events with audio ms and wall ms, first-frame time, max lateness; the loop runs passes until the measure stops it. `cpu_end` adds `cpu_pct_of_one_core` and `cpu_s_by_pid`; a child spawned inside the window counts its full CPU. `wasmProbe` error slice raised 200 to 600 characters. Page records `securitypolicyviolation` events in `csp`.
- The external sampler (`sample-qt.ps1`, scratch) adds working set and peak per PID and a `finally` kill.

### Owner question (one)

The rule's "10 % of total" does not say one core or the whole machine. Both readings pass here (2.03 % and 0.07 %), so the choice only matters for a future run with more load. Which reading is the gate? Recommendation: the whole machine (the total Task Manager shows), with the one-core figure recorded beside it. The owner decides.

### Tests

`py -m pytest tests/v2_research -q -p no:cacheprovider` with `OMP_NUM_THREADS=2`, `PYTHONDONTWRITEBYTECODE=1`, scratch `ARCHEUS_HOME` and `CLAUDE_CONFIG_DIR`: `27 passed in 1.29 s` (log: scratch fyq857 `pytest.log`).

### Files (scratch fyq857, not committed)

`load-qt-arm-a-paced.json`, `qt-arm-a-paced.json`, `qt-arm-a-paced.out`, `qt-arm-a-paced.err`, `samples-qt-arm-a-paced.json`; `load-qt-arm-b-paced.json`, `qt-arm-b-paced.json`, `qt-arm-b-paced.out`, `qt-arm-b-paced.err`, `samples-qt-arm-b-paced.json`; `pytest.log`.

### Estimate and time

Estimate for this card: low 1.5 h / likely 2.5 h / high 4 h. Active time about 1.3 h.
