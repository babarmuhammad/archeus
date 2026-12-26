# V2 licence register: primary-source check of UNKNOWN rows and unreadable items

Date: 2026-12-03. Branch: pv20-fyq603. Base: 8449940b.
Input: docs/research/2026-12-v2-licence-register.md (47 rows, §6 "not covered" list).

Not legal advice. This file records what the licence files, package metadata and model cards say. It does not decide which licence applies to any component, and it does not decide whether any component may ship.

## 0. Method and status definitions

- Every fetch was a GET with User-Agent `archeus-research/0.1`. No cookies, no login, no POST, no personal data in headers, URLs or query strings. The fetch log is in §6. Fetched text was read as data only.
- A row is marked resolved only when the licence text or the project's own licence field (package metadata, npm field, model card YAML, LICENSE/COPYING file) was read in this run. Search snippets and repo notes from the register were not counted as resolution.
- RESOLVED-CLEAR: a primary licence statement was read and no other source read in this run disagrees. The label says nothing about whether the licence is permissive. For example, GPL-3.0 text and AGPL-3.0 text are RESOLVED-CLEAR.
- RESOLVED-CONFLICT: two statements disagree. Both are quoted side by side in §3. Neither is chosen here.
- STILL-UNKNOWN: no primary statement could be read, or only part of the row could be read. The reason is given.
- PyPI `/pypi/<name>/json` returns the latest release at fetch time. The register pins some versions. Where a version pin is listed below, it is the one used for the raw LICENSE file. For PyPI-only evidence, the release shown may differ from the register pin; this is noted per row.
- Quotes are exact copies from the fetched files. Long files are cut with "..." only where a sentence is not needed.

## 1. Results for the register rows

Rows attempted: 23 (20 UNKNOWN rows, plus rows 16, 25 and 38 which the brief lists as unreadable). Plus one extra conflict (row 28) and one transitive dependency (phonemizer, from §6 of the register).

