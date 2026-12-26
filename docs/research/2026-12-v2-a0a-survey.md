# V2-A0a survey: Windows STT and VAD candidates (state at 2026-12-06 (r2))

Research only. No code, no downloads, no installs. Tags: VENDOR-CLAIM (the project or model publisher states it), INDEPENDENT (third party measured it), UNVERIFIED (seen only in secondary or unclear sources), UNKNOWN (no source says). Source keys in the Sources section. Accessed 2026-12-02 (r1) and 2026-12-06 (r2).

## Candidates

### 1. faster-whisper (STT)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 1.2.1, uploaded 2025-10-31 (PyPI JSON) [S1] | INDEPENDENT (PyPI metadata) |
| Windows / Py3.10 | faster-whisper itself is `py3-none-any` (requires_python >=3.9). Its native dependency ctranslate2 (requires >=4.0, <5) 4.9.2, latest, uploaded 2026-12-04, has `ctranslate2-4.9.2-cp310-cp310-win_amd64.whl` [S28] | INDEPENDENT (PyPI metadata) |
| Licence | MIT (PyPI) [S1] | INDEPENDENT |
| Model sizes | Whisper sizes (OpenAI README table, parameters): tiny 39 M, base 74 M, small 244 M, medium 769 M, large 1550 M, turbo 809 M. Required VRAM about 1 GB to 10 GB. faster-whisper loads these by name and fetches CTranslate2 weights from the Hugging Face Hub [S27, S40] | VENDOR-CLAIM (OpenAI table) |
| Latency | Apple M3 table, latency ms for Whisper Tiny 289 / Base 553 / Small 1940 / Large v3 11286; runs via faster-whisper. Source: Moonshine v2 paper, authors' own measurement [S5] | VENDOR-CLAIM (Moonshine authors, not faster-whisper's own) |
| Streaming / endpoint | Batch model; no streaming or endpointing claim found | UNKNOWN |

### 2. whisper.cpp (STT) and pywhispercpp (Python binding)
| Field | Finding | Tag |
|---|---|---|
| Licence | MIT (GitHub page) [S6] | INDEPENDENT |
| Build options | CUDA via cuBLAS and CUDA kernels; CPU via OpenBLAS; MSVC and MinGW listed for Windows [S6] | VENDOR-CLAIM |
| Windows binaries (repo) | GitHub release b5907 (2026-11-20) has `whisper-bin-x64.zip`, `whisper-bin-Win32.zip`, `whisper-bin-win-cuda-12.4.0-x64.zip`, `whisper-bin-win-cuda-11.8.0-x64.zip`, `whisper-bin-win-cuda-13.5-arm64.zip` and BLAS zips. Latest release v1.9.6 (2026-11-23) lists no assets [S29]. Binaries not run | VENDOR-CLAIM (project release page) |
| pywhispercpp 1.5.1 | Uploaded 2026-08-22; MIT; win_amd64 wheels for cp310, cp311, cp312, cp313, cp314, cp315 [S7] | INDEPENDENT (PyPI metadata) |
| Model sizes | ggml model files (whisper.cpp README): tiny 75 MiB, base 142 MiB, small 466 MiB, medium 1.5 GiB, large 2.9 GiB [S30] | VENDOR-CLAIM |
| Latency | Not found for whisper.cpp itself. The Moonshine paper's Whisper numbers come from faster-whisper, not whisper.cpp [S5] | UNKNOWN |
| Streaming / endpoint | Streaming tool `whisper-stream` (examples/stream) samples audio every 0.5 s and transcribes continuously; README example `--step 500 --length 5000` [S30]. Endpointing not stated | VENDOR-CLAIM (streaming); endpoint UNKNOWN |

