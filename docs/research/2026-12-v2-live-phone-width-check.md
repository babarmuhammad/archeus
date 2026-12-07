# V2 Live prototype: phone width, reduced motion and console check

Date: 2026-12-07. Subject: branch `v2/live-int` at `0254b14e`, folder `clients/v2-live` (the static prototype). Card fyq977, phase Live, kind test. Measurement only: the prototype was not changed.

## Method

- Target: `clients/v2-live`. Its README says it runs on a fixture simulation with no Core, no network and no build step, and must be served over http. The brief named `clients/app`, but that is the V1 client (its `package.json` says so), so no `npm ci` or build was run for this check.
- Served with `py -m http.server 8931 --bind 127.0.0.1` from the folder, in the background. The server was stopped at the end.
- URL pattern: `index.html?theme=<light|dark>&device=auto#/<route>`. `device=auto` fills the window. The reduced-motion pass also sets `sim=paused`, so the simulation clock does not move.
- Headless Chromium (Playwright driving the installed Chrome channel), a fresh browser context per run, no persistent profile, no visible window. `check.mjs` was not used because it opens the persistent browser-tools profile.
- Screens: the 10 top-level routes (`now`, `work`, `chat`, `security`, `health`, `usage`, `accounts`, `extensions`, `settings`, `terminal`) plus `replay/m-date`, the mission replay route.
- Widths and schemes: 1600 and 390 px, light and dark, plus 320 x 700 with `prefers-reduced-motion: reduce`, light and dark.
- Measures per screen:
  - Page overflow: `documentElement.scrollWidth` against `innerWidth`.
  - Text overflow: visible elements with their own text where `scrollWidth > clientWidth` and overflow is not `auto` or `scroll`. Visually hidden (`.vh`, `.sr`) and 1-2 px elements are excluded.
  - Controls under 44 px: visible buttons, links, inputs, selects, summaries and ARIA button, tab, switch, checkbox, link or menuitem roles, where width or height is under 44 px.
  - Text past the viewport edge, and the scroll container that holds it.
  - Console errors and page errors.
  - Reduced motion: `document.getAnimations()` running count at t0 and at t+1 s, and whether the two screenshots are byte-identical.
- Light and dark counts matched on every row in the full pass, so the dark rows repeat the light counts.

## Results

Column key: "Text overflow" counts elements whose text is wider than the element with overflow visible. Page overflow shows `scrollWidth/innerWidth`. Reduced motion is measured at 320 px only.

