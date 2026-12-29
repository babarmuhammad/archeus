"""Tests for tools/v2_research/a0a_bench.py (V2-A0a harness). No audio files."""
import importlib.util
import json
import pathlib
import time

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

def _clip(**over):
    row = {"audio": "clip1.wav", "reference": "a b c", "language": "en",
           "condition": "clean", "duration_s": 2.0}
    row.update(over)
    return row


def _write_manifest(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def test_wer_exact_match_is_zero():
    assert bench.wer("a b c", "a b c") == 0.0


def test_wer_one_substitution():
    assert bench.wer("a b c", "a x c") == pytest.approx(1 / 3)


def test_wer_one_insertion():
    assert bench.wer("a b c", "a b c d") == pytest.approx(1 / 3)


def test_wer_one_deletion():
    assert bench.wer("a b c", "a c") == pytest.approx(1 / 3)


def test_wer_empty_reference():
    assert bench.wer("", "") == 0.0
    assert bench.wer("", "x") == 1.0


def test_manifest_refuses_missing_field(tmp_path):
    row = _clip()
    del row["condition"]
    path = _write_manifest(tmp_path / "m.jsonl", [row])
    with pytest.raises(ValueError, match="condition"):
        bench.load_manifest(path)


def test_json_line_shape_with_fake_engine(tmp_path, monkeypatch):
    rows = [_clip(), _clip(audio="clip2.wav", reference="x y", duration_s=4.0)]
    manifest = _write_manifest(tmp_path / "m.jsonl", rows)
    answers = {"clip1.wav": "a b c", "clip2.wav": "x"}
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: answers[audio])
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", manifest, "--engine", "faster-whisper", "--out", str(out)])

    assert rc == 0
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    expected_keys = {"engine", "audio", "language", "condition", "audio_duration_s",
                     "hypothesis", "wer", "processing_time_s", "rtf", "cpu_time_s",
                     "false_start", "false_stop", "first_partial_s", "peak_ram_mb", "load_s", "decode_s",
                     "error"}
    for rec in lines:
        assert set(rec) == expected_keys
        assert rec["engine"] == "faster-whisper"
        assert rec["error"] is None
        assert rec["processing_time_s"] >= 0
        assert rec["cpu_time_s"] >= 0
    assert lines[0]["wer"] == 0.0
    assert lines[1]["wer"] == pytest.approx(0.5)
    assert lines[1]["rtf"] >= 0
    assert lines[0]["false_stop"] is False and lines[0]["false_start"] is None


def test_vad_proxy_flags_on_silence_and_speech(tmp_path, monkeypatch):
    rows = [_clip(audio="sil.wav", reference="", condition="silence"),
            _clip(audio="noise.wav", reference="", condition="noise"),
            _clip(audio="speech.wav", reference="a b", condition="clean")]
    manifest = _write_manifest(tmp_path / "m.jsonl", rows)
    answers = {"sil.wav": "", "noise.wav": "uh", "speech.wav": ""}
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: answers[audio])
    out = tmp_path / "out.jsonl"

    bench.main(["--manifest", manifest, "--engine", "faster-whisper", "--out", str(out), "--limit", "0"])

    sil, noise, speech = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert sil["false_start"] is False
    assert noise["false_start"] is True
    assert speech["false_stop"] is True and speech["false_start"] is None


def test_streaming_engine_first_partial_before_final(tmp_path, monkeypatch):
    def streaming(audio):
        time.sleep(0.05)
        yield "a b"
        time.sleep(0.3)
        yield "a b c"

    manifest = _write_manifest(tmp_path / "m.jsonl", [_clip()])
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", streaming)
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", manifest, "--engine", "faster-whisper", "--out", str(out), "--limit", "0"])

    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rc == 0
    assert rec["hypothesis"] == "a b c"
    assert rec["wer"] == 0.0
    assert 0 < rec["first_partial_s"] < rec["processing_time_s"]
    assert rec["peak_ram_mb"] > 0


def test_plain_engine_first_partial_is_null(tmp_path, monkeypatch):
    manifest = _write_manifest(tmp_path / "m.jsonl", [_clip()])
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: "a b c")
    out = tmp_path / "out.jsonl"

    bench.main(["--manifest", manifest, "--engine", "faster-whisper", "--out", str(out), "--limit", "0"])

    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["first_partial_s"] is None
    assert rec["peak_ram_mb"] > 0


def test_peak_ram_is_positive_on_this_platform():
    assert bench.peak_ram_mb() > 0


def test_stub_engine_error_is_recorded_and_named(tmp_path):
    manifest = _write_manifest(tmp_path / "m.jsonl", [_clip()])
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", manifest, "--engine", "whisper-cpp", "--out", str(out), "--limit", "0"])

    assert rc == 1
    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["error"].startswith("NotImplementedError")
    assert "whisper-cpp" in rec["error"]
    assert rec["wer"] is None
