# V2 notes consistency audit, round 78 (card fyq1421, phase A1)

Status: research note, docs only. No product code, no test changed, no test run, no network. Edits are number re-anchors only (15 cite numbers on 4 lines, 3 notes); each carries a `was :N` annotation. No claim was reworded and no STALE marker was needed (no GONE cite lacked one). Contradictions are listed in section 4 and not edited.

## 1. Base and scope

Base: `05763c92` (staging head), worktree `D:/archeus-worktrees/pv20-fyq1421`, branch `pv20-fyq1421`. HEAD checked as `05763c92` before editing (not stale). Round 77 ran at `72cc936e`.

Notes in scope (9): every `docs/research/*.md` touched by `git log --name-only fcaca772..05763c92 -- docs/research docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`. All 9 are V2 notes (`2026-12-pv*` or `2026-12-v2-*`). `ARCHEUS_V2_ASSISTANT_LAYER.md` is not touched in the range.

- `2026-12-pv24-claim-lock-board-design-note.md`
- `2026-12-v2-a1-endpoint-latency-design.md`
- `2026-12-v2-hung-executor-stall-note.md` (fyq1404)
- `2026-12-v2-licence-register.md` (no code cite in range)
- `2026-12-v2-notes-consistency-r77.md`
- `2026-12-v2-notes-weak-cites-r73.md`
- `2026-12-v2-owner-decisions-index.md`
- `2026-12-v2-owner-paste-pack.md`
- `2026-12-v2-wake-word-detector-licence-scan.md` (no code cite in range; the one `.py` name at :166 is an upstream example file, not a repo cite)

Not in the git-log scope: `2026-12-pv12-own-call-retry-evidence-note.md` (holds the idle-timeout text but was not touched in the range), so its cites were not checked.

Code that moved in the range (`git diff --stat fcaca772 05763c92`, 23 files, code only): `archeus/core/execution/output.py`, `archeus/infra/db/__init__.py`, `claude_sessions/{config,connections,diffview,gateway,gui_api,jsonstore,mcp,memory,recall,ui}.py`, `claude_sessions/web/app.js`, plus tests and `tools/mutate_p1{5,6}.py`. Against the r77 base (`72cc936e..05763c92`, 33 files) the same 13 code files changed (the 23-file list above includes them all, plus tests and `tools/mutate_*`). The cited files `auth.py`, `routes.py`, `manager.py`, `engine.py`, `executions.py`, `work.py`, `sessions.py`, `validate.py`, `consumers.py`, `attention.py`, `world.py`, `verification.py`, `authorization.py`, `lifecycle.py`, `entities.py` and `tools/v2_research/a0a_bench.py` did not change, so the r77 verdicts for them still hold.

Cites into the moved code, in scope: `config.py:181` and `recall.py:309`, `:538`, `:553` (owner index and paste pack, section 3); `gateway.py:687-691` (held); `memory.py`, `gui_api.py`, `output.py` and `recall.py` (r73 record rows only, section 5).

Method: `tools/v2_research/cite_check.py` run as is (`py -3`, rc 0, reads only), over the 9 notes, before and after the edits. Each MOVED, GONE and REANCHORED row was classified: record (a "MOVED:" or "was" phrase, a dated "Corrected" line, a STALE marker, or quoted old text), held (cite right; the tool flags a def that moved or an identifier picked from the line), re-anchored, or GONE with a marker. Cites added to the notes in the range (`git diff -U0 fcaca772 05763c92`) were opened in the code at HEAD, as were body cites into the moved files and every body cite the tool flagged MOVED or GONE. The code was read with a small script (`show.py`, scratchpad) and `sed`.

## 2. Counts

Same 9 files, same tool, before and after the edits.

