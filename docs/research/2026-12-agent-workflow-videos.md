# Agent workflow videos: Saraev, Herk, Pocock, compared with Archeus (2026-12-12)

Three long videos a short reel recommended, read from captions or a transcript by a read-only research agent (User-Agent `rs-videos/0.1`). Each practice is compared with the Archeus records and marked ALREADY, PARTLY or NEW.

## Owner decisions (2026-12-12, in session)

- Q173: a mission intake interview (one question at a time, each with a recommended answer) is stored as a Core record of the mission in V1.x; the conversational UI comes with V2. Row PV-47.
- Q174: the coordinator approves a worker's plan against its card before the first edit; the owner is asked only when the plan changes the scope. Row PV-48.
- Q175: the context-size warning threshold comes from the PV-9 measurements, not from the 100K tokens quoted in the videos.
- Q176: rows PV-44, PV-46, PV-47 and PV-48 go into the V1.x phase after V1 (the V1 date does not move).
- Q177: thin end-to-end slices, the away-safe flag, save-and-confirm stop, decision and next-step hand-back fields, side questions and a backup harness are acceptance lines on PV-28, PV-33, PV-37, PV-39 and MR-4; the coordinator's own cards are thin slices from 2026-12-12.
- Q178: the motion items (sliding tab highlight, visible re-sort, animated undo, interruptible motion) and the row-action label audit fold into U1.
- Not adopted: "do not read the PRD, trust alignment" (Pocock, 0:35:19): it conflicts with the rule that claims are checked against the diff and the test output.

## Sources and how the text was got

| Video | Primary page | Uploader, date, length | Transcript route |
|---|---|---|---|
| 1. Nick Saraev | "I spent $31,141 and 1000+ hrs on Claude Code to Learn This", https://www.youtube.com/watch?v=45K3zHckCnQ | Nick Saraev, 2026-09-25, 1559 s (26 min) | YouTube captions: HTTP 429 twice (yt-dlp). Used the transcript page https://sozai.app/transcript/spent-31141-1000-hrs-claude-code-learning/ (its index.md, direct curl, UA rs-videos/0.1). It has a "Full Transcript" with MM:SS stamps per caption block. Third-party, AI-made, not checked against the audio. |
| 2. Nate Herk | "How to Build Claude Agent Teams Better Than 99% of People", https://www.youtube.com/watch?v=vDVSGVpB2vc | Nate Herk / AI Automation, 2026-03-23, 989 s (16.5 min) | YouTube auto-captions via yt-dlp, no cookies, UA rs-videos/0.1. Caption-timed. |
| 3. Matt Pocock | "Full Walkthrough: Workflow for AI Coding - Matt Pocock", https://www.youtube.com/watch?v=-QFHIoCo-Ko | Uploader is AI Engineer (conference workshop), 2026-04-24, 5790 s (96.5 min) | YouTube auto-captions via yt-dlp. Caption-timed. Read 0:00 to 0:36:00 in full, and windows 0:40 to 0:46, 0:49 to 0:57, 0:58 to 1:00, 1:04 to 1:06 by grep and read. |

Why these routes: `opencli youtube transcript` is tagged [cookie] and was not used. Agent Reach reports yt-dlp missing, so the reel-tools venv yt-dlp was run with `-I` and no cookies. The three video IDs were found by WebSearch.

Timestamps: `[h:mm:ss]` = caption time (Nate, Matt); `[mm:ss]` = transcript stamp (Nick).

Verdict key: ALREADY = in Archeus code, governing docs, or the coordinator's card format. PARTLY = some of it is there, or it exists only as a backlog row. NOT ADOPTED = Archeus decided against it in writing. NEW = not found in any source read. NEW (do not adopt) = the video says something the Archeus rules say not to do.

Archeus sources (short names used below):
- `.collab/CLAUDE.md` = .collab\CLAUDE.md (lanes L33-40; briefing L47-55)
- `research` = docs\research\2026-12-agent-coordination-research.md (changes table L59-70; "What NOT to change" L74-79)
- `scan` = docs\research\2026-12-agent-practice-scan-r1.md (Topic 1 L21-47; Topic 2 L49-73; top-12 L95-106; NOT list L112-116)
- `roadmap` = docs\research\2026-12-mission-roadmap-design-note.md (L31 Mission; L32 Plan; L50 V2 boundary; MR table L154-167; contract L122-130)
- `PV` = docs\architecture\ARCHEUS_V2_ASSISTANT_LAYER.md, PV rows (line numbers as in the grep "^| PV-")
- `entities` = archeus\core\domain\entities.py (line numbers as cited in `roadmap`; not re-read)

