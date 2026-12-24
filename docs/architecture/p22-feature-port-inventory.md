# P22 feature port inventory: old app to V1

Read-only research (card fyq949, phase P22, kind research). No code changed. Base: staging head e6ea6071.

Old app is `claude_sessions/` (terminal UI in `ui.py` and `main.py`, GUI in `web/` with routes in `gui_api.py`, CLI verbs in `cli.py` and `main.py`). V1 is `archeus/` (Core API in `archeus/api/routes.py`, CLI in `archeus/cli`, SPA in `clients/app/src`).

How the status was judged: route names come from `archeus/api/routes.py`, and module and surface names from grep. The SPA screens were not run. A row marked `covered` means a V1 route or surface exists for the same job. `partial` means part of it exists. The retirement checklist in `docs/architecture/migration-plan.md` section 6 is the reference for what must end up covered.

Recommendation: `port` = build it in V1 for the retirement gate; `leave` = already covered, or replaced by V1 design, or not needed; `owner` = the user must choose before anyone estimates it.

| # | Area | Feature | Where in the old app | V1 equivalent | Status | Size to port | Recommendation | Reason | Checked |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Sessions list and search | Session list across all accounts for a project (open, filter) | claude_sessions/web/app.js TABS 'sessions'; gui_api.py session_meta, sessions.py | GET /v1/sessions; Control > Sessions in both screens: search, project, tool, account and state filters; conversations started outside Archeus: GET /v1/accounts/{id}/conversations and Add to Archeus, both screens | covered | M | port | filtered by the client over the whole list; conversations started outside Archeus are listed and added one at a time, Claude Code accounts only (fyq1787) | Built (fyq1785): newest first, 100 at a time, both screens. |
| 2 | Sessions list and search | Rename, archive, restore, delete a session | gui_api.py session_archive, session_restore, session_delete, archived; session_menu.py | POST /v1/sessions/{id}/rename, POST /v1/sessions/{id}/archive (also restores), POST /v1/sessions/{id}/delete; both screens | covered | S | port | deleting or archiving local transcripts is a data-retention call | Rename, archive and restore built (fyq1767). Delete built (fyq1771), with a confirmation (Q469): it removes the one conversation file and keeps Archeus's record, hidden from the lists. A pi session cannot be deleted, only archived. |
| 3 | Sessions list and search | Export a session transcript | gui_api.py session_export | Export in the session's Transcript tab of the app, built from the transcript read | covered | S | port | a file export; no data decision involved | Built (fyq1767): Markdown, secrets and home folders masked. App only. |
| 4 | Sessions list and search | Session tags and changed files | gui_api.py tags_get, tags_set, changed_files | none | missing | S | leave | only the legacy list uses them; V1 history is the event log | - |
| 5 | Sessions list and search | Transcript view | gui_api.py transcript; transcript.py, transcripts.py | GET /v1/sessions/{id}/transcript; Transcript tab in both screens | covered | M | port | live stream exists; reading a stored transcript is not a route | Built (fyq1767): 100 messages a page, the newest 5,000 kept. |
| 6 | Sessions list and search | Full-text search over every transcript | gui_api.py search_index; search.py, lexical.py | GET /v1/search | covered | S | leave | already in V1; check that it searches transcripts, not only V1 rows | - |
| 7 | Sessions list and search | Prompt history | gui_api.py prompt_history | none | missing | S | owner | no V1 read of prompt history was found; keep or drop is the user's call | No prompt-history hit in archeus/ or clients/app/src. Confirmed missing. |
| 8 | Resume and hand-off | Launch a new session (harness, model, effort, permission mode, sandbox, presets) | gui_api.py launch, job_start, inject_launch; launch.py build_launch_command; app.js launch dialog | POST /v1/sessions (create_session); core/application/sessions.py open_session | partial | L | port | create route exists; the full launch options and presets are not in the SPA | routes.py:1299 POST /v1/sessions; core/application/sessions.py:84 open_session; clients/app/src/api/generated.ts:2011. Partial confirmed; launch options and presets in the SPA not run. |
| 9 | Resume and hand-off | Resume, continue, attach an existing session | session_menu.py sessions_menu; main.py; gui_api.py launch | POST /v1/sessions/{id}/resume and /link; Resume and the mission choice on the session page in both screens; conversations started outside Archeus: GET /v1/accounts/{id}/conversations and Add to Archeus, both screens | covered | M | port | a conversation started outside Archeus is added from both screens, then resumed like any session (fyq1787) | Built (fyq1785): continue, change or take back a mission from the session page; needs control. |
| 10 | Resume and hand-off | Hand a session off to another installed harness | gui_api.py handoff path; session_menu.py | POST /v1/sessions/{id}/handoff, POST /v1/executions/{id}/handoff | covered | S | leave | routes exist; the source session is left intact per ADR-0023 | - |
| 11 | Resume and hand-off | Session brief (summary, dismiss) | gui_api.py brief, brief_dismiss; brief.py | GET /v1/sessions/{id}/brief | covered | S | port | the brief's tab exists in both screens; the old dismiss hid one scan finding of a project's work suggestions, not a session brief (fyq1785) | routes.py:1297 is GET /v1/sessions/{id}/brief, not POST; V1 column corrected. generated.ts:1846 sessionBrief. Covered: nothing of a session brief is missing. |
| 12 | Resume and hand-off | Checkpoints and checkpoint diff | gui_api.py checkpoints, checkpoint_diff; checkpoints.py | GET /v1/sessions/{id}/file-versions and /diff; Versions tab (Saved file versions) in both screens | covered | M | port | reads the file versions Claude Code saved; restores nothing | Built (fyq1780): control only, secrets and home folders masked, bounded. The execution’s Checkpoints are a different thing. |
| 13 | Accounts and usage | Accounts list, state and health | gui_api.py accounts_get; accounts.py; app.js Accounts page | GET /v1/accounts, POST /v1/accounts/{id}/state; Control > Accounts | covered | S | leave | already in V1 Control | routes.py:1268 GET /v1/accounts; routes.py:1271 is POST /v1/accounts/{id}/state, not GET; V1 column corrected. Covered kept. |
| 14 | Accounts and usage | Add account, account sync, terminal login | gui_api.py accounts_post, accounts_sync, accounts_terminal | POST /v1/accounts (register_account) exists; sync and terminal login are not routes | partial | M | port | registration exists; the provisioning sync and login flow are not | - |
| 15 | Accounts and usage | Usage per account, window, project and day | usage.py; gui_api.py usage_daily, usage_plan, usage_projects, usage_project; app.js Usage & cost | GET /v1/usage; Control > Usage in the app and the terminal; the windows of each account under Resources | covered | M | port | by account, project and day in both, by mission in the app; only what Archeus itself used | Checked in the P22 merge after fyq1787: Usage.tsx, `usage` in cli/tui/screens.py. |
| 16 | Accounts and usage | Client usage and client project usage | gui_api.py client_usage, client_project; client_state | none | missing | S | leave | fold into the usage view; no separate screen needed | - |
| 17 | Accounts and usage | Account rotation on limit with notice | limit_hook.py; quota.py; rotate.py; gui_api.py rotate_state | router fallback; GET /v1/route-decisions; state/notify.ts | covered | S | leave | V1 router does the rotation; notification path exists in the SPA | - |
| 18 | Accounts and usage | Provider profiles and failover proxy (add, save, delete, serve, stop) | failover.py; gateway.py; proxy_base.py; omniroute.py; ui.py _failover_menu; gui_api.py provider_* | archeus/node/broker.py provider_proxy path; GET /v1/provider-terms | partial | L | owner | a separate proxy service; the user decides whether it stays a sidecar or moves into Core | archeus/node/broker.py:159, 225, 283: provider_proxy upstream kind exists. Partial confirmed; add, save, serve and stop of profiles are not routes. |
| 19 | Accounts and usage | Model catalogue and harness model lists | models.py; gui_api.py provider_models, harness_models | GET /v1/models (catalogue and offers apart); Models in Control > Resources and the terminal Resources screen | covered | M | port | already planned in the P22 orchestration foundations | GET /v1/models built (fyq1769): routes.py, resources.py `models`, routing/availability.py. It lists only what is already on disk or recorded: no network refresh, and pi offers appear once a routing snapshot has asked pi. |
| 20 | Accounts and usage | Harness setup, doctor and update | gui_api.py harness_setup, harness_doctor, harness_update; main.py _harnesses_screen | GET /v1/harnesses, GET /v1/health; archeus doctor verb | partial | M | port | read side exists; setup and update actions are not routes | - |
| 21 | Accounts and usage | Codex and pi harness screens | codex.py; pi.py; app.js HARNESS_TABS | archeus/harnesses/claude_code only; Codex adapter planned for P23 | missing | L | owner | P23 owns Codex; pi has no V1 plan yet | archeus/harnesses/ holds claude_code, fake, fake_agent only; no codex or pi module. Confirmed missing. |
| 22 | Project memory and CLAUDE.md | Project memory graph and entity view | memory.py, memhub.py, memory_map; gui_api.py memory_map, memory_entity, memory_state, memory_progress; app.js Memory tab | GET /v1/knowledge, GET /v1/world/graph; components/Relations.tsx | partial | L | port | knowledge and graph exist; the memory map screen is a new build | routes.py:1225 GET /v1/world/graph, 1238 GET /v1/knowledge; clients/app/src/graph/relations.ts:29; components/Relations.tsx; surfaces/World.tsx:20, 26 (Projects and Knowledge tabs). Partial confirmed; memory map screen not built. |
| 23 | Project memory and CLAUDE.md | Auto-memory schedule and scanner toggles | gui_api.py memory_toggles, memory_auto_get, memory_auto_set, memory_autoscan, memory_active | none | missing | M | owner | plan section 5 retires the legacy scheduler; the V1 scheduler is not designed | - |
| 24 | Project memory and CLAUDE.md | Lessons: extract, review, confirm, reject, decay | lessons.py; gui_api.py lessons_get, lessons_post | POST /v1/knowledge/{id}/confirm, reject, retract, supersede; POST /v1/knowledge/consolidate; To review (app and terminal screen) | covered | M | port | lifecycle actions and the review queue exist | Built (fyq1786): one item at a time, oldest first, confirm, reject or skip. V1 notes lessons when a mission ends; scanning old sessions for lessons and decay rules are not covered. |
| 25 | Project memory and CLAUDE.md | CLAUDE.md view and blocks, with cost | claude_md.py; gui_api.py claude_md_get, claude_md_save, claude_md_scaffold; app.js CLAUDE.md tab | GET and POST /v1/projects/{id}/claude-md, restore; the project's page in the app; the TUI project page (read and restore) | covered | M | port | plan section 5 says V1 writes these blocks through a refactored claude_md | Built (fyq1773): parts with an estimated token cost, edit, 50 versions, tool blocks kept. First root folder only. AI scaffold, AGENTS.md, CLAUDE.local.md and imported files are not covered. |
| 26 | Project memory and CLAUDE.md | CLAUDE.md version history and restore | gui_api.py history, history_diff, history_restore; ctxaudit.py | GET /v1/accounts/{id}/claude-md with `version`, POST /v1/accounts/{id}/claude-md/restore | covered | M | port | restoring a user's instruction file is a write to a user file; the rule needs a decision | Built (fyq1768) for the global file of an account: 50 versions, machine-written blocks stay as they are now. A project's CLAUDE.md is row 25. |
| 27 | Project memory and CLAUDE.md | Context audit: prune, compact, protect | ctxaudit.py; gui_api.py ctxaudit, ctxaudit_prune_preview, ctxaudit_compact, ctxaudit_protect | POST /v1/context/preview, GET /v1/context/{id} (read only) | partial | M | owner | prune and compact write files; the policy for what may be removed is the user's | routes.py:1235 is POST /v1/context/preview, not GET; 1233 GET /v1/context/{id}. V1 column corrected. Partial kept. |
| 28 | Project memory and CLAUDE.md | Recall preview and per-prompt context injection | recall.py, recall_hook.py, context_inject.py; gui_api.py recall_preview | POST /v1/context/preview; context package for hooks (planned at cutover) | covered | S | leave | preview route exists; hook injection is owned by the harness integration | routes.py:1235 POST /v1/context/preview (V1 column corrected). Covered kept. |
| 29 | Project memory and CLAUDE.md | Global CLAUDE.md editor | gui_api.py global_claude_md, global_claude_md_save; app.js Global CLAUDE.md page | GET and POST /v1/accounts/{id}/claude-md; Control > CLAUDE.md | covered | S | port | a single text file save; small | Built (fyq1768): edited in the app, read and restored in the terminal. |
| 30 | Project memory and CLAUDE.md | Conventions: pin and sync | conventions.py; gui_api.py conventions, conventions_pin, conventions_sync | none | missing | S | owner | promotes project notes into the global file; keep or drop | - |
| 31 | Project memory and CLAUDE.md | Extra paths and add-dirs per project | gui_api.py extra_paths_*, add_dirs_*; ui.py paths_menu | POST /v1/projects/{id}/constraints (declare; no GET route) | partial | S | port | declare route exists; edit route is not | routes.py:1222 is POST /v1/projects/{id}/constraints (declare); no GET constraints route. V1 column corrected. Partial kept. |
| 32 | Project memory and CLAUDE.md | Project hide, open by path, path completion | gui_api.py project_hide, open_path, path_complete; app.js open-project dialog | POST /v1/projects/{id}/hide, GET /v1/folders, POST /v1/projects | covered | S | port | hide and folder suggestions are on the World page and in the terminal screen | Built (fyq1782). Opening a folder is adding it as a project, which needs a git repository. The World graph still draws a hidden project. |
| 33 | Claude Code managers | MCP servers manager (list, detail, add, remove) | mcp.py; gui_api.py mcp_get, mcp_detail, mcp_add, mcp_remove | GET /v1/opt-ins/available and POST /v1/opt-ins; Control > Resources; TUI | covered | L | port | owner Q469: switch on and off, no adding or removing | Built (fyq1776): the servers of an account or a project listed with their state and a switch. |
| 34 | Claude Code managers | Plugins and marketplaces manager | plugins.py; gui_api.py plugins, plugin_install, plugin_remove, plugin_marketplace_add, plugin_marketplace_remove, provenance | GET /v1/opt-ins/available and POST /v1/opt-ins; Control > Resources; TUI | covered | L | port | owner Q469: switch on and off, no installing and no marketplaces | Built (fyq1776): installed plugins listed with what they bring and a switch. |
| 35 | Claude Code managers | Skills manager (library, create, install, remove) | skills.py, skillscan.py; gui_api.py skills_* | GET /v1/opt-ins/available; Control > Resources; TUI | covered | M | port | owner Q469: switch on and off, no create or install | Built (fyq1776): skills shown under the plugin or settings that bring them, switched with it; a switch per skill is not built. |
| 36 | Claude Code managers | Subagents library and editor | agents.py; gui_api.py agents_library, agent_read, agent_create, agent_delete, agents_session | none | missing | M | owner | no V1 surface; scope call | No subagent library route. Subagent hits only in archeus/harnesses/claude_code/adapter.py and surfaces/Mission.tsx (run context). Confirmed missing. |
| 37 | Claude Code managers | Hooks manager (templates, toggle, label, remove, purge) | hooks.py, hookrules.py; gui_api.py hooks_* | archeus/harnesses/hook.py installs per-execution hooks; no manager route | partial | M | port | plan section 5: V1 owns hook installation; the manager screen moves with it | V1 hook installer is archeus/harnesses/hook.py; claude_code/hook.py does not exist (V1 column corrected). No hook manager route. Partial kept. |
| 38 | Claude Code managers | Output styles manager | outputstyles.py; gui_api.py output_style_* | none | missing | S | owner | small; keep only if the user uses output styles | No output-style hit in archeus/ or clients/app/src. Confirmed missing. |
| 39 | Claude Code managers | Statusline editor and render | statusline.py, statusline_cli.py; gui_api.py statusline, statusline_set | CLI statusline fast path only (archeus/cli/main.py) | partial | S | owner | rendering is cheap; keep or drop is the user's call | archeus/cli/main.py:5 names a statusline fast path; no statusline editor route. Status corrected missing to partial. |
| 40 | Claude Code managers | Permission deny-rule scan and apply; automode config | denygen.py, automode.py; gui_api.py deny_scan, deny_apply, automode* | GET /v1/policies (V1 rules are a different model) | missing | M | owner | writes Claude Code permission files; needs a policy decision | - |
| 41 | Claude Code managers | Claude Code settings editor | ccsettings.py; gui_api.py cc_settings_get, cc_settings_set | harnesses/sources.py reads settings sources; V1 never edits global settings | partial | M | leave | plan section 5: V1 does not write global settings | - |
| 42 | Claude Code managers | Versions and update checks | versions.py; gui_api.py versions | GET /v1/version, GET /v1/updates, POST /v1/updates/check | covered | S | port | versions and update checks are in Control > About and the terminal screen | Built (fyq1775): archeus and Claude Code are checked when a person asks; Codex and pi show the installed version and the update command only (no release feed). A notice outside Control is not built. Plugins are rows 33 to 35. |
| 43 | Claude Code managers | Background agents, disk usage and disk GC | diskgc.py; gui_api.py background_agents, disk, disk_gc | POST /v1/disk-cleanup/preview and /apply; Control > About in the app and the terminal | partial | M | owner | deletes disk content; the user decides what may be removed | Disk usage and clean-up built (fyq1777, Q469): the list first, then removal of exactly that list; caches selected, old conversations not (core/application/cleanup.py over diskgc.py). Background agents are not ported. |
| 44 | Loops, logs and history | Loops: start, stop, loop.md | loops.py; gui_api.py loops, loop_start, loop_stop, loop_md_get, loop_md_set | GET /v1/automations, GET /v1/automations/{id}/simulate, state routes | partial | M | port | automations cover scheduled work; the loop.md file and /loop start are not mapped | routes.py:1364 is GET /v1/automations/{id}/simulate, not POST; V1 column corrected. Partial kept. |
| 45 | Loops, logs and history | Worklog entries | worklog.py, worklog_hook.py; gui_api.py worklog_get, worklog_set | legacy.worklog import as history only | partial | S | leave | plan section 2: worklog is REPLACED by the V1 event log | - |
| 46 | Loops, logs and history | Logs: own calls, background jobs, scheduler, proxy | gui_api.py logs; app.js Logs page | GET /v1/events, GET /v1/events/stream | covered | S | port | the Logs page shows the event log newest first, as the old page did; the old proxy and its log lines are not carried over | - |
| 47 | Repositories and worktrees | Worktrees board: list, diff, merge | worktrees.py; gui_api.py worktrees, worktree_diff, worktree_merge; app.js Repos tab | GET /v1/repositories/{id}/worktrees and /worktrees/diff; the project page (app and terminal); GET /v1/repositories/{id}/graph, /inspections | partial | L | port | migration gate lists it; merge and diff routes are not all there | Listing and comparing built (fyq1791): every worktree with its state, changed files, ahead and behind, who works there and shared files; working tree, staged and branch comparisons. Merging not built. Windows only: Core runs git in a project repository there alone. |
| 48 | Repositories and worktrees | Code review of a diff (working tree, staged, branch) | review.py; app.js Code Review tab; claude_sessions/main.py review verb | POST /v1/repositories/{id}/worktrees/review, beside the comparison of row 47 (app and terminal) | covered | S | port | one tool-less call on a worktree comparison; no review by an agent with tools | Built (fyq1795): POST /v1/repositories/{id}/worktrees/review reviews the working tree, staged or branch comparison of a worktree, findings at 80 confidence or more, kept as long as events. Not built: choosing the model, fixing findings, pull request comments, review on a schedule. Windows only, as the comparisons are. |
| 49 | Repositories and worktrees | Plan, then execute, then edit the plan | plan_execute.py; gui_api.py plan_last, plan_edit; app.js Plan to Execute tab | GET /v1/missions/{id}/plan, POST /v1/plans/{id}/edit, POST /v1/missions/{id}/start | partial | S | owner | missions cover plan, approve, execute; no route creates a plan | routes.py:1178 is GET /v1/missions/{id}/plan, not POST; no route creates a plan (1182 is POST /v1/plans/{id}/edit only). Status covered to partial, recommendation leave to owner. |
| 50 | Settings and surfaces | Launch defaults (effort, model, permission mode, window, plan and execute pair) | config.py; gui_api.py settings; app.js Launch page | Control default profile; **Defaults** on a project's page in both screens (tool, account, model, effort for new sessions; accounts, tools and cost ceiling for new missions) | partial | M | port | not ported: permission mode, window, the plan and execute pair | Project defaults built (fyq1788). |
| 51 | Settings and surfaces | Appearance: palette, skin, world, motion, transparency | themes.py; app.js Appearance page; web/motion.js | clients/app/src/state/appearance.js, styles/tokens.css | partial | M | owner | V1 design system decides the look; keep the user-facing switch or not | - |
| 52 | Settings and surfaces | Paths and limits (config folder, call spend, memory size) | paths.py; app.js Paths page | V1 budgets in policies (E-4); archeus/core/homes.py | partial | S | owner | budgets are a P22 policy item; the folder setting belongs to the legacy install | archeus/core/homes.py exists (V1 column path corrected from homes.py). Partial kept. |
| 53 | Settings and surfaces | Desktop notifications | notify.py | clients/app/src/state/notify.ts; App.tsx | covered | S | leave | already in the V1 client | - |
| 54 | Settings and surfaces | Guided tour | tour.py, web/tour.js; gui_api.py tour | none | missing | S | leave | P25 owns discoverability and docs | - |
| 55 | Settings and surfaces | Help page and key list | app.js pgHelp; claude_sessions/cli.py HELP | Control > Help (also `?` and the command bar); `?` and Control > Help in the terminal; keys from nav/keys.ts and RESERVED | covered | S | port | the wider keyboard parity item in the retirement gate is its own check | Built (fyq1789). |
| 56 | Settings and surfaces | Dashboard, flow, graph-lite and stage scene | gui_api.py dashboard, flow_live, graph_lite; web/stage.js, flow.js, instruments.js, cluster-spec.js | Now and World surfaces (new design) | covered | S | leave | plan section 2 says REPLACE; V1 has its own design | - |
| 57 | Settings and surfaces | Terminal UI: main menus, session menu, launch menus | ui.py, main.py run, session_menu.py, render.py, term.py | archeus/cli/tui (V1 TUI) | partial | L | owner | retirement gate needs keyboard parity for every destination; scope call | archeus/cli/tui/ (app.py, screens.py) exists. Partial confirmed; keyboard parity not run. |
| 58 | Settings and surfaces | Open in editor, open V1, quit | gui_api.py open_editor, open_v1, quit; open_path | none | missing | S | leave | local shell actions; V1 has no equivalent need | No open-editor hit in archeus/ or clients/app/src. Confirmed missing. |
| 59 | Settings and surfaces | Health checks and allowlist | health.py; gui_api.py health, health_allowlist | GET /v1/health; archeus doctor (core/doctor.py) | partial | S | port | only the allowlist writer is missing; whether to port it is with the owner (Q489) | - |
| 60 | Settings and surfaces | Open a session in a terminal window | launch.py; term.py | POST /v1/sessions with `launch` | covered | S | port | New session is on the project page, in Control > Sessions and in the terminal screen (owner Q469) | Built (fyq1778): tool, account, model and effort. Choosing the terminal program and extra command options are not built. |
| 61 | Settings and surfaces | Legacy CLI verbs: sync-accounts, review, recall, workspace-status, statusline | claude_sessions/main.py dispatch (lines 330-360); claude_sessions/cli.py | archeus CLI verbs (V1_VERBS in claude_sessions/cli.py) | partial | S | owner | some have V1 verbs; the rest retire with the legacy app | - |

