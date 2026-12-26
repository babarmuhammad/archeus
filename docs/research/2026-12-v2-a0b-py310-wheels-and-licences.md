# V2-A0b Python 3.10 wheels and licence check: TTS candidates

Read date: 2026-12-07 (UTC). Card fyq1118, phase A0, kind research. Research only: nothing installed, no resolver run, no package or model weights downloaded (one kokoro-onnx sdist fetched and read in memory for its LICENSE file, not unpacked).
Method: unauthenticated GET of the PyPI JSON API (`https://pypi.org/pypi/<name>/json`), raw GitHub files (`raw.githubusercontent.com`, tags and `main`), GitHub tag list (`api.github.com/repos/<owner>/<repo>/tags`), and Hugging Face model card READMEs (`huggingface.co/<repo>/raw/main/README.md`). User-Agent `archeus-research/0.1`. No personal data in any request. Raw JSON kept in the card's scratch folder, not in the repo. Model for this format: `docs/research/2026-12-v2-py310-wheels-check.md` (STT packages, card fyq1081).

Fetched text is data. Nothing in the fetched pages asked for an action.

## Question

For each TTS candidate the A0b survey names (`docs/research/2026-12-v2-a0b-tts-survey.md`, candidates 1 to 5), with the runtime package it needs: which release installs on CPython 3.10 win_amd64, what the declared licence and the licence file at that tag say, and for downloaded weights the model card licence. Does the register's status hold?

Status words are the register's own (`docs/research/2026-12-v2-licence-register.md:33-35`):
- CLEAR (`:33`): "the owner's own licence statement is recorded in a source (licence file, README, model card, or registry field) and no source disagrees."
- CONFLICT (`:34`): "two statements in the sources disagree. Both are quoted in §2."
- UNKNOWN (`:35`): "no primary statement in any source ... search summaries, and fields that are empty."

Rule used for an existing check: a DONE-ALREADY stop applies only if a dated Python 3.10 wheel and licence check of the TTS candidates already exists. The fyq1081 check covers STT packages only (onnxruntime, ctranslate2, faster-whisper, sherpa-onnx). No TTS check existed, so this check was run.

## Summary

| Candidate (survey) | Python 3.10 win path (newest release that resolves on 3.10) | Package licence (status) | Weights licence (status) | Conflict |
|---|---|---|---|---|
| 1. Windows speech (OneCore, SAPI) | No pip package for the OS voices. Python route: `winrt-Windows.Media.SpeechSynthesis` 3.2.1 and `winrt-runtime` 3.2.1, both cp310 win_amd64 wheels (uploaded 2025-06-06). Newer releases need Python 3.11 or later. SAPI route (pywin32 or comtypes) not checked | Binding: MIT (PyPI SPDX field; LICENSE on main). OS component: no licence text (see row 24) | Voices: no licence text read (row 24 UNKNOWN) | Voice terms unknown; WinRT cancel unknown (survey) |
| 2. Piper (`piper-tts`) | 1.9.0, `piper_tts-1.9.0-cp39-abi3-win_amd64.whl` (uploaded 2026-12-03). The survey had 1.8.0 | GPL-3.0-or-later (PyPI; COPYING at tag v1.9.0 is GPL v3). Row 25 CONFLICT (archived repo says MIT) | Voices: HF card `license: mit` (read today); per-voice rows 26a to 26f CONFLICT or UNKNOWN (fyq822) | Package GPL-3.0-or-later vs voice MIT tag vs per-voice research agreement (row 26a). espeak-ng GPL (row 27) embedded |
| 3. Kokoro-82M + `kokoro-onnx` | kokoro-onnx 0.6.1, `py3-none-any` wheel, requires_python `<3.14,>=3.10` (uploaded 2026-08-19). Its deps resolve on 3.10: espeakng-loader 0.2.4 (win_amd64 wheel), phonemizer 3.6.0 (py3-none-any), onnxruntime 1.23.2 (newest cp310 win wheel, per fyq1081) | kokoro-onnx MIT (LICENSE, sdist 0.6.1 and main). espeakng-loader: MIT on main, PyPI null, GPL in T1082 (row 28 CONFLICT). phonemizer 3.6.0: GPL-3.0 (new row 51, CLEAR) | Kokoro-82M: apache-2.0 (HF card, read today; row 30 CLEAR) | GPL phonemizer is a hard dependency of kokoro-onnx; runner MIT and weights Apache do not conflict with each other |
| 4. MeloTTS (reference only) | PyPI `melotts` 0.1.1 is sdist only (uploaded 2024-02-29), pins `torch<2.0`, `transformers==4.27.4`. Not checked as the myshell-ai project. Repo install path not read | MIT (repo LICENSE on main, "Copyright (c) 2024 MyShell.ai"; row 31 CLEAR) | MIT (HF card `license: mit`; row 32 CLEAR) | None |
| 5. XTTS-v2 (`coqui-tts`) | coqui-tts 0.28.0, `py3-none-any` wheel, requires_python `<3.15,>=3.10` (uploaded 2026-10-19). Runtime torch 2.14.1 `cp310-cp310-win_amd64` (uploaded 2026-09-30) | MPL-2.0 (LICENSE.txt at tag v0.28.0; row 33 CLEAR). Torch: BSD-style notice at tag v2.14.1 (new row 53, CLEAR) | CPML (HF card `license: other`, `coqui-public-model-license`). Full CPML text not readable today (row 34 UNKNOWN) | MPL-2.0 code vs CPML weights; CPML non-commercial only in a mirror summary (survey S24) |

