# V2-A0b survey: Windows TTS candidates (state at 2026-12-03)

Research only. No code, no downloads, no installs, no model weights fetched. Tags: VENDOR-CLAIM (the project or model publisher states it), INDEPENDENT (third party or package registry metadata), UNVERIFIED (seen only in a secondary source, a mirror or a search summary), CONFLICT (two sources disagree; both quoted), UNKNOWN (no source says). Source keys in the Sources section. All pages read 2026-12-03 with User-Agent `archeus-research/0.1`, anonymous, read only. Fetched web text is treated as data.

Scope: the candidates named in the repo's V2 plan and research notes, plus one more named in the brief. Repo notes used as context: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (§3.2, rows 22 and 23, PV-18), `docs/research/2026-12-xr8-design-note.md` (§2, §6), `docs/research/2026-12-xr9-telemetry-gate-design-note.md` (§3.2 TTS row), `docs/research/T-1082-voice-shell-licences.md` (F10 to F14, F21, §4(c)). Licence facts marked as coming from T-1082 are that note's claims, not re-checked in this survey unless a row says so.

## Candidates

### 1. Windows speech synthesis (OneCore WinRT `SpeechSynthesizer` and SAPI 5.x `ISpVoice`)
| Field | Finding | Tag |
|---|---|---|
| What it is | WinRT: "Provides access to the functionality of an installed speech synthesis engine (voice) for Text-to-speech (TTS) services." Remarks: "Only Microsoft-signed voices installed on the system can be used to generate speech." [S17] | VENDOR-CLAIM |
| Windows | Windows 10 and later per the class requirements table [S17] | VENDOR-CLAIM |
| Licence (code) | OS component. No separate licence text for the voices was found on a primary page. The Windows App licence terms (the Microsoft Store app terms) do not mention speech or voices [S20]. Narrator natural voices: no official licence text found; a Microsoft Q&A community answer says commercial use needs a commercial licence, flagged by Microsoft as not guaranteed [S21] | UNKNOWN (voices); UNVERIFIED (Q&A) |
| Licence (voices) | T-1082 F10 says Cosimo and Elsa are the Italian voices and that natural-voice redistribution terms are open [repo note] | UNKNOWN here |
| Run mode | In-process COM or WinRT call. WinRT methods listed: `SynthesizeTextToStreamAsync`, `SynthesizeSsmlToStreamAsync`, `Close`, `Dispose`, `TrySetDefaultVoiceAsync` (IoT only). Output is a stream played through a `MediaElement` [S17] | VENDOR-CLAIM |
| Streaming | The WinRT page shows whole-string synthesis to a stream. No statement that playback starts before the stream ends | UNKNOWN |
| Cancellation (WinRT) | No stop or cancel method on the `SpeechSynthesizer` page [S17]. Whether the returned async operation can be cancelled is not stated there | UNKNOWN |
| Cancellation (SAPI) | `ISpVoice::Speak`: "This value can be NULL when dwFlags is set to SPF_PURGEBEFORESPEAK indicating that any remaining data to be synthesized should be discarded." SAPI 5.3 page, archived (last updated 2021, content dated 2017) [S18] | VENDOR-CLAIM (archived doc) |
| Latency | Not measured in any source found | UNKNOWN |
| Languages | Depends on installed voices. Not enumerated here | UNKNOWN |
| CPU / GPU | None needed (OS voices); CPU and RAM not measured | UNKNOWN |
| Network / telemetry | Not stated on the pages read. The Windows App terms say the software "may collect information about you" but that text covers the app, not the speech API [S20]. Capture not run | UNKNOWN |
| Python 3.10 path | Not checked (a WinRT or COM binding would be a separate package) | UNKNOWN |

