"""faster-whisper and whisper.cpp adapters of tools/v2_research/a0a_bench.py, against fakes only.

No real engine, no model load, no network: a fake faster_whisper module and a fake whisper.cpp
binary (a Python script run through sys.executable).
"""
import importlib.util
import json
import os
import pathlib
import sys
import types

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

FAKE_WHISPER_CPP = '''
import sys, time
args = sys.argv[1:]
audio = args[args.index("-f") + 1]
out = args[args.index("-of") + 1]
lang = args[args.index("-l") + 1] if "-l" in args else "none"
threads = args[args.index("-t") + 1]
if "sleep" in audio:
    time.sleep(30)
if "fail" in audio:
    sys.exit(3)
open(out + ".txt", "w", encoding="utf-8").write(f"{audio} {lang} {threads}")
'''


@pytest.fixture
def fake_fw(monkeypatch):
    calls = {"init": [], "transcribe": []}
    mod = types.ModuleType("faster_whisper")

    class Seg:
        def __init__(self, text):
            self.text = text

    class WhisperModel:
        def __init__(self, path, device, compute_type, cpu_threads):
            calls["init"].append((path, device, compute_type, cpu_threads))

        def transcribe(self, audio, language=None):
            calls["transcribe"].append((audio, language))
            return iter([Seg(" open the"), Seg(" board ")]), None

    mod.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", mod)
    monkeypatch.setattr(bench, "_MODELS", {})
    monkeypatch.setattr(bench, "OPTS", {"model": None, "threads": None, "whisper_cpp": None, "languages": {}})
    return calls


@pytest.fixture
def fake_cpp(tmp_path, monkeypatch):
    script = tmp_path / "fake_whisper_cli.py"
    script.write_text(FAKE_WHISPER_CPP, encoding="utf-8")
    model = tmp_path / "ggml-base.bin"
    model.write_bytes(b"0")
    monkeypatch.setattr(bench, "_launch", lambda binary: [sys.executable, binary])
    monkeypatch.setattr(bench, "OPTS", {"model": str(model), "threads": 2,
                                        "whisper_cpp": str(script), "languages": {}})
    return script


def test_faster_whisper_missing_package_is_not_taken(monkeypatch):
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    with pytest.raises(NotImplementedError, match="needs package faster-whisper"):
        bench.faster_whisper("a.wav")


def test_faster_whisper_local_folder_int8_threads_and_manifest_language(tmp_path, fake_fw, monkeypatch):
    model_dir = tmp_path / "faster-whisper-base-int8"
    model_dir.mkdir()
    monkeypatch.setattr(bench, "OPTS", {"model": str(model_dir), "threads": 3, "whisper_cpp": None,
                                        "languages": {"a.wav": "it"}})

    assert bench.faster_whisper("a.wav") == "open the board"

    assert fake_fw["init"] == [(str(model_dir), "cpu", "int8", 3)]
    assert fake_fw["transcribe"] == [("a.wav", "it")]
    assert set(bench.faster_whisper.last_timing) == {"load_s", "decode_s"}


def test_faster_whisper_refuses_a_model_name_that_would_download(fake_fw, monkeypatch):
    monkeypatch.setattr(bench, "OPTS", {"model": "small", "threads": None, "whisper_cpp": None, "languages": {}})
    with pytest.raises(NotImplementedError, match="local"):
        bench.faster_whisper("a.wav")
    assert fake_fw["init"] == []


def test_whisper_cpp_without_explicit_binary_is_not_taken(monkeypatch):
    monkeypatch.setattr(bench, "OPTS", {"model": None, "threads": None, "whisper_cpp": None, "languages": {}})
    with pytest.raises(NotImplementedError, match="needs whisper.cpp binary") as info:
        bench.whisper_cpp("a.wav")
    assert "whisper-cpp" in str(info.value)


