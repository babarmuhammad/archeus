# XR-8 interruption scope: design note

Status: design note, docs only. Dated 2026-12-03. Base fe34b9ba (integration branch pv20-int36).
No code, no tests and no existing document changed. Every repo fact is cited as repo-relative
path:line and was checked in this worktree on the date above. Behaviour the repo does not show
is marked UNKNOWN.

## 1. What XR-8 asks

The register entry, `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:405-412`:

> **XR-8 — what "interrupt" means for streamed or spoken output** — OPEN
> - (a) client-local playback stop only;
> - (b) also cancel the producing own call, as a recorded command distinct from mission `stop` (ADR-0042 §1).
> - Phase: A2 · Blocks: A2, PV-11.

The owner index repeats it at `docs/research/2026-12-v2-owner-decisions-index.md:39` (row V2-XR8)
with recommendation (a). It is item 3 of the index's "answer first" list (`:15`).

The question is already partly answered. ADR-0050 §4 (`docs/architecture/decisions/ADR-0050.md:41-43`)
says: "Interrupting speech stops playback in the client. It is not a stop verb. ... What else, if
anything, an interruption cancels is XR-8 (open)." The V1 plan row for V2-A2 says the same thing
in short form ("interruption that is not a stop verb", `docs/architecture/ARCHEUS_V1_REARCHITECTURE_PLAN.md:1571`).
So the client-local half is decided. The open half is only this: does an interruption cancel
anything in Core besides the playback?

## 2. What depends on the answer

- **Phase V2-A2** (`ARCHEUS_V2_ASSISTANT_LAYER.md:155-175`). The boundary at `:166-167` leaves the
  own-call cancel to XR-8. The acceptance at `:173`: "an interruption never changes mission state
  unless XR-8 says so, and then only through a recorded command."
- **PV-11**, interrupting a streamed text reply (`:490`). Its acceptance: "no mission state change
  without a recorded command." **PV-4**, spoken output (`:483`), is blocked by PV-18, XR-8 and XR-9.
- **A0b output** (`:123`, `:312`): the A0b report is meant to supply "the cancellation facts XR-8
  needs." The 2026-12 TTS survey is `docs/research/2026-12-v2-a0b-tts-survey.md` (see section 6).
- **Register and index cross-references:** `ARCHEUS_V2_ASSISTANT_LAYER.md:80` (row 15),
  `:88` (row 23, "interrupt that keeps the partial"), `:555` (F-41, F-47, F-48 mapped to XR-8),
  `:585` (Fury row), `:642` (sequencing: "XR-8 ○ ... ─► PV-4, PV-11").
- **ADR-0050.** §4 (`ADR-0050.md:41-43`) and §13 non-goals (`:84`, "the interruption scope (XR-8)").
  §2 (`:32`) and §3 (`:39-40`) bound what speech may do.
- **ADR-0042 §1 and §6** (`ADR-0042.md:11-12`, `:47-48`): `stop <running mission>` is a verb with one
  confirmation card. Destructive verbs keep their confirmation and step-up.
- **ADR-0037** (`ADR-0037.md:33`): the harness contract "covers execute, stream, cancel". The
  code names the call `stop` (`archeus/harnesses/base.py:291`).
- **Seam audit** (`docs/research/2026-12-v2-seam-audit.md`). Row S7 (`:28`): a mission verb from a
  message acts at once. Row S10 (`:31`): bare `stop` maps to `cancel` or `stop_running`. Section 2
  (`:50`): "V2-A2 ... interruption are client-side; no Core seam found." The audit has no row for an
  own-call cancel, so option (b) below would need a seam that the audit does not list.

## 3. Options

Each option is tested against existing V1 mechanisms. Costs are S, M or L.

**(a) Client-local playback stop only.** The client stops audio. Core is not called. Mission,
execution and own-call state do not change. The index recommends this option.
- Mechanisms: none new. The rule is already in ADR-0050 §4.
- Cost: S. Client work only. The seam audit found no Core seam for it (`:50`).
- ADR: respects ADR-0050 §3 (speech renders text Core already returned), §4 (not a stop verb),
  and V2-A2 acceptance `:173`. A spoken "stop" is still a user message through the grammar
  (ADR-0050 §4), which is a separate question (section 4, item 2).

**(b) Also cancel the producing own call, as a recorded command distinct from mission stop.**
- Mechanisms: none for this in V1. `OwnCalls.run` is one synchronous call with a `timeout_s`
  (`archeus/core/calls.py:60-61`, `:76-78`). It returns no handle and has no cancel method.
  Own calls do not stream: PV-12 is "only if own calls stream" (`ARCHEUS_V2_ASSISTANT_LAYER.md:491`,
  `:630`). The research note says "executions stop; nothing interrupts a spoken reply"
  (`docs/research/2026-10-external-research.md:339`).
- Cost: L. A cancel handle, a new Core command, a new control, and tests. The target exists only
  once own calls stream, which is V1.x.
- ADR: respects ADR-0050 §4 only if the command stays separate from `stop`. It strains ADR-0042 §1
  and §6: a new cancel verb needs the same confirmation and step-up as `stop`, which a barge-in
  cannot give.

