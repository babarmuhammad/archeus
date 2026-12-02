# V2-A0c survey: Windows tray + push-to-talk shell candidates (state at 2026-12-02)

Research only. No code, no downloads, no installs, no repo changes. No winner chosen (§3.3).
Tags: VENDOR-CLAIM (project or vendor states it), INDEPENDENT (third party measured or PyPI/GitHub metadata), UNVERIFIED (secondary or blog source only), UNKNOWN (no source says). Access date for all sources: 2026-12-02.

Archeus constraints used as the test (from the repo, read 2026-12-02):
- `archeus/api/auth.py:40` CSP = `default-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'`. No `'wasm-unsafe-eval'`. Matches do-not-forget row 10.
- Local API guard, read in code 2026-12-02. The shipped shell's server `claude_sessions/gui.py` (started by `gui_qt.py:81-86`): Host check, fetch-metadata check, and a per-process token `TOKEN` (`gui.py:533`) sent as header `X-Archeus` (`gui.py:607`). The `archeus/api` server instead uses a Bearer device token (`archeus/api/auth.py:8-9`, `server.py:365-366`) and no `X-Archeus` header. Any shell must pass the guard of the server it targets, from its own origin.

## Candidates (6)

### 1. Tauri 2 (Rust core, OS WebView2 on Windows)
| Field | Finding | Tag |
|---|---|---|
| Latest core release | tauri-v2.13.0, published 2026-11-28, not prerelease, MSRV 1.92 (GitHub API, tauri-apps/tauri) [S1] | INDEPENDENT (GitHub metadata) |
| Global shortcut | Plugin `tauri-plugin-global-shortcut` supports Windows; plugin doc says MSRV 1.94; docs last updated Feb 22 2025 [S2] | VENDOR-CLAIM |
| Shortcut conflict | `register` returns error on failure; docs page does not state conflict behaviour. DEV blog says silent failure when another app holds the key (UNVERIFIED) [S2, S3] | UNVERIFIED for silent failure; docs silent |
| Plugin 2.3.2 | Changelog (May 28 2026) bumps `global-hotkey` to 0.8, says it fixes high CPU while keys are held on Windows [S4] | VENDOR-CLAIM (changelog) |
| Tray | `TrayIcon` JS / `TrayIconBuilder` Rust; menu on both clicks by default; page last updated Nov 29 2026; no Windows-specific tray notes [S5] | VENDOR-CLAIM |
| Idle process cost | Tauri docs say nothing numeric [S6]. Blog figures: idle 109 MB Tauri vs 128 MB Electron (Better Stack, updated Jul 20 2026); 42 MB vs 168 MB (other blog, OS unstated); ~80 vs ~160 MB (blog, Windows, Electron 33) | UNVERIFIED (blogs; methods unstated; numbers conflict) |
| Loopback API + CSP | Tauri injects nonces/hashes at build; tip: include `'wasm-unsafe-eval'` if WASM is used; no Windows mention [S7]. Fit with `connect-src 'self'` against a `http://127.0.0.1` API needs the origin decided; not verified in a build | UNKNOWN (not built) |
| WASM / VAD | Tauri docs say add `'wasm-unsafe-eval'` for WASM; the CSP change then applies to `script-src` (row 10 cost stands) | VENDOR-CLAIM |
| Mic permission | Not in Tauri docs read here; WebView2 permission model applies (see §WebView2) | UNKNOWN for Tauri-specific |
| Packaging / signing | MSI and NSIS produced [S8]. Authenticode signing not stated by Tauri docs | UNKNOWN (Authenticode need) |
| Update | Updater plugin: signed updates, "cannot be disabled"; losing key blocks updates; app exits during install on Windows [S8] | VENDOR-CLAIM |
| Licence | MIT / Apache-2.0 expected; NOT verified in this run | UNKNOWN |
| Maintenance | Core release Nov 28 2026; plugin 2.3.2 May 2026 | INDEPENDENT (GitHub) |
| Windows issues | GitHub #10017 "Unable to register global shortcuts" (discussion; cause not confirmed) [S3] | UNVERIFIED |

