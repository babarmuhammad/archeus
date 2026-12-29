# V2-A0a fixed test set: design note (lane L1)

Status: design only. Owner answers of 2026-12-02 are recorded in §9; every other value is a proposal. §12 is a PROPOSED specification stub (review finding 2). No benchmark was run, no audio was recorded, fetched or
generated, no model was downloaded, no code or dependency changed. No web access was used.
Base: branch `v2note-ad`, from `origin/archeus-v1-rearchitecture` at `61624593`, read 2026-12-02.
Lane: `docs/research/2026-12-v2-critical-path.md` §3, L1 ("Design the A0a fixed test set").

Tags on every statement:
- **PINNED (source, location)**: a quote or a value from a named note, the V2 doc or the owner's brief.
  The quote is copied from the file at the base commit.
- **INFERRED**: reasoning from pinned facts. Not checked on a machine. Every INFERRED count, length
  or rule is a proposal for the owner, not a decision.
- **NOT SET: owner decision**: the notes give no value. The owner question is in §9.

Sources, short names used below:
- **V2 doc**: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`
- **PV-2**: `docs/research/2026-12-pv2-voice-capture-design-note.md`
- **Survey**: `docs/research/2026-12-v2-a0a-stt-vad-survey.md`
- **Ext**: `docs/research/2026-10-external-research.md` (§13, Voice / STT implications)
- **Threat model**: `docs/research/2026-12-v2-speech-threat-model-draft.md`
- **Global rules**: the user's global CLAUDE.md (heavy processes, personal data)

---

## 1. Question and scope

The A0a benchmark must score each speech-to-text (STT) and voice-activity-detection (VAD) candidate on a
fixed set of recorded audio, so that the accuracy numbers from different engines can be compared.
This note designs that set: its categories, clip plan, production method, ground-truth format, metrics,
run conditions, privacy rules and the open owner questions. It does not pick a model, a VAD or a
threshold.

- PINNED (V2 doc §5, backlog row PV-1): "dated report covering every §3.1 dimension on the hardware
  matrix". The set is the input for the accuracy dimension of that report.
- PINNED (V2 doc §3.1, Accuracy row): "WER and CER on a fixed recorded set: clean, noisy, accented,
  developer vocabulary, Italian".
- PINNED (Survey, gap 8): "WER and CER on a fixed set (clean, noisy, accented, developer vocabulary,
  Italian). No candidate here has a Windows or Italian number."

Out of scope: wake word (PV-21, XR-10), TTS (A0b), desktop shell probe (A0c), and any product code.

---

## 2. Pinned inputs the design must respect

| # | Input | Tag | Source |
|---|---|---|---|
| P1 | Categories: clean, noisy, accented, developer vocabulary, Italian | PINNED | V2 doc §3.1 Accuracy row; Ext §13 Metrics |
| P2 | Other dimensions scored on the same audio or the same run: latency, RAM/VRAM, load time, installed size, VAD false-start / false-stop / clipped-onset rates, punctuation and casing, streaming partial stability, forced-split behaviour | PINNED | V2 doc §3.1 table; Ext §13 Metrics |
| P3 | Clip lengths for RTFx: 5 s, 30 s and 5 min | PINNED | Ext §13, "Benchmark before adoption (PV-1)", Metrics bullet 2: "RTFx on 5 s, 30 s and 5 min clips" |
| P4 | Blazing endpointing reference: adaptive silence 50 to 350 ms, pre-speech audio, 14 s forced split, split at the quietest point, generation guard, warm-up, keep-warm | PINNED | V2 doc §1 item 9; Ext §13 (Blazing baseline) |
| P5 | Act cap proposed at 30 s | PINNED (proposal) | PV-2 §13, Q-A1-3: "a value (proposed 30 s)" |
| P6 | Hardware matrix: low-end laptop (4-core U-series, 8 GB); mainstream laptop (8-core H-series, 16 GB); Snapdragon X; NVIDIA GPU 6 to 8 GB; AMD or Intel GPU; an NPU where a backend exists. CPU-only and GPU measured separately | PINNED | V2 doc §3.1 Hardware; Ext §13 |
| P7 | "a macOS result predicts nothing on Windows" | PINNED | V2 doc §3.1 Rule |
| P8 | Gap header: "must measure on consumer Windows hardware"; gap 7 adds "on consumer Windows CPU (and GPU where present)" | PINNED | Survey, Gaps section |
| P9 | Offline proof: network capture during load and run, per candidate | PINNED | Survey gap 10; V2 doc §3.1 Offline / online row; PV-2 §7 item 2 |
| P10 | Licence gate before the benchmark: Parakeet v3 (CC-BY-4.0 on Hugging Face vs NVIDIA Open Model License on build.nvidia.com); Silero (MIT on GitHub vs a CC BY-NC 4.0 snippet); TEN VAD (Apache 2.0 with conditions vs Apache-2.0 on a mirror); Moonshine non-English term | PINNED | V2 doc §1 item 13 "close before any benchmark gate"; Survey gap 3 "Gate before benchmark"; Survey gaps 4 to 6 |
| P11 | Italian is assumed required in the A1 engine | PINNED (assumption) | PV-2 §13, Q-A1-12: "Italian required in the A1 engine (assumed yes)" |
| P12 | The thresholds for accuracy, latency and load are set from the A0a report, not in the notes | PINNED | PV-2 §10, T-a2, T-a10, T-a11 ("Q-A1-5 (set from A0a)"); PV-2 §13, Q-A1-5: "No number is set here" |
| P13 | Heavy-run rule: check CPU, RAM and GPU first; one engine at a time; small sample first | PINNED | PV-2 §10 heavy-run note; PV-2 §12 W2; Global rules, heavy processes |
| P14 | Raw audio is kept in memory only and never durable (product rule) | PINNED (product) | PV-2 §5 row "Raw audio"; Threat model D6 "Proposed: no retention of raw audio" |
| P15 | Owner brief: no personal data in any clip or filename; owner voice recordings stay local; no third-party audio fetched | PINNED (owner brief for this lane) | Lane brief |
| P16 | Personal data never leaves the machine without the owner's permission | PINNED | Global rules, "Personal data" |

---

## 3. Categories and clip plan

Counts and lengths are proposals. No note sets a count. Rows marked by a P-number inherit the tag of
that input.

| Category | Why it is in the set | Proposed clips (INFERRED) | Proposed length (INFERRED unless marked) | Production (see §4) |
|---|---|---|---|---|
| Clean | P1. The baseline accuracy | 20: 10 at 5 s, 10 at 30 s | 5 s and 30 s (P3 anchors) | Owner-recorded, quiet room |
| Noisy | P1. Background noise | 20: 10 at 5 s, 10 at 30 s | 5 s and 30 s | Owner-recorded speech mixed with recorded background noise, mixed locally |
| Accented | P1. Non-native and regional speech | 20: 10 at 5 s, 10 at 30 s | 5 s and 30 s | Owner alone (owner answer Q-A0a-3, 2026-12-02, §9). Owner's own accent only |
| Developer vocabulary | P1. Repo terms, command names, library names | 15 at 5 to 15 s | 5 to 15 s | Owner-recorded, read from a fixed script (§5) |
| Italian | P1 and P11. Italian speech | 15: 10 at 5 s, 5 at 30 s | 5 s and 30 s | Owner-recorded in Italian |
| Long-form | P3 (5-minute RTFx anchor); P2 (streaming and forced split) | 1 file of about 5 min, built by joining clean clips | 5 min | Built locally from the clean clips (INFERRED) |
| Speech longer than 14 s | P4 (14 s forced split) | 5 clips | 20 to 30 s, crossing 14 s | Owner-recorded |
| Mid-utterance pauses | P4 (silence 50 to 350 ms) and P2 (forced split, endpoint) | 10 clips with one pause each | pauses at 100, 250, 350 and 500 ms, two clips each (INFERRED values, chosen to straddle P4's 50 to 350 ms range) | Owner-recorded |
| Immediate onset | P2 (clipped-onset rate) | 5 clips | 3 to 5 s, speech starting in the first 100 ms | Owner-recorded |
| Silence and non-speech | P2 (false-start rate) | 5 clips | 10 s each: silence, room tone, keyboard, fan | Owner-recorded in the same room |

Totals (INFERRED): about 95 clips plus one 5-minute file. Sum of the per-category counts above.

Notes on the extra categories:
- The last four rows (long speech, pauses, onset, silence) are **not** in P1's list. They come from P2 and
  P4 (the VAD and endpoint dimensions in the V2 doc §3.1 table and Blazing's parameters). Each is
  INFERRED from the pinned dimension it serves.
- The survey does not name them. Survey gap 9 asks for "VAD false-start, false-stop and clipped-onset
  rates". That is the source of the last three rows.
- PV-2 §10, T-a10 and T-a11 score on "the fixed set" and on "the review window". They do not list
  these clips. Adding them is a proposal that Q-A0a-2 must accept.

Noise and SNR (INFERRED, owner question): background types (fan, traffic, keyboard, babble) and two
signal-to-noise levels are proposed. The notes give no SNR. The external survey ("TEN near chance on
babble at -5 dB SNR", Survey §9, arXiv 2610.14607) is a reference only. It is not a test level.

Clip format (INFERRED, not in the notes): 16 kHz, mono, 16-bit PCM WAV. The format is a proposal
because STT engines in the list take 16 kHz input (INFERRED from common model practice; not checked
per engine in the survey).

---

## 4. How each clip is produced (no third-party audio)

Rule (P15): no third-party audio is fetched. No clip comes from a video site, a podcast, a public
dataset or a reel. The only sources are the owner's own recordings and audio generated locally.

| Method | Used for | Why | Tag |
|---|---|---|---|
| Owner-recorded, owner's microphone, quiet room | clean, developer vocabulary, Italian, pauses, onset, long speech | Real speech on the owner's hardware. Keeps the set off third-party data | PINNED (P15) for "no third-party"; INFERRED for the choice |
| Owner speech mixed with recorded noise, mixed locally | noisy | Controls the SNR. Keeps noise recordings the owner made | INFERRED |
| Accented speech | accented | Only the owner's own accent is free of consent questions. Other speakers need Q-A0a-3 | PINNED (P15) for "no third-party"; INFERRED that other speakers need consent (not in notes) |
| Joined clean clips | long-form 5 min | No new recording needed | INFERRED |
| Generated speech (TTS on this machine) | not recommended for accuracy categories | A TTS engine would be a new install or download, which the lane forbids. Generated voice lacks real accent and noise, so it cannot score accent or noise | INFERRED. The TTS survey (A0b) has not run, so no TTS tool is chosen. Owner answer Q-A0a-1 (2026-12-02): owner-recorded only, no generated speech |
| Windows built-in speech as a source | not used | Survey §3.1 conditional; not researched | PINNED (V2 doc §3.1 STT list, "include only if available"); no decision here |

Recording protocol (INFERRED):
- The owner reads each script line once, then records it. Retakes are kept as separate clip IDs, not
  edited into one clip.
- No edit that changes the words. Edits only trim silence at the ends, and the trim is logged in the
  ground-truth row (field `trimmed_ms`).
- Bystanders: the owner records alone. A bystander's voice in a clip is a reason to discard it.
  PINNED: PV-2 §7 says "Whether the owner needs a notice or a legal check is outside this note
  (UNKNOWN)." This note does not decide that.

---

## 5. Ground-truth transcript format

No format is pinned in the notes. The proposal is INFERRED.

One JSON Lines file, one row per clip, stored with the audio (local, see §8):

| Field | Content | Why |
|---|---|---|
| `id` | opaque ID, e.g. `C-clean-007` | No personal data in names (P15) |
| `category` | one of the §3 category names | Per-category WER and CER |
| `file` | the audio file name (same opaque ID) | Join key |
| `duration_s`, `sample_rate_hz`, `channels` | measured values | RTFx needs the true duration (P3) |
| `lang` | `en` or `it` | Italian scored apart (P1, P11) |
| `text_verbatim` | the script line exactly, with casing, punctuation and accents | Punctuation and casing row (P2) |
| `text_norm` | the normalised form used for WER and CER | Owner answer (Q-A0a-5, 2026-12-02): lowercase, strip punctuation, fixed developer-term list. The term list itself is NOT SET |
| `noise_type`, `snr_db` | noisy clips only | Reproducibility |
| `pause_ms`, `onset` | pause and onset clips only | Endpoint and clipped-onset rates (P2) |
| `trimmed_ms` | silence removed at the ends | Traceability (§4) |

Rules (INFERRED):
- The owner types the truth by hand from the script, then listens once to check. No ASR output is used
  as ground truth, because an engine's own text would bias its WER.
- Developer terms are spelled as in the fixed developer-term list (owner answer Q-A0a-5). The list contents are NOT SET.
- The speaker key (which clip is whose) stays in the local file only. It is not in the repo.

---

## 6. Metrics and pass thresholds

Every threshold below is NOT SET: owner decision. No note sets a pass line. Blazing's numbers in P4 and
the vendor RTF and latency figures in the survey are parameters or reference values, not thresholds.

| Metric | Source | Scored on | Pass threshold |
|---|---|---|---|
| WER, CER | P1; V2 doc §3.1 Accuracy | each category and overall | NOT SET: owner decision (Q-A1-5, PV-2 T-a10) |
| End of speech to final text, p50, p95, p99 | V2 doc §3.1 Latency; Ext §13 | clips and the review window | NOT SET: owner decision (Q-A1-5, PV-2 T-a11 p95). The V2 doc says the A0a report "feeds ... A1's latency target". Reference boundaries, time origin and matching: §12.1 to §12.3 (PROPOSED) |
| Time to first partial | V2 doc §3.1 | streaming engines | NOT SET: owner decision |
| Partial stability (how often a partial is revised) | V2 doc §3.1 Streaming | streaming engines | NOT SET: owner decision |
| Forced-split behaviour on long speech | V2 doc §3.1 Streaming; P4 | 14 s and over clips | NOT SET: owner decision |
| RTFx on 5 s, 30 s, 5 min | P3 | per length | NOT SET: owner decision |
| Punctuation and casing | V2 doc §3.1 Punctuation | verbatim field | Owner answer (Q-A0a-4, 2026-12-02): scored as a separate score, not in WER. Scoring method and pass line NOT SET |
| Peak RAM, peak VRAM, installed size | V2 doc §3.1 Resources; Ext §13 | one engine at a time | NOT SET: owner decision |
| Cold and warm load time | V2 doc §3.1; Ext §13 | per engine | NOT SET: owner decision (Q-A1-6 covers keep-warm) |
| CPU while listening and while transcribing; idle CPU | V2 doc §3.1; Ext §13 | per engine | NOT SET: owner decision (Q-A1-6 for idle) |
| VAD false-start, false-stop, clipped-onset rates; cost per chunk | V2 doc §3.1 VAD quality; Ext §13 | onset, pause and silence clips | NOT SET: owner decision (Q-A1-14 decides whether VAD is in A1 at all). Denominators and matching: §12.3 and §12.4 (PROPOSED) |
| Offline proof (network capture) | P9 | load and run | Zero outbound connections except loopback is the PV-2 A1 test (T-a4 "0"). For A0a, NOT SET: owner decision |
| Python 3.10 wheel availability | Ext §13; Survey §1 to §4 | install in a clean venv | NOT SET: owner decision |
| Windows integration (WASAPI swaps, Bluetooth) | V2 doc §3.1; Ext §13 | device tests, not this set | Out of this set (test design only) |

Blazing reference numbers (INFERRED use only): the 14 s forced split and the 50 to 350 ms silence range
are test parameters for §3 clips. The "~530 ms" figure is cited in Ext §12 (table row "Endpointing / latency") as unmeasured by its own audit.
It is not a target.

---

## 7. Machine conditions and where each run goes

Rule for every run (PINNED, Global rules, heavy processes): before launch, check CPU load (above ~60 %
is a stop), free RAM (under ~4 GB is a stop) and GPU (above ~70 % or memory nearly full is a stop), and
list the heavy processes already running. If the machine is short, do not launch and say so to the
owner with the numbers. Do not launch "at low priority" as a way around the check. Thread caps: at most
half the cores. Small sample first (10 to 20 items), then the full run. One run at a time, in the
background, with a time limit.

Run rules from the notes (PINNED):
- PV-2 §10: "The run starts only after the CPU and RAM check in the global rules, one engine at a time,
  on a small sample first."
- PV-2 §12 W2: "Heavy: CPU and RAM check first, one engine at a time."

Hardware (PINNED P6, P8): the accuracy and latency numbers are measured on the matrix classes in P6, on
consumer Windows hardware. A result on another class is not a result for that class.

Where runs go (the notes do not decide this):
- **PC (the owner's machine)**: the sample runs (10 to 20 items) for timing, and any run on a class the
  owner's own machine covers. The critical path (§4, step 14, probe B1) says "Who: probe run on the
  owner's consumer Windows machine, scratch build, one run at a time". That is for probe B1, not A0a;
  for A0a the same placement is INFERRED.
- **Server**: NOT in the notes for A0a. The only server-like item found is a provider named `spark` in
  `docs/architecture/ARCHEUS_V1_ORCHESTRATION_PLAN.md` (lines 100 and 142), declared in the pi models
  list for model calls. It is not a benchmark host and is not a consumer Windows machine. INFERRED: a
  server cannot satisfy P8 for the latency, RAM or VRAM numbers, so it cannot host those runs. Any
  server use for accuracy-only runs was an owner question (Q-A0a-6). Owner answer (2026-12-02): no server runs for now. Owner answer Q-A0a-9 (2026-12-02): this PC only to start. No run is assigned to a server.
- The global rule lists "run on a server" as an option when the PC is short. It is the owner's call,
  not this note's.

Wait-or-run state for this note: no run has started. Nothing in this lane runs a benchmark.

---

## 8. Privacy rules

| Rule | Tag | Source |
|---|---|---|
| No personal data in any clip, transcript, filename or metadata field. IDs are opaque | PINNED (P15) | Lane brief |
| Owner recordings stay on the local disk, outside the repo. Not committed, not uploaded | PINNED (P15, "owner voice recordings stay local"); INFERRED for the folder location | Lane brief; P14 applied to the test corpus (INFERRED) |
| No clip or transcript is sent to any service, including a cloud STT or ASR for ground truth | PINNED (P16); INFERRED for the application to ground truth | Global rules, personal data; PV-2 §7 egress principle |
| No third-party audio fetched, and no third-party voice recorded without consent | PINNED (P15) for "no fetch"; consent INFERRED | Lane brief |
| Bystanders: discard any clip with another person's voice | INFERRED | PV-2 §7 (bystander, legal check UNKNOWN) |
| Raw audio not retained by the product. The test corpus retention is a separate question | PINNED (P14, product); corpus: owner answer Q-A0a-7 (2026-12-02), kept in a local untracked folder | PV-2 §5; Threat model D6 |
| Runs are measured with network capture to show the engines make no outbound call (P9) | PINNED | Survey gap 10; PV-2 §7 item 2 |
| Transcripts and clip names are not logged to any shared place | INFERRED | PV-2 T-a17 (no transcript in logs) is the product test; applied to the benchmark logs |

---

## 9. Open owner questions

Each row gives the note's own recommendation where a note has one. Where the note has none, the row
says so. This note decides none of them.

Existing IDs (from the notes):

| ID | Question | Note's recommendation | Source |
|---|---|---|---|
| Q-A1-5 | Thresholds for accuracy (T-a10), latency (T-a11) and the sample start and stop times (T-a2), set from the A0a report | None. PV-2: "No number is set here" | PV-2 §10, §13 |
| Q-A1-3 | Act cap value (proposed 30 s) | Proposed 30 s | PV-2 §13 |
| Q-A1-6 | Idle thresholds: wakeups, CPU average, keep-warm, unload delay | None; threshold set by owner | PV-2 §13 |
| Q-A1-12 | Italian required in the A1 engine | Assumed yes | PV-2 §13 |
| Q-A1-13 | Windows built-in speech as a baseline: include or skip | None | PV-2 §13 |
| Q-A1-14 | VAD in A1: none, or Silero only if A0a shows the need | None, or Silero if A0a shows the need | PV-2 §13 |
| XR-4 / D6 | Raw-audio retention (product) | "none" proposed | Threat model D6; PV-2 §13 |

New IDs (proposed here, prefix Q-A0a):

| ID | Question | Note's recommendation | Tag |
|---|---|---|---|
| Q-A0a-1 | Production: owner-recorded only, or also generated speech (which TTS, since A0b is not run)? | None in the notes. This note proposes owner-recorded for every accuracy category | INFERRED |
| Q-A0a-2 | Accept the counts in §3, and the four extra categories (long speech, pauses, onset, silence)? | None. Proposed | INFERRED |
| Q-A0a-3 | Accented category: the owner alone, or other consenting speakers? | None. Consent not covered by the notes | NOT SET |
| Q-A0a-4 | Punctuation and casing scoring: how to score, and does it count in the WER pass | None | NOT SET |
| Q-A0a-5 | WER/CER normalisation rule, and the spelling of developer terms | None | NOT SET |
| Q-A0a-6 | Any server use for accuracy-only runs. The notes assign none | None. INFERRED: a server cannot host latency, RAM or VRAM runs | INFERRED |
| Q-A0a-7 | Corpus retention: may the owner's test audio persist on disk, and where | None. Product raw-audio rule is "none" (D6) | NOT SET |
| Q-A0a-8 | Licence gate: close Parakeet v3, Silero, TEN and Moonshine (non-English) before any run | The survey and V2 doc say "close before any benchmark gate" | PINNED (gate) |
| Q-A0a-9 | Hardware: which of the P6 classes the owner can supply, and which are missing | None | NOT SET |

Owner answers, recorded 2026-12-02 from `.collab/runs/owner-answers-r59.md` (Q-A0a line, tagged "all rec"; the file lists them as recommendations, so the owner confirms the wording):
- Q-A0a-1: owner-recorded audio only. Q-A0a-2: counts in §3 and the four extra categories accepted.
- Q-A0a-3: accented category by the owner alone. This removes other speakers, so accent variety is narrower than the plan assumed (INFERRED).
- Q-A0a-4: punctuation and casing scored separately, not in WER. Q-A0a-5: normalisation is lowercase, strip punctuation, fixed developer-term list.
- Q-A0a-6: no server runs for now. Q-A0a-7: corpus kept in a local untracked folder. Q-A0a-8: licence gate (Parakeet v3, Silero, TEN, Moonshine non-English) closed before any run.
- Q-A0a-9: the answer in r59 reads "this PC only to start". The row above asks about P6 hardware classes, so the owner confirms which question this answers. The hardware list stays NOT SET.
- Still NOT SET after these answers: all thresholds (§6), punctuation scoring method, term list contents, and the §12 values.

---

## 10. Unverified items and not checked

- The Survey does not name clip counts, lengths, noise types, SNR levels or ground-truth formats. All of
  these in §3 to §5 are INFERRED.
- The Parakeet v3 Italian coverage is UNVERIFIED (PV-2 §4.3: "Italian among them not checked").
- Whisper and faster-whisper model sizes are UNKNOWN (Survey §1, §2).
- Whether the Windows built-in speech recogniser is installed on the owner's machines: NOT CHECKED.
- A "Spark" server for benchmarks: NOT in the notes read. The one `spark` item found is a model-call
  provider (orchestration plan lines 100 and 142). Its address is not copied here.
- PV-2 sections §3, §4.1, §4.2, §4.4 and §6 were not read. §4.3, §5, §7 to §13 were read and are cited
  where used.
- The V2 doc §2 shared gates were not read in full beyond what the lane cites.
- The Survey's tags for the Parakeet, Silero and TEN licences are unresolved (see P10).
- No check was run on any machine. Heavy-load numbers for this PC were not measured in this run.

---

## 11. Denials

None. No tool call was denied in this run.

---

## 12. Specification stub: reference boundaries, time origin, tolerance, denominators

Added for review finding 2 (`.collab/reviews/CODEX-REVIEW-v2-a0a.md`). Every value here is PROPOSED
(INFERRED) and needs the owner's confirmation. Nothing here is a pass line.

Why: V2 doc §3.1 requires "false-start, false-stop and clipped-onset rates" (`ARCHEUS_V2_ASSISTANT_LAYER.md:320`)
and "end of speech to final text, p50 / p95 / p99" (`:313`), each "per candidate". §5 has `pause_ms` and
`onset` but no reference speech interval, no end-of-speech time, no time origin and no matching rule. §6
gives no denominators. Two engines scored on the same clips could then get different numbers.

### 12.1 Annotated speech boundaries (PROPOSED)

Annotator: the owner, by hand, from the script and one listen, as for the transcript in §5. No engine output
(VAD, ASR or endpointer) places a boundary. Owner-alone annotation follows owner answer Q-A0a-3.

New §5 fields (all in ms, on the time origin of §12.2):

| Field | Content | Used for |
|---|---|---|
| `annotated_by` | `owner` | Audit trail |
| `speech_intervals_ms` | list of `[start, end]` for every spoken span; `[]` for non-speech clips | False start, false stop |
| `speech_onset_ms` | start of the first speech interval | Clipped onset |
| `speech_end_ms` | end of the last speech interval | End-of-speech latency |
| `pause_intervals_ms` | the gap in each pause clip, e.g. `[[1200, 1300]]` for a 100 ms pause | False-stop scoring on pause clips |

Any detected speech in a clip with `speech_intervals_ms: []` is a false start.

### 12.2 Time origin (PROPOSED)

- `t = 0` is the first sample of the saved WAV file, after the trim in §4. `trimmed_ms` gives the offset to the
  raw take (raw time = file time + `trimmed_ms`). Boundaries are annotated on the trimmed file.
- Offline engines: the whole file goes in at once; their timestamps are file time.
- Streaming engines: the file is replayed at real time (1x) in fixed chunks. Proposed chunk 20 ms (INFERRED: a
  common VAD frame size; not checked per engine). Feeder time for a sample = sample index / 16000 s, from the
  replay start.
- End-of-speech latency = wall-clock time the final text arrives minus the feeder time of `speech_end_ms`.

### 12.3 Matching tolerance: 50 ms (PROPOSED)

Reason: P4 (Blazing) uses silences of 50 to 350 ms, so 50 ms is the shortest gap the set expects an engine to
resolve. The shortest pause in §3 is 100 ms, so 50 ms leaves a 50 ms margin each side of it. The engines' VAD
frame sizes are NOT checked; the owner confirms 50 ms once they are known.

- False stop: an endpoint inside a reference speech interval, at least 50 ms from both edges of that interval.
- Clipped onset: detected onset later than `speech_onset_ms` + 50 ms.
- False start: any detected speech start in a non-speech clip.
- End-of-speech latency: no tolerance; it is a time, measured per §12.2.

### 12.4 Denominators (PROPOSED)

| Rate | Numerator | Denominator | Unit |
|---|---|---|---|
| False start | false starts (§12.3) | non-speech audio: 5 clips of 10 s (50 s, §3) | per minute of non-speech audio |
| False stop | false stops (§12.3) | reference speech time in all clips | per minute of reference speech; also a count per pause clip (of 10) |
| Clipped onset | onset clips with late onset (§12.3) | onset clips (5) | fraction of clips |
| End-of-speech latency | per clip with `speech_end_ms` | those clips | p50, p95, p99 in ms |
| Cost per chunk | VAD CPU time | VAD chunks processed | ms per chunk; chunk length = engine default, recorded (NOT SET) |

Caveat (INFERRED): about 95 clips plus one long file (§3 totals) gives roughly one sample per percentile
point. p99 is then close to the maximum. The owner decides whether p95 and p99 are reported at this size.

### 12.5 Owner questions for this stub

1. Confirm the §12.1 fields and who annotates (owner, per Q-A0a-3).
2. Confirm or change the 50 ms tolerance and the 20 ms replay chunk.
3. Confirm the denominators in §12.4.
4. Decide whether p95 and p99 are reported on a set of about 95 clips.
