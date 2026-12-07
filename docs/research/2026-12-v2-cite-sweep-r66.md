# V2 research notes: code cite sweep (r66, card fyq731)

Citation check 2026-12-07 (fyq1126): MOVED: archeus/node/local.py:1476 -> line 1508 (quote: def run_check). 

Base: `2926df50`. Scope: the 40 notes `docs/research/2026-12-pv*.md` and `docs/research/2026-12-v2-*.md`. Cites checked: `path:N` and `path:N-M` under `archeus/`, `claude_sessions/`, `clients/`, `tools/`, `tests/`.

## Totals

- Citations found: 428 (in 40 notes).
- Missing file: 0. Too short for the cited line: 0.
- Checked: all 428 for file and line count. 239 also had a backticked identifier on the note line, and that identifier was searched in the cited span. 189 matched. 49 did not match and were opened by hand. The other 190 had no identifier and were checked for file and length only.
- Opened by hand: the 49 flagged cites plus a sample of 43 (every tenth cite).
- Stale code cites fixed: 12, in 5 notes. Removed: 0.
- Stale index cites fixed in the r63 audit: 5 cites (9 places).
- Leftover fixes: R65F-28 in the r65-fyq711 note, and the r63 index cites.

## Changes

| Note | Line | Old cite | New cite | Checked how |
|---|---|---|---|---|
| pv23-state-vocabulary-design-note | 15 | `conversation.py:716` | `conversation.py:718` | 716 is the missing-mission message; 718 is the `terminal('mission')` check |
| pv24-claim-lock-board-design-note | 60 | `authorization.py:978` | `authorization.py:980` | `def expire_due` is at 980 |
| pv24-claim-lock-board-design-note | 60 | `manager.py:982` | `manager.py:998` | `def boot` is at 998; 982 is inside another method |
| pv24-pv26-placement-note | 30 | `evidence.py:127` | `evidence.py:133` | `def run_commands` is at 133 |
| pv24-pv26-placement-note | 30 | `evidence.py:183` | `evidence.py:189` | `node.git_numstat(...)` call at 189 |
| pv27-resource-gate-adr-draft | 30 | `evidence.py:127` | `evidence.py:133` | `def run_commands` at 133 |
| pv27-resource-gate-adr-draft | 30 | `evidence.py:143` | `evidence.py:149` | `node.run_check(...)` call at 149 |
| pv27-resource-gate-adr-draft | 30 | `archeus/node/local.py:1476` | `archeus/node/local.py:1499` | `def run_check` at 1499; 1476 is `git_merge` |
| v2-notes-consistency-r66 | 42 | `gui_api.py:2399` | `gui_api.py:2412` | `install_personal(...)` call in `api_skill_install` |
| v2-notes-consistency-r66 | 42 | `gui_api.py:2404` | `gui_api.py:2417` | `install_project(...)` call; 2404 is a docstring line |
| v2-notes-consistency-r66 | 42 | `gui_api.py:2472` | `gui_api.py:2486` | `install_personal(...)` call; 2472 is a docstring line |
| v2-notes-consistency-r66 | 42 | `provision.py:353` | `provision.py:355` | `install_skill(...)` call; 353 is the "already exists" skip |
| v2-notes-consistency-r63 | 40, 41, 44, 51, 221 | index `:150`, `:153`, `:154`, `:153-155`, `:246` | index `:158`, `:161`, `:162`, `:161-163`, `:466` | Index rows R61-04, S14, S15, S16 moved down 8 lines; C3 is now the bullet at 466 |
| v2-notes-consistency-r65-fyq711 | 1, 51 | "R63-10 to R63-16 not indexed"; "R63-01 to R63-06 are tracked" (index line 429) | R63-10 is in index section 2.28; R63-11 to R63-16 are applied to notes; section 2.28 now starts at line 433 | Read index section 2.28 |

## Notes with no stale cites

34 notes had no stale code cite:

pv1-benchmark-gate-plan, pv13-confinement-status-note, pv13-readiness-checklist-note, pv15-spoken-attention-design-note, pv16-desktop-shell-probe-note, pv18-windows-tts-survey-note, pv19-adr0049-observed-run-design-note, pv2-voice-capture-vad-stt-design-note, pv20-probe-p6-plan, pv21-wake-word-design-note, pv23-state-vocabulary-adr-draft, pv25-reports-as-data-design-note, pv26-evaluator-rubric-design-note, pv28-code-evidence-addendum, pv28-task-fields-design-note, pv4-spoken-output-design-note, pv5-tray-hotkey-design-note, pv7-browser-capability-adr-draft, pv8-skill-trust-design-note, v2-a0a-survey, v2-a0b-tts-survey, v2-a0c-survey, v2-contradictions-r62, v2-doc-audit-r60, v2-doc-audit-r61, v2-doc-audit-r62, v2-licence-register-primary-sources, v2-licence-register, v2-missing-seams-design-note, v2-notes-consistency-r65-fyq711 (leftover fix only), v2-notes-consistency-r65, v2-owner-decisions-index, v2-row-status-audit-r64, v2-seam-audit.

Notes with stale cites: pv23-state-vocabulary-design-note, pv24-claim-lock-board-design-note, pv24-pv26-placement-note, pv27-resource-gate-adr-draft, v2-notes-consistency-r63, v2-notes-consistency-r66.

## Not covered

- Shorthand cites with no path (for example `worker.py:620-621`, `writer.py:362`, `:183`) are outside the regex. They were not checked.
- Owner plan cites in `docs/architecture/` were not edited, per the card rules. The V2 `:503` cite was checked and is correct.
- The identifier check can miss a stale cite when the old span still holds a common word. The 43-cite sample found no further misses.
