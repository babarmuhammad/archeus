"""Render real TUI frames to PNG for the README.

The GUI can be screenshotted with a browser; the TUI cannot, and a terminal
capture pasted as text loses every colour the interface uses to mean something.
So this drives the actual screens through the same fake keyboard the test suite
uses, captures the ANSI they emit, and paints it with the palette archeus
itself resolves — a real frame, not a mock-up, and regenerable when the screens
change.

    py -3 tools/shot_tui.py

Writes docs/img/tui-*.png.
"""

import io
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))

from claude_sessions import themes as _themes

OUT = os.path.join(ROOT, 'docs', 'img')

#: Which palette the published TUI captures wear. `graph` — the same world the
#: GUI captures use, so the two halves of one published set are one look rather
#: than two. It is a hidden palette (a world owns it), which is exactly why it
#: has to be named here: the picker will never hand it over.
SHOT_PALETTE = 'graph'

#: the 16 ANSI colours, DERIVED from that palette rather than written down
#: again. The list used to be sixteen literals copied off the default theme,
#: which is the shape this repo has been bitten by before: a second spelling of
#: a canonical value is not a guard, it is a second thing to keep in step, and
#: nothing would have failed when the palette moved underneath it.
_P = _themes.PALETTES[SHOT_PALETTE]


def _base16(p):
    """The 16 terminal colours for a palette.

    A palette states surfaces and roles, not an ANSI ramp, so the eight bright
    slots are the same hues lifted toward white — which is what a terminal's
    bright half is. `hex_to_x256` is deliberately not used: it never returns
    0-15 (those are user-configurable in a real terminal), and this is the
    renderer that has to DRAW them."""
    def rgb(h):
        return [int(h[i:i + 2], 16) for i in (1, 3, 5)]

    def hexs(c):
        return '#%02x%02x%02x' % tuple(int(max(0, min(255, v))) for v in c)

    def lift(h, t=.35):
        return hexs([v + (255 - v) * t for v in rgb(h)])

    def mix(a, b, t=.5):
        x, y = rgb(a), rgb(b)
        return hexs([x[i] + (y[i] - x[i]) * t for i in range(3)])

    # Cyan is the one slot a palette does not state. It is NOT `code`, which is
    # a code-block ground and comes out near-black; blending the two hues that
    # bracket it — the ok/teal role and the blue accent — is the derivation that
    # keeps it a real hue of THIS palette rather than a literal from another.
    dark = [p['bg2'], p['err'], p['ok'], p['warn'], p['accent'], p['accent2'],
            mix(p['ok'], p['accent']), p['txt']]
    return dark + [p['dim']] + [lift(c) for c in dark[1:7]] + [lift(p['txt'], .6)]


BASE16 = _base16(_P)
BG = _P['bg']
FG = _P['txt']


def cube(n):
    """xterm-256 index -> hex."""
    if n < 16:
        return BASE16[n]
    if n < 232:
        n -= 16
        r, g, b = n // 36, (n % 36) // 6, n % 6
        lv = [0, 95, 135, 175, 215, 255]
        return '#%02x%02x%02x' % (lv[r], lv[g], lv[b])
    v = 8 + (n - 232) * 10
    return '#%02x%02x%02x' % (v, v, v)


class Cell:
    __slots__ = ('ch', 'fg', 'bg', 'bold')

    def __init__(self, ch=' ', fg=None, bg=None, bold=False):
        self.ch, self.fg, self.bg, self.bold = ch, fg, bg, bold


_SGR = re.compile(r'\033\[([0-9;]*)m')


