"""V2-A0a clip fetch: stdlib only. Downloads the approved minimal bench set once, outside git.

Needs owner approval: --approved A0A-1206 (any other value refuses with exit 2).
Writes archives, picked clips, a0a_clips.lock.json (sha256 and bytes per file), a bench
manifest (JSON lines, the layout a0a_bench.py reads) and ATTRIBUTION.txt into --dest.
Design and licence notes: docs/research/2026-12-v2-a0a-clip-sources.md.
"""
import argparse
import hashlib
import json
import os
import pathlib
import re
import struct
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile

MANIFEST = pathlib.Path(__file__).with_name("a0a_clips.json")
REQUIRED = ("id", "corpus", "language", "condition", "kind", "url", "file", "bytes",
            "licence", "attribution", "target", "clips_wanted", "selection",
            "selection_status", "sha256")
APPROVAL = "A0A-1206"
MODEL_APPROVAL = "A0A-1206b"
USER_AGENT = "archeus-research/0.1"
TIMEOUT_S = 120
CHUNK = 1 << 20
LOCK_NAME = "a0a_clips.lock.json"
BENCH_MANIFEST = "a0a_bench_manifest.jsonl"
FLEURS_TSV_ID = "fleurs-it-test-tsv"


def check_rel(path, what="target"):
    if not isinstance(path, str) or not path:
        raise ValueError(f"{what} must be a non-empty relative path, got {path!r}")
    if path.startswith(("/", "\\")) or pathlib.PureWindowsPath(path).drive or pathlib.PurePosixPath(path).is_absolute():
        raise ValueError(f"{what} must be relative, got {path!r}")
    if ".." in re.split(r"[\\/]", path):
        raise ValueError(f"{what} must not contain '..', got {path!r}")


def load(path=MANIFEST):
    with open(path, encoding="utf-8") as fh:
        manifest = json.load(fh)
    for entry in manifest["entries"]:
        missing = [k for k in REQUIRED if k not in entry]
        if missing:
            raise ValueError(f"{entry.get('id', '?')}: missing field(s) {missing}")
        if not str(entry["licence"]).strip():
            raise ValueError(f"{entry['id']}: licence is empty")
        if entry["sha256"] is not None and not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]):
            raise ValueError(f"{entry['id']}: sha256 must be null or 64 hex digits")
        check_rel(entry["target"], "target")
    return manifest


def _attribution_text(entries):
    lines = ["Clip attribution (V2-A0a). Clips are fetched at bench time and never committed.", ""]
    for e in entries:
        lines.append(f"- {e['corpus']} [{e['condition']}]: {e['attribution']} Licence: {e['licence']}")
    return "\n".join(lines) + "\n"


def plan(dest=pathlib.PurePath("clips"), manifest=None):
    manifest = load() if manifest is None else manifest
    dest = pathlib.PurePath(dest)
    items = []
    known = 0
    for e in manifest["entries"]:
        if e["kind"] == "owner_recording":
            items.append({"id": e["id"], "url": None, "dest": dest / e["target"], "bytes": None,
                          "note": "owner records locally, nothing to fetch"})
            continue
        items.append({"id": e["id"], "url": e["url"], "dest": dest / e["target"], "bytes": e["bytes"],
                      "note": e["bytes_note"]})
        known += e["bytes"] or 0
    unknown = sum(1 for i in items if i["bytes"] is None and i["url"] is not None)
    return {
        "dest": dest,
        "items": items,
        "total_bytes_known": known,
        "unknown_size_items": unknown,
        "attribution": {"dest": dest / "ATTRIBUTION.txt", "text": _attribution_text(manifest["entries"])},
    }


def _print_plan(p):
    print(f"clip folder: {p['dest']}")
    for i in p["items"]:
        if i["url"] is None:
            size = "no download"
        elif i["bytes"] is None:
            size = "size unknown"
        else:
            size = f"{i['bytes']} bytes"
        print(f"  {i['id']}: {i['url'] or '-'} -> {i['dest']} ({size}; {i['note']})")
    print(f"total known: {p['total_bytes_known']} bytes; items with unknown size: {p['unknown_size_items']}")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def _request(url):
    return urllib.request.Request(url, headers={"User-Agent": USER_AGENT})


