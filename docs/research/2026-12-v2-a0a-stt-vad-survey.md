# V2-A0a survey: Windows STT and VAD candidates (state at 2026-12-02)

Research only. No code, no downloads, no installs. Tags: VENDOR-CLAIM (the project or model publisher states it), INDEPENDENT (third party measured it), UNVERIFIED (seen only in secondary or unclear sources), UNKNOWN (no source says). Source keys in the Sources section. Accessed 2026-12-02.

## Candidates

### 1. faster-whisper (STT)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 1.2.1, uploaded 2025-10-31 (PyPI JSON) [S1] | INDEPENDENT (PyPI metadata) |
| Windows / Py3.10 | Only file is `py3-none-any` wheel, requires_python >=3.9. Native CTranslate2 is a separate dependency; its win_amd64 cp310 wheel not verified (ctranslate2 4.9.1 listing truncated) | UNKNOWN |
| Licence | MIT (PyPI) [S1] | INDEPENDENT |
| Model sizes | UNKNOWN in this survey (Whisper sizes not fetched) | UNKNOWN |
| Latency | Apple M3 table, latency ms for Whisper Tiny 289 / Base 553 / Small 1940 / Large v3 11286; runs via faster-whisper. Source: Moonshine v2 paper, authors' own measurement [S5] | VENDOR-CLAIM (Moonshine authors, not faster-whisper's own) |
| Streaming / endpoint | Batch model; no streaming or endpointing claim found | UNKNOWN |

### 2. whisper.cpp (STT) and pywhispercpp (Python binding)
| Field | Finding | Tag |
|---|---|---|
| Licence | MIT (GitHub page) [S6] | INDEPENDENT |
| Build options | CUDA via cuBLAS and CUDA kernels; CPU via OpenBLAS; MSVC and MinGW listed for Windows [S6] | VENDOR-CLAIM |
| Windows binaries (repo) | Not stated on the repo page; no release shown | UNKNOWN |
| pywhispercpp 1.5.1 | Uploaded 2026-08-22; MIT; win_amd64 wheels for cp310, cp311, cp312, cp313, cp314, cp315 [S7] | INDEPENDENT (PyPI metadata) |
| Model sizes | UNKNOWN | UNKNOWN |
| Latency | Not found for whisper.cpp itself. The Moonshine paper's Whisper numbers come from faster-whisper, not whisper.cpp [S5] | UNKNOWN |
| Streaming / endpoint | UNKNOWN | UNKNOWN |

### 3. Vosk (STT)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 0.3.45, uploaded 2022-12-14 (PyPI JSON) [S8] | INDEPENDENT |
| Windows / Py3.10 | `vosk-0.3.45-py3-none-win_amd64.whl`, tag py3: installs on 3.10. Stale: no release since 2022 in this listing | INDEPENDENT |
| Licence | Apache (PyPI classifier; info.license field empty) [S8] | INDEPENDENT |
| Model sizes, latency, streaming | Vosk is streaming by design per its public docs; NOT verified in this survey | UNVERIFIED |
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
| Licence (metadata) | `cc-by-4.0`; governing terms "governed by the CC-BY-4.0 license" [S12] | VENDOR-CLAIM |
| Licence conflict | build.nvidia.com model card says use is governed by the NVIDIA Open Model License, not CC-BY-4.0 [S13]. Unresolved: check the current HF card and licence text before any gate | UNVERIFIED (conflict) |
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
| Licence (small streaming) | MIT in HF metadata; text not shown [S15] | VENDOR-CLAIM |
| Licence (non-English) | Secondary article says a "Moonshine AI Community License" applies to non-English models, non-commercial above $1M revenue. Not seen on a primary source | UNVERIFIED |
| Size | Small streaming: 123M params; English only [S15] | VENDOR-CLAIM |
| Latency | Paper Table 2, Apple M3: Moonshine v2 Tiny 50 ms / 8.03 % load; v2 Small 148 ms / 17.97 %; v2 Medium 258 ms / 28.95 %. Authors' own run [S5] | VENDOR-CLAIM |
| Latency (HF card) | Encoder lookahead ~80 ms; RTFx 566.33 on Open ASR Leaderboard, hardware not stated [S15] | UNVERIFIED |
| Windows | UNKNOWN |  UNKNOWN |
| Streaming | Yes per paper and card (sliding-window encoder). Hallucination or repeats on short or noisy audio noted by the card [S15] | VENDOR-CLAIM |
| Endpointing | UNKNOWN | UNKNOWN |

### 8. Silero VAD (v6.x)
| Field | Finding | Tag |
|---|---|---|
| Version / date | PyPI `silero-vad` 6.3, uploaded 2026-11-23; MIT classifier, license field empty [S16] | INDEPENDENT (PyPI) |
| Licence | MIT per GitHub LICENSE shown as "MIT License" [S17]. A PyPI 6.1.0 page showed "CC BY-NC 4.0" (search snippet), not confirmed on primary source. Treat as a conflict to close with the repo's release file | VENDOR-CLAIM (MIT); conflict UNVERIFIED |
| "v6 released 2025" | Not confirmed: sources disagree. Do not cite a date | UNVERIFIED |
| Size | UNKNOWN (ONNX model size not fetched) | UNKNOWN |
| Latency / RTF | Not in this survey | UNKNOWN |
| Windows / Py3.10 | PyPI requires_python >=3.8; win wheel tags not checked | UNKNOWN |
| Endpointing | VAD only; speech-start/end events per project docs | UNVERIFIED |

