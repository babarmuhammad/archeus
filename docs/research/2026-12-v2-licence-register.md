# V2 licence register

**Owner rule, 2026-12-25 (answers section 4, question 1; wins over any "CLEAR" below).** Archeus ships only parts under permissive licences such as MIT, Apache-2.0, BSD or ISC. Two exceptions: LGPL for the desktop window, which moves from PyQt6 to PySide6; and GPL programs that a person installs themselves and that run as a separate program. Archeus never bundles those, never imports them into its own process, and names their licence where it offers them. "CLEAR" in this register means that the licence is known, not that the rule allows the part. What the rule does to the rows:

- Out: 11 and 12 (Parakeet weights), 16 (TEN VAD, Apache with extra conditions), 22 (openWakeWord pre-trained models, non-commercial), 33 and 34 (XTTS-v2), 35 and 36 (PyQt6), 40 (pynput: LGPL, and not the window), 45 (reference only, no code taken).
- In by the exception: 37 and 38 (Qt libraries and PySide6, under their LGPL-3.0 option).
- Only as a separate program the person installs: 25 (Piper) and 28 (espeakng-loader). Piper voices (26) one by one, each under its own licence; research-only and non-commercial voices stay out.
- In: 2 (Whisper weights: MIT or Apache-2.0, both permissive, so the open disagreement no longer holds anything up), 13 (Silero), 14, 15, 17, 29, 30, 41 and the other MIT, Apache-2.0, BSD and ISC rows.
- Needs work before use: 29 and 30 (Kokoro) are permissive, but the runner pulls row 28 and phonemizer (GPL-3.0). They run as a separate program that the person installs, or stay out until text can be turned into sounds without either.
- Not decided by the rule: components of Windows itself (20, 24), test recordings that are not shipped (48, 49, DEMAND), packaging tools that leave no code under their own licence in the result (42, 43).

Updated 2026-12-11 (fyq1434 re-attempt): row 52 (winrt-Windows.Media.SpeechSynthesis 3.2.1) stays CLEAR; PyPI `license_expression` "MIT" (https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/3.2.1/json) and LICENSE on main re-read (PRIM:81, PRIM:82). Rows 20, 24, 26b, 26d, 61, 62 and 63 stay UNKNOWN; no speech licence page reachable (PRIM:85 to PRIM:87), Piper amy and riccardo MODEL_CARDs re-read (PRIM:83, PRIM:84), caito.de does not resolve (PRIM:88), sherpa-onnx and corpus HF pages return 401 or gated (PRIM:89 to PRIM:91), other URLs 404 (PRIM:92, PRIM:93). Source: docs/research/2026-12-v2-licence-register-r3.md.

