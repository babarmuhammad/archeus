# V2 notes: claim audit of the current desktop GUI and web client

Card fyq1435, phase A1, kind docs. Checked at `bfff19d9` (worktree `D:/archeus-worktrees/pv20-fyq1435`, branch `pv20-fyq1435`). Docs only: no product code, no test run, no network. Each STALE marker added in this round is dated 2026-12-11 and sits after the sentence it contradicts. No claim was reworded or deleted. Cite drift (a right behaviour at a wrong line) is recorded in the verdict column as "HOLDS (cite drift)"; a cite that points at the wrong code while the claim itself holds is "HOLDS (cite wrong)".

## Method

1. Scope: the V2 design notes under `docs/research/` that match `2026-12-pv*`, `2026-12-xr*` or `2026-12-v2-*` with `-note`, `-draft` or `-entry*`, and that mention the desktop GUI or web client: `git grep` for `gui.py`, `gui_qt`, `gui_api`, `gui_html`, `app.js`, `clients/`, `service worker`, `SPA`, `tray`, `hotkey`, `the GUI`, `web client`, `web/`, `sw.js`, `index.html`, `manifest`, `QtWebEngine`, `PyQt6`, `desktop shell`, `the shell`. The bare word "window" was too broad (it matches almost every note) and was not used as a search term; the notes that matched it only through prose were read for GUI content and found none. Hits in 19 notes: pv1, pv2, pv3, pv4, pv5, pv8, pv9, pv12, pv14, pv15, pv16, pv17, pv27, pv28, v2-a1, v2-m11, v2-microphone-threat-entry-draft, xr7, xr8. Round records (`v2-notes-consistency-r*`, `v2-doc-audit-r*`, `v2-cite-sweep-r*`, `v2-notes-weak-cites-r*`) and `docs/architecture` were skipped.
2. Claims already verdicted in the four earlier audits (their tables, by note:line) were skipped: pv5:4, pv5:41-42, pv5:57-59, pv5:114-115, pv15:25, pv15:47, pv15:119 (API-auth audit); pv3:53 and pv28:28 (API-auth); the chat-confirm note in full (conversation audit); pv24:259 and others outside GUI scope.
3. Code read at `bfff19d9`: `claude_sessions/gui.py` (lines 756, 799-803, 1381-1430 read by grep); `claude_sessions/gui_qt.py` (imports, tray lines 243-248, activation 344-345, the `_origin` check 66-72, comment 101); `claude_sessions/gui_api.py` (the route table 5271-5354, install calls 2464-2538, memory budget 2396-2399, recall preview 3242-3250, summarise 3376, sharpen 3797-3860, `_run_cancellable` 57-86); `claude_sessions/mcp.py` (get_mcp_status 31-96, mcp_cli 390, _list_servers 426); `claude_sessions/provision.py` (353-355); `claude_sessions/llmcall.py:138`; `clients/app/src/state/present.ts` (20-51); `clients/app/src/surfaces/Mission.tsx` (348-356, 473-483); `clients/app/src/surfaces/Now.tsx` (317, 552-590, 779); `clients/app/src/api/generated.ts` (640-759, 1291-1301, 1695); `claude_sessions/web/app.js` (5572); `claude_sessions/web/stage.js` (1756, 2636); `tests/test_stage.py:1188`; `archeus/cli/gui.py` (28, 38, 198-205, 228-233); `pyproject.toml:81`; `tools/probe_hotkey.py` (1-3, 54-74, 142); `tools/probe_qt.py:443-446`; `tests/v2_research/test_fyq1393_a0c_rows.py:37-38`; `tools/v2_research/a0c_run/q2_run.py:1`.
4. Files named in the brief exist (`git ls-files`): `claude_sessions/gui.py`, `claude_sessions/gui_qt.py`, `claude_sessions/gui_api.py`, `claude_sessions/web/app.js`, and the `clients/` tree (`clients/app/...`). `claude_sessions/gui_html.py` also exists and was not named. Every other file read exists too.
5. For every sentence in scope that states what the code does today, the cited code was opened and the behaviour traced through the branch that decides it. Proposals ("would", "should", "proposed", "recommend", options, owner questions, mitigations) are out of scope and are not in the table.
6. Voice-code search: a word-bounded `git grep -i -w` for `vad`, `stt`, `speech`, `microphone`, `silero`, `getusermedia`, `whisper` over `archeus`, `claude_sessions` and `clients/app/src` (vendor JS excluded), because an unbounded search matched substrings (`advance`, `vendor`). Only `whisper` in prose remains.
7. Verdict rule: HOLDS (the behaviour the sentence states is what the code does; a line-number error alone is cite drift); CONTRADICTED (the stated behaviour is not what the code does; the code line is given); UNCLEAR (the code read does not settle it, reason given).
8. Each CONTRADICTED row got a dated STALE marker after its sentence in the `[STALE at <sha>, <date> (<card>): ...]` form. No other edit was made in the notes.

