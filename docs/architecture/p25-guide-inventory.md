# P25 guide inventory: user guides against V1

Read-only research (card fyq975, phase P25, kind research). No code changed. Base: staging head f1832cbe.

## What was checked and how

- Guides: `README.md`, the 31 user pages in `docs/` (the list is `git ls-files docs`, minus `docs/architecture`, `docs/research` and `docs/design`, which are internal; `docs/216da8f4...txt`, `docs/assets` and `docs/img` are not guides), the site pages in `www/app` and `www/content/blog`, the generated `llms.txt` routes, the CLI help text, the TUI help key, and the SPA About screen.
- V1 is `archeus/` (Core API in `archeus/api/routes.py`, 102 route paths; CLI in `archeus/cli/main.py`; TUI in `archeus/cli/tui/`; SPA in `clients/app/src`). The old app is `claude_sessions/`. Feature status comes from `docs/architecture/p22-feature-port-inventory.md` (row numbers in brackets below).
- Important fact: the shipped entry point is still the old app (`pyproject.toml`: `archeus = "claude_sessions.cli:run"`). The old CLI forwards the V1 verbs (`V1_VERBS` in `claude_sessions/cli.py`) to `archeus/cli`. So one `archeus` command runs both apps; a user who types `archeus` gets the old TUI.
- Depth: the `docs/` and site pages were judged from their headings, their old-app terms and the V1 route or screen that would back each claim. Only the CLI help, the TUI help key and the SPA About screen were read in full. Each page must be re-read before its update. Status `unchecked` means the page was listed but not opened.
- Status scale: `current` (still true for V1 and the shipped app), `stale` (describes the old app or features V1 does not have yet; not false for the shipped app), `wrong` (says something that is false for V1 or for the shipped app), `missing` (no guide for a V1 feature), `unchecked`.

## Guide table

Size: S = under one hour of haiku work, M = one to three hours, L = more than three hours. Recommendation words: update, rewrite, delete, new page.

