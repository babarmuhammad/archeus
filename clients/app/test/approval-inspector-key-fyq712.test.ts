// fyq712 (T-2507 #6): the approval card's buttons keep their idempotency key per sig
// (the pin), not per approval id. The Inspector shows one ApprovalCard that is not
// remounted when the selected approval changes, so a key kept after a network cut
// on approval A would be sent with approval B. The card must remount per id.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');

test('Inspector remounts the approval card per approval id', () => {
  assert.match(read('surfaces/Inspector.tsx'), /<ApprovalCard key=\{id\} id=\{id\} \/>/);
});
