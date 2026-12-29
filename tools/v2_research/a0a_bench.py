"""V2-A0a STT benchmark harness: stdlib only, no audio decoding, no network.

Reads a JSON-lines manifest, times one engine callable per clip, computes word
error rate and writes one JSON line per clip. Design:
docs/research/2026-12-v2-a0a-harness-design.md
"""
import argparse
import json
import math
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import wave

REQUIRED = ("audio", "reference", "language", "condition", "duration_s")
WHISPER_CPP_TIMEOUT_S = 900
FASTER_WHISPER_TIMEOUT_S = 900
# Endpoint measure (design: docs/research/2026-12-v2-a1-endpoint-latency-design.md, sections 3-4).
FRAME_S = 0.1
FRAME_BYTES = 3200  # 100 ms of 16 kHz mono 16-bit PCM
PACER_LAG_LIMIT_S = 0.05
# OWNER: sample floors from the latency design, section 4 (A0a-H asked for 20 clip-runs).
FLOOR_CLIP_RUNS = {"p50_s": 60, "p95_s": 60, "p99_s": 100}
FLOOR_DISTINCT_CLIPS = 20
# Set by main(): model folder (faster-whisper) or ggml file (whisper.cpp), threads, explicit
# whisper.cpp binary, and the manifest language of each clip path.
OPTS = {"model": None, "threads": None, "whisper_cpp": None, "languages": {}, "base": None}
_MODELS = {}
# --no-network: env is set before any engine import; the in-process guard refuses and records socket attempts.
OFFLINE_ENV = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
NET_LIMIT = "subprocess not covered: use an OS firewall rule; offline env passed to the child but not proven to switch off its network"
NATIVE_LIMIT = "native code that calls the OS socket API directly is not covered"
UNHOOKED_LIMIT = "module attribute could not be set, so calls through it are not covered: "


class NoNetworkGuard:
    """Refuses every socket connect, datagram send and name lookup in this process and records the attempt. Restored on exit.

    Module attributes that already hold an original socket function (a `from socket import gethostbyname` run before
    enter) are swapped for the hook too, and restored on exit.
    """

    def __init__(self):
        self.attempts = []
        self.unhooked = []
        self._saved = []
        self._rebound = []

    def _refuse(self, call, target):
        self.attempts.append({"call": call, "target": repr(target)})
        raise OSError(f"no-network guard refused {call} {target!r}")

    def _hooks(self):
        sock = socket.socket
        return (
            (sock, "connect", lambda a: a[1]),
            (sock, "connect_ex", lambda a: a[1]),
            (sock, "sendto", lambda a: a[-1]),
            # sendmsg is absent on Windows; the hook is added there and removed on exit
            (sock, "sendmsg", lambda a: a[4] if len(a) > 4 else None),
            (socket, "create_connection", lambda a: a[0]),
            (socket, "getaddrinfo", lambda a: tuple(a[:2])),
            (socket, "gethostbyname", lambda a: a[0]),
            (socket, "gethostbyname_ex", lambda a: a[0]),
            (socket, "gethostbyaddr", lambda a: a[0]),
            (socket, "getnameinfo", lambda a: a[0]),
        )

    def _hook(self, call, target):
        def refuse(*args, **_kw):
            self._refuse(call, target(args))
        return refuse

    def __enter__(self):
        for owner, name, target in self._hooks():
            self._saved.append((owner, name, name in vars(owner), vars(owner).get(name)))
            setattr(owner, name, self._hook(f"socket.{name}", target))
        self._rebind_modules()
        return self

    def _rebind_modules(self):
        # ponytail: only module attributes whose value IS an original are swapped; a reference held in a closure,
        # a class attribute or a local variable is still not caught. G3 and the L5 capture stay the pass.
        pairs = [(orig, getattr(socket, name)) for owner, name, had, orig in self._saved if owner is socket and had]
        for mod in list(sys.modules.values()):
            for attr, value in list(getattr(mod, "__dict__", {}).items()):
                hook = next((h for orig, h in pairs if value is orig), None)
                if hook is None:
                    continue
                try:
                    setattr(mod, attr, hook)
                except (AttributeError, TypeError):
                    mod_name = getattr(mod, "__name__", repr(mod))
                    if mod_name not in self.unhooked:
                        self.unhooked.append(mod_name)
                else:
                    self._rebound.append((mod, attr, value))

    def __exit__(self, *exc):
        for mod, attr, orig in reversed(self._rebound):
            setattr(mod, attr, orig)
        self._rebound = []
        for owner, name, had, orig in reversed(self._saved):
            if had:
                setattr(owner, name, orig)
            else:
                delattr(owner, name)
        self._saved = []
        return False


