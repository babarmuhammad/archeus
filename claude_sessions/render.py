"""Frame-based rendering for the archeus TUI.

Screens build a list[str] frame; render_frame() diffs it against the
previous frame and rewrites only changed lines (wrapped in DECSET 2026
synchronized output) — flicker-free on Windows Terminal. Falls back to
clear+reprint when VT/console is unavailable (legacy conhost, tests).
"""

import os
import re
import sys
import shutil
import textwrap
import unicodedata

from . import config as _c
from .config import C_RESET, C_DIM, C_BOLD


# ── display width (ANSI- and wide-glyph-aware) ───────────────

_ANSI_RE = re.compile(r'(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)')


def strip_ansi(s):
    return _ANSI_RE.sub('', s)


# every escape and control sequence a terminal acts on, 7-bit and 8-bit
_SEQ = re.compile(r'''
    \x1b\[[0-?]*[ -/]*[@-~]                 # CSI (cursor, erase, SGR, modes)
  | \x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?      # OSC (title, clipboard, hyperlinks)
  | \x1b[PX^_][^\x1b]*(?:\x1b\\)?           # DCS, SOS, PM, APC
  | \x1b[ -/]*[0-~]?                        # every other escape, and a bare ESC
  | \x9b[0-?]*[ -/]*[@-~]                   # 8-bit CSI
  | [\x90\x98\x9d\x9e\x9f][^\x07\x9c]*(?:\x07|\x9c)?   # 8-bit DCS/SOS/OSC/PM/APC
''', re.X)
_BREAK = re.compile('[\r\n  \x0b\x0c\x85]+')
# the rest of C0 and C1, DEL, and the bidirectional marks and overrides that reorder text
_CTRL = re.compile('[\x00-\x1f\x7f-\x9f؜‎‏‪-‮⁦-⁩￹-￻]')
_JOINERS = frozenset('‌‍')   # ZWNJ and ZWJ: emoji sequences and some scripts need them
_C0_NO_ESC = re.compile('[\ud800-\udfff\x00-\x1a\x1c-\x1f\x7f-\x9f؜‎‏‪-‮⁦-⁩￹-￻]')
_SGR = re.compile(r'\x1b\[[0-9;:]*m')
# Tag characters are invisible, so outside a subdivision flag (black flag, tags,
# cancel tag) they could carry hidden text; only a whole flag keeps them.
_FLAG = re.compile('(\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f)')


def _drop_cf(s):
    return ''.join(ch for ch in s if ch in _JOINERS or unicodedata.category(ch) != 'Cf')


def clean(s):
    """*s* as one line of inert text: no escape sequence, no control character,
    no line break (a break becomes a space), tabs as spaces."""
    s = _SEQ.sub('', '' if s is None else str(s))
    s = _BREAK.sub(' ', s.replace('\t', '    '))
    s = _CTRL.sub('', s.encode('utf-8', 'ignore').decode('utf-8'))
    if not s.isascii():
        s = ''.join(p if i % 2 else _drop_cf(p) for i, p in enumerate(_FLAG.split(s)))
    return s


def clean_block(s):
    """*s* as inert text that keeps its line breaks and tabs: the body of a message,
    where clean() would join the lines."""
    s = _SEQ.sub('', '' if s is None else str(s)).replace('\r\n', '\n').replace('\r', '\n')
    s = _CTRL.sub(lambda m: m.group() if m.group() in '\n\t' else '', s)
    if not s.isascii():
        s = ''.join(ch for ch in s if ch in _JOINERS or unicodedata.category(ch) != 'Cf')
    return s


def sgr_safe(s):
    """*s* as one line that keeps its SGR colours: every other escape sequence goes, a
    break becomes a space, and every other control character goes."""
    s = _SEQ.sub(lambda m: m.group(0) if _SGR.fullmatch(m.group(0)) else '', s)
    return _C0_NO_ESC.sub('', _BREAK.sub(' ', s))


def _char_width(ch):
    """Display columns for one character: combining 0, wide/fullwidth 2, else 1."""
    cat = unicodedata.category(ch)
    if unicodedata.combining(ch) or cat in ('Mn', 'Me') or (cat == 'Cf' and ch != '\xad'):
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1


def disp_width(s):
    """Terminal display width: ANSI codes 0, wide/fullwidth 2, combining 0."""
    return sum(_char_width(ch) for ch in strip_ansi(s))


def trunc(s, width):
    """Truncate to display width, appending '…' if cut. ANSI-safe:
    escape codes are preserved and never split; C_RESET appended if any code present."""
    if width <= 0:
        return ''
    if disp_width(s) <= width:
        return s
    out = []
    used = 0
    limit = max(0, width - 1)   # room for ellipsis
    i = 0
    had_ansi = False
    link = False
    while i < len(s):
        m = _ANSI_RE.match(s, i)
        if m:
            seq = m.group(0)
            out.append(seq)
            had_ansi = True
            if seq.startswith('\x1b]8;'):
                link = seq[4:] not in (';\x07', ';\x1b\\')
            i = m.end()
            continue
        if s[i] in '\x1b\x90\x98\x9b\x9d\x9e\x9f':
            m = _SEQ.match(s, i)
            i = m.end() if m else i + 1
            continue
        ch = s[i]
        w = _char_width(ch)
        if used + w > limit:
            break
        out.append(ch)
        used += w
        i += 1
    out.append('…')
    if link:
        out.append('\x1b]8;;\x1b\\')
    if had_ansi:
        out.append(C_RESET)
    return ''.join(out)


