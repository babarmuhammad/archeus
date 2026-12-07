# V2 design contradiction review, round 62 (pv20-fyq612)

Citation check 2026-12-07 (fyq1126): MOVED: archeus/node/mxc.py:318 -> line 24 (quote: NATIVE_RUN_ENABLED = False). 

Status: research note, docs only. Haiku substitute for the Codex design review (Codex out of quota). No product code,
no tests run, no network. No existing file edited. Only this file was added.

Base: `85b44075` (worktree `D:/archeus-worktrees/pv20-fyq612`, branch `pv20-fyq612`). Line numbers are for that base.
Every quote below was opened on this base. Quotes are exact; `file:line` is given for each side.

## Scope and method

- Read in full: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (686 lines), `docs/research/2026-12-v2-doc-audit-r61.md`,
  `docs/research/2026-12-v2-doc-audit-r62.md`, `docs/research/2026-12-pv24-pv26-placement-note.md`,
  `docs/research/2026-12-adr-0053-native-appcontainer-amendment-proposal.md`, and `D:/Archeus/.collab/runs/owner-digest-r60.md`
  (read, not re-raised).
- Read in part (targeted line ranges and greps): `docs/architecture/decisions/ADR-0051.md`, `ADR-0052.md`,
  `ADR-0053.md`, `docs/architecture/pv20-execution-isolation-design.md`, `docs/research/2026-12-pv23-state-vocabulary-design-note.md`
  (lines 225 to 242 and grep of the table), `docs/research/2026-12-v2-owner-decisions-index.md` (section 2.4 by grep),
  `docs/research/2026-12-v2-licence-register.md` (grep of rows 11, 13, 16, 25, 26, 28, 35 and section 4 and D1),
  `docs/research/2026-12-parakeet-licence-check.md` (grep), `docs/research/2026-12-v2-a0a-survey.md` (line 85).
- Code spot checks on this base (one `sed -n` each): `archeus/core/domain/entities.py:698, :1007, :1040, :1060, :1013,
  :1197, :1360`; `archeus/node/broker.py:4-6, :17-20, :292`; `archeus/node/broker_listener.py:33`;
  `archeus/node/mxc.py:24, :182, :318`; `archeus/harnesses/base.py:142`; `archeus/harnesses/claude_code/adapter.py:215`;
  `archeus/harnesses/calls.py:52, :74`; `archeus/core/application/executions.py:765`; `archeus/core/application/work.py:306`;
  `archeus/core/engine.py:82`; `archeus/core/execution/manager.py:256`; `archeus/core/policy/rules.py:36-41`;
  `archeus/api/auth.py:41-42`; `archeus/node/isolation.py:2221`.
- Not read: ADR-0050 (in full), ADR-0049, ADR-0037, ADR-0021, ADR-0024 (except as cited by the audits), the
  pv20 design doc except by grep (1217 lines), the pv27 draft, the pv28 note, the xr2, xr6, xr7, xr8 and xr9 notes,
  the missing-seams note, the seam audit, the pv13 status note, the pv1 plan, the licence register section 2 in full,
  the licence primary-sources file, the A0b and A0c surveys, the agent coordination research, the execution-architecture
  and testing-strategy documents, and `.collab/` (not in the worktree). Items that depend on those files are not
  listed as findings.
- Items already in r61 or r62 (R61-01 to R61-20, R62-01 to R62-13, X9/X8 rows) were not repeated. Items the owner digest
  already parks (rows 6 to 10 and 2.3 to 2.4 of the digest) are cited, not re-raised.

## Severity key

- blocks work: a phase, acceptance test or gate cannot be built as written, or two documents name two different gates.
- misleads: a reader would take a wrong status, scope or prerequisite from the text.
- cosmetic: naming or wording only (none found in this round that is not already in r61 or r62).

## Findings

