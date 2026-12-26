# PV-13: Windows OS-sandbox mechanisms for a Node CLI and its child shells (state at 2026-12-02)

## PV-13 vs MXC reconciliation (added 2026-12-02, code read at pv20-int35 = 21d791fc)

Read: `archeus/node/isolation.py` (docstring lines 1-9; lines 39, 43, 55, 212), `mxc.py` (docstring 1-8; 24, 160, 177-184, 200, 312, 397), `mxc_heartbeat.py` (1-23), `mxc_watchdog_host.py` (1-40), `broker.py` (1-24, 69), `broker_listener.py` (1-35), `attest.py:72`, `staging.py:269-271`, `local.py:179`, `mxc_pins.json`; ADR-0053 status and evidence lines; `p20-design-gate.md:1927`; `pv20-execution-isolation-design.md:105-106`. Not read: the test suites, `mxc_native.py`, `win32_mxc.py`, `mxc_ledger.py`, the native fixtures and `.collab/PV20-mxc-feasibility.md`. Claims that rest on those are **INFERRED**.

**What MXC is in this code base.** Microsoft MXC SDK (`@microsoft/mxc-sdk`, pinned version 1.0.1; launcher `bin/x64/wxc-exec.exe`; the binary and schema pins are still UNSET in `mxc_pins.json`; `staging.py:269-271`). The owner selected it on 2026-10-29 as the backend for ADR-0053's AppContainer + Core-held Job mechanism (ADR-0053 status line; `p20-design-gate.md:1927`). The seam is `mxc.py`: containment `processcontainer`, tier `base-container` (`mxc.py:160, 200, 312`; `local.py:179`), and a network proxy that must be an explicit loopback HTTP endpoint (`mxc.py:182`, written to `runtimeConfig.networkProxy` at `mxc.py:184`). Core's broker reaches an execution through one attested loopback listener per grant (`broker_listener.py:33`, `HOST = '127.0.0.1'`; `broker.py:18-21` [STALE at 6556d298: no HOST in archeus/node/broker.py; broker.py:18-21 is now the module docstring on the MXC transport (one loopback listener per grant, each connection attested at accept), so the claim holds; HOST = '127.0.0.1' is at archeus/node/broker_listener.py:33.]). Heartbeat and watchdog host are closed (`mxc_heartbeat.py:23`, `mxc_watchdog_host.py:34`). Native execution stays off (`mxc.py:24`, `broker.py:69`, `isolation.py:55`).

**Does the PV-13 recommendation still describe what V1 builds? No.** The §3 item 1 design (AppContainer per execution, no capabilities, named-pipe broker, no loopback) is not what the code builds. The code's boundary is the MXC process security environment: the token user is the host user's own SID and there is no S-1-15-2 package SID (ADR-0053 F1a; PV-20 design amendment 2026-10-30). The code's broker is loopback, not a named pipe. The hand-built AppContainer path still exists in `isolation.py` (about 2,600 lines; the head docstring says MXC replaces it), so the study's statement that the repo already does this in S1 is stale.

**Conflict.** The 2026-12-02 owner ruling (`owner-answers-r52.md`: native AppContainer, named pipe, no loopback exemption) and ADR-0053 (MXC, 2026-10-29) cannot both stand: the code's loopback broker and MXC proxy are the reach the ruling forbids. The ruling may have been made without the MXC evidence; §6 Q4 below records that the MXC tools path was missing when this study was written.