## Table

Columns: note:line | claim (short) | verdict | code line at `bfff19d9`. Note short names: pv1 = `2026-12-pv1-benchmark-gate-plan.md`; pv2 = `2026-12-pv2-voice-capture-vad-stt-design-note.md`; pv5 = `2026-12-pv5-tray-hotkey-design-note.md`; pv8 = `2026-12-pv8-skill-trust-design-note.md`; pv9 = `2026-12-pv9-truncation-sites-note.md`; pv12 = `2026-12-pv12-own-call-retry-evidence-note.md`; pv14 = `2026-12-pv14-telemetry-off-verification-design-note.md`; pv15 = `2026-12-pv15-spoken-attention-design-note.md`; pv16 = `2026-12-pv16-desktop-shell-probe-note.md`; pv17 = `2026-12-pv17-mcp-server-tool-design-note.md`; pv27 = `2026-12-pv27-resource-gate-adr-draft.md`; pv28 = `2026-12-pv28-mission-cards-design-note.md`; v2-m11 = `2026-12-v2-m11-stt-model-pin-note.md`; v2-mt-draft = `2026-12-v2-microphone-threat-entry-draft.md`; xr7 = `2026-12-xr7-message-modality-design-note.md`; xr8 = `2026-12-xr8-design-note.md`.

