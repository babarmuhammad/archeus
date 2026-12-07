# V2-A0a results: STT bench run (card fyq900)

Citation check 2026-12-07 (fyq1126): MOVED: `tools/v2_research/a0a_bench.py:33-52` -> line 122 (`faster_whisper` defined there, moved from line 33). 

State: 2026-12-06. Research only. Verdict: NO ENGINE MEASURED. Every engine is NOT-TAKEN, so no WER, RTF,
load time or peak RAM number exists for any engine or clip set. Each missing number is UNVERIFIED.

Sources: harness design `docs/research/2026-12-v2-a0a-harness-design.md`; survey `docs/research/2026-12-v2-a0a-survey.md`;
clip sources `docs/research/2026-12-v2-a0a-clip-sources.md`. Owner approval for the model download: A-A0A-1206b
(`D:\Archeus\.collab\runs\owner-answers-r52.md`, line 437). Logs and scratch files are in the card scratch folder
`C:\windows\TEMP\claude\5e57ddcea4c1c25c\6c343f6d-e3cb-4b8a-b479-f055457484bc\scratchpad\fyq900\`.

## 1. Why nothing was measured

| Engine | Verdict | Reason | Evidence |
|---|---|---|---|
| faster-whisper (small, base) | NOT-TAKEN | Needs package `faster-whisper` (and its native `ctranslate2`), not installed. The stub run was on the pre-fyq909 adapter. Current `tools/v2_research/a0a_bench.py` `faster_whisper()` (aba5301f) is real and raises `NotImplementedError` only when the package or a `--model` folder is missing. Installing was not allowed by the run rules | `py -c "import faster_whisper"` → ModuleNotFoundError; stub run log `fw_stub_2clips.log` (2 of 2 clips error, peak RAM 14.7 MB) (2026-12-07, fyq1113: the current def is faster_whisper() at tools/v2_research/a0a_bench.py:122; the :33-52 cite in the fyq1052 correction at :72 is stale.) |
| whisper.cpp (base) | NOT-TAKEN | Needs a whisper.cpp binary (`whisper-cli`/`main`), not on PATH; adapter `whisper_cpp()` (aba5301f) needs an explicit `--whisper-cpp` binary and `--model` file, else `NotImplementedError` | `where whisper-cli main` → no match. Not run (2026-12-07, fyq1113: the current def is whisper_cpp() at tools/v2_research/a0a_bench.py:189; the :91-118 cite in the fyq1052 correction at :72 is stale. The code is real; the stub word does not apply.) |
| sherpa-onnx | NOT-TAKEN | No model was approved or downloaded for it in this run; adapter is a stub | Not run |

Stub run, 2 clips, engine `faster-whisper`, through testlock, OMP_NUM_THREADS=2, `--limit 2`:
both lines carry `error: NotImplementedError: faster-whisper adapter is a stub (V2-A0a, not implemented)`.
Exit code 1, as the harness design says. This shows the harness reports the stub; it is not a benchmark.

## 2. Heavy-run checks

Before the stub run (CPU and RAM measured with `Win32_Processor` and `Win32_OperatingSystem`):
- CPU load samples (5, 2 s apart): 44, 46, 2, 53, 28. Median 44 % (under the 60 % limit).
- Free RAM: 7.41 GB (over the 4 GB limit).
- Earlier check, before the downloads: samples 31, 19, 48, 37, 24 (median 31 %), free RAM 7.79 GB.
- No full run was started, so the first-2-clips timing step had no timing value; the 2-clip run only exercised the stub.

## 3. Model files (downloaded, model files only, no account, kept on this PC)

Folder: `D:/archeus-worktrees/_scratch/a0a-models`. Source: official Hugging Face repos, pinned revisions, User-Agent `archeus-research/0.1`.

| Folder | Source repo and revision | File | Bytes | SHA-256 |
|---|---|---|---|---|
| faster-whisper-small-int8 | Systran/faster-whisper-small @ 536b0662742c02347bc0e980a01041f333bce120 | config.json | 2370 | b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828 |
| faster-whisper-small-int8 | same | model.bin | 483546902 | 3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671 |
| faster-whisper-small-int8 | same | tokenizer.json | 2203239 | fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab |
| faster-whisper-small-int8 | same | vocabulary.txt | 459861 | 34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913 |
| faster-whisper-base-int8 | Systran/faster-whisper-base @ ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66 | config.json | 2309 | 56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a |
| faster-whisper-base-int8 | same | model.bin | 145217532 | d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9 |
| faster-whisper-base-int8 | same | tokenizer.json | 2203239 | fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab |
| faster-whisper-base-int8 | same | vocabulary.txt | 459861 | 34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913 |
| whisper-cpp-base | ggerganov/whisper.cpp @ 5359861c739e955e79d9a303bcbc70fb988958b1 | ggml-base.bin | 147951465 | 60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe |

Notes:
- The Systran repos have no separate int8 file. "int8" is a compute type chosen when the model is loaded. Which dtype `model.bin` holds is UNVERIFIED (not read from the file).
- The ggml-base.bin size (147951465 bytes = 142 MiB) matches the whisper.cpp README figure in the survey (S30).
- Weights licence: the design (section 5) says no Whisper weight row is clean. The download is for local measurement only, not a shipping choice.
- SHA-256 values are the local hashes, not checked against a published checksum (UNVERIFIED against the hub).

## 4. Clip set

`D:/archeus-worktrees/_scratch/a0a-clips/a0a_bench_manifest.jsonl`: 23 clip lines (librispeech-test-clean-en, fleurs-it-test, demand noise sets). Not run: no engine produced output, so no clip set has a WER, RTF or processing time.

## 5. Results table (per engine and clip set)

| Engine | Clip set | WER per language | RTF | Load time | Peak RAM | Log | Verdict |
|---|---|---|---|---|---|---|---|
| faster-whisper small | all 23 | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | none (not run) | NOT-TAKEN: needs package faster-whisper; adapter stub (2026-12-07, fyq1113: 'adapter stub' is stale: faster_whisper() is real at a0a_bench.py:122, see :15.) |
| faster-whisper base | all 23 | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | none (not run) | NOT-TAKEN: needs package faster-whisper; adapter stub (2026-12-07, fyq1113: 'adapter stub' is stale: faster_whisper() is real at a0a_bench.py:122, see :15.) |
| whisper.cpp base | all 23 | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | none (not run) | NOT-TAKEN: needs whisper.cpp binary; adapter stub (2026-12-07, fyq1113: 'adapter stub' is stale: whisper_cpp() is real at a0a_bench.py:189, see :16.) |
| sherpa-onnx | all 23 | UNVERIFIED | UNVERIFIED | UNVERIFIED | UNVERIFIED | none (not run) | NOT-TAKEN: no model approved in this run; adapter stub |

Only the stub run has a log: `fw_stub_2clips.log` and `fw_stub_2clips.jsonl` (error lines, no measurements). It is not a benchmark row.

Verdicts by the design's pass rules: none. The design has no pass rule that can be applied to zero measurements, and the gate plan thresholds are owner questions (design section 1).

## 6. Open items

- Adapters for `faster_whisper` and `whisper_cpp` are stubs in `tools/v2_research/a0a_bench.py`. Owner (or the V2 card that owns that tool) must implement them before any run can measure anything. Correction (fyq1052): this is stale. `faster_whisper` is real at `tools/v2_research/a0a_bench.py:33-52` and `whisper_cpp` is real at `:91-118`; only `sherpa_onnx` is a stub (`:125-126`). Correction 2026-12-07 (fyq1113): the cites in this bullet are stale too: faster_whisper() is a0a_bench.py:122, whisper_cpp() :189, sherpa_onnx() stub :224-225, sherpa stream stub :285.
- Install of `faster-whisper`/`ctranslate2` and a whisper.cpp binary: needs owner decision (not installed in this run).
- The 23-clip set has never been run through any engine.
