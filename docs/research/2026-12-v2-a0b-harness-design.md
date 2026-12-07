# V2-A0b harness design: Windows TTS benchmark

Citation check 2026-12-07 (fyq1126): MOVED: tools/v2_research/a0a_bench.py:84 -> line 371 (quote: GetProcessMemoryInfo). 

State: 2026-12-06. Research only. The harness is a stdlib-only skeleton: it times one engine
adapter per sentence and writes the measurements. No engine adapter is implemented, no voice or
model is downloaded, no audio is produced and no benchmark has been run. Card fyq803.

Scope rule: research phases add no dependency and no product code (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:97-100`).
Sources: V2 = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`; survey = `docs/research/2026-12-v2-a0b-tts-survey.md`;
register = `docs/research/2026-12-v2-licence-register.md`; T-1082 = `docs/research/T-1082-voice-shell-licences.md`;
A0a design = `docs/research/2026-12-v2-a0a-harness-design.md`. Anything without a source is marked UNVERIFIED.

## 1. What the harness measures

The A0b question (V2:121-124, V2:294-312): latency to first audio, quality on a fixed text set,
interruption, streaming, offline operation, resources, Windows API route, licence. This card
automates the timing and resource part. The rest is listed in section 2.

| Measure | Source | JSON field | How it is measured |
|---|---|---|---|
| Time to first audio chunk, per sentence | V2:303 ("time to first audio for a sentence; streaming by sentence chunk"); survey:111-113 | `time_to_first_chunk_s` | seconds from the adapter call to the first chunk pulled from the payload. For a plain-bytes payload it equals `total_synthesis_s` (the whole sentence arrives at once) |
| Total synthesis time, per sentence | survey:112 ("for one sentence and for a paragraph") | `total_synthesis_s` | seconds from the adapter call until the payload is fully consumed. Paragraphs are not in the manifest yet (UNVERIFIED need; the survey names them, the card does not add them) |
| Real-time factor | card brief; not in V2:303-310. The A0a design uses the same definition for STT (`docs/research/2026-12-v2-a0a-harness-design.md:19`) | `rtf` | `total_synthesis_s / audio_duration_s`. Below 1.0 means faster than real time |
| Output sample rate | card brief; V2 names no format (UNVERIFIED) | `sample_rate` | returned by the adapter |
| Output duration | card brief | `audio_duration_s` | `audio_bytes / (sample_rate * 2)`: 16-bit mono PCM, 2 bytes per sample. The harness refuses an odd byte count. No decoder, no audio library |
| Process peak RAM, HARNESS PROCESS ONLY (engine subprocesses are not counted) | V2:308 ("CPU and RAM while speaking"); survey:116 | `peak_ram_mb` | whole-process peak so far of the harness, read after each sentence (`tools/v2_research/a0b_bench.py:108`), from `peak_ram_mb()` imported from `tools/v2_research/a0a_bench.py` (same definition as `docs/research/2026-12-v2-a0a-harness-design.md` section 4) |

Not automated by this card (each is a named A0b item with no measure in the card):

| Item | Source | Status |
|---|---|---|
| Naturalness and Italian quality | V2:304 (listening test, English and Italian, fixed text set); survey:118 | by the owner, section 3 |
| Cancel: time to silence, clipped word, does synthesis stop | V2:305; survey:114 | UNVERIFIED how; the stop path of an adapter is not in the adapter shape (section 4). Not built |
| Growing-text streaming | V2:306; survey:115 | not built; the chunk timing in section 1 is the first half only |
| Network capture, offline proof | V2:307; survey:117 | not built; needs an external capture tool (no network in this card) |
| Cold and warm load time, installed size, VRAM | V2:308 ("CPU and RAM"); survey:116 | not built |
| Python 3.10 clean install per engine | V2:309; survey:112 | not checked; no install was run |
| Provenance and licence files | V2:310; survey:119 | section 5 (register rows), no file read by the harness |

**Interruption baseline (A2; not measured by this harness).** The layer doc at b2c516f5 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:176-179`, V2-A2 Evidence) defines it as: "Interruption latency is wall time from the cancel or barge-in event to the last audible sample of playback, from a playback probe in the A2 build." Event-to-event: start at the cancel or barge-in event, end at the last audible sample of playback. The adapter has no cancel operation (section 4, "Engine adapter shape"), so the engine cannot supply either event. Run count and percentile: the layer doc at b2c516f5 sets none for interruption. The 3 runs per clip and nearest-rank p50, p95, p99 (`docs/research/2026-12-v2-a0a-harness-design.md:53-54`) cover endpoint latency only and do not apply here. The A2 probe report must state its own run count and percentile until the owner sets them. The cancel shape depends on owner question fyq991-Q2 (`.collab/runs/owner-questions-r55.md`, fyq991 section). Its recommendation is one `cancel()` on the adapter that returns the samples already emitted, with time-to-silence taken by the playback probe, not the engine. No cancel is added to the adapter until fyq991-Q2 is answered.

## 2. Manifest format

JSON lines, UTF-8, one sentence per line. `load_manifest` refuses a line missing any of `id`,
`text`, `language`, `voice` and names the file, the line number and the missing field.

```json
{"id": "en-01", "text": "Open the mission board.", "language": "en", "voice": "default"}
```

| Field | Meaning |
|---|---|
| `id` | short stable id, unique in the manifest; the owner's listening form (section 3) refers to it |
| `text` | the sentence passed to the adapter, unchanged |
| `language` | language tag, `en` or `it` (V2:304 wants English and Italian) |
| `voice` | voice name or id the adapter understands; `default` is a placeholder, the real names come from each engine |

The sentence set does not exist yet as a file. Section 3 lists the proposed fixed set.

## 3. Output format and the listening check

**Output.** One JSON object per sentence per engine, written to `--out` as JSON lines:

```json
{"engine": "piper", "id": "en-01", "language": "en", "voice": "default", "sample_rate": 22050, "audio_bytes": 66150, "audio_duration_s": 1.5, "time_to_first_chunk_s": 0.31, "total_synthesis_s": 0.42, "rtf": 0.28, "peak_ram_mb": 180.4, "error": null}
```

A failed sentence keeps its line with `error` set (`ExceptionType: message`) and the other fields null.
The exit code is 1 if any sentence failed. The key set is to be pinned by
`tests/v2_research/test_a0b_harness.py`. The example values above are not measurements.

**Listening check (not collected automatically).** The owner listens to the audio the engine
produced and fills in a form. The harness does not record, store or score it. The audio is not
written by this card, so the owner needs the engine's own output (a later card decides where it goes).

Fixed sentence set, proposed by this card (UNVERIFIED as a set: V2:304 fixes the need, not the sentences):

| id | Language | Sentence |
|---|---|---|
| en-01 | en | Open the mission board. |
| en-02 | en | The build finished without errors. |
| en-03 | en | Stop. Wait for my next instruction. |
| en-04 | en | Three tasks are waiting for review. |
| it-01 | it | Apri la lavagna delle missioni. |
| it-02 | it | La compilazione è terminata senza errori. |
| it-03 | it | Fermati. Aspetta la mia prossima istruzione. |
| it-04 | it | Tre attività attendono una revisione. |

Form, one row per sentence and voice, filled by the owner:

| Field | Scale or type |
|---|---|
| id, voice | from the manifest |
| naturalness | 1 to 5: 1 robotic and hard to follow, 3 clearly synthetic but easy to follow, 5 hard to tell from a person |
| clarity | 1 to 5: 1 words lost, 5 every word clear |
| word errors | free text: the word or the place where it is mispronounced |
| clipped end | yes or no |

## 4. Engine adapter shape

One function per engine, signature `adapter(text: str, voice: str)`, returning a tuple
`(sample_rate, payload)`:

- `sample_rate`: int, the rate of the audio the engine produced (16-bit mono PCM).
- `payload`: `bytes` for a whole sentence (time to first chunk equals total), or an iterable of
  `bytes` chunks for a streaming engine (the harness times the first chunk).

The adapter is registered in `ENGINES` in `tools/v2_research/a0b_bench.py`. There are five stubs
(`piper`, `kokoro_onnx`, `windows_speech`, `melotts`, `xtts_v2`), each raising
`NotImplementedError` with the engine name. A stub is a recorded error, not a silent pass.

**Peak RAM definition.** Same as the A0a design (section 4): process peak so far, monotonic within
a run, includes the interpreter and any model loaded by the adapter. One engine per invocation (`--engine`).
The number covers the harness process only. `peak_ram_mb()` reads the current process
(`tools/v2_research/a0a_bench.py:84`, `GetProcessMemoryInfo` on `GetCurrentProcess()`). A real Piper or
Kokoro adapter runs in a child process (rule below), so its memory is NOT in this number. Engine RAM is unmeasured.

**Sub-process rule for real adapters.** The Piper and Kokoro adapters, when written, must call a
separate process and must not `import` the engine into this harness or into Archeus. T-1082 §4(c)
says GPL parts stay out of process and are "never imported by Archeus's own Python code"
(`docs/research/T-1082-voice-shell-licences.md:228-237`). The stubs import nothing.

## 5. Engine stubs and licence status

Register status key: `docs/research/2026-12-v2-licence-register.md:30-34` (CLEAR, CONFLICT, UNKNOWN). Row numbers below are that register's rows.

| Stub | Survey | Code licence (register row) | Weights or voice licence (register row) | Status for use | Blocker |
|---|---|---|---|---|---|
| `windows_speech` (OneCore `SpeechSynthesizer`, SAPI) | survey:9-24, candidate 1 | OS component, no separate text (survey:14) | row 24: UNKNOWN; "no official licence text found" (register:74) | voices UNKNOWN | voice terms; WinRT cancel not documented (survey:18). SAPI purge flag only in an archived page (survey:19) Correction 2026-12-07 (fyq1066): row 24 is at register:75 (not :74); status UNKNOWN, unchanged. |
| `piper` (`piper-tts` 1.8.0) | survey:26-41 | row 25: CONFLICT. GPL-3.0-or-later (successor, PyPI) vs MIT (archived repo) (register:75) | row 26: CONFLICT. HF tag `mit` vs "separate files with their own licences" (register:76) | CONFLICT | GPL embeds espeak-ng (row 27, register:77). Sidecar only (T-1082 §4(c)) Correction 2026-12-07 (fyq1066): rows 25, 26 are at register:76, :77 (not :75, :76); both CONFLICT, unchanged. |
| `kokoro_onnx` (`kokoro-onnx` 0.6.1 with Kokoro-82M) | survey:43-61 | row 29: CLEAR, MIT (register:79) | row 30: CLEAR, Apache-2.0 (register:80) | runner and weights CLEAR; dependency CONFLICT | row 28: `espeakng-loader` CONFLICT, GPL per T-1082:185 vs MIT per register:78. In process only if the loader is cleared Correction 2026-12-07 (fyq1066): rows 29 and 30 are at register:80 and :81 (not :79 and :80); both CLEAR, unchanged. |
| `melotts` (reference only) | survey:62-75 | row 31: CLEAR, MIT (register:81) | row 32: CLEAR, MIT (register:82) | CLEAR, reference only (V2:299) | no Italian (survey:67); streaming UNKNOWN (survey:70) Correction 2026-12-07 (fyq1066): rows 31, 32 are at register:82, :83 (not :81, :82); both CLEAR, unchanged. |
| `xtts_v2` (`coqui-tts` 0.28.0; named in the brief, not in V2) | survey:76-92 | row 33: CLEAR, MPL-2.0 (register:83) | row 34: UNKNOWN; CPML text not readable (register:84, survey:81) | UNKNOWN | CPML non-commercial only in a mirror summary (survey:81, UNVERIFIED) Correction 2026-12-07 (fyq1066): rows 33, 34 are at register:84, :85 (not :83, :84); row 33 CLEAR, row 34 UNKNOWN, unchanged. |

`espeak-ng` (register row 27, CLEAR, GPL-3.0, register:77) is not stubbed: it is a phonemizer
inside Piper and under `espeakng-loader`, not a TTS candidate of its own in the survey.

The survey's recommendation is None (survey:122). No stub is a shipping choice.

## 6. PC load rules

Source: the user's global CLAUDE.md "Heavy processes" rule (not in this repo), applied the same
way as the A0a design section 7. Before any run:

1. Check CPU load (`Get-CimInstance Win32_Processor`), free RAM (`Win32_OperatingSystem`) and the top processes. GPU only if an adapter uses it (`nvidia-smi`).
2. Do not start if CPU load is above about 60 %, free RAM is under about 4 GB, GPU is above about 70 %, or another of our heavy jobs runs. Report the numbers and wait for the owner.
3. Run at below-normal priority, with no console window, and cap threads (`OMP_NUM_THREADS` and the runtime's intra-op count) at half the cores or fewer.
4. Small sample first: `--limit 10` is the default. Time it, state the estimated full duration and the PID, then run the rest in the background, one job at a time, with a time limit.
5. If the PC lags, stop only the PIDs this run started.

The stub harness itself is light (no model, no audio). The unit tests were run under these rules
(section 8).

## 7. Open items

- Sentence set and the 1-5 form are proposals (UNVERIFIED as the owner's choice).
- Adapter cancel path (V2:305) is not in the adapter shape; needs a decision before A2 (XR-8 needs the cancellation facts, V2:157-158).
- Audio output location for the listening check is not set.
- Paragraph input for total synthesis (survey:112) is not in the manifest.
- Voices, sample rates and resource numbers: none measured.
- Engine-process resource accounting is open. Required by `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:308` (CPU and RAM while speaking) for an engine compared across subprocess adapters. Rule needed before any engine RAM number is quoted: sum the peak RSS of the engine subprocess tree by PID (the harness PID and every child PID it starts), per sentence, and label the result as engine RAM. Not written, not built.

## 8. Commands

```
py -3 -m pytest -p no:cacheprovider -q tests/v2_research/test_a0b_harness.py tests/v2_research/test_a0a_harness.py
py -3 tools/v2_research/a0b_bench.py --manifest <manifest.jsonl> --engine piper --out <out.jsonl>
```

Default `--limit 10`; pass `--limit 0` for all sentences only after a small sample has been timed.
