# PV-41 design note: tool output kept out of context

Date: 2026-12-12. Status: DESIGN (read-only, no code changed, no tests run). Staging commit read: cad9e48c3 (`git rev-parse --short HEAD` in the staging worktree). Row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-41 (line 524, V1.x, after PV-9, class R, status "parked (after PV-9)"). Source of the row: `docs/research/2026-12-reel-claims-check.md` item 8 (Q165).

Estimate before work (given before reading): low 2 h / likely 3.5 h / high 6 h. Active time at the end (self-measured, approximate): about 0.5 h.

Every `file:line` below was opened at cad9e48c3 unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

---

## Owner decisions (2026-12-12)

None recorded for PV-41 in the files read. Q165 (item 8) is the source decision: "our own bounded-slice plus search design, measured under PV-9 first, no context-mode code" (`docs/research/2026-12-reel-claims-check.md:228`). That is the basis used here. Q-TQ-a to c in section 5 are still open.

## 0. Restated goal (own words)

Today a tool call's output can be large, and nothing in Archeus keeps it. The idea: keep the full output of each tool call in a local, searchable store owned by Archeus. The agent gets a short, bounded slice in its context and a way to search for the rest. Nothing is cut silently: every cut carries a marker and a byte count. The design is parked until the PV-9 measurement says that truncation costs answer quality. Archeus does not copy the context-mode code (Elastic License 2.0, `docs/research/2026-12-reel-claims-check.md:18`).

## 1. Rows that have no design note naming their PV id (context for the pick)

Method: `grep -l "PV-<n>\b"` over `docs/research/*.md`, then the first five lines of each hit checked for the id. Rows of class R or of a design kind (not yet authorised for production). Note: PV-32 has a research note (`docs/research/2026-12-v2-pet-companion-research.md`) that does not name PV-32 in its first lines, so it counts as "no note" under this rule.

| Id | Title (short) | Class / phase | Why no note names it |
|---|---|---|---|
| PV-30 | Roadmap tools over the Archeus MCP surface | V2, post-V1 MCP admission | cited only in `2026-12-v2-doc-audit-r62.md`; waits on PV-17 (has note) |
| PV-31 | Assistant explains a mission roadmap | V2, after V2-A2 | cited in the scan and pet notes; no note of its own |
| PV-32 | Mission Pet companion window | V2, V2-A3c, research | the research note is titled "V2 Pet" and does not name the row |
| PV-34 | Acceptance status writable only by the checker | V1.x | cited nowhere in `docs/research` except the reel check; design, no note |
| PV-35 | Evaluator turn bound and exit-2 completion gate | V1.x | cited in the videos and reel notes; no note |
| PV-36 | Peer-message rule for agent-to-agent text | V1.x | cited once, in the videos note; no note |
| PV-38 | Fan-out replay and run budget | V1.x | cited once, in the videos note; no note |
| PV-40 | Orchestration eval set | class R, V1.x | cited in three notes; no note of its own |
| PV-41 | Tool output kept out of context | class R, V1.x, after PV-9 | cited in the reel and videos notes; no note |

PV-22 (Claude Code tool removal) has no note either, but it is a build row for P20, not a research or design row, so it is out of scope.

## 2. Pick and reason

PV-41. By cross-reference count it is the most-cited of the no-note rows: five references in two research files (`docs/research/2026-12-reel-claims-check.md` and `docs/research/2026-12-agent-workflow-videos.md`; see `grep -o "PV-41\b" docs/research/*.md`). PV-40 is next, with four references in three files, so the pick rests on PV-41 being the more-cited of the two, not on a large margin. It is also the one that the V1.x context work leans on: PV-9 (has a note, `docs/research/2026-12-pv9-truncation-sites-note.md`) says the context-size warning threshold comes from measurements, and PV-41 is the design that follows them (`docs/research/2026-12-agent-workflow-videos.md:9`, Q175).

