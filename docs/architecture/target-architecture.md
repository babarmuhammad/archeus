# Archeus V1 — Target Architecture

Status: **DECIDED** unless marked. Decisions are recorded as ADRs in
[decisions/](decisions/). Entities: [domain-model.md](domain-model.md).

## 1. Shape in one picture

```mermaid
flowchart TB
    subgraph Clients
        GUI["Desktop GUI<br/>(SPA in Qt shell)"]
        WEB["Web / PWA<br/>(same SPA)"]
        CLI["CLI + TUI<br/>(Python, API client)"]
    end
    subgraph Core["Archeus Core — one process, stdlib Python (archeus/)"]
        API["API layer<br/>HTTP commands + queries<br/>SSE event stream<br/>auth: device tokens"]
        APP["Application layer<br/>commands / queries / intent grammar"]
        subgraph Domain["Domain services"]
            MIS[Missions + Planning]
            CTX[Context engine]
            KNO[Knowledge]
            POL[Policy engine]
            RTR[Resource Router]
            EXM[Execution Manager]
            VER[Verification + Review]
            AUT[Automation]
            WLD[World + Inspection]
            BRN[Brain<br/>structured-output calls]
        end
        W["Single writer thread<br/>(SQLite WAL + outbox)"]
        OUT["Outbox consumers<br/>spawner · matcher · learner<br/>inspector · SSE fan-out<br/>(no notifier is built)"]
    end
    subgraph Node["Execution node (V1: in-process local node)"]
        SUP[Process supervisor + registry]
        HAD["Harness adapters<br/>claude_code · fake<br/>(codex · pi · generic later)"]
        WT[Worktrees]
    end
    subgraph Stores
        DB[("archeus.db<br/>SQLite")]
        ART[("artifacts/<br/>content-addressed")]
        RUN[("run/<br/>process registry · STOP sentinel")]
    end
    Clients -->|HTTPS/HTTP + SSE| API
    API --> APP --> Domain
    Domain --> W --> DB
    W --> OUT
    OUT --> EXM
    EXM --> SUP --> HAD
    HAD -->|claude -p / codex exec| EXT["Harness CLIs<br/>→ Accounts → Models"]
    SUP --> RUN
    Domain --> ART
    OUT -->|events| API
```

## 2. Architectural principles (binding)

1. **Modular monolith control plane** (ADR-0001). One long-lived Core process owns the database,
   scheduling, routing and policy. Domain modules talk through in-process function calls behind
   explicit interfaces (`archeus/core/<area>/api.py`), so any of them could be extracted later,
   but nothing is split in V1.
2. **Stdlib only at runtime** (ADR-0003): `sqlite3`, `http.server`, `threading`, `subprocess`,
   `json`, `hashlib`, `secrets`, `ssl` (only for optional outbound calls), `ctypes` (planned for DPAPI on
   Windows; no DPAPI code exists, ctypes is used elsewhere). Optional extras: `gui` (PySide6 shell, existing), `push` (Web Push, DEFERRED).
3. **Single writer** (ADR-0002). Exactly one thread holds the SQLite write connection. Every
   state change is a *command* executed on that thread; the command writes rows and events in
   one transaction. Readers use separate `query_only` connections. Only the Core process writes
   the DB; hooks, the CLI and clients go through HTTP.
4. **Side effects after commit.** Spawning processes, calling models, sending notifications and
   touching git happen in outbox consumers reacting to committed events — never inside a
   command. A crash therefore never leaves "process running but DB says not started"; the
   INTENT row + reconciliation covers the one remaining window (state-machines §4).
5. **Provider neutrality.** Everything provider-specific lives in `archeus/harnesses/*`.
   Domain code sees the adapter contract only ([execution-architecture.md §3](execution-architecture.md)).
6. **Policy by capability removal** (ADR-0007). An execution only has the credentials and
   sandbox its policy allows. Hooks are a second line, not the first.
7. **One declaration per concept.** State tables, action classes, event types, routes, design
   tokens, navigation: each is one flat table in one file, and docs/tests/clients derive from it.
   This is the lesson the current repo paid for repeatedly (NAV/TABS/ACTIONS, PALETTES,
   cluster spec).
