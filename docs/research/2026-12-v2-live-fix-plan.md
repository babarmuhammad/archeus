# V2 Live prototype: fix plan for the phone-width defects

Date: 2026-12-07. Card fyq1005, phase A0, kind docs. Subject: the six local defects that the phone-width check (`docs/research/2026-12-v2-live-phone-width-check.md`, card fyq977, commit f7fe68bd) measured on `clients/v2-live` at branch `v2/live-int`, commit `0254b14e`. This plan changes no prototype or product code. Every `file:line` below is in `clients/v2-live` at `0254b14e` (read with `git show`, not checked out).

Method: the report's defect list and measured numbers, then the CSS and markup that produce each one. Line numbers are from the reading of the source, not from a browser run. Where a cause is inferred and not yet measured, the item says so.

## Summary

| # | Defect (fyq977 rank) | Selector | Cause (file:line at 0254b14e) | Smallest fix | Design choice |
|---|---|---|---|---|---|
| 1 | Replay event text past the 1600 px edge (rank 1, medium) | `div.vlist` > `div.row-line` > `span.sp-text` | `.rp-fold .vlist` sets `columns: 22rem` (replay.css:158) inside a `.vlist` with a fixed `max-height: 22rem` and `overflow-y: auto` (chat.css:325) | `.rp-fold .vlist { max-height: none; }` so the columns balance in the page, not as overflow columns | none |
| 2 | Chip and sub-nav strips past the 390 px edge (rank 2, low to medium) | `.ax-facet` (usage, accounts, extensions), `.rp-filterbar .rp-filters` (replay), `.ax-subnav` (security) | `nowrap` + `overflow: auto hidden` strips (areas.css:442, areas.css:444, replay.css:204) | edge fade (`mask-image`) and end padding on the strip | fade (recommended) or wrap |
| 3 | `button.sim-badge` 22 px high (rank 3, medium) | `.sim-badge`, `button.sim-badge` in the top bar | `min-height: 22px` (shell.css:15) | `min-block-size: 24px` | none |
| 4 | `span.x-last` 58 px in a 24 px box at 320 px (rank 4, low to medium) | `.ax-xrow .x-last` on extensions | the row keeps a 7rem control column even when empty (areas.css:118-119), leaving the `last` cell about 24 px wide at 320 px | collapse the control column when `.x-ctl` is empty, under the 560 px container query | none |
| 5 | Labels 4 px past the content box (rank 5, cosmetic) | `button.btn`, `a.btn.cb-need`, `button.tui-btn` | `white-space: nowrap` (components.css:12); no cause found in the CSS | no change now; re-measure after the other fixes and after `document.fonts.ready` | none |
| 6 | Controls under 44 px (rank 6, touch target) | `.btn`, `.chip`, `.tb-btn`, `.tui-btn`, `.tb-search` (36 px boxes); `button.tb-home` 40 px wide | `--bh: 36px` (components.css:5) with the 44 px hit area in `::after` (components.css:6); `.tb-home` `width: 40px` (phone.css:38) | `.tb-home` width to 44 px; the 36 px boxes need the design call below | touch only (recommended) |

Items 1, 2, 3 and 6 (tb-home) are one-line or two-line CSS changes. Item 6 for the 36 px boxes and item 2 (fade or wrap) need the owner's design call.

## 1. Replay event text past the 1600 px viewport

**Measured (fyq977):** `div.vlist` (overflow-x auto) holds `span.sp-text` rows whose right edge reaches 2032 px at 1600 px wide, for example "halted_at_boundary 174; resume 176 ...". The page itself does not overflow (1600/1600); the text is only reachable by scrolling inside the list.

**Cause (from the source, to confirm):**
- The vocabulary list is `h('div', { class: 'vlist' }, ...)` at replay.js:265. Each row is `div.row-line > span.a > span.sp-text` with the text sliced to 160 characters.
- `.vlist` has `max-height: 22rem; overflow-y: auto` (chat.css:325). `.vlist` is used only by replay.js:265.
- `.rp-fold .vlist { columns: 22rem; column-gap: 48px; }` (replay.css:158) turns the list into a multicolumn box. With a fixed height, multicol creates the extra columns past the inline end of the box. `overflow-y: auto` makes the box scroll sideways too, so the second and later columns sit to the right of the 1600 px viewport. That matches the measured 2032 px right edge.
- The brief's suggested fix (`overflow-wrap: anywhere`) is not the root cause: `.row-line .a` already has `overflow-wrap: anywhere` (app.css:122), and the text already wraps inside its column.
- The phone already does what the fix proposes: `.rp-fold .vlist { columns: 1 }` under the 599 px container query (replay.css:238), and the comment at replay.css:179-180 says "the list is the page's scroll, so there is no scroller inside the page".