def pad(s, width, align='left'):
    """Pad to display width (never truncates)."""
    gap = width - disp_width(s)
    if gap <= 0:
        return s
    return (' ' * gap + s) if align == 'right' else (s + ' ' * gap)


def fit(s, width, align='left'):
    """Truncate + pad to exactly `width` display columns."""
    return pad(trunc(s, width), width, align)


def tail(s, width):
    """The end of *s* that fits *width* columns, led by '…' when the start is cut.
    For a line being typed into: the caret sits at the end, so the end must show."""
    if width <= 0:
        return ''
    if disp_width(s) <= width:
        return s
    out, used = [], 0
    for ch in reversed(s):
        used += _char_width(ch)
        if used > width - 1:
            break
        out.append(ch)
    return '…' + ''.join(reversed(out))


def wrap(s, width):
    """*s* as lines of at most *width* display columns. textwrap counts characters,
    so text with wide or zero-width glyphs would drift off the budget; text where every
    character is exactly one column keeps textwrap's breaks. The other path breaks at
    the last space that fits, after the line's own indent, keeps the spacing inside a
    line, and hard-cuts only a run with no such space. One pass: linear in len(s)."""
    if s.isascii() or all(_char_width(ch) == 1 for ch in s):
        return textwrap.wrap(s, width) or ['']
    lines, pos, n = [], 0, len(s)
    while True:
        start = pos
        while start < n and s[start] == ' ':
            start += 1
        end, used = pos, 0
        while end < n:
            w = _char_width(s[end])
            if used + w > width:
                break
            used += w
            end += 1
        if end >= n:
            lines.append(s[pos:])
            return lines
        sp = end if s[end] == ' ' else s.rfind(' ', start, end)
        if sp > start:
            lines.append(s[pos:sp])
            pos = sp + 1
            while pos < n and s[pos] == ' ':
                pos += 1
        else:
            end = max(end, pos + 1)      # a glyph wider than the budget still gets a line
            lines.append(s[pos:end])
            pos = end


# ── frame renderer ───────────────────────────────────────────

_prev_frame    = None
_screen_active = False
_last_size     = None


def _vt_ok():
    """VT output usable right now (real console + VT mode enabled)?"""
    from . import ui
    if not ui._VT_ENABLED:
        return False
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


def _w(text):
    """Write to stdout, tolerating closed/odd streams (test harness)."""
    try:
        sys.stdout.write(text)
    except Exception:
        _c.log.exception('render write failed')


def _flush():
    try:
        sys.stdout.flush()
    except Exception:
        _c.log.exception('render flush failed')


def content_width():
    """Usable frame width — full terminal width (min 40)."""
    try:
        cols = shutil.get_terminal_size().columns
    except Exception:
        cols = 80
    return max(cols - 1, 40)


def invalidate():
    """Force a full repaint on the next render_frame call."""
    global _prev_frame
    _prev_frame = None


def render_frame(lines):
    """Render a frame. Diff-rewrite on VT consoles; clear+print fallback otherwise."""
    global _prev_frame, _last_size

    if not _vt_ok():
        # Legacy behavior: clear + full print
        from .ui import _cls
        _cls()
        _w('\n'.join(lines) + '\n')
        _flush()
        _prev_frame = None
        return

    try:
        size = shutil.get_terminal_size()
    except Exception:
        size = None
    if size != _last_size:
        _last_size = size
        invalidate()

    prev = _prev_frame
    out = ['\x1b[?2026h']   # begin synchronized update (ignored if unsupported)

    if prev is None:
        out.append('\x1b[2J\x1b[H')
        for i, line in enumerate(lines):
            out.append(f'\x1b[{i+1};1H\x1b[K{line}')
    else:
        n = max(len(lines), len(prev))
        for i in range(n):
            new = lines[i] if i < len(lines) else ''
            old = prev[i] if i < len(prev) else None
            if new != old:
                out.append(f'\x1b[{i+1};1H\x1b[K{new}')

    out.append('\x1b[?2026l')
    _w(''.join(out))
    _flush()
    _prev_frame = list(lines)


def screen_init():
    """Enter alternate screen buffer + hide cursor. Idempotent; no-op without VT."""
    global _screen_active
    if _screen_active or not _vt_ok():
        return
    _w('\x1b[?1049h\x1b[?25l\x1b[2J\x1b[H')
    _flush()
    _screen_active = True
    invalidate()


def screen_restore():
    """Leave alternate buffer + restore cursor. Idempotent, safe to call twice."""
    global _screen_active
    if not _screen_active:
        return
    _w('\x1b[0m\x1b[?25h\x1b[?1049l')
    _flush()
    _screen_active = False
    invalidate()