8. **Clients hold no business logic.** A client sends commands, runs queries and listens to the
   event stream. Parity between GUI, mobile and TUI follows from sharing the API, not from tests
   comparing surfaces (which the current repo needs because logic is duplicated).
9. **Existing project safety** (ADR-0045 §1, ADR-0046). V1 development, migration and project
   cutover are three separate concerns. No existing project has to be migrated, rewritten,
   restructured or converted to keep working; each stays on the legacy system until its own
   user-approved cutover, one project at a time, with no global mode. Before that, migration
   leaves its files, legacy context and memory, CLAUDE.md / AGENTS.md / rules, harness
   configuration and git state untouched and usable. V1 writes only inside the boundary of
   §5.1; nothing else in a project, ever, without a named capability.

## 3. Package layout

A **new top-level import package `archeus/`** lives beside `claude_sessions/` (strangler fig,
ADR-0001). New code therefore does not add to the hazard where the current distribution and its
predecessor install the same `claude_sessions` import package; the legacy package keeps that
hazard until it retires.

```text
archeus/
├── core/
│   ├── ports.py           Policy/Router/Brain/Verifier/Review/Node interfaces + P1 stubs
│   ├── domain/            entities.py  values.py  states.py (all machines, one table)
│   │                      events.py (event type registry)  actions.py (action classes)
│   │                      ids.py (ULID)
│   ├── application/       commands.py  queries.py  grammar.py (control verbs)
│   │                      handlers/ (one module per area; the only callers of the writer)
│   ├── missions/          intent.py  mission_service.py  progress.py
│   ├── planning/          planner.py (brain prompts + validation)  dag.py
│   ├── context/           assemble.py  levels.py   (P5: budgeting and reasons live in assemble)
│   ├── knowledge/         items.py  relations.py  promote.py  forget.py  ingest.py
│   ├── world/             projects.py  inspection.py  drift.py  digest.py (since-you-left)
│   ├── policy/            engine.py  rules.py  approvals.py  profiles.py
│   ├── routing/           router.py  allocation.py  explain.py  usage.py
│   ├── execution/         manager.py  checkpoint.py  handoff.py  integration.py (merge-back)
│   ├── verification/      verifiers/{code,research,document,generic}.py  review.py
│   ├── automation/        matcher.py  scheduler.py  guard.py
│   └── brain/             calls.py (structured-output runner)  schemas/ (JSON schemas)
├── infra/
│   ├── paths.py           ARCHEUS_HOME resolver (a function, never an import-time constant)
│   ├── db/                connection.py  writer.py  migrations/NNNN_*.sql  backup.py
│   ├── eventlog/          outbox.py  consumers.py  retention.py
│   ├── artifacts/         store.py (sha256 addressing)
│   ├── search/            bm25.py (adapter over the existing recall scorer)
│   ├── llm/               runner.py (spawn headless harness call, cancel, capture)
│   ├── notify/            desktop.py (wraps notify.py)  ntfy.py
│   └── secrets/           dpapi.py  posix.py
├── harnesses/
│   ├── base.py            the adapter contract (Protocol + dataclasses)
│   ├── fake.py            scripted harness for tests and the walking skeleton
│   ├── claude_code/       adapter.py  hooks/ (policy hook, pressure hook)  stream.py
│   ├── codex/             adapter.py
│   ├── pi/                adapter.py            (DEFERRED)
│   └── generic_cli/       adapter.py            (DEFERRED)
├── node/
│   ├── local.py           in-process node implementing the node contract
│   ├── supervisor.py      spawn, pid+create_time registry, kill, adopt
│   ├── worktrees.py       node-computed worktree paths
│   ├── estop.py           `archeus estop` (works without Core)
│   └── remote.py          (DEFERRED) outbound SSE client for remote nodes
├── api/
│   ├── server.py          ThreadingHTTPServer, request pools, TLS-less (TLS via tunnel)
│   ├── routes.py          ONE route table: (method, path, handler, scope, idempotent)
│   ├── sse.py             stream pool, heartbeats, Last-Event-ID replay
│   ├── auth.py            device tokens, pairing, host/origin allowlist, CSP
│   └── static/            built SPA (generated at release, not in git)
├── cli/
│   ├── main.py            `archeus core|status|approve|pause|route why|estop|pair`
│   └── tui/               (P17) full TUI on the API, reusing term.py/render.py
└── legacy/
    └── importers.py       read-only importers from claude_sessions stores
clients/
└── app/                   TypeScript + React SPA (Vite). Builds into archeus/api/static/
tests/v1/
├── unit/  integration/  contract/  e2e/  judge/ (acceptance scenarios, written first)
```