| Screen | Width | Scheme | Page overflow | Text overflow (elements) | Controls under 44 px | Console errors | Reduced motion holds |
|---|---|---|---|---|---|---|---|
| now | 1600 | light | no (1600/1600) | 7 | 8 | 0 | not tested at this width |
| now | 1600 | dark | no (1600/1600) | 7 | 8 | 0 | not tested at this width |
| now | 390 | light | no (390/390) | 3 | 5 | 0 | not tested at this width |
| now | 390 | dark | no (390/390) | 3 | 5 | 0 | not tested at this width |
| now | 320 reduced motion | light | no (320/320) | 3 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| now | 320 reduced motion | dark | no (320/320) | 3 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| work | 1600 | light | no (1600/1600) | 18 | 20 | 0 | not tested at this width |
| work | 1600 | dark | no (1600/1600) | 18 | 20 | 0 | not tested at this width |
| work | 390 | light | no (390/390) | 0 | 2 | 0 | not tested at this width |
| work | 390 | dark | no (390/390) | 0 | 2 | 0 | not tested at this width |
| work | 320 reduced motion | light | no (320/320) | 0 | 2 | 0 | yes (0 running animations, frames identical after 1 s) |
| work | 320 reduced motion | dark | no (320/320) | 0 | 2 | 0 | yes (0 running animations, frames identical after 1 s) |
| chat | 1600 | light | no (1600/1600) | 4 | 6 | 0 | not tested at this width |
| chat | 1600 | dark | no (1600/1600) | 4 | 6 | 0 | not tested at this width |
| chat | 390 | light | no (390/390) | 3 | 5 | 0 | not tested at this width |
| chat | 390 | dark | no (390/390) | 3 | 5 | 0 | not tested at this width |
| chat | 320 reduced motion | light | no (320/320) | 3 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| chat | 320 reduced motion | dark | no (320/320) | 3 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| security | 1600 | light | no (1600/1600) | 3 | 5 | 0 | not tested at this width |
| security | 1600 | dark | no (1600/1600) | 3 | 5 | 0 | not tested at this width |
| security | 390 | light | no (390/390) | 1 | 3 | 0 | not tested at this width |
| security | 390 | dark | no (390/390) | 1 | 3 | 0 | not tested at this width |
| security | 320 reduced motion | light | no (320/320) | 1 | 3 | 0 | yes (0 running animations, frames identical after 1 s) |
| security | 320 reduced motion | dark | no (320/320) | 1 | 3 | 0 | yes (0 running animations, frames identical after 1 s) |
| health | 1600 | light | no (1600/1600) | 16 | 18 | 0 | not tested at this width |
| health | 1600 | dark | no (1600/1600) | 16 | 18 | 0 | not tested at this width |
| health | 390 | light | no (390/390) | 13 | 16 | 0 | not tested at this width |
| health | 390 | dark | no (390/390) | 13 | 16 | 0 | not tested at this width |
| health | 320 reduced motion | light | no (320/320) | 13 | 16 | 0 | yes (0 running animations, frames identical after 1 s) |
| health | 320 reduced motion | dark | no (320/320) | 13 | 16 | 0 | yes (0 running animations, frames identical after 1 s) |
| usage | 1600 | light | no (1600/1600) | 7 | 8 | 0 | not tested at this width |
| usage | 1600 | dark | no (1600/1600) | 7 | 8 | 0 | not tested at this width |
| usage | 390 | light | no (390/390) | 4 | 6 | 0 | not tested at this width |
| usage | 390 | dark | no (390/390) | 4 | 6 | 0 | not tested at this width |
| usage | 320 reduced motion | light | no (320/320) | 4 | 6 | 0 | yes (0 running animations, frames identical after 1 s) |
| usage | 320 reduced motion | dark | no (320/320) | 4 | 6 | 0 | yes (0 running animations, frames identical after 1 s) |
| accounts | 1600 | light | no (1600/1600) | 14 | 16 | 0 | not tested at this width |
| accounts | 1600 | dark | no (1600/1600) | 14 | 16 | 0 | not tested at this width |
| accounts | 390 | light | no (390/390) | 12 | 14 | 0 | not tested at this width |
| accounts | 390 | dark | no (390/390) | 12 | 14 | 0 | not tested at this width |
| accounts | 320 reduced motion | light | no (320/320) | 12 | 14 | 0 | yes (0 running animations, frames identical after 1 s) |
| accounts | 320 reduced motion | dark | no (320/320) | 12 | 14 | 0 | yes (0 running animations, frames identical after 1 s) |
| extensions | 1600 | light | no (1600/1600) | 10 | 12 | 0 | not tested at this width |
| extensions | 1600 | dark | no (1600/1600) | 10 | 12 | 0 | not tested at this width |
| extensions | 390 | light | no (390/390) | 8 | 10 | 0 | not tested at this width |
| extensions | 390 | dark | no (390/390) | 8 | 10 | 0 | not tested at this width |
| extensions | 320 reduced motion | light | no (320/320) | 9 | 10 | 0 | yes (0 running animations, frames identical after 1 s) |
| extensions | 320 reduced motion | dark | no (320/320) | 9 | 10 | 0 | yes (0 running animations, frames identical after 1 s) |
| settings | 1600 | light | no (1600/1600) | 5 | 7 | 0 | not tested at this width |
| settings | 1600 | dark | no (1600/1600) | 5 | 7 | 0 | not tested at this width |
| settings | 390 | light | no (390/390) | 0 | 2 | 0 | not tested at this width |
| settings | 390 | dark | no (390/390) | 0 | 2 | 0 | not tested at this width |
| settings | 320 reduced motion | light | no (320/320) | 0 | 2 | 0 | yes (0 running animations, frames identical after 1 s) |
| settings | 320 reduced motion | dark | no (320/320) | 0 | 2 | 0 | yes (0 running animations, frames identical after 1 s) |
| terminal | 1600 | light | no (1600/1600) | 5 | 6 | 0 | not tested at this width |
| terminal | 1600 | dark | no (1600/1600) | 5 | 6 | 0 | not tested at this width |
| terminal | 390 | light | no (390/390) | 5 | 5 | 0 | not tested at this width |
| terminal | 390 | dark | no (390/390) | 5 | 5 | 0 | not tested at this width |
| terminal | 320 reduced motion | light | no (320/320) | 5 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| terminal | 320 reduced motion | dark | no (320/320) | 5 | 5 | 0 | yes (0 running animations, frames identical after 1 s) |
| replay/m-date | 1600 | light | no (1600/1600) | 9 | 12 | 0 | not tested at this width |
| replay/m-date | 1600 | dark | no (1600/1600) | 9 | 12 | 0 | not tested at this width |
| replay/m-date | 390 | light | no (390/390) | 6 | 9 | 0 | not tested at this width |
| replay/m-date | 390 | dark | no (390/390) | 6 | 9 | 0 | not tested at this width |
| replay/m-date | 320 reduced motion | light | no (320/320) | 6 | 9 | 0 | yes (0 running animations, frames identical after 1 s) |
| replay/m-date | 320 reduced motion | dark | no (320/320) | 6 | 9 | 0 | yes (0 running animations, frames identical after 1 s) |

