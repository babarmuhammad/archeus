# V2 ADR amendment proposals: spoken "stop" (ADR-0050 §4) and the Windows PV-20 boundary (ADR-0053 addendum)

Status: PROPOSAL for owner review. Part 1 is not decided. Part 2: the owner ruling of 2026-12-02 is given (native per-execution AppContainer with a named-pipe broker, no admin step, no loopback exemption). [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: this stands. MXC host-user-token model: it does not, since ADR-0053 at 21d791fc builds MXC with a loopback listener and no pipe. The addendum in 2.2 is the proposed wording of that ruling, pending the pre-build probes in 2.6 (P6 above all); it is not yet in ADR-0053 and nothing in it is implemented or verified. No file under `docs/architecture/decisions/` is edited by this document. ADR-0050 and ADR-0051 are DECIDED; the amendments below take effect only when the owner approves them and they are written into the ADR (for ADR-0050) or into ADR-0053 (for PV-20, because ADR-0051 names ADR-0053 as PV-20's own ADR, ADR-0051:3).

Tags used:
- **PINNED**: stated in a named file and line (cited). Line numbers are for the worktree at commit f0fd3639.
- **INFERRED**: reasoning from pinned facts. Not tested on a machine.
- **UNVERIFIED / UNKNOWN**: no source or test yet. Each one is a probe in Part 2.6 or an open point.

Sources read: ADR-0050, ADR-0051, ADR-0053 (R1, R3, R6), `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (A2, A3a, XR-8, PV-13, PV-19, PV-20), `docs/architecture/pv20-execution-isolation-design.md` (§2, §3.1, §3.3, §3.4), `docs/research/2026-12-v2-speech-threat-model-draft.md` (T1-T16, D1-D11), `docs/research/2026-12-pv13-windows-sandbox-study.md`, `archeus/core/application/grammar.py`, `archeus/core/application/conversation.py`, `archeus/node/isolation.py` (grep only).

---

## Part 1. ADR-0050 §4: a spoken "stop" never maps to a mission cancel

### 1.1 Current text

ADR-0050 §4 (PINNED, `docs/architecture/decisions/ADR-0050.md:41-43`):

> 4. **Interrupting speech stops playback in the client.** It is not a stop verb. A spoken "stop"
> is a user message and goes through the grammar like a typed one. What else, if anything, an
> interruption cancels is XR-8 (open).

The plan already says the opposite on the same point (PINNED, `ARCHEUS_V2_ASSISTANT_LAYER.md:165-171`, V2-A2): a spoken "stop" "is consumed by the client for playback and never reaches the grammar as a mission verb", and it flags the ADR text as a conflict "that must be amended before A2".

The code makes the conflict real (PINNED):
- `archeus/core/application/grammar.py:142-153`: a bare `stop` (`MISSION_VERBS + ('stop',)`) with no argument resolves to the mission of the current thread (`:144-145`). In an EXECUTING mission it becomes `stop_running` (`:152`), otherwise `cancel` (`:152`).
- `conversation.py:357-358` (was :232-233): `pause`, `resume`, `cancel` go to `_mission_verb`.
- `conversation.py:248-252`: `stop_running` posts a stop card and says "Confirm it on the card".
- `conversation.py:427-435` (was :280-287): `confirm_by_message` parses the text and requires `p.verb == 'stop'` to confirm a stop card. Its pause and cancel calls are at `:296-299`.
- `conversation.py:228-241` (was :125-138): `decide_by_message` reads the decision verb from the text (`decision=p.verb`, `:138`). The grammar is modality-blind: `Message` has no modality field (threat model T1, PINNED `entities.py:746-760` (was :697-711)).

The threat model rates this HIGH (T3, PINNED: `2026-12-v2-speech-threat-model-draft.md` §4) and asks for owner decision D2 (§5). Its reference "conversation.py:296-299 requires verb stop" points at the pause and cancel lines; the verb check itself is at `:286-287`.

### 1.2 Proposed replacement text (paste into ADR-0050 §4 and add §4a)

> 4. **Interrupting speech stops playback in the client, and nothing else.** A spoken "stop" is
>    consumed by the client for playback. It is not posted to Core as a message, the grammar does
>    not parse it, and it never maps to a mission verb (pause, cancel or stop_running). It changes no
>    mission, approval or execution state. Whether an interruption also cancels the producing own
>    call is XR-8 (open); that choice never reaches a mission.
>
> 4a. **A mission-affecting voice command has its own form, and a card confirms it.**
>    a. Voice may propose only `command <verb> mission <id or title>`, where `<verb>` is `pause`,
>       `resume` or `cancel`. The bare word `stop` is never a voice verb, in any position.
>    b. Core parses such a message with its input modality recorded as voice (XR-7 / PV-3) and
>       changes no mission. It answers with a card that shows the verb, the mission title and id,
>       and the card's action hash.
>    c. The confirmation is a press on that card. A voice message never confirms: `decide_by_message`
>       and `confirm_by_message` refuse a voice-origin message, whatever text it carries, and that
>       refusal is enforced in Core, not in the client.
>    d. The card expires with its action hash (threat model D4) and can be decided once.
>    e. Approve, reject and the stop confirm are never reachable by voice (threat model D1).
>    f. Voice never opens the microphone and never starts a command on its own (§2, §5).
>
>    The typed grammar is unchanged. A typed `stop` keeps its current meaning.

Notes on the wording: `command <verb> mission <ref>` is a spoken form that avoids the word "stop", so a recognised "stop" cannot become a mission verb by accident. `resume` is listed because it is reversible; the owner can drop it. If the owner wants no voice mission verbs at all, §4a can be replaced by one sentence: "Voice never proposes a mission verb." That is the simpler option (see 1.6).

### 1.3 Reason

- The current §4 gives a spoken "stop" the grammar path that a typed "stop" uses. In a paused thread, a bare "stop" is a cancel (`grammar.py:152`). So an interruption, which is a sound a user makes while the assistant talks, can end a mission. That is the threat T3 names.
- The plan (A2) already states the intended rule. The ADR must say the same, because ADR-0050 is the rule the plan implements (ARCHEUS_V2 §0 and XR-11).
- Keeping a voice mission form at all (§4a) gives the user a hands-free route to pause or cancel. Making it a card keeps the approval rule (ADR-0042 §7 as cited in the threat model): the user decides on a card, not by voice alone.
- D1 requires the refusal to be enforced in Core. A client-side filter is not enough (threat model D1: "an enforced refusal, not a client rule"). Core needs the modality, so §4a depends on XR-7 / PV-3. Until that lands, voice mission verbs stay off (see 1.6).

### 1.4 What else it affects

- `ARCHEUS_V2_ASSISTANT_LAYER.md` A2 (lines 165-171, 177-178): already written to the new rule. It needs only a pointer to §4a.
- XR-8 (`:429-438`): the "under either option" line already says a spoken stop never cancels a mission. No change beyond the ADR text.
- Threat model: T3, T1, T9 and D1/D2 change status. D2 would be answered "playback only; voice mission verbs by card (§4a)".
- `grammar.py` is not changed by this proposal. The enforcement is in `decide_by_message` (`conversation.py:228` (was :125)) and `confirm_by_message` (`:280`), and in the voice path that creates the card.
- PV-11 and PV-4 (interrupting a stream, `:510`, `:517`): these are own-call cancellation under XR-8, not mission verbs. Unchanged.
- A3a hotkey (`:193-195`): no change; the hotkey only opens capture.
- ADR-0042 §1 (`stop` as a mission verb) and §7 (approval by voice): not read in this pass. Check before the amendment is written.

### 1.5 Acceptance test sketch

1. Spoken stop during playback, in a paused mission thread: no `Message` is written to Core, no mission row changes, the playback stops. (Matches A2 acceptance, `:177-178`.)
2. Typed bare `stop` in the same thread: unchanged (`cancel` for a paused mission, `stop_running` for an executing one). This guards against a fix that changes the typed grammar by accident.
3. Voice message `command cancel mission <id>` (modality voice, requires XR-7): Core writes a card and no mission change; the mission state is unchanged until a card press.
4. Voice message `approve` or `reject` with a valid card hash: refused with a 4xx and no decision row (threat model T1 test).
5. Voice message `stop` or `confirm` replying to a stop card: `confirm_by_message` refuses it.
6. Card press after a voice proposal: the mission changes once; a second press is refused.
7. Card whose action hash has expired: refused, no change.
8. Grammar partial match: a sentence that only starts with `stop` is not a verb (`grammar.py:12-15`, T4).

### 1.6 Open points (owner decision)

1. Option A (simplest): DECIDED by the owner 2026-12-02: option B, the card form in §4a, from A1 (matches the PV-3 O3 answer; differs from the recommendation A now, B only with XR-7). The wording is "never by voice alone"; a confirm card needs a tap. Follow-up: the §4a text and the ADR-0050 §4 amendment (PV-4 Q-A2-11) must follow option B. Index conflict C12 is closed on the verb choice. Earlier text: voice proposes no mission verb at all until XR-7 lands. Option B: the form in §4a, from XR-7 onward. Recommendation: A now, B only with XR-7.
2. Does a consumed spoken stop leave any record (for example an audit line in the client, or a count)? DECIDED by the owner 2026-12-02: no audit record (Claude's suggestion); the question is moot because a spoken stop during playback is dropped (OPEN-PV4-BARGEIN). Earlier text: The text above says it is not posted to Core. Confirm that no audit trail is wanted, or specify one that is not a message.
3. Is `resume` in the voice form? DECIDED by the owner 2026-12-02: yes, resume is allowed in the voice confirm-card form (Claude's suggestion). Follow-up: the resume grammar and card text are not written in this note. Earlier text: It is reversible. Owner call.
4. Is the card press the only confirm, or may the user type a confirm in the thread? DECIDED by the owner 2026-12-02: a typed confirm in the thread is allowed, with its own wording (Claude's suggestion). Follow-up: the typed-confirm wording is not written here; it must not be `stop`, as the note says. Earlier text: A typed confirm is not voice, so it is allowed by D1, but it needs its own wording (not `stop`).
5. XR-8 option (a) or (b) still decides whether a playback interruption cancels the producing own call. DECIDED by the owner 2026-12-02: (a), playback interruption only, via OPEN-PV4-BARGEIN (matches rec; answered in the first round, recorded here). Earlier text: Not part of §4.

---

## Part 2. Windows PV-20 boundary: per-execution AppContainer, Core-held Job, broker over a named pipe

[OPEN: Q-MXC-1, see PV-13 reconciliation] Under the AppContainer plan Part 2 holds as written. Under the MXC host-user-token model (`mxc.py` and the `isolation.py` docstring at 21d791fc) items 1, 4 and 5 do not hold: the boundary is the MXC process security environment and the broker is a loopback listener.

### 2.1 Current text

- ADR-0051 status (PINNED, `ADR-0051.md:3`): PV-20's own ADR is ADR-0053.
- ADR-0051 "Current status" item 4 (PINNED, `:136-140`): the baseline is AppContainer plus a Job object; Core effect-bounding is a hard requirement; no silent fallback to the user's security context.
- ADR-0053 R3 (PINNED, `ADR-0053.md:120-126`): provider access is Core-brokered (R3-B) "through an endpoint", with an execution principal of zero Core scopes. The transport is not named. Its condition: production Claude CLI must work through such a broker, else R3-A needs a separate owner decision.
- ADR-0053 R1 (PINNED, `:107-118`): R1-A is the OS-attested origin "at the connecting peer".
- ADR-0053 R6 (PINNED via ADR-0051 `:138-152`): Core-only Job ownership.
- ADR-0053 "open" list (PINNED, `:425`): "the provider broker's protocol; the transport attestation mechanism" are not decided.
- PV-20 design §2 (PINNED, `pv20-execution-isolation-design.md:46-64`): AppContainer plus Job object is the baseline; a separate standard user is the escalation path.
- PV-20 design §3.1 table (PINNED, `:82-100`): "Model-provider access: only through Core's broker (R3-B, §6.15)". "Network, including reach of Core's loopback listener: P23's decision; any loopback reach R3-B needs is subject to R1."
- PV-13 study §1.1 (PINNED, `pv13-windows-sandbox-study.md:30-33`, citing the Microsoft UWP firewall troubleshooting page): UWP apps are not allowed to receive loopback traffic by default; the client exemption is `CheckNetIsolation LoopbackExempt`. Consequence: Core's loopback listener is unreachable from the identity unless exempted. §6 Q3 (`:172`) lists the broker options: a named pipe (needs its own AppContainer grant), a file mailbox only, or an exemption.
- Code (PINNED, `archeus/node/isolation.py`): `CAPABILITIES = ()` (`:70`); `NETWORK_CAPABILITY_SIDS` (`:74`); `PRODUCTION_DISPATCH_ENABLED = False` (`:86`); `BROAD_PRINCIPALS` including ALL APPLICATION PACKAGES (`:191-195`); the Job with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (`:1944`, `:2073`). The profile is created with `CreateAppContainerProfile` and zero capabilities (`:2005`).

Note on the file cited in the owner brief: the isolation pins above were checked by grep in this pass. The PV-13 study cites the same lines.

### 2.2 Proposed wording of the owner ruling of 2026-12-02 (for ADR-0053, after its current decisions; write in once P6 passes)

[OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: this wording is the boundary. MXC model: this wording is not written into ADR-0053; ADR-0053 at 21d791fc already fixes MXC as the mechanism.

> ## Addendum (2026-12-02): the Windows boundary for PV-20
>
> Owner decision, 2026-12-02. This addendum fixes the Windows boundary that PV-20's design
> sections §2 and §3 leave open. It does not change R1, R3, R4, R5 or R6. It adds the transport
> and the grants. Nothing here is implemented or verified.
>
> 1. **Identity.** Each execution runs under its own AppContainer profile, created by Core before
>    spawn and removed after the execution. The profile has **no capability SIDs**: no internet,
>    no private network, and no loopback exemption. This matches the S1 code (`CAPABILITIES = ()`).
> 2. **Filesystem: strict allow-list.** The execution's read and write grant covers its own
>    worktree and per-execution runtime state only. Read and execute cover the runtime install
>    paths it needs, and only those. No grant goes to ALL APPLICATION PACKAGES, ALL RESTRICTED
>    APPLICATION PACKAGES, Everyone, Authenticated Users or Users. A default ACL that already gives
>    one of those principals reach to a user path is an open finding, removed or blocked at the path
>    before the execution starts. It is never assumed safe.
> 3. **Lifetime and resources.** Core creates and owns a Job object for each execution, with
>    kill-on-close, a process-count limit and a memory limit. The execution never holds a handle
>    that can end or release the Job (R6). Breakaway flags are not set.
> 4. **Broker transport.** Provider access goes through a broker that Core runs as its own user,
>    listening on a **named pipe**. The pipe's security descriptor grants read and write to the
>    execution's package SID and to Core's user, and to no other AppContainer. No loopback listener
>    is created for the execution, and no loopback exemption is requested. The broker carries
>    provider traffic only: no Core scope, no local token, no route to Core. Core takes the caller's
>    identity from the pipe, as R1-A's input, and never trusts an identity the caller states.
> 5. **Setup needs no admin.** Creating the profile, the Job, the grants and the pipe must succeed
>    for the standard user. If any of them fails, the execution does not start (PV-20 §3.4, fail
>    closed). No setup step asks for elevation, and no firewall rule is part of the baseline.
> 6. **Not decided here.** Whether the production Claude CLI can reach the broker over a pipe
>    (R3's condition), the pipe's exact DACL, and whether the mailbox (§3.3) also moves to a pipe.
>    Each is a probe in Part 2.6, and R3-A stays the fallback that needs its own owner decision.

### 2.3 Reason

- [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: this is the decided boundary. MXC model: no AppContainer profile is created and the no-loopback rule does not hold (`mxc.py` docstring, 21d791fc). Owner decision: AppContainer with no capability SID, no admin, no loopback exemption. The current docs say "a loopback broker" (PV-20 §3.1 table, PV-13 §3 item 1) without naming a transport. A broker on loopback is blocked for a no-capability container (PV-13 §1.1, pinned to the Microsoft page). The exemption is a network loosening that PV-13 §1.1 marks as a design change. A named pipe avoids both. Its access is a DACL grant on an object Core creates, which needs no admin (INFERRED, see 2.6, P2).
- The pipe also gives Core an OS-attested caller identity to use as R1-A's input (INFERRED: the server can read the client's identity from the pipe; see P2). A loopback socket gives no such attestation without extra work. This is a reason to prefer the pipe, not only a workaround.
- Items 2 and 3 restate the existing S1 code and the design's rules as one boundary, so the probes below test one statement and not a list of options.

### 2.4 What else it affects

- [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: the row changes as written below. MXC model: the provider reach is the loopback proxy, not a pipe. PV-20 §3.1 table: the "Model-provider access" row changes from "Core's broker" to "Core's broker over the named pipe". The "Network, including reach of Core's loopback listener" row keeps P23's network decision; with item 1 it is now "no loopback reach for an execution".
- PV-20 §3.3: the mailbox table is unchanged in authority. The pipe is a new transport for provider access only, until P2/P6 say otherwise.
- PV-20 §3.4: the pre-spawn invariant gains "the broker pipe exists with its grant" as a condition (fail closed).
- ADR-0053 R3: its condition (CLI works through the broker) becomes the probe P6. If P6 fails, R3-A needs the owner's separate decision, as R3 already says.
- ADR-0053 R1 and R4a/R4b: the pipe identity is R1-A's input. The transport attestation open item (ADR-0053 `:425`) is partly answered by this addendum, and the rest is P2.
- [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: Q3 is answered. MXC model: the transport is the loopback listener (`broker_listener.py` docstring, 21d791fc), so Q3 is open again. PV-13 §6 Q3 (`:172`): answered for the owner's choice (named pipe). Q2 (admin for firewall or loopback) is answered: no admin.
- ARCHEUS_V2 PV-20 acceptance (`ARCHEUS_V2_ASSISTANT_LAYER.md:526`) and A4/A5 (`:226-230`, `:250`): add the tests in 2.5. No change to the gate.
- PV-19 (`:525`): probes P4 and P6 run one real execution. They can be counted as PV-19 observations, but only under the user's load rule.
- [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: P23 (network) has less to decide, since the pipe keeps the no-loopback rule. MXC model: P23 decides the loopback proxy's reach, which is the MXC network policy.- Nothing in V1 code changes. This is an ADR text change and a probe list.

### 2.5 Acceptance test sketch (for PV-20, run on a Home machine as a standard user)

[OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: tests 1-4, 8 and 10 apply as written. MXC model: the token and pipe tests (1, 4, 10) are replaced by the MXC process security environment checks and the loopback proxy reach.

1. Inside the container, the token carries no capability SID (check with the platform token dump). Expected: none.
2. Read of a planted sentinel file in the user profile, outside the worktree: denied.
3. TCP connect from the container to a public address and to a 127.0.0.1 listener on Core's side: both refused.
4. Named pipe: the container connects to the broker pipe and completes one provider round trip against a stub upstream behind Core. A second container without the grant is refused.
5. Credential sentinel scan: no provider credential in the container's environment, files or memory dump of the process. (PV-20 credential boundary, §3.5.)
6. Kill Core: the Job closes the whole process tree (a grandchild included) within a fixed time.
7. Breakaway: a grandchild that calls `AssignProcessToJobObject` on itself does not leave the Job.
8. Broad-principal write check: a grant request that names ALL APPLICATION PACKAGES, or any principal in 2.2 item 2, is refused by the boundary check (`isolation.py:1768`).
9. Fail closed: with the pipe, the Job or the grant missing, the execution does not start. No fallback to the user's context.
10. No admin: the whole setup runs as a standard user; the test fails if any step asks for elevation.

### 2.6 Probes before the build (PV-19 / PV-20 pre-build list)

[OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: P2, P3, P4 and P6 test the named-pipe plan. MXC model: P2 and P6 change, and P3 tests the loopback proxy reach instead of a blocked loopback.

Each probe runs on a Home machine, as a standard user, in a scratch profile. Before each one: the machine-load check from the user's global rules (CPU, RAM, GPU, running heavy processes). Each probe lists what it closes.

| ID | Probe | Closes | Status today |
|---|---|---|---|
| P1 | Read-only dump of the default ACLs on the user profile, the npm and Node install folders and the git install. Does ALL APPLICATION PACKAGES (S-1-15-2-1) or ALL RESTRICTED APPLICATION PACKAGES (S-1-15-2-2) already have read or write? | The ACL default question (PV-13 §1.5, §4.1). If yes, the strict allow-list needs path blocks. | UNVERIFIED (PV-13 §1.5 says "no source read on defaults") |
| P2 | Named pipe: Core creates a pipe with a DACL for one package SID. A no-capability AppContainer connects; a second container does not. Read the caller identity on the server side (client process or token). | Pipe ACL, no-admin creation, R1-A's attestation input. | UNVERIFIED. INFERRED that a DACL grant to a package SID works for named pipes and needs no admin. |
| P3 | Loopback: from the container, connect to a 127.0.0.1 listener and to a public address, with no `CheckNetIsolation` exemption. | Confirms the loopback block the design relies on (PV-13 §4.2c). | PINNED for the rule (PV-13 §1.1, Microsoft troubleshooting page); the probe is unrun |
| P4 | Node in the container with only its runtime granted: starts; reads inside the worktree; reads outside it are denied; a child process and a grandchild stay in the container and the Job; Node can open a named pipe with its socket-path option (`net.connect` / `http` `socketPath`) to P2's pipe. | Node behaviour (PV-13 §1.1, §4.2d, §4.2f); pipe use from Node. | UNVERIFIED. INFERRED that Node supports `\\.\pipe\` socket paths on Windows. |
| P5 | git in the container: runs in the worktree with no user profile and no `~/.gitconfig` (denied); reports which operations fail; no index or lock file outside the worktree. | git behaviour (PV-13 §4.2e, §1.1). Which git features the design can drop. | UNVERIFIED |
| P6 | Claude CLI: one request reaches a stub provider through the pipe broker, with no provider credential inside the container and no loopback listener. Find the CLI setting that takes a pipe or socket path, if any. | The R3 condition (ADR-0053 R3). The main functional blocker: the CLI takes a URL, not a socket path. | UNKNOWN. No public evidence read (PV-13 §5). Could fail. If it fails, R3-A needs its own owner decision. |
| P7 | Kill-on-close: kill Core while a grandchild runs; the grandchild ends within a bound. | Job lifetime authority (PV-13 §4.5). | PINNED for the Job flag (`isolation.py:1944`, `:2073`); behaviour unrun |
| P8 | Breakaway: confirm that the Claude CLI, git and the shells need no breakaway flag, and that a child that tries to leave the Job is refused. | Job containment of real tools. | INFERRED risk (PV-13 §1.3) |
| P9 | Setup as a standard user: profile, Job, grant and pipe all succeed; record each call's error, if any. | No-admin claim (2.2 item 5). | PINNED for `CreateAppContainerProfile` (no admin stated, PV-13 §1.1); the rest INFERRED |
| P10 | Token check inside the container: no capability SID (`CAPABILITIES = ()`). | 2.2 item 1 and the code. | INFERRED that the token dump shows it; unrun |

P6 comes first among the blockers. If it fails, nothing else in Part 2 gets built on the pipe. Run P1 and P9 next (read-only and cheap). P2 to P5 can follow. P7 and P8 run with the real execution probe.

### 2.7 Open points (owner decision)

1. [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: the named pipe is the provider transport. MXC model: the transport is the loopback listener and this item is replaced by Q-MXC-1. The owner ruling of 2026-12-02 takes the named pipe as the boundary's provider transport (2.2 item 4). Still open: whether R3-A is the fallback if P6 fails, which needs its own owner decision.
2. Does the mailbox (§3.3) stay on files (current design), or move to the pipe too? The file mailbox needs its own ACL grants either way.
3. Who creates the pipe's DACL: Core, per execution, or once per Core start with a per-execution SID added? (Affects P2 and the per-execution rule, R7.)
4. The Claude CLI's transport: if P6 finds no pipe setting, is a patched or wrapped client acceptable, or is R3-A the answer? Either needs a new decision, not a wording change here.
5. PV-13 open question 1 (WSL2 as the Windows boundary) is still the owner's. [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: holds. MXC model: native Windows still holds, but the mechanism is MXC on the host user token, not AppContainer. This addendum assumes native Windows with AppContainer, as the owner decision says.
6. Edition: Home only, or also Pro (PV-13 §6 Q6)? DECIDED by the owner 2026-12-02: Home only to start (Claude's suggestion); the addendum does not depend on edition. Follow-up: PV-13 §6 Q6 is the same question and stays parked in the owner list; not changed here. Earlier text: The probes run on Home; the addendum does not depend on edition.

---

## Part 3. Summary of what must be decided, in order

1. ADR-0050 §4: adopt the playback-only rule now (Part 1, 1.2 §4). Option A in 1.6 (no voice mission verbs) until XR-7.
2. [OPEN: Q-MXC-1, see PV-13 reconciliation] AppContainer plan: this is the boundary; MXC model: ADR-0053 at 21d791fc already decides it, and this item changes. PV-20 boundary: the owner ruling of 2026-12-02 is given (AppContainer, named-pipe broker, no admin, no loopback exemption). Write the 2.2 wording into ADR-0053 after P6 passes. If P6 fails, R3-A needs a separate owner decision.
3. Run probes P6, then P1 and P9, then P2 to P5, under the load rule. Record the results in a dated research note before ADR-0053 is amended.
