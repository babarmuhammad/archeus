# PV-45: opt-in ADHD-friendly style for owner-facing summaries (design note)

Status: design only, no code changed. Base commit 4122005e (staging). Row: PV-45 in `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:528`. Owner answer: Q171 (recorded in `docs/research/2026-12-reel-claims-check-2.md:9`; the owner-answers file itself was not opened in this worktree).


## Owner decisions (2026-12-12, in session)

- Q188 (Q-A1): one Settings toggle, default off.
- Q189 (Q-A2): status replies and job notifications first; chat answers in a later card (SQ-2).
- Q190 (Q-A3): the plan summary stays untouched; SQ-6 is dropped.
- Q191 (Q-A5): Archeus only; Claude Code's outputStyle is not written.
- Q-A4 taken as recommended: the rules are paraphrased and the MIT skill is credited.

## Goal, restated

The owner wants an optional writing style, off by default, that makes the text Archeus shows the owner easier to act on for a reader with ADHD: the next action first, numbered steps when there are several, a time estimate, no tangents, and one next action at the end. It applies only to owner-facing summaries and status text. Agent hand-backs keep their fixed fields, and machine-parsed text is never touched. The style rules come from the MIT-licensed `ayghri/i-have-adhd` skill; this note maps them onto the real Archeus texts.

Estimate for this note: low 2 h / likely 3 h / high 5 h. Active time at write-up: about 0.6 h.

## Source of the rules

- Skill: `https://raw.githubusercontent.com/ayghri/i-have-adhd/HEAD/skills/i-have-adhd/SKILL.md`, fetched 2026-12-12 with User-Agent `rs-pv45/0.1`. Frontmatter: `license: MIT`. Persistence, "stop adhd mode" and `disable-model-invocation` are the skill's own harness features and are not used here.
- Research note `docs/research/2026-12-reel-claims-check-2.md`, section "Added items 3-6", item 3: verdict VERIFIED, the lesson "an output style for a human reader, not for agents", and the proposal RS-5 with the acceptance "switched off by default, hand-back format unchanged, test that fixed fields still parse".
- Rules used (paraphrased, credit to the MIT skill): 1 lead with the next action; 2 number multi-step work with the fewest steps; 3 end with one concrete next action; 4 suppress tangents (offer the second issue as a question); 6 give specific time estimates; 8 state errors matter-of-fact (cause and fix); 9 cap lists to five items shown; 10 no preamble, recap or closing pleasantries. Rule 5 (restate state each turn) and rule 7 (show wins) are partly covered by the status text itself. The "when to break the rules" list is kept as a principle: a rule never deletes the answer itself.
- Not used: the persistence and toggle-by-phrase mechanics, the `/i-have-adhd` invocation, and the "five facts" framing as prompt text.

## (1) Owner-facing texts that exist today, and where they are made

