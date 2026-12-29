# ADR-0053 amendment proposal: native AppContainer and named-pipe broker

**Status:** PROPOSAL for owner decision, 2026-12-03. Nothing here is in force. ADR-0053 is not edited by this document. Branch `pv20-fyq558`, base `c4a51aee`.

**Purpose:** the owner ruled on 2026-12-02 that the Windows boundary is native AppContainer with a named-pipe broker. ADR-0053 still selects Microsoft MXC, and the code still selects MXC and a loopback broker listener. This document sets out the ruling, the gap, a paste-ready amendment, the code work it would start, and the questions the owner must answer.

## 1. What the owner ruled

Quoted from the owner answers file, line 413, under the heading "2026-12-02 (asked in session)" at line 412:

> PV-13/PV-20 Windows boundary: native AppContainer with a named-pipe broker (no admin step, no loopback exemption). Build and design follow this until the owner says otherwise.

Source: `.collab/runs/owner-answers-r52.md:413`. That file is in the main checkout and is not tracked in this worktree.

How to read it:

- The ruling is one line. It does not mention MXC, ADR-0053, or the 2026-10-29 owner decision "Sì, adotta MXC" (ADR-0053 line 3).
- "Native AppContainer" reads as "not MXC", but the ruling does not say so. That MXC is dropped as the backend is an inference, and the owner should confirm it (question Q1).
- "No loopback exemption" is stronger than the ADR. ADR-0053 line 101 only forbids a *silent* loopback exemption. The ruling forbids the exemption outright.
- "No admin step" is not defined anywhere in the ADR or the research notes. Its meaning is taken as no elevation at install or run time (question Q6).
- The ruling sits after the research recommendation. `docs/research/2026-12-v2-seam-audit.md` (commit `7ede114c`, 2026-12-03 11:40 +0100) recommended accepting the loopback listener (line 87 at `7ede114c`). The audit now marks that recommendation withdrawn (line 105). The recommendation contradicts the ruling and was written after it.

## 2. What ADR-0053 and the code say today

### ADR-0053 (`docs/architecture/decisions/ADR-0053.md`)

- **Line 3, status:** "Microsoft MXC is the selected implementation backend" (amended 2026-10-29), with the MXC base-container tier and the process security environment (PSEC) added on 2026-10-30.
- **Lines 41-44, context:** the boundary is the PSEC. The token User is the host user's own SID, and there is no AppContainer SID.
- **Line 62, Decision 1:** "AppContainer + Core-held Job object remains the confirmed mechanism", with MXC implementing it. The boundary is named "isolated by the MXC process security environment", never an AppContainer SID.
- **Lines 53-56, prerequisites:** the PV-13 spike did not complete. AppContainer is "neither proven nor disproven".
- **Lines 99 and 101:** the MXC launch contract, and network containment done by MXC. Line 101 forbids a silent loopback exemption.
- **Line 105:** the dependency policy pins the MXC SDK and runtime.
- **Line 202, R7:** no AppContainer identity and no AppContainer SID is claimed.
- **Line 482, "Not decided here":** AppContainer ACE details, the broker protocol and the transport attestation mechanism are left open.
- The ADR contains no text about a named pipe and no text about elevation.

### Research

- `docs/architecture/pv13-windows-os-confinement-study.md`, section 5 (line 238): recommends AppContainer as the primary identity and ACL boundary, wrapped in a Job object. The study has no text on named pipes or loopback. It states that its recommendation is unproven (line 282).
- `docs/architecture/decisions/ADR-0054.md` (DECIDED, accepted by the 2026-12-02 ruling) gives the reasoning: no admin step, no loopback exemption (an execution must not reach any local TCP port Archeus opens), named-pipe broker. `docs/research/2026-12-adr0054-native-probe-rules.md` cites that basis (lines 55 and 159).

### Code (this worktree)

