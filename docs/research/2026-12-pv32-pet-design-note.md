# PV-32 design note: the mission Pet (V2-A3c)

Date: 2026-12-12. Status: DESIGN (read-only: no code, no tests run, no commit, no network). Staging HEAD read: 8baf2e5dc. Row: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:515` (PV-32, class clients (tray process), phase V2-A3c, depends on V2-A3a (PV-5) and PV-29 for the percentage, status parked-research). Research it cites: `docs/research/2026-12-v2-pet-companion-research.md`.

Every `file:line` below was read at 8baf2e5dc (`git show HEAD:<path>` or `git grep HEAD`) unless marked INFERRED or NOT-PROVEN. Repo-relative paths only. Owner answers are in the primary checkout's `.collab/runs/owner-answers-r60.md`, which is not part of this worktree.

Estimate before work (given before reading): low 1 h / likely 2 h / high 3.5 h. Active time at the end (self-estimate, not measured): about 0.7 h.

## 0. Restated goal

A small always-visible companion window (the Pet) that shows the state of running missions while the main Archeus window is closed. It shows mission titles, what each agent is doing, approvals waiting for the owner and limit state. It counts live work until the mission roadmap (PV-29) exists, then shows that roadmap's percentage and finish date. It runs as a second surface of the tray process, is off until the owner turns it on, and reads only through observe-scope routes. It never approves, denies, stops or otherwise acts. Done when the research note's section 7 acceptance list passes (idle invariant with the Pet on, observe-only credential, no focus steal, Core-down state, reduced motion, PyQt6 run).

## 1. What the owner already decided

- `.collab/runs/owner-answers-r60.md:84` (2026-12-12, after midnight, owner in session): the Pet is "an always-visible status companion that keeps showing the current mission state when the Archeus window is closed: a V2 phase, research now."
- `.collab/runs/owner-answers-r60.md:90` (PET-1, PET-2, PET-3, PET-7, 2026-12-12, in session):
  - PET-1: "the V2 Pet shows mission titles always (not the recommended opt-in); the hide toggle still hides everything."
  - PET-2: "the Pet is a second surface of the separate archeus-tray process, so it survives closing the main app."
  - PET-3: "off until the owner turns it on, then remembered."
  - PET-7: "counts until PV-29 (mission roadmap) ships, then its formula percentage and finish date."
  - Not asked, recommended defaults until asked: PET-4 hide in full-screen and presentation (yes), PET-5 click-through off, PET-6 capture-exclusion switch offered, off by default, labelled not a security control.
- The research note (`docs/research/2026-12-v2-pet-companion-research.md`, sections 1, 5, 8) was written before these answers. Its PET-1 default (fixed words only) is superseded by the owner's answer above. Its other defaults match. Do not re-ask PET-1.
- Q157 (`.collab/runs/owner-answers-r60.md:87`) moves the per-mission roadmap to V1.x. It does not settle the Pet. It fixes the timing of PV-29, which PET-7 depends on: the percentage is not available before V1 ships.
- Not PV-32 inputs: PV-16 (desktop shell probe) and PV-4 (spoken output) are not named by the PV-32 row. PV-16 is a dependency of PV-5 (row at `ARCHEUS_V2_ASSISTANT_LAYER.md:488`), so it reaches the Pet only through PV-5. PV-21 (wake word) has no bearing on the Pet. Not read further.

## 2. What exists at HEAD

| Thing | Where at 8baf2e5dc | Note for the Pet |
|---|---|---|
| The tray is still inside the window process. `QSystemTrayIcon` is created in `run_v1` | `claude_sessions/gui_qt.py:187` (run_v1), `:219` (import), `:247` (`tray = QSystemTrayIcon(plain, app)`), `:263` (`closeEvent`, hide to tray) | The `archeus-tray` process does not exist yet (grep for `archeus-tray` in code: no hits; only in docs). PV-32 cannot run before PV-5 splits it out. |
| Core is a separate detached process started by the GUI | `archeus/cli/gui.py:98` (`start_core`), `:104` (`proc.spawn_detached`) | Core outlives the window (INFERRED from start_core + closeEvent; the tray does not stop it). |
| Tray attention read, `None` when Core is unreachable | `archeus/cli/gui.py:198` (`attention()`), reads `endpoints.attention_items()` | Pet's Core-down state can reuse this `None` contract. |
| Event read with a cursor that starts at head | `archeus/cli/gui.py:207` (`notices`), `:200` comment: read when menu opens or window hides, no timer; `NOTICE_EVERY_S = 10` at `:39` | Pet does not need events; a poll is enough (see option A). |
| Fixed-words notice table (kind only, never content) | `archeus/cli/gui.py:51` (`notice`), `:41` (`APPROVAL_WORDS`), `:43` (`ESTOPPED`) | Reuse the fixed-words rule for Pet labels. |
| Status read (observe) | route `archeus/api/routes.py:1278` (`GET /v1/status`, scope `observe`), handler `:367`; returns `live=live.live_work(...)` at `:376` | One read gives live executions. |
| Live-work record keys | `archeus/core/application/live.py:65` (`live_work`), record dict at about `:83-94`: `mission_title`, `task_title`, `state`, `waits_on` (`approval` / `resume` / None), `checkpoints`, `handoff`, `handing_off`, `context` (`pressure.view(e)`) | Carries everything the Pet needs for mission rows, waits and limit pressure. The field name `mission_title` is at about `:84` (read, line approximate). |
| Attention read (observe) | route `archeus/api/routes.py:1417` (`GET /v1/attention`, scope `observe`), handler `:695` (`attention_items`) | Waiting approvals, verifications, blocked missions, drift, account items. |
| Attention item kinds | `archeus/core/application/attention.py:19` (`KINDS`) | Pet state mapping (research note section 2 lists them; kinds not re-read). |
| Observe scope on both reads | `archeus/api/routes.py:1278`, `:1417` | The Pet's credential is one observe credential. |
| The tray note's budgets (proposed, unmeasured) | `docs/research/2026-12-pv5-tray-attention-design-note.md` §3 (lines 98 on, process layout), §11 (line 226 on, budgets) | The Pet inherits these; they are PROPOSED. |
| A0c probe: tray idle PASS (PySide6 scratch build), footprint PASS at 700 MB | `docs/research/2026-12-v2-a0c-probe-results.md` (as cited by the research note) | Evidence the idle invariant is reachable. Not measured on PyQt6 or with the Pet. |

Research-note cites that are STALE at 8baf2e5dc (line numbers moved): the status handler is `routes.py:367`, not `:358`; the status route is `:1278`, not `:1267`; the attention handler is `routes.py:695`, not `:686`; the attention route is `:1417`, not `:1406`. The accounts route cite (`routes.py:593` and `:1318`) was not re-checked.

Verified claims in the research note: `gui_qt.py:247`, `:263`, `archeus/cli/gui.py:98`, `:198`, `:207`, `:39`, `:41-43`, `:51`, `live.py:65`. Not verified: the `pressure.view` thresholds (see Not checked).

## 3. Options

### 3a. How the Pet reads (read-only, no action from the Pet)

- **A. Poll two existing observe reads every 30 s with jitter (Recommended).** `GET /v1/status` and `GET /v1/attention`, one credential, one poll shared with the tray icon. No Core change, no new route, no contract regeneration. Cost: two small GETs per 30 s; matches the tray note's proposed poll (`2026-12-pv5-tray-attention-design-note.md` §4, §10). Works with the window closed.
- B. Reuse the event cursor (`/v1/events` as the tray does, every 10 s, `archeus/cli/gui.py:39`). Finer timing, but an event feed is for "what just happened" and the Pet shows state. More reads and a cursor to keep. Not recommended.
- C. A new read route (for example `GET /v1/pet`) that returns one pre-shaped record. One call, but it is a Core change: a route, a schema, `docs/api.md` and client types regenerated, a contract test. Only worth it if A proves too heavy. Not recommended now.

### 3b. What the Pet shows

- **Recommended:** an icon with the attention dot and the live count; one row per live mission (mission title per PET-1, state word from `state` / `waits_on`, checkpoints count); a waiting line from attention (approval, verification) worded by kind only; a limit line when a live record's `context` pressure is high or an account item is limited (threshold not checked, PET-7 default); a grey "Archeus is not running" state when the reads return `None`. No percentage until PV-29.
- Narrower alternative: counts only (live, waiting, blocked). Smaller, no titles. Rejected by the owner's PET-1 answer.
- Later alternative: per-mission percentage and finish date (PET-7 after PV-29). Blocked on V1.x.

### 3c. Hosting and lifecycle

- Second surface of the `archeus-tray` process (PET-2), built on the PV-5 split. Frameless always-on-top PyQt6 window, no WebEngine, shown only after the owner turns it on (PET-3), state kept in the Archeus home.
- Not a third process: it would double the idle cost the tray note budgets.

## 4. Recommendation

Option A for reading (3a); the Recommended content in 3b; hosting per 3c. Build order: the Pet depends on PV-5 (the tray split), so no Pet card can start before V2-A3a. The read model (DQ-1) and the poll (DQ-2) are pure code and can be written and tested against the existing routes as soon as the owner releases them.

## 5. Cards (prefix DQ; PQ and TQ are taken, DQ is unused in `docs/`)

Each card is thin and end to end. Each has one whole-path red test (fails before, passes after). Hours are low / likely / high before starting.

- **DQ-1 (S; depends none; 1 / 1.5 / 2 h).** Pure read model: a function in `archeus/cli/gui.py` (next to `notice`, `:51`) that turns the status and attention bodies into a Pet view (mission rows, waits, limit, counts, unreachable). Fixed words only; mission titles pass through as data. Red test: `tests/v1/unit/test_pet_state.py::test_pet_view_from_status_and_attention` (new file; feed a status body with one `waits_on: approval` execution and one attention count, assert the view). Files: `archeus/cli/gui.py`, new test file.
- **DQ-2 (S; depends DQ-1; 1 / 1.5 / 2 h).** Poll: one loop in the tray process that reads status and attention every 30 s with jitter, shares the tray's observe credential, issues GET only, and sets the view on each tick. Red test: `tests/v1/unit/test_pet_poll.py::test_pet_poll_is_get_only_and_30s` (assert every request is GET and the interval is at least 30 s; a fake client records calls). Files: `archeus/cli/gui.py`, new test file.
- **DQ-3 (M; depends PV-5 tray split, DQ-1, DQ-2; 3 / 5 / 8 h).** Pet window: frameless, always-on-top, `WA_ShowWithoutActivating`, PyQt6, static frames swapped on state change, no timer faster than the poll, no WebEngine import. Files: new `claude_sessions/pet_qt.py`, the tray entry in `claude_sessions/gui_qt.py`. Red test: `tests/v1/unit/test_pet_window.py::test_pet_shows_without_activating_and_without_webengine` (Windows only; asserts `WA_ShowWithoutActivating` set, the window is not the active window after show, and `PyQt6.QtWebEngineWidgets` is not in `sys.modules`).
- **DQ-4 (S; depends DQ-3; 1 / 1.5 / 2 h).** Off by default, turned on from the tray menu, remembered (PET-3), hide toggle hides everything (PET-1). Red test: `tests/v1/unit/test_pet_setting.py::test_pet_off_until_turned_on_then_remembered` (fresh home: not shown; turn on, restart the function, shown; hide toggle hides it).
- **DQ-5 (S; depends DQ-3; 1 / 1.5 / 2 h).** Hide in full-screen and presentation (PET-4 default) through `SHQueryUserNotificationState` via ctypes. Red test: `tests/v1/unit/test_pet_fullscreen.py::test_pet_hidden_for_states_3_and_4` (fake return values 3 and 4 hide; 1 and 2 do not). Files: new `claude_sessions/pet_qt.py` helper.
- **DQ-6 (S; depends DQ-3; 1 / 1.5 / 2 h).** Menu: Show or Hide Pet, Pet on or off, Quit Pet. No approve, deny or stop item (e-stop stays in the tray menu with its confirm, `claude_sessions/gui_qt.py` around the existing menu). Red test: `tests/v1/unit/test_pet_menu.py::test_pet_menu_has_no_control_action` (the menu's action names and the routes they call are all observe or local).
- **DQ-7 (S; depends DQ-1; 1 / 1.5 / 2 h).** Free-text leak guard: titles only in the title slot; error text, paths, emails and model questions never rendered. Red test: `tests/v1/unit/test_pet_text.py::test_pet_renders_no_free_text_fixture` (fixture with a path, an email and an error body in task and attention fields; the rendered labels must not contain them).
- **DQ-8 (S; depends DQ-3; 1 / 1.5 / 2 h).** Core-down state: grey icon, no count, backoff as the tray, no crash. Red test: `tests/v1/unit/test_pet_poll.py::test_pet_core_down_is_grey_and_does_not_raise` (both reads return `None`; view is unreachable; no exception).
- **DQ-9 (M; depends DQ-3, DQ-5, DQ-8; 2 / 3 / 5 h; measurement, needs the heavy-process check and owner go-ahead).** Evidence run: idle CPU and wake-ups with the Pet shown and hidden (tray note §11 budgets), 100 % and 150 % DPI screenshots, multi-monitor clamp, PyQt6 run. Red test: a budget test `tests/v1/unit/test_pet_idle_budget.py` that is skipped unless `ARCHEUS_PET_MEASURE=1`. Not run now.
- **DQ-10 (S; blocked on PV-29 (V1.x); 1 / 1.5 / 2 h).** Percentage and finish date in the Pet (PET-7 after PV-29). Red test: `tests/v1/unit/test_pet_view.py::test_pet_shows_roadmap_percent_when_present`. Blocked; not started.

Total build, if all cards go: about 14 / 20 / 30 h, excluding PV-5 and PV-29 (both INFERRED from card sizes; not measured).

## 6. Owner questions (parked, owner away)

Each has options and a recommendation first.

- **DQ-Q1. Pet art.** (a) Frames drawn with the design skills after the Q160 roadmap prototype (Recommended; same design pass). (b) Plain placeholder frames now, art later. (c) The owner supplies the frames.
- **DQ-Q2. Build order against PV-5.** The Pet waits for the tray split, and PV-5 still has open items (`.collab/runs/owner-answers-r60.md` cites OPEN-PV5-ESTOPNOTE, ESTOP, RESUME, SINCE; and PV-5's Q2 "start at sign-in" conflicts with OPEN-PV5-ESTOP). (a) Pet cards start after V2-A3a closes (Recommended). (b) Split the tray first as a small card to unblock the Pet; this decides PV-5's layout early.
- **DQ-Q3. Screen share.** Screen share cannot be detected (NOT-PROVEN here). (a) Hide toggle only, documented, capture exclusion stays a convenience (Recommended). (b) A panic-hide hotkey, which needs PV-5's hotkey (A1).
- **DQ-Q4. Limit-near threshold.** (a) Reuse the existing context-pressure thresholds from `archeus/core/application/live.py` (`pressure.view`) (Recommended; thresholds not read yet). (b) The owner sets the numbers.

## 7. Not checked

- No tests run, no CPU or RAM measured, no Qt window built. Idle numbers are the A0c scratch PySide6 figures only.
- The `pressure.view` thresholds and the account `limited` states: names read, values not read.
- `archeus/core/application/attention.py` kinds were taken from the research note, not re-read.
- The PV-5 tray note's §14 owner questions and the PV-5 Q2 wording were not re-read; the PV-5 open items are cited from the owner-answers grep only.
- The `docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md` and `docs/research/2026-12-pv41-tool-output-design-note.md` mentions of PV-32 were read as grep lines only (PV-41 note says PV-32 is "a Mission Pet companion window ... research"; no conflict found).
- The V1.x card index (`docs/research/2026-12-v1x-card-index.md`) was grepped for PV-32, DQ and PV-29: no PV-32 hit and no DQ card id. No DQ card in `docs/` at HEAD. No conflict.
- Windows focus behaviour of `WA_ShowWithoutActivating`, layered-window capture exclusion and per-monitor DPI with PyQt6: not checked (research note section 9).
- Accounts route cite re-checked at HEAD 2026-12-12 (old `routes.py:593` / `:1318` no longer valid): `:1318` is now the meeting-import route (`routes.py:1317`); accounts handlers are `list_accounts` at `routes.py:602`, `register_account` at `:607`, `set_account_state` at `:618`, route table `:1329-1332`.
- The `mission_title` key line (about `live.py:84`) is read from the dict in one sed range; line number approximate.

TIME-RECORD: phase=A1 card=pv32-note worker=haiku kind=research est=1/2/3.5 active=0.7 outcome=done