def _read_all(url, opener):
    with opener(_request(url)) as resp:
        return resp.read()


def resolve_openslr(page_url, file, opener):
    """First link to the archive in page order: the page lists mirrors of the same file."""
    html = _read_all(page_url, opener).decode("utf-8", "replace")
    hits = [urllib.parse.urljoin(page_url, href) for href in re.findall(r'href="([^"]+)"', html)]
    hits = [u for u in hits if urllib.parse.urlsplit(u).path.endswith("/" + file)]
    if not hits:
        raise ValueError(f"{page_url}: no link to {file}")
    return hits[0]


def resolve_zenodo(record_url, file, opener):
    record = json.loads(_read_all(record_url, opener).decode("utf-8"))
    for f in record.get("files", []):
        if f.get("key") == file:
            return f["links"]["self"], f.get("size"), f.get("checksum", "")
    raise ValueError(f"{record_url}: no file named {file}")


def resolve(entry, opener):
    """(url to fetch, expected bytes or None, expected md5 or None). Never guesses a URL."""
    url = entry["url"]
    if "/api/records/" in url:
        link, size, checksum = resolve_zenodo(url, entry["file"], opener)
        md5 = checksum.split(":", 1)[1] if checksum.startswith("md5:") else None
        return link, size, md5
    if "openslr.org" in url and not url.endswith(entry["file"]):
        return resolve_openslr(url, entry["file"], opener), entry["bytes"], None
    return url, entry["bytes"], None


def download(url, final, opener, expect_bytes=None, expect_md5=None, expect_sha256=None):
    final.parent.mkdir(parents=True, exist_ok=True)
    part = final.with_name(final.name + ".part")
    sha, md5, n = hashlib.sha256(), hashlib.md5(), 0
    with opener(_request(url)) as resp, open(part, "wb") as fh:
        for chunk in iter(lambda: resp.read(CHUNK), b""):
            fh.write(chunk)
            sha.update(chunk)
            md5.update(chunk)
            n += len(chunk)
    problems = []
    if expect_bytes is not None and n != expect_bytes:
        problems.append(f"{n} bytes, expected {expect_bytes}")
    if expect_md5 and md5.hexdigest() != expect_md5:
        problems.append("md5 mismatch with the source record")
    if expect_sha256 and sha.hexdigest() != expect_sha256:
        problems.append(f"sha256 mismatch: expected {expect_sha256}, got {sha.hexdigest()}")
    if problems:
        part.unlink()
        raise ValueError(f"{final.name}: {'; '.join(problems)}")
    os.replace(part, final)
    return {"bytes": n, "sha256": sha.hexdigest()}


def fetch_file(entry, dest, lock, opener):
    target = entry["target"]
    final = dest / target
    rec = lock["files"].get(target)
    if rec and final.is_file() and file_sha256(final) == rec["sha256"]:
        print(f"skip {entry['id']}: {target} matches the lock sha256")
        return rec
    url, expect, md5 = resolve(entry, opener)
    got = download(url, final, opener, expect, md5)
    rec = {"id": entry["id"], "requested_url": entry["url"], "resolved_url": url, **got}
    lock["files"][target] = rec
    return rec


def flac_duration(head):
    """Seconds from the FLAC STREAMINFO block (sample rate, total samples). No decoding."""
    if head[:4] != b"fLaC":
        raise ValueError("not a FLAC stream")
    word = int.from_bytes(head[18:26], "big")
    rate, total = word >> 44, word & ((1 << 36) - 1)
    return round(total / rate, 3)