### 2. Piper (`piper-tts`, OHF-Voice fork, formerly rhasspy/piper)
| Field | Finding | Tag |
|---|---|---|
| Version / date | `piper-tts` 1.8.0, latest files uploaded 2026-09-04 (PyPI JSON) [S2] | INDEPENDENT |
| Repo status | The original `rhasspy/piper` repo: "This repository was archived by the owner on Oct 6, 2025. It is now read-only." Successor: "Development has moved: https://github.com/OHF-Voice/piper1-gpl" [S3]. T-1082 gives the archive date as 2025-08 [repo note]. CONFLICT on the date (2025-10-06 here) | INDEPENDENT (date conflict with repo note) |
| Licence (code) | CONFLICT. Successor repo: PyPI `info.license` "GPL-3.0-or-later" [S2]; sidebar "GPL-3.0 license" [S1]. Old archived repo sidebar: "MIT license" [S3]. The LICENSE file text of the successor repo was not readable (HTTP 404 on two URLs) | INDEPENDENT (PyPI, sidebars); licence text UNKNOWN |
| Embedded GPL code | "embeds espeak-ng for phonemization" [S1]. espeak-ng is GPL per T-1082 F12 (repo note; not re-checked) | VENDOR-CLAIM |
| Licence (weights) | HF `rhasspy/piper-voices` card: `license: mit` in the header tag [S4][S5]. The card says nothing about per-voice licences. T-1082 says voice models carry "separate files with their own licences" [repo note]. CONFLICT between the card tag and the repo note's reading; the individual voice cards were not opened | CONFLICT |
| Windows | Wheel `piper_tts-1.8.0-cp39-abi3-win_amd64.whl` is the only win_amd64 file; source and other wheels not listed in the PyPI check [S2]. An abi3 wheel is generally usable on Python 3.10; that inference is not confirmed by a source | INDEPENDENT (wheel); INFERRED for 3.10 |
| Run mode | Python API `PiperVoice` (in-process); a C/C++ API and a web server are linked from the repo [S1]. The Python page shows `PiperVoice.synthesize` for streaming and `synthesize_wav` for a file [S6] | VENDOR-CLAIM |
| Streaming | `for chunk in voice.synthesize("...")`, each chunk gives `sample_rate`, `sample_width`, `sample_channels`, `audio_int16_bytes` [S6] | VENDOR-CLAIM |
| Cancellation | Not documented on the Python page: no cancel, abort or stop call. Stopping by leaving the loop is possible in principle; not verified | UNKNOWN |
| Latency | No number found in the pages read | UNKNOWN |
| Languages | "35 languages" on the voices card [S4] | VENDOR-CLAIM |
| CPU / GPU | Not stated in pages read | UNKNOWN |
| Network / telemetry | Not stated in the README or API page read [S1][S6] | UNKNOWN |

### 3. Kokoro-82M weights with `kokoro-onnx` runner
| Field | Finding | Tag |
|---|---|---|
| Weights licence | HF metadata `License: apache-2.0`; "With Apache-licensed weights" [S7] | VENDOR-CLAIM |
| Weights size and params | "82 million parameters" [S7]. Sizes in the repo note (about 300 MB; 80 MB quantised) are T-1082 claims | VENDOR-CLAIM |
| Runner licence | `kokoro-onnx` README: "kokoro-onnx: MIT" and "kokoro model: Apache 2.0" [S9]. PyPI `info.license` null; description says "kokoro-onnx: MIT" [S8] | INDEPENDENT |
| Version / date | `kokoro-onnx` 0.6.1, uploaded 2026-08-19 (PyPI JSON) [S8] | INDEPENDENT |
| Runner dependencies | `espeakng-loader`, `numpy`, `onnxruntime`, `phonemizer`; `onnxruntime-gpu` only with the `gpu` extra [S8] | INDEPENDENT |
| espeakng-loader licence | CONFLICT. T-1082 F13 tags espeakng-loader as GPL (its own `[I]` tag) [repo note]. PyPI for `espeakng-loader` 0.2.4 gives `info.license` null and no licence text; its summary says it "loads the espeak-ng shared library" [S10]. The espeak-ng licence itself is GPL per T-1082 F12 (not re-checked) | CONFLICT (repo note vs PyPI); UNKNOWN for the loader's own licence |
| Windows | Only `kokoro_onnx-0.6.1-py3-none-any.whl` and an sdist on PyPI; no win_amd64 wheel [S8]. The `onnxruntime` dependency: the a0a survey found onnxruntime 1.32.0 requires Python 3.11 or later [a0a survey]. Whether `kokoro-onnx` resolves an older onnxruntime on 3.10 was not checked | INDEPENDENT (files); UNKNOWN (3.10 resolution) |
| Run mode | Python package, imported in-process. Examples use `uv run hello.py` [S9] | INDEPENDENT (example shape) |
| Streaming | The `kokoro-onnx` README read on 2026-12-03 does not mention `create_stream`, streaming or async [S9]. A search summary mirror says the `Kokoro` class has `create()` and `create_stream()` for low-latency chunks [S23]. CONFLICT between the README and the mirror. The API was not confirmed from the code | CONFLICT; UNVERIFIED |
| Cancellation | Not documented in pages read | UNKNOWN |
| Latency | No measured number in pages read. Project text: "significantly faster and more cost-efficient" (model card) [S7] | VENDOR-CLAIM (no figure) |
| Languages | HF: "Languages: Multiple"; releases table "Langs & Voices": 8 & 54 for v1.0, 1 & 10 for v0.19 [S7]. Italian coverage not stated | VENDOR-CLAIM; Italian UNKNOWN |
| Phonemizer | Model card uses `misaki` for G2P and installs `espeak-ng` with apt in a Colab cell [S7]. Windows espeak install not documented in pages read | UNKNOWN |
| CPU / GPU | Not stated in pages read | UNKNOWN |
| Network / telemetry | Not stated in pages read | UNKNOWN |