def parse(text, width=100):
    """ANSI text -> list of rows of Cells. Only the SGR subset archeus emits:
    reset, bold, the 16 base colours, and 38/48;5;<n>."""
    rows, cur = [], []
    fg = bg = None
    bold = False
    i = 0
    while i < len(text):
        m = _SGR.match(text, i)
        if m:
            codes = [int(c or 0) for c in (m.group(1) or '0').split(';')]
            j = 0
            while j < len(codes):
                c = codes[j]
                if c == 0:
                    fg = bg = None
                    bold = False
                elif c == 1:
                    bold = True
                elif 30 <= c <= 37:
                    fg = BASE16[c - 30]
                elif 90 <= c <= 97:
                    fg = BASE16[8 + c - 90]
                elif 40 <= c <= 47:
                    bg = BASE16[c - 40]
                elif 100 <= c <= 107:
                    bg = BASE16[8 + c - 100]
                elif c in (38, 48) and j + 2 < len(codes) and codes[j + 1] == 5:
                    col = cube(codes[j + 2])
                    if c == 38:
                        fg = col
                    else:
                        bg = col
                    j += 2
                j += 1
            i = m.end()
            continue
        ch = text[i]
        i += 1
        if ch == '\n':
            rows.append(cur)
            cur = []
            continue
        if ch == '\r' or ch == '\x1b':
            continue
        cur.append(Cell(ch, fg, bg, bold))
    if cur:
        rows.append(cur)
    return [r[:width] for r in rows]


def paint(rows, path, cols=100, pad=18):
    """Render `rows` and write a PNG. Returns (width, height)."""
    img = render_image(rows, cols=cols, pad=pad)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return img.size


def render_image(rows, cols=100, pad=18):
    """The frame as a PIL image.

    Split out of `paint` so the tour recorder can assemble frames without a
    second painter: a recording whose colours came from somewhere else would
    not be a recording of this interface.
    """
    from PIL import Image, ImageDraw, ImageFont

    def font(name, size):
        for cand in (name, os.path.join(os.environ.get('WINDIR', r'C:\Windows'),
                                        'Fonts', name)):
            try:
                return ImageFont.truetype(cand, size)
            except Exception:
                continue
        return ImageFont.load_default()

    size = 15
    reg = font('consola.ttf', size)
    bold = font('consolab.ttf', size)
    # Consolas has no box-drawing icons or arrows, so those cells came out as
    # tofu. Segoe UI Symbol covers them; picked per GLYPH, not per run.
    sym = font('seguisym.ttf', size)

    # A missing glyph is not blank — the font draws .notdef, a filled box, so
    # "has a bounding box" says nothing. Compare the rendered mask against
    # .notdef itself instead.
    notdef = {f: bytes(f.getmask('￿')) for f in (reg, bold)}

    def pick(cell):
        base = bold if cell.bold else reg
        try:
            if bytes(base.getmask(cell.ch)) != notdef[base]:
                return base
        except Exception:
            pass
        return sym

    cw = int(reg.getlength('M'))
    ch = size + 6
    w = cols * cw + pad * 2
    h = len(rows) * ch + pad * 2
    img = Image.new('RGB', (w, h), BG)
    d = ImageDraw.Draw(img)
    for y, row in enumerate(rows):
        for x, cell in enumerate(row):
            px, py = pad + x * cw, pad + y * ch
            if cell.bg:
                d.rectangle([px, py, px + cw, py + ch], fill=cell.bg)
            if cell.ch != ' ':
                d.text((px, py + 2), cell.ch, font=pick(cell),
                       fill=cell.fg or FG)
    return img


def capture(build):
    """Run `build()` with stdout captured and the frame cache invalidated."""
    from claude_sessions import render
    buf = io.StringIO()
    real, sys.stdout = sys.stdout, buf
    try:
        render.invalidate()
        build()
    finally:
        sys.stdout = real
    return buf.getvalue()


# ── driving the real screens ─────────────────────────────────

def last_frame(text):
    """The final complete frame. Off a real console the renderer diff-writes,
    but stdout here is not a tty so every frame is printed whole, separated by
    the clear-screen escape."""
    parts = re.split(r'\033\[2J\033\[H', text)
    for chunk in reversed(parts):
        if chunk.strip():
            return chunk
    return text


#: the sandbox builds its projects under a real temp directory, and that path
#: is on screen in every frame. These images are published, so the machine's
#: own paths are rewritten to the same fictional workspace the GUI shots use.
DEMO_ROOT = '/demo'