def screen_active():
    return _screen_active


def frame_height():
    """Rows available in the current console window."""
    try:
        return shutil.get_terminal_size().lines
    except Exception:
        return 24


# ── frame line builders ──────────────────────────────────────

#: The wordmark, and the first crumb of every screen's header. Upper case only
#: here — the product is `archeus` in prose (notes/brand-study.md 4.5) and this
#: is the mark, not the word. It lived as a bare literal at eleven call sites in
#: ui.py alone, which is eleven places the last rename had to find by grep.
WORDMARK = 'ARCHEUS'


def header(*crumbs):
    """Breadcrumb title bar:  ARCHEUS ▸ project ▸ SESSIONS """
    hb = _c.C_HEADER_BG
    text = '  ' + ' ▸ '.join(f'{C_BOLD}{clean(c)}{C_RESET}{hb}' for c in crumbs) + ' '
    w = content_width()
    return f'{hb}{fit(text, w)}{C_RESET}'


def hline(width=None):
    w = width if width is not None else content_width()
    return f'  {C_DIM}{"─" * max(0, w - 4)}{C_RESET}'


def sep_line(label):
    """Render a separator item: fixed-width '────' labels stretch to the
    current terminal width; anything else renders as a dim label."""
    if label and set(label.strip()) == {'─'}:
        return hline()
    return f"  {C_DIM}{trunc(sgr_safe(label), content_width() - 2)}{C_RESET}"


def row(label, selected=False):
    """List row. Selected = full-line background highlight (with > glyph
    kept so the 16-color/reverse-video fallback still reads clearly)."""
    label = sgr_safe(label)
    w = content_width()
    if selected:
        # strip inner colors so the highlight bar is uniform across the line
        return f'{_c.C_SEL_BG}{fit(" ▸ " + strip_ansi(label), w)}{C_RESET}'
    return fit('   ' + label, w)


def hint_bar(text):
    """Bottom hint/status line."""
    w = content_width()
    return f'{C_DIM}{fit("  " + clean(text).strip(), w)}{C_RESET}'


def hint_keys(pairs, prefix='', suffix=''):
    """Hint line where each (key, label) renders the key in accent and the
    label dim, so command keys stand out from surrounding text. Optional
    prefix/suffix are dim.

    Drops WHOLE items that do not fit rather than truncating the line, which cut
    the last hint mid-word: the session bar reached ten items and ~118 columns
    when hand-off moved into it, so on an 80-column terminal `⇧K hand off`
    rendered as `⇧K hand o…` and read as a rendering bug. A `+n` tail says the
    rest are still there — `/` opens the palette that lists them all.
    """
    lead = f"  {C_DIM}{sgr_safe(prefix)}{C_RESET}   " if prefix else "  "
    tail = f"   {C_DIM}{sgr_safe(suffix)}{C_RESET}" if suffix else ''
    room = content_width() - disp_width(lead) - disp_width(tail)

    def pack(space):
        parts, used, dropped = [], 0, 0
        for key, label in pairs:
            key, label = clean(key), clean(label)
            w = disp_width(key) + 1 + disp_width(label) + (3 if parts else 0)
            if used + w > space:
                dropped += 1
                continue
            parts.append(f"{_c.C_ACCENT}{key}{C_RESET} {C_DIM}{label}{C_RESET}")
            used += w
        return parts, dropped

    parts, dropped = pack(room)
    if dropped:                      # the `+n` needs its own room, so refit
        parts, dropped = pack(room - 5)
        tail = f"   {C_DIM}+{dropped}{C_RESET}" + tail
    return trunc(lead + "   ".join(parts) + tail, content_width())


def progress_bar(tick, width=36):
    """Indeterminate (knight-rider) progress bar string. Animate by passing
    an incrementing tick."""
    seg = 6
    span = max(1, width - seg)
    pos = tick % (2 * span)
    if pos >= span:
        pos = 2 * span - pos
    return (f"{C_DIM}{'·' * pos}{C_RESET}"
            f"{_c.C_ACCENT}{'━' * seg}{C_RESET}"
            f"{C_DIM}{'·' * (span - pos)}{C_RESET}")


def meter(pct, width=10, color=''):
    """Determinate progress bar: ▕████░░░░░░▏ filled to pct (0-100)."""
    pct = max(0.0, min(100.0, pct))
    filled = round(width * pct / 100)
    return (f"{C_DIM}▕{C_RESET}{color}{'█' * filled}{C_RESET}"
            f"{C_DIM}{'░' * (width - filled)}▏{C_RESET}")


def cols(parts, widths, aligns=None):
    """Join columns at fixed display widths. widths[i] None = remaining space."""
    w = content_width()
    aligns = aligns or ['left'] * len(parts)
    fixed = sum(x for x in widths if x is not None)
    remaining = max(4, w - fixed - 3)
    pieces = []
    for part, width, align in zip(parts, widths, aligns):
        pieces.append(fit(part, remaining if width is None else width, align))
    return ''.join(pieces)