**Stale claims in this study (re-check; body text not rewritten):**
- Header ruling (line 5): states AppContainer + named pipe as the V1 boundary. Conflicts with ADR-0053 and the code.
- §0, `isolation.py` bullet: "pure ctypes, per-execution AppContainer profile" as the S1 path. The head docstring now says MXC replaces it (already marked STALE).
- §1.1 loopback bullets: "loopback is not used" is false for the code, which uses a loopback listener and a loopback MXC proxy.
- §1.1 and §2 table: AppContainer as the V1 mechanism; it is the superseded design, not the target.
- §3 item 1 ("what the repo already does in S1") and §4 items 3 and 6: the named-pipe questions matter only under the ruling. Under MXC the open items are the process security environment's separation and the loopback proxy's reach.
- §6 Q4 (does MXC exist on any machine): ADR-0053 records smoke checks on Windows 11 Home build 26300.9711 on 2026-10-29. Not re-read here (**INFERRED** from the ADR).
- §1.1 `CreateAppContainerProfile`: a grep of `archeus/` at pv20-int35 finds no call by that name or `LoopbackExempt`, so the hand-built path may use other API names (**INFERRED**; the study's API claims are about the MS docs, not the repo).

**Owner decision (not made here):** either keep the AppContainer + named-pipe plan (the 2026-12-02 ruling), which means redesigning the loopback broker and the MXC proxy path; or adopt MXC's host-user-token process security environment model for V2 sandboxing, which is what ADR-0053 and the code build, with the loopback listener kept and separation shown by observed behaviour rather than a token SID. Parked in `.collab/runs/owner-questions-r55.md` and in the decisions index.

Research only. No code, no native or isolation API call, no profile, ACL or firewall change, no download executed. Read-only web sources. Question: what confinement is achievable on Windows 11 Home for Claude Code (a Node process) and the shells and tools it starts, and which mechanisms are worth building for PV-20.

**Owner ruling (2026-12-02, `.collab/runs/owner-answers-r52.md`, last section):** PV-13/PV-20 Windows boundary is native AppContainer with a named-pipe broker. No admin step, no loopback exemption. Build and design follow this until the owner says otherwise. This study does not reopen that choice. Where it discusses loopback, firewall rules or admin steps below, those are recorded as rejected or out of baseline, and the open items are the named-pipe feasibility checks in §4 and the CLI endpoint probe in §4 item 6.

Tags used in every claim:
- **PINNED**: backed by a source URL (with the page date the source shows, or the access date 2026-12-02) or by a repo file:line.
- **INFERRED**: our reasoning from the pinned facts. Not tested on a machine.

Access date for all web sources: 2026-12-02. User-Agent for fetches: `archeus-research/0.1`. No personal data was sent.

## 0. Scope and inputs read

- Plan rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` PV-13 (line 519), PV-20 (line 526), F-22 (line 574) and XR-13 (line 46). **PINNED** (repo).
- ADR-0051 (`docs/architecture/decisions/ADR-0051.md`): execution isolation is application-level in V1; the OS-level gap is recorded; the "Superseding decision — timing" section (line 163) makes OS confinement a V1.x security remediation required before V2-A4 and V2-A5. **PINNED** (repo).
- PV-20 design (`docs/architecture/pv20-execution-isolation-design.md`): AppContainer plus Job object is the proposed baseline (§2, line 46); the identity inventory and every grant are marked DESIGN PROPOSAL — UNVERIFIED (§3.1); the §7.1 list of unverified items; §7.3: "The tree contains no PV-20 implementation" in the 2026-10-07 review. **PINNED** (repo).
- `archeus/node/isolation.py`: the S1 isolated-execution path. Pure ctypes, no admin, per-execution AppContainer profile, Core-held kill-on-close Job (docstring lines 1-40 [STALE: re-check, the head docstring is lines 1-9 and says MXC replaces the AppContainer mechanism]; kill-on-close flag at lines 2190 and 2254 [was 1944-1947 and 2073]). The identity is created with no capability SIDs (`CAPABILITIES = ()`, line 39), so it holds no network capability (`NETWORK_CAPABILITY_SIDS`, line 43). Production dispatch is off (`PRODUCTION_DISPATCH_ENABLED = False`, line 55). Verifier Job budgets: 64 processes, 4 GiB, 10 min CPU (lines 121-122 [not re-pinned]). Broad principals that must never get a write ACE (Everyone, Authenticated Users, Users, ALL APPLICATION PACKAGES, ALL RESTRICTED APPLICATION PACKAGES; `BROAD_PRINCIPALS` at line 212). **PINNED** (repo).
- `tools/pv20_mxc`: **does not exist** in this worktree or in the main checkout. The only MXC material is `.collab/MXC-D-NOTES.md` and `mxc-notes-a.md` (2026-10-30 notes that mention `archeus/node/mxc.py`, which was absent from the checkout when this study was written [STALE: re-check, `archeus/node/mxc.py` (440 lines) and `mxc_*` modules exist at pv20-int35 head]). Those notes describe an MXC launcher backend with a schema-1.0.0 policy, a `processcontainer` mode, and "deny network / UI default". Whether that backend exists outside the tree could not be checked. It is therefore not used as evidence below. **PINNED** (absence); the notes' content is PINNED to that file only.
- Existing research format: `docs/research/2026-12-v2-a0c-desktop-shell-survey.md` (tags, per-candidate tables, a gaps section, a probe list). This report follows it.

## 1. Mechanism-by-mechanism

### 1.1 AppContainer (per-execution profile)

What it confines:
- Files and registry: "the AppContainer environment prevents the application from modifying files that it should not. Read-write access can be granted to specific persistent files and registry keys." **PINNED** https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation (updated 2025-07-10).
- Network: "Granular access can be granted for Internet access, Intranet access, and acting as a server." Capabilities are the grant mechanism. **PINNED** same page.
- Credentials: the AppContainer "creates an identifier that uses the combined identities of the user and the application." **PINNED** same page. This matters for G1 (reach of user-owned credential stores), but the page does not say that user-owned files outside ACL grants are unreachable by the package SID. That follows from ordinary ACL checks. **INFERRED**.
- Child processes: a process launched with the AppContainer token keeps the container, and descendants inherit it unless the creation flags say otherwise. **INFERRED** from the token model in https://learn.microsoft.com/en-us/windows/win32/secauthz/access-tokens (updated 2025-07-10, pinned for the token contents). The repo design assumes the same (PV-20 §3.4, "DESIGN PROPOSAL — UNVERIFIED").

Loopback (important for Archeus):
- "By default, UWP applications aren't allowed to receive loopback traffic." Client loopback needs `CheckNetIsolation.exe LoopbackExempt -a -n=<AppContainer or Package Family>`; server loopback needs `-is`. **PINNED** https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/troubleshooting-uwp-firewall (updated 2026-10-08, ms.date 2025-04-07).
- The Microsoft Q&A and a community note say the exemption command may fail with access denied as a normal user. That report is old and unconfirmed. **UNVERIFIED** (search summary, not a primary page).
- Consequence: a loopback listener is unreachable from the identity unless exempted. Under the owner ruling the broker is a named pipe, so loopback is not used and the exemption is rejected (it is a network loosening and would be a design change). **INFERRED** from the pinned rule and the owner ruling.

Admin and availability:
- `CreateAppContainerProfile` creates the profile for the current user. Minimum client Windows 8; the documented error is only `E_ACCESSDENIED` ("The caller doesn't have permission to create the profile"). No admin requirement is stated. **PINNED** https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile (ms.date 2024-11-26). The repo's S1 docstring says the same (isolation.py:33-35 [STALE: re-check, these lines are now the platform check, not the S1 AppContainer docstring], "no admin").
- Home edition: the API is part of Windows 8 and later with no edition gate stated. **PINNED** (the same page lists no edition limit); edition availability on Home **INFERRED** from that absence. Test on a Home machine before relying on it.

Maturity: AppContainer is the mechanism Chromium-style sandboxes and UWP use. Maturity as a launch mechanism for a Node CLI is **UNKNOWN**: the repo says the empirical AppContainer evidence is outstanding (ADR-0051 Current status; PV-20 §7.1).

What breaks for Node, git and shells (all **INFERRED** unless marked):
- Node and the Claude CLI need read/execute on their install directories and on the runtime files they load. The design already lists these as grants (PV-20 §3.1 table). Any grant on a path under a user profile is a potential exposure, so these paths need to sit outside the user profile or be read-only.
- Git needs its own config and a home-like directory. Without a granted user profile, git falls back to defaults. That is fine for a worktree operation but needs a test.
- Windows console and conhost, PowerShell and cmd need access to system DLLs and the console host. Expected to work with read/execute grants; untested.
- Outbound model traffic: with no `internetClient` capability, Claude Code cannot reach the provider directly. The design puts provider access behind Core's broker (PV-20 §3.1 "Model-provider access" row). Under the owner ruling that broker is a named pipe, so no loopback exemption is needed. The functional question is whether the Claude CLI can be pointed at a pipe at all. The CLI's known endpoint setting takes a URL (`ANTHROPIC_BASE_URL`, see `docs/providers.md:148`), not a pipe or socket path. This is the main open probe (§4 item 6), not a settled fact.

### 1.2 Network denial through AppContainer capabilities and Windows Firewall

Two levers:
1. No capability SIDs (the S1 design, `CAPABILITIES = ()`, isolation.py:39). The container then has no internet or intranet capability. **INFERRED** from the capability model in the AppContainer page above.
2. Firewall rules keyed on the package SID. `New-NetFirewallRule -Package` takes "a security identifier (SID)". **PINNED** https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule (ms.date 2016-12-27, updated 2025-05-14). The page I fetched does not state an admin requirement for the cmdlet. Admin is **INFERRED** (rules are machine-wide); the OpenAI Codex docs list "blocked firewall rule changes" as an elevated-setup failure cause (see 1.6). **PINNED** for that Codex statement only.
- The Windows Filtering Platform already has an "InternetClient Default Rule" that permits packages with the capability (seen in the wfpdiag example in the firewall troubleshooting page). **PINNED** (same troubleshooting URL). Whether a package-SID block rule beats that default allow is **UNVERIFIED** and needs a test.

Assessment: capability removal is enough for denial of outbound internet and must be checked by a test, not assumed. A firewall rule adds a second layer but needs admin. The firewall rule is an optional defence in depth, not the baseline.

### 1.3 Job objects

What they confine:
- Process tree containment: a process in a job puts its children in the job by default. **PINNED** https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects (ms.date 2025-07-14).
- Kill on close: "closing the last job object handle terminates all associated processes". **PINNED** same page. The repo uses this as the lifetime authority (isolation.py:1-9 [STALE: re-check, docstring text changed], flag set at 2254).
- Limits: working set, process priority, end-of-job time limit. Active process count, job memory and job user-time are in the `JOBOBJECT_*` structures (the repo sets them for verifiers, isolation.py:2190-2254 [STALE: re-check, no `JOBOBJECT_*` structure names found; was :2075-2078]). **PINNED** for the existence of the limit classes; the repo code is the example.
- UI restrictions: `JOB_OBJECT_UILIMIT_DESKTOP` (no desktop create or switch), `DISPLAYSETTINGS`, `EXITWINDOWS`, `GLOBALATOMS`, `HANDLES` (USER handles from other jobs), `READCLIPBOARD`, `SYSTEMPARAMETERS`, `WRITECLIPBOARD`. **PINNED** https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_ui_restrictions (ms.date 2018-12-05, updated 2024-02-22).
- What Jobs do not do: the job pages list resource and process-tree controls and say nothing about filesystem or network. A job is not an access boundary. **PINNED** (absence in the pages above, which list their controls). The repo's S1 design uses the Job only for lifetime and limits (isolation.py:1-9 [STALE: re-check, docstring text changed]), which matches this.
- Nesting is supported from Windows 8. **PINNED** job-objects page.
- Breakaway: children escape a job if `JOB_OBJECT_LIMIT_BREAKAWAY_OK` or `SILENT_BREAKAWAY_OK` is set. Neither must be set. If a child calls `AssignProcessToJobObject` on itself, the call fails when no breakaway is allowed. **PINNED** job-objects page. Some tools may misbehave here. **INFERRED**.

Admin and availability: creating a job needs no admin and no edition gate is stated. **PINNED** absence of gates on the pages above; "no admin" **INFERRED**. Job objects run on Home. **INFERRED**.

Maturity: mature, documented since Windows XP (UI limits) and Windows 8 (nesting). **PINNED** (min versions on the UI restrictions page and job-objects page).

Verdict: required as the lifetime and resource layer. Not a confinement layer on its own.

### 1.4 Restricted tokens and low integrity

- `CreateRestrictedToken` can disable SIDs, delete privileges and add restricted SIDs. **PINNED** https://learn.microsoft.com/en-us/windows/win32/secauthz/access-tokens (ms.date 2025-07-08).
- A process that holds a restricted token is checked twice against resources: the normal SID check and the restricted SID list. **PINNED** for the existence of restricting SIDs (access-tokens page). The two-pass behaviour is described in the OpenAI post (1.6) for its prototype. **PINNED** (that source), applicable here **INFERRED**.
- Integrity levels (Low, Medium, High): the Low-integrity write rule is a well-known Windows model, but the Microsoft integrity-level page did not load in this run. **UNVERIFIED** in this report.

Admin and availability: no admin needed to create a restricted token from the user's own token. **INFERRED** (the function is available to the token owner). Home available. **INFERRED**.

What it confines, pinned via the Codex unelevated mode (1.6): filesystem limits come from ACLs and the unelevated restricted token, and "doesn't support denied read paths" and has "weaker network isolation than elevated". **PINNED** https://developers.openai.com/codex/windows (redirected to learn.chatgpt.com/docs/windows/windows-sandbox; the page text was read via the redirect, date not shown).

Verdict: no admin, cheap, but it does not stop reads of the user's credential files (G1) and gives weaker network isolation. Not sufficient alone. It is a reasonable fallback layer only if the owner accepts the G1 gap, which the PV-20 design does not.

### 1.5 Filesystem ACL grants on the worktree only

- AppContainer is only useful with a clean ACL set: the package SID and the per-execution SID get access only where granted. The repo already forbids broad grants (BROAD_PRINCIPALS, isolation.py:212) and refuses writes under those principals. **PINNED** (repo).
- The ACL step is a grant per path (read, read/execute, read/write). Grants are reversible and per execution. **INFERRED** from the profile model; the design says "grant application is outside S1" (isolation.py:514).
- Real risk: default ACLs on the user profile and system folders may already grant "ALL APPLICATION PACKAGES" read access. If so, AppContainer alone does not hide them. **UNVERIFIED** (no source read on defaults). This must be checked with a read-only ACL dump on a Home machine before PV-20 design sign-off.

Admin: setting ACLs on paths the user owns needs no admin. **INFERRED**. Writing to system paths needs admin. Avoid those.

Verdict: essential. It is the only way the filesystem outside the worktree is denied for a package SID, and it works without admin.

### 1.6 Prior art: Codex and Claude Code

- OpenAI Codex on Windows has two modes. Elevated (preferred when unset): dedicated lower-privilege sandbox users, filesystem permission boundaries, firewall rules, and local policy changes. Setup needs administrator approval and fails when UAC is declined, local user or group creation is blocked, firewall rule changes are blocked, or logon rights are blocked. Unelevated (fallback): restricted token of the current user, ACL filesystem limits, environment-level offline controls, "weaker network isolation than elevated" and no denied read paths. **PINNED** https://developers.openai.com/codex/windows (redirect to learn.chatgpt.com/docs/windows/windows-sandbox; date not shown). Also a secondary summary (search) saying the same. **PINNED** https://openai.com/index/building-codex-windows-sandbox/ (prototype write-up; details may be out of date, per the search summary).
- The Codex docs also mention "MXC" as a mode ("Both legacy modes, and MXC, snapshot deny-read glob matches"). **PINNED** (same page). This is the same name as the repo's MXC notes. It is probably a separate launcher, not something in this repo. **UNKNOWN** what it is; it may be the backend the local notes discuss.
- Claude Code's own sandbox: "The sandbox runs on macOS, Linux, and WSL2. On native Windows, Claude Code runs commands unsandboxed. To use the sandbox on a Windows machine, run Claude Code inside a WSL2 distribution." Linux and WSL2 use bubblewrap with a separate network namespace; macOS uses Seatbelt. Built-in Read/Edit/Write and WebFetch and hooks and MCP run outside the sandbox. **PINNED** https://code.claude.com/docs/en/sandboxing (no date shown; fetched 2026-12-02).

Important for the owner: the vendor that makes this CLI ships no native Windows sandbox. Its Windows answer is WSL2. **PINNED** (above). That is the strongest prior-art signal in this report.

### 1.7 Windows Sandbox (Hyper-V VM)

- Not available on Windows 11 Home. The Windows edition table lists Pro, Enterprise, Pro Education and Education only, and the page says "Windows Sandbox is currently not supported on Windows Home edition." **PINNED** https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-overview (ms.date 2026-03-29, updated 2026-10-08). Confirmed.
- The page also says Windows Sandbox enables networking by default. **PINNED** same page.
- Hyper-V is Pro-only on Windows 11. **PINNED** only to a Microsoft Q&A summary from search (not fetched). Treat as **UNVERIFIED** until a primary page is read.
- Consequence: no VM-based option on Home without an edition upgrade or a third-party VM. **INFERRED**.

### 1.8 WDAC (App Control for Business) and AppLocker

- App Control for Business: the overview says "App Control policies can be created and applied on any client edition of Windows 10 or Windows 11". **PINNED** https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol (ms.date 2026-10-21, updated 2026-11-17). The same page's licence table lists only Windows Pro, Enterprise, Pro Education/SE and Education. **PINNED** same page. **These two statements conflict.** Owner or a test on a Home machine is needed before relying on either.
- AppLocker: "As of KB 5024351, Windows 10 versions 2004 and newer and all Windows 11 versions no longer require a specific edition of Windows to enforce AppLocker policies." Configuration through Group Policy is for Enterprise and Server editions on older builds; MDM is supported on all editions. **PINNED** https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/requirements-to-use-applocker (ms.date 2024-09-11, updated 2025-02-24).
- What they confine: binaries and scripts that may run (by publisher, hash or path). They do not confine filesystem reach or network. **PINNED** https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol-and-applocker-overview (ms.date 2026-03-29).
- Admin: policy deployment needs admin or an MDM. **INFERRED**.

Verdict: not a confinement layer for this question. It could block child binaries the execution should not start (e.g. `cmd` or `powershell` as a child), but it does not stop a permitted binary from reading the user's files. Low value for PV-20 on its own; keep as an optional extra. **INFERRED**.

### 1.9 Other Home-edition options (not requested, listed for completeness)

- WSL2 on Home: the search summary says both Home and Pro support WSL. **UNVERIFIED** (secondary). Claude Code's own sandbox runs inside WSL2 with bubblewrap (1.6). A WSL2 route would move the execution to Linux, and the worktree would cross the 9p or DrvFs boundary. Performance and the repo's Windows-specific code (`isolation.py`, `pv20` Win tests) would not apply. **INFERRED**.
- A separate standard Windows user (the design's escalation path, PV-20 §2). Needs admin once to create the account and changes the "no standing OS account" rule in §3.1. **PINNED** (design, line 73) for the rule; the need for admin **INFERRED**.

## 2. Comparison

| Mechanism | Filesystem outside worktree | Network | Child processes | Admin needed | Home | Maturity | Source |
|---|---|---|---|---|---|---|---|
| AppContainer, no capabilities, per-execution profile | Denied by ACLs (only with clean grants) | No internet capability; loopback blocked by default | Inherit the container (INFERRED) | No (CreateAppContainerProfile) | Yes (INFERRED; no gate stated) | Mature API; our use unverified | PINNED: appcontainer-isolation, CreateAppContainerProfile, loopback troubleshooting |
| Firewall rule per package SID | None | Yes, outbound block by SID (`-Package` is a SID) | Via the package SID (INFERRED) | Yes (INFERRED) | Yes (INFERRED) | Documented cmdlet | PINNED: New-NetFirewallRule |
| Job object (kill-on-close, limits, UI limits) | No | No | Yes, all descendants by default | No (INFERRED) | Yes (INFERRED) | Mature | PINNED: job-objects, UI restrictions |
| Restricted token / low integrity | Only via ACLs; denied read paths not supported (Codex) | Weaker (Codex) | Inherit | No (INFERRED) | Yes (INFERRED) | Mature; used by Codex unelevated | PINNED: access-tokens, Codex docs |
| ACL grants on worktree only | Yes, for granted SIDs | No | No | No for user-owned paths | Yes | Mature | INFERRED from repo and AppContainer docs |
| Codex-style elevated sandbox users + firewall | Yes (ACLs) | Yes (firewall) | Yes | Yes (setup) | Likely (INFERRED: local accounts on Home) | Shipping in Codex | PINNED: Codex docs |
| Windows Sandbox | VM | Default on | VM | Yes | **No** | Mature | PINNED: Windows Sandbox overview |
| WDAC / App Control | No | No | Binary allow-list | Yes | Conflicting docs | Mature | PINNED: appcontrol overview and licence table |
| AppLocker | No | No | Binary allow-list | Yes (MDM or GP) | Enforce yes; configure via MDM | Mature, not feature-developed | PINNED: AppLocker requirements |
| WSL2 + bubblewrap (Claude Code's own model) | Yes (Linux namespace) | Namespace and proxy | Yes | Admin for WSL install (INFERRED) | Yes (UNVERIFIED) | Vendor-shipped for Claude Code | PINNED: Claude Code sandboxing |

## 3. Ranked recommendation (for PV-20 design; the owner decides)

1. **AppContainer per execution with no capabilities, plus Core-held kill-on-close Job, plus a strict ACL allow-list (worktree read/write, runtime read/execute, nothing else).** This is what the repo already does in S1 (isolation.py) [STALE: re-check, the head isolation.py docstring says MXC replaces the AppContainer mechanism] and what PV-20 §2 proposes. It needs no admin, runs on Home, covers filesystem and network under test, and keeps Core's Job as lifetime authority. Its risks are the named-pipe broker's reachability from the identity (§4 item 3) and the ACL defaults on user-owned paths. Do not call it done until both are tested.
2. **Firewall rule per package SID: out of baseline.** It needs an admin step, which the owner ruled out. Kept as a documented option only; no test is planned for it unless the owner reopens the admin question.
3. **Keep the Codex-style elevated design as the escalation path**, not the baseline. It needs admin, creates standing accounts and changes the no-standing-account rule. Use it only if test evidence shows AppContainer cannot run a legitimate code-change turn.
4. **Reject Windows Sandbox on Home.** Confirmed unavailable.
5. **Treat WDAC and AppLocker as optional child-binary control**, not confinement. Resolve the WDAC edition conflict before any reliance.
6. **Do not use restricted tokens alone.** They leave reads of user credential files open (G1), which PV-20 must close.
7. **Open a separate question: WSL2.** Claude Code's own Windows answer is WSL2. That changes the whole boundary and should be decided by the owner before PV-20 builds Windows code.

## 4. Tests needed before PV-20 sign-off (no run in this study)

1. Read-only dump of the default ACLs on the user profile, npm and Node install folders, and the git install, to see whether ALL APPLICATION PACKAGES already has read access.
2. In a scratch profile, one AppContainer with no capabilities: confirm (a) denied read of a file outside the worktree, (b) denied outbound TCP to a public address, (c) that Node starts with only its runtime granted, (d) that git and cmd work inside the worktree, (e) that a grandchild inherits the container and the Job.
3. Named-pipe feasibility (baseline, no admin): (a) the identity can open a pipe whose ACL grants its package SID, (b) it is denied on a pipe without that grant, (c) Core's pipe server accepts the connection and reads the caller's identity, (d) a pipe server under the user's own account works with no extra network capability.
4. Kill-on-close on Core death: confirm the Job closes its tree when the Core process is killed.
5. WDAC on Home: check whether the policy tools (`CiTool.exe`) exist and apply on the Home build.
6. Main open probe: does the Claude CLI accept any pipe or socket endpoint, or only a URL? If only a URL, decide how a pipe is bridged for it without a loopback listener inside the container. Record the answer before PV-20 builds the broker client.
7. Out of baseline (needs admin, owner ruled out): loopback exemption test and package-SID firewall block rule. Run only if the owner reopens the admin question.

Each test needs the machine-load check in the user's global rules before starting.

## 5. Gaps and unverified items

- Integrity-level page and Hyper-V primary page not read in this run.
- Node-in-AppContainer and Claude CLI-in-AppContainer: no public evidence read. **UNKNOWN**.
- Chromium and Node sandbox internals not read. The AppContainer use by Chromium is common knowledge, not pinned here.
- `tools/pv20_mxc` and `archeus/node/mxc.py` [STALE: re-check, now present at pv20-int35 head with `mxc_*` modules; the "absent" claim is out of date] from the repo checkouts. The MXC notes in `.collab` are the only trace; their backend could not be checked. Owner should say whether it exists and where.
- The Codex docs page was read through a redirect, with no date shown.

## 6. Open questions for the owner

1. Settled by owner ruling (2026-12-02): native AppContainer, not WSL2. Kept here only as the rejected alternative.
2. Settled by owner ruling (2026-12-02): no admin step, no loopback exemption. Baseline runs with no admin.
3. Settled by owner ruling (2026-12-02): Core's broker is a named pipe. Open items are the feasibility checks in §4 item 3 and the CLI endpoint probe in §4 item 6.
4. Is the MXC backend in `.collab` a real option (external launcher), and does it exist on any machine? OPEN by the owner 2026-12-02: stays with Q-MXC-1; not decided. Earlier text: The tools path in the brief does not exist.
5. Does the owner accept that Node's built-in file tools (Read/Edit/Write, WebFetch) run outside any sandbox, as Claude Code's own docs say, if the execution is only confined at process level? Decided (owner Q295, 2026-12-12): accept Node's built-in file tools (Read, Edit, Write, WebFetch) running outside any sandbox as a known gap for now (Claude's suggestion, owner chose it). Follow-up: the gap is recorded only; this answer does not resolve index conflict C7 (ADR §2.2 item 2 wording). The question above is the earlier text.
6. Which Windows edition is the target for PV-20: Home only, or should Pro and Enterprise be supported too (where Windows Sandbox and WDAC are available)? Decided (owner Q295, 2026-12-12): Home only to start.

## 7. Sources

- AppContainer isolation: https://learn.microsoft.com/en-us/windows/win32/secauthz/appcontainer-isolation (2025-07-08 / 2025-07-10)
- Loopback and UWP firewall troubleshooting: https://learn.microsoft.com/en-us/windows/security/operating-system-security/network-security/windows-firewall/troubleshooting-uwp-firewall (2025-04-07 / 2026-10-08)
- CreateAppContainerProfile: https://learn.microsoft.com/en-us/windows/win32/api/userenv/nf-userenv-createappcontainerprofile (2024-11-26)
- Job objects: https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects (2025-07-14)
- Job UI restrictions: https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_ui_restrictions (2018-12-05 / 2024-02-22)
- Access tokens: https://learn.microsoft.com/en-us/windows/win32/secauthz/access-tokens (2025-07-08)
- New-NetFirewallRule: https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule (2016-12-27 / 2025-05-14)
- Windows Sandbox overview: https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-overview (2026-03-29 / 2026-10-08)
- App Control for Business: https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol (2026-10-21 / 2026-11-17)
- App Control and AppLocker overview: https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol-and-applocker-overview (2026-03-29)
- AppLocker requirements: https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/applocker/requirements-to-use-applocker (2024-09-11 / 2025-02-24)
- OpenAI Codex Windows sandbox: https://developers.openai.com/codex/windows (redirects to https://learn.chatgpt.com/docs/windows/windows-sandbox; no date shown)
- OpenAI Codex Windows sandbox write-up: https://openai.com/index/building-codex-windows-sandbox/ (secondary read via search summary only)
- Claude Code sandboxing: https://code.claude.com/docs/en/sandboxing (no date shown)
- Repo: `archeus/node/isolation.py` lines 1-40 [STALE: re-check, head docstring is lines 1-9], 39, 43, 55, 121-122 (not re-pinned), 212, 514, 2190, 2254 (pv20-int35 lines; the old list was 70, 74, 86, 191-195, 1944-1947, 2073-2078); `docs/architecture/pv20-execution-isolation-design.md` §2, §3.1, §3.4, §7.1, §7.3; `docs/architecture/decisions/ADR-0051.md` "Superseding decision — timing"; `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` lines 46, 519, 526, 574.
