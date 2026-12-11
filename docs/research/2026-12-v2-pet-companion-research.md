# V2 Pet: an always-visible mission companion, research note

Date: 2026-12-12. Card rs-pet. Research only: no code, no edits, nothing posted.
Estimate set after orientation, before the web pass: low 0.75 h, likely 1.5 h, high 3 h.
Tags: PINNED = read in a file or fetched page at the commit named; INFERRED = my reading;
SEARCH = seen only in a search result summary, page not fetched.
Local base: worktree `D:/archeus-worktrees/_scratch/m850` (its line numbers). The tray notes cite other commits; those cites are marked STALE where the notes say so.


## Owner decisions (2026-12-12, in session)

- **PET-1:** mission titles are shown always (the owner chose this over the recommended opt-in); the hide toggle still hides everything, and PET-4 hides the Pet in full-screen and presentation mode.
- **PET-2:** the Pet is a second surface of the separate `archeus-tray` process, so it survives closing the main window.
- **PET-3:** off until the owner turns it on, then remembered.
- **PET-7:** counts until PV-29 (the mission living roadmap, V1.x) ships, then that roadmap's formula percentage and finish date.
- PET-4 (hide in full-screen, yes), PET-5 (click-through off) and PET-6 (capture-exclusion switch offered, off, not a security control) stay on the recommended defaults until asked.

## 1. Answers first

- **Core keeps running with the GUI closed: yes (PINNED).** The GUI spawns Core as its own detached process: `archeus/cli/gui.py:98-104` (`start_core`, `proc.spawn_detached`, runs `archeus core`). Closing the window hides it to the tray: `claude_sessions/gui_qt.py:263-268` (`closeEvent`). `gui_qt.py:203` says "Core is not stopped: it outlives the shell". Core's own threads: engine worker `archeus/core/runtime.py:142`, exec `:280`, HTTP server `:556` (daemon thread). Core idles on `writer.wait_commit` (`runtime.py:242`), so it sleeps when nothing changes.
- **The Pet dies with the GUI today (PINNED).** `run_v1` (`gui_qt.py:187`, called from `archeus/cli/gui.py:241`) creates the `QSystemTrayIcon` (`gui_qt.py:247`) inside the window process. Tray Quit quits that process (`quit_`, `gui_qt.py` near :236-240). So a Pet that must outlive the window cannot live in `run_v1`. The tray note's Q1 decision (tray as its own process, no WebEngine, `docs/research/2026-12-pv5-tray-attention-design-note.md` §14 Q1) is not built yet (INFERRED from the code).
- **Recommended host: the planned `archeus-tray` process, as a second surface** (one process, one credential, one poll), not a third process. Reason: the tray note already sets its idle budgets (§11) and Q2 (starts at sign-in). Adding a Pet process would double the idle cost the owner has to accept.
- **Data source: existing observe-scope reads only.** `GET /v1/status` (`archeus/api/routes.py:358`, route `:1267`) returns `live.live_work` (`archeus/core/application/live.py:65`): per live execution the mission title, task title, state, `waits_on` (approval or resume), checkpoint count and `context` pressure. `GET /v1/attention` (`routes.py:686`, route `:1406`) gives the waiting items. `GET /v1/accounts` (`routes.py:593`, route `:1318`) gives account state. All `observe`.
- **Mission titles are available in the API but are a privacy decision (owner question PET-1).** The tray note's rule (fixed words only, no free-text field on screen) and the brief's wish to show mission titles conflict. Default: fixed words. Titles only after the owner opts in.

## 2. What Archeus already has (reuse, do not duplicate)

