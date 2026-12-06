# V2 licence register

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

Rows resolved or re-statused by `docs/research/2026-12-v2-licence-register-primary-sources.md` are listed in section 7 below with their status there; no status in section 1 is changed.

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
| 1 | faster-whisper 1.2.1 | STT candidate | MIT | not stated (see row 2) | CLEAR | "MIT (PyPI)" (registry field) | PV-1 candidate (V2:255) | A0a:12 |
| 2 | Whisper model weights (faster-whisper and whisper.cpp) | model for rows 1 and 4 | not applicable | not stated; "Whisper sizes not fetched" | UNKNOWN | no source records a weights licence | PV-1 gate (V2:480); per-model NOTICE gate (V2:111) | A0a:13; A0a:24 |
| 3 | CTranslate2 4.9.1 | native dependency of row 1 | not stated | not applicable | UNKNOWN | "win_amd64 cp310 wheel not verified (ctranslate2 4.9.1 listing truncated)"; licence not recorded | PV-1 install check (V2:255) | A0a:11 |
| 4 | whisper.cpp | STT candidate, sidecar shape | MIT | not applicable | CLEAR | "MIT (GitHub page)" (A0a); "MIT (F6)" (T1082, repo note) | PV-1 candidate (V2:254); sidecar (T1082:172) | A0a:20; T1082:172 |
| 5 | pywhispercpp 1.5.1 | binding for row 4 | MIT | not applicable | CLEAR | "MIT" (PyPI metadata); T1082 says "not stated in the reports" (see §4 coverage) | PV-1 candidate | A0a:23; T1082:173 |
| 6 | Vosk 0.3.45 | STT baseline, marked stale in A0a | Apache (classifier only) | not stated | UNKNOWN | "Apache (PyPI classifier; info.license field empty)" | not named in V2 §3.1 | A0a:33 |
| 7 | sherpa-onnx 2.0.3 | runtime for Parakeet and other models | Apache | not applicable | CLEAR | "Apache licensed, as found in LICENSE" (PyPI); "Apache-2.0 (F8)" (T1082) | PV-1 candidate (V2:256); PV-2 | A0a:42; T1082:177 |
| 8 | onnx-asr 0.12.0 | driver for Parakeet | MIT (repo note) | not applicable | UNKNOWN | "MIT (F7)" in T1082; not read in A0a or A0b | PV-1 candidate (V2:256) | T1082:176 |
| 9 | onnxruntime (Python) | runtime under rows 7, 8 and 30 | MIT | not applicable | CLEAR | "MIT" (PyPI, 1.32.0); T1082 says ONNX runtime licence "not covered by the reports" | PV-1 runtime | A0a:125; T1082:176 |
| 10 | onnxruntime-web | runtime for Silero WASM in the SPA | not read | not applicable | UNKNOWN | "onnxruntime-web licence: Not read in this survey" | XR-4 option B (V2:373); PV-16 (V2:495) | A0c:71 |
| 11 | Parakeet TDT 0.6B v3 weights | STT model candidate | see status | see status | CONFLICT | HF `license: cc-by-4.0` (PARA:29) vs "Use of this Parakeet-tdt-0.6b-v3 is governed by the NVIDIA open model licence agreement" (PARA:38). Full text in §2, C1 | PV-1 acceptance gate; PV-2 engine choice; NOTICE text; bundling (V2:78) | PARA:29, PARA:38, PARA:41, PARA:44; V2:78 |
| 12 | Parakeet EOU 120M | reference only (V2:78; A0a:61) | NVIDIA Open Model License (HF metadata) | not stated | CLEAR | "nvidia-open-model-license" (HF metadata, A0a:64); PARA:115 says the page version is not confirmed for this model | none: reference only; "no Windows path" (V2:78) | A0a:64; V2:78 |
| 13 | Silero VAD model and silero-vad package | VAD candidate | MIT (LICENSE text, per A0c and A0a) | MIT (same LICENSE, "silero_vad.onnx") | CONFLICT | "CC BY-NC 4.0" (PyPI 6.1.0 snippet, A0a) vs MIT (A0c:65, A0a:85). Full text in §2, C2 | PV-1 candidate (V2:249); PV-21 "licence-clean model" (V2:500); V2:78 names it an open item | A0a:85; A0c:65; V2:249 |
| 14 | ricky0123/vad (browser VAD package) | SPA VAD candidate | ISC | not applicable | CLEAR | "ISC License" (LICENSE first line) | XR-4 option B (V2:373); PV-16 (V2:495) | A0c:64 |
| 15 | webrtcvad 2.0.10 | VAD baseline (Jarvis) | MIT | not applicable | CLEAR | "MIT" (PyPI) | PV-1 candidate (V2:252) | A0a:106 |
| 16 | TEN VAD | VAD candidate, not in V2 §3.1 list | Apache 2.0 with conditions (README); Apache-2.0 only (Gitee mirror) | not stated | CONFLICT | "licensed pursuant to the Apache 2.0 with additional conditions" vs "Gitee mirror says Apache-2.0 only". Full text in §2, C5 | not named in V2 §3.1 (V2:249-257); A0a gap 6 | A0a:95; A0a:133 |
| 17 | Moonshine small streaming (English) | STT candidate, not in V2 §3.1 list | MIT (HF metadata) | not stated | CLEAR | "MIT in HF metadata; text not shown" | none named in V2 | A0a:72 |
| 18 | Moonshine non-English models | not named in V2 | "Moonshine AI Community License" (secondary article) | not applicable | UNKNOWN | T1082 says "non-commercial (F9)" (T1082:178); A0a says non-commercial above $1M revenue, unverified (A0a:73). See §3 D5 | none named in V2 | A0a:73; T1082:178 |
| 19 | Blazing endpointing parameters | endpointing ideas (V2:74) | MIT, from V2 only | not applicable | UNKNOWN | V2:74 says "ideas only (MIT; macOS-only code)"; A0a:149 says "Blazing not researched here" | PV-1 parameters (V2:74) | V2:74; A0a:149 |
| 20 | Windows built-in speech recognition | STT baseline, conditional | OS component (not checked) | not applicable | UNKNOWN | "[I: not researched; include only if available on the test machines]" | PV-1 baseline (V2:257) | V2:257; A0a:142 |
| 21 | openWakeWord code | wake-word candidate (PV-21) | Apache 2.0 | not applicable | CLEAR | "Apache 2.0" (GitHub, vendor claim) | PV-21 (V2:500); out of scope XR-10 | A0a:113 |
| 22 | openWakeWord pre-trained models | wake-word candidate (PV-21) | not applicable | CC BY-NC-SA 4.0 | CLEAR | "CC BY-NC-SA 4.0 (non-commercial)" | PV-21 "licence-clean model" (V2:500) | A0a:114-115 |
| 23 | Porcupine SDK | wake-word candidate (PV-21) | Apache-2.0 | not applicable | CLEAR | "Apache-2.0" (SDK); "AccessKey from Picovoice Console required" | PV-21 (V2:500, V2:78) | A0a:120-121 |

