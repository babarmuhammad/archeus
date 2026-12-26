# PV-20 probe P6: plan for the CLI through the pipe broker

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `kill_own` at `tools/pv20_mxc/native/common.py:401` (was :260).

Re-anchored 2026-12-08 (fyq1174), on base `51da536e`. Old text kept below. Each GONE cite was opened on that base and its identifier grepped (`git log -S` / `-G` for removals). Lines marked MOVED, CHANGED or REMOVED give the new anchor; a cite whose identifier was not in the file is a tool match error and is not listed here:
- MOVED: `docs/architecture/decisions/ADR-0053.md:407` and `:387` (the R3-A text): the R3-A bullets are now at `:409` and `:389`. `:407` now holds the R1-B bullet.
- MOVED: `docs/research/2026-12-v2-missing-seams-design-note.md:78` (the `credential_mode` field on the grant) is now `:80`.

Citation check 2026-12-07 (fyq1126): MOVED: `tools/pv20_mxc/native/common.py:260` -> line 401 (`kill_own` defined there, moved from line 260). 

**Status:** PLAN for owner approval. This is not a result. No probe has run, and nothing here records an observed Windows behaviour.
**Base:** branch `pv20-fyq570` at `99ff336b`, integration branch `pv20-int36`.
**Owner gate:** probe P6 needs the owner's go-ahead before it runs (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:98`).

