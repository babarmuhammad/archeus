"""stdin→stdout failures-only filter for test-runner output (see
testfilter_hook.py). Keeps failure lines, everything from a failure section on,
and the final summary; suppresses pass noise. Never errors; exit 0 always so
the test command's own exit code (via pipefail) is what Claude sees.
"""

import io
import locale
import re
import sys
from collections import deque

TAIL_KEEP = 10          # always keep the last N lines (summary)
MAX_LINES = 400         # hard cap on kept body lines

_FAIL = re.compile(
    r'(FAILED|ERROR(S)?\b|error(\[|:)|--- FAIL|^FAIL\b|AssertionError|Traceback'
    r'|panic:|Exception\b|failed\b|^\s*not ok\b)', re.I)
_SECTION = re.compile(r'=+ (FAILURES|ERRORS) =+|^--- FAIL\b')
# a passing/progress line: says PASSED/ok/skipped or is just a dots-progress bar
_PASS = re.compile(r'(\b(PASSED|PASS|ok|SKIPPED|xfail)\b|^\s*\.+\s*(\[\s*\d+%\])?\s*$)', re.I)
# inside a failure section only a per-test result line is noise; a traceback line
# that happens to say "ok" or "pass" is part of the failure
_RESULT = re.compile(r'^\s*(PASSED|SKIPPED|xfail)\b|\s(PASSED|SKIPPED|xfail)\s*$', re.I)


def _decode_line(raw):
    # a runner that does not write UTF-8 (cp1252, cp936) hands over a line that is not
    # valid UTF-8: that whole line is decoded in the console codepage instead
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        try:
            return raw.decode(locale.getpreferredencoding(False), 'replace')
        except LookupError:     # a console codepage Python does not know: no line lost
            return raw.decode('utf-8', 'replace')


class _Joined(io.RawIOBase):
    """The bytes read for the BOM, then the rest of stdin, unchanged."""

    def __init__(self, head, rest):
        self._head, self._rest = head, rest

    def readable(self):
        return True

    def readinto(self, b):
        if self._head:
            n = min(len(b), len(self._head))
            b[:n] = self._head[:n]
            self._head = self._head[n:]
            return n
        data = self._rest.read(len(b))
        b[:len(data)] = data
        return len(data)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError, OSError):
        pass
    buf = sys.stdin.buffer
    # read(2) blocks until two bytes or EOF; peek(2) returns whatever one pipe read gave,
    # so a slow pipe that hands over a UTF-16 BOM one byte at a time was decoded as UTF-8
    head = buf.read(2)
    raw = io.BufferedReader(_Joined(head, buf))
    if head in (b'\xff\xfe', b'\xfe\xff'):
        text = io.TextIOWrapper(raw, encoding='utf-16', errors='replace')
    else:
        # latin-1 maps every byte to one character, so the lines keep their bytes and
        # newlines; each line is then decoded on its own
        text = (_decode_line(ln.encode('latin-1'))
                for ln in io.TextIOWrapper(raw, encoding='latin-1'))
    kept, in_fail_section, total = [], False, 0
    tail = deque(maxlen=TAIL_KEEP)
    for ln in text:                                  # streamed: a whole run is never held at once
        ln = ln.rstrip('\r\n')
        total += 1
        if len(tail) == TAIL_KEEP:
            body = tail[0]
            if _SECTION.search(body):
                in_fail_section = True
            if _FAIL.search(body):
                if len(kept) < MAX_LINES:
                    kept.append(body)                # failures always kept
            elif in_fail_section:
                if not _RESULT.search(body) and len(kept) < MAX_LINES:
                    kept.append(body)                # a traceback body; a result line is not
            elif _PASS.search(body):
                pass                                 # drop pass/progress noise anywhere
        tail.append(ln)
    tail = list(tail)
    suppressed = total - len(kept) - len(tail)
    out = kept + tail
    if suppressed > 0:
        out.append(f'[archeus testfilter: {suppressed} lines suppressed]')
    sys.stdout.write('\n'.join(out) + '\n')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        sys.exit(0)