| note:line | claim | verdict | code line |
|---|---|---|---|
| pv5:4 | pause_all handler is routes.py:185; SHELL_SCOPES is gui.py:28 | HOLDS | `archeus/api/routes.py:185` (`def pause_all`); `archeus/cli/gui.py:28` |
| pv5:34-35 | the V1 shell in archeus/cli/gui.py holds control scope | HOLDS | `archeus/cli/gui.py:28` (`SHELL_SCOPES = ['observe', 'control']`) |
| pv5:47 | the Qt shell's hotkey behaviour is not in any source | HOLDS | `git grep` for RegisterHotKey, hotkey, key listener: no hit in `claude_sessions/gui_qt.py`, `claude_sessions/gui.py`, `archeus/cli/gui.py` |
| pv5:49 | PyQt6 is the `gui` extra at pyproject.toml:81 | HOLDS | `pyproject.toml:81` (`gui = ["PyQt6", "PyQt6-WebEngine"]`) |
| pv5:101-103 | probe release returns without closing at tools/probe_hotkey.py:68-69; toggle is the default at :142 | HOLDS | `tools/probe_hotkey.py:68-69` (`if not down: return []`); `:142` (`default="toggle"`) |
| pv5:139-140 | pynput is not in pyproject.toml; grep the repo for it | HOLDS | `git grep -i pynput`: hits only in `docs/research/`; no line in `pyproject.toml` |
| pv5:155 | the shell maps an unreadable Core to None (gui.py:204-205) | HOLDS (cite drift) | `archeus/cli/gui.py:204-205` (`except (client.CoreError, TimeoutError)` then `return None`; def `attention` at :198) |
| pv5:155 | the tray then shows the plain icon (gui_qt.py:247-248) | HOLDS | `claude_sessions/gui_qt.py:247-248` (`n = shell.attention()`, `tray.setIcon(alert if n else plain)`) |
| pv16:31 | the `gui` extra lists PyQt6 and PyQt6-WebEngine | HOLDS | `pyproject.toml:81` |
| pv16:32 | PyQt6 imports in the shell at gui_qt.py:76-79, :166-169 (QtWidgets, WebEngineWidgets, WebEngineCore, QtGui, QtCore) | HOLDS (cite wrong) | imports at `claude_sessions/gui_qt.py:105-108`, `:131`, `:211-215` (all five modules); :76-79 is docstring text |
| pv16:33 | tray icon created at gui_qt.py:197 (`QSystemTrayIcon(plain, app)`) | HOLDS (cite drift) | `claude_sessions/gui_qt.py:243` |
| pv16:34 | tray activation at gui_qt.py:294; click on the icon shows the window | HOLDS (cite drift) | `claude_sessions/gui_qt.py:344-345` (`Trigger` calls `show()`) |
| pv16:35 | archeus/cli/gui.py:230-233 prints an install hint when PyQt6 or WebEngine is missing | HOLDS (cite drift) | `archeus/cli/gui.py:229-233` (print at :232) |
| pv16:36 | optional-import comments at config.py:106-109 and gui.py:756; PyQt6 is optional, plain installs never import it | HOLDS (cite wrong) | comments at `claude_sessions/config.py:119`, `:122` and `claude_sessions/gui.py:799-803`; gui.py:756 is the `gui_api` import. Code says "most pip installs never reach gui_qt", not "never" |
| pv16:40 | no permission handler, featurePermission, permissionRequested or MediaAudio in gui_qt.py | HOLDS | `git grep` for those names: no hit in `claude_sessions/gui_qt.py`, `claude_sessions/gui.py`, `archeus/cli/gui.py` |
| pv16:47 | not found: any scratch CSP test, any Silero WASM load in the repo | CONTRADICTED | `tools/v2_research/a0c_run/q2_run.py:1` (Silero VAD in QtWebEngine under a test CSP); `tests/v2_research/test_fyq1393_a0c_rows.py:37-38` (pins the Q2 arm CSPs). [STALE marker added] |
| pv16:52 | not found: a tray-specific idle pass line in any ADR or test | HOLDS | `git grep -i tray` in `tests/` and `docs/architecture/decisions/` with idle/cpu/wake: no hit |
| pv16:56 | not found: RegisterHotKey, a global hotkey or a hotkey handler in gui_qt.py or archeus/cli/gui.py | HOLDS | `git grep`: no hit in those files (the only hotkey code is `tools/probe_hotkey.py`) |
| pv14:148-149 | the repo only sets QTWEBENGINE_CHROMIUM_FLAGS for GPU behaviour, at gui_qt.py:72 and probe_qt.py:443-446 | CONTRADICTED | `claude_sessions/gui_qt.py:72` is the origin check in `_origin` (`return url_origin[0] in ('http', 'https', 'data') ...`), not a setter; the only assignment is `tools/probe_qt.py:444` (`os.environ[...] = ...`). [STALE marker added] |
| pv14:291 | tools/probe_hotkey.py:1-3: stdlib-only probe, docstring says "no audio, no network" | HOLDS | `tools/probe_hotkey.py:1-2` (docstring); imports `:5-10` (argparse, ctypes, re, sys, time, typing) |
| pv14:296 | gui_qt.py:72 and probe_qt.py:443-446 are the only place the repo sets QTWEBENGINE_CHROMIUM_FLAGS | CONTRADICTED | as pv14:148-149: `gui_qt.py:72` does not set it; `gui_qt.py:101` is a comment; the only assignment is `tools/probe_qt.py:444`. [STALE marker added] |
| pv1:91 | probe_hotkey.py is stdlib-only and says "no audio, no network" in its docstring (lines 1-3) | HOLDS | `tools/probe_hotkey.py:1-2`; imports `:5-10` are all stdlib |
| pv1:98 | clients/app/test/fixtures holds parity JSON; tests/fixtures holds skillscan and secrets fixtures; no audio tracked | HOLDS | `git ls-files`: `clients/app/test/fixtures/parity.json`; `tests/fixtures/skillscan/`, `tests/fixtures/persisted_secrets/`; no `wav/flac/mp3/ogg/m4a/opus/webm/aiff` tracked |
| pv2:40 | a search of archeus, claude_sessions and clients for whisper, getUserMedia, silero, vad, stt, microphone, speech finds no voice code; the only hits are "whisper" in prose | HOLDS | word-bounded `git grep` over `archeus`, `claude_sessions`, `clients/app/src`: only `claude_sessions/web/stage.js:1756`, `:2636` (prose). Scope read as those three trees (pv2:28 / v2-mt-draft:22); `tools/v2_research/a0c_run/q2_run.py` (Silero) is outside that scope |
| pv2:41 | "voice" appears in prose at claude_sessions/plan_execute.py:337 ("council voice") | HOLDS (cite drift) | `claude_sessions/plan_execute.py:345` ("every council voice fails"); also :263, :333 |
| pv2:41 | "voice" appears in claude_sessions/versions.py:619 ("worker's only voice") | CONTRADICTED | `claude_sessions/versions.py:619` is a comment about the update button; `git grep -i voice` finds no hit in `claude_sessions/versions.py`. [STALE marker added] |
| pv2:41 | "voice" appears in claude_sessions/web/app.js:5509 (prose) | HOLDS (cite drift) | `claude_sessions/web/app.js:5572` ("this is voice and method"); :5509 has no "voice" |
| pv2:131 | stage.js lines 1756, 2636 and test_stage.py:1188 hold the word "whisper" | HOLDS | `claude_sessions/web/stage.js:1756`, `:2636`; `tests/test_stage.py:1188` |
| v2-mt-draft:22 | grep of archeus/, claude_sessions/, clients/ finds no voice code | HOLDS | same word-bounded grep as pv2:40 |
| v2-m11:114 | does not exist: any STT, VAD or audio code | HOLDS | same grep: no STT, VAD or audio code in the three trees |
| v2-m11:114 | does not exist: a model loader or a model manifest | UNCLEAR | not searched: the voice-term grep does not cover a loader or a manifest file |
| pv8:4 | gui_api install calls at 2447 (install_personal), 2452 (install_project), 2521 (install_personal) | HOLDS (cite drift) | `claude_sessions/gui_api.py:2464` and `:2538` (install_personal); `:2469` (install_project) |
| pv8:4 | gui_api.py:2399, :2404 and :2472 are not install calls | HOLDS | `:2399` (memory_budget clamp), `:2404` (project_defaults read), `:2470-2472` (return dict, `stranded`) |
| pv8:4 | provision.py:353 is the "already exists" step; install_skill is at :355 | HOLDS | `claude_sessions/provision.py:353`, `:355` |
| pv8:40 | the callers of the local-copy installers are gui_api.py:2399, :2404, :2472 and provision.py:353 | CONTRADICTED | callers are `claude_sessions/gui_api.py:2464`, `:2469`, `:2538` (install_personal, install_project) and `claude_sessions/provision.py:355` (install_skill); :2399 and :2404 are not calls. [STALE marker added] |
| pv8:40 | neither gui_api.py nor provision.py calls review_gate | HOLDS | `git grep review_gate`: callers only in `claude_sessions/skills.py:595` and `claude_sessions/plugins.py:512` |
| pv9:41 | the memory_budget setting is clamped in gui_api.py:2396 (0 to 20000) | HOLDS (cite drift) | clamp at `claude_sessions/gui_api.py:2399` (`max(0, min(20000, budget))`); it bounds the value to the range 0-20000, it does not map 0 to 20000 (the note's wording is ambiguous) |
| pv9:105 | agent definitions written from gui_api.py:3829 | HOLDS (cite drift) | `:3829` is the cancel return; the write is in `_sharpen_descriptions` (def `:3797`) via `_ag.apply_descriptions_dir` at `:3860` |
| pv9:132 | api_recall_preview calls retrieve with the budget and log=False at gui_api.py:3247 | HOLDS (cite drift) | `claude_sessions/gui_api.py:3242` (def), `:3250` (`retrieve(..., budget_tokens=budget, log=False)`) |
| pv9:132 | automode.summarise at gui_api.py:3372 is UI only | HOLDS (cite drift) | `claude_sessions/gui_api.py:3376` (`automode.summarise(path)`), inside a GUI API route |
| pv9:139 | the TUI and GUI files (gui.py, gui_qt.py, ...) hold only display truncation sites | UNCLEAR | not traced: each listed file was not read for truncation |
| pv12:25 | run_headless has a caller at gui_api.py:80 | HOLDS (cite drift) | `claude_sessions/gui_api.py:86` (`llmcall.run_headless(`) inside `_run_cancellable` (def `:57`) |
| pv12:29 | gui_api.py UI polling is dropped as not an own-call reply | UNCLEAR | not traced: the polling paths in gui_api.py were not read |
| pv15:140-144 | the tray's event polling is at archeus/cli/gui.py:38 | HOLDS | `archeus/cli/gui.py:38` (comment: how often the tray reads Core's events while the window is hidden) |
| pv17:9 | gui_api routes moved to :5220 ('/api/mcp'), :5222 (detail), :5303 (add) | HOLDS (cite drift) | routes at `claude_sessions/gui_api.py:5271` (`/api/mcp`), `:5273` (`/api/mcp/detail`), `:5354` (`/api/mcp/add`); :5220 and :5222 are docstrings, :5303 is `/api/client/project` |
| pv17:9 | _list_servers is at claude_sessions/mcp.py:371 | HOLDS (cite drift) | `claude_sessions/mcp.py:426` (`def _list_servers`); `mcp_cli` at `:390` |
| pv17:35 | get_mcp_status at mcp.py:30 runs `<cli> mcp list` (mcp_cli :289, _list_servers :325) | HOLDS (cite drift) | `claude_sessions/mcp.py:31` (def), `:96` (`['claude', 'mcp', 'list']`); `mcp_cli` `:390`, `_list_servers` `:426` |
| pv17:35 | legacy GUI routes at gui_api.py:5172, :5174, :5255 (/api/mcp, /api/mcp/detail, /api/mcp/add) | HOLDS (cite drift) | `claude_sessions/gui_api.py:5271`, `:5273`, `:5354` (route table) |
| pv27:110 | present.ts:22-35 is the STOPPED map | HOLDS | `clients/app/src/state/present.ts:22-35` |
| pv27:110 | without the map the user sees the generic "stopped" | HOLDS | `clients/app/src/state/present.ts:51` (`own(STOPPED, s(x.stop_reason)) ?? 'stopped'`) |
| pv28:33 | TaskRow (Mission.tsx:473-483) shows state, key, title, kind, the "after" hint and merge state; not objective, expected output, boundaries, touches or acceptance | HOLDS | `clients/app/src/surfaces/Mission.tsx:473-483` (StateBadge, key, title, kind tag, `depends_on` hint, `integration_state` tag) |
| pv28:42 | CardRef turns a generic card into a link labelled by type (:484-485) | HOLDS (cite wrong) | `clients/app/src/surfaces/Now.tsx:586-588` (fallback `<a href={objectHref(...)}>` with `type` label); :484-485 is the end of another component |
| pv28:42 | challenge, clarification, approval, estop, stop, route_explanation and change cards render inline panels (:456-482) | HOLDS (cite wrong) | `clients/app/src/surfaces/Now.tsx:552-585` (CardRef branches for each type) |
| pv28:42 | kind mission renders LiveMission (Now.tsx:779) | HOLDS | `Now.tsx:586` (`kind === 'mission' ? <LiveMission ...>`), def at `:779` |
| pv28:42 | cards hold refs, never copies (Now.tsx:779) | UNCLEAR | `LiveMission` takes only `{ id }` (`Now.tsx:779`), but CardRef receives the full `card` object (`:552`); server-side storage not traced |
| pv28:66 | PlanEditor is at Mission.tsx:355 | HOLDS (cite drift) | `clients/app/src/surfaces/Mission.tsx:356` (def); :355 is its doc comment |
| pv28:143 | cites Mission.tsx:349, 356, 400-413, 473-483; Now.tsx:317, 552-590, 779; generated.ts:755-759, 1291-1301 | HOLDS | SPEC `Mission.tsx:349`, PlanEditor `:356`, TaskRow `:473`, CardRef `Now.tsx:552`, LiveMission `:779`, MissionPlan `generated.ts:755`, Task `:1291` |
| pv28:151 | grep of clients/app/test for TaskRow, data-task, PlanEditor, MissionPlan finds none | HOLDS | `git grep -E 'TaskRow|data-task|PlanEditor|MissionPlan' -- clients/app/test`: no hit |
| xr7:64 | generated.ts:674 is Message, which has an index signature | HOLDS (cite wrong) | `clients/app/src/api/generated.ts:674` is inside `LiveItem` (interface at `:658`); `Message` is at `:691`, its index signature at `:700` |
| xr7:64 | generated.ts:1670 is PostMessageRequest | HOLDS (cite wrong) | `clients/app/src/api/generated.ts:1695` (`export interface PostMessageRequest`); `:1670` is blank |
| xr8:126 | own calls do not stream | UNCLEAR | only `run_headless` traced: `claude_sessions/llmcall.py:138` (`p.communicate(...)`, whole stdout); other own-call paths not traced |