| id | severity | owner? | one-line proposed resolution |
|---|---|---|---|
| C-01 | blocks work | yes | Owner says whether ADR-0053 H-1 (every production execution under PV-20 identity) applies to V1 production dispatch; then align V2 section 0, section 2 and section 5 and ADR-0051 |
| C-02 | blocks work | yes | Owner says whether the MCP opt-in exists for isolated executions; then fix the PV-22 acceptance text (V2 row PV-22) and XR-14 |
| C-03 | misleads | yes | Name the owner question in the PV-23 row (display or stored state, PV23-Q1; BLOCKED mapping, PV23-Q3), not only input-required. FIXED by pv20-fyq619 (PV-23 row cites PV23-Q1 and PV23-Q3). |
| C-04 | misleads | no | Change the PV-23 row: terminal transitions pinned, writer refusal in `update()` is a separate card (PV23-Q8) |
| C-05 | misleads | yes | Replace "Silero VAD v6 (MIT) natively" in V2 section 3.1 with the register status (CONFLICT, row 13); owner names the licence authority (digest row 7) |
| C-06 | misleads | no | Rename ADR-0053 blocker "A4" (harness identity) so it cannot be read as V2-A4; correct the digest XR-2 premise. FIXED by pv20-fyq619 (V2 PV-20 row adds the "blocker A4 (harness identity), not V2-A4" clause; ADR-0053 and digest untouched). |
| C-07 | misleads | no | Update V2 section 1 item 4 boundary cell to match the 2026-11-01 PV-20 amendment (parts built, not admitted) |

### C-01 (blocks work, owner question)

- ADR-0053, `docs/architecture/decisions/ADR-0053.md:232-233`: "1. **A4 ... harness identity: H-1.** - Every execution
  dispatched by a production Core, whatever its harness, runs under the PV-20 execution identity and inside its
  Core-held Job."
- ADR-0053 also says at `:221-222`: "amended by A4 (§7): every production-dispatched execution, whatever its harness,
  runs under the PV-20 identity".
- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:46`: "P20 builds **no** Archeus-owned OS-level sandbox.
  V1 isolation is the application-level boundary plus harness-provided sandboxes".
- V2 document, `:207`: "PV-20 considered (ADR-0051 §5)" (V2-A4 prerequisite; A4 is the browser phase).
- ADR-0051, `docs/architecture/decisions/ADR-0051.md:75-76`: "It is required before V2-A5 (desktop control) reaches
  production, and it is considered for V2-A4 (browser)."
- Why it matters: ADR-0053 makes PV-20 identity a condition of every production dispatch, including V1 Claude Code runs.
  V2 and ADR-0051 say PV-20 gates only V2-A5 (and is considered for A4). The code has `PRODUCTION_DISPATCH_ENABLED = False`
  (ADR-0051 amendment, `:141`), so under ADR-0053 H-1 no V1 production execution can dispatch, while V2 says V1 needs no
  sandbox.
- Resolution: owner decides whether H-1 reaches V1 production dispatch. If yes, V2 `:46`, `:207` and `:227` and ADR-0051
  `:75-76` change. If no, ADR-0053 `:233` is limited to V2 scope.
- Owner: yes (scope of a decided ADR against a decided register entry).

### C-02 (blocks work, owner question)

- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:442` (XR-14, decision text): "`--disallowedTools
  "mcp__*"` except opted-in servers; never `--allowedTools`". Same wording at `:51`.
- ADR-0052, `docs/architecture/decisions/ADR-0052.md:50`: "`--disallowedTools "mcp__*"` is passed, except for MCP servers
  opted in under ADR-0049."
- ADR-0052, `:67-68` (test requirement): "shows how the `mcp__*` deny behaves beside an opted-in server."
- ADR-0053, `docs/architecture/decisions/ADR-0053.md:318`: "No MCP opt-in is admitted to an isolated execution (confirmed
  by the owner, 2026-10-07)." The design doc repeats it at `docs/architecture/pv20-execution-isolation-design.md:181`.
- Why it matters: PV-22 (V2 `:501`) is built and observed in P20. Its acceptance per ADR-0052 needs a case with an opted-in
  server. ADR-0053 says no opt-in is admitted to an isolated execution, and C-01 may make every production execution
  isolated. The acceptance case cannot pass as written.
- Resolution: owner decides whether MCP opt-ins exist outside isolated executions. Then delete the opted-in acceptance case
  from ADR-0052 `:67-68` or restate it as "no opt-in admitted".
- Owner: yes.

### C-03 (misleads, owner question)

- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502` (PV-23 row): "terminal state refuses further edits;
  owner question = input-required".
- PV-23 note, `docs/research/2026-12-pv23-state-vocabulary-design-note.md:233` (section 10, question 1): "Display/API only,
  or a stored state? Recommend display/API only." Question 3 at `:235`: "Mission BLOCKED: input-required or working?"
