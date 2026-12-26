# V2 A0a licence evidence (card fyq1063)

Date: 2026-12-07. Base: commit bf7c62f9 (staging head). Branch pv20-fyq1063.
Scope: read the licence at the pinned revision of each A0a item, for the owner's licence gate (Q-A0a-8, r59:15; run sheet E14, `2026-12-v2-a0a-owner-run-sheet.md:36`). Docs only. No code, no test run, no model download (the weights were not fetched; only README cards, LICENSE files and API metadata were read).

Not legal advice. The register (`2026-12-v2-licence-register.md`, §0) says the same. The facts below are what the pages say; the rulings are the owner's.

## 1. Fetch log

User-Agent `archeus-research/0.1` on every request. No cookies, no login, no form. Read only. Status code from curl.

| # | HTTP | URL | Revision in URL | Read for |
|---|---|---|---|---|
| 1 | 200 | https://huggingface.co/Systran/faster-whisper-small/raw/536b0662742c02347bc0e980a01041f333bce120/README.md | pinned (536b0662) | row A, card YAML and conversion note |
| 2 | 200 | https://huggingface.co/Systran/faster-whisper-base/raw/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/README.md | pinned (ebe41f70) | row B |
| 3 | 200 | https://huggingface.co/Systran/faster-whisper-small/raw/536b0662742c02347bc0e980a01041f333bce120/config.json | pinned | revision existence only, not a licence source |
| 4 | 200 | https://huggingface.co/Systran/faster-whisper-base/raw/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/config.json | pinned | revision existence only |
| 5 | 404 | https://huggingface.co/Systran/faster-whisper-small/raw/536b0662742c02347bc0e980a01041f333bce120/LICENSE | pinned | no LICENSE file at that revision ("Entry not found") |
| 6 | 404 | https://huggingface.co/Systran/faster-whisper-base/raw/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66/LICENSE | pinned | no LICENSE file at that revision |
| 7 | 200 | https://huggingface.co/ggerganov/whisper.cpp/raw/5359861c739e955e79d9a303bcbc70fb988958b1/README.md | pinned (5359861c) | row C, card YAML |
| 8 | 404 | https://huggingface.co/ggerganov/whisper.cpp/raw/5359861c739e955e79d9a303bcbc70fb988958b1/LICENSE | pinned | no LICENSE file at that revision |
| 9 | 200 | https://huggingface.co/openai/whisper-small/raw/973afd24965f72e36ca33b3055d56a652f456b4d/README.md | pinned (973afd24) | row D1, card YAML |
| 10 | 404 | https://huggingface.co/openai/whisper-small/raw/973afd24965f72e36ca33b3055d56a652f456b4d/LICENSE | pinned | no LICENSE file at that revision |
| 11 | 200 | https://huggingface.co/openai/whisper-base/raw/e37978b90ca9030d5170a5c07aadb050351a65bb/README.md | pinned (e37978b9) | row D2, card YAML |
| 12 | 404 | https://huggingface.co/openai/whisper-base/raw/e37978b90ca9030d5170a5c07aadb050351a65bb/LICENSE | pinned | no LICENSE file at that revision |
| 13 | 200 | https://huggingface.co/openai/whisper-large-v3/raw/06f233fe06e710322aca913c1bc4249a0d71fce1/README.md | pinned (06f233fe) | row D3, card YAML (re-read of PRIM #16) |
| 14 | 404 | https://huggingface.co/openai/whisper-large-v3/raw/06f233fe06e710322aca913c1bc4249a0d71fce1/LICENSE | pinned | no LICENSE file at that revision |
| 15 | 200 | https://raw.githubusercontent.com/openai/whisper/v20250625/LICENSE | tag v20250625 | row D4 (OpenAI code and weights) |
| 16 | 200 | https://raw.githubusercontent.com/openai/whisper/v20250625/README.md | tag v20250625 | row D4, `## License` sentence |
| 17 | 200 | https://raw.githubusercontent.com/openai/whisper/main/LICENSE | branch main, head 86098128 at read | same text as 15; kept for the PRIM cross-check |
| 18 | 200 | https://raw.githubusercontent.com/openai/whisper/main/README.md | branch main | same sentence as 16 |
| 19 | 200 | https://raw.githubusercontent.com/SYSTRAN/faster-whisper/v1.2.1/LICENSE | tag v1.2.1 | row E (faster-whisper) |
| 20 | 200 | https://raw.githubusercontent.com/SYSTRAN/faster-whisper/master/LICENSE | branch master | cross-check only |
| 21 | 200 | https://raw.githubusercontent.com/OpenNMT/CTranslate2/v4.9.2/LICENSE | tag v4.9.2 | row F (the pinned file version) |
| 22 | 200 | https://raw.githubusercontent.com/OpenNMT/CTranslate2/v4.9.1/LICENSE | tag v4.9.1 | row F (register version) |
| 23 | 200 | https://raw.githubusercontent.com/ggml-org/whisper.cpp/v1.9.6/LICENSE | tag v1.9.6 | row G (whisper.cpp) |
| 24 | 200 | https://raw.githubusercontent.com/ggml-org/whisper.cpp/v1.9.6/models/README.md | tag v1.9.6 | row C, how the ggml models are made |
| 25 | 200 | https://raw.githubusercontent.com/ggerganov/whisper.cpp/master/LICENSE | branch master (old owner path, redirects) | cross-check only |
| 26 | 200 | https://www.openslr.org/12 | none (web page) | row H1 (LibriSpeech licence field) |
| 27 | 200 | https://huggingface.co/datasets/google/fleurs/raw/main/README.md | branch main | row H2 (FLEURS YAML and prose) |
| 28 | 200 | https://huggingface.co/datasets/google/fleurs/raw/70bb2e84b976b7e960aa89f1c648e09c59f894dd/README.md | pinned (70bb2e84) | row H2, same card at the head sha |
| 29 | 404 | https://huggingface.co/datasets/google/fleurs/raw/70bb2e84b976b7e960aa89f1c648e09c59f894dd/LICENSE | pinned | no LICENSE file |
| 30 | 200 | https://zenodo.org/api/records/1227121 | record 1227121 (no version id read) | row H3 (DEMAND licence id) |
| 31 | 200 | https://huggingface.co/api/models/ggerganov/whisper.cpp | API | sha 5359861c confirmed, card `license: mit` |
| 32 | 200 | https://huggingface.co/api/models/Systran/faster-whisper-small | API | sha 536b0662 confirmed, `license: mit` |
| 33 | 200 | https://huggingface.co/api/models/Systran/faster-whisper-base | API | sha ebe41f70 confirmed, `license: mit` |
| 34 | 200 | https://huggingface.co/api/models/openai/whisper-small | API | sha 973afd24 confirmed, `license: apache-2.0` |
| 35 | 200 | https://huggingface.co/api/models/openai/whisper-base | API | sha e37978b9 confirmed, `license: apache-2.0` |
| 36 | 200 | https://huggingface.co/api/models/openai/whisper-large-v3 | API | sha 06f233fe confirmed, `license: apache-2.0` |
| 37 | 200 | https://huggingface.co/api/datasets/google/fleurs | API | sha 70bb2e84; tag `license:cc-by-4.0` |
| 38 | 200 | https://api.github.com/repos/openai/whisper/tags | API | tag v20250625 exists (newest listed) |
| 39 | 200 | https://api.github.com/repos/ggml-org/whisper.cpp/tags | API | tag v1.9.6 exists |
| 40 | 200 | https://api.github.com/repos/openai/whisper/commits/main | API | head sha 86098128 |
| 41 | 200 | https://api.github.com/repos/ggml-org/whisper.cpp/commits/master | API | head sha 140136ef (not used as a pin) |

