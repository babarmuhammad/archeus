# Q142: what each option changes (AppContainer ruling conflict)

Status: research note, docs only. Dated 2026-12-11. Base 59661a41 (worktree pv20-fyq1444). No decision is recorded here: the owner chooses between option (1) and option (2) of Q142 (`.collab/runs/owner-questions-r55.md:1527-1532`).

The conflict: `.collab/runs/owner-answers-r52.md:413` ("native AppContainer with a named-pipe broker ... Build and design follow this until the owner says otherwise") against `.collab/runs/owner-answers-r59.md:6` ("Q-MXC-1: defer, run probe P6 first. ADR-0053 (MXC) and the 2026-12-02 AppContainer ruling stay both parked").

## 1. Option (1): r59 wins, the AppContainer ruling is parked until probe P6

Effect on the build: native work on the Windows boundary stops until P6 runs. Nothing is reverted; the code already on the branch is marked as parked, and no new slice starts.

Files and tests that would have to be marked parked (no deletion or revert needed; the unit tests use fakes and keep passing unless the owner asks for them to be skipped):

- `archeus/node/appcontainer_spec.py` (whole module, 09ffa568 "Add appcontainer_spec: pipe path, empty capabilities, launch data"): launch and pipe spec as data. Mark parked.
- `archeus/node/win32_appcontainer.py:19` (struct) and `:47-51` (profile and SID APIs), from 5de13cee "Add win32_appcontainer signatures for AppContainer, Job and spawn". Mark parked.
- `archeus/node/appcontainer_launch.py:15` (`AppContainerLauncher.run`, create, assign, verify, resume order), from da84eddb "AppContainer: add AppContainerLauncher.run with create, assign, verify, resume order". Mark parked.
- `tools/pv20_appc/nd0_probe.py` (da703882 "Add nd0_probe.py: launch-only AppContainer check for the CLI"; 350addba "N-d0 probe: launch a staged CLI copy and free Win32 memory right"): N-d0 script. Its supervised run (A-ND0-1206, r52:434) would wait.
- `tools/pv20_appc/na_probe.py` (37e3b865 "P20: add the N-a loopback probe script with fakes-only tests"), `tools/pv20_appc/nb_probe.py` (a5bb61a8 "Add nb_probe.py: N-b pipe DACL probe, default mode only"), `tools/pv20_appc/nc_probe.py` (07d853f6 "Add N-c probe: pipe client attested by attest_pipe_client"; since removed and replaced by `tools/pv20_appc/nc2_probe.py`, native rules section 5.0). Their supervised run (A-ADR54-1206, r52:424) would wait.
- Unit tests pinning those modules, marked parked: `tests/v1/unit/test_appcontainer_launch.py`, `test_appcontainer_spec.py`, `test_win32_appcontainer.py`, `test_na_probe.py`, `test_nb_probe.py`, `test_nc_probe.py`, `test_nd0_probe.py`, `test_p24_fyq1013_nd0_probe.py`, `test_p24_fyq1026_probe_exit.py`, `test_p24_fyq1026_probe_start.py`, `test_p24_fyq1219_native_probe.py`, `test_p24_fyq1026_launch_spec_guards.py`, `test_p24_fyq1013_env_allowlist.py`, `test_fyq1054_triage.py`, `test_fyq1068_triage.py`. Since then `test_nc_probe.py` was removed with `nc_probe.py`; `test_nc2_probe.py` tests the replacement.
- `tests/v1/unit/test_p24_fyq1026_owner_pins.py:67` is an xfail(strict) owner pin on `appcontainer_spec.CAPABILITIES`; it stays as is.
- `tests/v1/unit/test_pv20_isolation.py:1875-1886` (PROFILE_APIS and the boundary table naming `win32_appcontainer` and the three probes) and `:2186-2214` (AST boundary checks on those files). The gate itself stays; its expected file list would be reopened only if the owner wants the native files excluded.
- `tests/v1/unit/test_pins_node_isolation_650_1300.py:24-27` (NATIVE name list).
- `tests/v1/unit/test_pipe_transport.py:125-127` and `tests/v1/unit/test_pipe_origin.py:134-136`: OWNER notes about the pipe grant SID and launcher rule. Parked with the rest.
- `tests/v1/integration/test_pv20_isolation_windows.py` (18 AppContainer references; real profiles, opt-in only). Parked: it cannot run until the ruling is unparked.

Work that stops under option (1):

- ADR-0054 open point 5 (restore or rewrite the AppContainer code from `2664355c^:archeus/node/isolation.py`), ADR-0054 slices after slice 5a, and open points 1 to 3 (named-pipe origin, pipe DACL, F2 re-run under AppContainer). Those stay open with no owner ruling to build against.
- The supervised probe runs ordered on 2026-12-06: N-d0 first (A-ND0-1206, r52:434), N-a..N-e (A-ADR54-1206, r52:424), the relay inside the AppContainer (A-Q1-1206, r52:435), ACE writes and the PID check (A-ACE-1206, r52:436), and the temporary CLI ACL grant (A-ACL-1206, r52:442, only if a probe runs).
- Status docs: ADR-0054 status line (`docs/architecture/decisions/ADR-0054.md:3`) cites r52 as its source, so it needs a parked marker. PV-13 readiness checklist (`docs/research/2026-12-pv13-readiness-checklist-note.md`) builds on the native path (PV13R-Q4, the AppContainer SID check) and stops there.
- PV-20 cards A to C in the index (native boundary) are blocked again. ADR53-Q1, ADR53-Q2, SEAM-Q2 and PV13-Q2 go back to OPEN (they are ANSWERED now from r52:413).

