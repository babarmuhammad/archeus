# PV-9 truncation sites and measurement plan

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `build_digest_micro` at `claude_sessions/memory.py:1952` (was :2020-2022).

Dated correction 2026-12-07 (fyq1149, base `0fc2cfc5`; old text kept below). Two V2 document cites were wrong on that base and are corrected here: the PV-9 row quoted in Scope is at `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:492` (`:486` is row 21, the OpenViking entry), and the XR-5 entry is at `:385-388` (section 4 cites `:378-381`, which is the A1 microphone text). The 14 code cites checked at random on 0fc2cfc5 hold. The thresholds stay PROPOSED and owner question Q60 stays OPEN (owner decisions index section 2.38).

Date: 2026-12-07. Card fyq1142, phase A0, kind docs. Base `6dbac609` (staging head).
Research and docs only: no product code, no tools code, no network, no counters added,
no tests run. Every cite below was read in this worktree at that base.

Scope: PV-9 says "measure context truncation; summaries only if needed"
(`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:486`). Its deliverable is a truncation
measurement report, and it waits for P21 data. This note is step 1 (inventory of where text
is cut on its way to a model prompt, a CLAUDE.md block, a hand-off, a recall answer or a
stored summary) and step 2 (what to count once P21 data exists). Nothing here changes
behaviour.

## 1. Method

Grep for slices, `truncat`, `max_chars`, `MAX_CHARS` and `_LIMIT` over `claude_sessions/`
and `archeus/` (`*.py`) gave 486 raw hits. Most are not cuts that reach a model: display
lines, log lines, ids, hashes, API window sizes, error strings. Those were dropped after a
read of the hit and its caller. The kept sites below were each traced to the text they feed.

Units: "chars" = Python string slice; "bytes" = byte slice; "tokens" = `tokens_estimate`
(`len // 4`, `claude_sessions/memory.py:1916`); "items" = list or count limit.
"Marked" = the output carries a visible cut marker (`…`, "(truncated)", "Diff cut: N bytes",
or a "+N more" count). "Silent" = no marker in the text the model or file receives.

## 2. Inventory of kept sites

### 2.1 Recall injection (UserPromptSubmit hook, every prompt)

The hook `claude_sessions/recall_hook.py:64-69` puts `r['text']` into `additionalContext`.
That is the largest fire rate of any site here: it runs on every prompt.

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| R1 | `claude_sessions/recall.py:309`, also `:331` (relations) and `:368` (episodes) | 600 tokens default (`recall.py:553` (was :538 at d3c3aaac), `:547`); the user setting `memory_budget` (`main.py:45`, `gui_api.py:2384` clamps 0 to 20000) | whole lower-ranked items are skipped when `used + cost > budget`; smaller items after them still fit | silent (the header is `PROJECT MEMORY (archeus) — task-relevant subset:`, not a count) | recall_hook additionalContext; also `main.py:46` and the ask path `memory.py:2089` (1800 tokens) |
| R2 | `claude_sessions/recall.py:553`, `:557`, `:561` | 24 seeds; 8 seeds for hop 1; 4 seeds for hop 2 (items) | candidates dropped before the budget loop | silent | the same ranked list as R1 |
| R3 | `claude_sessions/recall.py:347` and `:351` | episode files `[:3]` (items); `last_error` `[:60]` (chars, head) | the tail of an error message in a past-session line | silent | "past sessions" section of R1 |
| R4 | `claude_sessions/recall.py:300` | `source_files[:2]` (items) | extra file names on an entity line | silent | R1 entity lines |
| R5 | `claude_sessions/recall.py:643`, `:678` | `build_digest_micro` at 250 tokens (see 2.2) | digest lines | see 2.2 | recall digest text |

### 2.2 Always-loaded memory digest (CLAUDE.md ARCHEUS:MEMORY block)

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| D1 | `claude_sessions/memory.py:2020-2022` in `build_digest_micro` (`:1946`) | 250 tokens (`max_tokens=250`, `:1946`) | the loop pops whole lines from the second-last position until the digest fits; the pointer line (last) is kept | silent | `write_memory_block` (`memory.py:2070`, `claude_md.py:192`) into every instructions file; also R5 |
| D2 | `claude_sessions/memory.py:1974` (`_clip(summ, 150)`) and `:1995` (`_clip(…, 95)`) | 150 and 95 chars, word boundary (`_clip` at `:1920`) | tail of a repo one-liner and of a lesson summary | marked (`…`) | D1 |
| D3 | `claude_sessions/memory.py:1976-1978` | `names[:6]` (items) | module names | marked (`(+N)`) | D1 |
| D4 | `claude_sessions/memory.py:1760` (`_rollup_summaries`) | 220 chars per repo rollup | tail of the joined module summaries | marked (`…`) | stored in `mem['repo_summaries']` (`memory.py:1488`), read by D2 |