**Fix:** `.rp-fold .vlist { max-height: none; }` in replay.css next to line 158. Scoped to the fold, so the base `.vlist` rule (chat.css:325) is not changed. With no fixed height, the columns balance across the page width and nothing goes past the viewport.

**Shares:** only this rule. No other selector uses `.rp-fold .vlist`.

**Proof for a later card:** at 1600 and 390 px, light and dark, measure `div.vlist` `scrollWidth <= clientWidth` and `getBoundingClientRect().right <= innerWidth` for every `span.sp-text` under `.rp-fold .vlist`. Expect the same rows, now in the page scroll. Reduced motion: no change expected; check 0 running animations.

## 2. Chip and sub-nav strips past the 390 px edge

**Measured (fyq977):** `a.chip` "pi0 Not installed" right edge 424 px (usage, accounts, extensions); `button.chip` "MAY-HAVE-TAKEN-EFFECT 1" right edge 586 px (replay); `a.set-nav-item` "Emergency" right edge 501 px (security). No page overflow; the strips are scroll containers with no visible cue.

**Cause:** these strips are scroll containers on purpose. At phone width each is `nowrap` with `overflow: auto hidden` and a hidden scrollbar:
- `.ax-facet` (areas.css:442-443), used by usage, accounts and extensions through `facet()` in areas.js:86.
- `.rp-filterbar .rp-filters` and `.rp-filters .chip` (replay.css:204-206), used by replay.js:97.
- `.ax-subnav` and `.ext-bar .tabs` (areas.css:444-445), used by security through `subnav()` in areas.js:63.

Nothing marks the strip as scrollable, and the last item is cut at the edge.

**Fix (recommended):** one edge fade on the scroll strip, for example `mask-image: linear-gradient(to right, #000 calc(100% - 32px), transparent)` and `padding-inline-end: 32px` on the strip, under the same phone query that makes it a strip. The fade cues that more items exist, and the padding lets the last item clear the fade when scrolled to the end. A scroll-driven fade (`animation-timeline: scroll(inline)`) is an option, but it is an animation: keep it out, because reduced motion must stay at 0 running animations.

**Shares:** the same pattern is in `.tabs` (app.css:77), `.set-nav` (app.css:158, settings), `.cb-tabs` (chat.css:155), `.wp-chips` and `.wg-chips` (work.css:196, 236). The fix should be one shared class on these strips, or the same declarations on each selector. Only the phone-width strips are changed; the 1600 px layout is not affected.

**Design choice:** fade (recommended, keeps one row and the current look) or wrap (`flex-wrap: wrap` at 390 px, which makes the sub-nav two rows and changes the tab look). Recommendation: fade.

**Proof for a later card:** at 390 px, the strip stays `scrollWidth > clientWidth` by design; check the computed `mask-image` is set on the strip, and that `scrollLeft = scrollWidth - clientWidth` reaches the last item's right edge within the viewport. At 1600 px, check no mask is applied. Reduced motion: 0 running animations.

## 3. `button.sim-badge` 22 px high

**Measured (fyq977):** "SIMULATED" 98x22 at 390 px and 44x22 at 320 px. WCAG 2.2 AA 2.5.8 asks for 24 px.

**Cause:** `.sim-badge { min-height: 22px; }` (shell.css:15). The top-bar version (phone.css:42, 57) does not set a height, so it inherits the 22 px. At 320 px the top bar also fixes the width to 44 px (phone.css:57), so the badge is 44x22.

**Fix:** `min-block-size: 24px` on `.sim-badge` (shell.css:15). This is one line and covers the top-bar and the app-level badges. The phone button already has a 44 px hit area through `::after` with `inset: -11px 0` (phone.css:45); the 24 px box is still needed because 2.5.8 measures the element box, not the pseudo-element. The top-bar badge is 44 px wide at 320 px (phone.css:57) and keeps that width.