*As built, the tree above is the plan and the code differs in these places.* No `core/<area>/api.py` exists: callers import the area modules. `core/application/` is flat files (`work.py`, `executions.py`, `authorization.py` and others) with no `handlers/` directory; approvals live in `application/authorization.py`. `core/missions/` holds only `intent.py`; `core/planning/` has `planner.py`, `validate.py`, `worker.py`; `core/knowledge/` has `ingest.py`, `passes.py`, `worker.py`; `core/world/` has `inspection.py`, `drift.py`, `digest.py`, `status.py`, `worker.py`; `core/policy/` has `engine.py`, `rules.py`, `worker.py`; `core/routing/` has `router.py`, `usage.py`; `core/execution/` has `manager.py`, `checkpoint.py`, `handoff.py` and others but no `integration.py`; `core/verification/` has `evidence.py`, `reviewer.py`, `worker.py` (no `verifiers/` package); `core/automation/` has `matcher.py`, `worker.py`; `core/brain/` has only `intent.py`, and the structured-output runner is `harnesses/calls.py` with `core/calls.py`. Under `infra/` there is no `llm/`, `notify/` or `secrets/` (no desktop or ntfy notification and no DPAPI code exists). The hook is the single file `harnesses/hook.py`, stream parsing is in `claude_code/adapter.py`, and there is no `codex/`, `pi/` or `generic_cli/` adapter. The node is `node/local.py` (spawn, registry, kill, adopt, `estop_without_core`) with the isolation and MXC modules; worktree paths are computed by Core in `infra/paths.py`. There is no `legacy/` package: legacy code is reached by seam imports. `archeus approve` prints that it is not available yet (arrives with P9) and exits 2.

Reuse of `claude_sessions` code happens by **import from the new package into a thin seam**
(`archeus/infra/...` or an adapter), never by copying. The P0.5 seam work extracts the few
functions whose current form reaches into UI modules (see [migration-plan.md §3](migration-plan.md)).

## 4. Process model and lifecycle

| Process | Started by | Lifetime | Notes |
|---|---|---|---|
| **Archeus Core** (`archeus core`) | desktop shell, autostart entry, or CLI | long-lived; survives GUI close | single-instance lock `<ARCHEUS_HOME>/run/core.lock` (an OS lock, released when the process dies); writes `<ARCHEUS_HOME>/run/core.json` `{pid, create_time, port, started_at, version, schema}` for local discovery, trusted only while the lock is held and the pid is alive with that creation time |
| Desktop shell (`archeus gui`) | user | while window open | Qt shell (existing `gui_qt.py` lineage) that attaches to Core via `core.json`, starting Core if absent; obtains its device token through the local launch-code bootstrap (api-and-realtime §5.1) |
| Harness processes | Execution Manager via node supervisor | per execution | detached so a Core restart does not kill work; adopted or killed at boot |
| Brain calls | `infra/llm/runner` | seconds–minutes | headless, `HEADLESS_MARK`-tagged, output schema enforced |
| `archeus estop` | user, any time | seconds | reads `run/processes.jsonl`, writes `run/STOP`, kills by pid+create_time; needs no Core |

**Autostart** (Windows: Startup-folder shortcut or `schtasks /sc onlogon`; macOS: LaunchAgent;
Linux: systemd user unit) is opt-in in onboarding because Scenario 11 (mobile control while
away) requires Core to be running. **Sleep/hibernate:** Core notices a clock jump > 2× the
heartbeat interval (not built: no clock jump detector exists; the heartbeat states do); the local node goes GRACE → executions become LOST → reconciled on wake
(adopt if still alive, else checkpoint-derived restart per policy).

