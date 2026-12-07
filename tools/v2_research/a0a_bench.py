"""V2-A0a STT benchmark harness: stdlib only, no audio decoding, no network.

Reads a JSON-lines manifest, times one engine callable per clip, computes word
error rate and writes one JSON line per clip. Design:
docs/research/2026-12-v2-a0a-harness-design.md
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

REQUIRED = ("audio", "reference", "language", "condition", "duration_s")
WHISPER_CPP_TIMEOUT_S = 900
FASTER_WHISPER_TIMEOUT_S = 900
# Set by main(): model folder (faster-whisper) or ggml file (whisper.cpp), threads, explicit
# whisper.cpp binary, and the manifest language of each clip path.
OPTS = {"model": None, "threads": None, "whisper_cpp": None, "languages": {}, "base": None}
_MODELS = {}


def _threads():
    return OPTS["threads"] or max(1, (os.cpu_count() or 2) // 2)


def _audio(path):
    """Fetch writes manifest audio paths relative to the manifest folder; an absolute path stays as it is."""
    return os.path.normpath(os.path.join(OPTS.get("base") or "", path))


def faster_whisper(audio_path):
    """Load and decode run in a worker thread, capped at FASTER_WHISPER_TIMEOUT_S like whisper.cpp.

    ponytail: a hung decode cannot be killed in-process; the daemon thread lives until the process exits.
    Run each engine in a subprocess if a stuck clip must free its memory.
    """
    box = {}

    def work():
        try:
            box["text"] = _faster_whisper(audio_path)
        except BaseException as exc:  # re-raised in the caller's thread below
            box["exc"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(FASTER_WHISPER_TIMEOUT_S)
    if worker.is_alive():
        raise TimeoutError(f"faster-whisper ran over {FASTER_WHISPER_TIMEOUT_S} s; the thread was left running")
    if "exc" in box:
        raise box["exc"]
    return box["text"]


def _faster_whisper(audio_path):
    """Sets faster_whisper.last_timing = {load_s, decode_s}; run_clip copies it to the JSON line."""
    faster_whisper.last_timing = None
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise NotImplementedError("needs package faster-whisper") from None
    model = OPTS["model"]
    if not model or not os.path.isdir(model):
        raise NotImplementedError("needs a local model folder (--model), never a download by name")
    key = (model, _threads())
    t0 = time.perf_counter()
    if key not in _MODELS:
        _MODELS[key] = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=key[1])
    load_s = time.perf_counter() - t0
    t1 = time.perf_counter()
    segments, _info = _MODELS[key].transcribe(_audio(audio_path), language=OPTS["languages"].get(audio_path))
    text = "".join(seg.text for seg in segments).strip()
    faster_whisper.last_timing = {"load_s": round(load_s, 4), "decode_s": round(time.perf_counter() - t1, 4)}
    return text


faster_whisper.last_timing = None


def _launch(binary):
    return [binary]


def _watch(proc, timeout):
    """Wait for proc; sample its peak working set with psutil when installed, else "UNVERIFIED"."""
    try:
        import psutil
    except ImportError:
        psutil = None
    ps = None
    if psutil is not None:
        try:
            ps = psutil.Process(proc.pid)
        except psutil.Error:
            ps = None
    peak = 0
    deadline = time.monotonic() + timeout
    while proc.poll() is None:
        if time.monotonic() > deadline:
            proc.kill()
            proc.wait()
            raise TimeoutError(f"whisper.cpp ran over {timeout} s and was killed")
        if ps is not None:
            try:
                mi = ps.memory_info()
                peak = max(peak, mi.rss, getattr(mi, "peak_wset", 0))
            except psutil.Error:
                pass
        time.sleep(0.05)
    return round(peak / (1024 * 1024), 1) if ps is not None else "UNVERIFIED"


def whisper_cpp(audio_path):
    """Explicit binary only (no PATH search, no download). Flags are from the upstream whisper.cpp CLI
    README and UNVERIFIED offline: -m -f -t -l -np -otxt -of. Input must be the 16 kHz WAV the upstream CLI expects."""
    whisper_cpp.last_peak_mb = None
    binary, model = OPTS["whisper_cpp"], OPTS["model"]
    if not binary or not os.path.isfile(binary):
        raise NotImplementedError("needs whisper.cpp binary: pass --whisper-cpp PATH")
    if not model or not os.path.isfile(model):
        raise NotImplementedError("needs a local ggml model file (--model)")
    if audio_path.lower().endswith(".flac"):
        raise NotImplementedError(
            "whisper.cpp needs 16 kHz WAV; FLAC is not converted (no decoder installed): convert the clip first")
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "out")
        cmd = _launch(binary) + ["-m", model, "-f", _audio(audio_path), "-t", str(_threads()), "-np", "-otxt", "-of", base]
        lang = OPTS["languages"].get(audio_path)
        if lang:
            cmd += ["-l", lang]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        err_path = os.path.join(tmp, "stderr.log")
        with open(err_path, "w", encoding="utf-8") as err:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err, creationflags=flags)
            whisper_cpp.last_peak_mb = _watch(proc, WHISPER_CPP_TIMEOUT_S)
        if proc.returncode != 0:
            with open(err_path, encoding="utf-8", errors="replace") as fh:
                raise RuntimeError(f"whisper.cpp exit {proc.returncode}: {fh.read()[-300:].strip()}")
        with open(base + ".txt", encoding="utf-8") as fh:
            return fh.read().strip()


whisper_cpp.last_peak_mb = None
whisper_cpp.reports_child_peak = True


def sherpa_onnx(audio_path):
    raise NotImplementedError("sherpa-onnx adapter is a stub (V2-A0a, not implemented)")


ENGINES = {"faster-whisper": faster_whisper, "whisper-cpp": whisper_cpp, "sherpa-onnx": sherpa_onnx}


def load_manifest(path):
    clips = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            missing = [k for k in REQUIRED if k not in row]
            if missing:
                raise ValueError(f"{path}:{n}: missing field(s) {missing}")
            clips.append(row)
    return clips


def word_edit_distance(ref, hyp):
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1]


def normalise(text):
    """NFC, casefold, punctuation (category P*) to spaces, whitespace collapsed. An apostrophe
    between two letters stays (Italian l'acqua is one token); curly U+2019 becomes "'"."""
    s = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    out = []
    for i, ch in enumerate(s):
        inner_apostrophe = ch == "'" and 0 < i < len(s) - 1 and s[i - 1].isalpha() and s[i + 1].isalpha()
        out.append(ch if inner_apostrophe or not unicodedata.category(ch).startswith("P") else " ")
    return " ".join("".join(out).split())


def wer(reference, hypothesis):
    ref = normalise(reference).split()
    hyp = normalise(hypothesis).split()
    if not ref:
        # Convention, not from the V2 docs: no reference words -> 0.0 if nothing
        # was heard, else 1.0. Reference and hypothesis are normalised first.
        return 0.0 if not hyp else 1.0
    return word_edit_distance(ref, hyp) / len(ref)


def peak_ram_mb():
    """Process peak RAM so far, MB: Windows PeakWorkingSetSize, POSIX ru_maxrss. None if unreadable."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        kernel32 = ctypes.WinDLL("kernel32")
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        get_info = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD]
        get_info.restype = wintypes.BOOL
        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if not get_info(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
            return None
        return round(counters.PeakWorkingSetSize / (1024 * 1024), 1)
    import resource

    maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss  # kB on Linux, bytes on macOS
    return round(maxrss / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


def _consume(result, t0):
    """Plain str -> (text, None). Iterable of str -> (last item, seconds from t0 to the first item)."""
    if isinstance(result, str):
        return result, None
    first = None
    text = ""
    for piece in result:
        if first is None:
            first = round(time.perf_counter() - t0, 4)
        text = piece  # last yielded item is the final text
    return text, first


def _peak_for(engine):
    # A subprocess engine's memory is not in this process: use the child's peak, not ours.
    return engine.last_peak_mb if getattr(engine, "reports_child_peak", False) else peak_ram_mb()


def run_clip(engine_name, engine, clip):
    rec = {
        "engine": engine_name,
        "audio": clip["audio"],
        "language": clip["language"],
        "condition": clip["condition"],
        "audio_duration_s": clip["duration_s"],
        "hypothesis": None,
        "wer": None,
        "processing_time_s": None,
        "rtf": None,
        "cpu_time_s": None,
        "false_start": None,
        "false_stop": None,
        "first_partial_s": None,
        "peak_ram_mb": None,
        "load_s": None,
        "decode_s": None,
        "error": None,
    }
    t0 = time.perf_counter()
    c0 = time.process_time()
    try:
        hyp, first = _consume(engine(clip["audio"]), t0)
    except Exception as exc:  # recorded in the line and in the exit code, never hidden
        rec["error"] = f"{type(exc).__name__}: {exc}"
        rec["peak_ram_mb"] = _peak_for(engine)
        return rec
    elapsed = time.perf_counter() - t0
    timing = getattr(engine, "last_timing", None) or {}
    dur = clip["duration_s"]
    speech = clip["reference"].strip() != ""
    rec.update(
        hypothesis=hyp,
        wer=round(wer(clip["reference"], hyp), 4),
        processing_time_s=round(elapsed, 4),
        rtf=round(elapsed / dur, 4) if dur else None,
        cpu_time_s=round(time.process_time() - c0, 4),
        first_partial_s=first,
        peak_ram_mb=_peak_for(engine),
        load_s=timing.get("load_s"),
        decode_s=timing.get("decode_s"),
        # Text-level VAD proxy, not segment-level: silence/noise clips (empty
        # reference) false-start when any text comes back; speech clips
        # false-stop when no text comes back.
        false_start=(bool(hyp.strip()) if not speech else None),
        false_stop=(not hyp.strip() if speech else None),
    )
    return rec


def main(argv=None):
    p = argparse.ArgumentParser(description="V2-A0a STT benchmark (one engine, one manifest).")
    p.add_argument("--manifest", required=True)
    p.add_argument("--engine", required=True, choices=sorted(ENGINES))
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int, default=10, help="clips to run; 0 = all (default 10: small sample first)")
    p.add_argument("--model", help="local model: faster-whisper folder or whisper.cpp ggml file; never downloaded")
    p.add_argument("--threads", type=int, help="CPU threads (default: half the cores)")
    p.add_argument("--whisper-cpp", help="explicit path to the whisper.cpp binary; never searched on PATH")
    a = p.parse_args(argv)
    clips = load_manifest(a.manifest)
    if a.limit:
        clips = clips[: a.limit]
    OPTS.update(model=a.model, threads=a.threads, whisper_cpp=a.whisper_cpp,
                languages={c["audio"]: c["language"] for c in clips},
                base=os.path.dirname(os.path.abspath(a.manifest)))
    failed = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for clip in clips:
            rec = run_clip(a.engine, ENGINES[a.engine], clip)
            failed += rec["error"] is not None
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