## 1. Windows speech synthesis (candidate 1)

| Fact | Value | Source (read 2026-12-07) | Tag |
|---|---|---|---|
| Python binding, release | `winrt-Windows.Media.SpeechSynthesis` 3.2.1, file `winrt_windows_media_speechsynthesis-3.2.1-cp310-cp310-win_amd64.whl`, requires_python `>=3.9`, uploaded 2025-06-06T07:27:41 | https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/json | INDEPENDENT |
| Release 3.2.1 dependency | `winrt-runtime~=3.2.1.0` (only base requirement; other `winrt-Windows.*` packages are in the `[all]` extra) | https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/3.2.1/json | INDEPENDENT |
| Runtime, release | `winrt-runtime` 3.2.1, file `winrt_runtime-3.2.1-cp310-cp310-win_amd64.whl`, uploaded 2025-06-06 | https://pypi.org/pypi/winrt-runtime/json | INDEPENDENT |
| Newer releases | `winrt-runtime` 4.0.1 to 4.2.1 and SpeechSynthesis 4!10.0.28000.2957 declare requires_python `>=3.11`; not installable on 3.10 | same JSON files | INDEPENDENT |
| Binding licence | PyPI `license_expression` "MIT" (`license` field null). LICENSE on main: "MIT License", "Copyright (c) Microsoft Corporation" | https://pypi.org/pypi/winrt-Windows.Media.SpeechSynthesis/json ; https://raw.githubusercontent.com/pywinrt/pywinrt/main/LICENSE | INDEPENDENT (main branch, no 3.2.1 tag read) |
| Voices licence | No voice licence text read. Survey and register row 24 stay UNKNOWN. The Microsoft terms page has no speech clause (register `:75`, PRIM:33) | survey `:14`; register `:75` | UNKNOWN |
| SAPI route | Not checked (pywin32 or comtypes would be a separate package) | none | UNKNOWN |

Status: binding row 52 CLEAR (basis: registry field and LICENSE on main). Voices remain row 24 UNKNOWN. No change to row 24.

## 2. Piper, `piper-tts` (candidate 2)