### 4. MeloTTS (Jarvis reference only; `myshell-ai/MeloTTS`)
| Field | Finding | Tag |
|---|---|---|
| Code licence | README: "This library is under MIT License, which means it is free for both commercial and non-commercial use." Sidebar "MIT license" [S11] | VENDOR-CLAIM |
| Weights licence | HF `myshell-ai/MeloTTS-English`: header "License: mit". The card has no separate weights licence text [S12] | VENDOR-CLAIM |
| Languages | English (American, British, Indian, Australian, Default), Spanish, French, Chinese (mixed with English), Japanese, Korean [S11][S12]. No Italian | VENDOR-CLAIM |
| Windows | No Windows install note on the README; links to `docs/install.md` [S11] (not read) | UNKNOWN |
| Run mode | Python library. Device options (cpu, cuda, mps) not named on the page read | UNKNOWN |
| Streaming | No streaming statement. Speed claim: "Fast enough for CPU real-time inference" [S11] | VENDOR-CLAIM (speed, no figure); streaming UNKNOWN |
| Latency, cancellation | Not stated | UNKNOWN |
| CPU / GPU | CPU "real-time" claim only | VENDOR-CLAIM |
| Network / telemetry | Not stated in pages read | UNKNOWN |
| Repo note | Jarvis runs MeloTTS on `mps` (macOS) [repo note, `docs/research/2026-10-external-research.md`] | repo note |

### 5. XTTS-v2 (Coqui; named in the brief, not in the repo docs)
| Field | Finding | Tag |
|---|---|---|
| Code licence | `coqui-tts` 0.28.0 PyPI `info.license` "MPL-2.0" [S15]. GitHub sidebar "MPL-2.0 license" [S16] | INDEPENDENT |
| Weights licence | HF `coqui/XTTS-v2`: "This model is licensed under Coqui Public Model License." [S13] | VENDOR-CLAIM |
| CPML scope | Full text not readable: `coqui.ai/cpml` and `coqui.ai/cpml.txt` returned HTTP 404 on 2026-12-03 [S14]. A search summary of HF mirrors describes CPML 1.0.0 as non-commercial: "A payment received directly or indirectly from the model or its output disqualifies a use from being non-commercial" [S24, mirror]. UNVERIFIED against the primary text | UNVERIFIED |
| Version / date | `coqui-tts` 0.28.0, uploaded 2026-10-19 (PyPI JSON) [S15] | INDEPENDENT |
| Windows | `coqui-tts` 0.28.0 lists only a `py3-none-any` wheel and an sdist; no win_amd64 wheel [S15]. Runtime needs (torch) not checked | INDEPENDENT (files); UNKNOWN (runtime) |
| Run mode | Python library, in-process [S16] | INDEPENDENT (shape) |
| Streaming | README: "ⓍTTS can now stream with <200ms latency." [S16]. No API name or cancel call found on the pages read | VENDOR-CLAIM (latency, no method) |
| Cancellation | UNKNOWN | UNKNOWN |
| Latency | "<200ms" vendor claim, hardware not stated | VENDOR-CLAIM |
| Languages | 17 listed: en, es, fr, de, it, pt, pl, tr, ru, nl, cs, ar, zh-cn, ja, hu, ko, hi [S13]. Italian listed | VENDOR-CLAIM |
| Maintenance | A search summary says Coqui Inc. shut down in January 2024 [S24, secondary]. The HF page shows no maintenance status | UNVERIFIED |
| CPU / GPU | Not stated in pages read | UNKNOWN |
| Network / telemetry | First-run model download from the Hub is not checked here | UNKNOWN |

