# Archeus V2 — Assistant Layer: decisions, backlog, phases and the do-not-forget index

Internal architecture document (excluded from the published manual: `mkdocs.yml` `exclude_docs: /architecture/`).
Status: **ARCHITECTURE DECIDED where marked; PLANNING ONLY for every phase.** Nothing here is
V1 except the four V1-facing decisions in §0 (XR-1, XR-12, XR-13, XR-14). Nothing here is authorised to start.

Created 2026-10-03 by the reconciliation of the 2026-10 external research. Revised the same day
with the user's answers to XR-1, XR-10, XR-11, XR-12 and XR-13.

**What this document is:**
- the **authoritative home** of the research decision register (XR-1…XR-14) and the post-V1
  backlog (PV-1…PV-28);
- the detail behind plan §31.5 (V2-A0…A5). If the plan's summary table and §2 here ever differ,
  §2 wins and the plan is the bug.

The research report
[../research/2026-10-external-research.md](../research/2026-10-external-research.md) keeps the
evidence: what each project does, pinned revisions and licences, and the findings F-1…F-56 with
their sources. **This document must be readable without it.** Where a row cites `F-n`, the line
here says what the finding is.

The governing principle is **ADR-0050** (DECIDED 2026-10-03). A future Jarvis-style assistant is
clients and device components over Archeus's existing conversations, missions, routing,
knowledge, approvals, policy, resources and execution model. It never adds:
- a second router;
- a second memory;
- a second approval path;
- a second agent loop;
- a second mission system.

Speech engines are device components, not routed models. **Archeus borrows mechanisms, not
architectural identity.**

**Tags:**
- **[A]** an Archeus fact (code or decided document);
- **[R]** a research fact (see the report for its source);
- **[DOC]** the Claude Code documentation as read on 2026-10-03 (cited in ADR-0049);
- **[I]** inference.

---

## 0. Decisions made on 2026-10-03 (the user's answers)

| Register | Decision | Record | V1-facing consequence |
|---|---|---|---|
| **XR-13** | P20 builds **no** Archeus-owned OS-level sandbox. V1 isolation is the application-level boundary plus harness-provided sandboxes; P20 specifies, tests and threat-models it, naming the OS-level gap and the future sensors. An Archeus-owned sandbox is PV-20, required before V2-A5 | **ADR-0051** (new, DECIDED) | P20 work and acceptance (plan §31.1 P20) |
| **XR-1** | All three settings sources in scope. **Exclude by default with explicit, recorded opt-in, and always record an inventory.** A per-source fallback to recorded-only if narrowing breaks the login. **Deny by exit code 2**; halt keeps `continue: false`, with a deny for the call in flight (PV-19 O4) | **ADR-0049** (DECIDED) | P20 builds PV-10 and verifies with PV-19 |
| **XR-12** | `browser` is **withdrawn from P22** and designed with its action class and boundary as a prerequisite of V2-A4 | **ADR-0037 "Amended"** (ADR still PROPOSED) | P22 adds `fs_read` and the other descriptor facts, without `browser` |
| **XR-11** | ADR-0050 **DECIDED**, amendments A1, A2, A4 and A5 folded into the decision text | **ADR-0050** | none |
| **XR-10** | **Push-to-talk only.** ADR-0050 §2 stays unconditional. A wake word is PV-21 and needs an explicit amendment of §2 | **ADR-0050 §2** | none |
| **XR-14** | P20 builds Claude Code **tool removal** beneath the hook: `--tools` (allow-form) derived from action classes, plus `--disallowedTools "mcp__*"` except opted-in servers, never `--allowedTools`. **Unmapped built-in tools are excluded by default** | **ADR-0052** (new, DECIDED) | P20 work (PV-22) and acceptance; execution-architecture §2 flag names corrected |

XR-14 was found by the reconciliation pass and decided the same day, after the analysis in
[XR-14_TOOL_ALLOWLIST_BRIEF.md](XR-14_TOOL_ALLOWLIST_BRIEF.md).

**Sequencing (the user's, 2026-10-03):** P20 does not start until P19.5 is explicitly finished.
None of the P20 items above (PV-10, PV-19, PV-22, the ADR-0051 tests) begins before then.

## 1. Do-not-forget index

Read this first when V2 starts. Every item has an authoritative record, an earliest phase, its
prerequisites and its boundary. Nothing here exists only as prose in the research report.

| # | Discovery | Why it matters | Authoritative record | Earliest phase | Prerequisite | Implementation boundary |
|---|---|---|---|---|---|---|
| 1 | Executions load the user, project and local settings sources: third-party hooks, plugins, skills, MCP servers, permissions, CLAUDE.md. Archeus's legacy hooks already stand down (P0.5) | context and code outside policy and the basis reach every execution | ADR-0049 (DECIDED) · PV-10 · PV-19 | **P20 (V1)** | P20 scheduled; ADR-0021 for PV-19 | the decided flags, inventory and opt-in only |
| 2 | Archeus denied with JSON + exit 0 *(built since, checked 2026-12-22: a deny is exit 2, `archeus/harnesses/hook.py` `answer`)*; how hooks' decisions combine is undocumented; exit 2 is the documented unconditional block | another hook might widen Archeus's deny | ADR-0049 §3 (exit 2 decided) · PV-10 | **P20 (V1)** | — | the deny path's form only; halt was observed in PV-19 (O4) and is `continue: false` plus a deny for the call in flight |
| 3 | `browser` was planned for P22 with no action class while `web` is ALLOW by default | a word declarable before its policy | ADR-0037 "Amended" · XR-12 (DECIDED) | V2-A4 | the browser capability ADR (§2 A4) | nothing named `browser` in V1 |
| 4 | Execution isolation in V1 is application-level and harness-provided; Claude Code's Bash network and Windows filesystem reach are not OS-confined | V1 must not be described as sandboxed; V2-A5 needs more | ADR-0051 · PV-13 · PV-20 | **P20 (V1)** test and threat-model; PV-20 V1.x, built in parts and not admitted (see §5) | — | P20 adds tests and threat entries, no sandbox |
| 5 | The Claude adapter builds the tool allowlist from execution-architecture §2 (P11 §18 is older text): `tool_argv` at `archeus/harnesses/claude_code/tools.py:110`, called at `archeus/harnesses/claude_code/adapter.py:219`; `adapter.py:117-126` parses stream results (reworded at 08349058, was: tool allowlists were never built); a failed hook falls to Claude Code's permission flow; `--allowedTools` pre-approves rather than restricts | the hook was the only tool gate | ADR-0052 (DECIDED) · XR-14 · PV-22 | **P20 (V1)**, after P19.5 | P19.5 finished | removal via `--tools`/`--disallowedTools` only; never `--allowedTools` (built: tools.py:110) |
| 6 | Every researched assistant or agent project owns its own loop, model calls, tools and memory | adopting any as shipped means a second orchestrator | ADR-0050 §1, §6, §7 · §8 | any | — | primitives only |
| 7 | Tool-call healing (Fury) | model output becomes execution | ADR-0042 §6 · ADR-0050 §6 | never | — | rejected |
| 8 | Windows STT is feasible from components with Windows binaries or CI; none is measured on consumer hardware | a choice without measurement repeats an unmeasured claim | PV-1 · V2-A0a (§3.1) | **any time** (research) | — | a benchmark outside the product |
| 9 | Blazing's endpointing: adaptive silence 50–350 ms, pre-speech audio, 14 s forced split, split at the quietest point, generation guard, warm-up and keep-warm | parameters to benchmark and reproduce | PV-1 (§3.1) · PV-2 | V2-A0a | — | ideas only (MIT; macOS-only code). (2026-12-07, fyq1110: the endpoint measure (fyq1067) and streaming adapters for faster-whisper and whisper.cpp (fyq1083) are built and run only with fake engines; no parameter is benchmarked yet. `docs/research/2026-12-v2-a1-readiness.md` :30, :53) |
| 10 | Silero VAD in the browser (`ricky0123/vad`, ISC) needs `'wasm-unsafe-eval'`, which the CSP `script-src 'self'` lacks (`archeus/api/auth.py:41`); its README loads the runtime from a CDN | makes SPA-side VAD an option at a CSP cost | XR-4 option B · PV-16 (§3.3) | V2-A0c | XR-4 for production use only; the A0c research needs none (§2) | no CSP change before XR-4 |
| 11 | Python's stdlib cannot capture audio on Windows; onnxruntime 1.30 has no Windows wheel for Python 3.10 (checked 2026-12-07 on PyPI: 1.30.0 requires Python >=3.11, no cp310 win_amd64 wheel; survey line 151 "not re-verified" is now verified) | speech is never in Core; a sidecar has packaging gaps | ADR-0050 §10 · PV-1 | V2-A0a | — | speech never in Core (2026-12-07, fyq1110: the "1.30" fact is version-specific. onnxruntime 1.23.2 has a cp310 win_amd64 wheel (uploaded 2025-10-27), so "no Windows wheel for Python 3.10" is true only for 1.30.0 and 1.32.0, which need Python >=3.11; faster-whisper 1.2.1 is pure Python and ctranslate2 4.9.2 has a cp310 win_amd64 wheel. Which onnxruntime the sidecar pins is owner Q-A1-9. Source: `docs/research/2026-12-v2-py310-wheels-check.md` :14-21, :32, :40) |
| 12 | `Message` has no modality field (`archeus/core/domain/entities.py` (class `Message`)); ADR-0042 §7 requires one; ADR-0050 §9 binds the engine provenance to it | a later migration | XR-7 (ANSWERED (b), r59:43) · PV-3 | V2-A1 | XR-7 | the field plus provenance, nothing else |
| 13 | Licences: Parakeet TDT v3 CC-BY-4.0 on the Hugging Face metadata (attribution), but the build.nvidia.com card names the NVIDIA Open Model License: **conflict confirmed 2026-12-03: the Hugging Face card says CC-BY-4.0 throughout, the NVIDIA build card names the NVIDIA Open Model License in its governing-terms block and CC-BY-4.0 in its Use Case Restrictions row and the NVIDIA API Trial Terms in its Licensing row (read 2026-12-06, `docs/research/2026-12-parakeet-licence-check.md` :41, :44; aligned 2026-12-11, fyq1469); which one governs is UNRESOLVED and needs a person with authority, see `docs/research/2026-12-parakeet-licence-check.md`** (S12 https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3; S13 https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard; survey `docs/research/2026-12-v2-a0a-survey.md`); EOU 120M NVIDIA Open Model License with no Windows path; openWakeWord models non-commercial; Porcupine needs a key | licences decide candidates before any gate or shipping use. The Parakeet conflict blocks Parakeet TDT v3 as a gate or shipping input only: its PV-1 acceptance gate, any PV-2 engine choice that uses it, its NOTICE/attribution text, and bundling its weights in any build. A local benchmark that ships nothing (no weights in any build, no NOTICE text, result not used to pass a gate) may run. It does not block the other PV-1 candidates (Silero, sherpa-onnx or onnx-asr runtimes with non-Parakeet models; whisper.cpp for a local run only, its shipping use is blocked by register row 2, see (a) below; aligned 2026-12-11, fyq1469), EOU 120M (REF), the PV-21 licences or the Porcupine key. The Silero licence question is a separate open item (`docs/research/2026-12-v2-a0a-survey.md`: candidate 8, Silero, and Gaps item 5 at line 132), not part of this row (settled: MIT, licence register row 13 CLEAR, A0a:87 and A0a:134, `docs/research/2026-12-v2-licence-register.md:69`; tag v6.0 LICENSE read, see (b); PyPI 6.3 build tag still unread, gate plan PV1-Q11; aligned 2026-12-11, fyq1469) | PV-1 acceptance · PV-21 prerequisites | V2-A0a | — | an attribution/NOTICE check is part of every production gate (§2). (2026-12-07, fyq1110: (a) This row names whisper.cpp as not blocked, which holds only for the Parakeet conflict. The Whisper weights are register row 2, status CONFLICT (`docs/research/2026-12-v2-licence-register.md:58`: openai cards apache-2.0 against the README and converted copies MIT), and that row blocks shipping faster-whisper and whisper.cpp. A local A0a run follows owner Q42, which is a recommendation, not a ruling. Sources: `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:98`. (b) The Silero release-tag LICENSE is no longer unread: tag v6.0 reads MIT and register row 13 is CLEAR (`docs/research/2026-12-v2-licence-register.md:69`, fyq1033). The PyPI 6.3 build tag is still unread (gate plan PV1-Q11). Nothing here settles the Parakeet conflict.) |
| 14 | Wake word vs a user-started microphone | an always-listening microphone is a different privacy posture | ADR-0050 §2 · XR-10 (DECIDED: push-to-talk) · PV-21 | after V2-A1 | PV-21's prerequisites + an ADR-0050 §2 amendment | push-to-talk only |
| 15 | Interruption must not become a second stop verb | barge-in vs mission control | ADR-0050 §4 · XR-8 (ANSWERED, r59:60 Q-A2-8) · PV-4 · PV-11 | V2-A2 | XR-8 | playback stop is client-local |
| 16 | Windows desktop control (UI Automation, SendInput, PrintWindow, PowerShell) takes the foreground, captures the screen and runs code | new risk classes | XR-6 (OPEN) · PV-6 · ADR-0051 §5 | V2-A5 | XR-6, XR-9, PV-20, the desktop capability ADR | narrow typed integrations first |
| 17 | Browser Use's domain filter is navigation-only; Browser Harness attaches to the real profile | the browser boundary must be request-level and profile-isolated | XR-2 (OPEN) · PV-7 | V2-A4 | XR-2, XR-9, the browser capability ADR; PV-20 considered (ADR-0051 §5) | CDP primitives only |
| 18 | Telemetry on by default in four projects: Browser Use, Browser Harness, Windows Harness, and Blazing's release builds | adoption would send data Archeus does not | XR-9 (OPEN; answered: uniform gate (a), r59:43 item 5) · PV-14 | before any adoption | XR-9 | off and verified, or not adopted (2026-12-07, fyq1110: the proof procedure is written, not run, `docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md`. Guard hooks G2 are closed by fyq1097 (section 0). G5 is answered for the listed packages: no import-time binding. Four bypasses remain, all native or async: huggingface_hub's Xet branch into hf_xet (section G5 reach table), av opening URL input, the Windows Proactor async path, and stdlib `ssl.get_server_certificate`. The pass stays the L4 and L5 capture. Q1 to Q7 are still open (section 5); O1 to O8 are recommendations, not rulings (section 6)) |
| 19 | Installers write into agent homes (AgentMemory, OpenViking, Windows Harness, Diagram Design) | how item 1 becomes real | ADR-0049 | P20 | — | — |
| 20 | Third-party skills run scripts, install packages and call providers | skills trust is unsolved | XR-3 (OPEN) · PV-8 | V1.x-O5 | XR-3 | no third-party skill execution before XR-3 |
| 21 | Multi-size summaries (OpenViking) | only if truncation is measured | XR-5 (OPEN) · PV-9 | after P21 | P21 data | measure first |
| 22 | Windows TTS was surveyed (`docs/research/2026-12-v2-a0b-tts-survey.md`); tray and hotkey were probed in A0c: Q3 tray idle PASS (rerun, 120 s, `docs/research/2026-12-v2-a0c-probe-results.md` 200-220); Q4 hotkey collision INCONCLUSIVE (WM_HOTKEY delivery leg not run, `docs/research/2026-12-v2-a0c-probe-results.md` 67-89; answer table lines 17-18) | A2/A3 lacked evidence | PV-18 (§3.2) · PV-16 (§3.3) | V2-A0b/A0c | — | research only |
| 23 | Interrupt that keeps the partial; sentence-boundary TTS stream; mid-stream errors raised, never truncated (Fury) | reusable mechanisms for A2 and own calls | PV-4 · PV-11 · PV-12 | V2-A2 / V1.x | XR-8 | mechanisms only, not Fury's loop |
| 24 | Archeus as an MCP server for other harnesses (F-24, PV-17) | a second public surface for other harnesses | PV-17 | post-V1 | Q13 (plan §33) | an ADR when scheduled; no MCP surface before V1 closes |

