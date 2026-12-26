"""Q2 fetch: vendor @ricky0123/vad-web and onnxruntime-web into a scratch folder, stdlib only.

Run ONLY with the scratch venv python. Usage: q2_fetch.py <download folder>
Checks each tarball against the registry dist.integrity (sha512) and refuses unsafe archive members.
Writes lock.json into the download folder. Nothing is written into the repo.
"""
import base64
import hashlib
import json
import os
import re
import sys
import tarfile
import urllib.request

from a0c_common import check_run

UA ="archeus-research/0.1"
REGISTRY = "https://registry.npmjs.org/"
VAD = "@ricky0123/vad-web"
ORT = "onnxruntime-web"
# WHY: the SemVer 2.0.0 grammar (build metadata, hyphens in pre-release ids). [0-9] not \d: \d matches non-ASCII digits.
# No '/', '\' or empty identifier is possible in this grammar, so path parts and '..' stay refused.
VERSION = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(-(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)(\.(0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?"
)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def semver_key(v):
    return tuple(int(p) for p in re.match(r"([0-9]+)\.([0-9]+)\.([0-9]+)", v).groups())


def pick_range(spec, versions):
    """Resolve a dependency spec to one published version (exact, or caret/tilde against the newest match)."""
    if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", spec):
        return spec
    m = re.fullmatch(r"\^([0-9]+)\.([0-9]+)\.([0-9]+)", spec) or re.fullmatch(r"~([0-9]+)\.([0-9]+)\.([0-9]+)", spec)
    if not m:
        raise SystemExit("unsupported dependency spec: %r" % spec)
    base = tuple(int(x) for x in m.groups())
    stable = [v for v in versions if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v) and semver_key(v) >= base]
    if spec.startswith("^"):
        stable = [v for v in stable if semver_key(v)[0] == base[0]]
    else:
        stable = [v for v in stable if semver_key(v)[:2] == base[:2]]
    return max(stable, key=semver_key)


def check_member(name):
    if name.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", name) or ".." in name.replace("\\", "/").split("/"):
        raise SystemExit("unsafe archive member: %r" % name)


def fetch_pkg(name, version, dest_root, lock):
    if not VERSION.fullmatch(version):
        raise SystemExit("unsafe version for %s: %r" % (name, version))
    # WHY: registry-controlled length; a long pre-release would reach the tarball and folder names (fyq1587 F-I).
    if len(version) > 256:
        raise SystemExit("version too long for %s: %d characters" % (name, len(version)))
    meta = json.loads(get(REGISTRY + name + "/" + version))
    dist = meta["dist"]
    if not dist["tarball"].startswith(REGISTRY):
        raise SystemExit("tarball URL outside the registry for %s@%s: %r" % (name, version, dist["tarball"]))
    data = get(dist["tarball"])
    algo, b64 = dist["integrity"].split("-", 1)
    if algo != "sha512" or base64.b64encode(hashlib.sha512(data).digest()).decode() != b64:
        raise SystemExit("integrity mismatch for %s@%s: stop" % (name, version))
    tgz = os.path.join(dest_root, "%s-%s.tgz" % (name.replace("/", "_"), version))
    with open(tgz, "wb") as fh:
        fh.write(data)
    out = os.path.join(dest_root, name.replace("/", "_") + "-" + version)
    os.makedirs(out, exist_ok=True)
    with tarfile.open(tgz, "r:gz") as tar:
        members = tar.getmembers()
        for mem in members:
            check_member(mem.name)
            if not (mem.isfile() or mem.isdir()):
                raise SystemExit("non-regular member refused: %r" % mem.name)
        for mem in members:
            mem.name = mem.name.split("/", 1)[1] if "/" in mem.name else mem.name
            if mem.name in ("", "."):
                continue
            tar.extract(mem, out, set_attrs=False)
    pkg_json = json.load(open(os.path.join(out, "package.json"), encoding="utf-8"))
    licences = sorted(os.path.basename(p) for p in (
        os.path.join(out, f) for f in os.listdir(out)) if re.match(r"(?i)licen[cs]e", os.path.basename(p)))
    lock["%s@%s" % (name, version)] = {
        "version": version,
        "tarball": dist["tarball"],
        "sha512_b64": b64,
        "sha512_hex": base64.b64decode(b64).hex(),
        "tarball_bytes": len(data),
        "files": len(members),
        "spdx_license": pkg_json.get("license"),
        "licence_files": licences,
        "dependencies": pkg_json.get("dependencies", {}),
        "extracted_to": os.path.basename(out),
    }
    return out


def main(dest_root):
    check_run(dest_root)
    os.makedirs(dest_root, exist_ok=True)
    lock = {}
    vad_meta = json.loads(get(REGISTRY + VAD))
    vad_latest = vad_meta["dist-tags"]["latest"]
    ort_meta = json.loads(get(REGISTRY + ORT))
    ort_latest = ort_meta["dist-tags"]["latest"]
    spec = vad_meta["versions"][vad_latest].get("dependencies", {}).get(ORT)
    ort_declared = pick_range(spec, list(ort_meta["versions"])) if spec else None
    fetch_pkg(VAD, vad_latest, dest_root, lock)
    fetch_pkg(ORT, ort_latest, dest_root, lock)
    if ort_declared and ort_declared != ort_latest:
        fetch_pkg(ORT, ort_declared, dest_root, lock)
    lock["_resolution"] = {"vad_web_latest": vad_latest, "ort_latest": ort_latest,
                           "vad_web_declares_ort": spec, "ort_declared_resolved": ort_declared}
    with open(os.path.join(dest_root, "lock.json"), "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2)
    print(json.dumps(lock["_resolution"], indent=2))
    for k, v in lock.items():
        if k != "_resolution":
            print(k, v["version"], v["sha512_hex"][:16], v["tarball_bytes"], v["spdx_license"], v["licence_files"])


def fetch_pinned(dest_root, version):
    """Add one exact onnxruntime-web version to an existing lock.json (diagnosis step 2)."""
    check_run(dest_root)
    lock_path = os.path.join(dest_root, "lock.json")
    with open(lock_path, encoding="utf-8") as fh:
        lock = json.load(fh)
    fetch_pkg(ORT, version, dest_root, lock)
    with open(lock_path, "w", encoding="utf-8") as fh:
        json.dump(lock, fh, indent=2)
    print(json.dumps(lock["%s@%s" % (ORT, version)], indent=2))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        fetch_pinned(sys.argv[1], sys.argv[2])
    else:
        main(sys.argv[1])