Summary:

- No page-level horizontal overflow on any screen at 1600, 390 or 320 px.
- No console errors and no page errors on any screen, width or scheme.
- Under reduced motion, no CSS or Web Animations API animation runs, and screenshots taken 1 s apart are identical (simulation paused, so this does not cover the running simulation clock).

## Defects, ranked

1. **Replay event text runs past the viewport at 1600 px, with no sign.** `div.vlist` (overflow-x auto) holds `span.sp-text` rows whose right edge reaches 2032 px, for example `halted_at_boundary 174; resume 176 ...`. The page does not scroll, so the full text is only reachable by scrolling inside the list. Fix: wrap the text (`overflow-wrap: anywhere`) instead of putting it in a scroll box. Severity: medium, because information is hidden. Shot: `replay_m-date-1600-light.png`.
2. **Chip and sub-nav strips put controls past the 390 px edge.** `nav.chips` on usage, accounts and extensions (`a.chip` "pi0 Not installed" right edge 424 px); `nav.chips` on replay (`button.chip` "MAY-HAVE-TAKEN-EFFECT 1" right edge 586 px); `nav.ax-subnav` on security (`a.set-nav-item` "Emergency" right edge 501 px). These sit in horizontal scroll containers, so the page does not overflow, but nothing marks the strip as scrollable. Not confirmed by eye. Severity: low to medium. Shots: `usage-390-light.png`, `replay_m-date-390-light.png`, `security-390-light.png`.
3. **The sim badge is 22 px high on every screen.** `button.sim-badge` "SIMULATED" measures 98x22 at 390 px and 44x22 at 320 px. That is under the WCAG 2.2 AA minimum of 24 px (2.5.8). At 320 px the box is 44 px wide, so the label may be cut or wrapped; not confirmed by eye. Severity: medium. Shots: `now-390-light.png`, `now-320-light-reduced-t0.png`.
4. **Extensions at 320 px: a label is wider than its box.** `span.x-last` "Next run Not scheduled" measures 58 px in a 24 px box, wrapping with overflow visible. Severity: low to medium, to confirm by eye. Shot: `extensions-320-light-reduced-t0.png`.
5. **Labels run 4 px past their content box.** Nowrap buttons and chips: `button.btn` "Check again", "Mark as seen", "Readings", "Approve", "Tell", "Stop"; `a.btn.cb-need` "Needs you · 1"; `button.tui-btn` "Colours", "ASCII". The text is not cut (overflow visible), but it may touch the right padding. Severity: low, cosmetic. Shots: `health-390-light.png`, `now-390-light.png`.
6. **Most controls are under the 44 px target.** Chips, buttons and tabs are mostly 36 px high (`button.btn`, `a.chip`, `button.chip`, `button.tui-btn` 73x36 at 390 px; arrow buttons 36x36 in accounts). `button.tb-home` (Overview) is 40x44 on every screen at 390 and 320 px, under 44 px wide. Under the brief's 44 px rule this is a systemic miss. Under WCAG 2.2 AA (24 px) only the sim badge fails. Severity: low for AA, a miss for the 44 px target.

## Not checked

- Sheets and overlays: the Places sheet, the Stop confirmation, the Tools/Prototype sheet, the chat sheet at phone width, the approval and task detail sheets (`#/<route>/<id>`).
- Device frames: `device=phone`, `tablet`, `desktop`, `all`, `terminal`. Only `device=auto` was tested.
- Themes and languages: `dark-hc`, `light-hc`, `forced` colours, and `lang=it` (Italian strings are often longer).
- Reduced motion through the prototype's own `motion=reduced` URL option. Only the system `prefers-reduced-motion` setting was emulated, and only with the simulation paused.
- Animation quality under normal motion: smoothness, durations, frame rate.
- Screenshots were not viewed by eye. Defects 2, 4 and 5 are measured, not seen; check the shots before relying on them.
- Touch and keyboard behaviour: focus order, focus visibility, screen reader output, touch events.
- Widths between 320 and 390 px, and landscape orientation.
- Real phones (iOS Safari, Android Chrome) and other engines. Only headless desktop Chromium was used.
- Routes other than `replay/m-date`, and other mission, task or approval ids.

## Screenshots

Folder (scratch, not committed): `C:\windows\TEMP\claude\5e57ddcea4c1c25c\6c343f6d-e3cb-4b8a-b479-f055457484bc\scratchpad\fyq977\shots\`

- Full matrix: `<route>-<width>-<scheme>.png`, with `/` replaced by `_`, for example `now-390-light.png` and `replay_m-date-1600-light.png`.
- Reduced motion: `<route>-320-<scheme>-reduced-t0.png` and `-t1.png`, for example `now-320-light-reduced-t0.png`.
- Measurement data: `results.json` and `detail.json` / `detail1600.json` in the `fyq977` scratch folder.
