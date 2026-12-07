# V2 M11 note: pin the STT model file (option a of Q72)

Status: **DRAFT, not accepted. No decision.** Research note, docs only, base `36a4a08f`; no code, model, network or test. Owner questions: Q72 in
`D:\Archeus\.collab\runs\owner-questions-r55.md` (is M11 a new control: recommended yes),
and Q74 in the same file (where the pin lives: recommended repo manifest).
Sources: threat draft `docs/research/2026-12-v2-microphone-threat-entry-draft.md` (M11 row line 58,
section 2 line 78); paste note `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md` (M11 row line 56,
O5 line 90); PV-2 note `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md` ("pv2:n");
`docs/architecture/decisions/ADR-0054.md`; `docs/architecture/decisions/ADR-0051.md`.

## 1. Where a model file is read in the PV-2 design

- No engine is chosen. The candidates are Silero VAD, whisper.cpp and Parakeet TDT v3 (pv2:27).
  Parakeet is blocked for any shipping path (PAR-1, pv2:27 and :79). The PV-1 survey is open.
- Option A, the working option (pv2:68, XR-4 placement A): capture, VAD and STT run in a native
  sidecar process (pv2:58). The sidecar is the reader of the model file. Packaging of its Python
  environment is unverified (pv2:58, :102).
- Option B, SPA capture with WASM VAD (pv2:60): the model would be loaded by the page. It is not
  the working option, but the pin rule below must hold for it too. It needs a CSP change
  (`archeus/api/auth.py:42`, pv2:41).
- Where the model path comes from is not in any note or setting. Gap, for the slice to settle.
- Provenance that already exists in the design: `stt_model` and `stt_version` on each voice message
  (threat draft M5, line 37; pv2 test 5, line 78). They name the model but do not check its bytes.

## 2. What is pinned

- **Digest:** SHA-256 of the whole model file, as 64 lowercase hex characters. The same value rule as
  the existing pins (`archeus/node/mxc_pins.py:40-48`, `check_files`: a full lowercase SHA-256 or no pin).
- **Algorithm:** SHA-256 only. It is the one algorithm in use for file pins (`archeus/node/staging.py:67-72`,
  `_sha`, read in 1 MiB chunks).
- **Size in bytes:** pinned beside the digest. A size mismatch is a cheap first refusal. The staging
  inventory already keeps `[size, sha]` per file (`archeus/node/staging.py:194`).
- **Identity:** model name and version, the same pair as `stt_model` and `stt_version` (threat draft M5).
- **Not covered:** the engine library or binary. M11 also names "a patched engine file". It needs its own
  pin row in the same format once an engine is chosen. This note pins the model file only.

## 3. Where the pin lives and who writes it

- **Option (a), repo manifest (recommended).** A JSON file in the package beside the code, with a digest
  constant in code, the way `archeus/node/mxc_pins.json` and `PINS_DIGEST` work (`mxc_pins.py:18-19`).
  Load refuses when the manifest does not match its constant (`mxc_pins.py:71-72`). A model update is a
  reviewed commit that changes the entry and the constant together.
- **Option (b), release asset or user home file.** The pin ships with the model download, or sits in the
  user's home folder next to the model.
- **Recommendation: (a).** The M11 actor is a local process running as the user. A file in the user's home
  can be rewritten by that process, so it proves nothing. A repo commit leaves a review record. The cost is
  one commit per model update (section 6). Option (b) fits only if models must change without a release.
  Owner decides (Q74).
- The pin covers the model file only; a process that can write the repo can also change code (same limit as the MXC pins).

## 4. When the check runs

- **At every load**, not only at install: at each sidecar start and each model reload. A check at install
  alone misses a swap made after install, which is the M11 threat.
- **Before the microphone opens.** The load check runs when the sidecar starts, so a refused model never
  reaches the act. Push-to-talk opens the microphone only on the act (pv2:25, ADR-0050 section 2).
- **One read.** Read the bytes once, hash them and load from those same bytes. `archeus/harnesses/sources.py:140-146`
  (`_pinned_json`) does this: "the bytes hashed are the bytes parsed". If the engine API takes only a path,
  the slice must say so: hash, then open, leaves a time-of-check gap. A full-file hash per load has no measured cost yet.

## 5. The refusal: what the user sees, and the audit trail

- The sidecar does not load the model and does not open the microphone. Voice stays off. Typed text is
  not affected (typed input has no model).
- **User sees:** one plain line in the client that voice is off because the speech model does not match its
  reviewed hash. No file path, no digest, no model contents. Exact wording is for the slice.
