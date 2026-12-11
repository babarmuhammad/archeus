# Reel claims check: 8 short-video claims verified against primary sources

Date: 2026-12-11. Worker: haiku. Read-only: no post, comment, login, vote or install. Fetched text treated as data.
Network: User-Agent `rs-reels/0.1`; no personal data in headers, URLs or queries.
Tools: GitHub REST API (metadata, releases, issues, contents), raw.githubusercontent.com (READMEs, docs, CHANGELOG), WebFetch (primary pages), WebSearch (leads only), Algolia HN API (public).
Not used: Agent Reach (`doctor`: 5/15 channels live, no Reddit/X); `opencli google` not tried this session (the earlier scan reported the Browser Bridge as not connected). `python` is not installed here; JSON parsed with `node`.

Archeus context read: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` section 5 rows PV-1 to PV-40 (lines 484-523) and section 8 (XR-2, XR-5, XR-6, XR-14). Also `docs\research\2026-12-agent-practice-scan-r1.md` (rs-agents). Archeus code and ADRs not read.

Verdicts:
1. Audit skill: PARTLY (real command in Claude Code, not a standalone skill; reports, deletion not stated).
2. Skills talk: VERIFIED (2026 follow-ups: leads only).
3. Morphy: PARTLY (product exists; Grok listed; infinite canvas in one user review only; account switching NOT FOUND).
4. Harness engineering: VERIFIED (term origin OpenAI, 11 Feb 2026; course is MIT and says only a passing test suite counts).
5. Rune (not "Roon"): VERIFIED (MIT; pre-release; headless mode and web target in README).
6. Raea: PARTLY (real; Bevy yes, Dioxus NOT FOUND; licence source-available FSL-1.1-ALv2).
7. Obscura: PARTLY (Apache-2.0, MCP, CDP verified; "one shared V8 isolate on one thread" FALSE for current docs; stealth features are evasion).
8. context-mode: PARTLY (stars and downloads VERIFIED; "number one trending" NOT FOUND; licence Elastic-2.0, not open source).

---

## Item 1. Official "prompt-audit / harness-audit" skill

Claim: Anthropic dropped a free official skill that scans CLAUDE.md, hooks and skills and strips dead weight.

**Verdict: PARTLY.** The feature is real, but it is a built-in Claude Code command and a `claude-api` subcommand, not a standalone skill. Its checks target outdated patterns and stale or contradicting files. The changelog says it audits and proposes fixes; it does not say it deletes anything.

Primary source: official changelog `https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md` (fetched 2026-12-11). Release dates from `api.github.com/repos/anthropics/claude-code/releases/tags/<tag>`:
- v2.1.221 (published 2026-08-04): `prompt-audit` subcommand added to the `claude-api` skill (CHANGELOG line 8154).
- v2.1.283 (published 2026-09-25): `/doctor prompt-audit` (alias `/checkup prompt-audit`) "to audit your CLAUDE.md files, skills, agents and commands for prompting patterns written for older models" (line 5805). Same version: stale paths, stale commands and contradicting instruction files lead the report (line 5856).
- v2.1.335 (published 2026-12-03): `/claude-api harness-audit` "to find agent harness code written for older models (loop limits, sub-agents, context management, injected reminders, session-start code) and propose fixes as a diff" (line 810). `prompt-audit` now flags broad ask-first rules and "treat earlier answers as done" lines (line 872).
- `InstructionsLoaded` hook event fires when CLAUDE.md or `.claude/rules/*.md` load (line 11384).

Against the video: the changelog does not name hooks as an audit target; the video's claim about hooks is not supported. Deletion is not stated.
`anthropics/skills` (GitHub API: 207,089 stars, pushed 2026-12-04): no audit folder. Contents: academy-guide, algorithmic-art, brand-guidelines, canvas-design, claude-api, discernment-nudge, doc-coauthoring, docx, frontend-design, internal-comms, mcp-builder, pdf, pptx, skill-creator, slack-gif-creator, theme-factory, web-artifacts-builder, webapp-testing, xlsx. The `claude-api` folder may hold the `prompt-audit` subcommand (INFERRED; not read).
"Free": not stated; it ships with Claude Code (INFERRED).

Lesson for Archeus: the same checks belong in the CLAUDE.md, hook and skill managers: stale paths, contradicting files, old-model prompt patterns, oversize files. The `InstructionsLoaded` hook shows which instruction files a session loaded.

Already in Archeus? Partly. PV-8 (skill trust, CI scanning, review metadata; V1.x-O5) covers skill scanning. No row covers a CLAUDE.md or hook audit.

Suggested card: extend PV-8 with a report-only audit of CLAUDE.md, hooks and skills; never auto-rewrite. V1.x, S. First check whether `/doctor prompt-audit` runs non-interactively; if so Archeus can call it per project. Not checked.

---

## Item 2. "Don't build agents, build skills" talk

Claim: Anthropic engineers say do not build agents; use folder structure instead.

**Verdict: VERIFIED** (the talk exists; the paraphrase is loose).

Primary source: `https://www.ai.engineer/talks/agent-skills` (fetched). Title "Don't Build Agents, Build Skills Instead"; Barry Zhang and Mahesh Murag, listed as Anthropic; AI Engineer Code 2025; runtime 16:22. The page gives no date; secondary sources say Nov or Dec 2025 (INFERRED).

Thesis per the page: "The real gap is expertise, not intelligence." A general agent with a runtime (code, shell, files) plus reusable procedural knowledge works across domains. A skill is a folder of instructions, scripts and assets; the page's main file is written `skill.md`. The model sees metadata first and opens files as needed (progressive disclosure). Skills may hold scripts so the agent stops regenerating code. Testing, versioning and dependency management for skills are "still in development"; the page gives no measured results.

2026 follow-ups (search titles and secondary blogs only, not read): AI Engineer World's Fair 2026 talks "Skills are new SDKs" (`ai.engineer/talks/LC3-P7v3yoI-skills-are-new-sdks`) and "Skills are new features" (`ai.engineer/talks/7jjudsEhBtM-skills-are-new-features-building-skill-centric`). A blog says the skills standard moved to a Linux Foundation body in October 2026; not verified on a primary page.

Lesson for Archeus: memory, skills and mission folders should load metadata first and read full files on demand; skills may carry scripts; evals (right skill loaded, output quality) are the priority the speakers name.

Already in Archeus? Partly. Skills managers exist (per project memory). Progressive loading not confirmed in the V2 doc (INFERRED).

Suggested card: none. Reference only.

---

## Item 3. "Morphy" agentic super app and account switching

Claim: an infinite canvas where Claude, Codex and Grok agents work side by side; switches to a second Claude account when one runs out.

**Verdict: PARTLY.** The product exists. Claude, Codex and Grok are all listed. Infinite canvas appears only in one user review. Account switching at a limit: NOT FOUND.

Official site `https://appmorphy.com/` (fetched): "The only agentic workspace that's yours." Projects are plain files on the user's computer. "Use Claude Code, Codex, Copilot, Grok or Gemini." FAQ adds Antigravity, OpenCode, OpenRouter, Ollama, Hermes Agent and Junie. "Chats, cards, browsers and terminals in one view." Free on Windows, Mac and Linux; Pro at $12 a month. Licence: not stated. Developer: a named individual (not recorded here). Account switching: none. The page mentions switching providers "whenever you like" (manual), not automatic on a limit.
Earlier: `get.appmorphy.com` (early-access page) lists the agents in shorter form, no account switching. Search snippets describe "an infinite canvas for AI agents" in an unofficial Arch package (not verified).
Not the same product: `morphic.com` is an image and video studio (fetched; does not mention Morphy).

Archeus comparison: Archeus has accounts with quota meters and failover (per project memory). Morphy's design is manual provider switching. Archeus's spatial graph view covers sessions and missions; no canvas equivalence is claimed.

Terms on account switching:
- Anthropic Usage Policy (`https://www.anthropic.com/legal/aup`, effective Dec 8, 2026). Under "Do Not Abuse Our Platform": "create multiple accounts, to avoid detection, circumvent product guardrails"; "Intentionally bypass or interfere with capabilities, restrictions, or guardrails established within our products"; "Resell, proxy, or otherwise provide access to Claude through unauthorized means". Introduction: Anthropic "may warn you or throttle, limit, suspend, or terminate your access".
- Consumer Terms (`https://www.anthropic.com/legal/consumer-terms`, "Effective Oct 8, 2025"). Section 2: "You may not share your Account login information, Anthropic API key, or Account credentials with anyone else." Section 3: must not "bypass any of our systems or protective measures"; item 7 bars automated or non-human access "except when you are accessing our Services via an Anthropic API Key or where we otherwise explicitly permit it".
- Claude Code legal page (`https://code.claude.com/docs/en/legal-and-compliance`, undated). Subscription OAuth is "intended exclusively for purchasers" of subscription plans. Developers "may not ... route requests through Free, Pro, Max, or Ultra plan credentials on behalf of their users" and "may not collect, store, or intermediate Claude.ai credentials or session tokens". Exception: an end user may still sign in "to the unmodified Claude Code binary with their own Claude subscription". "Advertised usage limits ... assume ordinary, individual usage."
- A support article on multiple accounts: not found. Secondary blogs quote a ban on multiple accounts "to circumvent rate limits"; not confirmed on Anthropic's pages, so not used.

Plain answer: no clause expressly permits switching accounts automatically to get past a usage limit. The Usage Policy bans creating multiple accounts to circumvent guardrails and bypassing restrictions; the Consumer Terms ban bypassing protective measures; the Claude Code page bars storing or intermediating subscription credentials for others. Automatic switching between subscription accounts to dodge limits is therefore not allowed on a plain reading. INFERRED: whether a usage cap is a "restriction" or "guardrail" is not stated. Not legal advice.

Risk for Archeus: automatic failover that stores subscription OAuth credentials and switches them sits in the area these clauses describe. API-key failover is the explicit exception. See Q1.

Suggested card: `Gate automatic account failover on this review: list the account types Archeus stores and switches; no automatic subscription-to-subscription failover until the owner decides.` V1 security, S, process. Blocks the failover design; nothing built.

## Item 4. Harness engineering: course and term origin

Claim: free GitHub course; harness gives tools, workspace and verification; agent must run its tests before it says done.

**Verdict: VERIFIED.**

Term origin: OpenAI, "Harness engineering: leveraging Codex in an agent-first world", Ryan Lopopolo, 11 Feb 2026, `https://openai.com/index/harness-engineering/` (fetched). The post does not formally define the term. Its practices: a short AGENTS.md as a table of contents into `docs/` (design docs, plans, quality grades); versioned plans as artifacts; a bootable app per git worktree with Chrome DevTools and a local observability stack so the agent checks its own work; agent-to-agent review; architecture enforced by linters and structural tests; background agents for drift. On verification, the post says the agent should "Validate the fix by driving the application" before a PR counts as done.

Course: `https://github.com/walkinglabs/learn-harness-engineering` (GitHub API: MIT; 27,118 stars; created 2026-03-29; last push 2026-11-24). README (fetched): 14 lectures, 8 projects, a capstone Electron app; lecture 13 on loop engineering (Jul 2026), lecture 14 on graph engineering (Aug 2026). It says: "Only a passing test suite counts as evidence. The agent cannot declare victory without runnable proof." Harness subsystems: instructions, state (progress file), verification (tests and lint), scope, session lifecycle. Free, MIT.

Anthropic's own harness post (26 Nov 2025) is cited in the rs-agents scan; not re-fetched here. DeepLearning.AI has a short harness course, not free GitHub.

Lesson for Archeus: the course's main rule (a passing test run is the only evidence of done) is the point to check. PV-25 already checks reports against test output; PV-34 and PV-35 gate completion on a checker and a hook (exit 2).

Already in Archeus? Yes, in substance: PV-25, PV-34, PV-35 (V2 doc lines 508-510; rs-agents rows). Card: none new. Confirm PV-25's acceptance names the check command.

---

## Item 5. Rust UI framework from the OpenCode team

Claim: Rust UI framework by the OpenCode team (transcribed "Roon"), own GPU renderer, macOS, Windows, Linux and web via WASM; runs without a window for agents.

**Verdict: VERIFIED** (correct name: Rune).

Repo `https://github.com/anomalyco/rune` (GitHub API: "Rune: Native UI framework"; MIT; Rust; 10,353 stars; created 2026-10-22; pushed 2026-12-11). The owner org `anomalyco/opencode` exists ("The open source coding agent", 232,517 stars), which supports the OpenCode link (INFERRED from the org; press says the same).

README (`raw.githubusercontent.com/anomalyco/rune/main/README.md`, fetched): "A native GPU-rendered Rust UI framework for macOS, Windows, Linux, iOS, Android and the web, with its own renderer, text, layout and springs." "Rune is pre-release. Pin a rev of `dev`." "Every app can run headless, so an agent can render to PNG, dump the element tree and drive it with scripted input." It suggests an agent start from `examples/hello` and check its own work headlessly.

Not in the README: the "zero automated tests" policy and the 10 to 100x speedup, both press only (OpenCode's own claim, not verified).

Lesson for Archeus: an agent-testable GUI needs headless render, an element-tree dump and scripted input. Archeus GUI is Qt/PyQt6 plus a web client, so copy the test pattern, not the framework. Relevant to PV-6 (desktop capability, blocked on XR-6) and PV-16 (desktop shell probe).

Already in Archeus? Partly: PV-16 (desktop shell probe) and PV-6 (blocked). No row for headless GUI testing.

Suggested card: extend PV-16 with a headless render and element-tree check for the GUI. V2, S, research. Do not adopt Rune at pre-release.

---

## Item 6. Raea: Rust creative engine for agent-made video

Claim: free, open-source Rust engine (Bevy, Dioxus) so agents can build and render video and motion graphics.

**Verdict: PARTLY.** Real project. Bevy yes. Dioxus NOT FOUND. Licence is source-available, not open source.

Repo `https://github.com/shinyobjectz/raea` (GitHub API: "Render Anything Engine: ... Videos, motion graphics, 3D and games as React and TypeScript, rendered on your own GPU. Rust + Bevy, macOS, Linux and Windows."; 6,273 stars; created 2026-10-18; pushed 2026-12-11; GitHub licence field NOASSERTION).
README (WebFetch): licence "Functional Source License 1.1, ALv2 Future License (FSL-1.1-ALv2)", copyright Shane Murphy. "Use it, change it, build on it and pass it on for anything except a product that competes with raea." Each version becomes Apache-2.0 two years after release. Third-party parts keep their own licences.
Authoring: React and TypeScript components; `raea render hello.tsx -o hello.mp4`; 3D through React Three Fiber; Bevy 0.20. "The app and the engine are free"; Pro and Team plans add cloud features.
Release date: not on the page. Search snippets say Nov 2026 (not confirmed).

Lesson for Archeus: little. Product demo videos could use it, but the licence and an extra runtime do not justify it. The "competes with raea" clause matters if Archeus ever used it.

Already in Archeus? No. Suggested card: none. Watch list.

---

## Item 7. Obscura: headless browser for AI agents

Claim: Rust headless browser for agents; CDP server for Puppeteer and Playwright; built-in MCP; anti-fingerprinting; Apache-2.0; all pages share one V8 isolate on one thread.

**Verdict: PARTLY.** Licence, CDP, MCP and anti-fingerprinting verified. The threading claim is FALSE for current docs. The stealth features are evasion features: a risk for Archeus.

Repo `https://github.com/h4ckf0r0day/obscura` (GitHub API): "The headless browser for AI agents and web scraping"; Apache-2.0; 39,694 stars; created 2026-04-13; pushed 2026-12-10; 338 open issues. Releases v0.2.9 (2026-12-10), v0.2.8 (2026-11-30), v0.2.7 (2026-11-13). Pre-1.0 (0.2.x). Contributors: one main contributor (1,481 commits), then 95, 34, 26, 22 (INFERRED: effectively one maintainer). README sponsors include proxy vendors with discount codes (disclosed); a hosted "Obscura Cloud" is on a waitlist.

Threading, corrected: `docs/Architecture-overview.md` (main branch, lines 88-96): "Each CDP connection runs page work on its own OS thread and current-thread Tokio runtime." "Each page runtime owns a V8 isolate. `CdpContext::v8_lock` serializes V8 work within one connection ... It is not a process-wide lock." So pages do not share one isolate on one thread. The claim may describe an older build (not checked).

Security model (docs): `docs/Run-in-production-at-scale.md`: "Obscura executes untrusted page JavaScript in-process through V8, so a V8 exploit lands with the process's privileges." Run as non-root. The WebGL helper is a separate sandboxed process (`docs/WebGL-preview.md`); no general OS sandbox is described. MCP HTTP: bearer token required for a non-loopback bind (32 bytes minimum); origin allowlist; resource bounds (`docs/Use-the-MCP-server.md`). Stdio is the default.

Stealth (README "Stealth Mode"; `docs/Configure-stealth-and-proxies.md` and `docs/Manage-identities.md`, fetched):
- README: per-session fingerprint randomization (GPU, screen, canvas, audio, battery); `navigator.userAgentData` (Chrome 145); `event.isTrusted = true` for dispatched events; `navigator.webdriver = false`; native-function masking; 3,520 tracker, ad and fingerprinting domains blocked.
- Stealth doc: TLS (ClientHello) fingerprint matched to a browser; tracker blocklist; Windows profile by default. "What stealth handles": basic bot detection that checks TLS or User-Agent. "What stealth does not handle": Cloudflare interactive challenges, DataDome and Akamai active challenges, CAPTCHAs, IP rate limits, passive TCP/IP fingerprinting.
- Identities: a named "browser persona" saving proxy, timezone, geolocation, platform, User-Agent, stealth setting, fingerprint seed and cookie storage, selected per run with `--identity`.
Purpose: avoid bot detection. A terms-of-service and trust risk for Archeus; the Usage Policy text in item 3 bans bypassing restrictions.

Compare with Playwright on the installed Chrome (PV-7): Playwright is mature, Microsoft-maintained, Apache-2.0 (INFERRED; licence not re-verified). Obscura is pre-1.0, effectively one maintainer, runs untrusted JS in-process, and ships persona and TLS evasion. For PV-7 (XR-2: CDP primitives only, profile-isolated) Playwright on the installed Chrome matches the decision.

Suggested card: amend PV-7 acceptance: no stealth, anti-detection, persona or TLS impersonation; Playwright on the installed Chrome with per-profile contexts. Record Obscura as evaluated and rejected for stealth. V2, S, decision (depends on XR-2).

## Item 8. context-mode (added at the coordinator's request)

Claim: "number one trending GitHub repo"; removes tool-output bloat from the context window; over 36,000 stars; over 1 million npm downloads; some bugs on Hacker News.

**Verdict: PARTLY.** Stars and downloads VERIFIED (with date ranges). "Number one trending": NOT FOUND (the README says it was on GitHub Trending on 14 days, sourced to a third-party bot, and says it reached the HN front page). Licence is source-available. Bugs exist, mostly feature requests.

Repo `https://github.com/mksglu/context-mode` (GitHub API, 2026-12-11): 36,677 stars; 2,484 forks; created 2026-02-23; pushed 2026-12-11. Description: "Free, local plugin that keeps tool output out of your coding agent's context window. Sandbox and SQLite FTS5 search, 99% fewer bytes in context." Works with Claude Code, Codex, Pi, OMP, OpenCode, Gemini CLI, Copilot CLI and 4 more.

npm `context-mode` (registry and downloads API, 2026-12-11): latest 2.2.14; created 2026-02-23. Downloads: 268,468 in the last 30 days (2026-11-11 to 2026-12-10); 1,107,430 from 2026-01-01 to 2026-12-10. The package dates from 2026-02-23, so the year-to-date total is effectively since launch. The README's own chart: 683K to 2026-10-29 (self-reported). "Over 1 million" holds as a cumulative figure, not a monthly one.

Trending and HN: README line 7 says "on the Hacker News front page and GitHub Trending"; line 41 sources the Trending claim to a third-party bot (`uibm/trending-watcher`) that logged the repo on 14 days from 2026-04-24 to 2026-10-17. No "number one" ranking found. HN (Algolia, 2026-12-11): "Show HN: Context Mode – 315 KB of MCP output becomes 5.4 KB in Claude Code", 2026-02-25, 84 points, 23 comments (item 47148025); "MCP server that reduces Claude Code context consumption by 98%", 2026-02-28, 570 points, 107 comments (item 47193064); "Context Mode – An Open-Source MCP Server That Reduces AI Coding Context Usage", 2026-11-01, 1 point.

Licence: CONFLICT in sources. LICENSE file: "Elastic License 2.0 (ELv2)", copyright 2026 Mert Koseoglu. npm: `Elastic-2.0`. GitHub API field: NOASSERTION. README: "free forever ... under a source-available license". Source-available, not OSI open source.

How it works (README "How it works", fetched):
- A PreToolUse hook checks each call before it runs, in order: user deny list; WebFetch; curl and wget; inline HTTP and build commands; then a full-file Read over 16,384 bytes. A match stops the call; the reply names the exact `ctx_*` call to use.
- `ctx_execute` runs the agent's script in a sandbox (a spawned runtime in a temp folder). Only what the script prints goes back.
- Full output goes into a per-project SQLite database (`~/.context-mode/`, `context.db`, Node `node:sqlite`, FTS5) in chunks of at most 4,096 bytes. The agent gets a short reply plus `ctx_search`. PostToolUse replaces large output after the run with the best-matching chunks.
- A journal of prompts, edits, commands and errors; after compaction a state block of at most 2,048 bytes plus `ctx_resume`.
- On any hook error the hook exits 0 and allows the call; errors go to `~/.context-mode/hook-errors.log`.
What the agent sees instead: a summary or the script's printed result, plus a pointer to search the stored output. The raw output does not enter the conversation.

Numbers (README, benches of 2026-11-01 and 2026-11-02; vendor-run): 99.4% of bytes saved in the headline bench (median of 36 rows of 10 KB or more). Examples: a 601,984-byte WebFetch reduced to 20,860 bytes (96.5%); a 1,039,898-byte JSON case to 393 bytes (99.96%); an 8-output debugging session 281,261 to 3,266 bytes (98.8%). These are bytes, not tokens or answer quality.

Security and privacy (README, fetched): zero telemetry claimed. Four network calls listed: fetch of a URL for `ctx_index` (blocks private and link-local addresses; re-checks at each redirect); one npm dist-tag read for `doctor`; `npm i -g` or `gh issue create` only on `upgrade` or a user-chosen debug report; the agent's own install. The README warns that code from `ctx_execute` runs on the host as the user, with the user's files, network and environment; "sandbox" means output stays out of context, not a security boundary. The Gateway is a separate hosted paid service that routes requests through its server when on.
Interception scope (INFERRED from the README hook list and an HN commenter, 2026-03-01): hooks cover Bash, Read, Grep, Glob, WebFetch, WebSearch and Task; third-party MCP tool responses are not intercepted. The commenter's test was not reproduced.

Bugs (GitHub issues API, 2026-12-11): of the first 100 `bug`-labelled issues, 99 are closed and 1 is open.
- #1484 (open, 2026-12-11): "setup FAIL: claude-code (7add70286275)".
- #1483 (closed, 2026-12-11): hooks fail with "plugin contents changed; hook approval required" after updates, blocking agent work.
- #1480 (closed): a whole-file read over 4096 bytes returns a ~200-byte stub.
- #1424 (enhancement label; body is a bug report, 2026-11-27): the project `context.db` grew to 1.2 GB in 22 days (about 55 MB a day) with no size bound; `UserPromptSubmit` times out at the 5 s limit on a cold cache. Measured on context-mode 2.2.4, Claude Code 2.1.332, Windows 11.
- #1466: output-replacement trigger and cap are not configurable per host.
Most other open items are feature requests.

Lesson for Archeus: the pattern to copy is "keep raw output in a local indexed store; return a short summary plus a search tool", with byte and answer-quality counts per execution. This bears on context assembly and execution transcripts: store full transcripts; hand the agent a bounded slice plus search; do not truncate silently. It is the measurement PV-9 asks for ("measure context truncation; summaries only if needed"; parked, after P21, needs XR-5). context-mode measures bytes only, so PV-9 must also measure answer quality. Its hook covers only the tools it intercepts, so Archeus must check per harness which tool outputs it can intercept. The ELv2 licence rules out copying code without owner review.

Already in Archeus? Partly: PV-9 (parked) and XR-5. PV-22 (ADR-0052 tool removal via `--tools`) is a different thing, not context. No row covers per-harness interception.

Suggested cards:
- Unpark PV-9 with a measurement of truncation per execution, bytes and answer quality. V1.x, M, after P21.
- New row PV-41 (proposed): per-harness tool-output interception and a bounded-slice plus search design; no context-mode code copied (ELv2). V1.x, S, research.

---

## Ranked proposed cards (deduplicated against PV rows)

1. Gate automatic account failover on the Terms review (new; V1 security, S, process). Blocks any automatic subscription switching. See Q1.
2. Amend PV-7: no stealth, anti-detection, persona or TLS impersonation; Playwright on the installed Chrome (V2, S, decision; depends on XR-2). See Q2.
3. Extend PV-8 with a report-only audit of CLAUDE.md, hooks and skills (V1.x, S). First check `/doctor prompt-audit` headless. See Q3.
4. Unpark PV-9 with a truncation measure per execution, bytes and answer quality (V1.x, M, after P21).
5. New PV-41 (proposed): per-harness tool-output interception and bounded-slice plus search design; no code from context-mode (V1.x, S, research). See Q4.
6. Extend PV-16 with a headless render and element-tree check for the GUI (V2, S, research).

Dropped as already covered: a "passing check run before done" card (PV-25 checks reports against test output; PV-34 and PV-35 gate completion); a metadata-first skill card (no evidence it is missing).

## Owner decisions (2026-12-12, in session)

- Q162 (item 3, account rotation and the terms): **leave it as it is.** The shipped rotation (`claude_sessions/rotate.py`, default mode `ask`) and the open V1 terms gate (ADR-0021) stay unchanged. Proposed card 1 is not made. The terms excerpts above stay on record for ADR-0021.
- Q163 (item 7, stealth in the PV-7 browser): **evaluate Obscura further**, then decide. Card PV-42: a hands-on evaluation in an isolated container, no credentials, only pages we own.
- Q164 (item 1, instruction-file audit): **our own report-only audit** in the CLAUDE.md, hook and skill managers, for every harness, never rewriting files. Added to PV-8.
- Q165 (item 8, tool output in context): **our own bounded-slice plus search design**, measured under PV-9 first, no context-mode code. Row PV-41.

## Owner questions (as asked)


Q1 (blocks card 1): How should Archeus failover treat Claude subscription accounts?
- A. API-key accounts only for automatic failover (Recommended): the API-key path is the explicit exception in the Consumer Terms and the Claude Code page.
- B. Subscription failover only when the user starts the switch (manual, no automatic switching).
- C. Full automatic subscription failover after a lawyer reviews the Terms. Not recommended before then.

Q2 (blocks card 2): Should the PV-7 browser ever use stealth or anti-detection features?
- A. No (Recommended): Playwright on the installed Chrome, user-authorised sites only.
- B. Yes, for the owner's own test sites only, under a written rule.
- C. Evaluate Obscura further before deciding.

Q3 (card 3): Build the instruction-file audit ourselves, or call Claude's `/doctor prompt-audit`?
- A. Build a report-only audit in the managers (Recommended): works for every harness; no dependency on one vendor command.
- B. Call `/doctor prompt-audit` per project, if it runs non-interactively (check first).
- C. Skip for now.

Q4 (card 5): Compress tool output in context, and how?
- A. Build a bounded-slice plus search design inside Archeus (Recommended): no licence issue; measured under PV-9 first.
- B. Adopt context-mode as an optional Claude Code plugin: needs an ELv2 review first; its hook sees Bash and Read output.
- C. Wait for PV-9 measurements.

## Not checked

- Morphy: licence; paid-tier feature list beyond the pricing line; any primary docs page for account switching (the docs links were not read).
- Anthropic support article on multiple accounts (not found; secondary blogs only).
- Whether `/doctor prompt-audit` runs non-interactively, rewrites files, or reads hooks.
- The 2026 talk follow-ups (titles seen, not read); the Linux Foundation claim (secondary only).
- Rune's test policy and speedup claim (press only); Raea first release date.
- Obscura: benchmarks; Playwright licence (not re-verified); the threading claim on older builds; stealth tests against real sites.
- Course lecture bodies (README only).
- context-mode: issues #1484 and #1483 full text; answer-quality benchmarks (none in README); whether ELv2 allows Archeus's use (no legal reading; owner decision).
- Archeus code and ADRs; whether Archeus stores full transcripts with search.
- Enjoy / JOY (a search lead): the fetch went to an unrelated domain; unverified, not in the verdicts.
- No legal advice: the Terms reading is a plain reading of the pages above.

TIME-RECORD: card=rs-reels worker=haiku kind=research est=1.0/2.0/3.0 h active=2.0 h
