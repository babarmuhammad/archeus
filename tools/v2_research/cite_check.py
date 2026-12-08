"""Check path:line citations in V2 notes against the repository on disk. Read-only: never edits a note.

Classes: OK (identifier on the cited line or within 15 lines), MOVED (identifier is a definition
elsewhere in the file), GONE (identifier nowhere in the file), WEAK (no signal, or identifier present
but not a definition), UNRESOLVED (cited path not in the repository).

Usage: py cite_check.py --root <repo root> <note.md> [<note.md> ...]
"""
import argparse
import re
import sys
from pathlib import Path

CITE = re.compile(
    r"(?<![\w/.-])((?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:py|ts|tsx|js|mjs|md|json|toml|yml|yaml"
    r"|html|css|sh|ps1|txt|cfg|ini|csv)):(\d+)(?:-(\d+))?(?!\d)")
SPAN = re.compile(r"`([^`]{2,})`")
FILE_EXTS = {"py", "ts", "tsx", "js", "mjs", "md", "json", "toml", "yml", "yaml", "html", "css", "sh",
             "ps1", "txt", "cfg", "ini", "csv"}
BEFORE, AFTER, SLACK = 80, 40, 15
CLASSES = ("OK", "MOVED", "GONE", "WEAK", "UNRESOLVED")


def identifier(quote):
    quote = quote.strip()
    match = re.fullmatch(r"([A-Za-z_][\w.]*)(\(.*\))?(\(\))?", quote)
    if match:
        dotted = match.group(1)
        last = dotted.split(".")[-1]
        if last.lower() in FILE_EXTS or len(last) < 3 or ("." in dotted and dotted.split(".")[0].lower() in FILE_EXTS):
            return None
        name = last
    else:
        match = re.fullmatch(r"([A-Za-z_][\w.]*)\s*=\s*\S.*", quote)
        if not match:
            return None
        name = match.group(1).split(".")[-1]
    if re.fullmatch(r"[0-9a-f]{7,}", name):
        return None
    has_signal = "." in quote or "(" in quote or "_" in name or any(c.isupper() for c in name)
    return name if has_signal else None


def spans_near(line, start, end):
    spans = [s for s in SPAN.finditer(line) if not CITE.search(s.group(1))]
    before = [s for s in spans if s.end() <= start and start - s.end() <= BEFORE]
    after = [s for s in spans if s.start() >= end and s.start() - end <= AFTER]
    return [s.group(1) for s in reversed(before)] + [s.group(1) for s in after]


def word_re(name):
    return re.compile(r"(?<!\w)%s(?![A-Za-z0-9])" % re.escape(name))


def definition_re(name):
    n = re.escape(name)
    return re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b"
                      r"|^\s*(?:export\s+)?(?:const|let|var|function|class|interface|type)\s+%s\b"
                      r"|^\s*%s\s*[:=]" % (n, n, n))


def classify(line, start, end, first, last, target):
    names = []
    for quote in spans_near(line, start, end):
        name = identifier(quote)
        if name and name not in names:
            names.append(name)
    if not names:
        return "WEAK", "no signal"
    lo, hi = max(1, first - SLACK), min(len(target), last + SLACK)
    for name in names:
        pattern = word_re(name)
        if any(pattern.search(target[i - 1]) for i in range(lo, hi + 1)):
            return "OK", name
    for name in names:
        defs = [i for i, text in enumerate(target, 1) if definition_re(name).search(text)]
        if defs:
            best = min(defs, key=lambda i: abs(i - first))
            return "MOVED", "%s %d-%d -> %d" % (name, first, last, best)
    if any(word_re(name).search(text) for name in names for text in target):
        return "WEAK", "identifier present, not a definition"
    return "GONE", ", ".join(names)


def check_notes(root, notes):
    root = Path(root)
    rows = []
    cache = {}
    for note in notes:
        note = Path(note)
        for number, line in enumerate(note.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for match in CITE.finditer(line):
                path, first = match.group(1), int(match.group(2))
                last = int(match.group(3) or first)
                row = {"note": note.name, "line": number, "cite": match.group(0)}
                target_path = root / path
                if not target_path.is_file():
                    row.update(cls="UNRESOLVED", detail="path not in repository")
                else:
                    key = str(target_path)
                    if key not in cache:
                        cache[key] = target_path.read_text(encoding="utf-8", errors="replace").splitlines()
                    cls, detail = classify(line, match.start(), match.end(), first, last, cache[key])
                    row.update(cls=cls, detail=detail)
                rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", required=True, help="repository root the cited paths are relative to")
    parser.add_argument("notes", nargs="+", help="note files to check")
    args = parser.parse_args(argv)
    rows = check_notes(args.root, args.notes)
    for row in rows:
        print("%-44s %5d  %-60s %-10s %s" % (row["note"], row["line"], row["cite"], row["cls"], row["detail"]))
    counts = {cls: sum(1 for r in rows if r["cls"] == cls) for cls in CLASSES}
    checked = len(rows) - counts["UNRESOLVED"]
    print("total %d | checked %d | %s" % (len(rows), checked, " | ".join("%s %d" % (c, counts[c]) for c in CLASSES)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