## 5. Data architecture

### 5.1 `ARCHEUS_HOME`

`~/.archeus/` cannot be the V1 home: it is already the legacy per-project workdir of any
project rooted at the home directory (verified on the development machine: it holds
`session-log.md` and `workspace-manifest.json`), legacy code writes `bash-log.txt` and memory
files there, and `gui_api._managed_path_ok` permits deletion below any `.archeus` directory.
V1's home is resolved by `archeus.infra.paths.archeus_home()` at call time:

| Order | Source |
|---|---|
| 1 | `ARCHEUS_HOME` environment variable (tests always set it to a temp directory) |
| 2 | Windows: `%LOCALAPPDATA%\Archeus` |
| 3 | macOS: `~/Library/Application Support/Archeus` |
| 4 | Linux/other POSIX: `$XDG_DATA_HOME/archeus`, else `~/.local/share/archeus` |

Every path written `<ARCHEUS_HOME>/…` in these documents means this directory. Core passes
`ARCHEUS_HOME` to every execution it starts so hooks find the STOP sentinel without Core.

**Ownership inside `<ARCHEUS_HOME>`.** The directory is not V1's alone. The legacy Qt desktop
shell (`claude_sessions/gui_qt.py`) calls `setApplicationName('archeus')`, so Qt's per-user
locations for it resolve to the same place: on Windows Qt keeps its cache in
`%LOCALAPPDATA%\archeus\cache`, which NTFS (case-insensitive) makes the same directory as
`%LOCALAPPDATA%\Archeus` — observed on the development machine holding Qt's
`qtpipelinecache-*`; on Linux Qt's app-data location is `~/.local/share/archeus`, the V1 default
itself. (On macOS Qt caches under `~/Library/Caches/archeus`, outside the V1 home.) Ownership is
therefore declared per entry, once, in `archeus/infra/paths.py` (`V1_OWNED`, `QT_OWNED`), and a
test keeps this table, that declaration and every `<ARCHEUS_HOME>/…` path in these documents in
step:

| Entry | Owner | Contents |
|---|---|---|
| `archeus.db` (+ `archeus.db-wal`, `archeus.db-shm`) | V1 | the database (P2) |
| `artifacts/` | V1 | content-addressed blobs (P2) |
| `backups/` | V1 | database backups (P2) |
| `dryrun/` | V1 | one folder per running `migrate dry-run`, holding its scratch database; removed after it, and one a killed run left is removed by the next (P22) |
| `logs/` | V1 | Core diagnostics, `core.log` (plan §28) |
| `run/` | V1 | liveness, process registry, per-execution files, STOP (path contract from P1) |
| `worktrees/` | V1 | node-computed task worktrees (P11) |
| `repos/` | V1 | Core's own Git stores, one bare repository per project, and the empty pin files every store command runs under (`repos/.pin/`); kept: no V1 code deletes them and the migration-plan §7 reset list does not name them (PV-20 K1) |
| `runtime/` | V1 | Core-staged hook runtime copies, content-addressed, kept: no V1 code deletes them and the migration-plan §7 reset list does not name them (PV-20 C4a) |
| `cache/` | legacy Qt shell | Qt/QtWebEngine pipeline and shader cache (exists today) |
| `QtWebEngine/` | legacy Qt shell | persistent web-profile storage, if the shell ever persists a profile |

Nothing is shared: no entry is written by both. Anything not listed is not V1's. Rules: V1
creates only its own entries; V1 never writes, moves or deletes a legacy entry; and **no V1
code, tool or instruction deletes `<ARCHEUS_HOME>` as a whole** — a reset removes V1's entries
by name (migration-plan §7). The Qt cache stays where it is: moving it would change legacy
behaviour for no V1 benefit, and the two sets of names do not overlap.

