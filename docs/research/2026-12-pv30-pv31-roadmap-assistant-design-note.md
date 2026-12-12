# PV-30 and PV-31 design note: roadmap MCP tools and the assistant that explains the roadmap

Date: 2026-12-12. Status: DESIGN (read-only research; no code, no tests, no commit, no network). Staging HEAD read: fa874695f. Rows: `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md:513` (PV-30) and `:514` (PV-31). Every `file:line` below was opened at fa874695f unless marked INFERRED or NOT-PROVEN. Repo-relative paths only.

Estimate before work (given before reading): low 1.5 h / likely 2.5 h / high 4 h. Active time at the end (self-estimate, not measured): about 0.6 h.

## Owner decisions

- Q157 (2026-12-12, `D:/Archeus/.collab/runs/owner-answers-r60.md:87`): the two V2 roadmap cards (MCP tools, assistant explains the roadmap) go to the V2 plan. Q157 does not choose their design.
- No owner answer names PV-30 or PV-31 (grep of owner-answers-r60.md for PV-29, PV-30, PV-31 gives only the PET-7 line at `:90`, which concerns PV-29 and PV-32).
- PV17R-Q1 to PV17R-Q6 (MCP server, `docs/research/2026-12-v2-owner-decisions-index.md:525-530`) are all OPEN. PV-30 cannot ship before them.
- The questions in section 6 are parked; the owner is away.

## 0. Restated goal (own words)

PV-30: let an outside agent (through the Archeus MCP surface, which does not exist yet) submit a task estimate, submit a task hand-back, and read a mission roadmap. Each call must run the same validated application command as the HTTP route, and an execution must not be able to change another task's records. Gated on PV-17 (the MCP server ADR).

PV-31: the V2 assistant explains a mission's roadmap, spoken or in conversation. Every figure it says must match the roadmap snapshot it cites (by `as_of_seq`). When the snapshot is stale, it rereads before answering. Gated on PV-29 (the roadmap itself, MR-1 to MR-12), PV-4 (spoken output) and V2-A2.

Done when: a whole-path test shows the MCP call and the HTTP call write the same records (PV-30), and a whole-path test shows an answer whose figures match the cited snapshot and a stale snapshot triggers a reread (PV-31).

## 1. What exists today

### 1a. No MCP server, no roadmap code

- `git grep -n -i "mcp" HEAD -- archeus claude_sessions` returns only inbound MCP configuration: opt-in kind `mcp` (`archeus/core/domain/entities.py:1804`, `archeus/core/application/optins.py:43-53`), the MCP config sweep (`archeus/core/execution/manager.py:1262`), the `.mcp.json` denylist (`archeus/core/execution/origin.py:13-18`), and the drop of an execution's MCP config (`archeus/harnesses/base.py:627`). None serves MCP. No `tools/list` or JSON-RPC handler exists (`git grep` for `tools/list`, `jsonrpc`, `stdio` under `archeus` gave no server code; the `stdio` hits are isolation code).
- `git grep -i roadmap HEAD -- archeus/core archeus/api` returns nothing. The roadmap is a design only (`docs/research/2026-12-mission-roadmap-design-note.md`, MR-1 to MR-14).
- Measured by grep, so NOT-PROVEN for the whole repo (the grep did not cover `clients/`).

### 1b. The plan and task read routes PV-30 would wrap

Route table `archeus/api/routes.py` (route tuple shape: `Route(method, path, handler, scope, idempotency, schema, response)`, class defined by grep, not re-read):

| Route | file:line | Scope |
|---|---|---|
| `GET /v1/missions/{id}` | `routes.py:1236` | observe |
| `GET /v1/missions/{id}/plan` | `routes.py:1237` | observe |
| `GET /v1/plans/{id}` | `routes.py:1239` | observe |
| `GET /v1/tasks/{id}/executions` | `routes.py:1344` | observe |
| `GET /v1/executions/{id}` | `routes.py:1343` | observe |
| `GET /v1/events` (cursor) | `routes.py:1259` | observe |
| `GET /v1/status` | `routes.py:1278` | observe |
| `GET /v1/missions/{id}/trace`, `.../replay` | `routes.py:1421`, `:1422` | observe |

Read functions: `archeus/core/application/queries.py:70` `get_mission`, `:470` `get_plan` (tasks sorted by key, derived waves, `current` and `eligible` flags), `:500` `mission_plan` (plan in force plus versions).

No route submits an estimate or a hand-back. Writes on missions and plans are control or approve scope with an idempotency key (`routes.py:1243`, `:1245`, `:1250`; plan edit is approve at `:1241`).

