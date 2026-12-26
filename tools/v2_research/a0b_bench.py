"""V2-A0b TTS benchmark harness: stdlib only, no audio library, no model download, no network.

Reads a JSON-lines manifest of sentences, runs one engine adapter per sentence, times it and
writes one JSON line per sentence. Design: docs/research/2026-12-v2-a0b-harness-design.md
"""
import argparse
import importlib.util
import json
import os
import pathlib
import sys
import threading
import time

# peak_ram_mb, NoNetworkGuard and the offline env are shared with the A0a harness; loaded by path.
_spec = importlib.util.spec_from_file_location(
    "a0a_bench", pathlib.Path(__file__).resolve().parent / "a0a_bench.py")
_a0a = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_a0a)
peak_ram_mb = _a0a.peak_ram_mb

REQUIRED = ("id", "text", "language", "voice")
SAMPLE_WIDTH = 2  # bytes per sample: 16-bit mono PCM, the only format this harness accepts
RUN_TIMEOUT_S = 900  # design section 6 asks for a time limit; same figure as a0a's engine timeouts


def piper(text, voice):
    raise NotImplementedError("piper adapter is a stub (V2-A0b, not implemented)")


def kokoro_onnx(text, voice):
    raise NotImplementedError("kokoro-onnx adapter is a stub (V2-A0b, not implemented)")


def windows_speech(text, voice):
    raise NotImplementedError("windows-speech adapter is a stub (V2-A0b, not implemented)")


def melotts(text, voice):
    raise NotImplementedError("melotts adapter is a stub (V2-A0b, not implemented)")


def xtts_v2(text, voice):
    raise NotImplementedError("xtts-v2 adapter is a stub (V2-A0b, not implemented)")


ENGINES = {"piper": piper, "kokoro-onnx": kokoro_onnx, "windows-speech": windows_speech,
           "melotts": melotts, "xtts-v2": xtts_v2}


def load_manifest(path):
    rows = []
    with open(path, encoding="utf-8-sig") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            missing = [k for k in REQUIRED if k not in row]
            if missing:
                raise ValueError(f"{path}:{n}: missing field(s) {missing}")
            rows.append(row)
    return rows


def audio_duration_s(n_bytes, sample_rate):
    """16-bit mono PCM: duration = bytes / (sample_rate * 2)."""
    return n_bytes / (sample_rate * SAMPLE_WIDTH)


def _measure(engine, sent):
    """Calls the adapter and consumes the payload. Raises on any contract break; run_sentence records it."""
    t0 = time.perf_counter()
    sample_rate, payload = engine(sent["text"], sent["voice"])
    if not isinstance(sample_rate, int) or isinstance(sample_rate, bool) or sample_rate <= 0:
        raise ValueError(f"sample_rate must be a positive int, got {sample_rate!r}")
    plain = isinstance(payload, (bytes, bytearray))
    n_bytes, first, chunks = 0, None, 0
    for chunk in ([payload] if plain else payload):
        if not isinstance(chunk, (bytes, bytearray)):
            # a sequence or array would be counted by element, not by byte: refuse it instead
            raise TypeError(f"chunk is {type(chunk).__name__}, the adapter contract allows bytes only")
        if first is None and not plain:
            first = time.perf_counter() - t0
        n_bytes += len(chunk)
        chunks += 1
    total = time.perf_counter() - t0
    if not plain and chunks == 0:
        raise ValueError("stream yielded no chunks")
    if n_bytes % SAMPLE_WIDTH:
        raise ValueError(f"{n_bytes} bytes is not whole 16-bit samples")
    return sample_rate, n_bytes, first, total, plain


def run_sentence(engine_name, engine, sent):
    """Call the adapter once. Adapter returns (sample_rate, payload); payload is bytes or an
    iterable of bytes chunks. Plain bytes: first-chunk time equals total time. The adapter runs in a
    worker thread with RUN_TIMEOUT_S; a hung thread is left behind and _run ends the sweep on
    rec["hung_thread"]. Any other error (an adapter raising TimeoutError included) is recorded and the sweep goes on."""
    rec = {
        "engine": engine_name,
        "id": sent["id"],
        "language": sent["language"],
        "voice": sent["voice"],
        "sample_rate": None,
        "audio_bytes": None,
        "audio_duration_s": None,
        "time_to_first_chunk_s": None,
        "total_synthesis_s": None,
        "rtf": None,
        "peak_ram_mb": None,
        "error": None,
    }
    box = {}

    def work():
        try:
            box["ok"] = _measure(engine, sent)
        except BaseException as exc:  # recorded in the line and in the exit code, never hidden
            box["exc"] = exc

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(RUN_TIMEOUT_S)
    if worker.is_alive():
        rec["error"] = f"TimeoutError: run passed {RUN_TIMEOUT_S} s; the adapter thread was left running"
        rec["hung_thread"] = True
        return rec
    if "exc" in box:
        rec["error"] = f"{type(box['exc']).__name__}: {box['exc']}"
        return rec
    sample_rate, n_bytes, first, total, plain = box["ok"]
    dur = audio_duration_s(n_bytes, sample_rate)
    rec.update(
        sample_rate=sample_rate,
        audio_bytes=n_bytes,
        audio_duration_s=round(dur, 4),
        time_to_first_chunk_s=round(total if plain else first, 4),
        total_synthesis_s=round(total, 4),
        rtf=round(total / dur, 4) if dur else None,
        peak_ram_mb=peak_ram_mb(),
    )
    return rec


def main(argv=None):
    p = argparse.ArgumentParser(description="V2-A0b TTS benchmark (one engine, one manifest).")
    p.add_argument("--manifest", required=True)
    p.add_argument("--engine", required=True, choices=sorted(ENGINES))
    p.add_argument("--out", required=True)
    p.add_argument("--limit", type=int, default=10, help="sentences to run; 0 = all (default 10: small sample first)")
    p.add_argument("--overwrite", action="store_true", help="replace an existing --out file")
    p.add_argument("--no-network", action="store_true",
                   help="offline env vars, in-process socket guard from a0a; any refused attempt fails the run")
    a = p.parse_args(argv)
    if os.path.exists(a.out) and not a.overwrite:
        p.error(f"{a.out} exists; pass --overwrite to replace it")
    sentences = load_manifest(a.manifest)
    if a.limit:
        sentences = sentences[: a.limit]
    if not a.no_network:
        return _run(a, sentences)
    guard = _a0a.NoNetworkGuard()
    saved = {k: os.environ.get(k) for k in _a0a.OFFLINE_ENV}
    os.environ.update(_a0a.OFFLINE_ENV)
    try:
        with guard:
            rc = _run(a, sentences)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    net = {"env": _a0a.OFFLINE_ENV, "attempts": guard.attempts, "limits": [_a0a.NATIVE_LIMIT]}
    with open(a.out, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"no_network": net}, ensure_ascii=False) + "\n")
    if guard.attempts:
        print(f"no-network: {len(guard.attempts)} connection attempt(s) refused; run failed", file=sys.stderr)
        return 1
    return rc


def _run(a, sentences):
    failed = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for n, sent in enumerate(sentences):
            rec = run_sentence(a.engine, ENGINES[a.engine], sent)
            failed += rec["error"] is not None
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if rec.get("hung_thread"):
                # its thread still runs: one job at a time (A0b design section 6)
                print(f"stopped: adapter thread for {sent['id']} still running; "
                      f"{len(sentences) - n - 1} sentence(s) not run", file=sys.stderr)
                break
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