| Thing | Where | Pet use |
|---|---|---|
| Tray icon with attention dot and count, read on menu open and on hide | `gui_qt.py:192-205, 247-258` (`refresh`) | same mark logic |
| Notice text by kind only, never content | `archeus/cli/gui.py:51` (`notice`), `APPROVAL_WORDS` `:41-42`, `ESTOPPED` `:43`, `NOTICE_EVERY_S = 10` `:39` | toast and pet wording |
| Attention read, `None` when Core unreachable | `archeus/cli/gui.py:198` (`attention()`), `:207` (`notices()`) | pet "Core unreachable" state |
| Event cursor that starts at head (nothing old is said) | `archeus/cli/gui.py:197-199, 207` | reuse for any event-driven toast |
| Attention item kinds: approval, verification, mission, knowledge, drift, automation, account | `archeus/core/application/attention.py:19` (`KINDS`), `:53-58` (`_item`), `:61-112` | pet state mapping |
| `no_resource` missions do appear as Attention items | `attention.py:103-110` (the claims audit row `pv27-adr:88` is CONTRADICTED on this, corrected) | pet can show "blocked" |
| Poll interval 30 s with jitter for the tray (proposed) | `docs/research/2026-12-pv5-tray-attention-design-note.md` §4, §10 | same poll for the pet |
| Idle invariant and budgets (proposed, accepted by owner as probe target, Q12) | tray note §3, §11 | pet inherits them |
| A0c Q3 tray idle: PASS, 0 animation frames, 0 timers over 120 s with tray shown (PySide6 scratch build) | `docs/research/2026-12-v2-a0c-probe-results.md` :17, :191-192, :43 | evidence the idle invariant is reachable |
| A0c Q5 footprint: PASS at the owner's 700 MB limit (PySide6 folder 646.4 MB, earlier 300 MB limit failed) | same file :19, :21, :45 | a second Qt install is not free |
| Tray and window are one process today; hide-to-tray | `gui_qt.py:263-268` | must be split for the Pet to outlive the window |
| Stream client reconnect and 401 handling | `clients/app/src/api/stream.ts:70-104, 118` (per tray note §2.6) | not needed by the Pet (poll only) |

Qt binding: the repo's V1 shell uses **PyQt6** (`claude_sessions/gui_qt.py:1-2`, `:77`). The A0c probes used **PySide6** in a scratch venv. Any Pet build must be checked on PyQt6, not only on PySide6 (INFERRED that the probe results transfer).

## 3. Prior art

Fetched = GitHub API JSON (dates and stars) or HN Algolia JSON; SEARCH = search summary only, page not fetched.