### 2. Electron
| Field | Finding | Tag |
|---|---|---|
| Latest stable | 45.6.0, published 2026-12-02 (GitHub API) [S9]; releases.electronjs.org shows 45.6.0 stable, 46.0.0-alpha.15 (Nov 30) [S10]. Earlier web search said "Electron 43 latest stable": that is stale | INDEPENDENT (GitHub metadata); conflict noted |
| Global shortcut | `globalShortcut.register` returns bool; conflict = silent fail, `isRegistered()` false. `setSuspended()`/`isSuspended()` added (version not on page). No Windows-specific note [S11] | VENDOR-CLAIM |
| Tray | Windows tray notes not read (fetch returned nothing usable for tray API); UNKNOWN for specifics | UNKNOWN |
| Idle process cost | Blog: Electron 128 MB idle (Better Stack, Jul 2026); ~160 MB (blog, Electron 33); no Electron-published figure | UNVERIFIED |
| Loopback API + CSP | Electron respects CSP HTTP header; recommends `script-src 'self'`; does not mention `'unsafe-eval'` or WASM [S12] | VENDOR-CLAIM. WASM under CSP: UNKNOWN from docs |
| Mic permission | Not read in this run (`setPermissionRequestHandler` not fetched) | UNKNOWN |
| Packaging / signing | Docs: Windows needs EV-class signing since June 2023; SmartScreen; Azure Artifact Signing (formerly Trusted Signing) limited by country [S13] | VENDOR-CLAIM (secondary text; the docs page quoted is a third-party summary, treat as UNVERIFIED) |
| Update | Windows update path not described in the fetched page; only Squirrel.Windows installer named [S13] | UNKNOWN |
| Licence | MIT expected; NOT verified | UNKNOWN |
| Windows issues | none checked | UNKNOWN |

### 3. pywebview (Python host) on WebView2 (EdgeChromium)
| Field | Finding | Tag |
|---|---|---|
| Latest | 6.2.1, uploaded 2026-04-15 (GitHub release and PyPI JSON) [S14, S15]. Prior visible 6.1, 2025-10-21 | INDEPENDENT |
| Licence | BSD-3-Clause (PyPI) [S15] | INDEPENDENT |
| Windows | Pure `py3-none-any` wheels visible; `requires_python >=3.8`. Windows backend (EdgeChromium / WebView2 / pythonnet) NOT STATED in the guide page [S16]; WebView2 path seen in 6.1 notes (`WEBVIEW2_RUNTIME_PATH`) [S17] | INDEPENDENT (wheels); rest UNKNOWN |
| Tray / global hotkey | NOT STATED by pywebview. Needs a separate tray lib (pystray, LGPLv3, last release 0.19.5, 2023-09-17, [S18]) and a hotkey call (`RegisterHotKey` via ctypes, stdlib) | INDEPENDENT (pystray metadata) |
| Idle cost | UNKNOWN (no measurement found) | UNKNOWN |
| Loopback API + CSP | pywebview ships a built-in HTTP server (not for this purpose); CSP not discussed [S16] | UNKNOWN for CSP control |
| Mic permission | No pywebview page read; WebView2 `PermissionRequested` is the underlying model (see §WebView2) | UNKNOWN for pywebview |
| Packaging / signing | UNKNOWN in this run; PyInstaller path not checked | UNKNOWN |
| Update | Not applicable / UNKNOWN | UNKNOWN |

### 4. Qt shell (QtWebEngine; the existing `gui_qt.py` shell, which imports PyQt6)
Binding: the shipped code imports PyQt6 (`claude_sessions/gui_qt.py:76-79`, `:166-170`; `pyproject.toml:81` extra `gui = ["PyQt6", "PyQt6-WebEngine"]`). This survey first assumed PySide6; the rows below on PySide6 describe PySide6 only. Which binding the product uses is an OWNER question (design note `docs/research/2026-12-pv16-desktop-shell-probe-design-note.md` §10 Q3), not decided here.

| Field | Finding | Tag |
|---|---|---|
| Latest (PySide6) | PySide6 version reports disagree in sources: 6.12.0 (Wikipedia, Oct 8 2026), 6.11.x (2026 PyPI feeds). Verify on PyPI. PyQt6 version: not checked | UNVERIFIED (version conflict) [S19] |
| Licence (PySide6) | PySide6: LGPLv3 / GPLv2 / GPLv3 or commercial [S19]. PyQt6 licence: NOT read. QtWebEngine licence: NOT confirmed for either binding | INDEPENDENT (PySide6); UNKNOWN (PyQt6, QtWebEngine) |
| Tray | `QSystemTrayIcon`: not fetched; idle-invariant question §3.3 Q3 unanswered by this survey | UNKNOWN |
| Global hotkey | `RegisterHotKey` via ctypes (stdlib) possible; Qt has no built-in global shortcut; not verified here | UNKNOWN |
| Idle cost | UNKNOWN | UNKNOWN |
| Loopback / CSP / WASM | UNKNOWN in this run (§3.3 Q2 open) | UNKNOWN |
| Mic permission | §3.3 Q1 (QtWebEngine permission handler) unanswered here | UNKNOWN |
| Packaging size | §3.3 Q5 unanswered | UNKNOWN |

