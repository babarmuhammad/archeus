"""Text normalisation and clip keys for tools/v2_research/a0a_bench.py. No audio, no network."""
import importlib.util
import json
import pathlib

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


def test_wer_ignores_case_and_punctuation():
    assert bench.wer("HELLO, World!", "hello world") == 0.0


def test_wer_normalises_hypothesis_too():
    assert bench.wer("ciao mondo", "Ciao, Mondo.") == 0.0


def test_normalise_keeps_italian_apostrophe_inside_a_word():
    assert bench.normalise("L'acqua") == "l'acqua"
    assert bench.normalise("L\u2019acqua").split() == ["l'acqua"]


def test_normalise_nfc_makes_composed_and_decomposed_equal():
    assert bench.normalise("caff\u00e8") == bench.normalise("caffe\u0300")


def test_normalise_collapses_whitespace():
    assert bench.normalise("  a\t b \n c  ") == "a b c"


def test_empty_reference_convention_kept():
    assert bench.wer("", "") == 0.0
    assert bench.wer("", "x") == 1.0


def test_punctuation_only_reference_counts_as_empty():
    assert bench.wer("...", "") == 0.0


def test_rows_sharing_a_fleurs_style_id_stay_separate(tmp_path, monkeypatch):
    rows = [
        {"audio": "a/0001.wav", "reference": "ciao", "language": "it", "condition": "Italian",
         "duration_s": 2.0, "id": "14"},
        {"audio": "b/0002.wav", "reference": "ciao", "language": "it", "condition": "Italian",
         "duration_s": 2.0, "id": "14"},
    ]
    man = tmp_path / "m.jsonl"
    man.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    out = tmp_path / "o.jsonl"
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: "ciao")
    assert bench.main(["--manifest", str(man), "--engine", "faster-whisper", "--out", str(out), "--limit", "0"]) == 0
    recs = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["audio"] for r in recs] == ["a/0001.wav", "b/0002.wav"]