| page | audience | what it describes | V1 state of that thing | status | size | recommendation | reason |
|---|---|---|---|---|---|---|---|
| README.md | new user, developer | what archeus is, quickstart, docs links | Core, SPA and V1 CLI exist; the quickstart runs the old app (`python claude-sessions.py`, `pipx install archeus`) | stale | M | update | quickstart never names `archeus core` or `archeus gui` |
| docs/index.md | new user | docs home: three interfaces, reference list | terminal UI and desktop app here are the old app; V1 TUI at `archeus/cli/tui`, V1 app at `archeus gui` | stale | S | update | interface list must name V1 surfaces |
| docs/getting-started.md | new user | first five minutes, guided tour, three surfaces | tour comes from `claude_sessions/tour.py`; V1 has no tour [P22 row 54] | stale | M | rewrite | a V1 first run is missing; the tour text is old-app only |
| docs/installation.md | new user | install, Windows shortcuts, old-name migration | install works; GUI setup is the old Qt window; the old package name is stale | stale | L | rewrite | 242 lines mix two apps; split into install and old-app setup |
| docs/quickstart.md | new user | five steps: install, launch, pick project, context, session | launch and project list exist in V1 (`POST /v1/sessions`, `GET /v1/projects`) but no operator flow [P22 rows 8, 32] | stale | M | rewrite | steps describe the old TUI screens |
| docs/cli.md | daily user, developer | old verbs: workspace status, recall, review, sync-accounts, statusline | old verbs still shipped; V1 verbs (core, status, terms, approve, pause, route, estop, pair, sessions, resume, handoff, verify, decide, automation, devices, tui, gui, executions, doctor, wait, top, memory) in `archeus/cli/main.py` | stale | M | update | has a V1 section already; the V1 verbs need full entries |
| docs/tui.md | daily user | old TUI screens, notifications, logs, loops, key bindings | V1 TUI in `archeus/cli/tui/` (`app.py` key help at lines 328-332); keys differ | stale | L | rewrite | 307 lines of old-app key bindings; V1 keys must be listed from `app.py` |
| docs/desktop.md | daily user | old PyQt desktop app, 32 palettes, 8 skins, 4 worlds | V1 `archeus gui` is a tray window on Core's app (`archeus/cli/gui.py`); V1 themes are in `clients/app/src/styles/tokens.css` [P22 row 51] | stale | L | none | fyq1762: true for the released app but for the sidebar list, now fixed; note links the V1 guide |
| docs/plugin.md | daily user | Claude Code plugin: skills, updating | plugin is old app; no V1 plugin route verified | stale | S | update | keep if the plugin still ships with V1 |
| docs/projects.md | daily user | project health, workspace status, hiding | projects list and create exist; hide and health not in V1 [P22 rows 32, 59] | stale | M | update | workspace status is an old verb |
| docs/sessions.md | daily user | session management, flow graph, usage analytics, launch control | list, detail, resume, handoff exist; export, archive, rename, prompt history missing [P22 rows 1-12] | stale | M | rewrite | half the features are old-only; say which ones V1 has |
| docs/troubleshooting.md | all users | claude.exe not found, no output, GUI tearing, missing project, logs | old app failures; V1 Core discovery, port and token problems are not written up | stale | M | update | split old-GUI sections; add Core not running (`archeus status` exit codes) |
| docs/memory.md | daily user | project memory graph, CLAUDE.md, recent-work memory | `GET /v1/knowledge`, `GET /v1/world/graph` exist; CLAUDE.md block editor missing [P22 rows 22, 25] | stale | M | update | the graph is old-app text |
| docs/architecture.md | developer | architecture graph of the old app | V1 world graph at `GET /v1/world/graph` [P22 row 22] | stale | S | update | one page on the old graph; point to V1 world view |
| docs/mcp.md | daily user | MCP servers | V1 has MCP opt-in only (`POST /v1/opt-ins`); manager screen missing [P22 row 33] | stale | S | update | 19 lines; add the opt-in model |
| docs/agents.md | daily user | agents, skills, adaptive selection (`g`) | skills by opt-in; subagent library missing [P22 rows 35, 36] | stale | M | rewrite | scope is an owner call [P22 row 36] |
| docs/agent-library.md | daily user | installing the agent library | no V1 library route | stale | S | update | install path is the old app's |
| docs/hooks.md | daily user | hooks | `archeus/harnesses/hook.py` installs per-execution hooks; no manager route [P22 row 37] | stale | S | update | 37 lines |
| docs/statusline.md | daily user | status line, model failover, checkpoints | V1 has the CLI statusline fast path only [P22 row 39]; checkpoint list exists, diff missing [P22 row 12]; failover owner call [P22 row 18] | stale | M | update | three features, three V1 states |
| docs/usage.md | daily user | usage and cost, context audit, token hooks, economy routing | `GET /v1/usage` partial; context preview is read-only; prune and compact owner call [P22 rows 15, 27] | stale | L | rewrite | 95 lines of old-app key bindings and actions |
| docs/dashboard.md | visitor, developer | project dashboard: release, downloads, repo, codebase | page shows release and repo numbers; not a V1 feature | stale | S | update | numbers go stale; test_docs_numbers.py already checks some |
| docs/accounts.md | daily user | multiple accounts, automatic rotation, what does not rotate | accounts list and state covered [P22 row 13]; rotation covered by router [P22 row 17]; sync and terminal login missing [P22 row 14] | stale | M | update | rotation text can stay; add V1 account registration |
| docs/context-handoff.md | daily user | context hand-off between sessions | handoff routes covered [P22 row 10] | unchecked | S | update | check the mechanism text against `POST /v1/sessions/{id}/handoff` |
| docs/configuration.md | daily user | settings, per-project files, global CLAUDE.md, Notion MCP | global CLAUDE.md editor missing [P22 row 29]; settings split partial | stale | M | update | the global CLAUDE.md section has no V1 route |
| docs/harnesses.md | daily user | "More than one CLI": Claude Code, Codex, pi | V1 has only `archeus/harnesses/claude_code`; Codex planned for P23; pi has no plan [P22 row 21] | stale | M | none | fyq1762: true for the released app, Harnesses tabs text fixed; note says V1 runs Claude Code only |
| docs/providers.md | daily user, developer | model providers, OpenAI-shaped backends, local models | provider proxy partial in `archeus/node/broker.py`; owner call [P22 row 18] | stale | L | rewrite | 158 lines describing the old failover proxy |
| docs/plan-execute.md | daily user | plan, then execute, OmniRoute | missions plan, start and edit routes exist [P22 row 49] | stale | M | rewrite | OmniRoute is an old-app provider path |
| docs/reference.md | developer | files, layout, session encoding | V1 homes in `archeus/core/homes.py`; `~/.claude/archeus.json` and `.archeus/memory` are old | stale | S | update | paths for both apps |
| docs/api.md | developer | archeus GUI API, GET and POST routes of the old app | V1 API is `archeus/api/routes.py` (102 route paths); `tests/test_fyq855_gen_api_docs_write.py` shows a generator path | stale | L | none | fyq1762: generated from the released app's routes, as it should be; V1's reference is `docs/architecture/api-reference.md`; note added in the generator |
| docs/compare.md | prospect | archeus versus `/resume`, CLAUDE.md, multiplexers | comparison of the old app's features | stale | S | update | claims are about the old app |
| docs/credits.md | visitor | credits, visual identity, built-on list | not a V1 feature | current | S | update | add V1 dependencies when they are added; no other change |
| www/app/page.tsx (home) | visitor | landing page | not read in depth | unchecked | M | update | check product claims against V1 |
| www/app/about/page.tsx | visitor | about the product | not read in depth | unchecked | S | update | check the name and the product description |
| www/app/features/page.tsx | visitor, prospect | feature list | features are old-app features | unchecked | M | update | feature list must name V1 status per item |
| www/app/getting-started/page.tsx | new user | first five minutes, generated from `claude_sessions/tour.py` | old tour source; V1 has no tour [P22 row 54] | stale | M | rewrite | same as docs/getting-started.md |
| www/app/download/page.tsx | new user | install from PyPI and npm | PyPI name `archeus` ships the old app entry point | stale | S | update | install line must say which app it gives |
| www/app/faq/page.tsx | visitor, new user | what archeus is, tokens, /resume | not read in depth | unchecked | S | update | 94 lines; check the answers against V1 |
| www/app/changelog/page.tsx | visitor | links to GitHub release notes | link only | current | S | update | none needed while the link works |
| www/app/community/page.tsx | visitor | community links | not read in depth | unchecked | S | update | check links |
| www/app/contributing/page.tsx | developer | how to contribute | not read in depth | unchecked | S | update | check the test and branch rules against CONTRIBUTING.md |
| www/app/support/page.tsx | user | where to get help | not read in depth | unchecked | S | update | check the contact route |
| www/app/code-of-conduct/page.tsx | visitor | link to the code of conduct | link only | current | S | update | none needed |
| www/app/architecture/page.tsx | developer, visitor | architecture overview | not read in depth; V1 architecture is in `docs/architecture` | unchecked | M | update | point to the V1 design where it exists |
| www/app/blog/page.tsx and 7 posts in www/content/blog | visitor | seven articles on Claude Code | posts describe old-app features (sessions, accounts, memory) | unchecked | M | update | per post: only the product references need a V1 check |
| www/app/legal (legal pages from www/lib/legal.ts) | visitor | legal text | not product features | unchecked | S | update | owner review only |
| www/app/llms.txt and llms-full.txt routes | AI agents, developers | machine-readable guide generated from site content | follow the site and docs above | stale | S | update | regenerate after the page updates; `test_fyq751_mkdocs_llms_full.py` covers part of it |
| CLI help, `archeus --help` (`claude_sessions/cli.py` HELP) | daily user | commands, V1 (preview) section, files, docs link | old text; the V1 section still says "walking skeleton: fake harness and stub policy" | stale | S | update | the V1 note is out of date; the docs link is `docs.claudectl.space` |
| CLI help per V1 verb (`archeus core --help` and the rest) | developer, daily user | verb usage and exit codes | no per-verb help; only the TUI has argparse help (`archeus/cli/tui/app.py:675-677`) | missing | M | new page | exit codes and flags exist only in code (`archeus/cli/main.py`) |
| TUI help key (`?` in `archeus/cli/tui/app.py`) | daily user | key list in the V1 TUI | built: `help_lines()` lists keys (lines 328-332) | current | S | update | check the list against the bindings after P28 |
| SPA About screen (`clients/app/src/surfaces/Control.tsx:946`) | daily user | Core health and sync status | built: shows Core health and sync | current | S | update | not read in full; check the text |
| Guided tour (old app: `claude_sessions/tour.py`, `web/tour.js`) | new user | step-by-step tour of the old UI | old app only; no V1 tour [P22 row 54] | stale | S | delete | leave out of V1; rewrite as first-run guide |