**Source note.** `docs/architecture/pv20-execution-isolation-design.md` has no P1 to P6 probe list and no section 6.15. The probe ID P6 is defined in the amendment proposal (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:81`, `:98`, `:106`) and quoted in `docs/research/2026-12-v2-missing-seams-design-note.md:71`. The R3 decision is ADR-0053 item 4 (`docs/architecture/decisions/ADR-0053.md:159-170`). The design doc cites the same decision as "§6.15"; that is its decision item 15 (`docs/architecture/pv20-execution-isolation-design.md:748-752`). The design doc (`:921`) calls R3-B "approved as the target", while ADR-0053 (`:439`) says "R3 remains conditional". That conflict is recorded in the seam audit (`docs/research/2026-12-v2-seam-audit.md:42`) and is not resolved here.

## 1. The question

The Claude CLI that Archeus launches is given a base URL, not a pipe. The harness builds `ANTHROPIC_BASE_URL=http://127.0.0.1:<port>` and a broker token (`archeus/harnesses/base.py:127-142`). The broker's design puts a named pipe between an execution-local HTTP bridge and the broker (`archeus/node/broker.py:4-6`). The owner ruled on 2026-12-02 for "native AppContainer with a named-pipe broker (no admin step, no loopback exemption)" (`.collab/runs/owner-answers-r52.md:413`, a main-checkout file not in this worktree). The open question is therefore: can a process inside a native AppContainer make one HTTP request that reaches a named-pipe broker, with no credential and no loopback listener? If the CLI accepts only a TCP base URL, the bridge that translates HTTP to the pipe may need a loopback socket, and the ruling forbids that (amendment `:81`, Q3 at `:106`). Whether AppContainer allows loopback by default, and whether the CLI accepts a non-TCP endpoint, are not documented in this repo. Both are UNVERIFIED.

## 2. What the repo already shows

- **How the harness passes the address.** `BrokerLaunch` holds a TCP `port` and a token, and `env()` returns `ANTHROPIC_BASE_URL` for `127.0.0.1` plus `ANTHROPIC_AUTH_TOKEN` (`archeus/harnesses/base.py:127-142`). The port must be a TCP port (`:135-137`).
- **The broker transport interface.** It is duck-typed, not a declared Protocol. `Broker` takes `transport=` and defaults to `NativeTransport()` (`archeus/node/broker.py:338-350`). It calls `create(name, principal)`, which returns an endpoint (`:408`); `launch_bridge(endpoint, binding)`, which must return the bridge TCP port (`:418`); `close(endpoint)` (`:415`, `:422`, `:435`, `:438`, `:447`, `:482`); and `cancel()` (`:473`). The principal the native backend observes is passed to `serve(rfile, write, principal, endpoint)` (`:510`). The pipe name comes from Core's values only (`:197-203`).
- **What NativeTransport does.** It refuses `create` and `launch_bridge` with "the native broker pipe is not built (N3 has not run)" and "the bridge cannot be launched inside the Job yet" (`archeus/node/broker.py:292-300`). `cancel` is a no-op, and `close` is the last method (`:302-306`). The module docstring says there is no TCP fallback (`:15-16`).
- **Loopback today.** The MXC transport is a loopback listener on `127.0.0.1` (`archeus/node/broker_listener.py:33`; `archeus/node/broker.py:17-20`). It is built behind fakes and has never run natively.
- **Broker upstream rule.** `check_destination` allows public HTTPS only, and a `provider_proxy` upstream only at an exact loopback `http` endpoint (`archeus/node/broker.py:214-220`). A host-side stub provider can therefore be reached only as a `provider_proxy`. Using one needs a test configuration that the code does not yet have.
- **Gates.** Native execution is off: `PRODUCTION_DISPATCH_ENABLED = False` (`archeus/node/isolation.py:56`), `WindowsBoundary.available()` returns `False` (`archeus/node/isolation.py:2221-2222`), and `NATIVE_RUN_ENABLED = False` (`archeus/node/mxc.py:24`).
- **Existing probe pattern.** The MXC probes live in `tools/pv20_mxc/`. Its README says the package starts no processes on import, and that native execution stays blocked without a reviewed backend and an owner-created token (`tools/pv20_mxc/README.md`). The native scripts are single stdlib files under `tools/pv20_mxc/native/` (for example `n3_check.py`). Each takes one parent-directory argument, creates its fixture root with `safe_root(parent)`, removes it with `remove_fixture` only after a full pass, and kills only the processes it started through `Children.kill_own()` (`tools/pv20_mxc/native/common.py:260`, `:308`, `:381-401`). Helpers `Recorder` (`:344`) and `redact` (`:436`) keep output bounded. The stage list in `tools/pv20_mxc/protocol.py:12-44` has F0 to F9 and N1 to N5 only. P6 has no stage there, so a P6 script is a new, owner-approved entry point that follows the pattern, not a stage run through `controller.run_stage`.
- **Tests.** The native-side tests are fake-backed (`tests/v1/unit/test_pv20_native_*.py`). No test has run the CLI through a real pipe.

## 3. Candidate designs

**R3-B (target, Core-brokered).** The execution holds no provider credential. Core's broker authenticates the execution as a principal with zero Core scopes, never accepts the local token, and exposes no Core route (`docs/architecture/decisions/ADR-0053.md:159-170`; design §6 item 15). The amendment adds that the broker is reached over a named pipe whose security descriptor admits only the execution's principal (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:81`).

P6 accepts R3-B only if all of these are observed:
- the CLI, running in the AppContainer, sends one request through the bridge and the pipe, and the stub provider returns a fixed answer;
- the stub sees no provider credential, only the broker token or nothing (the token is then checked by the broker, not the stub);
- no process in the container's tree binds or connects to a TCP or loopback endpoint for this request, checked by listing sockets scoped to the probe's PIDs (how to scope them is UNVERIFIED);
- the pipe's security descriptor reads back with the execution principal admitted (the read-back method is UNVERIFIED on this host).

P6 rejects R3-B if any of these is observed:
- the CLI refuses to start or send a request unless the base URL is a TCP endpoint, and the only available endpoint is loopback;
- the pipe cannot be opened from inside the AppContainer;
- the stub receives a credential that the execution holds;
- the request succeeds only through a loopback listener.

A rejection of the loopback kind moves the decision to the owner (§6). It does not become a silent exemption.

**R3-A (fallback, not approved).** A per-execution scoped credential placed inside the boundary (`docs/architecture/decisions/ADR-0053.md:409` (was `:407` at 1e6082b8), `:389` (was `:387` at 1e6082b8); the seam note adds a `credential_mode` field on the grant, `docs/research/2026-12-v2-missing-seams-design-note.md:78`). P6 does not choose R3-A and must not use a real credential. If the probe runs R3-A at all, it uses only a synthetic token and checks CLI mechanics: one request completes through the same route with the synthetic token and no loopback. That result does not show the security property. The owner must take the R3-A decision separately.

## 4. Steps

1. **Preconditions.** Owner go-ahead recorded. Check the load before starting, per the user's global rule: CPU load under about 60 %, free RAM at least about 4 GB, and no other heavy job of ours. Record the Windows build and the Claude CLI version under test, and confirm that the worktree HEAD is `99ff336b`.
2. **Fixture root.** Create one fresh root under a dedicated fixture parent with `safe_root`. The root holds the stub config, a fresh empty `CLAUDE_CONFIG_DIR`, and the output summary. It must not sit under the Archeus home or any account home. Fixture directories are generated with new random names, and nothing is reused.
3. **Stub provider.** A host-side stub on `127.0.0.1` on an ephemeral port, reached only as a `provider_proxy` upstream. It records request count, header names (not values) and the path, and returns a fixed body. The stub is the only listener the probe opens on the host. It is outside the boundary.
4. **Start one process.** The probe launches the CLI through the bridge and pipe in a single process tree: below-normal priority, no console window, a hard time limit (suggest 120 s), and an environment cleared to the minimum the CLI needs. Use one request only, not a loop.
5. **Measure.** Record: CLI exit code; the stub request count; whether the stub saw a credential header; the outcome of pipe create and pipe open, as a bounded label; the pipe descriptor read-back; the sockets owned by the probe's PIDs before and during the request; and any refused loopback connect attempt. Do not record prompts, environment values, tokens or provider bodies.
6. **Pass and fail.** P6 passes for R3-B only when every accept condition in §3 is observed and no reject condition is. Any other outcome is a fail or an inconclusive run. An inconclusive run (CLI crash, environment problem) moves no decision and needs a rerun with the owner's go-ahead.
7. **Evidence.** One bounded JSON summary of booleans and labels in the fixture root. Redact the AppContainer SID, user name and machine name with `redact`. Hand the summary to the owner, who decides where the run record goes. Do not write a run file from the probe.
8. **Clean up.** Kill only the PIDs the probe started (`Children.kill_own`). Delete the AppContainer profile the probe created; the deletion method is UNVERIFIED on this host. Confirm no probe process and no probe listener remains. Remove the fixture root only after a full pass. Keep it on a fail or an inconclusive run, and say so in the summary.
9. **Keep it off the real homes.** The CLI gets a fresh empty `CLAUDE_CONFIG_DIR` (ADR-0053 R3 rule). The probe reads no account login file and no Archeus data directory. Whether overriding the profile variables is needed or breaks AppContainer is UNVERIFIED; if it is needed, the override points at the fixture root and nothing else.

## 5. Safety limits

- One probe process and its CLI child, at below-normal priority, with a time limit and no console window.
- No admin elevation at any step. Any step that needs elevation stops and goes back to the owner (amendment Decision 3).
- No firewall rule, no loopback-exemption change, and no network-isolation tool that changes the machine's policy.
- No package install, no network except the host-side stub on `127.0.0.1`, and no real provider or real credential.
- Do not start if the load check fails. Report the numbers and wait.

## 6. What each result moves

- **P6 pass for R3-B.** Answers Q3 in the amendment. Card B (the named-pipe transport) can go ahead. R3-B stays the target and does not become a fact about the product: the native AppContainer backend, the N3 native run, and the security checks still need their own evidence.
- **P6 fail on the loopback case.** R3-B as written is not viable. The owner chooses between a transport change, a loopback exemption (which the ruling forbids and would need a new owner decision), or R3-A (a separate owner security decision, `ADR-0053.md:407`). V2-A4 and V2-A5 stay gated.
- **P6 fail on another case** (pipe refused, credential seen). Same owner choice, with the failing observation recorded.
- **Inconclusive.** Nothing moves. Rerun only with the owner's go-ahead.
- **Any result.** The ADR-0053 `:439` and design `:921` conflict on R3 stays open until the doc owners reconcile it.

## 7. What could not be verified

- That AppContainer blocks or allows loopback by default, and what a named pipe client inside an AppContainer can open. UNVERIFIED. Nothing in this repo documents it.
- That the Claude CLI accepts a non-TCP base URL, or how it uses a proxy endpoint. UNVERIFIED.
- How to read a pipe descriptor back and how to scope a container's sockets to its PIDs on this host. UNVERIFIED.
- How to create and delete an AppContainer profile without elevation. The earlier bindings are only in history (`2664355c^`, `archeus/node/isolation.py:1928-1976`, as cited by the amendment). They were not read in this worktree.
- The owner-answers file and the `.collab` working rules are in the main checkout, not in this worktree. The load limits above come from the user's global rule, not from a file here.
- Whether the design's "approved target" for R3-B or ADR-0053's "conditional" is the intended status.
- No probe was run, no native code was read beyond the cited lines, and no test was run for this note.