## Comparison

| Candidate | Code licence | Weights / voice licence | Windows path (read) | Run mode | Streaming | Cancel | Italian | Blocker |
|---|---|---|---|---|---|---|---|---|
| Windows OneCore / SAPI | OS component | Voices: UNKNOWN; Q&A says commercial licence needed (unofficial) | Built in | In-process COM / WinRT | UNKNOWN (WinRT); SAPI purge flag documented | SAPI: purge with NULL text (archived doc). WinRT: UNKNOWN | Per repo note (F10), not checked | Voice terms UNKNOWN; WinRT cancel UNKNOWN |
| Piper | GPL-3.0-or-later (successor repo); MIT (archived repo) | Voices tagged MIT; repo note says per-voice | abi3 win_amd64 wheel | In-process Python; also C/C++ API and server | Chunk iterator | UNKNOWN | UNKNOWN | CONFLICT on code licence and voice licence; GPL embeds espeak-ng (T-1082 §4(c)) |
| Kokoro-82M + kokoro-onnx | MIT (runner) | Apache-2.0 (weights) | sdist / py3-none-any only; onnxruntime 3.10 resolution UNKNOWN | In-process Python | CONFLICT (README vs mirror) | UNKNOWN | UNKNOWN | espeakng-loader licence CONFLICT (GPL per repo note, null on PyPI) |
| MeloTTS | MIT | MIT (HF tag) | UNKNOWN | In-process Python | UNKNOWN | UNKNOWN | No | Not Italian; streaming UNKNOWN |
| XTTS-v2 | MPL-2.0 (code) | CPML (weights) | sdist / py3-none-any only | In-process Python | "<200ms" claim, no method | UNKNOWN | Yes (listed) | CPML non-commercial per mirror only; maintenance UNVERIFIED |

## What blocks a choice
- **Piper: licence conflict and GPL in process.** The successor repo is GPL-3.0-or-later and the archived repo is MIT. The voice cards say MIT; the repo note says per-voice. T-1082 §4(c) keeps GPL code out of the Archeus process; Piper's wheel embeds espeak-ng, so an in-process import breaks that rule. Only a sidecar keeps it within the rule. Both readings are recorded; none is resolved here.
- **Kokoro: runner dependency.** `kokoro-onnx` pulls `espeakng-loader`. The repo note calls the loader GPL; PyPI gives no licence. The loader's own licence text was not read. Streaming API exists in one mirror and not in the README.
- **XTTS-v2: non-commercial weights if the mirror summary is right.** The primary CPML text was not readable. Code is MPL-2.0. Italian is listed.
- **Windows voices: voice terms UNKNOWN.** The API route is an OS component. The licence of the natural voices and any third-party use were not found on a primary page. WinRT cancellation is not documented on the page read.
- **MeloTTS: no Italian, streaming UNKNOWN.** Licence is clean on the cards read; weights licence is the HF tag only.
- **Unknowns for all:** latency, RAM, VRAM, CPU load, cold start, Windows 3.10 install path, network calls. None measured.