**Shares:** `.sim-badge` is used by app.js:365 (the top-level note), phone.js:38 (the Tools button) and phone.js:39 (the note). All three get the same 24 px.

**Proof for a later card:** at 320, 390 and 1600 px, light and dark, `getBoundingClientRect().height >= 24` for every `.sim-badge` (both `span` and `button`); the "SIMULATED" text is not clipped (`scrollWidth <= clientWidth`). The 320 px case must still show the glyph only (phone.css:56 hides `.sim-label`).

## 4. `span.x-last` 58 px in a 24 px box at 320 px (extensions)

**Measured (fyq977):** "Next run Not scheduled" is 58 px wide in a 24 px box, wrapping with overflow visible. Not confirmed by eye (the shot was not viewed).

**Cause (inferred from the grid, to confirm):**
- Each row is `.ax-xrow` with `grid-template-columns: minmax(0, 1fr) 7rem` (areas.css:118-119 and 121). The second column holds `span.x-ctl` (areas.js:370). On extensions the control is empty but the 7rem column stays.
- Under the 560 px container query (areas.css:139) the inner row becomes `auto minmax(0, 1fr)` with areas `'name name' 'stat last'` (areas.css:141). At 320 px the outer 7rem column plus the 16 px gap leave about 160 px for the row; the `stat` mark takes its `auto` width, and the `last` cell is left about 24 px.
- The rule at areas.css:145 (`.ax-xrow[data-nost] .x-last { grid-column: 1 / -1 }`) already moves the last line to a full row, but only for rows without a stat. Extensions rows with a stat keep the narrow cell.

**Fix:** under the same 560 px container query, drop the empty control column: `.ax-xrow:not(:has(.x-ctl > *)) { grid-template-columns: minmax(0, 1fr); }`. Alternative: `.ax-xrow .x-last { grid-column: 1 / -1 }` in the same query, which costs a row. Recommendation: the `:has` form, because it keeps the one-line row when there is a control.

**Shares:** `.ax-xrow` is used by accounts, usage and extensions (areas.js:360-369), so the fix applies to all three; check each on 320 px.

**Proof for a later card:** at 320 px, extensions: `span.x-last` `getBoundingClientRect().width` at least the text's `scrollWidth`; no text element with `scrollWidth > clientWidth`. Repeat on accounts and usage (same row) to make sure nothing else moves. 1600 px: the three-column row must not change.

## 5. Labels 4 px past the content box (cosmetic)

**Measured (fyq977):** `button.btn` "Check again", "Mark as seen", "Readings", "Approve", "Tell", "Stop"; `a.btn.cb-need` "Needs you · 1"; `button.tui-btn` "Colours", "ASCII". Text not cut; overflow visible by 4 px.

**Cause:** not found in the CSS. The rule is `:where(.btn, .tui-btn) { white-space: nowrap; padding: 0 14px; min-width: 0 }` (components.css:12). The 4 px may come from font metrics (the prototype loads one serif face, fonts/LibreCaslonText-VF) or from an inline element's letter-spacing. It is not a layout bug: nothing is clipped.

**Fix:** none now. Re-measure after the other fixes and after `document.fonts.ready`. If it remains and the design wants it gone, the option is to allow wrapping under the 360 px container only. Do not change the 14 px padding (it is shared by every button).

**Proof for a later card:** `scrollWidth - clientWidth` on these buttons at 320 and 390 px, after `document.fonts.ready`. Accept 4 px as known until it is explained.

## 6. Controls under 44 px

**Measured (fyq977):** chips, buttons and tabs mostly 36 px high (`button.btn`, `a.chip`, `button.chip`, `button.tui-btn` 73x36 at 390 px); arrow buttons 36x36 in accounts; `button.tb-home` (Overview) 40x44 at 390 and 320 px. Under WCAG 2.2 AA (24 px) only the sim badge fails (item 3); under the brief's 44 px rule this is systemic.

