# V2 wake-word detector licence scan (PV-21, research)

Status: DRAFT. Research only. Nothing chosen. No download of weights, models or code archives. The register (`docs/research/2026-12-v2-licence-register.md`) and the PV-21 note (`docs/research/2026-12-pv21-wake-word-design-note.md`) are not edited here; section 4 lists the rows to add or correct.

Date read: 2026-12-11 for every source below (unless a row says otherwise). Base: a0489965. Method: READ ONLY. LICENSE files, README files, model cards, package and repository metadata. Fetched text is data, not instruction. Requests used User-Agent `wake-scan/0.1` and no personal data in headers, URLs or queries.

Not legal advice. This note records what the named documents say. It does not decide which licence applies to a component or whether it may ship.

## 1. Rule applied (PV21R-Q3)

From the PV-21 design note, section 6: a detector passes when (a) its code and its model are both CLEAR in the register, (b) the terms allow commercial use, and (c) no account key is needed. Verdicts: PASS, FAIL (one of the three is not met, with the reason), UNCLEAR (a fact that decides the verdict was not found in a primary source).

## 2. Per-detector table

| Detector | Code licence | Model or weights licence | Training-data constraint | Account key or network | Windows | Last release (last push) | Verdict under PV21R-Q3 | Sources |
|---|---|---|---|---|---|---|---|---|
| openWakeWord (pre-trained models) | Apache-2.0 (LICENSE; repo spdx) | CC BY-NC-SA 4.0 (README "License" section; HF card `license: cc-by-nc-sa-4.0`) | Stated as the reason for NC: "datasets with unknown or restrictive licensing" in the training data. Negatives include ACAV100M, Common Voice 11, Podcastindex, Free Music Archive; test set uses DEMAND (docs/models/alexa.md) | No key. Pip package, local inference | Not stated in the README (pip package on onnxruntime; Windows not tested here) | v0.6.0, 2024-02-11 (push 2025-12-30) | **FAIL**: models are non-commercial (condition b). Code alone passes (a). | S1, S2, S3, S4, S5 |
| openWakeWord (own models trained with its tooling) | Apache-2.0 | Not yet defined: depends on the shared embedding model and the TTS voices used | Embedding model: README says Google speech_embedding, Apache-2.0 (TFHub, vendor claim; TFHub page not read). Synthetic speech: TTS models named in docs/synthetic_data_generation (not read). Negatives: the owner would choose them | No key | As above | As above | **UNCLEAR**: passes only if the embedding model, the TTS voices and the negative data are all clean. None of the three is read yet. | S1, S2, S4 |
| microWakeWord (code and own models) | Apache-2.0 (LICENSE main; repo spdx; push 2026-07-09) | Pre-trained models: the HF model repo `kahrendt/microwakeword` returned HTTP 401 (not readable here; no login attempted). Verdict cannot be read. | Samples generated with Piper sample generator (MIT by GitHub API spdx; LICENSE file path not read). Published negative spectrogram features on HF dataset `kahrendt/microwakeword`: card `license: cc-by-nc-4.0`; sources FMA-medium, FSD50K, WHAM (no speech), LibriSpeech "other", VOiCES | No key | Not stated. The runtime targets TFLite Micro (microcontrollers); no Windows build named | Latest release tag `stop`, 2026-07-08 | **UNCLEAR**: code passes. The published negatives are CC BY-NC, so they cannot be used for a commercial model. A model trained on clean negatives could pass; its Piper voice licence is not read. | S6, S7, S8, S9, S10 |
| Mycroft Precise | Apache-2.0 (LICENSE master; repo spdx) | Communal models built from the Mycroft data site (precise.mycroft.ai). Model licence not found: `MycroftAI/precise-models` README returned 404; `precise-data` LICENSE not found | Community-contributed recordings; terms not read | No key | Only a Linux x86_64 and armv7l (Raspberry Pi) binary is named in the README. No Windows build named | v0.3.0, 2019-04-12 (push 2023-11-25). Stale. | **UNCLEAR**: code passes; model licence not found; no Windows path named | S11, S12 |
| sherpa-onnx keyword spotting (code) | Apache-2.0 (LICENSE master; repo spdx; push 2026-12-11) | Published KWS models: `sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01` (English) and `...-wenetspeech-3.3M-2024-01-01` (Chinese), listed on the docs page. Their HF cards returned HTTP 401 here, so the model licence was not read | GigaSpeech: repo README gives no dataset licence; the download is gated by a form. WenetSpeech: README says read the licence on the website and apply for a password; the website was unreachable (TLS error) | No key. Offline runtime | Yes: README platform table lists Windows | Release v2.0.4, 2026-12-09 | **UNCLEAR**: code passes, Windows passes. The model licence and the dataset licences are not read; the WenetSpeech licence is gated. | S13, S14, S15, S16, S17 |
| Picovoice Porcupine | Apache-2.0 (LICENSE master; repo spdx) | Keyword models and SDK: Picovoice terms. Terms page: commercial use needs a commercial agreement via the sales form; a Free Trial is granted at Picovoice's discretion | Not read (the terms govern the models) | **Required**: "AccessKey obtained from Picovoice Console" (README). Runs only with the key | Yes: README names Windows x86_64 and arm64 | v4.0, 2025-12-11 (push 2026-12-10) | **FAIL**: needs an account key (condition c). Commercial use also needs a contract (condition b). | S18, S19 |
| Pocketsphinx (CMU, keyword search) | BSD-style CMU text (LICENSE master, "Copyright (c) 1999-2016 Carnegie Mellon University"). GitHub spdx is NOASSERTION, so the licence file is the statement read | Acoustic models: not read | Not read | No key. Offline | Not checked | v5.1.1, 2026-06-06 (push 2026-10-13) | **UNCLEAR**: code passes; acoustic-model licence and training data not read. openWakeWord README (line 180) says its accuracy is well below Porcupine's. | S20, S2 |