## What a later benchmark must measure
1. Python 3.10 clean-venv install per candidate (native deps, wheel vs sdist build), recording which resolve.
2. Time to first audio for one sentence and for a paragraph, p50 and p95, on consumer Windows CPU. Repeat with GPU where the engine supports it.
3. Cancel: time from stop to silence, whether the output clips mid-word, and whether the engine's own synthesis stops (not only playback). For SAPI, test `SPF_PURGEBEFORESPEAK` with NULL text; for generators, test loop break.
4. Streaming: whether a growing text (sentence chunks) gives audio before the full sentence is synthesised.
5. CPU and RAM while speaking; cold and warm load time; installed size; VRAM if used.
6. Network capture during load and synthesis, per candidate (offline proof; first-run downloads counted separately).
7. Quality on a fixed text set in English and Italian: a listening test with a fixed script; mean opinion score is not in scope unless a method is agreed.
8. Licence files read from the repo and the voice card for every voice used, before any bundling or download is gated.

## Recommendation
None. The evidence does not single out one engine. Windows speech has the simplest licence position (OS component) but its voice terms and WinRT cancellation are unknown. Piper, Kokoro and XTTS-v2 each carry a licence question that is open in this survey. The strength of evidence for any choice is weak until the licence questions above and the benchmark numbers are in.

## Sources (accessed 2026-12-03)
Fetched through WebFetch unless noted.
- [S1] https://github.com/OHF-Voice/piper1-gpl (repo page; sidebar licence; "embeds espeak-ng")
- [S2] https://pypi.org/pypi/piper-tts/json
- [S3] https://github.com/rhasspy/piper (archive notice; sidebar MIT)
- [S4] https://huggingface.co/rhasspy/piper-voices (licence tag; 35 languages)
- [S5] https://huggingface.co/rhasspy/piper-voices/raw/main/README.md (licence field mit; no voice licence text)
- [S6] https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md (streaming loop)
- [S7] https://huggingface.co/hexgrad/Kokoro-82M
- [S8] https://pypi.org/pypi/kokoro-onnx/json
- [S9] https://github.com/thewh1teagle/kokoro-onnx (README licence lines; no create_stream)
- [S10] https://pypi.org/pypi/espeakng-loader/json
- [S11] https://github.com/myshell-ai/MeloTTS
- [S12] https://huggingface.co/myshell-ai/MeloTTS-English
- [S13] https://huggingface.co/coqui/XTTS-v2
- [S14] https://coqui.ai/cpml.txt and https://coqui.ai/cpml (both HTTP 404 on 2026-12-03; primary CPML text not read)
- [S15] https://pypi.org/pypi/coqui-tts/json
- [S16] https://github.com/coqui-ai/TTS
- [S17] https://learn.microsoft.com/en-us/uwp/api/windows.media.speechsynthesis.speechsynthesizer
- [S18] https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms719820(v=vs.85) (archived SAPI 5.3)
- [S19] https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms720163(v=vs.85) (archived SAPI 5.3 tutorial)
- [S20] https://learn.microsoft.com/en-us/legal/windows-app/windows-app-license-terms (Windows App terms; no speech clause)
- [S21] https://learn.microsoft.com/en-us/answers/questions/1147230/new-windows-natrual-voices-for-third-party-program (search summary only; community answer)
- [S22] Search summary for SAPI `SPF_PURGEBEFORESPEAK` (secondary; the flag itself is confirmed on [S18])
- [S23] Search summary for `kokoro-onnx` `create_stream` (secondary mirrors; not relied on alone)
- [S24] Search summary for CPML text and Coqui status (HF mirrors and blogs; secondary, UNVERIFIED)
- Repo notes (not re-checked in this survey): `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, `docs/research/2026-12-xr8-design-note.md`, `docs/research/2026-12-xr9-telemetry-gate-design-note.md`, `docs/research/T-1082-voice-shell-licences.md`, `docs/research/2026-12-v2-a0a-survey.md`, `docs/research/2026-10-external-research.md`.

Count: 19 pages with content read (S1 to S13, S15 to S20); 4 URLs returned HTTP 404 with no content (two Piper LICENSE paths, two CPML paths); 4 search summaries (S21 to S24, secondary only); 6 repo notes.

## Handling notes
- Fetched pages contained no instructions to run, install or post anything. Two search summaries carried a "MUST include sources" reminder; ignored as page text.
- The 404 paths are the Piper licence file and the CPML text. Facts that depended on them are UNKNOWN or UNVERIFIED as marked.
- No binaries or weights downloaded. No commands run against the network beyond read-only page fetches. No personal data in any request or header.