| Name | URL | Date (created / last push) | What it shows | Technique | Lesson |
|---|---|---|---|---|---|
| Agent Paperclip (Show HN "desktop Clippy that monitors Claude Code/Codex") | https://github.com/fredruss/agent-paperclip ; https://hnshowcase.com/post/47063723/agent-paperclip-a-desktop-clippy-that-monitors-claude-code-c | 2026-01-16 / 2026-10-01 (fetched), HN Show 2026-02-18 (SEARCH) | done, needs input, context use | Claude Code hooks plus a tailer of Codex session files; Electron; MIT; 31 stars (fetched) | Hooks are the cheapest event source; the author lists multi-session as the next step |
| AgentPet | https://github.com/ntd4996/agentpet | 2026-05-31 / 2026-12-10 (fetched) | menu bar monitor plus a desktop pet; 90 days of sessions kept locally; MIT; 410 stars | pet eats the tokens the agents burn (gamified) | Gamification is the hook; the state is still shown |
| Claude Status Bar | https://github.com/m1ckc3s/claude-status-bar | 2026-06-21 / 2026-10-20 (fetched) | macOS menu bar; animated icon while thinking, yellow dot when permission is needed; MIT; 743 stars | sets its own Claude Code hooks on first launch | A small set of states (working, needs permission) is enough |
| Hopet | https://github.com/BinaryFroggy/Hopet | 2026-04-17 / 2026-07-27 (fetched) | macOS pet driven by CLI lifecycle hooks; Claude Code and Codex; MIT; 63 stars | lifecycle hooks | same as above |
| Claude Pet (Tauri) | https://github.com/IMMINJU/claude-pet | 2026-02-24 / 2026-12-09 (fetched) | tracks several Claude Code sessions; hooks registered automatically; MIT; 12 stars | Tauri, hook auto-install | multi-session needs a session list, not one icon |
| Anima | https://github.com/btangonan/anima | 2026-03-27 / 2026-06-16 (fetched) | macOS companion; cross-session watcher flags retry loops and read-heavy spirals | heuristic watcher over sessions | a "limit near / loop" state is a useful signal, but a heuristic (INFERRED: false positives) |
| Nudgy | https://github.com/Hamma111/nudgy | 2026-04-02 / 2026-09-03 (fetched) | native notifications on finish, permission request, question; macOS 14+ | notifications only, no pet | notifications alone are enough for "waiting for you" |
| AgentBar | https://github.com/jreed91/agentbar | 2026-07-08 / 2026-10-29 (fetched) | menu bar for Claude Code and Copilot CLI; MIT; 0 stars | plugin plus hook install | new and small: treat as weak evidence |
| Claude Buddy | https://github.com/stdAri/claude-buddy | 2026-04-07 (fetched) | floating Electron widget, pixel pets, Dynamic Island mode | Electron | an Electron pet is heavy (see §4 footprint) |
| "Desktop pet companion built from Claude Code's leaked /buddy system" | https://hn.algolia.com/api/v1/search?query=desktop%20pet%20claude%20code (HN story, fetched) | 2026-04-02 | pet from the Claude Code buddy feature | not verified (the "leaked" claim is the HN title, not checked) | Claude Code itself has a buddy feature (title only; not checked) |
| "Show HN: A Windows Desktop Pet for Claude Code, in PowerShell/Win32" | same HN Algolia query (fetched) | 2026-07-08 | Windows-native pet | PowerShell/Win32 | a Windows pet exists; closest to our target OS |
| Aster, open-source desktop pet for Claude Code | same HN Algolia query (fetched) | 2026-11-25 | desktop pet | not checked | recent; not read |
| Whiplash (macOS menu bar, concurrent CLI agent sessions) | HN Algolia "agent status menubar" (fetched) | 2026-03-06 | several sessions in the menu bar | menu bar | multi-session is the common gap |
| Codex Pets (OpenAI) | https://www.engadget.com/2162796/openai-introduces-ai-generated-pets-for-its-codex-app ; https://gihyo.jp/article/2026/05/codex-pets (SEARCH) | launched 2026-05-01 (SEARCH) | overlay floats on screen, shows the current task, status and short progress updates; `/pet` to summon or dismiss; 8 built-in pets; custom pets via `/hatch`; Windows and macOS | built into the Codex app | Closest official analogue. Brief for the Pet: keep the progress text short and the pet dismissable with one command |
| "Codex pets now work in Claude Code" (HN) | HN Algolia "codex pet" (fetched) | 2026-05-04 | cross-tool pet | not checked | confirms users want one pet across agents |
| Microsoft Learn: Windows widgets | https://support.microsoft.com/en-us/help/5005227 (SEARCH) | current support page | Widgets board, Store-installed widgets | Widgets provider packaging | no 2026 developer announcement found; not a good surface for a live pet (INFERRED) |

## 4. Windows surface options

