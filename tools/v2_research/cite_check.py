"""Check path:line citations in V2 notes against the repository on disk. Read-only: never edits a note.

Classes: OK (identifier on the cited line or within 15 lines), MOVED (identifier is a definition
elsewhere in the file), GONE (identifier nowhere in the file), WEAK (no signal, or identifier present
but not a definition), UNRESOLVED (cited path not in the repository or commit).
A cite on a line of a dated paragraph (Re-anchored / Re-checked / Dated check / Citation check) is an
echo of an old cite and is not checked. A `<sha>:path:line` or `<sha>^:path:line` cite is read with
`git show`, not from the working tree.

Usage: py cite_check.py --root <repo root> <note.md> [<note.md> ...]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

CITE = re.compile(
    r"(?<![\w/.-])(?:(?P<sha>[0-9a-f]{7,40}\^?):)?"
    r"(?P<path>(?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:py|ts|tsx|js|mjs|md|json|toml|yml|yaml"
    r"|html|css|sh|ps1|txt|cfg|ini|csv)):(?P<first>\d+)(?:-(?P<last>\d+))?(?!\d)")
SPAN = re.compile(r"`([^`]{2,})`")
CLAUSE_END = re.compile(r"[.;:!?](?=\s|$)")
SKIP_CLAUSE = re.compile(r"\b(?:neither|nor|never|not in|does not|do not|proposed|would be named|to add|planned|new test)\b"
                         r"|\bno\s+(?:[\w-]+\s+)?`", re.IGNORECASE)
DATED = re.compile(r"^\s*(?:[-*]\s+)?(?:Re-anchored|Re-checked|Dated check|Citation check)\b")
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


def negated_or_proposed(line, start):
    begin = max([m.end() for m in CLAUSE_END.finditer(line) if m.end() <= start], default=0)
    end = min([m.start() for m in CLAUSE_END.finditer(line) if m.start() >= start], default=len(line))
    return SKIP_CLAUSE.search(line[begin:end]) is not None


def spans_near(line, start, end):
    spans = [s for s in SPAN.finditer(line) if not CITE.search(s.group(1))]
    before = [s for s in spans if s.end() <= start and start - s.end() <= BEFORE]
    after = [s for s in spans if s.start() >= end and s.start() - end <= AFTER]
    return [(s.group(1), negated_or_proposed(line, s.start())) for s in list(reversed(before)) + after]


def word_re(name):
    return re.compile(r"(?<!\w)%s(?![A-Za-z0-9])" % re.escape(name))


def definition_re(name):
    n = re.escape(name)
    return re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b"
                      r"|^\s*(?:export\s+)?(?:const|let|var|function|class|interface|type)\s+%s\b"
                      r"|^\s*%s\s*[:=]" % (n, n, n))


def classify(quotes, first, last, target):
    names = []
    for quote, negated in quotes:
        name = identifier(quote)
        if name and all(name != known for known, _ in names):
            names.append((name, negated))
    if not names:
        return "WEAK", "no signal"
    lo, hi = max(1, first - SLACK), min(len(target), last + SLACK)
    for name, _ in names:
        pattern = word_re(name)
        if any(pattern.search(target[i - 1]) for i in range(lo, hi + 1)):
            return "OK", name
    for name, _ in names:
        defs = [i for i, text in enumerate(target, 1) if definition_re(name).search(text)]
        if defs:
            best = min(defs, key=lambda i: abs(i - first))
            return "MOVED", "%s %d-%d -> %d" % (name, first, last, best)
    if any(word_re(name).search(text) for name, _ in names for text in target):
        return "WEAK", "identifier present, not a definition"
    live = [name for name, negated in names if not negated]
    if not live:
        return "WEAK", "negated or proposed name, not checked"
    return "GONE", ", ".join(live)


def dated_lines(lines):
    found, inside = set(), False
    for number, line in enumerate(lines, 1):
        if DATED.match(line):
            inside = True
        elif not line.strip():
            inside = False
        if inside:
            found.add(number)
    return found


def history_lines(root, ref):
    result = subprocess.run(["git", "-C", str(root), "show", ref], capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    return result.stdout.splitlines() if result.returncode == 0 else None


def check_notes(root, notes):
    root = Path(root)
    rows = []
    cache = {}
    for note in notes:
        note = Path(note)
        lines = note.read_text(encoding="utf-8", errors="replace").splitlines()
        dated = dated_lines(lines)
        for number, line in enumerate(lines, 1):
            if number in dated:
                continue
            for match in CITE.finditer(line):
                sha, path = match.group("sha"), match.group("path")
                first = int(match.group("first"))
                last = int(match.group("last") or first)
                row = {"note": note.name, "line": number, "cite": match.group(0)}
                if sha:
                    key = (sha, path)
                    if key not in cache:
                        cache[key] = history_lines(root, "%s:%s" % (sha, path))
                    target = cache[key]
                    if target is None:
                        row.update(cls="UNRESOLVED", detail="path not in commit")
                else:
                    key = str(root / path)
                    if key not in cache:
                        target_file = root / path
                        cache[key] = (target_file.read_text(encoding="utf-8", errors="replace").splitlines()
                                      if target_file.is_file() else None)
                    target = cache[key]
                    if target is None:
                        row.update(cls="UNRESOLVED", detail="path not in repository")
                if target is not None:
                    cls, detail = classify(spans_near(line, match.start(), match.end()), first, last, target)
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
