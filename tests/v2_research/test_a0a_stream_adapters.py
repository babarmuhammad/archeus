"""Streaming faster-whisper and whisper.cpp adapters of tools/v2_research/a0a_bench.py, against fakes only.

No real engine, no model, no network, no audio device: a fake faster_whisper module, a fake whisper.cpp
binary (a Python script run through sys.executable) and a fake clock.
"""
import importlib.util
import pathlib
import sys
import threading
import types
import wave

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench_stream", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

FRAME = b"\x00" * bench.FRAME_BYTES

FAKE_WHISPER_CPP_STREAM = '''
import sys, wave
args = sys.argv[1:]
audio = args[args.index("-f") + 1]
out = args[args.index("-of") + 1]
with wave.open(audio, "rb") as w:
    frames = w.getnframes()
if frames == 0:
    sys.exit(3)
open(out + ".txt", "w", encoding="utf-8").write(f"w{frames // 1600}")
'''


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def _write_wav(path, seconds):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(seconds * 16000))
    return str(path)


def _counting_frames(n, pulled):
    for _ in range(n):
        pulled.append(1)
        yield FRAME


def _events(adapter, n_frames):
    """(text, frames received when the text came out) for each yield, in order."""
    pulled, events = [], []
    for text in adapter(_counting_frames(n_frames, pulled)):
        events.append((text, len(pulled)))
    return events


def _wav_text(path):
    with wave.open(path, "rb") as w:
        return f"w{w.getnframes() // 1600}"


class _Seg:
    def __init__(self, text):
        self.text = text


@pytest.fixture
def fake_fw(tmp_path, monkeypatch):
    calls = {"transcribe": []}
    mod = types.ModuleType("faster_whisper")

    class WhisperModel:
        def __init__(self, path, device, compute_type, cpu_threads):
            pass

        def transcribe(self, audio, language=None):
            calls["transcribe"].append(audio)
            return iter([_Seg(_wav_text(audio))]), None

    mod.WhisperModel = WhisperModel
    model_dir = tmp_path / "fw-model"
    model_dir.mkdir()
    monkeypatch.setitem(sys.modules, "faster_whisper", mod)
    monkeypatch.setattr(bench, "_MODELS", {})
    monkeypatch.setattr(bench, "OPTS", {"model": str(model_dir), "threads": 2, "whisper_cpp": None,
                                        "languages": {}, "base": None})
    return calls


@pytest.fixture
def fake_cpp_stream(tmp_path, monkeypatch):
    script = tmp_path / "fake_whisper_stream.py"
    script.write_text(FAKE_WHISPER_CPP_STREAM, encoding="utf-8")
    model = tmp_path / "ggml-base.bin"
    model.write_bytes(b"0")
    monkeypatch.setattr(bench, "_launch", lambda binary: [sys.executable, binary])
    monkeypatch.setattr(bench, "OPTS", {"model": str(model), "threads": 2, "whisper_cpp": str(script),
                                        "languages": {}, "base": None})
    return script


def _endpoint(adapter, clip_path, *, speech_end=0.4, duration=1.5):
    clock = FakeClock()
    clip = {"audio": clip_path, "reference": "a b c", "language": "en", "condition": "clean",
            "duration_s": duration, "speech_end_s": speech_end}
    return bench.endpoint_row("fake", adapter, clip, device="cpu", run_index=1, start="cold",
                              cpu_load=None, clock=clock, sleep=clock.sleep)


def test_stream_registry_wires_faster_whisper_and_whisper_cpp_and_keeps_sherpa_stub():
    assert bench.STREAM_ENGINES["faster-whisper"] is bench.faster_whisper_stream
    assert bench.STREAM_ENGINES["whisper-cpp"] is bench.whisper_cpp_stream
    with pytest.raises(NotImplementedError, match="sherpa-onnx"):
        next(iter(bench.STREAM_ENGINES["sherpa-onnx"](_counting_frames(1, []))))


