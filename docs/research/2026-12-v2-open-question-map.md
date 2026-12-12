# V2 and V1.x design notes: open question map (card v2qmap12)

Date: 2026-12-12. Staging worktree read: `docs/research/` (notes `2026-12-pv*-*.md` and `2026-12-v1x-card-index.md`). Owner files read: `.collab/runs/owner-questions-r55.md`, `.collab/runs/owner-answers-r59.md`, `.collab/runs/owner-answers-r60.md`. No note or owner file was edited.

## Scope and method

- Scope: the question lists and open-question sections of the V2 and V1.x design notes named above. Other `docs/research` notes (for example the `v2-a0*` survey and register files) are out of scope.
- Each row is one question id as the note writes it. Where a note lists several questions with one owner entry, the row groups them (the id column says which).
- Owner carrier: the owner question number or entry that carries the question. Carrier names `Q<n>`, `Q-R60-*`, `Q-FYQ*`, `Q-MXC-1` are entries in `.collab/runs/owner-questions-r55.md`. `r59 '<section>'` is a section of `.collab/runs/owner-answers-r59.md`. `r60 Q<n>` is an answer in `.collab/runs/owner-answers-r60.md`. `r55 '<section>'` is a section heading of `.collab/runs/owner-questions-r55.md`.
- Status: `open`, `answered ...` (with the date and source), or `STALE-OPEN` (owner answer exists, but the note still presents the question as open). Flags: `NONE` (no owner carrier), `CONFLICT` (owner answer or entry disagrees with the note or with another owner entry), `CLASH` (numbering or label differs between note, index and owner file, so the match is uncertain), `CONFIRM` (answer found only as a suggestion or by a reading that needs the owner to confirm), `VERIFY-NOTE` (owner answer found; the note text was not read to see whether it records it).
- Superseded: owner question Q211 is marked SUPERSEDED by Q239 in `.collab/runs/owner-questions-r55.md`. It is not a design-note question, so it is not in the table.

## Counts

- Question rows in the table: 349 (grouped rows count once; the groups are listed in the table id column).
- Rows with an owner carrier: 348. Rows with NONE: 1 (pv45 Q-A4, note only). Changed in v2map14: the 18 other NONE rows now name their carrier or parked Q number, and the PV-27 rows follow the ADR draft numbering (was 330 and 19).
- Stale-open (note says open, owner answered): 40 rows.
- Conflicts: 4. Label or numbering clashes: 14. Answers to confirm or to verify in the note: 22.
- Notes covered: 56.

## Table