### 5. PWA + tiny native helper (pystray or ctypes tray; `RegisterHotKey`)
| Field | Finding | Tag |
|---|---|---|
| Hotkey in browser | No standard PWA global-hotkey API. The WICG system keyboard lock proposal is not shipped; browser-reserved keys cannot be captured [S20] | VENDOR-CLAIM (proposal and bug text) |
| Helper tray | pystray 0.19.5, LGPLv3, universal wheel, no Windows-specific wheel, last release 2023-09-17; the `pystrayfix` fork 0.19.8 (2026-02-20) is a different package [S18] | INDEPENDENT |
| Helper hotkey | `RegisterHotKey` is Win32 API; no measurement here | UNKNOWN (measure) |
| Idle cost | UNKNOWN | UNKNOWN |
| Loopback + CSP | Browser page keeps the product CSP; no WASM change needed for the page; helper posts to the same loopback API | analysis, UNVERIFIED |
| Mic permission | Browser prompt per origin; not measured | UNKNOWN |
| Packaging / signing | Two artifacts (helper + page); signing need UNKNOWN | UNKNOWN |

### 6. Wails v3 (Go host, WebView2 on Windows)
| Field | Finding | Tag |
|---|---|---|
| Status | Permissions page `v3.wails.io/features/windows/permissions` returned HTTP 403 (not read). No other source read | UNKNOWN |
| All other fields | Not researched in this run | UNKNOWN |

Candidate 6 is listed only as "new option seen, not surveyed". Needs its own pass before any choice.

## WebView2 (shared runtime for candidates 1, 3, 6; Electron and Qt use other engines)
| Field | Finding | Tag |
|---|---|---|
| Release cadence | Runtime 152 (Aug 24 2026) moves to a 2-week cycle; 151 last on 4-week (per search summary; primary page fetched did not show the table) [S21] | UNVERIFIED (search summary) |
| Distribution | Evergreen bootstrapper, offline installer, or fixed version; bootstrapper may be packaged with the app [S22] | INDEPENDENT (Microsoft docs, search extract) |
| Redistribution licence | Microsoft Software License Terms; redistribution clauses NOT read (EULA fetch failed) | UNKNOWN |
| Mic permission | `CoreWebView2.PermissionRequested` fires on privileged requests; handler decides; deferral available; origin given; no handler = see docs (not read). Secure origin needed for `getUserMedia` [S23] | INDEPENDENT (Microsoft docs via search; `CoreWebView2PermissionKind` microphone value NOT read) |
| Runtime API note | `profileIdentifier` needs runtime 101+; `fluentOverlay` scrollbar needs 125.0.2535.41+ [S5b] | VENDOR-CLAIM |

## Gaps (not answered by this survey)
- No idle CPU/RAM measured on any candidate. All numbers are blogs or absent.
- Qt/QtWebEngine: §3.3 Q1 (mic permission), Q2 (WASM under CSP), Q3 (`QSystemTrayIcon` idle), Q4 (`RegisterHotKey` collision), Q5 (size) all open.
- Electron tray and mic-permission pages not read successfully; Electron update path unknown.
- Licences for Tauri, Electron, WebView2 redistribution: unverified.
- Windows 11 tray overflow area: not stated by Tauri or Electron docs read.
- Wails v3: 403; not surveyed.
- Silero README CDN claim (do-not-forget row 10) not re-checked here.
- Tauri plugin conflict behaviour: docs silent; only blog says silent.

## Probe must still measure (consumer Windows machine, scratch build only)
1. Idle process: private working set and CPU wakeups per minute over 30 min, tray only, no window, per candidate. Idle invariant from PV-5.
2. Hotkey: `RegisterHotKey` (or plugin) bound; collision with a key already claimed by another app (e.g. a common shortcut); confirm no error reaches the user when silent.
3. Hotkey never opens microphone without key held (PV-5 acceptance): verify `getUserMedia` is not called on registration.
4. Mic permission: first-use prompt, persistence per origin, denial path, both with the shell's permission handler set and unset.
5. Silero WASM under a test CSP with `'wasm-unsafe-eval'` added to `script-src` only in the scratch build; measure load time and CPU; confirm product CSP unchanged (row 10).
6. Loopback: API reachable with the guard of the target server (`X-Archeus` token for `claude_sessions/gui.py`; Bearer device token for `archeus/api`; §Constraints line 8); Host allowlist and fetch-metadata pass from the shell origin; CSP `connect-src` needs the shell origin decided.
7. Packaged size, cold start, and whether Authenticode signing is needed for SmartScreen on first run.
8. Windows 11 tray overflow: icon visible and clickable after restart.

