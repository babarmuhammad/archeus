# V2 seam audit: section 13 rows against checkout pv20-int36

Scope: docs-only audit, read-only on the repo. No production code, no test runs, no network, no account homes opened.
Checkout: branch `pv20-int36` at base `7ede114c`, read through the `pv20-fyq552` worktree (same commit). The first pass read `d78cb741`; its line cites drifted and are corrected below.
All paths below are relative to the checkout root. Every cite in this file was re-read at `7ede114c`.

## 0. Source gap (read first)

- **Section 13 is not in the checkout.** `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` ends at section 12 (686 lines).
- The section exists in commit `77c84b83` ("V2 plan: add section 13 listing V1 seams that gate V2 phases"). That commit is **not reachable from pv20-int36** (checked at `7ede114c`). It sits on branches such as `push-v2doc-b`, `v2fix-f` and `v2note-aa` to `v2note-ap`.
- The 22 rows below were read from that commit (`git show 77c84b83:docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`, lines 734-772). Each row was then checked against the int36 code. The table has no ids, so rows are numbered S1 to S22 in table order.
- Five source notes that section 13 cites are absent from int36 `docs/research/`: `2026-12-pv3-message-modality-design-note.md`, `2026-12-pv13-windows-sandbox-study.md`, `2026-12-v2-adr-amendment-proposals.md`, `2026-12-v2-speech-threat-model-draft.md`, `2026-12-pv28-mission-cards-design-note.md`. Those rows were checked against code only, not against the note text.
- Section 13 says it was checked against commit `7ce296cd`. int36 is at `7ede114c`, so most line cites have drifted. Verdicts judge whether the seam exists. Drifted cites are listed in section 3.
- The "pin" column names the test in `tests/v1/unit/test_v2_seams_pin.py` that pins each row (17 tests; green per the test author, not re-run for this audit). A row marked `none` has no pin.

## 1. Verdict table

Counts: EXISTS 17, MISSING 3, WRONG 2, UNSURE 0.