**Amendment 2026-10-14 (T-080, worktree layout).** New task worktrees are created at
`<ARCHEUS_HOME>/worktrees/<mission ULID>/<task-key>` and the mission worktree at
`<ARCHEUS_HOME>/worktrees/<mission ULID>/_mission`, where `<mission ULID>` is the mission id
without its `msn_` prefix. The project segment and the id prefixes are dropped because Git on
Windows refuses a worktree whose `.git` path passes 220 characters (`'$GIT_DIR' too big`,
measured, T-077). The old layout capped `ARCHEUS_HOME` at 134 characters, and the new one at 169.
Worktrees created under the earlier layout
`<ARCHEUS_HOME>/worktrees/<project-id>/<mission-id>/<task-key>` (and `…/_mission`) are kept where
they are and still used: Core looks for the earlier path first and uses it when it exists. Nothing
is moved or deleted by the change. `worktrees/` remains one V1 entry. Its ownership, keep-all and
reset behaviour are unchanged. The layouts recorded in `execution-architecture.md` §(workspace),
`p11-design-gate.md` (workspace table), `p13-design-gate.md` (§8, §12.1), `pv13-…` and
`pv20-execution-isolation-design.md` describe worktrees created before this amendment.

**Amendment 2026-10-14 (T-089, who may write the home).** `ARCHEUS_HOME` belongs under the user
profile, as the default `%LOCALAPPDATA%\Archeus` is: a folder there inherits an ACL that only the
user, SYSTEM and Administrators may write. A folder under a drive root such as `D:\` inherits
MODIFY for Authenticated Users, so every signed-in user of the machine could change Core's
database, `run/` and worktrees (measured, T-068). On Windows Core reads the home's DACL at start
(read only; nothing writes an ACL) and, when Everyone, Authenticated Users, Users or an app-package
group may write it, logs a warning naming the principal and the path, which `archeus status`
also prints. It warns and never refuses: pytest's temporary homes and existing installs outside
the profile inherit that ACE.

**Qualification 2026-10-15 (T-089, Codex batch finding 2).** The amendment above mixes three
things of different strength. (a) *Recommended placement*: `ARCHEUS_HOME` under the user profile
is the default and the recommendation; that a profile folder is writable only by the user,
SYSTEM and Administrators is the stock Windows profile ACL, not something Core sets or verifies.
(b) *Measured*: the `D:\` inheritance (Authenticated Users `S-1-5-11` holding MODIFY on a new
folder) was measured on one machine in T-068; other drives and machines may differ. (c) *What the
check does*: `discovery._home_warning` reads the DACL with the boundary's reader
(`DaclReaders.broad_writer`) and names the first principal of `isolation.BROAD_PRINCIPALS`
(Everyone, Authenticated Users, Users, ALL APPLICATION PACKAGES, ALL RESTRICTED APPLICATION
PACKAGES) that holds an allow ACE with a write-like right (`_write_like`: write data, append,
extended attributes, attributes, delete, delete child, `WRITE_DAC`, `WRITE_OWNER`, generic
write or all). It is conservative and is not an effective-access evaluation: deny ACEs are not
weighed against it, an inherit-only ACE counts, and only the first such principal is named. When
the home does not exist yet the check walks up to the nearest existing ancestor and reads that
folder's DACL as the one the home will inherit from. When the DACL cannot be read
(`IsolationUnavailable`, e.g. `dacl_unreadable`) the result is a warning,
`the ACL of ARCHEUS_HOME <path> could not be read: <error>`, not a crash or a refusal. Off
Windows this check does not run; the POSIX mode check on `run/` and the token file is unchanged.

**Amendment 2026-10-15 (T-096, who may read the home).** The start-up check now also warns when
a broad principal may read the home or, once it exists, `run/local-token`, which holds every
scope. Write is reported first, then read. Read means an allow ACE carrying `GENERIC_READ`,
`GENERIC_ALL` or `FILE_READ_DATA`. It still warns and never refuses, and still writes no ACL.

| Store | Technology | Contents | Truth for |
|---|---|---|---|
| `<ARCHEUS_HOME>/archeus.db` | SQLite WAL, `PRAGMA user_version` migrations | all entities of domain-model.md, `events`, `consumer_cursors`, `consumer_effects`, `idempotency_keys` | current state, history, knowledge |
| `<ARCHEUS_HOME>/artifacts/` | files, sha256-addressed | transcripts copies, reports, diffs, checkpoints, imported notes, verifier logs | large content |
| `<ARCHEUS_HOME>/run/` | files | `core.json`, `core.lock`, `local-token`, `processes.jsonl` (P11), `STOP` | liveness + e-stop without Core |
| Harness homes (`~/.claude*`, `CODEX_HOME`) | owned by the harness | provider transcripts, credentials | never written by Core except hook/settings installation through the existing atomic read-modify-write helpers |
| Legacy stores (`~/.claude/archeus.json`, `<project>/.archeus/memory/graph.json`, …) | JSON | today's app state | owned by legacy until cutover (ADR-0019); V1 imports read-only snapshots |

Why SQLite and not a graph DB or Postgres: single user, single machine, embedded, stdlib,
transactional outbox is trivial with one writer, and recursive CTEs cover the graph traversals V1
needs (2–3 hop neighbourhoods). Graph DB and vector store are DEFERRED behind the
`infra/search` and `core/knowledge` interfaces (ADR-0012/0013).

Schema rules: every table has `id`, `version`, `created_at`, `updated_at`; JSON columns are
validated by the command handler (not the DB); indices on `(workspace_id, project_id, state)`
for list queries; `events(seq)` is the realtime cursor. Portability: Core refuses to start on
SQLite older than 3.31, and the schema uses neither `RETURNING` nor `STRICT` tables.

**The write boundary (ADR-0046, decided 2026-10-01; resolves LM-C1).** V1 never silently writes
an arbitrary project-owned file. Everything it writes is in exactly one of four places:

| Place | What V1 may write | Owner / authority |
|---|---|---|
| `ARCHEUS_HOME` | its V1-owned entries (the table above) — all migration output included | V1 |
| the Archeus-owned project-local namespace `<project>/.archeus/` (gitignored `*`, never project content; ownership per entry) | `sessions/<session-id>.md` — per-session delivery copies (P12 D15), never overwritten; `v1-cutover.json` — only at a user-approved cutover of that project (ADR-0045 §12); `connections-cache.json` — shared, only through `connections.build_hierarchy` (deterministic, atomic); the directory and its `.gitignore` only through the legacy `store.workdir`, if absent. Every other entry is legacy's and is never written, moved or deleted; the mirror under a harness project folder is legacy's | per entry |
| project-owned files and git state | only through three named capabilities: a task worktree (`git worktree add` / `remove`, its task branch — an authorised execution); the verified merge of an approved mission; a cutover opt-in (managed blocks in CLAUDE.md / AGENTS.md, `.claude/rules/archeus-mem-*`) approved by the user for that project | each attributable to its record and visible in the compatibility manifest |
| user-level harness configuration | `~/.claude/archeus-limits.json` only through `quota.note_limit` (the shared rate-limit latch); at a user-approved cutover, V1's hook entries in an account's `settings.json` through the atomic read-modify-write helper | shared / the user's approval |

Any other write site is a decision that amends ADR-0046 first; testing-strategy §9 MG-12 walks
the code for it. See migration-plan §5.

Backups: `sqlite3.Connection.backup()` into `<ARCHEUS_HOME>/backups/`, two kinds with disjoint
names:

- **daily** — `archeus-YYYYMMDD.db`, keep 7. Retention deletes only files matching exactly that
  name, never anything else in the folder.
- **pre-migration** — `migration-archeus-vA-to-vB-YYYYMMDD-HHMMSS[-N].db` (`A` the schema the
  database had, `B` the one it is migrating to), taken before the first migration statement
  runs. It is created without ever replacing a file (a hard link from the finished temp copy;
  a taken name moves on to `-1`, `-2`, …), daily retention never matches it, and nothing
  deletes it: it stays until the user removes it. If it cannot be written, no migration runs; if
  a migration fails, it is still there.

A restore materialises a backup as a new file and refuses to overwrite an existing one.

### 5.2 Persistence semantics (as built in P2)

| Concern | Rule | Where |
|---|---|---|
| Ownership | The schema is `archeus/infra/db/migrations/NNNN_*.sql`, nothing else. One writer thread owns the only write connection; application commands (`archeus/core/application/`) are its only callers. Every other connection is `query_only`. A test fails if any other module opens SQLite (`backup.py` opens only backup files) or holds `INSERT`/`UPDATE`/`DELETE` outside a writer command. | `infra/db/writer.py`, `infra/db/connection.py` |
| Transaction | A command runs inside one `BEGIN IMMEDIATE`: its entity rows, the events recording them and its idempotency key commit together or not at all. A command that changes entity state without appending an event is rolled back. `submit()` resolves only after `COMMIT`, so an acknowledged command is durable (`synchronous=FULL`). | `Writer._one` |
| Rows | Entity tables share one shape: `id`, promoted columns (scope, state, foreign keys), `version`, `created_at`/`updated_at`, `created_by`/`updated_by` (the acting principal), and `body` (the remaining fields as JSON). A field is stored once. P2 persists `principals`, `devices`, `tokens` (hashes only) and `missions`; P3.5 (`0002_work.sql`) adds `plans`, `tasks`, `executions`, `verifications` and `reviews`. `rows.where` is the one filtered read over promoted columns. | `infra/db/rows.py` |
| State | Only `Tx.transition()` assigns state. It is the **persistence primitive**: it checks the edge against the P1 state table (which stays authoritative), honours `expected_version` (a mismatch is `409 version_conflict`), requires a reason, bumps `version`, and appends `<machine>.state_changed` with `{from, to, trigger, reason}` — one transaction. Guards, action semantics, policy interaction and lifecycle orchestration are P3's application layer on top of it (state-machines §0, §2): a guarded edge is taken only with that layer's `TransitionProof` (edge, row, version) — persistence checks the proof against the P1 table and knows no guard or machine meaning (state-machines §0). | `Tx.transition`, `core/application/lifecycle.py` |
| Actor | Every event's `actor` and every row's `created_by`/`updated_by` is the **principal** that caused the change (`prn_…`; domain-model §9.5 `actor_principal_id` is stored as `actor_kind` + `actor_id`). An execution, device or node id is never an actor: execution provenance goes in `subject`, `cause_chain` or the payload. `Event` and `Tx.insert` refuse a non-principal id. | `events.py`, `Tx.insert` |
| Principals | In P2 the in-process client registers its own `user_device` principal on first use. That is a **bootstrap** so persistence can run, not the security model: who may register or authorise a principal is decided by the auth layer (P3.5 local bootstrap) and policy (P9). | `commands.register_principal` |
| Sequence | `events.seq` is `INTEGER PRIMARY KEY AUTOINCREMENT`, assigned by SQLite inside the command's transaction: monotonic, never reused (even after retention), and a rollback consumes none. With one writer, commit order is seq order, so "everything after N" is always a complete answer. | `0001_init.sql` |
| Outbox | The `events` table *is* the outbox; there is no second queue. Consumers read it by seq after commit. | `infra/eventlog/` |
| Cursors | `events_after(n)` returns committed events with `seq > n`, oldest first, pages of ≤ 1000, from one read snapshot. A malformed cursor (not an integer ≥ 0) is `ValueError` → `400`. A cursor below the retained floor (`pruned`) or above the highest seq ever assigned (`ahead` — a restored backup or a reset home) raises `CursorExpired` → `410 cursor_expired` → snapshot resync (api-and-realtime §3.4). | `outbox.py` |
| Consumers | Per consumer: run the handler outside any transaction, commit `(consumer, seq)` to `consumer_effects`, then advance `consumer_cursors` (forward only). A crash before the effect row re-runs the handler (at-least-once: handlers are idempotent in what they do outside the database); a crash after it does not. | `consumers.py` |
| Idempotency | A key is global and lives 24 h. A repeat of the same command with the same arguments (actor included) returns the stored response and writes nothing; the same key with a different command, arguments or actor is refused (`IdempotencyConflict`), never treated as the first request. | `Writer._recall` |
| Retention | Removes a *prefix* of the log older than 180 days, never past the slowest consumer cursor (a consumer whose cursor has not moved for 30 days no longer counts), plus idempotency keys past 24 h. Runs when Core starts and then daily. Keeping an open mission's events longer arrives with the mission lifecycle. | `retention.py` |
| Recovery | Migrations are forward-only, one transaction each (`user_version` set inside it); a newer schema is refused; a failed migration is reported, never answered by recreating the file. The first migration of an existing database is preceded by a pre-migration backup under its own never-overwriting name (§5 above). `restore()` materialises a backup as a new file and refuses to overwrite. | `migrate.py`, `backup.py` |
| Throughput | Architectural target: ≥ 500 commands/s through the writer with `synchronous=FULL` (measured on the dev box: ~1150/s pipelined, ~950/s sequential). The test asserts 500/s on a developer machine and a 200/s regression floor on CI (`CI` set), best of three batches: hosted runners' fsync cost is outside the code's control, and 200/s still catches a structural regression (a connection or a thread hand-off per command, a lost transaction boundary) that costs several times the budget. | `test_writer.py` |
| Work (P3.5) | The walking skeleton's units of atomicity, each one writer command in `core/application/work.py`: a proposed plan + its tasks + the mission's decision on it; a task's dispatch + its route + the new Execution in INTENT (committed before any process exists); an execution's end + `execution.ended` + its task's response; a verification + the move it decides (a task's checks, or the mission's `advance`); a review + the mission's response. Processes, the brain, verifiers and reviewers run between commands (`core/engine.py`), never inside one. An execution no running Core is watching is reconciled (killed by pid + creation time, attempt ended, task retried); adoption is P11. | `core/application/work.py`, `core/engine.py` |
| Artifacts | Blobs only in P2: `artifacts/ab/cd/<sha256>`, written by temp-file + rename and verified on read. The `Artifact` row arrives with the first phase that records one. | `infra/artifacts/store.py` |

## 6. The operating loop mapped to modules

| Loop stage | Module | Key output |
|---|---|---|
| OBSERVE | `world.inspection`, `automation.matcher`, node reports, harness usage | events |
| UNDERSTAND | `missions.intent` (grammar first, brain second) | Intent |
| REASON / SUGGEST | `brain.calls` with a context package | mission draft, challenges, clarifying questions |
| PLAN | `planning.planner` | Plan (DAG, approval points, verification) |
| ASK / APPROVE | `policy.engine` + `policy.approvals` | PolicyDecision, Approval |
| ACT | `routing.router` → `execution.manager` → node → adapter | RouteDecision, Execution |
| VERIFY | `verification.verifiers.*` | Verification |
| REVIEW | `verification.review` | Review |
| UPDATE STATE | handlers (mission progress, project `status_line`, architecture state) | events |
| LEARN | `knowledge.promote` (outbox consumer after COMPLETED / feedback) | KnowledgeItem candidates |
| CONTINUE | `execution.handoff`, `automation.scheduler`, digest | next execution / mission |

## 7. Quality attributes and how they are met

| Attribute | Mechanism |
|---|---|
| Trustworthy current state | single writer; events in-transaction; LOST decided by Core not agents; progress computed from DAG not reported |
| Explainability | PolicyDecision, RouteDecision, context package `reasons[]`, all persisted and rendered by a *Why* tab |
| Survives session rotation | mission state in DB; Core-derived checkpoints; sessions are rows, not identity |
| Safety | capability removal, fail-closed hook for Archeus executions, approvals bound to action hashes, e-stop without Core |
| Responsiveness | SSE wake-and-requery; queries hit indexed SQLite; brain calls never block control verbs |
| Cost awareness | usage ledger + snapshots; brain reserve; effort/model tier per task by blast radius; stable prompt prefixes for cache hits (claudedevs cost guidance) |
| Offline/local-first | everything runs on the user's machine; remote access is an overlay |

## 8. What is explicitly not in V1

Remote execution nodes (contract specified, implementation DEFERRED), multi-user workspaces,
graph DB, vector search, Web Push, WebAuthn step-up, Archeus-as-MCP-server, pi/generic-CLI
adapters, 3D spatial view (2D graph ships), IDE features. Each has an entry in
[ARCHEUS_V1_REARCHITECTURE_PLAN.md §33](ARCHEUS_V1_REARCHITECTURE_PLAN.md).
