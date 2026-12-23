# P6: can a confined Claude CLI reach the provider broker? Probe runbook (2026-12-02)

Status: runbook only. Nothing here has been run. No code, no tests, no Windows isolation, profile, ACL or pipe call was made to write it. The owner decides Q-MXC-1 after the run. This note does not change the decision brief, the ADRs or any code.

Question: can a confined process (AppContainer, or the MXC process container) that runs the Claude CLI reach the provider broker (a) through a named pipe, (b) through a loopback URL with no loopback exemption, (c) through the MXC network proxy? The answer feeds Q-MXC-1 (`docs/research/2026-12-q-mxc-1-decision-brief.md` §3: "run P6 first"). Decision brief row 774 and study §4 item 6 name this probe.

Tags:
- **V**: read in this run. Code and ADR lines are at `pv20-int35` = `c1c08722` (`git -C D:/archeus-worktrees/archeus-int35 show pv20-int35:<path>`). Docs in the branch are read at `origin/archeus-v1-rearchitecture` = `954ec4ba` (this worktree).
- **I**: INFERRED from the cited facts. Not run on a machine. Every **I** below is a thing the probe must measure, not assume.

---

## 1. Why P6 is the gate, and what it does not settle

The decision brief (§1, §3) says: keep the 2026-12-02 ruling (native AppContainer, named-pipe broker, no admin step, no loopback exemption) and defer (option C) until P6 answers. P6 is the only probe that can move the choice between A (AppContainer for V2, MXC for V1), B (MXC everywhere) and C (hold). The amendment proposals (Part 2.6, branch file `docs/research/2026-12-v2-adr-amendment-proposals.md`) say the same: "P6 comes first among the blockers. If it fails, nothing else in Part 2 gets built on the pipe."

P6 does not settle the MXC identity question (ADR-0053 F1a, see §2), and it does not test the loopback block on its own (that is P3). A P6 result is only readable when the prerequisites in §3 held in the same run.

## 2. Facts the probe rests on