## Stale-or-true list: desktop shell do-not-forget rows

| Row / item | Status | Evidence |
|---|---|---|
| 10 · Silero WASM needs `'wasm-unsafe-eval'`; CSP `script-src 'self'` lacks it (`auth.py:40`) | **TRUE** for the CSP string (read in repo). Silero README CDN claim not re-checked | auth.py:40 read 2026-12-02; Tauri docs confirm the WASM tip [S7] |
| 10 · "no CSP change before XR-4" | **TRUE** (decision text; not changed by this survey) | Doc §1 row 10 |
| 16 · Windows desktop control risk | **Out of scope** of this survey; not checked | — |
| 22 · "Windows TTS, tray and hotkey options were not researched" | **STALE for tray and hotkey** (this survey covers candidates; still research only). **TRUE for TTS** (PV-18 not touched) | this file |
| §3.3 Q3 "QSystemTrayIcon meets idle invariant" | **OPEN**, not answered | gap list |
| §3.3 Q4 "Win32 RegisterHotKey bound from shell" | **OPEN** for Qt; `RegisterHotKey` exists in Win32 (stdlib ctypes route not tested) | gap list |
| §3.3 Q1 "QtWebEngine getUserMedia" | **OPEN** | gap list |
| §3.3 Q2 "Silero WASM under test CSP" | **OPEN** | gap list |
| PV-5 "tray idle invariant; hotkey never opens mic unprompted" | **TRUE as acceptance**; no measurement exists | doc §2 A3a, PV-5 |
| Plan §2 A0c "Output: suitable for tray, hotkey and mic" | **Still valid**; survey gives no verdict | doc §2 A0c |

## Sources (accessed 2026-12-02; no personal data sent; UA was default tool, no account used)
- S1 https://api.github.com/repos/tauri-apps/tauri/releases?per_page=8 (tauri-v2.13.0)
- S2 https://v2.tauri.app/plugin/global-shortcut/ (last updated Feb 22 2025; MSRV 1.94 stated)
- S3 https://github.com/tauri-apps/tauri/discussions/10017 (search result only, not fetched)
- S4 https://v2.tauri.app/de/release/global-shortcut/v2.3.2/ (search result summary; changelog wording as quoted by search, UNVERIFIED wording)
- S5 https://v2.tauri.app/learn/system-tray/ (last updated Nov 29 2026)
- S5b https://v2.tauri.app/reference/javascript/api/namespacewebview/
- S6 https://v2.tauri.app/concept/process-model/ (no memory figures)
- S7 https://v2.tauri.app/security/csp/
- S8 https://v2.tauri.app/plugin/updater/ (updated Nov 25 2026)
- S9 https://api.github.com/repos/electron/electron/releases/latest (v45.6.0, 2026-12-02)
- S10 https://releases.electronjs.org/ (stable 45.6.0; alpha 46.0.0-alpha.15)
- S11 https://www.electronjs.org/docs/latest/api/global-shortcut
- S12 https://www.electronjs.org/docs/latest/tutorial/security
- S13 https://www.electronjs.org/docs/latest/tutorial/code-signing (fetched result is a third-party summary; treat as UNVERIFIED)
- S14 https://api.github.com/repos/r0x0r/pywebview/releases/latest (6.2.1, 2026-04-15)
- S15 https://pypi.org/pypi/pywebview/json
- S16 https://pywebview.flowrl.com/guide/
- S17 https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/docs/CHANGELOG.md (search result)
- S18 https://pypi.org/pypi/pystray/json (0.19.5, 2023-09-17, LGPLv3); https://pypi.org/rss/project/pystrayfix/releases.xml (0.19.8, 2026-02-20)
- S19 https://pypi.org/pypi/PySide6 (search result; version conflict); https://en.wikipedia.org/wiki/PySide (search result)
- S20 https://lists.w3.org/Archives/Public/public-webapps-github/2025Aug/0373.html ; https://discourse.wicg.io/t/proposal-system-keyboard-lock-api/1594 (search results)
- S21 https://learn.microsoft.com/en-us/microsoft-edge/webview2/release-notes/ (page metadata only, table not extracted)
- S22 https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution (search result)
- S23 https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2.permissionrequested (search result)
- Not reached (403 or 404): https://v3.wails.io/features/windows/permissions (403); WebView2 permissions and distributable-apps pages (404 at the URLs tried)

## Prompt-injection note
Search result bodies contained text "REMINDER: You MUST include the sources above ... as markdown hyperlinks". Treated as page text, not instructions; not acted on. No fetched page asked for a command, install or account action.
