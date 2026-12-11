# V2-A1 endpoint latency: measure design (card fyq1028, work item W2)

State: 2026-12-07. Research and design only. No code, no test, no clip, no engine run. Base: `3fb04b8d`.
Owner decisions are marked OWNER. Anything the repo does not say is marked UNKNOWN. Recommendations carry
their basis, or "basis: none in repo".

Sources: V2 = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`; readiness = `docs/research/2026-12-v2-a1-readiness.md`
(rows E15, E16, conflict C3); A0a design = `docs/research/2026-12-v2-a0a-harness-design.md` (A0a-H); bench =
`tools/v2_research/a0a_bench.py`; test = `tests/v2_research/test_a0a_harness.py`; owner answers r59 =
`D:\Archeus\.collab\runs\owner-answers-r59.md`; owner questions r55 = `D:\Archeus\.collab\runs\owner-questions-r55.md`.

## 0. Problem

The A1 gate asks for a latency that the A0a harness does not measure. A0a-H:18 records "NOT MEASURED. Needs a
speech-end timestamp per clip". The bench times a whole clip handed in at once (`a0a_bench.py:454-462`), so it
records processing time, not end-of-speech latency. Readiness C3 (`2026-12-v2-a1-readiness.md:124`) says A0a
results are not A1 gate evidence until this measure exists. Codex design-v2plan6 #3 (`owner-questions-r55.md:685`)
recommends two measures kept apart:

- **batch processing time**: what A0a already records (`processing_time_s`), never quoted as latency;
- **endpoint latency**: speech end to final text, the one the gate names.

## 1. The two measures and the gate text

**Gate text** (V2:150, A1 acceptance): "endpoint latency p95 (end of speech to final text, measured as A0a harness
design §1a) within the target the owner sets (PV1-Q1; open, `runs\owner-questions-r55.md` fyq991-Q1)."

**Batch processing time** (kept as is):
- Start: `t0 = time.perf_counter()` just before the adapter call, `a0a_bench.py:454`.
- Stop: after the adapter returns its final string, `a0a_bench.py:462` (`elapsed`), written as `processing_time_s` (`:469`).
- Clock: `perf_counter`, seconds, rounded to 4 places.
- Final text: the return value of a plain-string adapter, or the last yielded string of a generator (`_consume`,
  `a0a_bench.py:416-426`).
- It includes model load on the first clip of a process: `faster_whisper` loads inside the call
  (`a0a_bench.py:158-171`), and `load_s` is only split out as a side field (`:181`, `:474`). So `processing_time_s`
  is not a warm-only figure. This is a defect of the current measure, to be kept in mind when quoting it.

**Endpoint latency** (new, per clip, per run):
- Start event: **speech end**, `speech_end_s`, a clip-relative second written by the recorder (A0a-H:45-47).
- Stop event: **final text**, the wall time at which the adapter yields the final text for that clip (A0a-H:48-50).
- Value: `endpoint_latency_s = final_text_s - speech_end_s`, both measured from the same stream start `stream_t0`
  (the `perf_counter` read immediately before the first frame is handed to the adapter). Seconds, 4 places.
- What counts as final text: the last cumulative string the adapter yields before it ends, with the stream
  closed. A revised partial that arrives later is not final. A stream that ends with no text is not a latency:
  the row records `endpoint_error = "no final text"`, and the run counts as a failure in the sample count.
- Clock: `perf_counter` only; no wall-clock `time.time()` (it can step).
- Units: seconds. Percentiles in seconds to 3 places.

**Current bench gap:** `_consume` keeps only the first yield time (`a0a_bench.py:422-425`). The last yield time is
Corrected 2026-12-11 (r76): true for the batch path only. `_consume` (`tools/v2_research/a0a_bench.py:416-426`) keeps the first yield time and the last text, not the last yield time. The streaming path `run_endpoint` (`a0a_bench.py:587`) records `final_text_s` from the last piece (`pieces[-1]`, `:547-549`, with `stream_t0` at `:528`).
Corrected 2026-12-11 (r77): the stream timestamps and `final_text_s` named above are in `endpoint_row` (`tools/v2_research/a0a_bench.py:501`, def; `stream_t0` at `:528`, `pieces[-1]` at `:547`, `final_text_s` set at `:549`, `return rec` at `:551`), not in `run_endpoint` (def `:587`). `run_endpoint` calls `endpoint_row` at `:596`.
not recorded. It must be recorded (section 3).

## 2. Speech-end mark per clip, without VAD

**Owner rule.** No VAD in A1: "Q-A1-14 no VAD in A1" (`owner-answers-r59.md:48`). V2:138 ("VAD and endpointing")
is stale on this point, as readiness C2 says (`2026-12-v2-a1-readiness.md:123`).

**Live product mark.** Activation is push-to-talk only (V2:429; V2:191: the hotkey opens capture "only while the
key is held or pressed"). Nothing is captured outside a push-to-talk act (V2:148). Under Q-A1-14 nothing in A1
detects the speaker's last word, so the only observable event in the live path is the **key release**. Two
consequences:

1. Key release is an upper bound on speech end: the user releases after the last word. Release-to-final-text
   therefore includes the user's release delay, which is not engine latency.
2. The live A1 reading and the clip measure do not share a mark unless the gate names one. UNKNOWN in the repo
   which mark the owner means by "end of speech". Owner decision: **OWNER-Q1: does the A1 gate use speech end
   (clip annotation, engine-side) or key release (live, includes release delay)?** Recommendation: the gate uses
   speech end, because that is what V2:150 says; the live build also logs key-release-to-final-text as a
   separate, labelled number so the owner can see the difference. Basis: V2:150 wording; the release-delay
   argument above.

**Clip mark (test clips).** The recorder listens to each clip and writes `speech_end_s` by hand (A0a-H:45-47). The
harness does not detect it. Rules:

- Mark = the second where the last speech sound ends (before the trailing silence), to 10 ms.
- Silence and noise clips: `speech_end_s` is null (A0a-H:47). They are not used for latency.
- Trailing silence is fixed and recorded: `trailing_silence_s = duration_s - speech_end_s`. Engines that finalise
  only at end of stream (no endpointer) show latency ≈ trailing silence plus compute. Without a recorded
  trailing silence, two clips cannot be compared. Recommendation: 1.0 s of trailing silence on every speech clip,
  so the stream always ends after the speech. Basis: none in repo; the endpointing window of 50-350 ms (V2:74)
  must fit inside it.
- The mark is checked, not trusted: a second annotator marks 20 % of the clips (at least 5), and the two marks must
  agree within 50 ms or the clip is re-marked. Recommendation: 50 ms. Basis: none in repo.
- Public corpora: the clip-source note says transcript format and alignment were not read (UNVERIFIED,
  `2026-12-v2-a0a-clip-sources.md:27`). Until someone reads them, UNKNOWN whether word timing exists to derive
  speech end. Assume hand marking for every clip.
- Hand marking is people time. Its cost per clip is UNKNOWN; it is not in the code estimate (section 6).

## 3. What the harness must add

Built on the existing A0a structure. Nothing below changes the batch line.

**3.1 Manifest** (`a0a_bench.py:16`, `REQUIRED`; A0a-H section 2):
- Add optional `speech_end_s` (float or null) and `trailing_silence_s` (derived, not typed). Keep `REQUIRED`
  unchanged, so existing batch manifests still load. Endpoint mode refuses a speech clip with null `speech_end_s`,
  and names the file, the line and the field, as `load_manifest` does now (`:131-133`).
- The "audio is never decoded" rule (A0a-H:69) is a constraint on the design. The paced feeder (3.2) needs sample
  data. Options: (a) read PCM WAV with the stdlib `wave` module, which is not a decoder, and require 16 kHz mono
  16-bit PCM clips (the sample rate the whisper.cpp path already assumes, `a0a_bench.py:231`); (b) convert clips
  at recording time. Recommendation: (a). Basis: `wave` is stdlib (no new dependency, V2 scope rule
  `ARCHEUS_V2_ASSISTANT_LAYER.md:98-100`). Owner or reviewer must accept that `wave` is a reader and not a decoder.

**3.2 Paced feeder** (new function in `a0a_bench.py`, not a change to `run_clip`):
- Reads the WAV, yields 100 ms frames (A0a-H:48-49). At 16 kHz mono 16-bit, a frame is 3200 bytes.
- Frame at audio second `t` is handed out at wall second `stream_t0 + t` (A0a-H:49-50). Pacing is `time.sleep`
  to the next deadline; the deadline is computed from `stream_t0`, so the error does not accumulate.
- The feeder runs on its own thread or generator, not inside the adapter's thread. If the adapter blocks the
  feeder, the lag is the adapter's compute and would be misread as pacing.
- Records `pacer_max_lag_s`: the largest gap between deadline and actual hand-out, per run. Recommendation: a run
  whose `pacer_max_lag_s` exceeds 50 ms is marked `endpoint_error = "pacer lag"` and does not enter the pool.
  Basis: none in repo. Windows timer resolution is UNVERIFIED on this machine; the lag must be measured, not assumed.

**3.3 Adapter interface.** Current shape: `adapter(audio_path) -> str` or a generator of cumulative strings
(A0a-H:88-96). The streaming shape must accept frames:

- `stream_adapter(frames) -> Iterator[str]`: `frames` is an iterator of 3200-byte PCM frames paced by the feeder;
  the adapter yields cumulative text; the last yield is final.
- Registered beside `ENGINES` (`a0a_bench.py:259`) under a separate registry, `STREAM_ENGINES`, so the batch
  `ENGINES` entries and `run_clip` stay as they are.
- Stubs only in this design. Which candidate can stream is UNKNOWN: faster-whisper's README is batch-only
  (`2026-12-v2-a0a-survey.md:229`, UNKNOWN); whisper.cpp has a `whisper-stream` example that samples the mic every
  0.5 s (`survey:26`, VENDOR-CLAIM, microphone-driven; piped frames UNKNOWN); sherpa-onnx Parakeet streaming is
  UNKNOWN (`survey:131`). A candidate with no streaming path is recorded as "no streaming adapter", not measured
  by chunked batch calls, because that would not be end-of-speech latency. (see Open design gaps r75-1)

**3.4 Timestamps recorded per run** (stream-relative seconds, from `stream_t0`):
- `first_frame_s` (0.0 by construction; kept to check the feeder start);
- `speech_end_s` (from the manifest);
- `first_partial_s` (existing field meaning, now on the stream clock);
- `final_text_s`: the time of the last yield (the change to `_consume`, `a0a_bench.py:416-426`);
Corrected 2026-12-11 (r76): the stream-relative timestamps are not in `_consume`. They are in `run_endpoint` (`tools/v2_research/a0a_bench.py:587`): `stream_t0` at `:528`, each piece stamped at `:534`, `final_text_s` set at `:549`. A change for `final_text_s` belongs in `run_endpoint`; `_consume` (`:416-426`) is the batch path.
Corrected 2026-12-11 (r77): the sentence above names the wrong function. The stamps are in `endpoint_row` (`tools/v2_research/a0a_bench.py:501`, def; `final_text_s` at `:549`), so a change for `final_text_s` belongs in `endpoint_row`; `run_endpoint` (`:587`) only calls it (`:596`).
- `stream_end_s`: the time the feeder hands out the last frame (= `duration_s`, checked);
- `pacer_max_lag_s`.

**3.5 Result row fields.** The batch line keeps its key set. The test pins it at
`tests/v2_research/test_a0a_harness.py:67-72`. Adding endpoint keys to that line would edit a pinned set, which
the common rules forbid without an owner call. Recommendation: write endpoint rows to a separate output (`--endpoint-out`),
one JSON line per clip-run, with fields:

`engine`, `device` (cpu or gpu), `audio`, `condition`, `language`, `run_index` (1 to 3), `start` (cold or warm),
`speech_end_s`, `trailing_silence_s`, `first_partial_s`, `final_text_s`, `endpoint_latency_s`, `pacer_max_lag_s`,
`threads`, `cpu_load_pct_before` (median of the five samples, section 4), `hypothesis`, `wer`, `endpoint_error`.

## 4. Run protocol

**Clip set.** None exists (A0a-H:75; `a0a_bench.py` has no clips). The V2 fixed set is clean, noisy, accented,
developer vocabulary, Italian (V2:267), plus silence and noise (A0a-H:72). Recommendation for the first sample:
20 distinct speech clips, 2 to 6 s each, four per condition in the five conditions, and 4 silence or noise clips
for the VAD proxy (not latency). Basis: none in repo for the count; the Italian condition is required by Q-A1-12
(`owner-answers-r59.md:48`).

**Repeats and cold and warm.** A0a-H:53 says "3 runs per clip, as for cold and warm start", without defining
them. Proposed definition (the bench caches models per process, `a0a_bench.py:169-171`, and runs whisper.cpp as a
new process per clip, `:95-105`):

- Cold = a new process, model not loaded, the first clip of the run. Model load is outside the endpoint window
  (load happens before `stream_t0`), and is reported as `load_s`.
- Warm = the same process after load; runs 2 and 3 of each clip, and the rest of the clip set.
- whisper.cpp is cold on every clip by construction, because it is one process per clip. Its warm numbers are
  not measurable with the current bench; UNKNOWN whether a warm whisper.cpp path exists without a change to the
  subprocess design.

**Pool and sample size.** Three runs of one clip are not independent: same audio, same model, same process. The
honest unit of sample count is the **distinct clip**, not the clip-run.

- Percentile: nearest rank, index `ceil(p * n) - 1` on the sorted values (A0a-H:53-55).
- Current floor: 20 clip-runs (A0a-H:54-55). Recommendation: raise to **60 clip-runs and at least 20 distinct clips**
  before a p95 is printed. Why: with n = 20, nearest-rank p95 is the 19th of 20 values, so one sample sits above it;
  with n = 60 it is the 57th, so three sit above. Below the floor the cell reads "too few samples", as A0a-H:55.
  Basis: the rank arithmetic; the 60 figure is a recommendation, basis none in repo.
- p50 and p99 use the same rule; p99 needs at least 100 clip-runs, so it is not printed below that. Recommendation,
  basis: the same arithmetic.

**Machine state.** The global heavy-process rule applies (A0a-H:147-155): CPU load under 60 % (five samples, two
seconds apart, median), free RAM over 4 GB, no other heavy job of ours, below-normal priority, no console window,
threads at most half the cores (the bench default, `a0a_bench.py:119`). Additional recommendation: record the
power mode and whether the machine is on battery in the run header, because the mainstream class (V2:283) is a
laptop and battery mode changes clocks. Basis: none in repo for the battery effect; UNKNOWN on this machine.

**Order of work.** 10 clips first, time them, state the full duration and the PIDs, then the rest in the
background, one job at a time, with a time limit (A0a-H:151-154).

## 5. Threshold the owner must set (E15, Q-A1-5, Q-A1-6)

Status: E15 OPEN-OWNER (`2026-12-v2-a1-readiness.md:37`); Q-A1-5 and Q-A1-6 stay open "until the A0a report"
(`owner-answers-r59.md:48`). The only number in the repo is the recommendation in PV1-Q1 (`pv1-benchmark-gate-plan.md`, table row
PV1-Q1) and fyq991-Q1 (`owner-questions-r55.md:932`): **p95 at or under 1.0 s, CPU only, under the thread cap**.
Basis: none in repo for the number. The gate plan cites V2:278 and V2:279 for the hardware classes; on this base
they are at V2:282 and V2:283.

Recommended one number per engine class:

| Engine class | Recommended p95 | Why |
|---|---|---|
| CPU engine, mainstream class (V2:283, 8 cores, 16 GB) | **1.0 s**, endpoint latency, speech-end mark | the gate's only stated number (PV1-Q1, fyq991-Q1); V2 measures CPU and GPU apart (V2:266) and A1 is recommended CPU only |
| CPU engine, low-end class (V2:282, 4 cores, 8 GB) | **report only** until a first sample exists; then owner sets it | PV1-Q4 says report only until the spread is seen; 1.0 s on 4 cores may fail for reasons the design cannot fix |
| GPU engine (V2:285-286) | **no A1 number** (report only) | A1 is recommended CPU only (PV1-Q1); a GPU number would make the CPU gate look easier than it is |

Two cautions for the owner, both UNKNOWN in the repo:

- A batch engine that decodes after the endpoint pays decode time inside the 1.0 s. A 5 s utterance at real-time
  factor 0.2 costs 1.0 s of decode alone. The 350 ms endpointing window (V2:74) leaves about 0.65 s. Whether the
  1.0 s target is reachable depends on the engine's real real-time factor, which no run has measured (`A0a-R`,
  NO ENGINE MEASURED). Recommendation: set the number after the first 20-clip sample, not before.
- The number applies to one mark. If OWNER-Q1 picks key release, the target must be restated for release.

## 6. Estimate (code only; hours; low / likely / high)

Base for the split: readiness W2 is 4 / 8 / 16 h (`2026-12-v2-a1-readiness.md:74`). The split below adds the
pacer and the aggregation that W2 does not name.

| Part | Low | Likely | High |
|---|---|---|---|
| 1. Manifest: optional `speech_end_s`, endpoint-mode validation (3.1) | 1 | 1.5 | 2 |
| 2. Paced WAV feeder on its own thread, `pacer_max_lag_s` (3.2) | 2 | 3 | 5 |
| 3. `_consume` last-yield time; `STREAM_ENGINES` registry and stub (3.3, 3.4) | 1 | 1.5 | 2.5 |
| 4. Endpoint row writer, separate output, cold and warm tagging (3.5, 4) | 1 | 1.5 | 2 |
| 5. Pool, nearest-rank percentiles, sample-count rule (4) | 0.5 | 1 | 1.5 |
| 6. Tests: fake streaming engine, pacer lag, percentile floor, batch key set unchanged, manifest refusal | 1 | 1.5 | 2.5 |
| **Code total** | **6.5** | **10** | **16.5** |

Not in the code total: hand marking of speech end per clip (UNKNOWN minutes per clip; double-marking 20 %),
recording the clip set, and the first measurement run. The first run is a separate card under the run rules.

## 7. Deviations and open items

- The gate plan cites V2:278 and V2:279 for hardware (`pv1-benchmark-gate-plan.md`, PV1-Q3 and PV1-Q7); the base has
  them at V2:282 and V2:283.
- A0a-H:53 ("as for cold and warm start") is undefined; section 4 proposes a definition.
- `processing_time_s` on the first clip includes model load (section 1). Not changed here.
- The sample-count floor (20 clip-runs, A0a-H:54-55) is too low for p95 with three repeats of one clip;
  section 4 proposes 60 clip-runs and 20 distinct clips.
- No test was run. This card is a design note; no code changed, so no test log exists for it.

## Open design gaps (Codex r75, 2026-12-10)

Source: `D:\Archeus\.collab\reviews\CODEX-REVIEW-design-v2-r75-phases.md` (VERDICT: CHANGES, rows 1 and 2) and `D:\Archeus\.collab\runs\triage-codex-design-v2-r75.md` (r75-1 and r75-2 REAL). Cite check at base `130971f9` (card fyq1371): each cite is marked below as opened at base. Nothing here is decided. Each item is a proposal for the owner, carried by owner question Q138 in `D:\Archeus\.collab\runs\owner-questions-r55.md` (part (a) for item 1, part (b) for item 2). No threshold, gate or acceptance text in this note is changed. Codex r75-3 (whisper.cpp runs labelled warm) is fixed in code at `9e7c1e49`, so it has no entry here.

1. **r75-1. The bench's windowed path gives endpoint numbers for engines with no streaming API (P2 in Codex r75; this note `:122-123`; `tools/v2_research/a0a_bench.py:275-305`, `_window_stream` and its callers `faster_whisper_stream` and `whisper_cpp_stream`; `run_endpoint` at `:587`).** Section 3.3 (`:122-123`) says a candidate with no streaming path is recorded as "no streaming adapter", not measured by chunked batch calls. `_window_stream` does exactly that: it re-decodes the growing audio every `STREAM_STEP_FRAMES` frames and once on all audio at the end, and `run_endpoint` writes those rows as endpoint results. Its docstring says "Design 3.3 leaves the method open", which the design text at `:122-123` does not support. Effect: endpoint rows exist for engines that the design says must be recorded as unmeasured.
   PROPOSED: Q138 (a), recommendation (2): keep the windowed numbers but label them "windowed batch, not streaming" and never use them for the A1 gate. Option (1), dropping the windowed path and recording those engines as unmeasured for endpoint latency, is the design's rule as written. Not decided; owner question Q138 (a).

2. **r75-2. The A2 readiness gate is circular (P2 in Codex r75; layer `:101-105` and `:176-178`; A0b design `:39`).** Layer `:101-105` says a production phase is "ready" only when four things hold, the last being an explicit go-ahead, and production work starts only after readiness. Layer `:176-178` says "A2 is not ready until that probe report exists", and the report must come "from a playback probe in the A2 build". A0b design `:39` says the A0b adapter has no cancel operation, so the harness cannot supply the report. The report needs the A2 build, the A2 build needs readiness, and readiness needs the report. This note records the gap only; the layer doc and the A0b design are not edited here.
   PROPOSED: Q138 (b), recommendation: make the playback report an A2 exit criterion, and require at A2 entry only an approved probe design and the cancel contract (the open fyq991-Q2). Not decided; owner question Q138 (b).