### 1.2 Speech output: TTS

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 24 | Windows speech synthesis (OneCore SpeechSynthesizer, SAPI voices) | TTS candidate, default voice route | OS component | natural voices: "no official licence text found"; Cosimo and Elsa are the Italian voices | UNKNOWN | A0b:14 "no official licence text found" vs T1082:179 "default Windows voices: free, offline". See §2, C4 | A2 engine shortlist (V2:312); PV-18 (V2:497); F14 default (T1082:179) | A0b:14; T1082:179 |
| 25 | Piper (piper-tts 1.8.0, OHF-Voice fork) | TTS candidate; sidecar only under T1082 §4(c) | GPL-3.0-or-later (successor PyPI) vs MIT (archived repo) | see row 26 | CONFLICT | "GPL-3.0-or-later" (A0b:31) vs "MIT license" (archived repo sidebar, A0b:31). See §2, C3 | A2 shortlist (V2:312) via PV-18; T1082 §4(c) (T1082:228-237) | A0b:31; T1082:180 |
| 26 | Piper voice models (rhasspy/piper-voices) | voices for row 25 | not applicable | HF tag `license: mit` vs "separate files with their own licences" | CONFLICT | A0b:33 vs T1082:181. See §2, C6 | A2 shortlist (V2:312); T1082 §4(c) | A0b:33; T1082:181 |
| 27 | espeak-ng | phonemizer embedded in Piper; behind rows 29 and 30 | GPL (T1082 repo note, F12) | not applicable | UNKNOWN | "GPL (F12)" (T1082:182, not re-checked per A0b:32); Piper "embeds espeak-ng for phonemization" (A0b:32, vendor claim) | T1082 §4(c) (T1082:231-232) | T1082:182; A0b:32 |
| 28 | espeakng-loader | loader pulled by kokoro-onnx (row 29) | GPL (T1082 repo note, tagged [I]) vs PyPI null | not applicable | CONFLICT | "GPL (F13, tagged `[I]` by the researcher)" vs PyPI "info.license null and no licence text". See §2, C7 | T1082 §4(c) (T1082:233); blocks kokoro-onnx in process (T1082:185) | T1082:185; A0b:51 |
| 29 | kokoro-onnx 0.6.1 | runner for Kokoro, in-process Python | MIT ("kokoro-onnx: MIT", README) | not applicable | CLEAR | "kokoro-onnx: MIT" (README); T1082:184 says "not stated in the reports" | A2 shortlist (V2:312); T1082 §4(c) (pulls row 28) | A0b:48; T1082:184 |
| 30 | Kokoro-82M weights | TTS model candidate, downloaded | not applicable | Apache-2.0 | CLEAR | HF metadata "License: apache-2.0"; "Apache-2.0 (F13)" (T1082:183) | A2 shortlist (V2:312); attribution (T1082:270) | A0b:46; T1082:183 |
| 31 | MeloTTS code | reference only (V2:299) | MIT | not applicable | CLEAR | "free for both commercial and non-commercial use" (README) | none (reference) | A0b:65 |
| 32 | MeloTTS-English weights | reference only | not applicable | MIT (HF tag; no separate weights text) | CLEAR | "License: mit" (HF header) | none (reference) | A0b:66 |
| 33 | XTTS-v2 code (coqui-tts 0.28.0) | TTS candidate named in the brief, not in V2 | MPL-2.0 | not applicable | CLEAR | "MPL-2.0 license" (GitHub sidebar); "MPL-2.0" (PyPI) | A2 shortlist (V2:312) if used | A0b:79 |
| 34 | XTTS-v2 weights | TTS model candidate | not applicable | Coqui Public Model License (CPML); full text not readable | UNKNOWN | "licensed under Coqui Public Model License" (HF); CPML 404 (A0b:81); mirror says non-commercial (secondary) | A2 shortlist (V2:312) if used | A0b:80-81 |