## Totals per status (fyq956 recount: rows 39 and 49 changed; fyq1769: row 19 covered; fyq1767 and fyq1768: rows 3, 5, 26 and 29 covered; fyq1771: row 2 covered; fyq1773: row 25 covered; fyq1775: row 42 covered; fyq1776: rows 33, 34 and 35 covered; fyq1777: row 43 partial; fyq1778: row 60 covered; fyq1780: row 12 covered; fyq1782: row 32 covered; fyq1786: row 24 covered; row 46 covered by fyq1766 and row 11 covered, both checked in fyq1785; fyq1789: row 55 covered; fyq1787: rows 1 and 9 covered; row 15 covered by fyq1766; fyq1788: row 50 partial, project defaults built; fyq1795: row 48 covered)

| Status | Rows |
|---|---|
| covered | 29 |
| partial | 21 |
| missing | 11 |
| all rows | 61 |

## Totals per recommendation

| Recommendation | Rows |
|---|---|
| port | 32 |
| leave | 13 |
| owner | 16 |

## Estimate for the port rows (fyq949, uncalibrated: superseded by fyq956 below)

The 26 port rows come to **46 days low, 73 days likely, 121 days high**. Not calibrated: the day values are not measured, and fyq956 found them about 10 times too high for the port cards (see the calibrated section).

