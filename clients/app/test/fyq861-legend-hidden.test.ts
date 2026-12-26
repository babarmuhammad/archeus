// pv20-fyq861 (T-9365 #5): a legend row that unticked a kind or tier is hidden state
// that outlives its row. When the row goes (no node of that kind on a re-read), the key
// stays in `hidden` with no control to clear it, so the node stays invisible when it
// comes back. Hidden keys without a row are dropped when the rows change.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { liveHidden, type LegendRow } from '../src/graph/legend.ts';

const row = (key: string) => ({ key }) as LegendRow;
const view = readFileSync(new URL('../src/graph/GraphView.tsx', import.meta.url), 'utf8');

test('a hidden key whose row has gone is dropped; a key with a row stays hidden', () => {
  const kept = liveHidden(new Set(['kind:endpoint', 'kind:project']), [row('kind:project'), row('halo')]);
  assert.deepEqual([...kept], ['kind:project']);
});

test('the view re-checks the hidden keys whenever the model changes', () => {
  assert.match(view, /useEffect\(\(\) => setHidden\(\(h\) => liveHidden\(h, legendRows\(model, reducedMotion\(\)\)\)\), \[model\]\);/);
});
