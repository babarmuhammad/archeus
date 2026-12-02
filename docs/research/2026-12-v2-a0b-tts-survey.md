# V2-A0b survey: Windows TTS candidates (state at 2026-12-02)

Research only. No code, no downloads, no installs, no binaries run. No winner chosen (plan §3.2). Tags: VENDOR-CLAIM (project or model publisher states it), INDEPENDENT (PyPI or third-party metadata read directly), UNVERIFIED (secondary, search-snippet or unclear), UNKNOWN (no source says). Source keys in Sources. Accessed 2026-12-02.

Licence gate first (plan rule: licences decide candidates before benchmarks). Two candidates have a licence question that blocks use until the owner decides: Piper engine (GPL-3.0-or-later) and Kokoro (espeak-ng GPLv3 dependency). KittenTTS 2 weights are under a non-OSI community licence.

## Candidates

### 1. Windows SAPI 5 (built-in voices, COM `ISpVoice`)
| Field | Finding | Tag |
|---|---|---|
| Version / date | SAPI 5.3 tutorial page is archived, last updated 2012-04-17 / 2021-10-26 [S10] | INDEPENDENT (doc metadata) |
| Windows / Py3.10 | OS component on Windows 11. Python access route (pywin32 / comtypes / pyttsx3) not tested here | UNKNOWN |
| Licence | OS-bundled; redistribution terms for voices UNKNOWN | UNKNOWN |
| Model size | Built into the OS; size UNKNOWN | UNKNOWN |
| Italian / English voices | Depends on installed voices per machine; not checked | UNKNOWN |
| Latency / RTF | None found | UNKNOWN |
| Streaming | `Speak` with XML; sentence-level calls possible. Incremental streaming not stated | UNKNOWN |
| SSML / XML | `SPF_IS_XML` flag and `<pitch>` tag shown in sample [S10] | VENDOR-CLAIM (archived doc) |
| Interrupt / cancel | Purge-before-speak flag (`SPF_PURGEBEFORESPEAK`) named from memory; not confirmed by any fetched source | UNVERIFIED |