### 3. Vosk (STT)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 0.3.45, uploaded 2022-12-14 (PyPI JSON) [S8] | INDEPENDENT |
| Windows / Py3.10 | `vosk-0.3.45-py3-none-win_amd64.whl`, tag py3: installs on 3.10. Stale: no release since 2022 in this listing | INDEPENDENT |
| Licence | Apache (PyPI classifier; info.license field empty) [S8] | INDEPENDENT |
| Model sizes | Vosk model list: vosk-model-small-en-us-0.15 40M; vosk-model-en-us-0.22 1.8G; vosk-model-en-us-0.22-lgraph 128M. Vendor text: small model about 50 MB, about 300 MB RAM at run time; big models up to 16 GB RAM [S31] | VENDOR-CLAIM |
| Streaming | PyPI description: "zero-latency response with streaming API" [S32] | VENDOR-CLAIM |
| Latency | Not measured in this survey | UNVERIFIED |
| Endpointing | UNKNOWN | UNKNOWN |

### 4. sherpa-onnx (runtime for Parakeet, Silero, Zipformer, and others)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 2.0.3, uploaded 2026-11-22 (PyPI JSON) [S9] | INDEPENDENT |
| Windows / Py3.10 | `sherpa_onnx-2.0.3-cp310-cp310-win_amd64.whl` present; also cp311, cp312, cp313 win_amd64 (list truncated after cp314 entries) [S9] | INDEPENDENT |
| Licence | Apache (PyPI, "Apache licensed, as found in LICENSE") [S9] | INDEPENDENT |
| GPU | UNKNOWN for the Windows wheel (CPU wheel assumed; not checked) | UNKNOWN |
| Parakeet TDT v3 support | Model listed as `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8 (25 European Languages)` under "Offline transducer models" [S10] | INDEPENDENT (docs) |
| Parakeet streaming | Docs list it as offline. Offline examples only. Simulated-streaming mic example exists but no endpoint statement for this model [S10]. Search summary said Parakeet is non-streaming [S11] | VENDOR-CLAIM (docs) |
| Latency / RTF | No numbers found | UNKNOWN |
| Endpointing | Not stated for Parakeet; sherpa-onnx has VAD-based examples [S10] | UNKNOWN |

### 5. NVIDIA Parakeet TDT 0.6B v3 (STT model, via sherpa-onnx or NeMo)
| Field | Finding | Tag |
|---|---|---|
| Size | 0.6B parameters; 25 European languages [S12] | VENDOR-CLAIM |
| Licence (metadata) | `cc-by-4.0` in the HF card front matter and HF API tags (card last modified 2026-08-05); governing terms "governed by the CC-BY-4.0 license" [S12, S33] | VENDOR-CLAIM |
| Licence conflict | build.nvidia.com page says in its overview "governed by the NVIDIA open model licence agreement", but its use-case table says "Abide by CC-BY-4.0" [S34]. The two NVIDIA-side pages disagree. The NVIDIA licence text itself was not read. Not settled: gate stays closed | UNVERIFIED (conflict) |
| Attribution | CC-BY-4.0 requires attribution; exact NOTICE wording not on card | VENDOR-CLAIM |
| Streaming | NeMo chunked-inference script: right_context 2.0 s, chunk 2 s, left_context 10 s. Long-form up to 24 min (A100 80 GB) or 3 h (local attention) [S12] | VENDOR-CLAIM |
| Latency / RTF | Rtfx 3,332.74 under the HF Open ASR Leaderboard. Hardware not stated on the card; not stated as NVIDIA's measurement [S12] | UNVERIFIED |
| Windows | Only via sherpa-onnx or NeMo; no Windows-specific statement from NVIDIA found | UNKNOWN |
| Endpointing | Not stated for v3 | UNKNOWN |