def _threads():
    return OPTS["threads"] or max(1, (os.cpu_count() or 2) // 2)


def _audio(path):
    """Fetch writes manifest audio paths relative to the manifest folder; an absolute path stays as it is."""
    return os.path.normpath(os.path.join(OPTS.get("base") or "", path))


def _capped(fn, arg):
    """Runs fn(arg) in a worker thread, capped at FASTER_WHISPER_TIMEOUT_S. Batch and stream decodes share it.

    ponytail: a hung decode cannot be killed in-process; the daemon thread lives until the process exits.
    Run each engine in a subprocess if a stuck clip must free its memory.
    """
    box = {}

    def work():
        try:
            box["value"] = fn(arg)
        except BaseException as exc:  # re-raised in the caller's thread below
            box["exc"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(FASTER_WHISPER_TIMEOUT_S)
    if worker.is_alive():
        raise TimeoutError(f"faster-whisper ran over {FASTER_WHISPER_TIMEOUT_S} s; the thread was left running")
    if "exc" in box:
        raise box["exc"]
    return box["value"]


def faster_whisper(audio_path):
    faster_whisper.last_timing = None
    text, timing = _capped(_faster_whisper, audio_path)
    faster_whisper.last_timing = timing
    return text


def _fw_model():
    """Imports faster-whisper and loads the local model once per (folder, threads). Returns (model, load_s)."""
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
    return _MODELS[key], round(time.perf_counter() - t0, 4)


def _faster_whisper(audio_path):
    """Returns (text, {load_s, decode_s}). The timing goes back in the return value, so a decode that outlives
    its cap cannot write the timing of a later clip."""
    model, load_s = _fw_model()
    t1 = time.perf_counter()
    segments, _info = model.transcribe(_audio(audio_path), language=OPTS["languages"].get(audio_path))
    text = "".join(seg.text for seg in segments).strip()
    return text, {"load_s": load_s, "decode_s": round(time.perf_counter() - t1, 4)}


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
    if not _audio(audio_path).lower().endswith(".wav"):
        raise NotImplementedError(
            "whisper.cpp needs 16 kHz WAV; other formats are not converted (no decoder installed): convert the clip to 16 kHz WAV first")
    with tempfile.TemporaryDirectory() as tmp:
        base = os.path.join(tmp, "out")
        cmd = _launch(binary) + ["-m", model, "-f", _audio(audio_path), "-t", str(_threads()), "-np", "-otxt", "-of", base]
        lang = OPTS["languages"].get(audio_path)
        if lang:
            cmd += ["-l", lang]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        err_path = os.path.join(tmp, "stderr.log")
        with open(err_path, "w", encoding="utf-8") as err:
            env = dict(os.environ, **OFFLINE_ENV) if OPTS.get("no_network") else None
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=err, creationflags=flags, env=env)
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


STREAM_STEP_FRAMES = 10  # 1 s of audio between re-decodes


def _window_wav(data, folder):
    path = os.path.join(folder, "window.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(data)
    return path


def _window_stream(frames, decode):
    """Re-decode the growing audio every STREAM_STEP_FRAMES frames, and once on all audio at the end.

    A window is decoded when the frame after it arrives, so its audio is complete on the stream clock.
    Design 3.3 leaves the method open and the engines' streaming APIs are UNKNOWN: this is the simplest allowed.
    """
    buf = []
    for frame in frames:
        if buf and len(buf) % STREAM_STEP_FRAMES == 0:
            yield decode(b"".join(buf))
        buf.append(frame)
    yield decode(b"".join(buf))


def faster_whisper_stream(frames):
    model, _load_s = _fw_model()

    def decode_window(data):
        with tempfile.TemporaryDirectory() as tmp:
            segments, _info = model.transcribe(_window_wav(data, tmp))
            return "".join(seg.text for seg in segments).strip()

    return _window_stream(frames, lambda data: _capped(decode_window, data))


def whisper_cpp_stream(frames):
    def decode(data):
        with tempfile.TemporaryDirectory() as tmp:
            return whisper_cpp(_window_wav(data, tmp))

    return _window_stream(frames, decode)


def _stream_stub(name):
    def stub(frames):
        raise NotImplementedError(f"{name} streaming adapter is a stub (V2-A1 endpoint, not implemented)")
    return stub


# frames -> iterator of cumulative text; the last yield is the final text. Batch engines are not listed here.
STREAM_ENGINES = {"faster-whisper": faster_whisper_stream, "whisper-cpp": whisper_cpp_stream,
                  "sherpa-onnx": _stream_stub("sherpa-onnx")}


def _rows(path):
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip():
                yield n, json.loads(line)


def load_manifest(path):
    clips = []
    for n, row in _rows(path):
        missing = [k for k in REQUIRED if k not in row]
        if missing:
            raise ValueError(f"{path}:{n}: missing field(s) {missing}")
        clips.append(row)
    return clips


def check_endpoint_manifest(path):
    """Every speech clip needs a hand-marked speech_end_s inside its duration. Silence and noise clips are skipped."""
    for n, row in _rows(path):
        if row["reference"].strip() == "":
            continue
        end = row.get("speech_end_s")
        ok = isinstance(end, (int, float)) and not isinstance(end, bool) and 0 < end <= row["duration_s"]
        if not ok:
            raise ValueError(f"{path}:{n}: missing or bad field(s) ['speech_end_s'] (speech clip, must be 0 < speech_end_s <= duration_s)")


def read_frames(path):
    """16 kHz mono 16-bit PCM WAV cut into 100 ms frames; the last frame is zero-padded. Stdlib wave, not a decoder."""
    with wave.open(path, "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
            raise ValueError("endpoint mode needs a 16 kHz mono 16-bit PCM WAV")
        data = w.readframes(w.getnframes())
    return [data[i:i + FRAME_BYTES].ljust(FRAME_BYTES, b"\0") for i in range(0, len(data), FRAME_BYTES)]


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


def _wait_until(deadline, clock, sleep):
    delta = deadline - clock()
    if delta > 0:
        sleep(delta)
    return clock() - deadline


def _pace(frames, stream_t0, clock, sleep, out_q, lags):
    """Hands frame i out at stream_t0 + i * FRAME_S; deadlines come from stream_t0, so lag does not accumulate."""
    for i, frame in enumerate(frames):
        lags.append(max(0.0, _wait_until(stream_t0 + i * FRAME_S, clock, sleep)))
        out_q.put(frame)
    lags.append(max(0.0, _wait_until(stream_t0 + len(frames) * FRAME_S, clock, sleep)))
    out_q.put(None)


def endpoint_row(engine_name, adapter, clip, *, device, run_index, start, cpu_load,
                 clock=time.perf_counter, sleep=time.sleep):
    """One endpoint run: speech end to final text, both on the stream clock. Fields per design section 3.5."""
    rec = {"engine": engine_name, "device": device, "audio": clip["audio"], "condition": clip["condition"],
           "language": clip["language"], "run_index": run_index, "start": start,
           "speech_end_s": clip["speech_end_s"],
           "trailing_silence_s": round(clip["duration_s"] - clip["speech_end_s"], 4),
           "first_partial_s": None, "final_text_s": None, "endpoint_latency_s": None,
           "pacer_max_lag_s": None, "threads": _threads(), "cpu_load_pct_before": cpu_load,
           "hypothesis": None, "wer": None, "endpoint_error": None}
    if adapter is None:
        rec["endpoint_error"] = "no streaming adapter"
        return rec
    try:
        frames = read_frames(_audio(clip["audio"]))
    except (OSError, ValueError, wave.Error) as exc:
        rec["endpoint_error"] = f"{type(exc).__name__}: {exc}"
        return rec
    out_q, lags, pieces = queue.Queue(), [], []

    def frames_iter():
        while True:
            frame = out_q.get()
            if frame is None:
                return
            yield frame

    stream_t0 = clock()
    pacer = threading.Thread(target=_pace, args=(frames, stream_t0, clock, sleep, out_q, lags), daemon=True)
    pacer.start()
    error = None
    try:
        for piece in adapter(frames_iter()):
            pieces.append((piece, clock() - stream_t0))
    except Exception as exc:  # recorded in the row, never hidden
        error = f"{type(exc).__name__}: {exc}"
    pacer.join()
    lag = max(lags)
    rec["pacer_max_lag_s"] = round(lag, 4)
    if error:
        rec["endpoint_error"] = error
    elif lag > PACER_LAG_LIMIT_S:
        rec["endpoint_error"] = "pacer lag"
    elif not pieces or not pieces[-1][0].strip():
        rec["endpoint_error"] = "no final text"
    else:
        text, t_final = pieces[-1]
        rec.update(hypothesis=text, wer=round(wer(clip["reference"], text), 4),
                   first_partial_s=round(pieces[0][1], 4), final_text_s=round(t_final, 4),
                   endpoint_latency_s=round(t_final - clip["speech_end_s"], 4))
    return rec


def nearest_rank(sorted_values, p):
    return sorted_values[math.ceil(p * len(sorted_values)) - 1]


PERCENTILES = (("p50_s", 0.5), ("p95_s", 0.95), ("p99_s", 0.99))


def summarise(rows):
    """Pools rows per engine, device, condition and thread cap. Failed runs stay in the count as the worst value;
    pacer-lag runs are left out and counted in pacer_lag_dropped. A percentile prints only above its sample floor,
    else "too few samples"."""
    pools = {}
    for r in rows:
        pools.setdefault((r["engine"], r["device"], r["condition"], r["threads"]), []).append(r)
    cells = []
    for key, all_rs in sorted(pools.items(), key=lambda kv: kv[0]):
        rs = [r for r in all_rs if r["endpoint_error"] != "pacer lag"]
        values = sorted(r["endpoint_latency_s"] if r["endpoint_error"] is None else math.inf for r in rs)
        distinct = len({r["audio"] for r in rs})
        cell = dict(zip(("engine", "device", "condition", "threads"), key))
        cell.update(clip_runs=len(rs), distinct_clips=distinct,
                    failed_runs=sum(r["endpoint_error"] is not None for r in rs),
                    pacer_lag_dropped=len(all_rs) - len(rs))
        for name, p in PERCENTILES:
            if len(rs) < FLOOR_CLIP_RUNS[name] or distinct < FLOOR_DISTINCT_CLIPS:
                cell[name] = "too few samples"
            else:
                v = nearest_rank(values, p)
                cell[name] = "failed" if v == math.inf else round(v, 3)
        cells.append(cell)
    return cells


def run_endpoint(engine_name, clips, runs, out_path, device, cpu_load):
    adapter = STREAM_ENGINES.get(engine_name)
    # whisper.cpp starts a new process per clip, so every run of it is cold (endpoint design section 4)
    rows = []
    with open(out_path, "w", encoding="utf-8") as fh:
        for clip in clips:
            if clip["reference"].strip() == "":
                continue
            for run_index in range(1, runs + 1):
                rec = endpoint_row(engine_name, adapter, clip, device=device, run_index=run_index,
                                   start="warm" if rows and engine_name != "whisper-cpp" else "cold", cpu_load=cpu_load)
                rows.append(rec)
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(summarise(rows), ensure_ascii=False, indent=2))
    return 1 if any(r["endpoint_error"] for r in rows) else 0


def main(argv=None):
    p = argparse.ArgumentParser(description="V2-A0a STT benchmark (one engine, one manifest).")
    p.add_argument("--manifest", required=True)
    p.add_argument("--engine", required=True, choices=sorted(ENGINES))
    p.add_argument("--out", help="batch mode: one JSON line per clip")
    p.add_argument("--endpoint-out", help="endpoint mode (replaces --out): one JSON line per clip-run, then the summary")
    p.add_argument("--runs", type=int, default=3, help="endpoint mode: runs per speech clip")
    p.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    p.add_argument("--cpu-load-pct", type=float,
                   help="endpoint mode: median CPU load of the operator's five samples before the run (not sampled here)")
    p.add_argument("--limit", type=int, default=10, help="clips to run; 0 = all (default 10: small sample first)")
    p.add_argument("--model", help="local model: faster-whisper folder or whisper.cpp ggml file; never downloaded")
    p.add_argument("--threads", type=int, help="CPU threads (default: half the cores)")
    p.add_argument("--whisper-cpp", help="explicit path to the whisper.cpp binary; never searched on PATH")
    p.add_argument("--no-network", action="store_true",
                   help="offline env vars, in-process guard refusing every socket; attempts in the results, any attempt fails the run")
    p.add_argument("--overwrite", action="store_true", help="replace an existing --out or --endpoint-out file")
    a = p.parse_args(argv)
    if bool(a.out) == bool(a.endpoint_out):
        p.error("give exactly one of --out (batch) or --endpoint-out (endpoint)")
    out_path = a.endpoint_out or a.out
    if os.path.exists(out_path) and not a.overwrite:
        p.error(f"{out_path} exists; pass --overwrite to replace it")
    if a.endpoint_out:
        check_endpoint_manifest(a.manifest)
    clips = load_manifest(a.manifest)
    if a.limit:
        clips = clips[: a.limit]
    OPTS.update(model=a.model, threads=a.threads, whisper_cpp=a.whisper_cpp,
                languages={c["audio"]: c["language"] for c in clips},
                base=os.path.dirname(os.path.abspath(a.manifest)), no_network=a.no_network)
    if not a.no_network:
        return _run(a, clips)
    guard = NoNetworkGuard()
    saved = {k: os.environ.get(k) for k in OFFLINE_ENV}
    os.environ.update(OFFLINE_ENV)
    try:
        with guard:
            rc = _run(a, clips)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    out_path = a.endpoint_out or a.out
    net = {"env": OFFLINE_ENV, "attempts": guard.attempts,
           "limits": [NATIVE_LIMIT] + ([NET_LIMIT] if a.engine == "whisper-cpp" else [])
           + ([UNHOOKED_LIMIT + ", ".join(guard.unhooked)] if guard.unhooked else [])}
    with open(out_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"no_network": net}, ensure_ascii=False) + "\n")
    if guard.attempts:
        print(f"no-network: {len(guard.attempts)} connection attempt(s) refused; run failed", file=sys.stderr)
        return 1
    return rc


def _run(a, clips):
    if a.endpoint_out:
        return run_endpoint(a.engine, clips, a.runs, a.endpoint_out, a.device, a.cpu_load_pct)
    failed = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for clip in clips:
            rec = run_clip(a.engine, ENGINES[a.engine], clip)
            failed += rec["error"] is not None
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
