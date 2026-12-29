# Reel claims check 2: skills, prompts and design rules (2026-12-12)

Second batch of short videos the owner sent (first batch: `2026-12-reel-claims-check.md`). Claims verified against primary sources by a read-only research agent (User-Agent `rs-skills/0.1`); the coordinator checked the Svelte claim and read the design reels directly.

## Owner decisions (2026-12-12, in session)

- Q169: restate the intent and wait for a yes only when the parse is low-confidence or the mission is large. Row PV-43.
- Q170: every agent brief starts with the agent restating its card's goal; the coordinator compares it with the card. Applied to the brief template and `.collab/CLAUDE.md` the same day; row PV-44 builds it into Archeus's own brief builder.
- Q171: an opt-in ADHD-friendly style (next action first, numbered steps, one next action at the end) for owner-facing summaries only, off by default. Row PV-45.
- Q172: apply the clear design wins now (fewer borders and dividers, inputs keep a 3:1 border, remove AI tells), card fyq1507; nested-corner radius and pill padding wait for a measured audit (row PV-46).
- Not an owner question, applied by the coordinator: a claim that something cannot be done or that a limit is reached needs its measurement in the hand-back, otherwise it is NOT-PROVEN (from Lauren Tan's "prompts should feel a little delusional").

## Reels read by the coordinator

| Reel | Claim | Verdict | For Archeus |
|---|---|---|---|
| githubrepo.cloud, Svelte | "runs locally, zero cloud tracking, 90.3k stars" | Project real: `sveltejs/svelte`, MIT, 5.60.2 (2026-12-04), about 45.5 M npm downloads in 30 days; star count not read; the "local tool" description is promo text for a UI framework | none: the app and the website are React 19 |
| Motion vocabulary (19 terms: origin awareness, staggering, rubber banding, Doherty threshold, interruptible motion, frequency of use, peak-end rule...) | a skill teaches Claude these | skill in the author's bio, not fetched | already covered by the `emil-design-eng` rules used for the Roadmap design |
| UX Patterns, "a dozen borders, it needs one" | 7 rules: space between groups, background shift, one divider per level, 6-8 % lines, inset dividers, no vertical table lines, borders for state; inputs keep a 3:1 border | rules agree with WCAG 1.4.11 for inputs; the plugin it sells was not checked | applied in fyq1507 |
| Bolidesol, "20 AI tells" | eyebrow labels, coloured left borders, sparkle icons, everything in a card, fade-in on scroll, made-up stats... | overlaps the `impeccable` craft-floor bans | applied in fyq1507 where present |
| Shiv, 13 micro-interactions | press shrink, sliding tab highlight, counters, origin-aware cards, slide direction, animated sorting, interruptible animation, animated undo; also magnetic buttons and a cursor spotlight | design advice | fits our motion rules except magnetic buttons and the spotlight (decoration in a daily-use tool); candidates for the motion audit, not built now |

## Verdicts

| Claim | Verdict | Sources |
|---|---|---|
| pstack is by Lauren Tan, repo with skills | VERIFIED | cursor/plugins `pstack/.cursor-plugin/plugin.json` (version 0.15.51, author Lauren Tan, MIT); repo https://github.com/cursor/plugins (23.3k stars, MIT, read 2026-12-11) |
| Skill "in your own words" exists | VERIFIED | https://raw.githubusercontent.com/cursor/plugins/main/pstack/skills/in-your-own-words/SKILL.md |
| It makes the agent restate goals before work, so user confirms understanding | PARTLY | Same SKILL.md: restates goals and problem, invoked by `/in-your-own-words` only (`disable-model-invocation: true`). No confirm/approval step in the skill text. |
| Slogan "agents are very capable now, intent is the bottleneck" | NOT FOUND | Not in SKILL.md or pstack README (https://raw.githubusercontent.com/cursor/plugins/main/pstack/README.md). Not searched beyond these. |
| Last update date of pstack | NOT FOUND | Repo page shows no last-commit date (fetched 2026-12-11); 1,012 commits. |
| Ariakit "concentric border radius" rule, primary source | NOT FOUND | ariakit.com/blog returns 404; ariakit.com homepage has no mention; search finds only secondary posts (jakub.kr, DEV, Cloud Four, ui-skills, W3C csswg threads). |
| Exact easing formula (ease back, half-radius floor, 2x outer) | NOT FOUND | No source gives it. Only the base formula (outer − padding [− border]) appears in secondary sources. |

## pstack: primary repo and skill list

Primary: https://github.com/cursor/plugins/tree/main/pstack (author Lauren Tan, handle poteto; MIT; 23.3k stars on cursor/plugins; manifest version 0.15.51). Port: github.com/michael-denyer/pstack-claude (third-party, not checked here).

60 skill folders in `pstack/skills/` (primary listing, 2026-12-11). One-line descriptions from each SKILL.md `description:` (fetched raw, full list in `/c/windows/TEMP/claude/5e57ddcea4c1c25c/6c343f6d-e3cb-4b8a-b479-f055457484bc/scratchpad/rs-skills/pstack_descriptions.txt`):

Entry and setup
- poteto-mode: poteto's agent style (concise, deliberate subagents, verified work). Trigger: /poteto-mode.
- poteto-help: guides setup and picks skill/principle for a task; drafts a prompt, does not start work. Trigger: /poteto-help.
- setup-pstack: sets models and reasoning budget per role; writes an always-applied rule. Trigger: /setup-pstack.
- automate-me: drafts a personal -mode skill from user preferences. Trigger: "automate me".

Planning and build
- architect: sketches types, signatures, module structure before code. Trigger: /architect, "design this".
- arena: N parallel candidates, pick base, graft strengths. Trigger: /arena.
- figure-it-out: auditable playbook for large migrations or multi-part changes. Trigger: large work.
- swarm: fan out N parallel workers, one report. Trigger: /swarm.
- tdd: failing test first, only when asked or a cheap local test exists. Trigger: explicit TDD/regression request.
- show-me-your-work: TSV decision log, one row per decision, for unattended work.
- make-bot-ui: page whose buttons wake a Grok Bot via webhook.
- statechart: check TLA+ with TLC or Lean 4 proof, draw Mermaid.
- create-verification-skill / create-formal-verification-skill: generate project-local verification skills.
- maintain-verification-skill / maintain-formal-verification-skill: keep those skills in line with code (periodic).

Verification and review
- correct: repeated mistakes fixed at the highest layer (architecture, types, lint, test, docs).
- blast-radius: what a small diff could break elsewhere; proof by running code.
- interrogate: adversarial review by models from different families; findings only, no code change.
- benchmark-checklist: 7 checks before reporting a perf number.
- no-comments: Comment Sicko subagent reviews and trims comments.
- no-prose: replace enforceable prose rules with code, types, lints, tests.
- reflect: mine transcript for lessons, route to skill edits after approval.

Understanding
- how: how code works and where a change belongs.
- why: design rationale and history, cited.
- teach: runs how + why, builds an explanation.
- recall: rebuild working context from chats and records.
- bro: restate last reply in plain words.
- ketchup / ketchup-video: catch-up on what changed since last message (text / subtitled video).
- reframe: rewrite a task description with expert words.
- sharpen: make a task deeper, then rewrite the prompt.
- in-your-own-words: restate goals and problem in own words. Trigger: /in-your-own-words only.

Writing
- technical-writing: layered standard for docs, RFCs, PR text.
- unslop: remove AI-style phrasing.
- no-prose (see above).
- typescript-best-practices: TS type rules, loads on .ts/.tsx.

24 principle-* skills (short rules): attack-the-premise, boundary-discipline, build-the-lever, encode-lessons-in-structure, exhaust-the-design-space, experience-first, explain-the-number, fix-root-causes, foundational-thinking, guard-the-context-window, laziness-protocol, make-operations-idempotent, migrate-callers-then-delete-legacy-apis, minimize-reader-load, model-the-domain, never-block-on-the-human, outcome-oriented-execution, prove-it-works, redesign-from-first-principles, separate-before-serializing-shared-state, sequence-verifiable-units, subtract-before-you-add, test-behavior-not-implementation, type-system-discipline. Trigger: their condition or a name in the prompt.

Note: the third-party page https://redreamality.com/garden/notes/pstack-skills-guide/ says 51 skills; the primary folder has 60. Use 60.

### "in your own words": quotes (primary SKILL.md)
1. description: "Restate in your own words what you think the user's goals are and what problem they're trying to solve. Use for /in-your-own-words."
2. Body: "Restate in your own words what you think the user's goals are and what problem they're trying to solve."
3. Frontmatter: `disable-model-invocation: true`. The skill has no step that waits for confirmation.

## Archeus comparison (intent clarification)

Read: archeus\core\application\conversation.py (apply_intent, lines 556-660). Grep `clarify_intent`: name exists in archeus/api/routes.py, archeus/cli/tui/screens.py, archeus/cli/_api.py, not in conversation.py. Grep "intent" in docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md and docs/research/2026-12-mission-roadmap-design-note.md: 0 hits in both. So the design docs in that worktree do not describe the intent step.

What Archeus already does:
- Brain proposal becomes an Intent row (conversation.py:566).
- Unresolved mentions, material ambiguities or stale target → `_clarify` asks questions, reply card of type clarification, resolution clarification_requested (lines 580-582, 624-633).
- Conflicts with confirmed knowledge → `_challenge`: "Should I proceed anyway, or drop it?" with choices proceed/drop (lines 646-650, 744-).
- Otherwise new_work/continue_work commits directly (`_commit`, line 611-), no restatement shown.
- Pending clarification answers are linked by in_reply_to (line 565).

What it lacks (vs pstack in-your-own-words):
- A restatement of the goal the user confirms before a mission is dispatched, when no ambiguity was found. Today a clear request goes straight to dispatch.
- Per-task restatement for each agent: the agent brief carries constraints (`extra_constraints`) but no restated goal/problem.
- Its existing clarify/challenge replies are question-shaped, not a restatement the user can say yes to.

## Nested radius table (app clients/app/src)

Rule as given by the owner, applied as: inner = max(outer − padding − border, outer/2). Easing from padding to 2× outer is NOT applied (no primary formula). Nesting marked "verified" only where the TSX shows the child inside the parent line range.

| # | Outer (file:line) | Outer radius | Padding | Border | Inner now (file:line) | Rule gives | Nesting |
|---|---|---|---|---|---|---|---|
| 1 | .inspector (app.css:471-472) | 16 top only | 16 | 0 | .btn.close 6px (app.css:1465-1472), App.tsx:349 | max(0, 8) = 8 | verified App.tsx:348-349 |
| 2 | .card (app.css:1387-1391) | 8 | 8 | 1 | .tag 6px (app.css:649-653) | max(−1, 4) = 4 | not verified in TSX |
| 3 | .att (app.css:1252-1255) | 8 | 12 | 1 | .btn 6px | max(−5, 4) = 4 | not verified |
| 4 | .conversation (app.css:1327-1330) | 8 | 12 | 1 | .btn/.card 6px | max(−5, 4) = 4 | not verified (Now.tsx:364) |
| 5 | .banner (app.css:236-241) | 6 | 4 | 1 | .btn 6px | max(1, 3) = 3 | not verified (App.tsx:306, Now.tsx:206) |
| 6 | .toast (app.css:1764) | 6 | 8 | 1 | .btn 6px | max(−3, 3) = 3 | not verified |
| 7 | .row-menu (app.css:736-749) | 6 | 8 | 1 | .btn 6px | max(−3, 3) = 3 | not verified |
| 8 | .slash-menu (app.css:1409-1416) | 6 | 4 (vertical) | 1 | .slash-class 999px pill (app.css:1448-1452) | max(1, 3) = 3; pill is a pill, skip | verified Now.tsx:413 (children not checked) |
| 9 | dialog (app.css:1607-1611) | 12 | not set in that rule | 1 | not checked | cannot compute | not checked |

Also: .badge uses hard-coded 10px (app.css:306), .chip uses 999px (app.css:1139). Token file clients/app/src/styles/tokens.css radii: control 6, raised 8, overlay 12, sheet 16 (lines 14-17). Radii are not derived from padding/border anywhere.

Reading: the rule would make most of the app's 6px/8px buttons and tags inside cards a 3-4px radius. The inspector case (row 1) gives 8px, bigger than the button's own 6px. Needs a visual check before any change.

## Proposed cards

- RS-1 (V2, M): Restate-and-confirm step before dispatch of new_work when no ambiguity is found. Acceptance: a new_work intent produces a restatement card; dispatch waits for a confirm reply; test shows no mission created before confirm.
- RS-2 (V2, S): Put a one-paragraph goal restatement into each agent brief (no user wait). Acceptance: each agent brief contains a "goal as understood" block; unit test on the brief builder.
- RS-3 (V1.x, S): Nested radius pass on app: adopt inner = max(outer − pad − border, outer/2) for .btn/.tag inside .card/.att/.conversation only after a screenshot check at 390 and 1600 px. Acceptance: measured radii in table match rule; no overflow; owner signs off on look.
- RS-4 (V1.x, S): Replace hard-coded 10px (.badge) and 16px inspector top with tokens. Acceptance: no literal radius outside tokens.css except pills.

## Owner questions

Q-RS1 (blocking for RS-1): Should a clear new mission show a restatement the user confirms before dispatch?
- A: Confirm every new mission (strict).
- B: Confirm only when confidence is low or the mission is large (Recommended): fewer prompts, keeps the check where it matters.
- C: Keep current behaviour (no restatement).

Q-RS2 (RS-2): Per-agent restatement?
- A: Agent-only restatement, no user wait (Recommended): cheap, logged, no extra prompts.
- B: Show it to the user for each task.
- C: None.

Q-RS3 (RS-3): Adopt the nested rule in the app?
- A: Not yet: find the primary formula first, then decide (Recommended). The Ariakit source was not found.
- B: Adopt the base rule now for inner buttons/tags in cards.
- C: Keep tokens as they are.

## Not checked
- Ariakit's own site beyond the homepage and /blog (404). The article may exist under another URL.
- The easing formula from the owner's description: no primary source found.
- pstack last update date and any non-GitHub pstack pages (marketplace listing cursor.com/marketplace/cursor/pstack not fetched).
- Full nesting of every app card and its children in TSX (only the verified rows are marked).
- dialog padding (row 9).
- The video itself (not fetched; the claims were checked against the repo only).
- Archeus docs on the main checkout (only the staging tree was read, as asked).

TIME-RECORD: phase=A1 card=rs-skills worker=haiku kind=research est=l1.0/m1.5/h2.5 active=0.8

---

## Added items 3-6 (coordinator request, 2026-12-11)

### 3. "I have ADHD" skill (i-have-adhd)
Verdict: VERIFIED (name, contents, licence). Stars and last update NOT FOUND.
- Primary: https://github.com/ayghri/i-have-adhd (repo page 200, fetched 2026-12-11). Skill file: https://raw.githubusercontent.com/ayghri/i-have-adhd/main/skills/i-have-adhd/SKILL.md. README and INSTALL fetched from the same repo.
- Licence: MIT (SKILL.md frontmatter). Stars: not read from the repo page (third-party snapshot 2026-09-13 quoted by search, not checked).
- Fork warning in README: "fork and upstream share both names", so check the owner before install.
- What it makes the agent do (SKILL.md rules): lead with the next action; number multi-step work, fewest steps; end with one concrete next action; suppress tangents (finish one, offer the other as a question); specific time estimates; make wins visible; restate state across turns. Persists for the session until "stop adhd mode" or "normal mode". `disable-model-invocation: true`, invoked with /i-have-adhd.
- Always-on: optional, INSTALL.md "Always-on (optional)" section (not copied here).
- Its own premise: "Working memory is small", "Starting is the hardest step", "Time estimates feel uniform". Five facts, ten rules.
Lesson for Archeus: an output style for a human reader, not for agents. Hand-backs are parsed by the coordinator in fixed fields (coordination research, row 8 and F9); a style that changes leading lines and numbering would break the fixed-field check. Offer it at most as an opt-in style for the owner's own summaries (ketchup-style reports), never as the default for agent hand-backs. Archeus already has the hand-back fields and the owner's caveman rule for chat.
Proposed card: RS-5 (V2, S): opt-in "adhd" output style for owner-facing summaries only; acceptance: switched off by default, hand-back format unchanged, test that fixed fields still parse.
Owner question Q-RS4: Offer an ADHD output style for owner-facing summaries? Options: (A) No, keep one style (Recommended, the owner already has the caveman and fixed-field rules). (B) Opt-in per session for summaries only. (C) Default for all owner-facing text.

### 4. Ariakit pill buttons and concentric icon offset
Verdict: NOT FOUND for the Ariakit source and for the exact CSS. PARTLY for the general pill idea.
- Ariakit: search returned nothing on pill, icon or negative margin. ariakit.com homepage has no mention (fetched). Ariakit docs not reached.
- Primary-ish source, date: Cloud Four, "Jagged Little Pill: Issues with Rounded Buttons", published 2019-09-03 (read via reader, https://cloudfour.com/thinks/jagged-little-pill-issues-with-rounded-buttons/). Quote: "Pill-shaped elements have the added benefit of seamlessly collapsing to a circle where space is a concern and iconography is available." The article uses an inner element with `border-radius: 99em`, so the parent keeps its hit area. It says nothing on negative margins for icons.
- The text-side formula radius × (1 − π/4): NOT FOUND in any source. Geometry check (my own): π/4 gives an AREA, so a corner loses r²(1 − π/4), not r(1 − π/4). The linear inset along the 45° point of a radius-r curve is r(1 − 1/√2) ≈ 0.293 r. Example r = 10 px: area loss 21.5 px² per corner; linear inset 2.9 px. Padding next to text should use the 0.293 r figure if an inset is needed, and it must be checked on screen.
- Negative margin on the icon side: secondary only (Scale UI ghost button docs and a Bluesky fork comment in search snippets, not opened). Not a verified rule.
- Archeus pills and chips (clients/app/src):
  1. .chip, app.css:1134-1139: border-radius 999px, padding var(--space-1) var(--space-4) (2px 12px), border 1px. Used as button/select/a in graph/GraphView.tsx:557-588 (zoom, fit, pin, expand, select). Icon present? Not checked per chip.
  2. .slash-class, app.css:1448-1452: 999px, padding 0 var(--space-2) (4px), border 1px. Used by slash menu (surfaces/Now.tsx:413 menu, items not checked).
  3. .badge, app.css:302-306: radius 10px hard-coded (not a token), padding 0 6px, no border. App.tsx:325. Not a full pill.
  4. .tag, app.css:649-653: radius token 6px, padding 0 4px, border 1px. Not a pill.
  5. .activity-chip, app.css:819-827: radius token 6px, not a pill (components/ui.tsx:98).
  6. .chips group, GraphView.tsx:597 and Relations.tsx:52: group wrapper; radius not read.
  Only .chip and .slash-class are full pills (999px). Neither is verified to carry an icon, so the negative-margin question is open.
Proposed card: RS-6 (V1.x, S): measure .chip and .slash-class with and without an icon on screen at 390 and 1600 px; apply the offset only if the icon sits closer to the curve than the text. Acceptance: measured icon and text inset per screenshot; no change if none is needed.
Owner question Q-RS5: Keep pill chips as they are, or add an icon offset? Options: (A) Keep (Recommended until an icon pill exists to measure). (B) Add a 0.29 r text inset to .chip. (C) Switch .chip to a rounded token (6px) to avoid the curve.

### 5. Lauren Tan "your prompts should feel a little delusional"
Verdict: PARTLY. Post found and quoted; the "prove that's the floor" wording and the video's 50-60x claim NOT FOUND.
- Primary: X post, https://x.com/poteto/status/2126754224843473374 (status ID linked from claudecodehq playbook). Date decoded from the tweet ID: 2026-11-28 19:04 UTC. Text, read via reader 2026-12-11: "your prompts should feel a little delusional • make this 100x faster • delete half the codebase without breaking anything • turn every bug we've ever fixed into a property test • find all implicit invariants, formally prove them or find counterexamples". Engagement count (5 million views) not checked.
- Not in the primary: "prove that's the floor", "no touching the tests", "time everything". NOT FOUND.
- Secondary, not Lauren's words: claudecodehq playbook "be-delusional" (adapted from Dan McAteer's skill): "the target must be locked to an invariant and a real test"; "Value the honest floor. If the run proves 100x is impossible and lands at 8x with evidence of the real ceiling, that's a win". MindStudio blog, 2026-12-01 (secondary): "keep going until you reach the performance floor", and "a floor target means nothing without a benchmark, and the agent will simply declare victory." Attribute these to those authors, not to Lauren Tan.
Lesson for Archeus: a worker that says a limit is reached must show a timed measurement. Archeus briefs have: the estimate and TIME-RECORD rule (.collab/CLAUDE.md "Standing rule: estimate and measure"), fixed-field hand-backs and "Claude checks the claims against the diff and the test output, never against the prose" (m850 docs/research/2026-12-agent-coordination-research.md, and .collab/CLAUDE.md "How agents are briefed"). Gap: no rule that a claimed limit ("cannot go faster", "this is the floor") needs its numbers, command and profile in the hand-back. Without it the worker can stop at 50x and call it done.
Proposed card: RS-7 (V1.x, S): add to the builder brief: "Any claim that a target is impossible or a limit is reached must carry the measurement (command, numbers, profile) in the hand-back; a claim without it is reported NOT-PROVEN, and the coordinator does not merge it as done." Acceptance: brief text in .collab/CLAUDE.md "How agents are briefed"; check on one real perf card.
Owner question Q-RS6: Add the "claimed limit needs a measurement" rule to builder briefs? Options: (A) Yes, as above (Recommended). (B) Only for performance cards. (C) No change, rely on the reviewer.

### 6. Eight actions in one table row (UX Movement)
Verdict: PARTLY. Article exists and is dated; the exact rules are behind a paywall: NOT FOUND.
- Article: "How to Fit 8 Action Buttons in a Table Row", UX Movement Substack, published 2025-01-28 (fetched, paid). Visible text: "Imagine there are eight action buttons for each table row. Reading the labels and choosing a specific action will take much time and cognitive effort." and "This design is the wrong way to display multiple table actions." and "If all you're doing is arranging the action buttons horizontally, your UX will suffer." Icon, overflow and tooltip rules: NOT VISIBLE.
- Secondary (search snippets, not opened): SAP Fiori, same-importance actions go under the overflow button; Singapore Government Design System, keep the most-used row action visible, put infrequent actions behind overflow; Wix pattern, "More actions" label with tooltip.
- Archeus rows (clients/app/src and claude_sessions/web/app.js). Visible inline actions per row, counted in source (state-dependent, not rendered):
  1. Work.tsx:62-80, mission row menu (overflow-style dialog): Open, PinButton, MissionActions (Pause, Resume, Stop and one more, MissionActions at Mission.tsx). Up to about 6 entries in the menu, none inline.
  2. Mission.tsx:992-1000, execution row header: Stop (for STARTING, RUNNING, PAUSING, HANDING_OFF) and Hand off (RUNNING). Max 2 visible.
  3. World.tsx:277-290, knowledge row: Confirm and Reject (CANDIDATE), Retract (CONFIRMED). Max 2 visible per state.
  4. Control.tsx:658-670, session actions: Resume, Close. Max 2.
  5. claude_sessions/web/app.js ~2469: session-row "Hand off" beside Fork (comment at app.js:3493 says it sits beside Fork). Other session-row actions not counted.
  6. Accounts and plugins rows in claude_sessions/web/app.js (around 4086, 4143): NOT CHECKED beyond the grep.
  Result: no inline row with more than 3 visible actions in the checked set. The only over-3 case is the overflow menu in item 1, which is already overflow.
- Tooltip rule: grep for "tooltip alone" / "tooltip is not enough" in .collab and docs returned nothing. The rule quoted in the coordinator message was NOT FOUND in those paths. The aria-label-plus-menu-text rule therefore cannot be cited from the files I read.
Proposed card: RS-8 (V1.x, S): tooltip-only labels audit: list every icon-only row action; each gets aria-label and visible text in its menu. Acceptance: grep shows no icon-only row action without aria-label; the menu carries the same text.
Owner question Q-RS7: Where is the documentation rule "a tooltip alone is not enough"? Options: (A) It is not written; add it to the docs rule (Recommended). (B) It lives in a file I did not read: point me to it. (C) Drop it.

### Updated Not checked
- Items 3-6: i-have-adhd stars and last update (repo page did not show the count); Ariakit docs beyond homepage; Scale UI and Bluesky fork snippets (not opened); UX Movement paid text; full SAP, Singapore and Wix text; the video's 50-60x test; the Lauren Tan post engagement count; accounts and plugins rows in app.js; per-chip icon check.

TIME-RECORD (items 3-6): phase=A1 card=rs-skills-add worker=haiku kind=research est=l0.8/m1.2/h2.0 active=0.7
