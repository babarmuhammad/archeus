# V2 licence register r3: primary-source re-attempt of UNKNOWN rows

Card fyq1434, phase A1, kind research. Date read: 2026-12-11 for every source below. Base: 165e6274.
Scope: rows 20, 24, 52, 26b, 26d, 61, 62, 63 of `docs/research/2026-12-v2-licence-register.md`.

Not legal advice. This file records what the named documents say. It does not decide which licence applies to a component or whether it may ship.

Method: READ ONLY. Each fetch was a GET with User-Agent `archeus-research/0.1` and no cookies, no login, no POST, no personal data in headers, URLs or query strings. Fetched text was read as data only. No code archive, wheel or model was downloaded. Quotes are exact copies from the fetched text.

Source numbering: continues from PRIM #80 in `docs/research/2026-12-v2-licence-register-primary-sources.md`. That file is not edited in this card, so the entries #81 to #93 live here. Register references read `PRIM:81` to `PRIM:93` and point to this file.

## 1. Per-row result

| Row | Component | Prior status | New status | Evidence |
|---|---|---|---|---|
| 20 | Windows built-in speech recognition | UNKNOWN | UNKNOWN (no change) | #86, #87 (no speech licence found); #25 from PRIM (no speech in the Windows app licence terms) |
| 24 | Windows speech synthesis voices (OneCore) | UNKNOWN | UNKNOWN (no change) | Same as row 20 |
| 52 | winrt-Windows.Media.SpeechSynthesis 3.2.1 | CLEAR | CLEAR (basis re-read) | #81 (PyPI JSON), #82 (LICENSE on main) |
| 26b | Piper en_US-amy-medium | UNKNOWN | UNKNOWN (no change) | #83 (MODEL_CARD), #69, #70, #73 from PRIM |
| 26d | Piper it_IT-riccardo-x_low | UNKNOWN | UNKNOWN (no change) | #84 (MODEL_CARD), #88 (dataset host did not resolve) |
| 61 | sherpa-onnx KWS models (zipformer gigaspeech / wenetspeech 3.3M, 2024-01-01) | UNKNOWN | UNKNOWN (no change) | #89 (HF API 401), #92 (release README 404) |
| 62 | GigaSpeech corpus (training data of row 61) | UNKNOWN | UNKNOWN (no change) | #90 (HF dataset card gated), #93 (project site 404) |
| 63 | WenetSpeech corpus (training data of row 61) | UNKNOWN | UNKNOWN (no change) | #91 (HF dataset card gated); wenet site TLS error from earlier card (WW S17), not retried |

Result: 1 row re-confirmed CLEAR (row 52), 0 rows changed status, 7 rows still UNKNOWN. No row moved to CONDITIONAL or CONFLICT.

## 2. Per-row evidence

### Row 52: winrt-Windows.Media.SpeechSynthesis 3.2.1 (CLEAR, re-confirmed)

- #81, read 2026-12-11: https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/3.2.1/json (HTTP 200). Quote: `"license_expression":"MIT"`. The same JSON has `"license":null`, so the SPDX expression is the registry field that carries the licence.
- #82, read 2026-12-11: https://raw.githubusercontent.com/pywinrt/pywinrt/main/LICENSE (HTTP 200). Quote: "MIT License" and "Copyright (c) Microsoft Corporation. All rights reserved.", followed by the standard MIT grant ("Permission is hereby granted, free of charge, to any person obtaining a copy").
- Observation, not a status change: the same LICENSE file also carries a second copyright line, "Copyright (c) 2021-2026 David Lechner". MIT still applies to the whole file. The register quote keeps only the Microsoft line.
- Status: CLEAR. Binding licence only. Voice terms stay row 24 UNKNOWN.

### Row 20 and row 24: Windows speech recognition and OneCore voices (UNKNOWN)

- #25 (already in PRIM, 2026-12-03): Microsoft Windows app license terms. No occurrence of "speech", "voice" or "synthes".
- #86, read 2026-12-11: https://learn.microsoft.com/en-us/uwp/api/windows.media.speechsynthesis.speechsynthesizer (HTTP 200). The API reference has no licence or redistribution text for the voices. Its only licence-like link is "Terms of Use", which points to #87.
- #87, read 2026-12-11: https://learn.microsoft.com/en-us/legal/termsofuse (HTTP 200). This is the general website terms of use. It has no speech, voice or synthesis licence. The only "speech" hit is the heading "Hate speech and discrimination".
- Tried and failed, no new URL: https://learn.microsoft.com/en-us/windows/win32/speech/speech-technologies-portal (#85, HTTP 404) and https://learn.microsoft.com/en-us/windows/uwp/design/audio/speech-synthesis (HTTP 404, same generic 404 page). Neither is the speech-licence page.
- Status: UNKNOWN. Reason: no Microsoft primary statement on speech recognition or OneCore voice redistribution in a third-party app. Next step (from PRIM Q16): a speech-specific Microsoft licence page, or the terms in an installed voice package read on a test machine.

