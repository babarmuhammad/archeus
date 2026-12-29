# PV-14: telemetry-off verification per adopted component (design note, 2026-12-02)

Status: design only. Owner answers of 2026-12-02 are marked DECIDED where they apply. Nothing is measured. No code, no tests, no network capture has run. The owner questions in §9 are open. This note does not close XR-9 and does not approve any component.

Scope: PV-14 (`docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` §5, row PV-14), the proof that a third-party component or harness has telemetry off before it is adopted. It gates V2-A4 (browser capability, `:237-260`, backlog line `:238`) and V2-A5 (desktop-control capability, `:261-284`, backlog line `:262`), and the XR-9 gate in §4 (`:459`). The dependency graph (`:691-692`) puts PV-14 on both capability tracks.

Tags used:
- **PINNED**: read in this run at `ba10c79a` (the base of branch `v2note-g`). File and line given.
- **SURVEY**: taken from the external research or the V2 backlog, not re-read in this run.
- **INFERRED**: a reading of the pinned facts, or a claim not read in this run.
- **PROPOSED**: a recommendation or a rule this note sets. The owner confirms it (§9).

---

## 1. Summary

- XR-9 says a component is adoptable only with telemetry off and verified (`:459`). PV-14 is the verification step, not the decision. Its output is one dated report per adopted component: the configuration proof and a network capture.
- Archeus already has one telemetry path of its own: an opt-in OpenTelemetry export to a configured endpoint (`claude_sessions/config.py:1523`, PINNED). It is off by default (`config.py:291`, PINNED). Any "telemetry off" proof for a session launched by Archeus must include this switch.
- The two Claude Code launch paths do not set the same environment. The interactive launch deliberately omits `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` (`claude_sessions/launch.py:113`, PINNED); the provider environment sets it (`config.py:1625`, PINNED); the plan executor sets it (`plan_execute.py:465`, PINNED). A proof must name which path it covers.
- §13 of the V2 plan has no row for telemetry. This note proposes one (§5, NEW row).
- The external research records X1, X2, X3 and X11 as telemetry on by default (`docs/research/2026-10-external-research.md:138-142`, SURVEY; row 6 at `:304`). Its line "Archeus sends none" (`:304`) is INFERRED from the default and is true only while `otel_enabled` stays off.

---

## 2. Facts the design rests on

### 2.1 Archeus's own outbound telemetry (what a session can send)

