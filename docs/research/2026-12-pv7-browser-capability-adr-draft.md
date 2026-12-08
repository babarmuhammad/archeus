# Browser capability and boundary (PV-7, XR-2): ADR draft

Re-anchored 2026-12-08 (fyq1195), on base `5a498a8c`. Old text kept below. MOVED-CONFIRMED: `CAPABILITIES` at `archeus/core/domain/entities.py:1069` (was :1013; the checker's :1071 is a body line).

Citation check 2026-12-07 (fyq1126): GONE: `archeus/node/mxc.py:168` (`Bash` not in the file; no removing commit).

**Status:** DRAFT, not accepted. Not an ADR number yet. **BLOCKED** on an unresolved owner ruling: the PV-20 scope conflict between ADR-0051 section 5 and ADR-0053 A4 (owner index row PV20-ID). This draft does not pick a side on that conflict. Build is not authorised by this draft.
**Date:** 2026-12-03.
**Checkout read:** branch `pv20-fyq622`, base `c8345aa0`, read only. Every `file:line` below was read on that base. The XR-2 design note (`docs/research/2026-12-xr2-browser-boundary-design-note.md`) was written on base `001ae737`; where its line numbers drifted, the corrected line is cited here and the drift is named.
**Relates to:** PV-7 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:486`); XR-2 register (`ARCHEUS_V2_ASSISTANT_LAYER.md:349-359`); V2-A4 (`ARCHEUS_V2_ASSISTANT_LAYER.md:200-218`); ADR-0037 "Amended" (`docs/architecture/decisions/ADR-0037.md:75-82`); ADR-0050 section 6; ADR-0051 section 5; ADR-0052 mapping rows; ADR-0053 A4.
**Number:** ADR-0053 exists, so a new record would be ADR-0054 (not assigned here).
**Sibling:** the desktop word (PV-6, XR-6) has the same blocker and its own design note (`docs/research/2026-12-xr6-desktop-capability-design-note.md`). It is not drafted here.

## Context

1. **What the V2 document requires before A4.** The browser word, its policy action class and the XR-2 boundary are designed together in one ADR, "as a prerequisite of V2-A4" (`docs/architecture/decisions/ADR-0037.md:77-81`). V2-A4's prerequisites are ADR-0037 approved and implemented, the browser capability ADR, and "PV-20 considered (ADR-0051 section 5)" (`ARCHEUS_V2_ASSISTANT_LAYER.md:203-207`). The security boundary is an isolated profile never the user's real one, a request-level domain filter ("navigation-only is insufficient: F-5"), credentials only as placeholders, and "page text is never a command (ADR-0042 section 6)" (`ARCHEUS_V2_ASSISTANT_LAYER.md:208-212`). Acceptance is named at `:213-217`. ADR-0037 is still PROPOSED (`ADR-0037.md:3`), so its prerequisite is not met.

2. **The `browser` word is withdrawn from V1.** ADR-0037 "Amended" removes `browser` from P22 and records that nothing named `browser` exists in V1 that a harness could declare (`ADR-0037.md:81-82`). `CAPABILITIES` holds `code_edit`, `shell`, `web`, `long_context`, `vision` only (`archeus/core/domain/entities.py:1013`). `IMPLIED` maps `web` to the `web` class and has no browser row (`archeus/core/policy/rules.py:25`). Action classes are closed (`archeus/core/domain/actions.py:15-18`).

3. **Default policy.** Every class defaults to ASK; `read` and `web` are ALLOW in every profile (`archeus/core/policy/rules.py:37-39`). A new `browser` class would therefore be ASK by default, but `web` (where a browser would most likely sit today) is ALLOW. Host matching on an action exists (`rules.py:234-235`).

4. **What a browser tool would touch, and what V1 does today.** Each item was read on base `c8345aa0`.
   - **Page text as input.** The Claude Code stream translator keeps only `is_error` and `tool_use_id` from a `tool_result` (`archeus/harnesses/claude_code/adapter.py:113-117`). No marker stops page text from steering a later call. `ADR-0042.md:47-48` forbids parsing fetched text as a command, but is written for the command grammar. ADR-0050 section 6 says model text is never parsed into a tool call (`docs/architecture/decisions/ADR-0050.md:50-51`).
   - **Sessions and credentials.** A Claude Code execution runs under the user's OS identity, so it keeps the user's reach into credential stores (`docs/architecture/decisions/ADR-0051.md:82-89`). The isolated execution's config directory holds no account home (`ADR-0049.md:163-166`). The broker bridge drops cookie-type headers from forwarded requests (`archeus/node/broker_bridge.py:45`) and forwards only the broker token and forwardable headers (`broker_bridge.py:322-324`). The upstream credential is an `sk-ant-api` allow-list (`archeus/node/broker.py:31-33`, `:95-96`). Curl cookie flags are parsed as value flags (`archeus/core/execution/canonical.py:592`). No browser profile, cookie store or CDP client exists in `archeus/` (per the note; grep not re-run here).
   - **Host for policy.** A `WebFetch` host comes from the URL the model supplied (`canonical.py:413-418`). A `WebSearch` has no host (`canonical.py:419-420`). A `curl` host is the first argument containing a dot or `//` (`canonical.py:922`), so with `-o out.txt https://host/x` the policy host may be `out.txt`. This is UNVERIFIED (read from code, not run). A host filter must not rely on this path.
   - **Network.** The broker checks destination addresses only (`archeus/node/broker.py:214-215`), and its dispatch flag is off (`broker.py:69`). The MXC policy denies egress for execution processes (`archeus/node/mxc.py:168`). Claude Code's `Bash` network is not OS-confined (`ADR-0051.md:25`). No host allow-list exists in V1.
   - **Core loopback.** An execution peer attested as inside an execution boundary receives no user-device authority and is refused every effect (`ADR-0053.md:146-147`). Origin enforcement is off (`archeus/api/origin.py:17`; the enforcement branch is `archeus/api/server.py:511-514`).
   - **Tools the adapter offers.** `argv()` passes no tool-removal flags; the hook is the only gate, matcher `*` (`adapter.py:193-196`, `:207-210`). ADR-0052 replaces this with a mapped `--tools` list and requires V2-A4 to add mapping rows for its tools (`ADR-0052.md:97-98`).
   - **Telemetry.** The research rates X1 to X3 as telemetry on by default ([S], `docs/research/2026-10-external-research.md:140-142`). Browser Use's domain filter covers navigation only (`external-research.md:303`). Telemetry rows are an XR-9 decision (`docs/research/2026-12-xr9-telemetry-gate-design-note.md`).

5. **Precedent for the boundary.** ADR-0050 section 6 says browser and desktop control exist only as harness capabilities declared through the descriptor, routed, policy-checked and approved (`ADR-0050.md:46-49`), and narrow typed integrations are preferred (`ADR-0050.md:52`).

6. **The PV-20 conflict (the blocker).** This draft does not resolve it.
   - ADR-0051 section 5 says PV-20 (an Archeus-owned OS sandbox) "is required before V2-A5 ... and it is considered for V2-A4 (browser)" (`ADR-0051.md:73-76`).
   - ADR-0051's 2026-10-07 note, item 9, says that under ADR-0053 A4 "every execution a production Core dispatches, whatever its harness, runs under the PV-20 execution identity", and that a harness which cannot launch there is not eligible (`ADR-0051.md:155-161`).
   - ADR-0053 section 7 records the same rule as H-1 (`ADR-0053.md:232-234`), and section 6 restates it as "amended by A4 (§7)" (`ADR-0053.md:221-222`).
   - The label "A4" means V2-A4 in one text and "harness identity, blocker A4" in the other. The r62 contradictions note records this (`docs/research/2026-12-v2-contradictions-r62.md:50`, `:139-142`). The owner index lists the open question as PV20-ID (`docs/research/2026-12-v2-owner-decisions-index.md:148`). The index's AUD-D1 entry reads the first text as settled (`2026-12-v2-owner-decisions-index.md:54`), but PV20-ID says the texts disagree.
   - Code state: `PRODUCTION_DISPATCH_ENABLED = False` (`archeus/node/isolation.py:56`). The PV-20 native listener run is not done (`docs/research/2026-12-v2-seam-audit.md:56`).

7. **Owner status.** XR-2 is OPEN (`ARCHEUS_V2_ASSISTANT_LAYER.md:349`). The owner index ranks it as item 4 (`2026-12-v2-owner-decisions-index.md:16`), with its build waiting for item 6, the PV-20 ruling (`:18`). Row V2-XR2 is at `:33`. The owner digest addendum (row 6) is outside this worktree and was not read.

## Decision options

Three options, from the XR-2 design note (section 3). Each is measured against the V1 mechanisms that exist: the approval gate, the broker allow-list (no host list exists), the origin gate (off), and PV-20 (not admitted).

**Option 1. Web only, no `browser` word.** The A4 scope narrows to `WebFetch` and `WebSearch`, class `web`, under the existing hook and an optional host rule (`rules.py:234`).
- Cost: S.
- Respects: ADR-0037 "Amended" (no new word), ADR-0050 section 6, and the `web` row of ADR-0052 (`ADR-0052.md:39`).
- Strains: XR-2 requirements (a) are not met. The host seen is the one the model passed to `WebFetch`. There is no profile, no click and no form submit. The owner would have to record this as a scope change in the register.

**Option 2. XR-2 (a) in full.** A `browser` word with its own action class, default ASK. The class goes into `RULE_CLASSES` and `IMPLIED` (`rules.py:25`), and any class not named in a profile defaults to ASK (`rules.py:38`). The browser runs CDP primitives only, in a profile Core creates outside any account home (pattern of `ADR-0049.md:163-166`). It needs a request-level filter, the XR-9 telemetry rows for the chosen component, and ADR-0052 mapping rows for its tools (`ADR-0052.md:97-98`).
- Cost: L. V1 has no request-level filter. The filter needs either a new local proxy the browser is pinned to, or P23 egress (`ADR-0053.md:215`, `:441`).
- Respects: the ADR-0037 text as written.
- Strains: ADR-0053 A4 until the PV-20 ruling (section 6 above). It bounds the effect of injected page text but cannot stop it, because ADR-0042 section 6 does not cover tool output.

**Option 3. XR-2 (c), defer.** Nothing is decided. The `browser` word stays undefined and A4 waits.
- Cost: S now. A4's date then depends on the PV-20 ruling and P23. The register says it is safe to stay open until A4 (`ARCHEUS_V2_ASSISTANT_LAYER.md:359`).
- Respects: every ADR as written.
- Strains: leaves the owner question unanswered.

## Recommended option

**Option 2 as the requirement text, with no build.** Record XR-2 (a) as the A4 boundary text now. Build nothing until three things are true:
1. the owner rules on the PV-20 scope conflict (PV20-ID);
2. a request-level filter mechanism is chosen (P23 egress or a new local proxy); and
3. the XR-9 telemetry rows pass for the exact browser component and version.

Why: it makes XR-2 answerable without asking for code, it matches the owner index's option (a), and it fixes the boundary before the phase starts. It differs from the index in one point: the index treats the boundary as a decision only, but V1 has no filter to build on, so the cost is L and the build depends on PV-20 and P23. Option 1 is the fallback if the owner wants a cheaper A4 and accepts the narrower boundary. Option 3 is safe only if nothing else needs the word first.

## Consequences

- No code, schema, policy row or test changes under this draft. `CAPABILITIES` (`entities.py:1013`), `ACTION_CLASSES` (`actions.py:15-18`) and `IMPLIED` (`rules.py:25`) stay as they are until a later build.
- If option 2 is accepted, the browser word and action class are added in the same change as ADR-0052 mapping rows (`ADR-0052.md:97-98`), and the ADR-0037 "Amended" text is cited, not edited.
- PV-14 (telemetry-off verification, index item 1) depends on the same component and waits on XR-9.
- The `A4` label clash in ADR-0053 (`ADR-0053.md:221-232`) should be renamed in the ADR text, as the r62 contradictions note recommends (`docs/research/2026-12-v2-contradictions-r62.md:141-142`). This draft does not edit ADR-0053.
- ADR-0050, ADR-0051, ADR-0052 and ADR-0053 need no change from this draft.
- The XR-6 desktop word (PV-6) is blocked by the same PV-20 ruling (`ARCHEUS_V2_ASSISTANT_LAYER.md:485`) and is not affected by the choice here.

## What this draft does NOT decide

- The PV-20 scope (ADR-0051 section 5 against ADR-0053 A4). Owner ruling PV20-ID.
- The request-level filter mechanism, its owner, or whether P23 egress or a local proxy is used.
- The profile location, its creation and deletion, or its interaction with Browser Harness and Browser Use (the V2 document says the Browser Use `Agent` is not used, `ARCHEUS_V2_ASSISTANT_LAYER.md:217`).
- How credential placeholders reach a page without the model seeing the secret.
- Downloads, uploads, form submits, logins, `file://` and loopback reach. These are open owner items below.
- Whether Claude Code's `WebFetch` sends cookies or follows redirects or sub-resources (UNVERIFIED; not in the repo).
- The desktop word (PV-6, XR-6), the ADR-0037 approval (owner index item 5, `2026-12-v2-owner-decisions-index.md:17`), or any V2 build.
- Whether a browser inside an execution would be attested as one (depends on PV-20, not admitted).

## Alternatives considered

| Option | For | Against |
|---|---|---|
| 1. Web only, no `browser` word | S cost; no new word; no new mechanism | host seen is the model's, no profile, no click, no form submit; scope change |
| 2. XR-2 (a) in full (recommended as text) | answers the boundary; matches the register and the owner index | L cost; no request-level filter exists; build blocked on PV-20 and P23 |
| 3. Defer (XR-2 (c)) | no decision needed now | leaves the owner question open; A4 date unknown |

## Test names (not written here)

These are the acceptance items named in the V2 document, copied so the ADR can be checked. No test code is written by this draft.
- Domain-filter escape: `fetch` or XHR to an unlisted host is blocked (`ARCHEUS_V2_ASSISTANT_LAYER.md:214`).
- Profile isolation test (`:215`).
- Telemetry-off proof (`:216`).
- The Browser Use `Agent` is not used (`:217`).
- Evidence: a test suite plus a network capture (`:218`).
- Option 2 only: ADR-0052 mapping completeness for the browser tools (`ADR-0052.md:97-98`).

## Open questions for the owner

These are copied from the XR-2 design note and the owner index. No new questions are added. Where the note gives no recommendation, none is given here.

1. **XR-2 boundary text (note section 5; index V2-XR2).** Accept XR-2 option (a) as the A4 boundary text, with no build before PV-20 is ruled on and a request-level filter mechanism is chosen? Recommendation: yes.
2. **PV-20 scope (PV20-ID; index item 6; note section 4 item 1).** Does every production-dispatched execution, including a browser harness, run under the PV-20 identity? Recommendation (index): owner rules before any browser or desktop build. This draft picks no side.
3. **Action class (note section 4 item 2).** Its name, default ASK, and whether it appears in every profile (`rules.py:46-54`). No recommendation in the note.
4. **Request-level filter (note section 4 item 3).** Which process sees each request, and who owns the mechanism (P23 egress or a new local proxy). The note says a host allow-list must not depend on the argv heuristic at `canonical.py:922`. No recommendation in the note.
5. **Profile (note section 4 item 4).** Location, creation, deletion, and why it is never the user's Chrome profile (`ARCHEUS_V2_ASSISTANT_LAYER.md:209`). No recommendation in the note.
6. **Credentials (note section 4 item 5).** How a placeholder reaches a page without the model seeing the secret. No recommendation in the note.
7. **Downloads and uploads (note section 4 item 6).** Allowed or not, target path (workspace or outside), and whether a downloaded file may later run. No recommendation in the note.
8. **Loopback and `file://` (note section 4 item 7).** Whether a browser may reach `127.0.0.1` Core or any `file://` URL. The note says it must not reach Core loopback (`ADR-0053.md:146-147`). No recommendation beyond that.
9. **Form submits and logins (note section 4 item 8).** Whether either is allowed at all, and whether each is ASK. No recommendation in the note.
10. **Telemetry rows (note section 4 item 9).** The XR-9 rows for the exact browser component and version. Recommendation: none in this draft; see the XR-9 note section 3.2.
11. **Verification (note section 4 item 10).** The domain-filter escape and profile-isolation tests (`ARCHEUS_V2_ASSISTANT_LAYER.md:214-215`). No recommendation in the note.