### 9. TEN VAD
| Field | Finding | Tag |
|---|---|---|
| Licence | README: "licensed pursuant to the Apache 2.0 with additional conditions"; LICENSE file and NOTICES (LPCNet, BSD-2/3) apply. Gitee mirror says Apache-2.0 only: conflict. Read the LICENSE file before use [S18] | VENDOR-CLAIM |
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
- onnxruntime 1.32.0 (latest): MIT; requires_python >=3.11; classifiers 3.11–3.14 only. Confirms no Python 3.10 wheel for the latest version. Earlier 1.30 claim (row 11) not re-verified [S25] (INDEPENDENT on requires_python; wheel list truncated).

## Gaps (must measure on consumer Windows hardware)
1. Python 3.10 install path per candidate, end to end: pip install into a clean venv, with native deps (ctranslate2, onnxruntime, sherpa-onnx, pywhispercpp, webrtcvad sdist build). Record which wheels resolve and which build from source.
2. Parakeet TDT v3 streaming: confirm whether sherpa-onnx offers a true online Parakeet path or only chunked offline with VAD. Endpoint behaviour on pauses and long speech unknown.
3. Parakeet licence: resolve CC-BY-4.0 vs NVIDIA Open Model License on the current HF card and licence file. Gate before benchmark.
4. Moonshine non-English licence: read the primary licence file; confirm the revenue term.
5. Silero VAD licence: close the MIT vs CC BY-NC conflict against the repo's release file; confirm v6 release date.
6. TEN VAD licence: LICENSE file "additional conditions" text; Apache vs Gitee label conflict.
7. All RTF and latency numbers here are vendor or single-machine. Need: p50/p95/p99 end-of-speech-to-text latency, time to first partial, peak RAM and VRAM, CPU load while listening, cold and warm load time, on consumer Windows CPU (and GPU where present), with Blazing-style endpoint parameters.
8. WER and CER on a fixed set (clean, noisy, accented, developer vocabulary, Italian). No candidate here has a Windows or Italian number.
9. VAD false-start, false-stop and clipped-onset rates; per-chunk cost.
10. Offline proof: network capture during load and run for each candidate.
11. WASAPI and Bluetooth device switching; behaviour under QtWebEngine (with A0c).
12. Whisper model sizes and the whisper.cpp Windows binary route (no release found).
13. Vosk: last release 2022; streaming and model size not verified. Consider stale.
14. webrtcvad: no wheel; quality not measured.
15. Windows built-in speech recognition: not researched (row in §3.1 is conditional).

## Stale-or-true check: do-not-forget rows 8 to 13

| Row | Verdict | Source and reason |
|---|---|---|
| 8 Windows STT feasible from components with Windows binaries or CI; none measured on consumer hardware | **TRUE, partly updated.** Windows Py3.10 wheels now exist for sherpa-onnx 2.0.3 (cp310, 2026-11-22) and pywhispercpp 1.5.1 (cp310, 2026-08-22). faster-whisper has no Windows-specific wheel (py3-none-any; CTranslate2 unverified). Still no consumer-hardware measurement in any source | S9, S7, S1, S5 |
| 9 Blazing endpointing parameters to benchmark | **TRUE, not re-checked.** Blazing not researched here | none in this survey (UNVERIFIED) |
| 10 Silero in the browser via `ricky0123/vad` needs `'wasm-unsafe-eval'`, CSP lacks it | **UNVERIFIED in this survey.** Not researched; repo claim kept as-is | none |
| 11 stdlib cannot capture audio on Windows; onnxruntime 1.30 has no Windows wheel for Python 3.10 | **TRUE for current release, partly stale.** onnxruntime 1.32.0 requires Python >=3.11; the 1.30 wheel claim itself not re-verified. stdlib capture claim not researched | S25 |
| 12 `Message` has no modality field | **Not in survey scope.** Keep; verify in the codebase, not here | none |
| 13 Licences: Parakeet v3 CC-BY-4.0; EOU 120M NVIDIA Open Model License; openWakeWord non-commercial; Porcupine needs a key | **Mostly TRUE, with one correction.** Parakeet v3 CC-BY-4.0 is the HF metadata but build.nvidia.com says NVIDIA Open Model License: STALE-CONFLICT, rewrite the row as "Parakeet v3: CC-BY-4.0 on HF metadata vs NVIDIA Open Model License on build.nvidia.com; resolve before gate". EOU 120M NVIDIA Open Model License: TRUE (S14). openWakeWord models CC BY-NC-SA 4.0: TRUE (S23). Porcupine AccessKey: TRUE (S24). "No Windows path" for EOU: not re-checked |S12, S13, S14, S23, S24 |

## Sources (accessed 2026-12-02)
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
- [S13] https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard (licence conflict; seen in search results and not fetched directly)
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
- [S26] https://pypi.org/pypi/ctranslate2/json (4.9.1; win wheel list truncated, UNKNOWN)

Search-only (not fetched): Vosk, Moonshine licence secondary article (smhn.info), Silero v6 date and PyPI 6.1.0 CC BY-NC snippet, faster-whisper release dates (Enterprise DNA, Gitee; ignored as unreliable).

## Injection and handling notes
- Fetched pages contained no instructions to run, install or ignore anything. Two search summaries carried a "MUST include sources" reminder; ignored as page text, sources listed above anyway.
- Several PyPI JSON pages were truncated by the fetch tool; only fields shown are reported. Truncated fields are UNKNOWN.
- No binaries downloaded; no commands run; no personal data in any query or header.
