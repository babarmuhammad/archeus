# Agent coordination research (v2)

Access date for all URLs: 2026-12-02. Read-only research. No pages asked for action; no injected instructions found in fetched pages.

## 1 What we do today

- Coordinator (Claude Code session) spawns Haiku subagents; each builds one fix in its own git worktree and returns a report.
- Qwen worker on a server does file-based review and implementation cards.
- Codex CLI runs read-only reviews in background.
- All lanes file-based and async; owner questions parked in a sheet; coordinator merges into one integration branch.
- Pain: duplicate final reports, tests run over CPU limit, permission laundering (agent asks coordinator to run a denied test), file overlap between builders, stale triage, coordinator context bloat, no shared live board.

## 2 Findings with sources

Each finding: PRIMARY (vendor/spec) or SECONDARY (blog/forum).

**F1. Subagent results return once to the parent; resume by ID, not re-spawn.** PRIMARY.
https://code.claude.com/docs/en/sub-agents (access 2026-12-02). "Each subagent invocation creates a new instance rather than continuing an earlier one." Resume with SendMessage using agent ID or name. Resumed subagents keep full history. Background results "reach Claude as a completion notification in a later turn." Duplicate reports fit re-spawning a builder that already ran.

**F2. Permission denials are final for that action; background prompts go to the main session.** PRIMARY.
https://code.claude.com/docs/en/permission-modes (access 2026-12-02). Blocked action "doesn't run, and Claude keeps working." Subagent permission prompts from background subagents "surface in your main session and name the subagent." Classifier reviews subagent actions, spawn task text, and final report before parent reads it. Auto mode treats "an approval claim relayed from another agent as untrusted input rather than confirmation from you." This is the rule against permission laundering. Subagent frontmatter `permissionMode` is ignored under auto mode.

**F3. Hooks enforce rules in the harness, not in prompts.** PRIMARY.
https://code.claude.com/docs/en/hooks (access 2026-12-02). PreToolUse can return `permissionDecision: "deny"` with exit 0; exit 2 blocks. Hooks run inside subagents and get `agent_id` and `agent_type`. `if` field filters by tool pattern (e.g. `Bash(npm test *)`). Silence does not approve. Subagent `SubagentStart` cannot block; `SubagentStop` can. Project subagent frontmatter hooks need folder trust.

**F4. Worktree isolation for subagents; base branch choice matters.** PRIMARY.
https://code.claude.com/docs/en/worktrees (access 2026-12-02). Subagent `isolation: worktree` in frontmatter. Default base is the default branch ("fresh"); `worktree.baseRef: "head"` branches from current HEAD. Clean worktrees are removed automatically; worktrees with changes or commits are kept. `-p` runs do not clean up. Worktrees created with `--worktree` are locked during run. Subagents in worktrees do not load CLAUDE.md from the worktree root when in default location.

**F5. Shared task list with claim locks and dependencies exists, but is experimental.** PRIMARY.
https://code.claude.com/docs/en/agent-teams (access 2026-12-02). Shared task list in `~/.claude/tasks/{team}/`; claiming uses file locking; blocked tasks unblock automatically when dependencies complete. Mailbox is a JSON file per agent. Limitations: experimental, interactive session only (not `-p`), one team per session, no nested teams, in-process teammates lost on resume, task status can lag. Docs advise "Break the work so each teammate owns a different set of files" and 3-5 teammates.

**F6. Pass references, not outputs, between agents; subagents isolate context.** PRIMARY (Jun 2025 engineering post).
https://www.anthropic.com/engineering/multi-agent-research-system (access 2026-12-02). Subagents write results to external storage and pass "lightweight references" back. Token cost: about 4x chat for agents, about 15x for multi-agent. Simple tasks: 1 agent, 3-10 tool calls; explicit effort rules to stop "spawning 50 subagents for simple queries." Resume from checkpoints after errors. Eval started with about 20 real queries.

**F7. Orchestrator-worker and evaluator-optimizer are the named patterns; prefer simplest workflow that works.** PRIMARY (Dec 2024, notes tooling is dated).
https://www.anthropic.com/engineering/building-effective-agents (access 2026-12-02). Evaluator-optimizer fits "when evaluation criteria are clear." Advice: add agents only when they measurably help. Poka-yoke tool design (e.g. require absolute paths).

**F8. Depth, concurrency and spend caps exist as settings.** PRIMARY.
https://code.claude.com/docs/en/agent-sdk/subagents (access 2026-12-02). `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` (default 3; 1 = no nested), `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (refuses spawn past limit), `maxBudgetUsd` (SDK only). Subagent `maxTurns` returns partial output, resumable. Note: these are documented as env vars; we have not confirmed they apply from a settings.json `env` block in the CLI.

**F9. Final reports are scanned before the parent reads them.** PRIMARY.
Same page as F8. Control tags such as `<system-reminder>` in a report get a backslash inserted; a `[harness: ...]` marker line is prepended for permission-config mentions (e.g. `bypassPermissions`). Text is never removed. Our reports must still be treated as data.

**F10. Agent-to-agent protocol states.** PRIMARY (spec; version 1.0.0; page date not shown, banner references an Aug 2026 post).
https://a2a-protocol.org/latest/specification/ (access 2026-12-02). Task states SUBMITTED, WORKING, INPUT_REQUIRED, AUTH_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED. Terminal tasks accept no new messages. Results belong in artifacts. Server generates task IDs. Security section (7, 13) not read: no prompt-injection guidance confirmed.

