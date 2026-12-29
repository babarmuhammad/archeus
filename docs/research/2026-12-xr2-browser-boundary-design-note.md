# XR-2 browser boundary: design note

Status: design note, docs only. Dated 2026-12-03. Base 001ae737 (branch pv20-fyq574, cut from pv20-int36).
No code, no tests and no existing document changed. Every fact is cited as repo-relative path:line
and was checked in this worktree on the date above. Behaviour of third-party browser products is not
in the repo; it is marked UNVERIFIED (research claims) or UNKNOWN. "A4" means V2-A4 unless it is
written "ADR-0053 A4", which is that ADR's own amendment with the same letter.

## 1. What XR-2 asks

The register entry, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:349-359`:

> **XR-2 — what declaring `browser` requires** — OPEN (plan §33 Q18)
> - **(a)** an action class + an isolated profile + a request-level filter + telemetry off:
>   complete, and the most work;
> - **(b)** an action class only, the rest per harness: uneven;
> - **(c)** keep it undefined until A4.
> - **Owner:** user · **Phase:** written as the browser capability ADR before A4.
> - **Blocks V1:** no (`browser` withdrawn) · **Blocks V2:** A4 · **Safe to stay open:** yes, until A4.

V2-A4 names XR-2 as its boundary decision at `ARCHEUS_V2_ASSISTANT_LAYER.md:202`. Its prerequisites
(`:203-207`) are ADR-0037 approved and implemented, a browser capability ADR, and "PV-20 considered
(ADR-0051 §5)". Its security boundary (`:208-212`) is an isolated profile, never the user's real one;
a request-level domain filter ("navigation-only is insufficient: F-5"); credentials only as
placeholders; and "page text is never a command (ADR-0042 §6)". Acceptance (`:213-217`) is a
domain-filter escape test, a profile-isolation test, a telemetry-off proof, and "the Browser Use
`Agent` is not used".

The same four requirements appear as the research input in `docs/architecture/decisions/ADR-0037.md:58-62`.
ADR-0037 "Amended" (`:77-81`) withdraws `browser` from P22 and says its word, action class and boundary
are designed together "as a prerequisite of V2-A4". The owner index lists it as item 7 at
`docs/research/2026-12-v2-owner-decisions-index.md:19` and as V2-XR2 at `:32`, recommending option (a).

The rule the boundary sits under is `ADR-0050.md:46-52` (§6): browser and desktop control exist only as
harness capabilities declared through the descriptor, routed, policy-checked and approved (ADR-0007);
model text is never parsed into a tool call; narrow typed integrations are preferred.

## 2. What a browser tool in V2-A4 could touch

Each row says what V1 does today and whether the browser case is known. "KNOWN" means the repo states it
or the code shows it. "UNKNOWN" means it does not.

| Surface | What the repo shows | Status |
|---|---|---|
| **Page content as untrusted input** | No untrusted-content marker covers tool output. The Claude Code stream translator keeps only `is_error` and `tool_use_id` from a `tool_result` (`archeus/harnesses/claude_code/adapter.py:113-117`). `ADR-0042.md:47-48` forbids parsing fetched text as a command, but that rule is written for the voice and command grammar. The `untrusted` marker is only a reference item (`ARCHEUS_V2_ASSISTANT_LAYER.md:543`). Nothing in V1 stops page text from steering a later tool call. The only brakes are action classes and approval. | KNOWN: no mechanism exists. UNKNOWN: how well the model resists injected instructions. |
| **Logged-in sessions, cookies, accounts** | A Claude Code execution runs under the user's OS identity and keeps the user's reach into credential stores (`ADR-0051.md:82-89`, finding G1). The isolated execution's config dir is not the account home (`ADR-0049.md:163-166`). The broker drops cookie headers from forwarded requests (`archeus/node/broker_bridge.py:45`, `:323`). Curl cookie flags are parsed as value flags (`archeus/core/execution/canonical.py:592`, `:600`). No browser profile, cookie store or CDP client exists in `archeus/` (grep). Research X2 says Browser Harness attaches to a real logged-in Chrome profile (`docs/research/2026-10-external-research.md:141`, [S]). | KNOWN for the Claude Code path. UNKNOWN whether Claude Code's `WebFetch` sends cookies (not in repo). |
| **Downloads** | `curl` and `wget` without a send flag are class `web`; with one they are `external_comm` (`canonical.py:74-75`, `:919-924`). File writes are `write_repo`, inside the workspace or classed by path (`canonical.py:405-412`, `executions.py:1091-1094`). | Classification KNOWN. A browser download path UNKNOWN (not documented). |
| **Form submits** | A send flag on `curl` makes it `external_comm` (`canonical.py:923`). Data flags are value flags (`canonical.py:589-591`). No V1 action class describes a page form submit. | UNKNOWN for a browser. KNOWN for `curl`. |
| **Local files** | `Read`, `Glob`, `Grep` are `read` and `Write`, `Edit` are `write_repo`, classed by workspace path (`canonical.py:405-412`; `executions.py:1093`). Nothing names `file://`. | UNKNOWN whether a browser tool would reach `file://`. |
| **Core's own API over loopback** | Core listens on loopback and checks origin (`archeus/api/auth.py:117-124`, `archeus/api/server.py:488`). Origin enforcement is off by default (`archeus/api/origin.py:17`; the enforcement branch is `server.py:511-514`). An execution peer that is attested as inside an execution boundary is refused (`ADR-0053.md:146-147`). | KNOWN for the rule. UNKNOWN whether a browser inside an execution would be attested as one: that depends on PV-20, which is not admitted. |
| **Network reach** | The broker checks only provider calls, as an address check with no host list (`archeus/node/broker.py:214-264`). Its dispatch flag is off (`broker.py:69`). MXC denies egress for execution processes (`archeus/node/mxc.py:168`, `:171`). Claude Code's `Bash` network is not OS-confined (`ADR-0051.md:24-27`; `ARCHEUS_V2_ASSISTANT_LAYER.md:69`). See also `docs/research/2026-12-xr9-telemetry-gate-design-note.md:64-79`. | KNOWN. No host allow-list exists in V1. |
| **Domain filter** | Policy can match an action's host (`archeus/core/policy/rules.py:234-235`). A `WebFetch` host comes from the URL the model supplied (`canonical.py:413-418`). A `curl` host is the first argument with a dot (`canonical.py:919-924`, and the comment at `:920`). A `WebSearch` has no host (`:419-420`). Redirects and sub-resource loads are not seen. | KNOWN for the fields. UNKNOWN whether a browser or `WebFetch` follows redirects or loads sub-resources. |
| **Default policy for `web`** | `web` is ALLOW in every profile (`rules.py:36-41`). The Claude Code adapter offers `WebFetch` and `WebSearch` today, because `argv()` passes no tool flags (`adapter.py:207-210`; the planned `--tools` appears only in the docstring, `:4-7`). The only gate is the `PreToolUse` hook on matcher `*` (`adapter.py:193-196`). | KNOWN. P20 (ADR-0052) replaces this with a mapped `--tools` list. |