### 2.3 CLAUDE.md blocks written by `claude_md.py` and `loops.py`

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| C1 | `claude_sessions/claude_md.py:1044-1045` | `user_msgs[:5]` per session (items); `redact(msg)[:150]` (chars, head). `get_session_rich_summary` keeps at most 15 (`sessions.py:335`) | tail of each user message; messages 6 and later | silent | "SESSION HISTORY" in `_build_ai_context` (`claude_md.py:943`), the AI block of CLAUDE.md |
| C2 | `claude_sessions/claude_md.py:1027` | 10 jsonl files, newest first (items) | older sessions | silent | C1 |
| C3 | `claude_sessions/claude_md.py:476` | preview `[:120]` (chars, head) | tail of a session preview | silent | session list line in the CLAUDE.md block |
| C4 | `claude_sessions/claude_md.py:583` and `:1014` | root listing `[:25]`; linked-path listing `[:30]` (items) | further directory entries | silent | "Root structure" block and linked-path lines |
| C5 | `claude_sessions/loops.py:698` | `_flat(text)[:220]` (chars, head); `JOURNAL_IN_MD = 5` (`loops.py:71`) entries (items) | tail of a run's outcome text; older runs | silent | ARCHEUS:LOOP block (`loops.py:678`, `write_journal_block`), read on every turn |
| C6 | `claude_sessions/loops.py:579`, `:580`, `:584`, `:585` | `last_result[:400]`, `last_error[:200]`, journal `text[:300]`; `MAX_JOURNAL = 20` (`:70`) | stored run outcome and journal entries | silent | the source of C5 |