Day values per size: S = 0.5 / 1 / 2 days, M = 2 / 3 / 5 days, L = 5 / 8 / 12 days (low / likely / high). The rows marked `owner` are not in this sum: the user must decide them first, and they could add more days.

Port rows by size: S 10, M 13, L 3.

## Decisions the owner has to make

- Prompt history: gui_api.py prompt_history. No V1 read of prompt history was found; keep or drop is the user's call.
- Provider profiles and failover proxy (add, save, delete, serve, stop): failover.py. A separate proxy service; the user decides whether it stays a sidecar or moves into Core.
- Codex and pi harness screens: codex.py. P23 owns Codex; pi has no V1 plan yet.
- Auto-memory schedule and scanner toggles: gui_api.py memory_toggles, memory_auto_get, memory_auto_set, memory_autoscan, memory_active. Plan section 5 retires the legacy scheduler; the V1 scheduler is not designed.
- CLAUDE.md version history and restore: gui_api.py history, history_diff, history_restore. Restoring a user's instruction file is a write to a user file; the rule needs a decision.
- Context audit: prune, compact, protect: ctxaudit.py. Prune and compact write files; the policy for what may be removed is the user's.
- Conventions: pin and sync: conventions.py. Promotes project notes into the global file; keep or drop.
- Subagents library and editor: agents.py. No V1 surface; scope call.
- Output styles manager: outputstyles.py. Small; keep only if the user uses output styles.
- Statusline editor and render: statusline.py, statusline_cli.py. Rendering is cheap; keep or drop is the user's call.
- Permission deny-rule scan and apply; automode config: denygen.py, automode.py. Writes Claude Code permission files; needs a policy decision.
- Background agents: clientstate.py daemon_roster and teams; keep or drop is the user's call. Disk usage and clean-up were decided (Q469) and built (fyq1777).
- Appearance: palette, skin, world, motion, transparency: themes.py. V1 design system decides the look; keep the user-facing switch or not.
- Paths and limits (config folder, call spend, memory size): paths.py. Budgets are a P22 policy item; the folder setting belongs to the legacy install.
- Terminal UI: main menus, session menu, launch menus: ui.py, main.py run, session_menu.py, render.py, term.py. Retirement gate needs keyboard parity for every destination; scope call.
- Legacy CLI verbs: sync-accounts, review, recall, workspace-status, statusline: claude_sessions/main.py dispatch (lines 330-360). Some have V1 verbs; the rest retire with the legacy app.

