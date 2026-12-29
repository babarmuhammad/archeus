# PV-13 confinement status note

Status: research note, docs only. No product code, no tests run, no network. Checked at base
`bf266bb8` (worktree `pv20-fyq591`). Line numbers are for that base. Every cite below was read in
this worktree.

## 1. Scope

PV-13 is the Windows OS-confinement mechanisms study. Its class is R (research only), its phase is
"before PV-20", and its deliverable is a dated report: "confinement achievable for a Node CLI plus
its child shells" (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:492`).

The study itself is in `docs/architecture/pv13-windows-os-confinement-study.md`, not under
`docs/research/`. No note under `docs/research/` indexes it. The owner decisions index has section 2.11 for this note's six questions,
but no row names the study itself (checked by search of `docs/research/2026-12-v2-owner-decisions-index.md`).

This note puts the PV-13 status in one place, lists what the repo already fixes, and lists the
owner questions still open. It does not repeat the study's analysis and changes no decision.

## 2. What the repo already fixes

Verified by reading:

- The study is DELIVERED, dated 2026-10-07, research only, with no implementation
  (`docs/architecture/pv13-windows-os-confinement-study.md:3`, `:5-8`).
- Recommended mechanism: AppContainer as the primary identity and ACL boundary, wrapped in a Job
  object. The separate standard user (B2) is the escalation path. Windows Sandbox is an optional
  maximum-isolation tier, not the baseline (study `:238-265`; `docs/architecture/decisions/ADR-0051.md:136-137`).
- The Job object is a kill-on-close and resource-cap envelope, not an identity boundary
  (study `:210-215`).
- Windows Sandbox is disqualified as the default because it is not available on Windows Home and
  its startup cost is seconds to minutes (study `:232-234`, `:259-262`).
- The empirical step is NOT done. The capability and ACE spike was attempted on 2026-10-07 and did
  not complete. AppContainer is neither proven nor disproven (study `:11-12`, `:21-23`, `:277-282`;
  `ADR-0051.md:142-144`).
- The study is superseded in part by ADR-0053 where they differ (study `:31-39`).
- ADR-0051 is DECIDED (`docs/architecture/decisions/ADR-0051.md:3`). It records PV-13 as delivered
  (`ADR-0051.md:110-114`). Its 2026-11-01 note says PV-20 is built in parts and not admitted
  (`ADR-0051.md:141`).
- ADR-0053 is DECIDED and names Microsoft MXC as the implementation backend (`docs/architecture/decisions/ADR-0053.md:3`).
  It lists the PV-13 study as a prerequisite (`ADR-0053.md:53`).
- Code state: `NATIVE_RUN_ENABLED = False` (`archeus/node/mxc.py:24`). The pin file
  `archeus/node/mxc_pins.json` holds `UNSET`, so no SDK or agent binary is verified (PV-20 design
  `docs/architecture/pv20-execution-isolation-design.md:67-70`). `available()` is defined at
  `archeus/node/mxc_boundary.py:82`.
- The G1 and G2 Critical findings stay open (`ADR-0051.md:133-135`).
- The V2 document already marks PV-13 delivered in the row (`ARCHEUS_V2_ASSISTANT_LAYER.md:492`) and
  in the graph (`:636`). The round 61 audit item R61-05 is therefore already applied in this base.

## 3. Open items and options

### A. The empirical spike (study section 5)

- Options:
  - (a) run the minimal confinement proof now, in a scratch build, asserted as booleans with
    synthetic sentinels (study `:267-276`);
  - (b) wait until the owner authorises PV-20 work, then run it as the first PV-20 step.
- Recommendation: (b). The proof launches processes under a security boundary. The user's
  CLAUDE.md heavy-process rule applies (check CPU, RAM and running jobs first, then ask). ADR-0051's
  2026-10-07 note says no native run is authorised. Any run that does happen should follow the
  booleans-only rule in the study.

### B. Backend: MXC or native AppContainer

- Options:
  - (a) keep ADR-0053 as written (MXC backend, decided 2026-10-29);
  - (b) apply the 2026-12 amendment proposal, which names native AppContainer with a named-pipe
    broker (`docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md:11`, `:88`);
  - (c) hold both until a decision.
- Recommendation: (a) as the record, with the proposal kept as a proposal. The proposal is not
  applied to ADR-0053 and this note does not choose between them. Superseded by the owner's
  answers to PV13-Q2 below (Q142, Q153, 2026-12-11): native AppContainer governs the build; only
  the MXC choice waits for probe P6.

### C. Windows Sandbox tier

- Options: keep it as an optional maximum-isolation tier (study `:261-262`); drop it; or keep it as
  a candidate for the V2-A5 desktop-control risk class (study `:262`).
- Recommendation: keep it as an optional tier, and settle its V2-A5 role in the desktop capability
  ADR.

### D. Trigger for the separate standard user (B2)

- Options: define the trigger in the PV-20 ADR; define it now in this note; leave it undefined.
- Recommendation: define it in the PV-20 ADR. The study gives two starting conditions: a credential
  authority proves not governed by the AppContainer boundary, or DPAPI-grade isolation is required
  (study `:242-243`).

### E. Post-scan hardlink residual

- ADR-0053 leaves the disposition to the owner, with three choices: a post-launch re-scan with a
  kill trigger, an oplock or USN invalidation subscription, or accepting the narrowed window
  (`ADR-0053.md:489-492`).
- Recommendation: the post-launch re-scan with a kill trigger, as the cheapest bounded option. The
  owner decides.

### F. Network egress overlap with P23

- The study leaves network egress to P23 and notes that AppContainer's `internetClient` capability
  overlaps P23's concern (study `:288-290`).
- Recommendation: keep egress with P23 and record the overlap as a dependency in the PV-20 ADR.

## 4. Owner questions

Each question has a recommendation. None is decided here.

- **PV13-Q1.** Authorise the minimal confinement proof (option A-a) now? Recommendation: no, wait
  for the PV-20 go-ahead (A-b).
- **PV13-Q2.** Which backend stands: MXC (ADR-0053) or native AppContainer (the 2026-12 proposal)?
  Answered (owner, 2026-12-11): owner Q142 (`.collab/runs/owner-answers-r60.md:70`): the AppContainer ruling (r52) wins and the build follows it now; only the MXC choice (ADR-0053) waits for probe P6. Owner Q153 (`.collab/runs/owner-answers-r60.md:78`): ADR-0053 status reads "MXC: pending probe P6; r52 decision otherwise stands".
- **PV13-Q3.** Keep Windows Sandbox as an optional tier? Recommendation: keep it optional, and
  decide its V2-A5 role in the desktop capability ADR.
- **PV13-Q4.** Where is the B2 trigger defined? Recommendation: in the PV-20 ADR, starting from the
  two conditions in study `:242-243`.
- **PV13-Q5.** Which disposition for the post-scan hardlink residual? Recommendation: a
  post-launch re-scan with a kill trigger.
- **PV13-Q6.** Keep network egress in P23 with the `internetClient` overlap recorded? Recommendation:
  yes.

## 5. Not decided

- AppContainer viability and the exact capability and ACE set. ADR-0053 leaves these to evidence
  (`ADR-0053.md:480-486`).
- The backend choice (PV13-Q2).
- Whether PV-20 is admitted to production dispatch. V2-A5 needs this (ADR-0051 section 5; V2
  document section 2, `ARCHEUS_V2_ASSISTANT_LAYER.md:227`).
- Whether G1 and G2 are closed. They are open and Critical (`ADR-0051.md:133-135`).
- Any V2 production phase. None is authorised by this note.