### 1c. Task estimate field

`archeus/core/domain/entities.py:1115-1124`: `Task` has `estimate` as an integer (the `_MIN1` guard at `:1115`, the `'int'` type at `:1124`). This is a 1 to 5 size, not a time. The MR note (PINNED) says it must be preserved, and the MR design puts the low/likely/high time beside it (MR-1). Task at `entities.py:1107` and Mission at `:855` are cited by the MR note and were not re-read here.

### 1d. What PV-17 has already designed for an MCP surface

`docs/research/2026-12-pv17-mcp-server-tool-design-note.md` (section 3.1 and 3.2) maps the read routes to MCP tools (observe scope), the control routes, and the excluded routes (approve, authority, admin, estop). It keeps approval, step-up and token routes out. Its open questions PV17-Q1 to Q6 are in the owner index as PV17R-Q1 to Q6 (all OPEN). The note states that an outbound MCP server needs an ADR first, and cites ADR-0006 (`docs/architecture/decisions/ADR-0006.md:7`: "Exposing Archeus as an MCP server to a harness is deferred").

Existing gates PV-30 would reuse: scope enforcement in one place (`archeus/api/server.py:529-530`), the approve-scope self-decision gap (PV17R-Q3, `archeus/core/application/authorization.py:733-770`).

### 1e. Event stream and snapshot

`GET /v1/events` (`routes.py:1259`) is a cursor. The MR design needs `as_of_seq` in the roadmap snapshot and a reread on reconnect (MR-7, MR design section 2 "Ownership and surfaces"). Neither exists yet.

### 1f. Assistant layer

- ARCHEUS_V2_ASSISTANT_LAYER.md `:22-29` forbids a second router, memory, approval path, agent loop or mission system (cited by the MR note as PINNED; not re-read here).
- No V2 assistant client module exists at fa874695f. `git grep -l -i assistant HEAD -- archeus clients/app/src` hits only incidental files (`archeus/api/schemas.py`, `archeus/cli/tui/screens.py`, `archeus/core/execution/manager.py`, and others). NOT-PROVEN beyond that grep.
- Spoken output (PV-4) and the V2-A2 phase are not built. `ARCHEUS_V2_ASSISTANT_LAYER.md:156` is the V2-A2 heading.

## 2. What PV-30 and PV-31 add on top of the MR cards

Both rows are duplicates of MR cards under new IDs. The rows say so: PV-30 "design note MR-13", PV-31 "design note MR-14".

- MR-13 (V2, M): "Public roadmap MCP tools", red test "tool and HTTP submit identical validated command; execution cannot alter another task". This is PV-30 word for word. MR-14 (V2, S): "Assistant roadmap explanation", red test "spoken or conversational answer cites snapshot sequence; stale data triggers reread". This is PV-31.
- So PV-30 and PV-31 add only what MR-13 and MR-14 do not state:

PV-30 adds (on top of MR-13 and PV-17):
1. The MCP transport and the grant kind for it (PV-17 open questions PV17R-Q1, Q2, Q5). MR-13 does not decide the transport.
2. A binding of the calling execution to one task (an execution token issued at dispatch, checked on every estimate or hand-back write). MR-13 says "execution cannot alter another task" but does not say how identity is checked. This is the one new design point.
3. A tool-to-route table that refuses approve, authority and admin routes (from PV-17 section 3.2), so an MCP client cannot reach `decide` (PV-17 section 4.1).

PV-30 does NOT add: any roadmap logic, any estimate or accounting code, any second write path. MR-4 (hand-back parser), MR-5 (projection), MR-7 (HTTP API) own all of that. MR design section 3 says MCP is "never separate accounting implementation".

PV-31 adds (on top of MR-14 and PV-4):
1. A reading rule: the assistant quotes the snapshot from the roadmap route (MR-7) and computes nothing. MR design: "generated prose cannot override numeric projection".
2. A deterministic figure check: every number in an answer must appear in the snapshot it cites. This is testable without a model (a regex-level check over the answer text).
3. The stale rule: compare the snapshot's `as_of_seq` with the newest event sequence for that mission; a stale snapshot forces a reread before the answer.

PV-31 does NOT add: an assistant memory, a router or a second loop (forbidden by the V2 layer doc). The spoken path waits for PV-4; the conversational path does not.

## 3. Options, with recommendation

### PV-30 (transport and writes)

