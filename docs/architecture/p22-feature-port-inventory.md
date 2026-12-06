# P22 feature port inventory: old app to V1

Read-only research (card fyq949, phase P22, kind research). No code changed. Base: staging head e6ea6071.

Old app is `claude_sessions/` (terminal UI in `ui.py` and `main.py`, GUI in `web/` with routes in `gui_api.py`, CLI verbs in `cli.py` and `main.py`). V1 is `archeus/` (Core API in `archeus/api/routes.py`, CLI in `archeus/cli`, SPA in `clients/app/src`).

How the status was judged: route names come from `archeus/api/routes.py`, and module and surface names from grep. The SPA screens were not run. A row marked `covered` means a V1 route or surface exists for the same job. `partial` means part of it exists. The retirement checklist in `docs/architecture/migration-plan.md` section 6 is the reference for what must end up covered.

Recommendation: `port` = build it in V1 for the retirement gate; `leave` = already covered, or replaced by V1 design, or not needed; `owner` = the user must choose before anyone estimates it.

| # | Area | Feature | Where in the old app | V1 equivalent | Status | Size to port | Recommendation | Reason |
|---|---|---|---|---|---|---|---|---|
| 1 | Sessions list and search | Session list across all accounts for a project (open, filter) | claude_sessions/web/app.js TABS 'sessions'; gui_api.py session_meta, sessions.py | GET /v1/sessions, GET /v1/sessions/{id} | partial | M | port | list and detail routes exist; the SPA list and filters are not built |
| 2 | Sessions list and search | Rename, archive, restore, delete a session | gui_api.py session_archive, session_restore, session_delete, archived; session_menu.py | none | missing | S | owner | deleting or archiving local transcripts is a data-retention call |
| 3 | Sessions list and search | Export a session transcript | gui_api.py session_export | none | missing | S | port | a file export; no data decision involved |
| 4 | Sessions list and search | Session tags and changed files | gui_api.py tags_get, tags_set, changed_files | none | missing | S | leave | only the legacy list uses them; V1 history is the event log |
| 5 | Sessions list and search | Transcript view | gui_api.py transcript; transcript.py, transcripts.py | GET /v1/executions/{id}/stream, GET /v1/conversations/{id}/messages | partial | M | port | live stream exists; reading a stored transcript is not a route |
| 6 | Sessions list and search | Full-text search over every transcript | gui_api.py search_index; search.py, lexical.py | GET /v1/search | covered | S | leave | already in V1; check that it searches transcripts, not only V1 rows |
| 7 | Sessions list and search | Prompt history | gui_api.py prompt_history | none | missing | S | owner | no V1 read of prompt history was found; keep or drop is the user's call |
| 8 | Resume and hand-off | Launch a new session (harness, model, effort, permission mode, sandbox, presets) | gui_api.py launch, job_start, inject_launch; launch.py build_launch_command; app.js launch dialog | POST /v1/sessions (create_session); core/application/sessions.py open_session | partial | L | port | create route exists; the full launch options and presets are not in the SPA |
| 9 | Resume and hand-off | Resume, continue, attach an existing session | session_menu.py sessions_menu; main.py; gui_api.py launch | GET /v1/sessions/{id}/resume is not a route; POST /v1/sessions/{id}/resume and /link | partial | M | port | resume and link routes exist; the operator flow is not built |
| 10 | Resume and hand-off | Hand a session off to another installed harness | gui_api.py handoff path; session_menu.py | POST /v1/sessions/{id}/handoff, POST /v1/executions/{id}/handoff | covered | S | leave | routes exist; the source session is left intact per ADR-0023 |
| 11 | Resume and hand-off | Session brief (summary, dismiss) | gui_api.py brief, brief_dismiss; brief.py | POST /v1/sessions/{id}/brief | partial | S | port | brief route exists; dismiss and the UI card are not verified |
| 12 | Resume and hand-off | Checkpoints and checkpoint diff | gui_api.py checkpoints, checkpoint_diff; checkpoints.py | GET /v1/executions/{id}/checkpoints; no diff route | partial | M | port | list exists; diff between checkpoints is missing |
| 13 | Accounts and usage | Accounts list, state and health | gui_api.py accounts_get; accounts.py; app.js Accounts page | GET /v1/accounts, GET /v1/accounts/{id}/state; Control > Accounts | covered | S | leave | already in V1 Control |
| 14 | Accounts and usage | Add account, account sync, terminal login | gui_api.py accounts_post, accounts_sync, accounts_terminal | POST /v1/accounts (register_account) exists; sync and terminal login are not routes | partial | M | port | registration exists; the provisioning sync and login flow are not |
| 15 | Accounts and usage | Usage per account, window, project and day | usage.py; gui_api.py usage_daily, usage_plan, usage_projects, usage_project; app.js Usage & cost | GET /v1/usage | partial | M | port | one usage route exists; per-day and per-project views are not verified |
| 16 | Accounts and usage | Client usage and client project usage | gui_api.py client_usage, client_project; client_state | none | missing | S | leave | fold into the usage view; no separate screen needed |
| 17 | Accounts and usage | Account rotation on limit with notice | limit_hook.py; quota.py; rotate.py; gui_api.py rotate_state | router fallback; GET /v1/route-decisions; state/notify.ts | covered | S | leave | V1 router does the rotation; notification path exists in the SPA |
| 18 | Accounts and usage | Provider profiles and failover proxy (add, save, delete, serve, stop) | failover.py; gateway.py; proxy_base.py; omniroute.py; ui.py _failover_menu; gui_api.py provider_* | archeus/node/broker.py provider_proxy path; GET /v1/provider-terms | partial | L | owner | a separate proxy service; the user decides whether it stays a sidecar or moves into Core |
| 19 | Accounts and usage | Model catalogue and harness model lists | models.py; gui_api.py provider_models, harness_models | none; P22 plan moves the catalogue into Core as GET /v1/models (not built) | missing | M | port | already planned in the P22 orchestration foundations |
| 20 | Accounts and usage | Harness setup, doctor and update | gui_api.py harness_setup, harness_doctor, harness_update; main.py _harnesses_screen | GET /v1/harnesses, GET /v1/health; archeus doctor verb | partial | M | port | read side exists; setup and update actions are not routes |
| 21 | Accounts and usage | Codex and pi harness screens | codex.py; pi.py; app.js HARNESS_TABS | archeus/harnesses/claude_code only; Codex adapter planned for P23 | missing | L | owner | P23 owns Codex; pi has no V1 plan yet |
| 22 | Project memory and CLAUDE.md | Project memory graph and entity view | memory.py, memhub.py, memory_map; gui_api.py memory_map, memory_entity, memory_state, memory_progress; app.js Memory tab | GET /v1/knowledge, GET /v1/world/graph; components/Relations.tsx | partial | L | port | knowledge and graph exist; the memory map screen is a new build |
| 23 | Project memory and CLAUDE.md | Auto-memory schedule and scanner toggles | gui_api.py memory_toggles, memory_auto_get, memory_auto_set, memory_autoscan, memory_active | none | missing | M | owner | plan section 5 retires the legacy scheduler; the V1 scheduler is not designed |
| 24 | Project memory and CLAUDE.md | Lessons: extract, review, confirm, reject, decay | lessons.py; gui_api.py lessons_get, lessons_post | POST /v1/knowledge/{id}/confirm, reject, retract, supersede; POST /v1/knowledge/consolidate | partial | M | port | lifecycle actions exist; a review queue screen is not verified |
| 25 | Project memory and CLAUDE.md | CLAUDE.md view and blocks, with cost | claude_md.py; gui_api.py claude_md_get, claude_md_save, claude_md_scaffold; app.js CLAUDE.md tab | none as a route; harnesses/sources.py reads CLAUDE.md hashes | missing | M | port | plan section 5 says V1 writes these blocks through a refactored claude_md |
| 26 | Project memory and CLAUDE.md | CLAUDE.md version history and restore | gui_api.py history, history_diff, history_restore; ctxaudit.py | none | missing | M | owner | restoring a user's instruction file is a write to a user file; the rule needs a decision |
| 27 | Project memory and CLAUDE.md | Context audit: prune, compact, protect | ctxaudit.py; gui_api.py ctxaudit, ctxaudit_prune_preview, ctxaudit_compact, ctxaudit_protect | GET /v1/context/preview, GET /v1/context/{id} (read only) | partial | M | owner | prune and compact write files; the policy for what may be removed is the user's |
| 28 | Project memory and CLAUDE.md | Recall preview and per-prompt context injection | recall.py, recall_hook.py, context_inject.py; gui_api.py recall_preview | GET /v1/context/preview; context package for hooks (planned at cutover) | covered | S | leave | preview route exists; hook injection is owned by the harness integration |
| 29 | Project memory and CLAUDE.md | Global CLAUDE.md editor | gui_api.py global_claude_md, global_claude_md_save; app.js Global CLAUDE.md page | none | missing | S | port | a single text file save; small |
| 30 | Project memory and CLAUDE.md | Conventions: pin and sync | conventions.py; gui_api.py conventions, conventions_pin, conventions_sync | none | missing | S | owner | promotes project notes into the global file; keep or drop |
| 31 | Project memory and CLAUDE.md | Extra paths and add-dirs per project | gui_api.py extra_paths_*, add_dirs_*; ui.py paths_menu | GET /v1/projects/{id}/constraints (read) | partial | S | port | constraints read exists; edit route is not |
| 32 | Project memory and CLAUDE.md | Project hide, open by path, path completion | gui_api.py project_hide, open_path, path_complete; app.js open-project dialog | GET /v1/projects, POST /v1/projects, GET /v1/projects/{id} | partial | S | port | create and list exist; hide and path completion are not |
| 33 | Claude Code managers | MCP servers manager (list, detail, add, remove) | mcp.py; gui_api.py mcp_get, mcp_detail, mcp_add, mcp_remove | POST /v1/opt-ins (MCP server opt-in per account or project) | partial | L | owner | V1 uses opt-in policy; a manager screen is new scope |
| 34 | Claude Code managers | Plugins and marketplaces manager | plugins.py; gui_api.py plugins, plugin_install, plugin_remove, plugin_marketplace_add, plugin_marketplace_remove, provenance | POST /v1/opt-ins (plugin opt-in) | partial | L | owner | installing plugins from marketplaces is a supply-chain decision |
| 35 | Claude Code managers | Skills manager (library, create, install, remove) | skills.py, skillscan.py; gui_api.py skills_* | POST /v1/opt-ins (skill opt-in); harnesses/claude_code/tools.py | partial | M | owner | V1 gates skills by opt-in; install and create UI is undecided |
| 36 | Claude Code managers | Subagents library and editor | agents.py; gui_api.py agents_library, agent_read, agent_create, agent_delete, agents_session | none | missing | M | owner | no V1 surface; scope call |
| 37 | Claude Code managers | Hooks manager (templates, toggle, label, remove, purge) | hooks.py, hookrules.py; gui_api.py hooks_* | archeus/harnesses/claude_code/hook.py installs per-execution hooks; no manager route | partial | M | port | plan section 5: V1 owns hook installation; the manager screen moves with it |
| 38 | Claude Code managers | Output styles manager | outputstyles.py; gui_api.py output_style_* | none | missing | S | owner | small; keep only if the user uses output styles |
| 39 | Claude Code managers | Statusline editor and render | statusline.py, statusline_cli.py; gui_api.py statusline, statusline_set | CLI statusline fast path only (archeus/cli/main.py) | missing | S | owner | rendering is cheap; keep or drop is the user's call |
| 40 | Claude Code managers | Permission deny-rule scan and apply; automode config | denygen.py, automode.py; gui_api.py deny_scan, deny_apply, automode* | GET /v1/policies (V1 rules are a different model) | missing | M | owner | writes Claude Code permission files; needs a policy decision |
| 41 | Claude Code managers | Claude Code settings editor | ccsettings.py; gui_api.py cc_settings_get, cc_settings_set | harnesses/sources.py reads settings sources; V1 never edits global settings | partial | M | leave | plan section 5: V1 does not write global settings |
| 42 | Claude Code managers | Versions and update checks | versions.py; gui_api.py versions | GET /v1/version | partial | S | port | version read exists; update checks for archeus and Claude Code are not |
| 43 | Claude Code managers | Background agents, disk usage and disk GC | diskgc.py; gui_api.py background_agents, disk, disk_gc | none verified | missing | M | owner | deletes disk content; the user decides what may be removed |
| 44 | Loops, logs and history | Loops: start, stop, loop.md | loops.py; gui_api.py loops, loop_start, loop_stop, loop_md_get, loop_md_set | GET /v1/automations, POST /v1/automations/{id}/simulate, state routes | partial | M | port | automations cover scheduled work; the loop.md file and /loop start are not mapped |
| 45 | Loops, logs and history | Worklog entries | worklog.py, worklog_hook.py; gui_api.py worklog_get, worklog_set | legacy.worklog import as history only | partial | S | leave | plan section 2: worklog is REPLACED by the V1 event log |
| 46 | Loops, logs and history | Logs: own calls, background jobs, scheduler, proxy | gui_api.py logs; app.js Logs page | GET /v1/events, GET /v1/events/stream | partial | S | port | event feed exists; a logs view is not built |
| 47 | Repositories and worktrees | Worktrees board: list, diff, merge | worktrees.py; gui_api.py worktrees, worktree_diff, worktree_merge; app.js Repos tab | GET /v1/repositories/{id}/graph, GET /v1/repositories/{id}/inspections, POST /v1/tasks/{id}/integration/abandon | partial | L | port | migration gate lists it; merge and diff routes are not all there |
| 48 | Repositories and worktrees | Code review of a diff (working tree, staged, branch) | review.py; app.js Code Review tab; claude_sessions/main.py review verb | POST /v1/missions/{id}/review; review mission template | partial | S | port | review mission exists; the target choice (tree, staged, branch) is not verified |
| 49 | Repositories and worktrees | Plan, then execute, then edit the plan | plan_execute.py; gui_api.py plan_last, plan_edit; app.js Plan to Execute tab | POST /v1/missions/{id}/plan, POST /v1/plans/{id}/edit, mission start | covered | S | leave | missions cover plan, approve, execute |
| 50 | Settings and surfaces | Launch defaults (effort, model, permission mode, window, plan and execute pair) | config.py; gui_api.py settings; app.js Launch page | Control default profile; project defaults planned in P22 (K12) | partial | M | port | P22 plan already lists project defaults |
| 51 | Settings and surfaces | Appearance: palette, skin, world, motion, transparency | themes.py; app.js Appearance page; web/motion.js | clients/app/src/state/appearance.js, styles/tokens.css | partial | M | owner | V1 design system decides the look; keep the user-facing switch or not |
| 52 | Settings and surfaces | Paths and limits (config folder, call spend, memory size) | paths.py; app.js Paths page | V1 budgets in policies (E-4); homes.py | partial | S | owner | budgets are a P22 policy item; the folder setting belongs to the legacy install |
| 53 | Settings and surfaces | Desktop notifications | notify.py | clients/app/src/state/notify.ts; App.tsx | covered | S | leave | already in the V1 client |
| 54 | Settings and surfaces | Guided tour | tour.py, web/tour.js; gui_api.py tour | none | missing | S | leave | P25 owns discoverability and docs |
| 55 | Settings and surfaces | Help page and key list | app.js pgHelp; claude_sessions/cli.py HELP | navigation table (nav/table.ts), command bar, V1 TUI | partial | S | port | the TUI keyboard parity item in the retirement gate is still open |
| 56 | Settings and surfaces | Dashboard, flow, graph-lite and stage scene | gui_api.py dashboard, flow_live, graph_lite; web/stage.js, flow.js, instruments.js, cluster-spec.js | Now and World surfaces (new design) | covered | S | leave | plan section 2 says REPLACE; V1 has its own design |
| 57 | Settings and surfaces | Terminal UI: main menus, session menu, launch menus | ui.py, main.py run, session_menu.py, render.py, term.py | archeus/cli/tui (V1 TUI) | partial | L | owner | retirement gate needs keyboard parity for every destination; scope call |
| 58 | Settings and surfaces | Open in editor, open V1, quit | gui_api.py open_editor, open_v1, quit; open_path | none | missing | S | leave | local shell actions; V1 has no equivalent need |
| 59 | Settings and surfaces | Health checks and allowlist | health.py; gui_api.py health, health_allowlist | GET /v1/health; archeus doctor (core/doctor.py) | partial | S | port | doctor exists; the allowlist is not |
| 60 | Settings and surfaces | Open a session in a terminal window | launch.py; term.py | claude_code harness adapter spawn | partial | S | owner | spawn path exists; whether a terminal window is still wanted is the user's call |
| 61 | Settings and surfaces | Legacy CLI verbs: sync-accounts, review, recall, workspace-status, statusline | claude_sessions/main.py dispatch (lines 330-360); claude_sessions/cli.py | archeus CLI verbs (V1_VERBS in claude_sessions/cli.py) | partial | S | owner | some have V1 verbs; the rest retire with the legacy app |