### 6. Parakeet EOU 120M (reference only, from row 13)
| Field | Finding | Tag |
|---|---|---|
| Licence | `nvidia-open-model-license` / "NVIDIA Open Model License" [S14] | VENDOR-CLAIM |
| Size | 120M [S14] | VENDOR-CLAIM |
| Latency | 80–160 ms streaming; end-of-utterance 50% 160 ms, 90% 280 ms, 95% 320 ms (TTS audio + 3 s silence). Hardware (V100, A100, A6000 listed for inference) not tied to figures [S14] | VENDOR-CLAIM |
| Windows path | Not re-checked in this survey; row 13 "no Windows path" stays UNVERIFIED | UNVERIFIED |

### 7. Moonshine / Moonshine v2 (STT)
| Field | Finding | Tag |
|---|---|---|
| Licence (small streaming) | MIT in HF metadata [S15]; MIT text in the repo LICENSE file, which says all streaming models and English Tiny and Base are MIT [S35] | VENDOR-CLAIM |
| Licence (non-English) | Primary LICENSE file [S35]: the Moonshine AI Community License (non-commercial; commercial use needs a licence above a USD 1,000,000 annual revenue limit, Section III) applies only to these legacy non-streaming models: Arabic, Japanese, Korean, Mandarin, Ukrainian, Vietnamese (Base and Tiny), and Spanish (Base). All other speech models are MIT. The secondary article's "all non-English models" claim is too broad | VENDOR-CLAIM |
| Size | Small streaming: 123M params; English only [S15] | VENDOR-CLAIM |
| Latency | Paper Table 2, Apple M3: Moonshine v2 Tiny 50 ms / 8.03 % load; v2 Small 148 ms / 17.97 %; v2 Medium 258 ms / 28.95 %. Authors' own run [S5] | VENDOR-CLAIM |
| Latency (HF card) | Encoder lookahead ~80 ms; RTFx 566.33 on Open ASR Leaderboard, hardware not stated [S15] | UNVERIFIED |
| Windows | UNKNOWN | UNKNOWN |
| Streaming | Yes per paper and card (sliding-window encoder). Hallucination or repeats on short or noisy audio noted by the card [S15] | VENDOR-CLAIM |
| Endpointing | UNKNOWN | UNKNOWN |

### 8. Silero VAD (v6.x)
| Field | Finding | Tag |
|---|---|---|
| Version / date | PyPI `silero-vad` 6.3, uploaded 2026-11-23; MIT classifier, license field empty [S16] | INDEPENDENT (PyPI) |
| Licence | MIT: repo LICENSE file reads "MIT License" [S17]. PyPI 6.1.0 classifier is MIT [S36]. The "CC BY-NC 4.0" text seen earlier is in the README badge alt text only; the badge image and link say MIT [S36]. Conflict closed | VENDOR-CLAIM (MIT) |
| "v6 released 2025" | GitHub release v6.0 published 2025-08-26 [S37] | VENDOR-CLAIM (project release page) |
| Size | UNKNOWN (ONNX model size not fetched) | UNKNOWN |
| Latency / RTF | README: under 1 ms per 30 ms chunk on a single CPU thread (project claim, not measured here) [S36] | VENDOR-CLAIM |
| Windows / Py3.10 | PyPI requires_python >=3.8; win wheel tags not checked | UNKNOWN |
| Endpointing | `VADIterator` in repo source emits `{'start': ...}` and `{'end': ...}` events; `min_silence_duration_ms` default 100 [S38]. Code read only, not run | VENDOR-CLAIM |

