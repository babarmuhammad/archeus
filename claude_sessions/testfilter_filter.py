"""stdin→stdout failures-only filter for test-runner output (see
testfilter_hook.py). Keeps failure lines, everything from a failure section on,
and the final summary; suppresses pass noise. Never errors; exit 0 always so
the test command's own exit code (via pipefail) is what Claude sees.
"""

import re
import sys

TAIL_KEEP = 10          # always keep the last N lines (summary)
MAX_LINES = 400         # hard cap on kept body lines

_FAIL = re.compile(
    r'(FAILED|ERROR(S)?\b|error(\[|:)|--- FAIL|^FAIL\b|AssertionError|Traceback'
    r'|panic:|Exception\b|failed\b|^\s*not ok\b)', re.I)
_SECTION = re.compile(r'=+ (FAILURES|ERRORS) =+')
# a passing/progress line: says PASSED/ok/skipped or is just a dots-progress bar
_PASS = re.compile(r'(\b(PASSED|PASS|ok|SKIPPED|xfail)\b|^\s*\.+\s*(\[\s*\d+%\])?\s*$)', re.I)
# inside a failure section only a per-test result line is noise; a traceback line
# that happens to say "ok" or "pass" is part of the failure
_RESULT = re.compile(r'^\s*(PASSED|SKIPPED|xfail)\b|\s(PASSED|SKIPPED|xfail)\s*$', re.I)


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError, OSError):
        pass
    raw = sys.stdin.buffer.read() if hasattr(sys.stdin, 'buffer') else sys.stdin.read().encode('utf-8')
    enc = 'utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig'
    lines = raw.decode(enc, errors='replace').splitlines()
    kept, in_fail_section = [], False
    for ln in lines[:-TAIL_KEEP] if len(lines) > TAIL_KEEP else []:
        if _SECTION.search(ln):
            in_fail_section = True
        if _FAIL.search(ln):
            kept.append(ln)                          # failures always kept
        elif in_fail_section:
            if not _RESULT.search(ln):               # a traceback body; a result line is not
                kept.append(ln)
        elif _PASS.search(ln):
            continue                                 # drop pass/progress noise anywhere
    kept = kept[:MAX_LINES]
    tail = lines[-TAIL_KEEP:] if len(lines) > TAIL_KEEP else lines
    suppressed = len(lines) - len(kept) - len(tail)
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
