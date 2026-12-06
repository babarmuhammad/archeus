"""V2-A0b TTS benchmark harness: stdlib only, no audio library, no model download, no network.

Reads a JSON-lines manifest of sentences, runs one engine adapter per sentence, times it and
writes one JSON line per sentence. Design: docs/research/2026-12-v2-a0b-harness-design.md
"""
import argparse
import importlib.util
import json
import pathlib
import sys
import time

# peak_ram_mb is shared with the A0a harness (same process-peak definition); loaded by path.
_spec = importlib.util.spec_from_file_location(
    "a0a_bench", pathlib.Path(__file__).resolve().parent / "a0a_bench.py")
_a0a = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_a0a)
peak_ram_mb = _a0a.peak_ram_mb

REQUIRED = ("id", "text", "language", "voice")
SAMPLE_WIDTH = 2  # bytes per sample: 16-bit mono PCM, the only format this harness accepts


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
    with open(path, encoding="utf-8") as fh:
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


def run_sentence(engine_name, engine, sent):
    """Call the adapter once. Adapter returns (sample_rate, payload); payload is bytes or an
    iterable of bytes chunks. Plain bytes: first-chunk time equals total time."""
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
    t0 = time.perf_counter()
    try:
        sample_rate, payload = engine(sent["text"], sent["voice"])
        plain = isinstance(payload, (bytes, bytearray))
        n_bytes, first = 0, None
        for chunk in ([payload] if plain else payload):
            if first is None and not plain:
                first = time.perf_counter() - t0
            n_bytes += len(chunk)
        total = time.perf_counter() - t0
        if n_bytes % SAMPLE_WIDTH:
            raise ValueError(f"{n_bytes} bytes is not whole 16-bit samples")
    except Exception as exc:  # recorded in the line and in the exit code, never hidden
        rec["error"] = f"{type(exc).__name__}: {exc}"
        rec["peak_ram_mb"] = peak_ram_mb()
        return rec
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
    a = p.parse_args(argv)
    sentences = load_manifest(a.manifest)
    if a.limit:
        sentences = sentences[: a.limit]
    failed = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for sent in sentences:
            rec = run_sentence(a.engine, ENGINES[a.engine], sent)
            failed += rec["error"] is not None
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