## Totals per status

| Status | Rows |
|---|---|
| covered | 8 |
| partial | 34 |
| missing | 19 |
| all rows | 61 |

## Totals per recommendation

| Recommendation | Rows |
|---|---|
| port | 26 |
| leave | 14 |
| owner | 21 |

## Estimate for the port rows

The 26 port rows come to **46 days low, 73 days likely, 121 days high**.

Day values per size: S = 0.5 / 1 / 2 days, M = 2 / 3 / 5 days, L = 5 / 8 / 12 days (low / likely / high). The rows marked `owner` are not in this sum: the user must decide them first, and they could add more days.

Port rows by size: S 10, M 13, L 3.

## Decisions the owner has to make

- Rename, archive, restore, delete a session: gui_api.py session_archive, session_restore, session_delete, archived. Deleting or archiving local transcripts is a data-retention call.
- Prompt history: gui_api.py prompt_history. No V1 read of prompt history was found; keep or drop is the user's call.
- Provider profiles and failover proxy (add, save, delete, serve, stop): failover.py. A separate proxy service; the user decides whether it stays a sidecar or moves into Core.
- Codex and pi harness screens: codex.py. P23 owns Codex; pi has no V1 plan yet.
- Auto-memory schedule and scanner toggles: gui_api.py memory_toggles, memory_auto_get, memory_auto_set, memory_autoscan, memory_active. Plan section 5 retires the legacy scheduler; the V1 scheduler is not designed.
- CLAUDE.md version history and restore: gui_api.py history, history_diff, history_restore. Restoring a user's instruction file is a write to a user file; the rule needs a decision.
- Context audit: prune, compact, protect: ctxaudit.py. Prune and compact write files; the policy for what may be removed is the user's.
- Conventions: pin and sync: conventions.py. Promotes project notes into the global file; keep or drop.
- MCP servers manager (list, detail, add, remove): mcp.py. V1 uses opt-in policy; a manager screen is new scope.
- Plugins and marketplaces manager: plugins.py. Installing plugins from marketplaces is a supply-chain decision.
- Skills manager (library, create, install, remove): skills.py, skillscan.py. V1 gates skills by opt-in; install and create UI is undecided.
- Subagents library and editor: agents.py. No V1 surface; scope call.
- Output styles manager: outputstyles.py. Small; keep only if the user uses output styles.
- Statusline editor and render: statusline.py, statusline_cli.py. Rendering is cheap; keep or drop is the user's call.
- Permission deny-rule scan and apply; automode config: denygen.py, automode.py. Writes Claude Code permission files; needs a policy decision.
- Background agents, disk usage and disk GC: diskgc.py. Deletes disk content; the user decides what may be removed.
- Appearance: palette, skin, world, motion, transparency: themes.py. V1 design system decides the look; keep the user-facing switch or not.
- Paths and limits (config folder, call spend, memory size): paths.py. Budgets are a P22 policy item; the folder setting belongs to the legacy install.
- Terminal UI: main menus, session menu, launch menus: ui.py, main.py run, session_menu.py, render.py, term.py. Retirement gate needs keyboard parity for every destination; scope call.
- Open a session in a terminal window: launch.py. Spawn path exists; whether a terminal window is still wanted is the user's call.
- Legacy CLI verbs: sync-accounts, review, recall, workspace-status, statusline: claude_sessions/main.py dispatch (lines 330-360). Some have V1 verbs; the rest retire with the legacy app.