## Counts

- Rows in the table: 61.
- HOLDS: 51 (of which 22 are "cite drift" or "cite wrong", the claim itself holding in each case).
- CONTRADICTED: 5. pv16:47 (no scratch CSP test or Silero load in the repo); pv14:148-149 and pv14:296 (gui_qt.py:72 named as a setter of QTWEBENGINE_CHROMIUM_FLAGS); pv8:40 (the installer callers named at gui_api.py:2399 and :2404); pv2:41 (the word "voice" in versions.py:619). Each got a STALE marker: pv14 twice, pv8 once, pv2 once, pv16 once.
- UNCLEAR: 5. v2-m11:114 (model loader and manifest, not searched); pv9:139 (display-only truncation in the TUI and GUI files, not traced); pv12:29 (gui_api UI polling, not traced); pv28:42 (cards hold refs, never copies: server side not traced); xr8:126 (own calls do not stream: only run_headless traced).

## Deviations from the brief

- The bare word "window" was not used as a search term: it matched almost every note and no GUI claim was found through it. Notes that matched it were read for GUI content.
- The brief names `claude_sessions/gui.py`, `gui_qt.py`, `gui_api.py`, `claude_sessions/web/app.js` and `clients/`; all exist. The `claude_sessions/web/` SPA files other than `app.js` (stage.js, flow.js, index.html) were read only for the voice-word greps.
- The cite checker was not run; line numbers are recorded as drift from the code read.
- pv16:47 is a CONTRADICTED verdict on a sentence whose base is `174a73e3` (the note says "Base: branch pv20-int36 at 174a73e3"). The sentence is present tense ("in the repo"), so it is judged against today's repo. This is the only row judged against a later state.
- pv2:40 is HOLDS under the scope the note's own grep used (archeus, claude_sessions, clients). The Silero runner under `tools/v2_research/` falls outside that scope; read as a whole-repo claim, the row would be CONTRADICTED too. Left HOLDS because the note's scope is stated by reference to pv2:28.