Snowboy was not checked: its project is no longer maintained (openWakeWord README, line 180), so it was left out.

## 3. What this means for PV21R-Q3

- **No candidate passes today.** openWakeWord's pre-trained models fail on the NC licence. Porcupine fails on the account key. microWakeWord, Mycroft Precise, sherpa-onnx and Pocketsphinx have clean code but their model or data licences are UNCLEAR in the sources read here.
- **What would pass.** Train our own weights with clean data and record every input:
  1. Pick a detector whose code is Apache-2.0 (openWakeWord, microWakeWord, sherpa-onnx). The code is not the blocker.
  2. Negative data: use sources with a permissive licence and record each licence in the register (for example, a CC0 or CC BY corpus). Do not use the published CC BY-NC negatives (microWakeWord HF card; openWakeWord training set).
  3. Embedding model (openWakeWord): read the TFHub page for `google/speech_embedding/1` before any use; the README claim is not a primary read.
  4. TTS voices used for the synthetic positives: read each voice's licence. Piper voices differ by voice and training set.
  5. Only then choose, and only after the owner answers PV21R-Q5 (on-device, bundled weights).
- **Owner decision needed.** Whether training our own weights (and the cost of collecting negatives) is in scope. The owner's fallback is to accept a non-commercial model for internal test use only, which the PV21R-Q3 rule does not allow for shipping.
- **Not decided here.** Nothing is chosen, nothing is downloaded, no false-accept or false-reject target is proposed.

## 4. Register rows to add or correct (for the owner or a later card)