Updated 2026-12-11 (fyq1407 scan): row 21 (openWakeWord code) gains the release v0.6.0, published 2024-02-11 (GitHub API, https://api.github.com/repos/dscripka/openWakeWord/releases/latest; read 2026-12-11). Status CLEAR unchanged; under PV21R-Q3 the code alone passes condition (a) only. Source: docs/research/2026-12-v2-wake-word-detector-licence-scan.md, S1 and S5.

Updated 2026-12-11 (fyq1407 scan): row 22 (openWakeWord pre-trained models) status CLEAR is the licence label (CC BY-NC-SA 4.0; README "License" section, https://raw.githubusercontent.com/dscripka/openWakeWord/main/README.md, and HF card https://huggingface.co/davidscripka/openwakeword with `license: cc-by-nc-sa-4.0`; read 2026-12-11). The PV-21 verdict under PV21R-Q3 is FAIL: the models are non-commercial (condition b). Both are kept. Scan S2 and S3.

Updated 2026-12-11 (fyq1407 scan): row 23 (Porcupine SDK) status CLEAR is the licence label (Apache-2.0; https://raw.githubusercontent.com/Picovoice/porcupine/master/LICENSE, read 2026-12-11). The PV-21 verdict under PV21R-Q3 is FAIL: the README requires an AccessKey from Picovoice Console (condition c), and the Picovoice terms say commercial use needs a commercial agreement via the sales form (https://picovoice.ai/docs/terms-of-use/, read 2026-12-11; condition b). Both are kept. Scan S18 and S19.

Note 2026-12-07 (card fyq1123): no status changed; §5 counts unchanged (CLEAR 37, UNKNOWN 6: 19, 20, 24, 39, 45, 46). Each UNKNOWN row got one more try from a public source. Row 39: PyQt6-WebEngine-Qt6 6.140.0 win_amd64 wheel read; dist-info LICENSE is the LGPL v3 text, METADATA "License: LGPL v3"; no Chromium notice file among its 111 entries (the .pak resources hold copyright strings, not a notice file), so Chromium notices stay UNKNOWN. Row 45: debpalash/VoiceStudio (the repo T1082:188 names) LICENSE on main returns 404; no URL in the register. Row 46: OpenWhispr electron-builder.json at main ships extraResources binaries (whisper-cpp, sherpa-onnx, llama, yt-dlp, qdrant) and asarUnpack ffmpeg-static; npm registry field for ffmpeg-static 5.3.0 is GPL-3.0-or-later. Only rows 4 and 7 of that set are in the register; the bundled set stays UNKNOWN. Row 19: GitHub repository search for "blazing endpointing" (second query, 0 hits); no URL. Rows 20 and 24: aka.ms/windowsterms redirects to a Microsoft Forms survey page (no licence text); learn.microsoft.com SAPI overview URL returns 404. Owner items: URLs for rows 19 and 45 (primary-sources Q17); governing Microsoft document for rows 20 and 24 (Q16); GPL ffmpeg shipped with the OpenWhispr binaries is a candidate for §4 item 2.

Note 2026-12-07 (card fyq1120): row 34 (XTTS-v2 weights) changed UNKNOWN to CLEAR. Owner card names the Coqui Public Model License (HF `coqui/XTTS-v2`, coqui-tts 0.28.0 docs); the CPML 1.0.0 text was read at tts-hub.github.io/cpml (coqui.ai/cpml unreachable, TLS). Old status: "UNKNOWN (no change; PRIM:35)", "full text not readable". CLEAR means the licence is identified; the text is non-commercial only, owner decision Q10. Rows 24, 25, 28, 29 unchanged. Details: docs/research/2026-12-v2-a0b-py310-wheels-and-licences.md section "Closed 2026-12-07 (fyq1120)". Note 2026-12-07 (card fyq1064, evidence fyq1063): rows 1 to 4 gain the licence reads and card pins of docs/research/2026-12-v2-a0a-licence-evidence.md (key LIC, section 0); row 2 stays CONFLICT, now also covering the openai/whisper-small and -base cards (apache-2.0), with a pointer to owner Q42; rows 1, 3 and 4 stay CLEAR; new rows 48 to 50 (LibriSpeech, FLEURS, DEMAND) in section 1.6, CLEAR on their registry or page field; section 5 counts updated. Note 2026-12-07 (card fyq1033): row 13 (Silero) LICENSE read at release tag v6.0 on 2026-12-07: "MIT License", Copyright (c) 2020-present Silero Team. Status CLEAR unchanged; no other row changed. Note 2026-12-06 (card fyq822): row 26 read per voice for the six Piper voices A0b would use (§1.5; PRIM §9.7). Row 26 stays CONFLICT (4 CONFLICT, 2 UNKNOWN, 0 CLEAR); no CLEAR voice, so §5 counts unchanged. Note 2026-12-06 (card fyq814): row 38 (PySide6) changed CLEAR to CONFLICT, narrowed: PyPI registry expression names GPL-2.0-only, the Qt docs name LGPLv3/GPLv3 and the commercial licence only (PRIM §9.6). §5 counts now 33 CLEAR and 7 CONFLICT. Note 2026-12-06 (card fyq792): status and source updated for rows 2, 3, 6, 8, 10, 13, 18, 27, 40-44, 47 (settled by PRIM and A0a r2); rows 11, 16, 17, 19, 20, 24, 25, 28, 34, 38, 39, 45, 46 re-cited, status kept; rows 26 and 35 unchanged. Note 2026-12-06 (card fyq799): owner texts read for rows 2 and 11 (PRIM §9.5). Row 2 stays CONFLICT, narrowed: OpenAI's README says MIT for code and weights, but the large-v3 card says apache-2.0 for the same weights (C12). Row 11 stays CONFLICT: the NVIDIA Open Model License page names no model. No status change, so §5 counts unchanged. Note 2026-12-06 (card fyq793): owner licence texts read for rows 11, 26 and 35 (PRIM §9); all three stay CONFLICT under §0, with narrowed quotes (row 35: owner text names GPL v3 or commercial and no LGPL; the T1082:105 repo note still disagrees). §2, §3, §4 and §6 stale sentences marked as superseded. Old status shown as "was X". PRIM = primary-sources file.

Date: 2026-12-03. Base: commit b56a2756 (branch pv20-int36 base).

Not legal advice. This register records what the repo documents say. It does not decide which licence applies.

No new research was done. Every fact below comes from the documents named in §0. Where a source is a search summary, a repo note or a registry field, the status says so.

## 0. Sources and keys

Short keys used in the tables and quotes. Each points to a repo-relative file.

| Key | File |
|---|---|
| PARA | docs/research/2026-12-parakeet-licence-check.md |
| A0a | docs/research/2026-12-v2-a0a-survey.md |
| A0b | docs/research/2026-12-v2-a0b-tts-survey.md |
| A0c | docs/research/2026-12-v2-a0c-survey.md |
| T1082 | docs/research/T-1082-voice-shell-licences.md (dated 2026-11-09, line 3) |
| V2 | docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md |
| ADR-0003 | docs/architecture/decisions/ADR-0003.md |
| ADR-0050 | docs/architecture/decisions/ADR-0050.md |
| ADR-0053 | docs/architecture/decisions/ADR-0053.md |
| PRIM | docs/research/2026-12-v2-licence-register-primary-sources.md |
| LIC | docs/research/2026-12-v2-a0a-licence-evidence.md (card fyq1063, 2026-12-07; fetch log section 1, verdicts section 2) |

Rows resolved or re-statused by `docs/research/2026-12-v2-licence-register-primary-sources.md` (key PRIM) and by the survey revision r2 (key A0a) are updated in section 1 as of 2026-12-06; the 2026-12-03 status is kept as "was X". Section 7 keeps the 2026-12-03 record.

Status key:

- **CLEAR**: the owner's own licence statement is recorded in a source (licence file, README, model card, or registry field) and no source disagrees. Where the basis is only a registry or model-card field, the quote says so.
- **CONFLICT**: two statements in the sources disagree. Both are quoted in §2.
- **UNKNOWN**: no primary statement in any source. This includes repo notes that say "not checked" or cite a research-report fact (T1082 says its F-facts are "not verified here"), search summaries, and fields that are empty.

Phase and PV references use V2 names: A0a, A0b, A0c, A1, A2, A3a, PV-1, PV-2, PV-16, PV-18, PV-21. V2 gate for every shipped model: "licence attribution and NOTICE files for every shipped model" (V2:111).

## 1. Component table

Counts are in §5. "Blocks" names the phase or PV row that the sources tie to the component. Components not named in the V2 document are marked so.

### 1.1 Speech input: STT and VAD

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 1 | faster-whisper 1.2.1 | STT candidate | MIT | not stated (see row 2) | CLEAR | "MIT (PyPI)" (registry field). 2026-12-07 (fyq1063, fyq1064): LICENSE read at tag v1.2.1: "MIT License", "Copyright (c) 2023 SYSTRAN", full MIT text (LIC section 2 E; fetch 19; same text on master, fetch 20). Status stays CLEAR. | PV-1 candidate (V2:255) | A0a:12; LIC section 2 E |
| 2 | Whisper model weights (faster-whisper and whisper.cpp) | model for rows 1 and 4 | not applicable | MIT (openai/whisper README, owner, PRIM §9.5 #52) vs apache-2.0 (openai/whisper-large-v3 card, owner-org HF repo, PRIM:24 #16, re-read PRIM §9.5 #53); MIT on the converted copies (Systran PRIM:24 #17; ggml card PRIM §9.5 #54) | CONFLICT (was CONFLICT; narrowed 2026-12-06 card fyq799, PRIM §9.5: the owner README states MIT for code and weights, but the large-v3 card still says apache-2.0 for the same weights, so §0 keeps CONFLICT; was UNKNOWN before PRIM:24) | "Whisper's code and model weights are released under the MIT License" (PRIM §9.5 #52) vs "license: apache-2.0" (PRIM §9.5 #53, large-v3 card YAML). Converted copies: "license: mit" (PRIM:24 #17; PRIM §9.5 #54). See §2, C12. Owner Q13 (PRIM:179). | PV-1 gate (V2:480); per-model NOTICE gate (V2:111) | A0a:13; A0a:24; PRIM:24, PRIM:77-80; PRIM §9.5. 2026-12-07 (fyq1063, fyq1064): openai/whisper-small 973afd24 also says `license: apache-2.0` (LIC section 2 D1; fetch 9, 34) and openai/whisper-base e37978b9 likewise (LIC section 2 D2; fetch 11, 35). The Systran small 536b0662 and base ebe41f70 cards say `license: mit` and name those two as their conversion source (LIC section 2 A, B; fetch 1, 2, 32, 33). The ggerganov ggml card 5359861c says `license: mit` (LIC section 2 C; fetch 7, 31). No LICENSE file exists at any of the six pins (404: fetch 5, 6, 8, 10, 12, 14). No copyright holder is named on the five cards above (UNKNOWN, LIC section 2). The OpenAI LICENSE at tag v20250625 says "MIT License", "Copyright (c) 2022 OpenAI", and its README says "Whisper's code and model weights are released under the MIT License" (LIC section 2 D4; fetch 15, 16). So the conflict now covers the sizes A0a converts, not only large-v3. Status stays CONFLICT. Pointer: owner Q42 (.collab/runs/owner-questions-r55.md). Recommendation there, not a ruling: accept the MIT reading for the local A0a run only, keep the OpenAI copyright and MIT notice with the run notes; shipping stays CONFLICT until a separate ruling (LIC section 3). | A0a:13; A0a:24; PRIM:24, PRIM:77-80; PRIM §9.5; LIC section 2 A-D, section 3 |
| 3 | CTranslate2 4.9.1 | native dependency of row 1 | MIT (PyPI, PRIM:25 #1; LICENSE tag v4.9.1, PRIM:25 #6) | not applicable | CLEAR (was UNKNOWN; PRIM:25) | "MIT" (PyPI, PRIM:25 #1); first line of LICENSE at v4.9.1 is "MIT License" (PRIM:25 #6). The Windows wheel check is not a licence question. 2026-12-07 (fyq1063, fyq1064): LICENSE read at tag v4.9.2, the version the A0a file pins: "MIT License", "Copyright (c) 2018-     SYSTRAN." (spacing as in the file), full MIT text (LIC section 2 F; fetch 21; v4.9.1 at fetch 22 is also MIT). Status stays CLEAR. Version pointer: owner Q41 (.collab/runs/owner-questions-r55.md), recommendation 4.9.2, same licence; this row still names 4.9.1 until the owner rules. | PV-1 install check (V2:255) | A0a:11; PRIM:25; LIC section 2 F |
| 4 | whisper.cpp | STT candidate, sidecar shape | MIT | not applicable | CLEAR | "MIT (GitHub page)" (A0a); "MIT (F6)" (T1082, repo note). 2026-12-07 (fyq1063, fyq1064): basis changed to the LICENSE at tag v1.9.6: "MIT License", "Copyright (c) 2023-2026 The ggml authors", full MIT text (LIC section 2 G; fetch 23; identical on master, fetch 25). The repo now lives at ggml-org; the old ggerganov path redirects (fetch 25). Status stays CLEAR. The model weights it runs on are row 2. | PV-1 candidate (V2:254); sidecar (T1082:172) | A0a:20; T1082:172; LIC section 2 G |
| 5 | pywhispercpp 1.5.1 | binding for row 4 | MIT | not applicable | CLEAR | "MIT" (PyPI metadata); T1082 says "not stated in the reports" (see §4 coverage) | PV-1 candidate | A0a:23; T1082:173 |
| 6 | Vosk 0.3.45 | STT baseline, marked stale in A0a | Apache 2.0 (COPYING, branch master, PRIM:26 #15) | not stated | CLEAR (was UNKNOWN; PRIM:26) | "Apache License, Version 2.0" (COPYING, PRIM:26 #15); PyPI info.license empty, classifier Apache (PRIM:26 #2). Branch master, not pinned. | not named in V2 §3.1 | A0a:33; PRIM:26 |
| 7 | sherpa-onnx 2.0.3 | runtime for Parakeet and other models | Apache | not applicable | CLEAR | "Apache licensed, as found in LICENSE" (PyPI); "Apache-2.0 (F8)" (T1082) | PV-1 candidate (V2:256); PV-2 | A0a:42; T1082:177 |
| 8 | onnx-asr 0.12.0 | driver for Parakeet | MIT (LICENSE tag v0.12.0, PRIM:27 #8) | not applicable | CLEAR (was UNKNOWN; PRIM:27) | "MIT License", copyright line present (PRIM:27 #8); PyPI license_expression "MIT" (PRIM:27 #3). | PV-1 candidate (V2:256) | T1082:176; PRIM:27 |
| 9 | onnxruntime (Python) | runtime under rows 7, 8 and 30 | MIT | not applicable | CLEAR | "MIT" (PyPI, 1.32.0); T1082 says ONNX runtime licence "not covered by the reports" | PV-1 runtime | A0a:125; T1082:176 |
| 10 | onnxruntime-web | runtime for Silero WASM in the SPA | MIT (npm field, PRIM:28 #19) | not applicable | CLEAR (was UNKNOWN; PRIM:28) | npm "license":"MIT" for 1.22.0 (PRIM:28 #19) and 1.31.1 (PRIM:28 #18). Microsoft repo LICENSE not fetched (PRIM:28). | XR-4 option B (V2:373); PV-16 (V2:495) | A0c:71; PRIM:28 |
| 11 | Parakeet TDT 0.6B v3 weights | STT model candidate | see status | see status | CONFLICT (was CONFLICT; narrowed 2026-12-06: owner model card and CC-BY-4.0 text agree; NVIDIA build page still disagrees; card fyq799 (PRIM §9.5): the NVIDIA Open Model License page names no model, so no source states which licence applies; A0a:56, A0a:132) | Owner model card: `license: cc-by-4.0` and "GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0] license" (PRIM §9 #41). Owner-linked CC-BY-4.0 text read: "Attribution 4.0 International" (PRIM §9 #42). NVIDIA build page: "Use of this Parakeet-tdt-0.6b-v3 is governed by the NVIDIA open model licence agreement" (PARA:38) and "Use of this model is governed by the NVIDIA API Trial Terms of Service" (PARA:41). NVIDIA Open Model License text read, not named by the card (PRIM §9 #43). Full text in §2, C1 | PV-1 acceptance gate; PV-2 engine choice; NOTICE text; bundling (V2:78) | PARA:29, PARA:38, PARA:41, PARA:44; V2:78; A0a:56, A0a:132 |
| 12 | Parakeet EOU 120M | reference only (V2:78; A0a:61) | NVIDIA Open Model License (HF metadata) | not stated | CLEAR | "nvidia-open-model-license" (HF metadata, A0a:64); PARA:115 says the page version is not confirmed for this model | none: reference only; "no Windows path" (V2:78) | A0a:64; V2:78 |
| 13 | Silero VAD model and silero-vad package | VAD candidate | MIT (LICENSE "MIT License", A0a:87) | MIT (same LICENSE, "silero_vad.onnx") | CLEAR (was CONFLICT; A0a:87, A0a:134) | MIT: repo LICENSE "MIT License" and PyPI 6.1.0 classifier (A0a:87). The "CC BY-NC 4.0" text was README badge alt text, not a licence statement (A0a:87). Gap 5 closed (A0a:134). Release-tag LICENSE read 2026-12-07 (card fyq1033): tag v6.0 (the release named in A0a:88 and survey S37), raw LICENSE at that tag reads "MIT License" (full MIT text). Not read: the tag of the PyPI 6.3 build (uploaded 2026-11-23); PV1-Q11 stays open for that tag (gate plan PV1-Q11). | PV-1 candidate (V2:249); PV-21 "licence-clean model" (V2:500); V2:78 names it an open item | A0a:85, A0a:87, A0a:134; A0c:65; V2:249 |
| 14 | ricky0123/vad (browser VAD package) | SPA VAD candidate | ISC | not applicable | CLEAR | "ISC License" (LICENSE first line) | XR-4 option B (V2:373); PV-16 (V2:495) | A0c:64 |
| 15 | webrtcvad 2.0.10 | VAD baseline (Jarvis) | MIT | not applicable | CLEAR | "MIT" (PyPI) | PV-1 candidate (V2:252) | A0a:106 |
| 16 | TEN VAD | VAD candidate, not in V2 §3.1 list | Apache 2.0 with additional conditions (LICENSE main, PRIM:29 #39); Gitee mirror claim not re-fetched | not stated | CONFLICT (no change; PRIM:29) | "licensed pursuant to the Apache License v2.0 ... with the following additional conditions" (LICENSE main, PRIM:29 #39) vs "Gitee mirror says Apache-2.0 only" (A0a:95, register claim, not re-fetched). A0a:97 calls the Gitee label wrong; that is survey reasoning, not a primary read, so the row stays CONFLICT. | not named in V2 §3.1 (V2:249-257); A0a gap 6 | A0a:95; A0a:97, A0a:135; PRIM:29 |
| 17 | Moonshine small streaming (English) | STT candidate, not in V2 §3.1 list | MIT (HF metadata) | not stated | CLEAR | MIT in HF metadata (A0a:74); LICENSE main says the streaming models are MIT (PRIM:30 #24). | none named in V2 | A0a:72; A0a:74; PRIM:30 |
| 18 | Moonshine non-English models | not named in V2 | MIT (default); Moonshine Community License for the legacy non-English non-streaming models (PRIM:30 #24) | not applicable | CLEAR (was UNKNOWN; PRIM:30) | LICENSE main (PRIM:30 #24): "released under the MIT License by default"; legacy non-streaming non-English models "remain under the Moonshine Community License, a non-commercial license" (languages per A0a:75: Arabic, Japanese, Korean, Mandarin, Spanish, Ukrainian, Vietnamese). Revenue term: free for organisations under US$1,000,000 annual revenue. Not MIT. Register name "Moonshine AI Community License" differs from the file name. CLEAR here means recorded, not permissive. | none named in V2 | A0a:73; A0a:75; T1082:178; PRIM:30 |
| 19 | Blazing endpointing parameters | endpointing ideas (V2:74) | MIT, from V2 only | not applicable | UNKNOWN (no change; PRIM:31) | V2:74 says "ideas only (MIT; macOS-only code)"; A0a:149 says "Blazing not researched here" | PV-1 parameters (V2:74) | V2:74; A0a:149; PRIM:31 |
| 20 | Windows built-in speech recognition | STT baseline, conditional | OS component (not checked) | not applicable | UNKNOWN (no change; PRIM:32) | "[I: not researched; include only if available on the test machines]" (A0a:142). PRIM:32: Microsoft terms page has no speech content. | PV-1 baseline (V2:257) | V2:257; A0a:142; PRIM:32 |
| 21 | openWakeWord code | wake-word candidate (PV-21) | Apache 2.0 | not applicable | CLEAR | "Apache 2.0" (GitHub, vendor claim) | PV-21 (V2:500); out of scope XR-10 | A0a:113 |
| 22 | openWakeWord pre-trained models | wake-word candidate (PV-21) | not applicable | CC BY-NC-SA 4.0 | CLEAR | "CC BY-NC-SA 4.0 (non-commercial)" | PV-21 "licence-clean model" (V2:500) | A0a:114-115 |
| 23 | Porcupine SDK | wake-word candidate (PV-21) | Apache-2.0 | not applicable | CLEAR | "Apache-2.0" (SDK); "AccessKey from Picovoice Console required" | PV-21 (V2:500, V2:78) | A0a:120-121 |

### 1.2 Speech output: TTS

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 24 | Windows speech synthesis (OneCore SpeechSynthesizer, SAPI voices) | TTS candidate, default voice route | OS component | natural voices: "no official licence text found"; Cosimo and Elsa are the Italian voices | UNKNOWN (no change; PRIM:33) | A0b:14 "no official licence text found" vs T1082:179 "default Windows voices: free, offline". PRIM:33: Microsoft terms page has 0 matches for speech, voice, synthes. | A2 engine shortlist (V2:312); PV-18 (V2:497); F14 default (T1082:179) | A0b:14; T1082:179; PRIM:33 |
| 25 | Piper (piper-tts 1.8.0, OHF-Voice fork) | TTS candidate; sidecar only under T1082 §4(c) | GPL-3.0-or-later (successor PyPI, PRIM:46 #5; COPYING, PRIM:46 #9) vs MIT (archived repo) | see row 26 | CONFLICT (no change; PRIM:46) | "GPL-3.0-or-later" (PRIM:46 #5) and GPL v3 text (PRIM:46 #9) vs "MIT license" (archived rhasspy/piper sidebar, A0b:31, not re-fetched). Both named; not decided. | A2 shortlist (V2:312) via PV-18; T1082 §4(c) (T1082:228-237) | A0b:31; T1082:180; PRIM:46 |
| 26 | Piper voice models (rhasspy/piper-voices) | voices for row 25 | not applicable | HF tag `license: mit` vs "separate files with their own licences" | CONFLICT (was CONFLICT; narrowed 2026-12-06; per voice §1.5, card fyq822: 4 CONFLICT, 2 UNKNOWN, 0 CLEAR; rule: row = worst per-voice status, CONFLICT > UNKNOWN > CLEAR) | Owner repo card: `license: mit` (PRIM §9 #44). Lessac voice card names a separate dataset licence, a "RESEARCH LICENCE AGREEMENT" (PRIM §9 #45, PRIM §9 #46). Voice-file licence not stated by any source read. Earlier 2026-12-03 record: HF tag `license: mit` vs "separate files with their own licences" (T1082:181). See §2, C6 | A2 shortlist (V2:312); T1082 §4(c) | A0b:33; T1082:181; PRIM §9 #44-#46 |
| 27 | espeak-ng | phonemizer embedded in Piper; behind rows 29 and 30 | GPL-3.0 (COPYING, branch master, PRIM:34 #10) | not applicable | CLEAR (was UNKNOWN; PRIM:34) | GNU GENERAL PUBLIC LICENSE Version 3 (COPYING, PRIM:34 #10). Source headers not checked. | T1082 §4(c) (T1082:231-232) | T1082:182; A0b:32; PRIM:34 |
| 28 | espeakng-loader | loader pulled by kokoro-onnx (row 29) | GPL (T1082 repo note, tagged [I]) vs PyPI null | not applicable | CONFLICT (no change; PRIM:47) | GPL (T1082:185, tagged [I]) vs MIT (LICENSE of thewh1teagle/espeakng-loader, main, PRIM:47 #14). PyPI info.license null (PRIM:47 #4). Link from the PyPI package to that repo not verified (PRIM Q14). | T1082 §4(c) (T1082:233); blocks kokoro-onnx in process (T1082:185) | T1082:185; A0b:51; PRIM:47 |
| 29 | kokoro-onnx 0.6.1 | runner for Kokoro, in-process Python | MIT ("kokoro-onnx: MIT", README) | not applicable | CLEAR | "kokoro-onnx: MIT" (README); T1082:184 says "not stated in the reports" | A2 shortlist (V2:312); T1082 §4(c) (pulls row 28) | A0b:48; T1082:184 |
| 30 | Kokoro-82M weights | TTS model candidate, downloaded | not applicable | Apache-2.0 | CLEAR | HF metadata "License: apache-2.0"; "Apache-2.0 (F13)" (T1082:183) | A2 shortlist (V2:312); attribution (T1082:270) | A0b:46; T1082:183 |
| 31 | MeloTTS code | reference only (V2:299) | MIT | not applicable | CLEAR | "free for both commercial and non-commercial use" (README) | none (reference) | A0b:65 |
| 32 | MeloTTS-English weights | reference only | not applicable | MIT (HF tag; no separate weights text) | CLEAR | "License: mit" (HF header) | none (reference) | A0b:66 |
| 33 | XTTS-v2 code (coqui-tts 0.28.0) | TTS candidate named in the brief, not in V2 | MPL-2.0 | not applicable | CLEAR | "MPL-2.0 license" (GitHub sidebar); "MPL-2.0" (PyPI) | A2 shortlist (V2:312) if used | A0b:79 |
| 34 | XTTS-v2 weights | TTS model candidate | not applicable | Coqui Public Model License (CPML); full text read 2026-12-07 at tts-hub.github.io/cpml (non-commercial only) | CLEAR (changed 2026-12-07, card fyq1120; was UNKNOWN, "no change; PRIM:35") | "licensed under Coqui Public Model License" (HF card). PRIM:35: card license "other", license_name coqui-public-model-license (#26); coqui.ai/cpml 404 (#31); cpml.txt TLS revocation error, not retried (#27). | A2 shortlist (V2:312) if used | A0b:80-81; PRIM:35 |

### 1.3 Qt shell and Qt libraries

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 35 | PyQt6 bindings (current gui extra) | desktop shell binding; tray and hotkey (A3a) | GPL-3.0-only (registry); commercial licence offered | not applicable | CLEAR (was CONFLICT; settled 2026-12-06 by the owner text, PRIM §9 #50) | Owner (Riverbank): "PyQt is dual licensed on all supported platforms under the GNU GPL v3 and the Riverbank Commercial License. Unlike Qt, PyQt is not available under the LGPL." (PRIM §9 #50). Riverbank FAQ and PyPI field "GPL-3.0-only" agree (PRIM §9 #48, PRIM §9 #49). Only the T1082 repo note disagrees: "the easy LGPL case (F23)" (T1082:105, about PyQt6 installed by the user with pip, so the same binding); T1082:149 "GPLv3 or commercial [?]" agrees with the owner. T1082:105 is a repo note, not an owner statement (§0), and is corrected there. See §2, C8 | PV-16 (V2:495); A1 option B (V2:134); A3a prerequisite (V2:179); owner item 97 (T1082:313) | A0c:38; T1082:105; T1082:149; PRIM §9 #48-#50 |
| 36 | PyQt6-WebEngine bindings | shell browser engine binding | GPL-3.0-only (registry) | not applicable | CLEAR | "license_expression GPL-3.0-only" (PyPI) | PV-16 (V2:495) | A0c:40; T1082:150 (not covered there) |
| 37 | Qt libraries (PyQt6-Qt6 wheel) | runtime under rows 35 and 36 | LGPL v3 (registry) | not applicable | CLEAR | "info.license LGPL v3" (PyPI) | PV-16; packaging (T1082:266) | A0c:41 |
| 38 | PySide6 (Qt for Python) | alternative binding (owner item 97) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (registry) | not applicable | CONFLICT (was CLEAR; narrowed 2026-12-06, card fyq814, PRIM §9.6: the registry expression names GPL-2.0-only, the Qt docs name LGPLv3/GPLv3 and the commercial licence only) | PyPI JSON, PySide6 6.12.1: `"license": null`, `"license_expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"`, no License classifier (PRIM §9.6 #57). doc.qt.io/qtforpython-6/: "This project is available under the LGPLv3/GPLv3 and the Qt commercial license." (#59). doc.qt.io licences page: "Qt for Python contains some code that is not provided under the GNU Lesser General Public License (LGPL) or the Qt Commercial License, but rather under specific licenses from the original authors." (#58). No PySide6 licence file read. Both sources name LGPL-3.0 (registry expression; Qt docs LGPLv3), so LGPL-3.0 is not the disagreement; the disagreement is the GPL-2.0-only option. Status kept CONFLICT under the register's own rule (line 33: "two statements in the sources disagree"). | owner item 97 (T1082:313); not tested | A0c:42-43; T1082:262; PRIM:45; PRIM §9.6 |
| 39 | Qt WebEngine and Chromium notices | notices if the shell is bundled | LGPL v3 (PyPI wheel field, PRIM:36 #28) | not applicable | UNKNOWN (no change; partial, PRIM:36) | Wheel field "LGPL v3" read (PRIM:36 #28); Chromium notices inside the wheel not read. | blocks shipping until read from an installed wheel (T1082:150) | T1082:150, T1082:272; PRIM:36 |

### 1.4 Other tools and reference repos

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 40 | pynput 1.8.2 | push-to-talk key listener (T1082 Table B) | LGPLv3 (PyPI field, PRIM:37 #32) | not applicable | CLEAR (was UNKNOWN; PRIM:37) | "LGPLv3" (PyPI, PRIM:37 #32); classifier LGPL v3. Repo COPYING not read. | A3a hotkey; not named in V2 | T1082:168; PRIM:37 |
| 41 | keyboard library | alternative hotkey library | MIT (PyPI field, PRIM:38 #33) | not applicable | CLEAR (was UNKNOWN; PRIM:38) | "MIT" (PyPI, PRIM:38 #33); classifier MIT. | not named in V2 | T1082:169; PRIM:38 |
| 42 | PyInstaller | packaging, frozen build | GPL-2.0-or-later WITH Bootloader-exception (COPYING.txt, branch develop, PRIM:39 #34) | not applicable | CLEAR (was UNKNOWN; PRIM:39) | SPDX "GPL-2.0-or-later WITH Bootloader-exception"; "unlimited permission to link or embed compiled bootloader" (PRIM:39 #34). Branch develop, not a tag. | frozen single-file build (T1082:266-268, :319-320) | T1082:190; PRIM:39 |
| 43 | Nuitka | packaging | AGPL-3.0 (LICENSE.txt, main, PRIM:40 #35) | not applicable | CLEAR (was UNKNOWN; PRIM:40) | GNU AFFERO GENERAL PUBLIC LICENSE Version 3 (PRIM:40 #35). Main-branch file only. | packaging choice (T1082:191) | T1082:191; PRIM:40 |
| 44 | Briefcase | packaging, build tool | BSD-style text; file names no licence (PRIM:41 #36) | not applicable | CLEAR (was UNKNOWN; PRIM:41) | copyright line present; BSD redistribution text with "Neither the name" clause (PRIM:41 #36). Label BSD-3-Clause (T1082:189) is consistent. | packaging (T1082:189) | T1082:189; PRIM:41 |
| 45 | VoiceStudio | reference only | AGPL-3.0-only (repo note, F17) | not applicable | UNKNOWN (no change; PRIM:42) | Not searched: no URL in the register (PRIM:42). | rule: no embed or link (T1082:188) | T1082:188; PRIM:42 |
| 46 | OpenWhispr | reference only | MIT (LICENSE, main, PRIM:43 #37) | bundled third-party binaries not checked | UNKNOWN (no change; repo code CLEAR, bundled binaries open; PRIM:43) | Repo LICENSE "MIT License", Copyright (c) 2024 OpenWhispr Team (PRIM:43 #37). Bundled third-party binaries not read (PRIM:43). | reference only (T1082:186) | T1082:186; PRIM:43 |
| 47 | Handy | reference only | MIT (LICENSE, main, PRIM:44 #38) | not applicable | CLEAR (was UNKNOWN; PRIM:44) | "MIT License" with copyright line (PRIM:44 #38). | reference only | T1082:187; PRIM:44 |

Count note: 47 rows in §1. The status totals are in §5.

### 1.5 Row 26 per voice (card fyq822, 2026-12-06)

Six voices, the A0b fallback set (A0b notes name no Piper voice; PRIM §9.7). Each voice card read from `rhasspy/piper-voices` (MODEL_CARD); dataset licence read from the holder's page. Verdict by the §0 status key. Use: research bench only for every row below, since none is CLEAR.

| Row | Voice | Voice card (fetch) | Voice licence as stated | Dataset and its licence | Verdict | Use in Archeus | Source |
|---|---|---|---|---|---|---|---|
| 26a | en_US-lessac-medium | PRIM §9.7 #61 | none named; dataset link only | Blizzard 2013 Lessac: "RESEARCH LICENCE AGREEMENT", licence "granted only to the person or organisation named" (#68); full text not read | CONFLICT (repo tag MIT vs research agreement) | research bench only | PRIM §9.7 #44, #61, #68 |
| 26b | en_US-amy-medium | PRIM §9.7 #62 | none named; "See URL" to mimic3-voices | mimic3-voices README names no amy (#69); repo LICENSE CC BY-SA 4.0, repo level (#70); base Hi-Fi TTS CC BY 4.0 (#73) | UNKNOWN | research bench only | PRIM §9.7 #62, #69, #70, #73 |
| 26c | it_IT-paola-medium | PRIM §9.7 #63 | none named; dataset `CC0` | OHF voice-datasets: CC0 (#71); base Hi-Fi TTS CC BY 4.0 (#73) | CONFLICT (repo tag MIT vs CC0; both permissive) | research bench only until the base-model question is read | PRIM §9.7 #63, #71, #73 |
| 26d | it_IT-riccardo-x_low | PRIM §9.7 #64 | none named; "See URL" to M-AILABS | M-AILABS page not reached: host did not resolve (#74) | UNKNOWN | research bench only | PRIM §9.7 #64, #74 |
| 26e | it_IT-serena-high | PRIM §9.7 #65 | none named; dataset `CC-BY-4.0` | committa serena dataset: CC BY 4.0 (#72); Tatoeba part CC BY 2.0 FR (#72); generator Qwen3-TTS licence not read | CONFLICT (repo tag MIT vs CC BY 4.0; both permissive) | research bench only until generator licence read | PRIM §9.7 #65, #72 |
| 26f | it_IT-serena-medium | PRIM §9.7 #66 | none named; dataset `CC-BY-4.0` | same dataset as 26e (#72) | CONFLICT (as 26e) | as 26e | PRIM §9.7 #66, #72 |

Row 26 result: CONFLICT (4 CONFLICT, 2 UNKNOWN, 0 CLEAR). Rule: the row takes the worst per-voice status, CONFLICT > UNKNOWN > CLEAR. Rows 26c, 26e and 26f are CONFLICT by the rule but both sides are permissive; only 26a names a restrictive dataset licence. Denials: none. Not read: M-AILABS (26d), the Blizzard full agreement (26a), the Qwen3-TTS licence (26e, 26f).

### 1.6 Datasets (card fyq1064, 2026-12-07)

Rows added from the A0a licence evidence note (key LIC, fetch log section 1). Only the registry or page field was read for each; the licence text itself is UNKNOWN where stated. Clip use is covered in A0a clip-sources (section 1.x named per row).

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 48 | LibriSpeech (OpenSLR SLR12) | A0a clean English clips (clip-sources section 1.1) | not applicable | CC BY 4.0 | CLEAR (basis: page field) | OpenSLR page field "License: CC BY 4.0" (LIC section 2 H1; fetch 26). Attribution wording UNKNOWN: the LICENSE archive was not read (LIC section 5). Not in the register before 2026-12-07. | none named in V2; A0a local run only | LIC section 2 H1; A0a clip-sources section 1.1 |
| 49 | FLEURS (google/fleurs, main 70bb2e84) | A0a clips, English and Italian (clip-sources section 1.3) | not applicable | cc-by-4.0 | CLEAR (basis: dataset card YAML) | YAML `license: cc-by-4.0` (LIC section 2 H2; fetch 27, 28, 37). Prose says "All datasets are licensed under the Creative Commons license (CC-BY)" with no version (version UNKNOWN from the prose). No LICENSE file at the pin (fetch 29). | none named in V2; A0a local run only | LIC section 2 H2; A0a clip-sources section 1.3 |
| 50 | DEMAND (Zenodo record 1227121) | A0a noise clips for the VAD proxy (clip-sources section 1.9) | not applicable | cc-by-4.0 | CLEAR (basis: registry field) | Zenodo metadata `"license": {"id": "cc-by-4.0"}` (LIC section 2 H3; fetch 30). DEMAND.pdf licence section not read (UNKNOWN, LIC section 5). | none named in V2; A0a local run only | LIC section 2 H3; A0a clip-sources section 1.9 |

### 1.7 TTS runtime packages (card fyq1118, 2026-12-07)

Rows added from `docs/research/2026-12-v2-a0b-py310-wheels-and-licences.md` (sources and file-level facts there). Only rows with no earlier row. Section 5 counts are not updated by this section: CLEAR 36 + 3 = 39, total 53, as at the 2026-12-07 record above.

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 51 | phonemizer 3.6.0 | hard dependency of kokoro-onnx (row 29) | GPL-3.0 (LICENSE at tag v3.6.0, "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007"; PyPI classifier GPLv3+) | not applicable | CLEAR (basis: LICENSE at tag and PyPI classifier) | Same basis as row 27. The GPL dependency sits in the kokoro chain under T1082 §4(c). | T1082 §4(c) (T1082:231-232) for row 29 | fyq1118 doc §3; https://raw.githubusercontent.com/bootphon/phonemizer/v3.6.0/LICENSE |
| 52 | winrt-Windows.Media.SpeechSynthesis 3.2.1 and winrt-runtime 3.2.1 | Python route to Windows speech (row 24) | MIT (PyPI SPDX; LICENSE on main, "Copyright (c) Microsoft Corporation") | not applicable | CLEAR (basis: registry field and LICENSE on main; re-read 2026-12-11, PRIM:81, PRIM:82) | Binding licence only. Voice terms stay row 24 UNKNOWN. | row 24 (voice terms) | fyq1118 doc §1; https://raw.githubusercontent.com/pywinrt/pywinrt/main/LICENSE; PRIM:81; PRIM:82 |
| 53 | torch 2.14.1 | runtime of coqui-tts (row 33), extra `cpu` or `cuda` | BSD-style PyTorch notice (LICENSE at tag v2.14.1); PyPI SPDX mixed expression (Apache-2.0, BSD-2/3, MIT, ISC, Zlib, others) | not applicable | CLEAR (basis: LICENSE at tag and PyPI SPDX field; third-party notices in the file not checked one by one) | Not a V2 candidate on its own. | none named in V2 | fyq1118 doc §5; https://raw.githubusercontent.com/pytorch/pytorch/v2.14.1/LICENSE |

Section 1.7 recount (card fyq1410, 2026-12-11): rows 51, 52 and 53 are all CLEAR (3 rows, no change to any row). Register count with row 34 (card fyq1120) included: CLEAR 40 (37 at the 2026-12-07 record, plus rows 51 to 53), CONFLICT 7, UNKNOWN 6 (19, 20, 24, 39, 45, 46), total 53. The count line in the section 1.7 intro (CLEAR 36 + 3 = 39) is the 2026-12-07 wording and is not edited.

### 1.8 Wake-word detectors and their data (card fyq1408, 2026-12-11)

Rows added from `docs/research/2026-12-v2-wake-word-detector-licence-scan.md` (card fyq1407; key WW, sources in its section 6; read 2026-12-11 unless the row says otherwise). Status UNKNOWN where the scan could not read the licence. A non-commercial licence recorded in a source is CLEAR here (recorded, not permissive, as row 18); the PV21R-Q3 verdict is in the quote column.

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 54 | microWakeWord code (kahrendt/microWakeWord) | wake-word candidate (PV-21) | Apache-2.0 (LICENSE, main; repo spdx) | not applicable | CLEAR | "Apache License 2.0" (LICENSE, main; WW S6). Repo spdx Apache-2.0 (WW S6). | PV-21 (V2:500) | WW S6 |
| 55 | microWakeWord published negative features (HF dataset kahrendt/microwakeword) | negatives for row 54 | not applicable | cc-by-nc-4.0 (dataset card) | CLEAR (recorded; non-commercial) | `license: cc-by-nc-4.0` (dataset card, WW S8). Sources named there: FMA-medium, FSD50K, WHAM (no speech), LibriSpeech "other", VOiCES (WW S7, S8). PV21R-Q3 verdict: FAIL for shipping; these cannot be used for a commercial model (condition b). | PV-21 (V2:500) | WW S7, S8 |
| 56 | microWakeWord pre-trained models (HF kahrendt/microwakeword) | wake-word candidate (PV-21) | not applicable | not read | UNKNOWN | HF returned HTTP 401; not retried, no login (WW S9, read 2026-12-11). | PV-21 (V2:500) | WW S9 |
| 57 | Piper sample generator (rhasspy/piper-sample-generator) | generator of microWakeWord training samples (WW S7) | MIT (GitHub API spdx field) | not applicable | CLEAR (basis: registry field; LICENSE not read) | spdx "MIT" (GitHub API, WW S10, read 2026-12-11). LICENSE path returned 404 on master and main (WW section 5). Not the Piper TTS of row 25. | PV-21 (V2:500) | WW S7, S10 |
| 58 | Mycroft Precise code (MycroftAI/mycroft-precise) | wake-word candidate (PV-21) | Apache-2.0 (LICENSE, master; repo spdx) | not applicable | CLEAR | "Apache-2.0" (WW S11). Last release v0.3.0, 2019-04-12 (WW S11). Only a Linux x86_64 and armv7l binary is named; no Windows build named (WW S11). | PV-21 (V2:500) | WW S11 |
| 59 | Mycroft Precise communal models | wake-word candidate (PV-21) | not applicable | not found | UNKNOWN | `MycroftAI/precise-models` README returned 404; `precise-data` LICENSE not found (WW S12, read 2026-12-11). | PV-21 (V2:500) | WW S12 |
| 60 | sherpa-onnx code (k2-fsa/sherpa-onnx) | wake-word candidate (PV-21), runtime for KWS models | Apache-2.0 (LICENSE, master; repo spdx) | not applicable | CLEAR | "Apache-2.0" (WW S13). README platform table lists Windows (WW S13). Release v2.0.4, 2026-12-09 (WW S13). | PV-21 (V2:500) | WW S13 |
| 61 | sherpa-onnx KWS models (zipformer gigaspeech and wenetspeech 3.3M, 2024-01-01) | wake-word candidate (PV-21) | not applicable | not read | UNKNOWN | HF cards csukuangfj/sherpa-onnx-kws-* returned HTTP 401; not retried (WW S15). Model names on the docs page (WW S14). | PV-21 (V2:500) | WW S14, S15 |
| 62 | GigaSpeech (training data of row 61, English) | training data for row 61 | not applicable | not read | UNKNOWN | Repo README gives no dataset licence; the download is gated by a form (WW S16, read 2026-12-11). | PV-21 (V2:500) | WW S16 |
| 63 | WenetSpeech (training data of row 61, Chinese) | training data for row 61 | not applicable | not read | UNKNOWN | README: read the licence on the website and apply for a password. Website unreachable (TLS error); not retried (WW S17). | PV-21 (V2:500) | WW S17 |
| 64 | Pocketsphinx code (cmusphinx/pocketsphinx) | wake-word candidate (PV-21), keyword search | BSD-style CMU text (LICENSE, master; "Copyright (c) 1999-2016 Carnegie Mellon University") | not applicable | CLEAR (as text read; repo spdx NOASSERTION) | LICENSE text read (WW S20, read 2026-12-11). Last release v5.1.1, 2026-06-06 (WW S20). | PV-21 (V2:500) | WW S20 |
| 65 | Pocketsphinx acoustic models | wake-word candidate (PV-21) | not applicable | not read | UNKNOWN | Acoustic-model licence and training data not read (WW section 2, Pocketsphinx row; no source gives a licence). Owner Q144 (2026-12-11, option 2): kept UNKNOWN, reason owner Q144, 2026-12-11: no download or run. | PV-21 (V2:500) | WW S20, section 2 |
| 66 | openWakeWord embedding model (Google speech_embedding, TFHub) | embedding model under openWakeWord own models (row 21 family) | not applicable | Apache-2.0 per README (vendor claim); TFHub page not read | UNKNOWN | README claim: Google speech_embedding, Apache-2.0 (WW S2, read 2026-12-11). Stays UNKNOWN until the TFHub page is read (WW section 2, S2 row). | PV-21 (V2:500) | WW S2 |

Note 2026-12-11 (fyq1409), row 56: status UNKNOWN unchanged. Release `stop` (GitHub API, 200) has assets stop.json and stop.tflite and no licence text; README has no model licence; HF page HTTP 401, not retried. PV21R-Q3 verdict: still UNCLEAR. Source: docs/research/2026-12-v2-wake-word-detector-licence-scan.md, follow-up P3, P4.

Note 2026-12-11 (fyq1409), row 57: LICENSE read. The file is `LICENSE.md` (not `LICENSE`, which is 404): "MIT License", "Copyright (c) 2023 Michael Hansen" (https://raw.githubusercontent.com/rhasspy/piper-sample-generator/master/LICENSE.md, 200, read 2026-12-11). Status CLEAR unchanged; now rests on the text. Source: scan follow-up P1.

Note 2026-12-11 (fyq1409), row 59: status UNKNOWN unchanged. No licence file on precise-data (default branch or `models` branch); precise-models repo page 404; communal models said to come from precise.mycroft.ai, not read. Source: scan follow-up P5.

Note 2026-12-11 (fyq1409), row 61: status UNKNOWN unchanged. GitHub release `kws-models` is a JavaScript page with no licence text; k2-fsa docs page 404; HF 401 (not retried). Source: scan follow-up P6.

Note 2026-12-11 (fyq1409), row 62: status UNKNOWN unchanged. The Apache-2.0 LICENSE in SpeechColab/GigaSpeech covers the repo code, not the corpus; do not copy it into this row. No corpus licence in the README (download is via a Google Form, not used); HF dataset card 401 (not retried); arXiv abstract gives no corpus licence. Source: scan follow-up P7, P8.

Note 2026-12-11 (fyq1409), row 63: status UNKNOWN unchanged. The Apache-2.0 LICENSE in wenet-e2e/WenetSpeech covers the repo code, not the corpus; do not copy it into this row. Official site unreachable (TLS); wenet.org.cn certificate expired (TLS); HF dataset card 401 (not retried). Source: scan follow-up P9, P10.

Note 2026-12-11 (fyq1409), row 65: status UNKNOWN unchanged in this register; licence text now found. `model/en-us/en-us/README` (cmusphinx/pocketsphinx, master, read 2026-12-11): BSD-style text, "Copyright (c) 2015 Alpha Cephei Inc.", permits redistribution and use in source and binary forms. No non-commercial term, no key. Training corpus still not named (only "trained with latest sphinxtrain"); the holder differs from row 64 (CMU). PV21R-Q3 verdict for Pocketsphinx: PASS on the sources read, pending the owner's review of the caveats and a status change of this row to CLEAR. Source: scan follow-up P11, P12.

Note 2026-12-11 (fyq1409), row 66: status UNKNOWN unchanged. https://tfhub.dev/google/speech_embedding/1 (200) redirects to the Kaggle model page (200), which is a JavaScript shell with no licence text. Source: scan follow-up P13.

## 2. Conflicts, quoted side by side

Quotes are copied from the documents. Nothing here is resolved by this section; the current status is in §1 (superseded items are marked).

**C1. Parakeet TDT v3 governing licence (row 11).**
- PARA:29 (HF YAML): `license: cc-by-4.0`
- PARA:38 (NVIDIA build page, top block): "Use of this Parakeet-tdt-0.6b-v3 is governed by the NVIDIA open model licence agreement"
- PARA:41 (NVIDIA build page, Licensing row, read 2026-12-06): "Use of this model is governed by the NVIDIA API Trial Terms of Service"
- PARA:44 (NVIDIA build page, Use Case Restrictions row): "Abide by CC-BY-4.0 License"
- PARA:81-85 records the same conflict inside the NVIDIA page.
- 2026-12-06 (fyq793, PRIM §9): owner model card PRIM §9 #41 says CC-BY-4.0 in three places; NVIDIA build page PARA:38/41 says otherwise. Still a conflict under §0. Quotes above kept.
- 2026-12-06 (fyq799, PRIM §9.5 #55, #56): the model card still says CC-BY-4.0 only and does not mention the NVIDIA Open Model License. The NVIDIA Open Model License page (#56) is a general agreement: it names no model, and its only "Licensed by NVIDIA Corporation under the NVIDIA Open Model License" line is attribution text. It does not say whether it applies to parakeet-tdt-0.6b-v3. Still CONFLICT. Missing: an NVIDIA statement naming one governing licence for this model on both surfaces, or the counsel answer (PARA:124).

**C2. Silero VAD model licence (row 13).**
- A0c:65: "silero_vad.onnx" under MIT, "Copyright (c) 2020-present Silero Team" (LICENSE in ricky0123/vad)
- A0a:85: "MIT per GitHub LICENSE shown as "MIT License"" vs "A PyPI 6.1.0 page showed "CC BY-NC 4.0" (search snippet), not confirmed on primary source."
- Superseded by row 13 (CLEAR, MIT, A0a:87; 2026-12-03 record kept above): the CC BY-NC 4.0 text was README badge alt text, not a licence statement.

**C3. Piper code licence (row 25).**
- A0b:31: PyPI `info.license` "GPL-3.0-or-later" (successor repo) vs sidebar "MIT license" (archived rhasspy/piper repo, A0b:31)
- T1082:180: "GPL-3.0-or-later (F11) ... the original MIT repository was archived 2025-08"

**C4. Windows natural voices and default-voice terms (row 24).**
- 2026-12-06 (PRIM §1 row 24 #25): the Microsoft terms page has no "speech", "voice" or "synthes". Status unchanged.
- A0b:14: "no official licence text found"; a Microsoft Q&A community answer "says commercial use needs a commercial licence, flagged by Microsoft as not guaranteed"
- T1082:179: "(default Windows voices: free, offline)"

**C5. TEN VAD label (row 16).**
- A0a:95: README "licensed pursuant to the Apache 2.0 with additional conditions"
- A0a:95: "Gitee mirror says Apache-2.0 only: conflict."
- 2026-12-06 (PRIM §1 row 16 #39): owner LICENSE says "licensed pursuant to the Apache License v2.0 ... with the following additional conditions." The Gitee claim is not re-read.

**C6. Piper voice model licence (row 26).**
- A0b:33: HF `rhasspy/piper-voices` card "`license: mit`"
- 2026-12-06 (PRIM §9 #44-#46): the repo card says `license: mit`; the Lessac voice card names a dataset "RESEARCH LICENCE AGREEMENT" link. Voice-file licence still open.
- 2026-12-06 (card fyq822, PRIM §9.7; §1.5): per voice for six voices. Lessac CONFLICT (research agreement); Paola, Serena high and medium CONFLICT with permissive datasets (CC0, CC BY 4.0); Amy and Riccardo UNKNOWN (no voice licence named; M-AILABS page not reached). No voice CLEAR.
- T1082:181: "separate files with their own licences `[?]`"

**C7. espeakng-loader licence (row 28).**
- 2026-12-06 (PRIM §1 row 28 #4, #14): PyPI `info.license` null; repo LICENSE "MIT License". Link from the package to the repo not verified.
- T1082:185: "GPL (F13, tagged `[I]` by the researcher)"
- A0b:51: PyPI for `espeakng-loader` 0.2.4 "gives `info.license` null and no licence text"

**C8. PyQt6 binding licence (row 35).** *(2026-12-06: settled by the owner text, row 35 CLEAR; T1082:105 corrected.)*
- A0c:38: `license_expression` "GPL-3.0-only"; description "PyQt6 is released under the GPL v3 license and under a commercial license that"
- T1082:105: "the easy LGPL case (F23)"
- T1082:149: "GPLv3 **or** commercial `[?]`"
- T1082 gives both readings in its own file (lines 105 and 149). A0c:44 records this as a conflict.
- 2026-12-06 (fyq793, PRIM:50): the owner text says "Unlike Qt, PyQt is not available under the LGPL." T1082:105 is the only source that disagrees; it is a repo note and is not edited here.

**C12. Whisper weights licence (row 2).** (2026-12-06, card fyq799, PRIM §9.5.)
- PRIM §9.5 #52, openai/whisper README `## License` (owner): "Whisper's code and model weights are released under the MIT License."
- PRIM §9.5 #51, openai/whisper LICENSE (owner): "MIT License", copyright line present.
- PRIM §9.5 #53, openai/whisper-large-v3 card YAML (owner-org HF repo, the large-v3 weights the A0a survey names): `license: apache-2.0`.
- PRIM:24 #17, Systran/faster-whisper-small card (CTranslate2 conversion): `license: mit`.
- PRIM §9.5 #54, ggerganov ggml card (whisper.cpp conversion): `license: mit`.
- Same file or not: the owner README and the large-v3 card both name OpenAI's large-v3 weights, so this is a disagreement about the same weights, not a conversion difference. The Systran and ggml labels agree with the owner's MIT and do not settle the apache label. §0 keeps row 2 CONFLICT. What would settle it: OpenAI corrects one of the two owner statements, or states which applies to large-v3.

**C13. PySide6 licence (row 38).** (2026-12-06, card fyq814, PRIM §9.6.)
- PRIM §9.6 #57, PyPI PySide6 JSON (6.12.1): `"license": null`; `"license_expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"`; no `License ::` classifier.
- PRIM §9.6 #59, doc.qt.io/qtforpython-6/ (Qt for Python docs root): "This project is available under the LGPLv3/GPLv3 and the Qt commercial license."
- PRIM §9.6 #58, doc.qt.io/qtforpython-6/licenses.html: "Qt for Python contains some code that is not provided under the GNU Lesser General Public License (LGPL) or the Qt Commercial License, but rather under specific licenses from the original authors."
- Disagreement: the registry names GPL-2.0-only as an option; the Qt docs name LGPLv3/GPLv3 and the commercial licence and no GPL-2.0 option. §0 keeps row 38 CONFLICT. What would settle it: the Qt Company or the PySide6 package stating which of these applies to the wheel, or a LICENSE file in the release.

## 3. Discrepancies between documents

Facts where two documents differ on the same point (dates, names, terms, pointers). These are listed, not resolved.

- **D1. (2026-12-03 record, superseded by row 13.)** Silero licence stated as settled in V2. V2:249 says "Silero VAD v6 (MIT) natively". A0a:85 says the licence is a conflict and "Treat as a conflict to close with the repo's release file." V2:78 called it "a separate open item (survey §8, open question 5)" before fyq592; it now reads "a separate open item" and points to A0a candidate 8 and Gaps item 5 at line 132. A0a §8 is the Silero VAD candidate (A0a:81) and the open question is A0a:132 under "Gaps"; the V2:78 pointer is not wrong, only imprecise (fixed in V2 by fyq592).
- **D2. Piper archive date.** A0b:30 quotes the GitHub notice "archived by the owner on Oct 6, 2025". The same line says T-1082 gives "2025-08". T1082:180 says "the original MIT repository was archived 2025-08". A0b:30 gives 2025-10-06; T1082:180 gives 2025-08.
- **D3. PyQt6 licence inside T1082.** T1082:105 says "the easy LGPL case (F23)". T1082:149 says "GPLv3 **or** commercial `[?]`". Same file, two readings (also C8). *(2026-12-06: T1082:105 corrected; row 35.)*
- **D4. Parakeet licence in T1082 predates the conflict.** T1082:175 (dated 2026-11-09, T1082:3) says "CC-BY-4.0 (F7)" with no conflict. PARA:38 and V2:78 (2026-12-03) record the NVIDIA conflict. T1082 does not reflect the later check.
- **D5. (2026-12-03 record, superseded by row 18.)** Moonshine non-English terms. Primary LICENSE (PRIM:30 #24) now read: legacy non-streaming non-English models are under the Moonshine Community License; the rest are MIT. T1082:178: "its non-English legacy models are **non-commercial** (F9)". A0a:73: "a "Moonshine AI Community License" applies to non-English models, non-commercial above $1M revenue ... Not seen on a primary source."
- **D6. Windows speech research status.** V2:297 says "Windows' built-in speech synthesis (surveyed in `docs/research/2026-12-v2-a0b-tts-survey.md`, candidate 1)". V2:87 (row 22) says "Windows TTS was surveyed ...; tray and hotkey options were not researched". Coverage, not licence.
- **D7. Facts T1082 left open and later surveys closed.** Not conflicts. T1082:173 says pywhispercpp is "not stated in the reports"; A0a:23 gives MIT. T1082:184 says kokoro-onnx is "not stated in the reports"; A0b:48 gives MIT. T1082:150 leaves PyQt6-WebEngine "[?]"; A0c:40 gives GPL-3.0-only (registry).
- **D8. Not licence, noted only.** V2:76 says "onnxruntime 1.30 has no Windows wheel for Python 3.10". A0a:125 says onnxruntime 1.32.0 "requires_python >=3.11". A0b:52 repeats the 1.32.0 point.

## 4. Owner questions

Authority is taken from the sources. None of them names a person. Each question has at most one recommendation, marked with its source. "None in sources" means no source gives one.

0. **Who rules on licences?** Authority: none named. V2:78 says "a person with authority"; PARA:124 asks counsel and names no person; T1082 §7 and A0c:149 say "the owner". Recommendation: none in sources.
1. **Which NVIDIA licence governs Parakeet TDT v3 (C1)?** (2026-12-06: the owner card names CC-BY-4.0, PRIM §9; the NVIDIA build page disagrees; question still open.) Authority: "a person with authority" (V2:78); PARA:124 asks counsel. Blocks PV-1 acceptance, PV-2 engine choice, NOTICE text and bundling (V2:78). Recommendation from PARA:124: treat the licence as UNRESOLVED for any gate or shipping decision; an internal benchmark may run only if it ships nothing, and its result is not used to pass PV-1 or to choose PV-2.
2. **May any GPL component run in the Archeus process, or only out of process (Piper, espeak-ng, espeakng-loader)?** Authority: "the owner" (T1082 §7). Rule: "never imported by Archeus's own Python code" (T1082:232-235). Recommendation from T1082 §4(c): the sidecar shape, GPL parts downloaded and not bundled (T1082:228-232).
3. **Does kokoro-onnx run in process, given the GPL loader it pulls in (row 28)?** Authority: "the owner" (T1082 §7). Recommendation from T1082:185 (an [I] inference by its author): kokoro-onnx must run as a sidecar. (2026-12-03 record: row 28 is CONFLICT, GPL note vs MIT LICENSE at PRIM §1 #14; the question is still open.)
4. **Which Qt binding ships: keep PyQt6 (GPL-3.0-only per registry) or swap to PySide6?** (2026-12-06: owner text, PRIM §9 #50: GPL v3 or commercial, no LGPL offered. 2026-12-06 fyq814: PySide6 row 38 is CONFLICT on the GPL-2.0-only option; no PySide6 licence file read.) Authority: owner decision item 97 (T1082:313; A0c:123). Recommendation from T1082:262 (researcher verdict F1, not verified): "adopt, with an LGPL notice and a relink path" for PySide6.
5. **Is an MIT repo with an optional user-installed GPL toolkit acceptable, or must the repo be GPL-free end to end?** Authority: "the owner" (T1082:316-318). Recommendation: none in sources ("Options only; no recommendation").
6. **(2026-12-03 record, superseded by row 13.)** Which Silero licence applies to the model, MIT or CC BY-NC 4.0 (C2)? Row 13 is CLEAR (MIT, A0a:87). Authority: none named. Original recommendation from A0a:85 kept: close the conflict against the repo's release file.
7. **Are Windows natural voices usable, and on what terms (C4)?** Authority: none named. Recommendation from A0b:119 (item 8): read the licence files for every voice used before any bundling or download is gated.
8. **Are Moonshine non-English models in scope, given the licence (D5, row 18)?** (2026-12-03 record, superseded in part by row 18: the primary LICENSE is read, PRIM:30 #24; the legacy non-English non-streaming models are non-commercial. Remaining question: owner decision on scope.) Authority: none named. Recommendation from A0a:131 (gap 4): read the primary licence file and confirm the revenue term (done: PRIM §1 row 18 #24 gives the US$1,000,000 term).
9. **Which label applies to TEN VAD (C5)?** Authority: none named. Recommendation from A0a:95: "Read the LICENSE file before use." (2026-12-06: LICENSE read, PRIM §1 row 16 #39; the conditions still need the owner's reading, PRIM Q18.)
10. **Is XTTS-v2 CPML non-commercial (row 34)?** Authority: none named. Recommendation: none in sources (the primary text was not readable, A0b:81).
11. **Will the desktop shell be a frozen single-file build?** Authority: "the owner" (T1082:319-320). Condition from T1082 §7: if yes, the LGPL relink package and the packaging-tool licence must be settled first. Recommendation: none in sources.
12. **Attribution text and sidecar boundary: fixed before or after the T-1082 engine benchmark?** Authority: "the owner" (T1082:323-325). Recommendation: none in sources.

## 5. Status counts

- CLEAR: 33 rows (1, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 17, 18, 21, 22, 23, 27, 29, 30, 31, 32, 33, 35, 36, 37, 40, 41, 42, 43, 44, 47)
- CONFLICT: 7 rows (2, 11, 16, 25, 26, 28, 38)
- UNKNOWN: 7 rows (19, 20, 24, 34, 39, 45, 46)
- Total: 47 rows.
- 2026-12-07 (card fyq1064): rows 48, 49 and 50 added in section 1.6, all CLEAR. Counts now CLEAR 36 (33 plus 48, 49, 50), CONFLICT 7, UNKNOWN 7, total 50. The list above is the 2026-12-06 record and is not changed.
- 2026-12-07 (card fyq1120): row 34 UNKNOWN to CLEAR. Counts now CLEAR 37 (36 plus 34), CONFLICT 7, UNKNOWN 6 (19, 20, 24, 39, 45, 46), total 50.
- 2026-12-11 (card fyq1408, scan fyq1407): rows 54 to 66 added in section 1.8 (CLEAR 54, 55, 57, 58, 60, 64; UNKNOWN 56, 59, 61, 62, 63, 65, 66). Counts now CLEAR 46, CONFLICT 7, UNKNOWN 13, total 66. Base at 53 rows: CLEAR 40, CONFLICT 7, UNKNOWN 6. The section 1.7 count line (CLEAR 39) predates the row 34 change of card fyq1120 and is not corrected here.

Row numbers in §5 are the numbers in column 1 of §1.

## 6. Not covered by any source

- (2026-12-03 record, superseded by row 2.) Whisper model weights of any size (row 2): no source records a licence. Now two cards read (PRIM:24 #16, #17), CONFLICT; whisper.cpp ggml card not read.
- (2026-12-03 record; items now read are marked.) Full licence texts that the sources could not read: CC-BY-4.0 legalcode (PARA:118; now read, PRIM §9, #42); CPML (A0b:81, 404); Qt for Python licence page (A0c:43, cut; now read, PRIM §1 row 38 #29); Piper successor-repo LICENSE (A0b:31, 404; now read as COPYING, PRIM §1 row 25 #9); TEN VAD LICENSE file (A0a:133; now read, PRIM:29 #39); onnxruntime-web (A0c:71; npm field read, PRIM §1 row 10 #19); ONNX runtime under onnx-asr (T1082:176; still open); Moonshine primary licence (A0a:131; now read, PRIM:30 #24).
- Whether the NVIDIA Open Model License version on the page is the one meant for Parakeet (PARA:115). Still open (PRIM §9.4); the owner card names CC-BY-4.0, not NVOL.
- Windows built-in speech recognition licence (row 20), and the licence of the Windows voices beyond the terms quoted (row 24).
- Transitive dependencies of kokoro-onnx other than espeakng-loader: numpy, phonemizer (A0b:50); misaki G2P (A0b:58). Their licences were not in any source on 2026-12-03. 2026-12-06: phonemizer is GPL-3.0+ by PyPI field (PRIM §1 transitive row #40); numpy and misaki are still not read.
- Blazing licence beyond the V2 claim (row 19).
- (2026-12-03 record, superseded by row 6: COPYING read, Apache 2.0, PRIM §1 row 6 #15.) Vosk licence: PyPI field empty (A0a:33).
- Silero v6 release date (A0a:86): not confirmed, so not used here.
- The vendored web/vendor postprocessing and shaders files in the shipped package (T1082:153, :321). Not a V2 component; their licence status is recorded only in T1082 §0 and §4(d).
- The MXC runtime licence notices (ADR-0053:105). Not a V2 speech component; not recorded here.
- Legal effect of any of the above: no source gives a legal reading (PARA:126).
- Licence of the CTranslate2 native build (row 3; LICENSE read, PRIM:25 #6, so no longer open) and the faster-whisper CUDA path (T1082:171; still open).

## 7. Primary-source follow-up

Source: `docs/research/2026-12-v2-licence-register-primary-sources.md` (sections 1 and 2). The rows below are the 23 rows that file attempted. The third column is that file's result. Row numbers are the column 1 numbers of section 1 here.

| Register row | Status in this register (2026-12-03) | Status in the primary-sources file |
|---|---|---|
| 2 | UNKNOWN | RESOLVED-CONFLICT |
| 3 | UNKNOWN | RESOLVED-CLEAR |
| 6 | UNKNOWN | RESOLVED-CLEAR |
| 8 | UNKNOWN | RESOLVED-CLEAR |
| 10 | UNKNOWN | RESOLVED-CLEAR |
| 16 | CONFLICT | RESOLVED-CONFLICT |
| 18 | UNKNOWN | RESOLVED-CLEAR |
| 19 | UNKNOWN | STILL-UNKNOWN |
| 20 | UNKNOWN | STILL-UNKNOWN |
| 24 | UNKNOWN | STILL-UNKNOWN |
| 25 | CONFLICT | RESOLVED-CONFLICT |
| 27 | UNKNOWN | RESOLVED-CLEAR |
| 34 | UNKNOWN | STILL-UNKNOWN |
| 38 | CLEAR | RESOLVED-CLEAR |
| 39 | UNKNOWN | STILL-UNKNOWN |
| 40 | UNKNOWN | RESOLVED-CLEAR |
| 41 | UNKNOWN | RESOLVED-CLEAR |
| 42 | UNKNOWN | RESOLVED-CLEAR |
| 43 | UNKNOWN | RESOLVED-CLEAR |
| 44 | UNKNOWN | RESOLVED-CLEAR |
| 45 | UNKNOWN | STILL-UNKNOWN |
| 46 | UNKNOWN | STILL-UNKNOWN |
| 47 | UNKNOWN | RESOLVED-CLEAR |

Row 28 (espeakng-loader) is also in that file, as an extra row: CONFLICT here, STILL-UNKNOWN there. It is not one of the 23.

