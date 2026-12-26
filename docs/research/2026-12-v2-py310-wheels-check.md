# V2 Python 3.10 wheels check (card fyq1081, conflict C7 / readiness row E24)

Read date: 2026-12-07 (UTC). Phase A0, kind research. Research only: nothing installed, no pip, no wheel downloaded.
Method: unauthenticated GET of the PyPI JSON API (`https://pypi.org/pypi/<name>/json` and `https://pypi.org/pypi/<name>/<version>/json`), User-Agent `archeus-research/0.1`. Upload times are the PyPI `upload_time` field (UTC). Raw JSON is kept in the card's scratch folder, not in the repo.

## Question

Which versions of the four STT-related packages install on Python 3.10 on Windows x64, and is V2:76 and the survey line 125 right?

## Facts (PyPI index)

| Package | Version | Role | requires_python | Windows x64 Python 3.10 wheel | Other Windows wheels (names) | Upload (UTC) |
|---|---|---|---|---|---|---|
| onnxruntime | 1.30.0 | named in V2:76 | >=3.11 | none | cp311, cp312, cp313, cp314 win_amd64 and win_arm64 | 2026-09-10 |
| onnxruntime | 1.32.0 | latest on the index; named in survey :125 | >=3.11 | none | cp311, cp312, cp313, cp314 win_amd64 and win_arm64 | 2026-11-13 |
| onnxruntime | 1.23.2 | newest release with a cp310 Windows wheel | >=3.10 (file) | `onnxruntime-1.23.2-cp310-cp310-win_amd64.whl` | (not listed) | 2025-10-27 |
| onnxruntime | 1.25.0 to 1.32.0 | all releases after 1.23.2 (1.24.0 is not on the index) | not checked per release (1.30.0 and 1.32.0 are >=3.11) | none (checked for every release in the index) | not listed per release | not listed per release |
| ctranslate2 | 4.9.2 | pinned in `tools/v2_research/requirements-a0a.txt`; latest | >=3.9 | `ctranslate2-4.9.2-cp310-cp310-win_amd64.whl` | cp311, cp312, cp313, cp314, cp315, cp39 win_amd64 | 2026-12-04 |
| ctranslate2 | 4.9.1 | named in the licence register (`:48`) | >=3.9 | `ctranslate2-4.9.1-cp310-cp310-win_amd64.whl` | (not listed) | 2026-11-22 |
| faster-whisper | 1.2.1 | pinned; latest | >=3.9 | not needed: pure Python wheel | `faster_whisper-1.2.1-py3-none-any.whl` only | 2025-10-31 |
| sherpa-onnx | 2.0.3 | latest; named in survey row 8 | >=3.7 | `sherpa_onnx-2.0.3-cp310-cp310-win_amd64.whl` | cp310 win32, cp311 to cp315 win32, win_amd64, win_arm64; cp37, cp38, cp39 win_amd64; sdist `sherpa_onnx-2.0.3.tar.gz` | 2026-11-22 |

Notes on the table:
- onnxruntime 1.23.2 is the last release on the index with a cp310 win_amd64 wheel. Older releases have one too (for example 1.20.1, uploaded 2024-11-21).
- The 1.30.0 and 1.32.0 `requires_python` value is `>=3.11` as stated on the index. The classifiers were not checked.
- The `requires_python` of the cp310 file for 1.23.2 is `>=3.10`.
- faster-whisper has no native code. Its Python 3.10 install depends on the CTranslate2 wheel above.
- sherpa-onnx 2.0.3 is not pinned in `tools/v2_research/requirements-a0a.txt`; the row is recorded because the readiness note names it.

## Verdicts on the two statements

- V2:76 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, row 11): "onnxruntime 1.30 has no Windows wheel for Python 3.10 (1.30.0 requires Python >=3.11, no cp310 win_amd64 wheel)". RIGHT for 1.30.0. The sentence is version-specific and the index confirms it. It is WRONG if read as "onnxruntime has no Windows wheel for Python 3.10": 1.23.2 has one.
- Survey line 125 (`docs/research/2026-12-v2-a0a-survey.md`): "onnxruntime 1.32.0 requires Python >=3.11". RIGHT. The index gives `requires_python` `>=3.11` for 1.32.0. The survey's wording about 1.32.0 is accurate, and it does not say that no older release has a cp310 wheel.
- Survey line 151 says the 1.30 claim is "not re-verified". That is stale: the index check above (and the earlier card fyq1029 read) confirm the 1.30.0 claim.

So the two statements are not in conflict. They are about different versions. The conflict was a scope gap in V2:76's wording, which can be read as a claim about onnxruntime as a whole.

## Open after this check (not decided here)

- Which onnxruntime version (1.23.2, or a Python 3.11+ environment for 1.30.0 or 1.32.0) the STT sidecar uses. This is the owner's call under Q-A1-9 (`owner-answers-r59.md:48`).
- ctranslate2 4.9.1 vs 4.9.2 (licence register `:48` vs requirements pin). The index has cp310 wheels for both. The choice is the owner's (the requirements file already says so).
- Install and runtime behaviour in a clean Python 3.10 venv was not tested (the readiness gap list and W7 cover it, with the heavy-process check).