def test_whisper_cpp_missing_file_is_not_taken(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "OPTS", {"model": None, "threads": None,
                                        "whisper_cpp": str(tmp_path / "nope.exe"), "languages": {}})
    with pytest.raises(NotImplementedError, match="needs whisper.cpp binary"):
        bench.whisper_cpp("a.wav")


def test_whisper_cpp_runs_binary_with_model_threads_and_language(fake_cpp):
    bench.OPTS["languages"] = {"clip.wav": "it"}

    assert bench.whisper_cpp("clip.wav") == "clip.wav it 2"
    assert bench.whisper_cpp.last_peak_mb is not None


def test_whisper_cpp_timeout_kills_the_child(fake_cpp, monkeypatch):
    monkeypatch.setattr(bench, "WHISPER_CPP_TIMEOUT_S", 1)
    with pytest.raises(TimeoutError):
        bench.whisper_cpp("sleep.wav")


def test_whisper_cpp_nonzero_exit_is_an_error(fake_cpp):
    with pytest.raises(RuntimeError, match="exit 3"):
        bench.whisper_cpp("fail.wav")


def test_whisper_cpp_peak_is_unverified_without_psutil(fake_cpp, monkeypatch):
    monkeypatch.setitem(sys.modules, "psutil", None)
    bench.whisper_cpp("clip.wav")
    assert bench.whisper_cpp.last_peak_mb == "UNVERIFIED"


def test_main_whisper_cpp_line_carries_child_peak(tmp_path, fake_cpp):
    manifest = tmp_path / "m.jsonl"
    echoed = os.path.join(str(tmp_path), "clip.wav")
    row = {"audio": "clip.wav", "reference": f"{echoed} it 2", "language": "it",
           "condition": "clean", "duration_s": 2.0}
    manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", str(manifest), "--engine", "whisper-cpp", "--out", str(out),
                     "--whisper-cpp", str(fake_cpp), "--model", bench.OPTS["model"], "--threads", "2",
                     "--limit", "0"])

    assert rc == 0
    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["hypothesis"] == f"{echoed} it 2"
    assert rec["wer"] == 0.0
    assert rec["peak_ram_mb"] is not None


def test_json_line_carries_faster_whisper_load_and_decode(tmp_path, fake_fw, monkeypatch):
    model_dir = tmp_path / "m"
    model_dir.mkdir()
    manifest = tmp_path / "m.jsonl"
    row = {"audio": "a.wav", "reference": "open the board", "language": "en",
           "condition": "clean", "duration_s": 2.0}
    manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
    out = tmp_path / "out.jsonl"

    bench.main(["--manifest", str(manifest), "--engine", "faster-whisper", "--out", str(out),
                "--model", str(model_dir), "--limit", "0"])

    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["load_s"] >= 0 and rec["decode_s"] >= 0


def test_json_line_has_null_load_and_decode_for_other_engines(tmp_path):
    manifest = tmp_path / "m.jsonl"
    manifest.write_text(json.dumps({"audio": "a.wav", "reference": "x", "language": "en",
                                    "condition": "clean", "duration_s": 2.0}) + "\n", encoding="utf-8")
    out = tmp_path / "out.jsonl"

    bench.main(["--manifest", str(manifest), "--engine", "sherpa-onnx", "--out", str(out), "--limit", "0"])

    rec = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    assert rec["load_s"] is None and rec["decode_s"] is None


def _manifest(folder, audio):
    folder.mkdir(parents=True, exist_ok=True)
    row = {"audio": audio, "reference": "open the board", "language": "en",
           "condition": "clean", "duration_s": 2.0}
    path = folder / "m.jsonl"
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    return path


def test_faster_whisper_resolves_relative_audio_against_manifest_folder(tmp_path, fake_fw, monkeypatch):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    clips = tmp_path / "clips"
    manifest = _manifest(clips, "en/a.wav")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", str(manifest), "--engine", "faster-whisper", "--out", str(out),
                     "--model", str(model_dir), "--limit", "0"])

    assert rc == 0
    assert fake_fw["transcribe"] == [(str(clips / "en" / "a.wav"), "en")]
    assert json.loads(out.read_text(encoding="utf-8").splitlines()[0])["audio"] == "en/a.wav"