**(c) Map the interruption to an existing execution stop.** Use `stop_execution`
(`archeus/core/application/executions.py:755-757`) or `stop_mission` (`:764-766`). The stop reason
is `user` (`:733`).
- Mechanisms: exist. `stop_mission` makes the mission wait (`:765`, "which then waits").
- Cost: S in code, but it changes mission state from speech.
- ADR: strains ADR-0050 §4 ("not a stop verb") and V2-A2 acceptance `:173`. Allowed only if XR-8
  says so, which is what the owner is being asked.

## 4. What must be decided before any build

1. **The XR-8 choice itself.** Choose (a), and record it in ADR-0050 §4 or in the register. This is
   an owner decision with no build behind it.
2. **Spoken "stop" in the grammar.** ADR-0050 §4 says a spoken "stop" goes through the grammar. The
   grammar sends a `stop` on a mission that is not `EXECUTING` to `cancel` (`archeus/core/application/grammar.py:160-162`).
   `cancel` then acts at once with no card (`archeus/core/application/conversation.py:246-248`,
   `:323-333`; seam S7). [STALE at c6ceb1bf, 2026-12-11 (fyq1427): a cancel from words asks for a card and moves nothing (`conversation.py:357-363`, `:482-484`); cancel acts only on the card's confirm (`:466`). `:246-248` is the denied-decision reply in `decide_by_message`.] So a spoken "stop" barge-in on a paused or planned mission would cancel
   it. [STALE at c6ceb1bf, 2026-12-11 (fyq1427): the spoken stop reaches `apply_control`'s cancel branch (`conversation.py:357-363`), which asks for a card; nothing is cancelled until that card is confirmed.] The owner must decide before A1's spoken barge-in (`ARCHEUS_V2_ASSISTANT_LAYER.md:159-161`)
   whether a voice message may reach that path, or whether cancel needs a confirmation card. This is
   not XR-8's answer, but it decides what voice interruption means in practice.
3. **The partial.** Core returns whole messages (ADR-0050 §3), and no Core write exists for a
   partly played reply. The default is no record. The owner should confirm it.
4. **The A0b cancellation facts** (`:123`, `:312`). The A0b report must say whether the chosen engine
   can stop mid-sentence on the client. This is needed for (a) too, but the survey is not in the repo.

## 5. Recommendation

**Option (a). Close XR-8 by recording it.** The client half is already in ADR-0050 §4. The
amendment is one sentence: an interruption cancels nothing in Core (no own call, no mission, no
execution). Cost S, no build.

Reasons:
- Speech renders text Core already returned (ADR-0050 §3), so no own call is in flight during
  playback. Option (b) has no target.
- V1 own calls are synchronous with no cancel handle and do not stream (`archeus/core/calls.py:76-78`;
  PV-12). Option (b) would need a new seam, a new command and tests, for a case V1 cannot produce.
- Option (c) changes mission state from speech, which V2-A2 acceptance `:173` forbids unless XR-8
  says so.

**Owner question 1:** "Accept XR-8 option (a): an interruption stops playback in the client and
cancels nothing in Core. Record it in ADR-0050 §4 and close XR-8." Recommended answer: yes.

**Owner question 2 (separate, before A1 barge-in):** "May a spoken 'stop' reach the grammar's
`cancel` on a mission that is not running, which cancels it at once (section 4, item 2)? Or must
cancel from voice show a confirmation card?" Recommended answer: a card, so that a voice cancel
gets the same confirmation as a typed one. This is a recommendation on a related question, not a
reading of an existing rule. The ADR text does not settle it.

## 6. What could not be verified

- No tests were run. No client playback was run. No TTS engine was measured.
- The A0b TTS survey is `docs/research/2026-12-v2-a0b-tts-survey.md`. Whether any engine stops mid-sentence, and what
  cancellation facts it reports, is UNKNOWN.
- Whether V1 streams a conversation reply to the SPA or the TUI. Own calls do not stream
  (`archeus/core/calls.py:76-78`). The conversation read path was not traced. UNKNOWN.
- Whether the execution stop path in option (c) ends the process cleanly. Traced only as far as
  `executions.py:733-766`.
- F-41, F-47 and F-48 are cited by the register and by the table at `ARCHEUS_V2_ASSISTANT_LAYER.md:555`,
  but no document in this worktree defines them. The nearest match is research row 41
  (`docs/research/2026-10-external-research.md:339`), which uses the ID X13. Not reconciled.
- ADR-0037 says "cancel" for the harness contract (`ADR-0037.md:33`). The code names it `stop`
  (`archeus/harnesses/base.py:291`). Not reconciled.
- Whether a `cancel` on a non-running mission is "destructive" under ADR-0042 §6. ADR-0042 lists
  only `stop <running mission>` as confirmed (`ADR-0042.md:11-12`). Not decided.
- ADR-0049, ADR-0051, ADR-0052 and ADR-0053 contain no interruption text (grep for "interrupt",
  "barge", "cancel"). ADR-0053:355 mentions own calls only. Read by grep, not in full.
- The seam audit's cites are against checkout 7ede114c. Its own section 3b notes drift. The cites
  used here were re-read in this worktree.