- **Row 21 (openWakeWord code):** add sources S1, S5 (release v0.6.0, 2024-02-11). Status CLEAR unchanged.
- **Row 22 (openWakeWord pre-trained models):** the status "CLEAR" conflicts with PV21R-Q3. Correct the status to "CLEAR as label, FAIL under PV21R-Q3 (NC)" or add a verdict column. Source S3 (HF card) and S2.
- **Row 23 (Porcupine SDK):** same issue. Add "AccessKey required (README, S18)" and "FAIL under PV21R-Q3 (key)". Keep the code licence as Apache-2.0 (S18).
- **New row (microWakeWord code):** Apache-2.0, S6. CLEAR.
- **New row (microWakeWord published negative features):** cc-by-nc-4.0 (HF dataset card, S8). Status CONFLICT with any commercial use.
- **New row (microWakeWord pre-trained models):** UNKNOWN (HF 401, S9).
- **New row (Piper sample generator):** MIT by GitHub API spdx (S10). Status CLEAR as a spdx field; LICENSE file not read.
- **New row (Mycroft Precise code):** Apache-2.0, S11. CLEAR. Mycroft communal model licence: UNKNOWN.
- **New row (sherpa-onnx code):** Apache-2.0, S13. CLEAR. Row (sherpa-onnx published KWS models): UNKNOWN (HF 401, S15). Row (GigaSpeech dataset licence): UNKNOWN (form-gated, S16). Row (WenetSpeech dataset licence): UNKNOWN (gated, S17).
- **New row (Pocketsphinx code):** BSD-style CMU, S20. CLEAR as text read. Acoustic model: UNKNOWN.
- **New row (openWakeWord embedding model):** Apache-2.0 per README (vendor claim, S2). UNKNOWN until the TFHub page is read.

## 5. Denials and limits

- HF model repos `kahrendt/microwakeword` and `csukuangfj/sherpa-onnx-kws-*` returned HTTP 401. Not retried, no login. Their licences are UNKNOWN.
- `MycroftAI/precise-models` returned 404.
- `wenet-e2e.github.io/WenetSpeech` was unreachable (TLS error). Not retried.
- The Piper sample generator LICENSE path returned 404 on `master` and `main`. The MIT value is the GitHub API spdx field.
- The GigaSpeech paper PDF was reachable but not parsed (binary). Dataset licence not read.
- Windows support was read from README text only. No Windows install was tested.
- No weights were downloaded. No code archive was downloaded.

## 6. Sources

- S1: https://raw.githubusercontent.com/dscripka/openWakeWord/main/LICENSE (read 2026-12-11; Apache License 2.0)
- S2: https://raw.githubusercontent.com/dscripka/openWakeWord/main/README.md (read 2026-12-11; License section, embedding model claim, training data, comparison with Porcupine)
- S3: https://huggingface.co/davidscripka/openwakeword (raw README; read 2026-12-11; `license: cc-by-nc-sa-4.0`)
- S4: https://raw.githubusercontent.com/dscripka/openWakeWord/main/docs/models/alexa.md (read 2026-12-11; training data list)
- S5: https://api.github.com/repos/dscripka/openWakeWord and .../releases/latest (read 2026-12-11; spdx apache-2.0; push 2025-12-30; v0.6.0 published 2024-02-11)
- S6: https://raw.githubusercontent.com/kahrendt/microWakeWord/main/LICENSE and https://api.github.com/repos/kahrendt/microWakeWord (read 2026-12-11; Apache License 2.0; push 2026-07-09; release `stop` 2026-07-08)
- S7: https://raw.githubusercontent.com/kahrendt/microWakeWord/main/README.md (read 2026-12-11; Piper sample generator; negative features on HF)
- S8: https://huggingface.co/datasets/kahrendt/microwakeword/raw/main/README.md (read 2026-12-11; `license: cc-by-nc-4.0`; source datasets)
- S9: https://huggingface.co/kahrendt/microwakeword (HTTP 401, read 2026-12-11)
- S10: https://api.github.com/repos/rhasspy/piper-sample-generator (read 2026-12-11; spdx MIT; push 2026-03-12)
- S11: https://raw.githubusercontent.com/MycroftAI/mycroft-precise/master/LICENSE, README.md; https://api.github.com/repos/MycroftAI/mycroft-precise (read 2026-12-11; Apache-2.0; push 2023-11-25; release v0.3.0 2019-04-12)
- S12: https://raw.githubusercontent.com/MycroftAI/precise-models/master/README.md (HTTP 404); https://api.github.com/repos/MycroftAI/precise-data (read 2026-12-11; no licence read)
- S13: https://raw.githubusercontent.com/k2-fsa/sherpa-onnx/master/LICENSE and README.md; https://api.github.com/repos/k2-fsa/sherpa-onnx and releases/latest (read 2026-12-11; Apache-2.0; push 2026-12-11; v2.0.4 2026-12-09; Windows in platform table)
- S14: https://k2-fsa.github.io/sherpa/onnx/kws/index.html (read 2026-12-11; pre-trained KWS model names)
- S15: https://huggingface.co/csukuangfj/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01 and the wenetspeech variant (HTTP 401, read 2026-12-11)
- S16: https://raw.githubusercontent.com/SpeechColab/GigaSpeech/main/README.md (read 2026-12-11; download form; no dataset licence statement found)
- S17: https://raw.githubusercontent.com/wenet-e2e/WenetSpeech/main/README.md (read 2026-12-11; licence on website, password application); https://wenet-e2e.github.io/WenetSpeech/ (TLS error, 2026-12-11)
- S18: https://raw.githubusercontent.com/Picovoice/porcupine/master/LICENSE and README.md; https://api.github.com/repos/Picovoice/porcupine (read 2026-12-11; Apache-2.0; AccessKey from Picovoice Console; Windows x86_64 and arm64; push 2026-12-10; v4.0 2025-12-11)
- S19: https://picovoice.ai/docs/terms-of-use/ (read 2026-12-11; commercial inquiries and Free Trial clauses)
- S20: https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/LICENSE; https://api.github.com/repos/cmusphinx/pocketsphinx (read 2026-12-11; BSD-style CMU text; spdx NOASSERTION; push 2026-10-13; release v5.1.1 2026-06-06)

