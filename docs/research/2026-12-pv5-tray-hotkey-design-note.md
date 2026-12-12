# PV-5 design note: tray and push-to-talk hotkey (V2-A3a)

Re-anchored 2026-12-08 (fyq1181), on base `a4fa52bb`. Old text kept below.
- MOVED: `archeus/api/routes.py:1174` is now a blank line. The pause-all route with the `control` scope is at `archeus/api/routes.py:1244`; its handler `pause_all` is at `archeus/api/routes.py:185`. `SHELL_SCOPES` is `archeus/cli/gui.py:28`, as cited on the same line.

Status: research note. Nothing here is decided or authorised to start. Owner questions
are written as questions with one recommendation each (section 6).

## 1. Gap this note fills

V2-A3a (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:177`) is a production phase, and
production readiness rule 3 (same file, line 104) needs a threat-model entry for its security
boundary. Three things were missing on base:

- No design note for PV-5. Its source cell says "none (tray and hotkey not researched)".
- No threat-model entry. `docs/architecture/pv20-threat-model.md:234` lists the future surfaces as
  microphone (V2-A1), screen capture (V2-A5) and desktop input injection (V2-A5). The tray and the
  hotkey are not listed. The row-status audit (`docs/research/2026-12-v2-row-status-audit-r64.md`,
  section 3.1 item 4 and section 3.4) records the same absence.
- An acceptance list that can be run. V2:188-189 names two rules ("idle invariant" and "hotkey
  never opens the microphone without the key held or pressed") and an evidence line, but no tests.

This note supplies the threat-model text, the acceptance test names, the risks with their
mitigations and the questions the owner must answer. The hotkey build also waits for V2-A1 (V2:181).

## 2. Scope

In: a tray icon that shows the existing status mark; a global push-to-talk hotkey that opens
capture only for the duration of the key act.

Out: the capture path itself (V2-A1, PV-2); spoken output (V2-A2); spoken Attention (V2-A3b,
PV-15); any new Core route. V2:180 and V2:187 say the tray reads only the status mark. ADR-0050 §2
says nothing about what the tray reads (`docs/architecture/decisions/ADR-0050.md:25` lists "a tray"
as a client only). Two tray programs exist: the V1 shell in `archeus/cli/gui.py`, which holds control
scope (section 3, row 1), and the proposed V2 reader, which this note designs.

## 3. Facts this note relies on (all sourced)

| Fact | Source |
|---|---|
| The V1 tray (the desktop shell, `archeus/cli/gui.py`) requests scopes `observe` and `control`, posts Pause all and reads event payloads | `archeus/cli/gui.py:28` (`SHELL_SCOPES`), `:188` (POST pause-all), `:215` (events read); `archeus/api/routes.py:1244` (was `:1174` at d57fb02a) (pause-all needs `control`) |
| The V2 spec says the tray reads only the status mark, `GET /v1/status` (`observe`); the V1 tray code does not do that | `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:180`, `:187`; `archeus/api/routes.py:1197` (route exists, `observe`); `docs/research/2026-12-v2-seam-audit.md:50` (checked, no seam) |
| The hotkey opens capture only on an explicit act (hotkey or button), visible while open, closed when the act ends; nothing captured between activations | `docs/architecture/decisions/ADR-0050.md` §2 |
| An automation or model never opens the microphone | ADR-0050 §2 |
| Tray idle pass line not yet fixed (zero wake-ups and zero CPU-time growth is the proposal) | `docs/research/2026-12-pv16-desktop-shell-probe-note.md:103`; index PV16R-Q3 |
| `RegisterHotKey`: WM_HOTKEY must be processed on the calling thread (NULL hWnd); cross-thread association fails; collision "typically" fails | `docs/research/2026-12-v2-a0c-survey.md:90-95` (VENDOR-CLAIM, S13) |
| The Qt shell's hotkey behaviour is not in any source | `docs/research/2026-12-pv16-desktop-shell-probe-note.md:56` (probe Q4) |
| `pynput` 1.8.2 is listed as a push-to-talk key listener, licence LGPLv3 from a repo note, status UNKNOWN, "not named in V2" | `docs/research/2026-12-v2-licence-register.md:97` |
| `PyQt6` (the `gui` extra) has licence status CONFLICT | `docs/research/2026-12-v2-licence-register.md:87`; `pyproject.toml:81` |
| XR-9 telemetry gate: the phase list omits A3a, the shared gate text says "every production phase" | `docs/research/2026-12-v2-row-status-audit-r64.md` section 3.2 item 9 |

## 4. Threat-model entry (proposed text for pv20-threat-model.md, section "Residual risks")

Add to the future-surfaces list at line 234:

- **Tray and hotkey (V2-A3a).** The V2 tray is a reader of the status mark, `GET /v1/status` (observe
  scope, V2:187), and has no audio or transcript access by design. The V1 shell tray that exists today
  holds `observe` and `control` and can pause all missions (`archeus/cli/gui.py:28`, `:188`;
  `archeus/api/routes.py:1174`). This entry covers the V2 reader only; whether it gets its own process
  and credential is open (PV5-Q5). The hotkey is a trigger for the push-to-talk capture of
  V2-A1 and nothing else. Risks: (a) a hotkey registration that fires without a key act opens the
  microphone; (b) a background process that keeps a global key listener sees keystrokes outside the
  hotkey, which is a keylogger shape and must not be used (see Q3); (c) a registration collision
  silently disables the hotkey, so the user thinks capture is off when it is on or the reverse.
  Mitigations: the capture entry point checks that the capture was requested by a key act in the
  same process session (tested, section 5); no key listener other than the registered hotkey; a
  visible failure state in the tray when registration fails.

Whether this text is filed in `pv20-threat-model.md` or in ADR-0051 §3 is UNVERIFIED (the P20 owner
has not said which file owns future-surface entries).

## 5. Acceptance tests (red names, no code)

Tray (process level): (see Open design gaps r71-3)
- `tray_idle_zero_wakeups_over_window` (pass line: proposed in PV16R-Q3, not yet owner-confirmed)
- `tray_idle_cpu_time_flat_over_window`
- `tray_reads_only_status_mark` (the tray module imports no capture, audio or transcript module)
- `tray_shows_registration_failure` (a failed hotkey registration is visible in the tray state)

Hotkey:
- `hotkey_press_opens_capture_once`
- `hotkey_release_closes_capture` (needs a release source, see Q2)
- `hotkey_without_key_act_never_opens_microphone` (a replayed or spurious WM_HOTKEY-like event
  with no act in the session is refused)
- `hotkey_collision_reports_not_silent`
- `hotkey_key_listener_only_registered_key` (no global keystroke capture beyond the hotkey)

Each name maps to one test. None exists on base. The fixtures would need the probe build (PV-16).

## 6. Owner questions (one recommendation each; not decided here)

- **PV5-Q1. Does the XR-9 telemetry gate apply to A3a?** Decided: yes, the tray is covered by the same telemetry gate (owner-answers-r59.md:45, item 1). The index and V2:421 list A1, A2, A4, A5;
  the shared gate text (V2:114) says "every production phase". Recommendation: yes, treat A3a as
  gated by XR-9, because it costs one more confirmation and avoids an unreviewed component in the
  desktop client.
- **PV5-Q2. Hold to talk or press to toggle?** Decided: hold to talk (owner-answers-r59.md:49, the PV-5 line, "Q5 hold"). ADR-0050 §2 says capture "closes when the act ends",
  and V2:187 says "held or pressed". Recommendation: hold to talk, matching ADR-0050 §2 literally.
  Caveat: RegisterHotKey reports a key press (WM_HOTKEY); whether it also reports release is
  UNVERIFIED (check the Microsoft RegisterHotKey page cited as S13). If it does not, no toggle
  fallback is proposed: a toggle keeps capture open after the key is released, which ADR-0050 §2
  does not allow (`docs/architecture/decisions/ADR-0050.md:33-34`). The PV-16 probe's toggle mode
  does exactly that (`tools/probe_hotkey.py:68-69` returns on release without closing; toggle is the
  probe's default, `:142`); it is a probe mode, not a design. Hold-to-talk then waits for a release
  source; see PV5-Q4.
- **PV5-Q3. Which hotkey mechanism?** Options: `RegisterHotKey` from the shell (no new dependency),
  or `pynput` (a global key listener, licence status UNKNOWN per the register). Recommendation:
  `RegisterHotKey` from the shell, and no `pynput`, because a global key listener sees every
  keystroke and the register has no clean licence row for it. Verify after the PV-16 probe Q4 runs.
- **PV5-Q4. Amend ADR-0050 §2 to allow a press-to-toggle mode?** ADR-0050 §2 requires capture to
  close when the act ends (`docs/architecture/decisions/ADR-0050.md:33-34`), which a toggle does not
  do. Recommendation: no amendment. Keep hold-to-talk; if RegisterHotKey reports no release, find a
  release source (verify S13, then PV-16 probe Q4) before any hotkey build.
- **PV5-Q5. Should the V2 tray reader share a process and credential with the V1 shell?** The V1
  shell holds `observe` and `control` (`archeus/cli/gui.py:28`), posts Pause all (`:188`; the route
  needs `control`, `archeus/api/routes.py:1174`) and reads event payloads (`:215`). The V2 spec
  describes the tray as a status-mark reader (V2:180, V2:187). Recommendation: a separate process
  with an observe-only credential for the V2 tray, so the reader holds no control or approve scope,
  while the V1 shell keeps its own grant. This is an open design point.

Open questions from the r65 audit (`docs/research/2026-12-v2-notes-consistency-r65-fyq711.md`, section 1). Not decided here; one recommendation each in the owner index under the same ids (section 2.25 for R65F-02, R65F-03, R65F-05; section 2.26 for R65F-04).

- **R65F-02**: does the push-to-talk hotkey stop playback? This note limits the hotkey to opening capture (section 4); PV-4 section 1 names no interrupt trigger (`docs/research/2026-12-pv4-spoken-output-design-note.md:16`), and ADR-0050 section 4 lets the client stop playback.
- **R65F-03**: does a hotkey press during playback open the microphone? PV-4 section 1 mutes it while speaking when A1 is present (`docs/research/2026-12-pv4-spoken-output-design-note.md:18`). No rule is set here.
- **R65F-04**: which process speaks Attention items, the tray or a separate observe-only reader? See PV-15 section 6.
- **R65F-05**: hold only, or "held or pressed" (V2:187, V2:189)? Question 2 recommends hold, matching ADR-0050 section 2 (`docs/architecture/decisions/ADR-0050.md:33-34`); the V2 wording is the owner's to amend. Answered by the owner 2026-12-02 (r59, PV-5 Q5): hold only; the V2 wording at V2:187 and V2:189 is still to be amended to match.

## 7. Risks without a mitigation yet

- The collision behaviour of `RegisterHotKey` for the default push-to-talk key is UNKNOWN. No
  default key is chosen. Mitigation: the probe (PV-16 Q4) picks a key and records the collision result.
- The tray idle pass line is a proposal. Mitigation: PV16R-Q3 owner answer, then the idle run.
- The licence status of the Qt binding (CONFLICT, LIC-G2) blocks the probe build for production,
  not for research (PV16R-Q2). This note does not resolve it.

## 8. UNVERIFIED items

- Whether `RegisterHotKey` reports key release. Verify: read the Microsoft page cited as S13 in
  `docs/research/2026-12-v2-a0c-survey.md`, then run probe Q4.
- Whether `pynput` is actually used anywhere. Verify: grep the repo for `pynput` (none found in
  `pyproject.toml`; the register row says "not named in V2").
- Whether the V1 shell's `control` scope is meant to stay for the tray. Verify: owner answer to
  PV5-Q5 (`archeus/cli/gui.py:28`).
- Which file owns future-surface threat entries. Verify: the P20 owner.
- The tray idle pass line. Verify: owner answer to PV16R-Q3, then the idle measurement on the
  owner's Windows build.

## 9. Sources read

Every file cited above, read on base at commit f16e48fd.

## Open design gaps (Codex r71, 2026-12-10)

Source: `.collab/reviews/CODEX-REVIEW-design-v2-r71-desktop.md` (VERDICT: CHANGES, row 3) and `.collab/runs/triage-codex-design-v2-r71.md` (r71-3 REAL, design gap). Cite check at base `6262eb1b` (card fyq1361): this note `:74`, layer file `:184`, `docs/architecture/decisions/ADR-0027.md:14` to `:15`, `archeus/cli/gui.py:200` to `:205`, `claude_sessions/gui_qt.py:244` to `:250` (see the r87 section of `docs/research/2026-12-v2-notes-weak-cites-r73.md`). Nothing here is decided. This entry is a proposal for the owner (owner question Q134 in `.collab/runs/owner-questions-r55.md`). No step, threat text or acceptance name in this note is changed.

1. **r71-3. The tray has no Core-lost or restart behaviour (P2 in Codex r71; this note `:74` to `:78`, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:184`, `docs/architecture/decisions/ADR-0027.md:14` to `:15`, `archeus/cli/gui.py:204` to `:205`, `claude_sessions/gui_qt.py:247` to `:248`).** The tray acceptance list (`:74` to `:78`) has no Core-loss or restart case, although the layer requires the tray mark from `/v1/status` (`:184`) and ADR-0027 defines a hollow mark for the disconnected state (`:14` to `:15`). The shell maps an unreadable Core to None (`gui.py:204` to `:205`), and the tray then shows the plain icon (`gui_qt.py:247` to `:248`). INFERRED trigger: Core exits while the tray keeps running, so the tray reads as idle, or the previous mark persists.
   PROPOSED: An explicit disconnected mark (ADR-0027's hollow mark), a freshness expiry, and reattach when Core restarts; add Core-exit and restart acceptance cases.