- Owner index, `docs/research/2026-12-v2-owner-decisions-index.md:75` (PV23-Q1) and `:77` (PV23-Q3).
- Why it matters: the V2 row names one owner question (input-required). The note has ten; the first decision (display or
  stored) is the one that changes whether PV-28 can add a state. The index already records recommended answers, so the owner
  must confirm them. The row also omits Q1 (display or stored) that the owner index lists for PV-28 wording.
- Resolution: PV-23 row cites PV23-Q1 and PV23-Q3 as owner questions and links the note section 10.
- Owner: yes (Q1 and Q3 are owner calls; Q2 AUTH_REQUIRED is recommended "no").

### C-04 (misleads, not owner)

- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:502`: "terminal state refuses further edits" as the PV-23
  requirement.
- PV-23 note, `docs/research/2026-12-pv23-state-vocabulary-design-note.md:240` (question 8): "Should the writer refuse edits to
  terminal rows in `update()`? Recommend no change in PV-23." The same note's test 17 "pins current behaviour"
  and test 18 is "red today; only if Q8 says yes". Owner index `:82` (PV23-Q8): "No change in PV-23. File a separate card
  with a red test."
- Why it matters: a builder reading the V2 row would implement a writer refusal inside PV-23, which the note says to defer.
- Resolution: PV-23 row says "transitions out of terminal states refused (pinned by test 17); writer refusal in `update()`
  is a separate card (PV23-Q8)".
- Owner: no (the note and index already recommend it; the owner may still object, but no ruling is needed to fix the text).

### C-05 (misleads, owner question)

- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:249`: "Silero VAD v6 (MIT) natively;"
- V2 document, `:78` (section 1 item 13): "The Silero licence question is a separate open item ... not part of this row",
  and "It does not block the other PV-1 candidates (Silero, whisper.cpp, ...)".
- Licence register, `docs/research/2026-12-v2-licence-register.md:55` (row 13): "| CONFLICT | "CC BY-NC 4.0" (PyPI 6.1.0
  snippet, A0a) vs MIT (A0c:65, A0a:85) ... | PV-1 candidate |".
- A0a survey, `docs/research/2026-12-v2-a0a-survey.md:85`: "Treat as a conflict to close with the repo's release file".
- Register D1, `docs/research/2026-12-v2-licence-register.md:152`, already records "V2:249 says ... MIT" against A0a:85. Not in
  r61 or r62 as a finding (r62 checked only the quote of V2:78, R62-01).
- Why it matters: section 3.1 states MIT as settled, section 1 item 13 says the licence is open but not blocking, and the
  register lists it as a CONFLICT that blocks a PV-1 candidate. A reader cannot tell whether Silero may be benchmarked as
  a candidate.
- Resolution: V2 `:249` reads "Silero VAD v6 (model licence CONFLICT, register row 13)"; `:78` says whether a CONFLICT
  blocks a PV-1 candidate (the register says it does). Which licence applies is the owner's call (digest row 7 licence
  authority; register section 4 Q6, "Authority: none named").
- Owner: yes (licence authority, already parked in digest row 7; this finding is the V2 wording only).

### C-06 (misleads, not owner)

- ADR-0053, `docs/architecture/decisions/ADR-0053.md:221` and `:232`: "amended by A4 (§7)" and "1. **A4 ... harness identity**".
- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:200`: heading "### V2-A4" followed by "browser capability (production)" (the dash in the heading is replaced here).
- Owner digest, `D:/Archeus/.collab/runs/owner-digest-r60.md:104` (Q-R60-XR2): "ADR-0053 (lines ~221-222) requires PV-20" for
  the browser boundary. On this base the lines at `ADR-0053.md:221-222` are blocker A4 (harness identity). `grep -i browser`
  on ADR-0053 returns nothing, so the digest's XR-2 premise is not supported by that text.
- Why it matters: two documents use "A4" for different things; a reader of XR-2 takes the blocker as the browser gate.
- Resolution: rename ADR-0053's blocker labels to "blocker A4" or "PV-20 A4" in `:221-232`, and correct the digest's
  XR-2 row (the digest is outside this worktree; report to the owner, do not edit here).
- Owner: no.

### C-07 (misleads, not owner)

- V2 document, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:46` (XR-13 decision): "P20 builds **no** Archeus-owned OS-level
  sandbox", and section 1 item 4, `:69`, boundary cell: "P20 adds tests and threat entries, no sandbox".