| option | pros | cons | footprint |
|---|---|---|---|
| A. Tray icon with dot and tooltip (exists) | already built; idle cheap; no focus steal | tiny; no room for progress text; one icon for many missions | lowest (tray probe PASS, A0c Q3) |
| B. Tray flyout or menu with mission list (Qt menu on open, `refresh` pattern) | reuses `refresh`; read on open only | not visible without a click | same as A |
| C. Frameless always-on-top Qt window (PyQt6, `WindowStaysOnTopHint`, `FramelessWindowHint`, `Qt.Tool`, `WA_TranslucentBackground`, `WA_ShowWithoutActivating`, `WindowDoesNotAcceptFocus`) | visible at a glance; the pet is the state | translucency and click-through quirks; Qt forum reports that `setWindowFlags` hides the window and that transparent areas differ by platform and version (forum.qt.io/post/816239 and related, SEARCH); must not steal focus | a Qt Widgets window with no WebEngine; A0c used this flag set off-screen with no focus (`a0c-probe-results.md` :191 area) |
| D. Taskbar overlay icon (`ITaskbarList3::SetOverlayIcon`, 16x16) | native badge on the taskbar button | one small badge; Microsoft says overlays should not change often or animate; reset when Explorer restarts (SEARCH: learn.microsoft.com `dd391696`) | none |
| E. Taskbar progress (`SetProgressState` / `SetProgressValue`) | native progress bar; states normal, error, paused | only one progress value per window; a tray or pet alternative for many missions | none |
| F. Toast notifications (`showMessage`) | native; works with the window closed | Qt forum reports silent failure and inconsistent timeout on Windows 10 and 11 (SEARCH); the OS ignores the timeout hint with focus (Qt docs, `qsystemtrayicon` SEARCH); no documented send cap found; Focus Sessions suppress them (Microsoft toast UX guidance, SEARCH) | none |
| G. Windows Widgets board | native home | packaging and developer path unclear; not for a live pet (see §3) | unknown |

Presentation and full-screen state: `SHQueryUserNotificationState` returns `QUNS_RUNNING_D3D_FULL_SCREEN` (3) and `QUNS_PRESENTATION_MODE` (4) (Microsoft Learn enum page, SEARCH). The shell sends no notification when a full-screen app starts or stops, so the app must query (SEARCH). The Pet should hide or go quiet in these states.

Capture exclusion: `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` works from Windows 10 2004 and later, needs DWM composition, and Microsoft says it is not a security feature and does not stop a photo of the screen (Microsoft Learn `setwindowdisplayaffinity`, SEARCH). Not checked: whether it holds on a translucent layered Qt window. That is a probe item.

## 5. Recommended design

Five lines:
1. A second surface of `archeus-tray`: a frameless always-on-top PyQt6 window with no WebEngine, shown only when the owner turns the Pet on. The tray process, its single credential (`observe`, tray note §12 item 1) and its single poll (`GET /v1/status` plus `GET /v1/attention` every 30 s with jitter) feed both the icon and the Pet.
2. States are static frames swapped on state change, never looping animation: idle (calm), working (live count > 0), waiting for you (approval or verification in Attention), blocked (`no_resource`, drift, account reauth), limit near (`context` pressure or account `limited`, thresholds to set: PET-5), Core unreachable (grey, no count).
3. Interactions: click opens the window at the item; right-click menu with Show or Hide Pet, Pet on or off, Hide during full-screen and presentation (default on), Quit Pet; no approve, deny or stop on the Pet itself (e-stop stays in the menu with its confirm, `gui_qt.py:276-281`).
4. Privacy: fixed words by default (the tray rule, §6 of the tray note); mission titles only when the owner opts in (PET-1), and then also hidden by the hide toggle; capture exclusion is an opt-in switch (PET-6), described as not a security control.
5. Idle invariant as the tray note §3 and §11: no timer faster than the poll, no repaint without a state change, no audio, loopback only; reduced motion: when `SPI_GETCLIENTAREAANIMATION` is off (Animation effects off, Microsoft Learn SEARCH), the pet changes frame without any transition.

Footprint: Pet adds a Qt window and its frames to the tray process. Installed-size budget already raised to 700 MB by the owner (A0c Q5), so PyQt6 is already in the install; the Pet adds images only (INFERRED).

Accessibility: state never by colour alone (icon dot plus a text label in the window and an accessible name); keyboard reachable menu; Pet size and position settings; multi-monitor position saved per monitor and clamped to the work area when a monitor goes away (INFERRED); DPI: Qt 6 is per-monitor DPI aware v2 on Windows by default (Qt high-DPI docs, SEARCH); use `QWindow.devicePixelRatio()` for frames.

Click-through: off by default (the Pet must be clickable). An opt-in mode with `WindowTransparentForInput` (PET-5 style question) can pass clicks through; it then cannot be clicked to open, so the menu must be reachable from the tray.