### 1.3 Qt shell and Qt libraries

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 35 | PyQt6 bindings (current gui extra) | desktop shell binding; tray and hotkey (A3a) | GPL-3.0-only (registry); commercial licence offered | not applicable | CONFLICT | "GPL-3.0-only" (PyPI) and "GPL v3 license and under a commercial license" vs "the easy LGPL case (F23)" (T1082:105) and "GPLv3 or commercial [?]" (T1082:149). See §2, C8 | PV-16 (V2:495); A1 option B (V2:134); A3a prerequisite (V2:179); owner item 97 (T1082:313) | A0c:38; T1082:105; T1082:149 |
| 36 | PyQt6-WebEngine bindings | shell browser engine binding | GPL-3.0-only (registry) | not applicable | CLEAR | "license_expression GPL-3.0-only" (PyPI) | PV-16 (V2:495) | A0c:40; T1082:150 (not covered there) |
| 37 | Qt libraries (PyQt6-Qt6 wheel) | runtime under rows 35 and 36 | LGPL v3 (registry) | not applicable | CLEAR | "info.license LGPL v3" (PyPI) | PV-16; packaging (T1082:266) | A0c:41 |
| 38 | PySide6 (Qt for Python) | alternative binding (owner item 97) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (registry) | not applicable | CLEAR | registry expression (A0c:42); licence page cut, text UNKNOWN (A0c:43); T1082:262 "LGPL-3.0-only OR GPL-2.0/3.0" | owner item 97 (T1082:313); not tested | A0c:42-43; T1082:262 |
| 39 | Qt WebEngine and Chromium notices | notices if the shell is bundled | UNKNOWN | not applicable | UNKNOWN | "the WebEngine/Chromium licences are not covered by the reports" | blocks shipping until read from an installed wheel (T1082:150) | T1082:150, :272 |

### 1.4 Other tools and reference repos

