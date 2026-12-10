# Desktop-control capability (PV-6, XR-6): ADR draft

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `CAPABILITIES` at `archeus/core/domain/entities.py:1069` (was :1013; the checker's :1071 is a body line).

Dated check 2026-12-07 (fyq1149, base `0fc2cfc5`; old text kept below). The fyq1139 re-anchor below holds on its base `34f2826c`. Commit `ea1402bf` (after `34f2826c`) moved `archeus/core/domain/entities.py`, so on `0fc2cfc5` the entities cites are stale: `CAPABILITIES` is at `:1069` (not `:1066`), and the unknown-capability refusal `unknown = set(self.capabilities_required) - set(CAPABILITIES)` is at `:1163` (not `:1160-1162`; those lines are the unknown-action-class and self-dependency refusals). `actions.py:15-18`, `rules.py:23`, `:37-39`, `:47-56`, `routes.py:1009-1012`, `:1020`, `auth.py:247`, `:286`, `authorization.py:399` and `policy/engine.py:129` hold on `0fc2cfc5`.

Re-anchored 2026-12-07 (fyq1139), on base `34f2826c`. Old text kept below. Every code citation was opened on that base. The fyq1126 correction (`CAPABILITIES` at `entities.py:1066`) was re-checked and holds. OK = same content at the cited line (or within 2 lines); MOVED = same content at the new line.
- MOVED: `entities.py:1102-1104` (unknown capability word refused) and `:1096-1097` (refusal at the unmapped-tool path, as cited) to `:1160-1162` (`unknown = set(self.capabilities_required) - set(CAPABILITIES)`).
- OK: `actions.py:15-18` (`ACTION_CLASSES`, 13 classes); `actions.py:22` (`CORE_CLASSES`, `mission.start`).
- OK: `rules.py:23` (`STEP_UP_CLASSES`); `rules.py:25` (`IMPLIED`); `rules.py:37-39` (`_profile` defaults: ASK, with read and web ALLOW at `:39`); `engine.py:129` (`step_up` for ASK on STEP_UP classes, `archeus/core/policy/engine.py`); rule 7 at `archeus/core/policy/engine.py:15`.
- MOVED: `rules.py:46-55` (the three profiles) to `PROFILES` `:47-56`, no `desktop` override; `rules.py:104-114` (`implied()`) to the same lines.
- OK: `authorization.py:399-408` (`step_up = any(i.get('step_up') ...)` at `:399`); `authorization.py:376-386` (`_stale` and `live_or_supersede`, `:376-387`).
- MOVED: `routes.py:1005-1011` (PIN proof, `_with_step_up`) to `decide_approval` `:1009-1012`, which calls `_with_step_up`; its def is at `routes.py:1020`. `routes.py:888-895` (cited as the approval decision route, "not traced") is the message route `post_message`; the approval decision route is `decide_approval` at `:1009`.
- MOVED: `auth.py:278` (`LIMIT = 5`, lockout after five wrong proofs) to `:286`. `FAIL_LIMIT = 10` at `:247` is a different limit (redeem failures), not the step-up lockout.
- MOVED: `canonical.py:424` (unknown tool falls through) to `canonicalise` `:422`; the fallback is `_unclassified(str(tool))` at `:430`. `canonical.py:585-586` (`_unclassified`) to its def at `:625-626`, which returns `Action(action_class='exec', ...)`. The fall-through to `exec` still holds.
- OK: `canonical.py:131` (`pwsh` family); `canonical.py:287` (`EXECUTOR_TOOLS` lists `pwsh`).
- OK: `mxc.py:24` (`NATIVE_RUN_ENABLED = False`); `mxc.py:25-26` (the UI posture comment); `mxc.py:170` (`'ui': {..., 'injection': False}`); `mxc.py:261-263` (policy-block check on `ui`); `isolation.py:56` (`PRODUCTION_DISPATCH_ENABLED = False`); `isolation.py:456` (`A4_ENFORCED = False`).
- Effect on the draft: no cited code is CHANGED or REMOVED, so no owner question is raised. The approval-route point in the "not traced" list (`routes.py:888-895`) can now be traced at `decide_approval` (`routes.py:1009`).

Citation check 2026-12-07 (fyq1126): MOVED: `archeus/core/domain/entities.py:1013` -> line 1066 (`CAPABILITIES` defined there, moved from line 1013). 

**Status:** DRAFT, not accepted. No ADR number. The number is assigned at acceptance, in acceptance order (owner index PV23-N5, `docs/research/2026-12-v2-owner-decisions-index.md:91`). ADR-0054 is taken (`docs/architecture/decisions/ADR-0054.md:3`).
**Date:** 2026-12-06.
**Base:** branch `pv20-fyq748`, base `b8d5d860` (integration `pv20-int36`). Every `file:line` below was opened on that base. Lines copied from other notes are marked as such. Re-read in r67 (card fyq752) on base `5f52bb6d`: the cites hold there, with the corrections marked "r67" below.
**Relates to:** PV-6 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:485`); XR-6 register (`:386-395`); V2-A5 (`:220-240`); XR-9 (`:414-421`); ADR-0037; ADR-0050 section 6 and 11; ADR-0051 sections 3 and 5; ADR-0053 (UI policy, A4); ADR-0054.
**Sibling drafts:** PV-7 browser ADR draft (`docs/research/2026-12-pv7-browser-capability-adr-draft.md`); XR-6 design note (`docs/research/2026-12-xr6-desktop-capability-design-note.md`). This draft builds on the XR-6 design note and does not repeat its full option table.
**Build is not authorised by this draft.** Nothing in V2 production phases is authorised.

## Context

1. **The row.** PV-6 "Desktop-control capability harness", sources F-8 and F-51, phase V2-A5, blockers "XR-6, XR-9, PV-20, ADR-0037", "yes" for a desktop capability ADR, status `blocked-decision` (`ARCHEUS_V2_ASSISTANT_LAYER.md:485`).
2. **The requirement.** V2-A5 prerequisites: ADR-0037 implemented; a desktop capability ADR (the word, the action class and the screen-capture retention sub-choice); PV-20 admitted to production dispatch (`:223-227`). Security boundary: screen-capture and input-injection threat entries; visible and interruptible input takeover; UI Automation reads before SendInput writes; PowerShell only under policy; narrow typed integrations preferred (`:230-235`). Acceptance: a fixed Windows task suite run under approval; foreground-collision handling; screenshots handled under the data class; a telemetry-off proof (`:236-240`). Evidence: suite results and a threat-model review (`:241`, per the section's last line; UNVERIFIED line number).
3. **The register.** XR-6 is OPEN with options (a) word plus action class plus screen-capture handling, (b) narrow typed integrations only, (c) defer, and a retention sub-choice for screenshots and UI Automation trees (`ARCHEUS_V2_ASSISTANT_LAYER.md:386-395`). Owner: user. Safe to stay open: yes.
4. **The evidence rows.** F-8 and F-51 are "Windows desktop control; narrow integrations", requires decision, A5 (`ARCHEUS_V2_ASSISTANT_LAYER.md:540`). The research source for F-8 is X3 Windows Harness: `see` (PrintWindow), `key`/`type`/`click` (SendInput, which takes the foreground), `ax` (UI Automation), `script` (PowerShell), plus a browser (`docs/research/2026-10-external-research.md:215-217`, research claims tagged [S]).
5. **F-51 is cited for two things.** The research file uses F-51 for "narrow typed integrations preferred over pixel control" (`external-research.md:504`). The same file uses F-51 for "plaintext token files" (`external-research.md:571`, `:694`). The V2 doc row (`:540`) uses F-51 with the desktop meaning. This draft uses the desktop meaning. The owner must confirm it (question Q8).
6. **Policy rule already in V2 doc.** Input injection, desktop capture and the UI subsystem must not enter V1 "because it appeared in this research". The list includes "desktop input injection" and "a desktop harness or their action classes" (`ARCHEUS_V2_ASSISTANT_LAYER.md:593-596`).
7. **ADR-0050 section 6.** Desktop control exists only as a harness capability declared through the descriptor (ADR-0037), routed, policy-checked and approved (ADR-0007). Model text is never parsed into a tool call or command (ADR-0042 section 6). Narrow typed integrations are preferred over pixel or UI Automation control (`docs/architecture/decisions/ADR-0050.md:46-52`).
8. **ADR-0050 section 11.** Screen capture and input injection are named security consequences. Each needs a threat-model entry before its phase starts (`ADR-0050.md:67-73`).
9. **ADR-0051.** Named future surfaces: screen capture (`ADR-0051.md:62`) and desktop input injection (`ADR-0051.md:63`). Section 5: PV-20 "is required before V2-A5 (desktop control) reaches production, and it is considered for V2-A4" (`ADR-0051.md:73-76`). A Claude Code execution runs under the user's OS identity and keeps the user's reach into credential stores and the local Core control boundary (`ADR-0051.md:82-89`, the 2026-10-07 note).
10. **ADR-0054 changed the boundary.** Accepted by owner ruling 2026-12-02. Native AppContainer with a named-pipe broker, no admin step, no loopback exemption. It supersedes ADR-0053 section 1 only (`ADR-0054.md:3`, decision items 1-6 at `:29-34`). Its open points (`:86-92`) are all still open (r67: the earlier text said "items 1 to 4" and named item 4 as the UI default, which is item 7). Items 1 and 2 (origin attestation over a named pipe, pipe DACL for the AppContainer SID), item 3 (hardlink gate re-run) and item 6 (loopback denial) bear on this draft, and item 7 is the owner's own UI default (`:92`). The XR-6 design note (base `a4e07fba`) predates ADR-0054 and does not cite it. This draft uses ADR-0054.
11. **Activation gates stay closed.** `NATIVE_RUN_ENABLED = False` (`archeus/node/mxc.py:24`), `PRODUCTION_DISPATCH_ENABLED = False` (`archeus/node/isolation.py:56`), `A4_ENFORCED = False` (`archeus/node/isolation.py:456`). ADR-0054 decision item 5 keeps them closed (`ADR-0054.md:33`).
12. **The PV-20 identity conflict is still open.** ADR-0051 section 5 says PV-20 is "considered for V2-A4" (`ADR-0051.md:75-76`). ADR-0053 A4 says every production-dispatched execution runs under the PV-20 identity (`ADR-0053.md:234-236`, r67: was 221-222, which is the section 6 header). Owner index item 6 and row PV20-ID own the ruling (`2026-12-v2-owner-decisions-index.md:20`, `:156`). This draft does not resolve it. A desktop build depends on it.
13. **V1 code the capability would sit on (all read, none changed).**
    - Capability words: `CAPABILITIES = ('code_edit', 'shell', 'web', 'long_context', 'vision')` (`archeus/core/domain/entities.py:1013`). An unknown word is refused (`entities.py:1102-1104`). `vision` is a model input, not desktop control, so a desktop word must not reuse it (XR-6 design note section 2).
    - Action classes: a closed tuple of 13 classes (`archeus/core/domain/actions.py:15-18`), plus `mission.start` (`actions.py:22`).
    - Defaults: every class is ASK in every profile except `read` and `web`, which are ALLOW (`archeus/core/policy/rules.py:37-39`). The three profiles override some other classes (`rules.py:46-55`, r67 added), not `desktop`. A new class would be ASK everywhere unless a profile says otherwise.
    - Implied classes: `IMPLIED = {'code_edit': 'write_repo', 'shell': 'exec', 'web': 'web'}` (`rules.py:25`). A word with no row gives no class (`rules.py:104-114`).
    - Step-up: `STEP_UP_CLASSES = ('deploy', 'destructive')` (`rules.py:23`). The engine sets `step_up` true for an ASK in those classes only (`archeus/core/policy/engine.py:129`, rule 7 at `:15`).
    - Approvals: an approval presented for a set of items takes `step_up = any(item.step_up)` and stores it with the approval (`archeus/core/application/authorization.py:399-408`). A stale approval is superseded when the policy version or the step-up flag changes (`authorization.py:376-386`).
    - PIN proof: `_with_step_up` counts a paired client's PIN proof and hands the verdict to the writer (`archeus/api/routes.py:1005-1011`). Lockout after `LIMIT = 5` wrong proofs (`archeus/api/auth.py:278`).
    - Unmapped tools: an unknown tool falls through to an `exec` action (`archeus/core/execution/canonical.py:424`, `_unclassified` at `:585-586`).
    - PowerShell: maps to the `pwsh` family and is an executor tool name (`canonical.py:131`, `:287`). It is `exec` by default, not a desktop class.
    - Node posture: `UI_CODE_CHANGE` is the one desktop posture beyond blocked. Clipboard and injection stay closed (`archeus/node/mxc.py:25-26`). The policy block fixes `injection: False` and `clipboard: 'none'` (`mxc.py:170`, `:261-263`). The MXC names are superseded by ADR-0054 for the boundary, but this policy shape is still in code.
    - UI policy: the proposal blocks the UI subsystem by default and says enabling UI does not grant desktop input or capture (`ADR-0053.md:105`, as read; the XR-6 design note cites `:103`, which is an older line number).
    - No desktop code exists. No `SendInput`, `PrintWindow`, UI Automation or screenshot code in `archeus/` (XR-6 design note section 2, grep result on base `a4e07fba`; UNVERIFIED on base `b8d5d860`, not re-grepped in this run).
14. **Owner questions already in the index.** XR-6 itself (item 8, `:22`, `:39`, recommendation option b); PV20-ID (item 6, `:20`, `:156`); AUD-D1 (`:56`); C8 (`:471`). This draft cites them and adds only the questions they do not cover (section "Owner questions").

## What the desktop capability would permit

| Surface | Named in | V1 code | Notes |
|---|---|---|---|
| Window list and title reads | not named by name; part of `ax` and the foreground | none | low risk; read-only |
| UI Automation tree reads (`ax`) | F-8 (`external-research.md:217`) | none | reads text from other windows, including unrelated apps |
| Screen capture (`see`, PrintWindow) | `ADR-0051.md:62`, F-8 | none | screenshots hold secrets; retention is a sub-choice (XR-6) |
| Input injection (`key`, `type`, `click`, SendInput) | `ADR-0051.md:63`, F-8 | none | takes the foreground (`external-research.md:216`, research claim, UNVERIFIED on Windows) |
| PowerShell or other scripts (`script`) | F-8, V2 row 16 | `exec` family (`canonical.py:131`) | runs code; belongs under `exec` and its rules unless a desktop word needs it |
| Foreground takeover and focus | `ARCHEUS_V2_ASSISTANT_LAYER.md:81` (row 16) | none | UNKNOWN in V1; UNVERIFIED on Windows |
| Clipboard | `mxc.py:25-26`, `:170` | none | closed by policy; this draft keeps it closed |
| UI subsystem (window station) | `ADR-0053.md:105` | none | proposal to block; ADR-0054 open point 7 keeps the block |

## Decision options

### Option 1. No desktop control in V2

No desktop word, no desktop class, no screen capture, no input injection. PV-6 is closed as "not in V2". V2-A5 does not start. Desktop-like needs (for example opening one named app) go to `exec` under existing rules, or wait.

- **Threat surface:** none new. The V1 surfaces (`exec`, `web`, the Claude Code `Bash` tool) stay as they are. ADR-0051 section 3 gap stays open for V1 (`ADR-0051.md:80-89`).
- **Mapping to ADR-0054:** none. No new execution identity or pipe rule.
- **Mapping to approval:** none.
- **Cost:** S now (one owner decision; a status change on PV-6).
- **Strains:** the V2 vision row 16 stays a known risk with no capability. XR-6 is answered by "no" rather than by a design.

### Option 2. Narrow allow-listed OS actions behind a named action class and step-up approval (recommended)

A fixed list of desktop integrations. Each integration is a typed call with a fixed input schema, not a free-form command. Each integration has its own capability word (XR-6 option b). All of them share one action class, `desktop`, that defaults to ASK and is in `STEP_UP_CLASSES`. The first slice is read-only: window list, and one or two UI Automation reads on a named window. Screen capture is allowed only with a retention rule (see below). Input injection and PowerShell are not in the first slice.

How it maps:

- **Where the call runs.** Not inside a Claude Code execution. An execution in a native AppContainer must not drive the desktop; Core refuses every privileged effect from an execution origin, whatever the transport (`ADR-0054.md:80-81` as cited in ADR-0054 "What stays the same"; ADR-0053 section 2). So the desktop call is made by a Core-side helper in the user session, reached only after an approval. The execution asks over the named pipe (ADR-0054 decision item 3). The pipe carries a request, never an effect. This is a design requirement. Whether Core can drive UI Automation from its own process is UNVERIFIED (Windows behaviour, not in the repo).
- **Isolation (ADR-0054).** The helper is not an AppContainer execution. Its isolation is the user session plus Core's effect check. Open point 1 of ADR-0054 (per-client origin over a named pipe) must be done before any helper accepts a request from an execution (`ADR-0054.md:86`). Open point 2 (pipe DACL for the AppContainer SID) is needed for the request path (`ADR-0054.md:87`).
- **Approval path.** The desktop class is ASK. The engine sets `step_up` for it once it is added to `STEP_UP_CLASSES` (`rules.py:23`, `engine.py:129`). The approval carries `step_up` (`authorization.py:399-408`). A decision needs a PIN proof through `_with_step_up` (`routes.py:1005-1011`). Five wrong proofs revoke the client (`auth.py:278`). An approval is bound to `action_hash` and is stale when the policy changes (`authorization.py:376-386`).
  Corrected 2026-12-10 (Codex r73-3): five wrong proofs lock proof out for 15 minutes, doubling on each repeat lockout, with an audit row; the device stays paired (owner answer owner-answers-r52.md:429; auth.py:286-287, :326; routes.py:1051-1054, :1061-1066).
- **Allow-list.** Refusal for any integration not in the list. The refusal sits at the same point as an unknown capability word (`entities.py:1096-1097`) and at the unmapped-tool path (`canonical.py:424`, which must not map a desktop tool to `exec`). ADR-0052 mapping rows are needed for each tool (`ADR-0052.md:97-98`, as cited in the PV-7 draft; not re-read here).
- **Screen data.** Screenshots and UI Automation trees are execution artifacts under the data class (ADR-0035, cited in XR-6 design note section 2, not opened here). Recommended retention: in memory for one step, deleted at task end, nothing kept by default.
- **Threat entries.** Required before the phase (ADR-0050 section 11). Entries for: on-screen text as input (a window can show text meant to steer the model; ADR-0050 section 6 stops model text becoming a call, but not screen text becoming model input); takeover of the foreground by a read (low, since UIA reads do not move focus; UNVERIFIED); data leaving through a screenshot kept on disk.
- **Strains.** Each integration is a new word, a new ADR-0052 row and a new threat entry. Still needs PV-20 admitted (V2 doc `:227`) and the PV-20 ruling (PV20-ID).

### Option 3. Full UI automation

One broad `desktop` word covering `see`, `key`, `type`, `click`, `ax` and `script` (the whole Windows Harness surface, `external-research.md:215-217`). Foreground takeover allowed, with a visible and interruptible takeover (`ARCHEUS_V2_ASSISTANT_LAYER.md:232`). PowerShell allowed under policy.

- **Threat surface:** the widest. Input can go to any window, including a password prompt or a banking page. Screen capture can read any window. PowerShell runs arbitrary code, which `exec` already governs and this option would bypass if it is a separate word. Screen text steers the model (as Option 2) with no narrowing. Input injection can reach other processes; whether AppContainer blocks it is UNVERIFIED on Windows.
- **Mapping to ADR-0054:** strained. The UI subsystem is blocked by default (`ADR-0053.md:105`) and ADR-0054 keeps the block as default (open point 7, `ADR-0054.md:92`). Full UI needs a UI posture decision that the code does not have (`mxc.py:25-26` names the one posture, and it is MXC-specific and superseded in part).
- **Mapping to approval:** one ASK covering capture, input and scripts is a single decision for three risk classes. The approval item would show one hash for many effects. Step-up alone does not split them.
- **Cost:** L to XL. Needs a UI posture decision, a takeover design, a foreground-collision design and a threat model per surface.
- **Strains:** ADR-0050 section 6 (narrow preferred over UI Automation control), ADR-0053 UI policy, and the "must never enter V1" list (`ARCHEUS_V2_ASSISTANT_LAYER.md:593-596`).

## Recommended option

**Option 2, narrow allow-listed integrations, one shared ASK class `desktop` in `STEP_UP_CLASSES`, read-only first, built on a Core-side helper and never inside an execution.** No build before: the PV20-ID ruling; ADR-0037 approved and implemented (`ADR-0037.md:3` says PROPOSED); ADR-0054 open points 1, 2 and 6 are probed; and the UI posture is decided (keep blocked).

Why: it meets the V2 doc's narrow-first rule (`ADR-0050.md:52`) and the XR-6 option (b) recommendation in the index (`2026-12-v2-owner-decisions-index.md:22`). It reuses the existing approval, step-up and action-hash path without a new one. It keeps input injection and PowerShell out of the first slice, where most of the risk is. Option 1 is the fallback if the PV-20 ruling goes against any production desktop execution, or if the owner does not want a helper process at all. Option 3 is not recommended.

Where this draft differs from the XR-6 design note: the note says "each integration has its own word, ASK, and an ADR-0052 row". This draft keeps that and adds one shared action class, so the approval path is one path. It also adds the execution-origin rule and the ADR-0054 gates, which the note does not cover.

## Action classes and approval rules a later build would need

- **Class:** `desktop` (name for the ADR to fix). Added to `ACTION_CLASSES` (`actions.py:15-18`), default ASK in every profile (`rules.py:37-39`), added to `STEP_UP_CLASSES` (`rules.py:23`).
- **Words:** one per integration, each with an `IMPLIED` row only if it implies the class (`rules.py:25`), and each in the `CAPABILITIES` tuple (`entities.py:1013`). No word named `vision` or `screen`.
- **Approval:** every ASK on the class needs a step-up PIN proof (`routes.py:1005-1011`). The approval binds to `action_hash` (the integration name, its typed input and the task). Changing the input makes a new hash.
- **Read-only integrations:** ASK, step-up, no retention.
- **Capture integrations:** ASK, step-up, retention rule per section above.
- **Input integrations (later slice):** ASK, step-up, takeover indicator and interrupt, separate ADR.
- **PowerShell:** stays under `exec` (`canonical.py:131`). Not a desktop integration.
- **Profiles:** `careful`, `standard` and `autonomous` (`rules.py:44-55`) do not raise `desktop` to ALLOW. None of them may. No profile sets `desktop` to ALLOW in the first slice.

## Acceptance tests a later build would need (names only)

Proposed names. No test code is written here.

- `test_desktop_allowlist_refuses_unlisted_integration`
- `test_desktop_class_is_ask_in_every_profile`
- `test_desktop_ask_requires_step_up_pin_proof`
- `test_desktop_approval_stale_after_policy_change`
- `test_desktop_call_from_execution_origin_is_refused`
- `test_desktop_request_over_named_pipe_carries_no_effect`
- `test_desktop_unmapped_tool_never_maps_to_exec`
- `test_desktop_clipboard_stays_closed`
- `test_desktop_screen_artifact_deleted_at_task_end`
- `test_desktop_ui_subsystem_blocked_by_default`
- A5 acceptance (`ARCHEUS_V2_ASSISTANT_LAYER.md:236-240`): `test_fixed_windows_task_suite_under_approval`, `test_foreground_collision_handled`, `test_screenshots_handled_under_data_class`, and the telemetry-off proof per XR-9 (PV-14).
- Evidence: suite results plus a threat-model review (`:241`).

## Owner questions

Each has one recommendation. Questions already in the index (XR-6, PV20-ID, AUD-D1, C8) are cited, not repeated.

- **Q1. Within XR-6 option (b), one shared action class `desktop`, or one class per integration?** Recommendation: one shared class `desktop`, with one word per integration. Reason: one approval path; each integration still gets its own threat entry. (Extends index item 8, `2026-12-v2-owner-decisions-index.md:22`.)
- **Q2. Add the `desktop` class to `STEP_UP_CLASSES` (`rules.py:23`)?** Recommendation: yes. Reason: every desktop ASK then needs a PIN proof, as `deploy` and `destructive` do today.
- **Q3. Is input injection (SendInput) in V2 at all, and if so, in which slice?** Recommendation: not in the first slice; a later slice under its own ADR after a read-only slice has run under approval.
- **Q4. Is PowerShell a desktop integration, or does it stay under `exec`?** Recommendation: stays under `exec` (`canonical.py:131`). Reason: one place for code-running rules.
- **Q5. Screen capture retention.** Recommendation: in memory for one step, deleted at task end, nothing kept by default. A keep rule needs its own owner decision. (Extends the XR-6 retention sub-choice, `ARCHEUS_V2_ASSISTANT_LAYER.md:392`.)
- **Q6. UI subsystem and the UI posture under ADR-0054.** Recommendation: keep the UI subsystem blocked by default (`ADR-0053.md:105`; ADR-0054 open point 7, `:92`). Reason: no evidence yet that a desktop integration needs it.
- **Q7. Core-side helper versus an execution.** Recommendation: the desktop call is made only by a Core-side helper after approval, never by a Claude Code execution. Reason: ADR-0054 keeps Core's effect check for execution origins (`ADR-0054.md:80-81`).
- **Q8. Which F-51 is meant on PV-6 and row 540?** Recommendation: the desktop meaning (narrow typed integrations, `external-research.md:504`). Reason: the same file uses F-51 for plaintext token files (`:571`, `:694`), so the V2 doc citation is ambiguous. The owner confirms and the citation is corrected in the V2 doc by a separate change.

## Out of scope

- The PV-20 identity ruling (PV20-ID) and the ADR-0054 native probes (open points 1, 2, 6). Owned elsewhere.
- ADR-0037 approval (index item 5).
- XR-9 telemetry rows for the chosen component (PV-14).
- Windows Harness install path and agent homes (ADR-0049; XR-6 design note section 4 item 9).
- Browser (PV-7, XR-2). Its draft is separate. Note: the browser draft's Option 1 for web-only uses the `web` class, which is ALLOW (`rules.py:39`).
- Speech and microphone (PV-2).
- Any V2 build, any code, any test, any change to the ADRs or the V2 doc.

## Sizing (estimates, not measured)

Hours are estimates of effort for a later build. They exclude the blocking decisions and probes above.

| Option | Low (h) | Likely (h) | High (h) | Basis |
|---|---|---|---|---|
| 1. No desktop control | 0.5 | 1 | 2 | doc status change only |
| 2. Narrow allow-list, read-only slice | 24 | 40 | 80 | class, words, step-up, Core helper, pipe request path, three read integrations, tests above |
| 2. Plus capture with retention | +16 | +24 | +40 | capture code, retention, data-class tests |
| 3. Full UI automation | 120 | 200 | 400 | UI posture, takeover, foreground collisions, input, PowerShell policy, threat model per surface |

Every estimate is UNVERIFIED. No Windows run was done.

## What is UNVERIFIED or not checked

- Whether AppContainer blocks SendInput or PrintWindow reach into other processes (Windows behaviour).
- Whether Core can drive UI Automation from its own process, with the user's session (Windows behaviour).
- The capture method and the foreground effect of SendInput (research claims, `external-research.md:215-217`, `:512`).
- Whether a UIA read moves focus (UNVERIFIED).
- The ADR-0053 UI policy line: cited as `:105` here, as `:103` in the XR-6 design note.
- Whether the ADR-0052 mapping rows (`ADR-0052.md:97-98`) and the ADR-0035 data-class rule were read in full. Only the lines cited by the PV-7 and XR-6 notes were used. Not re-opened in this run.
- Whether ADR-0054's "stays the same" line at `:80-81` is the Core effect rule as worded. Read as written.
- Whether `_with_step_up`'s PIN check is used for desktop approvals. Read from `routes.py:1005-1011`; the route for an approval decision (`routes.py:888-895`) was not traced end to end.
- Whether an unclassified `exec` action is ASK in every profile (XR-6 design note section 6 says the engine path was not traced).
- Index item 5 (ADR-0037 approval) and the plan §33 Q18 reference were not opened. The plan is not in this worktree.
- The desktop code grep was not re-run on base `b8d5d860`.

## Not decided here

- The class name, the word names and the ADR number.
- Whether the first slice is one window read or a list of three.
- The PV-20 identity ruling.
- Any change to ADR-0037, ADR-0050, ADR-0051, ADR-0053, ADR-0054 or the V2 doc. Each stays as written.
