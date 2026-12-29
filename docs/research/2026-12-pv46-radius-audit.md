# PV-46 corner radius and pill padding: measured audit (report only)

Goal: find out, by measurement, whether the nested rounded elements in the Archeus app (clients/app) look concentric today, and set out what changing them would touch. Owner answer Q172 says corner radius and pill padding change only after such an audit, and the owner picks the option. This note changes no CSS, TSX or test.

Heuristic, not a standard: the concentric rule (inner radius = outer radius - padding - border, floor about 2 px, square or a small fixed radius when the result is 0 or below; pills with an icon centred at about the end radius) comes from design reels whose primary source was not found. Treat it as a guide for the owner's choice, not as a requirement.


## Owner decision (2026-12-12)

- Q192 and Q193: turn nested buttons into icons where possible, then apply the rule; ask the advisor and Codex which.
- Q194 (both agreed): only the row Pin/Unpin becomes an icon (accessible name, label on hover and keyboard focus, text kept on touch); row actions get a "More actions" menu with text items; Approve/Reject, dialog buttons and slash-menu items keep words. Design system section 7 will count a row action bar as a toolbar.
- Q195: 2 px corners on buttons nested in .att, .card, .row-menu, dialog and the slash menu (option B, Codex); standalone buttons keep 6 px; no global .btn override.
- Q196: built with U1, after V1.

## Method