- **Audit trail:** the sidecar log records the time, the engine id and an error code: `model_pin_mismatch`,
  `model_missing` or `model_size_mismatch`. This follows the sidecar-log rule already in the Q-A1 answers
  (`r59:48`, Q-A1-11: times, durations, engine id, error codes only). No path and no digest go in that log.
- **Core side:** whether Core also records a refused load (an Attention item, or a row on the execution
  inventory) is open and waits on O5. Not asked yet.
- **Existing precedent for a load-time refusal:** a project's `.mcp.json` opted in with a pinned digest is
  excluded when the file changes, with reason `mcp_changed` (`archeus/harnesses/sources.py:380-384`). The
  inventory of what loaded is stored as an Artifact (`archeus/core/application/executions.py:297-305`,
  ADR-0051 Decision 2, the ADR-0049 rule: "the execution records the inventory of what loaded"). Both are the pattern to copy.

## 6. How a model update replaces the pin

1. Obtain the new file outside the models folder. Compute its size and SHA-256.
2. A reviewer checks the source and the licence first. The licence register is a separate gate: the
   Whisper weights row (register row 2, `docs/research/2026-12-v2-licence-register.md` line 50) has two
   conflicting licence statements, and Parakeet
   is blocked (PAR-1). A pin does not replace the licence check.
3. One reviewed commit changes the manifest entry (digest, size, version) and bumps the manifest digest constant.
4. Until that commit lands, the old pin stays and the new file is refused with `model_pin_mismatch`.
   No fallback to the old file, no "trust on first use". The old file is removed in the same step.

## 7. Tests a later slice must add

Names follow `tests/v1/unit/test_pv20_mxc_pins.py`, which already pins the same rules for the MXC SDK. None is
written here.

1. `test_a_model_whose_hash_differs_from_its_pin_is_refused`: a changed byte gives `model_pin_mismatch` at load (threat draft line 78-79).
2. `test_a_model_of_another_size_is_refused_before_hashing`: size is checked first and refuses without reading the file.
3. `test_an_unset_model_pin_refuses_every_load`: an `UNSET` pin refuses (mirrors `test_an_unset_pin_refuses_every_use`, line 92).
4. `test_a_model_pin_changed_without_the_digest_bump_is_refused`: a manifest edit without the constant bump is refused (mirrors line 100).
5. `test_the_model_is_hashed_again_on_every_reload_not_only_at_install`: a file swapped after install is refused on the next sidecar start.
6. `test_the_bytes_hashed_are_the_bytes_the_engine_loads`: one read; the loader gets the hashed bytes (pattern of `sources.py:140`).
7. `test_a_missing_model_file_refuses_with_its_own_code`: missing gives `model_missing`, not a mismatch.
8. `test_a_refused_load_logs_an_error_code_and_no_path`: the sidecar log holds only the Q-A1-11 fields.
9. `test_no_capture_starts_while_the_model_load_is_refused`: the microphone stays closed after a refused load, even on an act.
10. `test_voice_message_records_model_name_version_and_digest`: provenance on each voice `Message` (threat draft M5, O5).
11. `test_the_manifest_digest_constant_matches_the_manifest`: the committed manifest is the reviewed one (mirrors line 72).

## 8. What exists in the code, and what does not

- **Exists, reuse:** `mxc_pins.check_files` and the `PINS_DIGEST` load check (`archeus/node/mxc_pins.py`);
  `staging._sha` (`archeus/node/staging.py:67`); `sources._pinned_json` (`archeus/harnesses/sources.py:140`).
- **Exists, not a precedent:** `authorization.policy_version` (`archeus/core/application/authorization.py:115-120`)
  is a stamp over rules, not a file pin (Q72). The token hash (`archeus/api/auth.py:57`) and the PIN hash
  (`archeus/core/application/commands.py:108`) hash secrets, not files.
- **Exists, scope open:** the MXC pins (`mxc_pins.json`, `staging.mxc_sdk_pins`, `:319`). ADR-0054 line 61
  says the MXC pin set is no longer needed for the boundary; keep or delete is decided with the code.
- **Does not exist:** any STT, VAD or audio code (pv2:33-37); a model loader; a model manifest; a model path
  setting; a refusal code for a model; any test of a model file.

## 9. Open points

- Q72 (new control or not, rec. a) and Q74 (pin location, rec. a repo manifest): owner.
- Refusal visible to Core: waits on O5. Engine library pin: when an engine is chosen. Hash cost: A0a sample.
