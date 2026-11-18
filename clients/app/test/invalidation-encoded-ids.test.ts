// A frame carries raw subject ids; the read paths it makes stale carry the ids
// encoded by the generated path builders. The two must agree, or an id with a
// '/' or '%' never invalidates its own reads (pv20-fyq59 finding 7).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { paths } from '../src/api/generated.ts';
import { staleBy } from '../src/data/invalidation.ts';

const frame = (kind: string, id: string) => ({ event: kind + '.state_changed', data: { subject: { kind, id }, scope: {} } });

for (const id of ['a/b', 'x%y', '..']) {
  test(`an execution frame for ${JSON.stringify(id)} makes the encoded read of that execution stale`, { todo: 'invalidation.ts matches the raw id, not the encoded path' }, () => {
    assert.ok(staleBy(frame('execution', id))(paths.getExecution(id)), paths.getExecution(id));
  });
}