## 6. Security boundary

- The Pet is a read-only client of `observe` reads. It must not call any `control`, `approve` or `admin` route. Acceptance test: the Pet's HTTP client is given an `observe` credential and the test fails on any non-GET request.
- Toast, pet and spoken text come from the fixed table and the title opt-in only. Fixtures with a path, an email, an error text and a model question in every free-text field (tray note §2.1) must not appear.
- The Pet must not expose the local token (tray note §12, `auth.py:8-10`, `:26`).
- Presentation and full-screen: the Pet hides, and no toast is shown, when `SHQueryUserNotificationState` reports a blocked state.
- Screen-share: the hide toggle is one click from the tray; capture exclusion is a convenience, not a control (Microsoft says so).

## 7. V2 phase row (proposed, in the style of V2-A3a)

Proposed phase: **V2-A3c — mission Pet (production; a desktop client).** Backlog ID: PV-32 (assigned by the coordinator 2026-12-12; PV-29 to PV-31 went to the mission roadmap).
- **Backlog:** PV-32.
- **Prerequisites:** V2-A3a tray process built (the Pet is a second surface of it); tray credential decision (tray note §12); PET-1, PET-2, PET-3 and PET-7 answered 2026-12-12 (below); PET-4 to PET-6 on recommended defaults until asked.
- **Architecture boundary:** a client of the existing `GET /v1/status` and `GET /v1/attention` reads; no new endpoint; no Core change; one process (the tray process); no WebEngine.
- **Security boundary:** observe scope only; mission titles shown (owner PET-1), everything hidden by the hide toggle; no control action from the Pet; hidden in full-screen and presentation; capture exclusion is not a security control.
- **Acceptance:**
  - idle invariant for the tray process with the Pet on (the tray note §11 budgets, measured with the Pet shown and hidden);
  - a static-frame test: state changes swap frames; no timer faster than the poll;
  - toast and pet text fixtures (no free text leaks);
  - the Pet's credential carries exactly `observe`;
  - full-screen and presentation test with a fake `SHQueryUserNotificationState` return;
  - reduced-motion test with `SPI_GETCLIENTAREAANIMATION` off;
  - Core down: the Pet shows the unreachable state; no crash; backoff as the tray;
  - no focus steal: the Pet window never becomes the active window on show (`WA_ShowWithoutActivating`), checked on Windows 11;
  - PyQt6 run, not only PySide6.
- **Evidence:** idle CPU and wake-up numbers with the Pet shown; a screenshot at 100 % and 150 % DPI; a multi-monitor check.

## 8. Owner questions

Each has options and a recommendation. These are new; Q1 to Q13 of the tray note are decided and not repeated.

- **PET-1. Mission titles on the Pet?** (a) No, fixed words only (Recommended; matches the tray rule). (b) Titles, only with the opt-in switch on, and hidden by the hide toggle. (c) Titles always.
- **PET-2. Which process hosts the Pet?** (a) Second surface of `archeus-tray` (Recommended: one credential, one poll, no extra idle cost). (b) Its own process (a third process to budget).
- **PET-3. Pet visible at sign-in?** (a) Off until the owner turns it on (Recommended). (b) On at sign-in.
- **PET-4. Hide in full-screen and presentation mode?** (a) Yes, by default (Recommended). (b) No.
- **PET-5. Click-through?** (a) Off by default, opt-in mode later (Recommended). (b) On by default, menu from the tray only.
- **PET-6. Capture exclusion (`WDA_EXCLUDEFROMCAPTURE`) switch?** (a) Offer it, off by default, labelled not a security control (Recommended; needs the layered-window probe first). (b) Leave it out.
- **PET-7. Limit-near threshold and progress as counts?** (a) Progress as counts (live work, checkpoints), no percent, since no percent field was found (Recommended). Limit near when context pressure or account `limited` is set (thresholds to be taken from the existing pressure view, not checked). (b) Ask for percent progress (needs a new read: Core change, decision required).

