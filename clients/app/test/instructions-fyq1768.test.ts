// fyq1768: the CLAUDE.md page. The draft rules are pure; the surface has no DOM
// harness, so what it sends is probed by source shape.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CONTROL_SECTIONS } from '../src/nav/table.ts';
import { editor, typed } from '../src/state/instructions.ts';
import { staleBy } from '../src/data/invalidation.ts';
import { keep, NOW_READS } from '../src/data/snapshot.ts';
import { paths } from '../src/api/generated.ts';

const disk = { text: 'a\n', hash: 'h1' };

test('a draft keeps the hash it was typed over', () => {
  const d = typed(disk, undefined, 'b\n');
  assert.deepEqual(d, { text: 'b\n', base: 'h1' });
  assert.deepEqual(typed({ text: 'z', hash: 'h2' }, d ?? undefined, 'c'), { text: 'c', base: 'h1' });
  assert.equal(typed(disk, d ?? undefined, 'a\n'), null);
});

test('a file changed meanwhile is said, and the edits are kept', () => {
  const d = { text: 'mine', base: 'h1' };
  assert.deepEqual(editor(disk, d), { text: 'mine', dirty: true, changedElsewhere: false, base: 'h1' });
  assert.deepEqual(editor({ text: 'theirs', hash: 'h2' }, d), { text: 'mine', dirty: true, changedElsewhere: true, base: 'h1' });
  assert.deepEqual(editor({ text: 'mine', hash: 'h2' }, d), { text: 'mine', dirty: false, changedElsewhere: false, base: 'h2' });
});

test('the section exists and a saved file is read again', () => {
  assert.ok(CONTROL_SECTIONS.some((s) => s.id === 'instructions'));
  const stale = staleBy({ event: 'account.instructions_saved', data: { subject: { kind: 'account', id: 'acc_1' } } });
  assert.ok(stale('/v1/accounts/acc_1/claude-md'));
  assert.ok(stale('/v1/accounts/acc_1/claude-md?version=x'));
});

test('unsaved text asks before the page closes and is never stored', () => {
  const src = readFileSync(new URL('../src/surfaces/Instructions.tsx', import.meta.url), 'utf8');
  assert.match(src, /'beforeunload'/);
  assert.doesNotMatch(src, /localStorage|sessionStorage|indexedDB|console\./);
});

test('the offline snapshot never keeps the file', () => {
  assert.ok(!NOW_READS.some((p) => p.includes('claude-md')));
  assert.equal(keep(paths.getClaudeMd('acc_1'), { text: 'mine' }, 1), undefined);
});
