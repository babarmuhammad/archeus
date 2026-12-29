# PV-12: own-call retry rule for streams (design note, 2026-12-02)

Status: design only. Nothing here is decided and nothing is measured. No code, no tests, no schema change, no migration. The owner questions in §9 are open. This note does not start V1.x work and does not authorise any V2 production phase.

Scope: PV-12 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` row at `:537`): an own-call retry rule for streams, "retry only before the first byte; mid-stream errors raised", source F-45 (Fury, X13, `docs/research/2026-10-external-research.md:343`). The row's prerequisite is "own calls streaming". PV-12 is the matching retry rule for PV-11 (`:536`), and `2026-12-pv4-spoken-output-design-note.md` §12 item 3 and §7 name it as needed before PV-11 can be built. This note checks whether the code has a retry at all, whether own calls stream, and what the rule would have to touch.

Base: branch `archeus-v1-rearchitecture` at commit `647e632c` (worktree `v2note-k`). Line numbers below were read at that commit.

Tags used:
- **PINNED path:line**: read in this run at the base commit.
- **SURVEY**: taken from the V2 doc, the external research or another note, not re-read in code.
- **INFERRED**: a reasoned reading that was not checked by running code, or a claim about code not read in full.
- **PROPOSED**: a rule or change this note recommends. The owner confirms it (§9).

Terms used in this note, because the word "retry" carries three meanings in the sources:
- **R-invalid**: Core asks the same own call again when the reply fails the schema or the caller's check. This exists (ADR-0006 as cited by the code).
- **R-transport**: the adapter or Core asks the same call again after a provider or CLI failure such as a 429. This does not exist.
- **R-stream**: the rule in PV-12 itself, retry only before the first streamed byte. This needs streaming, which own calls do not have.

---

## 1. Summary

- Own calls have one retry, R-invalid, and it is in Core: `archeus/core/calls.py:139-163` runs at most `ATTEMPTS = 2` (`:40`) attempts, and only when the reply fails `_problems` (`:156` invalid branch [STALE: re-check, was :146; line 146 is now the adapter-error check]). Any adapter error (`res.error`, `:140-145`) ends the call on the first attempt. So there is no R-transport today, and PINNED absence: no `retry`, `backoff` or `429` handling in `archeus/` or `claude_sessions/` outside tests and UI text (grep).
- Own calls do not stream. The Claude Code own-call adapter asks for `--output-format json` (`archeus/harnesses/calls.py:98-99`), and the shared runner waits for the whole process with `p.communicate(input=..., timeout=...)` (`claude_sessions/llmcall.py:138`). The Pi caller runs the same runner (`archeus/harnesses/calls.py:167` [STALE: re-check, line not re-pinned]). The stream exists for executions (`archeus/harnesses/claude_code/adapter.py:146` [STALE: re-check, line 146 is now `self._stopped = set()`; stream-json is at :24], `stream-json`), not for own calls.
- So R-stream has no input today. Nothing can receive a first byte, so "before the first byte" has no meaning for an own call yet. The rule can only become real with own-call streaming, which PV-11 needs.
- Recommendation (PROPOSED): keep PV-12 parked. Do not add a transport retry now. Decide the two open points that do not need streaming (§9 Q2, Q4, Q6) when the owner next reviews the own-call path, and build R-stream together with own-call streaming and PV-11, not before.

---

## 2. Facts the design rests on

### 2.1 The one retry in Core is R-invalid

- `archeus/core/calls.py:40` `ATTEMPTS = 2`, with the comment "Invalid structured output is retried once, then the call fails (ADR-0006 ...)" (`:37-39`, PINNED).
- The spec is built once, before the loop: `archeus/core/calls.py:130-132` (`base.CallSpec(... prompt=prompt ...)`). The loop at `:134` calls `adapter.call(spec)` with the same spec on every attempt (`:136`). Nothing about the first failure is added to the second prompt (PINNED: the spec is not rebuilt in the loop).
- A transport error returns at once: `archeus/core/calls.py:140-145` records the end with `attempts=attempt` and returns `Called(... res.error ...)`. The loop does not continue, so an error on attempt 1 is never retried (PINNED).
- An invalid reply goes to `_problems` (`:146`) and, if non-empty, to the next attempt. After the last attempt the call ends `invalid` (`:149`, `attempts=ATTEMPTS`).
- Usage is summed across attempts with `_add(..., first=attempt == 1)` (`:139`, `:155-163`), so a retry's cost is recorded.

### 2.2 Adapters map failures to four error words and no more

- `archeus/harnesses/base.py:164-172`: `CallResult.error` is `None` on success, else one of `unavailable`, `model_unavailable`, `timeout`, `failed` (the docstring, PINNED).
- `archeus/harnesses/calls.py:47-56` `_failed(r)`: `timed_out` becomes `timeout` (`:49-50`), a missing return code becomes `unavailable` (`:51-52`), a model-refusal text becomes `model_unavailable` (`:54-55`), and everything else becomes `failed` (`:56`). There is no rate-limit or overload class (PINNED). A 429 from the provider therefore arrives as `failed` with the reason text, the same as a bad flag.
- The reason text is the only signal: `claude_sessions/llmcall.py:62-94` `failure_reason` takes the JSON envelope's `result`, `error` or `message` field, and falls back to the raw text (PINNED).

### 2.3 Own calls do not stream

- Claude Code own call: `archeus/harnesses/calls.py:94-99` builds `--output-format json` (and `--json-schema` for a schema), then `run_headless` (`:113-114`). The result is parsed after the process ends (`:117-125`, `json.loads(r.stdout)`, PINNED).
- Pi own call: `archeus/harnesses/calls.py:160-172`, same runner, `run_headless` at `:167`, parse after end (PINNED).
- The shared runner: `claude_sessions/llmcall.py:97-165`. `subprocess.Popen` with `stdout=PIPE` and `stderr=STDOUT` (`:113-115`), then `p.communicate(..., timeout=timeout)` at `:138`. It returns one `Result` after the process ends (PINNED). PV-4 §12 item 3 reads the same line (`pv4` note, `llmcall.py:138`), and this note agrees.
- Execution streams are a different path: `archeus/harnesses/claude_code/adapter.py:146` [STALE: re-check, line 146 is now `self._stopped = set()`; stream-json is at :24] starts `claude -p --output-format stream-json`, and the adapter tails the file (`:24`, PINNED). R-stream would only touch the execution path if the rule were applied there, which PV-12 does not say.

### 2.4 What the sources say about the rule

- F-45 and the Fury entry: "Retry a 429 only before the first streamed byte; raise mid-stream errors, never truncate" (`docs/research/2026-10-external-research.md:343`, SURVEY). The same file's table at `:386` lists the rule as "V1.x, if own calls ever stream" (SURVEY).
- The V2 doc row (`ARCHEUS_V2_ASSISTANT_LAYER.md:537`): "retry only before the first byte; mid-stream errors raised", class V1.x, prerequisite "own calls streaming", status "parked (deferrable indefinitely)" (PINNED).
- ADR-0022 (own calls) names no retry rule and no streaming (grep for `retry`, `stream`, `timeout` in `docs/architecture/decisions/ADR-0022.md` finds only the "ADR-0006's retry-once-then-ask applies" sentence at line 19, PINNED). So the only retry rule in the ADRs is R-invalid, and it is cited, not written out, in ADR-0022 line 19. `ADR-0006.md` does not contain the words "retry" or "once" (grep, PINNED), so the code's citation at `archeus/core/calls.py:37-39` points at text the ADR does not hold (SURVEY of the ADR wording beyond grep: INFERRED that the rule was stated elsewhere).

### 2.5 Timeouts

- The own-call timeout is 600 s by default: `archeus/core/calls.py:37` `DEFAULT_TIMEOUT_S = 600`, passed as `limits={'timeout_s': ...}` (`:131`). The runner kills the process on timeout and returns `timed_out` (`claude_sessions/llmcall.py:151-155`, PINNED).
- A timeout is `error='timeout'` (`archeus/harnesses/calls.py:49-50`), so under today's code it ends the call at once (`archeus/core/calls.py:140-145`).

---

## 3. What PV-12 must answer

1. Is there a retry to change, and where? (§2.1: only R-invalid, in Core.)
2. Can a "first byte" exist for an own call? (§2.3: not today.)
3. Which error classes may be retried, and how is a 429 recognised? (§2.2: no class; only text.)
4. Does a retry change the cost and the audit trail? (§2.1: usage is summed; the end record carries `attempts`, PINNED.)
5. Does a retry interact with the timeout? (§2.5.)

---

## 4. Options, with a recommendation

### Option A: keep PV-12 parked, no code (PROPOSED, recommended now)

No transport retry. R-invalid stays as it is. The row stays parked, with the prerequisite (own-call streaming) spelled out in the V2 doc. Cost: none. Risk: a provider 429 fails an own call once, as it does today. That is the current behaviour and it is correct until a 429 rate is measured.

### Option B: a transport retry for non-streamed own calls now

Add a `rate_limited` class in `_failed` (`archeus/harnesses/calls.py:47-56`) from a measured envelope sample, and a retry in `archeus/core/calls.py` around `:140-145`, retrying only that class, at most once, with the attempt recorded. Rejected for now: no sample of a real 429 envelope exists in the repo (INFERRED: the CLI's 429 text was not checked; the envelope shape is read from `failure_reason` only), and a retry of a full non-streamed run can add up to another 600 s.

### Option C: R-stream with own-call streaming (the row's intended form, later)

Once an own call streams, retry is allowed only while no byte has been delivered to the caller, and a mid-stream error is raised with what was received, never truncated and never retried. The rule then has a real input. It cannot be built before streaming exists, so it belongs with PV-11 and the stream decision (§9 Q5).

### Recommendation

Option A now. Option C with PV-11, when the owner decides own-call streaming. Option B only after a measured 429 sample, as its own V1.x item.

---

## 5. V1 seams (what the code says)

| seam | V1 file:line | gated | work or decision needed | owner decision |
|---|---|---|---|---|
| Only R-invalid exists | `archeus/core/calls.py:139-163` | PV-12, PV-11 | no change now (Option A) | yes (Q1) |
| Transport errors end on attempt 1 | `archeus/core/calls.py:140-145` | PV-12 (Option B) | a retry only for a classed error, if built | yes (Q2) |
| 429 has no error class | `archeus/harnesses/calls.py:47-56`; `archeus/harnesses/base.py:164-172` | PV-12 (Option B) | a measured sample first, then one class | yes (Q2) |
| Retry prompt has no failure text | `archeus/core/calls.py:130-136` | R-invalid quality | add the failed check's first line to attempt 2 (a prompt change) | yes (Q6) |
| Own calls buffer the whole run | `claude_sessions/llmcall.py:138`; `archeus/harnesses/calls.py:98-99`, `:167` | PV-12 (Option C), PV-11 | own-call streaming, a separate decision | yes (Q5) |
| Timeout is terminal | `archeus/core/calls.py:37`, `:131`; `archeus/harnesses/calls.py:49-50` | PV-12 | keep terminal (Q4) | yes (Q4) |

---

## 6. Failure modes

| # | Failure | Effect | Guard |
|---|---|---|---|
| F1 | A retry is added for every error | a permission or flag error repeats, doubling cost | retry only a classed error (Option B) |
| F2 | A retry after a timeout | up to 2 x 600 s per call | timeout stays terminal (Q4) |
| F3 | Stream retry after bytes were delivered | the caller sees two answers | R-stream only before the first byte, and a test that a mid-stream error is raised (Option C) |
| F4 | The 429 text is not recognised | a retry never happens, or a non-429 is retried | a measured sample and a test on the envelope (Option B) |
| F5 | A retry sends the same prompt again | the same invalid answer is likely (INFERRED) | feed one line of the failed check into attempt 2 (Q6) |
| F6 | The rule lands in each adapter | three places to keep in step | one loop in Core (Q3) |

---

## 7. Test plan (for the option the owner picks; nothing runs now)

1. Option A: a test that a transport error on attempt 1 is returned at once with `attempts == 1` (`archeus/core/calls.py:140-145`), and that an invalid reply is retried once and then `invalid` with `attempts == 2` (`:146-149`). Both pin today's behaviour.
2. Option B: a fake adapter returns a classed 429 once, then success; the call returns `ok` with `attempts == 2`; a `failed` with no class is not retried; a timeout is not retried.
3. Option C: a fake streaming adapter that errors before the first byte is retried once; one that errors after a byte is raised with the bytes received and never retried.
4. Usage: the two-attempt usage sum (`archeus/core/calls.py:155-163`) matches the sum of the two fake results.

---

## 8. Risks

- A 429 sample that is not in the repo would make Option B a guess. Mitigation: no Option B without a sample.
- The R-invalid retry reads like a transport retry to a reader of the V2 doc. Mitigation: the terms in the header of this note, and Conflict 1 below.
- A retry on own calls shifts cost to the account's allocation (`archeus/core/domain/entities.py:1755` (was :1638), `ResourcePolicy` [STALE: re-check, was :1472; the `size` field line not re-pinned], cited from the PV-27 note and not re-read here). Not measured.

---

## 9. Owner questions

Each has a recommendation. Nothing starts before the owner answers.

1. **Build PV-12 now, or keep it parked until own calls stream?** DECIDED by the owner 2026-12-02: keep parked (matches rec, Option A). Earlier text: Recommendation: keep it parked (Option A). Reason: §2.3, no own call streams, so R-stream has no input; R-transport has no sample (§4).
2. **Which errors may be retried?** DECIDED by the owner 2026-12-02: a rate_limited class is retried once in Core calls.py (matches rec). Follow-up: the 429 envelope is still unmeasured, so the class has no trigger yet (INFERRED from the recommendation). Earlier text: Recommendation: none until a measured 429 envelope exists; then only a `rate_limited` class, once, never a `failed` without a class. Reason: §2.2, F1, F4. Note: PV-12 D1 is checked and is not a live defect (`archeus/harnesses/calls.py:61-70`); the question is a design choice for the day a rate-limit retry is added, and its recommendation is unchanged.
3. **Where a retry lives.** DECIDED by the owner 2026-12-02: one loop in Core calls.py, adapters only classify (matches rec). Earlier text: Recommendation: one loop in Core (`archeus/core/calls.py`), adapters only classify. Reason: `archeus/core/calls.py:1-23` says "Nothing here knows a harness by name"; F6.
4. **Timeouts.** DECIDED by the owner 2026-12-02: terminal, never retried (matches rec). Earlier text: Recommendation: terminal, never retried. Reason: §2.5, F2.
5. **Own-call streaming.** DECIDED by the owner 2026-12-02: a separate decision, taken with PV-11 and XR-8 (matches rec). Earlier text: Recommendation: a separate decision, taken with PV-11 and XR-8. Reason: PV-4 §12 item 3 (`2026-12-pv4-spoken-output-design-note.md`); PV-11 is blocked on it, not PV-12 alone.
6. **Failure text in the retry prompt (R-invalid).** DECIDED by the owner 2026-12-02: yes, one line of the failed check in attempt 2, as a separate V1.x change (matches rec). Earlier text: Recommendation: yes, one line of the failed check added to attempt 2, as a separate V1.x change. Reason: F5; it changes the prompt, so the owner decides. This is not PV-12's own scope.
7. **Doc row.** DECIDED by the owner 2026-12-02: the PV-11 row gets the PV-12 prerequisite; PV-12 stays parked (matches rec). Earlier text: Recommendation: add PV-11's prerequisite PV-12 to its V2 row (`ARCHEUS_V2_ASSISTANT_LAYER.md:536`), which the PV-4 note asked for (`2026-12-pv4-spoken-output-design-note.md:315`), and leave PV-12's status at "parked". Reason: the PV-11 row shows only XR-8 today.

---

## 10. Conflicts

1. **"Retry" has three meanings.** The code and ADR-0022 use "retry once" for R-invalid (`archeus/core/calls.py:37-39`; `ADR-0022.md:19`). Fury's F-45 means R-stream (`2026-10-external-research.md:343`). The V2 row (`:537`) names R-stream. A reader of the row could assume a transport retry exists. This note keeps the three terms apart.
2. **The R-invalid citation has no ADR text behind it.** `archeus/core/calls.py:37-39` cites ADR-0006 for "retry once, then ask", and `ADR-0006.md` has no "retry" or "once" (grep). The rule is only stated in code comments and in ADR-0022's sentence. Owner or ADR fix; this note does not edit ADR-0006.
3. **"First byte" for a non-streamed call.** The row says "before the first byte". An own call returns one complete JSON document (`archeus/harnesses/calls.py:98-99`), so "first byte" would mean "no answer returned". That reading is INFERRED and needs the owner's wording before R-stream is built.
4. **PV-11's row omits PV-12.** `ARCHEUS_V2_ASSISTANT_LAYER.md:536` shows only XR-8; the PV-4 note (`:315`) says PV-11 needs PV-12 and own-call streaming. Owner Q7 asks for the row edit. This is an open doc gap, not a code conflict.
5. **Research and the row both assume a 429.** F-45 names a 429 (`2026-10-external-research.md:343`), but no 429 text is in the repo (§2.2 grep), so the trigger is SURVEY only.

---

## 11. V1 defects and gaps found while reading (not fixed, per brief)

Re-checked 2026-12-02 at `b60f2b8b` (triage `.collab/runs/triage-r56-v2claims.md`). VERIFIED = claim true, clear fix. NOT REAL = checked, not a defect. OWNER = claim true, the fix is a policy choice (owner question linked).

- **D1 checked, not a defect.** `_failed` maps every non-timeout failure to `failed` (`archeus/harnesses/calls.py:61-70`), but no code reads the class today: the only retry is R-invalid, which retries invalid output only (`archeus/core/calls.py:139-152`). Revisit when a rate-limit retry is chosen (PV-12 Q2).
- **D2 OWNER: claim true, owner decision (PV-12 Q6).** The spec and prompt are built once (`archeus/core/calls.py:135-137`) and reused on attempt 2 (`:139-145`), which carries no record of attempt 1's failure.
- **D3 OWNER: claim true, owner decision (PV-12 Q2).** A transport error on attempt 1 ends the call (`archeus/core/calls.py:146-152`); the loop continues only on invalid output, as the ATTEMPTS comment (`:40-41`) says. Adding transport retry is a policy change.
- **D4 checked, not a defect.** The run is buffered by design for a one-shot call (`claude_sessions/llmcall.py:138`). The bound is 600 s (`archeus/core/calls.py:39`, enforced at `claude_sessions/llmcall.py:153-159`). A progress signal belongs with own-call streaming (PV-12 Q5, PV-11), not here.
- **D5 checked, not a defect.** stderr is merged into stdout (`claude_sessions/llmcall.py:115`), but a schema call whose reply is not plain JSON falls back to `llmcall.parse_json` (`archeus/harnesses/calls.py:131-136`), which slices out the outermost `{...}` and skips a leading warning line. Residual gap: no-schema calls lose usage on that path; not reproduced.
- **D6 VERIFIED.** `docs/architecture/decisions/ADR-0006.md` holds no retry rule (no "retry" text). `ADR-0022.md:19` cites "ADR-0006's retry-once-then-ask", and the code comment at `archeus/core/calls.py:40-41` cites the same rule. Doc-only fix: write the R-invalid retry rule into ADR-0006.

---

## 12. Sources

- Read in this run at `647e632c` (worktree `v2note-k`): `archeus/core/calls.py` (`:33`, `:37-40`, `:130-163`, `:1-23` header); `archeus/harnesses/calls.py` (`:1-12`, `:47-56`, `:94-125`, `:160-172`); `archeus/harnesses/base.py` (`:144-172`); `claude_sessions/llmcall.py` (`:25`, `:33`, `:62-94`, `:96-165`); `archeus/harnesses/claude_code/adapter.py` (`:1-26`, `:146`).
- Read in this run, docs: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (`:536-537`, `:603`, `:658-700` for the dependency graph); `docs/research/2026-10-external-research.md` (`:343`, `:386`); `docs/research/2026-12-pv4-spoken-output-design-note.md` (`:128`, `:187`, `:271`, `:315`); `docs/architecture/decisions/ADR-0022.md` (`:19`, grep for retry, stream and timeout); `docs/architecture/decisions/ADR-0006.md` (grep for retry, once, valid).
- Grep only: `retry|retries|attempt|backoff` over `archeus/` (no transport retry; UI and API hits only); `429|rate.limit|overloaded` over `archeus/` and `claude_sessions/` (no provider class); `stream-json|--stream|stream=True` over `archeus/` and `claude_sessions/` (execution adapter and gateway only).
- Not read in full: `claude_sessions/quota.py` (`quota.note_failure`, called at `llmcall.py:144`; INFERRED: a usage breaker, not a retry, not checked); `archeus/core/routing` (router eliminations, not relevant to retry); `docs/architecture/decisions/ADR-0006.md` beyond the grep. The provider's 429 envelope shape was not seen (no sample in the repo).
- No web access. No personal data in this note: repo paths only, no profile path, no hostname, no account identifier.