| Fact | Value | Source | Tag |
|---|---|---|---|
| Newest release | 1.9.0, uploaded 2026-12-03T19:56:24. The only win file is `piper_tts-1.9.0-cp39-abi3-win_amd64.whl`, requires_python `>=3.9` | https://pypi.org/pypi/piper-tts/json | INDEPENDENT |
| Survey version | Survey `:29` says 1.8.0, uploaded 2026-09-04. Superseded by 1.9.0 (card date) | survey `:29` | CHANGED |
| Python 3.10 install | An abi3 wheel built for cp39 with requires_python `>=3.9` is installable on 3.10 by its metadata. Not installed | PyPI JSON above | INFERRED from metadata |
| Runtime deps | `onnxruntime<2,>=1`, `pathvalidate<4,>=3`. `train` extra adds torch, lightning, and others. On 3.10 onnxruntime resolves to 1.23.2 (see fyq1081 table) | https://pypi.org/pypi/piper-tts/json ; `docs/research/2026-12-v2-py310-wheels-check.md:16` | INDEPENDENT |
| Package licence (registry) | PyPI `license`: "GPL-3.0-or-later" | https://pypi.org/pypi/piper-tts/json | INDEPENDENT |
| Package licence (file) | COPYING at tag v1.9.0: "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007" | https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/v1.9.0/COPYING | INDEPENDENT |
| Licence file names at tag | `LICENSE` and `LICENSE.md` at v1.9.0: HTTP 404 (both) | https://raw.githubusercontent.com/OHF-Voice/piper1-gpl/v1.9.0/LICENSE (404); `.../LICENSE.md` (404) | fact of 404 |
| Archived repo | "MIT license" sidebar of archived `rhasspy/piper`, from the survey (S3). Not re-fetched today | survey `:31`, `:128` | survey only |
| Voices card | HF `rhasspy/piper-voices` README header: `license: mit`. The card says nothing about per-voice licences | https://huggingface.co/rhasspy/piper-voices/raw/main/README.md (read 2026-12-07) | INDEPENDENT |
| Per voice | Six voices read on 2026-12-06 (register §1.5, rows 26a to 26f): 4 CONFLICT, 2 UNKNOWN, 0 CLEAR. Not re-read today | `docs/research/2026-12-v2-licence-register.md:116-125` | prior card |

Status: row 25 CONFLICT, no change (the MIT side is the archived repo sidebar and the GPL side is now also read at tag v1.9.0). Row 26 CONFLICT, no change. The package is GPL-3.0-or-later, which the T1082 §4(c) rule keeps out of the Archeus process (`docs/research/T-1082-voice-shell-licences.md:228-235`, quoted in register §4 item 2).

Package vs weights: the package says GPL-3.0-or-later and the voice tag says MIT. The voice cards name per-voice licences (row 26a: "RESEARCH LICENCE AGREEMENT" for the Lessac dataset). This is a conflict between the package and the weights, not resolved here.

## 3. Kokoro-82M with `kokoro-onnx` (candidate 3)