## Follow-up 2026-12-11 (fyq1409)

Scope: register rows 54-66 (the UNKNOWN rows and row 57, Piper sample generator). Rule as in section 1 (PV21R-Q3). Method: READ ONLY. GET requests only, User-Agent `wake-scan/0.1`, no personal data in headers, URLs or queries. No login, no form, no POST, no weights or archives downloaded. Fetched text was read as data only. Not legal advice.

Limits seen: GitHub REST API returned HTTP 403 "rate limit exceeded" for unauthenticated calls from the shared address on several endpoints, so raw and HTML pages were read instead. Not retried. Full list in section 6 below.

**Verdict change: Pocketsphinx moves from UNCLEAR to PASS on the sources read.** Row 65 (en-us acoustic model) now has a licence text (BSD-style, Alpha Cephei Inc., 2015). With row 64 (CMU code licence, BSD-style), both licences allow commercial use and no account key is needed. Two caveats the owner must accept or reject: (1) no source read names the training corpus of that acoustic model; (2) the holder in the model file (Alpha Cephei Inc.) differs from the holder in the code licence (Carnegie Mellon University). Row 65 is still UNKNOWN in the register, so under PV21R-Q3 condition (a) the status change to CLEAR has to happen first.

### Per-row results

| Row | Item | Result | Source (HTTP) | Read date | PV21R-Q3 verdict change |
|---|---|---|---|---|---|
| 54 | microWakeWord code | Not re-read; already CLEAR (Apache-2.0). | none | 2026-12-11 (scan) | none |
| 55 | microWakeWord published negative features | Not re-read; already CLEAR as label (cc-by-nc-4.0). | none | 2026-12-11 (scan) | none; FAIL for shipping stands |
| 56 | microWakeWord pre-trained models | Still UNKNOWN. HF model page HTTP 401 (scan; not retried). GitHub release `stop` read: assets `stop.json` and `stop.tflite`, release body empty; no licence statement. microWakeWord README has no model licence. | https://api.github.com/repos/kahrendt/microWakeWord/releases/tags/stop (200); https://raw.githubusercontent.com/kahrendt/microWakeWord/main/README.md (200) | 2026-12-11 | none |
| 57 | Piper sample generator (rhasspy/piper-sample-generator) | LICENSE read: "MIT License", "Copyright (c) 2023 Michael Hansen". The file is `LICENSE.md`; `LICENSE` and `COPYING` returned 404. Status CLEAR now rests on the text, not only the registry field. | https://raw.githubusercontent.com/rhasspy/piper-sample-generator/master/LICENSE.md (200) | 2026-12-11 | none |
| 59 | Mycroft Precise communal models | Still UNKNOWN. `MycroftAI/precise-models` repo page 404 (HTML and API). `precise-data` default branch has no LICENSE (tree: CODE_OF_CONDUCT.md, CONTRIBUTING.md, README.md). Its `models` branch lists .pb, .pb.params and .tar.gz files, no licence file; raw LICENSE on master and models returned 404. Model archives not downloaded. | https://github.com/MycroftAI/precise-models (404); https://github.com/MycroftAI/precise-data (200); https://github.com/MycroftAI/precise-data/tree/models (200); raw LICENSE master (404) and models (404) | 2026-12-11 | none |
| 61 | sherpa-onnx KWS models (gigaspeech and wenetspeech, 2024-01-01) | Still UNKNOWN. HF cards HTTP 401 (scan; not retried). GitHub release tag `kws-models` (HTML) is a JavaScript page with no licence text and no readable asset list. The k2-fsa docs page for pre-trained models returned 404. | https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models (200); https://k2-fsa.github.io/sherpa/onnx/kws/pretrained_models.html (404) | 2026-12-11 | none |
| 62 | GigaSpeech (training data of row 61) | Still UNKNOWN. The repo LICENSE is Apache-2.0, but it covers the GigaSpeech repo code, not the corpus; it is not used as the dataset licence. README: data is obtained through a Google Form (form not used); no corpus licence statement found. HF dataset card HTTP 401 (not retried). arXiv 2106.06909 abstract page shows only the arXiv paper licence link, which is not a corpus licence. | https://raw.githubusercontent.com/SpeechColab/GigaSpeech/main/README.md (200); https://raw.githubusercontent.com/SpeechColab/GigaSpeech/main/LICENSE (200, Apache-2.0 code); https://arxiv.org/abs/2106.06909 (200) | 2026-12-11 | none |
| 63 | WenetSpeech (training data of row 61) | Still UNKNOWN. README: "read the license" on the official website, then apply for a password. Official site https://wenet-e2e.github.io/WenetSpeech/ unreachable (TLS error, scan). https://wenet.org.cn/WenetSpeech/ returned a TLS error (certificate expired). Repo LICENSE is Apache-2.0 (code, not corpus). HF dataset card HTTP 401 (not retried). arXiv 2110.03370 abstract (200): no corpus licence. | https://raw.githubusercontent.com/wenet-e2e/WenetSpeech/main/README.md (200); https://raw.githubusercontent.com/wenet-e2e/WenetSpeech/main/LICENSE (200, Apache-2.0 code); https://wenet.org.cn/WenetSpeech/ (TLS, certificate expired); https://arxiv.org/abs/2110.03370 (200) | 2026-12-11 | none |
| 65 | Pocketsphinx acoustic model (en-us) | Licence text found. File `model/en-us/en-us/README`: BSD-style text, "Copyright (c) 2015 Alpha Cephei Inc.", "Redistribution and use in source and binary forms, with or without modification, are permitted", no non-commercial term, no key. It says only "trained with latest sphinxtrain"; training corpus not named. Register status still UNKNOWN. | https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/model/en-us/en-us/README (200); tree https://github.com/cmusphinx/pocketsphinx/tree/master/model/en-us/en-us (200) | 2026-12-11 | UNCLEAR to PASS on the sources read (see verdict change above) |
| 66 | openWakeWord embedding model (Google speech_embedding) | Still UNKNOWN. https://tfhub.dev/google/speech_embedding/1 redirects to the Kaggle model page: a JavaScript shell with no licence text or licence field in the HTML. openWakeWord releases page (HTML) has no embedding licence. | https://tfhub.dev/google/speech_embedding/1 (200 after redirect); https://www.kaggle.com/models/google/speech-embedding (200); https://github.com/dscripka/openWakeWord/releases (200) | 2026-12-11 | none |

