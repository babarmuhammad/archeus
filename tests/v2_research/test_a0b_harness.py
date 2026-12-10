"""Tests for tools/v2_research/a0b_bench.py (V2-A0b harness). No audio files, no model, no network."""
import array
import importlib.util
import json
import pathlib
import socket
import threading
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


def _two_rows(tmp_path):
    return _write_manifest(tmp_path / "m.jsonl", [_sent(id="s1"), _sent(id="s2")])


def _pcm(sr, n):
    return sr, b"\x00" * (2 * n)


def test_zero_chunk_stream_is_recorded_and_sweep_goes_on(tmp_path, monkeypatch):
    def fake(text, voice):
        if text == "bad":
            return 16000, (c for c in [])
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    manifest = _write_manifest(tmp_path / "m.jsonl", [_sent(id="s1", text="bad"), _sent(id="s2")])
    out = tmp_path / "out.jsonl"
    assert bench.main(["--manifest", manifest, "--engine", "fake", "--out", str(out)]) == 1
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in lines] == ["s1", "s2"]
    assert "no chunks" in lines[0]["error"]
    assert lines[1]["error"] is None


@pytest.mark.parametrize("sr", [0, None])
def test_bad_sample_rate_is_recorded_not_raised(sr):
    rec = bench.run_sentence("fake", lambda t, v: (sr, b"\x00" * 4), _sent())
    assert rec["error"] is not None
    assert rec["audio_duration_s"] is None
    assert rec["rtf"] is None


def test_array_chunk_is_refused_not_counted_by_length():
    def fake(text, voice):
        return 16000, (array.array("h", [0] * 16000) for _ in range(1))
    rec = bench.run_sentence("fake", fake, _sent())
    assert rec["error"] is not None and "bytes" in rec["error"]
    assert rec["audio_bytes"] is None
    assert rec["rtf"] is None


def test_no_network_flag_refuses_socket_in_adapter_and_fails_run(tmp_path, monkeypatch):
    orig = socket.create_connection

    def fake(text, voice):
        assert socket.create_connection is not orig, "guard missing: refusing to connect"
        try:
            socket.create_connection(("127.0.0.1", 9), timeout=1)
        except OSError:
            pass
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    out = tmp_path / "out.jsonl"
    rc = bench.main(["--manifest", _write_manifest(tmp_path / "m.jsonl", [_sent()]),
                     "--engine", "fake", "--out", str(out), "--no-network"])
    assert rc == 1
    net = json.loads(out.read_text(encoding="utf-8").splitlines()[-1])["no_network"]
    assert net["attempts"] and net["attempts"][0]["call"] == "socket.create_connection"
    assert socket.create_connection is orig


def test_clean_run_with_no_network_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setitem(bench.ENGINES, "fake", lambda t, v: _pcm(16000, 16000))
    out = tmp_path / "out.jsonl"
    rc = bench.main(["--manifest", _write_manifest(tmp_path / "m.jsonl", [_sent()]),
                     "--engine", "fake", "--out", str(out), "--no-network"])
    assert rc == 0
    net = json.loads(out.read_text(encoding="utf-8").splitlines()[-1])["no_network"]
    assert net["attempts"] == []


def test_run_over_time_limit_is_recorded_and_ends_the_sweep(tmp_path, monkeypatch):
    release = threading.Event()

    def fake(text, voice):
        if text == "hang":
            release.wait(5)
        return _pcm(16000, 16000)
    monkeypatch.setitem(bench.ENGINES, "fake", fake)
    monkeypatch.setattr(bench, "RUN_TIMEOUT_S", 0.2)
    manifest = _write_manifest(tmp_path / "m.jsonl", [_sent(id="s1", text="hang"), _sent(id="s2")])
    out = tmp_path / "out.jsonl"
    try:
        assert bench.main(["--manifest", manifest, "--engine", "fake", "--out", str(out)]) == 1
    finally:
        release.set()
    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["error"].startswith("TimeoutError")
    assert lines[0]["peak_ram_mb"] is None
    assert len(lines) == 1, "the next sentence started while the timed-out thread still ran"


def test_existing_out_file_is_refused_without_overwrite(tmp_path, monkeypatch):
    monkeypatch.setitem(bench.ENGINES, "fake", lambda t, v: _pcm(16000, 16000))
    out = tmp_path / "out.jsonl"
    out.write_text("PREVIOUS RUN\n", encoding="utf-8")
    manifest = _write_manifest(tmp_path / "m.jsonl", [_sent()])
    with pytest.raises(SystemExit):
        bench.main(["--manifest", manifest, "--engine", "fake", "--out", str(out)])
    assert out.read_text(encoding="utf-8") == "PREVIOUS RUN\n"
    assert bench.main(["--manifest", manifest, "--engine", "fake", "--out", str(out), "--overwrite"]) == 0
    assert "PREVIOUS RUN" not in out.read_text(encoding="utf-8")


def test_manifest_with_utf8_bom_is_read(tmp_path):
    path = tmp_path / "m.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(_sent()).encode("utf-8") + b"\n")
    assert bench.load_manifest(str(path))[0]["id"] == "s1"


def test_failed_run_has_null_peak_ram():
    rec = bench.run_sentence("fake", lambda t, v: 1 / 0, _sent())
    assert rec["error"].startswith("ZeroDivisionError")
    assert rec["peak_ram_mb"] is None
