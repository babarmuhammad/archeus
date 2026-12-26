"""Endpoint latency measure of tools/v2_research/a0a_bench.py (design: docs/research/2026-12-v2-a1-endpoint-latency-design.md).

Fake adapters and a fake clock only: no engine, no model, no network, no real audio.
"""
import importlib.util
import json
import math
import pathlib
import wave

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench_endpoint", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


class FakeClock:
    def __init__(self, overshoot=0.0):
        self.now = 0.0
        self.overshoot = overshoot

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds + self.overshoot


def _write_wav(path, seconds, rate=16000, channels=1, width=2):
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * frames * channels)
    return str(path)


def _speech(**over):
    row = {"audio": "s1.wav", "reference": "a b c", "language": "en", "condition": "clean",
           "duration_s": 1.0, "speech_end_s": 0.4}
    row.update(over)
    return row


def _manifest(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def _drain_then_yield(text):
    def adapter(frames):
        for _ in frames:
            pass
        yield text
    return adapter


def _run(adapter, clock, clip=None, **over):
    kwargs = dict(device="cpu", run_index=1, start="cold", cpu_load=None, clock=clock, sleep=clock.sleep)
    kwargs.update(over)
    return bench.endpoint_row("fake", adapter, clip or _speech(), **kwargs)


def test_endpoint_manifest_refuses_speech_clip_without_speech_end(tmp_path):
    man = _manifest(tmp_path / "m.jsonl", [_speech(audio="a.wav"), _speech(audio="b.wav", speech_end_s=None)])
    with pytest.raises(ValueError, match=r"m\.jsonl:2: .*speech_end_s"):
        bench.main(["--manifest", man, "--engine", "faster-whisper", "--endpoint-out", str(tmp_path / "e.jsonl")])


def test_endpoint_manifest_refuses_speech_end_past_the_clip(tmp_path):
    man = _manifest(tmp_path / "m.jsonl", [_speech(speech_end_s=1.5)])
    with pytest.raises(ValueError, match=r"m\.jsonl:1: .*speech_end_s"):
        bench.main(["--manifest", man, "--engine", "faster-whisper", "--endpoint-out", str(tmp_path / "e.jsonl")])


def test_endpoint_skips_silence_clips_without_speech_end(tmp_path, monkeypatch):
    sil = {"audio": "sil.wav", "reference": "", "language": "en", "condition": "silence", "duration_s": 1.0,
           "speech_end_s": None}
    man = _manifest(tmp_path / "m.jsonl", [sil])
    monkeypatch.setitem(bench.STREAM_ENGINES, "fake", _drain_then_yield("x"))
    monkeypatch.setitem(bench.ENGINES, "fake", None)
    out = tmp_path / "e.jsonl"

    rc = bench.main(["--manifest", man, "--engine", "fake", "--endpoint-out", str(out), "--runs", "1"])

    assert rc == 0
    assert out.read_text(encoding="utf-8") == ""


def test_read_frames_refuses_anything_but_16k_mono_16bit(tmp_path):
    for kwargs in ({"rate": 8000}, {"channels": 2}, {"width": 1}):
        path = _write_wav(tmp_path / f"bad_{len(kwargs)}_{list(kwargs)[0]}.wav", 0.5, **kwargs)
        with pytest.raises(ValueError, match="16 kHz mono 16-bit"):
            bench.read_frames(path)


def test_read_frames_cuts_100ms_frames_and_pads_the_last(tmp_path):
    path = _write_wav(tmp_path / "x.wav", 0.25)  # 4000 samples = 8000 bytes = 2 frames and 1600 bytes

    frames = bench.read_frames(path)

    assert len(frames) == 3
    assert all(len(f) == 3200 for f in frames)
    assert frames[2][1600:] == b"\x00" * 1600


def test_latency_equals_trailing_silence_on_a_fake_clock(tmp_path):
    clock = FakeClock()
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(_drain_then_yield("a b c"), clock, clip=_speech(audio=wav, duration_s=1.0, speech_end_s=0.4))

    assert row["endpoint_error"] is None
    assert row["final_text_s"] == pytest.approx(1.0)
    assert row["trailing_silence_s"] == pytest.approx(0.6)
    assert row["endpoint_latency_s"] == pytest.approx(0.6)
    assert row["pacer_max_lag_s"] == 0.0
    assert row["wer"] == 0.0


def test_first_partial_is_kept_and_final_is_the_last_yield(tmp_path):
    def adapter(frames):
        for _ in frames:
            pass
        yield "a"
        yield "a b c"

    clock = FakeClock()
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(adapter, clock, clip=_speech(audio=wav))

    assert row["first_partial_s"] == pytest.approx(1.0)
    assert row["final_text_s"] == pytest.approx(1.0)
    assert row["hypothesis"] == "a b c"


def test_pacer_lag_over_50_ms_keeps_the_run_out_of_the_pool(tmp_path):
    clock = FakeClock(overshoot=0.06)
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(_drain_then_yield("a b c"), clock, clip=_speech(audio=wav))

    assert row["endpoint_error"] == "pacer lag"
    assert row["pacer_max_lag_s"] >= 0.05
    assert row["endpoint_latency_s"] is None


def test_adapter_error_wins_over_pacer_lag(tmp_path):
    def boom(frames):
        raise RuntimeError("boom")

    clock = FakeClock(overshoot=0.06)
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(boom, clock, clip=_speech(audio=wav))

    assert row["endpoint_error"] == "RuntimeError: boom"
    assert row["pacer_max_lag_s"] >= 0.05


def test_no_final_text_is_a_failed_run(tmp_path):
    def silent(frames):
        for _ in frames:
            pass
        return iter(())

    clock = FakeClock()
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(silent, clock, clip=_speech(audio=wav))

    assert row["endpoint_error"] == "no final text"
    assert row["endpoint_latency_s"] is None


def test_adapter_error_is_recorded_with_its_name(tmp_path):
    def broken(frames):
        raise RuntimeError("decoder fell over")
        yield  # pragma: no cover

    clock = FakeClock()
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    row = _run(broken, clock, clip=_speech(audio=wav))

    assert row["endpoint_error"] == "RuntimeError: decoder fell over"


def test_engine_without_streaming_adapter_is_recorded_not_measured(tmp_path):
    clock = FakeClock()
    row = _run(None, clock, clip=_speech(audio=_write_wav(tmp_path / "s1.wav", 1.0)))

    assert row["endpoint_error"] == "no streaming adapter"
    assert row["endpoint_latency_s"] is None


def test_stub_stream_engine_names_itself(tmp_path):
    clock = FakeClock()
    wav = _write_wav(tmp_path / "s1.wav", 1.0)
    # faster-whisper and whisper-cpp stream since fyq1083; sherpa-onnx is the one stub left
    row = _run(bench.STREAM_ENGINES["sherpa-onnx"], clock, clip=_speech(audio=wav))

    assert row["endpoint_error"].startswith("NotImplementedError")
    assert "sherpa-onnx" in row["endpoint_error"]


def test_endpoint_main_writes_run_index_and_cold_then_warm(tmp_path, monkeypatch):
    _write_wav(tmp_path / "s1.wav", 0.3)
    man = _manifest(tmp_path / "m.jsonl", [_speech(duration_s=0.3, speech_end_s=0.1)])
    monkeypatch.setitem(bench.STREAM_ENGINES, "fake", _drain_then_yield("a b c"))
    monkeypatch.setitem(bench.ENGINES, "fake", None)
    out = tmp_path / "e.jsonl"

    bench.main(["--manifest", man, "--engine", "fake", "--endpoint-out", str(out), "--runs", "3"])

    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["run_index"] for r in rows] == [1, 2, 3]
    assert [r["start"] for r in rows] == ["cold", "warm", "warm"]
    assert all(r["engine"] == "fake" and r["device"] == "cpu" for r in rows)