def wav_duration(data):
    """Seconds from the RIFF header. Not the wave module: it refuses float WAV (FLEURS ships format 3)."""
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not a WAV file")
    pos, rate, block = 12, None, None
    while pos + 8 <= len(data):
        cid, n = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = pos + 8
        if cid == b"fmt ":
            rate, block = struct.unpack("<I", data[body + 4:body + 8])[0], struct.unpack("<H", data[body + 12:body + 14])[0]
        elif cid == b"data":
            if not rate or not block:
                raise ValueError("WAV data chunk before fmt chunk")
            return round(min(n, len(data) - body) / block / rate, 3)
        pos = body + n + (n & 1)
    raise ValueError("WAV without a data chunk")


def pick(cands, want):
    """cands: (uid, speaker, duration_s, reference) in id order. One per speaker first, then the rest in order."""
    chosen, seen = [], set()
    for uid, spk, _, _ in cands:
        if len(chosen) < want and spk not in seen:
            chosen.append(uid)
            seen.add(spk)
    for uid, _, _, _ in cands:
        if len(chosen) >= want:
            break
        if uid not in chosen:
            chosen.append(uid)
    return chosen


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def extract_librispeech(archive, clips_dir, want):
    """Returns [(clip path, reference, duration_s)]. Pass 1: transcripts and FLAC headers. Pass 2: the picked files."""
    refs, dur = {}, {}
    with tarfile.open(archive, "r:gz") as tf:
        for m in tf:
            check_rel(m.name, "archive member")
            if not m.isfile():
                continue
            if m.name.endswith(".trans.txt"):
                for line in tf.extractfile(m).read().decode("utf-8").splitlines():
                    uid, _, text = line.partition(" ")
                    refs[uid] = text.strip()
            elif m.name.endswith(".flac"):
                dur[pathlib.PurePosixPath(m.name).stem] = flac_duration(tf.extractfile(m).read(42))
    cands = [(uid, uid.split("-")[0], dur[uid], refs[uid]) for uid in sorted(dur)
             if refs.get(uid) and 2 <= dur[uid] <= 15]
    chosen = pick(cands, want)
    if len(chosen) < want:
        raise ValueError(f"{archive.name}: {len(chosen)} clips meet the rule, need {want}")
    got = {}
    with tarfile.open(archive, "r:gz") as tf:
        for m in tf:
            uid = pathlib.PurePosixPath(m.name).stem
            if m.isfile() and m.name.endswith(".flac") and uid in chosen:
                got[uid] = tf.extractfile(m).read()
    return [(_write(clips_dir / f"{uid}.flac", got[uid]), refs[uid], dur[uid]) for uid in chosen]


