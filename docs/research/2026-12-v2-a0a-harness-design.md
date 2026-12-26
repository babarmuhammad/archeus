# V2-A0a harness design: Windows STT and VAD benchmark

Re-anchored 2026-12-08 (fyq1193), on base `5e88cd74`. Old text kept below. Lines marked MOVED or CHANGED give the new anchor on that base; each was opened at the cited line and at the new line, and its identifier grepped:
- MOVED: `tools/v2_research/a0a_bench.py:236-244` (`run_clip`, the per-clip wall time): now `tools/v2_research/a0a_bench.py:432` (`def run_clip`; the timer starts in its body at `:452`).

Citation check 2026-12-07 (fyq1126): MOVED: `tools/v2_research/a0a_bench.py:236-244` -> line 403 (`run_clip` defined there, moved from line 236). 

State: 2026-12-06. Research only. The harness is a stdlib-only skeleton: it times and scores
one engine callable per clip. No engine adapter is implemented, no model is downloaded and no
benchmark has been run. Card fyq791.

Scope rule: research phases add no dependency and no product code (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:98-100`).

Sources: V2 = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`; survey = `docs/research/2026-12-v2-a0a-survey.md`;
register = `docs/research/2026-12-v2-licence-register.md`; primary = `docs/research/2026-12-v2-licence-register-primary-sources.md`;
gate plan = `docs/research/2026-12-pv1-benchmark-gate-plan.md`. Anything without a source is marked UNVERIFIED.

## 1. What the harness measures

| Measure | Source | JSON field | Status in the skeleton |
|---|---|---|---|
| Processing time, per clip: wall time of the adapter call, call start to final text | V2:266 does not define it; the bench records it at `tools/v2_research/a0a_bench.py:236-244` (`run_clip`) | `processing_time_s` | measured per clip. NOT end-of-speech latency: the whole clip is passed in at once, so no speech-end time is taken |
| Endpoint latency, end of speech to final text, p50/p95/p99 | V2:266 ("end of speech to final text"; the percentile aggregation is not written yet) | none | NOT MEASURED. Needs a speech-end timestamp per clip, which the manifest does not carry (section 2), and the measure in §1a. Until then no endpoint latency number may be quoted | Label 2026-12-07 (fyq1067): built, fake-adapter tests only: manifest speech_end_s check, read_frames (stdlib wave), endpoint_row with pacer lag and no-final-text rules, summarise; --endpoint-out writes separate rows (batch key set unchanged). Still needed from the owner run: a real streaming adapter in STREAM_ENGINES (all stubs), hand-marked clips, the first measured run.
| Time to first partial | V2:266 | `first_partial_s` | measured when the callable is a generator: seconds from the call start to its first yielded string. Null for a plain-string engine (no partial was observed; it is not set to the final latency) |
| Real-time factor | card fyq791 requirement; not in V2:264-275; the gate plan has RTFx at EXT:672 and asks for 5 s, 30 s and 5 min clips (`gate plan:180`, PV1-Q6) | `rtf` = elapsed / `duration_s` | measured per clip |
| WER | V2:267 | `wer` | measured: word-level edit distance over whitespace-split words; CER and text normalisation are open (section 6) |
| CPU while transcribing (process CPU seconds, all threads) | V2:268 asks for CPU; the seconds form is a card choice | `cpu_time_s` | measured with `time.process_time()` around the call |
| Peak CPU %, peak RAM, VRAM | V2:268 | `peak_ram_mb` | measured per clip as the whole-process peak so far, in MB: Windows PeakWorkingSetSize via ctypes (`GetProcessMemoryInfo`), POSIX `ru_maxrss` (kB on Linux, bytes on macOS). Peak CPU % and VRAM not measured |
| VAD false start and false stop | V2:273 (false start, false stop, clipped onset, cost per chunk) | `false_start`, `false_stop` | text-level proxy, see below; segment-level rates and clipped onset not implemented |
| Clipped onset, cost per chunk | V2:273 | none | not implemented: needs speech intervals in the manifest (UNVERIFIED how to label them; V2 gives no format) |
| Offline proof, network capture | V2:269 | none | not implemented: needs an external capture tool |
| Punctuation and casing | V2:271 | none | not implemented |
| Interruption | V2:272 | none | not implemented |

**VAD proxy (card definition, not from V2).** A clip whose `reference` is empty is a silence or noise clip:
`false_start` is true when the engine returns any non-blank text for it, false otherwise. A clip with a non-empty
`reference` is speech: `false_stop` is true when the engine returns no text for it, false otherwise, and
`false_start` is null. This is a text-level proxy: it does not see segment boundaries, so it cannot measure
the rates V2:273 asks for. It is a first sample only.

**Hardware and conditions.** The classes are at V2:277-283; each result is per candidate and CPU-only and GPU
separately (V2:262). A macOS result predicts nothing on Windows (V2:285).

**Thresholds.** None applied. The gate plan lists them as owner questions (`gate plan:176` WER within 2 points of the best;
`gate plan:177` 2 GB peak RAM on the low-end class, where the 2 GB figure has no source in the repo; `gate plan:175`
the p95 latency target is also unsourced).

### 1a. Endpoint latency: the measure A1 needs (designed, not built) Label 2026-12-07 (fyq1067): built as code (tools/v2_research/a0a_bench.py endpoint mode, tests/v2_research/test_a0a_endpoint.py), not measured. Still needed: a streaming adapter, hand-marked clips with speech_end_s, and the owner run.

- **Speech end (start event):** `speech_end_s`, the second in the clip where the speaker stops. The recorder writes it
  by hand beside `duration_s`; null for silence and noise clips. It is not taken from an engine's own endpointer, which
  would measure the engine against itself.
- **Final text (end event):** the wall-clock time at which the adapter returns final text, with the clip fed in 100 ms
  frames paced at real time (frame at audio second t is sent at wall second t). Endpoint latency = final text time minus
  the wall time of the frame at `speech_end_s`. Pacing adds no latency; an engine that lags real time shows it.
- **Adapter:** must accept frames. The current shape takes a whole clip (`run_clip`, `a0a_bench.py:236-244`), so this is
  a later implementation card. `processing_time_s` stays as is and is never quoted as endpoint latency.
- **Runs and aggregation:** 3 runs per clip, as for cold and warm start. Pool all clip-runs of one candidate, device
  (CPU or GPU, separately), condition and thread cap; percentiles p50, p95, p99 by nearest rank. A percentile is printed
  only with at least 20 clip-runs in the pool; below that the cell reads "too few samples".
- **Target:** none set here. The p95 target is open: PV1-Q1 and `runs\owner-questions-r55.md`, fyq991 section.

## 2. Input manifest

JSON lines, UTF-8, one clip per line. `load_manifest` refuses a line missing any required field and names the file, the
line number and the field.

```json
{"audio": "clips/clean_001.wav", "reference": "open the mission board", "language": "en", "condition": "clean", "duration_s": 2.4}
```

| Field | Meaning |
|---|---|
| `audio` | path to a recorded clip; never decoded by the harness |
| `reference` | the human transcript for WER; empty for silence and noise clips |
| `language` | language tag, e.g. `en`, `it` (V2:267 wants Italian as its own set) |
| `condition` | label from the fixed set in V2:267: clean, noisy, accented, developer vocabulary, Italian; silence and noise for the VAD proxy |
| `duration_s` | clip length in seconds, written by the recorder. Added by this card: RTF needs it and no decoder is allowed. V2 names no duration field |

The clip set itself does not exist yet. No clip has been recorded.

## 3. Output

One JSON object per clip per engine, written to `--out` as JSON lines:

```json
{"engine": "faster-whisper", "audio": "clips/clean_001.wav", "language": "en", "condition": "clean", "audio_duration_s": 2.4, "hypothesis": "open the mission board", "wer": 0.0, "processing_time_s": 0.4123, "rtf": 0.1718, "cpu_time_s": 1.2, "false_start": null, "false_stop": false, "first_partial_s": null, "peak_ram_mb": 812.4, "error": null}
```

A failed clip keeps its line with `error` set (`ExceptionType: message`). The exit code is 1 if any clip failed.
The key set is pinned by `tests/v2_research/test_a0a_harness.py`.

## 4. Engine adapter shape

One function per engine, signature `adapter(audio_path: str)` returning `str`, or a generator of `str` (see below), registered in `ENGINES` in
`tools/v2_research/a0a_bench.py`. The skeleton has three stubs (`faster_whisper`, `whisper_cpp`, `sherpa_onnx`), each
raising `NotImplementedError` with the engine name. A stub is a recorded error, not a silent pass.

An adapter may instead be a generator of strings: each yield is a partial, the last yield is the final text. The
harness times the first yield (`first_partial_s`) and takes the last one as the hypothesis. A plain `str` return still
works and leaves `first_partial_s` null. Yielded strings are assumed cumulative (each one is the text so far).

**Peak RAM definition.** `peak_ram_mb` is the whole process peak so far, read after each clip (also on failed clips), not a per-clip figure.
Why: all clips of one run share one process, and a per-clip figure would need one subprocess per clip, which this card
does not ask for. The value is monotonic within a run and includes the interpreter and any model loaded by the engine.
The peak of a run is the value on its last line. One engine per invocation (`--engine`), so runs are comparable.
Checked on Windows: a 64 MB `bytearray` raised the reading by 64.0 MB. The POSIX `resource` branch (Linux kB, macOS
bytes) has not been executed on this machine.

VAD adapters (Silero, webrtcvad, TEN) are not stubbed: the VAD measures in section 1 need labelled clips first.

## 5. Licence status

Source is the register, with the later primary-source file and survey r2 beside it. The register lags both:
it still carries several items as CONFLICT or UNKNOWN that the later sources have closed, and those are noted below.
Code and weights are separate rows; both must be clear before a shipped or gated use.

| Candidate | Code licence | Weights licence | Use in A0a |
|---|---|---|---|
| faster-whisper | MIT, CLEAR (register:43) | Whisper weights: register UNKNOWN (register:44); primary row 2 RESOLVED-CONFLICT, two cards name apache-2.0 and mit for different files, whisper.cpp ggml card not read (primary:24, :77-80) | local benchmark: yes; weights not clean Correction 2026-12-07 (fyq1065): register row 1 is at register:47 (not :43). Whisper weights: register row 2 is CONFLICT at register:48, not UNKNOWN and not :44, since 2026-12-06 (commit cb1f8e42). RESOLVED-CONFLICT is the primary-sources label (primary:13), not a register status. |
| whisper.cpp / pywhispercpp | MIT, CLEAR (register:46, :47) | as above (register:44, primary:24) | local benchmark: yes Correction 2026-12-07 (fyq1065): register rows 4 and 5 are at register:50 and :51 (not :46 and :47). The weights row is register:48, status CONFLICT. |
| sherpa-onnx runtime | Apache, CLEAR (register:49) | model chosen per run | benchmark with non-Parakeet models only Correction 2026-12-07 (fyq1066): register row 7 is at register:53 (not :49); CLEAR, unchanged. |
| onnxruntime (Python) | MIT, CLEAR (register:51) | not applicable | runtime dependency only Correction 2026-12-07 (fyq1066): register row 9 is at register:55 (not :51); CLEAR, unchanged. |
| onnx-asr | register UNKNOWN (register:50); primary row 8 RESOLVED-CLEAR, MIT (primary:27) | not applicable | driver only; not stubbed Correction 2026-12-07 (fyq1066): register row 8 is at register:54 and its status is CLEAR (MIT, PRIM:27), not UNKNOWN. |
| Parakeet TDT v3 | not applicable | CONFLICT: CC-BY-4.0 on the HF card vs NVIDIA Open Model License on the build page (register:53; PARA:38) | blocked for gate, engine choice, NOTICE and bundling (V2:78); gate plan PV1-Q10 says an internal result may not count toward any gate (`gate plan:184`). Not stubbed Correction 2026-12-07 (fyq1066): register row 11 is at register:57 (not :53); CONFLICT, unchanged. |
| Parakeet EOU 120M | not applicable | NVIDIA Open Model License, CLEAR by register (register:54) but reference only (V2:78) | not benchmarked Correction 2026-12-07 (fyq1066): register row 12 is at register:58 (not :54); CLEAR, unchanged. |
| Silero VAD | MIT per survey r2: repo LICENSE and PyPI 6.1.0 classifier; the CC BY-NC text is badge alt text (survey:87, gap 5 closed at survey:134). Register still CONFLICT (register:55) [STALE-LABEL fyq1037: register row 13 CLEAR, MIT, tag v6.0 read 2026-12-07 (2026-12-v2-licence-register.md:58).] | same package | not stubbed; PV1-Q11 says read the LICENSE at the release tag before any Silero number counts (`gate plan:185`) Correction 2026-12-07 (fyq1066): register row 13 is at register:59 (not :55) and its status is CLEAR (MIT), not CONFLICT. |
| webrtcvad | MIT, CLEAR (register:57) | not applicable | no Windows wheel, source build needed (survey:109) Correction 2026-12-07 (fyq1066): register row 15 is at register:61 (not :57); CLEAR, unchanged. |
| TEN VAD | Apache 2.0 with additional conditions per survey r2 (survey:97, gap 6 closed at survey:135) and primary row 16 (primary:29, RESOLVED-CONFLICT with the Gitee mirror). Register still CONFLICT (register:58) | not applicable | not in V2 §3.1; out (`gate plan:182`, PV1-Q8) Correction 2026-12-07 (fyq1066): register row 16 is at register:62 (not :58); status CONFLICT, unchanged. |
| Moonshine English streaming | MIT per HF metadata and the repo LICENSE (survey:74; primary:30). Register still says "text not shown" (register:59) | same | not stubbed; out until owner adds it (`gate plan:182`) Correction 2026-12-07 (fyq1066): register row 17 is at register:63 and its status is CLEAR (MIT, PRIM:30 #24), not 'text not shown'. |
| Moonshine non-English legacy | Moonshine Community License, non-commercial above US$1,000,000 revenue (survey:75, gap 4 closed at survey:133; primary:30). Register UNKNOWN (register:60) | same | out of scope (primary:181, Q15; not named in the gate plan) Correction 2026-12-07 (fyq1066): register row 18 is at register:64 and its status is CLEAR (was UNKNOWN; PRIM:30 #24). CLEAR here means recorded, not permissive: the legacy non-English non-streaming models are under the Moonshine Community License. |
| Vosk | Apache, RESOLVED-CLEAR (primary:26); register UNKNOWN (register:48) | not applicable | stale release (survey:31-32); out (`gate plan:182`, PV1-Q8) Correction 2026-12-07 (fyq1066): register row 6 is at register:52 and its status is CLEAR (Apache 2.0, PRIM:26 #15), not UNKNOWN (register:48). |
| Windows built-in speech recognition | STILL-UNKNOWN (register:62; primary:32) | not applicable | out (`gate plan:183`, PV1-Q9) Correction 2026-12-07 (fyq1066): register row 20 is at register:66 and its status is UNKNOWN. STILL-UNKNOWN is the primary-sources label (PRIM:32), not a register status. |

Clean by register for code: faster-whisper, whisper.cpp, pywhispercpp, sherpa-onnx, onnxruntime, webrtcvad. Clean by
primary source for code: onnx-asr and Vosk (not used in A0a). No model weight is clean yet: Whisper weights are in conflict
or unread, and the other weight candidates are blocked or out. So A0a may measure engines; no A0a result may be a
shipping choice until the weights rows close.

## 6. Open items the skeleton does not close

- Text normalisation for WER (case, punctuation, numbers) and CER: not specified in V2 or the survey (UNVERIFIED). Skeleton
  does no normalisation.
- Empty-reference convention: skeleton returns 0.0 for empty hypothesis and 1.0 otherwise. This is a card choice, not from a source.
- VRAM is not measured (no GPU reader in the stdlib harness).
- Segment-level VAD false start, false stop and clipped onset, and the label format for speech intervals: not specified (UNVERIFIED).
- Hardware matrix: no machine is named in any source (`gate plan:181`, PV1-Q7).
- Survey gaps 1-10 (`docs/research/2026-12-v2-a0a-survey.md:130-139`) remain the measurement backlog. Gaps 4-6 are closed by survey r2 (lines 133-135).
- Blazing endpointing parameters (V2:74) are unverified: survey row 9 says "not re-checked" (survey:151); register row 19 has no URL (register:61).
- Clip set: none recorded; the fixed set of V2:267 is not built.

## 7. Run rules (PC load)

Source: the user's global CLAUDE.md "Heavy processes" rule (not in this repo). Before any run:

1. Check CPU load (`Get-CimInstance Win32_Processor`), free RAM (`Win32_OperatingSystem`), GPU (`nvidia-smi`) when an adapter uses GPU, and list the top processes.
2. Do not start if CPU load is above about 60 %, free RAM is under about 4 GB, GPU is above about 70 %, or another of our heavy jobs runs. Report the numbers and wait for the owner.
3. Run at below-normal priority, with no console window, and cap threads (`OMP_NUM_THREADS` and the runtime's intra-op count) at half the cores or fewer.
4. Small sample first: `--limit 10` is the default. Time it, state the estimated full duration and the PID, then run the rest in the background, one job at a time, with a time limit.
5. If the PC lags, stop only the PIDs this run started.

## 8. Commands

```
python tools/v2_research/a0a_bench.py --manifest <manifest.jsonl> --engine faster-whisper --out <out.jsonl>
python -m pytest tests/v2_research/test_a0a_harness.py
```

No command in this document has been run on a benchmark clip.