One finding from reading the code, not run: the curl host heuristic at `canonical.py:922` takes the first
non-flag argument that has a dot. For `curl -o out.txt https://host/x`, that may be `out.txt`, so the
policy host would be wrong. This is UNVERIFIED. If it holds, a host-based filter cannot rely on this
path.

## 3. Boundary options

Three options. Each is stated against the V1 mechanisms that exist: the approval gate (ASK by default
for every action class, `rules.py:36-38`), the broker allow-list (none for hosts; the broker has only an
address check and an `sk-ant-api` credential allow-list, `broker.py:31-33`, `:95`), the origin gate
(off, and it covers only Core's own API, `origin.py:17`), and execution isolation PV-20 (`ADR-0051.md:73-78`).
XR-2 option (b) is not offered as a separate option. It leaves the filter and profile to each harness,
which the register already calls uneven.

**Option 1. Web only, no `browser` word.** The A4 scope narrows to `WebFetch` and `WebSearch`, class
`web`, under the existing hook and an optional host rule (`rules.py:234`).
- Cost: S.
- Respects: ADR-0037 "Amended" (no new word), ADR-0050 §6, and the `web` row of ADR-0052 (`ADR-0052.md:39`).
- Strains: XR-2 requirements (a) are not met. The host seen is only the one the model passed to `WebFetch`.
  There is no profile, no click and no form submit. This is a scope change the owner would have to
  record in the register.

**Option 2. XR-2 (a) in full.** A `browser` word with its own action class, default ASK. The class is added to
`RULE_CLASSES` (`archeus/core/domain/actions.py:16`) and mapped in `IMPLIED` (`rules.py:25`). Any class not
named in a profile defaults to ASK (`rules.py:38`). The browser runs CDP primitives only, in a profile Core
creates outside any account home, with the pattern of `ADR-0049.md:163-166`. It needs a request-level
filter, and telemetry rows from XR-9 for the chosen component. It also needs `ADR-0052` mapping rows for its
tools (`ADR-0052.md:97-98`).
- Cost: L. V1 has no request-level filter. The broker is an address check, and the egress deny applies only to
  execution processes (`mxc.py:168`). The filter needs either a new local proxy the browser is pinned to, or
  P23 egress (`ADR-0053.md:215`, `:441`).
- Respects: the ADR-0037 text as written. Strains ADR-0053 A4 until PV-20 is admitted (see the conflict in
  section 4). Bounds the effect of injected page text but cannot stop it: ADR-0042 §6 does not cover tool output.

**Option 3. XR-2 (c), defer.** Nothing is decided. The `browser` word stays undefined and A4 waits.
- Cost: S now, and A4's date depends on PV-20 and P23. The index says it is safe to stay open until A4.
- Respects: every ADR as written, with no new mechanism.
- Strains: nothing in the repo. It does leave the owner question unanswered, which the task asks to avoid.

## 4. What A4 needs decided before any build

1. **The conflict on PV-20.** `ADR-0051.md:75-76` says PV-20 is "considered for V2-A4". ADR-0053 A4
   (`ADR-0053.md:221-222`, and the note at `ADR-0051.md:155-161`) says every production-dispatched execution,
   "whatever its harness", runs under the PV-20 identity, and a harness that cannot launch there is not eligible.
   A browser harness dispatched in production is such an execution. The owner index (AUD-D1, `:53`) reads the
   first reading as settled. The two texts disagree and need one ruling.
2. **The action class:** its name, default ASK, and whether it appears in every profile (`rules.py:46-54`).
3. **The request-level filter:** which process sees each request, and who owns the mechanism (P23 egress, or a
   new local proxy). A host allow-list must not depend on the argv heuristic in section 2.
4. **The profile:** location, creation, deletion, and why it is never the user's Chrome profile (`V2 doc :209`).
5. **Credentials:** how a placeholder reaches a page without the model seeing the secret. V1 has no such
   mechanism (grep). The broker's cookie drop (`broker_bridge.py:45`) covers only the provider path.
6. **Downloads and uploads:** allowed or not, the target path (workspace or outside), and whether a downloaded
   file may later run (a later `exec`).
7. **Loopback and `file://`:** whether a browser may reach `127.0.0.1` Core or any `file://` URL. Core
   loopback from an execution is refused under ADR-0053 R1-A (`ADR-0053.md:146-147`), so the browser must not
   be able to reach it.
8. **Form submits and logins:** whether either is allowed at all, and whether each is ASK.
9. **Telemetry rows:** the XR-9 rows (model calls, update checks, crash reports, usage telemetry) for the exact
   browser component and version (`XR-9` note, section 3.2).
10. **Verification:** the domain-filter escape test and profile-isolation test named at `ARCHEUS_V2_ASSISTANT_LAYER.md:214-215`.

## 5. Recommendation

**Adopt option 2 (XR-2 (a)) as the requirement text now, and build nothing until three things are true:**
the owner rules on the PV-20 conflict in section 4 item 1; a request-level filter mechanism is chosen; and the
XR-9 rows pass for the exact component. This makes XR-2 answerable without asking for code. It agrees with the
owner index's option (a). It differs in one point: the index treats the boundary as a decision only, but V1 has
no filter to build on, so the cost is L and the build is blocked on PV-20 and P23.

Owner question: "Accept XR-2 option (a) as the A4 boundary text, with no build before PV-20 is ruled on and a
request-level filter mechanism is chosen?" Recommended answer: yes.

## 6. What could not be verified

- No browser was run and no network call was made. How any browser product or Claude Code's `WebFetch` handles
  redirects, sub-resources, cookies, downloads, `file://` or forms is UNVERIFIED or UNKNOWN.
- The Browser Use and Browser Harness claims (navigation-only filter, real-profile attach, telemetry on by
  default) are research claims tagged [S] at `docs/research/2026-10-external-research.md:140-142`, `:303`. They
  were not re-checked against upstream code.
- The curl host heuristic (section 2) was read from code and not run.
- "A4" is used for two things. ADR-0053 A4 (`ADR-0053.md:221`) is not V2-A4. This note keeps them apart by wording.
- PV-20 status: the seam audit records that the native listener run is not done (`docs/research/2026-12-v2-seam-audit.md:56`).
- `.collab/runs/owner-answers-r52.md` is not in this worktree (the owner index cites it at `:7`).
- Section 13 of the V2 document is not in this worktree (owner index SEAM-Q1, `:126`). The missing-seams note
  (`docs/research/2026-12-v2-missing-seams-design-note.md`) has no browser text beyond the PV-20 and P6 items.
- Whether a user-level policy row in the database overrides the `web` ALLOW default is not in the repo.
- Whether `PreToolUse` hooks fire for `WebFetch` inside subagents is documented in ADR-0052 (`:19-20`) but not verified here.
