# Q-MXC-1: decision brief, V2 sandbox mechanism (MXC or AppContainer)

Date: 2026-12-02. Status: OPEN, owner decides. This brief decides nothing and changes no doc or code.

Question (from `.collab/runs/owner-questions-r55.md`, end of file, and the PV-13 study header): keep the 2026-12-02 ruling (native per-execution AppContainer, named-pipe broker, no admin step, no loopback exemption), or adopt MXC's host-user-token process security environment (ADR-0053, amended 2026-10-29) for V2 sandboxing?

Code reference: `archeus/node/` at `pv20-int35` = **c1c08722** (checked 2026-12-02; the study and index cite `21d791fc`, an older head, so their line numbers are stale and were re-checked here). Tags: **V** = verified by reading the cited line at c1c08722; **I** = INFERRED from the cited facts, not run on a machine.

## 1. What MXC gives and does not give, against AppContainer

| Need | MXC (`mxc.py`, `broker_listener.py`) | AppContainer plan (ruling) |
|---|---|---|
| Per-execution confinement | Yes, per execution: `lifecycle.destroyOnExit: True` (`mxc.py:161`). Base-container tier and `processcontainer` containment (`mxc.py:160`, `:200`). **V** | Yes, planned: one AppContainer profile per execution, Job object held by Core (`isolation.py:2254`, kill-on-close). **V** for the flag; the profile path is the superseded design. |
| Token identity | Host user's own SID, no AppContainer SID. The identity check rejects an AppContainer identity: `is_appcontainer or ac_sid or capability_sids` (`mxc.py:313`). F1a: "the token is not an AppContainer principal" (ADR-0053 status). **V** | AppContainer SID per execution, no capability SIDs (`isolation.py:39` `CAPABILITIES = ()`). **V** |
| No admin step | Not stated in the MXC code or ADR-0053 (grep for admin/UAC found nothing). **I**: the MXC SDK runs from the host user, so no admin step is expected; untested on this machine. | Ruling says no admin step. Hand-built path is pure ctypes, no admin (`isolation.py` head docstring lines 1-40, cited by the study). |
| Loopback | Not exempt, but used by design: egress default deny, ingress `hostLoopback: allow` only when a proxy is given (`mxc.py:170`, `:184-185`); proxy must be a loopback HTTP URL (`mxc.py:173-182`). Broker is a loopback listener, `HOST = '127.0.0.1'` (`broker_listener.py:33`), "the one deliberate loopback listener" (`broker.py:18-19`). **V** | Ruling forbids a loopback exemption. Named-pipe broker (`broker.py:1-6`: CLI, bridge, named pipe, broker). **V** for the design text. |
| Voice, tray, desktop shell processes | UI subsystem off by default; with it off, node, git and PowerShell fail 0xC0000142 (`mxc.py:25-27`, F4). Only `code_change` UI posture is allowed for a code execution (`mxc.py:28`, `:170`). **V** Voice and tray are not executions, so the MXC policy is the wrong shape for them; they would run as separate processes (PV-4, PV-5 rows; not designed here). | Same question not settled. The PV-13 study does not cover a UI-on AppContainer. **I** |
| Broker reachability from the Claude CLI (P6) | The CLI reads a base URL (`docs/providers.md:153`, `ANTHROPIC_BASE_URL`), so MXC's loopback proxy URL is a natural fit. **V** for the doc line, **I** for the fit. | The CLI takes a URL, not a pipe (index row 774; study §4 item 6, which says the probe was not run). A pipe needs a bridge inside the execution; whether that bridge can reach the broker without a loopback exemption is open. **I** |
| Runnable today | No. `NATIVE_RUN_ENABLED = False` (`mxc.py:24`), `BROKER_DISPATCH_ENABLED = False` (`broker.py:69`), `NativeTransport` refuses everything and has no TCP fallback (`broker.py:278-280`), `PRODUCTION_DISPATCH_ENABLED = False` (`isolation.py:55`), pins UNSET in `mxc_pins.json`. **V** | No. Same switches off, no native implementation. **V** |

Net: MXC gives per-execution confinement and a working CLI URL path on paper, but not AppContainer identity, not the no-loopback rule, and not a UI-on posture for desktop work. AppContainer gives the ruled boundary, but the CLI reach (P6) is unproven and the code does not build it.

## 2. The three options

