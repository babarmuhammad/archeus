"""Tests for tools/v2_research/a0b_bench.py (V2-A0b harness). No audio files, no model, no network."""
import importlib.util
import json
import pathlib
import time

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0b_bench.py"
_spec = importlib.util.spec_from_file_location("a0b_bench", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


def _sent(**over):
    row = {"id": "s1", "text": "open the mission board", "language": "en", "voice": "v1"}
    row.update(over)
    return row


def _write_manifest(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def test_manifest_refuses_missing_field(tmp_path):
    path = _write_manifest(tmp_path / "m.jsonl", [{"id": "s1", "text": "hi", "language": "en"}])
    with pytest.raises(ValueError, match="voice"):
        bench.load_manifest(path)


def test_pcm_bytes_give_duration_and_rtf(monkeypatch):
    def fake(text, voice):
        time.sleep(0.05)
        return 22050, b"\x00" * 44100  # 44100 bytes / (22050 * 2) = 1.0 s
    rec = bench.run_sentence("fake", fake, _sent())
    assert rec["error"] is None
    assert rec["sample_rate"] == 22050
    assert rec["audio_bytes"] == 44100
    assert rec["audio_duration_s"] == 1.0
    assert rec["total_synthesis_s"] >= 0.05
    assert rec["rtf"] == pytest.approx(rec["total_synthesis_s"] / 1.0, abs=1e-4)
    assert rec["time_to_first_chunk_s"] == rec["total_synthesis_s"]


def test_chunked_engine_first_chunk_before_total():
    def fake(text, voice):
        def gen():
            yield b"\x00" * 3200
            time.sleep(0.05)
            yield b"\x00" * 3200
        return 16000, gen()  # 6400 bytes / (16000 * 2) = 0.2 s
    rec = bench.run_sentence("fake", fake, _sent())
    assert rec["error"] is None
    assert rec["audio_duration_s"] == 0.2
    assert rec["time_to_first_chunk_s"] < rec["total_synthesis_s"]
    assert rec["total_synthesis_s"] >= 0.05


def test_stub_error_is_recorded_and_exit_code_is_one(tmp_path):
    manifest = _write_manifest(tmp_path / "m.jsonl", [_sent()])
    out = tmp_path / "out.jsonl"
    assert bench.main(["--manifest", manifest, "--engine", "piper", "--out", str(out)]) == 1
    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["error"].startswith("NotImplementedError")
    assert "piper" in rec["error"]
    assert rec["audio_bytes"] is None