def test_faster_whisper_keeps_an_absolute_audio_path(tmp_path, fake_fw):
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    absolute = str(tmp_path / "abs" / "a.wav")
    manifest = _manifest(tmp_path / "clips", absolute)
    out = tmp_path / "out.jsonl"

    bench.main(["--manifest", str(manifest), "--engine", "faster-whisper", "--out", str(out),
                "--model", str(model_dir), "--limit", "0"])

    assert fake_fw["transcribe"] == [(absolute, "en")]


def test_whisper_cpp_refuses_flac_clip_before_running_the_binary(fake_cpp):
    with pytest.raises(NotImplementedError, match="16 kHz WAV"):
        bench.whisper_cpp("clip.flac")


@pytest.mark.parametrize("name", ["clip.mp3", "clip.m4a", "clip.ogg"])
def test_whisper_cpp_refuses_non_wav_clip_before_running_the_binary(fake_cpp, monkeypatch, name):
    def no_process(*args, **kwargs):
        pytest.fail("whisper.cpp started for a non-WAV clip")
    monkeypatch.setattr(bench.subprocess, "Popen", no_process)
    with pytest.raises(NotImplementedError, match="16 kHz WAV"):
        bench.whisper_cpp(name)


def test_whisper_cpp_upper_case_wav_passes_the_guard(fake_cpp, monkeypatch):
    class Reached(Exception):
        pass

    def stop_at_popen(*args, **kwargs):
        raise Reached
    monkeypatch.setattr(bench.subprocess, "Popen", stop_at_popen)
    with pytest.raises(Reached):
        bench.whisper_cpp("CLIP.WAV")


def test_timed_out_decode_thread_does_not_write_the_next_clips_timing(fake_fw, monkeypatch, tmp_path):
    import threading

    release = threading.Event()
    workers = []

    class Gate:
        def transcribe(self, audio, language=None):
            if audio == "slow.wav":
                workers.append(threading.current_thread())
                release.wait(5)
            return iter([types.SimpleNamespace(text="open the board")]), None

    monkeypatch.setattr(bench, "FASTER_WHISPER_TIMEOUT_S", 0.2)
    bench.OPTS["model"] = str(tmp_path)
    bench.OPTS["threads"] = 2
    bench._MODELS[(str(tmp_path), 2)] = Gate()

    def clip(audio):
        return {"audio": audio, "reference": "open the board", "language": "en",
                "condition": "clean", "duration_s": 2.0}

    try:
        slow = bench.run_clip("faster-whisper", bench.faster_whisper, clip("slow.wav"))
        assert slow["error"].startswith("TimeoutError")
        release.set()
        workers[0].join(5)
        assert bench.faster_whisper.last_timing is None
        fast = bench.run_clip("faster-whisper", bench.faster_whisper, clip("fast.wav"))
    finally:
        release.set()
    assert fast["error"] is None
    assert fast["load_s"] >= 0 and fast["decode_s"] >= 0


def test_faster_whisper_clip_over_the_limit_writes_a_timeout_row(fake_fw, monkeypatch, tmp_path):
    import threading

    release = threading.Event()

    class Hang:
        def transcribe(self, audio, language=None):
            release.wait(5)
            return iter([]), None

    monkeypatch.setattr(bench, "FASTER_WHISPER_TIMEOUT_S", 0.2)
    bench.OPTS["model"] = str(tmp_path)
    bench.OPTS["threads"] = 2
    bench._MODELS[(str(tmp_path), 2)] = Hang()
    try:
        rec = bench.run_clip("faster-whisper", bench.faster_whisper,
                             {"audio": "a.wav", "reference": "open the board", "language": "en",
                              "condition": "clean", "duration_s": 2.0})
    finally:
        release.set()
    assert rec["error"].startswith("TimeoutError")
    assert rec["hypothesis"] is None and rec["wer"] is None