| # | Text | Produced at (PINNED unless marked) | Model-written? |
|---|---|---|---|
| T1 | Answer to a question in chat | `archeus/core/application/conversation.py:618-621` (`_answer` joins the claims' text with spaces and calls `_reply`); `_reply` at `conversation.py:296` | yes: the brain writes `answer` claims, see T5 |
| T2 | Status reply ("N project(s), N open mission(s): ..., N drift finding(s).") | `archeus/core/application/conversation.py:1148-1156` (`_status`); lists at most 10 missions (`live[:10]`) | no, deterministic |
| T3 | Desktop notification when a long job ends: "<label> — done" or "— failed", with a detail | `claude_sessions/notify.py:119-130` (`job_finished`), sent by `send()` at `notify.py:104` | no |
| T4 | Planner summary shown to the owner ("Plan summary, planner (model-written): ...") | written as a schema field `summary` in `archeus/core/planning/planner.py:68`, `:85` (required), `:312`; shown in `archeus/cli/tui/screens.py:786-789` and `:1336-1338` | yes, but it is a validated JSON field, so it is machine-parsed too |
| T5 | Brain prompt that asks for the claims in T1 | `archeus/core/brain/intent.py:75` (PREFIX), `:93` ("For a question, answer in claims, each citing the handles it rests on"), `:179-183` (`prompt()`); output schema `answer` at `intent.py:63-66` | prompt, not text |
| T6 | Clarification and challenge texts | `conversation.py:703` (joins requirement and conflict texts), `conversation.py:762` ("proceeding although it goes against ..."), `conversation.py:936` (`_pending_clarification`) | mixed; only the lines seen by grep were opened |
| T7 | Executions status summary (harness status) | `archeus/core/application/executions.py:364` (`fields['summary'] = reason`, "what the harness's status shows") | no, runtime |
| T8 | Agent hand-backs with fixed fields | not found by grep in `archeus/` or `claude_sessions/` at 4122005e (INFERRED: they live in the coordination docs the research note cites, "coordination research, row 8 and F9", not opened) | agent output |
| T9 | Reviewer verdict and summary | prompt built at `archeus/core/verification/reviewer.py:78`; output not opened | agent output |
| T10 | World digest and its route (`archeus/core/world/digest.py:71`, `archeus/api/routes.py:446`) | opened by grep only | deterministic, owner view not checked |

Where the owner sees these: the TUI (`archeus/cli/tui/screens.py`, lines above), the GUI client (`clients/app/src/...`, not opened), and the desktop toast (T3). The GUI rendering of T1/T2 was not checked.

## (2) Style rules mapped to each text

Key: Y = applies, N = does not apply, P = partly (applies only to the shape named).

| Rule | T1 answer | T2 status | T3 notify | T4 plan summary | T5 prompt | T6 clarification | T7, T8, T9 |
|---|---|---|---|---|---|---|---|
| 1 next action first | Y (answer first, next step after) | P (one next action line) | Y (the action, e.g. "open the job banner") | N (field is stored) | Y (instruct it) | Y (the question is the next action) | N |
| 2 numbered steps | P (only when the answer is a sequence) | N | N | N | P | N | N |
| 3 one next action at end | Y | Y | N (one line) | N | Y | Y | N |
| 4 no tangents | Y | Y | Y | N | Y | Y | N |
| 6 time estimates | P (only if the answer is about work) | N | N | P (display only) | P | N | N |
| 8 matter-of-fact errors | Y | N | Y (failed text) | N | Y | N | N |
| 9 cap to five items | Y | Y (the list is `live[:10]` today) | N | N | Y | Y | N |
| 10 no preamble, recap or closers | Y | Y | Y | N | Y | Y | N |

Consequence: a one-line status needs no numbered steps and no time estimate. T7, T8 and T9 are excluded entirely (see section 3). T4 is excluded from changes to the stored field; if shown at all, only a display-time formatter may act on it (owner question Q-A3).

## (3) The smallest design

**One setting.** `claude_sessions/config.py`, `_DEFAULT_SETTINGS` (declared at line 163, next to `notifications` at line 286), key `owner_summary_style`, values `'off'` (default) or `'adhd'`. It must be declared there: the comment at `config.py:292-296` records that `load_settings()` drops undeclared keys and the POST save would wipe them. The Settings card reads it the same way as `notifications` (`claude_sessions/gui.py:353` reads a key from the same dict).

**How it reaches the text.**
- Core already reads settings through `claude_sessions.config.load_settings` in `archeus/core/ports.py:229-231` (the `LegacyOwnCallPreference.get` pattern). The same port pattern gives Core one read of `owner_summary_style`. No copy of the value is stored in the database.
- T2 and T1 are formatted in Core: one pure function (for example `owner_style.apply(text, kind)` in `archeus/core/application/`) called at the end of `_status` (`conversation.py:1148`) and of `_reply` (`conversation.py:296`) only when the setting is `'adhd'`. Off means the text is byte-identical to today.
- T3 reads the setting in `claude_sessions/notify.py` (`job_finished`, line 119) and adds the next-action line. The notify module is in `claude_sessions/`, so it reads `load_settings()` directly.
- T1's model text: when the setting is on, `intent.prompt()` (`intent.py:179`) adds one fixed paragraph of style instruction to PREFIX for the question path only. Off means the prompt is unchanged (snapshot test).

**Hard rule: hand-backs and machine-parsed text never get the flag.** The flag is read only at the allowlisted call sites above (T1, T2, T3, and the display-only formatter for T4 if the owner allows it). It is never read by the planner (`planner.py`), by intent JSON parsing, by the reviewer (`reviewer.py`), by the executions status (`executions.py:364`), or by hand-back writers. A test asserts that with the setting on, the planner prompt, the intent JSON schema and the executions summary are byte-identical to the off run, and that the hand-back fixed fields still parse.

## (4) Cards

Each card is a thin end-to-end slice: one check runs the whole path from the setting to the owner-visible text.

| # | Card | Version/size | Files touched | Red test | Depends |
|---|---|---|---|---|---|
| SQ-1 | Declare `owner_summary_style` (default `'off'`) and apply it to the status reply end to end: setting, Core port read, `_status` formatter | V2, S (about 3 h) | `claude_sessions/config.py`, `archeus/core/ports.py`, `archeus/core/application/conversation.py`, new small formatter module, one test file | Save `'adhd'` through the settings path, then call `_status`: the reply has no next-action line; after the change it ends with one `Next:` line, and with `'off'` it equals the pre-change text | none |
| SQ-2 | Apply the style to the answer reply (T1): the one fixed style paragraph in `intent.prompt()` and `_reply` formatting, question path only | V2, M (about 3 h) | `archeus/core/brain/intent.py`, `conversation.py`, test | Run the question path through `post_message` with a fake brain returning claims: with `'adhd'` the prompt contains the style paragraph and the reply ends with one next action; with `'off'` the prompt matches the stored snapshot | SQ-1 |
| SQ-3 | Apply the style to the job notification (T3): next-action line, matter-of-fact failure text | V2, S (about 1.5 h) | `claude_sessions/notify.py`, test | Call `job_finished(label, 'error', 120)` with `'adhd'`: the message names the next action and states cause and fix; with `'off'` the `command()` argv is unchanged | SQ-1 |
| SQ-4 | Hard guard: planner, intent JSON, reviewer and executions summary never receive the flag; hand-back fixed fields still parse | V2, S (about 1.5 h) | test only, plus the allowlist check in the formatter module | With `'adhd'` on, run the planner prompt and the intent schema builder and assert byte-identical to off; parse a sample hand-back with the fixed-field parser | SQ-1, SQ-2 |
| SQ-5 | Settings card toggle, end to end through the GUI API round trip | V2, S (about 2 h) | `claude_sessions/gui.py`, GUI settings handler (not opened), client settings component (not opened), test | POST the toggle, reload settings, assert the value is kept and default is off | SQ-1 |
| SQ-6 | Display-only formatter for T4 (plan summary in the TUI), only if owner answers Q-A3 with option B | V2, S (about 1.5 h) | `archeus/cli/tui/screens.py`, test | Render a plan with a summary under `'adhd'`: stored field unchanged, display carries the next action | SQ-1, Q-A3 |

Total likely effort for SQ-1 to SQ-5: about 11 h (range 8 to 16 h), not counting owner waits.

## (5) Owner questions

- **Q-A1 (where the switch lives).** Answered by the owner 2026-12-12 (Q188): one Settings toggle, default off. Options: (A) one Settings toggle, default off, applies everywhere the owner-facing texts above are made (Recommended: matches "opt-in, off by default" with one place to read and test). (B) A per-conversation phrase ("adhd mode" / "normal mode", as in the skill), session only. (C) Both A and B. Recommendation: A; B can come later as a conversation directive.
- **Q-A2 (model-written answers).** Answered by the owner 2026-12-12 (Q189): status replies and job notifications first; chat answers in a later card (SQ-2). Options: (A) first slice only status and notifications, which are deterministic (SQ-1, SQ-3); answers (SQ-2) follow after (Recommended: smallest, no model change needed for the first check). (B) Include answers from the start, with the prompt paragraph (SQ-2 in the first batch). (C) Skip answers, keep the style to status and notifications only, permanently.
- **Q-A3 (plan summary, T4).** Answered by the owner 2026-12-12 (Q190): the plan summary stays untouched; SQ-6 is dropped. Options: (A) Leave the planner summary untouched; it is a validated field (Recommended). (B) Display-only formatter in the TUI (SQ-6), stored field unchanged. (C) Also ask the planner to write in the style: no, it breaks the machine-parsed schema, so this option is not recommended.
- **Q-A4 (licence wording).** Options: (A) Paraphrase the rules and credit the MIT skill in the design note (Recommended, what this note does). (B) Copy the rule text into the code's docstring with the MIT notice. (C) Do not use the skill at all, write our own rules from the research note. Recommendation: A. Answered by the owner 2026-12-12 (Q293): option A, paraphrase and credit the MIT skill in this note.
- **Q-A5 (Claude Code output style alternative).** Answered by the owner 2026-12-12 (Q191): Archeus only; Claude Code's outputStyle is not written. `claude_sessions/ccsettings.py` already works with Claude Code's `outputStyle` setting (`ccsettings.py:4`, `:225`). Options: (A) Archeus-only, no change to the owner's Claude Code settings (Recommended, the hand-back rule and the caveman rule stay as they are). (B) Also write an `outputStyle` into the owner's Claude Code settings, which changes Claude's own chat output. (C) Ship the skill as an installed skill instead. Recommendation: A.

## (6) Not checked

- The GUI client (`clients/app/src/...`) and the GUI settings POST handler (`claude_sessions/gui_api.py`): not opened, so the rendering of T1/T2 in the GUI and the settings save path are INFERRED.
- The hand-back format (T8) and the coordination doc row 8 / F9 cited by the research note: not opened in this worktree.
- The owner-answers file (the r60 owner answers, Q171 text): not opened; Q171 is taken from `docs/research/2026-12-reel-claims-check-2.md:9`.
- The caller of `intent.prompt()` (where the brain is invoked): not found by grep, INFERRED.
- The executions summary (T7) and reviewer output (T9) bodies, the world digest view (T10): only grep lines seen.
- No test was run; no code changed. Skill text was read raw; the star count and the fork warning from the research note were not re-checked.
- Upstream licence file was not fetched; the MIT notice is taken from the skill frontmatter only.