### Verdict per detector after this follow-up

- openWakeWord pre-trained models: FAIL (unchanged; models CC BY-NC-SA 4.0).
- openWakeWord own models: UNCLEAR (row 66 still UNKNOWN; TTS voices and negatives not read in this card).
- microWakeWord: UNCLEAR (row 56 still UNKNOWN; negatives row 55 are NC, so no commercial model from them; row 57 now read as MIT).
- Mycroft Precise: UNCLEAR (row 59 still UNKNOWN; no Windows build named).
- sherpa-onnx KWS: UNCLEAR (rows 61, 62, 63 still UNKNOWN).
- Picovoice Porcupine: FAIL (unchanged; AccessKey required, commercial use needs a contract).
- Pocketsphinx: PASS on the sources read (rows 64 and 65). Owner to confirm the two caveats above and to change row 65 status to CLEAR before the rule applies literally.

### Denials and limits

- HF model and dataset pages returned HTTP 401: `kahrendt/microwakeword` (earlier scan), `csukuangfj/sherpa-onnx-kws-*` (earlier scan), `datasets/speechcolab/gigaspeech` and `datasets/wenet-e2e/wenetspeech` (this card). Not retried, no login.
- GitHub REST API HTTP 403 (rate limit, unauthenticated): contents or release-tag endpoints for MycroftAI/precise-data, k2-fsa/sherpa-onnx (kws-models), SpeechColab/GigaSpeech, wenet-e2e/WenetSpeech, cmusphinx/pocketsphinx (model contents), dscripka/openWakeWord (releases, contents). Not retried; HTML and raw pages were used instead.
- HTTP 404: `github.com/MycroftAI/precise-models` (repo page and API); `raw.githubusercontent.com/cmusphinx/cmusphinx-models` (repo not found); `rhasspy/piper-sample-generator` `LICENSE` and `COPYING` (the file is `LICENSE.md`).
- TLS error (certificate expired): `wenet.org.cn/WenetSpeech/`.
- JavaScript-only pages with no licence text in the HTML: Kaggle speech_embedding model page (via TFHub redirect) and the sherpa-onnx `kws-models` release page.
- Not done, by rule: GigaSpeech Google Form and WenetSpeech password application (no form filled); no login; no POST; no model weights, `.tflite`, `.pb`, `.tar.gz` or code archive downloaded.
- The arXiv "view license" links are the paper licence, not the corpus licence; not recorded as dataset licences.

