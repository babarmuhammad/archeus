# XR-6 desktop capability word: design note

Status: design note, docs only. Dated 2026-12-03. Base a4e07fba (integration branch pv20-int36).
No code, no tests and no existing document changed. Every repo fact is cited as repo-relative
path:line and was checked in this worktree on the date above. Behaviour of Windows desktop
products is not in the repo. It is marked UNVERIFIED (a research claim) or UNKNOWN.

## 1. What XR-6 asks

The register entry, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:386-395`:

> **XR-6 — desktop-control capability word and action class** — OPEN (plan §33 Q18)
> - **(a)** a word + an action class + screen-capture handling;
> - **(b)** narrow typed integrations only;
> - **(c)** defer.
> - **Sub-choice:** retention of screenshots and UI Automation trees.
> - **Owner:** user · **Phase:** the desktop capability ADR before A5.
> - **Depends on:** ADR-0037, XR-9, PV-20. **Blocks:** A5.

The owner index repeats it at `docs/research/2026-12-v2-owner-decisions-index.md:20` and as V2-XR6
at `:36`, which recommends option (b) and says "a broad word waits".

What A5 needs, from `ARCHEUS_V2_ASSISTANT_LAYER.md:220-240`: a desktop capability ADR (the word,
the action class and the retention sub-choice) at `:225-226`; PV-20 admitted to production
dispatch at `:227`; ADR-0037 implemented at `:224`. The security boundary (`:230-235`) lists
threat entries for screen capture and input injection, visible and interruptible takeover,
UI Automation reads before SendInput writes, PowerShell only under policy, and narrow typed
integrations preferred. Acceptance (`:236-240`) lists a fixed Windows task suite, foreground
collision handling, screenshots under the data class, and a telemetry-off proof.

Related text that bounds the question:
- `docs/architecture/decisions/ADR-0037.md:63-66`: XR-6 as a research input, "whether the
  vocabulary gains a desktop-control word". ADR-0037 is PROPOSED (`:3`).
- `docs/architecture/decisions/ADR-0050.md:46-52` (§6): desktop control exists only as a harness
  capability declared through the descriptor, policy-checked and approved. Narrow typed
  integrations are preferred over UI Automation control.
- `docs/architecture/decisions/ADR-0050.md:67-73` (§11): screen capture and input injection are
  named security consequences. Each needs a threat-model entry before its phase starts.
- `docs/architecture/decisions/ADR-0050.md:85` (§13): the word is a non-goal of ADR-0050.

## 2. What the word must govern

The word has to say which actions it permits. Each row states what V1 does today.

| Action a desktop capability would permit | What the repo shows | Status |
|---|---|---|
| Screen capture (screenshots of a window or the screen) | Named as a future surface only (`ADR-0051.md:62`). No capture code in `archeus/` (grep for screenshot and screen capture found none). Research claim: `see` uses PrintWindow (`docs/research/2026-10-external-research.md:215-216`, tag [S]). | KNOWN: no code. UNVERIFIED: the capture method. |
| Input injection (key, type, click) | Named as a future surface (`ADR-0051.md:63`). No SendInput code in `archeus/`. Research claim: SendInput takes the foreground (`external-research.md:216`, `:512`). | KNOWN: no code. UNVERIFIED: the foreground effect. |
| UI Automation tree reads | No UI Automation code in `archeus/`. Research claim: `ax` reads the tree (`external-research.md:217`). | KNOWN: no code. UNVERIFIED: what the tree exposes. |
| PowerShell or other scripts | The PowerShell tool is in the executor list and maps to `exec` family (`archeus/core/execution/canonical.py:131`, `:287`). An unmapped tool falls through to an `exec` action (`canonical.py:424`, `_unclassified` at `:585-586`). | KNOWN. |
| Foreground takeover and window focus | Named as a risk in the register (`ARCHEUS_V2_ASSISTANT_LAYER.md:81`). No code. | UNKNOWN in V1. |
| Clipboard | Closed by the MXC posture: "Only the clipboard and injection stay closed" (`archeus/node/mxc.py:25-26`). The UI policy says enabling UI does not grant clipboard (`ADR-0053.md:103`). | KNOWN: closed. |
| UI subsystem (window station) | Default blocks it. Proposal pending owner decision (`ADR-0053.md:103`). The desktop posture `UI_CODE_CHANGE` (`mxc.py:28`) is accepted by `compile_policy` (`mxc.py:148`) but no launch selects it. | KNOWN: blocked by default, not decided. |
| Screenshot and UI Automation tree retention | Screenshots and trees are "execution artifacts under the data class" (`docs/research/2026-10-external-research.md:515-516`, research). The register's acceptance says "screenshots handled under the data class" (`ARCHEUS_V2_ASSISTANT_LAYER.md:239`). The data class rule is ADR-0035. | KNOWN as a rule. Retention period UNKNOWN. |
| Installing the harness (writes into agent homes) | Research claim X3 `install-skill` writes into `~/.claude` (`external-research.md:142`). ADR-0049 governs the sources. | UNVERIFIED. Governed by ADR-0049, not by the desktop word. |

Naming collision: `CAPABILITIES` already has `vision` (`archeus/core/domain/entities.py:1007`). It
names a model input the task needs, not desktop control. A desktop word must not reuse `vision`
or `screen`.

How a word takes effect today:
- A capability is a word in `CAPABILITIES` (`entities.py:1007`). A task naming an unknown word is
  refused (`entities.py:1096-1097`).
- A word maps to an action class only through `IMPLIED` (`archeus/core/policy/rules.py:25`). A word
  with no `IMPLIED` row gives no class (`rules.py:104-113`, the `IMPLIED.get(cap)` at `:110`).
  So `vision` adds nothing to a task's classes.
- Every action class defaults to ASK (`rules.py:37-39`, `_profile`), with `read` and `web` as
  ALLOW. A new class would therefore be ASK in every profile.
- `ACTION_CLASSES` is closed (`archeus/core/domain/actions.py:15-18`). `CORE_CLASSES` adds
  `mission.start` (`:22`).
- The API scopes are `observe`, `control`, `approve` and `admin` (`archeus/api/auth.py:25`). They
  are coarse, per route (`archeus/api/routes.py:1354-1362`). Approving an ASK uses `approve`
  (`routes.py:888-889`). A desktop word is an execution policy item, not an API scope.
- `archeus/node/isolation.py:40` has `CAPABILITIES = ()`: no node-side capability grant exists.

## 3. Options

Three options, named with the V2 letters. Each is checked against the V1 mechanisms: capability
words, action classes and their default, approvals, API scopes and PV-20 identity. No option adds
an API scope.

**Option 1, (b) narrow typed integrations.** Each desktop integration gets its own narrow word
(for example one for a single window read), declared through the descriptor, with an `IMPLIED` row
if it implies a class, and ADR-0052 mapping rows for its tools (`ADR-0052.md:97-98`). Unmapped
tools stay out (`ADR-0052.md`, rule 3). Default ASK (`rules.py:37-39`). Approvals use the
existing `approve` scope.
- Cost: S now (a decision, no code). M per integration.
- Respects: ADR-0050 §6 (narrow preferred, descriptor-declared, approved); ADR-0037 (vocabulary
  through the descriptor, no harness branch); ADR-0052 §3 (fail-safe exclusion).
- Strains: many small words, and each needs its own threat entry (ADR-0050 §11). Production use
  still needs PV-20 admitted, since every production-dispatched execution runs under the PV-20
  identity (`ADR-0053.md:221-222`).

**Option 2, (a) one broad word and action class.** A `desktop` word in `CAPABILITIES`, a new action
class in `ACTION_CLASSES` (`actions.py:15-18`), an `IMPLIED` row (`rules.py:25`), ADR-0052 mapping
rows, a retention sub-choice for screenshots and trees, and threat entries (ADR-0051 §3). Default
ASK. The class name is for the ADR to choose.
- Cost: M to L. Three code files, one ADR, and PV-20 admitted first.
- Respects: ADR-0037's vocabulary and the action-class pattern the V2 doc names (`ARCHEUS_V2_ASSISTANT_LAYER.md:229`).
- Strains: ADR-0050 §6, which prefers narrow integrations over UI Automation control. Strains
  ADR-0053's UI policy, which blocks the UI subsystem by default and says enabling UI does not
  imply desktop input or screen capture (`ADR-0053.md:103`). One ASK would cover screen capture,
  input and scripts, which the approval item (`archeus/core/application/authorization.py:162-172`)
  shows as one decision.

**Option 3, (c) defer.** No word. A5 waits. The owner question stays open.
- Cost: S now, no code.
- Respects: every ADR as written.
- Strains: ADR-0050 §12 needs the phase decisions before a phase starts. Deferral costs little
  now, because PV-20 is not admitted (`ADR-0051.md:75`; `ARCHEUS_V2_ASSISTANT_LAYER.md:499`), so
  A5 cannot start in any case.

## 4. What A5 needs decided before any build

1. **The PV-20 identity conflict.** `ADR-0051.md:75-76` says PV-20 is "considered for V2-A4" and
   required before A5. ADR-0053 A4 (`ADR-0053.md:221-222`) says every production-dispatched
   execution runs under the PV-20 identity. Desktop executions are such executions. The owner
   index reads the first text as settled (`2026-12-v2-owner-decisions-index.md:53`). The texts
   need one ruling. The browser note states the same conflict (`docs/research/2026-12-xr2-browser-boundary-design-note.md:section 4, item 1`).
2. **The UI policy.** Whether a desktop integration may use the UI subsystem (`ADR-0053.md:103`).
   The repo says `node`, `git` and `powershell` fail with the UI subsystem off (`mxc.py:25-26`,
   citing F4). The F4 evidence is not in this worktree.
3. **The list of integrations.** The A5 acceptance names "a fixed Windows task suite"
   (`ARCHEUS_V2_ASSISTANT_LAYER.md:237`) without listing it. Each integration needs its word
   (option 1) or the one class (option 2).
4. **Action class per integration.** The default for an unmapped tool is `exec` (`canonical.py:424`).
   The decision is whether a desktop call takes `exec`, a new class, or an existing one. It is not
   decided.
5. **Screenshot and UI Automation tree retention.** The register sub-choice (`ARCHEUS_V2_ASSISTANT_LAYER.md:392`).
   Retention length and location are not in the repo.
6. **Threat entries.** Screen capture and input injection are named in ADR-0051 §3 (`ADR-0051.md:62-63`).
   The entries themselves are not in the repo. ADR-0050 §11 requires them before the phase.
7. **Takeover behaviour.** Visible and interruptible input takeover (`ARCHEUS_V2_ASSISTANT_LAYER.md:232`)
   and the foreground collision rule (`:238`). Both are UNKNOWN for the chosen component.
8. **Telemetry.** The XR-9 rows for the chosen component (Windows Harness is named with telemetry on
   by default, `ARCHEUS_V2_ASSISTANT_LAYER.md:83`, research tag [S]).
9. **Install path.** Whether the chosen component writes into agent homes (ADR-0049).

## 5. Recommendation

**Option 1, (b): narrow typed integrations, each with its own narrow word.** No broad desktop word
and no shared desktop action class now. Each integration needs its own word, a recorded ADR-0052
mapping row, default ASK, and a threat entry. Retention of screenshots and trees is decided by the
first integration that captures them. No desktop code is built before PV-20 is admitted and the UI
policy (`ADR-0053.md:103`) is ruled on. This agrees with the owner index's option (b). It adds the
retention rule and the no-build condition, which the index does not state.

Owner question: "Accept XR-6 option (b): narrow typed desktop integrations, each with its own word,
ASK by default and an ADR-0052 mapping row, no broad desktop word, and no build before PV-20 is
admitted and the UI policy is decided?" Recommended answer: yes.

## 6. What could not be verified

- No Windows run, no install, no network call. Behaviour of PrintWindow, SendInput, UI Automation,
  the foreground and the Windows Harness is UNVERIFIED. The research claims are tagged [S] at
  `docs/research/2026-10-external-research.md:142`, `:215-217`, `:502-516`.
- Whether Claude Code's own tools reach the screen or input devices is UNKNOWN (not in the repo).
- The F4 evidence cited at `archeus/node/mxc.py:25-26` (UI off breaks PowerShell) is not in this
  worktree. The XR-9 note records the same gap for ADR-0053 evidence.
- The default-ASK path for an unclassified `exec` action in a standard profile was not traced end
  to end through `archeus/core/policy/engine.py` (the unclassified branch is at `engine.py:139`).
  Whether it is ASK is UNVERIFIED.
- Whether a `vision` word has any effect beyond routing was not checked.
- Plan §33 Q18 is cited both for XR-6 (`ARCHEUS_V2_ASSISTANT_LAYER.md:386`) and XR-2. The plan is not
  in this worktree, so it is not known whether the two refer to the same question.
- The owner-answers file the index cites (`2026-12-v2-owner-decisions-index.md:7`) is not in this
  worktree.
- Brief correction: the action classes are in `archeus/core/domain/actions.py:15-18`. The brief named
  `archeus/core/execution/rules.py`, which does not exist in this worktree.