| row | claim (short) | verdict | evidence | pin |
|---|---|---|---|---|
| S1 | Attention items have no id and no version | EXISTS | `archeus/core/application/attention.py:53-58` (`_item`) returns `kind`, `ref{kind,id}`, `state`, `reason_code`, `reason`, `mission_id`, `project_id`, `since`. No own `id` or `version` key. | test_s01_attention_item_has_ref_and_no_own_id_or_version |
| S2 | Reconnect replays events after cursor; Attention replay not confirmed | EXISTS (question answered by code) | `archeus/api/sse.py:5-6` (identities only; replay is `seq > cursor`); `archeus/api/sse.py:149-151` (`_page` reads `outbox.events_after`). Attention does read the outbox: it imports `outbox` (`archeus/core/application/attention.py:13`) and decodes the events of a mission timeline (`attention.py:161`). It has no `events_after` and takes no cursor, so it has no cursor replay. Reconnect replay is the `sse.py` path only. Client re-query after reconnect is client behaviour, not checked here. | test_s02_reconnect_replay_is_events_after_cursor_and_attention_is_off_it |
| S3 | `Message` has no modality and no engine fields | EXISTS | `archeus/core/domain/entities.py:698-714` (fields: id, conversation_id, author, text, in_reply_to, cards, links, intent_id, principal_id). grep `modality\|voice\|stt_` in `archeus/**/*.py`: nothing. | test_s03_message_entity_has_the_fields_v2_extends |
| S4 | `Device` has no input kind; credential read returns only `device_origin` | EXISTS | `archeus/core/domain/entities.py:297-323` (`Device`; no input field; `origin` at `:318`). `archeus/core/application/queries.py:159-172` (`credential` returns `device_state` and `device_origin` at `:171`; no input). | test_s04_device_origin_is_the_registration_path_with_local_default (partial: the credential key is not pinned) |
| S5 | `POST_MESSAGE` is a closed schema; no `voice` block | EXISTS | `archeus/api/schemas.py:1116-1128` (keys: text, in_reply_to, decision, confirm, step_up, idempotency_key; no voice). `archeus/core/domain/shapes.py:69-72` refuses unknown fields unless the schema is `open`. The `Message` response schema is open at `archeus/api/schemas.py:806`. | test_s05_post_message_refuses_an_unknown_voice_block |
| S6 | Local token holds every scope and is a plaintext file | EXISTS | `archeus/api/auth.py:25-27` (`SCOPES`; `LOCAL_SCOPES = SCOPES`). `archeus/core/runtime.py:603-605` registers the local device with `LOCAL_SCOPES`. `archeus/api/auth.py:10` names `run/local-token`. `archeus/infra/discovery.py:231-240` writes it with mode 0600 (no effect on Windows; the token is still plain text on disk). | test_s06_local_token_holds_every_scope |
| S7 | Mission verbs from a message act at once, with no modality check | EXISTS | `archeus/core/missions/intent.py:123-130` (`grammar.resolve`, then `apply_control`). `archeus/core/application/conversation.py:227-293` (`apply_control`; pause/resume/cancel at `:246-248`; use/dont_use at `:249-255`; `stop_running` at `:262`). No modality check: grep finds no modality or voice term in `archeus/**/*.py`. | test_s07_apply_control_acts_on_a_verb_and_message_id_with_no_modality |
| S8 | Decision and confirm paths take the verb from text, with no voice refusal | EXISTS | `archeus/core/application/conversation.py:132-146` (`decide_by_message`; verb parsed at `:138-139`; `decision=p.verb` at `:145`). `archeus/core/application/conversation.py:294-318` (`confirm_by_message`; verb check at `:301`; pause at `:315`; cancel at `:316`). No modality refusal. | test_s08_decide_and_confirm_take_the_verb_from_the_message_path |
| S9 | Route dispatch decides which path a message takes | EXISTS | `archeus/api/routes.py:871-899` (`post_message`; confirm branch `:879-883`; decision branch `:888-899`, with the `approve` scope check at `:888-889`). | test_s09_route_dispatch_picks_decision_confirm_or_plain_path |
| S10 | Grammar maps bare `stop` to cancel or stop_running | EXISTS | `archeus/core/application/grammar.py:152-163` (stop mapping; `stop_running` or `cancel` at `:162`). The cited `:142-153` now holds the estop, all-verbs and reprioritise branches (`:140-151`). | test_s10_bare_stop_parses_to_the_stop_verb_partial (partial: the stop_running-or-cancel split is not pinned) |
| S11 | ADR-0050 section 4 says a spoken "stop" goes through the grammar | EXISTS | `docs/architecture/decisions/ADR-0050.md:41-43` (text matches). | test_s11_adr_0050_says_a_spoken_stop_goes_through_the_grammar |
| S12 | ADR-0050 section 2 and ADR-0042 section 7 say "by voice alone" | EXISTS | `docs/architecture/decisions/ADR-0050.md:32` ("never accepted by voice alone"); `docs/architecture/decisions/ADR-0042.md:57-58` (text matches). | test_s12_adr_0050_and_0042_say_never_accepted_by_voice_alone |
| S13 | CSP `script-src 'self'` blocks WASM VAD | EXISTS | `archeus/api/auth.py:41-42`: `script-src 'self'`, with no `'wasm-unsafe-eval'`. This is the directive that would block WASM compile in the SPA. | test_s13_csp_script_src_is_self_with_no_wasm_eval |
| S14 | `Task` has no issued base revision | MISSING | `archeus/core/domain/entities.py:1040-1088` (`Task` fields; no base field; the class runs to `:1120`). The only `base_revision` in entities is on `Verification` (`:1347`, `:1360`). `Execution.seed_revision` exists at `entities.py:1197` (class `Execution` at `:1121`). `archeus/core/application/work.py:324-378` (`dispatch_task`) has no STALE compare. The seed compare at `archeus/core/application/executions.py:286-291` is for a later process of an execution (`process_seq >= 1`), not for issue. | none |
| S15 | `Task` has no claim and no lease | MISSING | `archeus/core/domain/entities.py:1040-1088`: no `claimed_by`, `claimed_at` or lease field. The claim-like names in entities are `launch_claimed_seq` on `Session` (class at `:1238`; `:1251`, `:1280-1282`, `:1294`) and a comment at `:2088`. None is on `Task`. | none |
| S16 | `Task` has no `verify_command` or `review_gate` | MISSING | grep `verify_command\|review_gate` in `archeus/**/*.py`: nothing. `Task` fields at `archeus/core/domain/entities.py:1040-1088`. | none |
| S17 | Empty `touches` is skipped by serialise and not checked by `problems` | EXISTS | `archeus/core/planning/validate.py:151-152` (`serialise` reads `touches` with `.get`; overlap check). `archeus/core/planning/validate.py:178` onward (`problems`): no read of `touches` in the function (the only other `touches` hits are in the serialise block and the module docstring). | test_s17_empty_touches_adds_no_edge_and_problems_does_not_read_it |
| S18 | Task states have no A2A names for PAUSED and SKIPPED; no REJECTED state | EXISTS | `archeus/core/domain/states.py:133-160` (task machine: PAUSED at `:144-145`; SKIPPED at `:136` and `:160`; BLOCKED at `:139`, `:143`, `:149`, `:153`; no REJECTED). grep `a2a` in `archeus/**/*.py`: nothing, so no mapping exists in code. | test_s18_task_machine_has_paused_and_skipped_but_no_rejected |
| S19 | Attention has no card reason codes, and its kinds are fixed | EXISTS | `archeus/core/application/attention.py:19` (`KINDS`, fixed tuple including `mission`). grep `card_stale\|card_merge_conflict\|card_needs_review` in `archeus/` and `clients/`: nothing. | test_s19_attention_kinds_are_a_fixed_tuple_that_includes_mission |
| S20 | No named-pipe broker in isolation code; PV-20 builds the pipe | WRONG | `archeus/node/isolation.py` has no named pipe (`CAPABILITIES = ()` at `:40`; `PRODUCTION_DISPATCH_ENABLED = False` at `:56`). But the broker exists: `archeus/node/broker.py:1-14` (PV-20 Core-side provider broker; its diagram at `:4` names the pipe, with the transport injected). `archeus/node/broker_listener.py:1-3` says an MXC loopback listener is used "in place of the named pipe and the execution-local bridge". `docs/architecture/pv20-execution-isolation-design.md:50` (B10: one attested loopback listener per grant, built behind fakes, native run not done). grep `CreateNamedPipe\|NamedPipe(` in `archeus/**/*.py`: nothing. `ADR-0053.md` has no pipe text. The premise "the pipe is not in the code, so PV-20 builds it" is stale: the transport decision moved to the loopback listener. | none |
| S21 | Claude CLI takes a URL, not a pipe (probe P6 not run) | WRONG | Cite `ADR-0053.md:120-126` is R4b (confined verification identity), not R3. R3 is at `docs/architecture/decisions/ADR-0053.md:159-166`, its condition at `:439` and `:448`. The URL path is already in code: `archeus/harnesses/base.py:142` sets `ANTHROPIC_BASE_URL` to a loopback `http://127.0.0.1:<port>`. `docs/providers.md:148` is an unrelated heading; the `ANTHROPIC_BASE_URL` text is at `:153`. No P6 run record in int36 (its cited note is missing; grep `P6` in `docs/` gives only generic hits). Conflict: `pv20-execution-isolation-design.md:921` says "R3-B approved as the target"; `ADR-0053.md:439` says "R3 remains conditional". | none |
| S22 | Default ACLs on user and tool paths are unverified; broad principals | EXISTS | `archeus/node/isolation.py:213-216` (`BROAD_PRINCIPALS`, including `S-1-15-2-1` ALL APPLICATION PACKAGES); `archeus/node/isolation.py:2066` (`broad_writer`). Probe P1 (read-only ACL dump): no run record in int36; not verifiable here. Cites `:191-195` and `:1766` are drifted. | test_s22_broad_principals_include_all_application_packages |

