"""fyq1561 (Qwen T-2760 rows 3, 4, 5): the row separators under high contrast,
the --divider fallback for engines without color-mix(), and the high-contrast
width lists. Each gate reads the shipped app.css text, as the other design gates do."""

import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
CSS = os.path.join(ROOT, 'clients', 'app', 'src', 'styles', 'app.css')
HIGH_CONTRAST = ("html[data-contrast='high']", "html:not([data-contrast='standard'])")


def _css():
    return re.sub(r'/\*.*?\*/', '', open(CSS, encoding='utf-8').read(), flags=re.S)


def _rules(css):
    """(selector list, body) of every rule; @-rule headers dropped."""
    flat = re.sub(r'@[^{]+\{', '', css)
    return [(s, b) for s, b in re.findall(r'([^{}]+)\{([^{}]*)\}', flat)]


def _norm(sel):
    """A selector with its :where(html...) prefix removed (it adds no specificity)."""
    return re.sub(r'^\s*:where\(html.*\)\s*', '', sel).strip()


def _selectors(selector_list):
    return {_norm(x) for x in selector_list.split(',') if x.strip()}


def test_each_high_contrast_block_strengthens_the_divider():
    """Q172 rule 2 / tokens.json high_contrast: the divider (the kept row and
    timeline separator) takes the strong line colour in both high-contrast
    selectors. The selectors must be plain html[...] (specificity above :root), not :where()."""
    rules = _rules(_css())
    for block in HIGH_CONTRAST:
        sets = [s for s, b in rules if s.strip() == block
                and re.search(r'--divider:\s*var\(--line-strong\)', b)]
        assert sets, block


def test_every_selector_in_a_high_contrast_width_list_draws_a_border():
    """A border-width with no border-style never paints, so a width-list entry must
    draw its own border somewhere in the sheet (or it is dead and goes)."""
    rules = _rules(_css())
    targets = set()
    for s, b in rules:
        if 'border-width: var(--hairline' in b:
            targets |= _selectors(s)
    styled = {t for t in targets
              if any(t in _selectors(s) and re.search(r'(^|[\s;])border(-(top|right|bottom|left))?\s*:|border-style', b)
                     for s, b in rules)}
    assert targets - styled == set(), sorted(targets - styled)


def test_row_separators_stay_one_px_under_high_contrast():
    """Q298 (owner answer A, 2026-12-12): high-contrast row separators change colour
    only. .rows and .row-item::after keep their 1 px border and take --divider;
    the controls and cards keep the --hairline width."""
    rules = _rules(_css())
    widened = set()
    for s, b in rules:
        if 'border-width: var(--hairline' in b:
            widened |= _selectors(s)
    assert '.rows' not in widened, sorted(widened)
    assert '.row-item::after' not in widened, sorted(widened)
    assert '.btn' in widened and '.card' in widened and 'input' in widened, sorted(widened)


def test_divider_falls_back_to_the_line_colour_without_color_mix():
    """Custom property values are not checked at parse time, so a plain
    --divider: var(--line) before the color-mix() line is overwritten by it in every
    engine. The colour-mix value goes under @supports; the line colour is the default."""
    css = _css()
    assert re.search(r':root\s*\{[^}]*--divider:\s*var\(--line\)', css)
    assert re.search(r'@supports\s*\(color:\s*color-mix\(', css)
    assert re.search(r'@supports[^{]*\{\s*:root\s*\{\s*--divider:\s*color-mix\(', css)