## What was not checked

- Proposals, options, recommendations, mitigations and owner questions in every in-scope note (pv5 sections 4-7; pv15 section 6; pv16 sections 3-5; pv28 "proposed fields" and "replace or expand the row"; pv9 proposed budgets; pv8 proposed rules; pv14 proposed gates; xr7 proposed changes; pv2 options A and B).
- Licence and register claims (pv5:48-49, pv16:65-67, pv16:61 registry sizes), vendor and Win32 facts from the A0c survey (pv5:46, pv16:57, pv16:41), external sources (pv15:39, pv16:123): not code.
- Acceptance test names and test-pin claims (pv5:74-88, pv28:128, pv28:151 beyond the grep): names not run, not read in full.
- The `clients/app/src` client rendering of `Message` (pv3:173) and the full Mission/Now tree; only the lines cited in the table were read.
- The remaining pv9 truncation sites (sites in `skillscan.py`, `recall.py`, `llmcall.py:145`, `claude_md.py:1518`, `context_inject.py:295`, `transcript.py`), the pv12 non-GUI callers (`archeus/harnesses/calls.py`), and pv8 `skills.py` lines (non-GUI).
- pv15:25, pv15:47 and pv15:119 (API-auth audit rows), pv5:4, :41-42, :57-59, :114-115 (API-auth rows): not repeated.
- Whole-repo voice search beyond the three trees (the `tools/v2_research/` Silero runner; see Deviations).
- The chat-confirm note: covered by the conversation audit, not re-audited.
- Cite checker: not run.