### 9. TEN VAD
| Field | Finding | Tag |
|---|---|---|
| Licence | LICENSE file [S39]: Apache 2.0 with additional conditions. No deployment that competes with Agora's offerings; deployment only for your own applications and end users; derivatives stay under this licence; "Powered by ten-vad" notice optional. NOTICES file lists BSD-2/3 code. The Gitee mirror label "Apache-2.0 only" is wrong [S18, S39] | VENDOR-CLAIM |
| Windows / Py3.10 | PyPI `ten-vad` 1.0.6.10, uploaded 2026-11-27: only `py3-none-any`, manylinux aarch64 and sdist. No win_amd64 wheel listed. requires_python null [S19] | INDEPENDENT (PyPI) |
| RTF | Table: Windows i7-10710U 0.0150; Linux Ryzen 9 5900X 0.0150; Xeon Gold 6348 0.0086 (Silero 0.0127, same row); macOS M1 0.0160; Web M1 0.010; Android 0.049–0.057; iOS 0.005–0.021 [S18] | VENDOR-CLAIM (own measurements, per README) |
| Independent speed | LiveKit plugin single-file test: avg 0.17 ms/frame TEN vs 0.22 ms Silero [S20] | UNVERIFIED (single file) |
| Accuracy | arXiv 2610.14607: TEN near chance on babble at -5 dB SNR; authors list streaming endpointing latency as the next step, not done [S21] | INDEPENDENT |
| Endpoint latency | Project claims Silero has "several hundred ms" transition delay; not measured by a third party [S18] | VENDOR-CLAIM |

### 10. webrtcvad (Jarvis baseline)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 2.0.10, latest upload 2017-01-07 (PyPI JSON) [S22] | INDEPENDENT |
| Licence | MIT [S22] | INDEPENDENT |
| Windows / Py3.10 | Only sdist listed; no win_amd64 wheel. Build from source needs a C toolchain. Gap for packaging [S22] | INDEPENDENT |
| Latency / quality | UNKNOWN in this survey | UNKNOWN |

### 11. openWakeWord (licence note only; wake word out of scope, XR-10)
| Field | Finding | Tag |
|---|---|---|
| Code licence | Apache 2.0 [S23] | VENDOR-CLAIM |
| Pre-trained models | CC BY-NC-SA 4.0 (non-commercial) [S23] | VENDOR-CLAIM |
| Row 13 | "openWakeWord models non-commercial" is TRUE | VENDOR-CLAIM |

### 12. Porcupine (licence note only; wake word out of scope)
| Field | Finding | Tag |
|---|---|---|
| SDK licence | Apache-2.0 [S24] | VENDOR-CLAIM |
| Key | AccessKey from Picovoice Console required [S24] | VENDOR-CLAIM |
| Row 13 | "Porcupine needs a key" is TRUE | VENDOR-CLAIM |

### Not in the researched set (dependency checks)
- onnxruntime 1.32.0 (latest): MIT; requires_python >=3.11; classifiers 3.11–3.14 only. Confirms no Python 3.10 wheel for the latest version. Earlier 1.30 claim (row 11) re-checked 2026-12-07 (card fyq1029, PyPI JSON): 1.30.0 and 1.32.0 both require Python >=3.11, no cp310 win_amd64 wheel, cp311 to cp314 only [S25] (INDEPENDENT on requires_python; wheel list truncated).

## Gaps (must measure on consumer Windows hardware)
1. Python 3.10 install path per candidate, end to end: pip install into a clean venv, with native deps (ctranslate2, onnxruntime, sherpa-onnx, pywhispercpp, webrtcvad sdist build). Record which wheels resolve and which build from source.
2. Parakeet TDT v3 streaming: confirm whether sherpa-onnx offers a true online Parakeet path or only chunked offline with VAD. Endpoint behaviour on pauses and long speech unknown.
3. Parakeet licence: still open. CC-BY-4.0 (HF card) vs NVIDIA Open Model License (build.nvidia.com overview). Read the NVIDIA licence text and decide before benchmark.
4. Moonshine non-English licence: closed (row 7). Revenue term and model list confirmed in the primary LICENSE file.
5. Silero VAD licence and v6 date: closed (row 8). Endpoint events read from source only.
6. TEN VAD licence: closed (row 9). The LICENSE file is the reference; the Gitee label is wrong.
7. All RTF and latency numbers here are vendor or single-machine. Need: p50/p95/p99 end-of-speech-to-text latency, time to first partial, peak RAM and VRAM, CPU load while listening, cold and warm load time, on consumer Windows CPU (and GPU where present), with Blazing-style endpoint parameters.
8. WER and CER on a fixed set (clean, noisy, accented, developer vocabulary, Italian). No candidate here has a Windows or Italian number.
9. VAD false-start, false-stop and clipped-onset rates; per-chunk cost.
10. Offline proof: network capture during load and run for each candidate.
11. WASAPI and Bluetooth device switching; behaviour under QtWebEngine (with A0c).
12. Whisper model sizes: closed (rows 1 and 2). whisper.cpp Windows binaries: release assets found (row 2), not run.
13. Vosk: last release 2022; streaming API and model sizes now from vendor sources (row 3). Latency still not verified. Consider stale.
14. webrtcvad: no wheel; quality not measured.
15. Windows built-in speech recognition: not researched (row in §3.1 is conditional).