| # | Component | Role in V2 | Code licence | Weights / data licence | Status | Quote or conflict | Blocks | Source |
|---|---|---|---|---|---|---|---|---|
| 40 | pynput 1.8.2 | push-to-talk key listener (T1082 Table B) | LGPLv3 (repo note, F3) | not applicable | UNKNOWN | "LGPLv3 (F3)" (T1082:168); F3 not re-checked | A3a hotkey; not named in V2 | T1082:168 |
| 41 | keyboard library | alternative hotkey library | not stated | not applicable | UNKNOWN | "not stated in the reports `[?]`" | not named in V2 | T1082:169 |
| 42 | PyInstaller | packaging, frozen build | bootloader exception unread | not applicable | UNKNOWN | "shows NOASSERTION on GitHub (F18); its bootloader exception comes from the researcher's background knowledge [?]" | frozen single-file build (T1082:266-268, :319-320) | T1082:190 |
| 43 | Nuitka | packaging | AGPL-3.0 (repo note, F18) | not applicable | UNKNOWN | "no Nuitka without a licence review (F18)" | packaging choice (T1082:191) | T1082:191 |
| 44 | Briefcase | packaging, build tool | BSD-3-Clause (repo note, F18) | not applicable | UNKNOWN | "BSD-3-Clause (F18)" | packaging (T1082:189) | T1082:189 |
| 45 | VoiceStudio | reference only | AGPL-3.0-only (repo note, F17) | not applicable | UNKNOWN | "do not embed or link" (T1082:188) | rule: no embed or link (T1082:188) | T1082:188 |
| 46 | OpenWhispr | reference only | MIT (repo note, F15) | bundled third-party binaries not checked | UNKNOWN | "MIT (F15)" (T1082:186); bundled binaries "not checked `[?]`" | reference only (T1082:186) | T1082:186 |
| 47 | Handy | reference only | MIT (repo note, F16) | not applicable | UNKNOWN | "MIT (F16)" (T1082:187) | reference only | T1082:187 |

Count note: 47 rows in §1. The status totals are in §5.

## 2. Conflicts, quoted side by side

Quotes are copied from the documents. Nothing here is resolved.

**C1. Parakeet TDT v3 governing licence (row 11).**
- PARA:29 (HF YAML): `license: cc-by-4.0`
- PARA:38 (NVIDIA build page, top block): "Use of this Parakeet-tdt-0.6b-v3 is governed by the NVIDIA open model licence agreement"
- PARA:41 (NVIDIA build page, Licensing row, read 2026-12-06): "Use of this model is governed by the NVIDIA API Trial Terms of Service"
- PARA:44 (NVIDIA build page, Use Case Restrictions row): "Abide by CC-BY-4.0 License"
- PARA:81-85 records the same conflict inside the NVIDIA page.

**C2. Silero VAD model licence (row 13).**
- A0c:65: "silero_vad.onnx" under MIT, "Copyright (c) 2020-present Silero Team" (LICENSE in ricky0123/vad)
- A0a:85: "MIT per GitHub LICENSE shown as "MIT License"" vs "A PyPI 6.1.0 page showed "CC BY-NC 4.0" (search snippet), not confirmed on primary source."

**C3. Piper code licence (row 25).**
- A0b:31: PyPI `info.license` "GPL-3.0-or-later" (successor repo) vs sidebar "MIT license" (archived rhasspy/piper repo, A0b:31)
- T1082:180: "GPL-3.0-or-later (F11) ... the original MIT repository was archived 2025-08"

**C4. Windows natural voices and default-voice terms (row 24).**
- A0b:14: "no official licence text found"; a Microsoft Q&A community answer "says commercial use needs a commercial licence, flagged by Microsoft as not guaranteed"
- T1082:179: "(default Windows voices: free, offline)"

**C5. TEN VAD label (row 16).**
- A0a:95: README "licensed pursuant to the Apache 2.0 with additional conditions"
- A0a:95: "Gitee mirror says Apache-2.0 only: conflict."

**C6. Piper voice model licence (row 26).**
- A0b:33: HF `rhasspy/piper-voices` card "`license: mit`"
- T1082:181: "separate files with their own licences `[?]`"

**C7. espeakng-loader licence (row 28).**
- T1082:185: "GPL (F13, tagged `[I]` by the researcher)"
- A0b:51: PyPI for `espeakng-loader` 0.2.4 "gives `info.license` null and no licence text"