## Calibrated estimate (fyq956)

Phase P22, kind research, card fyq956. Base 5d2897b4. The fyq949 day table above is kept for the record and is not used: the card-time data below does not support it.

### Basis (measured)

- `.collab/roadmap/time-log.jsonl`, 1475 records. Haiku build (104 records): active median 0.15 h, p25 0.05 h, p75 0.70 h, mean rounds 1.46. Haiku fix (628 records): active median 0.50 h, p25 0.30 h, p75 1.20 h. Claude merge (5 records): median 0.10 h; the brief's 0.1 h per card for coordinator review and merge is used.
- Cards per row: a route, a SPA surface, a CLI verb or a migration counts as one card; one card is one defect or one small feature with a red test.
- Per card: low = build p25 + merge 0.10 = 0.15 h. Likely = build median + fix median x (mean rounds - 1 = 0.46) + merge 0.10 = 0.48 h. High = build p75 + fix p75 (one fix round) + merge 0.10 = 2.00 h.
- Time-stats factors (`time-stats.md`: haiku build x0.4, haiku fix x0.6 on likely) are not applied: the medians above are measured active time, not estimates.
- Claude day: `ESTIMATION-RULES.md` gives no hours per day. `roadmapuild\mix.js:11` sets `caps.claude` to 3.5 full working days a week, and `build.js:99-100` divides by 7 for a per-calendar-day share. The "1 Claude day = 7 h" figure is therefore the brief's assumption, not a quoted rule. Days below = hours / 7.
- Excluded: the owner rows (decided first), wait and machine time, and design time for the L items (SPA screens, the worktree board). The medians come from mostly small cards, so the L items are likely under-stated.