def test_endpoint_row_has_the_design_fields(tmp_path):
    clock = FakeClock()
    row = _run(_drain_then_yield("a b c"), clock, clip=_speech(audio=_write_wav(tmp_path / "s1.wav", 1.0)),
               cpu_load=12.5)

    assert set(row) == {"engine", "device", "audio", "condition", "language", "run_index", "start",
                        "speech_end_s", "trailing_silence_s", "first_partial_s", "final_text_s",
                        "endpoint_latency_s", "pacer_max_lag_s", "threads", "cpu_load_pct_before",
                        "hypothesis", "wer", "endpoint_error"}
    assert row["cpu_load_pct_before"] == 12.5


def test_nearest_rank_is_ceil_p_n_minus_one():
    values = list(range(1, 21))
    assert bench.nearest_rank(values, 0.5) == 10
    assert bench.nearest_rank(values, 0.95) == 19


def _row(i, clip, **over):
    row = {"engine": "fake", "device": "cpu", "condition": "clean", "threads": 2, "audio": f"c{clip}.wav",
           "endpoint_error": None, "endpoint_latency_s": 0.001 * (i + 1)}
    row.update(over)
    return row


def _cell(rows):
    cells = bench.summarise(rows)
    assert len(cells) == 1
    return cells[0]


def test_summary_prints_nothing_below_the_sample_floor():
    rows = [_row(i, i % 20) for i in range(59)]
    cell = _cell(rows)
    assert cell["clip_runs"] == 59
    assert cell["p50_s"] == "too few samples"
    assert cell["p95_s"] == "too few samples"
    assert cell["p99_s"] == "too few samples"