- `claude_sessions/config.py:291` `'otel_enabled': False`. PINNED.
- `config.py:1632` (was :1523) `otel_env()`: when `otel_enabled` is set and an endpoint is given, it returns `CLAUDE_CODE_ENABLE_TELEMETRY=1`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL`, `OTEL_METRICS_EXPORTER=otlp`, `OTEL_LOGS_EXPORTER=otlp`, and optional headers (`:1365`). It returns `{}` otherwise (`:1353-1354`). PINNED.
- The docstring says prompt content is not exported, only prompt length, unless `OTEL_LOG_USER_PROMPTS=1`, which Archeus does not set (`config.py:1642` (was :1533)). PINNED (docstring); the behaviour of Claude Code itself is not read in this run (INFERRED).
- `claude_sessions/launch.py:57`: `env.update(otel_env(settings))` merges the OTLP variables into the launch environment for every session Archeus starts from its launcher. PINNED.
- `claude_sessions/gui.py:390-392` exposes `otel_enabled` in the settings UI. PINNED.

### 2.2 Claude Code's non-essential traffic switch (where it is set)

- `claude_sessions/config.py:1734` (was :1625) (inside `provider_env`; the `def` line is not re-pinned [STALE: re-check, was :1389]; the old cite `:1418-1423` is now `launch_presets` at :1417): `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC = '1'`. PINNED.
- `claude_sessions/plan_execute.py:465`: the same variable is set on the plan executor's copy of `os.environ`. PINNED.
- `claude_sessions/launch.py:113` comment: the variable is not set on the interactive launch path, because it "also stops feature-flag fetching, which makes Remote Control unavailable in the session". PINNED (comment). The reason is the author's; the effect is INFERRED from the comment, not from a run.
- Consequence (INFERRED): an interactive session launched by Archeus keeps Claude Code's non-essential traffic on, unless the user sets it outside Archeus. A proof that covers only `provider_env` or `plan_execute` does not cover the interactive path.

### 2.3 What the V2 plan and backlog say

- XR-9, `ARCHEUS_V2_ASSISTANT_LAYER.md:459`: "telemetry off and verified" as a precondition for any third-party component or harness; OPEN (plan §33 Q19); options (a) uniform gate, (b) case by case (`:461-466`). PINNED.
- The phase gate row, `:725`: "before the first component adoption". PINNED.
- The Q19 text in the plan is not read in this run. INFERRED: it is the same question as XR-9.
- The pass method for PV-14 in the backlog is "network capture + configuration proof" (`:539`). PINNED.

### 2.4 The research evidence

- Telemetry on by default in X1, X2, X3, X11 (`2026-10-external-research.md:138-142`, SURVEY; `:304` row 6, "RD (XR-9)", "PV-14"). X1 also sends a version check and a device id derived from a hash of the MAC address and hostname (`:140`, SURVEY). X2 telemetry "sends scripts and stdout [S]" (`:141`, SURVEY). X3 has a telemetry opt-out (`:142`, SURVEY).
- The research says none of the researched projects is telemetry-free by construction except the speech candidates (`:266-267`, SURVEY).
- ADR-0035 (data handling) is the ADR the research cites for row 6 (`:304`). INFERRED: it does not say what a telemetry gate is; it was not read in this run.

### 2.5 Network and loopback (what a capture must allow)

- The HTTP server binds `127.0.0.1` only (`archeus/api/server.py:613`, cited from the PV-16 note and not re-read in this run: INFERRED). So loopback traffic is expected, and any other destination is a result.
- The PV-16 probe already names PV-14 as the capture method (`docs/research/2026-12-pv16-desktop-shell-probe-design-note.md:131`, `:164`, `:210`, PINNED). Until this note, that method was not defined anywhere. This note defines it (§4).

---

### 2.6 Parent environment (PINNED at archeus-int35 4b5e7003; Codex review finding 1)

- `claude_sessions/config.py:1164` (was :1092) (`account_env`) starts from `os.environ.copy()`, so every variable of the parent environment reaches a child that Archeus launches, credentials included. PINNED. The Codex review cited `config.py:904`; in that tree line 904 is a file-write helper, so the cite is corrected here.
- `claude_sessions/harnesses.py:125` (`env_pops` for Claude Code) removes only `ANTHROPIC_API_KEY`. PINNED.
- `claude_sessions/config.py:1733` (was :1624) (`provider_env`) sets `ANTHROPIC_AUTH_TOKEN` from the profile's `api_key`. PINNED.
- Consequence (INFERRED): a full dump of the launch environment for Q1 would copy credential values into a dated report (for example a parent `GITHUB_TOKEN`). Q1 therefore records an allowlist of telemetry switches only, and redacts credential values before anything is recorded (§3, §7).

## 3. What PV-14 must answer

Per adopted component, one dated report with these lines:

| Q | Question | Method | Pass line (PROPOSED) |
|---|---|---|---|
| Q1 | Is every telemetry switch the component documents set to off, in the exact configuration Archeus launches it with? | configuration proof: an allowlist of telemetry switches only (the documented switch names, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `CLAUDE_CODE_ENABLE_TELEMETRY` and `OTEL_*`), read from the launch environment and the config file and compared with the documented switch list. Credential values (keys, tokens, secrets) are redacted before anything is recorded (PROPOSED, §2.6) | every documented switch is off or absent; the allowlisted names and values are in the report; no credential value is in the report (PROPOSED) |
| Q2 | Does the component send no request outside loopback, in a full session? | network capture (§4 method) over a scripted session of at least 20 minutes that exercises start, one model call, one tool call and exit | zero destinations other than loopback and the model endpoint the owner configured; any other destination is a fail, not a warning |
| Q3 | Does the Archeus-side telemetry path stay off for that session? | `otel_env()` output is `{}` for the settings used (`config.py:1651` (was :1542)) | `{}`; no `OTEL_*` variable in the child's environment |
| Q4 | Does the proof still hold after the component is updated or re-pinned? | re-run Q1 to Q3 on each pin change | a new dated report per pin; an old report does not carry over |

Q2 is the only check that catches a switch the docs do not mention. Q1 and Q3 are cheap and catch configuration drift. Both are needed.

---

## 4. Options, with a recommendation

### Option A: documentation only (the component's docs say telemetry is off)

- Pros: no run, no capture.
- Cons: the docs are the claim under test. The research already found defaults that differ from the docs in X1 and X2 (SURVEY).
- Verdict: not sufficient. Rejected.

### Option B: configuration proof plus a timed network capture (recommended, PROPOSED)

- Q1 and Q3 from the launch environment and config files, with no code change.
- Q2 from a capture on the owner's machine: count outbound destinations per process over the scripted session (for example, process-level connection sampling every few seconds plus the OS firewall log, or an equivalent tool that names the process). The method is chosen by the owner's machine, and the report names the tool and version (INFERRED: which tools exist on the owner's machine is not checked here).
- Heavy-load rule first (global rules): check CPU, free RAM and GPU, one session at a time, time limit, PIDs recorded.
- Verdict: recommended. It is the only option that catches an undocumented destination.

### Option C: a proxy that records every request (mitmproxy-style)

- Pros: sees the destination and the payload size.
- Cons: a TLS interception step on the owner's machine. It adds a trust store change. Not needed for a destination check.
- Verdict: not recommended for PV-14. Revisit only if Q2 finds a destination whose purpose is unclear.

**Gate form (PROPOSED):** uniform (XR-9 option a). A component is adoptable only when its PV-14 report passes Q1 to Q3 for the pinned version. Case-by-case (option b) would make the gate inconsistent across the four named projects.

---

## 5. V1 seams (what the code and §13 say)

§13 (`ARCHEUS_V2_ASSISTANT_LAYER.md:734-`) has no telemetry row. The table below lists the code the proof touches. The rows marked NEW are not in §13; they would be added if this note's recommendation is taken.

| seam | V1 file:line | gated V2 phase | work or decision needed | owner decision |
|---|---|---|---|---|
| Archeus OTLP export is an opt-in switch in the launch environment | `claude_sessions/config.py:1632` (was :1523) (`otel_env`), `:284` (default off), `claude_sessions/launch.py:57` (merged) | V2-A4, V2-A5 (Q3) | Keep the default off. A proof run requires `otel_enabled` false, recorded in the report. The switch itself stays V1 behaviour | yes (§9 Q3) |
| Non-essential traffic is set on some launch paths and not on the interactive one | `claude_sessions/launch.py:113` (not set), `config.py:1734` (was :1625) (set in `provider_env`), `plan_execute.py:465` (set) | V2-A4, V2-A5 (Q1) | Name the launch path in each report. Decide whether the interactive path sets the flag, at the cost of feature-flag fetching the comment describes | yes (§9 Q2) |
| NEW: a telemetry row in §13 | `ARCHEUS_V2_ASSISTANT_LAYER.md` §13 (no row) | V2-A4, V2-A5 | Add a row pointing to this note and to XR-9, so the gate is visible in the seam table as well as the backlog | no (follows from XR-9) |
| NEW: the launch environment dump is not recorded anywhere | `claude_sessions/launch.py:49-57` (environment assembled; no record kept) | PV-14 Q1 | Q1 needs the allowlisted switch values as the child sees them. The probe reads only the §3 Q1 allowlist from the child process; a full dump is not taken, because the parent environment carries credentials (§2.6). No product change is proposed | no (probe method; allowlist rule PROPOSED) |

---

## 6. Failure modes

| id | failure | effect on the result | mitigation |
|---|---|---|---|
| F1 | The switch list is taken from the docs, not from the component's code | a switch the docs omit is missed | Q2 capture is the check; Q1 is only the documented list |
| F2 | The capture runs without a model call | a destination used only on a model call is missed | the scripted session includes one model call and one tool call (§3) |
| F3 | Loopback is counted as "no traffic" | a local server that forwards outside is missed | the capture records the owning process of each loopback connection, and any outbound connection from a child of that process counts |
| F4 | Pin changes after the report | a pass carries over to a version never checked | Q4: a new report per pin (§3) |
| F5 | The Archeus OTLP switch is on in the owner's settings during the run | a pass is a false pass or a false fail | Q3: `otel_env()` must be `{}` and the report records the settings value |
| F6 | The capture slows the owner's PC | a repeat of the lag the global rules forbid | heavy-load check before each run; one run at a time; time limit; PIDs recorded |
| F7 | The report names the machine or the user | personal data in a dated research file | the report names the machine class only, no hostname, no user name, no path under the user profile |
| F8 | A component's telemetry is sent over a channel the capture does not see (for example a named pipe or a shared-memory channel) | a false pass | out of scope for a network capture; the report says so, and the Q1 switch list is the only check for it. INFERRED: such channels are not checked by this method |
| F9 | A full environment dump records credential values inherited from the parent environment (§2.6) | a credential in a dated report, which is a leak and not only a false result | allowlist of telemetry switches only; credential values redacted before anything is recorded (PROPOSED) |

---

## 7. Test plan

Acceptance for each adopted component:
1. Q1: the documented switch list and the allowlisted switch values (no full environment dump, §2.6), both in the report, with every switch off or absent and no credential value recorded (PROPOSED).
2. Q2: one capture of at least 20 minutes, scripted session (start, model call, tool call, exit); zero destinations other than loopback and the configured model endpoint; the capturing tool and its version named.
3. Q3: `otel_env()` returns `{}` for the settings used; no `OTEL_*` in the child environment.
4. Launch path named: interactive, provider or plan executor (§2.2).
5. Pin recorded; Q4 re-run on each change.
6. Heavy-load check result recorded before the run (F6).

Carry-over tests (PROPOSED, not run here):
- A unit test that `otel_env()` returns `{}` when `otel_enabled` is false, and the existing `config.py` tests cover it if they do. INFERRED: the test file was not read.
- A test that `provider_env` and `plan_execute` both set the non-essential switch, and that the interactive path does not (a regression guard for the §2.2 split, so a change is a decision).

---

## 8. Conflicts with existing notes and records

1. **"Archeus sends none"** (`2026-10-external-research.md:304`, INFERRED in the research). True only with `otel_enabled` false (`config.py:291`). The research line should carry that condition.
2. **Interactive launch versus the other two paths** (`launch.py:113` against `config.py:1625` and `plan_execute.py:465`). The three paths do not share one traffic policy. This is a conflict between code paths, not between notes; this note names it and does not resolve it.
3. **PV-16 names a method that did not exist.** The PV-16 note says "PV-14 method" (`2026-12-pv16-desktop-shell-probe-design-note.md:131`, `:164`, `:210`). This note supplies it (§4 Option B).
4. **XR-9 status.** The V2 backlog says "blocked-decision" for PV-14 (`:539`) and "OPEN" for XR-9 (`:459`). The research says "RD" (`external-research.md:304`). They agree that the decision is open; the status words differ. The owner's answer to §9 Q5 is the decision that closes it.

---

## 9. Owner questions

Each has a recommendation. Nothing starts before the owner answers.

1. **Is a session launched by Archeus a component for this gate?** DECIDED 2026-12-02: yes, the harness counts as a component (matches the recommendation). Earlier text: Recommendation: yes. The harness (Claude Code) is the first component to be proven, because Archeus launches it on the owner's machine. Reason: §2.1 and §2.2.
2. **Interactive launch and the non-essential traffic switch.** DECIDED by the owner 2026-12-02: keep the interactive path as it is, and record the choice in each report (matches rec). Earlier text: Should the interactive path set `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, at the cost of feature-flag fetching (Remote Control, per `launch.py:113`)? Recommendation: keep the interactive path as it is, and record the choice in each report, because the cost is a product feature. Reason: §2.2; §8 item 2.
3. **The Archeus OTLP export.** DECIDED by the owner 2026-12-02: no: proof runs use otel_enabled false (matches rec). Earlier text: May a session with `otel_enabled` true ever be used as an adopted component's proof run? Recommendation: no. Proof runs use `otel_enabled` false. Reason: F5; `config.py:291`.
4. **Capture tool and machine.** DECIDED by the owner 2026-12-02: yes, on the owner machine, one session at a time, with the owner present; the report names the tool and its version (matches rec). Earlier text: May the probe run the network capture on the owner's own machine, under the heavy-load check, one session at a time? Recommendation: yes, after the owner is at the machine, and the report names the tool and its version. Reason: F6; §4 Option B.
5. **Gate form.** DECIDED 2026-12-02: uniform gate, XR-9 option (a) (matches the recommendation). Earlier text: Uniform gate (XR-9 option a) or case by case (option b)? Recommendation: uniform (a). Reason: §4 gate form; four named projects would otherwise get four rules.
6. **Re-verification.** DECIDED by the owner 2026-12-02: yes, re-run the proof on each pin change (matches rec). Earlier text: Re-run the proof on each pin change (Q4)? Recommendation: yes. Reason: F4.
7. **Where the report lives.** DECIDED by the owner 2026-12-02: docs/research/, dated, machine class only, no user-profile path (matches rec). Earlier text: `docs/research/`, dated, with machine class only and no path under the user profile? Recommendation: yes. Reason: F7; the project rule that research goes in `docs/research/`.