| | A. AppContainer for V2, MXC for V1 execution | B. MXC everywhere (V1 and V2) | C. Defer until native MXC execution is enabled |
|---|---|---|---|
| What it means | Two boundaries. V1 keeps MXC; V2 A4/A5 executions use the named-pipe AppContainer broker. | Amend the 2026-12-02 ruling (`.collab/runs/owner-answers-r52.md:413`) and ADR-0053 R3 (`ADR-0053.md:120-126`). One boundary. | Keep the ruling as the target, keep PV-20 on hold, no new decision until native MXC runs. |
| Cost | Highest: two paths, plus redesign of the broker to a pipe, plus a bridge for the CLI. The 2,600-line hand-built path stays alive for V2 (study §1.1). | Medium: amend ADR-0053 and the ruling, write a loopback-reach threat model, move the broker to the MXC proxy. | Lowest now. Cost moves to later: the decision is still owed before PV-20 P2 (study header). |
| Risk | Two boundaries to test; P6 may fail and force R3-A, a separate owner security decision (ADR-0053 R3). | Loopback is what the ruling forbids; UI-off posture breaks shells; native MXC unproven on this PC beyond smoke checks (ADR-0053 evidence line). | Schedule slip on A4/A5. No security risk: fail closed (ADR-0053 R3: "isolated executions do not run"). |
| Blocks in the V2 phase graph | Gates A4 and A5 through PV-20 (index rows 545, 691-692). PV-7 and PV-6 wait on PV-14 and PV-20. | Same gates (rows 545, 691-692), but the PV-20 design target changes first. | Same gates, held. Rows 529 (PV-4, V2-A2) and 530 (PV-5, V2-A3a) do not depend on PV-20 (dependency columns: PV-18, XR-8, XR-9 and PV-16), so they stay open under every option. |

## 3. Recommendation

Recommend **C now, with P6 run first**, because it blocks only V2-A4 and V2-A5 (which are not authorised to start anyway: index section 10 and the owner's 2026-12-02 standing rule) and keeps the voice and tray work (A2, A3a) unblocked. Decide A or B only after P6.

The one probe that would change it: **P6** (index row 774; study §4 item 6). Run one request from the Claude CLI, no credential, no loopback listener inside the container, through (a) a named-pipe bridge and (b) the MXC loopback proxy URL, to a stub provider.
- If (a) passes with no loopback exemption: option A stands, the ruling holds, no ADR change.
- If only (b) passes: the CLI needs the loopback URL, so the ruling and MXC cannot both stand. Owner chooses B, or R3-A (separate security decision).
- If neither passes: fail closed; A4 and A5 wait.

## 4. Doc edits under each answer (listed, not made)

Common to all answers: the study header (`docs/research/2026-12-pv13-windows-sandbox-study.md` line 5, and the stale-claim list lines 13-19) and the index row 538 (PV-13) need a dated note once the owner decides. Index rows 529, 530 need no change under any option.

**Answer A (AppContainer for V2, MXC for V1):**
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row 773: replace "AppContainer plan: holds" with the split; row 774: P6 becomes the gate for the pipe path.
- Row 545 (PV-20): name the named-pipe broker as the V2 boundary and MXC as V1 execution.
- Rows 691-692 (dependency graph, section 10): add a note that PV-20 has two backends.
- `docs/architecture/decisions/ADR-0053.md`: new amendment section (status line 3 and R3 at lines 120-126).
- `docs/architecture/pv20-execution-isolation-design.md`: the backend split.
- `.collab/runs/owner-answers-r52.md:413` stays as written (ruling holds).

**Answer B (MXC everywhere):**
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows 773, 774: close Q-MXC-1 as MXC; the broker row becomes a loopback listener with a proxy policy.
- Row 545 (PV-20): loopback proxy as the reach; no AppContainer identity.
- `docs/architecture/decisions/ADR-0053.md`: R3 (lines 120-126) and status line 3, new amendment dated when decided.
- `docs/research/2026-12-pv13-windows-sandbox-study.md`: §1.1, §2, §3 item 1, §4 items 3 and 6 marked superseded.
- `.collab/runs/owner-answers-r52.md:413`: marked superseded by the owner's dated answer.
- `docs/providers.md:153`: no change needed unless the loopback proxy URL is documented as the Claude route.

**Answer C (defer):**
- `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` rows 773, 774: stay OPEN, add "deferred to native MXC execution" and the date.
- Row 545 (PV-20) and row 538 (PV-13): add "blocked by Q-MXC-1".
- Rows 691-692: no change; PV-20 stays the gate for A4 and A5.
- `.collab/runs/owner-questions-r55.md` Q-MXC-1: left open with this brief linked.

## 5. Citation check

Verified (V) at c1c08722: mxc.py:24-28, 160-185, 200, 313; broker_listener.py:33; broker.py:1-6, 18-19, 69, 278-280; isolation.py:39, 43, 55, 2254; isolation.py head docstring; ADR-0053 status line 3 and F1a; owner-answers-r52.md:413; index rows 529, 530, 538, 545, 773, 774, 691-692; providers.md:153.

Inferred (I): no admin step under MXC; loopback bridge inside an AppContainer; UI-on AppContainer posture; CLI fit with a proxy URL.

Corrections to older citations: `docs/providers.md:148` in index row 774 is at line 153; the index and study cite pv20-int35 `21d791fc`, current head is `c1c08722`.

Not read: test suites, `mxc_native.py`, `win32_mxc.py`, `mxc_ledger.py`, native fixtures, `.collab/PV20-mxc-feasibility.md` (absent at the worktree path checked).
