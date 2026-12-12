"""Check path:line citations in V2 notes against the repository on disk. Read-only: never edits a note.

Classes: OK (identifier on the cited line or within 15 lines), MOVED (identifier is a definition
elsewhere in the file), GONE (identifier nowhere in the file), WEAK (no signal, or identifier present
but not a definition), UNRESOLVED (cited path not in the repository or commit, or a partial path that matches no tracked file or
several), REANCHORED (a body
cite that a dated paragraph re-anchored to a new `path:line` which is OK; a stale new anchor keeps its
own class).
A cite on a line of a dated paragraph (Re-anchored / Re-checked / Dated check / Citation check) is an
echo of an old cite and is not checked. A `<sha>:path:line` or `<sha>^:path:line` cite is read with
`git show`, not from the working tree. A sha cite needs the exact repository path at that commit: partial
paths are resolved for working-tree cites only.

Usage: py cite_check.py --root <repo root> <note.md> [<note.md> ...]
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

CITE = re.compile(
    r"(?<![\w/.-])(?:(?P<sha>[0-9a-f]{7,40}\^?):)?"
    r"(?P<path>(?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_.\-]+\.(?:py|ts|tsx|js|mjs|md|json|toml|yml|yaml"
    r"|html|css|sh|ps1|txt|cfg|ini|csv))`?:(?P<first>\d+)(?:-(?P<last>\d+))?(?!\d)")
SPAN = re.compile(r"`([^`]{2,})`")
CLAUSE_END = re.compile(r"[.;:!?](?=\s|$)|,(?=\s)|\s(?:so|but)(?=\s)")
SKIP_CLAUSE = re.compile(r"\b(?:neither|nor|never|not in|does not|do not|proposed|would be named|planned|new test)\b"
                         r"|\bno\s+(?:[\w-]+\s+)?`", re.IGNORECASE)
DATED = re.compile(r"^\s*(?:[-*]\s+)?(?:Re-anchored|Re-checked|Dated check|Citation check)\b"
                   r"(?=.{0,40}?(?:\d{4}-\d{2}-\d{2}|\bfyq\d+))")
# A bullet that opens with a verdict label or a cite is an echo of an old cite; any other bullet is a new item.
BULLET = re.compile(r"^\s*[-*]\s")
ECHO = re.compile(r"^\s*[-*]\s+(?:[A-Z]{2,}\b|[A-Z][A-Za-z-]*:|`)")
FILE_EXTS = {"py", "ts", "tsx", "js", "mjs", "md", "json", "toml", "yml", "yaml", "html", "css", "sh",
             "ps1", "txt", "cfg", "ini", "csv"}
BEFORE, AFTER, SLACK = 80, 40, 15
CLASSES = ("OK", "REANCHORED", "MOVED", "GONE", "WEAK", "UNRESOLVED")
WAS = re.compile(r"\bwas :(?P<first>\d+)(?:-(?P<last>\d+))?(?!\d)")
NOW = re.compile(r"\bnow\b")
GIT_TIMEOUT_S = 30
MAX_TARGET_BYTES = 4 * 1024 * 1024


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


def negated_or_proposed(line, span, cite_start):
    # A name before the cite is negated only up to the next clause end: "never pass `x`; it lives at a.py:2"
    # leaves the cite live. A name after the cite ("Neither file calls `x`.") still covers the cite before it.
    if span.end() <= cite_start and CLAUSE_END.search(line[span.end():cite_start]):
        return False
    start = span.start()
    begin = max([m.end() for m in CLAUSE_END.finditer(line) if m.end() <= start], default=0)
    end = min([m.start() for m in CLAUSE_END.finditer(line) if m.start() >= start], default=len(line))
    return SKIP_CLAUSE.search(line[begin:end]) is not None


CUT_END = re.compile(r"[.!?](?=\s|$)|\s(?:so|but)(?=\s)")
BARE_CITE = re.compile(r"`:\d+(?:-\d+)?`")


def cut(text):
    # Between a name and a cite: an unmatched ")" closes the parenthetical the name sits in; a sentence end
    # outside any parenthesis ends the clause. Commas and punctuation inside a parenthesis stay in the clause.
    depth, flat = 0, []
    for ch in text:
        if ch == "(":
            depth += 1
            flat.append(" ")
        elif ch == ")":
            if depth == 0:
                return True
            depth -= 1
            flat.append(" ")
        else:
            flat.append(" " if depth else ch)
    return CUT_END.search("".join(flat)) is not None


def spans_near(line, start, end):
    # A span across a cut (another clause, or a parenthetical closed in between) still counts as a name for OK and
    # MOVED, but it cannot make the cite GONE: the name is probably the neighbour's.
    spans = [s for s in SPAN.finditer(line) if not CITE.search(s.group(1))]
    before = [s for s in spans if s.end() <= start and start - s.end() <= BEFORE]
    after = [s for s in spans if s.start() >= end and s.start() - end <= AFTER]
    found = []
    for s in list(reversed(before)) + after:
        gap = line[s.end():start] if s.end() <= start else line[end:s.start()]
        across = cut(gap) or CITE.search(gap) is not None or BARE_CITE.search(gap) is not None
        found.append((s.group(1), negated_or_proposed(line, s, start), across))
    return found


def word_re(name):
    return re.compile(r"(?<!\w)%s(?![A-Za-z0-9])" % re.escape(name))


def definition_re(name):
    n = re.escape(name)
    return re.compile(r"^\s*(?:async\s+)?(?:def|class)\s+%s\b"
                      r"|^\s*(?:export\s+)?(?:const|let|var|function|class|interface|type)\s+%s\b"
                      r"|^\s*%s\s*[:=]" % (n, n, n))


def classify(quotes, first, last, target):
    names = {}
    for quote, negated, across in quotes:
        name = identifier(quote)
        if name:
            names.setdefault(name, []).append((negated, across))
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
    live = [name for name, flags in names.items()
            if any(not negated and not across for negated, across in flags)]
    if live:
        return "GONE", ", ".join(live)
    if any(not negated for flags in names.values() for negated, _ in flags):
        return "WEAK", "name across a clause or parenthesis, not checked"
    return "WEAK", "negated or proposed name, not checked"


def dated_lines(lines):
    found, inside = set(), False
    for number, line in enumerate(lines, 1):
        if DATED.match(line):
            inside = True
        elif not line.strip() or (BULLET.match(line) and not ECHO.match(line)):
            inside = False
        if inside:
            found.add(number)
    return found


def span_key(sha, path, first, last):
    # The one key shape for every re-anchor entry and lookup. "<sha>^" keeps its caret: it names the parent
    # commit, other lines than "<sha>" (ADR-0054 cites 2664355c^). A sha-less key never equals a sha-pinned one.
    span = str(int(first)) + ("-%d" % int(last) if last else "")     # "02" and "2" name the same line
    return "%s%s:%s" % ((sha + ":") if sha else "", path, span)


def cite_key(match):
    # Built from the groups, not match.group(0): the backtick of the `path`:N form sits inside group(0).
    return span_key(match.group("sha"), match.group("path"), match.group("first"), match.group("last"))


def reanchors(lines, dated):
    # A dated line gives old -> new as "`path:old` ... now `path:new`" (no other cite and no ";" between,
    # so a "-> line N" item is not paired with the next one) or as "`path:new` (was :old)" (the path of the
    # new cite is implied). Newer paragraphs sit above older ones in a note, so the first mention wins.
    found = {}
    for number in sorted(dated):
        line = lines[number - 1]
        cites = list(CITE.finditer(line))
        if WAS.search(line):
            for was in WAS.finditer(line):
                prior = [c for c in cites if c.end() <= was.start()]
                if prior:
                    key = span_key(prior[-1].group("sha"), prior[-1].group("path"), was.group("first"), was.group("last"))
                    found.setdefault(key, prior[-1])
        for old, new in zip(cites, cites[1:]):          # a line may hold both a "now" pair and a "was" clause
            between = line[old.end():new.start()]
            if NOW.search(between) and ";" not in between:
                found.setdefault(cite_key(old), new)
    return found


def split_lines(data):
    # Lines end at "\n" only, as grep and editors count them; str.splitlines() also breaks on form feed, U+2028, U+0085.
    # Every trailing "\r" is dropped too, so CRLF sources keep the line numbers an editor shows.
    lines = data.decode("utf-8", errors="replace").split("\n")
    if lines[-1] == "":
        lines.pop()
    return [line[:-1] if line.endswith("\r") else line for line in lines]


def history_lines(root, ref):
    try:
        result = subprocess.run(["git", "-C", str(root), "show", ref], capture_output=True, timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return None         # a hung or failed git show is reported as a cite the commit does not hold
    return split_lines(result.stdout) if result.returncode == 0 else None


def tracked_files(root, cache):
    if "git ls-files" in cache:
        return cache["git ls-files"]
    try:
        listing = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, timeout=GIT_TIMEOUT_S)
    except (OSError, subprocess.SubprocessError):
        return []           # not cached: the next cite asks git again
    if listing.returncode != 0:
        return []
    cache["git ls-files"] = [name.decode("utf-8", errors="replace") for name in listing.stdout.split(b"\0") if name]
    return cache["git ls-files"]


def resolve_partial(root, path, cache):
    # Returns (repository path or None, reason). Memoised per cited path; a failed listing is not memoised.
    key = ("partial", path)
    if key in cache:
        return cache[key]
    files = tracked_files(root, cache)
    if "git ls-files" not in cache:
        return None, "git ls-files failed"
    hits = [f for f in files if (f == path or f.endswith("/" + path)) and (root / f).is_file()]
    if len(hits) == 1:
        cache[key] = (hits[0], None)
    elif hits:
        cache[key] = (None, "ambiguous partial path: %d tracked files end in it" % len(hits))
    else:
        cache[key] = (None, "path not in repository")
    return cache[key]


def _inside(root, path):
    return path.resolve().is_relative_to(root.resolve())


def target_lines(root, match, cache):
    # Returns (lines or None, repository path a partial cite resolved to or None, reason when lines is None).
    sha, path = match.group("sha"), match.group("path")
    if sha:
        key = (sha, path)
        if key not in cache:
            cache[key] = history_lines(root, "%s:%s" % (sha, path))
        if cache[key] is None:
            return None, None, "path not in commit"
        return cache[key], None, None
    target, via = root / path, None
    if not (target.is_file() and _inside(root, target)):
        via, reason = resolve_partial(root, path, cache)
        if via is None:
            return None, None, reason
        target = root / via
        if not _inside(root, target):
            return None, via, "outside the repository"
    key = str(target.resolve())
    if key not in cache:
        try:
            if target.stat().st_size > MAX_TARGET_BYTES:
                # Measured before the read: an oversized file is neither decoded nor cached.
                return None, via, "target file is over the %d byte limit" % MAX_TARGET_BYTES
            # fyq1582: the read itself is bounded too (MAX+1 bytes): a file that grows between
            # the stat and the read is still refused, not read whole
            with target.open("rb") as fh:
                data = fh.read(MAX_TARGET_BYTES + 1)
            if len(data) > MAX_TARGET_BYTES:
                return None, via, "target file is over the %d byte limit" % MAX_TARGET_BYTES
            cache[key] = split_lines(data)
        except OSError:
            return None, via, "file unreadable"
    return cache[key], via, None


def check_cite(root, quotes, match, cache):
    first = int(match.group("first"))
    last = int(match.group("last") or first)
    if match.group("sha") and shutil.which("git") is None:
        return "UNRESOLVED", "git not available"
    target, via, reason = target_lines(root, match, cache)
    if target is None:
        return "UNRESOLVED", reason
    cls, detail = classify(quotes, first, last, target)
    if via:
        detail += " (resolved to %s)" % via
    return cls, detail


def check_notes(root, notes):
    root = Path(root)
    rows = []
    cache = {}
    for note in notes:
        note = Path(note)
        lines = split_lines(note.read_bytes())
        dated = dated_lines(lines)
        found = reanchors(lines, dated)
        for number, line in enumerate(lines, 1):
            if number in dated:
                continue
            for match in CITE.finditer(line):
                row = {"note": note.name, "line": number, "cite": match.group(0)}
                quotes = spans_near(line, match.start(), match.end())
                row["cls"], row["detail"] = check_cite(root, quotes, match, cache)
                new = found.get(cite_key(match))
                if new is not None and row["cls"] != "OK":     # a cite that still holds stays OK
                    cls, detail = check_cite(root, quotes, new, cache)
                    if cls == "OK":
                        row["cls"], row["detail"] = "REANCHORED", "%s (%s)" % (new.group(0), detail)
                    elif cls in ("MOVED", "GONE"):
                        row["cls"], row["detail"] = cls, "re-anchored to %s: %s" % (new.group(0), detail)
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