| Fact | Value | Source | Tag |
|---|---|---|---|
| Runner, release | `kokoro-onnx` 0.6.1, file `kokoro_onnx-0.6.1-py3-none-any.whl` and sdist, requires_python `<3.14,>=3.10`, uploaded 2026-08-19T00:40:35 | https://pypi.org/pypi/kokoro-onnx/json | INDEPENDENT |
| Runner deps (base) | `espeakng-loader>=0.2.4`, `numpy>=2.0.2`, `onnxruntime>=1.20.1`, `phonemizer>=3.4.0`. `onnxruntime-gpu` only in the `gpu` extra | same JSON, `info.requires_dist` | INDEPENDENT |
| espeakng-loader on 3.10 | 0.2.4, file `espeakng_loader-0.2.4-py3-none-win_amd64.whl`, requires_python `>=3.6`, uploaded 2025-01-17. No sdist | https://pypi.org/pypi/espeakng-loader/json | INDEPENDENT |
| phonemizer on 3.10 | 3.6.0, file `phonemizer-3.6.0-py3-none-any.whl`, requires_python `>=3.10`, uploaded 2026-11-02 | https://pypi.org/pypi/phonemizer/json | INDEPENDENT |
| onnxruntime on 3.10 | Newest cp310 win_amd64 wheel is 1.23.2 (uploaded 2025-10-27). The resolver was not run | `docs/research/2026-12-v2-py310-wheels-check.md:16` | INDEPENDENT (index) |
| numpy on 3.10 | Not checked | none | UNKNOWN |
| Runner licence, file | LICENSE in the 0.6.1 sdist (`kokoro_onnx-0.6.1/LICENSE`, read from the tarball in memory): "MIT License", "Copyright (c) 2025 github.com/thewh1teagle" | https://pypi.org/pypi/kokoro-onnx/json (sdist URL in `urls`) | INDEPENDENT |
| Runner licence, main | Same MIT text on main | https://raw.githubusercontent.com/thewh1teagle/kokoro-onnx/main/LICENSE | INDEPENDENT |
| Runner tag | No `v0.6.1` git tag. Tags list has only `model-files`, `model-files-v1.0`, `model-files-v1.1` | https://api.github.com/repos/thewh1teagle/kokoro-onnx/tags | fact |
| espeakng-loader licence | LICENSE on main: "MIT License", "Copyright (c) 2025 thewh1teagle". PyPI `license` null. T1082 gives GPL (`docs/research/T-1082-voice-shell-licences.md:185`) | https://raw.githubusercontent.com/thewh1teagle/espeakng-loader/main/LICENSE | INDEPENDENT (main, no tag read) |
| phonemizer licence | LICENSE at tag v3.6.0: "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007". PyPI classifier "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)" | https://raw.githubusercontent.com/bootphon/phonemizer/v3.6.0/LICENSE ; https://pypi.org/pypi/phonemizer/json | INDEPENDENT |
| Weights, model card | HF `hexgrad/Kokoro-82M` README header `license: apache-2.0`; text: "With Apache-licensed weights, Kokoro can be deployed anywhere" | https://huggingface.co/hexgrad/Kokoro-82M/raw/main/README.md (read 2026-12-07) | VENDOR-CLAIM (model card) |
| G2P in the card | The model card names `misaki` for G2P (survey `:58`). `misaki` 0.9.4 PyPI: Apache-2.0 classifier, py3-none-any, requires_python `<3.13,>=3.8`. It is not a base dependency of kokoro-onnx (not in `requires_dist`) | https://pypi.org/pypi/misaki/json | INDEPENDENT; not in the register; not a runner dependency |

Status: row 29 (kokoro-onnx) CLEAR, unchanged: MIT in the 0.6.1 sdist LICENSE and main. Row 30 (Kokoro-82M weights) CLEAR, unchanged: apache-2.0 on the card. Row 28 (espeakng-loader) CONFLICT, unchanged: today's read matches the MIT side; the GPL side is still only the T1082 repo note. New row 51 (phonemizer, GPL-3.0) CLEAR, because it is a licence statement that no source disputes, the same basis as row 27 (espeak-ng).