Honest limit: the V1.x card index (`docs/research/2026-12-v1x-card-index.md`) does not name PV-41, PV-30, PV-31, PV-32, PV-34 to PV-36, PV-38 or PV-40. The most-cited PV ids in that index are PV-29 (has a note), PV-39 (has a note), PV-44, PV-37 and PV-33 (all have notes). So "most depended on" here means most cross-referenced in research, not most cited by index cards. This is stated as a finding, not a proof of dependency.

## 3. What the code has today

- **The Claude Code adapter reads tool results and keeps none of their content.** On a `user` line with a `tool_result` block it stores only `is_error` and `tool_use_id`: `archeus/harnesses/claude_code/adapter.py:115-117`. The output text is dropped there.
- **Tool calls are recorded by name and input only.** `archeus/harnesses/claude_code/adapter.py:106` stores `name`, `input`, `id`, `lane`. The manager pairs `tool` and `tool_result` events by id for timing and open-call state only: `archeus/core/execution/manager.py:764-767` and `:858-862`. No output text is written to a store.
- **The one place a result text is kept is capped at 2000 characters, silently.** `archeus/harnesses/claude_code/adapter.py:127` sets `'summary': text[:2000]` for the final `result` event (the hand-back, not tool output). No cut marker is added.
- **Hooks: only PreToolUse and PreCompact are installed.** `archeus/harnesses/claude_code/adapter.py:193` (`PreToolUse`, matcher `*`) and `:195` (`PreCompact`). No `PostToolUse` is written anywhere in `archeus` or `claude_sessions` (grep for `PostToolUse` finds only comments in `archeus/harnesses/claude_code/adapter.py` and none elsewhere, at cad9e48c3). The PreToolUse hook is the policy gate (`archeus/harnesses/hook.py`), and it runs before the call, so it cannot see the output.
- **Harnesses in this tree:** `archeus/harnesses/` holds `claude_code/`, `fake.py`, `fake_agent.py` and the base. No Codex or other real harness adapter is present (INFERRED from the directory listing; not grepped across the whole repo).
- **Context pressure:** the executions code has a PreCompact backstop signal (`archeus/core/execution/pressure.py:15`, `:44`), and it is "not a measured ratio" by its own comment. So there is no size-based signal today.
- **Existing truncation sites** (what PV-9 inventories) are listed in `docs/research/2026-12-pv9-truncation-sites-note.md`. That note is the place to find the cut points, and this note does not repeat them.

## 4. The gap, and what "per harness" can and cannot mean

- Archeus does not see the tool output text at all for Claude Code. The adapter throws it away at `adapter.py:116`. So "keep the full output" needs a new capture point, not a change to an existing store.
- Two capture points exist in principle:
  - **(a) The harness transcript.** Claude Code writes the session transcript to disk with the tool results. NOT-PROVEN in this session: the file path, the format and whether it holds the full output were not opened or measured. Using it would tie Archeus to an undocumented file layout.
  - **(b) A `PostToolUse` hook** that receives the output and writes it to the Archeus store. Claude Code does document `PostToolUse` as a hook event (INFERRED from general knowledge; not checked against docs in this session). Whether it can change what the model sees for built-in tools (Bash, Read) is NOT-PROVEN. Without that, the hook can only copy the output, which does not shrink the context.
- So the design can promise **capture and search** for Claude Code with (a) or (b). It cannot promise **reduced context** until a measurement shows the agent gets a smaller output back. That is a claim to measure, not to assume.
- Per-harness table (what can be intercepted): Claude Code, via PreToolUse (no output), PostToolUse (copy: NOT-PROVEN as a copy path, untested), transcript (NOT-PROVEN). Fake harness: full output is whatever the fake emits (`archeus/harnesses/fake.py`, not read in full). Other harnesses: none in tree.

## 5. Options with recommendation

Order of work is fixed by PV-41's own text: PV-9 numbers first, then the design. The options below are for the design step.