## Guides V1 needs that do not exist

Each has a V1 feature to cover. Size is the expected work for a new page.

| new guide | V1 feature it covers | size | note |
|---|---|---|---|
| First run | `archeus core` (`archeus/cli/main.py` core), `archeus gui`, `archeus pair`, first project (`POST /v1/projects`) | M | replaces the old tour in getting-started |
| Accounts and usage | `GET /v1/accounts`, `POST /v1/accounts`, `GET /v1/usage`, router fallback and `GET /v1/route-decisions` | M | done (fyq1762): `docs/v1/accounts.md` |
| Missions and approvals | `/v1/missions` (plan, start, pause, review, verify), `/v1/approvals` and `archeus approve` / `decide` / `wait` | L | biggest gap; the approval flow is the daily safety path |
| Slash commands (P28) | P28 "Scorciatoie / nella chat", 62 % done in the roadmap | S, after P28 | wait for P28 to finish; write from the built commands only |
| Safety and command allow-list | `/v1/policies`, `/v1/policies/rules`, `/v1/policies/simulate`, `archeus estop`, resource policies | M | the allow-list text must match the fyq968 and fyq969 work |
| Automations | `/v1/automations`, simulate and state routes, `archeus automation` | M | done (fyq1762): `docs/v1/automations.md` |
| Sessions and executions | `archeus sessions`, `resume`, `handoff`, `executions`, `GET /v1/executions/{id}/stream` | M | the operator flow is not built [P22 row 9]; write what exists |
| Memory and knowledge | `/v1/knowledge` (confirm, reject, consolidate), `/v1/world/graph`, `archeus memory` | M | the review queue is in `docs/v1/knowledge.md` (fyq1786); extract and decay are not built [P22 row 24] |
| Pairing and devices | `archeus pair`, `archeus devices`, `--remote-host` on `archeus core` | S | small and self-contained |
| V1 CLI reference | every verb in `VERBS` (`archeus/cli/main.py`) with flags and exit codes | M | this is the per-verb help row above |