| class | before edit (1565 rows) | after edit (1565 rows) |
|---|---|---|
| total rows | 1565 | 1565 |
| checked (not dated echo) | 1323 | 1323 |
| OK | 309 | 308 |
| REANCHORED (dated paragraph, new anchor OK) | 0 | 0 |
| MOVED | 52 | 52 |
| GONE | 6 | 6 |
| WEAK | 956 | 957 |
| UNRESOLVED | 242 | 242 |

The one OK row that became WEAK is `owner-decisions-index:666` `recall.py:553`, re-anchored to `:545`; the new cite has no identifier, so the tool reports WEAK. The 52 MOVED rows did not change because none of the edited cites was flagged MOVED by the tool (section 6, item 1). Of the 52 MOVED rows: 45 are records (pv24 23, r77 5, r73 17), 7 are held (pv24:61, :92, :96, :251, :262, hung:11, hung:12). GONE rows: 6: `pv24:146` and `:171` carry their STALE markers (kept); r77:65, :66 (two rows) and :67 are records of those cites.

## 3. Re-anchored, stale, held

Re-anchored (15 cite numbers on 4 lines, 3 notes; each new span opened in the code at HEAD):

1. `pv24:92` (Event consumers): effect record `consumers.py:86` to `:88` (`db.writer.execute(_record_effect, ...)` at :88; `:86` is `finally:`), and cursor advance `:88` to `:90` (`db.writer.execute(_advance, ...)` at :90). The handler call `consumers.py:83` holds.
2. `pv24:96` (Attention): `attention()` `attention.py:61-115` to `:73-129` (`def attention` at :73; `return` at :129; `:61` is in `_project`). Sub-ranges: PENDING Approval `:64-70` to `:76-82` (`for r in rows.where(... 'PENDING')` at :76); Verification `:71-80` to `:83-92` (AWAITING_HUMAN / ERROR loop, `holds_mission` check at :86); planning question `:81-88` to `:94-102` (Mission loop at :94, `planning_blocked` branch at :99-102); no-resource route `:89-96` to `:103-110` (`_no_resource` at :104); order `:113-114` to `:127-128` (`items.sort` at :128, `order` at :127). Kinds at `attention.py:19` held.
3. `owner-decisions-index:666` (Q60): `claude_sessions/recall.py:309` to `:314` (`if used + cost > budget_tokens:`, the fit test; the cite appears twice in the row, once as the fit loop and once as "checked"); `claude_sessions/recall.py:553` (was `:553`, and `:538` at d3c3aaac) to `:545` (`def retrieve(..., budget_tokens=600, ...)`; `:553` is the `isinstance` guard); `claude_sessions/config.py:181` to `:194` (`'memory_budget': 600`, `config.py:181` is now `brand_sweep`).
4. `owner-paste-pack:295` (Q60 restatement): `claude_sessions/recall.py:309` to `:314`; `:538` to `:545`; `claude_sessions/config.py:181` to `:194`.

Stale (GONE, numbers kept): no new STALE marker. The six GONE rows are `pv24:146` (`consumers.py:81-88`, marker from b07c4011, still right: `:83` handler, `:88` record), `pv24:171` (`lifecycle.py:94-115`, marker from b07c4011, still right: `lifecycle.py:94` is `fire`; `Engine._admit` at `engine.py:293`), and r77 rows 65, 66, 67 (records of those cites and of `chat-confirm:83`).

Held (flagged by the tool; cite right at HEAD; not edited):

- `pv24:61` `validate.py:235-237`: line 237 holds the cycle message, inside `problems` (def :178).
- `pv24:92` `consumers.py:83`: `result = handler(event)` at 83, inside `deliver` (def :51).
- `pv24:96` `attention.py:19`: `KINDS = (...)` at 19.
- `pv24:251` `engine.py:275-276`: `if t.state == 'READY' and self._admit(m, t):` and `return self._start(m, t)` at 275-276, in `_execute` (def :257).
- `pv24:262` `manager.py:695`: `self._do(X.lost, ...)` at 695 inside `_watch` (def :668); state test at :682; grace at :684-686; `executions.py:680` (`def lost`), `:685` (`RUNNING: heartbeat_missing`), `:690` (`reconciled_kill`), `:691` (`charged: True`) hold.
- `hung:11` `manager.py:685-686`: the grace read at :686 (`lost_after` / `start_timeout`); `manager.py:152`, `:162`, `:163` hold; `engine.py:110-115` builds the manager.
- `hung:12` `entities.py:1188`: `class Execution(Entity):` at 1188.

