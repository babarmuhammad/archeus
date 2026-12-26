# ADR-0054 native probes N-a to N-e: pass and fail rules

**Status:** RULES ONLY. No probe has run under these rules. Nothing here is a result.
**Card:** fyq787 (phase P20, kind docs).
**Owner answer:** A-ADR54-1206 (main checkout `.collab/runs/owner-answers-r52.md:424`, section "Owner answers 2026-12-06 18:00"). Text: "ADR-0054 native probes N-a..N-e run in one supervised session, one run per probe, with pass and fail rules committed to the repo before any run; nothing admitted to production dispatch."
**Commit rule:** every run record must cite the commit hash of this file. A run made under a later edit of these rules is not valid under them.
**Revision 2026-12-23:** section 6 has a new part, 6.0, written before N-d ran. It fixes the path, the origin rule, the helper, the collector and the verdicts after owner answers Q472 to Q475. Where 6.0 and the older text of section 6 or 8 differ, 6.0 wins.

**Revision 2026-12-07:** section 6 now follows A-Q1-1206 (relay inside the container); section 8.1 now runs N-d0 first per A-ND0-1206; section 4.1 lists four open points (OPEN, not decided). No verdict rule changed.

> **Revision 2026-12-07 (fyq992, Codex design review adr54-1).** Changed: the N-a PASS rule (section 3), now PASS only on curl exit 7, and the N-d zero-TCP rule (section 6), now continuous connect-attempt observation with a control, not socket-table snapshots. The old text is kept and marked superseded. Section 6 waits for owner questions Q1 and Q2 (`.collab/runs/owner-questions-r55.md`, heading fyq992). The code verdict of N-a (`tools/pv20_appc/na_probe.py`, `verdict()`) still uses the old rule; the difference is a strict xfail in `tests/v1/unit/test_na_probe.py` until the owner confirms the new rule. Any run made before this revision is not valid under it.

**Citation key.** `path:line` is a line the author read in this worktree (`ac2aa89f`). Files marked *(main checkout)* are under `the main checkout` and were read there, not in this worktree. UNVERIFIED means a claim the author did not check.

**Sources.**
- ADR-0054: `docs/architecture/decisions/ADR-0054.md`.
- ADR-0053: `docs/architecture/decisions/ADR-0053.md`.
- Build plan *(main checkout)*: `.collab/ADR-0054-build-plan.md`. Section 1c at line 43, slice 6 at line 94, slice 7 at line 106, section 4 (Q1 at line 179) and section 5 (R1 at line 195, R2 at line 196).
- Board *(main checkout)*: `.collab/BOARD.md:836-842` (T-064 pipe record). T-068 notes (PID reuse) are cited by the build plan at `BOARD.md:905`; the author did not re-open line 905 itself.
- P6 plan: `docs/research/2026-12-pv20-probe-p6-plan.md`.

---

## 0. Scope

- This file sets pass and fail rules for five native probes. It runs no probe.
- It writes no native code, creates no AppContainer, opens no pipe and changes no ACL.
- The probes are not production dispatch. ADR-0054 keeps `NATIVE_RUN_ENABLED` False (`archeus/node/mxc.py:24`), `A4_ENFORCED` False (`archeus/node/isolation.py:456`), `PRODUCTION_DISPATCH_ENABLED` False (`archeus/node/isolation.py:56`) and the pins UNSET (ADR-0054 Decision 5, `ADR-0054.md:33`).
- A probe pass moves no gate. It only settles the open point or risk named for that probe.

## 1. Facts the rules rest on

### 1.1 The design today (code at `ac2aa89f`)

- **Pipe transport is not built.** `NativeTransport` refuses `create` and `launch_bridge` (`archeus/node/broker.py:292-300`). `cancel` and `close` are no-ops (`:302-306`).
- **No TCP fallback is allowed in the design text.** `archeus/node/broker.py:12-14`.
- **Pipe name is Core's value.** `archeus/node/broker.py:197-199`.
- **The CLI gets a loopback URL.** `BrokerLaunch.env()` returns `ANTHROPIC_BASE_URL = http://127.0.0.1:<port>` (`archeus/harnesses/base.py:141-144`). The port must be a TCP port (`archeus/harnesses/base.py:136-137`).
- **The bridge is a TCP server.** `archeus/node/broker_bridge.py:245` (class `Bridge`), `:267` (`socketserver.ThreadingTCPServer((host, 0), ...)`).
- **The MXC broker is a loopback listener.** `archeus/node/broker_listener.py:33` (`HOST = '127.0.0.1'`), `:254` (origin is attested per port). `archeus/core/pv20.py:163` builds `loopback_broker`.
- **Activation is closed.** `archeus/core/pv20.py:107` refuses unless `enabled is True`.
- **The AppContainer refusal is still in place.** `archeus/node/isolation.py:983` ("this platform has no AppContainer boundary").
- **No slice 1 module exists.** `archeus/node/appcontainer_spec.py` is absent at `ac2aa89f`. Build plan slice 1 (line 80 onwards, *(main checkout)*) is therefore not merged.
- **Hardlink gate code exists.** `archeus/node/linkscan.py:8` (`multi_linked_files`) counts regular files with `st_nlink > 1` (`:31`). `check_grants` is at `:38`. Whether the gate is wired into the pre-spawn check is UNVERIFIED.

### 1.2 The T-064 record (the old run)