## Totals per status

Table rows: 51 (31 guides in `docs/` and `README.md`, 15 site and blog rows, 5 help surfaces; the llms routes are counted in the site rows). Missing guides: 10 (listed above).

| status | rows |
|---|---|
| current | 5 |
| stale | 34 |
| wrong | 0 |
| missing | 1 |
| unchecked | 11 |

The `missing` row is the per-verb CLI help. The ten new guides are counted under "Guides V1 needs", not in these totals.

Sizes of the table rows: S 25, M 20, L 6. The six L rows are pages that need their whole text rewritten (installation, tui, desktop, usage, providers, api).

## Estimate for the recommended work

Method: raw size per item (S = 0.5 h, M = 1.5 h, L = 3 h, delete = 0.25 h, new page = its size) summed over every table row whose recommendation is update, rewrite, new page or delete (all 51 table rows), plus the ten new guides. Raw total: 74.75 h. The likely figure is raw x0.6, the haiku docs median in `.collab/roadmap/time-stats.md` (102 records; "multiply your likely estimate by x0.6"). Low = 0.5 times likely and high = 2 times likely; this band is a planning choice, not a median from the stats.

Recommended work: low 22.4 h / likely 44.9 h / high 89.7 h.

## Notes

- The shipped `archeus` command is the old app. Any guide change that says "V1" must also say how a user reaches V1 (`archeus core`, `archeus gui`, `archeus tui`), until the entry point moves.
- The docs site and the apex site build their URLs on the pre-rename name (`www/lib/site.ts`, `docs.claudectl.space` in the CLI help). The SEO check on the published site (P25 item 2) needs to cover this.
- Owner calls that block rewrites: agent library and subagents, providers and failover, Claude Code manager screens, CLAUDE.md history (P22 rows 26, 36, 18, 33-35).