Re-checked at HEAD, held (cites added in the range or into moved files; no edit):

- `pv24:137`: `runtime.py:309` (`if not self.manager.tick():`), `:311` (`_stop.wait(self.EXEC_S)`), `:274` (`EXEC_S = 0.05`); `manager.py:268` (`return self._watch(...)` in `_step`, def :259); `:680` (`adapter.status`); `:698` (`_collect`, def :872); `:872`; `:1100` (`def boot`); `:1142-1144` (`unended is None` return); `:1214-1216` (`adapter is None` return in `_reconcile_one`, def :1198); `manager.py:668` and `:686` (`_watch`); `manager.py:162-163` (stores).
- `pv24:146`, `:171`: `work.py:310` (`def ready_tasks`), `:316` (PENDING filter), `engine.py:270`, `:272`, `:275-276`; `work.py:328` (`dispatch_task`), `:336` (Task load), `:338-349` (mission, plan and authorisation checks); `world.py:291` (`sweep_inspections`, `archeus/core/application/world.py`); `verification.py:474` (`sweep`); `authorization.py:986` (`expire_due`); `engine.py:293` (`_admit`).
- `pv24:136` `sessions.py:222-234` (`claim_launch`; `launch_seq` test at :230), as the r77 correction says.
- `owner-decisions-index:157` and the r77 correction rows: `routes.py:275` (`def pair_start`), `:281` (default scopes), `:288-289` (refuses scope outside `PAIR_SCOPES`), `archeus/api/auth.py:38` (`PAIR_SCOPES`); `auth.py:37-38` (`PAIR_TTL_S`, `PAIR_SCOPES`), `:43-44` (`CSP`), `:104-107` (`attest_user`, `return USER`) hold.
- `a1-endpoint-latency-design` and the r77 correction: `tools/v2_research/a0a_bench.py:501` (`def endpoint_row`), `:528` (`stream_t0`), `:534`, `:547-551` (`final_text_s`, `return rec`), `:587` (`def run_endpoint`), `:596` (`endpoint_row` call) hold.
- `owner-decisions-index:666` `recall.py:553` before the re-anchor (`isinstance` guard) and `gateway.py:687-691` (`owner-decisions-index:672`, `owner-paste-pack:296`): the `except` path with the error event (:688-692) and the `message_stop` comment at :690 hold.

Record cites, not edited (section 4 lists the ones that now contradict HEAD): pv24:12, :14, :16, :17, :20, :28 (the "MOVED:" and OK-list lines), pv24:137 (the "was :1087-1088" phrase), pv24:173 (the dated "Corrected" line), `owner-decisions-index:5` (the "MOVED:" record), r76 lines, r77 lines 52-116, r73 rows 40-618. The r73 rows cite `memory.py`, `recall.py`, `gui_api.py`, `output.py` at base `4292ed1f`; those files changed in the range, so the r73 numbers are records of that base and were not re-verified.

## 4. Claims the code contradicts (listed, not edited)