### Per row (port rows only)

| # | Feature | Cards | Card breakdown | Low h | Likely h | High h |
|---|---|---|---|---|---|---|
| 1 | Session list and filters in the SPA | 2 | SPA list surface; filter and search wiring | 0.30 | 0.96 | 4.00 |
| 3 | Export a session transcript | 2 | export route; SPA export action | 0.30 | 0.96 | 4.00 |
| 5 | Stored transcript read | 2 | stored transcript route; SPA transcript view | 0.30 | 0.96 | 4.00 |
| 8 | Launch options and presets | 3 | SPA launch dialog; harness, model, effort, permission and sandbox fields; presets store | 0.45 | 1.44 | 6.00 |
| 9 | Resume and attach operator flow | 2 | SPA resume and attach flow; link CLI verb | 0.30 | 0.96 | 4.00 |
| 11 | Session brief dismiss and card | 2 | dismiss route; SPA brief card | 0.30 | 0.96 | 4.00 |
| 12 | Checkpoint diff | 2 | diff route; SPA diff view | 0.30 | 0.96 | 4.00 |
| 14 | Account sync and terminal login | 2 | sync route; terminal login flow | 0.30 | 0.96 | 4.00 |
| 15 | Usage per day and per project | 2 | usage route parameters; SPA usage view | 0.30 | 0.96 | 4.00 |
| 19 | Model catalogue GET /v1/models | 2 | Core models route; harness model list migration | 0.30 | 0.96 | 4.00 |
| 20 | Harness setup and update actions | 2 | setup route; update route | 0.30 | 0.96 | 4.00 |
| 22 | Memory map screen | 4 | memory map surface; entity panel; progress route; graph wiring | 0.60 | 1.92 | 8.00 |
| 24 | Lessons review queue screen | 1 | SPA review queue surface | 0.15 | 0.48 | 2.00 |
| 25 | CLAUDE.md view, blocks and cost | 3 | read route; block save via refactored claude_md; SPA tab | 0.45 | 1.44 | 6.00 |
| 29 | Global CLAUDE.md editor | 2 | get and put global file route; SPA page | 0.30 | 0.96 | 4.00 |
| 31 | Extra paths and add-dirs edit | 2 | constraint edit route; SPA edit form | 0.30 | 0.96 | 4.00 |
| 32 | Project hide and path completion | 2 | hide route; path completion route | 0.30 | 0.96 | 4.00 |
| 37 | Hooks manager | 2 | hooks list and toggle route; SPA manager | 0.30 | 0.96 | 4.00 |
| 42 | Version and update check | 2 | update check route; SPA notice | 0.30 | 0.96 | 4.00 |
| 44 | Loops and loop.md | 2 | loop.md route; mapping to automations | 0.30 | 0.96 | 4.00 |
| 46 | Logs view | 1 | SPA logs surface over GET /v1/events | 0.15 | 0.48 | 2.00 |
| 47 | Worktrees board | 4 | worktree list route; diff route; merge route; SPA board | 0.60 | 1.92 | 8.00 |
| 48 | Review target choice | 2 | target parameter on review route; SPA picker | 0.30 | 0.96 | 4.00 |
| 50 | Project launch defaults | 2 | project defaults route; SPA settings section | 0.30 | 0.96 | 4.00 |
| 55 | Help page and keyboard parity | 2 | help content; TUI key parity | 0.30 | 0.96 | 4.00 |
| 59 | Health allowlist | 2 | allowlist route; SPA section | 0.30 | 0.96 | 4.00 |
| | **Total** | **56** | | **8.40** | **26.88** | **112.00** |

### Totals

- Hours: low **8.4 h**, likely **26.9 h**, high **112.0 h** for 56 cards.
- Claude days (7 h each): low **1.2**, likely **3.8**, high **16.0**.
- fyq949 uncalibrated: 46 / 73 / 121 days (about 322 / 511 / 847 h at 7 h per day). The calibrated likely total is about 19 times lower. The gap is in the S/M/L day values, which were not measured.