## 2. Seams a V2 phase text needs that no row names

- **U1. Browser and desktop action classes and capability words are absent.** V2-A4 needs "its policy action class (default ASK)" for the browser word. V2-A5 needs a desktop capability word and action class. `archeus/core/domain/actions.py:15-18` (`ACTION_CLASSES`: read, web, write_repo, exec, git_commit, git_push, deploy, external_comm, destructive, spend, personal_data, install, credential) has neither. `archeus/core/domain/entities.py:1007` (`CAPABILITIES`: code_edit, shell, web, long_context, vision) has neither. `archeus/node/isolation.py:40` has `CAPABILITIES = ()`.
- **U2. Paired devices get `approve` by default.** V2-A1 says a voice device may not hold `approve` or `admin`. Row S4 proposes `Device.input`, but no row covers the pairing path. `archeus/api/auth.py:36` (`PAIR_SCOPES = ('observe', 'control', 'approve')`); `archeus/api/routes.py:278` (the default: `auth.PAIR_SCOPES` when the request names no scopes); `archeus/api/routes.py:285` (any scope outside `PAIR_SCOPES` is refused; the requester's own scopes bound the rest at `:282-284`). A voice-input device paired through this path would hold `approve` unless Core refuses it.
- **U3. ADR-0037 is still PROPOSED.** V2-A4 and V2-A5 need ADR-0037 implemented (P22). `docs/architecture/decisions/ADR-0037.md:3` says "Status: PROPOSED". Section 12 already lists the approval, so this is a cross-reference, not a new code seam.
- **Checked, no seam:** V2-A3a's tray reads `/v1/status`, which exists at `archeus/api/routes.py:1197` with `observe` scope. V2-A2 and V2-A3b opt-out and interruption are client-side; no Core seam found. ADR-0050 section 9 (provenance) exists at `docs/architecture/decisions/ADR-0050.md:62`.

## 3. Rows needing a document correction

### 3a. Rows whose claim is wrong or stale (proposed replacement text)

- **S20.** Replace the row text with: "No provider transport runs on a named pipe. Core has a provider broker (`archeus/node/broker.py`) and one MXC loopback listener per grant (`archeus/node/broker_listener.py`; PV-20 B10, built behind fakes, native run not done). The named-pipe design was replaced by the loopback listener. PV-20 must pass the native listener run before V2-A4 or V2-A5 relies on it. Blocks V2: A4, A5."
- **S21.** Replace the row text with: "The Claude CLI reaches its provider through a loopback base URL (`archeus/harnesses/base.py:142`). Whether the CLI runs through the Core broker with no credential and no loopback listener is not yet probed (P6, not run). If it fails, R3-A needs a separate owner decision (`ADR-0053.md:159-166`). Cite the R3 decision at `ADR-0053.md:159-166`, not `:120-126`."
- **S2 (downstream).** The Attention claim "not on the outbox replay path" is wrong and is removed from the S2 evidence above. Attention reads outbox rows for the mission timeline. What it lacks is a cursor replay. Question 6 in section 4 is reworded to match.

### 3b. Rows that are correct but whose cites drifted (int36 cites)

| row | row cite | int36 cite |
|---|---|---|
| S2 | api-and-realtime.md:199-200; sse.py:144-152 | api-and-realtime.md:198; sse.py:149-151 |
| S3 | entities.py:587-603; `_check` :604 | entities.py:698-714; `_check` :716 |
| S4 | entities.py:203, :222; queries.py:135-147 | entities.py:297, :318; queries.py:159-172 (device_origin at :171) |
| S5 | schemas.py:1090-1101; shapes.py:57-59; schemas.py:785-794 | schemas.py:1116-1128; shapes.py:69-72; schemas.py:806 |
| S6 | auth.py:26; runtime.py:564-566 | auth.py:27; runtime.py:603-605 (launch use at :750) |
| S7 | core/missions/intent.py:107-125 (resolve :113, apply_control :119); conversation.py:213-233 (pause/resume/cancel :232; pause_all :253; reprioritise :258) | intent.py:123-130 (resolve :123, apply_control :129); conversation.py:227-293 (:246-248; pause_all :267; reprioritise :272) |
| S8 | conversation.py:125-151 (decision :138); :280-307 (verb :287; pause :301; cancel :302) | conversation.py:132-146 (decision :145); :294-318 (verb :301; pause :315; cancel :316) |
| S9 | routes.py:792-822 (confirm :800-804; approve :809-810) | routes.py:871-899 (confirm :879-883; approve :888-889) |
| S10 | grammar.py:142-153 (stop; cancel/stop_running :152) | grammar.py:152-163 (stop_running at :162) |
| S13 | auth.py:40 | auth.py:41 |
| S14 | entities.py:891-938; Execution.seed_revision :1030; work.py:318 | entities.py:1040-1088; Execution.seed_revision :1197; work.py:324-378 |
| S15, S16 | entities.py:891-938 | entities.py:1040-1088 |
| S17 | validate.py:129-130 (serialise); :156 (problems) | validate.py:151-152 (serialise); problems starts at :178 |
| S20 | isolation.py:70, :74, :86, :2073 | isolation.py:40, :56 |
| S21 | ADR-0053.md:120-126; providers.md:148 | ADR-0053.md:159-166; providers.md:153 |
| S22 | isolation.py:191-195; :1766 | isolation.py:213-216; :2066 |
| U2 | routes.py:275; routes.py:282 | routes.py:278; routes.py:285 |
| tray check (section 2) | routes.py:1193 (`/v1/status`) | routes.py:1196 |

### 3c. Source-level correction

- Add section 13 to the branch that owns the V2 doc. Replacement sentence: "Section 13 (V1 seams that gate V2 phases) is taken from commit `77c84b83` and its cites are re-checked against the branch tip."
- The five missing research notes (section 0) must be present on the same branch, or the row cites must point to the branch that holds them.

## 4. Questions for the owner

1. **Which branch owns section 13?** It exists only on the `v2note-*` and `push-v2doc-*` branches. Recommendation: cherry-pick `77c84b83` onto `pv20-int36`, then apply sections 3a and 3b, so the table and the checkout agree.
2. **Provider transport: named pipe or MXC loopback listener?** Recommendation: accept the loopback listener (PV-20 B10, `archeus/node/broker_listener.py`) as the provider transport. Close the named-pipe row (S20) and write the decision into `ADR-0053.md`, which has no pipe text today.
3. **Is R3-B approved or conditional?** `pv20-execution-isolation-design.md:921` says "approved as the target"; `ADR-0053.md:439` says "conditional". Recommendation: treat R3-B as the target only, keep R3 conditional until the P6 probe runs, and record that in `ADR-0053.md`.
4. **Should paired voice devices be refused `approve`?** `archeus/api/auth.py:36` and `archeus/api/routes.py:278` give paired devices `approve` by default (U2). Recommendation: Core refuses `approve` and `admin` for any device whose input is voice, at pairing time. Add this as a new row, and link it to S4.
5. **When are the browser and desktop action classes added?** (U1). Recommendation: add them when the A4 and A5 capability ADRs are accepted, not now. Add them to the seam table at that point.
6. **Attention on reconnect (S2).** Attention reads outbox rows (its mission timeline) but has no cursor replay, and no reconnect path runs through it. Recommendation: record as decided that Attention items are not replayed, and clients re-query on reconnect. No Core change is needed. Close the "confirm" question.
7. **Probes P1 (read-only ACL dump) and P6 (CLI through broker).** Neither has a run record in int36. Recommendation: run P1 before PV-20 design sign-off and P6 after the native listener run. Both are probes, not production work, but each still needs the owner's go-ahead and the usual load check before running.
8. **Missing research notes (section 0).** Recommendation: bring the five notes onto the branch, or point the rows at the branch that holds them, before the table is accepted.