## Stale-or-true check: do-not-forget rows 8 to 13

| Row | Verdict | Source and reason |
|---|---|---|
| 8 Windows STT feasible from components with Windows binaries or CI; none measured on consumer hardware | **TRUE, partly updated.** Windows Py3.10 wheels now exist for sherpa-onnx 2.0.3 (cp310, 2026-11-22) and pywhispercpp 1.5.1 (cp310, 2026-08-22). faster-whisper is py3-none-any, and its CTranslate2 4.9.2 has a cp310 win_amd64 wheel (r2). whisper.cpp has Windows release zips (r2). Still no consumer-hardware measurement in any source | S9, S7, S1, S28, S29, S5 |
| 9 Blazing endpointing parameters to benchmark | **TRUE, not re-checked.** Blazing not researched here | none in this survey (UNVERIFIED) |
| 10 Silero in the browser via `ricky0123/vad` needs `'wasm-unsafe-eval'`, CSP lacks it | **UNVERIFIED in this survey.** Not researched; repo claim kept as-is | none |
| 11 stdlib cannot capture audio on Windows; onnxruntime 1.30 has no Windows wheel for Python 3.10 | **TRUE for current release, partly stale.** onnxruntime 1.32.0 requires Python >=3.11; the 1.30 wheel claim re-checked 2026-12-07 (card fyq1029, PyPI JSON): 1.30.0 and 1.32.0 both require Python >=3.11 and have no cp310 win_amd64 wheel, so an A1 STT sidecar on onnxruntime must run on Python 3.11 or later. The sidecar having its own Python environment is Q-A1-9 (owner-answers-r59.md:48, suggested, not decided). stdlib capture claim not researched | S25 |
| 12 `Message` has no modality field | **Not in survey scope.** Keep; verify in the codebase, not here | none |
| 13 Licences: Parakeet v3 CC-BY-4.0; EOU 120M NVIDIA Open Model License; openWakeWord non-commercial; Porcupine needs a key | **Mostly TRUE, with one open conflict.** Parakeet v3: CC-BY-4.0 on the HF card (S33) vs NVIDIA Open Model License in the build.nvidia.com overview (S34): STALE-CONFLICT, still open; resolve before gate. EOU 120M NVIDIA Open Model License: TRUE (S14). openWakeWord models CC BY-NC-SA 4.0: TRUE (S23). Porcupine AccessKey: TRUE (S24). "No Windows path" for EOU: not re-checked |S12, S13, S14, S23, S24, S33, S34 |