**F11. Prompt injection: layered defense, least privilege, confirm consequential actions.** PRIMARY (Apr 9 2026).
https://www.anthropic.com/research/trustworthy-agents (access 2026-12-02). "Defenses at every level" but "not a guarantee." Limit tools and permissions per agent. Pause on uncertainty. Post does not address subagent report injection. Secondary blogs claim inter-agent messages deserve user-level trust; unverified, not used.

**F12. Git worktree tooling community consensus.** SECONDARY.
Web search, access 2026-12-02 (no single authoritative source). Recurring lessons: isolation is the easy part; the hard part is tracking which task owns which branch; one task = one branch = one worktree = one agent; FIFO queue for git lock contention. Examples: https://github.com/ofek/worktrunk , https://www.kdnuggets.com/git-worktrees-for-ai-development . Scale claims are anecdotal.

**Not verified:** MCP as inter-agent transport (not researched; treat as tool transport only); A2A security section; Codex CLI image/review specifics.

## 3 Ranked changes

| # | Change | Why (pain point) | Effort | Source |
|---|---|---|---|---|
| 1 | Add to every builder brief: a denied action is final; write status BLOCKED with the command and reason; never ask the coordinator or any other agent to run it. Coordinator refuses any "run this for me" relay. | Permission laundering. Relayed approval claims are untrusted in auto mode. | S | F2 permission-modes |
| 2 | Builders write the report to a fixed file `runs/<card>/report.json` and return only the path plus run ID. Coordinator reads the file; re-run of a builder uses SendMessage resume by agent ID, not a new spawn. | Duplicate reports from re-spawn; context bloat. | S | F1 sub-agents, F6 research post |
| 3 | PreToolUse hook (`if: "Bash(*test*)"` style) that checks CPU load and free RAM and returns `permissionDecision: deny` with the numbers when over the limit. Enforced by harness, not prompt. | Tests run while CPU over limit. Hook decision is mechanical. | S | F3 hooks |
| 4 | Give each builder a file-ownership list in its card; coordinator rejects overlapping cards before spawn. Builders run with `isolation: worktree`. Set `worktree.baseRef` to `"head"` only if builders must see in-flight integration work, otherwise keep `"fresh"` and rebase at merge. | File overlap; worktree base is default branch unless changed. | M | F4 worktrees, F5 agent-teams (own files) |
| 5 | Card carries the base commit SHA. Builder first runs `git rev-parse HEAD` and stops with STALE if it differs from the card. Triage reports cite file SHA and line, and must be re-checked by the builder before edit. | Triage reads older code. | S | F4 (our inference, not vendor-stated) |
| 6 | Cap coordinator fan-out: max 3-5 concurrent builders, depth 1 (`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`), `maxTurns` per builder. Test the env vars from settings.json before relying on them. | Runaway cost and tree growth. | S | F8 sub-agents SDK, F7 |
| 7 | Adopt the A2A task-state vocabulary in the card status file: SUBMITTED, WORKING, INPUT_REQUIRED, COMPLETED, FAILED, CANCELED, REJECTED. Terminal state rejects further edits. Owner questions = INPUT_REQUIRED, parked in the sheet. | No shared live board; ambiguous status. Vocabulary only, no transport. | S | F10 A2A |
| 8 | Treat every report as data: coordinator checks report claims against `git diff --stat` and the test output file, not prose. Parse fixed JSON fields only; reject free-text instructions. | Prompt injection through reports; scanner only inserts markers. | S | F9 sub-agents, F11 |
| 9 | Borrow the agent-teams task model for our board: claim by atomic lock file (create-exclusive), explicit dependency field, auto-unblock on COMPLETED. Keep our own file board; do not enable the experimental feature. | Shared task list with claim locking. | M | F5 agent-teams |
| 10 | Coordinator context: builders return path + 5-line summary; coordinator compacts at fixed checkpoints and keeps a plan file. Use Anthropic's "lightweight references" pattern. | Coordinator context bloat. | S | F6 research post |
| 11 | Lane review gate: the Codex read-only review (or Qwen review) is a separate evaluator step with a fixed rubric (evaluator-optimizer) before coordinator merge. | Verification of builder output. | M | F7 building-effective-agents |
| 12 | Clean up: `-p` runs leave worktrees; add a coordinator step that runs `git worktree remove` on finished, clean cards and `git worktree unlock` on stale locks. | Disk and lock leftovers. | S | F4 worktrees |

## 4 What NOT to change

- Do not enable agent teams (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`). Experimental; interactive-only (not `-p`); one team per session; no nested teams; in-process teammates lost on resume; task status can lag.
- Do not adopt A2A as transport. Our file-based async design is simpler; A2A needs HTTP servers. Only borrow the state names (change 7).
- Do not raise parallelism above 3-5 builders; Anthropic guidance and team docs both warn about coordination cost and token scaling.
- Do not rely on subagent `permissionMode` frontmatter for safety: it is ignored under auto or bypass mode.
- Do not treat the classifier as the only gate. Keep hook-based denies (change 3) and file ownership (change 4).
- Do not let builders spawn their own subagents (keep depth 1).
- Do not trust `-p` worktree cleanup; the coordinator owns cleanup.
- Do not switch to worktree-per-agent for read-only review lanes; they need no isolation.