- Option A: build the MCP transport now, reads and writes. Rejected: PV-17 needs an ADR and six owner answers first (PV17R-Q1 to Q6 are OPEN).
- Option B: wait for the PV-17 ADR; then ship read-only roadmap tools first, writes later (recommended). Matches PV17R-Q1 ("read only in the first MCP slice") and keeps the execution-binding question (WQ-Q3) for a second slice.
- Option C: no MCP at all; external agents use the scoped HTTP helper from MR-8 (the MR design's V1 path). Cheapest, but it means no MCP surface for other harnesses (plan Q13 stays deferred).
- Recommendation: B. This note's cards WQ-1 to WQ-3 wait for the ADR. Until then, MR-7 HTTP routes are the only roadmap surface, and that is already V1.x work.

### PV-31 (figures and staleness)

- Option A: the assistant reads the MR-7 snapshot and quotes it, with a deterministic figure check (recommended).
- Option B: the assistant computes percentage and dates from raw rows. Rejected: duplicates MR-5 and MR-6 and breaks the honesty rule (MR design section 2 "Honesty controls").
- Option C: text only until PV-4 lands, speech after (recommended, same as the row's "spoken or in conversation").

## 4. Thin end-to-end cards (prefix WQ)

Sizes: S = 0.5 d, M = 1.5 d (card-index convention, `docs/research/2026-12-v1x-card-index.md`). Hours for the total below use 8 h per day: S = 4 h, M = 12 h. Prefix WQ does not appear in any research note (grep of `docs` for `WQ-[0-9]` returned nothing).

- WQ-1 (M) Read-only MCP adapter: `tools/list` and `tools/call` for `get_mission_roadmap` only, observe scope, loopback, through the MR-7 route.
  Files: new `archeus/api/mcp.py`, `archeus/api/server.py` (mount, `:529` scope check reused), `archeus/api/auth.py` (new `mcp` grant kind observe-only, per PV17R-Q2), one test file.
  Red test (whole path): a JSON-RPC `tools/call get_mission_roadmap` with an observe-only MCP grant returns the same body bytes as `GET /v1/missions/{id}/roadmap`; the same call with a control token is refused with `403 scope_required`.
  Depends on: MR-7; PV-17 ADR accepted; PV17R-Q1, Q2, Q5 answered.

- WQ-2 (M) Write tools for the estimate and the hand-back, through the HTTP command, with the execution bound to its task.
  Files: `archeus/api/mcp.py`, `archeus/core/application/roadmaps.py` (MR-5, called only), `archeus/core/execution/manager.py` (issue the execution token at dispatch), one test file.
  Red test (whole path): the same validated hand-back posted once by MCP and once by HTTP produces one `TaskHandback` and one `TimeRecord` (idempotent); a token of execution A posting a hand-back for task B is refused with `NotPermitted` and no row is written.
  Depends on: WQ-1, MR-4, MR-5, MR-7; WQ-Q2 and WQ-Q3 answered.

- WQ-3 (S) Refuse approve, authority and admin routes in the MCP tool table.
  Files: `archeus/api/mcp.py` (table), one test file.
  Red test: `tools/list` has no tool that maps to a route with scope `approve`, `admin` or the authority class (`archeus/api/routes.py:1431-1433`); a direct `tools/call decide_approval` is refused.
  Depends on: WQ-1. PV17R-Q3 (the self-approval guard in `decide`) is independent and not repeated here.

- WQ-4 (S) PV-31 snapshot read in the assistant client: the client fetches the MR-7 snapshot and keeps `as_of_seq`.
  Files: the V2 assistant client module (does not exist yet; NOT-PROVEN where it will live), one test file.
  Red test (whole path): a fake mission with snapshot `as_of_seq=10` answers "the percentage is X" with X equal to the snapshot's `percentage_likely`, and the answer cites seq 10.
  Depends on: MR-7 (snapshot with `as_of_seq`), MR-9 done for the number format; WQ-Q4 answered.

- WQ-5 (S) Stale rule: a newer event for the mission (sequence above `as_of_seq`) makes the answer reread before speaking.
  Files: the same assistant client module; `archeus/api/routes.py:1259` read only.
  Red test (whole path): snapshot at seq 10, a fake event at seq 11 for the mission, then the question; the client issues a second read and the answer cites seq 11 with the new figure.
  Depends on: WQ-4; WQ-Q5 answered.

- WQ-6 (S) Deterministic figure check: every number in an answer text must appear in the snapshot it cites; a failing answer is not spoken.
  Files: the same assistant client module, one test file.
  Red test: an answer containing "72 %" against a snapshot whose likely percentage is 48 fails the check; the matching answer passes.
  Depends on: WQ-4.

- WQ-7 (S) Spoken path: send WQ-4 to WQ-6 output through the PV-4 spoken output, with the finish date marked conditional when the snapshot says so (MR-6).
  Files: the spoken output path (PV-4, not built).
  Red test: a snapshot with an unknown blocker yields "conditional" in the spoken sentence, not a bare date.
  Depends on: PV-4 (V2-A2), WQ-6, MR-6.

Total card work (likely, 8 h per day): WQ-1 12 h, WQ-2 12 h, WQ-3 4 h, WQ-4 4 h, WQ-5 4 h, WQ-6 4 h, WQ-7 4 h = 44 h (low 32 h, high 66 h). Starts only after the PV-17 ADR and the owner answers below.

## 5. Failure modes to avoid

- Two write paths: an MCP write that does not go through the HTTP command would create a second accounting path. WQ-2's red test is the guard.
- Execution-binding gap: without the per-execution token (WQ-Q3), any MCP client could write any task's hand-back. Refuse by default.
- Assistant arithmetic: a figure computed in the assistant, not read from the snapshot, fails WQ-6 by construction only if the check covers every number; the check is a regex over the answer, so it catches numbers, not wrong words.
- Stale reads: without WQ-5 the assistant speaks yesterday's percentage. Rereads cost one call; no cache.

## 6. Owner questions (parked; the owner is away)

Options first, recommended one marked.

- WQ-Q1 (PV-30, blocks WQ-1): when may an MCP surface exist?
  (1) After the PV-17 ADR is accepted, read-only roadmap tools first (Recommended; matches PV17R-Q1).
  (2) Now, as a scoped HTTP helper for outside agents (MR-8 path), no MCP.
  (3) Never; HTTP only.
- WQ-Q2 (PV-30, blocks WQ-2): may an outside MCP client write (estimate or hand-back), or read only?
  (1) Read only in the first slice; writes in a second slice with their own grant (Recommended).
  (2) Read plus estimate submission; hand-back later.
  (3) Read and both writes at once.
- WQ-Q3 (PV-30, blocks WQ-2): how is an execution bound to its task for writes?
  (1) A per-execution token issued at dispatch, refused for any other task (Recommended).
  (2) A mission-level control token (simpler; any task in the mission can be written).
  (3) No binding; refuse all MCP writes (same as Q2 option 1).
- WQ-Q4 (PV-31, blocks WQ-4): which figures may the assistant say?
  (1) Percentage with its range, the finish range and its date label (Recommended; the MR-9 status line).
  (2) Percentage only.
  (3) Everything in the snapshot, including per-task rows.
- WQ-Q5 (PV-31, blocks WQ-5): what happens when the snapshot is stale?
  (1) Reread silently and answer with the new figure, stating the seq (Recommended).
  (2) Say a newer figure exists and offer a refresh.
- WQ-Q6 (process): is PV-30 a separate row from MR-13, or the same work?
  (1) The same work: PV-30 closes when MR-13 closes; keep one ID in the records (Recommended; the rows already cite MR-13).
  (2) Two rows, two cards each.

## 7. Conflicts checked

- The card index (`docs/research/2026-12-v1x-card-index.md`) does not name PV-30 or PV-31 (its honest-limit line says so). MR-13 and MR-14 are V2 and not in the index's V1.x cards.
- `docs/research/2026-12-pv41-tool-output-design-note.md:25-26` says PV-30 "waits on PV-17 (has note)" and PV-31 "no note of its own". This note supplies the PV-31 note.
- `docs/research/2026-12-v2-doc-audit-r62.md:226` marks PV-30 row as OK (cites the owner index lines). No contradiction found in this round.
- No WQ- prefix in any note.

## Not checked

- Not run: any test, the MR-7 route (not built), PV-17 ADR (not written), the MCP protocol version (the MCP spec was not fetched; no network by rule).
- Not read in full: `archeus/core/domain/entities.py` Task, Mission and Plan (only the lines cited by the MR note and the `Task.estimate` guard at `:1115-1124`); `archeus/api/routes.py` `Route` class and the executions read handlers; `archeus/api/auth.py` grant kinds; the V2 assistant doc beyond rows 513-514 and lines 22-29, 156.
- Not checked: `clients/` for any roadmap or assistant code (the grep covered `archeus` and `clients/app/src` only for "assistant").
- NOT-PROVEN: that no MCP server exists anywhere in the repo (grep covered `archeus`, `claude_sessions` and `tests`; no `tools/list` in tests either).
- NOT-PROVEN: where the V2 assistant client will live.
- The PV-17 route numbers in its note are from an older base; the numbers here are from fa874695f.
