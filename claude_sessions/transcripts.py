"""The one reader for Claude Code's .jsonl transcripts.

Eight modules used to open these files themselves, and four of them called
`readlines()` — which materialises the whole file. A single project directory
here holds transcripts past 100 MB, and `/api/dashboard` polls every 10 s, so
that pattern is both the memory ceiling and the latency floor of the app.

Everything streams. One decoding policy (`errors='replace'` — a transcript is
user data and must never raise), one timestamp parser, and a `prefilter`
substring test applied to the raw line so the common case (a caller that wants
only the lines mentioning `"Bash"` or `file_path`) never pays for a
`json.loads` it is going to discard.
"""

import json
import os
import re

from archeus.core.domain.instants import instant

__all__ = ['iter_json', 'iso_to_epoch', 'session_files']

# ponytail: a character cap per physical line; a line past it is dropped whole,
# so one huge line cannot be read into memory. Raise it if real lines ever exceed it.
MAX_LINE = 8 * 1024 * 1024


#: a text block the CLI put into a turn, not the person. `<pasted_content>` is not here: it
#: wraps what the person pasted
INJECTED = re.compile(
    r'Caveat:|<(?:system-reminder|task-notification|artifact-content-authored-by-others'
    r'|command-(?:name|message|args|contents)|local-command-(?:stdout|stderr|caveat)'
    r'|bash-(?:input|stdout|stderr)|user-prompt-submit-hook|session-start-hook|new-diagnostics'
    r'|ide_opened_file|ide_selection|ide_diagnostics|agent-message|teammate-message'
    r'|permissions instructions|environment_context|user_instructions|turn_aborted)\b')


def capped_lines(fh):
    """The lines of *fh*; a line longer than MAX_LINE characters is skipped to its end."""
    while True:
        line = fh.readline(MAX_LINE + 1)
        if not line:
            return
        if len(line) <= MAX_LINE:
            yield line
            continue
        while line and not line.endswith('\n'):
            line = fh.readline(MAX_LINE + 1)


def iter_json(path, *, limit=None, offset=0, max_bytes=None, prefilter=None, tail_bytes=None):
    """Yield each line of *path* decoded as JSON, skipping blanks and garbage.

    limit/offset count YIELDED objects, not lines — a caller paging messages
    means messages. max_bytes caps how much of the file is read at all, so a
    preview of a 200 MB transcript costs the first megabyte. prefilter is a
    substring (or tuple of substrings) required in the raw line before it is
    parsed at all.
    """
    if limit == 0:
        return
    if isinstance(prefilter, str):
        prefilter = (prefilter,)
    read = 0
    seen = 0
    try:
        fh = open(path, 'r', encoding='utf-8', errors='replace')
    except (OSError, ValueError):
        return
    with fh:
        if tail_bytes is not None:
            size = os.fstat(fh.fileno()).st_size
            if size > tail_bytes:
                fh.seek(size - tail_bytes - 1)
                # skip the cut line only when the byte before the window is not a line end
                if fh.read(1) != '\n':
                    rest = fh.readline(MAX_LINE + 1)
                    while rest and not rest.endswith('\n'):
                        rest = fh.readline(MAX_LINE + 1)
        for line in capped_lines(fh):
            if max_bytes is not None:
                read += len(line.encode('utf-8'))
                if read > max_bytes:
                    return
            if prefilter and not any(p in line for p in prefilter):
                continue
            line = line.lstrip('﻿').strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            seen += 1
            if seen <= offset:
                continue
            yield obj
            if limit is not None and seen - offset >= limit:
                return


def iso_to_epoch(ts):
    """Claude Code's ISO-8601 timestamps → epoch seconds, or None."""
    if not isinstance(ts, str) or not ts:
        return None
    at = instant(ts)
    return None if at is None else at.timestamp()


def session_files(folder, *, newest_first=True, limit=None):
    """The .jsonl transcripts in a project folder, newest first."""
    try:
        names = [n for n in os.listdir(folder) if n.endswith('.jsonl')]
    except OSError:
        return []
    def mtime(n):
        try:
            return os.path.getmtime(os.path.join(folder, n))
        except OSError:      # a session can end between listdir and stat
            return 0.0

    names.sort(key=mtime, reverse=newest_first)
    return names[:limit] if limit else names