def test_summary_prints_p50_and_p95_at_60_clip_runs_over_20_clips():
    rows = [_row(i, i % 20) for i in range(60)]
    cell = _cell(rows)
    assert cell["p50_s"] == pytest.approx(0.030)
    assert cell["p95_s"] == pytest.approx(0.057)
    assert cell["p99_s"] == "too few samples"


def test_summary_needs_20_distinct_clips_too():
    rows = [_row(i, i % 10) for i in range(60)]
    assert _cell(rows)["p95_s"] == "too few samples"


def test_summary_counts_failed_runs_as_worst_and_prints_failed_at_p95():
    rows = [_row(i, i % 20) for i in range(56)]
    rows += [_row(i, i % 20, endpoint_error="no final text", endpoint_latency_s=None) for i in range(4)]
    cell = _cell(rows)
    assert cell["clip_runs"] == 60
    assert cell["failed_runs"] == 4
    assert cell["p95_s"] == "failed"


def test_summary_leaves_pacer_lag_runs_out_of_the_pool():
    rows = [_row(i, i % 20) for i in range(55)]
    rows += [_row(i, i % 20, endpoint_error="pacer lag", endpoint_latency_s=None) for i in range(5)]
    cell = _cell(rows)
    assert cell["clip_runs"] == 55
    assert cell["p95_s"] == "too few samples"


def test_summary_counts_the_pacer_lag_rows_it_drops():
    rows = [_row(i, i % 20) for i in range(55)]
    rows += [_row(i, i % 20, endpoint_error="pacer lag", endpoint_latency_s=None) for i in range(5)]
    assert _cell(rows)["pacer_lag_dropped"] == 5


def test_summary_keeps_a_cell_for_an_engine_whose_runs_all_lagged():
    rows = [_row(i, i % 20, endpoint_error="pacer lag", endpoint_latency_s=None) for i in range(3)]
    cell = _cell(rows)
    assert cell["clip_runs"] == 0
    assert cell["pacer_lag_dropped"] == 3


def test_summary_pools_by_engine_device_condition_and_threads():
    rows = [_row(i, i % 20) for i in range(60)] + [_row(i, i % 20, threads=4) for i in range(3)]
    cells = bench.summarise(rows)
    assert sorted(c["clip_runs"] for c in cells) == [3, 60]


def test_batch_key_set_is_unchanged_by_the_endpoint_code(tmp_path, monkeypatch):
    man = _manifest(tmp_path / "m.jsonl", [{"audio": "c.wav", "reference": "a", "language": "en",
                                            "condition": "clean", "duration_s": 1.0}])
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: "a")
    out = tmp_path / "o.jsonl"

    bench.main(["--manifest", man, "--engine", "faster-whisper", "--out", str(out), "--limit", "0"])

    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert "endpoint_latency_s" not in rec and "speech_end_s" not in rec
    assert math.isfinite(rec["wer"])


def test_whisper_cpp_endpoint_runs_are_all_cold(tmp_path, monkeypatch):
    # Codex r75-3: one process per clip, so no run of whisper.cpp is warm
    _write_wav(tmp_path / "s1.wav", 0.3)
    man = _manifest(tmp_path / "m.jsonl", [_speech(duration_s=0.3, speech_end_s=0.1)])
    monkeypatch.setitem(bench.STREAM_ENGINES, "whisper-cpp", _drain_then_yield("a b c"))
    out = tmp_path / "e.jsonl"

    bench.main(["--manifest", man, "--engine", "whisper-cpp", "--whisper-cpp", "x.exe", "--endpoint-out", str(out), "--runs", "3"])

    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["start"] for r in rows] == ["cold", "cold", "cold"]
