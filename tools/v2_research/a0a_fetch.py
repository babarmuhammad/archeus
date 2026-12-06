"""V2-A0a clip fetch skeleton: stdlib only, no network, no download.

Reads tools/v2_research/a0a_clips.json, validates it and prints the plan. The real
download is a later card and needs owner approval A0a-clips.
"""
import argparse
import json
import pathlib
import re
import sys

MANIFEST = pathlib.Path(__file__).with_name("a0a_clips.json")
REQUIRED = ("id", "corpus", "language", "condition", "kind", "url", "file", "bytes",
            "licence", "attribution", "target", "clips_wanted", "selection",
            "selection_status", "sha256")
APPROVAL = "A0a-clips"


def check_target(target):
    if not isinstance(target, str) or not target:
        raise ValueError(f"target must be a non-empty relative path, got {target!r}")
    if pathlib.PureWindowsPath(target).drive or pathlib.PurePosixPath(target).is_absolute():
        raise ValueError(f"target must be relative, got {target!r}")
    if target.startswith(("/", "\\")):
        raise ValueError(f"target must be relative, got {target!r}")
    if ".." in re.split(r"[\\/]", target):
        raise ValueError(f"target must not contain '..', got {target!r}")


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
        check_target(entry["target"])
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


def main(argv=None):
    ap = argparse.ArgumentParser(description="V2-A0a clip fetch plan (no download in this card).")
    ap.add_argument("--dest", default="clips", help="clip folder the plan writes into (nothing is created)")
    ap.add_argument("--approved", action="store_true", help=f"owner approval {APPROVAL} given")
    a = ap.parse_args(argv)
    p = plan(pathlib.PurePath(a.dest))
    _print_plan(p)
    if not a.approved:
        print(f"refused: the download needs owner approval {APPROVAL}; pass --approved only after it is given",
              file=sys.stderr)
        return 2
    print(f"download step not built: needs owner approval {APPROVAL}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