- **Option A (recommended): measure first, then capture only.** Card TQ-1 records the byte count and a truncation-or-not flag per tool result (no content kept) in the existing execution events. TQ-2 stores full content only when PV-9 shows truncation costs answers. Smallest change, no new store until needed. Ceiling: no context saving until TQ-2 and a PostToolUse probe (TQ-4) exist.
- **Option B: local indexed store now.** Build the store and search route first (TQ-2 before TQ-1). Gives search at once. Cost: a new store with no measured need, and a dependency on the capture point (a) or (b) that is NOT-PROVEN.
- **Option C: wait for PV-9 and do nothing else.** Zero risk, zero gain until PV-9 is unparked. Fits the row's "parked" status.

## 6. Cards (thin end-to-end slices, prefix TQ, not used by other notes)

Each card has one red test that runs the whole path.

| Card | Files | Red test (whole path) | Size | Depends on |
|---|---|---|---|---|
| TQ-1 Record byte count and cut flag per tool result | `archeus/harnesses/claude_code/adapter.py` (line 116), `archeus/core/execution/manager.py` (events at 764-767) | Feed a fake transcript line with a 50 KB tool_result through the adapter and manager; the tool event carries `bytes=51200` and no content | S | PV-9 unpark (for the numbers it feeds) |
| TQ-2 Local store of full tool output per execution with a bounded slice and a search call | new module under `archeus/core/execution/`, store on the execution record | Run a 50 KB output through the store; the returned slice is at most the agreed bound, carries a marker with the dropped byte count, and a search for a phrase inside the dropped part returns it | M | TQ-1, PV-9 numbers, Q-TQ-a answer |
| TQ-3 Search route for the agent (CLI or API, not MCP) | `archeus/api/` route, `archeus/cli/` command | Call the route with an execution id and a phrase; it returns the matching chunk and offset | S | TQ-2, Q-TQ-c answer |
| TQ-4 PostToolUse feasibility probe (copy path and whether output can be replaced) | scratch hook script only, no product code | A scratch run on a fake task shows whether a PostToolUse hook receives the output and whether the model sees a replaced text; record the result as PINNED or NOT-PROVEN | S (research) | Q-TQ-b answer; needs a real Claude Code run, which the heavy-process rule applies to |

Order: TQ-1 and TQ-4 first (both small, both answer the NOT-PROVEN points), then TQ-2, then TQ-3. Nothing starts before the PV-9 numbers exist.

## 7. Owner questions (with recommendations)

- **Q-TQ-a (where the full output lives).**
  1. An Archeus-owned local store per execution (Recommended): no dependency on an undocumented harness file; the cost is disk and a migration.
  2. Read the harness transcript file on demand: no copy, but ties Archeus to Claude Code's file layout, which is NOT-PROVEN.
  3. Nothing until PV-9 numbers show a need (same as Option C).
- **Q-TQ-b (when to build the store).**
  1. After PV-9 numbers show truncation costs answers, with TQ-1 and TQ-4 first (Recommended): matches PV-41's "after PV-9" and Q165's "measured under PV-9 first".
  2. Build the store now, measure later: faster to a search feature, but builds on NOT-PROVEN capture points.
- **Q-TQ-c (how the agent searches the store).**
  1. A CLI or API route the agent calls through its own tools (Recommended): no dependency on the MCP surface.
  2. An MCP tool: waits for PV-17 (post-V1, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-17 row).

## 8. Not checked

- No tests were run, no code was changed, no Claude Code run was made. This is a design read.
- The Claude Code transcript file path, format and whether it holds full tool output: not opened (NOT-PROVEN).
- Whether a `PostToolUse` hook can replace built-in tool output for the model: NOT-PROVEN. Needs TQ-4.
- Claude Code's hook documentation was not fetched in this session; the `PostToolUse` event is from general knowledge (INFERRED).
- `archeus/harnesses/fake.py` and `fake_agent.py` were not read in full.
- Not grepped across the whole repo for a Codex adapter; only the `archeus/harnesses/` listing was read.
- The PV-9 measurement itself: not run (it waits for P21 data). No numbers exist, so no byte or quality figure is quoted here.
- The 50 KB example size in the red tests is a placeholder, not a measured typical output size.
- The 2000-character cap at `adapter.py:127` is for the hand-back summary, not tool output; its effect on answers was not measured.
- Whether staging cad9e48c3 matches `main` was not verified.