- `archeus/node/isolation.py:40`: `CAPABILITIES = ()`. No capability is granted to the identity.
- `archeus/node/isolation.py:56`: `PRODUCTION_DISPATCH_ENABLED = False`.
- `archeus/node/isolation.py:2221-2222`: `WindowsBoundary.available()` returns `False`.
- `archeus/node/isolation.py:2229-2232`: `create_profile` raises "UNVERIFIED: owned MXC resource creation/read-back".
- `archeus/node/isolation.py:2241-2243`: `derive` refuses with "PSEC identity cannot be derived as an AppContainer SID".
- `archeus/node/isolation.py:2433`: the token read includes an AppContainer flag. This is read-only evidence code.
- `archeus/node/isolation.py:2586-2594`: the spawn path calls `mxc.spawn`.
- `archeus/node/mxc.py:24`: `NATIVE_RUN_ENABLED = False`.
- `archeus/node/mxc.py:318-325`: `spawn` refuses unless a fake backend is given or native run is enabled.
- **Native AppContainer code is not in the tree, but it is in history.** Commit `2664355c` (2026-10-30, "PV-20 MXC builder A") removed it. The parent `2664355c^` still has the `CreateAppContainerProfile` and `DeriveAppContainerSidFromAppContainerName` bindings at `archeus/node/isolation.py:1928-1976`. Commit `77008dbe` also contains `CreateAppContainerProfile`.
- `archeus/node/broker.py:4` and `:6`: the design diagram and text name a named pipe (`CLI -> execution-local HTTP bridge -> named pipe -> broker`). `:197`: `pipe_name`.
- `archeus/node/broker.py:292-297`: `NativeTransport` refuses every operation, "the native broker pipe is not built (N3 has not run)". So no pipe exists.
- `archeus/node/broker.py:17-20`: the MXC loopback transport is described as "the one deliberate loopback listener", named as the MXC network proxy.
- `archeus/node/broker_listener.py:1-3`: the loopback listener is placed "in place of the named pipe and the execution-local bridge". `:33` binds `127.0.0.1`. `:40-44` binds the socket. `:252-253` checks loopback.
- Tests: 20 test files import `broker_listener`, `NativeTransport` or `loopback_broker`. 170 test files mention `mxc`. Both sets are fake-backed, and no native run has been made.

Summary: the code is ahead of the ADR on transport (a loopback listener, built behind fakes), and behind the ruling on the boundary (no native AppContainer code at all, only MXC scaffolding with no native run).

## 3. The gap

| Topic | ADR-0053 text | Code reality | Owner ruling (2026-12-02) |
|---|---|---|---|
| Backend | MXC base-container, PSEC; AppContainer named only as the mechanism (line 3, line 62) | MXC seam, native run disabled (`mxc.py:24`); `WindowsBoundary.available()` is `False` (`isolation.py:2221`) | Native AppContainer (`owner-answers-r52.md:413`) |
| Identity | No AppContainer SID claimed (line 202) | Derive refuses as AppContainer SID (`isolation.py:2241`); AppContainer SID bindings only in history (`2664355c^`) | AppContainer, so an AppContainer SID is expected |
| Broker transport | Not stated in the ADR | Loopback listener built behind fakes (`broker_listener.py`); pipe refused (`broker.py:292-297`) | Named pipe |
| Loopback | No silent loopback exemption (line 101) | Loopback listener is the chosen transport (`broker.py:17-20`) | No loopback exemption at all |
| Elevation | Not stated | Not stated | No admin step |
| Evidence | AppContainer unproven (lines 53-56) | Nothing native has run | Build follows the ruling until the owner changes it |

## 4. Proposed amendment text (paste-ready; not in force until approved)

Paste under ADR-0053 after the status block. The status line changes only on approval.

