-- 0019: route_decisions gets `source_kind` and `source_id` as columns, indexed,
-- so `why` and the latest-decision lookup reach a decision by its source
-- without decoding every row. migrate.py (PY_STEPS[19]) backfills both from the
-- body in this same transaction; rows.encode keeps them current on every write.

ALTER TABLE route_decisions ADD COLUMN source_kind TEXT;
ALTER TABLE route_decisions ADD COLUMN source_id TEXT;
CREATE INDEX route_decisions_by_source ON route_decisions (source_id);