def read_fleurs_tsv(path):
    """FLEURS test.tsv, no header: id, file name, raw text, normalised text, characters, num samples, gender.
    The id is not unique (one sentence, several speakers), so the file name stem is the key."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) >= 6:
            rows.append({"uid": cols[1].rsplit(".", 1)[0], "id": int(cols[0]), "file": cols[1],
                         "text": cols[3].strip(), "samples": int(cols[5])})
    return rows


def extract_fleurs(archive, tsv, clips_dir, want):
    rows = read_fleurs_tsv(tsv)
    cands = [(r["uid"], r["uid"], round(r["samples"] / 16000, 3), r["text"])
             for r in sorted(rows, key=lambda r: (r["id"], r["file"]))
             if r["text"] and 2 <= r["samples"] / 16000 <= 15]
    chosen = pick(cands, want)
    if len(chosen) < want:
        raise ValueError(f"{archive.name}: {len(chosen)} clips meet the rule, need {want}")
    by_id = {r["uid"]: r for r in rows}
    wanted = {by_id[uid]["file"]: uid for uid in chosen}
    got = {}
    with tarfile.open(archive, "r:gz") as tf:
        for m in tf:
            check_rel(m.name, "archive member")
            name = pathlib.PurePosixPath(m.name).name
            if m.isfile() and name in wanted:
                got[wanted[name]] = tf.extractfile(m).read()
    return [(_write(clips_dir / f"{uid}.wav", got[uid]), by_id[uid]["text"], wav_duration(got[uid]))
            for uid in chosen]


def extract_demand(archive, clips_dir, want):
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
        for n in names:
            check_rel(n, "archive member")
        wavs = sorted(n for n in names if n.lower().endswith(".wav"))
        if len(wavs) < want:
            raise ValueError(f"{archive.name}: {len(wavs)} WAV files, need {want}")
        out = []
        for name in wavs[:want]:
            data = zf.read(name)
            out.append((_write(clips_dir / f"{pathlib.PurePosixPath(name).stem}.wav", data), "", wav_duration(data)))
    return out


def extract(entry, archive, dest, by_id):
    clips_dir = dest / "clips" / entry["id"]
    want = entry["clips_wanted"]
    if entry["id"].startswith("librispeech"):
        return extract_librispeech(archive, clips_dir, want)
    if entry["id"].startswith("fleurs"):
        return extract_fleurs(archive, dest / by_id[FLEURS_TSV_ID]["target"], clips_dir, want)
    if entry["id"].startswith("demand"):
        return extract_demand(archive, clips_dir, want)
    raise ValueError(f"no extractor for {entry['id']}")


def load_models(path=MANIFEST):
    models = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))["models"]
    for m in models:
        check_rel(m["folder"], "folder")
        check_rel(m["file"], "file")
        if not re.fullmatch(r"[0-9a-f]{40}", m["revision"]) or not re.fullmatch(r"[0-9a-f]{64}", m["sha256"]):
            raise ValueError(f"{m['folder']}/{m['file']}: revision must be a commit hash and sha256 64 hex digits")
    return models


def model_url(m):
    return f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['file']}"


def fetch_models(models, dest, opener):
    for m in models:
        final = dest / m["folder"] / m["file"]
        if final.is_file() and file_sha256(final) == m["sha256"]:
            print(f"skip {m['folder']}/{m['file']}: sha256 matches")
            continue
        got = download(model_url(m), final, opener, m["bytes"], None, m["sha256"])
        print(f"{m['folder']}/{m['file']}: {got['bytes']} bytes sha256 {got['sha256']}")
    return 0


def _write_lock(path, lock):
    path.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def fetch_all(manifest, dest, opener):
    dest.mkdir(parents=True, exist_ok=True)
    lock_path = dest / LOCK_NAME
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {"files": {}, "clips": {}}
    by_id = {e["id"]: e for e in manifest["entries"]}
    for e in manifest["entries"]:
        if e["kind"] == "owner_recording":
            continue
        rec = fetch_file(e, dest, lock, opener)
        _write_lock(lock_path, lock)
        print(f"{e['id']}: {rec['resolved_url']} -> {e['target']} {rec['bytes']} bytes sha256 {rec['sha256']}")
        if e["kind"] == "file":
            continue
        clips = extract(e, dest / e["target"], dest, by_id)
        lock["clips"][e["id"]] = [
            {"audio": p.relative_to(dest).as_posix(), "reference": ref, "language": e["language"],
             "condition": e["condition"], "duration_s": d}
            for p, ref, d in clips]
        _write_lock(lock_path, lock)
        print(f"  extracted {len(clips)} clip(s) for {e['id']}")
    rows = [row for e in manifest["entries"] for row in lock["clips"].get(e["id"], [])]
    with open(dest / BENCH_MANIFEST, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps({**row, "audio": str(dest / row["audio"])}, ensure_ascii=False) + "\n")
    (dest / "ATTRIBUTION.txt").write_text(_attribution_text(manifest["entries"]), encoding="utf-8")
    print(f"bench manifest: {dest / BENCH_MANIFEST} ({len(rows)} clips)")
    for target, rec in sorted(lock["files"].items()):
        print(f"lock {target}: {rec['bytes']} bytes sha256 {rec['sha256']} from {rec['resolved_url']}")
    return 0


def _repo_root():
    """Folder that holds .git (a file in a worktree, a folder in a clone), walking up from this script."""
    here = pathlib.Path(__file__).resolve().parent
    for folder in [here, *here.parents]:
        if (folder / ".git").exists():
            return folder
    return None


def _inside_repo(dest):
    root = _repo_root()
    if root is None:
        return False
    d, r = os.path.normcase(os.path.realpath(dest)), os.path.normcase(os.path.realpath(root))
    try:
        return os.path.commonpath([d, r]) == r
    except ValueError:  # different drives on Windows: cannot be inside
        return False


def _verify(path, expected):
    """Hash a file already on disk. Read only: never deletes, never downloads."""
    p = pathlib.Path(path)
    if expected is None:
        known = json.loads(MANIFEST.read_text(encoding="utf-8")).get("model_sha256", {})
        expected = known.get(f"{p.parent.name}/{p.name}")
    if not expected or not re.fullmatch(r"[0-9a-f]{64}", expected):
        print(f"refused: no expected sha256 for {p.parent.name}/{p.name}: pass --sha256 HEX "
              f"or add the key to model_sha256 in {MANIFEST.name}", file=sys.stderr)
        return 2
    if not p.is_file():
        print(f"refused: {p} is not a file", file=sys.stderr)
        return 2
    got = file_sha256(p)
    if got != expected:
        print(f"sha256 mismatch: {p.name}: expected {expected}, got {got}; file left unchanged", file=sys.stderr)
        return 1
    print(f"ok {p.name} sha256 {got}")
    return 0


def main(argv=None, opener=None):
    ap = argparse.ArgumentParser(description="V2-A0a clip fetch (the download needs owner approval A0A-1206).")
    ap.add_argument("--dest", default=None,
                    help="folder for archives, clips, lock file, bench manifest and ATTRIBUTION.txt; "
                         "required with --approved, must be outside the git work tree")
    ap.add_argument("--approved", default=None, metavar="ID", help=f"owner approval id, literally {APPROVAL}")
    ap.add_argument("--verify", default=None, metavar="FILE", help="check a local file's sha256 and exit")
    ap.add_argument("--sha256", default=None, metavar="HEX", help="expected sha256 for --verify (else the manifest)")
    ap.add_argument("--models", default=None, metavar="DIR",
                    help=f"download the three pinned model folders into DIR; needs --approved {MODEL_APPROVAL}")
    a = ap.parse_args(argv)
    if a.verify is not None:
        return _verify(a.verify, a.sha256)
    if a.models is not None:
        if a.approved != MODEL_APPROVAL:
            print(f"refused: the model download needs owner approval {MODEL_APPROVAL}", file=sys.stderr)
            return 2
        if _inside_repo(a.models):
            print(f"refused: {a.models} is inside the git work tree; the models stay outside the repo", file=sys.stderr)
            return 2
        if opener is None:
            opener = lambda req: urllib.request.urlopen(req, timeout=TIMEOUT_S)  # noqa: E731
        return fetch_models(load_models(), pathlib.Path(os.path.realpath(a.models)), opener)
    if a.approved == APPROVAL and a.dest is None:
        print("refused: --dest is required with --approved (a folder outside the repo)", file=sys.stderr)
        return 2
    if a.dest is not None and _inside_repo(a.dest):
        print(f"refused: {a.dest} is inside the git work tree; the clips stay outside the repo", file=sys.stderr)
        return 2
    _print_plan(plan(pathlib.PurePath(a.dest or "clips")))
    if a.approved != APPROVAL:
        print(f"refused: the download needs owner approval {APPROVAL}; pass --approved {APPROVAL} only after it is given",
              file=sys.stderr)
        return 2
    if opener is None:
        opener = lambda req: urllib.request.urlopen(req, timeout=TIMEOUT_S)  # noqa: E731
    return fetch_all(load(), pathlib.Path(os.path.realpath(a.dest)), opener)


if __name__ == "__main__":
    sys.exit(main())