- ADR-0051, `docs/architecture/decisions/ADR-0051.md:141` (amendment 2026-11-01): "PV-20 is built in parts and not admitted.
  The isolated config directory, the router `broker` step, the isolation authority and the `MxcLaunch` internals exist;
  `PRODUCTION_DISPATCH_ENABLED` is `False`".
- Code: `archeus/node/mxc.py:24`: `NATIVE_RUN_ENABLED = False`; `archeus/node/mxc.py:318`: `def spawn(policy: MxcPolicy, *, exe,
  job, backend=None, native_run=False) -> MxcProcess:`; `archeus/node/isolation.py:2221`: `def available(self):` in the
  Windows boundary.
- Why it matters: the V2 boundary cell says P20 adds no sandbox code, while the tree has PV-20 sandbox code (closed, behind
  fakes). A reviewer reading the V2 cell would expect none and treat the code as drift.
- Resolution: V2 `:69` boundary cell reads "P20 tests and threat entries; PV-20 parts already in tree, closed (ADR-0051
  amendment 2026-11-01)". `:46` keeps the 2026-10-03 decision and adds the amendment pointer.
- Owner: no (the 2026-11-01 owner ruling is recorded in ADR-0051).

## Parked items checked on this base (no new finding)

- Digest row 6, loopback versus named pipe: "The Claude CLI takes a loopback URL (harnesses/base.py:142) ... not verified".
  Verified here: `archeus/harnesses/base.py:142` returns `'ANTHROPIC_BASE_URL': 'http://127.0.0.1:%d'`. The broker docstring
  `archeus/node/broker.py:4-6` names "CLI -> execution-local HTTP bridge -> named pipe -> this broker", and `broker.py:292`
  is `class NativeTransport:`. The pipe is not built (`NativeTransport` refuses). The owner decision stays with digest row 6.
- Digest row 9 (PV-24 to PV-26 out of V2): the placement note `docs/research/2026-12-pv24-pv26-placement-note.md` section 4
  recommends option 2. The V2 rows `ARCHEUS_V2_ASSISTANT_LAYER.md:503-505` still list them V1.x parked. Parked by the digest;
  not re-raised.
- Placement note `:4` says PV-27 needs ADR-0054 and the V2 row says "ADR: no": already R61-04.
- Code cites checked and correct on this base: `entities.py:698` (Message), `:1040` (Task), `:1060` (`depends_on`),
  `:1007` (CAPABILITIES incl. `vision`), `:1013` (STOP_REASONS), `:1197`, `:1360` (revision fields); `executions.py:765`
  ("which then waits"); `work.py:306` (`ready_tasks`); `engine.py:82` (`_conflict`); `manager.py:256` (`_spawn`);
  `calls.py:74`; `adapter.py:215` (`tools.tool_argv`); `auth.py:41-42` (CSP, as quoted in XR-4).
  `archeus/core/policy/rules.py:36-41` sets `web=('ALLOW', None)` (matches V2 section 1 item 3).

## Counts

| Severity | Count | IDs |
|---|---|---|
| blocks work | 2 | C-01, C-02 |
| misleads | 5 | C-03, C-04, C-05, C-06, C-07 |
| cosmetic | 0 | none |
| Total | 7 | |

Owner questions: C-01, C-02, C-03, C-05 (C-05 only the licence authority already parked in digest row 7).

## Not checked

- ADR-0050, ADR-0049 and ADR-0037 in full. A contradiction that depends on their wording (for example the "by voice alone"
  text in digest 2.6 O8) is not checked here.
- The xr2, xr6, xr7, xr8 and xr9 notes, missing-seams, seam audit, pv13 status note, pv1 plan, licence primary sources:
  not opened. Digest rows 6 to 8 cover the seam and XR-2 conflicts from the owner side; their line cites were not re-verified.
- The pv20 design doc was searched, not read. Its status claims were compared only where the grep matched.
- No test was run. No network was used.
- `.collab/` (owner answers, runs) is not in this worktree; owner answers cited by the notes were not read.