**C8. PyQt6 binding licence (row 35).**
- A0c:38: `license_expression` "GPL-3.0-only"; description "PyQt6 is released under the GPL v3 license and under a commercial license that"
- T1082:105: "the easy LGPL case (F23)"
- T1082:149: "GPLv3 **or** commercial `[?]`"
- T1082 gives both readings in its own file (lines 105 and 149). A0c:44 records this as a conflict.

## 3. Discrepancies between documents

Facts where two documents differ on the same point (dates, names, terms, pointers). These are listed, not resolved.

- **D1. Silero licence stated as settled in V2.** V2:249 says "Silero VAD v6 (MIT) natively". A0a:85 says the licence is a conflict and "Treat as a conflict to close with the repo's release file." V2:78 called it "a separate open item (survey §8, open question 5)" before fyq592; it now reads "a separate open item" and points to A0a candidate 8 and Gaps item 5 at line 132. A0a §8 is the Silero VAD candidate (A0a:81) and the open question is A0a:132 under "Gaps"; the V2:78 pointer is not wrong, only imprecise (fixed in V2 by fyq592).
- **D2. Piper archive date.** A0b:30 quotes the GitHub notice "archived by the owner on Oct 6, 2025". The same line says T-1082 gives "2025-08". T1082:180 says "the original MIT repository was archived 2025-08". A0b:30 gives 2025-10-06; T1082:180 gives 2025-08.
- **D3. PyQt6 licence inside T1082.** T1082:105 says "the easy LGPL case (F23)". T1082:149 says "GPLv3 **or** commercial `[?]`". Same file, two readings (also C8).
- **D4. Parakeet licence in T1082 predates the conflict.** T1082:175 (dated 2026-11-09, T1082:3) says "CC-BY-4.0 (F7)" with no conflict. PARA:38 and V2:78 (2026-12-03) record the NVIDIA conflict. T1082 does not reflect the later check.
- **D5. Moonshine non-English terms.** T1082:178: "its non-English legacy models are **non-commercial** (F9)". A0a:73: "a "Moonshine AI Community License" applies to non-English models, non-commercial above $1M revenue ... Not seen on a primary source."
- **D6. Windows speech research status.** V2:297 says "Windows' built-in speech synthesis (surveyed in `docs/research/2026-12-v2-a0b-tts-survey.md`, candidate 1)". V2:87 (row 22) says "Windows TTS was surveyed ...; tray and hotkey options were not researched". Coverage, not licence.
- **D7. Facts T1082 left open and later surveys closed.** Not conflicts. T1082:173 says pywhispercpp is "not stated in the reports"; A0a:23 gives MIT. T1082:184 says kokoro-onnx is "not stated in the reports"; A0b:48 gives MIT. T1082:150 leaves PyQt6-WebEngine "[?]"; A0c:40 gives GPL-3.0-only (registry).
- **D8. Not licence, noted only.** V2:76 says "onnxruntime 1.30 has no Windows wheel for Python 3.10". A0a:125 says onnxruntime 1.32.0 "requires_python >=3.11". A0b:52 repeats the 1.32.0 point.

## 4. Owner questions

Authority is taken from the sources. None of them names a person. Each question has at most one recommendation, marked with its source. "None in sources" means no source gives one.

