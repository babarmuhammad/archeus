"""T-3214: `tokens_problems` must check every number `render_css` formats or divides.

Source context, read-only: `tools/gen_ui.py:67-113` (`render_css`), which formats
with `%d`/arithmetic far beyond `space` and `radius` — `motion` at :75
(`'  --dur-%s: %dms;'`), `layout` at :80-81 (`'%dch'`/`'%dpx'`), `targets` at :83
(`'%dpx'`), `breakpoints['tablet']` at :111 (`t['breakpoints']['tablet'] - 1`, then
`%d`), and each `(size, line)` pair of `type['desktop']` (:86) and `type['phone']`
(:111-113), which are divided by 16 and formatted with `%.4f`. The changed slice is
`tokens_problems` at `tools/gen_ui.py:430-439`, called from `outputs()` (:444) before
any renderer runs; anything it misses becomes a `TypeError` traceback out of a
generator tool instead of a report.

Every probe builds a complete synthetic table in `_tokens()` (never
`gen_ui.TOKENS`, never `gen_ui.load`, `outputs()` or a renderer — this file tests the
validator only) and varies exactly one entry. Branch each probe catches:

1) `motion` holds a string        -> the `isinstance(v, int)` arm of the named loop (:439)
2) `layout`/`targets` hold junk   -> the same arm, two more families of that dict
3) `breakpoints['tablet']` string -> the same arm; :111's `- 1` would raise first
4) a `type` pair is not numeric   -> the new `type.<where>.<key>` branch (the fix)
5) a bool anywhere                -> the `isinstance(v, bool)` arm (`True` is an int)
6) float policy                   -> `%d` families reject floats, `%.4f` pairs allow them
7) a well-formed table            -> the guard stays silent (no invented problems)
"""

from tools import gen_ui


def _tokens():
    """A complete, well-formed token table: every key tokens_problems reads, and
    nothing read off disk. Valid whole numbers only; each probe varies one entry."""
    return {
        'space': [0, 4, 8, 16, 24, 32],
        'radius': {'sm': 4, 'md': 8, 'lg': 12},
        'motion': {'fast': 120, 'slow': 280},
        'easing': 'cubic-bezier(0.2, 0, 0, 1)',
        'layout': {'rail_w': 40, 'measure_ch': 68, 'gutter': 16},
        'targets': {'row': 44, 'icon': 32},
        'breakpoints': {'tablet': 900},
        'type': {
            'family': 'Inter, sans-serif',
            'mono': 'JetBrains Mono, monospace',
            'desktop': {'body': (16, 24), 'h1': (28, 34)},
            'phone': {'body': (15, 22), 'h1': (22, 28)},
        },
    }


def _named(problems, *needles):
    """True when one report line holds every needle (family, key, repr of value)."""
    return [p for p in problems if all(n in p for n in needles)]


def test_a_string_duration_is_reported_not_raised():
    t = _tokens()
    t['motion']['fast'] = '120'                      # render_css:75 does '%dms' % v
    problems = gen_ui.tokens_problems(t)
    assert _named(problems, 'motion', "'120'"), problems


def test_a_string_layout_and_target_value_are_reported():
    t = _tokens()
    t['layout']['rail_w'] = '40'                     # render_css:80-81 does '%dpx' % v
    t['targets']['row'] = None                       # render_css:83 does '%dpx' % v
    problems = gen_ui.tokens_problems(t)
    assert _named(problems, 'layout', "'40'"), problems
    assert _named(problems, 'targets', 'None'), problems


def test_a_string_breakpoint_is_reported():
    t = _tokens()
    t['breakpoints']['tablet'] = '900'               # render_css:111 does `tablet - 1`
    problems = gen_ui.tokens_problems(t)
    assert _named(problems, 'breakpoints', "'900'"), problems


def test_a_bad_type_pair_is_reported():
    t = _tokens()
    t['type']['desktop']['body'] = (16, '24')        # render_css:86 divides line by 16
    t['type']['phone']['body'] = ('x', 20)           # render_css:112-113 divides size
    problems = gen_ui.tokens_problems(t)
    assert _named(problems, 'type', 'desktop', 'body', "'24'"), problems
    assert _named(problems, 'type', 'phone', 'body', "'x'"), problems


def test_a_boolean_is_never_a_whole_number():
    t = _tokens()
    t['motion']['slow'] = True                       # '%dms' % True renders '1ms'
    t['space'][0] = True                             # '--space-0: 1px'
    problems = gen_ui.tokens_problems(t)
    assert _named(problems, 'motion', 'True'), problems
    assert _named(problems, 'space', 'True'), problems


def test_a_finite_float_in_a_type_pair_is_allowed():
    t = _tokens()
    t['type']['desktop']['body'] = (16.0, 24.0)      # '%.4f' % (16.0 / 16) is fine
    t['motion']['slow'] = 0.5                        # '%dms' % 0.5 silently truncates
    problems = gen_ui.tokens_problems(t)
    assert not _named(problems, 'type'), problems
    assert _named(problems, 'motion', '0.5'), problems


def test_the_valid_synthetic_table_reports_nothing():
    assert gen_ui.tokens_problems(_tokens()) == []