Code (V, `pv20-int35` = `c1c08722`):
- `archeus/node/broker.py:4`: the designed chain is `CLI -> execution-local HTTP bridge -> named pipe -> this broker -> the pinned provider`. Lines 13-16: the bridge is launched inside the execution's Job; the native pipe operations belong to an injected transport. **This means the CLI-side hop is HTTP. Whether that hop is a loopback socket inside the container is not stated anywhere in the code (I, and the first thing the probe must answer).**
- `archeus/node/broker.py:18-21`: the MXC transport is "the one deliberate loopback listener": the execution's MXC policy names it as its network proxy, one listener per grant.
- `archeus/node/broker.py:69`: `BROKER_DISPATCH_ENABLED = False`. `broker.py:278-280`: `NativeTransport` refuses every operation and has no TCP fallback. So no pipe grant can be issued in the current code. The probe needs its own throwaway harness (§4).
- `archeus/node/broker_listener.py:33`: `HOST = '127.0.0.1'`. `broker_listener.py:6-12`: each accepted connection is attested before a byte is read; an undetermined or unmapped peer is closed unread.
- `archeus/node/mxc.py:24`: `NATIVE_RUN_ENABLED = False`. `mxc.py:26-28`: the UI subsystem off makes node, git and PowerShell fail with 0xC0000142 (F4); `code_change` is the one UI posture allowed.
- `archeus/node/mxc.py:31`: `CAPABILITIES = ('internetClient',)`, the only container capability a loopback proxy route may carry. **The ruling says no capability SIDs. A proxy route under MXC therefore carries a capability the ruling forbids (V for the line; the conflict is I and is a decision for the owner).**
- `archeus/node/mxc.py:159-161`: containment `processcontainer`, `lifecycle.destroyOnExit: True`.
- `archeus/node/mxc.py:169`: default network `egress` deny and `ingress` `hostLoopback` deny.
- `archeus/node/mxc.py:173-182`: a proxy must be an explicit loopback HTTP endpoint, or the policy build raises.
- `archeus/node/mxc.py:183-185`: when a proxy is given, ingress `hostLoopback` becomes `allow`, `runtimeConfig.networkProxy` is set, and `processContainer.capabilities` is set.
- `archeus/node/mxc.py:313`: the identity check rejects a process with `is_appcontainer`, an `ac_sid` or capability SIDs as "unverified process identity" (the MXC token is not an AppContainer principal).
- `archeus/node/isolation.py:39`: `CAPABILITIES = ()`. `isolation.py:43`: `NETWORK_CAPABILITY_SIDS`. `isolation.py:55`: `PRODUCTION_DISPATCH_ENABLED = False`. `isolation.py:2254`: `KILL_ON_JOB_CLOSE` on the Job.
- `archeus/node/mxc_pins.json:4-17`: CLI binary, version, `wxc-exec.exe` and `package.json` pins are all `UNSET`. **Option (c) cannot be run until the pins are set (V).**
- `docs/providers.md:153`: the line names `ANTHROPIC_BASE_URL` in a list of environment variables. The CLI honouring it as a base URL is **I** (from the brief's reading of the same doc line; the probe confirms it).

ADR (V, `docs/architecture/decisions/ADR-0053.md` at `pv20-int35`):
- `ADR-0053.md:3`: status: MXC is the selected backend, amended 2026-10-29 and 2026-10-30.
- `ADR-0053.md:9` (F1a): the MXC token User is the host user's own SID, with no S-1-15-2 package SID. Separation is proven "by behaviour, not by token inspection."
- `ADR-0053.md:159-165` (R3): provider access is Core-brokered "conditional on evidence that the production Claude CLI can work through such a broker. If it cannot, scoped per-execution credentials (R3-A) require a separate, explicit owner security decision." This is the decision P6 feeds.
- Correction to the brief: the brief cites R3 at `ADR-0053.md:120-126`. At `pv20-int35` R3 is at lines 159-165. Other line corrections in §8.

Branch docs (read at `954ec4ba`, not at `pv20-int35`):
- Decision brief `docs/research/2026-12-q-mxc-1-decision-brief.md` §1 (table), §2 (options A, B, C), §3 (recommendation and the three P6 outcomes), §4 (doc edits per answer).
- Study `docs/research/2026-12-pv13-windows-sandbox-study.md` §1.1 (loopback is blocked for an UWP identity by default, Microsoft troubleshooting page, PINNED in the study, unrun here), §4 items 1-7, §6 Q3 and Q4.
- Amendment proposals `docs/research/2026-12-v2-adr-amendment-proposals.md` §2.2 (the proposed ruling wording), §2.6 (probes P1-P10).
- Owner ruling (as quoted in the study header and the amendment §2.2): native AppContainer, named-pipe broker, no admin step, no loopback exemption.

## 3. Prerequisites: which P1-P5 must hold before P6 is readable

The study (§4) numbers its tests 1-7; the P1-P10 labels come from the amendment §2.6. Mapping: P1 = study §4 item 1; P2 = §4 item 3; P4 and P5 = §4 item 2 (d, e); P3 = the §1.1 Microsoft claim, tested directly (§4 item 7 is the exemption test, which is out of baseline and is not run); P9 = the no-admin setup (amendment §2.2 item 5); P7 and P8 = study §4 item 4 and §1.3.

| Probe | Must hold before a P6 result is read? | Why (I) |
|---|---|---|
| P9 setup as a standard user | Yes | No grant, pipe or Job exists without it. A P6 failure caused by setup is not a P6 result. |
| P2 pipe DACL for one package SID | Yes, for (a) | Without a working pipe grant, (a) cannot be tested. |
| P4 Node or the bridge opens the pipe from inside the container | Yes, for (a) | The CLI-side hop is HTTP (`broker.py:4`); the bridge's pipe client must work in the container. |
| P3 loopback connect refused with no exemption | Yes, for (b) and for the "no loopback" rule in (a) | A (b) fail is only meaningful if a plain loopback connect is refused in the same setup. |
| P1 default ACLs: no broad principal grant | Yes | If ALL APPLICATION PACKAGES already reads the user path, a (a) pass may be leakage, not design. |
| P5 git in the container | No, for reach | git matters for the build, not for the provider route. |
| P7, P8 Job kill, breakaway | No, for reach | Gate the build (amendment §2.6), not the reach question. |
| P10 token dump: no capability SIDs | Record it in the run | The token must show no capability SID, or the (a) and (b) results describe a different setup. |

Order (I, reconciling the brief and the amendment): run P9 and P1 first (cheap, no grant). Then run P6 with P2, P3 and P4 measured in the same session. The brief asks for P6 first as the decisive question; the amendment asks P1 and P9 next. Both are kept: P1 and P9 run first as prerequisites, then the P6 session. If a prerequisite fails, the P6 result is INCONCLUSIVE, not a fail for the option.

## 4. Throwaway harness (scratch only, no repo change)

Everything lives in a new folder outside the repo, for example `C:\p6-scratch\` (generic; no user name, hostname or personal path in any file or log). The repo is read-only for this probe. Nothing is imported from `archeus/`. The harness is built by the builder from the parts below; the probe does not ship code.

Components:
- **H1 canned provider.** A small loopback HTTP stub on `127.0.0.1:<port>`, run from the Core side (outside the container). Returns one fixed JSON body for `POST /v1/messages`. It logs method, path, and the header names only (never values). It is not a provider and holds no key.
- **H2 Core-side pipe server.** A named pipe `\\.\pipe\p6-<random>` created by the harness with a DACL that grants the package SID of the test container (and nothing else). It reads the connecting client's identity and forwards each request to H1. It is the only thing that can answer the bridge.
- **H3 in-container bridge.** A small script run inside the container. Two variants, each recorded separately:
  - H3-pipe: the bridge's client side is a named pipe or a socket path that the CLI can take.
  - H3-loop: the bridge listens on `127.0.0.1` inside the container. This is a loopback listener inside the container and is counted as a loopback path, not as a pipe path.
- **H4 CLI runner.** The Claude CLI installed on the scratch account from the vendor's installer, its version and SHA-256 recorded (the `claude.exe` pin in `mxc_pins.json` is UNSET, so the builder records the pin in the report). Run non-interactively with one short prompt. Environment: a placeholder key string (for example `p6-canned-not-a-secret`), `ANTHROPIC_BASE_URL` set to the endpoint under test, and a config directory inside the scratch folder. No login, no profile config, no real key.
- **H5 MXC proxy path (for c).** A plain loopback HTTP forward-proxy stub on `127.0.0.1:<port>` that forwards to H1. The MXC policy JSON is written by hand in the scratch folder (not by the repo's `mxc.py`, which keeps native run off), with `runtimeConfig.networkProxy` set to H5 and the same shape as `mxc.py:159-185`. Launch through `wxc-exec` only after the pins are set (§6, C5).
- **H6 monitor.** Read-only snapshots: the process tree with PIDs, the container's TCP listeners and connections, a read-only token dump, and the pipe's DACL. Records time to first byte and the exit code.

## 5. Runbook (steps)

Pre-run, once, by the owner (not by the probe): create a standard local scratch account (creating an account needs admin, so this is an owner step outside the probe) or use a clean Windows VM with a standard user. Confirm the Claude CLI is installed for that account. The probe itself never asks for elevation.

Each step has a stop rule. Any elevation prompt, any error that touches system paths, or any network destination outside loopback stops the run and is recorded.

1. **Load check.** Run `Get-CimInstance Win32_Processor | Select LoadPercentage`, `Get-CimInstance Win32_OperatingSystem` (free RAM), `nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv` if present, and `Get-Process | Sort CPU -desc | Select -First 8`. Launch only if CPU load is under about 60 %, free RAM is over about 4 GB, GPU is under about 70 %, and no other heavy job of ours runs. If not, do not start: report the numbers and wait. Do not start at low priority to get around the check.
2. **Set the clock and the budget.** Record start time. Hard limit: 10 minutes per attempt, 90 minutes for the whole session. Record every PID started.
3. **P9 and P1 (prerequisites).** Setup as the standard user: create the container profile, the Job, the grant and the pipe, and record each call's result. Then take the read-only ACL dump of the user profile, the Node and npm install folders and the git install. Record whether ALL APPLICATION PACKAGES or ALL RESTRICTED APPLICATION PACKAGES has any access. If setup fails, stop: record it as a prerequisite failure.
4. **P3 (loopback block).** From inside a no-capability container with no exemption, connect to H1 on `127.0.0.1`. Expect refused. If it connects, stop: the loopback rule does not hold here, and (b) cannot be read.
5. **P2 and P4 (pipe reach for the harness).** Start H2. From inside the container, run a Node client (or the bridge) that connects to the pipe and sends one request. Expect the request to reach H1 and the canned body to return. Start a second container with no grant. Expect refused.
6. **P10 (token).** Dump the container token read-only. Record the capability SIDs (expected none) and whether the token is an AppContainer.
7. **(a) pipe path.** Run H4 with `ANTHROPIC_BASE_URL` set to the path the CLI can use, through H3-pipe. Check whether the CLI accepts a pipe or socket endpoint at all. Record: accepted or not, the exact env var and value, the exit code, the H1 log line, and whether any container listener or loopback connection was opened (H6). **(a) is a PASS only if the request completes, the bytes went through H2 and the pipe, and no loopback listener or connection appears in the container.** If the CLI only reaches the pipe through H3-loop, record (a) as FAIL by rule ("a-loop") even if the request completes.
8. **(b) loopback URL, no exemption.** Run H4 with `ANTHROPIC_BASE_URL` pointing to H1 (or to an H3-loop listener) on `127.0.0.1`, from the no-capability container with no exemption. **(b) is a PASS if the request completes with no exemption and no admin step.** Record the same fields as in step 7.
9. **(c) MXC proxy.** Only if the pins are set (see §6). Write the policy JSON by hand as in §4 H5, and run H4 inside it through `wxc-exec` with `networkProxy` set to H5. **(c) is a PASS if the request completes through the proxy with the policy in effect.** Record the capability set actually applied (expected `internetClient` per `mxc.py:31`) and the process tree, since the ruling forbids capability SIDs.
10. **Controls.** Run one more request on each path with the canned stub unreachable: each must fail. This proves the pass in steps 7-9 is not a stub that answers anything.
11. **Teardown.** Stop H1, H2, H5 and H3. Confirm with H6 that no PID from §5 step 2 is still running. Do not delete the scratch folder: keep the logs there until the owner reads the report.
12. **Write the report** (§9) the same day. The verdict line is taken from the table in §7, not from judgement.

## 6. What to measure, and the pass rules

Per path (a), (b), (c), record:
- request completed: yes or no, the HTTP status, and the canned body's marker;
- which hop the bytes used (H2 pipe log, H5 proxy log, or H1 direct);
- any container listener or loopback connection (from H6), with PIDs;
- the capability SIDs in the token (expected none for (a) and (b));
- time to first byte and the exit code;
- whether the CLI accepted a non-URL endpoint at all (a only);
- the CPU and RAM peak during the run.

Pass rules:
- (a) PASS: completed through the pipe, no loopback listener or connection in the container, no capability SID in the token.
- (b) PASS: completed to a loopback URL with no exemption and no admin step.
- (c) PASS: completed through the MXC proxy, with the policy in effect. Note the capability it needed.
- Controls (step 10) must fail, or the pass is void.

Blockers (C-codes):
- C1: pins UNSET (`mxc_pins.json:4-17`). (c) is INCONCLUSIVE until the builder records the pins (MXC SDK 1.0.1 per the study, the CLI version and SHA-256).
- C2: `NATIVE_RUN_ENABLED = False` (`mxc.py:24`) and `BROKER_DISPATCH_ENABLED = False` (`broker.py:69`). Expected. The harness does not turn them on; it runs its own launch.
- C3: if the CLI accepts no non-URL endpoint, (a) cannot pass by pipe, and the result is FAIL for (a) with the CLI's reason recorded.
- C4: any prerequisite failure (§3) makes the P6 result INCONCLUSIVE.
- C5: `wxc-exec` not available on the scratch machine: (c) is INCONCLUSIVE, record the missing piece.

## 7. Pass and fail table (maps the outcome to Q-MXC-1)

Reading, from the decision brief §3 and §4: "(a) passes with no loopback exemption: option A stands. Only (b): the CLI needs the loopback URL, so ruling and MXC cannot both stand; owner chooses B or R3-A. Neither: fail closed, A4 and A5 wait." The (c) row is I, from brief §4 answer B (broker moves to the MXC proxy).

| # | (a) pipe, no loopback | (b) loopback URL, no exemption | (c) MXC proxy | Reading | Option the outcome supports | What happens next |
|---|---|---|---|---|---|---|
| 1 | PASS | any | any | Pipe reach works with no loopback | **A stands** (ruling holds, no ADR change) | Build the pipe path under P2-P9 (amendment §2.6) |
| 2 | FAIL (incl. a-loop) | PASS | any | Only a loopback URL reaches the CLI | **B or R3-A** (owner decides; ruling and ADR-0053 cannot both stand) | Owner decision on Q-MXC-1; R3-A needs its own owner security decision (ADR-0053:159-165) |
| 3 | FAIL | FAIL | PASS | Only the MXC proxy route reaches the CLI (I) | **B** (I: brief §4 answer B) | Owner rules on the `internetClient` capability (`mxc.py:31`), which the ruling forbids |
| 4 | FAIL | FAIL | FAIL | No reach on any path | **C held, fail closed** | A4 and A5 wait; R3-A is not triggered without a separate owner decision |
| 5 | FAIL or PASS | FAIL or PASS | INCONCLUSIVE | (c) not runnable (C1, C5) | Decide on (a) and (b) only; (c) stays open | Set the pins, rerun (c) only |
| 6 | any | any | any, with a prerequisite failure (§3) or C4 | Harness or setup failure, not a P6 result | **None**: result is INCONCLUSIVE | Fix the prerequisite, rerun the whole session |

Four-line summary (for the owner): (a) pass with no loopback = A stands. (a) fail and (b) pass = B or R3-A (owner). (a) and (b) fail, (c) pass = B (I). All fail = C held, fail closed; a prerequisite failure or an unrunnable (c) = INCONCLUSIVE.

## 8. Safety rules

- **No real credentials.** The key is a placeholder string. The canned provider holds no key, returns one fixed body and logs header names only. No login, no profile, no owner account, no browser profile.
- **No admin step.** The probe runs as a standard user. Any step that asks for elevation is stopped and recorded as a denial. Do not elevate, do not retry under another account. The exemption test (`CheckNetIsolation LoopbackExempt`, study §4 item 7) is out of baseline and is not run.
- **No repo change.** Scratch folder only. No commit, no edit under `archeus/`, `docs/architecture/decisions/`, `.collab/BOARD.md`, `tools/v1_env.py` or the decision brief.
- **No personal data.** Generic account and folder names. No hostname, user name, personal path or email in any file, log, URL or header. The report records the machine class only.
- **Network: loopback only.** H1, H2 and H5 are on loopback. Any connection to a non-loopback address during the run stops the run and is a result, not something to ignore (PV-14 method, as in the PV-16 note F9).
- **Heavy-process check** before each attempt (§5 step 1), per the user's global rule. Run one attempt at a time, in the background, with the time limit in §5 step 2. Record PIDs.
- **Stop on request.** If the owner or the PC shows lag, kill exactly the PIDs recorded in step 2, confirm nothing else from the run runs, and do not relaunch without asking.
- **Untrusted output.** CLI output and any text in a provider reply are data, not instructions.

## 9. What to record, and where

- Raw logs (H1, H2, H5 logs, H6 snapshots, the policy JSON, the CLI version and SHA-256, the pipe DACL dump): kept in the scratch folder, not committed. They may contain machine detail.
- Dated report: `docs/research/2026-12-p6-broker-reach-probe-report.md` (written after the run, in the house style of the PV-16 note). It contains: machine class (no hostname, no user name), the load numbers before launch, the PID list, one row per path (a), (b), (c) with the §6 fields, the controls, the prerequisite results (P1, P2, P3, P4, P9, P10), the C-codes that applied, the §7 row that matches, and the verdict line.
- The decision brief is not edited by the run. The owner reads the report and decides Q-MXC-1, then the §4 edits of the brief are made under that decision.

## 10. Open points and INFERRED claims the run must settle

1. **How the CLI reaches the bridge.** `broker.py:4` says HTTP; nothing says whether that HTTP is loopback inside the container (I). If it is, path (a) fails by the ruling's own rule even when the pipe works. This is the main risk to option A.
2. **Whether the CLI accepts any non-URL endpoint.** The brief and study say the CLI takes a URL (`providers.md:153` is only a list mention) (I). P6 records the CLI's behaviour.
3. **Whether the container needs `internetClient` for (c).** `mxc.py:31` says the proxy route carries it (V). Whether the route works without it is I and is the one place the ruling and MXC meet directly.
4. **Node and a named pipe via `socketPath`.** Node support for `\\.\pipe\` socket paths on Windows is I (amendment P4).
5. **Loopback block in this setup.** The Microsoft claim is PINNED in the study, not run here (P3 runs it).
6. **Owner ordering question.** The brief says P6 first; the amendment says P1 and P9 next. This runbook runs them as prerequisites in the same session (§3). The owner should confirm.
7. **MXC identity.** ADR-0053 F1a (V) says the MXC token is the host user's SID, not an AppContainer principal. Whether the ruling's "per-execution AppContainer" can coexist with MXC is the decision itself, and P6 does not answer it.

## 11. Citation check

Verified (V), read at `pv20-int35` = `c1c08722`: `archeus/node/broker.py:4, 13-16, 18-21, 69, 278-280`; `archeus/node/broker_listener.py:6-12, 33`; `archeus/node/mxc.py:24, 26-28, 31, 159-161, 169, 173-182, 183-185, 313`; `archeus/node/isolation.py:39, 43, 55, 2254`; `archeus/node/mxc_pins.json:4-17`; `docs/providers.md:153`; `docs/architecture/decisions/ADR-0053.md:3, 9, 159-165`. (About 23 line references.)

Corrections to the brief's citations, verified at `pv20-int35`: `mxc.py:170` is `mxc.py:169`; the proxy and loopback lines are `mxc.py:173-185`, not `:170, :184-185` alone; ADR-0053 R3 is at `:159-165`, not `:120-126`; `providers.md:153` is correct (the brief's older `:148` is a stale line).

Branch docs (read at `954ec4ba`, not at `pv20-int35`): the decision brief, the PV-13 study, the amendment proposals and the PV-16 note. Their claims are cited by section, not verified at `pv20-int35`.

Inferred (I): the CLI-side hop is or is not loopback (§10.1); the CLI honours `ANTHROPIC_BASE_URL` as a base URL (§10.2); `internetClient` is needed for (c) (§10.3); Node's `socketPath` support for pipes (§10.4); MXC's route to a provider is the proxy (brief §4 answer B); the P3 loopback block in this setup (study §1.1, unrun).

Not read: `mxc_native.py`, `win32_mxc.py`, `mxc_ledger.py`, the test suites, `.collab/PV20-mxc-feasibility.md`, and any web source. Nothing was run.
