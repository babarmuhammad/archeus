// The Relations list's filter and chips (components/Relations.tsx 26-62). The
// component needs react and a DOM, neither installed here, so these are source-text
// pins. Render-level checks for the PREMISE pins are listed in the report.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const read = (rel: string) => readFileSync(fileURLToPath(new URL(rel, import.meta.url)), 'utf8');
const relations = read('../src/components/Relations.tsx');
const ui = read('../src/components/ui.tsx');

const count = (text: string, re: RegExp) => (text.match(re) ?? []).length;

test('the filter is one local state, empty until a chip is chosen', () => {
  assert.ok(relations.includes('const [only, setOnly] = useState<string | null>(null);'));
});

test('the shown rows are the filtered rel, or all of them', () => {
  assert.ok(relations.includes('const shown = only ? edges.filter((e) => e.rel === only) : edges;'));
});

test('the chip group renders only when there is more than one rel', () => {
  assert.ok(relations.includes('{rels.length > 1 ? ('));
});

test('the All chip clears the filter', () => {
  assert.ok(relations.includes('aria-pressed={!only} onClick={() => setOnly(null)}'));
});

test('each relationship chip sets the filter and carries its pressed state', () => {
  assert.ok(relations.includes('onClick={() => setOnly(r)}'));
  assert.ok(relations.includes('aria-pressed={only === r}'));
});

test('an empty edge list shows the empty state before any filter', () => {
  assert.ok(relations.includes('if (!edges.length)'));
  assert.ok(relations.includes('<Empty>No recorded relationships.</Empty>'));
});

test('the relationship list is the unique set of rel words', () => {
  assert.ok(relations.includes('const rels = [...new Set(edges.map((e) => e.rel))];'));
});

test('PREMISE: the filter is set only by a chip click and never reset when edges change', () => {
  // PREMISE (Relations.tsx:38, 47, 51): `only` survives an edges change. If the filtered
  // rel leaves the data, the list is empty and rels.length <= 1 hides the All chip.
  // Render check (react-dom, Windows, after npm ci outside the container): render
  // RelationList with a rel filter set, rerender with edges whose rels are one other
  // word; expect an empty list and no chip. Pins current source; not fixed here.
  assert.equal(count(relations, /setOnly\(/g), 2);
  assert.equal(count(relations, /onClick=\{\(\) => setOnly\(/g), 2);
  assert.ok(!relations.includes('useEffect'));
});

test('PREMISE scope: Loadable keeps its children while data exists', () => {
  // PREMISE (ui.tsx:167-176): same-object refetch keeps children mounted (filter kept);
  // a different object shows Skeleton first, unmounting RelationList and resetting `only`.
  assert.ok(ui.includes('if (snap.data === undefined) {'));
  assert.ok(ui.includes('return <>{children(snap.data)}</>;'));
});

test('PREMISE low severity: rows are keyed by index in a list that re-filters', () => {
  // PREMISE (Relations.tsx:65): `key={i}` on a re-filtered list can carry the wrong
  // thread and Changed state between rows. Label only; no fix here.
  assert.ok(relations.includes('<li key={i} '));
});