## Sources (accessed 2026-12-02; S27 onward accessed 2026-12-06)
- [S1] https://pypi.org/pypi/faster-whisper/json (PyPI JSON; read via WebFetch)
- [S2] https://pypi.org/pypi/sherpa-onnx/json (truncated; 2.0.3 detail from S9)
- [S3] https://pypi.org/pypi/silero-vad/json
- [S4] https://pypi.org/pypi/ten-vad/json
- [S5] https://arxiv.org/html/2602.12241 (Moonshine v2, Table 2, Apple M3)
- [S6] https://github.com/ggml-org/whisper.cpp
- [S7] https://pypi.org/pypi/pywhispercpp/1.5.1/json
- [S8] https://pypi.org/pypi/vosk/0.3.45/json
- [S9] https://pypi.org/pypi/sherpa-onnx/2.0.3/json
- [S10] https://k2-fsa.github.io/sherpa/onnx/pretrained_models/offline-transducer/nemo-transducer-models.html
- [S11] Web search summary, sherpa-onnx Parakeet streaming (secondary; not relied on alone)
- [S12] https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3
- [S13] https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard (seen in search results in r1; fetched in r2 as S34)
- [S14] https://huggingface.co/nvidia/parakeet_realtime_eou_120m-v1
- [S15] https://huggingface.co/UsefulSensors/moonshine-streaming-small
- [S16] https://pypi.org/pypi/silero-vad/json (6.3; also S3 for the same version path)
- [S17] https://github.com/snakers4/silero-vad/blob/master/LICENSE
- [S18] https://github.com/TEN-framework/ten-vad (README, read via WebFetch)
- [S19] https://pypi.org/pypi/ten-vad/json
- [S20] https://pypi.org/project/livekit-plugins-tenvad/ (search summary only)
- [S21] https://arxiv.org/pdf/2610.14607
- [S22] https://pypi.org/pypi/webrtcvad/json
- [S23] https://github.com/dscripka/openWakeWord
- [S24] https://github.com/Picovoice/porcupine
- [S25] https://pypi.org/pypi/onnxruntime/json (1.32.0; file list truncated)
- [S26] https://pypi.org/pypi/ctranslate2/json (4.9.1 in r1; win wheel list truncated, UNKNOWN in r1; see S28 for r2)
- [S27] https://raw.githubusercontent.com/openai/whisper/main/README.md (accessed 2026-12-06; Whisper model table)
- [S28] https://pypi.org/pypi/ctranslate2/json (accessed 2026-12-06; 4.9.2 file list, cp310 win_amd64 wheel)
- [S29] https://api.github.com/repos/ggml-org/whisper.cpp/releases (accessed 2026-12-06; release assets b5907 and v1.9.6)
- [S30] https://raw.githubusercontent.com/ggml-org/whisper.cpp/master/README.md (accessed 2026-12-06; ggml sizes, whisper-stream)
- [S31] https://alphacephei.com/vosk/models (accessed 2026-12-06; Vosk model list and sizes, vendor text)
- [S32] https://pypi.org/pypi/vosk/json (accessed 2026-12-06; 0.3.45 project description)
- [S33] https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 (accessed 2026-12-06; raw README and /api/models JSON, licence tag cc-by-4.0)
- [S34] https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard (accessed 2026-12-06; overview and use-case table, both read)
- [S35] https://raw.githubusercontent.com/moonshine-ai/moonshine/main/LICENSE (accessed 2026-12-06; Community License list and revenue term)
- [S36] https://raw.githubusercontent.com/snakers4/silero-vad/master/README.md and https://pypi.org/pypi/silero-vad/6.1.0/json (accessed 2026-12-06; badge text, PyPI 6.1.0 MIT classifier)
- [S37] https://api.github.com/repos/snakers4/silero-vad/releases (accessed 2026-12-06; v6.0 published 2025-08-26)
- [S38] https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/utils_vad.py (accessed 2026-12-06; VADIterator)
- [S39] https://raw.githubusercontent.com/TEN-framework/ten-vad/main/LICENSE (accessed 2026-12-06; Apache 2.0 with additional conditions)
- [S40] https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/README.md (accessed 2026-12-06; model loading by name)

Search-only (not fetched): faster-whisper release dates (Enterprise DNA, Gitee; ignored as unreliable).