- Base: commit d3fefac1 (detached audit worktree, node_modules linked to the main clients/app install by junction).
- Read: clients/app/src/styles/tokens.css and clients/app/src/styles/app.css; grep and read of clients/app/src TSX for every nested pair.
- Build: `npx vite build` in clients/app (output into the worktree's archeus/api/static, not committed). Preview on localhost:4318.
- Measure: headless Chrome (channel chrome) at 1600 x 1000, deviceScaleFactor 1. A static fixture links the built CSS and repeats the real class markup of each pair (the offline app shows little). Computed border-radius, padding, border width and the inner-to-outer offset were read with getComputedStyle and getBoundingClientRect.
- Rule as applied: rule = outer r - smallest outer padding side - outer border. A result <= 0 maps to the 2 px floor. Pair P7 is the one case where the rule gives a positive value.

## Radius tokens and every rule that sets border-radius

Tokens (clients/app/src/styles/tokens.css): control 6 px (line 14), raised 8 px (line 15), overlay 12 px (line 16), sheet 16 px (line 17).

Rules in clients/app/src/styles/app.css:

| Line | Selector | Value |
|---|---|---|
| 249 | .banner | var(--radius-control) = 6 px |
| 293 | .nav a | 6 px |
| 314 | .badge | 10px (hard-coded) |
| 480 | .inspector (phone, in the 599 px media query) | var(--radius-sheet) 16 px, top corners only |
| 676 | .tag | 6 px |
| 773 | .row-menu | 6 px |
| 851 | .activity-chip | 6 px |
| 882 | .sk-row | 6 px |
| 1163 | .chip | 999px (pill) |
| 1216 | .graph-canvas | 8 px (raised) |
| 1279 | .att | 8 px (raised) |
| 1354 | .conversation | 8 px (raised) |
| 1415 | .card | 8 px (raised) |
| 1440 | .slash-menu | 6 px |
| 1476 | .slash-class | 999px (pill) |
| 1496 | .btn | 6 px |
| 1545 | input, select, textarea | 6 px |
| 1635 | dialog | 12 px (overlay) |
| 1788 | .toast | 6 px |

## Nested pairs

Nesting confirmed in TSX for all rows except P7 (INFERRED). Padding is the outer element's padding (smallest side where sides differ). "Measured" means the fixture read at 1600 px; the inner-to-outer offset equals padding + border, which is what the rule assumes.

| Pair (outer > inner) | Outer r | Padding | Border | Inner r now | Inner r by rule | Diff px | Source |
|---|---|---|---|---|---|---|---|
| P1 .att (app.css:1279) > .btn (app.css:1496) | 8 | 12 (app.css:1280) | 1 (app.css:1278) | 6 | 2 (raw -5) | 4 | measured; TSX Attention.tsx:54, 60-61, ApprovalCard :96-156 |
| P2 .card (app.css:1415) > .btn | 8 | 8 (app.css:1416) | 1 (app.css:1414) | 6 | 2 (raw -1) | 4 | measured; TSX Now.tsx:613, 620, 626 |
| P3 .row-menu (app.css:773) > .btn.pin | 6 | 8 (app.css:770) | 1 (app.css:772) | 6 | 2 (raw -3) | 4 | measured; TSX Work.tsx:62, 74, PinButton :44 |
| P4 dialog (app.css:1635) > .btn | 12 | 16 (app.css:1638) | 1 (app.css:1634) | 6 | 2 (raw -5) | 4 | measured; TSX ui.tsx:300-318 |
| P5 .conversation (app.css:1354) > .slash-menu (app.css:1440) | 8 | 12 (app.css:1355) | 1 (app.css:1353) | 6 | 2 (raw -5) | 4 | measured; TSX Now.tsx:364, 404, 413 (slash-menu sits directly in form.composer, no padding) |
| P7 .nav a (app.css:293) > .badge (app.css:314) | 6 | 4 top, 12 side (app.css:292) | 0 | 10 | 2 (raw 2) | 8 | measured; TSX App.tsx:317-325 (INFERRED: wrap not read in full); the badge is a count pill, not a corner nest |

Pairs with no positive rule value except P7: every nested button in a card, menu or dialog has an outer radius of 6 to 12 with 8 to 16 px padding, so the rule collapses it to the floor.

Not a pair (no rounded outer found): .activity-chip inside its row (ui.tsx:98, row has no radius), .tag inside rows (Work.tsx:106-110, no radius), .slash-class inside .slash-row (no radius), .output (no radius).

## Pills (999px)

Pills that hold an icon: none. Grep of clients/app/src for chip, tag, badge, btn or pin followed by svg or Icon found nothing; the .chip and .slash-class pills hold text only.

| Rule | Usage | Measured | Icon | Offset the heuristic would give |
|---|---|---|---|---|
| .chip (app.css:1163): padding 4px 12px (app.css:1164), border 1 (app.css:1162) | GraphView.tsx:557-588 (text) | height 28, radius 999 (half-height 14) | none | If a 20 px icon were added: centre at 14 px from the end, so icon left padding about 4 px, against 12 px today |
| .slash-class (app.css:1476): padding 0 8px (app.css:1477), border 1 (app.css:1475) | Now.tsx:427 (text) | height 15, radius 999 (half-height 7.5) | none | not applicable today |

## Options for the owner

Answered by the owner 2026-12-12: Q192 (owner, verbatim in the decision section above): nested buttons become icons where they can, then the rule is applied. Q193: which ones was checked with advisor and Codex. Q194: only the row Pin/Unpin becomes an icon (accessible name, label on hover and keyboard focus, text kept on touch); row actions get a "More actions" menu with text items; Approve/Reject, dialog buttons and slash-menu items keep words. Q195: 2 px corners on buttons nested in approval cards, cards, the row menu, dialogs and the slash menu; standalone buttons keep 6 px. Q196: built with U1, after V1.

Q195 does not match options A/B/C; the answer stands as written.

- A: change nothing. The nested corners stay as they are (6 px inside 8, 12 and 16 px containers).
- B: apply the rule where the difference is 2 px or more. On this audit that is P1 to P5 (a 4 px change each) and P7 (8 px). Recommended scope: P1 to P5 only; P7 is a count badge, and a 2 px radius would turn a pill into a box.
  - Lines it touches (new scoped rules, no change to the base .btn rule):
    - after app.css:1282: `.att .btn { border-radius: 2px; }`
    - after app.css:1417: `.card .btn { border-radius: 2px; }`
    - after app.css:774: `.row-menu .btn { border-radius: 2px; }`
    - after app.css:1639: `dialog .btn { border-radius: 2px; }`
    - after app.css:1441 (or change the value at app.css:1440 for this context only): `.conversation .slash-menu { border-radius: 2px; }`
- C: apply the rule everywhere with a 2 px floor. On these pairs B and C give the same result, because every rule value is the 2 px floor. They differ only for a future pair whose rule value is above 2 px or whose difference is under 2 px. The literal global form changes app.css:1496 (`.btn { border-radius: 2px; }`), which would also square every standalone button; that is not recommended.

Recommendation: B, scoped to P1 to P5 as above, excluding the P7 badge, and only after the owner has looked at the fixture screenshot. If the current look is accepted, A is fine: the rule is heuristic, and nothing here is a defect.

Pill padding: no change recommended. No icon pill exists, so the icon offset rule does not apply. The .chip padding (12 px sides) is a layout choice, not a concentricity question.

## Not checked

- Phone (599 px) and tablet (999 px) widths: the .badge becomes absolutely positioned and the phone inspector sheet has its own top radius (app.css:480). Only 1600 px was measured.
- Dark and light themes, prefers-contrast, forced-colors: radius does not change with them, but the visual weight under each was not judged.
- The rendered app with real data: the offline preview shows only the boot notice and one banner. The pairs were measured in the static fixture, not in a live state of each screen.
- Not checked in TSX: the toast body (App.tsx:503), the banner body (App.tsx:306), the activity chip parent (ui.tsx:98), input inside dialog.command (r6 inside a 12 px dialog), and the .card in Now.tsx:538 (whether it sits inside .conversation).
- Visual judgement: I did not view the screenshots. The numbers are measured; whether the result looks concentric is for the owner to decide.
- The primary source for the concentric rule and the icon-pill rule was not found.