## Video 1: Nick Saraev (transcript stamps)

| # | Time | Practice (as a coordinator rule) | Verdict | Archeus evidence / gap |
|---|---|---|---|---|
| NS1 | [00:29], [01:30] | Never trust the first output; runs vary, so judge a prompt by its spread. | PARTLY | Hand-back checked against diff and test output (`.collab/CLAUDE.md` L50; PV-25 L508). No repeated-run success rate. |
| NS2 | [02:29] to [02:54] | Eval loop: fixed prompt set, about 10 runs, count passes, keep changes that raise the rate. | PARTLY | PV-40 L523 (orchestration eval, pass^k); `scan` L69 and top-12 #10 (L104). Backlog only. |
| NS3 | [03:16] | Give the model a check to revise against (screenshot, Lighthouse, test) before it finishes. | PARTLY | Red test first (`.collab/CLAUDE.md` L37); checker reads test output (L50). No explicit revise-until-green step written. |
| NS4 | [05:45] | Do not let specs and notes drift from the code; inline the current code into the brief. | PARTLY | Stale-base stop (`.collab/CLAUDE.md` L49; `research` change 5, L63). Inlining code into briefs is not a rule. |
| NS5 | [08:15] to [09:22] | Context is a budget: switch off unused MCP servers and skills; look at what loads at start. Also: prototype with MCP, then move the working part into a lean skill ([13:30] to [14:35], approx). | PARTLY | PV-41 L524 (tool output out of context); PV-9 L492 (parked); skill cost in `scan` L77. No card. |
| NS6 | [14:57] | Parallel agents on mutually exclusive scoped tasks, then one merge step. | ALREADY | Cards with no shared files; at most 3 Haiku at once (`.collab/CLAUDE.md` L37, L51). |
| NS7 | [16:50] | Start a new session from a short handoff note: done, decisions, next steps, open problems. | PARTLY | Coordinator keeps a plan file and takes path plus 5-line summaries (`research` change 10, L68). MR-4 hand-back (`roadmap` L157) has completed and missing work, blockers, remaining estimate; no "decisions" or "next steps" fields. |
| NS8 | [17:51] to [18:33] | Ask a running agent side questions without putting them in its context (/btw). | PARTLY | PV-39 L522 (needs-input lane, peek and reply). No side-question channel that leaves the worker transcript untouched. |
| NS9 | [19:54] to [20:15] | Cheap models fan out the research; a strong model makes the decision. | ALREADY | Global CLAUDE.md "Who does what" (Haiku for searches, Qwen for bulk first pass, Codex for opinions, coordinator decides); `.collab/CLAUDE.md` L24, L38. |
| NS10 | [22:44] | Keep a backup model in the same folder so an outage does not stop work. | PARTLY | Claude Code and pi session adapters exist (`roadmap` L132). No automatic switch on outage; PV-37 L520 covers quota wait-and-resume only. |
| NS11 | [11:59] to [12:30], approx | Diagnose before fixing: list the problems, change nothing, then fix only the ones you chose. | ALREADY | Triage verifies findings before cards (`.collab/CLAUDE.md` L39); one card per defect (L37). |
| NS12 | [10:24] to [11:00] | Brief the agent like a contractor: give a definition of done, not step-by-step steps. | ALREADY | Coordinator card format scope, accept, verify, review (the PV-28 row L511 names this as the coordinator's existing format); restated goal (`.collab/CLAUDE.md` L54). |
| NS13 | [24:06] to [24:27] | Write positive rules (what to do), not only prohibitions; then ask "how could you have done that faster with fewer tokens" and keep the answer in the project instructions file. | PARTLY | Project memory exists (project CLAUDE.md, auto-maintained). Report-only audit of stale CLAUDE.md files: PV-8 L491. The positive-rule learning loop is NEW. |
| NS14 | [06:32] to [07:15] | Let the model write the prompt: it asks you questions (who for, what good looks like, examples), then writes it. | NEW | No such step in the coordinator's briefing (`.collab/CLAUDE.md` L47-55). Same mechanism as MP1; folded into rank 2. |

## Video 2: Nate Herk (caption times)

| # | Time | Practice | Verdict | Archeus evidence / gap |
|---|---|---|---|---|
| NT1 | [0:01:31] to [0:02:23] | Sub-agents only report to the parent; a team has a lead, a shared task list, and teammates who message each other directly. | NOT ADOPTED | `research` L74: do not enable agent teams. The task model is borrowed without the direct messaging (change 9, L67). Peer-message rule is PV-36 L519. |
| NT2 | [0:02:10] to [0:02:23] | A QA teammate sends failing work back to the builder, in a loop. | PARTLY | Lane review gate as a separate evaluator (`research` change 11, L69). No return-to-builder loop is written. |
| NT3 | [0:05:23] to [0:05:33] | Give each teammate a goal first: it wakes with no context. | ALREADY | Restated goal (`.collab/CLAUDE.md` L54); base SHA (`research` change 5, L63). |
| NT4 | [0:05:40] to [0:06:05] | Name each role's output and recipients; no vague deliverables. | ALREADY | Coordinator card format (PV-28 L511); fixed hand-back fields (`.collab/CLAUDE.md` L50). |
| NT5 | [0:06:37] to [0:06:45] | Each agent owns specific files; overlap means overwrites. | ALREADY | `.collab/CLAUDE.md` L51; coordinator rejects overlapping cards before spawn (`research` change 4, L62). |
| NT6 | [0:06:56] to [0:07:01] | Three to five teammates, not swarms of ten or more (cost). | ALREADY | Max 3 Haiku at once (`.collab/CLAUDE.md` L37); 3 to 5 builders (`research` L75). |
| NT7 | [0:07:01] to [0:07:12] | Full context in each brief: a new agent inherits nothing. | ALREADY | Restated goal and self-contained card (`.collab/CLAUDE.md` L54; PV-28 L511). |
| NT8 | [0:12:03] to [0:13:11] | Plan approval mode: a teammate plans first and a lead approves before any edit. | PARTLY | MR-8 (`roadmap` L161) blocks tool use until the estimate is acknowledged. No plan approval before the first edit. Not in `scan`. |
| NT9 | [0:13:22] to [0:14:09] | Pitfalls: pre-approve safe tools; assign file owners; give idle agents work; use fewer agents when tokens burn; write temp files so work survives. | ALREADY | Denied action is final (`research` change 1, L59); fixed report file (change 2, L60); file owners (change 4, L62). Pre-approval is not a lever Archeus uses (Core owns permissions). |
| NT10 | [0:14:10] to [0:15:20] | Use teams only for parallel, specialised, communicating work; sequential or same-file work does not need them; cost scales with agent count; keep two to five. | ALREADY | Cap of 3 to 5 builders (`research` L75); no shared files per card (`.collab/CLAUDE.md` L37). |
| NT11 | [0:15:20] to [0:16:02] | Stop teammates by asking them to save and confirm, not by force-killing them. | PARTLY | Stop keeps committed work; steering waits for a tool boundary (`scan` L39, Copilot). No save-and-confirm request in our docs. Rollback by ref is PV-33 L516. |
| NT12 | [0:09:50] to [0:10:11] | Watch each agent in its own pane and message one of them directly. | PARTLY | PV-39 L522 (peek and reply); agent view in `scan` L29. |
| NT13 | ~[0:03:50] to [0:04:06] | Keep a local markdown copy of the vendor docs so agents read it, not the web. | PARTLY | `docs/research/external-references.md` exists (not opened). Not checked whether briefs point agents to it. |

## Video 3: Matt Pocock (caption times)

| # | Time | Practice | Verdict | Archeus evidence / gap |
|---|---|---|---|---|
| MP1 | [0:12:14] to [0:17:31]; [0:21:19] to [0:21:45] | "Grill me": before any code, the agent interviews you one question at a time, each with its recommended answer, until shared understanding. 40 to 100 questions is normal; the transcript is kept as the design asset. Feed a meeting transcript into the grill to find unstated assumptions. | NEW | Greps of `.collab/CLAUDE.md`, the V2 doc and `research` found no interview or clarify step before dispatch. Global rule 2b asks the owner about open questions only. |
| MP2 | [0:12:53] to [0:13:44] | Reject specs-to-code and vibe coding: keep a hand on the code, it is the battleground. | ALREADY | Hand-back checked against diff and test output (`.collab/CLAUDE.md` L50; PV-25 L508). |
| MP3 | [0:26:41] to [0:27:09]; [0:52:15] to [0:53:32] | Human in the loop for planning and decisions; away-from-keyboard (AFK) for implementation ("day shift, night shift"). | ALREADY | Owner questions parked while work goes on (`.collab/CLAUDE.md` L37); global rule 2; Haiku cards run unattended. |
| MP4 | [0:29:18] to [0:29:41]; [0:31:50] to [0:32:28] | Two artifacts: a destination document (what, user stories, done, testing decisions) and a journey document (the split into tasks). | ALREADY | Mission requirements and success criteria (`entities` L886, L906; `roadmap` L31); Plan with tasks (`entities` L1004, L1107); hand-back pytest lines (`.collab/CLAUDE.md` L50). |
| MP5 | [0:33:17] to [0:33:33] | Name the modules the change will touch before writing the spec. | ALREADY | File-ownership list in each card (`research` change 4, L62). |
| MP6 | [0:17:39] to [0:18:33] | Exploration in a sub-agent with its own context; only the summary returns. | ALREADY | Pass references, not outputs (`research` F6, L32; change 10, L68). |
| MP7 | [0:23:52] to [0:24:32] | Own the planning stack; do not depend on an opaque framework. | ALREADY | V2 boundary: no second router, memory, approval path or agent loop (`roadmap` L50; V2 doc L22-29). |
| MP8 | [0:35:19] to [0:35:56] | Do not read the generated PRD line by line; trust the alignment and the summaries. | NEW (do not adopt) | Conflicts with `.collab/CLAUDE.md` L50 and PV-25 L508: claims are checked against diff and test output, never prose. |
| MP9 | [0:10:08] to [0:10:50]; [0:06:27] to [0:08:42] | Clear rather than compact; keep the loop toward a written end (not a blind loop); keep the system prompt tiny. | PARTLY | Workers are fresh per card (`.collab/CLAUDE.md` L37). Coordinator compacts at checkpoints (`research` change 10). Plan phases (`entities` L1004); PV-35 L518 gates completion by hook; PV-8 L491 audits CLAUDE.md. |
| MP10 | [0:04:02] to [0:04:49] | Stay in the smart zone: quality falls past about 100K tokens (about 40 percent); keep tasks small. | PARTLY | PV-9 L492 (measure truncation, parked); PV-38 L521 (per-run token ceiling). No threshold. The 100K figure is one speaker's rule: measure first. |
| MP11 | [0:40:43] to [0:41:15] | Issues carry "blocked by" fields; independent issues can be grabbed at once. | PARTLY | Dependency field and auto-unblock are PV-24 L507 (backlog); `research` change 9 (L67). |
| MP12 | [0:40:50] to [0:40:59] | Label each issue AFK (an agent may take it) or human-in-the-loop. | PARTLY | Owner-question parking splits them implicitly (`.collab/CLAUDE.md` L37). No label field on a card. |
| MP13 | [0:42:04] to [0:46:58] | Vertical slices (tracer bullets), not horizontal layers. AI codes layer by layer (database, then API, then front end) and gets no feedback until the end. Each slice should cross all layers and be visible at its end. | NEW | Cards are "independent" and file-disjoint (`.collab/CLAUDE.md` L37, L51), which pushes toward horizontal splits. No end-to-end check per card. Rank 1. |
| MP14 | [0:49:58] to [0:51:40] | Plan as a dependency graph: parallel where unblocked; numbered sequential phases allow one agent only. | PARTLY | PV-24 L507 (backlog). Current queue: one card at a time, lowest number first (`.collab/CLAUDE.md` L24). |
| MP15 | [0:54:14] to [0:56:17] | An AFK loop over the issue files: the agent gets the backlog, takes the next task, stops on a "no more tasks" sentinel. Run attended first, then sandboxed (Docker in the talk). | PARTLY | Queue with lowest-first order and a 90 min cap (`.collab/CLAUDE.md` L24). No sentinel. Sandbox is PV-20 L503 (not built; XR-13 no OS sandbox in V1). |
| MP16 | [1:05:22] to [1:06:13] | Automated self-review before QA; review in a fresh context, because a reviewer that shares the implementer's filled context is dumber. | ALREADY | Separate reviewer lanes (Codex, Qwen) (`.collab/CLAUDE.md` L38; `research` change 11, L69). |

Also seen, not counted above: "keep PRs small and self-contained" ([0:58:51] to [1:00:17]) is ALREADY (small cards, `.collab/CLAUDE.md` L37).

## Ranked list: NEW or PARTLY practices worth a card

| Rank | Practice (source) | Version / size | Extends which row | Acceptance (one line) |
|---|---|---|---|---|
| 1 | Vertical-slice card rule: a card must cross the layers it needs and show an end-to-end check (MP13). | Process now (coordinator), then V1.x / S | Extends PV-28 card format (V2 L511); `.collab/CLAUDE.md` L37 | The coordinator returns any card with no end-to-end check before dispatch; a worked example in the brief shows a slice, not a layer. |
| 2 | Mission intake interview: before a Plan exists, the agent asks the owner one question at a time, each with a recommended answer; answers are stored as Mission requirements (MP1, NS14). | Core record in V1.x; conversation UI in V2 / M | New row (proposed, not numbered) | A Plan cannot be created while an intake question is open; a test refuses plan creation until every answer is recorded on the Mission. |
| 3 | Plan approval before the first edit: the worker submits a plan, the coordinator approves it against the card, a write-class tool call before approval is denied (NT8). | V1.x / S (design add to MR-8) | Extends PV-29 MR-8 (`roadmap` L161) | Red test: a write tool call before plan approval is denied by the hook; green after approval. |
| 4 | AFK flag on a card: a card with an open owner question cannot be dispatched unattended (MP12, MP3). | V1.x / S | Extends PV-28 field gaps (V2 L511) | Test: a card with an open owner question is refused by unattended dispatch. |
| 5 | Graceful stop: stop asks the worker to save and confirm; kill only after confirm or timeout; committed work survives (NT11). | V1.x / S | Extends PV-33 (V2 L516) | Test: a stop writes the save request; after the timeout, earlier commits are still there. |
| 6 | Context budget per execution: record tokens per turn first, then set a warning from real data, not the 100K rule (MP10, NS5). | V1.x / S (measurement) | Extends PV-9 (V2 L492), with PV-41 (V2 L524) | Each execution record shows tokens per turn; no threshold is set until a measurement report exists (PV-9 acceptance). |
| 7 | Hand-back carries "decisions taken" and "next steps" fields beside completed and missing work (NS7). | V1.x / S | Extends MR-4 (`roadmap` L157) | Parser rejects a hand-back with neither field; test with both present. |
| 8 | Side-question channel to a running worker that does not enter its transcript (NS8). | V2 / M | Extends PV-39 (V2 L522) | A side question is answered from a snapshot; the worker transcript and message list are unchanged (test). |
| 9 | Positive-rule learning loop: after each rework, write the positive rule into the coordinator's brief rules; owner reviews (NS13). | Process (no version), S | None (process card in `.collab/CLAUDE.md`) | Each rework round adds at most a stated number of positive rules, each with its source card. |
| 10 | Backup harness on outage: move the next task to another harness when a harness is down (NS10). | V1.x / M | Extends PV-37 (V2 L520) | Test: a simulated outage moves the next task to the backup harness and records the switch. |

Not carded: NS1 to NS2 (already queued as PV-40; extend it with a 10-run count and before-and-after on the same cases, no new card); the self-review step (MP16); and everything marked ALREADY. MP8 is NEW (do not adopt).

## Owner questions (options first, recommendation marked)

These are written here, not asked, because a subagent cannot ask the owner.

Q1 (blocks rank 2). Should a mission get a structured intake interview before a Plan is made?
- (a) Yes: the Q&A record goes into Core in V1.x; the chat UI comes in V2. (Recommended: keeps V1.x small; the answers become the Mission requirements.)
- (b) Yes, V2 only: conversation first, no Core record.
- (c) No: the owner writes the requirements directly (today's way).

Q2 (blocks rank 3). Who approves a worker's plan before its first edit?
- (a) The coordinator approves against the card; the owner only when scope changes. (Recommended.)
- (b) The owner approves every plan.
- (c) No plan gate: only the estimate acknowledgement in MR-8 (today's design).

Q3 (sets rank 6). What sets the context warning threshold?
- (a) Measure tokens per turn on real runs first, then set it from data. (Recommended.)
- (b) Use the 100K (about 40 percent) figure from the video now.
- (c) No threshold: measure only, never warn.

## Not checked

Not checked: Matt Pocock, unread: 0:36:30 to 0:40:43, 0:57:08 to 0:58:51, 1:00:46 to 1:04:25, and 1:06:13 to the end (about 40 min in total). Those parts were only searched by keyword (issue, slice, AFK, test, review, parallel, Ralph, merge), so the practice list may be incomplete.

Not checked: Nick Saraev's transcript against the audio (third-party AI-made page; YouTube captions returned HTTP 429). Nick's timestamps are the page's stamps.

Not checked: Nate Herk's agent-team behaviour (plan approval, tmux panes, pre-approval) against Anthropic's docs; this is the speaker's account.

Not checked: the Archeus code and ADRs beyond the cited docs; `entities` line numbers come from `roadmap` and were not re-checked. `docs/research/external-references.md` was not opened.

Not checked: the numbers in the videos ("1,000 hours", "100K tokens", "93.7k tokens") were not verified.

TIME-RECORD: phase=A1 card=rs-videos worker=haiku kind=research est=2/3.5/6 active=0.2 wait=0 machine=0.1 rounds=1 outcome=done why=public captions 429 on one video, third-party transcript used; estimate far above measured wall clock