def demoise(text, tmp):
    """Replace the sandbox's real temp path with the demo root, in both slash
    styles — the frame shows whichever the platform produced."""
    for base in (str(tmp), os.path.expanduser('~')):
        for form in (base, base.replace(os.sep, '/')):
            if form:
                text = re.sub(re.escape(form), DEMO_ROOT, text, flags=re.IGNORECASE)
    # the tail of a rewritten path keeps the platform's separators, which reads
    # as a mangled path rather than a demo one
    return re.sub(re.escape(DEMO_ROOT) + r'[^\s\x1b]*',
                  lambda m: m.group(0).replace('\\', '/'), text)


SHOTS = []


def shot(name, cols=100):
    """Register a screen: the decorated function drives it and returns nothing;
    whatever it printed is captured."""
    def deco(fn):
        SHOTS.append((name, cols, fn))
        return fn
    return deco


def record_tour(which='short', hold=2.6, out=''):
    """The terminal tour as an animated WebP — the TUI half of the video guide.

    One frame per step, held. There is nothing to interpolate: a terminal frame
    is a grid of characters that changes all at once, so a higher rate would be
    the same picture repeated. The GUI recorder freezes its background for
    exactly the same saving; here it comes free.

    It drives the REAL screen (`ui.tour_screen`) through the same fake keyboard
    the test suite uses, so what is recorded is the interface rather than a
    mock-up of it — the argument `shot_tui` is built on.
    """
    import tempfile
    from pathlib import Path
    from _pytest.monkeypatch import MonkeyPatch
    from PIL import Image

    import harness as H
    from claude_sessions import tour as _tour

    steps = _tour.steps(which)
    out = out or os.path.join(OUT, 'tour-tui-%s.webp' % which)
    frames = []
    for i in range(len(steps)):
        mp = MonkeyPatch()
        tmp = Path(tempfile.mkdtemp(prefix='archeus-tour-'))
        try:
            H.Sandbox(mp, tmp)
            mp.setattr('shutil.get_terminal_size',
                       lambda *a, **k: os.terminal_size((100, 40)))
            # i RIGHT presses land on step i, then ESC leaves. Driving the real
            # screen rather than formatting the step here is the point: a
            # recorder that laid out its own frame would record a layout nobody
            # ships.
            # One run per step, opened AT that step, rather than one run
            # pressing → i times: `render` clears the screen once and diff-writes
            # after that, so a multi-frame run captures every frame stacked on
            # top of each other and `last_frame` has nothing to split on.
            #
            # NOT through `_catch`: a screen that raises must stop the recording
            # rather than be captured mid-frame. It swallowed a real
            # `ValueError` here and the tool cheerfully announced seven frames
            # of step one — the same shape as the smoke tool that ran no checks
            # and printed no failures.
            cap = H.run_flow(mp, list(H.ESC),
                             lambda _i=i: _ui_tour(which, _i))[1]
            text = demoise(cap.text, tmp)
            rows = parse(last_frame(text), width=100)
            rows = [r for r in rows if any(c.ch != ' ' for c in r)] or rows
            frames.append(render_image(rows, cols=100))
        finally:
            mp.undo()
            shutil.rmtree(tmp, ignore_errors=True)
    if not frames:
        print('no frames')
        return 1
    # A floor on what it recorded, for the reason `smoke_gui.check()` has one:
    # the only output of this tool is a file that looks fine. Seven identical
    # frames IS the failure it hit — the encoder collapses them and the result
    # is a still image announced as an animation.
    distinct = len({f.tobytes() for f in frames})
    if distinct < len(frames):
        print('only %d distinct frames out of %d — the screen did not advance'
              % (distinct, len(frames)))
        return 1
    # every frame the same size, or the encoder refuses the sequence: a step
    # with a shorter body is a shorter frame
    w = max(f.width for f in frames)
    h = max(f.height for f in frames)
    frames = [f if f.size == (w, h) else _pad_to(f, w, h) for f in frames]
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    frames[0].save(out, 'WEBP', save_all=True, append_images=frames[1:],
                   duration=int(hold * 1000), loop=0, quality=72, method=6)
    print('wrote %s  (%d KB, %d frames)'
          % (out, os.path.getsize(out) // 1024, len(frames)))
    import shutil as _sh
    www = os.path.join(ROOT, 'www', 'public', 'img')
    os.makedirs(www, exist_ok=True)
    _sh.copy2(out, os.path.join(www, os.path.basename(out)))
    print('       -> %s' % os.path.join(www, os.path.basename(out)))
    return 0


def _pad_to(img, w, h):
    from PIL import Image
    out = Image.new('RGB', (w, h), BG)
    out.paste(img, (0, 0))
    return out


def _ui_tour(which, start=0):
    from claude_sessions import ui
    return ui.tour_screen(which, start)


def main():
    import pytest  # noqa: F401  (harness imports it indirectly)
    from _pytest.monkeypatch import MonkeyPatch
    import tempfile
    from pathlib import Path

    import harness as H

    if '--tour' in sys.argv:
        which = 'short'
        if '--which' in sys.argv:
            which = sys.argv[sys.argv.index('--which') + 1]
        import harness  # noqa: F401  (sys.path already has tests/)
        return record_tour(which)

    total = 0
    for name, cols, drive in SHOTS:
        mp = MonkeyPatch()
        tmp = Path(tempfile.mkdtemp(prefix='archeus-shot-'))
        try:
            sb = H.Sandbox(mp, tmp)
            mp.setattr('shutil.get_terminal_size',
                       lambda *a, _c=cols, **k: os.terminal_size((_c, 40)))
            # The startup warnings read THIS MACHINE, not the fixture, and they
            # print above the first frame: the capture came out with the
            # co-installation warning — the old distribution sharing files with
            # this one — across the top of a published screenshot, which is a
            # fact about the laptop that shot it. Silenced here rather than in
            # `main`, because on a real install every one of them is exactly
            # what the user needs to see.
            for _w in ('coinstalled_warning', 'stale_env_warning',
                       'stale_plugin_warning'):
                mp.setattr('claude_sessions.migrate.' + _w,
                           lambda *a, **k: '', raising=True)
            text = demoise(drive(H, mp, sb), tmp)
            rows = parse(last_frame(text), width=cols)
            rows = [r for r in rows if any(c.ch != ' ' for c in r)] or rows
            path = os.path.join(OUT, 'tui-%s.png' % name)
            w, h = paint(rows, path, cols=cols)
            print('  %-14s %3d rows  %dx%d  %s' % (name, len(rows), w, h, path))
            total += 1
        finally:
            mp.undo()
            shutil.rmtree(tmp, ignore_errors=True)
    print('wrote %d frames to %s' % (total, OUT))
    return 0


@shot('main')
def _main_screen(H, mp, sb):
    """The project picker — the first thing anyone sees."""
    for n in ('acme-api', 'acme-web', 'checkout-service', 'design-system'):
        sb.add_project(n, n_sessions=3)
    from claude_sessions import main as main_mod
    cap = H.run_flow(mp, list(H.ESC), lambda: _catch(main_mod.run))[1]
    return cap.text


@shot('sessions')
def _sessions_screen(H, mp, sb):
    """One project's sessions, with the action hints that make the TUI fast."""
    actual, enc, folder, _sids = sb.add_project('acme-api', n_sessions=6)
    from claude_sessions.sessions import scan_sessions
    from claude_sessions.session_menu import sessions_menu
    rows = scan_sessions(folder)
    cap = H.run_flow(mp, list(H.ESC),
                     lambda: _catch(sessions_menu, rows, folder, 'acme-api',
                                    actual))[1]
    return cap.text


def _catch(fn, *a):
    # a screen quits by SystemExit on ESC; any other exception must reach the
    # caller, or a broken screen is published as a good PNG
    try:
        return fn(*a)
    except SystemExit:
        return None


if __name__ == '__main__':
    sys.exit(main())