Deviations from "raw LICENSE files only": items 1, 7, 9, 11, 13, 27, 28 are README raw reads (the card licence field is in the README YAML; there is no other raw licence file). Items 31 to 41 are JSON API reads (metadata and sha lookup). Item 30 is the Zenodo API. Item 26 is an HTML page. Items 3, 4 only confirm that the pinned revision exists. Items 17, 18, 20, 25 are branch reads kept as cross-checks, not as pins.

Not read: the LibriSpeech archive LICENSE, DEMAND.pdf, the CC BY 4.0 legal text, the Apache-2.0 legal text, any `NOTICE` file. None was in the fetched set.

## 2. Evidence per item

"Register" = `2026-12-v2-licence-register.md` (row number given). "Attribution" = text the licence requires, quoted from the licence page read, or UNKNOWN. "A0a use" = local benchmark on this PC, no redistribution. The A0a folder is local and untracked (Q-A0a-7).

| Item | URL read (revision) | Licence text found | Matches register? | Attribution required | Allows A0a use? |
|---|---|---|---|---|---|
| A. faster-whisper-small int8 (Systran, 536b0662) | fetch 1, 5, 32 | card YAML `license: mit`. No LICENSE file at revision (404). Card names the source: "conversion of openai/whisper-small". Command: `ct2-transformers-converter ... --quantization float16` | Row 2: CONFLICT stays. The MIT label is the converted copy only; it does not name the upstream licence | UNKNOWN: the card carries no copyright holder. MIT copy notice would be OpenAI's (see row D4) if the MIT view is applied | Yes for a local run. Not a shipping choice (row 2) |
| B. faster-whisper-base int8 (Systran, ebe41f70) | fetch 2, 6, 33 | card YAML `license: mit`. No LICENSE at revision (404). Source named: openai/whisper-base. Same float16 command | As A | As A | As A |
| C. whisper.cpp ggml-base.bin (ggerganov, 5359861c) | fetch 7, 8, 31, 24 | card YAML `license: mit`; body "OpenAI's Whisper models converted to ggml format". No LICENSE at revision (404). Model-making README (tag v1.9.6): converts from the PyTorch checkpoint with `convert-pt-to-ggml.py` | Row 2: consistent with register (ggml card was "not fetched" in PRIM; now read) | UNKNOWN from the card; no copyright holder on the card | Yes for a local run |
| D1. openai/whisper-small (973afd24), upstream of A | fetch 9, 10, 34 | `license: apache-2.0` (YAML). No LICENSE at revision (404). No licence sentence in the body | Not in register. New: register row 2 names only large-v3 | UNKNOWN (no LICENSE file, no holder on the card) | Yes for a local run, under Apache-2.0 terms (see §3) |
| D2. openai/whisper-base (e37978b9), upstream of B | fetch 11, 12, 35 | `license: apache-2.0`. No LICENSE at revision (404) | Not in register (new) | UNKNOWN as D1 | As D1 |
| D3. openai/whisper-large-v3 (06f233fe) | fetch 13, 14, 36 | `license: apache-2.0`, YAML line 112. No LICENSE at revision (404). Matches PRIM #16 and #53 | Row 2: yes, matches | UNKNOWN as D1 | As D1 (A0a does not download large-v3) |
| D4. OpenAI Whisper code and weights (tag v20250625) | fetch 15, 16 (and 17, 18 on main) | LICENSE: "MIT License" / "Copyright (c) 2022 OpenAI" (full MIT text). README `## License`: "Whisper's code and model weights are released under the MIT License." | Row 2: yes, matches (PRIM #51, #52) | MIT: "The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software." Holder line: "Copyright (c) 2022 OpenAI" | Yes for a local run. Notice must travel with any copy |
| E. faster-whisper 1.2.1 (tag v1.2.1) | fetch 19 (20 on master) | LICENSE: "MIT License", "Copyright (c) 2023 SYSTRAN" (full MIT text). Same text on master | Row 1: yes, matches (register cites the PyPI field only; LICENSE now read) | MIT copy notice: "Copyright (c) 2023 SYSTRAN" plus the permission notice | Yes |
| F. CTranslate2 4.9.2 (tag v4.9.2); 4.9.1 (tag v4.9.1) | fetch 21, 22 | LICENSE at both tags: "MIT License", "Copyright (c) 2018-     SYSTRAN." (full MIT text) | Row 3: yes, matches. Register names 4.9.1; the pinned file is 4.9.2 (A0a results :146). 4.9.2 now read | MIT copy notice: "Copyright (c) 2018-     SYSTRAN." (spacing as in file) plus the permission notice | Yes |
| G. whisper.cpp code (tag v1.9.6; branch master) | fetch 23, 25 | LICENSE: "MIT License", "Copyright (c) 2023-2026 The ggml authors" (full MIT text). Identical at master | Row 4: yes, matches. Register cites "MIT (GitHub page)"; LICENSE now read | MIT copy notice: "Copyright (c) 2023-2026 The ggml authors" | Yes |
| H1. LibriSpeech (OpenSLR SLR12) | fetch 26 (page only) | Page field: "License: CC BY 4.0" | Not in register (new row needed) | UNKNOWN from the page. Plan per `2026-12-v2-a0a-clip-sources.md` §1.10 (CC BY 4.0 credit): cited, not read here | Yes for a local run; no redistribution planned |
| H2. FLEURS (google/fleurs; main 70bb2e84) | fetch 27, 28, 37 | YAML `license: cc-by-4.0` (also in HF API tags). Prose: "All datasets are licensed under the Creative Commons license (CC-BY)" (no version in the prose) | Not in register (new row needed) | UNKNOWN from the prose; the YAML names CC BY 4.0. Citation block in the README (not reproduced here) | Yes for a local run |
| H3. DEMAND (Zenodo 1227121) | fetch 30 | Zenodo metadata: `"license": {"id": "cc-by-4.0"}`. Title "DEMAND: a collection of multi-channel recordings of acoustic noise in diverse environments" | Not in register (new row needed) | UNKNOWN from this page; the DEMAND.pdf licence section was not read (clip-sources §1.9) | Yes for a local run |

Notes on the table:
- Only the MIT rows carry full text read from a LICENSE file (E, F, G, D4). Their attribution quotes are exact.
- For the three HF cards (A to D3), no LICENSE file exists at the pinned revision, so the licence field is the only source. The register should say so (it currently says "model card" for those).
- The Systran card states float16 storage (`--quantization float16`, "the model weights are saved in FP16"). The A0a folder is named "int8" and the results doc says the dtype is UNVERIFIED (`2026-12-v2-a0a-results.md:48`). The card is a source for the dtype, but not a licence matter. Recorded here so the label can be checked.

## 3. Whisper weights conflict (register row 2)

What each source says:

1. OpenAI code repo, tag v20250625 (and main): README says the code and model weights are MIT. LICENSE is MIT, "Copyright (c) 2022 OpenAI". This is the only source that states a licence for the weights as OpenAI released them.
2. OpenAI HF cards, pinned revisions: openai/whisper-small (973afd24), openai/whisper-base (e37978b9) and openai/whisper-large-v3 (06f233fe) each say `license: apache-2.0`. None has a LICENSE file at the revision. No sentence in any card body names a licence.
3. Converted copies: Systran small and base (536b0662, ebe41f70) say `license: mit`, and name openai/whisper-small or -base as the source they converted. The ggerganov ggml card (5359861c) says `license: mit` and "OpenAI's Whisper models converted to ggml format". None of the three states an upstream licence or a holder, and none has a LICENSE file.

So the discrepancy is not limited to large-v3. The Apache-2.0 label is on the upstream cards of the two sizes A0a downloads converted copies of (small and base), and the MIT label is on the converted copies of those same weights. The register (row 2, PRIM #16 and #53) covers only large-v3.

Which source governs the files A0a would download: the files are the Systran and ggml conversions. Their own cards say MIT, and their source cards say Apache-2.0. Neither conversion card states that it changes the upstream licence, and the OpenAI README states MIT for the weights. The register (§0) and PRIM say that no source is a legal ruling. So this card does not decide which licence governs. The facts are: the converted cards say MIT; the OpenAI README says MIT; the OpenAI HF cards say Apache-2.0. The two are both permissive and both allow a local run. The difference that matters is attribution wording (MIT: copyright and permission notice in copies; Apache-2.0: its licence text and any NOTICE or change notice, text not read here).

Recommendation (a recommendation, not a ruling, for the owner to accept or reject):
- For the A0a local benchmark only (no redistribution, Q-A0a-7 untracked folder): accept the converted copies as MIT per their cards and the OpenAI README. Keep the OpenAI copyright line and the MIT permission notice in the A0a run notes next to the downloaded folders. Both licences allow this use, so the choice does not block the run.
- For shipping (V2:111 per-model NOTICE gate, PV-1 gate V2:480): keep row 2 CONFLICT. The owner decides between MIT and Apache-2.0 for the weights, and should also read the Apache-2.0 text and check for a NOTICE file, which this card did not do.
- Close the E14 item for the run only if the owner accepts the local-use reading above. This card does not close the shipping question.

## 4. Register rows that need a change (register not edited)

- Row 1 (faster-whisper): add the LICENSE read at tag v1.2.1 (MIT, "Copyright (c) 2023 SYSTRAN"). Status stays CLEAR; basis changes from the PyPI field to the LICENSE file.
- Row 2 (Whisper weights): add the openai/whisper-small (973afd24) and openai/whisper-base (e37978b9) cards, both `apache-2.0`; the conflict now covers the sizes A0a converts, not only large-v3. Add the OpenAI README and LICENSE at tag v20250625 (MIT). Add the converted cards' pins (536b0662, ebe41f70, 5359861c) and that none has a LICENSE file at the pin (404). Status stays CONFLICT.
- Row 3 (CTranslate2): the file pins 4.9.2; the register names 4.9.1. Add the LICENSE at tag v4.9.2 (MIT, "Copyright (c) 2018-     SYSTRAN."). Status stays CLEAR.
- Row 4 (whisper.cpp): change the basis from "MIT (GitHub page)" to the LICENSE at tag v1.9.6 ("Copyright (c) 2023-2026 The ggml authors"). Note the repo now lives at ggml-org (the old ggerganov path redirects). Status stays CLEAR.
- New rows needed (none exist in the register): LibriSpeech (CC BY 4.0, OpenSLR page field, LICENSE archive not read); FLEURS (cc-by-4.0, YAML; prose says CC-BY without version); DEMAND (cc-by-4.0, Zenodo registry field; DEMAND.pdf not read). Suggested status for each: CLEAR (basis: registry or page field), per the register's own §0 rule.

## 5. Still UNKNOWN

- The Apache-2.0 legal text and any NOTICE file for D1 to D3: not read.
- The CC BY 4.0 legal text: not read. Attribution wording for H1 to H3 is UNKNOWN from these pages.
- The LibriSpeech archive LICENSE, and DEMAND.pdf licence section: not read.
- Whether the Systran and ggml model files themselves carry a licence or NOTICE beyond the card YAML: no such file exists at the pinned revision (404).
- Which dtype `model.bin` holds: the Systran card says FP16 for the conversion; not verified against the file.
- Whether the openai/whisper-small and -base HF cards changed label history: not checked (same gap as PRIM §9.5).
- Revision of the OpenAI code and weights used by the converted copies: the cards do not name a version of the OpenAI weights beyond the repo id.

## 6. Verdict per pinned item (summary)

| Item | Verdict on the licence text read at the pin |
|---|---|
| faster-whisper-small int8 (536b0662) | MIT by card; no LICENSE file; upstream openai/whisper-small says Apache-2.0 on its card. CONFLICT (row 2) |
| faster-whisper-base int8 (ebe41f70) | MIT by card; no LICENSE file; upstream openai/whisper-base says Apache-2.0 on its card. CONFLICT (row 2) |
| whisper.cpp ggml-base.bin (5359861c) | MIT by card; no LICENSE file; converted from OpenAI weights. CONFLICT (row 2) |
| OpenAI Whisper weights (small 973afd24, base e37978b9, large-v3 06f233fe) | apache-2.0 on each card. OpenAI README (v20250625) says MIT for code and weights. CONFLICT (row 2) |
| faster-whisper 1.2.1 | MIT, matches row 1 |
| CTranslate2 4.9.2 | MIT, matches row 3 (register named 4.9.1, MIT too) |
| whisper.cpp v1.9.6 | MIT, matches row 4 |
| LibriSpeech | CC BY 4.0 (page field); LICENSE archive UNKNOWN |
| FLEURS | cc-by-4.0 (YAML); prose CC-BY; version UNKNOWN from prose |
| DEMAND | cc-by-4.0 (Zenodo id); PDF UNKNOWN |

Pins not used as pins: the GitHub pin for the whisper.cpp code is the survey's release v1.9.6 (`2026-12-v2-a0a-survey.md` S29); no whisper.cpp code revision is pinned in the A0a results doc. The openai/whisper code pin is the tag v20250625 read here; no earlier pin exists in the repo docs (`UNKNOWN` which tag the register used, if any).