1. `pv24:137` (carried, r77 item 6, still open): "`lost_after` and `start_timeout` are stored but not read in `manager.py` (not found: any read of them)". The reads are at `manager.py:686`, inside `_watch` (def `:668`: `self.start_timeout if e.state == 'STARTING' else self.lost_after`); both are stored at `:162-163`. Re-checked at HEAD; the r77 dated line at `:137` already gives the reads; the body sentence was not edited.
2. `owner-decisions-index:5` (MOVED record, not edited): "`claude_sessions/recall.py:538` ... is now `:544`" (HEAD: `def retrieve` at `:545`), and "`config.py:181` (`'memory_budget': 600`) is unchanged" (HEAD: `:194`; `:181` is `brand_sweep`). The record is out of date for `recall.py` and `config.py`; the same numbers were re-anchored in section 3 (items 3 and 4).
3. `pv24:20` (MOVED record, not edited): "`manager.py:122` (`lost_after`) to the parameter at `:127`, stored at `:138`". HEAD: the parameter is at `:152` (`lost_after=90.0,`), stored at `:163`. `:122` is now `_readable_pid`. Record drift since the base the record was written against.

Carried items from r77 section 4, checked at HEAD and still correct as corrected: items 1 (`pv24:251`, r74 line), 2 (`owner-decisions-index:153`), 3 (`pv24:171`), 4 (`pv24:136`), 5 (`a1-endpoint-latency-design:50` and `:131`, `endpoint_row`). No new body-claim contradiction was found in the cited code.

## 5. Not checked

- The 956 WEAK and 242 UNRESOLVED rows of the nine notes, except the cites named in sections 3 and 4. Most UNRESOLVED rows are `.collab/runs/*` cites (outside the worktree; not read from `D:\Archeus`, to keep that tree untouched) and partial paths.
- Body cites the tool passed as OK or WEAK that were neither added in the range nor into a moved file, for example `pv24:61` `validate.py:50-76` and `:79-93`, `pv24:92` `intent.py:89` and `automations.py:283`, `pv24:79`, `:88`, `:89`, `:150` (`writer.py` lines), `owner-decisions-index:436` (`gui.py:28`), `:770-775` (`routes.py:884`, `:885-889`), `hung` rows other than 11 and 12. Their line numbers were not re-opened.
- The r73 record rows (`memory.py`, `recall.py`, `gui_api.py`, `output.py`, `agents.py`, `loops.py`, `worklog.py`, `assemble.py`, `lessons.py`, `main.py`, `recall_hook.py`) and the r76 and r77 record rows: records, not re-verified at HEAD.
- Docs cites, not code: `docs/architecture/state-machines.md:407`-`408` (owner index 2.52 rows and paste pack), `ARCHEUS_V2_ASSISTANT_LAYER.md:385`, `:486`, `:492`, `docs/research/...` pointers.
- The `.collab/runs/owner-questions-r55.md` cites in section 2.52 (Q142, Q143, Q144) and the `owner-answers-r52` and `r59` cites: outside the worktree, not read.
- The idle-timeout prior art in `2026-12-pv12-own-call-retry-evidence-note.md` (not in the git-log scope, section 1).
- Licence register rows 54-66 and the wake-word licence scan: no code cite in the range; their source citations are web and upstream repository references, not checked (no network).

## 6. Tool findings for the tool owner

1. A cite with no identifier is WEAK even when its line is wrong. `pv24:92` `:86` and `:88` (effect and cursor) are WEAK and wrong at HEAD; the re-anchored `recall.py:314`, `:545` and `config.py:194` in owner index 666 and paste pack 295 are WEAK with no signal, though read and correct. Same class as r77 section 6 item 4.
2. A span that starts inside another def is OK by identifier. `pv24:96` `attention.py:61-115` was reported OK with identifier `attention` (def at :73; the span starts in `_project`), and its sub-range cites were wrong. Same class as r77 section 6 item 3.
3. The identifier is taken from the sentence, not the cite. `pv24:92` `consumers.py:83` reports MOVED to `deliver` (def :51) and `pv24:96` `attention.py:19` reports MOVED to `attention` (def :73); both cites are right. Same class as r77 section 6 item 2.
4. Records with a "MOVED:" phrase are counted as MOVED rows (section 2). The tool does not separate them from body cites.

Tool not changed (the card said no tool edit).

## 7. Denials

None.