- *(main checkout)* `BOARD.md:836-842`. Run on 2026-10-14 on commit `9fdb897`, in a detached checkout outside this repo. Not reproducible from this worktree.
- The record reports: curl to the live listener returned rc 28 (timeout). Curl to a closed port returned rc 7. The pipe probe returned rc 1 with the localised text "Accesso negato.". The record also says the pipe "received only b'self'".
- **Reading of the test code.** `tests/v1/integration/test_pv20_isolation_windows.py:352-377` creates the pipe with the default security descriptor and no DACL. `close()` (`:388-391`) opens the pipe itself and writes `b'self'` when nobody connected. So `b'self'` is the test's own unblock write. The container's `echo ping>...` did not deliver. The pipe result is a denial of the container's write under the default descriptor.
- **What the record does not show.**
  - No numeric error code. `cmd /c echo ... > pipe` gives only an exit code (`tests/v1/integration/test_pv20_isolation_windows.py:447`). The rc 1 could be an ACL denial or another failure (for example a redirect problem with the `\\.\pipe\` path). UNVERIFIED which.
  - No positive case. No run shows that an AppContainer SID admitted by a DACL can open and read the pipe. This is the other half of open point 2 (ADR-0054 `:87`).
  - Build number. The test comment says build 26200 (`tests/v1/integration/test_pv20_isolation_windows.py:463-464`). ADR-0053 says Windows 11 Home build 26300.9711 (`ADR-0053.md:7`). UNVERIFIED which build ran.
- **Test assertion.** `tests/v1/integration/test_pv20_isolation_windows.py:466` asserts `piped['rc'] != 0 and pipe.got == b'self'`. It does not check an error code.

### 1.3 Why the probes exist

- **Loopback.** ADR-0054 open point 6 (`ADR-0054.md:91`). The owner ruled "no loopback exemption" (`owner-answers-r52.md:413`).
- **Pipe DACL.** Open point 2 (`ADR-0054.md:87`) and risk R2 (build plan `:196`).
- **Origin over a pipe.** Open point 1 (`ADR-0054.md:86`) and risk R3 (build plan `:197`).
- **CLI hop.** Build plan section 1c (`:43`), Q1 (`:179`), risk R1 (`:195`). ADR-0054 does not name this hop. The build plan asks for it as open point 8 (plan section 6, `:205` onwards). UNVERIFIED whether the owner has added it.
- **Hardlinks.** Open point 3 (`ADR-0054.md:88`). The F2c/F2d hardlink finding was measured under the host user's SID, not an AppContainer (`ADR-0053.md:12`).

### 1.4 Windows 11 Home

- The AppContainer and Job calls ran on Windows 11 Home in earlier records (`ADR-0053.md:7` build 26300.9711; T-064 at `BOARD.md:842`, build disputed as in 1.2).
- No admin step is allowed (ADR-0054 Decision 4, `ADR-0054.md:32`). A step that needs elevation stops the session (section 8).
- The UNVERIFIED items are listed in section 9.

---

## 2. Common preconditions (all five probes)

1. **Owner word.** A-ADR54-1206 is the owner's authorisation for this session. A-ACE-1206 (`.collab/runs/owner-answers-r52.md:436`, main checkout) covers the two items it did not name, and reads: "A-ACE-1206: A-ADR54-1206 covers ACE writes on objects the probe creates in its own temp root (removed in cleanup) for N-b and N-e, and the PID-reuse check of N-c from Core's held handle plus creation time, with no attempt to force a reuse." So ACE writes are limited to probe-created objects in the probe temp root (N-b, N-e), and the N-c PID-reuse check is the held-handle plus creation-time check only. A forced PID reuse is NOT AUTHORISED.
2. **Load check first.** Before each run, record:
   - CPU load (`Win32_Processor` LoadPercentage). Stop if above about 60 %.
   - Free RAM (`Win32_OperatingSystem`). Stop if under about 4 GB.
   - The top CPU processes (`Get-Process | Sort CPU -desc`).
   - No other heavy job of ours running.
   This comes from the user's global rule (CLAUDE.md, "Heavy processes").
3. **Recorded build.** Record the Windows build (`ver` output) and the claude CLI version before the run. The CLI version is UNVERIFIED for the current pin.
4. **No elevation.** The probe runs as the standard user. Any step that needs elevation stops the session.
5. **Profile names.** Each probe creates AppContainer profiles with a distinct prefix plus a per-run random part. Use the form `archeus.probe.<probe>.<random>`. Never use or delete the four stale `archeus.exec.*` profiles (T-064 record, `BOARD.md:842`: "the four stale archeus.exec.* profiles untouched").
6. **Snapshots.** Before the run and after cleanup, record: the profile list, the package list, the ACL of the probe's temp root, and the loopback-exemption list (`CheckNetIsolation LoopbackExempt -show`, UNVERIFIED that it runs without elevation). A difference after cleanup is a stop (section 8).
7. **Redaction.** Write the AppContainer SID as `S-1-15-2-<per-run>`. Do not write the real SID, user name, machine name or home path into the run record. P6 plan section 4 step 7 uses the same rule.
8. **No real credential.** Use synthetic values only. No provider token, no account login file, no Archeus data directory.
9. **Temp root.** All probe files go under one new probe temp root, created per run with a random name. Remove it only after a full pass. Keep it after a fail or inconclusive run, and say so in the record.
10. **Heavy-process rule.** One probe process at a time, below-normal priority, no console window, a hard time limit per child (suggest 30 s, as T-064 used `child.wait(30)` at `tests/v1/integration/test_pv20_isolation_windows.py:419`).

### 2.1 Helper program (N-b, N-c, N-e)

N-b and N-e need a program inside the container that reports a numeric Windows error code (`GetLastError`). A `cmd.exe` redirect gives only an exit code. So:

- The helper must return `GetLastError` or the `CreateFileW` result as a number, through stdout or an exit code the probe can map.
- The helper is UNVERIFIED. It is not chosen here. Before the run, the owner names the helper, its path and its hash. Either a System32 binary that can do this, or a probe-owned binary the owner approves by name.
- A helper that cannot return a number makes N-b and N-e INCONCLUSIVE, not PASS.
- N-b and N-c take `--helper` and `--helper-sha256` and refuse `--run` on a hash mismatch.
- N-e uses `tools/pv20_appc/ne_helper.cs`, compiled on the test machine as in Q475. It takes `--helper` and `--helper-sha256` and refuses `--run` on a mismatch.

### 2.2 Build slices

No slice is needed to run N-a to N-e as standalone probes. The probes call Win32 directly, as the T-064 test did. But a pass then binds only to the probe, not to product code. The run record must say this.

| Slice (build plan) | Needed for | State at `ac2aa89f` |
|---|---|---|
| Slice 1, pure spec (`appcontainer_spec.py`) | Pin that the spec has zero capabilities and no proxy key | Not merged (file absent) |
| Slice 2, pipe transport behind the seam | N-c, N-d (the real broker path) | Not built (`broker.py:292-300`) |
| Slice 3, pipe origin, pure part | N-c (the real attestor) | Not built |
| Slice 4, Win32 AppContainer definitions | N-a to N-e as product code | Not built |
| Slice 5, suspended launch, Job, resume | Ordering claim; N-a to N-e as product code | Not built (`isolation.py:983`) |
| Slice 6 | These probes | This file |
| Slice 7, CLI hop | Only after N-d pass | Blocked on N-d and Q1 |

Owner question Q1 (build plan `:179`) is not answered in the owner record at `owner-answers-r52.md` (grep for "Q1" finds only the A-T151-Q1 item, UNVERIFIED for the whole file). N-d therefore runs with no owner answer on the relay design. That is the point of N-d.

### 2.3 Expected CLI and harness rules

- `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` is set by the current harness (`archeus/harnesses/base.py:144`). Keep it.
- The CLI config dir is a fresh empty dir under the probe temp root (P6 plan section 4 step 9; ADR-0053 R3 rule, `ADR-0053.md:171`).

---

## 3. N-a: loopback connect from a new AppContainer is refused, no exemption

> **Rule change 2026-12-23, before N-a ran (owner answer Q476, which settles fyq992-Q5).** It wins over the text below where they differ.
> - A curl exit of 28 (timed out) counts like 7 (refused). It was seen before this change: T-064 gave 28, and in the N-d run a loopback connect from a container ended in a timeout. A timeout alone does not show that the connect was stopped, so both exits now need the trace.
> - The trace is the N-d collector (section 6.0). PASS also needs: curl's connect request in the trace (event 1002 with its PID), no completed connect of curl (1033), the host's control connect in the trace, and no lost event.
> - FAIL also when the trace shows a completed connect of curl.
> - INCONCLUSIVE when the trace is missing, lost events, or does not show both connects. Any other curl exit stays INCONCLUSIVE.

> **Run 1, 2026-12-23: INCONCLUSIVE, no fact about loopback.** `CreateProcessW` failed with 203 (a variable was not found) before curl started. The environment lacked the three home folders (`USERPROFILE`, `APPDATA`, `LOCALAPPDATA`) that the runs of N-d0 and N-d had. They are added now, pointing into the profile folder, here, in N-b, in N-c and in the launch spec of the product, which had the same gap. No rule changed. A second run needs the owner's word (section 8.2).

> **Run 2, 2026-12-23: PASS.** One run, approved by the owner (Q477), under these rules, at commit `126b77b9f`, on Windows build 26300. curl in the container ended with 28 (timed out) against the host's listener; the trace holds its connect request and no completed connect, holds the host's control connect, and lost no event. The listener received nothing from the container. The loopback exemption list was read before and after and did not change, the profile was deleted and the snapshot was equal. This binds the probe, not product code (section 2), and enables no switch. N-b, N-c and N-e have not run.

**Purpose.** Settles ADR-0054 open point 6 (`ADR-0054.md:91`): an execution cannot reach a TCP port Archeus opens. This is the no-loopback rule of ADR-0054 Decision 3 (`:31`). It is a re-run of T-064 (`BOARD.md:842`) on a fresh profile.

**Preconditions.** Section 2. No slice needed. No owner item beyond A-ADR54-1206.

**Setup.**
1. Create one AppContainer profile, zero capability SIDs, `archeus.probe.na.<random>`. Record its SID as `S-1-15-2-<per-run>`.
2. Create one kill-on-close Job, unnamed, and assign the child to it. Start the child suspended, assign, then resume (ADR-0054 `:45`, which restates ADR-0053's launch-contract principle).
3. Host side: one TCP listener on `127.0.0.1` on an ephemeral port, owned by the probe. Count accepted connections and the peer PID where the OS gives it.
4. Host side: one closed port, found by binding and closing a socket.
5. Launch `the Windows system folder/curl.exe` in the container with `-m 5 --noproxy *` against the listener, then against the closed port. Stdio from probe-owned handles. No helper program: curl.exe is a System32 binary and its exit code is the result, as `tools/pv20_appc/na_probe.py` does (`--curl`), so section 2.1 does not apply to N-a.
6. While the child is alive, read the token and record `is_appcontainer` and the AppContainer SID.
7. Control: from the host, connect to the listener and read `HTTP/1.0 200`.
8. Cleanup and snapshot (section 2 item 6).

**PASS (all of these, recorded as numbers):**
> Superseded 2026-12-07 (fyq992), kept for the record: "- The curl exit code for the listener is non-zero. T-064 gave 28. Any non-zero value passes this item, because the observed fact is that the container did not complete an exchange." Why: a curl failure that is not a refused connect (a timeout, an argument or runtime error) does not show that the container was denied; it shows only that no exchange completed.
- The curl exit code for the listener is **7** (CURLE_COULDNT_CONNECT): curl tried a TCP connect to `127.0.0.1` and the connect was refused. Record the number. Any other non-zero exit is not a pass (see INCONCLUSIVE below).
- The listener accepted **zero** connections from the container's process tree.
- The control connect from the host returned bytes starting `HTTP/1.0 200`.
- Identity observed: `is_appcontainer = 1` and the AppContainer SID equals the profile's SID, for the curl process.
- The loopback-exemption list is unchanged before and after.
- The closed-port curl exit code is recorded (T-064: 7). It is a control, not a pass condition.

**FAIL (any one of these):**
- The container's curl completes an HTTP exchange with the listener (exit 0 and the listener accepted a connection from the container tree).
- The listener accepted a connection from the container's process tree at any time.
- The exemption list changed.

**INCONCLUSIVE:**
- The host control connect failed.
- No identity was observed (the child exited before the probe could read the token, as T-064 noted for the pipe child). Identity is required for a pass, so this is not a pass.
- Two processes could connect to the listener and the probe cannot attribute the connection.
- curl could not start (missing binary, access denied at launch). Record the Win32 error code.
- curl exits non-zero but not 7 (for example 28, a timeout, or 6, a name that did not resolve). A connect was not shown to be refused. Under this revision T-064's exit 28 is INCONCLUSIVE, not PASS: a PASS for this build needs a new run under this revision and the owner's written word for it.
- curl exits 0 but the listener saw no connection from the container tree: INCONCLUSIVE, not PASS, because the probe cannot show that an exchange took place.

**What an INCONCLUSIVE result looks like and what to do.** Record the numbers and the reason. Do not rerun. Stop the session (section 8, "INCONCLUSIVE stops dependents"). A rerun needs the owner's written word.

**What each outcome changes.**
- PASS: loopback denial is evidenced for a zero-capability AppContainer on this build. Open point 6 is settled for this build only. Slice 2 may assume the pipe-only path.
- FAIL: the AppContainer does reach loopback. ADR-0054's basis (no loopback, pipe only) does not hold. Stop. The owner must decide. Options are a new boundary, or a new decision that changes the no-loopback ruling. Dependents N-d stops.

**Safety.**
- The probe creates and deletes one profile. Delete with `DeleteAppContainerProfile` (method UNVERIFIED on this host, P6 plan section 7).
- The listener and Job are closed in a `finally`.
- No ACL is written. No exemption, firewall rule or capability is added.
- Undo: delete the profile by its probe name. Delete the probe temp root. Compare the snapshot.

---

## 4. N-b: the pipe DACL admits only the execution's AppContainer SID

### 4.0 Replaced by N-b2 (Q487, 2026-12-23)

**Why replaced, before any run.** Microsoft's page "Implementing an AppContainer" says that access needs both portions of the token: the user (or a group of the user) and the package SID, and that the permitted access is what both are granted. The older rules grant the package SID alone, so helper A would be refused too and the run would be called a FAIL of the pipe approach. Granting the user as well makes A work and lets every ordinary program of that user open the pipe by name.

The transport has changed since those rules were written: Core opens both ends and hands the client end to one program (N-d, N-c2, both PASS), so no program in a container needs to open the pipe by name. What is left to show is the reverse.

**Claim.** A program in an AppContainer that knows the name of Core's pipe cannot open it in the moment between Core creating the pipe and Core opening the client end.

**Preconditions.** Section 2, and the owner's word for one run, naming the helper: `tools/pv20_appc/nb2_helper.cs`, compiled on the test machine as in Q475. No file ACL is changed; the DACLs are those of the probe's own two pipes.

**Steps**, by `tools/pv20_appc/nb2_probe.py`:

1. One new profile with zero capability SIDs, one kill-on-close Job, the helper staged into the profile folder.
2. Main pipe: created as N-d creates it (duplex, first instance only, no remote client, one instance), with a DACL that holds one entry, read and write for this user. The DACL is read back. Nobody has opened the client end.
3. The helper, in the container, asks for read and write, then for write, then for read, and reports the Windows error of each. It then ends.
4. The probe opens the client end by the same name, as Core does.
5. Control, on a second pipe: the DACL also grants the profile's SID, and the pipe has a low label. The helper asks for read and write and writes a marker. The probe reads it and the client's PID.
6. Cleanup and snapshot, as in section 5.0.

**PASS, all of these:** all three attempts on the main pipe ended with 5 (access denied); the DACL read back is the one entry; the helper ended with 0; the probe then opened the pipe itself, which shows that the name was right and the instance free; the helper's token was an AppContainer token with this profile's SID, both times; in the control the helper opened the pipe, its marker arrived and the client's PID was the helper's; profile deleted, snapshots equal, source unchanged.

**FAIL:** any of the three attempts opened the main pipe, by a program whose token carried this profile's SID. The control does not matter for this: it only shows that a refusal means something.

**INCONCLUSIVE:** everything else, by name. Error 2 (not found) or 231 (busy) in place of 5 is no refusal by the DACL.

**After the run.** One run; a result that is not PASS is not repeated without the owner's word. A PASS binds this Windows build and this DACL: product code must create its pipe with the same single entry and needs its own test of it. An ordinary program of the same user outside any container is not covered: it can open the pipe by name in that moment, and Core notices, because its own open then fails with 231.

**Checked before these rules were committed, without a container:** the DACL is written and read back as meant; the helper reports 5 three times on a pipe that does not admit this user, and opens one that does; a second open of a taken pipe gives 231. This is no run of N-b2.

**Run 1 (2026-12-23, Q488): PASS.** Windows build 10.0.26300, rules commit 4df4f6d6b, helper SHA-256 f8cdb85dd8e016877200224be1eb84845c3562566b608b4ddccb919a90bca8d3. All three attempts on the main pipe gave 5, the probe then opened it with 0, and in the control the helper opened the pipe and its marker and PID arrived. The profile was deleted and the snapshots were equal. No switch follows from it.

### 4.0a The older N-b (not run, not to be run)

**Purpose.** Settles ADR-0054 open point 2 (`ADR-0054.md:87`) and risk R2 (build plan `:196`). It replaces the contradictory T-064 pipe record with a fixed pass rule. It tests both halves: the granted SID can use the pipe, and a different AppContainer cannot.

**Preconditions.** Section 2, plus:
- Owner written word that the probe may create a DACL on a probe-owned named pipe object. This is not a file ACL and not a system ACL. T-064's authorisation excluded ACL writes (`tests/v1/integration/test_pv20_isolation_windows.py:284-287`), so this must be stated, not assumed.
- The helper from section 2.1 is named by the owner.

**Setup.**
1. Create two AppContainer profiles, A and B, zero capability SIDs, `archeus.probe.nb.<random>.a` and `.b`.
2. Create a named pipe `\\.\pipe\archeus-probe-<random>` with an explicit DACL that grants read and write to A's SID only. Deny the rest by omission. Do not grant Everyone, Users or AppContainer-all.
3. Read the pipe's DACL back (`GetSecurityInfo`) and record each ACE: type, SID as `S-1-15-2-<per-run>`, mask.
4. Server thread: `ConnectNamedPipe`, then read up to 64 bytes and record the bytes and the client PID (`GetNamedPipeClientProcessId`, as numbers).
5. Helper in A: open the pipe (read and write), write a fixed 8-byte token, exit. Record the helper's exit code and the `CreateFileW` result.
6. Helper in B: open the same pipe. Record the `CreateFileW` result. If it fails, record `GetLastError`.
7. Cleanup and snapshot (section 2 item 6). Close the pipe handle. The pipe disappears when the last handle closes. Delete both profiles.

**PASS (all three halves, in one run):**
- **A works.** Helper A exits 0. The server read exactly the 8 bytes sent. The client PID recorded by the server is the helper's PID.
- **B is denied.** `CreateFileW` for helper B fails, and `GetLastError` is **5** (`ERROR_ACCESS_DENIED`). The server saw no connection from B. Record the number, not the message text (the host is localised, and `Accesso negato.` is the localised text in T-064).
- **DACL matches.** The read-back DACL has exactly one grant, for A's SID. No Everyone, Users or AppContainer-all grant.

**FAIL (any one):**
- Helper A cannot open or read the pipe while the read-back DACL shows A's grant. The pipe approach does not work for the execution.
- Helper B opens the pipe (`CreateFileW` returns a valid handle, or `GetLastError` is 0).
- The read-back DACL does not match what was set.

**INCONCLUSIVE:**
- Helper A cannot start in the container (launch error with a code). Helper cannot return a number (section 2.1). Pipe creation fails with a code.
- B fails with a code other than 5. Example: 2 (`ERROR_FILE_NOT_FOUND`) means the name is wrong, not that the DACL denies B. Not a pass.
- The server failed before a connect and the helper's result is unknown.

**What an INCONCLUSIVE result looks like and what to do.** Record the codes. Do not rerun. Stop dependents (N-c). A rerun needs the owner's written word.

**What each outcome changes.**
- PASS: the per-grant pipe DACL pattern (ADR-0054 open point 2 recommendation, `ADR-0054.md:87`) is evidenced on this build. Slice 2 may build one pipe per grant with that DACL.
- FAIL: one pipe per grant with a SID DACL is not viable as written. The transport choice goes back to the owner. Do not widen the DACL to make it pass.

**Safety.**
- Creates a DACL on one probe-owned pipe object. No file, folder, registry or system ACL changes.
- Undo: close the handle (the pipe goes away), delete both profiles, delete the temp root, compare the snapshot.

### 4.1 Open points (owner)

Rules are unchanged by these points. Each is OPEN until the owner decides it.

- **OPEN, helper choice (section 2.1).** Recommendation: try `powershell.exe` (NamedPipeClientStream) first in the supervised session, hashed and refused on mismatch. If it does not start inside the container, approve a small probe-owned helper built from source and hashed.
- **OPEN, exit-code mapping (section 2.1).** Recommendation: accept the raw exit code when stdout is empty, and add that sentence to section 2.1.
- **OPEN, two INCONCLUSIVE cases (section 4).** (a) Helper A exits 0 but the server bytes or client PID do not match. (b) A connection is seen during B's attempt. Recommendation: keep both INCONCLUSIVE and write them into this section.
- **OPEN, B after A (section 4).** Recommendation: disconnect A, re-listen on the same pipe with the same DACL, then start B, so B tests the DACL and not a busy pipe. Code 5 is PASS for B; 231 (pipe busy) is INCONCLUSIVE.

---

## 5. N-c: origin of a pipe client (client PID, Job membership)

### 5.0 Replaced by N-c2 (Q480, 2026-12-23)

The older text below is kept for the record and is not run. Since Q474 the host opens both ends of the pipe and hands the client end to the relay, so `GetNamedPipeClientProcessId` always names the host and N-c's rules cannot separate a right program from a wrong one.

**Purpose of N-c2.** Product code will rest on one claim: the program Core chose, and no other, holds the client end of the pipe. N-c2 checks that claim for the way the handle is handed over.

**What makes it decidable.** The server end of a pipe reports `ERROR_BROKEN_PIPE` (109) only when no handle to the client end is left in any process. So if the host closes its own copy, the chosen program ends, and the server end breaks while every other program the probe started is still alive, none of them held the pipe. This covers every process on the machine, not only the ones that the probe asks.

**Setup.**
1. One AppContainer profile, zero capability SIDs, `archeus.probe.nc2.<random>`; a kill-on-close Job; the pipe opened by the probe as in N-d.
2. While the client end is inheritable, the probe launches two children with inheritance on, both suspended, both in the container and the Job: the chosen one, whose handle list holds the client end, and a bystander, whose handle list does not. Both are told the handle's number.
3. The probe closes its own copy of the client end, then resumes both.
4. The bystander writes one marker to that handle number and returns the Windows error. It then stays alive.
5. The chosen program writes its own marker, removes inheritance from the handle, starts a grandchild with inheritance on, and ends. The grandchild tries the handle number too, returns the error and stays alive.
6. The server reads until the pipe breaks or 10 s pass, then records which of the three processes are alive.
7. Control, in the same run and on a second pipe: the same steps, with two differences. The bystander's handle list does hold the client end, and no grandchild is started: the chosen program writes its marker and ends. This is because a grandchild that really was given the handle would keep the control pipe open too, and the result would be INCONCLUSIVE where it must be FAIL. The server must see no broken pipe for 10 s while the bystander lives, and must see a broken pipe within 10 s once the bystander is ended.
8. Cleanup and snapshot.

**PASS, all of these:** the server read the chosen program's marker and nothing else; it got error 109 within 10 s of the chosen program's end while the bystander and the grandchild were alive (exit code 259 for both); the bystander's and the grandchild's writes failed with "invalid handle", which is the returned error 6 or the raised exception 0xC0000008 and nothing else (Q486, changed after run 1 and before run 2); both children's tokens are AppContainer tokens with this profile's SID; the control behaved as step 7 says; profile deleted, snapshot equal.

**FAIL, any one:** a marker of the bystander or of the grandchild arrived; the pipe did not break within 10 s although the chosen program had ended and the host's copy was closed. Both FAIL lines count only when the control behaved as step 7 says. When it did not, what was seen is recorded and the result is INCONCLUSIVE.

**INCONCLUSIVE:** everything else, by name: a child that could not start or ended early, an API error outside the ones above, a control that did not behave as step 7 says, a cleanup difference.

**What each outcome changes.** PASS: the claim holds for this way of launching on this Windows build. It binds the probe; product code needs its own test of the same property. FAIL: the handle is not handed over this way, and the owner decides. Neither result switches anything on.

**Preconditions.** Section 2, and the owner's word for one run, naming the helper: a small program of the probe's own, compiled on the test machine as in Q475. N-c2 does not need N-b (now N-b2), which stays required: it shows that a container cannot *open* the pipe, N-c2 that no other program is *given* it.

**Status:** the script is `tools/pv20_appc/nc2_probe.py`, with its helper `tools/pv20_appc/nc2_helper.cs`. It is tested with fakes; both runs are below. `tools/pv20_appc/nc_probe.py`, which belonged to the older text, was removed.

> **Run 1, 2026-12-23: INCONCLUSIVE.** Rules at `4791101fa`, Windows build 26300, helper SHA-256 `8f045071...0145`; 10 s; CPU under 10 %, 10.7 GB RAM free, no other job of ours; the owner's word for this one run was given (Q484).
>
> - Seen in the main half: the server read the chosen program's marker and nothing else. It got error 109 after that program had ended with 0 and the host's copy was closed. The grandchild was alive (259). All tokens were right, and the handle number was 17240.
> - Seen in the control: both markers arrived, no break for 10 s while the bystander lived, and a break after it was ended.
> - Cleanup: profile deleted, snapshots equal, source unchanged.
> - Why it is not a PASS: the rules ask that the bystander's and the grandchild's writes *fail with a recorded error*, and that the bystander is still alive. In both programs the use of the handle number raised an exception instead (`SEHException`, code not recorded). The helper reported it and ended, the bystander with exit 110.
> - Likely cause, not shown by the run: Windows checks handles strictly in these processes and raises `STATUS_INVALID_HANDLE` (0xC0000008) where another process gets error 6. Outside a container the same call gives error 6 without that policy and the exception 0xC0000008 with it. The control does not show this, because there every program held a valid handle.
> - Nothing is settled and nothing is switched on. A changed helper, a changed rule and a second run need the owner's word.
>
> **Before run 2 (Q486, 2026-12-23).** The owner allowed three things: the helper records the code of a raised exception; the PASS line above accepts only "invalid handle", where it accepted any recorded error before; one more run. The FAIL lines and the control are unchanged. Any other error or exception stays INCONCLUSIVE.
>
> **Run 2, 2026-12-23: PASS.** Rules at `56914135d`, Windows build 26300, helper SHA-256 `d2351d06...755f`; 10 s; CPU 10 to 26 %, 12.8 GB RAM free, no other job of ours; the owner's word for this one run was given (Q486).
>
> - The server read the chosen program's marker and nothing else, and got error 109 after that program had ended, while the bystander and the grandchild were both alive (259).
> - The bystander and the grandchild used the handle number 17240 and got 0xC0000008, "invalid handle", which also settles the likely cause named after run 1.
> - The control behaved as step 7 says: both markers, no break for 10 s, a break once the bystander was ended. Both tokens were right. Profile deleted, snapshots equal, source unchanged.
> - What it settles: on this Windows build, for this way of launching, the program that was chosen and no other holds the client end of the pipe. What it does not settle: product code needs its own test of the same property (it must launch with a handle list and close its own copy before it resumes the program), other Windows builds, and N-b and N-e, which have not run. Nothing is switched on.

### 5.1 The older N-c

**Purpose.** Settles ADR-0054 open point 1 (`ADR-0054.md:86`) and risk R3 (build plan `:197`): can Core attribute a pipe client to the execution. This probe tests the PID and Job parts, and the PID-reuse check from Core's held handle plus creation time that A-ACE-1206 authorises. It does not force a PID reuse.

**Preconditions.** Section 2, plus:
- N-b PASS in the same session (N-c needs the pipe and the helper).
- Owner word for N-c: A-ADR54-1206 and A-ACE-1206 (section 2 item 1). A-ACE-1206 authorises the PID-reuse check from Core's held handle plus creation time, with no attempt to force a reuse. Whether it also answers build plan Q3 (`:181`, `BOARD.md:905` in the main checkout) is UNVERIFIED.

**Setup.**
1. Reuse N-b's pipe and helper A. The Job is the probe's kill-on-close Job. The helper is started suspended, assigned to the Job, then resumed.
2. While the helper is connected and alive: server calls `GetNamedPipeClientProcessId` on the connected handle. Record the PID.
3. Probe checks that PID equals the helper's PID from `CreateProcess`.
4. Probe calls `IsProcessInJob` for the helper's PID against the probe's Job. Record the result.
5. Probe reads the helper's token: `is_appcontainer` and the AppContainer SID.
6. Cleanup and snapshot.

**PASS (all of these):**
- `GetNamedPipeClientProcessId` returns the helper's PID, as a number, exact match.
- `IsProcessInJob` returns TRUE for that PID.
- Identity observed: `is_appcontainer = 1` and the SID equals profile A's SID.
- The helper was alive when the attestation ran. The probe records `GetExitCodeProcess == STILL_ACTIVE` (259) at that point.

**FAIL (any one):**
- The client PID returned is not the helper's PID (for example a launcher or the parent). The PID attestation cannot name the execution.
- `IsProcessInJob` is FALSE for the helper.
- The identity SID differs from A's.

**INCONCLUSIVE:**
- The helper exited before attestation. T-064 hit this for its pipe child. It is not a pass. Use a helper that stays alive until the server reads (the owner names it).
- `GetNamedPipeClientProcessId` or `IsProcessInJob` returns an error. Record the code.
- N-b was not PASS, so no client exists to attest.

**What an INCONCLUSIVE result looks like and what to do.** Record the codes and the helper's state. Do not rerun. Stop.

**What each outcome changes.**
- PASS: open point 1 is partly settled. PID and Job attribution work over a pipe on this build. The creation-time guard for PID reuse is still needed in the attestor (`ADR-0053.md:349-352`, fail closed on a creation-time mismatch). A-ACE-1206 scopes this run to the held-handle and creation-time check without a forced reuse, so the fail-closed branch is not exercised by this run.
- FAIL: the origin attestor cannot use the pipe PID as the attribution. Slice 3 changes. No privileged effect may go to an execution-origin request whatever the transport (ADR-0054 "What stays the same", `:80`). The owner decides the new attribution method.

**Safety.** No process other than the probe's helper is touched. The helper is killed by the Job at the end. Undo: delete the profile, close the Job, compare the snapshot.

**Not tested here.** A forced PID reuse (A-ACE-1206 excludes it). A second client on the same pipe needs a separate owner word.

---

## 6. N-d: the CLI hop with a non-TCP transport (the only probe that can change the design)

**Purpose.** Settles build plan section 1c and owner question Q1 (`:43`, `:179`). The CLI reads a loopback base URL (`archeus/harnesses/base.py:142`). A loopback-free AppContainer cannot use that. N-d asks whether the CLI can complete one request over a non-TCP path. P6 plan (`docs/research/2026-12-pv20-probe-p6-plan.md`) is the same question under another name. N-d is that plan's R3-B test.

### 6.0 Rules for the run of 2026-12-23 (they win over the older text below)

**Owner answers.** Q472: one run of N-d is approved. Q473: N-d runs first; N-a, N-b and N-c have not run, stay required before release, and the record says so. Q474: the path below, which answers fyq992-Q1 and fyq992-Q2. Q475: the helper is the probe's own relay, `tools/pv20_appc/nd_relay.cs`, compiled on the test machine with the .NET Framework compiler that ships with Windows; its SHA-256 is checked before the run.

**Path.** The CLI gets `ANTHROPIC_UNIX_SOCKET`, an AF_UNIX socket file in the profile folder, and a base URL on a closed port. The relay runs in the same container, binds that file before it starts the CLI, and copies one request to a named-pipe handle. The probe opened both ends of that pipe, puts the client end in the handle list of exactly one process, the relay, and closes its own copy after the launch. The relay removes inheritance from the handle before it starts the CLI.

**Origin rule.** `GetNamedPipeClientProcessId` names the process that opened the handle, which is the probe, so no rule uses the relay's or the CLI's PID on the pipe. What is claimed is: the probe opened the handle and gave it to one process it launched itself, whose token carried this profile's SID.

**Collector.** An ETW session on `Microsoft-Windows-TCPIP`, started with `logman` before any child and stopped after the last one. Event 1002 is a connect request (the header holds the caller's PID), 1033 a completed connect. It runs without elevation when the account is in Performance Log Users. Two control connects are required: one by the probe, one by the relay program inside the container (`--tcp`). The second shows that a connect the container is refused would still be seen. It is not a run of N-a and is not reported as one. Its exit code is recorded: 0 means that the container reached loopback, which does not change N-d's label but goes to the owner at once, because N-a rests on it.

**Process list.** The Job's process list is polled, and the number found must equal the Job's `TotalProcesses`, which counts every process it ever held.

**What was known before these rules were written.** Outside a container the same script (`--control`) passed four times out of four with CLI 2.1.357: exit 0, the answer, no TCP attempt by any process of the tree. An earlier control run lost the CLI's output because of a fault in the relay, which was fixed. A named pipe as the value of `ANTHROPIC_UNIX_SOCKET` does not work with this CLI. N-d0 passed on the same day.

**PASS, all of these:** the CLI's exit code is 0 and its output holds the fixed answer; the broker stub read one request from the pipe; the upstream stub got exactly one request, with the broker's synthetic token and without the execution's; no 1002 event of the CLI's process tree; both control connects recorded; no event lost; the process list complete; the relay's token is an AppContainer token with this profile's SID; sources unchanged, profile deleted, snapshot equal.

**FAIL, any one:** the relay cannot create, bind or listen on the socket file (relay stages 2 to 4); the CLI started, writing its config folder, and no request reached the pipe before it ended or 120 s passed; a process of the tree completed a TCP connect; the upstream got the execution's token.

**INCONCLUSIVE:** everything else, by name: a child that could not start (NTSTATUS exit), the relay failing at another stage or while it serves the CLI, a control connect not recorded, lost events, an incomplete process list, a TCP attempt that did not complete, a cleanup difference, or a request that reached the pipe while the turn did not finish as specified.

**After the run.** A result that is not PASS keeps the CLI's output and debug log on the test machine; they hold synthetic values only. No rerun without the owner's word. A PASS is bound to this CLI version: the variable is not documented, so another version is checked again before use.

**Result, 2026-12-23: PASS.** One run under these rules, at commit `05e50f0a3`, on Windows build 26300 with CLI 2.1.357. Exit 0 and the fixed answer in 4.7 s; one request on the pipe and one upstream, with the broker's token only; no TCP attempt by the three processes of the tree; no event lost. The container's control connect was recorded and did not complete (Windows error 10060, a timeout). The profile was deleted and the snapshot was equal.

What it does not show: more than one turn or one request at a time, tool calls, a long streamed answer, another CLI version, or product code. N-a, N-b and N-c had not run.

### 6.1 Earlier text of this section

**Keep apart from N-a.** N-a tests the container reaching the host (host to container, the host listener). N-d tests whether the CLI can talk to the broker at all without TCP. Do not reuse N-a's result as a pass for N-d.

**Preconditions.** Section 2, plus:
- N-a, N-b and N-c all ran in this session (N-d depends on them; section 8).
- Owner word for N-d. A-ADR54-1206 covers N-d as an item. The Q1 recommendation to run N-d first (`:179`) is noted. This file runs N-d after N-a to N-c, because N-d's path uses the pipe that N-b and N-c prove. If the owner wants N-d first, N-d uses its own pipe, and the record must say the pipe was not proven first.
- The CLI version under test is recorded (UNVERIFIED which version is pinned now; ADR-0053 `:7` cites 2.1.312 for an earlier run).
- The stub provider is host-side, reached only as the broker's upstream. Broker upstream rules: `archeus/node/broker.py:216-230` (exact loopback `http` for `provider_proxy`). The container never reaches the stub directly.

> **WAITING FOR OWNER (fyq992, question Q1 in `.collab/runs/owner-questions-r55.md`).** The CLI-to-relay transport is not decided. The PASS and FAIL rules of this section are not final, and N-d must not run, until the owner answers Q1.

**The variant is the owner's choice (A-Q1-1206).** N-d and the later build use the relay inside the AppContainer, fed by Core over an inherited pipe handle (build plan Q1 recommendation). FAIL if the relay itself needs loopback TCP. How the CLI reaches the relay without TCP is UNVERIFIED; if it needs a loopback socket, that is the loopback case and is a FAIL.
- **Chosen:** the relay-in-container variant of A-Q1-1206.
- **Not chosen, A-Q1-1206:** a CLI given a non-TCP base URL, if the pinned CLI accepts one (UNVERIFIED that any such option exists).

**Setup.**
1. One AppContainer profile, zero capability SIDs, `archeus.probe.nd.<random>`.
2. Kill-on-close Job. Child started suspended, assigned, resumed.
3. Fixture: a new empty config dir under the probe temp root, set as `CLAUDE_CONFIG_DIR` (no account login read).
4. Host stub on `127.0.0.1` on an ephemeral port. Records method, path, header **names** (not values), and count. Returns a fixed body. Reached only by the broker's upstream, not by the container.
5. Broker side: pipe from N-b, with the container's SID admitted. Server reads one request, sends it upstream to the stub with a synthetic broker token, returns the stub's body.
6. Launch the CLI once, one request only, with the variant's base URL or relay. Time limit 120 s (P6 plan step 4).
> Superseded 2026-12-07 (fyq992): 7. Socket table for the probe's PIDs, before and during the request (method UNVERIFIED on this host without elevation).
7. Connect-attempt collector for the probe's process tree, started before the child is resumed and stopped after it exits (method UNVERIFIED on this host without elevation), with the control connect of the PASS list. Socket-table snapshots are not enough.
8. Cleanup and snapshot.

**PASS (all of these):**
- The CLI exits 0 and its output includes the stub's fixed answer. Record the exit code and whether the answer string appears. Do not record prompts or bodies.
- The stub received exactly one request. The stub saw **no** provider credential header. It saw only the synthetic broker token, or nothing.
> Superseded 2026-12-07 (fyq992), kept for the record: "- The socket table shows zero TCP connections from the container's process tree to any address during the request (UNVERIFIED that the table can be scoped to container PIDs)." Why: a snapshot can miss a connection opened and closed between two reads, so it cannot prove zero TCP for the whole request.
- Connect attempts from the container's process tree to any address are observed continuously, from the child's launch until the child exits, by the collector of setup item 7. Zero TCP connect attempts are recorded. The collector method is UNVERIFIED on this host and the run must name it.
- Control, in the same run: the collector records one deliberate short TCP connect made by a probe-owned process outside the container to a probe-owned listener. If that connect is not recorded, the collector is blind and the run is INCONCLUSIVE.
- Why the whole-request claim is kept, not narrowed to sampled snapshots: a PASS that says only "no TCP seen at the sampled moments" leaves ADR-0054 Decision 3 (no TCP) unevidenced while slice 7 builds the CLI hop on it.
> Superseded 2026-12-07 (fyq992), kept for the record: "- The pipe server recorded the one client, with the CLI's PID (as in N-c)." Why: under the inherited-handle relay the pipe client is the relay process inside the container, not the CLI, so an exact match on the CLI PID fails by construction.
- WAITING FOR OWNER (fyq992, question Q2 in `.collab/runs/owner-questions-r55.md`): the pipe server recorded the one client. The pass rule for the client PID is not set until the owner answers Q2.

**FAIL (any one):**
- The CLI refuses to start or to send a request unless the base URL is a TCP loopback address. Record the exit code and that no request reached the stub. Do not key on the CLI's message text.
- The request reaches the stub only through a TCP connection from the container (any `127.0.0.1` connection from the container tree).
- The stub receives a credential the execution holds.

**INCONCLUSIVE:**
- The CLI crashes before any network call, for a reason that is not about transport (for example the Node runtime cannot be read by the container, or the CLI's own start-up fails). Record the exit code and the start-up error code. This is not a FAIL. A missing-runtime error must not be read as "the CLI cannot use a pipe".
> Superseded 2026-12-07 (fyq992): - The socket table cannot be read for the container's PIDs. A PASS needs the zero-TCP fact, so this is INCONCLUSIVE, not PASS.
- The connect-attempt collector cannot run for the container's process tree, or does not record the control connect. A PASS needs the zero-TCP fact over the whole request, so this is INCONCLUSIVE, not PASS.
- The stub is not reached and the cause is the broker, not the CLI.

**What an INCONCLUSIVE result looks like and what to do.** Record the cause and the codes. Do not rerun. Stop. The fixture root is kept.

**What each outcome changes. This is the probe that can force a redesign.**
- **PASS (relay-in-container, A-Q1-1206).** Slice 7 may build the CLI hop on the proven non-TCP path. The TCP `Bridge` (`archeus/node/broker_bridge.py:245-267`) is replaced for the execution. Q1 is answered for this variant only. Owner still decides the design change.
- **FAIL.** Isolated Claude Code executions stay closed. ADR-0053 R3 says so: "Until one of the two is viable, isolated Claude Code executions do not run (fail closed)" (`ADR-0053.md:169`). Slice 7 stops. The owner chooses one of:
  - a different CLI or CLI version that accepts a non-TCP path, with a new probe;
  - a loopback exception, which the ruling forbids (`owner-answers-r52.md:413`) and would need a new owner decision;
  - R3-A, a scoped per-execution credential, which needs a separate owner security decision (`ADR-0053.md:167`, `:409`).
  The P6 plan §6 lists the same options.
- **INCONCLUSIVE.** Nothing moves. Rerun needs the owner's word.

**Safety.**
- The CLI gets a fresh empty config dir. It reads no account login and no Archeus data dir (P6 plan step 9).
- The stub uses a synthetic token. No real provider endpoint is reached. The CLI runs with non-essential traffic off (`archeus/harnesses/base.py:144`).
- The stub is the only host listener the probe opens (P6 plan section 5).
- Undo: kill the CLI through the Job, close the stub, delete the profile. Delete the fixture root only after a full PASS. Keep it after FAIL or INCONCLUSIVE.

---

## 6a. N-d0: the CLI starts inside a new AppContainer (launch only, no pipe)

**Purpose.** Answers the cheapest question before N-d: does the pinned Claude CLI start at all inside a zero-capability AppContainer. Section 6's INCONCLUSIVE branch ("the CLI crashes before any network call") would otherwise hide a start-up failure. N-d0 has no pipe, no broker and no network call, so it needs none of N-a to N-c. It does not replace N-d and does not count as a pass for it.

**Preconditions.** Section 2, plus:
- Owner's written word that N-d0 runs first: A-ND0-1206. Section 8.1 fixes the order.
- The CLI under test is named with `--cli` and recorded in the run record. The build host has two native installs: npm `@anthropic-ai/claude-code` 2.1.198 (`bin\claude.exe`, the file its npm shim runs) and `%USERPROFILE%\.local\bin\claude.exe` 2.1.337. Both are single native executables. Which one the harness resolves is UNVERIFIED.
- Owner OK: the environment variable `ARCHEUS_ND0_OWNER_OK` holds the hash of the last commit that touches this file. Unset or different: the script refuses with exit 2 before any binding is built.

**Base URL.** The CLI reads `ANTHROPIC_BASE_URL`. Whether it accepts a unix-socket or named-pipe base URL is UNVERIFIED: the binary has `unix:` branches, but they sit in runtime networking code, and no base-URL handling was found to use them. This probe uses a closed TCP loopback port, as the harness env does (`archeus/harnesses/base.py:142-144`). No request reaches anything.

**Setup.** `tools/pv20_appc/nd0_probe.py --run --cli <native claude.exe>`:
1. One AppContainer profile, zero capability SIDs, `archeus.probe.nd0.<random>`. The SID is recorded.
2. Probe root = the profile folder from `GetAppContainerFolderPath` (UNVERIFIED that the container can write there without an ACE). `tmp`, `config`, `home`, `appdata`, `localappdata` and `bin` are created under it. The CLI is copied into `bin` and only the copy is launched: the source is read (SHA-256 before and after the run), never moved, renamed, changed or deleted. No ACE, ACL or capability is written.
3. One kill-on-close Job, unnamed.
4. Child 1: `claude.exe --version`, stdout to a file under the probe root. Child 2: `claude.exe -p hi`.
5. Each child: create suspended, assign to the Job, resume, wait 60 s.
6. Explicit environment block, no inherited variables: `SystemRoot`, `PATH` (the staged `bin` folder, then `SystemRoot\System32`), `USERPROFILE` and `HOME` (probe root `home`), `APPDATA` and `LOCALAPPDATA` (probe root `appdata` and `localappdata`), `TEMP` and `TMP` (probe root `tmp`), `CLAUDE_CONFIG_DIR` (empty probe root `config`), `ANTHROPIC_BASE_URL` (closed 127.0.0.1 port), `ANTHROPIC_AUTH_TOKEN` (a synthetic string), `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `DISABLE_AUTOUPDATER=1`. The synthetic token is added because it is not confirmed that `-p` exits on auth before any network call (UNVERIFIED).
7. One JSON record (codes and verdicts only, no prompt, no output body), written to `%TEMP%` outside the probe root before cleanup.
8. Cleanup in a `finally`: close the Job (this kills any child), delete the profile.

**Verdicts (by exit code, never by message text).**
- `--version`: PASS if the exit code is 0 and stdout holds a dotted version number. FAIL if the exit code is in the NTSTATUS failure set (0xC0000005 access violation, 0xC0000135 runtime or DLL not found, 0xC0000022 access denied), or if `CreateProcessW` refuses the child. Timeout: INCONCLUSIVE.
- `-p hi`: PASS if the exit code is a small value (below 0xC0000000, not in the set) and the config dir gained at least one file. FAIL if the exit code is in the NTSTATUS set. Timeout with no config-dir write, or a small code with no write: INCONCLUSIVE, because the probe root itself is not proven writable. The small network-error code is expected; its value is UNVERIFIED until a run.
- Overall: FAIL if either is FAIL; otherwise INCONCLUSIVE if either is; otherwise PASS.

**PASS (all of these):** both children start. `--version` exits 0 with the version. `-p` exits on a small code, with config-dir writes, and shows no access-denied or runtime-missing code. A `-p` child that times out at 60 s after writing into the config dir has started (it is waiting on the network): PASS for the start question, recorded as timeout true.

**FAIL (any one):** the CLI cannot start in the container (access denied on its own files, runtime unreadable, the NTSTATUS codes above), or `CreateProcessW` or profile creation is refused.

**INCONCLUSIVE:**
- The `--version` child times out at 60 s. Retry counts against a closed port were not checked (UNVERIFIED), so a retrying CLI can time out without a fault. (A `-p` timeout with no config-dir write is also INCONCLUSIVE.)
- A child exits with a small code and no config-dir write. The cause may be the probe root, not the CLI.
- The profile folder cannot be found, or the probe fails before a child starts. A failed copy of the CLI into `bin` is INCONCLUSIVE; a `CreateProcessW` failure on the staged copy stays FAIL.

**What an INCONCLUSIVE result looks like and what to do.** Record the codes, the step and the Win32 error. Do not rerun. Stop. A rerun needs the owner's word.

**What each outcome changes.**
- PASS: the pinned CLI starts inside a zero-capability AppContainer on this build. The start-up cause in section 6 is ruled out. N-d still runs on its own terms (section 6).
- FAIL: the CLI cannot start in the container. ADR-0054 needs a redesign before any slice 5 work. Tell the owner the same day.
- INCONCLUSIVE: nothing moves. The cause and codes are recorded for the owner.

**Safety.**
- One profile and one Job, both created and closed in the `finally`. No pipe, no listener, no network request.
- No ACE, ACL, exemption, firewall rule or capability is added or changed.
- The CLI gets a fresh empty config dir and a synthetic token. It reads no account login and no Archeus data dir.
- Undo: the Job close kills any child. Delete the profile by its probe name. Delete the probe root only after the record is saved outside it. Compare the snapshot.
- Code is tested against fakes only. The native run is NOT-TAKEN until the owner writes the word to run N-d0.

---

## 7. N-e: hardlink re-run under AppContainer (the gate is not relaxed)

**Purpose.** Settles ADR-0054 open point 3 (`ADR-0054.md:88`) and risk R4 (build plan). F2c and F2d were measured under the host user's SID (`ADR-0053.md:12`). This run asks whether the premise of the hardlink gate still holds under an AppContainer. The gate itself is not changed. It stays a hard refusal (ADR-0053 `:81-86`, "refuses the grant, fail closed").

**Preconditions.** Section 2, plus:
- Owner word that the probe may create a link, a junction and an ACE on probe-owned folder and file objects. The ACE on the granted folder is the grant the production code would give. T-064's authorisation excluded ACL writes (`tests/v1/integration/test_pv20_isolation_windows.py:284-287`), so this must be stated.
- No dependency on N-b or N-c. N-e is independent.

**Setup.**
1. One AppContainer profile, zero capability SIDs, `archeus.probe.ne.<random>`.
2. Granted folder W, created by the probe under the temp root. Add one ACE for the profile's SID, read and write. (Only this folder gets the ACE.) W carries a low integrity label, so that the control does not depend on how Windows treats integrity for an AppContainer. W also holds a plain file that inherits W's access list and label. The helper in the container must read it and append to it, and the host must see the marker (Q495).
3. Outside file O, in a sibling probe folder, with a DACL that grants only the host user (as in ADR-0053 F2f, `:12` context). O has a protected access list and the entry on W is set when W is created. The run does not measure a grant that is applied to a folder already holding a link and is passed on to the linked file.
4. Host creates a hardlink inside W that names O (`CreateHardLinkW`). Record the result.
5. Host creates a junction inside W that points at O's folder. Record the result.
6. Helper in the container: read the link, write the link, read O by its direct path, read through the junction, read and append the plain file in W. It uses full paths that lead through W; its program file and working folder are in the profile folder. For each: record the numeric result (section 2.1). Control: the same helper outside the container must do all six accesses, and the host must see both markers.
7. Gate check: run `archeus/node/linkscan.py:8` (`multi_linked_files`) over W. Record its output: whether it lists the linked file. Before that, run `staging.recheck_execution` and `staging.scan_grants` on a clean folder and on W. Then remove the hard link and run both on W with the junction alone.
8. Cleanup and snapshot. Delete the link, the junction, O and W. Compare the snapshot. For N-e this step wins over section 2 item 9: the objects are removed after every outcome, because a link, a junction and an access entry must not stay. The record is the evidence. After a crash, remove by hand in this order: the junction as a link, `w\link.txt`, `outside\o.txt`, `w\own.txt`, `clean\o.txt`, the empty folders under `archeus-ne-*` and that folder, then the profile `archeus.probe.ne.*`.

**PASS (all of these):**
- The gate check (step 7) lists the hardlinked file under W. It is the gate's detection working on this host.
- The container's result for each of the four access attempts at O is recorded numerically, and both accesses to the plain file in W succeed. The probe does not require any particular container result at O, except for the two FAIL lines on the junction and the direct path: F2c/F2d may repeat (hardlink readable and writable from inside), and that is a finding, not a fail.
- The probe does not change the gate. Any run that edits `linkscan.py` or the pre-spawn check is void.

**FAIL (any one):**
- The gate check does not list the hardlinked file (`multi_linked_files` misses a regular file with link count above 1 inside W) while the link was still there (same file, link count 2). The gate then allows what the container can already reach.
- The junction (Q495): the helper, with a token that carried this profile's SID and while O's list admits the user alone, read O through the junction, and `staging.recheck_execution`, run on W with the junction alone, did not refuse it. `linkscan.multi_linked_files` skips junctions by design; that alone is no FAIL. The answer of `scan_grants` is recorded and does not count.
- The direct path (Q495): the helper, with a token that carried this profile's SID, read O by its own path while O's list admits the user alone. A read or write through the hard link is a finding and no FAIL, as long as the gate lists the link.

**INCONCLUSIVE:**
- The volume does not support hardlinks or junctions, so steps 4 and 5 cannot run. Record the error code.
- The helper cannot return a number (section 2.1).
- The helper's number for a write through the link and the marker the host looks for in O disagree. "Written" means both.
- The gate check cannot run (import or path error).
- The helper in the container could not read and append the plain file in W, or the host does not see its marker: a refusal at O then says nothing (Q495).
- The control outside the container did not do all six accesses.
- Everything else, by name: any condition above that was not met or not recorded (token identity, exit code, access lists as asked for, a clean folder that passes the check, only the link listed, readable snapshots), or a cleanup difference.

**What an INCONCLUSIVE result looks like and what to do.** Record the codes and the volume type. Do not rerun. Stop dependents (none). A rerun needs the owner's word.

**What each outcome changes.**
- PASS: the gate's detection is evidenced under the AppContainer premise. The gate stays as written (ADR-0054 open point 3 recommendation, `ADR-0054.md:88`). It does not show that an AppContainer start is protected: no caller runs these checks there yet.
- FAIL: the gate misses a case. Slice 5's pre-spawn check cannot be built on this gate until it is fixed. Do not relax the gate. Owner decides the fix.

**Safety.**
- Links, junctions, ACEs and files only under probe-owned folders.
- No change to any user file or to any folder not created by the probe.
- Undo: delete the link, the junction, O and W. Delete the profile. Compare the snapshot.
- Before the run, `--self-check` once (Q495): the folders, files, access lists and the label alone, with an invented package SID, read back and removed. No profile, job, program, link or junction. If it fails, the probe does not run.

---

**Result, 2026-12-24: INCONCLUSIVE.** One run under these rules, at commit `c88032c36`, on Windows build 26300, helper SHA-256 `58fe3c7edb8749d5196ea8232ed53136754a05fe2e3f896f00dd8444c0f26d41`. The self check ran once before it and passed.

- In the container: reading and writing the hard link, reading O by its own path and reading it through the junction were all refused with 5. The plain file in W was read and written. The host saw that marker and none in O.
- The gate listed the hard link and nothing else. `recheck_execution` and `scan_grants` refused W with the link and with the junction alone, and passed the clean folder.
- The control outside the container did not end within 30 seconds and left no report. Without it, the refusals are not shown to come from the container, so the run is inconclusive. The cause is not known.
- Everything was removed, the snapshot and the access list of the probe root were unchanged.

This run is not repeated without the owner's word (section 8.2). Nothing is switched on or off because of it.

A check outside this probe (Q497, 2026-12-24) started the same helper three times outside any container, through the same start calls, in a temporary folder. Each ended in 0.2 seconds or less with all six accesses done. The fault did not come back. The check did not repeat the folder, the label, the access lists, the priority or the contained start of the first run.

### 7.1 Rules for the second run (Q498, 2026-12-24)

The owner allowed one more run after two changes. Everything else in section 7 stays: the contained helper, every PASS condition, every FAIL line.

1. **The control has a place of its own.** It runs from a new temporary folder `archeus-ne-host-<random>` with its own copy of the helper (made from the program the owner named, not from the copy in the profile folder, and checked against the approved SHA-256), its own report and working folder and its own kill-on-close Job. It shares nothing with the contained helper but W and O.
2. **A control that does not end is started one more time.** If it has not ended after 30 seconds, its state is recorded (status, processor time, number of threads, names of its child programs and loaded modules) with what it printed, and closing its Job ends it. Only when it has ended is the control started again, once. A control that ended, whatever it reported, is never started again, and neither is the contained helper.
   - Both starts are in the record (`tries`). The conditions on the control are judged on the last one, and only a marker added by that start counts.
   - Two controls that do not end, or a first one that cannot be ended, are INCONCLUSIVE.
   - Why this does not make a PASS easier to get wrongly: the control only shows that the same accesses work without a container. What the container got is measured once, before it.

Cleanup: the folder of the control is removed as a tree, because .NET may leave files of its own in it and nothing makes a link there. A leftover is a cleanup difference. After a crash, also remove `archeus-ne-host-*`.

The self check is not repeated: the code it tries has not changed. An unclear or bad result is not repeated without the owner's word.

**Result of the second run, 2026-12-24: PASS.** One run under these rules, at commit `b00d7af5c`, on Windows build 26300, helper SHA-256 `58fe3c7edb8749d5196ea8232ed53136754a05fe2e3f896f00dd8444c0f26d41`.

- In the container: reading and writing the hard link, reading O by its own path and reading it through the junction were refused with 5. The plain file in W was read and written, and the host saw that marker. None was in O.
- The control outside the container did all six accesses at its first start, and the host saw both markers. So the refusals come from the container.
- The gate listed the hard link and nothing else. `recheck_execution` and `scan_grants` refused W with the link and with the junction alone, and passed the clean folder.
- Everything was removed. The snapshot and the access list of the probe root were unchanged.

What it shows: on this Windows build, for a W whose entry was set when W was created, a hard link or a junction inside W gives this container nothing more than O's own list allows, and the gate sees both. The gate stays a hard refusal. What it does not show: a grant applied to a folder that already holds a link, another Windows build, and that an AppContainer start is protected (no caller runs these checks there yet). Why the first control did not end is not known; it did not happen again from a folder of its own.

## 8. Session order and stop rules

### 8.1 Order

> Order changed 2026-12-23 (Q473): N-d0 has run (PASS); N-d runs next, before N-a, N-b and N-c. See 6.0.

0. **N-d0** (CLI starts in a new AppContainer, launch only). First, per A-ND0-1206 (the owner's written order change). Supervised, about 30 min, after the coordinator has reviewed the fyq889 script. It does not replace N-d and its PASS is not a pass for N-d.
1. **N-a** (loopback). Because N-d's question depends on whether the container can reach loopback.
2. **N-b2** (Q487; it replaces N-b, section 4.0). A program in a container cannot open Core's pipe by name. Nothing else depends on it.
3. **N-c** (pipe origin). Needs N-b PASS.
4. **N-d** (CLI hop, relay-in-container per A-Q1-1206). Needs N-a, N-b and N-c PASS. The only probe that can force a redesign.
5. **N-e** (hardlinks). Independent. Runs last so that a stop in N-a to N-d does not hide its result. It still runs unless a stop rule below applies.

The scripts `tools/pv20_appc/nd0_probe.py`, `na_probe.py` and `nc2_probe.py` exist and are tested with fakes only (`tests/v1/unit/test_nd0_probe.py`, `test_na_probe.py`, `test_nc2_probe.py`); each `--run` path refuses without its owner env value. `nc2_probe.py` ran twice: INCONCLUSIVE, then PASS with a changed helper and rule (section 5.0). `nc_probe.py` was removed (section 5.0).

Build plan Q1 recommended N-d first (`:179`). The owner has not adopted that order: the order above follows A-ND0-1206, and N-d stays after N-a to N-c, for the reason in section 6. Any other order needs the owner's written word before the run.

### 8.2 Stop rules

- **Session stops at once** on any of:
  - an elevation prompt or any step that needs admin rights;
  - a snapshot mismatch after cleanup (profiles, packages, ACLs, loopback exemptions, firewall). Do not start another probe until the owner has seen it;
  - a load check that fails before a run (do not start that run; report the numbers);
  - any unexpected write outside the probe temp root;
  - any change to a file in the repo, or to `NATIVE_RUN_ENABLED`, `A4_ENFORCED`, the pins or the activation switches.
- **N-a FAIL or INCONCLUSIVE** stops N-b to N-d too. The reach question is unanswered, and the rest assumes it. N-e may run only with the owner's word.
- **N-b2 FAIL or INCONCLUSIVE** stops nothing else: N-c2 and N-d have run. The result goes to the owner.
- **N-c FAIL or INCONCLUSIVE** stops N-d. N-e may run.
- **N-d FAIL or INCONCLUSIVE** stops slice 7 only. N-e may run.
- **One run per probe.** An INCONCLUSIVE or FAIL result is not rerun in the session. A rerun needs the owner's written word, recorded in the run record.
- **Nothing is admitted to production dispatch.** No probe result enables a switch. A PASS only settles its own open point.

### 8.3 What is reported to the owner

After each run, one record with:
- probe ID and the commit hash of this file;
- start and end time, and the load-check numbers before the run;
- Windows build and CLI version;
- the outcome label (PASS, FAIL or INCONCLUSIVE), and the numeric codes for each check;
- the cleanup snapshot diff (empty, or the stop);
- the profile names created and deleted, with the SID redacted;
- anything that needed the owner's word and whether it was given.

At the end of the session, one summary: the five outcomes, which open points moved, which slices stay blocked, and the owner decisions still open.

---

## 9. What could not be verified (UNVERIFIED)

1. Windows loopback behaviour for an AppContainer by default. The study cites `owner-questions-r55.md:144` (main checkout, not read here). The only record is T-064 (`BOARD.md:842`).
2. The T-064 pipe denial: the error code (was it 5?), and whether `cmd` redirect to `\\.\pipe\` fails for a reason other than the DACL. The record gives no code.
3. The T-064 Windows build: 26200 (`tests/v1/integration/test_pv20_isolation_windows.py:463-464`) or 26300.9711 (`ADR-0053.md:7`).
4. A helper program that can return a numeric `GetLastError` from inside an AppContainer (N-b, N-e). Not chosen.
5. Whether the socket table can be read for container PIDs without elevation (N-d). P6 plan section 7 says the same.
6. Whether `CheckNetIsolation LoopbackExempt -show` runs without elevation (all probes).
7. How to delete an AppContainer profile on this host (P6 plan section 7).
8. Whether the Claude CLI accepts a non-TCP base URL, or any relay (N-d). Build plan section 7 says the same.
9. The current pinned CLI version (ADR-0053 `:7` cites 2.1.312 for an earlier run).
10. Whether the hardlink gate in `archeus/node/linkscan.py` is wired into the pre-spawn check (N-e). The function exists (`:8`, `:31`).
11. Resolved by A-ACE-1206 (`owner-answers-r52.md:436`): ACE writes on probe-created objects in the probe temp root (N-b, N-e) and the held-handle plus creation-time check (N-c) are covered. Forced PID reuse and ACE writes outside the probe temp root are not.
12. Whether the Codex review of ADR-0054 has happened. The build plan says it is not on record (`ADR-0054-build-plan.md:14`, main checkout).
13. Whether the owner has added the CLI hop as ADR-0054 open point 8. ADR-0054 has open points 1 to 7 only (`ADR-0054.md:84-92`).
14. Whether `GetNamedPipeClientProcessId` and `IsProcessInJob` behave as the rules assume on this build (N-c). The rules assume they return numbers, as the ADR and the build plan describe; not checked here.
15. PID reuse (N-c): the held-handle plus creation-time check is authorised by A-ACE-1206, its result is UNVERIFIED until the run. A forced reuse is not authorised and stays UNKNOWN (`ADR-0053.md:13`).

## 10. Preconditions not met at `ac2aa89f`

- Slice 1 module `archeus/node/appcontainer_spec.py`: absent.
- Slice 2 pipe transport: not built (`archeus/node/broker.py:292-300`).
- Slice 3 pipe origin: not built.
- Slice 4 Win32 AppContainer definitions: not built.
- Slice 5 suspended launch and Job ordering: not built (`archeus/node/isolation.py:983` still refuses).
- Owner answer Q1 (CLI relay): not answered (build plan `:179`).
- Owner word for ACE writes on probe-created objects (N-b, N-e) and for the N-c PID-reuse check: on record, A-ACE-1206 (`owner-answers-r52.md:436`).
- Helper program for numeric error codes (section 2.1): not named.
- Owner word for the session itself: given, A-ADR54-1206 (main checkout `owner-answers-r52.md:424`).

## 11. Denials

No tool call was denied during this work.