0. **Who rules on licences?** Authority: none named. V2:78 says "a person with authority"; PARA:124 asks counsel and names no person; T1082 §7 and A0c:149 say "the owner". Recommendation: none in sources.
1. **Which NVIDIA licence governs Parakeet TDT v3 (C1)?** Authority: "a person with authority" (V2:78); PARA:124 asks counsel. Blocks PV-1 acceptance, PV-2 engine choice, NOTICE text and bundling (V2:78). Recommendation from PARA:124: treat the licence as UNRESOLVED for any gate or shipping decision; an internal benchmark may run only if it ships nothing, and its result is not used to pass PV-1 or to choose PV-2.
2. **May any GPL component run in the Archeus process, or only out of process (Piper, espeak-ng, espeakng-loader)?** Authority: "the owner" (T1082 §7). Rule: "never imported by Archeus's own Python code" (T1082:232-235). Recommendation from T1082 §4(c): the sidecar shape, GPL parts downloaded and not bundled (T1082:228-232).
3. **Does kokoro-onnx run in process, given the GPL loader it pulls in (row 28)?** Authority: "the owner" (T1082 §7). Recommendation from T1082:185 (an [I] inference by its author): kokoro-onnx must run as a sidecar.
4. **Which Qt binding ships: keep PyQt6 (GPL-3.0-only per registry) or swap to PySide6?** Authority: owner decision item 97 (T1082:313; A0c:123). Recommendation from T1082:262 (researcher verdict F1, not verified): "adopt, with an LGPL notice and a relink path" for PySide6.
5. **Is an MIT repo with an optional user-installed GPL toolkit acceptable, or must the repo be GPL-free end to end?** Authority: "the owner" (T1082:316-318). Recommendation: none in sources ("Options only; no recommendation").
6. **Which Silero licence applies to the model, MIT or CC BY-NC 4.0 (C2)?** Authority: none named. Recommendation from A0a:85: close the conflict against the repo's release file.
7. **Are Windows natural voices usable, and on what terms (C4)?** Authority: none named. Recommendation from A0b:119 (item 8): read the licence files for every voice used before any bundling or download is gated.
8. **Are Moonshine non-English models in scope, given the licence (D5, row 18)?** Authority: none named. Recommendation from A0a:131 (gap 4): read the primary licence file and confirm the revenue term.
9. **Which label applies to TEN VAD (C5)?** Authority: none named. Recommendation from A0a:95: "Read the LICENSE file before use."
10. **Is XTTS-v2 CPML non-commercial (row 34)?** Authority: none named. Recommendation: none in sources (the primary text was not readable, A0b:81).
11. **Will the desktop shell be a frozen single-file build?** Authority: "the owner" (T1082:319-320). Condition from T1082 §7: if yes, the LGPL relink package and the packaging-tool licence must be settled first. Recommendation: none in sources.
12. **Attribution text and sidecar boundary: fixed before or after the T-1082 engine benchmark?** Authority: "the owner" (T1082:323-325). Recommendation: none in sources.

## 5. Status counts

- CLEAR: 20 rows (1, 4, 5, 7, 9, 12, 14, 15, 17, 21, 22, 23, 29, 30, 31, 32, 33, 36, 37, 38)
- CONFLICT: 7 rows (11, 13, 16, 25, 26, 28, 35)
- UNKNOWN: 20 rows (2, 3, 6, 8, 10, 18, 19, 20, 24, 27, 34, 39, 40, 41, 42, 43, 44, 45, 46, 47)
- Total: 47 rows.

Row numbers in §5 are the numbers in column 1 of §1.

## 6. Not covered by any source

- Whisper model weights of any size (row 2): no source records a licence.
- Full licence texts that the sources could not read: CC-BY-4.0 legalcode (PARA:118, not fetched); CPML (A0b:81, 404); Qt for Python licence page (A0c:43, cut); Piper successor-repo LICENSE (A0b:31, 404); TEN VAD LICENSE file (A0a:133); onnxruntime-web (A0c:71); ONNX runtime under onnx-asr (T1082:176); Moonshine primary licence (A0a:131).
- Whether the NVIDIA Open Model License version on the page is the one meant for Parakeet (PARA:115).
- Windows built-in speech recognition licence (row 20), and the licence of the Windows voices beyond the terms quoted (row 24).
- Transitive dependencies of kokoro-onnx other than espeakng-loader: numpy, phonemizer (A0b:50); misaki G2P (A0b:58). Their licences are not in any source.
- Blazing licence beyond the V2 claim (row 19).
- Vosk licence: PyPI field empty (A0a:33).
- Silero v6 release date (A0a:86): not confirmed, so not used here.
- The vendored web/vendor postprocessing and shaders files in the shipped package (T1082:153, :321). Not a V2 component; their licence status is recorded only in T1082 §0 and §4(d).
- The MXC runtime licence notices (ADR-0053:105). Not a V2 speech component; not recorded here.
- Legal effect of any of the above: no source gives a legal reading (PARA:126).
- Licence of the CTranslate2 native build (row 3) and the faster-whisper CUDA path (T1082:171).

## 7. Primary-source follow-up

Source: `docs/research/2026-12-v2-licence-register-primary-sources.md` (sections 1 and 2). The rows below are the 23 rows that file attempted. The third column is that file's result. Row numbers are the column 1 numbers of section 1 here.

| Register row | Status in this register | Status in the primary-sources file |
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