Package vs weights: MIT runner and Apache-2.0 weights do not conflict. The conflict is in the runner chain: kokoro-onnx has a hard dependency on phonemizer (GPL-3.0). Register rows 28 and 29 did not name phonemizer (only `:248` mentions it as "not read"; PRIM §1 transitive row #40 is the 2026-12-06 GPL read). T1082 §4(c) applies to the chain.

## 4. MeloTTS (candidate 4, reference only)

| Fact | Value | Source | Tag |
|---|---|---|---|
| PyPI `melotts` | 0.1.1, `melotts-0.1.1.tar.gz` only, uploaded 2024-02-29. `license` empty. `project_urls` empty. Requires `torch<2.0`, `transformers==4.27.4`, `mecab-python3==1.0.5`, `gruut[de,es,fr]==2.2.3` and others | https://pypi.org/pypi/melotts/json | INDEPENDENT |
| Python 3.10 | No win wheel. Sdist build not tested. Old pins not checked for 3.10 wheels. Not confirmed as the myshell-ai project | PyPI JSON above | UNKNOWN |
| Repo LICENSE | "Copyright (c) 2024 MyShell.ai", MIT permission text | https://raw.githubusercontent.com/myshell-ai/MeloTTS/main/LICENSE (main; no tag read) | INDEPENDENT |
| Weights card | HF `myshell-ai/MeloTTS-English` README header `license: mit`; body: "MeloTTS is a high-quality multi-lingual text-to-speech library by MIT and MyShell.ai" | https://huggingface.co/myshell-ai/MeloTTS-English/raw/main/README.md (read 2026-12-07) | VENDOR-CLAIM |

Status: row 31 CLEAR and row 32 CLEAR, unchanged. Package and weights agree (MIT). No conflict.

## 5. XTTS-v2 (candidate 5, `coqui-tts`)

| Fact | Value | Source | Tag |
|---|---|---|---|
| Runner, release | `coqui-tts` 0.28.0, file `coqui_tts-0.28.0-py3-none-any.whl` and sdist, requires_python `<3.15,>=3.10`, uploaded 2026-10-19T10:44:58 | https://pypi.org/pypi/coqui-tts/json | INDEPENDENT |
| Torch dependency | Not in base `requires_dist`. Listed under extras `cpu` and `cuda` (`torch>=2.2`). So the runtime needs torch, installed by an extra or by hand | same JSON | INDEPENDENT |
| Torch on 3.10 | torch 2.14.1, file `torch-2.14.1-cp310-cp310-win_amd64.whl`, requires_python `>=3.10`, uploaded 2026-09-30T17:43:48. Newest release 2.15.0 needs Python 3.11 or later | https://pypi.org/pypi/torch/json | INDEPENDENT |
| Torch licence | PyPI `license_expression`: "Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib" (`license` null). LICENSE at tag v2.14.1 starts "From PyTorch: Copyright (c) 2016- Facebook, Inc" with the BSD-style notice and Caffe2 copyright lines | https://raw.githubusercontent.com/pytorch/pytorch/v2.14.1/LICENSE | INDEPENDENT |
| Code licence, file | LICENSE.txt at tag v0.28.0: "Mozilla Public License Version 2.0" | https://raw.githubusercontent.com/idiap/coqui-ai-TTS/v0.28.0/LICENSE.txt | INDEPENDENT |
| Code licence, registry | PyPI `license`: "MPL-2.0"; classifier MPL 2.0 | https://pypi.org/pypi/coqui-tts/json | INDEPENDENT |
| Weights card | HF `coqui/XTTS-v2` README header: `license: other`, `license_name: coqui-public-model-license`, `license_link: https://coqui.ai/cpml` | https://huggingface.co/coqui/XTTS-v2/raw/main/README.md (read 2026-12-07) | VENDOR-CLAIM |
| CPML text | `https://coqui.ai/cpml` and `https://coqui.ai/cpml.txt`: TLS handshake failure today (schannel). The survey recorded HTTP 404 (survey `:81`, `:139`). No text read | https://coqui.ai/cpml ; https://coqui.ai/cpml.txt | UNREADABLE |

Status: row 33 (coqui-tts code) CLEAR, unchanged: MPL-2.0 in LICENSE.txt at tag v0.28.0. Row 34 (XTTS-v2 weights) UNKNOWN, unchanged: CPML full text not read. New row 53 (torch) CLEAR, basis: LICENSE at tag v2.14.1 and PyPI SPDX field, with the third-party notices in that file not checked one by one.

Package vs weights: MPL-2.0 code vs CPML weights is a conflict of licence type, not a stated conflict between sources. The CPML non-commercial claim is only in a search mirror (survey `:81`, S24, UNVERIFIED). Do not download the weights until the CPML text is read (register `:228`, owner Q10).

## 6. Register changes (card fyq1118)

Added to `docs/research/2026-12-v2-licence-register.md` as a new section 1.7 after row 50. No existing row or line was changed. Section 5 counts are not updated by the new section (stated in the section).

| Row | Component | Status | Basis |
|---|---|---|---|
| 51 | phonemizer 3.6.0 (kokoro-onnx dependency) | CLEAR | GPL-3.0 LICENSE at tag v3.6.0 and PyPI classifier GPLv3+ |
| 52 | winrt-Windows.Media.SpeechSynthesis 3.2.1 and winrt-runtime 3.2.1 (Windows speech Python route) | CLEAR | MIT, PyPI SPDX field and LICENSE on main; voices stay row 24 |
| 53 | torch 2.14.1 (coqui-tts runtime) | CLEAR | LICENSE at tag v2.14.1 and PyPI SPDX field |

Not added: the other candidate rows already exist (rows 24 to 34). Piper 1.9.0 is the same package as row 25 (no new row). misaki is not a base dependency of kokoro-onnx; numpy not added (not read).

## 7. Could not read

- Piper LICENSE and LICENSE.md at tag v1.9.0 (404). Archived rhasspy/piper sidebar not re-fetched today (survey only).
- Piper per-voice cards (only the repo README read today). Per-voice rows 26a to 26f are from the 2026-12-06 card.
- CPML text (coqui.ai/cpml and cpml.txt: TLS failure today; 404 in the survey).
- Windows voice licence text (no page found; row 24 UNKNOWN). SAPI Python route (pywin32, comtypes) not checked.
- Tags for espeakng-loader and kokoro-onnx 0.6.1 (kokoro has no version tag; main and sdist read). espeakng-loader: main only.
- numpy licence and 3.10 wheel; misaki not a runner dependency; `melotts` PyPI ownership and its 3.10 build; MeloTTS install doc (`docs/install.md`).
- coqui-tts runtime deps (transformers, librosa, numba, and others) on 3.10: not checked beyond requires_python.
- Torch third-party notices in the LICENSE file (read in part).
- No install, no resolver run, no timing. onnxruntime 1.23.2 for 3.10 is the index result, not a tested install.

## 8. Changes from the survey (2026-12-03)

- Piper: newest release is now 1.9.0 (2026-12-03). Survey `:29` said 1.8.0.
- Kokoro: the open question "Whether kokoro-onnx resolves an older onnxruntime on 3.10" (survey `:52`) is answered by index data: the newest cp310 win_amd64 onnxruntime is 1.23.2, which meets `onnxruntime>=1.20.1`. Resolver not run.
- Kokoro chain: the survey did not name phonemizer. It is a GPL-3.0 hard dependency and is now row 51.
- XTTS-v2: torch runtime is now checked (cp310 win_amd64 wheel, 2.14.1). The survey said "not checked" (`:83`).
- Windows speech: a Python 3.10 binding exists (winrt 3.2.1). The survey said "not checked" (`:24`).

## Closed 2026-12-07 (fyq1120)

Card fyq1120 retried each item in section 7 once from another public source. Same User-Agent `archeus-research/0.1`, public pages only, nothing installed, no resolver run. A failed source is recorded with its error and not retried.

### Piper (row 25)

- Archived `rhasspy/piper`, `master` `LICENSE.md` (HTTP 200): "MIT License", "Copyright (c) 2022 Michael Hansen". https://raw.githubusercontent.com/rhasspy/piper/master/LICENSE.md . The file `LICENSE` without extension: HTTP 404.
- PyPI `piper-tts` 1.9.0 sdist `piper_tts-1.9.0.tar.gz` (uploaded 2026-12-03, downloaded and read in memory only). `COPYING`: "GNU GENERAL PUBLIC LICENSE Version 3, 29 June 2007". `src/piper_tts/rules/LICENSE`: "distributed under its licence (GPL-3.0-or-later)". https://pypi.org/pypi/piper-tts/1.9.0/json
- PyPI `license` field: "GPL-3.0-or-later" (unchanged).
- Result: the archived MIT and the 1.9.0 GPL-3.0-or-later statements still disagree. Row 25 stays CONFLICT, no change. The MIT text is for the archived repo; the GPL text is for the 1.9.0 package. Whether MIT covers 1.9.0 code is not stated by any source.
- Piper voice cards were not re-read (row 26 unchanged).

### XTTS-v2 CPML text (row 34)

- `https://coqui.ai/cpml`: TLS handshake failure (schannel), second attempt today. Not retried.
- `https://tts-hub.github.io/cpml` (HTTP 200): page title "Coqui Public Model License 1.0.0", names its text at `https://tts-hub.github.io/cpml/LICENSE.txt`. Opening sentence: "This license allows only non-commercial use of a machine learning model and its outputs." Section "Non-commercial Purpose": "Use of the model to train other models for commercial use is not a non-commercial purpose." and "Use for revenue-generating activity ... is not a non-commercial purpose."
- Owner statement that names CPML: HF `coqui/XTTS-v2` README (`license: other`, `license_name: coqui-public-model-license`, `license_link: https://coqui.ai/cpml`). Also `coqui-tts` 0.28.0 sdist, `docs/source/models/xtts.md`: "This model is licensed under [Coqui Public Model License](https://tts-hub.github.io/cpml)." and `TTS/utils/manage.py` prints the "non-commercial CPML" prompt. https://pypi.org/pypi/coqui-tts/0.28.0/json
- Result: a licence statement is now recorded by the owner's card and the full CPML 1.0.0 text is read (mirror host, the canonical host unreachable). Register definition CLEAR applies. Row 34 changed UNKNOWN to CLEAR with a dated correction. CLEAR here means the licence is identified. The text is non-commercial only: whether Archeus may ship or use the weights is an owner decision (owner Q10), not settled by this status.

### Windows speech (row 24)

- Microsoft Learn `windows.media.speechsynthesis.speechsynthesizer` (redirects to `?view=winrt-28000`, HTTP 200): API reference, no licence or voice-use text. Only a "Terms of Use" footer link. The Microsoft terms page itself was read earlier (PRIM:33, 0 matches for speech, voice, synthes); not re-fetched here.
- Row 24 stays UNKNOWN.

### SAPI Python route (not a register row)

- `pywin32` 312, `cp310-cp310-win_amd64.whl` (uploaded 2026-06-04T07:49:16). PyPI `license`: "PSF", classifier "Python Software Foundation License". https://pypi.org/pypi/pywin32/json . Licence file: `LICENSE` and `LICENSE.txt` on `mhammond/pywin32` `main` and `master`, all HTTP 404. Licence text not read.
- `comtypes` 1.5.0, `py3-none-any`, requires_python `>=3.9` (uploaded 2026-11-09). PyPI expression "MIT". `LICENSE.txt` on `enthought/comtypes` `master` (HTTP 200): "Copyright (c) 2006-2013, Thomas Heller. Copyright (c) 2014, Comtypes Developers", MIT permission text.
- Result: SAPI route has a cp310 win_amd64 wheel (pywin32) and a pure-Python MIT package (comtypes). Neither is a register row. Coordinator to decide whether to add rows.

### kokoro-onnx 0.6.1 (row 29)

- Sdist `kokoro_onnx-0.6.1.tar.gz` (2026-08-19), member `kokoro_onnx-0.6.1/LICENSE`: "MIT License", "Copyright (c) 2025 github.com/thewh1teagle". Re-read today. No `v0.6.1` git tag (per fyq1118). Row 29 CLEAR, unchanged.

### espeakng-loader 0.2.4 (row 28)

- Windows wheel `espeakng_loader-0.2.4-py3-none-win_amd64.whl`, `METADATA`: no `License` field, no licence file in the wheel. PyPI `license` null. No sdist.
- Result: the release carries no licence statement. The GPL side is still only the T1082 repo note (T1082:185). Row 28 stays CONFLICT, no change.

### numpy (kokoro-onnx runtime dependency, not a register row)

- PyPI `numpy` newest release 2.5.5 requires `>=3.12`: not installable on 3.10.
- Newest `cp310-cp310-win_amd64` wheel: numpy 2.2.6 (uploaded 2025-05-17). Meets kokoro-onnx `numpy>=2.0.2`.
- `LICENSE.txt` at `numpy/numpy` tag `v2.2.6` (HTTP 200): "Copyright (c) 2005-2024, NumPy Developers. All rights reserved." with the BSD 3-clause text. PyPI SPDX for 2.5.5 lists BSD-3-Clause among others.
- Not a register row. Coordinator to decide whether to add one.

### Register changes (card fyq1120)

- Row 34: status UNKNOWN to CLEAR, dated correction in the register note and in the status cell (old text kept there).
- Section 5 counts: CLEAR 37 (was 36), UNKNOWN 6 (was 7), total 50, addendum added.
- Rows 24, 25, 28, 29 unchanged.