> **Amendment proposed 2026-12-03 (not in force; for owner approval):** On owner approval of this text, the isolation backend for isolated executions and verifications is native Windows AppContainer, with the Core-held Job object as the outer lifetime authority (unchanged). The owner's 2026-12-02 ruling (`.collab/runs/owner-answers-r52.md:413`) is the basis. Microsoft MXC is no longer the selected backend. MXC code stays in the tree, closed and not admitted to dispatch, until a later decision removes it.
>
> **Decision.**
> 1. *Backend.* Each execution and each verification runs in its own AppContainer profile, derived from its execution or verification id and created and deleted by Core. The profile's AppContainer SID is read back from the process token by Core before the launch invariant of §1 is met.
> 2. *Transport.* The provider broker is reached over a named pipe that Core creates, with a security descriptor that admits only the execution's principal. No loopback listener and no loopback exemption is used by the broker or by any other path. The CLI-to-pipe path is unproven and is tested by probe P6 before it is relied on.
> 3. *Elevation.* No step of install, activation or run needs elevation. Any step that does returns to the owner as a new decision.
> 4. *Unchanged.* The effect boundary (§2), the six approved decisions (§3), the hardlink gate (§1), R3 conditional on the CLI probe, R4a, R4b and R1-A, and P23's network ownership.
> 5. *Evidence.* AppContainer is unproven until the PV-13 capability and ACE spike and the native probes pass. No sentence of this amendment states an observed result. Until acceptance evidence exists, no document may describe V1 or V1.x as OS-confined.
>
> **Consequences.** The MXC-specific clauses of §1 (the MXC launch contract, MXC network containment, the MXC dependency pins and the UI policy's MXC reference) are superseded for the native path. The "isolated by the PSEC" wording and the F1a identity findings stay as recorded history and no longer describe the backend. The hardlink gate stays: an AppContainer grant is also path-based, so the gate applies whatever the backend. Its residual stays open (owner decision). R3, R3-A and escalation to a separate user keep their conditions.
>
> **Supersedes.** ADR-0053 §1, the first bullet's backend selection (the 2026-10-29 "Sì, adotta MXC" and the 2026-10-30 base-container and PSEC wording); the §1 "MXC launch contract" bullet; the §1 "Network containment" sentence that names MXC as the enforcer. The loopback listener recorded in the code (PV-20 B10) is not an ADR decision and is superseded by Decision 2 above.

## 5. What code and tests would change if approved

Rough sizes only. Each card is a future card, not started.

- **Card A, native AppContainer backend (L).** Restore the profile and SID bindings from `2664355c^:archeus/node/isolation.py:1928-1976` behind the existing seam. Implement `create_profile`, `derive`, `delete_profile`, `available`, and the AppContainer spawn. Native-only, so it needs a probe before it counts. Tests: the `test_gaps*_node_isolation*` and `test_pv20_*` unit files, and `tests/v1/integration/test_pv20_isolation_windows.py`.
- **Card B, named-pipe broker (M).** Replace the loopback transport with a named-pipe transport. The `NativeTransport` stub at `archeus/node/broker.py:292` becomes real. Retire `archeus/node/broker_listener.py` as the transport, or delete it. Tests: the 20 broker test files listed in section 2.
- **Card C, MXC retirement (M).** Remove the MXC spawn path at `archeus/node/isolation.py:2586-2594` and the MXC policy seam, or keep them closed and mark them superseded. Tests: the 170 files that mention `mxc`. Most are fakes, so the change is mainly test updates.
- **Card D, documents (S).** The ADR-0053 amendment above; `docs/architecture/pv20-execution-isolation-design.md` where it names MXC; seam-audit rows S20 and S21 (`docs/research/2026-12-v2-seam-audit.md:41`, `:56`, `:57`, `:91`) to follow the ruling, not the loopback recommendation.
- **Card E, probes (M).** P1 (read-only ACL dump), P6 (CLI through the pipe broker) and the N3 native run. Each needs the owner's go-ahead and the load check in the working rules before it runs.

## 6. Open questions for the owner

Each question has one recommendation.

- **Q1. Does the ruling replace MXC as the backend?** Recommendation: yes, and say so in one sentence, so that the amendment's "MXC is no longer the selected backend" is correct. Until then, no code is removed.
- **Q2. Does "no loopback exemption" also cover the B10 listener and the MXC proxy reach (`broker.py:17-20`)?** Recommendation: yes. Move the broker to the named pipe (Card B) and do not keep the loopback listener as a fallback.
- **Q3. How does the Claude CLI reach a pipe when it takes a URL?** The CLI reads a base URL (`archeus/harnesses/base.py:142`, seam-audit S21). An in-container HTTP bridge on loopback may need the exemption that Q2 forbids. Recommendation: run probe P6 before Card B is finished, and if it fails, bring R3-A back to the owner. Do not assume the answer.
- **Q4. What is the MXC code to do?** Recommendation: keep it closed in the tree and mark it superseded. Delete it in Card C once the native path has passed a probe.
- **Q5. Does the hardlink gate (ADR-0053 §1, lines 79-96) stay?** Recommendation: keep it. It guards path-based grants, and AppContainer grants are path-based too. Its residual stays open until probed.
- **Q6. What does "no admin step" cover?** Recommendation: no elevation at install, activation or run. Any step that needs it returns to the owner as a new decision.
- **Q7. Does the verifier identity (A6, ADR-0053 §7) also move to native AppContainer?** Recommendation: yes, one fresh AppContainer profile per verification, as A6 already requires, on the same backend as executions.

## 7. Facts the owner should weigh

- AppContainer is not proven. The PV-13 spike did not complete (ADR-0053 lines 53-56).
- No native AppContainer code exists in the tree. The only copy is in history.
- The pipe design is not built. The loopback listener is built behind fakes and has never run natively.
- The seam audit (2026-12-03) recommends the loopback listener, which contradicts the 2026-12-02 ruling. The owner should settle which one stands before Card B starts.