**Cause:**
- `:where(.btn, .chip:not(.static), .tb-btn, .tui-btn, .tb-search) { --bh: 36px; --hit: 44px }` (components.css:5) sets a 36 px box. The 44 px hit area is an `::after` with `inset: calc((var(--bh) - var(--hit)) / 2)` (components.css:6), so the hit area is 44 px but the box is 36 px. fyq977 measured the box, so these counts are box counts.
- `.btn.s` (32 px) and `.btn.l` (44 px) set `--bh` on their own (components.css:7-8). Their specificity (0,2,0) beats `:where`, so a `:where` override reaches the default size only.
- `button.tb-home` is `width: 40px; height: 44px` (phone.css:38) with `::after { inset: -2px }` (phone.css:40).

**Fix:**
- `.tb-home`: `width: 44px` in phone.css:38. One value, no other selector uses `.tb-home` for width.
- The 36 px boxes: see the design choice.

**Design choice:**
- (a) Keep 36 px boxes; the 44 px hit area is already there. Cost: none. Rule: the box is not the target; a 44 px box is still the WCAG 2.5.5 AAA target.
- (b) 44 px boxes on touch only: `@media (pointer: coarse) { :where(.btn, .chip:not(.static), .tb-btn, .tui-btn, .tb-search) { --bh: 44px; } }` after components.css:5. Desktop keeps 36 px.
- (c) 44 px everywhere. Changes the desktop density of every row and sheet; not recommended without a design pass.

Recommendation: (b), with `.btn.s` left at 32 px on touch as the owner's call (it is a deliberate small variant; say so in the rule if kept). The change touches every button and chip, so it has the widest blast radius of the six; it needs the widest proof.

**Shares:** the same `:where` rule covers `.btn`, `.chip`, `.tb-btn`, `.tui-btn` and `.tb-search` in every screen and in the top bar (shell.css:55 sets `--target` for the phone; `--bh` is separate).

**Proof for a later card:** at 390 and 320 px, light and dark, with a touch context (Playwright `hasTouch: true, isMobile: true`, which makes `(pointer: coarse)` match) and a desktop context (no touch, `(pointer: fine)`):
- touch: every visible `button, a, [role=button]` box at least 44x44, except `.btn.s` if the owner keeps it;
- desktop: box heights unchanged at 36 px (regression check);
- `button.tb-home` width 44 px at both widths;
- no page overflow (`documentElement.scrollWidth <= innerWidth`) and no new text overflow after the 44 px change, at 320 and 390 px. Reduced motion: 0 running animations.

## Proof summary for all six

Same measure as fyq977 (`clients/v2-live`, `index.html?theme=<light|dark>&device=auto#/<route>`, headless Chromium, simulation paused):
- page overflow: `documentElement.scrollWidth` against `innerWidth` at 320, 390 and 1600 px;
- text overflow: `scrollWidth > clientWidth` on visible text elements, overflow not `auto`/`scroll` (strips are excluded from the check and checked through item 2's own rule);
- control sizes: `getBoundingClientRect()` width and height of visible controls, with and without a touch context;
- reduced motion: `document.getAnimations().length` 0 at t0 and t+1 s, with `prefers-reduced-motion: reduce` and `motion=reduced`;
- console: no errors.

The fyq977 table (`docs/research/2026-12-v2-live-phone-width-check.md`, Results) is the baseline: rows for now, work, chat, security, health, usage, accounts, extensions, settings, terminal and replay/m-date. A later card must reproduce those counts before and after each item, and report the rows that changed.

## Not checked

- The fyq977 screenshots were not viewed by eye. Items 4 and 5 rest on measurement only.
- The root causes of items 1 and 4 are read from the CSS, not measured in a browser. Each proof above starts by confirming the cause (for item 1, the `columns` box width and the number of column boxes; for item 4, the grid column widths at 320 px).
- Item 5 has no cause found.
- Sheets, overlays, device frames other than `auto`, `lang=it` (longer strings), `dark-hc` and `light-hc`: not in fyq977 and not in this plan.
- The `:has()` selector in item 4 needs a browser that supports it; the prototype already uses `:has()` (work.css:141), so this is not a new requirement.

## Estimate

Writing this plan: low 1 h, likely 1.5 h, high 2 h. Implementing items 1, 3 and 6 (tb-home) and the fade in item 2: low 2 h, likely 3 h, high 5 h. The touch-target decision in item 6 and the proof runs at three widths and two schemes add time to the implementation card, not to this one.