def test_bench_import_does_not_load_faster_whisper(monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    spec = importlib.util.spec_from_file_location("a0a_bench_lazy", _BENCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert callable(module.faster_whisper_stream)


def test_faster_whisper_stream_partial_after_one_second_then_final_on_all_audio(fake_fw):
    events = _events(bench.faster_whisper_stream, 15)

    assert events == [("w10", 11), ("w15", 15)]
    assert len(fake_fw["transcribe"]) == 2


def test_faster_whisper_stream_no_extra_decode_when_audio_ends_on_a_step(fake_fw):
    events = _events(bench.faster_whisper_stream, 20)

    assert events == [("w10", 11), ("w20", 20)]


def test_faster_whisper_stream_short_clip_decodes_once_at_the_end(fake_fw):
    assert _events(bench.faster_whisper_stream, 4) == [("w4", 4)]


def test_faster_whisper_stream_missing_package_is_a_named_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    monkeypatch.setattr(bench, "OPTS", {"model": None, "threads": None, "whisper_cpp": None,
                                        "languages": {}, "base": None})
    with pytest.raises(NotImplementedError, match="needs package faster-whisper"):
        _events(bench.faster_whisper_stream, 3)


def test_faster_whisper_stream_refuses_a_model_name_that_would_download(fake_fw, monkeypatch):
    monkeypatch.setitem(bench.OPTS, "model", "small")
    with pytest.raises(NotImplementedError, match="local"):
        _events(bench.faster_whisper_stream, 3)
    assert fake_fw["transcribe"] == []


def test_faster_whisper_stream_engine_raise_is_recorded_in_the_row(fake_fw, tmp_path, monkeypatch):
    def boom(audio, language=None):
        raise RuntimeError("decoder fell over")

    monkeypatch.setattr(sys.modules["faster_whisper"].WhisperModel, "transcribe", boom)
    row = _endpoint(bench.faster_whisper_stream, _write_wav(tmp_path / "s.wav", 1.5))

    assert row["endpoint_error"] == "RuntimeError: decoder fell over"
    assert row["endpoint_latency_s"] is None


def test_faster_whisper_stream_row_times_final_on_the_stream_clock(fake_fw, tmp_path):
    row = _endpoint(bench.faster_whisper_stream, _write_wav(tmp_path / "s.wav", 1.5))

    assert row["endpoint_error"] is None
    assert row["hypothesis"] == "w15"
    assert row["final_text_s"] == pytest.approx(1.5)
    assert row["endpoint_latency_s"] == pytest.approx(1.1)
    assert 1.0 <= row["first_partial_s"] <= row["final_text_s"]


def test_whisper_cpp_stream_partial_after_one_second_then_final(fake_cpp_stream):
    events = _events(bench.whisper_cpp_stream, 15)

    assert events == [("w10", 11), ("w15", 15)]


def test_whisper_cpp_stream_missing_binary_is_a_named_error(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "OPTS", {"model": None, "threads": None,
                                        "whisper_cpp": str(tmp_path / "nope.exe"), "languages": {},
                                        "base": None})
    with pytest.raises(NotImplementedError, match="needs whisper.cpp binary"):
        _events(bench.whisper_cpp_stream, 3)


def test_whisper_cpp_stream_nonzero_exit_is_an_error(fake_cpp_stream):
    with pytest.raises(RuntimeError, match="whisper.cpp exit 3"):
        list(bench.whisper_cpp_stream(iter([])))


def test_whisper_cpp_stream_row_times_final_on_the_stream_clock(fake_cpp_stream, tmp_path):
    row = _endpoint(bench.whisper_cpp_stream, _write_wav(tmp_path / "s.wav", 1.5))

    assert row["endpoint_error"] is None
    assert row["hypothesis"] == "w15"
    assert row["final_text_s"] == pytest.approx(1.5)
    assert row["endpoint_latency_s"] == pytest.approx(1.1)


def test_faster_whisper_stream_decode_over_the_cap_ends_the_window_with_a_timeout(fake_fw, monkeypatch):
    release = threading.Event()

    def hang(self, audio, language=None):
        release.wait(5)
        return iter([]), None

    monkeypatch.setattr(sys.modules["faster_whisper"].WhisperModel, "transcribe", hang)
    monkeypatch.setattr(bench, "FASTER_WHISPER_TIMEOUT_S", 0.2)
    try:
        with pytest.raises(TimeoutError, match="faster-whisper ran over 0.2 s"):
            _events(bench.faster_whisper_stream, 15)
    finally:
        release.set()


def _decoded_seconds(n_frames, tmp_path, monkeypatch):
    seconds = []

    class Meter:
        def __init__(self, path, device, compute_type, cpu_threads):
            pass

        def transcribe(self, audio, language=None):
            with wave.open(audio, "rb") as w:
                seconds.append(w.getnframes() / 16000)
            return iter([_Seg("x")]), None

    model_dir = tmp_path / "fw-model"
    model_dir.mkdir(exist_ok=True)
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Meter))
    monkeypatch.setattr(bench, "_MODELS", {})
    monkeypatch.setattr(bench, "OPTS", {"model": str(model_dir), "threads": 2,
                                        "whisper_cpp": None, "languages": {}, "base": None})
    _events(bench.faster_whisper_stream, n_frames)
    return sum(seconds), len(seconds)


def test_stream_redecode_work_for_5_15_30_s_clips(tmp_path, monkeypatch):
    assert bench.STREAM_STEP_FRAMES * bench.FRAME_S == pytest.approx(1.0)
    work = {clip_s: _decoded_seconds(int(clip_s * 10), tmp_path, monkeypatch) for clip_s in (5, 15, 30)}

    assert work == {5: (15.0, 5), 15: (120.0, 15), 30: (465.0, 30)}