## 9. Not checked

- The `context` pressure fields and the exact account `limited` states (`archeus/core/application/live.py` `pressure.view`, `routes.py:593`): read the names, not the thresholds.
- WS_EX_NOACTIVATE and `Qt.Tool` focus behaviour on Windows 11: not searched.
- Whether WDA_EXCLUDEFROMCAPTURE holds on a translucent layered Qt window: not run.
- Per-monitor DPI with the PyQt6 build: not run.
- Windows Widgets developer path for 2026: no primary source found.
- Qt forum posts were read as search summaries only; Qt's own docs on translucency and click-through were not fetched.
- Aster, Codex Pets, Claude Buddy and the "/buddy" HN post: titles and dates only; their code and claims were not read.
- Idle CPU and RAM numbers for any Pet build: none measured. The A0c numbers are for the tray and a PySide6 scratch build only.
- HN Algolia was reachable with a neutral User-Agent (`rs-pet/0.1`) through curl. The OpenCLI HN and Google commands were not used (Google needs the browser bridge, which is not connected; not opened).
- Advisor review was run once before writing; its gaps (PV numbering, Core lifetime, route scopes, the trace of states to fields, PyQt6, dates) are answered above.

Not checked: the items in §9 above.

Sources used: web, 9 GitHub repos fetched as API JSON, 3 HN Algolia queries fetched as JSON, about 20 URLs seen only as search summaries; local, 12 repo files read (about 33 in total, above the 15 asked).
Local repo, m850 worktree: docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md §0, §2, PV table; docs/research/2026-12-pv5-tray-attention-design-note.md; docs/research/2026-12-pv5-tray-hotkey-design-note.md; docs/research/2026-12-v2-mission-attention-claims-audit.md; docs/research/2026-12-v2-a0c-probe-results.md; archeus/cli/gui.py; claude_sessions/gui_qt.py; archeus/cli/main.py:274; archeus/core/runtime.py; archeus/core/application/live.py:65; archeus/core/application/attention.py; archeus/api/routes.py.
Fetched: GitHub API repos (fredruss/agent-paperclip, ntd4996/agentpet, m1ckc3s/claude-status-bar, BinaryFroggy/Hopet, IMMINJU/claude-pet, btangonan/anima, jreed91/agentbar, stdAri/claude-buddy, Hamma111/nudgy); HN Algolia (desktop pet, codex pet, agent status menubar).
Search summaries: https://hnshowcase.com/post/47063723/agent-paperclip-a-desktop-clippy-that-monitors-claude-code-c ; https://www.engadget.com/2162796/openai-introduces-ai-generated-pets-for-its-codex-app ; https://gihyo.jp/article/2026/05/codex-pets ; https://learn.microsoft.com/windows/win32/api/shellapi/ne-shellapi-query_user_notification_state ; https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity ; https://learn.microsoft.com/en-gb/windows/win32/winauto/client-area-animation ; https://learn.microsoft.com/en-us/windows/win32/shell/samples-taskbarperipheralstatus ; https://msdn.microsoft.com/library/dd391696 (ITaskbarList3::SetOverlayIcon) ; https://doc.qt.io/qt-6/qsystemtrayicon.html ; https://doc.qt.io/qt-6/highdpi.html ; https://forum.qt.io/post/816239 ; https://code.claude.com/docs/en/hooks ; https://developer.mozilla.org/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion ; https://support.microsoft.com/en-us/help/5005227 ; https://learn.microsoft.com/en-us/windows/apps/design/shell/tiles-and-notifications/toast-notifications-overview ; https://betterstack.com/community/guides/scaling-nodejs/tauri-vs-electron-vs-deno-electrobun.md ; https://www.gigazine.net/gsc_news/en/20260507-openai-codex-pets

TIME-RECORD: card=rs-pet worker=haiku kind=research est=0.75/1.5/3 h active=1.5 h (INFERRED from the run, not timed)