### 2.4 Prompts to a model (Claude calls)

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| P1 | `claude_sessions/loops.py:650` | `text[:25000]` chars (head) | tail of a `loop.md` file | silent | the prompt of a scheduled loop run (comment says it mirrors Claude Code's 25 KB rule) |
| P2 | `claude_sessions/review.py:82` | CLAUDE.md `[:8000]` chars (head) | rest of the project's CLAUDE.md | silent | "PROJECT RULES" block of the review prompt (`gather_guidance`, called at `review.py:202`) |
| P3 | `claude_sessions/review.py:93` | lessons `[:20]` (items) | older approved lessons | silent | "LEARNED LESSONS" block (same prompt) |
| P4 | `claude_sessions/review.py:25`, `:44` | `MAX_DIFF_CHARS = 60000` (chars, head after a `proc.git` byte cap) | rest of the diff | silent (no marker in `review.py`) | the review diff (`get_diff`, `review.py:195`) |
| P5 | `claude_sessions/brief.py:276-278` | entities `[:40]` (items); name, module, summary `[:150]` (chars) | summaries and modules beyond the limit | silent | `scan_prompt` (`brief.py:266`), the "work list" prompt |
| P6 | `claude_sessions/brief.py:279-281` | lesson summary `[:180]`; joined lessons `[:2000]` (chars, can split a line) | lessons beyond 2000 chars | silent | P5 |
| P7 | `claude_sessions/brief.py:282` | diffstat `[:1500]` (chars, head) | rest of the stat | silent | P5 |
| P8 | `claude_sessions/lessons.py:85-90` (`_transcript_tail`) | `TAIL_MSGS = 30` (`:23`) messages (items); each `redact(text)[:2000]` (chars, `:88`); `TAIL_CHARS = 30000` (`:24`) total, newest first, loop breaks at `:89-90` | older messages dropped whole; tail of long messages | silent | lesson-extraction prompt |
| P9 | `archeus/core/knowledge/passes.py:187`, `:190`, `:191`, `:212`, `:222` | `PROMPT_MODULES = 80` (`:81`) items per list | module dirs, import links, deps, context items, known items beyond 80 | silent | the knowledge pass facts (`_facts`, `:183`) and `_context_lines` / `_known_lines` |
| P10 | `archeus/core/knowledge/passes.py:226` | `KNOWN_CHARS = 300` (`:83`) chars per known item (head) | rest of each known item's text | silent | `_known_lines` (consolidation check) |
| P11 | `archeus/core/knowledge/passes.py:348-349` | `FINDING_CHARS = 300` (`:85`) per finding; `FINDINGS_MAX = 20` (`:85`) items | findings beyond 20 and tails of long findings | silent | the review-findings block of the knowledge pass |
| P12 | `archeus/core/verification/reviewer.py:58-60` | `RULES_BYTES = 4096` bytes (`:41`) of REVIEW.md (head) | rest of REVIEW.md | marked (`(truncated)` in the header, `:58-59`) | the rules section (`reviewer.rules`) of the verification prompt |
| P13 | `archeus/core/verification/reviewer.py:61-62` | `RULE_CHARS = 300` (`:41`) per lesson; `RULES_LESSONS = 10` (`:41`) last lessons (items) | older confirmed lessons; tail of long lessons | silent | P12 |
| P14 | `archeus/core/verification/reviewer.py:102` | findings `[:20]` per check (items) | findings beyond 20 | silent | "advisory" lines of the verification prompt |
| P15 | `archeus/core/verification/reviewer.py:105` | agent CLAIM summary `[:500]` (chars, head) | tail of the claim | silent | "CLAIM by the agent" line |
| P16 | `archeus/core/verification/reviewer.py:117` | mission diff rows `[:80]` (items) | changed files beyond 80 | silent | "Changes on the mission branch" block |
| P17 | `archeus/core/verification/evidence.py:352` (`_DIFF_BYTES = 4 MiB`, `:225`) | 4 MiB of diff, cut at a line boundary | rest of the test-weakening diff | marked ("Diff cut: N bytes omitted", `:359-362`) | weakening findings, read by P14 through the check record |
| P18 | `archeus/core/verification/evidence.py:368` (`_FINDINGS_KEPT = 50`, `:221`; `_REPORT_BYTES = 16 KiB`, `:224`) | 50 findings; 16 KiB report | findings beyond the report size | marked ("Report cut: N finding(s) omitted") | P14 |
| P19 | `archeus/core/verification/evidence.py:264` (`_LINE_MAX = 2000`, `:222`) | diff lines longer than 2000 chars are skipped | the long line; counted in `cur['skipped']` | not verified: the counter was not traced to the output | P17 |
| P20 | `archeus/core/context/assemble.py:247` (`RECENT_TURNS = 12`, `:40`) | last 12 earlier turns (items), full text kept | older turns dropped | silent | interpreter context (L0 candidates, `assemble.py:251-256`) |
| P21 | `archeus/core/context/assemble.py:407` | `matched[:8]` terms (items) | further matched terms in a reason string | silent | candidate `reason`, shown to the model through `_context_lines` (P9) |

### 2.5 Hand-offs and files Claude Code reads

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| H1 | `claude_sessions/context_inject.py:102` | title `[:120]` (chars) | tail of the title only | silent | header of the hand-off file. The transcript body is not cut (`:107-111` writes every message) |
| H2 | `claude_sessions/memrules.py:121` (`RULE_SUMMARY_MAX = 200`, `:23`) | 200 chars of a rule heading | tail of the heading | silent | path-scoped rule file read by Claude Code |
| H3 | `claude_sessions/outputstyles.py:123-131` (`_MAX_STYLE_CHARS = 256 KiB`, `:117`) | 256 KiB read cap, head | rest of the style file | flag only: `truncated: true` in the store (`:130`, `:146`); edits refused (`:332-334`); not in the text | Claude Code output style (system prompt) |
| H4 | `claude_sessions/agents.py:1115` (`parse_sharpened`, `:1104`) | description `[:400]` (chars) | tail of a subagent description | silent | agent definition written from `gui_api.py:3817` |

### 2.6 Stored summaries (feed recall and CLAUDE.md later)

| # | file:line | limit (unit) | what is cut | marked | ends up in |
|---|---|---|---|---|---|
| S1 | `claude_sessions/worklog.py:241-245` | text `[:4000]` (chars); summary `[:120]` with `…` after 117 chars | tail of the episode summary | marked (`…`) | stored episode; read by R1 episode lines |
| S2 | `claude_sessions/worklog.py:240` | `last_error[:120]` (chars) | tail of the error | silent | stored episode; R3 cuts it further to 60 |
| S3 | `claude_sessions/worklog.py:228`, `:231`, `:245` | file names `[:300]` chars; 200 of more than 400 kept; `[:20]` items | files beyond 20 | silent | episode `files` |
| S4 | `claude_sessions/worklog.py:51`, `:81` (`CAP = 50`, `:26`) | 50 episodes (items) | oldest episodes | silent | worklog file read by R1 |
| S5 | `claude_sessions/lessons.py:152-156` | title `[:80]`, summary `[:300]` (chars); files `[:4]` (items), each `[:512]` | tail of lesson text; extra files | silent | stored lessons; R1 renders them as "!" lines |

### 2.7 Dropped (display, log or diagnostic only)

Checked and not counted: `archeus/core/application/conversation.py:344`, `:822`, `:1116-1125`
(reply text to the user); `archeus/core/application/trace.py:47` (`_TEXT = 500`, trace view);
`archeus/core/application/graph.py:421-441`, `:599` (`EDGE_MAX`, graph view);
`archeus/core/execution/output.py:15-55` (`MAX_EVENTS`, `MAX_BYTES`, UI event window);
`archeus/core/execution/canonical.py:285-343` (stored command digest, not a summary);
`claude_sessions/gui_api.py:3234` (preview), `:3360` (`automode.summarise`, UI only);
`claude_sessions/automode.py:204-220` (denial log; `summarise` is UI only);
`archeus/core/calls.py:160-162` (diagnostic reason of an invalid call);
`claude_sessions/llmcall.py:145` (error text); `claude_sessions/claude_md.py:1518`
(error text); `claude_sessions/context_inject.py:160` (picker label);
`claude_sessions/transcript.py:218`, `:233` (slug and title); `claude_sessions/skillscan.py`
(scanner read cap and excerpt display, `:51-53`, `:483`, `:650`); the TUI and GUI files
(`archeus/cli/tui/*`, `claude_sessions/ui.py`, `session_menu.py`, `gui.py`, `gui_qt.py`)
(display); `archeus/api/schemas.py` (`truncated` flags on API responses, not text cuts).

Not traced to a prompt in this pass (listed so PV-9 does not assume they were checked):
`claude_sessions/agentnudge_hook.py:96-100` (`_NAME_MAX = 60`, `_MAX_SUGGEST = 2`): the
output channel of the hook was not read; `claude_sessions/memory.py:883-896`
(`MODULE_MAX_FILES = 24`, representative files per module): the callers were not followed;
`claude_sessions/memory.py:1627` (`_INVALID_CAP = 40`, consolidation list).

## 3. Measurement plan (for P21 data)

No counter is added. Where each one could sit without changing behaviour is given below. A
counter writes to a log or a sidecar, never to the prompt text.

Global rule: a cut is counted at the point where it happens, and the record holds the source
size, the kept size and the unit. A later check then reads "fired", "dropped how much" and
"asked for later" from the same record.

| sites | what to count | where the counter sits (no behaviour change) | threshold (PROPOSED) |
|---|---|---|---|
| R1, R2, R5, D1 (fit and pop loops) | per injection: candidates, admitted, skipped (count and tokens); per digest write: lines popped | `recall.render_context` already returns `included_out` (`recall.py:579`); the caller can compare with the candidate count. D1: the pop loop (`memory.py:2020`) can count pops in a local variable and log them | build a summary only if at least 20 % of injections skip an item, and at least 10 % of skipped items are asked for within the same session (a follow-up `archeus recall` or a repeat query). Reason: below 20 % the 600-token budget rarely binds, and a 10 % re-ask rate shows the skipped facts were wanted |
| P2, P4, C1, C3, C5, P1, P5-P7 (head cuts to prompts and CLAUDE.md) | per call: source length, kept length, cut yes or no | at the slice expression, a `len()` before and after, logged in the caller that already logs the prompt | build a summary only if the cut fires in at least 5 % of runs and the median dropped part is at least 30 % of the source. Reason: a 5 % fire rate is rare enough that a truncation marker is cheaper, and 30 % dropped means a summary would keep material the head cut loses |
| P8 (lesson tail) | per session: messages seen, messages kept, whether `TAIL_CHARS` broke the loop | at the `break` (`lessons.py:89-90`) | build a summary only if the break fires for at least 25 % of sessions with a lesson candidate. Reason: the lesson pass reads the newest 30 k chars; a summary matters only when the older part often holds lessons |
| P9, P14, P16 (item caps) | per call: list length before the cap | at the `[:N]` expression (length logged before slicing) | raise the cap or sort better before a summary if the cap fires in at least 10 % of calls. Reason: a count cap is a ranking choice, not a text loss, so a summary is the wrong fix |
| P12, P13, P17, P18 (already marked) | count of "(truncated)" and "Diff cut" markers in stored prompts | read the stored prompt or record (no new code) | none: these are already marked, so the count is for information only |
| P20 (RECENT_TURNS) | per interpretation: turns in the conversation, turns kept | at the list slice (`assemble.py:247`) | build a summary only if at least 10 % of interpretations come from a conversation with more than 12 earlier turns and the owner asks for older context. Reason: the interpreter reads the last 12 turns; older turns need a summary only if their facts are needed |
| S1-S5 (stored summaries) | count of summaries that hit the cut, and reads of the stored summary in recall | at the write (`worklog.py:241-245`, `lessons.py:152`) | none for now: the stored text is short, and the summary is already a summary |

Two follow-ups for the owner question below: (1) whether a summary is built only after the
fit rate is measured (R1 threshold above) and (2) whether marking is wanted for the silent
head cuts (a text change, not a measurement).

## 4. What this note does not decide

- The thresholds above are PROPOSED. The owner ratifies them (owner question Q60 in
  `D:\Archeus\.collab\runs\owner-questions-r55.md`).
- No summary feature is designed here. XR-5 stays OPEN (`ARCHEUS_V2_ASSISTANT_LAYER.md:378-381`).
- The owner decisions index (`docs/research/2026-12-v2-owner-decisions-index.md`) has no PV-9
  row; it names PV-9 only in the XR-5 row (line 40). Per the brief, no line was added there.
