-- 0020: a device token names the device it was issued for (fyq1609, owner decision Q329).
-- register_device sets tokens.device_id in the same transaction that inserts the token.
-- The backfill fills it only where the principal has exactly one device row: a principal
-- with several devices (ambiguous) or none keeps NULL, and credential() then reads no
-- device, which api.auth.live refuses. Execution and node tokens keep NULL.

ALTER TABLE tokens ADD COLUMN device_id TEXT;

UPDATE tokens SET device_id = (SELECT d.id FROM devices d WHERE d.principal_id = tokens.principal_id)
 WHERE kind = 'device'
   AND (SELECT COUNT(*) FROM devices d WHERE d.principal_id = tokens.principal_id) = 1;