## 2. The V2 plan (plan §31.5 detail)

**Two tracks.**
- The **speech track** is A0 → A1, A2 → A3.
- The **capability track** is A4, A5. It depends on ADR-0037 and ADR-0051, not on voice.

**Research is not production.**
- **Research phases (A0a, A0b, A0c)** produce dated reports under `docs/research/`. They add no
  dependency to `pyproject.toml` and no product code, and they may run at any time, including
  before P26.
- **A production phase is "ready" only when all of the following hold:**
  1. every listed decision is DECIDED;
  2. its prerequisite phases have reported;
  3. its security boundary has a threat-model entry;
  4. the user has given an explicit go-ahead.

  That code could be written is never readiness. Approval of this plan is not a go-ahead.

**Every production phase also carries the shared gates:**
- ADR-0050 compliance: no loop, router, memory or approval path;
- licence attribution and NOTICE files for every shipped model;
- telemetry off and verified (XR-9's answer, once decided; answered: uniform gate (a), r59:43 item 5);
- the idle invariant (ADR-0024, item 2);
- **nothing of it enters V1**: every production phase starts after P26.

### V2-A0a — Windows STT/VAD benchmark (research)
- **Backlog:** PV-1 · **Design:** §3.1.
- **Output:** a dated report. It feeds XR-4, XR-7, A1's latency target, and PV-21's detector
  candidates if a wake word is ever reconsidered.

### V2-A0b — Windows TTS survey (research)
- **Backlog:** PV-18 · **Design:** §3.2.
- **Output:** a dated report. It feeds A2's engine choice and XR-8.

### V2-A0c — desktop shell probe (research)
- **Backlog:** PV-16 · **Design:** §3.3.
- **Output:** a dated report that says whether the Qt shell is suitable for the tray, the hotkey
  and microphone capture. It does not commit Archeus to Qt.

### V2-A1 — voice input (production)
- **Backlog:** PV-2, PV-3.
- **Decisions:** XR-4 (placement and privacy), XR-7 (modality timing; with voice by default),
  XR-9 (the component gate). XR-10 and XR-11 are already decided.
- **Prerequisites:** P26; A0a reported; A0c reported if XR-4 picks option B.
- **Architecture boundary:**
  - push-to-talk capture, either in a client (the SPA, under a CSP change that XR-4 option B
    would require) or in a local device sidecar, never in Core;
  - VAD and endpointing (no VAD in A1: owner-answers-r59.md:48, Q-A1-14; the endpointing mechanism is not settled there, see readiness note section 5, C2);
  - a local STT device component;
  - the transcript posted through the existing message command as a user `Message`, with its
    modality and the engine and version (ADR-0050 §2, §9);
  - no new route that bypasses the grammar.
- **Security boundary:** the microphone threat entry (ADR-0051 §3), plus a visible capture
  indicator. If XR-4 picks C, a provider rule under ADR-0035.
- **Acceptance:**
  - voice messages take the same grammar and command path as text (testing-strategy §8 G1–G5 extended);
  - no approval or destructive confirmation is accepted by voice;
  - nothing is captured outside a push-to-talk act;
  - no audio leaves the device unless XR-4 permits it;
  - endpoint latency p95 (end of speech to final text, measured as A0a harness design §1a) within the target
    the owner sets (PV1-Q1; open, `runs\owner-questions-r55.md` fyq991-Q1).
- **Evidence:** test runs; a capture-indicator check; a network capture showing no audio egress;
  the A0a report cited.
- **Does not enter V1:** the modality column waits for XR-7.

### V2-A2 — voice output and interruption (production)
- **Backlog:** PV-4, PV-11.
- **Decisions:** XR-8 (interruption scope), the A0b engine choice, XR-9.
- **Prerequisites:** A0b reported.
- **What A1 is needed for:** nothing. Interruption is by key or button only; a spoken "stop" during
  playback is dropped (DECIDED by the owner OPEN-PV4-BARGEIN, 2026-12-02, r59). Spoken output and
  key or button interruption do not depend on A1. Voice output speaks text Core already
  returned, so it can serve typed conversations too. A1 only adds the half-duplex mute of the
  microphone while speaking.
- **Architecture boundary:**
  - TTS runs in a shell-fed sidecar, not in the client (DECIDED by the owner Q299 2026-12-12, the r55 option 1):
    the sidecar speaks text Core already returned (messages, cards and Attention text);
  - sentence-boundary chunking;
  - half-duplex first (the microphone muted while speaking, if A1 is present);
  - interruption stops playback client-locally (ADR-0050 §4). Whether it also cancels the own
    call is XR-8.
- **Security boundary:** nothing spoken that the screen would not show.
- **Acceptance:**
  - time to first audio;
  - interruption latency;
  - CPU while speaking;
  - an interruption never changes mission state unless XR-8 says so, and then only through a
    recorded command.
  - telemetry off and verified (DECIDED by the owner Q291 2026-12-12): the A2 engine runs with telemetry off, verified by the XR-9 gate (`docs/research/2026-12-pv14-telemetry-off-verification-design-note.md`, section 6); XR-9 stays a blocker.
- **Evidence:** measurements against A0b's baseline; a test that a spoken "stop" during playback writes no
  message and changes no mission row. Interruption latency is
  wall time from the key or button event to the last audible sample of playback, from a playback probe in the
  A2 build. A0b cannot supply it: its adapter contract has no cancel operation (A0b design §4). A2 is not ready
  until that probe report exists; the cancel shape is open (`runs\owner-questions-r55.md`, fyq991-Q2).

### V2-A3a — tray and hotkey (production; a desktop client)
- **Backlog:** PV-5.
- **Prerequisites:** A0c reported.
  - The **tray** (the mark's state from `/v1/status`, ADR-0027) needs nothing else.
  - The **push-to-talk hotkey** also needs A1.
- **Architecture boundary:**
  - a client of existing reads;
  - no new agent loop;
  - no Core change;
  - the hotkey only opens push-to-talk capture (ADR-0050 §2).
- **Security boundary:** the hotkey opens push-to-talk capture only while the key is held, hold only (ADR-0050 §2; owner r59 PV-5 Q5); the tray reads only the existing status mark (ADR-0027), never audio or transcripts.
- **Acceptance:** the idle invariant for the tray process; the hotkey never opens the microphone
  without the key held.
- **Evidence:** idle CPU and wakeup measurements.

### V2-A3b — spoken Attention items (production)
- **Backlog:** PV-15.
- **Prerequisites:** A2, since speech output is required.
- **Architecture boundary:** an opt-in client rendering of Attention items. Proactive speech comes
  only from Attention and decided automations (ADR-0050 §5).
- **Security boundary:** the opt-out is applied in the client before any speech starts; spoken Attention text follows the same rule as on screen: nothing is spoken that Attention does not show.
- **Acceptance:** one opt-out silences all of it; nothing is spoken that Attention does not show.

### V2-A4 — browser capability (production)
- **Backlog:** PV-7, PV-14.
- **Decisions:** XR-2 (the boundary), XR-9.
- **Prerequisites:**
  - ADR-0037 approved and implemented (P22);
  - a **browser capability ADR** that defines the `browser` word, its policy action class
    (default ASK) and the XR-2 boundary together (ADR-0037 "Amended");
  - PV-20 considered (ADR-0051 §5).
- **Security boundary:**
  - an isolated profile, never the user's real one;
  - a request-level domain filter (navigation-only is insufficient: F-5);
  - credentials only as placeholders;
  - page text is never a command (ADR-0042 §6).
- **Acceptance:**
  - domain-filter escape tests (`fetch`/XHR to an unlisted host is blocked);
  - a profile-isolation test;
  - a telemetry-off proof;
  - the Browser Use `Agent` is not used.
- **Evidence:** a test suite plus a network capture.

### V2-A5 — desktop-control capability (production)
- **Backlog:** PV-6, PV-14.
- **Decisions:** XR-6 (a capability word or narrow integrations only), XR-9.
- **Prerequisites:**
  - ADR-0037 implemented;
  - a **desktop capability ADR** (the word, the action class, and the screen-capture retention
    sub-choice);
  - **PV-20 admitted to production dispatch** (ADR-0051 §5; status in §5 PV-20).

  It follows the action-class pattern A4 establishes, or establishes it if A5 goes first.
- **Security boundary:**
  - screen-capture and input-injection threat entries;
  - visible and interruptible input takeover;
  - UI Automation reads before SendInput writes;
  - PowerShell only under policy;
  - narrow typed integrations preferred.
- **Acceptance:**
  - a fixed Windows task suite run under approval;
  - foreground-collision handling;
  - screenshots handled under the data class;
  - a telemetry-off proof.
- **Evidence:** suite results; a threat-model review.

## 3. Research phase designs

### 3.1 V2-A0a — what the STT/VAD benchmark evaluates (no winner chosen)

**Candidates** (sources [R] unless marked):
- **VAD:**
  - Silero VAD v6 (MIT) natively;
  - Silero through whisper.cpp's VAD C API;
  - Silero in the browser via `ricky0123/vad`;
  - webrtcvad (the Jarvis baseline).
- **STT:**
  - whisper.cpp (CPU, OpenBLAS, CUDA binaries);
  - faster-whisper / CTranslate2;
  - Parakeet TDT v3 via sherpa-onnx, onnx-asr and NeMo-Speech.cpp;
  - Windows' built-in speech recognition as a baseline [I: not researched; include only if
    available on the test machines].
- **Endpointing:** Blazing's parameters (§1 item 9).
- **Capture:** sounddevice/WASAPI, and `getUserMedia` in Chromium.

**Dimensions** (each per candidate, CPU-only and GPU separately):

| Dimension | Measure |
|---|---|
| Latency | end of speech to final text, p50 / p95 / p99; time to first partial |
| Accuracy | WER and CER on a fixed recorded set: clean, noisy, accented, developer vocabulary, Italian |
| Resources | peak RAM and VRAM; CPU while listening and while transcribing; installed size; cold and warm load |
| Offline / online | fully offline operation; any network call at load or run (a network capture) |
| Streaming | whether partial results exist; their stability (how often a partial is revised); the forced-split behaviour on long speech |
| Punctuation | punctuation and casing on the fixed set, natively or via post-processing |
| Interruption | cost and correctness of aborting mid-utterance (the generation guard); recovery after a device change |
| VAD quality | false-start, false-stop and clipped-onset rates; cost per chunk |
| Provenance and licensing | the licence of code and weights; attribution and NOTICE duties; whether the engine reports its own version |
| Windows integration | Python 3.10 wheel availability; native binaries; WASAPI device swaps and Bluetooth headsets; behaviour inside QtWebEngine (with A0c) |

**Hardware:**
- a low-end laptop (4-core U-series, 8 GB);
- a mainstream laptop (8-core H-series, 16 GB);
- Snapdragon X;
- an NVIDIA GPU with 6–8 GB;
- an AMD or Intel GPU;
- an NPU where a backend exists.

**Rule:** a macOS result predicts nothing on Windows.

**What the report must answer, by decision:**
- **XR-4:** the cost of native vs browser VAD and capture, plus the latency and egress facts for
  option C if measured.
- **XR-7:** whether every engine can report a stable engine and version string.
- **PV-21:** the detector candidates and their licences, recorded, not chosen.
- **A1:** the latency target.

### 3.2 V2-A0b — what the TTS survey evaluates

**Candidates:**
- Windows' built-in speech synthesis (surveyed in `docs/research/2026-12-v2-a0b-tts-survey.md`, candidate 1);
- local neural TTS engines found by the survey itself;
- MeloTTS (Jarvis, Apple-oriented) as a reference only.

| Dimension | Measure |
|---|---|
| Latency | time to first audio for a sentence; streaming by sentence chunk |
| Quality | a listening test on a fixed text set, English and Italian |
| Interruption and cancellation | time to silence on cancel; clean stop mid-word; resume behaviour |
| Streaming | incremental synthesis from a growing text |
| Offline / online | fully offline operation; network calls (a capture) |
| Resources | CPU and RAM while speaking; installed size |
| Windows APIs / engines | the API surface used; Python 3.10 availability; packaging |
| Provenance and licensing | the licence of code and voices; attribution |

**Output:** an engine shortlist for A2 and the cancellation facts XR-8 needs.

### 3.3 V2-A0c — what the shell probe determines

**Questions** (in a scratch build, never the product CSP or the product shell):
1. Does QtWebEngine grant `getUserMedia` microphone access through a permission handler, and how
   is that shown to the user?
2. Does Silero WASM run under a test CSP that has `'wasm-unsafe-eval'`, and at what cost?
3. Does `QSystemTrayIcon` meet the idle invariant? [I]
4. Can a Win32 global hotkey (`RegisterHotKey`) be bound from the shell, and what happens on a
   collision? [I]
5. Packaging size and start-up cost.

**Output:** whether Qt is suitable for A1 option B, A3a and the tray. Alternatives are noted, not
chosen. The existing legacy Qt shell (`gui_qt.py`) and its P19 S7 attach are evidence, not a
commitment.

## 4. Decision register (XR) — authoritative

Unresolved decisions stay unresolved until the user decides them. A recommendation is not a
decision.

**XR-1 — what an execution inherits from its settings sources** — **DECIDED 2026-10-03** (ADR-0049)
- **Decision:**
  - all three sources are in scope;
  - exclude by default with an explicit, recorded opt-in;
  - the inventory is always on;
  - a per-source fallback to recorded-only;
  - deny by exit code 2.
- **Open within it (verification, not choice):**
  - what each flag excludes;
  - whether the login survives each narrowing;
  - how a halt combines with exit code 2.

  PV-19 observes all three.
- **Phase:** P20 (PV-10, PV-19).

**XR-2 — what declaring `browser` requires** — OPEN (plan §33 Q18)
- **Evidence:** F-2 (CDP primitives without model calls), F-4 (snapshot, placeholders), F-5
  (navigation-only filter), F-6 (telemetry).
- **Options:**
  - **(a)** an action class + an isolated profile + a request-level filter + telemetry off:
    complete, and the most work;
  - **(b)** an action class only, the rest per harness: uneven;
  - **(c)** keep it undefined until A4.
- **Owner:** user · **Phase:** written as the browser capability ADR before A4.
- **Depends on:** ADR-0037, XR-12 (decided), XR-9.
- **Blocks V1:** no (`browser` withdrawn) · **Blocks V2:** A4 · **Safe to stay open:** yes, until A4.

**XR-3 — trust model for executable or third-party skill content** — OPEN
- **Evidence:** F-10, F-56.
- **Options:** a review gate; pinning by hash; a CI scan; allowed-tools declarations; no script
  execution. Combinations are possible, each trading safety for coverage.
- **Owner:** user · **Phase:** V1.x-O5 · **Depends on:** XR-1 (decided; skills may arrive through
  the sources).
- **Blocks:** O5 · **Safe to stay open:** yes.

**XR-4 — where speech becomes text, and its privacy rule** — ANSWERED: placement A, no raw-audio retention (r59:43 item 6)
- **Evidence:** F-31, F-33, F-34, F-35, F-37.
- **Options:**
  - **(A) native sidecar:** shell and tray friendly; packaging gaps; no PWA.
  - **(B) SPA capture and VAD, local STT:** one capture path; a CSP change (`script-src` needs `'wasm-unsafe-eval'`; the policy at `archeus/api/auth.py:41-42` also sets `default-src`, `connect-src`, `img-src` and `frame-ancestors`, and any directive the runtime needs to widen is listed after A0c measures it) and
    a vendored runtime; QtWebEngine permission unverified.
  - **(C) external provider:** audio leaves the device; an ADR-0035 provider rule and a terms
    check.
  - **Privacy sub-choices:** raw-audio retention; what is recorded.
- **Owner:** user · **Phase:** A1 · **Depends on:** A0a (A0c for B).
- **Blocks:** A1 · **Safe to stay open:** yes.

**XR-5 — derived summaries in context assembly** — OPEN
- **Evidence:** F-20.
- **Options:** none; own-call summaries with provenance (ADR-0022).
- **Phase:** after P21 (PV-9) · **Safe to stay open:** indefinitely, unless truncation is measured.

**XR-6 — desktop-control capability word and action class** — OPEN (plan §33 Q18)
- **Evidence:** F-8, F-51.
- **Options:**
  - **(a)** a word + an action class + screen-capture handling;
  - **(b)** narrow typed integrations only;
  - **(c)** defer.
  - **Sub-choice:** retention of screenshots and UI Automation trees.
- **Owner:** user · **Phase:** the desktop capability ADR before A5.
- **Depends on:** ADR-0037, XR-9, PV-20.
- **Blocks:** A5 · **Safe to stay open:** yes.

**XR-7 — when `Message.modality` lands, with its provenance** — ANSWERED: (b) with V2-A1 (r59:43 item 7)
- **Evidence:** F-32; ADR-0042 §7; ADR-0050 §9.
- **Options:**
  - **(a)** a V1 nullable column now: no later migration; a field without a writer;
  - **(b)** with A1: one small migration then.
- **Recommendation (not a decision):** (b). (Stale label: answered (b), r59:43 item 7; see the ANSWERED line above.)
- **Phase:** V1 or A1 · **Blocks:** A1 · **Safe to stay open:** yes.

**XR-8 — what "interrupt" means for streamed or spoken output** — ANSWERED: playback stop only, client-local (r59:60 Q-A2-8)
- **Evidence:** F-41, F-47, F-48.
- **Options:**
  - **(a)** client-local playback stop only;
  - **(b)** also cancel the producing own call, as a recorded command distinct from mission
    `stop` (ADR-0042 §1).
- **Phase:** A2 · **Depends on:** A0b's cancellation facts.
- **Blocks:** A2, PV-11 · **Safe to stay open:** yes.

**XR-9 — "telemetry off and verified" as a precondition for adopting any third-party component or harness** — ANSWERED: harness counts, uniform gate (a) (r59:43 item 5)
- **Evidence:** F-6.
- **Options:**
  - **(a)** a uniform gate: some components become unadoptable;
  - **(b)** case by case: inconsistent.
- **Scope note:** XR-9 is the component-trust gate. Skills trust is XR-3, and execution context
  is XR-1.
- **Phase:** before the first adoption (A1, A2, A4, A5).
- **Blocks:** those phases · **Safe to stay open:** yes, until the first adoption.

**XR-10 — activation for voice input** — **DECIDED 2026-10-03** (ADR-0050 §2)
- **Decision:** push-to-talk only.
- **Wake word:** PV-21. Reopening it requires an explicit amendment of ADR-0050 §2.
- **Scope note:** together with XR-4, it forms "the speech input architecture".

**XR-11 — ADR-0050** — **DECIDED 2026-10-03.** Approved with A1, A2, A4 and A5 folded in; A3
resolved by XR-10.

**XR-12 — does `browser` ship in P22?** — **DECIDED 2026-10-03.** No. It is withdrawn from P22
(ADR-0037 "Amended") and designed with its action class in the browser capability ADR before A4.

**XR-13 — OS-level sandbox in P20** — **DECIDED 2026-10-03** (ADR-0051)
- **Decision:** no Archeus-owned sandbox in P20. P20 tests the application and harness boundary
  and threat-models the gap.
- **Later work:** PV-20, required before A5.

**XR-14 — Claude Code tool allowlists** — **DECIDED 2026-10-03** (ADR-0052; plan §33 Q22)
- **Decision:** option (a). Tool removal in P20 by `--tools` (allow-form) from action classes;
  `--disallowedTools "mcp__*"` except opted-in servers; never `--allowedTools`; unmapped
  built-in tools excluded by default.
- **Phase:** P20 (PV-22), after P19.5.
- The evidence and options at decision time are kept below for the record.
- **Evidence [A]:**
  - execution-architecture §2 specifies `--allowedTools` / `--disallowedTools` derived from action
    classes (e.g. no `Bash` for a pure `document` task);
  - p11-design-gate §18, the execution environment as built, lists only the environment and
    credential removal;
  - `archeus/harnesses/claude_code/adapter.py` (argv build, decision-time state; now line 219 calls `tools.tool_argv` (was :215 at a2dd9970)) passes the `--tools` allowlist built by `tool_argv` (`archeus/harnesses/claude_code/tools.py:110`; reworded at 08349058, was: passes no tool allowlist) and no `--add-dir`;
  - only own calls disallow write tools (`archeus/harnesses/calls.py:74`).

  The fail-closed hook is therefore the only per-tool gate for Claude Code executions.
- **Options:**
  - **(a)** P20 builds the allowlists as specified: capability removal before the hook, as
    ADR-0007 intends.
  - **(b)** P20 records the hook as the sole tool gate and amends execution-architecture §2: no
    new code, but one enforcement layer instead of two.
  - **(c)** P24's audit decides.
- **Owner:** decided by the user, 2026-10-03 · **Phase:** P20 (PV-22), after P19.5.
- **Blocks V1:** P20 acceptance (G6) · **Blocks V2:** A4 and A5 rely on capability removal.
- **Decision brief (2026-10-03):** [XR-14_TOOL_ALLOWLIST_BRIEF.md](XR-14_TOOL_ALLOWLIST_BRIEF.md).
  - Hook failures fall to Claude Code's permission flow.
  - `--allowedTools` pre-approves rather than restricts; `--tools` restricts.
  - Most risky classes ride on Bash.
  - Draft ADR text exists for all three options.
  - Decided 2026-10-03 (ADR-0052). The options and evidence above are kept for the record; the decision text governs.

## 5. Backlog (PV) — authoritative

**Class:**
- **V1:** a V1 phase owns it;
- **V1.x:** after V1, before V2;
- **V2:** an assistant-layer phase;
- **R:** research only.

| ID | Item | Source | Owner (subsystem) | Phase | Prerequisites | ADR first? | Class | Acceptance / evidence | Status |
|---|---|---|---|---|---|---|---|---|---|
| PV-1 | Windows STT/VAD benchmark (§3.1) | F-25…F-29, F-34, F-36 | research | V2-A0a | — | no | R | dated report covering every §3.1 dimension on the hardware matrix | note 2026-12-06 (docs/research/2026-12-v2-a0a-results.md, "Verdict: NO ENGINE MEASURED"); missing: every §3.1 dimension measured on the hardware matrix (answered: Q-A0a-1 to Q-A0a-9 owner-recorded only, accept counts, punctuation separate, close licence gate before any run, PC only to start, r59:15; clips and model downloads approved r52:431, r52:437). 2026-12-07 (fyq1110): still NO ENGINE MEASURED (`docs/research/2026-12-v2-a0a-results.md`:3, :59-66). Harness: faster_whisper and whisper_cpp batch adapters are real (fyq1052; results :72), streaming adapters for both are built (fyq1083; readiness :30), the endpoint measure is built (fyq1067); all were exercised with fake engines only; sherpa_onnx is still a stub (`tools/v2_research/a0a_bench.py:224-225`). Still missing: installs (faster-whisper with ctranslate2 4.9.2, a whisper.cpp binary; owner O-2), owner Q42 (local-run reading of the Whisper weights), Q43 and Q48, hand-marked clips (W2) and the first run. Whisper weights are downloaded for local measurement only (results :50). Acceptance not met |
| PV-2 | Voice capture + VAD + STT path | F-25, F-31, F-35 | clients + a voice device component | V2-A1 | PV-1, XR-4 (answered), XR-9 (answered), A0c if XR-4 = B (answered: XR-4 = A, r59:43 item 6, so A0c is not needed) | no (ADR-0050 governs) | V2 | §2 A1 acceptance | blocked-decision (PV-1 open: `docs/research/2026-12-v2-a0a-results.md`, "NO ENGINE MEASURED"; Q-A1-5 and Q-A1-6 open: owner-answers-r59.md:48; answered: Q-A1-1 r59:45, Q-A1-7 r59:45, Q-A1-8 r59:45 (needs a read-only code check first), Q-A1-2, 3, 4, 9 to 14 r59:48). 2026-12-07 (fyq1110): the microphone threat entry is drafted for ADR-0051 §3 (`docs/research/2026-12-v2-a1-microphone-threat-entry.md`, `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md`) and not pasted; the owner pastes it after Q46. Where it goes is OPEN (CONFLICT B: threat-model Boundary 9 against ADR-0051 §3; paste file :8). The PV-2 note stays DRAFT (readiness E18). Still open: Q-A1-5 and Q-A1-6 (PV-2 note section 10), Q-A1-9 onnxruntime version (`docs/research/2026-12-v2-py310-wheels-check.md`:40). Not delivered: no engine measured (PV-1) |
| PV-3 | `Message.modality` + engine provenance | F-32 | Core domain, the messages command | V2-A1 | XR-7 (answered) | no (ADR-0042 §7, ADR-0050 §9) | V2 | migration test; provenance on every voice message | design note 2026-12-pv3 (draft); XR-7 answered (b); owner to accept the note (answered: O2 r59:43 item 8, O3 option B r59:43 item 9, O4 to O7 r59:55, ADR §1.6 Q1 "never by voice alone" r59:45 item 2). 2026-12-07 (fyq1110): the note is still DRAFT, not accepted (`docs/research/2026-12-pv3-message-modality-design-note.md`:9). O4 is only partly answered: r59:55 keeps stt_model, and whether stt_version joins it as the provenance pair is open (note :164). O6 and O7 are settled (note :102, :82). Downgrade and old-row value stay open (note :165, :166) |
| PV-4 | Spoken output, sentence chunking, half-duplex first | F-41, F-47, F-48 | clients | V2-A2 | PV-18, XR-8 (answered), XR-9 (answered) | no | V2 | §2 A2 acceptance | parked (answered: Q-A2-2, 3, 4, 6, 7, 8, 9, 10, 11 in r59:60; OPEN-PV4-BARGEIN key or button r59:8; OPEN-PV4-CRED r59:9; OPEN-PV4-WORD r59:10) |
| PV-5 | Tray and push-to-talk hotkey | none (tray and hotkey probed in A0c: Q3 tray idle PASS, `docs/research/2026-12-v2-a0c-probe-results.md` 200-220; Q4 hotkey collision INCONCLUSIVE, same file 67-89; §1 item 22, PV-16 research) | desktop client | V2-A3a | PV-16; A1 for the hotkey | no | V2 | idle invariant; hotkey never opens the microphone unprompted | parked (answered: Q1 separate process r59:45 item 10; Q11 observe-only pairing r59:43 item 4; Q-XR9-tray r59:45 item 1; Q2 to Q13 r59:49; OPEN-PV5-ESTOPNOTE, ESTOP, RESUME, SINCE r59:11 to r59:14; Q2 start at sign-in conflicts with OPEN-PV5-ESTOP: see triage) |
| PV-6 | Desktop-control capability harness | F-8, F-51 | harnesses, policy | V2-A5 | XR-6, XR-9 (answered), PV-20, ADR-0037 | **yes** (desktop capability ADR) | V2 | §2 A5 acceptance | blocked-decision (XR-6 open: this doc line 390) |
| PV-7 | `browser` capability harness | F-2, F-4, F-5 | harnesses, policy | V2-A4 | XR-2, XR-9 (answered), ADR-0037; PV-20 considered (ADR-0051 §5) | **yes** (browser capability ADR) | V2 | §2 A4 acceptance; Playwright on the installed Chrome, which identifies itself as automated; no stealth, anti-detection, persona or TLS impersonation (Q167, PV-42) | blocked-decision (XR-2 open: this doc line 353) |
| PV-8 | Skill trust + CI scanning + review metadata | F-9…F-11, F-56 | skills | V1.x-O5 | XR-3 | no (orchestration reconciliation §25) | V1.x | scanner in CI; no unreviewed script runs; plus a report-only audit of CLAUDE.md, hook and skill files (stale paths, contradicting files, old-model prompt patterns, oversize files) for every harness, never rewriting a file (Q164, 2026-12-12, `docs/research/2026-12-reel-claims-check.md` item 1) | owned (O5) |
| PV-9 | Measure context truncation; summaries only if needed | F-20 | context, knowledge | after P21 | P21 data, XR-5 | no | V1.x | a truncation measurement report per execution: bytes kept and dropped and answer quality, not bytes alone (reel check item 8) | parked (deferrable indefinitely); feeds PV-41; the context-size warning threshold is set from these numbers (Q175) |
| PV-10 | Build the ADR-0049 rule: spawn flags, opt-in, inventory, exit-code-2 deny | F-1 | harnesses/execution | **P20** | ADR-0049 (DECIDED) | no | **V1** | G6: exclusion, inventory, fallback and deny tests | slice E closeout committed (a7346230); PV-19 run partly failing (O4, O5 open) |
| PV-11 | Interrupting a streamed text reply | F-41 | conversation client | V2-A2 | XR-8 (answered) | no | V2 | no mission state change without a recorded command | parked (cross-ref PV-4) (answered: Q-A2-8 playback stop only, client-local, r59:60; XR-8) |
| PV-12 | Own-call retry rule for streams | F-45 | own calls (ADR-0022) | V1.x | own calls streaming | no | V1.x | retry only before the first byte; mid-stream errors raised | parked (deferrable indefinitely) (answered: Q1 to Q7 accepted, stays parked, r59:61) |
| PV-13 | Windows OS-sandbox mechanisms study (AppContainer, Job objects, Windows Sandbox) | F-22 | research, security | before PV-20 | — | no | R | dated report: confinement achievable for a Node CLI plus its child shells | delivered 2026-10-07 (pv13 study) (answered: Q5 built-in Claude Code file tools outside any sandbox accepted as a known gap, r59:62, suggested; Q4 stays with Q-MXC-1, r59:62; Q1 to Q4 open, r59:67) |
| PV-14 | Telemetry-off verification per adopted component | F-6 | security | each adoption | XR-9 (answered) | no | V2 | network capture + configuration proof | blocked-decision (PV-14 Q1 to Q7 open: r59:53 does not map to them, owner-questions-r55.md Q26). 2026-12-07 (fyq1110): the proof procedure is written (`docs/research/2026-12-v2-pv14-telemetry-proof-procedure.md`), not run. Q1 to Q7 are still open per its section 5; the owner checklist (section 8) rests on O1 to O8 recommendations, not rulings. The G5 reach table (end of that file) adds the bypasses listed in the row 18 note. Not delivered: no capture, no evidence file |
| PV-15 | Spoken Attention items | O-J | clients | V2-A3b | PV-4 | no | V2 | §2 A3b acceptance | parked (answered: PV-5 Q13 approvals spoken only as "a plan waits for your decision", r59:49) |
| PV-16 | Desktop shell probe (§3.3) | F-33, F-34 | research | V2-A0c | — | no | R | dated report answering §3.3; follow-up: a headless render and element-tree check so an agent can test the GUI without a window (reel check item 5, Rune pattern; no framework adopted) | probe run 2026-12-06: Q2 PASS (option B only), Q3 PASS, Q4 INCONCLUSIVE, Q5 FAIL (footprint); answer table in `docs/research/2026-12-v2-a0c-probe-results.md`; Q5 is PASS at the owner's 700 MB limit (A-A0C-1206b, owner-answers-r52.md:441; the 300 MB FAIL is superseded) (answered: Q1 B, Q2 B1, Q9 observe-only token, r59:43 item 2; Q4 fail closed, r59:43 item 3; Q3 PyQt6, r59:45 item 8, replaced by PySide6 on 25 Dec 2026, Q512; Q5 and Q8 yes, r59:45 item 7; Q6 loopback origin, Q7 Silero vendored, r59:54; Q4 supervised window-focus run of about 1 minute, r52:441) |
| PV-17 | Archeus MCP server tool design | F-24 | API | post-V1 (plan §33 Q13) | Q13 | **yes**, when scheduled | V2 | — | parked |
| PV-18 | Windows TTS survey (§3.2) | research §23 | research | V2-A0b | — | no | R | dated report answering §3.2 | note 2026-12-03 (docs/research/2026-12-v2-a0b-tts-survey.md, "Recommendation: None"); missing: measured latency, cancellation, streaming, resources and quality (§3.2); licence rows LIC-G1 and LIC-G4 open (answered: Piper excluded from A2, Kokoro dropped, SAPI first, Italian voice quality a hard item: r59:60 Q-A2-2, 3, 10, 4) |
| PV-19 | Observe one real execution per ADR-0049 source rule | ADR-0049 undocumented points | harnesses/execution | **P20** | ADR-0021 answered for one harness | no | **V1** | recorded inventory matches the flags; the login survives or the fallback is shown; exit-2 and halt behaviour observed | blocked (ADR-0021) |
| PV-20 | Archeus-owned OS-level sandbox for executions on Windows *(new 2026-10-03)* | F-22; ADR-0051 §5 | execution, security | V1.x security remediation, built in parts and not admitted to production dispatch (ADR-0051 note 2026-10-07 and amendment 2026-11-01; ADR-0053); **required before V2-A5**; considered for A4 | PV-13 | **yes** | V1.x | confinement tests: filesystem outside the worktree and network denied for a Claude Code execution | decided (ADR-0053; its blocker A4 is harness identity, not V2-A4): V1.x remediation, parts built and not admitted to production dispatch; no native run authorised (ADR-0051 2026-10-07 and 2026-11-01 amendment) |
| PV-21 | Wake-word activation *(new 2026-10-03)* | F-38, F-39; XR-10 | voice device component | after V2-A1 | an ADR-0050 §2 amendment; an on-device detector with a licence-clean model (PV-1's candidates); a short rolling buffer discarded unless activated; nothing before activation becomes a `Message` or is stored; a visible always-listening indicator; opt-in only | **yes** (amends ADR-0050 §2) | V2 | false-accept and false-reject rates; a no-retention proof; an indicator check | parked (answered: Q1 to Q4 and Q6 to Q9 accepted, r59:66; Q5 detector licence open) |
| PV-22 | Claude Code tool removal per ADR-0052: action-class → `--tools` mapping in the adapter, `mcp__*` deny, never `--allowedTools`, unmapped tools excluded *(new 2026-10-03)* | XR-14; brief §3 | harnesses (Claude Code adapter) | **P20**, after P19.5 | ADR-0052 (DECIDED); P19.5 finished; ADR-0021 for the observed run | no (ADR-0052 decides it) | **V1** | argv per class set; mapping completeness against `ACTION_CLASSES` and the canonicaliser; CLI drift test; mutations (drop a row, add `--allowedTools`, drop `mcp__*`, drop `--settings`); observed run; the effect of excluding the subagent and todo tools measured | mapping built (`archeus/harnesses/claude_code/tools.py` `tool_argv`, called by the adapter; checked 2026-12-22); observed run, drift test and measurement not confirmed |
| PV-23 | Task-state vocabulary for missions, tasks and executions: compare Archeus states with the seven A2A task states chosen by research change 7 (submitted, working, input-required, completed, failed, canceled, rejected; AUTH_REQUIRED, which the A2A spec also defines, is left out and the research gives no reason for it); terminal state refuses further edits; a CANCELLED task counts as closed only once a person accepts the result without it (owner Q438, 2026-12-22); owner questions = PV23-Q1 (display or stored state) and PV23-Q3 (Mission BLOCKED: input-required or working?), `docs/research/2026-12-pv23-state-vocabulary-design-note.md` section 10 *(new 2026-12-02, agent-coordination research #7)* | `docs/research/2026-12-agent-coordination-research.md` | Core domain (design note only) | V2-A0a/b/c (research) | none | no | R | dated note mapping each Archeus state to the vocabulary, naming gaps; no code | delivered 2026-12-03 (docs/research/2026-12-pv23-state-vocabulary-design-note.md, sections 2 and 4) |
| PV-24 | Claim-by-lock work board with an explicit dependency field and auto-unblock on completion, for missions and Attention items *(new 2026-12-02, research #9)* | same | Core missions | V1.x | PV-23 | no | V1.x | design note first; then tests: exclusive claim, dependency unblock, no double claim | parked |
| PV-25 | Reports as data: a verification or hand-back result is parsed from fixed fields and checked against the real diff and test output, never against prose *(new 2026-12-02, research #8)* | same | verification (evidence, reviewer) | V1.x | none | no | V1.x | tests: a claim not backed by the diff stat or the test output file is refused; free text never reaches a prompt unscrubbed; a report that names no check Core recorded goes back to its author once, then to the person (2026-12-22: today three labelled lines are enough, `executions.py` `handback_check`) | questions accepted |
| PV-26 | Evaluator step with a fixed rubric before a mission result is accepted (evaluator-optimizer) *(new 2026-12-02, research #11)* | same | verification reviewer | V1.x | PV-25 | no | V1.x | rubric document; tests that a result failing the rubric is not accepted. PV26-Q7 (review findings out of the lesson input) is built, and fyq1686 also took review lessons out of the reviewer's standing rules | questions accepted |
| PV-27 | Harness-level resource gate: a pre-execution hook checks CPU and free memory against the account's resource policy and denies with the numbers *(new 2026-12-02, research #3)* | same | execution, resources | V1.x | ADR-0049 hook rule (PV-10) | no | V1.x | tests: a start above the ceiling is denied with the measured numbers; below it passes | questions accepted |
| PV-28 | Mission cards: show each mission's Tasks as self-contained cards (objective, expected output, boundaries, touches, acceptance, plus the base revision it was cut from, the verification command, and the review gate) in the clients; map the card format the coordinator uses (scope, accept, verify, review) onto the existing `Task` fields and name the missing ones *(new 2026-12-02, owner idea: cards give each mission clarity)* | owner 2026-12-02; the coordinator card format (card file outside git, not cited here); `archeus/core/domain/entities.py` Task | Core domain (field gaps), clients (card view) | V1.x (field gaps) / V2 (client view) | PV-23 | no | R | design note (new card id): field-by-field table, gaps, a stale-base check; then tests per added field; each card is a thin end-to-end slice with its own end-to-end check, and carries an away-safe flag: nothing is dispatched unattended while an owner question is open (Q177); each acceptance criterion names the one check that decides it, or a person (2026-12-22: a criterion holds only its text and automatic or human). The worker receives the whole contract on every start and retry since fyq1678 | note 2026-12-03 (docs/research/2026-12-pv28-task-fields-design-note.md) and 2026-12-06 (docs/research/2026-12-pv28-mission-cards-design-note.md); missing: tests per added field (V1.x build) (answered: Q4, Q5, Q7, Q9 accepted, r59:56; Q1, Q2, Q3, Q6, Q8, Q10 parked until V1.x, r59:56 and r59:67) |
| PV-29 | Mission living roadmap: per-mission phases, low/likely/high estimates written before work, Core-measured active intervals, structured hand-back and time record, percentage = spent / (spent + remaining) from the formula only, end-date forecast, calibration from history, GUI and TUI Roadmap tab, estimate-first contract for every dispatched task *(new 2026-12-12, owner request)* | owner 2026-12-12; `docs/research/2026-12-mission-roadmap-design-note.md` | Core missions, executions, API, clients | V1.x (Q157: first after V1) | PV-25, PV-28 | no | V1.x | design note cards MR-1 to MR-12, each with its red test | design note 2026-12-12; owner Q157, Q158, Q159 answered |
| PV-30 | Roadmap tools over the Archeus MCP surface: submit an estimate, a hand-back, read a mission roadmap, through the same application commands as HTTP *(new 2026-12-12)* | design note MR-13 | API | post-V1 MCP admission | PV-17, PV-29 | with PV-17's ADR | V2 | tool and HTTP submit the same validated command; an execution cannot change another task's records | parked |
| PV-31 | The assistant explains a mission's roadmap (spoken or in conversation), citing the snapshot sequence and rereading when stale *(new 2026-12-12)* | design note MR-14 | clients | after V2-A2 | PV-29, PV-4 | no | V2 | every spoken figure matches the roadmap snapshot it cites | parked |
| PV-32 | Mission Pet: an always-on-top companion window, second surface of the `archeus-tray` process, showing running missions (titles shown, PET-1), what agents do, waiting approvals and limits; counts until PV-29, then its percentage and finish date; static frames on state change, observe scope only, no control actions *(new 2026-12-12, owner request)* | `docs/research/2026-12-v2-pet-companion-research.md` | clients (tray process) | V2-A3c | V2-A3a (PV-5), PV-29 for the percentage | no | V2 | the research note's section 7 acceptance list (idle invariant with the Pet on, observe-only credential, no focus steal, Core-down state, reduced motion, PySide6 run) | research 2026-12-12; PET-1, 2, 3, 7 answered |
| PV-33 | Roll an execution back by git ref (one commit or worktree per execution), never by session snapshots (they miss Bash and subagent edits) *(new 2026-12-12, scan #1)* | `docs/research/2026-12-agent-practice-scan-r1.md` | execution, git store | V1.x | — | no | V1.x | a Bash-made change is undone by the rollback; a snapshot-only rollback test fails; stopping an agent first asks it to save and confirm, and kills only after a timeout (Q177) | parked |
| PV-34 | Acceptance status writable only by the checker; a worker cannot edit the tests or flip the status *(new 2026-12-12, scan #2)*. Built (owner Q429, 2026-12-22): the worker may edit, but a task that edited or deleted an existing test, or changed CI or check configuration, does not succeed or merge until a person accepts it (`p13-design-gate.md` §6); no write-time denial | `docs/research/2026-12-agent-practice-scan-r1.md` | verification | V1.x | PV-25 | no | V1.x | `tests/test_fyq1688_judging_files.py`: a task that changed what decides its checks waits for a person | built |
| PV-35 | PV-26 evaluator: a turn or time bound and a transcript-provable condition in the rubric; task completion gated by a hook that blocks with feedback (exit 2) on the PV-27 hook path *(new 2026-12-12, scan #3, #4)* | `docs/research/2026-12-agent-practice-scan-r1.md` | verification, harnesses | V1.x | PV-26, PV-27 | no | V1.x | an unprovable condition is refused; a completion without the gate's pass is blocked with its reason | parked |
| PV-36 | Peer-message rule for agent-to-agent text: plain text only, never consent, commands inert, inbound held by default, size cap *(new 2026-12-12, scan #5)* | `docs/research/2026-12-agent-practice-scan-r1.md` | conversations, policy | V1.x | — | no | V1.x | an approval claim in a peer message changes nothing; an over-size message is refused | parked |
| PV-37 | Quota wait-and-resume: an execution that hits a usage limit waits for the reset and resumes from a recorded point instead of failing *(new 2026-12-12, scan #6)* | `docs/research/2026-12-agent-practice-scan-r1.md` | execution, accounts | V1.x | — | no | V1.x | a limit hit mid-run resumes after the fake reset with no lost work; when the harness itself is out, the execution can move to a named backup harness (Q177) | parked |
| PV-38 | Fan-out replay and run budget: rerun from saved per-agent results (the first changed prompt reruns everything after it); per-run token ceiling and agent-count cap with a large-run warning *(new 2026-12-12, scan #7, #8)* | `docs/research/2026-12-agent-practice-scan-r1.md` | execution, resources | V1.x | — | no | V1.x | replay reruns exactly the changed suffix; a run over the cap is stopped with the numbers | parked |
| PV-39 | Mission views show token and time per phase, including the review and verification share, and a needs-input lane with peek and reply *(new 2026-12-12, scan #9, #11)* | `docs/research/2026-12-agent-practice-scan-r1.md` | clients | V1.x (with PV-29) | PV-29 | no | V1.x | the per-phase sums equal the execution totals; the needs-input lane also takes side questions without stopping the run (Q177) | parked |
| PV-40 | Orchestration eval set: 20 to 50 cases from real failures (false done, stale triage, duplicate reports), graded on outcome, pass^k for stability, run when the harness or model changes *(new 2026-12-12, scan #10)* | `docs/research/2026-12-agent-practice-scan-r1.md` | process, tests | V1.x | — | no | R | the set exists and runs; a known false-done case fails it | parked |
| PV-41 | Tool output kept out of context: per-harness check of which tool outputs Archeus can intercept, full output in a local indexed store, the agent gets a bounded slice plus a search call; no silent truncation; no context-mode code (Elastic License 2.0) *(new 2026-12-12, Q165)* | `docs/research/2026-12-reel-claims-check.md` item 8 | context, harnesses | V1.x, after PV-9 | PV-9 measurement | no | R | design note with the per-harness table and the PV-9 numbers it rests on | parked (after PV-9) |
| PV-42 | Obscura hands-on evaluation for the PV-7 browser: isolated container, no credentials, only pages we own; compare with Playwright on the installed Chrome (maturity, one maintainer, in-process V8 risk, stealth and persona features); then the owner decides on stealth *(new 2026-12-12, Q163)* | `docs/research/2026-12-reel-claims-check.md` item 7 | research, browser | V2-A4 | XR-2 | no | R | dated evaluation report and an owner decision on stealth | done 2026-12-12: `docs/research/2026-12-pv42-obscura-evaluation.md`; Q167: Obscura only for internal tests against our own pages, never for agent browsing of other sites |
| PV-43 | Intent restatement before dispatch: the assistant restates the request and waits for the owner's yes when the parse is low-confidence or the mission is large; small clear requests go straight through *(new 2026-12-12, Q169)* | `docs/research/2026-12-reel-claims-check-2.md` (pstack "in your own words") | conversation, missions | V2 | — | no | V2 | a large or uncertain request creates no mission before the owner confirms the restatement | open |
| PV-44 | Goal restatement in every agent brief: the brief builder asks each agent to restate its card's goal first, and the coordinator compares it with the card before merging *(new 2026-12-12, Q170; already in the manual brief template)* | `docs/research/2026-12-reel-claims-check-2.md` | orchestration | V1.x | — | no | V1.x | brief-builder test: every built brief has the restatement line, and a hand-back without it is flagged | restatement built 2026-12-22 (fyq1690: the hand-back's `Goal:` line asks for the task in the worker's own words, and a missing line is flagged); the comparison with the card is open |
| PV-45 | Opt-in ADHD-friendly style for owner-facing summaries (next action first, numbered steps, time estimates, one next action at the end), off by default; never for agent hand-backs *(new 2026-12-12, Q171)* | `docs/research/2026-12-reel-claims-check-2.md` (`ayghri/i-have-adhd`, MIT) | assistant, settings | V2 | — | no | V2 | a setting switches owner summaries to the style; hand-backs unchanged | open |
| PV-46 | Measured audit of nested-corner radius and pill padding in the app before any change (inner radius from outer minus padding minus border, with a floor; icon offset in full pills) *(new 2026-12-12, Q172)* | `docs/research/2026-12-reel-claims-check-2.md` (Ariakit reels; primary source not found) | client design | V1.x | fyq1507 | no | R | screenshot table of every nested pair with measured and proposed radius; owner picks | parked |
| PV-47 | Mission intake interview: before a plan exists the assistant asks the owner one question at a time, each with a recommended answer, until the plan is settled; the questions and answers are a Core record of the mission *(new 2026-12-12, Q173; Pocock 0:12-0:17)* | `docs/research/2026-12-agent-workflow-videos.md` | missions, conversation | V1.x record, V2 UI | PV-43 | no | V1.x / V2 | a mission carries its intake Q&A; a plan cannot be marked settled with an open intake question | open |
| PV-48 | Worker plan approval before the first edit: the coordinator checks each worker's plan against its card; the owner is asked only when the plan changes the scope *(new 2026-12-12, Q174; Herk 0:12-0:13)* | `docs/research/2026-12-agent-workflow-videos.md` | orchestration | V1.x | PV-44 | no | V1.x | a worker's first edit is refused until its plan is approved; a scope change raises an owner question | open |
| PV-49 | Work Ledger: one work-tracking service over missions, tasks, executions and sessions with two read models, an agent brief (cursor, bounded) and a human board (Board, Agents, Timeline, Flow, History, Why); the coordinator proposes the split of a goal into tasks and nothing starts until a person, or a rule that person set for this, accepts it (2026-12-22; PV-43 confirms the intent and PV-48 one worker's plan, neither covers the split); agents self-manage through six verbs (brief, claim, progress, block/ask, propose, done) under execution-scoped tokens, Core stays the only writer, measured facts and agent claims never mix *(new 2026-12-14, owner request in session)* | `docs/research/2026-12-v2-work-ledger-research-and-design-note.md` | Core work, API, clients, assistant | V1.x slices W-1 to W-4, V2 W-5 to W-9 | PV-23, PV-24, PV-28, PV-29, PV-36, PV-39 | no | V2 | design note first (delivered); then slice W-1 (state categories and the Why view), W-2 (agent brief); then an ADR for two-way sync with other trackers (W-Q6, answered 2026-12-26: Archeus's own tracker is the source, Jira and Azure Boards connect to it); W-Q8 answered the same day (lessons cross projects through memory, the board stays per mission) | open |

## 6. Security and trust map

| Concern | Held by | State |
|---|---|---|
| Inherited hooks, plugins, skills, MCP servers, permissions, CLAUDE.md (user, project, local) | ADR-0049 · PV-10 · PV-19 | DECIDED; built in P20 |
| Whether another hook widens Archeus's deny | ADR-0049 §3: exit code 2 | DECIDED; observed in PV-19 |
| Legacy Archeus hooks inside executions | P0.5 guard (`ARCHEUS_EXECUTION_ID`) [A] | built |
| Managed settings | always apply [DOC]; recorded, never excluded | fact |
| Execution isolation: application-level vs OS-level | ADR-0051 · PV-13 · PV-20 | DECIDED for V1 (no OS sandbox in V1); PV-20 partly built, not admitted (ADR-0053) |
| Tool removal (capability removal) | ADR-0052 · XR-14 · PV-22 | DECIDED; built in P20 (after P19.5) |
| Browser control | ADR-0037 "Amended" · XR-2 · PV-7 · §2 A4 | withdrawn from V1; OPEN for V2 |
| Desktop control, input injection, PowerShell | XR-6 · PV-6 · PV-20 · §2 A5 | OPEN |
| Microphone | ADR-0050 §2 (push-to-talk) · XR-4 privacy · ADR-0051 §3 threat entry | DECIDED (activation); OPEN (placement) (answered: placement A, no raw-audio retention, r59:43 item 6; placement now DECIDED, A) 2026-12-07 (fyq1110): the state above reads OPEN and DECIDED for placement. Placement A is DECIDED (r59:43 item 6). What stays OPEN is where the threat entry is written (threat model Boundary 9, or ADR-0051 §3; CONFLICT B in `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md`:8) and the owner paste after Q46 |
| Wake word | PV-21 | deferred |
| Screen capture | XR-6 sub-choice · ADR-0050 §11 · ADR-0051 §3 | OPEN |
| Third-party component trust (telemetry) | XR-9 · PV-14 | OPEN (answered: uniform gate (a), r59:43 item 5) |
| Skills trust | XR-3 · PV-8 | OPEN (O5) |
| Approvals and destructive confirmations never by voice | ADR-0042 §7 [A] | DECIDED |
| Fetched or model text never a command | ADR-0042 §6 [A] | DECIDED |
| CSP as a boundary (WASM) | XR-4 option B | OPEN |
| Provider credentials never in an assistant component; cloud STT is a provider | ADR-0050 §8 · ADR-0035 | DECIDED |

## 7. Reconciliation — every research finding to its record

| Findings | What they are | Classification | Where it lives | V1 impact | V2 impact | Decision |
|---|---|---|---|---|---|---|
| F-1 | executions load their settings sources | decided | ADR-0049, PV-10, PV-19 | **P20** | none | XR-1 (decided) |
| F-2, F-4, F-5 | CDP primitives; snapshot and placeholders; navigation-only filter | V2 / reference | XR-2, PV-7, §2 A4 | none (`browser` withdrawn) | A4 | XR-2 |
| F-3, F-42, F-43 | the Browser Use `Agent` loop; tool-call healing; Fury's loop and unsandboxed bash | rejected | ADR-0050 §6; ADR-0042 §6; ADR-0006, 0022 | none | must not enter | none |
| F-6 | telemetry on by default | requires decision (answered: XR-9 uniform gate (a), r59:43 item 5) | XR-9, PV-14 | none | A1, A2, A4, A5 | XR-9 |
| F-7, F-50 | cloud cookie sync; pickle and `torch.load` | rejected | §9 | none | none | none |
| F-8, F-51 | Windows desktop control; narrow integrations | requires decision / reference | XR-6, PV-6, PV-20; ADR-0050 §6 | none | A5 | XR-6 |
| F-9, F-11, F-56 | skills format; CI scanning and metadata; scanner evidence | V1.x | PV-8, V1.x-O5 | none | none | XR-3 |
| F-10 | third-party skill execution | requires decision | XR-3 | none | none | XR-3 |
| F-12, F-13, F-16, F-39, F-46, F-52, F-55 | `self_check` contract; scientific skills; `untrusted` marker; clap trigger; local-model shims; cloud character API; `browser-use-core` licence | reference only | §8, the research report | none | none | none |
| F-14, F-15, F-17, F-19, F-54 | cybersecurity skills; external memory stores; vector retrieval; OpenViking | rejected | §9; ADR-0012 | none | must not enter | none |
| F-18, F-21, F-23, F-37, F-40, F-53 | origin guard; CANDIDATE knowledge; handoff patterns; speech outside Core; UI vs transcript events; no notifications elsewhere | already in Archeus | ADR-0002, 0003, 0009, 0012, 0034, 0047 | none | none | none |
| F-20 | multi-size summaries | needs measurement | XR-5, PV-9 | none | none | XR-5 |
| F-22 | OS sandbox, credential proxy | decided | ADR-0051, PV-13, PV-20 | **P20 tests and threat model** | A5 needs PV-20 | XR-13 (decided) |
| F-24 | tool design for an MCP server | V2 | PV-17 | none | yes | Q13 |
| F-25…F-27, F-29, F-36 | Silero; whisper.cpp; Parakeet v3 runtimes; Blazing endpointing; Python 3.10 wheel gap | benchmark first | PV-1, §3.1 | none | A1 | none until A0a reports |
| F-28 | Parakeet EOU 120M | reference (no Windows path) | §1 item 13 | none | none | none |
| F-30, F-49 | Blazing as an app; the Jarvis persona copy | rejected | §9 | none | none | none |
| F-31, F-33, F-34, F-35 | speech placement; `getUserMedia`; WASM VAD vs CSP; `web-whisper` split | requires decision / verification (answered: XR-4 placement A, no raw-audio retention, r59:43 item 6) | XR-4, PV-2, PV-16 | none (no CSP change) | A1 | XR-4 |
| F-32 | no modality field | requires decision (timing) (answered: XR-7 (b) with V2-A1, r59:43 item 7) | XR-7, PV-3 | only if XR-7 (a) | A1 | XR-7 |
| F-38 | wake-word licences | decided (deferred) | ADR-0050 §2, PV-21 | none | after A1 | XR-10 (decided) |
| F-41, F-47, F-48 | interrupt keeps the partial; TTS sentence stream; half-duplex | V2 | XR-8 (answered: playback stop only, client-local, r59:60 Q-A2-8), PV-4, PV-11 | none | A2 | XR-8 |
| F-44 | compaction | rejected | ADR-0047 §6, ADR-0050 §7 | none | must not enter | none |
| F-45 | retry before the first streamed byte | reference | PV-12 | none | none | none |
| (gap) | Windows TTS surveyed (`docs/research/2026-12-v2-a0b-tts-survey.md`); voice licences open | research | PV-18, §3.2 | none | A2 | none |
| (gap) | `browser` word without an action class | decided | ADR-0037 "Amended" | P22 drops it | A4 | XR-12 (decided) |
| (gap) | tool allowlists specified, not built | decided | ADR-0052, PV-22 | **P20** | A4, A5 add mapping rows | XR-14 (decided) |

Every F-n appears in exactly one row.

## 8. External discoveries — the Archeus lesson, not the project

**Rule:** a project is evidence or inspiration, never an authority. Its agent loop, memory model,
routing model, permissions model and tool-execution model are not adopted unless a decision
here adopts the idea. **"Affects"** names what the lesson changes: architecture, planning,
testing, UX, security, or inspiration only.

| Source | Archeus lesson | Class | Record | Affects |
|---|---|---|---|---|
| Browser Use (X1) | The reusable layer is the CDP primitive under the loop; a domain filter must be request-level, not navigation-level; credentials go in as placeholders | V2 | XR-2, PV-7 | security, architecture |
| Browser Harness (X2) | Primitives without model calls are the right shape for a harness; never attach to the real profile | V2 | PV-7 | security |
| Windows Harness (X3) | Desktop control is a distinct risk class: foreground takeover, screen capture, PowerShell; its `install-skill` is how account homes get polluted | V2 / evidence | XR-6, PV-6, PV-20, ADR-0049 | security, architecture |
| AgentMemory (X4) | Injected memory needs a trust marker; Archeus's knowledge lifecycle already has a richer one | reference | ADR-0012 | inspiration |
| qmd (X5) | A DNS-rebinding origin guard on a local MCP server is table stakes; Archeus already has one | already in Archeus | — | — |
| Scientific Agent Skills (X6) | Scanners give false positives; the real risks are `.env` walks and generated `SKILL.md` | V1.x | XR-3, PV-8 | security, testing |
| Diagram Design (X7) | Per-skill version, compatibility and `last-reviewed` metadata; an output self-check contract | V1.x / reference | PV-8 | planning |
| Cybersecurity Skills (X8) | Dual-use skill content without behaviour tests is not adoptable | rejected | §9 | security |
| Awesome Harness Engineering (X9) | An OS sandbox plus a credential proxy around agents; handoff patterns already decided; tool design for an MCP server | V1 (test) / V2 | ADR-0051, PV-20, PV-17 | security, architecture |
| OpenViking (X10) | Summaries at several sizes for one item, only if measured; AGPL and a separate vector service rule it out as a dependency | V1.x / rejected | XR-5, PV-9 | planning |
| Blazing Transcribe (X11) | VAD-gated, endpointed STT: adaptive silence, quietest-point split, generation guard, keep-warm; macOS results predict nothing on Windows | research | PV-1, §3.1 | testing, architecture |
| Jarvis (X12) | Half-duplex (mute while speaking) is the simplest echo control; the persona is presentation, not architecture | V2 / rejected | PV-4; §9 | UX |
| Fury (X13) | Interrupt keeps the partial; a sentence-boundary stream for TTS; mid-stream errors raised, never truncated; its loop, tool-call healing and compaction are rejected | V2 / V1.x / rejected | XR-8, PV-4, PV-11, PV-12; ADR-0050 §6–§7 | architecture, UX |
| Huw Prosser's other repos (X14) | Client VAD feeding local STT works (`web-whisper`); narrow typed integrations before desktop control (`spotify-cli`); plaintext token files and `0.0.0.0` debug servers are counter-examples | V2 / reference | XR-4, ADR-0050 §6 | architecture, security |
| `ricky0123/vad` (X15) | Silero can run in the SPA, at the price of a CSP change and a vendored runtime | research | XR-4 (B), PV-16 | security, architecture |
| Windows speech components (X16) | Several runtimes have Windows binaries or CI; none is measured on consumer hardware; licences differ per model | research | PV-1, PV-21, §1 item 13 | testing, planning |

## 9. What must never enter V1 because it appeared in this research

- speech, STT, TTS, VAD, wake words, the tray and global hotkeys;
- microphone capture, screen capture, desktop input injection;
- the `Message.modality` column (unless XR-7 (a) is decided);
- any CSP change;
- the `browser` capability word, a browser harness, a desktop harness or their action classes;
- any third-party skill execution;
- any external memory store, vector or semantic retrieval, or derived summaries;
- any agent loop, tool-call parsing of model text, compaction by Archeus, or model call outside
  the router, including inside an "assistant" component;
- a second router, memory or approval path;
- any component with telemetry on;
- Jarvis or Fury code (no licence), and Blazing as an engine (macOS-only);
- persona copy and audio-reactive motion (already rejected in P16 §18.1).

**The only V1-facing work from this research:**
- P20 builds ADR-0049 (PV-10) and observes it (PV-19);
- P20 tests and threat-models the boundary ADR-0051 describes;
- P20 builds ADR-0052's tool removal (PV-22);
- P22 omits `browser`.

## 10. Dependency graph

```
research (report §1–§26)
  └─► findings F-1…F-56 (§7)
        └─► XR decisions (§4) ──► ADRs ──► PV backlog (§5) ──► phase (§2) ──► security/acceptance gate ──► go-ahead ──► implementation ──► evidence

V1 (owned by V1 phases; nothing else from this research)
  XR-1 ✔ ─► ADR-0049 ✔ ─► PV-10 (P20) ─► PV-19 observed run (needs ADR-0021) ─► G6 ─► P26
  XR-13 ✔ ─► ADR-0051 ✔ ─► P20 boundary tests + threat model ─► G6
  XR-14 ✔ ─► ADR-0052 ✔ ─► PV-22 (P20) ─► mapping, drift and mutation tests + observed run (needs ADR-0021) ─► G6
  (every P20 item above starts only after P19.5 is explicitly finished)
  XR-12 ✔ ─► ADR-0037 "Amended" ─► P22 descriptor work without `browser`

V1.x
  XR-3 ○ ─► PV-8 ─► V1.x-O5
  Q13 (plan, deferred) ─► PV-17 ─► ADR when scheduled
  P21 data ─► PV-9 ─► XR-5 ○ (only if truncation measured)
  PV-12 (only if own calls stream) · PV-20 (V1.x security remediation, ADR-0051 2026-10-07; ADR-0053)
  PV-25 (reports as data; no prerequisite) ─► PV-26 (evaluator rubric; prerequisite PV-25)
  PV-10 (P20) ─► PV-27 (resource start gate; section 5 prerequisite is the ADR-0049 rule; the ADR-0054 draft that would replace it is PROPOSED; a node CPU and RAM sampler is needed, none exists yet)

RESEARCH ONLY (any time, no product code)
  PV-1  ─► V2-A0a report ─┐
  PV-18 ─► V2-A0b report ─┼─► XR-4, XR-7, XR-8, A1 latency target, A2 engine, PV-21 candidates
  PV-16 ─► V2-A0c report ─┘
  PV-13 ─► Windows sandbox study (delivered) ─► PV-20's ADR

STRICTLY V2 (after P26; each phase: decisions ✔ + gate + go-ahead)
  XR-11 ✔ ADR-0050 governs everything below
  speech track:
    XR-4 ○ + XR-7 ○ + XR-9 ○ + A0a (+ A0c if XR-4 = B) ─► PV-2, PV-3 ─► V2-A1 ─► [A1 gate = §2 V2-A1 acceptance] ─► evidence
    XR-8 ○ + XR-9 ○ + A0b ─► PV-4, PV-11 ─► V2-A2
    A0c ─► PV-5 ─► V2-A3a (hotkey also needs A1) ;  A2 ─► PV-15 ─► V2-A3b
    after A1: PV-21 wake word ─► needs an ADR-0050 §2 amendment
  capability track:
    ADR-0037 (P22) + browser capability ADR (XR-2 ○) + XR-9 ○ ─► PV-7, PV-14 ─► V2-A4
    ADR-0037 + desktop capability ADR (XR-6 ○) + XR-9 ○ + PV-20 ─► PV-6, PV-14 ─► V2-A5

✔ decided   ○ open
```

Added 2026-12-11 (fyq1449) per owner answer r59:66: the PV-25, PV-26 and PV-27 entries of the V1.x block above (doc only).

## 11. Contradiction audit (re-run 2026-10-03, after the decisions)

| # | Check | Result |
|---|---|---|
| 1 | ADR-0049 vs the P0.5 guard | **consistent.** ADR-0049 Context item 2 and execution-architecture §2's tagging row both say the legacy hooks stand down |
| 2 | Settings-source scope | **consistent.** ADR-0049 Decision 1 covers user, project and local, and plan Q15 matches |
| 3 | ADR-0050 vs wake word | **resolved.** §2 is push-to-talk only; PV-21 requires an amendment of §2 |
| 4 | `browser` vs policy | **resolved.** Withdrawn from P22 (ADR-0037 "Amended"); the orchestration plan's descriptor row is annotated; `CAPABILITIES` never had it |
| 5 | Message modality | **consistent, open.** Domain-model §6 points to XR-7, ADR-0050 §9 binds the provenance to it, and the code has no field (as expected) |
| 6 | A3 dependencies | **corrected again.** A3a's tray needs only A0c, its hotkey needs A1; A3b needs A2 |
| 7 | PV-13 scope | **resolved.** XR-13 decided (ADR-0051); PV-13 is the study, feeding PV-20 |
| 8 | Duplicate decision/backlog tables | **consistent.** The research report's §20–§21 point here. Plan §31.5 is a summary that defers to §2 here |
| 9 | XR terminology and scope | **consistent.** XR-9 and XR-10 carry scope notes; XR-14 is new and named for what it asks |
| 10 *(new)* | V2-A2 depended on A1 as a whole | **corrected.** A2 needs no A1: barge-in is key or button only (OPEN-PV4-BARGEIN) |
| 11 *(new)* | execution-architecture §2 specifies tool allowlists that P11 §18 and `adapter.py` never built | **recorded as XR-14**, not fixed. ADR-0051 §2 states the gap |
| 12 *(new)* | ADR-0007's "sandbox flags" vs ADR-0051 | **consistent.** Both refer to harness-provided sandboxes, and ADR-0051 forbids describing V1 as OS-sandboxed |
| 13 *(new)* | ADR-0042 note and conversational-orchestration notes called ADR-0050 PROPOSED | **updated** to DECIDED in this pass |
| 14 *(XR-14 decision)* | execution-architecture §2 names `--allowedTools`, which pre-approves | **amended** (dated marker in §2): removal uses `--tools`/`--disallowedTools` (ADR-0052 §8) |
| 15 *(XR-14 decision)* | plan P20 "Depends: P19" vs §31.3's chain P19 → P19.5 → P20 and the user's sequencing | **corrected** to "Depends: P19.5 (explicitly finished)" |
| 16 *(XR-14 brief, not fixed)* | execution-architecture §5 (line 231: as built, 60 s) and §1 (`harnesses/hook.py`) describe the hook; p11-design-gate.md:91-92 quotes an HTTP `/v1/hook/evaluate` channel for execution-architecture §5, which that file does not contain | **recorded**, not fixed: stale descriptions of a working hook, outside XR-14 |

### 11b. Addendum 2026-12-07 (fyq1110): contradictions between this plan and today's notes

Each row names two places that disagree on a fact, and which one is right by the newer evidence. OPEN rows are the ones no note settles.

| # | Plan says | Note says | Right by newer evidence | Status |
|---|---|---|---|---|
| A1 | §1 row 11 (line 76): "onnxruntime 1.30 has no Windows wheel for Python 3.10" | `docs/research/2026-12-v2-py310-wheels-check.md` :14-17, :32: 1.23.2 has a cp310 win_amd64 wheel; the 1.30 claim is version-specific | the note (wording only; row 11 carries a dated note) | RESOLVED |
| A2 | §1 row 13 (line 78): whisper.cpp is "not blocked" by the licence conflicts | `docs/research/2026-12-v2-licence-register.md:48` (row 2, CONFLICT, Whisper weights); `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md:98` ("whisper.cpp is blocked by the Whisper weights row") | the register: shipping is blocked; only the Parakeet exclusion is what row 13 names | RESOLVED for shipping; the local run is OPEN under Q42 (§12) |
| A3 | §1 row 13 (line 78): Silero "release-tag LICENSE is still unread" | register `:59` (row 13 CLEAR, LICENSE read at tag v6.0 on 2026-12-07, MIT); `docs/research/2026-12-pv1-benchmark-gate-plan.md`:198 marks the older text STALE-LABEL | the register: tag v6.0 is read | RESOLVED for v6.0; OPEN for the PyPI 6.3 build tag (PV1-Q11, O-5) |
| A4 | §6 Microphone row (line 525): state "OPEN (placement)" and, in the same cell, "placement now DECIDED, A" | r59:43 item 6 (cited in the same cell); `docs/research/2026-12-v2-a1-microphone-threat-entry.md`:80 | DECIDED (placement A) | RESOLVED (dated note in the cell) |
| A5 | `docs/research/2026-12-v2-owner-decisions-index.md`:519 (R66-03): register row 2 is UNKNOWN; `docs/research/2026-12-pv1-benchmark-gate-plan.md`:43: "RESOLVED-CONFLICT"; `docs/research/2026-12-v2-owner-paste-pack.md`:217, :219: UNKNOWN | `docs/research/2026-12-v2-licence-register.md:48`: CONFLICT (since commit cb1f8e42; fyq1065 correction at paste pack :219) | CONFLICT: "RESOLVED" is wrong (the conflict is open), and "UNKNOWN" is out of date | RESOLVED on the fact; the status word in the PV-1 gate plan and the index is still to correct (owner index, not this plan) |
| A6 | `docs/research/2026-12-v2-a0a-results.md`:15-17 and :61-63: faster-whisper and whisper.cpp "adapter stub" | results :72 (fyq1052 correction) and `tools/v2_research/a0a_bench.py` (faster_whisper and whisper_cpp real; only sherpa_onnx a stub) | the code and the correction | RESOLVED |
| A7 | `docs/research/2026-12-v2-a1-readiness.md`:53 and :138: sherpa_onnx stub at `a0a_bench.py:125-126` | `tools/v2_research/a0a_bench.py:224-225` (sherpa_onnx adapter), :285 (stream stub) | the code; the readiness line refs are stale | RESOLVED (readiness refs to fix in that note, not here) |
| A8 | `docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md`:98, `docs/research/2026-12-pv21-wake-word-design-note.md`:42, `docs/research/2026-12-pv1-benchmark-gate-plan.md`:50: Silero is a CONFLICT (MIT against CC BY-NC 4.0) | register `:59`: CLEAR, MIT, tag v6.0 | the register; the three notes carry STALE-LABEL corrections | RESOLVED |
| A9 | §5 PV-3 row (line 486): "answered: O4 to O7 r59:55" | `docs/research/2026-12-pv3-message-modality-design-note.md`:164 (was :158): O4 partly answered (name only), the pair question open | the note: pair open | OPEN (pair stt_model with stt_version, Q for owner) |
| A10 | §5 PV-2 row (line 485) and the microphone entry: which document holds the entry (threat model Boundary 9, `docs/research/2026-12-v2-a1-microphone-threat-entry.md` section 1) | `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md`:8: "CONFLICT B", paste into ADR-0051 §3 (fyq1072 N4) | neither: the owner decides (Q46). The readiness note (`docs/research/2026-12-v2-a1-readiness.md`:44, O-7) has no O-row for Q46 | OPEN (Q46) |
| A11 | `docs/research/2026-12-v2-a1-readiness.md`:27 and :95 (E11) and the plan §6 row: the microphone entry is OPEN-WORK / unwritten | `docs/research/2026-12-v2-a1-microphone-adr0051-paste.md` (a paste candidate, not pasted) | not a contradiction of facts: the entry is drafted, not in any ADR or the threat model | OPEN (the paste itself) |

Not settled by any note today: PV-14 Q1 to Q7 (the owner rulings), the Parakeet conflict (PAR-1), and the Whisper weights shipping ruling (LIC-PS-Q13).

## 12. Decisions still waiting for the user

| ID | Needed by | V1-facing? |
|---|---|---|
| XR-7 modality timing | before A1 (or now, if V1). Updated 2026-12-08 (fyq1248): answered (b) with V2-A1, per `owner-answers-r59.md:43` item 7 (see `:77`). | only if (a) |
| XR-2 browser boundary | the browser capability ADR, before A4 | no |
| XR-6 desktop capability | the desktop capability ADR, before A5 | no |
| XR-9 telemetry gate | before the first component adoption. Updated 2026-12-08 (fyq1248): answered, uniform gate (a), per `owner-answers-r59.md:43` item 5 (see `:83`). | no |
| XR-4 speech placement | before A1, after A0a. Updated 2026-12-08 (fyq1248): answered, placement A and no raw-audio retention, per `owner-answers-r59.md:43` item 6 (see `:485`). | no |
| XR-8 interruption scope | before A2, after A0b. Updated 2026-12-08 (fyq1248): answered, playback stop only (Q-A2-8), per `owner-answers-r59.md:60` (see `:80`). | no |
| XR-3 skills trust | before V1.x-O5 | no |
| XR-5 summaries | only if P21 measures truncation | no |
| ADR-0037 approval itself | before P22 | yes (pre-existing; unchanged by this pass) |
| ADR-0021, one harness observed by the owner | before the PV-19 and PV-22 observed runs in P20 | yes (blocks the P20 observed-run evidence) |
| 2026-12-07 (fyq1110): Q42, Whisper weights read for the local A0a run only (register row 2 CONFLICT; O-2 install approval too) | before the first A0a run | no |
| 2026-12-07 (fyq1110): Whisper weights shipping ruling (LIC-PS-Q13; register row 2 CONFLICT) | before any shipping use of faster-whisper or whisper.cpp | no |
| 2026-12-07 (fyq1110): Q46, placement of the microphone threat entry (threat model Boundary 9 or ADR-0051 §3) | before the entry is pasted, and before A1 | no |
| 2026-12-07 (fyq1110): Q-A1-9, onnxruntime version for the STT sidecar (1.23.2 has a cp310 wheel; 1.30 and later need Python >=3.11) | before A1 | no |
| 2026-12-07 (fyq1110): XR-9 and PV-14 Q1 to Q7 (elevated capture, DNS counting, raw capture location) | before any telemetry capture run | no |

Dated additions (2026-12-07, fyq1110) are not a decision; the owner decides each one above.

### 12b. V1 seams that gate V2 phases (three rows restored)

Restored 2026-12-08 (fyq1212, owner answer Q78; the third row added by fyq1216) from `77c84b83` section 13, which is gone at this base. Only the three rows the owner-decisions index cites are restored, word for word: the `Task` base revision row (was `:764`, index C6), the `Task` claim and lease row (was `:765`, index S15) and the `verify_command` / `review_gate` row (was `:766`, index C7 and S16). None is answered here; C6, S15 and S16 stay open. The `:766` row is the review-gate row, not the one the index quotes for S16; no version of this file has that wording. The other section 13 rows are not restored here.

Row 1 below (base revision) is corrected (corrected 2026-12-10, Codex design-v2-r64 #2): the base is a frozen, digested `Task` contract field, not an issued field outside `_FROZEN`. That contradicted P8 §5 (immutability, D12) and the PV-28 task-fields note §4; the planner's base was also silently dropped by `work.py:179`.

| seam | V1 file:line | gated V2 phase | decision/work needed | source note | owner decision needed |
|---|---|---|---|---|---|
| `Task` has no base revision | `archeus/core/domain/entities.py:1102-1186` (was :1102-1149 at a2dd9970) (was `:891-938` at ec218cb5) (`Task`; no base field, so `work.py:49` and `work.py:179` drop a planner-supplied base); `Execution.seed_revision`; `dispatch_task` in `archeus/core/application/work.py` | PV-28 (V1.x part), PV-24 | Add `Task.base_revision` (commit id, planner-supplied in the plan spec, never invented by Core) to `Task._FROZEN` with the dispatch contract (P8 §5 D12) and to the plan digest filter (PV-28 note §4). `dispatch_task` refuses a base that is not an ancestor of the mission head (PV-28 note §3) before `seed_revision` is written | `2026-12-pv28-mission-cards-design-note.md` (§3, §5.1, §8.1) | yes (Q4: silent move or always refuse) |
| `Task` has no claim and no lease | `archeus/core/domain/entities.py:1102-1186` (was :1102-1149 at a2dd9970) (was `:891-938` at ec218cb5) (no `claimed_by`, `claimed_at` or lease field) | PV-24 (V2 external lane) | Add `claimed_by`, `claimed_at` and a lease, written only by the writer thread, with the claim in the same transaction as the state change | `2026-12-pv28-mission-cards-design-note.md` (§6.2, §10) | yes (Q8: lease length) |
| `Task` has no `verify_command` or `review_gate` | `archeus/core/domain/entities.py:1102-1186` (was :1102-1149 at a2dd9970) (was `:891-938` at ec218cb5) | PV-28 (V1.x part) | Add the two fields with defaults (`None`, `none`) and a migration test that old plans keep their digest | `2026-12-pv28-mission-cards-design-note.md` (§3, §8.1) | yes (Q5: free text or allowlist; Q6: gate values) |
| `Execution` hand-back is free text; no fixed report reaches verification | `archeus/core/application/executions.py` (`record_end`, `summary=''`); `archeus/core/verification/worker.py` (`_run_and_record`, where the claim check goes); `archeus/core/verification/reviewer.py:103-107` (summary quoted as `CLAIM by the agent`); `archeus/node/local.py` (`git_numstat`, the diff facts a claim is checked against) | PV-25 (V1.x) | Add one optional `report` object on `record_end` with fixed fields only: `commands` (command and exit code), `diff_stat` (path, added, deleted; at most 50 shown), `diff_stat_count`, `diff_stat_digest`, and `summary` as CLAIM text that no verdict reads; no agent verdict field. In `_run_and_record`, after the change check and the commands, compare the claim with `git_numstat` on the full stat and with the checks Core ran. A mismatch drops the claim and adds a failed `report:` check naming the fields. A missing report adds no check; a malformed one is refused with an error detail. Tests per note §8 | `2026-12-pv25-reports-as-data-design-note.md` (§3b to §3e, §6, §8; DRAFT) | PV25-N1 (reword the acceptance cell), PV25-N2 (review findings out of the lesson pass until PV-26 is built; the exclusion itself is built since fyq1686), PV25-N3 (mission-level diff check, owned by PV26-Q8); R66-1 (confined route must run the claim check too, Codex r66, owner to decide). PV25-Q1 to Q6 accepted (`owner-answers-r59.md:63`) |
| No rubric file; the review verdict is taken from the model and checked only by the one `reviewer.check` rule; no mission-level diff check | `archeus/core/application/verification.py` (`record_review`, verdict from the model); `archeus/core/verification/reviewer.py` (`check`, the only Core rule); `archeus/core/domain/guards.py` (`accepted`, latest review state only); `archeus/core/verification/worker.py` (`_verify_mission`, no changes check); `archeus/core/verification/worker.py` (`git_file` reads `REVIEW.md` at the base commit; a rubric file would be read the same way) | PV-26 (V1.x; needs PV-25) | Add `REVIEW_RUBRIC.json` at the repository root, read at the mission base commit with `git_file` under the existing `review_rules` opt-in, beside `REVIEW.md`. Closed `core` list (`criteria_passed`, `changes_present`, `no_failed_check`, `tree_clean`); `model` items, at most 20, answered inside the one existing review call. Add `changes_present` as a mission-level Core rule reusing the numstat rule of `changes_check` (`archeus/core/verification/evidence.py:183`). A malformed file means no rubric, with a review note saying it was refused. Tests per note §8. Recommended, not decided: a failing rubric gives `changes_requested` (REPLANNING, bounded by `max_replans` in `archeus/core/domain/entities.py`), never `reject`; the user review is unchanged. Accepted rule (PV26-Q7, `owner-answers-r59.md:66`), built: review findings are not lesson input, and lessons already sourced `review` reach neither a later review prompt nor a worker's context. | `2026-12-pv26-evaluator-rubric-design-note.md` (§3b, §3c, §6, §8; DRAFT) | R63-05 (an unmet model item: invalid answer or `changes_requested`; PV26-Q3 and PV26-Q9 conflict, not DECIDED); R66-2 (tree cleanliness not observed for guarded missions); R66-3 (gating of `changes_present` for human-only missions); R66-4 (answer completeness rule); PV26-Q8 open; PV26-N1 (state that `independent` gates nothing), PV26-N2, PV26-N3 (quote mission diff paths), PV26-N4 (keep `REVIEW.md`). PV26-Q1, Q2 and Q4 to Q7 accepted (`owner-answers-r59.md:66`; the "cap 40" wording is not applied, see the index PV26-Q1) |
| No pre-execution resource gate and no host CPU or RAM reader (`claude_sessions/proc.py` has only the `WINDOWS` flag and `/proc` process reads) | `archeus/core/execution/manager.py` (`_spawn`, the start path; the gate goes before `_workspace`); `archeus/core/engine.py` (`_admit`, skips a task while a wait runs); `archeus/core/application/executions.py` (`spawn_wait`; must skip new `resource` rows); `archeus/core/domain/entities.py` (`STOP_REASONS`); `archeus/core/application/executions.py` (`UNCHARGED`); `archeus/node/local.py` (`disarmed`, the node-owned host fact the gate re-reads); `claude_sessions/proc.py` (`WINDOWS`, the flag a node reader would use) | PV-27 (V1.x; section 5 prerequisite PV-10) | Core start gate in `_spawn`, before the workspace, `prepare_process` and `record_process`: refuses with the numbers as new stop reason `resource` (in `STOP_REASONS` and `UNCHARGED`); a resume is held, not refused. Verification checks use the same gate (PV27-Q1 scope, accepted): `archeus/core/verification/worker.py` (`run_confined_check`, a direct node call that never reaches `_spawn`) and `archeus/core/verification/worker.py` (`evidence.run_commands`, `archeus/core/verification/evidence.py:133`); a held check is uncharged, its held state not built (R65-2). User-requested starts are not refused: numbers recorded and shown (PV27-Q4, accepted); stop, estop, pause, cancel and handoff are never gated. Node sampler thread, stdlib only, no new dependency: Windows `GetSystemTimes` and `GlobalMemoryStatusEx` via ctypes, Linux `/proc/stat` and `MemAvailable`; Core reads only the cached sample and its time. Thresholds as a host-scope versioned record, revision 1 at 60 % CPU and 4096 MB free RAM. Wait 30 s doubling to 5 min, derived from rows; after 30 min the mission goes BLOCKED. Tests per the ADR draft | `2026-12-pv27-resource-gate-adr-draft.md` (Decisions 1 to 6, open questions 1 to 10; PROPOSED) and `2026-12-pv27-host-load-reader-note.md` (§1 to §3) | PV27-Q9 (platforms) and PV27-Q10 (backlog placement of the builder gate) open; R63-01, R63-02, R63-08, R63-09; R65-1 (cap does not reset on unblock), R65-2 (proposed: a held state for verification), R65-3 (proposed: one gate before both run paths, confined included); reader note: cold-start rule, failure policy per signal, GPU in or out, sampling interval, "no new runtime dependency" rule; ADR number (R63-06). PV27-Q1 to Q7 accepted (`owner-answers-r59.md:66`; the verification scope of Q1 and the user-start exemption of Q4 apply as the Work cell says; the held state for checks (R65-2) and confined-path placement (R65-3) are not accepted and stay open) (fixed 2026-12-11, fyq1454, Codex r86) |

Added 2026-12-11 (fyq1449) per owner answer r59:66: the PV-25, PV-26 and PV-27 rows above (doc only). The answer's "section 13" is this table, now 12b; the doc has no section 13 at 558a5e8c.