### Sources (all read 2026-12-11, User-Agent `wake-scan/0.1`)

- P1: https://raw.githubusercontent.com/rhasspy/piper-sample-generator/master/LICENSE.md (200; MIT, 2023 Michael Hansen)
- P2: https://raw.githubusercontent.com/rhasspy/piper/master/LICENSE.md (200; MIT, 2022 Michael Hansen; repo flagged archived in https://api.github.com/repos/rhasspy/piper, 200). Read for context; row 25 (Piper TTS) is not changed here.
- P3: https://api.github.com/repos/kahrendt/microWakeWord/releases/tags/stop (200; assets stop.json, stop.tflite; published 2026-07-08; empty body)
- P4: https://raw.githubusercontent.com/kahrendt/microWakeWord/main/README.md (200; no model licence)
- P5: https://github.com/MycroftAI/precise-data (200); https://github.com/MycroftAI/precise-data/tree/models (200); https://raw.githubusercontent.com/MycroftAI/mycroft-precise/master/README.md (200; communal models said to come from datasets at precise.mycroft.ai, which was not read; no licence stated)
- P6: https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models (200; JavaScript page)
- P7: https://raw.githubusercontent.com/SpeechColab/GigaSpeech/main/README.md (200); https://raw.githubusercontent.com/SpeechColab/GigaSpeech/main/LICENSE (200; Apache-2.0, repo code)
- P8: https://arxiv.org/abs/2106.06909 (200; abstract page)
- P9: https://raw.githubusercontent.com/wenet-e2e/WenetSpeech/main/README.md (200); https://raw.githubusercontent.com/wenet-e2e/WenetSpeech/main/LICENSE (200; Apache-2.0, repo code)
- P10: https://arxiv.org/abs/2110.03370 (200; abstract page)
- P11: https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/model/en-us/en-us/README (200; BSD-style, Alpha Cephei Inc., 2015)
- P12: https://github.com/cmusphinx/pocketsphinx/tree/master/model/en-us/en-us (200; directory listing: README, feat.params, mdef, means, noisedict, sendump, transition_matrices, variances, lm files)
- P13: https://tfhub.dev/google/speech_embedding/1 (200 after redirect to Kaggle); https://www.kaggle.com/models/google/speech-embedding (200; JavaScript page)
- P14: https://github.com/dscripka/openWakeWord/releases (200; no embedding licence in the page)