| note file | question id | question (one line) | owner carrier | status | flag |
|---|---|---|---|---|---|
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q1 | p95 latency target (1.0 s?) | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q5 | partial hardware matrix counts as pass? | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q7 | which machines are the test machines | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q10 | may an internal Parakeet result count toward a gate | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q11 | which Silero licence statement counts | Q-R60-PV1; Q-R60-LICREG | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q12 | Whisper weights file: which model cards | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q14 | who rules on licences | Q-R60-LICREG | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q15 | who records audio and where it is kept | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv1-benchmark-gate-plan.md | PV1-Q16 | thread cap; one uncapped latency check allowed? | Q-R60-PV1 | open |  |
| docs/research/2026-12-pv12-own-call-retry-design-note.md | sec 9 Q1-Q7 | retry, timeouts, streaming, prompt text, doc row (all seven) | r59 'V2 PV-4, PV-12, PV-13, PV-25' | answered r59 (2026-12-02); note says DECIDED |  |
| docs/research/2026-12-pv12-own-call-retry-evidence-note.md | row 1 | retry a request whose header timeout may already have billed | Q65 | open |  |
| docs/research/2026-12-pv12-own-call-retry-evidence-note.md | row 2 | failover stream that dies mid-reply closes with no error | Q64 | open |  |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q1 | authorise the minimal confinement proof now | Q-R60-PV13 | open |  |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q2 | MXC (ADR-0053) or native AppContainer as backend | Q-R60-PV13; Q-MXC-1 | open (contested: note reads 2026-12-02 ruling as the answer; index keeps ADR-0053); doc fixed (v2docfix17) | CONFLICT |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q3 | keep Windows Sandbox as optional tier | Q-R60-PV13 | open |  |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q4 | where the B2 trigger is defined | Q-R60-PV13; Q-MXC-1 | open |  |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q5 | disposition of post-scan hardlink residual | Q-R60-PV13 | open |  |
| docs/research/2026-12-pv13-confinement-status-note.md | PV13-Q6 | network egress in P23 with internetClient overlap | Q-R60-PV13 | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q1 | r64 verdict to BLOCKED-DECISION | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q2 | host on which the proof may run | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q3 | pins for the MXC path (conditional) | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q4 | go/no-go set for the proof | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q5 | attempts per card | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-readiness-checklist-note.md | PV13R-Q6 | location of the synthetic sentinel | Q-R60-PV13R | open |  |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 1 | WSL2 vs native AppContainer | r55 'V2 / PV-13' item 1 | answered in note (2026-12-02) (owner ruling) |  |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 2 | admin step / loopback exemption | r55 'V2 / PV-13' item 2 | answered in note (2026-12-02) (owner ruling) |  |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 3 | broker transport (named pipe) | r55 'V2 / PV-13' item 3 | answered in note (2026-12-02) (owner ruling) |  |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 4 | is MXC a real option (Q-MXC-1) | Q-MXC-1 | open |  |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 5 | accept Claude Code built-in file tools outside sandbox | r55 'V2 / PV-13' item 4; r59 'V2 PV-4, PV-12, PV-13, PV-25' | ANSWERED (owner Q295, 2026-12-12); r59 (2026-12-02) as suggestion | CONFIRM |
| docs/research/2026-12-pv13-windows-sandbox-study.md | sec 6 item 6 | PV-20 target edition: Home only? | r55 'V2 / PV-13' item 5; r59 'V2 first ten'/second ten (ADR 2.7 Q6) | ANSWERED (owner Q295, 2026-12-12): Home only | CONFIRM |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q1 | elevated capture required for a pass | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q2 | any non-loopback DNS counts | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q3 | Windows online speech on for TTS | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q4 | one-time offline run required | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q5 | idle window for an always-on component | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q6 | Porcupine AccessKey call allowed | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 Q7 | raw capture location | Q-FYQ749 | open (r59 does not answer; see Q26 addendum) |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 XR-9 option (a) or (b) | XR-9 gate form | r59 'V2 first ten' item 5 | answered r59 (2026-12-02) (uniform gate (a)); doc fixed (v2docfix17) | CONFIRM |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 XR-9 sec 4 open point | bench install counts as adoption | Q-FYQ749 (note-level) | open |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 PV2R-Q2 link | XR-9 gate for every voice engine | r59 'V2 first ten' item 5 | answered r59 (2026-12-02) (Q142: to confirm) | CONFIRM |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 PV7-Q10 link | telemetry rows for exact browser version | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 C10 link | A2 acceptance has no telemetry line (owner index C10) | Q291 | open, parked as Q291 |  |
| docs/research/2026-12-pv14-telemetry-verification-design-note.md | sec 9 Q1-Q7 | launch counts as component; interactive launch; OTLP off; capture tool; gate form; re-verify; report location | r59 'V2 PV-14, PV-16, PV-3, PV-28' | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q1 | where the spoken-Attention opt-in is stored | Q-FYQ701 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q2 | which text may be spoken (reason, titles) | Q-FYQ701 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q3 | is the opt-in word right (V2:195 vs V2:197) | Q-FYQ701; r55 'V2 PV-5/PV-15' Q8 (partial) | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q4 | is XR-9 a gate for A3b | Q-FYQ701; r59 second ten item 1 (A3a only) | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q5 | which items speak, and when | Q-FYQ701 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | sec 6 Q6 | is A2 a formal prerequisite of PV-15 | Q-FYQ701 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | R65F-01 | is spoken Attention opt-in, default off | Q-R60-R65 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | R65F-04 | which process speaks Attention items | Q-R60-R65 | open |  |
| docs/research/2026-12-pv15-spoken-attention-design-note.md | R65F-06 | is a cut-off item counted as announced; does Attention wait | Q-R60-R65 | open |  |
| docs/research/2026-12-pv16-desktop-shell-probe-design-note.md | sec 10 Q1-Q9 | vehicle, machine, licence, hotkey, thresholds, origin, Silero, telemetry, target server | r59 'V2 first ten' and 'V2 PV-14, PV-16...' | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv16-desktop-shell-probe-note.md | PV16R-Q1 | does P26 bind the A0c probe | Q-R60-PV16R | open |  |
| docs/research/2026-12-pv16-desktop-shell-probe-note.md | PV16R-Q2 | does the licence gate block the probe | Q-R60-PV16R | open |  |
| docs/research/2026-12-pv16-desktop-shell-probe-note.md | PV16R-Q3 | pass line for tray idle test | Q-R60-PV16R | open |  |
| docs/research/2026-12-pv16-desktop-shell-probe-note.md | PV16R-Q4 | scratch CSP change for Q2 | Q-R60-PV16R | open |  |
| docs/research/2026-12-pv16-desktop-shell-probe-note.md | PV16R-Q5 | does the A0c survey count as dated report | Q-R60-PV16R | open |  |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q1 | read only in first slice | Q-FYQ757; Q249 (partial) | open |  |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q2 | grant kind and scopes; expiry (note: under 180 days; Q-FYQ757: 30 days) | Q-FYQ757 | ANSWERED (owner Q295, 2026-12-12) | CONFLICT |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q3 | self-approval guard in decide | Q-FYQ757 | open |  |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q4 | step-up never satisfied by MCP | Q-FYQ757 | open |  |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q5 | origin enforcement before any MCP server | Q-FYQ757 | open |  |
| docs/research/2026-12-pv17-mcp-server-tool-design-note.md | sec 7 PV17-Q6 | outbound MCP server is not an opt-in | Q-FYQ757 | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q1 | is the A0b survey the dated report | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q2 | may Windows built-in voices be measured | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q3 | may third-party voices be downloaded before LIC-G1 | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q4 | may XTTS-v2 weights be downloaded | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q5 | split PV-18 into two rows | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q6 | does XR-8 wait for cancel measurement | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv18-windows-tts-survey-note.md | sec 5 PV18R-Q7 | Python version for TTS venv | Q-R60-PV18R | open |  |
| docs/research/2026-12-pv19-adr0049-observed-run-design-note.md | sec 6 PV19R-Q1 | does V2-ADR21 cover one Core run per source rule | Q-R60-PV19R | open |  |
| docs/research/2026-12-pv19-adr0049-observed-run-design-note.md | sec 6 PV19R-Q2 | which accounts must show login survives | Q-R60-PV19R | open |  |
| docs/research/2026-12-pv19-adr0049-observed-run-design-note.md | sec 6 PV19R-Q3 | V3g / V5g accepted as NOT RUN | Q-R60-PV19R | open |  |
| docs/research/2026-12-pv19-adr0049-observed-run-design-note.md | sec 6 PV19R-Q4 | repeat V5c-V5e through Core | Q-R60-PV19R | open |  |
| docs/research/2026-12-pv19-adr0049-observed-run-design-note.md | sec 6 PV19R-Q5 | one run per source rule enough | Q-R60-PV19R | open |  |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-1 | activation source and key (key-state probe) | r59 'V2 second ten' item 5 | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-2 | review required before send | r59 'V2 cheap voice' | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-3 | act cap 30 s | r59 'V2 cheap voice' | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-4 | minimal indicator window in A1 | r59 'V2 cheap voice' | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-5 | latency/accuracy thresholds (from A0a) | r55 'V2 PV-2'; r59 (stays open) | open |  |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-6 | idle thresholds and keep-warm (from A0a) | r55 'V2 PV-2'; r59 (stays open) | open |  |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-7 | local owner action on the machine | r59 'V2 second ten' item 3 | ANSWERED (owner Q295, 2026-12-12); r59 (2026-12-02) (suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-8 | OS-protected store for the sidecar token | r59 'V2 second ten' item 4 | ANSWERED (owner Q295, 2026-12-12); r59 (2026-12-02) (suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-9 | sidecar own Python environment | r59 'V2 cheap voice' | ANSWERED (owner Q295, 2026-12-12); r59 (2026-12-02) (suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-10 | transcript retention as typed text | r59 'V2 cheap voice' | answered r59 (2026-12-02); doc fixed (v2docfix17) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-11 | sidecar log content | r59 'V2 cheap voice' | answered r59 (2026-12-02); doc fixed (v2docfix17) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-12 | Italian required | r59 'V2 cheap voice' | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-13 | Windows built-in STT as baseline | r59 'V2 cheap voice' | ANSWERED (owner Q295, 2026-12-12); r59 (2026-12-02) (suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-design-note.md | Q-A1-14 | no VAD in A1 | r59 'V2 cheap voice' | answered r59 (2026-12-02) | VERIFY-NOTE |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | PV2R-Q1 | option A (sidecar capture and STT) as working option | r59 'V2 first ten' item 6 (XR-4 placement A) | answered r59; note sec 10 does not list it as open |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | PV2R-Q2 | XR-9 uniform gate for every voice engine | r59 'V2 first ten' item 5 | answered r59 (2026-12-02) (Q142: to confirm) | CONFIRM |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | PV2R-Q3 | Parakeet excluded from shipping until PAR-1 | Q-R60-PV2R; Q-R60-PARAKEET | open |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | PV2R-Q4 | keep raw audio after transcription | r59 'V2 first ten' item 6 | answered in note (2026-12-02); owner: no retention |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | PV2R-Q5 | Silero licence settled before any VAD choice | Q-R60-PV2R; Q-R60-LICREG | open |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-1 (Codex gap) | no defined end of capture when client, key or indicator is lost | Q131(a) | open (Codex gap), carried |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-2 (Codex gap) | late or truncated transcript lands in next turn | Q131(b) | open (Codex gap), carried |  |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-3 (Codex gap) | false wake accept stores background speech | Q131(c) | open (Codex gap), carried |  |
| docs/research/2026-12-pv20-probe-p6-plan.md | sec 1 (P6) | does the Claude CLI reach a broker over a pipe (gates ADR 2.7) | r55 'V2 ADR amendment proposals' | open |  |
| docs/research/2026-12-pv21-wake-word-design-note.md | PV21R-Q1 | amend ADR-0050 s2 now or only with a detector | Q-R60-PV21R | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv21-wake-word-design-note.md | PV21R-Q2 | who records detector candidates and licences | Q-R60-PV21R | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv21-wake-word-design-note.md | PV21R-Q3 | meaning of licence-clean for a detector | Q-R60-PV21R; r59 'PV-21 Q5 stays open' | open |  |
| docs/research/2026-12-pv21-wake-word-design-note.md | PV21R-Q4 | rolling buffer location and lifetime | Q-R60-PV21R | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv21-wake-word-design-note.md | PV21R-Q5 | on-device, weights bundled, no run-time download | Q-R60-PV21R | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q1 | display/API only or stored state | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q2 | AUTH_REQUIRED in task vocabulary | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q3 | Mission BLOCKED input-required or working | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q4 | Mission FAILED shown as | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q5 | paused/lost/skipped/handed_off labels | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q6 | reject ends CANCELLED: canceled or rejected | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q7 | ENDED_KILLED stop-reason table | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q8 | writer refuses edits to terminal rows | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q9 | display value location | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | open Q10 | external A2A endpoint | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N1 | pending Approval makes BLOCKED input-required? | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N2 | BLOCKED after path_too_long | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N3 | Q3 omits ERROR verification | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N4 | Task BLOCKED reads mission-level attention | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N5 | key display on end state before stop reason | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-adr-draft.md | PV23-N6 | ADR number assignment | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv23-state-vocabulary-design-note.md | sec 10 items 1-10 | same ten questions as the ADR draft | Q-R60-PV23DRAFT | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q1 | persist a claim record in Core for V2 | Q-R60-PV24NOTE; Q141 (claim fields on Task, 2026-12-11) | answered (Q141, accepted by Q152, 2026-12-11; the build is V2-only, lease details open); doc fixed (v2docfix17) | ANSWERED |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q2 | FAILED dependency: skip dependents or leave PENDING | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q3 | claim Attention items | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q4 | lease length and heartbeat | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q5 | cross-mission dependencies | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q6 | auto-unblock: engine poll or consumer | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q7 | placement (coordinator file board) | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q8 | FAILED task with non-retryable class leaves mission EXECUTING | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | sec 6 PV24-Q9 | V2 external lane in scope | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | PV24-N1..N3 | V2 row ADR-first; claim wording; create-exclusive file locks | Q-R60-PV24NOTE | open |  |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r67-2 (gap) | claimed READY task has no dispatch ownership check | Q128; Q152 (2026-12-11: claim consumed into execution) | answered by owner 2026-12-11 (Q152); copied into the note (v2stale13) | ANSWERED |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r79-1 (gap) | dispatch ignores live claim; no generation fence | Q141 (2026-12-11) | answered by owner 2026-12-11 (Q141); copied into the note (v2stale13) | ANSWERED |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r79-2 (gap) | no claim disposition when holder execution is LOST | Q141 (2026-12-11) | answered by owner 2026-12-11 (Q141); copied into the note (v2stale13) | ANSWERED |
| docs/research/2026-12-pv24-pv26-placement-note.md | placement decision (Option 2) | where PV-24/25/26 coordinator checks sit | Q-R60-PV24NOTE (PV24-Q7) | open |  |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q1 | claim check in Core at verification time | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q2 | mismatch fails the verification | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q3 | which report fields exist in V1.x | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q4 | report channel: record_end object | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q5 | missing or malformed report meaning | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q6 | test-output comparison depth | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | answered r59 (2026-12-02); note still says not accepted | STALE-OPEN |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | PV25-N1 | review prose into lessons | Q-R60-PV25NOTE | open |  |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | PV25-N2 | mission-level path has no diff check | Q-R60-PV25NOTE | open |  |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | PV25-N3 | row acceptance wording | Q-R60-PV25NOTE | open |  |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | Codex r66-1 (gap) | report check on confined route | Q127 | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q1 | rubric file format and location | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q2 | which items block | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q3 | verdict for failing rubric | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q4 | separate evaluator call | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q5 | loop bound | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q6 | user override | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q7 | review findings in lesson pass | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q8 | mission-level diff check (changes_present rule) | Q233; r59 'PV-25 Q7 and PV-26 Q8' (doc rows only) | open (r59 answered only the doc rows) |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q9 | recovery after retries exhausted | Q-FYQ692; r59 'V2 PV-25 Q7, PV-26...' (accepted) | answered r59 (2026-12-02); note still says open | STALE-OPEN |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | PV26-N1 | independent gates nothing | Q-R60-PV26NOTE | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | PV26-N2 | verdict vs checks order is a gate | Q-R60-PV26NOTE | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | PV26-N3 | mission diff paths unquoted in prompt | Q-R60-PV26NOTE | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | PV26-N4 | REVIEW.md already a rubric-like file | Q-R60-PV26NOTE | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | Codex r66-2 (gap) | tree cleanliness not observed for guarded missions | Q127 | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | Codex r66-3 (gap) | no gating slot for changes_present in human-only missions | Q127 | open |  |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | Codex r66-4 (gap) | checklist answers have no completeness rule | Q127 | open |  |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-a | model items gate completion or only accept | Q232; r59 PV26-Q2 accepted (r59:66) | open; r59 answered option 1 | STALE-OPEN |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-b | changes_present for human-only code mission | Q233 | open |  |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-c | PV26-Q3/Q9 conflict (index R63-05) still open | Q234; r59 PV26-Q9 accepted | open; r59 answered Q9 | STALE-OPEN |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-d | how a rubric names a command | Q235 | open |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q1 | scope: agent starts only or verification too | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q2 | gate point (A start gate) | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q3 | stop reason name | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q4 | user-requested starts not refused | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q5 | thresholds 60% CPU and 4096 MB | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q6 | unreadable signal: fail closed on Windows, fail open elsewhere | r59 line 66 (PV-27 Q1-Q7); rationale wording is Q58 (open) | answered r59 (2026-12-02); Q58 still open on the rationale, decision stands |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q7 | retry cap (changed): 30 s doubling to 5 min, 30 min cap | r59 line 66 (PV-27 Q1-Q7) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q8 | attention and D-11 (changed): move resource-blocked item out of P21 | Q288 | open, parked as Q288 |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q9 | platforms | Q289 | open, parked as Q289 |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q10 | backlog placement | Q290 | open, parked as Q290 |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | Codex r65-1 (gap) | resource-wait generation on unblock | Q126 | open |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | Codex r65-2 (gap) | verification held state, uncharged | Q126 | open |  |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | Codex r65-3 (gap) | one Core gate before both run_commands routes | Q126 | open |  |
| docs/research/2026-12-pv27-resource-gate-design-note.md | sec 9 Q1-Q8 | decision location; ceiling; readings; heavy classes; failed reading; cache; gate order; doc rows | r59 'V2 PV-25 Q7, PV-26, PV-27' | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv27-host-load-reader-note.md | sec 3 cold start | treat no-CPU-sample as unmeasured | Q126 addendum | open |  |
| docs/research/2026-12-pv27-host-load-reader-note.md | sec 3 GPU | GPU in first version? | Q126 addendum | open |  |
| docs/research/2026-12-pv27-host-load-reader-note.md | sec 3 interval | sampling interval | Q126 addendum | open |  |
| docs/research/2026-12-pv27-host-load-reader-note.md | sec 3 dependency | confirm no new runtime dependency | Q126 addendum | open |  |
| docs/research/2026-12-pv28-code-evidence-addendum.md | sec 9 PV28-Q9 | refuse plan naming new fields before they exist | Q-R60-PV28ADD | open |  |
| docs/research/2026-12-pv28-code-evidence-addendum.md | sec 9 PV28-Q10 | stale-base check: dispatch-time and spawn-side | Q-R60-PV28ADD; Q-FYQ693 | open |  |
| docs/research/2026-12-pv28-code-evidence-addendum.md | sec 9 PV28-Q11 | which inspection the pin compares with | Q-R60-PV28ADD | open |  |
| docs/research/2026-12-pv28-code-evidence-addendum.md | sec 9 PV28-Q12 | tolerant reader drops new names | Q-R60-PV28ADD | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q1 | plan tab view or new chat card type | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q2 | name: mission card or task card | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q3 | which fields show now | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q4 | read only or editable on card | Q-FYQ742; r59 'Q4 always STALE' (r55 numbering) | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q5 | which plan the card shows | Q-FYQ742; r59 'Q5 acceptance checks only' (r55 numbering) | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q6 | raw or display state on card (waits PV-23) | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q7 | where the card appears | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q8 | stale-base line on the card now | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | sec 4 Q9 | confirm V2 for client view | Q-FYQ742 | open |  |
| docs/research/2026-12-pv28-mission-cards-design-note.md | r55 sec 11 items 1-10 | BLOCKED/PAUSED split, REJECTED, SKIPPED, base moved, verify command, review gate, serialisation, Attention kind | r55 'V2 / PV-28 mission cards'; r59 'V2 PV-14, PV-16, PV-3, PV-28' | answered r59 for items 4,5,7,9; parked for 1,2,3,6,8,10 (suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item a | away_safe default | Q197 | answered by owner 2026-12-12 (Q197 away_safe default false); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item b | unattended: which actor counts | Q198 | answered by owner 2026-12-12 (Q198 unattended = automations and engine loop); note still open | STALE-OPEN |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item c | hold scope: include owner-started commands? | Q198 | answered by owner 2026-12-12 (Q198 owner-started commands always run); note still open | STALE-OPEN |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item d | planner check for a thin end-to-end slice | Q199 | answered by owner 2026-12-12 (Q199 refuse without a named path); note still open | STALE-OPEN |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q1 | who writes base_revision | r55 'V2 / PV-28' item (label clash) | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q2 | keep verify_commands as a pin | r59 parked (sugg) | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q3 | commands outside inspection in V1.x: refuse | r59 parked (sugg) | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q4 | which review_gate values in V1.x | r55 'V2 / PV-28' item 6 (label clash with r59 Q4) | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q5 | stale spawn refusal with existing binding reason | open | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q6 | rollout rule (tolerant reader first) | open | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q7 | client card view as a separate V2 card | r55 'V2 / PV-28' item 7 (label clash) | ANSWERED (owner Q295, 2026-12-12) | CLASH |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q8 | PV-23 before PV-28 field work | r59 parked (sugg) | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q9 | seed check at first spawn | r55 'V2 / PV-28' item 9 (label clash) | open (label clash) | CLASH |
| docs/research/2026-12-pv28-task-fields-design-note.md | sec 9 Q10 | ancestor base fails verification? | Q-FYQ693 | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | Codex r67-1 (gap) | verify-command pin checked after confined route | Q128 | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | Codex r67-3 (gap) | stale-base refusal stops whole tick | Q128 | open |  |
| docs/research/2026-12-pv28-task-fields-design-note.md | Codex r67-4 (gap) | rollback by dropping fields breaks plan digest | Q128 | open |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | sec 8 item 1 (O4) | stt_model + stt_version as full provenance pair | r55 'V2 PV-3 / XR-7'; r59 O4 (name only) | partly answered r59 (name only) |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | sec 8 item 2 | downgrade to a build before A1 supported? | fyq1009 'Q30' point 3 (owner-questions-r55.md:981, legacy numbering, no Q number) | open |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | sec 8 item 3 | old-row value: stored text or read-time default | fyq1009 'Q30' point 3 (owner-questions-r55.md:981, legacy numbering, no Q number) | open |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O1 | XR-7 timing: nullable field now or with A1 | r55 'V2 PV-3 / XR-7'; r59 'V2 first ten' item 7 | answered r59 (2026-12-02) (option text not visible) | VERIFY-NOTE |
| docs/research/2026-12-pv3-message-modality-design-note.md | O2 | trust anchor: Core-set Device.input plus separate voice device | r55 'V2 PV-3 / XR-7' | open |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O3 | voice mission verbs: none now or card form | r55 'V2 ADR amendment proposals' | open |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O5 | refusal reason voice_origin_refused 403 | r55 'V2 PV-3 / XR-7'; r59 'V2 PV-14, PV-16, PV-3, PV-28' | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O6 | modality in message.created payload | r55 'V2 PV-3 / XR-7'; r59 (same) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O7 | storage in body JSON, no migration | r55 'V2 PV-3 / XR-7'; r59 (same) | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | O8 | modality confirm needs a tap | r55 'V2 PV-3 / XR-7'; r59 'V2 second ten' item 2 | answered r59 (2026-12-02) |  |
| docs/research/2026-12-pv3-message-modality-design-note.md | Codex r73-1 (gap) | voice refusal trusts a client-declared field | Q136 | open (Codex gap) |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q1 | when may an MCP surface exist | Q249 | open |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q2 | may an outside MCP client write, or read only | Q250 | open |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q3 | how is an execution bound to its task for writes | Q251 | open |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q4 | which figures may the assistant say | Q252 | open |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q5 | what happens when the snapshot is stale | Q253 | open |  |
| docs/research/2026-12-pv30-pv31-roadmap-assistant-design-note.md | WQ-Q6 | is PV-30 a separate row from MR-13 | Q254; Q157 (partial) | open |  |
| docs/research/2026-12-pv32-pet-design-note.md | DQ-Q1 | pet art: design pass after roadmap prototype | Q260; Q160 (roadmap prototype, not pet art) | open |  |
| docs/research/2026-12-pv32-pet-design-note.md | DQ-Q2 | build order against PV-5 | Q261 | open |  |
| docs/research/2026-12-pv32-pet-design-note.md | DQ-Q3 | screen share: hide toggle only | Q262 | open |  |
| docs/research/2026-12-pv32-pet-design-note.md | DQ-Q4 | limit-near threshold | Q263 | open |  |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | sec 5 Q-BQ1 (BQ-1) | save-and-confirm timeout 60/120/300 s | Q206 | open |  |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | sec 5 Q-BQ2 (BQ-2) | what counts as saved | Q207 | open |  |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | Q-BQ6 (BQ-2a) | save window during STOPPING | Q267 | open |  |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | sec 5 Q-BQ3 | where the backup harness is named | Q208 | open (v1x index calls Q208 'BQ-6'); doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | sec 5 Q-BQ4 | when a harness counts as out | Q209 | open (v1x index calls Q209 'BQ-5'); doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv33-pv37-stop-backup-note.md | sec 5 Q-BQ5 | account on the backup harness | Q210 | open (v1x index calls Q210 'BQ-7'); doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv34-pv35-checker-gate-design-note.md | Q-CQ-a | which paths count as tests | Q228 | open |  |
| docs/research/2026-12-pv34-pv35-checker-gate-design-note.md | Q-CQ-b | where the checker's tests come from | Q229 | open |  |
| docs/research/2026-12-pv34-pv35-checker-gate-design-note.md | Q-CQ-c | in-session completion feedback | Q230 | open |  |
| docs/research/2026-12-pv34-pv35-checker-gate-design-note.md | Q-CQ-d | evaluator bound | Q231 | open |  |
| docs/research/2026-12-pv34-pv35-checker-gate-design-note.md | Q-CQ-e | refusing agent exit on completion | Q266 | open |  |
| docs/research/2026-12-pv36-peer-message-design-note.md | Q-1 | over-cap run-to-Core text | Q245 | open |  |
| docs/research/2026-12-pv36-peer-message-design-note.md | Q-2 | inbound text to a running execution: hold and expiry | Q246 | open |  |
| docs/research/2026-12-pv36-peer-message-design-note.md | Q-3 | agent-to-agent text in V2 | Q247 | open |  |
| docs/research/2026-12-pv36-peer-message-design-note.md | Q-4 | peer cap value (10 000 or about 1 M) | Q248 | open |  |
| docs/research/2026-12-pv38-fanout-design-note.md | sec 6 Q-PV38-1 | what a fan-out is | Q240 | open |  |
| docs/research/2026-12-pv38-fanout-design-note.md | sec 6 Q-PV38-2 | per-run ceiling: per mission or per execution | Q241 | open |  |
| docs/research/2026-12-pv38-fanout-design-note.md | sec 6 Q-PV38-3 | uncharged ended execution counts toward cap | Q242 | open |  |
| docs/research/2026-12-pv38-fanout-design-note.md | sec 6 Q-PV38-4 | cap numbers (warn 25, stop 100) | Q243 | open |  |
| docs/research/2026-12-pv38-fanout-design-note.md | sec 6 Q-PV38-5 | replay trigger | Q244 | open |  |
| docs/research/2026-12-pv39-mr4-side-questions-note.md | Q-A | how an owner side question reaches a running agent | Q212 | open |  |
| docs/research/2026-12-pv39-mr4-side-questions-note.md | Q-B | what an execution with an incomplete hand-back becomes | Q213; Q186 (2026-12-12) says flag, no block | open (conflict with Q186) | CONFLICT |
| docs/research/2026-12-pv39-mr4-side-questions-note.md | Q-C | where the 2000-character cap is read (parse before cut) | Q214 | open |  |
| docs/research/2026-12-pv39-mr4-side-questions-note.md | Q-D | may an agent ask the owner a side question | Q215 | open |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | sec 7 item 1 | XR-8 interruption scope | Q-FYQ699; r59 Q-A2-8 (partial) | open (partly answered) |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | sec 7 item 2 | XR-9 gate applies to A2 engine | Q-FYQ699; r59 'V2 first ten' item 5 | answered r59 (2026-12-02) (Q142: to confirm) | CONFIRM |
| docs/research/2026-12-pv4-spoken-output-design-note.md | sec 7 item 3 | half-duplex without A1 | Q-FYQ699 | open |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | sec 7 item 4 | engine chosen only after A0b shortlist | Q-FYQ699 | open |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | sec 7 item 5 | open questions from r65 audit | Q-R60-R65 | open |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | Q-A2-2,3,4,6,7,9,10,11 | Piper, Kokoro, Italian, cap, redaction, typed replies, SAPI, ADR | r55 'V2 PV-4/PV-11'; r59 'V2 PV-4, PV-12...' | answered r59 (2026-12-02) (several as suggestion) | VERIFY-NOTE |
| docs/research/2026-12-pv4-spoken-output-design-note.md | Q-A2-1 and Q-A2-8 | XR-8 playback stop only; press stops playback | r55 'V2 PV-4/PV-11'; r59 Q-A2-8 | answered r59 (2026-12-02) (partial) |  |
| docs/research/2026-12-pv4-spoken-output-design-note.md | Q-A2-5 | TTS output placement (owner-questions-r55.md:179; not XR-4, which is speech input) | Q299 | parked (v2loc18) | VERIFY-NOTE |
| docs/research/2026-12-pv4-spoken-output-design-note.md | Codex r71-2 (gap) | queued speech can say text no longer true | Q134(a) | open (Codex gap) |  |
| docs/research/2026-12-pv40-eval-set-design-note.md | Q-EQ-a | where the case file lives | Q224 | open |  |
| docs/research/2026-12-pv40-eval-set-design-note.md | Q-EQ-b | when the live tier runs | Q225 | open |  |
| docs/research/2026-12-pv40-eval-set-design-note.md | Q-EQ-c | which real failures seed the set | Q226 | open |  |
| docs/research/2026-12-pv40-eval-set-design-note.md | Q-EQ-d | does a failing case block a merge | Q227 | open |  |
| docs/research/2026-12-pv41-tool-output-design-note.md | Q-TQ-a | where the full output lives | Q221 | open |  |
| docs/research/2026-12-pv41-tool-output-design-note.md | Q-TQ-b | when to build the store (Q165 related) | Q222; Q165 (related) | open |  |
| docs/research/2026-12-pv41-tool-output-design-note.md | Q-TQ-c | how the agent searches the store | Q223 | open |  |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-a | what counts as large before a plan exists | Q184 | answered by owner 2026-12-12 (Q184); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-b | what counts as low confidence | Q184 | answered by owner 2026-12-12 (Q184); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-c | where owner tunes the two numbers | Q184 (constants tuned later) | answered by owner 2026-12-12 (Q184); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-a | where restatement is required | Q185 | answered by owner 2026-12-12 (Q185); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-b | hand-back without Goal line | Q186 | answered by owner 2026-12-12 (Q186); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-c | card objective in the brief | Q187 | answered by owner 2026-12-12 (Q187); note sec 5 still open | STALE-OPEN |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A1 | where the switch lives | Q188 | answered by owner 2026-12-12 (Q188 one Settings toggle, default off); note still open | STALE-OPEN |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A2 | model-written answers (status first) | Q189 | answered by owner 2026-12-12 (Q189); note still open | STALE-OPEN |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A3 | plan summary (untouched) | Q190 | answered by owner 2026-12-12 (Q190); note still open | STALE-OPEN |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A4 | licence wording (paraphrase, credit) | NONE (note only: pv45 note line 12, 'taken as recommended') | open | NONE |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A5 | Claude Code output style alternative | Q191 | answered by owner 2026-12-12 (Q191 Archeus only); note still open | STALE-OPEN |
| docs/research/2026-12-pv46-radius-audit.md | options A/B/C | radius rule scope (P1-P5, P7, 2 px floor) | Q192-Q196 | answered by owner 2026-12-12 (Q192-Q196); Q195 (2 px on nested buttons only) is not one of A/B/C (conflict) | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV47-a | where intake Q&A lives | Q180 | answered by owner 2026-12-12 (Q180); note sec 4 still open | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV47-b | which open questions stop a plan | Q181 | answered by owner 2026-12-12 (Q181); note sec 4 still open | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-a | write class for the gate | Q182 | answered by owner 2026-12-12 (Q182); note sec 4 still open | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-b | who judges the plan | Q174; Q183 | answered by owner 2026-12-12 (Q174, Q183); note sec 4 still open | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-c | how the plan arrives | Q183 | answered by owner 2026-12-12 (Q183); note sec 4 still open | STALE-OPEN |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PQ7a | allowlisted archeus plan submit row | Q268 | open |  |
| docs/research/2026-12-pv42-obscura-evaluation.md | open Q1 (note: Q164) | is a non-Chromium engine needed | Q167 in substance; owner Q164 is a different topic | answered by owner 2026-12-12 (Q167 Obscura internal only; PV-7 stays Playwright); numbering clash; doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv42-obscura-evaluation.md | open Q2 (note: Q165) | may the Obscura test run in an isolated container | Q166; owner Q165 is a different topic | answered by owner 2026-12-12 (Q166); numbering clash; doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv42-obscura-evaluation.md | open Q3 (note: Q166) | if option C is wanted, which sites and legal review | Q167; owner Q166 is a different topic | answered by owner 2026-12-12 (Q167); numbering clash; doc fixed (v2docfix17) | CLASH |
| docs/research/2026-12-pv5-tray-attention-design-note.md | sec 14 Q1,Q3-Q13 | tray process; poll; 30 s; hold; toasts; quiet hours; switch; identity; expiry; pairing; budgets; approvals spoken | r59 'V2 cheap voice and tray details'; r59 'V2 second ten' | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv5-tray-attention-design-note.md | sec 14 Q2 | tray may start Core at sign-in; follow-up OPEN-PV5-STARTCORE | r59 'V2 cheap voice' (flag for next pass) | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | sec 6 PV5-Q1 | XR-9 gate applies to A3a | r59 'V2 second ten' item 1 | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | sec 6 PV5-Q2 | hold to talk or press to toggle | r59 Q5 hold | answered in note (2026-12-02) (r59) |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | sec 6 PV5-Q3 | which hotkey mechanism | Q-FYQ689 | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | sec 6 PV5-Q4 | amend ADR-0050 s2 for press-to-toggle | Q-FYQ689 | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | sec 6 PV5-Q5 | tray reader shares process and credential with V1 shell | Q-FYQ689 | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | R65F-02 | does push-to-talk hotkey stop playback | Q-R60-R65 | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | R65F-03 | does a hotkey press during playback open the microphone | Q-R60-R65 | open |  |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | R65F-05 | hold only, or held/pressed | Q-R60-R65; r59 Q5 hold | answered r59 (2026-12-02); note still open | STALE-OPEN |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | Codex r71-3 (gap) | tray has no Core-lost or restart behaviour | Q134(b) | open (Codex gap) |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q1 | one shared desktop class or one per integration | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q2 | add desktop to STEP_UP_CLASSES | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q3 | SendInput in V2 at all | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q4 | PowerShell as desktop integration or exec | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q5 | screen capture retention | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q6 | UI subsystem posture under ADR-0054 | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q7 | Core-side helper vs execution | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv6-desktop-control-adr-draft.md | Q8 | which F-51 is meant | Q-FYQ748; Q-R60-XR6 (partial) | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q1 | XR-2 boundary text (option a) | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q2 | PV-20 scope for browser harness | Q-R60-PV7DRAFT; Q-R60-CONTRA | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q3 | action class and default ASK | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q4 | request-level filter mechanism | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q5 | profile location and lifetime | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q6 | credential placeholder | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q7 | downloads and uploads | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q8 | loopback and file URLs access | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q9 | form submits and logins | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q10 | telemetry rows for browser version | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv7-browser-capability-adr-draft.md | open Q11 | verification tests | Q-R60-PV7DRAFT | open |  |
| docs/research/2026-12-pv8-skill-trust-design-note.md | sec 6 PV8R-Q1 | CI scan before XR-3 answered | Q-R60-PV8R | open |  |
| docs/research/2026-12-pv8-skill-trust-design-note.md | sec 6 PV8R-Q2 | pin by hash (option C) | Q-R60-PV8R | open |  |
| docs/research/2026-12-pv8-skill-trust-design-note.md | sec 6 PV8R-Q3 | high finding blocks CI | Q-R60-PV8R | open |  |
| docs/research/2026-12-pv8-skill-trust-design-note.md | sec 6 PV8R-Q4 | install gate covers local-copy installs | Q-R60-PV8R | open |  |
| docs/research/2026-12-pv8-skill-trust-design-note.md | sec 6 PV8R-Q5 | review record location | Q-R60-PV8R | open |  |
| docs/research/2026-12-pv9-truncation-measurement-plan.md | Q-KQ-a | where the cut facts are recorded | Q270 | open |  |
| docs/research/2026-12-pv9-truncation-measurement-plan.md | Q-KQ-b | answer-quality signal | Q271 | open |  |
| docs/research/2026-12-pv9-truncation-measurement-plan.md | Q-KQ-c | sample size before quoting a number | Q272 | open |  |
| docs/research/2026-12-pv9-truncation-measurement-plan.md | KQ-4 (finding) | stream.jsonl kept forever: size or age cap? | Q273 | open |  |
| docs/research/2026-12-pv9-truncation-sites-note.md | sec 3 thresholds | when to build a context summary | Q60 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q206 | save timeout (BQ-1) | Q206 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q207 | what counts as saved (BQ-2) | Q207 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q212 | side question reaches running agent (SQQ-4/5) | Q212 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q213 | incomplete hand-back (SQQ-2) | Q213 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q214 | parse before 2000-character cut (SQQ-1) | Q214 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q215 | agents asking side questions through CLI (SQQ-7) | Q215 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q264 | one owner of hand-back summary cut | Q264 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q266 | completion hook advisory (CQ-5, Q-CQ-e) | Q266 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q267 | save window allows git add/commit only | Q267 | open |  |
| docs/research/2026-12-v1x-card-index.md | sec 6 Q268 | allowlisted plan submit row | Q268 | open |  |
| docs/research/2026-12-v1x-card-index.md | coordinator proposals 1-7 | design conflicts 1-7 (migration, holds, serve_hook order, MR-4 wording, failure class, BQ scope, SQQ-6 dependency) | Q216 | open (to confirm as Q216) |  |
| docs/research/2026-12-v1x-card-index.md | coordinator proposal 8 | one hand-back summary cut (NQ-2 with SQQ-1) | Q214; Q264 | open |  |
| docs/research/2026-12-v1x-card-index.md | coordinator proposal 9 | one MCP/roadmap card set (WQ-1..3 = MR-13) | Q254 | open |  |

## Question ids with NONE (need parking)

These have no owner carrier. Codex gap rows are design gaps from review audits, not owner questions; they are listed here so the coordinator can decide whether they need parking.

| note file | question id | question | kind | status |
|---|---|---|---|---|
| docs/research/2026-12-pv14-telemetry-off-verification-design-note.md | sec 6 C10 link | A2 acceptance has no telemetry line (owner index C10) | owner question | parked as Q291 |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-1 (Codex gap) | no defined end of capture when client, key or indicator is lost | Codex design gap | already carried: Q131(a) |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-2 (Codex gap) | late or truncated transcript lands in next turn | Codex design gap | already carried: Q131(b) |
| docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md | r69-3 (Codex gap) | false wake accept stores background speech | Codex design gap | already carried: Q131(c) |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q1 | scope: agent starts only or verification too | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q2 | gate point (A start gate) | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q3 | stop reason name | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q4 | user-requested starts not refused | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q5 | thresholds 60% CPU and 4096 MB | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q7 | retry cap (changed): 30 s doubling to 5 min, 30 min cap | owner question | already carried: r59 line 66 (PV-27 Q1-Q7), no Q number |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q8 | attention and D-11 (changed): move resource-blocked item out of P21 | owner question | parked as Q288 |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q9 | platforms | owner question | parked as Q289 |
| docs/research/2026-12-pv27-resource-gate-adr-draft.md | open Q10 | backlog placement | owner question | parked as Q290 |
| docs/research/2026-12-pv3-message-modality-design-note.md | sec 8 item 2 | downgrade to a build before A1 supported? | owner question | already carried: fyq1009 'Q30' point 3 (owner-questions-r55.md:981, legacy numbering, no Q number) |
| docs/research/2026-12-pv3-message-modality-design-note.md | sec 8 item 3 | old-row value: stored text or read-time default | owner question | already carried: fyq1009 'Q30' point 3 (owner-questions-r55.md:981, legacy numbering, no Q number) |
| docs/research/2026-12-pv3-message-modality-design-note.md | Codex r73-1 (gap) | voice refusal trusts a client-declared field | Codex design gap | already carried: Q136 |
| docs/research/2026-12-pv4-spoken-output-design-note.md | Codex r71-2 (gap) | queued speech can say text no longer true | Codex design gap | already carried: Q134(a) |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A4 | licence wording (paraphrase, credit) | owner question | already carried in the note only (pv45 note line 12, 'Q-A4 taken as recommended'); no Q number, needs an owner date |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | Codex r71-3 (gap) | tray has no Core-lost or restart behaviour | Codex design gap |

v2park13 outcome (2026-12-12): 4 drafted and parked as Q288 (PV-27 Q8, attention and D-11), Q289 (Q9, platforms), Q290 (Q10, backlog placement) and Q291 (pv14 sec 6 C10), in `.collab/runs/owner-questions-r55.md` lines 1759-1762. 15 already carried: Q131(a) to (c), Q134(a) and (b), Q136, fyq1009 'Q30' point 3, the r59 line 66 answer for PV-27 Q1-Q7 (no Q number), and the pv45 Q-A4 note-only entry. 0 conflicts. Q274 asks the owner how to park these 19 rows; it can close once the four drafts above are in place.

## Stale-open (owner answered, note still says open)

The note needs the answer copied in. Each row names the answer.

| note file | question id | question | owner answer | note status |
|---|---|---|---|---|
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r67-2 (gap) | claimed READY task has no dispatch ownership check | Q128; Q152 (2026-12-11: claim consumed into execution) | copied into note (v2stale13) |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r79-1 (gap) | dispatch ignores live claim; no generation fence | Q141 (2026-12-11) | copied into note (v2stale13) |
| docs/research/2026-12-pv24-claim-lock-board-design-note.md | Codex r79-2 (gap) | no claim disposition when holder execution is LOST | Q141 (2026-12-11) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q1 | claim check in Core at verification time | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q2 | mismatch fails the verification | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q3 | which report fields exist in V1.x | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q4 | report channel: record_end object | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q5 | missing or malformed report meaning | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv25-reports-as-data-design-note.md | sec 6 PV25-Q6 | test-output comparison depth | Q-R60-PV25NOTE; r59 'V2 PV-4, PV-12, PV-13, PV-25' (all accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q1 | rubric file format and location | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q2 | which items block | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q3 | verdict for failing rubric | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q4 | separate evaluator call | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q5 | loop bound | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q6 | user override | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q7 | review findings in lesson pass | Q-R60-PV26NOTE; r59 'V2 PV-25 Q7, PV-26...' (accepted r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-evaluator-rubric-design-note.md | sec 6 PV26-Q9 | recovery after retries exhausted | Q-FYQ692; r59 'V2 PV-25 Q7, PV-26...' (accepted) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-a | model items gate completion or only accept | Q232; r59 PV26-Q2 accepted (r59:66) | copied into note (v2stale13) |
| docs/research/2026-12-pv26-rubric-design-note.md | Q-UQ-c | PV26-Q3/Q9 conflict (index R63-05) still open | Q234; r59 PV26-Q9 accepted | copied into note (v2stale13) |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item a | away_safe default | Q197 | copied into note (v2stale13) |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item b | unattended: which actor counts | Q198 | copied into note (v2stale13) |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item c | hold scope: include owner-started commands? | Q198 | copied into note (v2stale13) |
| docs/research/2026-12-pv28-slices-away-note.md | sec 5 item d | planner check for a thin end-to-end slice | Q199 | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-a | what counts as large before a plan exists | Q184 | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-b | what counts as low confidence | Q184 | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV43-c | where owner tunes the two numbers | Q184 (constants tuned later) | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-a | where restatement is required | Q185 | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-b | hand-back without Goal line | Q186 | copied into note (v2stale13) |
| docs/research/2026-12-pv43-pv44-design-note.md | Q-PV44-c | card objective in the brief | Q187 | copied into note (v2stale13) |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A1 | where the switch lives | Q188 | copied into note (v2stale13) |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A2 | model-written answers (status first) | Q189 | copied into note (v2stale13) |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A3 | plan summary (untouched) | Q190 | copied into note (v2stale13) |
| docs/research/2026-12-pv45-owner-summary-style-note.md | Q-A5 | Claude Code output style alternative | Q191 | copied into note (v2stale13) |
| docs/research/2026-12-pv46-radius-audit.md | options A/B/C | radius rule scope (P1-P5, P7, 2 px floor) | Q192-Q196 | copied into note (v2stale13) |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV47-a | where intake Q&A lives | Q180 | copied into note (v2stale13) |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV47-b | which open questions stop a plan | Q181 | copied into note (v2stale13) |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-a | write class for the gate | Q182 | copied into note (v2stale13) |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-b | who judges the plan | Q174; Q183 | copied into note (v2stale13) |
| docs/research/2026-12-pv47-pv48-design-note.md | sec 4 Q-PV48-c | how the plan arrives | Q183 | copied into note (v2stale13) |
| docs/research/2026-12-pv5-tray-hotkey-design-note.md | R65F-05 | hold only, or held/pressed | Q-R60-R65; r59 Q5 hold | copied into note (v2stale13) |

## Conflicts, clashes and items to confirm

Conflicts (owner entry and note disagree):

- docs/research/2026-12-pv13-confinement-status-note.md, PV13-Q2: MXC (ADR-0053) or native AppContainer as backend (open (contested: note reads 2026-12-02 ruling as the answer; index keeps ADR-0053)). Doc fixed (v2docfix17).
- docs/research/2026-12-pv17-mcp-server-tool-design-note.md, sec 7 PV17-Q2: grant kind and scopes; expiry (note: under 180 days; Q-FYQ757: 30 days) (open).
- docs/research/2026-12-pv24-claim-lock-board-design-note.md, sec 6 PV24-Q1: persist a claim record in Core for V2 (open (Q141 contradicts the recommendation)). Doc fixed (v2docfix17).
- docs/research/2026-12-pv39-mr4-side-questions-note.md, Q-B: what an execution with an incomplete hand-back becomes (open (conflict with Q186)).

Label or numbering clashes (match by number is uncertain, so the coordinator must confirm before copying an answer):

- docs/research/2026-12-pv21-wake-word-design-note.md, PV21R-Q1: amend ADR-0050 s2 now or only with a detector (open (r59 'PV-21 Q1-Q4' numbering not traceable)).
- docs/research/2026-12-pv21-wake-word-design-note.md, PV21R-Q2: who records detector candidates and licences (open (r59 numbering not traceable)).
- docs/research/2026-12-pv21-wake-word-design-note.md, PV21R-Q4: rolling buffer location and lifetime (open (r59 numbering not traceable)).
- docs/research/2026-12-pv28-mission-cards-design-note.md, sec 4 Q4: read only or editable on card (open (label clash)).
- docs/research/2026-12-pv28-mission-cards-design-note.md, sec 4 Q5: which plan the card shows (open (label clash)).
- docs/research/2026-12-pv28-task-fields-design-note.md, sec 9 Q4: which review_gate values in V1.x (open (label clash)).
- docs/research/2026-12-pv28-task-fields-design-note.md, sec 9 Q7: client card view as a separate V2 card (open (label clash)).
- docs/research/2026-12-pv28-task-fields-design-note.md, sec 9 Q9: seed check at first spawn (open (label clash)).
- docs/research/2026-12-pv33-pv37-stop-backup-note.md, sec 5 Q-BQ3: where the backup harness is named (open (v1x index calls Q208 'BQ-6')). Doc fixed (v2docfix17).
- docs/research/2026-12-pv33-pv37-stop-backup-note.md, sec 5 Q-BQ4: when a harness counts as out (open (v1x index calls Q209 'BQ-5')). Doc fixed (v2docfix17).
- docs/research/2026-12-pv33-pv37-stop-backup-note.md, sec 5 Q-BQ5: account on the backup harness (open (v1x index calls Q210 'BQ-7')). Doc fixed (v2docfix17).
- docs/research/2026-12-pv42-obscura-evaluation.md, open Q1 (note: Q164): is a non-Chromium engine needed (answered by owner 2026-12-12 (Q167 Obscura internal only; PV-7 stays Playwright); numbering clash). Doc fixed (v2docfix17).
- docs/research/2026-12-pv42-obscura-evaluation.md, open Q2 (note: Q165): may the Obscura test run in an isolated container (answered by owner 2026-12-12 (Q166); numbering clash). Doc fixed (v2docfix17).
- docs/research/2026-12-pv42-obscura-evaluation.md, open Q3 (note: Q166): if option C is wanted, which sites and legal review (answered by owner 2026-12-12 (Q167); numbering clash). Doc fixed (v2docfix17).

Answers to confirm or verify in the note:

- docs/research/2026-12-pv13-windows-sandbox-study.md, sec 6 item 5: accept Claude Code built-in file tools outside sandbox; r55 'V2 / PV-13' item 4; r59 'V2 PV-4, PV-12, PV-13, PV-25' (answered r59 (2026-12-02) as suggestion, not explicit).
- docs/research/2026-12-pv13-windows-sandbox-study.md, sec 6 item 6: PV-20 target edition: Home only?; r55 'V2 / PV-13' item 5; r59 'V2 first ten'/second ten (ADR 2.7 Q6) (answered r59 (2026-12-02) as suggestion (Home only)).
- docs/research/2026-12-pv14-telemetry-off-verification-design-note.md, sec 6 XR-9 option (a) or (b): XR-9 gate form; r59 'V2 first ten' item 5 (answered r59 (2026-12-02) (uniform gate (a))). Doc fixed (v2docfix17).
- docs/research/2026-12-pv14-telemetry-off-verification-design-note.md, sec 6 PV2R-Q2 link: XR-9 gate for every voice engine; r59 'V2 first ten' item 5 (answered r59 (2026-12-02) (Q142: to confirm)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-1: activation source and key (key-state probe); r59 'V2 second ten' item 5 (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-2: review required before send; r59 'V2 cheap voice' (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-3: act cap 30 s; r59 'V2 cheap voice' (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-4: minimal indicator window in A1; r59 'V2 cheap voice' (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-7: local owner action on the machine; r59 'V2 second ten' item 3 (answered r59 (2026-12-02) (suggestion)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-8: OS-protected store for the sidecar token; r59 'V2 second ten' item 4 (answered r59 (2026-12-02) (suggestion)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-9: sidecar own Python environment; r59 'V2 cheap voice' (answered r59 (2026-12-02) (suggestion)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-10: transcript retention as typed text; r59 'V2 cheap voice' (answered r59 (2026-12-02)). Doc fixed (v2docfix17).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-11: sidecar log content; r59 'V2 cheap voice' (answered r59 (2026-12-02)). Doc fixed (v2docfix17).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-12: Italian required; r59 'V2 cheap voice' (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-13: Windows built-in STT as baseline; r59 'V2 cheap voice' (answered r59 (2026-12-02) (suggestion)).
- docs/research/2026-12-pv2-voice-capture-design-note.md, Q-A1-14: no VAD in A1; r59 'V2 cheap voice' (answered r59 (2026-12-02)).
- docs/research/2026-12-pv2-voice-capture-vad-stt-design-note.md, PV2R-Q2: XR-9 uniform gate for every voice engine; r59 'V2 first ten' item 5 (answered r59 (2026-12-02) (Q142: to confirm)).
- docs/research/2026-12-pv28-mission-cards-design-note.md, r55 sec 11 items 1-10: BLOCKED/PAUSED split, REJECTED, SKIPPED, base moved, verify command, review gate, serialisation, Attention kind; r55 'V2 / PV-28 mission cards'; r59 'V2 PV-14, PV-16, PV-3, PV-28' (answered r59 for items 4,5,7,9; parked for 1,2,3,6,8,10 (suggestion)).
- docs/research/2026-12-pv3-message-modality-design-note.md, O1: XR-7 timing: nullable field now or with A1; r55 'V2 PV-3 / XR-7'; r59 'V2 first ten' item 7 (answered r59 (2026-12-02) (option text not visible)).
- docs/research/2026-12-pv4-spoken-output-design-note.md, sec 7 item 2: XR-9 gate applies to A2 engine; Q-FYQ699; r59 'V2 first ten' item 5 (answered r59 (2026-12-02) (Q142: to confirm)).
- docs/research/2026-12-pv4-spoken-output-design-note.md, Q-A2-2,3,4,6,7,9,10,11: Piper, Kokoro, Italian, cap, redaction, typed replies, SAPI, ADR; r55 'V2 PV-4/PV-11'; r59 'V2 PV-4, PV-12...' (answered r59 (2026-12-02) (several as suggestion)).
- docs/research/2026-12-pv4-spoken-output-design-note.md, Q-A2-5: TTS output placement, source owner-questions-r55.md:179; parked as Q299 (v2loc18). The PV-28 "section 11" items are owner-questions-r55.md:152 items 1-10 (the note has sections 1-9); items 4, 5, 7, 9 are answered at owner-answers-r59.md:56, the others stay parked.

## Not checked

- The note bodies were read through their question sections (headings matching question, open, parked, still open, decision options, options for the owner, coordinator proposals, open design gaps) and their `?` and option lines. Questions written in prose outside those sections were not extracted. Notes with no question list were skipped: `pv12-own-call-retry-evidence-note` (rows only), `pv20-probe-p6-plan` (one question), `pv24-pv26-placement-note` (one decision), `pv42-obscura-evaluation` (its three open questions are in the table).
- Not read: `pv2-voice-capture-design-note.md` section 13, `pv28-mission-cards-design-note.md` section 11 and `pv28-slices-away-note.md` section 6 in full. The VERIFY-NOTE rows depend on them.
- Owner entries were matched by the note file name they cite and by the question id. Entries that cite a note only in passing were not read in full. Carrier `Q-FYQ*` and `Q-R60-*` entries were read by their summary lines.
- Codex gap rows (r65, r66, r67, r69, r71, r73, r79) were matched to owner entries Q126, Q127, Q128, Q141 and Q152 by their text; the r69, r71 and r73 rows found no owner entry.
- The r59 numbering was compared with the notes by number only where the note text matched. Where it did not match, the row is flagged CLASH.
- No tests were run. No git write. No network.

