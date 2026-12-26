r"""T-3469 — the account label from the credentials file reaches the terminal
with no sanitiser at all on the no-data note path, and only escape-*preserving*
`render.trunc` on the table path (finding F5 of .collab/QWEN-REVIEW-T-9572-qwen.md).

Source under test: claude_sessions/usage.py:373-471 — `_extract_windows` and
`_account_grid`. Two render sites leak the foreign label:

  * usage.py:435 — the no-data note interpolates the credentials-supplied
    label raw:  `notes.append(f"  {_c.C_DIM}{email or name}: " ...)`.
  * usage.py:469 — the table row label goes through `render.trunc(label, name_w)`,
    which render.py:94-100 documents "ANSI-safe: escape codes are preserved and
    never split" — an alignment tool, not a sanitiser.

The same function sanitises its other outside-text fields twice: the limit-window
labels go through `render.clean` at usage.py:401 (`render.clean(_limit_label(item))`)
and usage.py:411 (`render.clean(_window_label(key))`). That asymmetry is the bug:
`render.clean` (render.py:53-61) strips escape sequences, C0/C1 controls, DEL and
the bidi overrides, and turns a line break into a space — the house rule for a
field that comes from outside. The label's origin is unvalidated: `_account_email`
(usage.py:81-92) returns `oauth[k]` for `email_address`/`emailAddress`/`email`
straight out of the account's stored credentials JSON with no type or character
check, cached at usage.py:188-191, and reaches the row label through the tuple
built for `_account_grid` (production caller at usage.py:505 passes the value in
the `email` slot exactly as these probes do). The `status` free-text at :436 is
the same story through `STATUS_TEXT.get(status, status)`.

The rig passes the label in directly as the `email` slot of the `(name, email,
adata, status)` tuple — no credentials file, account home or `~/.claude` is ever
opened, no env var read, no file I/O, no network, no thread: `_account_grid` is a
pure formatter given `accts`. Payloads are built by concatenation (`ESC`, `BEL`)
so this file never holds a literal escape byte sequence. Colour from the house
palette (`C_DIM`, `C_TITLE`, ...) is pure SGR (`\x1b[...m`), so `_strip_colors`
removes exactly the colours the renderer itself adds and nothing an account-supplied
label smuggled can survive it; where colour must not interfere elsewhere, the text
is read through `render.strip_ansi`.

Probes 1-3 failed before the fix: the note path interpolated raw, and `trunc`
preserves escapes by design. Probes 4-6 are GREEN keepers that
pin what the fix must not break: ordinary rows, the sibling `render.clean` at :401,
and the `or '?'` fallback at :444.
"""

import re

import pytest

from claude_sessions import render
from claude_sessions import usage as u

# Built by concatenation so the file never contains a literal escape byte.
ESC = '\x1b'
BEL = '\x07'

# The house palette (config.C_DIM/C_TITLE/C_WARN/C_OK/C_ERR/C_RESET and the
# meter colours built from them) is pure SGR. Stripping only SGR removes every
# escape byte the renderer itself legitimately adds — so any ESC left afterwards
# came from outside, i.e. from a label or status the card says must be cleaned.
_SGR_ONLY = re.compile(r'\x1b\[[0-9;:]*m')


def _strip_colors(s):
    """The grid as the terminal sees it, minus only the renderer's own SGR colours."""
    return _SGR_ONLY.sub('', s)


def win(kind, pct, reset=None):
    """One-account `limits` payload; `kind` may also be a full limits item dict."""
    item = dict(kind) if isinstance(kind, dict) else {'kind': kind}
    item.update({'percent': pct, 'resets_at': reset})
    return {'limits': [item]}


def test_the_no_data_note_does_not_put_a_control_character_on_the_terminal():
    # The :435 note path: no data, so `_account_grid` only renders the note.
    out = u._account_grid([
        ('old', 'a@' + ESC + ']0;pwned' + BEL + '.example.test', None, 'expired'),
    ])
    inert = _strip_colors(out)          # only the renderer's own SGR colours leave
    assert ESC not in inert             # the OSC title sequence must not survive
    assert BEL not in inert             # the OSC terminator must not survive
    assert '\r' not in inert
    # render.clean turns a break into a space: the note stays ONE line (review
    # decision (b) — a multi-line label becomes one row, never a forged extra one).
    assert out.strip('\n').count('\n') == 0
    # Cleaning must not eat the account's identity: both halves still readable.
    assert 'a@' in inert
    assert '.example.test' in inert


def test_the_status_free_text_of_the_same_note_is_cleaned_too():
    # An unknown status falls through `STATUS_TEXT.get(status, status)` at :436.
    out = u._account_grid([
        ('acct', '', None, 'failed' + ESC + '[2J'),
    ])
    inert = _strip_colors(out)
    assert ESC not in inert             # the CSI erase-screen must not be emitted
    assert 'failed' in inert            # the operator still sees the reason


def test_the_table_row_label_is_cleaned_not_just_truncated():
    # A window, so the :469 table path is the one taken. `render.trunc` preserves
    # escape codes by design (render.py:95-96), so the raw string — what the
    # terminal actually receives — still carries the injected CSI cursor-move.
    raw = u._account_grid([
        ('', 'a@' + ESC + '[1;1Hpwned.example.test', win('session', 40.0), 'ok'),
    ])
    assert ESC not in _strip_colors(raw)
    # strip_ansi hides the injection (it eats 'H' as the CSI final byte), which
    # is exactly why the assertion above is on the RAW return value: the terminal
    # does not run strip_ansi before painting.
    assert 'Hwned' not in render.strip_ansi(raw)


def test_an_ordinary_email_and_a_bar_still_render():
    # Keeper: mirrors tests/test_gaps3_claude_sessions_usage_b.py:311-319 — the
    # fix may not change what an ordinary payload renders.
    grid = render.strip_ansi(u._account_grid([
        ('acct-a', 'a@example.test', win('session', 5), 'ok'),
        ('acct-b', 'b@example.test', win('session', 60), 'ok'),
    ]))
    assert 'a@example.test' in grid and 'b@example.test' in grid
    assert '   5%' in grid and '  60%' in grid
    assert grid.count('\n') == 2                    # header + two rows, unchanged
    assert grid.count('session') == 1               # ONE column, unchanged
    assert grid.count('\u2595') == 2                # one meter per row, unchanged


def test_the_window_label_of_the_same_payload_is_still_cleaned():
    # Keeper: the sibling behaviour at :401 (`render.clean(_limit_label(item))`)
    # the fix has to reach — it already passes, so these probes are about the
    # account label only, not about how window labels are handled.
    grid = u._account_grid([
        ('x', 'x@example.test', win({'kind': 'session' + ESC + '[31m'}, 50.0), 'ok'),
    ])
    assert ESC not in _strip_colors(grid)           # clean at :401 ate the escape
    assert 'session' in render.strip_ansi(grid)     # and the label is still there


def test_an_empty_label_still_becomes_the_question_mark():
    # Keeper: the `or '?'` at :444 survives the fix.
    grid = render.strip_ansi(u._account_grid([
        ('', '', win('session', 10.0), 'ok'),
    ]))
    assert '?' in grid                              # placeholder row label intact
    assert '  10%' in grid                          # and its bar still renders
