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
- Pocketsphinx: row 64 PASS on the sources read. Row 65 (acoustic models) is UNKNOWN: owner Q144, 2026-12-11: no download or run (option 2, the owner's decision; the row is not changed to CLEAR).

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

## Pocketsphinx keyphrase spotting (fyq1415, 2026-12-11)

Scope: Q144 (owner question, `D:\Archeus\.collab\runs\owner-questions-r55.md`). What the Pocketsphinx project's own documentation says about keyphrase spotting as a wake-word detector. Phase A1 research. READ ONLY: GET requests only, User-Agent `pocketsphinx-scan/0.1`, no personal data in headers, URLs or queries. No login, no form, no POST, no package, wheel, model or archive downloaded or installed. Fetched text was read as data only. Not legal advice.

Read date for every source below: 2026-12-11. The default branch is `main` (GitHub API); the raw files were read at `master`, which served the same content.

### 1. How keyphrase spotting is configured

Keyphrase search is one of several search modes, and a decoder runs one search at a time (tutorial, S-P4: "keyword: efficiently looks for a keyphrase and ignores other speech. It allows to configure the detection threshold").

Configuration options (Config reference, `config_params`):
- `keyphrase` (str): a single keyphrase to spot.
- `kws` (str): a file with keyphrases to spot, one per line.
- `kws_threshold` (float): threshold for the ratio p(hyp)/p(alternatives); default 1e-30.
- `kws_plp` (float): phone loop probability for keyphrase spotting; default 0.1.
- `kws_delay` (int): delay to wait for the best detection score; default 10.
- `hmm` (acoustic model directory), `dict` (dictionary) and `lm` (language model) are also set in the config. Decoder initialisation fails if more than one of `lm`, `jsgf`, `fsg`, `keyphrase`, `kws`, `allphone` or `lmctl` is set.

Python API (`pocketsphinx` module reference): `Decoder.add_keyphrase(name, keyphrase)` creates, without activating, a search from one phrase; `Decoder.add_kws(name, keyfile)` creates a search from a file of phrases, one per line; `set_keyphrase` and `set_kws` replace them; `get_kws` reads them back; activation is by `activate_search` (`set_search`).

Not found in the sources read: the keyword-list file format per line (for example, a per-phrase threshold syntax), and any per-phrase threshold setting. The repository's `examples/` folder has no keyphrase example (`simple.py`, `live.py`, `segment.py` and the C examples only). The wiki keyphrase page `cmusphinx.github.io/wiki/keyphrase/` returned HTTP 404.

Sources: S-P1 https://github.com/cmusphinx/pocketsphinx/tree/master/examples (read 2026-12-11, HTTP 200); S-P2 https://pocketsphinx.readthedocs.io/en/latest/config_params.html (read 2026-12-11, HTTP 200); S-P3 https://pocketsphinx.readthedocs.io/en/latest/pocketsphinx.html (read 2026-12-11, HTTP 200); S-P4 https://cmusphinx.github.io/wiki/tutorialpocketsphinx/ (read 2026-12-11, HTTP 200).

### 2. Windows support and install

- The project README (`https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/README.md`, HTTP 200, read 2026-12-11) says the C library is built with CMake, "which should give reasonable results across Linux and Windows". The Python module is installed from the source tree with `pip install .` in a virtual environment. The README does not name a Windows wheel.
- The Python API page (S-P3) says: "To install PocketSphinx on most recent versions of Python, you should be able to simply use pip: `pip install pocketsphinx`", and that the package is "batteries-included" with a default model. It adds: "On Unix-like platforms you may need to install PortAudio for live audio input". No Windows-specific statement there.
- The project's `pyproject.toml` (HTTP 200, read 2026-12-11) lists Python 3.9, 3.10, 3.11, 3.12 and 3.13 as classifiers. These are declared classifiers, not the list of wheels on PyPI.
- PyPI page `https://pypi.org/project/pocketsphinx/` (read 2026-12-11) returned an automated browser challenge page (HTTP 200, no package content). The wheel list and the Windows wheel tags were NOT read. Per the brief this is a denial: not retried, no other PyPI route used.
- Release v5.1.1 (GitHub API, 2026-06-06): no binary asset is named in the release record. No Windows binary is shown on GitHub.

Verdict on this item: Windows is stated as a CMake target in the README. A pip wheel for Windows is not confirmed by any source read. Which Python versions have wheels is unknown until the PyPI page can be read.

### 3. Offline operation and accounts

- No source read names an account, login, API key or network service for the library, the models or keyphrase spotting (S-P2, S-P3, S-P4, README).
- The library is a local decoder: the docs describe audio read from files or the microphone and decoding on the host. No outbound call is documented.
- This is absence of a claim in the sources, not a written guarantee. A runtime check (for example, a socket guard in a test) would be needed to confirm no network call. No such check was run.

### 4. Accuracy, false-alarm and latency figures

None. The project publishes no accuracy, false-accept, false-reject, miss-rate, latency or CPU figures for keyphrase spotting in any source read: README, `config_params`, Python API, tutorial, NEWS, release v5.1.1 notes. The README says only that the algorithms "are still useful in many applications due to their compactness and efficiency", without numbers. The README's test section names only `ctest` and `pytest`, which check correctness, not detection quality.

### 5. Latest release, date and maintenance

- Latest release: v5.1.1, published 2026-06-06, titled "5.1.1: Security and robustness fixes" (GitHub API `releases/latest`, read 2026-12-11).
- Repository: not archived, not a fork, default branch `main`, last push 2026-10-13 (GitHub API repo record, read 2026-12-11).
- Last commit on the default branch: 2026-08-30, merge of PR #504 "Document and test the forced-alignment variant-token contract" (GitHub API `commits`, read 2026-12-11). The gap between the last commit (2026-08-30) and the last push (2026-10-13) is not explained by the sources read.
- Maintainer: the README says the project "is maintained" by David Huggins-Daines.
- The project says the Read The Docs pages "must be updated manually" (README), so the online API reference can lag the code.
- Verdict on this item: maintained (commits in August 2026, release in June 2026). Activity is low to moderate; no release after June 2026 is shown.

### 6. Languages and official models

- The default bundled model is US English. The Python docs (S-P3, `config_params`) say the default models are "some kind of US English models of unknown origin + CMUDict". This is the project's own wording, and it conflicts with the en-us model README read in the scan (row 65, BSD-style, "Copyright (c) 2015 Alpha Cephei Inc."). The origin of the bundled model is therefore stated two ways by the project: the model file names Alpha Cephei Inc.; the Python reference says "unknown origin". Owner should weigh this with the caveats already in row 65.
- The Python docs also say the default model "certainly won't work for your native language", and point to training or supplying a model.
- No official Italian model is named in any source read. The model repository `github.com/cmusphinx/cmusphinx-models` returned HTTP 404 on the GitHub API (read 2026-12-11), so no other official language models could be listed from it.

### What this means for Q144

Facts in this section do not change the PV21R-Q3 verdict on their own. Pocketsphinx is documented as a recogniser with a keyphrase-spotting mode that has tunable `kws_threshold`, `kws_plp` and `kws_delay` parameters. It has no published detection figures, and its only bundled model is English, with a conflicting origin statement.

PROPOSED for the owner (not decided, no numbers set here): a later measurement of Pocketsphinx keyphrase spotting as a wake-word detector would have to show, on a fixed test set recorded on the target device:
1. False accepts per hour of ordinary speech, TV and room noise, with the phrase list and `kws_threshold` fixed before the run (the owner sets the target; the rate is measured as a count over a stated number of hours).
2. Misses: the share of recorded positives of the phrase that are not spotted, across the speakers and distances the owner names.
3. Latency: time from the end of the phrase to the activation event.
4. CPU share on the target machine during an armed-idle hour and during a detection, measured with the same process list and load checks as any other heavy run.
5. The `kws_threshold` sweep used to set the operating point, recorded with the measured false accepts and misses.
6. A no-network check (socket guard) while the detector is armed, to turn the absence of an account or network claim in section 3 into a tested fact.

Open for the owner: whether the bundled model's origin ("unknown origin" in the Python reference) is acceptable under PV21R-Q3, and whether a non-English phrase needs a model the project does not name.

### Sources (read 2026-12-11, User-Agent `pocketsphinx-scan/0.1`)

- README: https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/README.md (HTTP 200)
- Python API reference (keyphrase and kws methods): https://pocketsphinx.readthedocs.io/en/latest/pocketsphinx.html (HTTP 200)
- Configuration parameters (kws_* options, default model note): https://pocketsphinx.readthedocs.io/en/latest/config_params.html (HTTP 200)
- Python quick start: https://pocketsphinx.readthedocs.io/en/latest/ (HTTP 200)
- Tutorial (search modes): https://cmusphinx.github.io/wiki/tutorialpocketsphinx/ (HTTP 200)
- NEWS: https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/NEWS (HTTP 200)
- pyproject.toml (Python classifiers, version 5.1.1): https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/pyproject.toml (HTTP 200)
- Examples folder listing: https://github.com/cmusphinx/pocketsphinx/tree/master/examples (HTTP 200)
- Release v5.1.1 (GitHub API): https://api.github.com/repos/cmusphinx/pocketsphinx/releases/latest (HTTP 200)
- Repository record (GitHub API): https://api.github.com/repos/cmusphinx/pocketsphinx (HTTP 200)
- Last commit (GitHub API): https://api.github.com/repos/cmusphinx/pocketsphinx/commits/main (HTTP 200)
- Acoustic model README (en-us; cited from the scan, row 65): https://raw.githubusercontent.com/cmusphinx/pocketsphinx/master/model/en-us/en-us/README (HTTP 200)

### Denials and limits

- PyPI project page `https://pypi.org/project/pocketsphinx/`: automated browser challenge, no package content. Not retried. Wheel list and Python versions with wheels not read.
- `https://cmusphinx.github.io/wiki/keyphrase/`: HTTP 404.
- `https://github.com/cmusphinx/pocketsphinx/tree/master/doc`: HTTP 404 (no doc folder at that path).
- `https://github.com/cmusphinx/cmusphinx-models` (via API): HTTP 404.
- The GitHub API `git/trees` endpoint returned HTTP 404 for the repository root tree; file contents were read from the raw URLs instead.
- No package, wheel, model or archive was downloaded or installed. No login, form or POST.