## 2. Option (2): r52 wins, build follows AppContainer now, only the MXC choice waits for P6

Effect on the build: the native AppContainer path continues as scheduled. The only parked item is reinstating MXC (ADR-0053 section 1), which P6 decides.

Index rows that change status or note (`docs/research/2026-12-v2-owner-decisions-index.md`):

- ADR53-Q1, ADR53-Q2, SEAM-Q2, PV13-Q2: stay ANSWERED (r52:413). The CONFLICT flag in the cross-check (list item 1, lines 889 and 966-967, 990, 1031) is removed.
- F967-Q7 (ADR-0053 amendment Q1, "does the ruling replace MXC?"): stays OPEN, but the note changes from "r59:6 keeps both parked" to "AppContainer part answered by r52:413; the MXC part waits for P6". The one-sentence ADR-0053 wording is still to add (ADR-0054 open point 4).
- F959-Q1 (loopback listener recommendation withdrawn): becomes ANSWERED. Its row already says r52:413 answers it; the "Waits on Q142" note goes.
- ADR53-Q6 (no admin step): the "Waits on Q142" note goes. Status stays with the owner; r52:413 supplies the answer and r59:45 item 9 limits it to the product boundary.
- Q142 row itself (section 2.52, line 793): status moves to the option the owner picks. Blocks column stays as written (PV-20 native boundary, cards A to C).
- Build continues: ADR-0054 slices 2 to 5 and open points 1 to 5, and the N-d0 to N-e supervised runs as ordered on 2026-12-06 (r52:424 to :442). Each run still needs its own owner go-ahead under the supervised-session rules.
- P6 stays the gate for reinstating MXC and for PV13R-Q3 (MXC pins, conditional). `docs/research/2026-12-pv20-probe-p6-plan.md:13` says P6 needs the owner's go-ahead before it runs.

## 3. Code that already exists for the boundary (what option 1 would put on hold)

| Location | Commit subject |
|---|---|
| `archeus/node/appcontainer_spec.py:1` (launch and pipe spec as data) | 09ffa568 Add appcontainer_spec: pipe path, empty capabilities, launch data |
| `archeus/node/win32_appcontainer.py:1`, `:19`, `:47-51` (Win32 definitions) | 5de13cee Add win32_appcontainer signatures for AppContainer, Job and spawn (merged b01a1c05) |
| `archeus/node/appcontainer_launch.py:15` (`AppContainerLauncher.run`) | da84eddb AppContainer: add AppContainerLauncher.run with create, assign, verify, resume order (merged e413fad2) |
| `archeus/node/appcontainer_launch.py` (membership check, profile cleanup) | a8d945c6 Fix launcher membership check, profile cleanup and slash lookup case |
| `archeus/node/isolation.py:983` (refusal "this platform has no AppContainer boundary") | existing refusal, not changed by the AppContainer commits |
| `tools/pv20_appc/nd0_probe.py` | da703882 Add nd0_probe.py: launch-only AppContainer check for the CLI |
| `tools/pv20_appc/nd0_probe.py` (staged copy) | 350addba N-d0 probe: launch a staged CLI copy and free Win32 memory right |
| `tools/pv20_appc/na_probe.py` | 37e3b865 P20: add the N-a loopback probe script with fakes-only tests |
| `tools/pv20_appc/nb_probe.py` | a5bb61a8 Add nb_probe.py: N-b pipe DACL probe, default mode only |
| `tools/pv20_appc/nc_probe.py` | 07d853f6 Add N-c probe: pipe client attested by attest_pipe_client (since removed; replaced by `tools/pv20_appc/nc2_probe.py`) |
| ADR-0054 and the native rules (docs) | 1e6082b8 Add ADR-0054: native AppContainer and named-pipe broker replace MXC; 01332e66 ADR-0054: write pass and fail rules for native probes N-a..N-e |

The ADR-0054 slice merges found by `git log`: slice 1 f2b343a3 (merge fyq887), slice 4 b01a1c05 (merge fyq903), slice 5a e413fad2 (merge fyq906). Not checked: which other slices exist.

## 4. Other cross-check findings named under Q142

Each line: the two sources, no recommendation beyond what Q142 says.

- PV1-Q9 (Windows built-in speech as baseline): `docs/research/2026-12-pv1-benchmark-gate-plan.md:183` and the index row (rec "Out") against `.collab/runs/owner-answers-r59.md:48` (Q-A1-13, "Windows built-in speech included as baseline (sugg)").
- Qt binding (PyQt6 against PySide6): `.collab/runs/owner-answers-r59.md:45` (item 8, "PyQt6 for the probe; licence read before product (rec)") against `.collab/runs/owner-answers-r52.md:430` (A-A0C-1206, "install PySide6 in a throwaway venv outside the repo"). Affects PV16R-Q2 and LIC-G2; A0C-QG (product binding) is answered by neither.
- Origin enforcement default: `.collab/runs/owner-answers-r51.md:35` ("turn it on by default") against `.collab/runs/owner-answers-r52.md:80` (200a, "do not turn origin enforcement on now") and `:99` (183 item, "together with turning enforcement on (200a)"). Affects PV17R-Q5 and Q56.

Citation check on the index: the cross-check and PV17R-Q5 rows cite `owner-answers-r52.md:183` for the later origin answer. Line 183 is item 234 (`_limits` floor, pin test_gaps15_node_mxc_context_a.py:134-137), not origin. The origin answer is at `:99`. The index row needs its cite corrected; this note does not edit the index.