---

## 10. Sources

- Read in this run, at `ba10c79a`: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` (§4 XR-9 `:459-470`, §5 PV-14 `:539`, §2 V2-A4 and V2-A5 backlog `:238`, `:262`, `:257`, `:282`, §10 dependency graph `:691-692`, §13 `:734-`), `claude_sessions/config.py` (`:284`, `:1335-1365`, `:1389`, `:1418-1423`), `claude_sessions/launch.py` (`:38-60`, `:93`), `claude_sessions/plan_execute.py` (`:436-442`), `claude_sessions/gui.py` (`:382-384`), `docs/research/2026-12-pv16-desktop-shell-probe-design-note.md` (cited lines), `docs/research/2026-10-external-research.md` (grep hits `:138-142`, `:266-267`, `:304`).
- Codex review of PV-14 (`.collab/reviews`, finding 1): the parent-environment cites were checked at archeus-int35 4b5e7003 in this round; the review's line numbers are corrected in §2.6.
- Grep only, not read in full: `docs/research/2026-10-external-research.md` table rows.
- Not read in this run: ADR-0035, the plan §33 Q19 text, the threat model draft's telemetry rows, the existing `config.py` tests, the Claude Code and component documentation for their telemetry switches. Every claim that depends on them is INFERRED or SURVEY.
- No web access in this run.
