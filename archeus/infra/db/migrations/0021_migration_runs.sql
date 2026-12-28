-- 0021: the copy of the old app's history, step H3 (legacy-context-migration §6-§9).
--
-- A run over one snapshot, the source records it holds and the link between them.
-- A record is shared by every run whose snapshot holds the same thing. Rows name
-- copies in the artifact store by hash; no content and no `artifacts` row.
-- `pinned` exempts a knowledge item from decay.

CREATE TABLE migration_runs (
    id           TEXT PRIMARY KEY,
    state        TEXT NOT NULL,
    version      INTEGER NOT NULL CHECK (version >= 1),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    created_by   TEXT NOT NULL,
    updated_by   TEXT NOT NULL,
    body         TEXT NOT NULL
);

CREATE TABLE source_records (
    id           TEXT PRIMARY KEY,
    version      INTEGER NOT NULL CHECK (version >= 1),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    created_by   TEXT NOT NULL,
    updated_by   TEXT NOT NULL,
    body         TEXT NOT NULL
);

CREATE TABLE run_sources (
    id           TEXT PRIMARY KEY,
    run_id       TEXT NOT NULL REFERENCES migration_runs (id),
    source_id    TEXT NOT NULL REFERENCES source_records (id),
    version      INTEGER NOT NULL CHECK (version >= 1),
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    created_by   TEXT NOT NULL,
    updated_by   TEXT NOT NULL,
    body         TEXT NOT NULL
);
CREATE INDEX run_sources_by_run ON run_sources (run_id);
CREATE INDEX run_sources_by_source ON run_sources (source_id);

ALTER TABLE knowledge_items ADD COLUMN pinned INTEGER NOT NULL DEFAULT 0;