| Row | Component | Primary source(s) read (fetch no.) | Licence name as stated | Exact quote | Result |
|---|---|---|---|---|---|
| 2 | Whisper model weights (faster-whisper and whisper.cpp) | HF card openai/whisper-large-v3, raw README.md, 2026-12-03 (#16). HF card Systran/faster-whisper-small, raw README.md, 2026-12-03 (#17). | apache-2.0 (openai card); mit (Systran card) | #16 YAML: `license: apache-2.0`. #17 YAML: `license: mit` (card has `library_name: ctranslate2`). | RESOLVED-CONFLICT. whisper.cpp ggml model card not fetched. |
| 3 | CTranslate2 | PyPI ctranslate2 JSON, 2026-12-03 (#1). LICENSE at tag v4.9.1, 2026-12-03 (#6). | MIT | #1 `"license":"MIT"`. #6 first line: `MIT License`; `Copyright (c) 2018-     SYSTRAN.` | RESOLVED-CLEAR. The Windows wheel install check is not a licence question and is not covered. |
| 6 | Vosk 0.3.45 (vosk-api) | PyPI vosk JSON (#2). COPYING at master, 2026-12-03 (#15); `main/LICENSE` 404 (#11); `master/LICENSE` 404 (#7). | Apache License 2.0 (COPYING) | #2 `"license":""`, classifier `"License :: OSI Approved :: Apache Software License"`. #15 first line: `Apache License`, second line `Version 2.0, January 2004`. | RESOLVED-CLEAR. The licence file is named COPYING, not LICENSE. Branch `master` is not a pinned commit. The PyPI licence field is empty, so the repo file is the statement read. |
| 8 | onnx-asr 0.12.0 | LICENSE at tag v0.12.0, 2026-12-03 (#8). PyPI onnx-asr JSON, latest release, 2026-12-03 (#3). | MIT | #8 first line: `MIT License`; `Copyright (c) 2025 Ilya Stupakov`. #3 `"license_expression":"MIT"`; README section: `[MIT License](https://github.com/istupakov/onnx-asr/blob/main/LICENSE)`. | RESOLVED-CLEAR. |
| 10 | onnxruntime-web | npm registry onnxruntime-web 1.22.0, 2026-12-03 (#19). Same registry, latest 1.31.1, 2026-12-03 (#18). | MIT | #19 `"license":"MIT"`. #18 `"license":"MIT"` (version 1.31.1). | RESOLVED-CLEAR for the npm package field at 1.22.0. The Microsoft repo LICENSE was not fetched (budget). |
| 16 | TEN VAD (extra: listed as unreadable item) | LICENSE at main, 2026-12-03 (#39). Gitee mirror claim taken from A0a:95, not re-fetched. | Apache License v2.0 with additional conditions (LICENSE) | #39: `The ten-vad is licensed pursuant to the Apache License v2.0(provided for your convenience below), with the following additional conditions.` | RESOLVED-CONFLICT with the A0a Gitee mirror claim. See §3 C2. |
| 18 | Moonshine non-English models | LICENSE at main of moonshine-ai/moonshine, 2026-12-03 (#24). HF card moonshine-ai/moonshine-tiny-ja, raw README.md, 2026-12-03 (#22). HF API search, 2026-12-03 (#20). | MIT (default); Moonshine Community License for listed legacy non-English models (LICENSE) | #24: `Moonshine models are released under the MIT License by default, in every language and at every size.` and `The only speech-to-text models that are NOT MIT are the legacy non-streaming models for languages other than English, which remain under the Moonshine Community License, a non-commercial license.` Listed languages include Arabic, Japanese, Korean, Mandarin, Spanish, Ukrainian, Vietnamese (Base and/or Tiny). Revenue term in Section 2: `preserves free access to the Models for people or organizations generating annual revenue of less than US $1,000,000`. #22 YAML: `license: other`, no licence text in the card. | RESOLVED-CLEAR. The primary LICENSE file states the terms; the HF card only says "other". Non-streaming English Tiny and Base and all streaming models are MIT per the same file. Text-to-speech and grapheme-to-phoneme files are stated to be under separate terms (not read further). |
| 19 | Blazing endpointing parameters | GitHub repository search `blazing endpointing`, 2026-12-03 (#21). | none found | Search returned unrelated repositories (for example `Escape-Technologies/graphinder`, `MarcoPal/wp-custom-endpoints`). No repository for the endpointing project was found. The register gives no URL. | STILL-UNKNOWN. The owner must name the project URL. |
| 20 | Windows built-in speech recognition | Microsoft Windows app license terms, 2026-12-03 (#25). | not stated for speech | The page contains no occurrence of the word "speech" (0 matches). | STILL-UNKNOWN. The page cited in A0b is not the speech-specific document. |
| 24 | Windows speech synthesis voices (OneCore, SAPI) | Same page as row 20 (#25). Microsoft Q&A cited in A0b:14 not fetched. | not stated | Same result: 0 matches for "speech", "voice" or "synthes" in the terms page. | STILL-UNKNOWN. See §3 C4. |
| 27 | espeak-ng | COPYING at master, 2026-12-03 (#10). | GNU GPL version 3 (COPYING) | #10 first lines: `GNU GENERAL PUBLIC LICENSE` / `Version 3, 29 June 2007`. | RESOLVED-CLEAR. Only the licence file read; source file headers not checked. |
| 34 | XTTS-v2 weights (Coqui Public Model License) | HF card coqui/XTTS-v2, raw README.md, 2026-12-03 (#26). coqui.ai/cpml, 2026-12-03 (#31): 404. coqui.ai/cpml.txt (#27): TLS error, see note. | Coqui Public Model License (card field) | #26 YAML: `license: other`, `license_name: coqui-public-model-license`, `license_link: https://coqui.ai/cpml`. Body: `This model is licensed under [Coqui Public Model License](https://coqui.ai/cpml).` | STILL-UNKNOWN. The CPML full text was not read. Note on #27: curl failed with `schannel: next InitializeSecurityContext failed: CRYPT_E_REVOCATION_OFFLINE`. Revocation checking was not disabled and the fetch was not retried. |
| 39 | Qt WebEngine and Chromium notices | PyPI PyQt6-WebEngine-Qt6 JSON, latest, 2026-12-03 (#28). | LGPL v3 (package field) | #28 `"license":"LGPL v3"`, `"license_expression":null`. | STILL-UNKNOWN (partial). The field for the Qt WebEngine wheel is read. The Chromium notices that ship inside the wheel were not read. |
| 40 | pynput 1.8.2 | PyPI pynput JSON, latest, 2026-12-03 (#32). | LGPLv3 (package field) | #32 `"license":"LGPLv3"`; classifier `"License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)"`. | RESOLVED-CLEAR (package metadata). The repo COPYING file was not read. |
| 41 | keyboard library | PyPI keyboard JSON, latest, 2026-12-03 (#33). | MIT (package field) | #33 `"license":"MIT"`; classifier `"License :: OSI Approved :: MIT License"`. | RESOLVED-CLEAR (package metadata). |
| 42 | PyInstaller (bootloader exception) | COPYING.txt at develop, 2026-12-03 (#34). | GPL-2.0-or-later with Bootloader-exception (file SPDX line) | #34: `The PyInstaller licensing terms`; `Bootloader Exception`; `authors give you unlimited permission to link or embed compiled bootloader and related files into combinations with other programs`; `# SPDX-License-Identifier: (GPL-2.0-or-later WITH Bootloader-exception)`. | RESOLVED-CLEAR. Branch `develop`, not a pinned tag. |
| 43 | Nuitka | LICENSE.txt at main, 2026-12-03 (#35). | GNU AGPL version 3 (LICENSE.txt) | #35 first lines: `GNU AFFERO GENERAL PUBLIC LICENSE` / `Version 3, 19 November 2007`. | RESOLVED-CLEAR. Matches the register's repo note (F18). Only the main-branch file was read. |
| 44 | Briefcase | LICENSE at main, 2026-12-03 (#36). | BSD-style text; no licence name written in the file | #36: `Copyright (c) 2015 Russell Keith-Magee.` and `Redistribution and use in source and binary forms, with or without modification, are permitted provided`; a "Neither the name" clause is present (1 match). | RESOLVED-CLEAR. The register's "BSD-3-Clause" label is consistent with the text, but the file itself does not name the licence. |
| 45 | VoiceStudio | none | not read | Register gives no URL. Not searched (fetch budget used). | STILL-UNKNOWN. |
| 46 | OpenWhispr | LICENSE at main, 2026-12-03 (#37). | MIT (repo file) | #37: `MIT License`; `Copyright (c) 2024 OpenWhispr Team`. | STILL-UNKNOWN for bundled third-party binaries (not checked, register row 46). Repo code licence RESOLVED-CLEAR. |
| 47 | Handy | LICENSE at main, 2026-12-03 (#38). | MIT (repo file) | #38: `MIT License`; `Copyright (c) 2025 CJ Pais`. | RESOLVED-CLEAR. |
| 38 | Qt for Python / PySide6 (listed as unreadable item) | PyPI PySide6 JSON, latest, 2026-12-03 (#30). Qt for Python licence page, 2026-12-03 (#29). | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (registry expression) | #30 `"license":null`, `"license_expression":"LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"`. #29 contains: `Qt for Python contains some code that is not provided under the GNU Lesser General Public License (LGPL) or the Qt Commercial License, but rather under specific licenses from the original authors.` | RESOLVED-CLEAR for the registry field. The sentence about the PySide6 package licence itself was not located in the page text. Owner item 97 remains open (§4). |
| 25 | Piper successor (listed as unreadable item) | COPYING at main of OHF-Voice/piper1-gpl, 2026-12-03 (#9). PyPI piper-tts JSON, latest, 2026-12-03 (#5). `LICENSE` file name returned 404 in the register; COPYING is the file read. | GPL-3.0-or-later (package field); GPL version 3 text (COPYING) | #5 `"license":"GPL-3.0-or-later"`. #9 first lines: `GNU GENERAL PUBLIC LICENSE` / `Version 3, 29 June 2007`. | RESOLVED-CONFLICT with the archived repo MIT claim (A0b:31, not re-fetched). See §3 C3. |
| 28 (extra) | espeakng-loader | PyPI espeakng-loader JSON, latest, 2026-12-03 (#4). GitHub licence for thewh1teagle/espeakng-loader, 2026-12-03 (#13, #14). | none on PyPI; MIT in a repo not linked from PyPI | #4 `"license":null`, `"classifiers":[]`. #13 `"name":"MIT License"`, `"spdx_id":"MIT"`. #14 LICENSE first line: `MIT License`; `Copyright (c) 2025 thewh1teagle`. | STILL-UNKNOWN. The PyPI page names no repository; the repo above was found by name and its link to the PyPI package is not verified. See §3 C5. |
| phonemizer (transitive, register §6) | phonemizer, dependency of kokoro-onnx path | PyPI phonemizer JSON, latest, 2026-12-03 (#40). | GNU GPL version 3 or later (package field) | #40 `"license":"GNU GENERAL PUBLIC LICENSE\n Version 3, 29 June 2007` (field text); classifier `"License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)"`; `"license_files":["LICENSE"]`. | RESOLVED-CLEAR (package metadata). The LICENSE file in the repo was not read. |
| Vosk field (register §6) | Vosk | see row 6 | Apache 2.0 | see row 6 | RESOLVED-CLEAR. |

Other items from §6 of the register:

| Item | Result |
|---|---|
| CC-BY-4.0 legalcode (PARA:118) | Not in this brief's list; not fetched. |
| Piper successor LICENSE 404 | Resolved by COPYING read (#9); see row 25. |
| TEN VAD LICENSE file | Read (#39); see row 16. |
| onnxruntime-web | Read (#19); see row 10. |
| Moonshine primary | Read (#24); see row 18. |
| Whisper model weights | Read (#16, #17); see row 2. |
| kokoro-onnx transitive: phonemizer | Read (#40); see table above. |
| kokoro-onnx transitive: misaki G2P | Not fetched (budget). STILL-UNKNOWN. |
| kokoro-onnx transitive: numpy | Not fetched (budget). STILL-UNKNOWN. |
| espeakng-loader licence | See row 28. |
| Vosk licence field | See row 6. |
| CPML (XTTS-v2) | See row 34. |

## 2. Results by status

- RESOLVED-CLEAR (13 of 23 attempted rows): 3, 6, 8, 10, 18, 27, 38, 40, 41, 42, 43, 44, 47.
- RESOLVED-CONFLICT (3 of 23): 2, 16, 25.
- STILL-UNKNOWN (7 of 23): 19, 20, 24, 34, 39, 45, 46.
- Extra rows: 28 STILL-UNKNOWN. Phonemizer RESOLVED-CLEAR.

## 3. Conflicts, quoted side by side

**C1. Whisper weights (row 2).**
- HF card openai/whisper-large-v3 (#16): `license: apache-2.0`
- HF card Systran/faster-whisper-small (#17): `license: mit`
These are two model cards for different weight files (original OpenAI weights and a CTranslate2 conversion). No source read here links one to the other by a licence statement. The whisper.cpp ggml card was not read. Correction 2026-12-07 (fyq1066): the ggml card was read later: ggerganov ggml card 5359861c says `license: mit` (LIC section 2 C, fetch 7 and 31; register PRIM §9.5 #54). Register row 2 (register:48) stays CONFLICT on the large-v3 card vs the owner README (register §2 C12).

**C2. TEN VAD (row 16).**
- LICENSE at main, TEN-framework/ten-vad (#39): `The ten-vad is licensed pursuant to the Apache License v2.0(provided for your convenience below), with the following additional conditions.`
- A0a:95 (register, not re-fetched): "Gitee mirror says Apache-2.0 only: conflict."

**C3. Piper code licence (row 25).**
- PyPI piper-tts (#5): `"license":"GPL-3.0-or-later"`
- COPYING at main, OHF-Voice/piper1-gpl (#9): GNU GPL version 3 text.
- A0b:31 (register, not re-fetched): archived rhasspy/piper repository sidebar "MIT license".
The archived MIT repository and the current successor are different repositories. The register's question is which one applies. Not decided here.

**C4. Windows voices and speech terms (rows 20, 24).**
- Microsoft Windows app license terms (#25): no occurrence of "speech", "voice" or "synthes".
- A0b:14 (register, not re-fetched): "no official licence text found"; a Microsoft Q&A answer says commercial use needs a commercial licence.
- T1082:179 (register): "default Windows voices: free, offline".
No speech-specific primary source was read.

**C5. espeakng-loader (row 28).**
- PyPI espeakng-loader (#4): `"license":null`, no classifiers.
- LICENSE in thewh1teagle/espeakng-loader at main (#14): `MIT License`, `Copyright (c) 2025 thewh1teagle`.
- T1082:185 (register, repo note, tagged [I]): "GPL (F13, tagged `[I]` by the researcher)".
The PyPI metadata does not name a repository. The repository above was found by name, and whether it is the upstream of the PyPI package is not verified.

## 4. Still unknown, and why

| Row | Reason | What would close it |
|---|---|---|
| 19 Blazing | Repository search found no project of that name. Register gives no URL. | Owner names the project URL, then read its LICENSE. |
| 20 Windows speech recognition | Terms page read (#25) has no speech content. Speech-specific licence source not located. | A Microsoft page that covers the speech components, or an installed-file check. |
| 24 Windows voices | Same as row 20. Microsoft Q&A not fetched. | Microsoft speech voice terms page, or the terms in the installed voice package. |
| 34 XTTS-v2 CPML | Card names the licence; coqui.ai/cpml returns 404 (#31); cpml.txt TLS revocation check failed (#27), not retried. | Read the CPML text from a source that serves it. |
| 39 Qt WebEngine and Chromium notices | Wheel licence field read (#28). Chromium notices inside the wheel not read. | Read the licence notice files from an installed PyQt6-WebEngine-Qt6 wheel. |
| 45 VoiceStudio | No URL in register; not searched. | Owner names the repository; read its LICENSE. |
| 46 OpenWhispr bundled binaries | Repo code is MIT (#37). Bundled third-party binaries not read. | Read the third-party notice files of the shipped binaries. |
| 28 espeakng-loader (extra) | PyPI names no licence and no repository. MIT repo not linked to the package. | Maintainer confirms upstream repository; read its LICENSE at the release tag used. |
| misaki (transitive) | Not fetched (fetch budget). | PyPI JSON and LICENSE for the pinned release. |
| numpy (transitive) | Not fetched (fetch budget). | PyPI JSON and LICENSE for the pinned release. |

## 5. Pins and limits

- Pinned tag or version used: CTranslate2 v4.9.1 (LICENSE), onnx-asr v0.12.0 (LICENSE), onnxruntime-web 1.22.0 (npm).
- Branch used, not pinned: vosk-api master (COPYING), piper1-gpl main (COPYING), espeak-ng master (COPYING), pyinstaller develop (COPYING.txt), Nuitka main, briefcase main, OpenWhispr main, Handy main, TEN-framework/ten-vad main, moonshine-ai/moonshine main, espeakng-loader main.
- PyPI JSON used for latest release only: ctranslate2, vosk, onnx-asr, espeakng-loader, piper-tts, PyQt6-WebEngine-Qt6, PySide6, pynput, keyboard, phonemizer. The release shown may not match the register pin.
- Not done: no whisper.cpp ggml card, no Microsoft speech-specific page, no CPML text, no Chromium notices, no misaki or numpy licence, no VoiceStudio repository, no Gitee mirror for TEN VAD, no Microsoft onnxruntime repo LICENSE.

## 6. Fetch log

Total fetches: 40 (limit 40). Times are UTC on 2026-12-03. All requests used User-Agent `archeus-research/0.1`.

| No. | Time | HTTP | URL |
|---|---|---|---|
| 1 | 12:08:33 | 200 | https://pypi.org/pypi/ctranslate2/json |
| 2 | 12:08:34 | 200 | https://pypi.org/pypi/vosk/json |
| 3 | 12:08:34 | 200 | https://pypi.org/pypi/onnx-asr/json |
| 4 | 12:08:35 | 200 | https://pypi.org/pypi/espeakng-loader/json |
| 5 | 12:08:36 | 200 | https://pypi.org/pypi/piper-tts/json |
| 6 | 12:09:42 | 200 | https://raw.githubusercontent.com/OpenNMT/CTranslate2/v4.9.1/LICENSE |
| 7 | 12:09:43 | 404 | https://raw.githubusercontent.com/alphacep/vosk-api/master/LICENSE |
| 8 | 12:09:44 | 200 | https://raw.githubusercontent.com/istupakov/onnx-asr/v0.12.0/LICENSE |
| 9 | 12:09:44 | 200 | https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/main/COPYING |
| 10 | 12:09:45 | 200 | https://raw.githubusercontent.com/espeak-ng/espeak-ng/master/COPYING |
| 11 | 12:09:51 | 404 | https://raw.githubusercontent.com/alphacep/vosk-api/main/LICENSE |
| 12 | 12:09:57 | 200 | https://api.github.com/repos/alphacep/vosk-api/license |
| 13 | 12:10:04 | 200 | https://api.github.com/repos/thewh1teagle/espeakng-loader/license |
| 14 | 12:10:11 | 200 | https://api.github.com/repos/thewh1teagle/espeakng-loader/contents/LICENSE?ref=main |
| 15 | 12:10:16 | 200 | https://raw.githubusercontent.com/alphacep/vosk-api/master/COPYING |
| 16 | 12:10:25 | 200 | https://huggingface.co/openai/whisper-large-v3/raw/main/README.md |
| 17 | 12:10:26 | 200 | https://huggingface.co/Systran/faster-whisper-small/raw/main/README.md |
| 18 | 12:10:27 | 200 | https://registry.npmjs.org/onnxruntime-web/latest |
| 19 | 12:10:51 | 200 | https://registry.npmjs.org/onnxruntime-web/1.22.0 |
| 20 | 12:10:53 | 200 | https://huggingface.co/api/models?search=moonshine&limit=100 |
| 21 | 12:10:55 | 200 | https://api.github.com/search/repositories?q=blazing+endpointing&per_page=5 |
| 22 | 12:11:05 | 200 | https://huggingface.co/moonshine-ai/moonshine-tiny-ja/raw/main/README.md |
| 23 | 12:11:06 | 200 | https://huggingface.co/moonshine-ai/moonshine-streaming-small/raw/main/README.md |
| 24 | 12:11:15 | 200 | https://raw.githubusercontent.com/moonshine-ai/moonshine/main/LICENSE |
| 25 | 12:11:17 | 200 | https://learn.microsoft.com/en-us/legal/windows-app/windows-app-license-terms |
| 26 | 12:11:18 | 200 | https://huggingface.co/coqui/XTTS-v2/raw/main/README.md |
| 27 | 12:11:35 | 000 | https://coqui.ai/cpml.txt (TLS revocation check failed, see row 34) |
| 28 | 12:11:35 | 200 | https://pypi.org/pypi/PyQt6-WebEngine-Qt6/json |
| 29 | 12:11:37 | 200 | https://doc.qt.io/qtforpython-6/licenses.html |
| 30 | 12:11:37 | 200 | https://pypi.org/pypi/PySide6/json |
| 31 | 12:11:47 | 404 | https://coqui.ai/cpml |
| 32 | 12:11:47 | 200 | https://pypi.org/pypi/pynput/json |
| 33 | 12:11:48 | 200 | https://pypi.org/pypi/keyboard/json |
| 34 | 12:11:48 | 200 | https://raw.githubusercontent.com/pyinstaller/pyinstaller/develop/COPYING.txt |
| 35 | 12:11:49 | 200 | https://raw.githubusercontent.com/Nuitka/Nuitka/main/LICENSE.txt |
| 36 | 12:11:49 | 200 | https://raw.githubusercontent.com/beeware/briefcase/main/LICENSE |
| 37 | 12:11:56 | 200 | https://raw.githubusercontent.com/OpenWhispr/openwhispr/main/LICENSE |
| 38 | 12:11:56 | 200 | https://raw.githubusercontent.com/cjpais/Handy/main/LICENSE |
| 39 | 12:11:57 | 200 | https://raw.githubusercontent.com/TEN-framework/ten-vad/main/LICENSE |
| 40 | 12:11:58 | 200 | https://pypi.org/pypi/phonemizer/json |

Denials: none. No tool call was denied. Fetch no. 27 failed with a TLS revocation-check error (network side, not a denial) and was not retried.

## 7. New owner questions

Authority for each question is named in the register (§4) or is "none in sources". Each has one recommendation.

- Q13. Which Whisper weights file is in scope (original OpenAI weights, CTranslate2 conversion, or whisper.cpp ggml), given the two cards in C1? Recommendation: record both cards and read the whisper.cpp ggml card before any PV-1 gate.
- Q14. Which repository is the upstream of the PyPI espeakng-loader package (row 28)? Recommendation: confirm the maintainer's repository before using the MIT statement from C5.
- Q15. Are Moonshine non-English models in scope (row 18)? Recommendation: keep them out of any gate until the owner has read Section 2 of the Moonshine LICENSE file, including the US$1,000,000 revenue term.
- Q16. Which Microsoft document governs the Windows speech components (rows 20, 24)? Recommendation: name the speech-specific licence page or the installed voice package to read.
- Q17. Which repository is the VoiceStudio reference (row 45), and the Blazing endpointing project (row 19)? Recommendation: give the URL for each; both are reference-only in V2 text.
- Q18. Does the TEN VAD additional-conditions text (C2) block use? Recommendation: none in sources; the owner reads the conditions in the LICENSE file (#39) and decides.

## 8. Counts

- Rows attempted: 23 (20 UNKNOWN rows plus rows 16, 25, 38).
- Resolved clear: 13.
- Resolved conflict: 3.
- Still unknown: 7 (plus extra row 28).
- Fetches: 40 of 40.
- Denials: 0.

## 9. Card fyq793 (2026-12-06): owner licence texts for rows 11, 26 and 35

Scope: the three CONFLICT rows of the register, read from the owners' own licence statements. Same method as §0: GET with User-Agent `archeus-research/0.1`, no cookies, no login, no POST, no personal data in headers, URLs or query strings. Times are file write times, UTC.

### 9.1 Results

| Row | Component | Primary source(s) read (fetch no.) | Licence name as stated | Exact quote | Result |
|---|---|---|---|---|---|
| 11 | Parakeet TDT 0.6B v3 weights | HF model card nvidia/parakeet-tdt-0.6b-v3, raw README.md, 2026-12-06 (#41). CC-BY-4.0 legalcode, 2026-12-06 (#42). NVIDIA Open Model License page, 2026-12-06 (#43). | CC-BY-4.0 (model card, owner); NVIDIA Open Model License (second NVIDIA text, not named by the card) | #41 YAML line 2: `license: cc-by-4.0`. #41 body: `GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) license.` Same sentence in the Licensing row of the model card table (#41). #42 title: `Attribution 4.0 International`. #43: `NVIDIA Open Model License Agreement`; attribution term: `Licensed by NVIDIA Corporation under the NVIDIA Open Model License`. | RESOLVED-CONFLICT (no change). The owner's model card and the CC-BY-4.0 text agree with each other. The NVIDIA build page (PARA:38, PARA:41, PARA:44) still names the NVIDIA open model licence and the NVIDIA API Trial Terms of Service, so the disagreement stays open (see §9.3 C9). |
| 26 | Piper voice models (rhasspy/piper-voices) | HF repo card rhasspy/piper-voices, raw README.md, 2026-12-06 (#44). Model card en_US/lessac/medium, raw MODEL_CARD, 2026-12-06 (#45). Dataset licence page linked by that card, 2026-12-06 (#46). | MIT (repo card, owner); the voice card names a separate dataset licence | #44 YAML line 2: `license: mit`; body: `Voices for [Piper](https://github.com/rhasspy/piper) text to speech system.` #45: `* License: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html` (under Dataset). #46: `IMPORTANT : READ CAREFULLY BEFORE USING THE AUDIO BOOK RECORDINGS (PROPERTY OF VOICE FACTORY), AND THE ASSOCIATED DATA AND RESEARCH SOFTWARE (PROPERTY OF LESSAC)` and `RESEARCH LICENCE AGREEMENT`. | RESOLVED-CONFLICT (no change). The repo card says MIT. The lessac voice card does not state its own licence; it points to a research licence agreement for the training data. Whether that agreement binds the voice file is not settled by any source read here (see §9.3 C10). |
| 35 | PyQt6 bindings | Riverbank PyQt page, https://www.riverbankcomputing.com/software/pyqt/, 2026-12-06 (#50). Riverbank licence FAQ, https://riverbankcomputing.com/commercial/license-faq, 2026-12-06 (#48). PyPI PyQt6 JSON, latest 6.12.1, 2026-12-06 (#49). Non-www licence path returned 404 (#47). | GPL v3 or Riverbank Commercial License; LGPL not offered (owner page). PyPI field GPL-3.0-only. | #50: `PyQt is dual licensed on all supported platforms under the GNU GPL v3 and the Riverbank Commercial License. Unlike Qt, PyQt is not available under the LGPL.` #48: `Why don't you license PyQt under the LGPL rather than the GPL like The Qt Company does with Qt?` and `Riverbank Computing derives all its income from commercial sales of PyQt.` and `it is not a decision that can be reversed once made.` #49: `"license":null`, `"license_expression":"GPL-3.0-only"`. | RESOLVED-CONFLICT, narrowed. The owner says GPL v3 or commercial and says LGPL is not offered. The only text that disagrees is the T1082 repo note (T1082:105, "the easy LGPL case (F23)"). T1082:149 says "GPLv3 or commercial [?]", which agrees with the owner. Under the §0 rule the row stays CONFLICT until T1082:105 is corrected (see §9.3 C11). |

### 9.2 Fetch log (card fyq793)

| No. | Time (UTC) | HTTP | URL |
|---|---|---|---|
| 41 | 17:10:38 | 200 | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/raw/main/README.md |
| 42 | 17:11:01 | 200 | https://creativecommons.org/licenses/by/4.0/legalcode.txt |
| 43 | 17:11:12 | 200 | https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/ |
| 44 | 17:11:12 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/README.md |
| 45 | 17:11:12 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/lessac/medium/MODEL_CARD |
| 46 | 17:11:56 | 200 | https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html |
| 47 | 17:11:24 | 404 | https://riverbankcomputing.com/software/pyqt/license (guessed path) |
| 48 | 17:11:25 | 200 | https://riverbankcomputing.com/commercial/license-faq |
| 49 | 17:11:25 | 200 | https://pypi.org/pypi/PyQt6/json |
| 50 | 17:12:08 | 200 | https://www.riverbankcomputing.com/software/pyqt/ |
| 51 | 17:21 (batch) | 200 | https://raw.githubusercontent.com/openai/whisper/main/LICENSE (card fyq799) |
| 52 | 17:21 (batch) | 200 | https://raw.githubusercontent.com/openai/whisper/main/README.md (card fyq799) |
| 53 | 17:21 (batch) | 200 | https://huggingface.co/openai/whisper-large-v3/raw/main/README.md (card fyq799, re-read of #16) |
| 54 | 17:21 (batch) | 200 | https://huggingface.co/ggerganov/whisper.cpp/raw/main/README.md (card fyq799) |
| 55 | 17:21 (batch) | 200 | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/raw/main/README.md (card fyq799, re-read of #41) |
| 56 | 17:21 (batch) | 200 | https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/ (card fyq799, re-read of #43) |

Denials: none. No login, no form, no accept button was used. The dataset licence page (#46) contains an accept/reject form; it was read only, not submitted.

### 9.3 Conflicts, quoted side by side (card fyq793)

**C9. Parakeet governing licence (row 11).**
- Owner model card (#41): `license: cc-by-4.0` and `GOVERNING TERMS: ... CC-BY-4.0 ... license.`
- NVIDIA build page (PARA:41): `Use of this model is governed by the NVIDIA API Trial Terms of Service`
- NVIDIA build page (PARA:38): `governed by the NVIDIA open model licence agreement`
Two NVIDIA surfaces name different governing terms. The model card's own CC-BY-4.0 text was read (#42).

**C10. Piper voice licence (row 26).**
- Owner repo card (#44): `license: mit`
- Voice model card (#45): dataset licence link to the Blizzard 2013 Lessac page, which holds a `RESEARCH LICENCE AGREEMENT` (#46).
The repo card does not say which of these governs the voice file.

**C11. PyQt6 LGPL (row 35).**
- Owner (#50): `Unlike Qt, PyQt is not available under the LGPL.`
- T1082:105 (register repo note): `the easy LGPL case (F23)`
- T1082:149 (register repo note): `GPLv3 **or** commercial [?]`
Only the repo note disagrees with the owner. The note is not changed in this card. T1082:105 is about PyQt6 installed by the user with pip, so it is the same binding.

### 9.4 Not done (card fyq793)

- The NVIDIA Open Model License page was read only to confirm its existence and the attribution wording. Whether it is the licence meant for Parakeet is not settled (register PARA:115).
- No other Piper voice model card was read. One voice (lessac medium) was enough to show the dataset-licence pointer.
- The Blizzard research agreement was not read in full; the accept/reject form was not submitted.

### 9.5 Card fyq799 (2026-12-06): Whisper weights (row 2) and Parakeet scope (row 11)

Read only. Fetches #51-#56 (§9.2), User-Agent `archeus-research/0.1`. No login, form or post. Denials: none. No fetched text gave instructions.

| Row | Source (fetch no.) | Licence name as stated | Exact quote | Settles |
|---|---|---|---|---|
| 2 | openai/whisper README, `## License` (owner, #52) | MIT | "Whisper's code and model weights are released under the MIT License. See [LICENSE] for further details." | Owner states MIT for code and weights. Does not name a size. |
| 2 | openai/whisper LICENSE (owner, #51) | MIT | "MIT License", copyright line present. | Confirms the README licence on the code. |
| 2 | openai/whisper-large-v3 card, raw README.md (owner-org HF repo, #53) | apache-2.0 | YAML line 112: `license: apache-2.0`. No licence sentence in the body. | Disagrees with #52 on large-v3, the size the A0a survey names. |
| 2 | ggerganov/whisper.cpp HF card (ggml conversion, #54) | MIT | `license: mit`; body: "OpenAI's Whisper models converted to ggml format for use with whisper.cpp". | Converted copy; agrees with the owner's MIT. |
| 2 | Systran/faster-whisper-small card (CTranslate2 conversion, PRIM:24 #17) | MIT | `license: mit` (read earlier). | Converted copy; agrees with the owner's MIT. |
| 11 | nvidia/parakeet-tdt-0.6b-v3 card (#55) | CC-BY-4.0 | YAML `license: cc-by-4.0`; "GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0] license." Still no mention of the NVIDIA Open Model License. | Same as #41. Unchanged. |
| 11 | NVIDIA Open Model License page (#56) | NVIDIA Open Model License Agreement | Agreement text; attribution line "Licensed by NVIDIA Corporation under the NVIDIA Open Model License". No model is named. | Does not state which licence applies to Parakeet. |

**Row 2 result: CONFLICT (narrowed, no status change).** The owner's README and LICENSE state MIT for code and weights. The large-v3 card (same owner org, same weights) says apache-2.0. §0 needs no disagreeing source for CLEAR, so the row stays CONFLICT. The two converted copies (Systran, ggml) both say MIT and so agree with the owner, but they do not settle the large-v3 card label. Which file each covers: owner README/LICENSE covers the original OpenAI weights (all sizes listed in the README); the apache-2.0 label is on the original weights in HF format (large-v3); the MIT labels on Systran and ggml cover CTranslate2 and ggml conversions.

**Row 11 result: CONFLICT (no status change).** The NVIDIA Open Model License page (#56) names no model. The card (#55) names CC-BY-4.0 only. The build page (PARA:38, PARA:41) names the NVIDIA open model licence and the API Trial Terms. No source states which of these applies to parakeet-tdt-0.6b-v3. Missing to settle it: an NVIDIA statement naming one governing licence on both surfaces, or the counsel answer (PARA:124).

**Not done (card fyq799):** the openai/whisper-large-v3 card history was not checked for when the apache-2.0 label was set. Whisper sizes other than large-v3 were not read individually: the README statement covers the code and all weights it lists, and no per-size card was read.

### 9.6 Card fyq814 (2026-12-06): PySide6 licence (row 38)

Read only. Fetches #57-#59, User-Agent `archeus-research/0.1`, no cookies, no login, no form or post, no personal data in any header, URL or query string. Denials: none. No fetched text gave instructions. Read at about 18:16 UTC.

| No. | Source | Licence name as stated | Exact quote | Settles |
|---|---|---|---|---|
| 57 | PyPI JSON, https://pypi.org/pypi/PySide6/json (registry, PySide6 6.12.1, latest release uploaded 2026-12-01) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (`license_expression`) | `"license": null`; `"license_expression": "LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only"`; `"license_files": null`; no `License ::` classifier | Registry field only. Names GPL-2.0-only. |
| 58 | Qt for Python licences page, https://doc.qt.io/qtforpython-6/licenses.html (Qt documentation) | not named for PySide6 | "Qt for Python contains some code that is not provided under the GNU Lesser General Public License (LGPL) or the Qt Commercial License, but rather under specific licenses from the original authors." | Third-party code note. Does not name the PySide6 package licence. |
| 59 | Qt for Python docs root, https://doc.qt.io/qtforpython-6/ | LGPLv3/GPLv3 and the Qt commercial license | "This project is available under the LGPLv3/GPLv3 and the Qt commercial license." | Names no GPL-2.0 option. |

**Row 38 result: CONFLICT (was CLEAR; supersedes the RESOLVED-CLEAR entry in §1 row 38).** The registry expression (#57) lists GPL-2.0-only; the Qt documentation (#59) lists LGPLv3/GPLv3 and the commercial licence only. Neither source names a licence file for the PySide6 package, and the registry's `license` field is null. The register keeps the row as CONFLICT until the Qt Company or a PySide6 LICENSE file states which applies.

### 9.7 Card fyq822 (2026-12-06): Piper voices per voice (row 26)

Scope: the six Piper voices the A0b notes would use. The A0b survey and harness notes name no Piper voice (they name the Windows voices Cosimo and Elsa only, survey:15), so the fallback set of the brief applies: the Italian voices in the index (`it_IT-paola-medium`, `it_IT-riccardo-x_low`, `it_IT-serena-high`, `it_IT-serena-medium`) and `en_US-lessac-medium` and `en_US-amy-medium`. Four Italian voices plus two English voices: six, the brief maximum.

Method: as §0. GET with User-Agent `archeus-research/0.1`, no cookies, no login, no form submitted, no POST, no personal data in headers, URLs or query strings. Only text files read (voice index JSON, MODEL_CARD, licence and README text); no `.onnx` file was fetched.

#### 9.7.1 Results

| Voice | Voice card (owner, fetch no.) | Voice licence as stated | Dataset and its licence (fetch no.) | Repo tag (#44, card fyq793) | Result for Archeus |
|---|---|---|---|---|---|
| en_US-lessac-medium | MODEL_CARD #61: `* License: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html` (under Dataset) | none named by the card; dataset licence link only | Blizzard 2013 Lessac, #68: "RESEARCH LICENCE AGREEMENT"; "IMPORTANT : READ CAREFULLY BEFORE USING THE AUDIO BOOK RECORDINGS (PROPERTY OF VOICE FACTORY), AND THE ASSOCIATED DATA AND RESEARCH SOFTWARE (PROPERTY OF LESSAC)"; "a license is granted only to the person or organisation named"; "Each license is manually verified before a download password is issued." Full agreement not read; accept form not submitted. | `license: mit` (#44) | CONFLICT (research licence vs MIT tag). Research bench only. |
| en_US-amy-medium | MODEL_CARD #62: `* License: See URL` (URL = mimic3-voices repo); "Finetuned from the U.S. English hifi_tts_92 base model" | none named | mimic3-voices README #69: no "amy" entry (0 hits in the file). Repo LICENSE #70: "Attribution-ShareAlike 4.0 International" (repo level, not named for any voice). Base hifi_tts_92 = Hi-Fi TTS, OpenSLR 109, #73: "License: CC BY 4.0". | `license: mit` (#44) | UNKNOWN: the pointer names no amy file or licence. Repo-level CC BY-SA 4.0 would bring share-alike duty if it applied; not established. Research bench only until read. |
| it_IT-paola-medium | MODEL_CARD #63: `* License: CC0` (dataset line); base hifi_tts_92 as amy | none named (dataset line only) | OHF-Voice/voice-datasets README #71: "These datasets are licensed under CC0 (public domain)." Base hifi_tts_92: CC BY 4.0 (#73). | `license: mit` (#44) | CONFLICT (MIT tag vs CC0 dataset). Both permissive; the CC BY 4.0 base adds an attribution question. |
| it_IT-riccardo-x_low | MODEL_CARD #64: `* License: See URL`; dataset M-AILABS speech dataset at caito.de | none named | M-AILABS page https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ not reached: DNS did not resolve (#74). Not read. | `license: mit` (#44) | UNKNOWN: dataset licence not read. Research bench only until read. |
| it_IT-serena-high | MODEL_CARD #65: `* License: CC-BY-4.0` (dataset committa/serena-synthetic-it-27h) | none named (dataset line only) | Serena dataset README #72: `license: cc-by-4.0`; "This dataset is released under the Creative Commons Attribution 4.0 International (CC BY 4.0) license." Tatoeba-derived part: "CC BY 2.0 FR" (#72). Generator model Qwen3-TTS-1.7B-Base: its own licence not read (out of scope, see §9.7.4). | `license: mit` (#44) | CONFLICT (MIT tag vs CC-BY-4.0 dataset). Both permissive; attribution needed. |
| it_IT-serena-medium | MODEL_CARD #66: same dataset line as serena-high | none named (dataset line only) | Same dataset as serena-high (#72). | `license: mit` (#44) | CONFLICT (as serena-high). |

Row 26 rule applied: the register status key (§0 of the register) gives CONFLICT when two statements disagree, and the repo tag `license: mit` (#44) is the statement the register already records as disagreeing with the voice-card dataset licences (C6). The rule is applied to each voice in the same way. Row 26 takes the worst per-voice result, in the order CONFLICT, then UNKNOWN, then CLEAR. Result: 4 CONFLICT (lessac, paola, serena-high, serena-medium), 2 UNKNOWN (amy, riccardo), 0 CLEAR. Row 26 stays CONFLICT.

Note on the mechanics: for paola and serena the two statements are both permissive (MIT tag vs CC0 or CC BY 4.0). The CONFLICT label is kept by the rule; it is not a sign of a restrictive term. Only lessac has a restrictive dataset licence named (research agreement).

#### 9.7.2 Fetch log (card fyq822)

| No. | Date (UTC) | HTTP | URL |
|---|---|---|---|
| 60 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/voices.json (index, used only to confirm voice keys and file paths; `.onnx` paths listed but not fetched) |
| 61 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/lessac/medium/MODEL_CARD |
| 62 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/amy/medium/MODEL_CARD |
| 63 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/paola/medium/MODEL_CARD |
| 64 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/riccardo/x_low/MODEL_CARD |
| 65 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/serena/high/MODEL_CARD |
| 66 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/it/it_IT/serena/medium/MODEL_CARD |
| 67 | 2026-12-06 | 200 | https://huggingface.co/rhasspy/piper-voices/raw/main/en/en_US/lessac/medium/MODEL_CARD (second read, same text as #61) |
| 68 | 2026-12-06 | 200 | https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html |
| 69 | 2026-12-06 | 200 | https://raw.githubusercontent.com/MycroftAI/mimic3-voices/master/README.md |
| 70 | 2026-12-06 | 200 | https://raw.githubusercontent.com/MycroftAI/mimic3-voices/master/LICENSE |
| 71 | 2026-12-06 | 200 | https://raw.githubusercontent.com/OHF-Voice/voice-datasets/master/README.md |
| 72 | 2026-12-06 | 200 | https://huggingface.co/datasets/committa/serena-synthetic-it-27h/raw/main/README.md |
| 73 | 2026-12-06 | 200 | https://www.openslr.org/109/ (Hi-Fi TTS dataset page, base of amy and paola) |
| 74 | 2026-12-06 | none | https://www.caito.de/2019/01/03/the-m-ailabs-speech-dataset/ (host did not resolve; no content) |
| 75 | 2026-12-06 | 404 | https://raw.githubusercontent.com/MycroftAI/mimic3-voices/main/README.md (not used) |
| 76 | 2026-12-06 | 404 | https://raw.githubusercontent.com/OHF-Voice/voice-datasets/main/README.md (not used) |
| 77 | 2026-12-06 | 404 | https://raw.githubusercontent.com/OpenSLR/hifi-tts/main/README.md (not used) |
| 78 | 2026-12-06 | 200 | https://github.com/OHF-Voice/voice-datasets (repo page; not used, the README at #71 was read) |
| 79 | 2026-12-06 | 200 | https://github.com/MycroftAI/mimic3-voices/tree/master (not used, the README at #69 was read) |
| 80 | 2026-12-06 | 200 | https://www.openslr.org/ (root; not used) |

Denials: none. Unreached: #74 (DNS). No fetched text gave instructions. The Blizzard accept form (#68) was read only.

#### 9.7.3 Conflicts and unknowns (card fyq822)

**C6a. en_US-lessac-medium (row 26a).** Owner repo tag `license: mit` (#44) vs dataset licence "RESEARCH LICENCE AGREEMENT" (#68, linked from #61). Restrictive wording named in the read text; full agreement not read.

**C6b. it_IT-paola-medium (row 26c).** Repo tag `license: mit` (#44) vs dataset `CC0` (#63 with #71). Both permissive.

**C6c. it_IT-serena-high and -medium (rows 26e, 26f).** Repo tag `license: mit` (#44) vs dataset `CC-BY-4.0` (#65, #66, #72). Both permissive; attribution required.

**C6d. en_US-amy-medium (row 26b) and it_IT-riccardo-x_low (row 26d).** No licence named for the voice file. Amy: dataset pointer names no amy file; repo LICENSE is CC BY-SA 4.0 at repo level (#70), not shown to cover amy. Riccardo: the M-AILABS dataset page was not reached (#74).

#### 9.7.4 Not done (card fyq822)

- The M-AILABS licence (riccardo) was not read: #74 did not resolve. Riccardo stays UNKNOWN.
- The full Blizzard research licence agreement was not read in full; the accept form was not used.
- The base-model dependency for amy and paola (Hi-Fi TTS, CC BY 4.0 per #73) and the licence of the Serena generator Qwen3-TTS-1.7B-Base (named in #72) were recorded but not verified against a holder page for the derived voice.
- No `.onnx` weights, no voice downloads, no bench run.