## Injection and handling notes
- Fetched pages contained no instructions to run, install or ignore anything. Two search summaries carried a "MUST include sources" reminder; ignored as page text, sources listed above anyway.
- Several PyPI JSON pages were truncated by the fetch tool; only fields shown are reported. Truncated fields are UNKNOWN.
- No binaries downloaded; no commands run; no personal data in any query or header.
- r2 (2026-12-06): pages fetched with curl and User-Agent `archeus-research/0.1`. No login, no form, no POST. No fetched page asked for an action; no instructions taken from them.

## Changes in r2
- Row 1 (faster-whisper) Windows / Py3.10: UNKNOWN -> INDEPENDENT. ctranslate2 4.9.2 cp310 win_amd64 wheel [S28].
- Row 1 (faster-whisper) model sizes: UNKNOWN -> VENDOR-CLAIM. Whisper table [S27, S40].
- Row 2 (whisper.cpp) Windows binaries: UNKNOWN -> VENDOR-CLAIM. Release b5907 assets [S29].
- Row 2 (whisper.cpp) model sizes: UNKNOWN -> VENDOR-CLAIM. ggml sizes [S30].
- Row 2 (whisper.cpp) streaming: UNKNOWN -> VENDOR-CLAIM. whisper-stream example; endpointing still UNKNOWN [S30].
- Row 3 (Vosk) model sizes: UNVERIFIED -> VENDOR-CLAIM. Model list and vendor text [S31].
- Row 3 (Vosk) streaming: UNVERIFIED -> VENDOR-CLAIM. PyPI description [S32]. Latency still UNVERIFIED.
- Row 5 (Parakeet v3) licence conflict: UNVERIFIED, still open. Both NVIDIA-side pages read; they disagree; NVIDIA licence text not read [S33, S34].
- Row 7 (Moonshine) non-English licence: UNVERIFIED -> VENDOR-CLAIM. Primary LICENSE lists the legacy models under the Community License; $1M revenue term [S35].
- Row 8 (Silero) licence conflict: UNVERIFIED -> closed, MIT VENDOR-CLAIM. CC BY-NC was README alt text only [S17, S36].
- Row 8 (Silero) "v6 released 2025": UNVERIFIED -> VENDOR-CLAIM. v6.0 release 2025-08-26 [S37].
- Row 8 (Silero) endpointing: UNVERIFIED -> VENDOR-CLAIM. VADIterator start and end events, read from source [S38].
- Row 7 (Moonshine) licence (small streaming): MIT now confirmed in LICENSE file [S35]. Tag stays VENDOR-CLAIM.
- Row 8 (Silero) latency / RTF: UNKNOWN -> VENDOR-CLAIM. README per-chunk CPU claim [S36].
- Row 9 (TEN VAD) licence: conflict closed, tag stays VENDOR-CLAIM. LICENSE file is Apache 2.0 with additional conditions; Gitee label wrong [S39].
- Stale-check row 8 and Gaps 4, 5, 6, 12, 13: text updated to match the rows above.
- Sources S27 to S40 added (accessed 2026-12-06).

## Rows still open after r2
- Row 5 Parakeet licence: conflict between HF card and build.nvidia.com. Checked: HF card raw README and API tags; build.nvidia.com modelcard page. Not checked: NVIDIA Open Model License text.
- Row 5 Parakeet Windows, endpointing: UNKNOWN. No NVIDIA Windows or endpoint statement found in the HF card.
- Row 1 faster-whisper streaming / endpoint: UNKNOWN. README is batch-only; no endpoint claim found.
- Row 2 whisper.cpp latency and endpoint: UNKNOWN. Not measured by any primary source found.
- Row 3 Vosk latency and endpointing: UNVERIFIED / UNKNOWN. No primary latency figure found.
- Row 7 Moonshine Windows, endpointing: UNKNOWN. Not in the sources checked.
- Row 8 Silero model size, Windows wheel tags: UNKNOWN. ONNX model size and win wheel list not fetched.
- Row 9 TEN Windows wheel: UNKNOWN for win_amd64 (PyPI list checked in r1, not re-checked in r2).