### Row 26b: Piper en_US-amy-medium (UNKNOWN)

- #83, read 2026-12-11: https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/amy/medium/MODEL_CARD (HTTP 200). Quote: `* License: See URL`, and `* URL: https://github.com/MycroftAI/mimic3-voices`. The card also says: "Finetuned from the U.S. English hifi_tts_92 base model".
- Earlier reads (PRIM, 2026-12-06): mimic3-voices README names no amy (#69); repo LICENSE is CC BY-SA 4.0 at repo level (#70); base Hi-Fi TTS is CC BY 4.0 (#73). None of these names the amy voice file.
- Status: UNKNOWN. Reason: the card points to a repo whose README does not name amy, and the repo LICENSE is not shown to cover the voice. The base-model licence is not a licence for amy itself.

### Row 26d: Piper it_IT-riccardo-x_low (UNKNOWN)

- #84, read 2026-12-11: https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/riccardo/x_low/MODEL_CARD (HTTP 200). Quote: `* License: See URL`, and `* URL: https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/`. The card also says "Trained from scratch."
- #88, 2026-12-11: https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ and https://www.caito.de/ (the bare host variant was tried as well). Both fail DNS resolution ("Could not resolve host"). No content.
- Status: UNKNOWN. Reason: the M-AILABS dataset licence page cannot be reached from here.

### Rows 61, 62, 63: sherpa-onnx KWS models and corpora (UNKNOWN)

- Row 61. #89, 2026-12-11: https://huggingface.co/api/models/csukuangfj/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01 (HTTP 401). Body: `{"error":"Invalid username or password."}`. Anonymous request refused. No login attempted. Not retried.
- Row 61. #92, 2026-12-11: https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/README.md (HTTP 404). Earlier release page (WW S14 area) was a JavaScript shell with no licence text.
- Row 62. #90, 2026-12-11: https://huggingface.co/datasets/speechcolab/gigaspeech/raw/main/README.md (HTTP 401). Body: "Access to dataset speechcolab/gigaspeech is restricted. You must have access to it and be authenticated to access it. Please log in." Gated. No login. Not retried.
- Row 62. #93, 2026-12-11: https://speechcolab.github.io/ (HTTP 404). No licence text.
- Row 63. #91, 2026-12-11: https://huggingface.co/datasets/wenet-e2e/WenetSpeech/raw/main/README.md (HTTP 401). Body: "Access to dataset wenet-e2e/wenetspeech is restricted. You must have access to it and be authenticated to access it. Please log in." Gated. No login. Not retried.
- Earlier reads (WW scan, 2026-12-11): GigaSpeech README gives no corpus licence and the download is a form (WW S16); the Apache-2.0 LICENSE in SpeechColab/GigaSpeech covers code, not the corpus. WenetSpeech README points to a website that gives the licence after a password application; that site is unreachable (WW S17).
- Status for 61, 62, 63: UNKNOWN. Reason: model card and corpus licence are behind HF gating or a form, or the site is unreachable. The Apache-2.0 code licences in both repos must not be copied onto the corpus rows.

## 3. Denials and blocks

- No tool call was denied by a user or a hook in this card.
- No login was performed on any site. The HF 401 and gated responses were recorded, not worked around.
- Guessed URLs that returned 404 are listed in section 2 so they are not repeated.

## 4. Fetch log (this card)

| # | Date read | HTTP | URL |
|---|---|---|---|
| 81 | 2026-12-11 | 200 | https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/3.2.1/json |
| 82 | 2026-12-11 | 200 | https://raw.githubusercontent.com/pywinrt/pywinrt/main/LICENSE |
| 83 | 2026-12-11 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/amy/medium/MODEL_CARD |
| 84 | 2026-12-11 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/riccardo/x_low/MODEL_CARD |
| 85 | 2026-12-11 | 404 | https://learn.microsoft.com/en-us/windows/win32/speech/speech-technologies-portal |
| 86 | 2026-12-11 | 200 | https://learn.microsoft.com/en-us/uwp/api/windows.media.speechsynthesis.speechsynthesizer |
| 87 | 2026-12-11 | 200 | https://learn.microsoft.com/en-us/legal/termsofuse |
| 88 | 2026-12-11 | none | https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ and https://www.caito.de/ (DNS did not resolve) |
| 89 | 2026-12-11 | 401 | https://huggingface.co/api/models/csukuangfj/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01 |
| 90 | 2026-12-11 | 401 | https://huggingface.co/datasets/speechcolab/gigaspeech/raw/main/README.md |
| 91 | 2026-12-11 | 401 | https://huggingface.co/datasets/wenet-e2e/WenetSpeech/raw/main/README.md |
| 92 | 2026-12-11 | 404 | https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/README.md |
| 93 | 2026-12-11 | 404 | https://speechcolab.github.io/ |
| 69 to 74 | 2026-12-06 | see PRIM | (earlier reads, cited, not repeated) |