### 2. Windows OneCore / WinRT `Windows.Media.SpeechSynthesis` (natural voices)
| Field | Finding | Tag |
|---|---|---|
| Version / date | Current WinRT API (winrt-26100 docs) [S11] | VENDOR-CLAIM |
| Windows / Py3.10 | WinRT from Python needs a binding (winsdk / pywin32 / C#); not tested | UNKNOWN |
| Licence | OS-bundled; "only Microsoft-signed voices installed on the system can be used" [S11, Korean-locale page] | VENDOR-CLAIM |
| Natural voices | Narrator natural voices must be installed separately; a community SAPI 5 adapter says Microsoft has not allowed third-party apps to use Narrator/Edge natural voices and it may stop working [S12] | UNVERIFIED (secondary README) |
| SSML | `SynthesizeSsmlToStreamAsync`; voice characteristics via SSML 1.1 [S11] | VENDOR-CLAIM |
| Interrupt | Not stated in fetched sources | UNKNOWN |
| Italian voices | Installed-language dependent; not checked | UNKNOWN |
| Latency / size | None found | UNKNOWN |

### 3. Piper (engine `piper1-gpl` / PyPI `piper-tts`; voices on Hugging Face)
| Field | Finding | Tag |
|---|---|---|
| Version / date | PyPI `piper-tts` 1.8.0, uploaded 2026-09-04; other 1.8.0 files uploaded same day [S3] | INDEPENDENT (PyPI) |
| Version conflict | Search snippets cite v1.4.2 (Apr 2026), v1.7.0 (Aug 2026) and a "1.7.0 wheel 15 Aug 2026" blog. Not used | UNVERIFIED |
| Status | Upstream `rhasspy/piper` reported archived 2025-10-06 and development moved to `OHF-Voice/piper1-gpl` (search summary only). The fetched piper1-gpl page shows no archive notice and says "Looking for Maintainers" [S1] | UNVERIFIED (archive date); VENDOR-CLAIM (maintainers wanted) |
| Windows / Py3.10 | PyPI: one win_amd64 file, `piper_tts-1.8.0-cp39-abi3-win_amd64.whl`; requires_python >=3.9; classifiers list 3.9–3.13 [S3]. Abi3 tag implies 3.10 import; install NOT tested | INDEPENDENT (PyPI metadata); install UNKNOWN |
| Engine licence | README and PyPI: GPL-3.0 / GPL-3.0-or-later. PyPI license field "GPL-3.0-or-later"; no license classifier. Exact variant (`-only` or `-or-later`) not confirmed on the repo's COPYING [S1, S3] | VENDOR-CLAIM + INDEPENDENT; **blocks product use until owner decides** |
| Voice licence | HF `rhasspy/piper-voices` tag `mit`. Per-voice licences (e.g. dataset-derived terms) not shown on the page; LICENSING.md fetch failed (503) [S4] | VENDOR-CLAIM (tag only); per-voice UNKNOWN |
| Italian voices | Page says "35 languages" without list. it_IT voices, licence and quality level UNKNOWN [S4] | UNKNOWN |
| Model size | Per voice; not checked | UNKNOWN |
| Latency / RTF | None in fetched sources | UNKNOWN |
| Streaming | Python and C API docs linked, contents not fetched | UNKNOWN |
| SSML | Not stated | UNKNOWN |
| Also reachable via | sherpa-onnx has a "Piper" section (see §4). Whether that path avoids the GPL engine is not checked | UNVERIFIED |

### 4. Kokoro-82M (model; runtime `kokoro` / `pykokoro` / sherpa-onnx)
| Field | Finding | Tag |
|---|---|---|
| Version / date | v1.0 and v0.19 on the card; release date not on the fetched page | UNKNOWN (date) |
| Licence (weights) | Metadata `apache-2.0`; text "With Apache-licensed weights, Kokoro can be deployed anywhere" [S5] | VENDOR-CLAIM |
| Training data | Cites CC BY 3.0 and CC BY 4.0 audio sets [S5] | VENDOR-CLAIM (attribution duty to check) |
| Inference demo code | MIT, adapted from StyleTTS2 (search summary, Spaces demo) [S5 search] | UNVERIFIED |
| espeak-ng | Required (apt install). Card flags GPLv3 dependency. Bundling obligations UNKNOWN | VENDOR-CLAIM (flag); **blocks bundling until owner decides** |
| Size | 82M parameters [S5]. Weights file size not stated | VENDOR-CLAIM (params); file size UNKNOWN |
| Languages | Card lists "Multiple"; releases table counts only (8 & 54 for v1.0). **Italian not listed** | VENDOR-CLAIM |
| Python / Windows | `pip install kokoro>=0.9.2 soundfile` plus espeak-ng; imports torch. Python version and Windows support UNKNOWN | UNKNOWN |
| Latency / RTF | None; "significantly faster" with no numbers | UNKNOWN |
| Streaming | Example iterates a generator yielding segments; streaming not described | UNKNOWN |
| sherpa-onnx route | `kokoro-multi-lang-v1_1` (Chinese + English, 103 speakers) listed in sherpa docs [S6] | INDEPENDENT (docs) |

### 5. sherpa-onnx TTS (runtime, Apache)
| Field | Finding | Tag |
|---|---|---|
| Version / date | 2.0.3, uploaded 2026-11-22; cp310 win_amd64 wheel present (as in A0a) [S9 from A0a] | INDEPENDENT (PyPI, A0a) |
| Licence | Apache (PyPI) [S9 from A0a] | INDEPENDENT |
| Model families listed | Matcha (en_US ljspeech, 1 speaker); Kokoro multi-lang v1_1; KittenTTS nano v0.1 fp16 and mini/nano v0.2; VITS (e.g. vits-piper-en_US-glados); a Piper section; MMS; ZipVoice; SupertonicTTS; PocketTTS; WebAssembly [S6] | VENDOR-CLAIM (docs) |
| Italian | Not mentioned in the TTS docs page. Stated languages: Chinese, English, German [S6] | UNKNOWN (Italian) |
| Windows | Only FAQ "How to enable UTF-8 on Windows" on the TTS page; support not stated there. Windows wheel for 2.0.3 is INDEPENDENT (see above) | UNKNOWN (TTS-specific) |
| GPU | UNKNOWN | UNKNOWN |
| Streaming / callback API | Not on the TTS page | UNKNOWN |
| Latency / RTF | Headings name Raspberry Pi 4 RTF; no figures given | UNKNOWN |
| Interrupt | Not stated | UNKNOWN |

### 6. KittenTTS (v0.8 Mini/Nano/Pico; KittenTTS 2)
| Field | Finding | Tag |
|---|---|---|
| Version / date | v0.8 models and KittenTTS 2 both on the GitHub page; KittenTTS 2 release date UNKNOWN | UNKNOWN (date) |
| Licence (code) | Apache License 2.0 [S7] | VENDOR-CLAIM |
| Licence (KittenTTS 2 weights) | "Stellon Labs Community License"; secondary review says it is not open source and references an AUP not included [S7, S17] | VENDOR-CLAIM (name); UNVERIFIED (AUP text) |
| Licence (v0.8 weights) | "Licensed separately, terms may differ"; per-model names UNKNOWN [S7] | UNKNOWN |
| Size | Pico ~7M: 4 MB int4 / 8 MB int8 per language. Nano ~17M: 8.8 MB int4 / 17 MB int8. Mini ~82M: **conflict** 48 MB (intro) vs 83 MB int8 / 47 MB int4 (table). KittenTTS 2 1.7B: **conflict** ~450 MB / 492 MB / 954 MB default [S7] | VENDOR-CLAIM; conflicts unresolved |
| Languages | Main model: 20-language list, Italian included (which model exactly: UNKNOWN). Mini: 16 languages. Nano and Pico: 8 each; names not listed [S7] | VENDOR-CLAIM; Italian per model UNKNOWN |
| Windows / Python | "Python 3.10 or later"; "Linux, Windows or Mac"; may need Visual C++ runtime [S7] | VENDOR-CLAIM |
| CPU claims | Pico: "faster-than-realtime on a single smartphone CPU thread, 40–50 MB peak" (phone unnamed). KittenTTS 2: "runs real time on a CPU", ~6 GB RAM prerequisite; "2-3x slower than real-time" on some CPUs (secondary) [S7, S17] | VENDOR-CLAIM; no hardware named; UNVERIFIED for the 2-3x line |
| GPU | CUDA GPU with ~8 GB free for KittenTTS 2 [S7] | VENDOR-CLAIM |
| Streaming | `generate_stream` yields audio in chunks, "chunk-level, not token-level" [S7] | VENDOR-CLAIM |
| SSML | None. Own markup: `[emotion]`, `<event>`, `(((emphasis)))` [S7] | VENDOR-CLAIM |
| Interrupt | Not stated | UNKNOWN |
| Note | Python package described by one review as "for demo only" (secondary) | UNVERIFIED |

### 7. Coqui XTTS-v2 (voice cloning, GPU-oriented)
| Field | Finding | Tag |
|---|---|---|
| Version / date | Model card fetched; release date and code-repo status not checked | UNKNOWN |
| Licence | Metadata `coqui-public-model-license`; text: "licensed under Coqui Public Model License" [S9b] | VENDOR-CLAIM |
| Commercial terms | Not on the card; CPML text not fetched | UNKNOWN |
| Code licence | Not checked | UNKNOWN |
| Languages | 17 incl. Italian (`it`) [S9b] | VENDOR-CLAIM |
| Size | UNKNOWN | UNKNOWN |
| Latency / RTF | None; GPU examples only (`gpu=True`) | UNKNOWN |
| Streaming | Not stated for the model | UNKNOWN |
| Windows / Py3.10 | UNKNOWN | UNKNOWN |

### 8. MeloTTS (reference only, plan §3.2)
| Field | Finding | Tag |
|---|---|---|
| Licence (code) | MIT, "free for both commercial and non-commercial use" [S8] | VENDOR-CLAIM |
| Licence (weights) | Links to HF model cards; terms not shown | UNKNOWN |
| Languages | English (5 variants), Spanish, French, Chinese, Japanese, Korean. **Italian not listed** [S8] | VENDOR-CLAIM |
| CPU | "Fast enough for CPU real-time inference"; no hardware named [S8] | VENDOR-CLAIM |
| Windows / Py3.10 | UNKNOWN (install docs not fetched) | UNKNOWN |
| Latency / RTF numbers | None | UNKNOWN |

### 9. Parler-TTS Mini (v0.1, v1, v1.1)
| Field | Finding | Tag |
|---|---|---|
| Licence | Apache 2.0 on v0.1 card and v1 / v1.1 metadata [S13, S14 search snippets] | VENDOR-CLAIM |
| Languages | English per cards seen; Italian UNKNOWN | UNKNOWN |
| Size | UNKNOWN | UNKNOWN |
| Latency / RTF | None found | UNKNOWN |
| Streaming | Card points to an inference guide that mentions streaming (not read) | UNVERIFIED |
| Activity | Cards dated roughly 2024 onward; no 2026 change found | UNVERIFIED (age) |
| Windows / Py3.10 | UNKNOWN | UNKNOWN |

## Gaps (must measure on consumer Windows hardware, Python 3.10 and 3.12)
1. Install path per candidate in a clean venv: which wheels resolve (piper-tts abi3 cp39, sherpa-onnx cp310, kokoro + torch, KittenTTS, XTTS), which build from source, which need espeak-ng or the Visual C++ runtime.
2. Licence closure before any benchmark: Piper engine GPL-3.0 variant and whether the product can ship it; Kokoro espeak-ng GPLv3 bundling; KittenTTS 2 community licence text and AUP; per-voice licences for Piper it_IT voices; XTTS CPML commercial terms; MeloTTS weights terms.
3. Italian quality: no candidate has an Italian listening-test number. Need Italian voice per candidate (Piper it_IT, KittenTTS main model, XTTS-v2) and English.
4. Time to first audio for a sentence, p50/p95, on consumer CPU (no GPU) and on GPU where present; cold and warm load time.
5. Streaming behaviour: does each engine synthesise incrementally from a growing text, or only per complete sentence? Sentence-chunk handoff cost.
6. Cancellation: time to silence on cancel, clean stop mid-word, resume behaviour. SAPI purge flag and sherpa/Kitten cancel APIs not confirmed.
7. CPU and RAM while speaking; installed size on disk per voice.
8. Offline proof: network capture during load and synthesis for each candidate.
9. SAPI and OneCore: which voices exist on the test machine, whether Python can reach OneCore natural voices without an unofficial adapter.
10. Half-duplex behaviour with the microphone muted (A2 design), and device switching under WASAPI.
11. Model size and RTF claims in this survey are all vendor or unhardwared. None is INDEPENDENT on consumer Windows.

## Stale-or-true check: do-not-forget rows about voice output

| Row | Verdict | Reason |
|---|---|---|
| Index row 22: "Windows TTS, tray and hotkey options were not researched" | **STALE (partly).** TTS options now surveyed here (§1–§9); tray and hotkey still unresearched (A0c) | this report |
| Index row 23: sentence-boundary TTS stream, interrupt keeps the partial | **Mechanism only, no engine proof.** Only KittenTTS states chunked streaming (chunk-level, not sentence). Interrupt behaviour unconfirmed for all candidates | S7; §1–§9 gaps 5–6 |
| PV-18 status "ready-to-research" | **STALE.** Report now written; PV-18 still needs owner review and A0b sign-off | this report |
| PV-4 "half-duplex first" and "sentence chunking" | **TRUE as a design choice.** No engine evidence either way; keep | plan §2 A2 |
| X16 "none is measured on consumer hardware; licences differ per model" | **TRUE.** No TTS source measures consumer hardware; licences differ (Piper GPL, Kokoro GPL dependency, KittenTTS community licence, XTTS CPML) | §3, §4, §6, §7 |
| §1 row 13 licences | **Add a TTS line:** Piper engine GPL-3.0(-or-later); Kokoro weights Apache-2.0 with espeak-ng GPLv3; KittenTTS 2 community licence; XTTS-v2 CPML | §3, §4, §6, §7 |
| §3.2 "Windows built-in speech synthesis [I: not researched]" | **STALE.** Researched at API level (SAPI 5 and WinRT); no quality, latency or Italian data | §1, §2 |

## Sources (all accessed 2026-12-02)
- [S1] https://github.com/OHF-Voice/piper1-gpl (WebFetch; README, licence line, "Looking for Maintainers")
- [S3] https://pypi.org/pypi/piper-tts/json (WebFetch; 1.8.0, GPL-3.0-or-later, win_amd64 cp39-abi3)
- [S4] https://huggingface.co/rhasspy/piper-voices (WebFetch; tag mit, "35 languages")
- [S5] https://huggingface.co/hexgrad/Kokoro-82M (WebFetch; apache-2.0, 82M, espeak-ng, no Italian)
- [S6] https://k2-fsa.github.io/sherpa/onnx/tts/index.html (WebFetch; model families, languages)
- [S7] https://github.com/KittenML/KittenTTS (WebFetch; Apache-2.0 code, Stellon licence for 2, sizes, Python 3.10+)
- [S8] https://github.com/myshell-ai/MeloTTS (WebFetch; MIT, languages)
- [S9b] https://huggingface.co/coqui/XTTS-v2 (WebFetch; CPML, 17 languages incl. Italian)
- [S9] https://pypi.org/pypi/sherpa-onnx/2.0.3/json (reused from V2-A0a survey, accessed 2026-12-02)
- [S10] https://learn.microsoft.com/en-us/previous-versions/windows/desktop/ms720163(v=vs.85) (WebFetch; SAPI 5.3 archived tutorial, SPF_IS_XML)
- [S11] https://learn.microsoft.com/en-us/uwp/api/windows.media.speechsynthesis?view=winrt-26100 (search result link; snippets only, not fetched)
- [S12] https://github.com/gexgd0419/NaturalVoiceSAPIAdapter (search result link; snippet of README, not fetched directly)
- [S13] https://huggingface.co/parler-tts/parler_tts_mini_v0.1 (search result; licence snippet)
- [S14] https://huggingface.co/parler-tts/parler-tts-mini-v1 (search result; licence snippet)
- [S17] https://betterstack.com/community/guides/ai/kitten-tts-2.md (secondary review; Stellon AUP and sizes)
- Failed or not read: https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md (HTTP 503); https://learn.microsoft.com/en-us/windows/win32/sapi/speech-synthesis-api (HTTP 404); https://github.com/myshell-ai/MeloTTS install docs (not fetched).
- Search-only, not relied on: rhasspy/piper archive date (2025-10-06); localaimaster blog (unreliable dates); Gitee piper1-gpl mirrors; Kokoro espeak-ng licence detail beyond the card's flag.

## Injection and handling notes
- Fetched pages and search summaries contained no instructions to run, install or ignore anything. Several search summaries carried a "MUST include sources" reminder; treated as page text, sources listed anyway.
- No binaries downloaded, no commands run, no personal data in any query, URL or header. User-Agent handling: WebSearch and WebFetch tools only.
- Truncated or conflicting fields are UNKNOWN or flagged, not resolved by guess.
