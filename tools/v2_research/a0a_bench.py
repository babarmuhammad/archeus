"""V2-A0a STT benchmark harness: stdlib only, no audio decoding, no network.

Reads a JSON-lines manifest, times one engine callable per clip, computes word
error rate and writes one JSON line per clip. Design:
docs/research/2026-12-v2-a0a-harness-design.md
"""
import argparse
import json
import sys
import time

REQUIRED = ("audio", "reference", "language", "condition", "duration_s")


def faster_whisper(audio_path):
    raise NotImplementedError("faster-whisper adapter is a stub (V2-A0a, not implemented)")


def whisper_cpp(audio_path):
    raise NotImplementedError("whisper-cpp adapter is a stub (V2-A0a, not implemented)")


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


def wer(reference, hypothesis):
    ref = reference.split()
    hyp = hypothesis.split()
    if not ref:
        # Convention, not from the V2 docs: no reference words -> 0.0 if nothing
        # was heard, else 1.0. Text normalisation (case, punctuation) is not applied.
        return 0.0 if not hyp else 1.0
    return word_edit_distance(ref, hyp) / len(ref)


def run_clip(engine_name, engine, clip):
    rec = {
        "engine": engine_name,
        "audio": clip["audio"],
        "language": clip["language"],
        "condition": clip["condition"],
        "audio_duration_s": clip["duration_s"],
        "hypothesis": None,
        "wer": None,
        "final_latency_s": None,
        "rtf": None,
        "cpu_time_s": None,
        "false_start": None,
        "false_stop": None,
        "first_partial_s": None,
        "peak_ram_mb": None,
        "error": None,
    }
    t0 = time.perf_counter()
    c0 = time.process_time()
    try:
        hyp = engine(clip["audio"])
    except Exception as exc:  # recorded in the line and in the exit code, never hidden
        rec["error"] = f"{type(exc).__name__}: {exc}"
        return rec
    elapsed = time.perf_counter() - t0
    dur = clip["duration_s"]
    speech = clip["reference"].strip() != ""
    rec.update(
        hypothesis=hyp,
        wer=round(wer(clip["reference"], hyp), 4),
        final_latency_s=round(elapsed, 4),
        rtf=round(elapsed / dur, 4) if dur else None,
        cpu_time_s=round(time.process_time() - c0, 4),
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
    a = p.parse_args(argv)
    clips = load_manifest(a.manifest)
    if a.limit:
        clips = clips[: a.limit]
    failed = 0
    with open(a.out, "w", encoding="utf-8") as fh:
        for clip in clips:
            rec = run_clip(a.engine, ENGINES[a.engine], clip)
            failed += rec["error"] is not None
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
